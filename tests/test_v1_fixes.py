"""Регрессионные тесты на баги, найденные при ревью v1.

Фикстуры в tests/fixtures/ — реальный вывод оборудования (домен обезличен).
"""
import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from classes.excel_handler import ExcelHandler
from classes.interface_matcher import InterfaceMatcher, canonical_host, hosts_match
from classes.project_context import slugify
from classes.vendors.b4com import B4COMDriver
from classes.vendors.base import VendorCommandError, cli_error_line
from classes.vendors.cisco import CiscoDriver
from classes.vendors.huawei import HuaweiDriver
from classes.vendors.registry import detect_driver
from classes.workspaces import WorkspaceManager

FIXTURES = Path(__file__).parent / "fixtures"


def fixture(*parts):
    return (FIXTURES.joinpath(*parts)).read_text(encoding="utf-8")


class HostMatchingTests(unittest.TestCase):
    def test_dotted_hostnames_are_not_collapsed(self):
        # Реальные имена leaf-пары: раньше оба превращались в "leaf-1".
        self.assertFalse(hosts_match("Leaf-1.1-R10U34", "Leaf-1.2-R10U35"))
        self.assertTrue(hosts_match("Leaf-1.1-R10U34", "leaf-1.1-r10u34"))

    def test_fqdn_matches_short_name(self):
        self.assertTrue(hosts_match("DZ-DEMO-CTOR-09", "DZ-DEMO-CTOR-09.demo.example.ru"))
        self.assertTrue(hosts_match("srv-01.pak.local", "SRV-01"))
        self.assertEqual(canonical_host("sw1.pod4"), "sw1.pod4")  # pod4 — не домен

    def test_interface_aliases(self):
        self.assertTrue(InterfaceMatcher.match("Ethernet1/1", "Eth1/1"))
        self.assertTrue(InterfaceMatcher.match("Te1/0/1", "TenGigabitEthernet1/0/1"))
        self.assertFalse(InterfaceMatcher.match("Ethernet1/1", "Eth1/2"))
        self.assertTrue(InterfaceMatcher.match("port20", "xe20"))
        self.assertFalse(InterfaceMatcher.match("port20", "GigabitEthernet1/0/20"))


class SignalTests(unittest.TestCase):
    def parsed(self):
        drv = HuaweiDriver()
        host = drv.clean_raw("hostname", fixture("huawei_ce6866", "hostname__display_sysname.txt"))
        signal = drv.clean_raw("signal", fixture("huawei_ce6866", "signal__display_interface_transceiver_brief.txt"))
        return {row["local_port"]: row for row in drv.parse_signal(host, signal)}

    def test_huawei_all_lanes_collected(self):
        rows = self.parsed()
        self.assertEqual(rows["100GE1/0/1"]["TX"], "-0.82, -0.63, -1.05, -0.67")
        self.assertEqual(rows["100GE1/0/1"]["RX"], "-0.77, -0.67, 0.24, 0.09")
        self.assertEqual(rows["25GE1/0/25"]["RX"], "-2.06")
        self.assertEqual(len(rows), 8)

    def test_status_uses_worst_lane(self):
        status = ExcelHandler._get_signal_status
        self.assertEqual(status("-1.0, -0.5, -12.4, -0.7"), "BAD")  # мёртвая линия 2
        self.assertEqual(status("-40.00, -40.00, -40.00, -40.00"), "No Signal")
        self.assertEqual(status("+0.61, 0.64"), "GOOD")
        self.assertEqual(status("--"), "No Signal")
        self.assertEqual(status(None), "No Data")
        self.assertEqual(status("-,-,-,-"), "No Data")
        self.assertEqual(status("-2.0,--,-1.7,-2.1"), "BAD")


class CliErrorTests(unittest.TestCase):
    def test_error_lines_detected(self):
        self.assertTrue(cli_error_line(fixture("b4tech_cs2148p", "invalid_input.txt")))
        self.assertTrue(cli_error_line(fixture("huawei_ce6866", "detection__show_version.txt")))
        self.assertIsNone(cli_error_line(fixture("huawei_ce6866", "lldp__display_lldp_neighbor_brief.txt")))
        self.assertIsNone(cli_error_line("Info: The configuration takes effect on the current user terminal interface only."))

    def test_invalid_input_on_lldp_is_command_failed(self):
        invalid = fixture("b4tech_cs2148p", "invalid_input.txt")

        class Dev:
            ip = "192.0.2.1"
            def send_command(self, command):
                return "sw-01" if command == "show hostname" else invalid

        with self.assertRaises(VendorCommandError):
            B4COMDriver().collect(Dev())

    def test_invalid_signal_is_warning_not_failure(self):
        class Dev:
            ip = "192.0.2.1"
            def send_command(self, command):
                if command == "show hostname":
                    return "sw-01"
                if command == "show lldp neighbors detail":
                    return ("Interface Name : xe1\nPort id type : Interface name [eth0]\n"
                            "System Name : srv-01\n")
                return "% Invalid input detected at '^' marker."

        snapshot = B4COMDriver().collect(Dev())
        self.assertEqual(len(snapshot.lldp), 1)
        self.assertTrue(any(w.startswith("signal") for w in snapshot.warnings))

    def test_b4tech_real_show_version_detected(self):
        version = fixture("b4tech_cs2148p", "show_version.txt")

        class Dev:
            ip = "192.0.2.1"
            def send_detection_command(self, command):
                return version if command == "show version" else "% Invalid input detected"

        self.assertEqual(detect_driver(Dev()).vendor_id, "b4tech")


class CiscoTests(unittest.TestCase):
    def test_dom_current_measurements_and_lane_alignment(self):
        output = """Ethernet1/1
  Tx Power  -2.22 dBm  1.69 dBm  -11.30 dBm
  Rx Power  -2.19 dBm  1.99 dBm  -13.97 dBm
Ethernet1/2
  Lane Number: 1
  Tx Power  -1.50 dBm
  Rx Power  -40.00 dBm --
  Lane Number: 2
  Tx Power  N/A
  Rx Power  N/A
  Lane Number: 3
  Tx Power  -2.00 dBm
  Rx Power  -3.50 dBm
Ethernet1/3
  transceiver is not present
"""
        rows = CiscoDriver().parse_signal("nexus", output)
        self.assertEqual([(row["local_port"], row["TX"], row["RX"]) for row in rows], [
            ("Ethernet1/1", "-2.22", "-2.19"),
            ("Ethernet1/2", "-1.50,-,-2.00", "-40.00,-,-3.50"),
        ])

    def test_header_and_wrapped_device_id(self):
        out = (
            "Capability codes:\n"
            "  (R) Router, (B) Bridge, (T) Telephone, (C) DOCSIS Cable Device\n"
            "  (W) WLAN Access Point, (P) Repeater, (S) Station, (O) Other\n"
            "Device ID            Local Intf      Hold-time  Capability  Port ID  \n"
            "leaf-01              Eth1/49         120        BR          Ethernet1/49    \n"
            "srv-gpu-node-0001.pak.local\n"
            "                     Eth1/1          120                    ens1f0np0       \n"
            "Total entries displayed: 2\n"
        )
        rows = CiscoDriver().parse_lldp("NX-SPINE-1\n", out)
        self.assertEqual([(r["local_port"], r["remote_host"], r["remote_port"]) for r in rows], [
            ("Eth1/49", "leaf-01", "Ethernet1/49"),
            ("Eth1/1", "srv-gpu-node-0001.pak.local", "ens1f0np0"),
        ])


class ExcelPipelineTests(unittest.TestCase):
    def run_compare(self, rows, lldp, device_results, signals=()):
        tmp = Path(tempfile.mkdtemp())
        src = tmp / "com_table.xlsx"
        pd.DataFrame(rows).to_excel(src, index=False)
        handler = ExcelHandler(src, output_dir=tmp, output_name="result.xlsx")
        result = handler.populate_and_compare(lldp, list(signals), {}, device_results)
        from classes import result_io
        return result_io.read_sheet(result, "all")

    def test_swapped_leaf_cables_are_detected(self):
        rows = [
            dict(local_host="CE6866-R10-U08", local_port="100GE1/0/1", remote_host="Leaf-1.2-R10U35", remote_port="ce53"),
            dict(local_host="CE6866-R10-U08", local_port="100GE1/0/2", remote_host="Leaf-1.1-R10U34", remote_port="ce53"),
        ]
        drv = HuaweiDriver()
        lldp = drv.parse_lldp(
            drv.clean_raw("hostname", fixture("huawei_ce6866", "hostname__display_sysname.txt")),
            drv.clean_raw("lldp", fixture("huawei_ce6866", "lldp__display_lldp_neighbor_brief.txt")),
        )
        df = self.run_compare(rows, lldp, [{"ip": "192.0.2.1", "status": "checked", "local_host": "CE6866-R10-U08", "reason_code": "OK"}])
        self.assertEqual(list(df["status"]), ["Другой хост", "Другой хост"])
        self.assertEqual(df.loc[0, "hint"], "Кабели перепутаны местами: CE6866-R10-U08:100GE1/0/1 ↔ CE6866-R10-U08:100GE1/0/2")

    def test_unreachable_and_unpolled_devices(self):
        rows = [
            dict(local_host="sw-ok", local_port="xe1", remote_host="srv-1", remote_port="eth0"),
            dict(local_host="sw-down", local_port="xe1", remote_host="srv-2", remote_port="eth0"),
            dict(local_host="srv-3", local_port="eth1", remote_host="sw-ok", remote_port="xe3"),
            dict(local_host="srv-4", local_port="eth1", remote_host="srv-5", remote_port="eth0"),
        ]
        lldp = [dict(local_host="sw-ok", local_port="xe1", remote_host="srv-1", remote_port="eth0")]
        results = [
            {"ip": "192.0.2.1", "status": "checked", "local_host": "sw-ok", "reason_code": "OK"},
            {"ip": "192.0.2.2", "status": "skipped", "local_host": "sw-down", "reason_code": "DEVICE_UNREACHABLE"},
        ]
        df = self.run_compare(rows, lldp, results)
        # srv-3 -> sw-ok разворачивается и проверяется со стороны sw-ok;
        # srv-4 -> srv-5: ни одна сторона не опрашивается.
        self.assertEqual(list(df["status"]), ["OK", "Устройство недоступно", "Нет LLDP-соседа", "Устройство не опрошено"])
        self.assertNotIn("reason_code", df.columns)
        self.assertNotIn("swapped", df.columns)
        self.assertEqual(list(df["local_host"])[2], "sw-ok")

    def test_second_lldp_neighbor_does_not_overwrite_ok(self):
        rows = [dict(local_host="sw", local_port="xe1", remote_host="srv-1", remote_port="eth0")]
        lldp = [
            dict(local_host="sw", local_port="xe1", remote_host="srv-1", remote_port="eth0"),
            dict(local_host="sw", local_port="xe1", remote_host="b8ce.f6aa.0001", remote_port="b8ce.f6aa.0001"),
        ]
        df = self.run_compare(rows, lldp, [{"ip": "192.0.2.1", "status": "checked", "local_host": "sw", "reason_code": "OK"}])
        self.assertEqual(df.loc[0, "status"], "OK")


class WorkspaceTests(unittest.TestCase):
    def test_cyrillic_names_get_distinct_keys(self):
        self.assertEqual(slugify("Скала ПОД-4"), "skala-pod-4")
        self.assertNotEqual(slugify("Скала"), slugify("Аквариус"))
        manager = WorkspaceManager(tempfile.mkdtemp())
        manager.create("Скала")
        manager.create("Аквариус")
        self.assertEqual(len(manager.list()), 2)

    def test_retry_uses_latest_completed_run(self):
        manager = WorkspaceManager(tempfile.mkdtemp())
        ws = manager.create("pod")
        run_id, run_dir = ws.create_run(retry=False)
        (run_dir / "com_result.xlsx").write_bytes(b"")
        manifest = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
        manifest["status"] = "completed"
        (run_dir / "run.json").write_text(json.dumps(manifest), encoding="utf-8")
        failed_id, _ = ws.create_run(retry=True, parent_run_id=run_id)
        ws.fail_run(failed_id, "boom")
        self.assertEqual(ws.latest_run()["run_id"], failed_id)
        self.assertEqual(ws.latest_completed_run()["run_id"], run_id)

    def test_get_rejects_path_traversal(self):
        manager = WorkspaceManager(tempfile.mkdtemp())
        self.assertIsNone(manager.get("../etc"))


if __name__ == "__main__":
    unittest.main()
