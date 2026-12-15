"""Драйверы Aquarius (AQ-N6000) и Kornfeld (YADRO) на реальном выводе (tests/fixtures)."""
import tempfile
import unittest
from pathlib import Path

import pandas as pd

import main as engine
from classes.vendors.aquarius import AquariusDriver
from classes.vendors.base import hostname_from_config_or_prompt
from classes.vendors.kornfeld import KornfeldDriver
from classes.vendors.registry import detect_driver

FX = Path(__file__).parent / "fixtures"
AQ = {
    "show version": (FX / "aquarius_n6000/show_version.txt").read_text(encoding="utf-8"),
    "show lldp neighbor brief": (FX / "aquarius_n6000/show_lldp_neighbor_brief.txt").read_text(encoding="utf-8"),
    "show transceiver status": (FX / "aquarius_n6000/show_transceiver_status.txt").read_text(encoding="utf-8"),
    "show int status | i eth-": (FX / "aquarius_n6000/show_int_status.txt").read_text(encoding="utf-8"),
    "sh run | i hostname": "hostname DZ-TEST-AQ-LF25-02\n",
    "terminal length 0": "",
}
KF = {
    "show version": (FX / "kornfeld_d1156/show_version.txt").read_text(encoding="utf-8"),
    "show lldp neighbor": (FX / "kornfeld_d1156/show_lldp_neighbor.txt").read_text(encoding="utf-8"),
    "show int transceiver dom": (FX / "kornfeld_d1156/show_int_transceiver_dom.txt").read_text(encoding="utf-8"),
    "show interface status | grep Eth|Mana": (FX / "kornfeld_d1156/show_interface_status.txt").read_text(encoding="utf-8"),
    "show running-configuration | grep hostname": "hostname MC-LAG-SW-1\nMC-LAG-SW-1# ",
    "terminal length 0": "",
}
INVALID = "% Invalid input detected at '^' marker."


class FakeDevice:
    def __init__(self, ip, outputs, prompt="MC-LAG-SW-1#"):
        self.ip, self.outputs, self.prompt = ip, outputs, prompt

    def send_detection_command(self, command):
        return self.outputs.get(command, INVALID)

    def send_command(self, command):
        return self.outputs.get(command, INVALID)

    def find_prompt(self):
        return self.prompt


class DetectionTests(unittest.TestCase):
    def test_aquarius_n6000(self):
        self.assertEqual(detect_driver(FakeDevice("1", AQ)).vendor_id, "aquarius")

    def test_kornfeld(self):
        self.assertEqual(detect_driver(FakeDevice("1", KF)).vendor_id, "kornfeld")

    def test_aq_n3000_still_b4tech(self):
        version = "Aquarius Software, AQ-N3000, Version 3.0.21\nsw-1 uptime is 1 days"
        self.assertEqual(detect_driver(FakeDevice("1", {"show version": version})).vendor_id, "b4tech")


class AquariusTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = AquariusDriver().collect(FakeDevice("192.0.2.25", AQ))

    def test_hostname_from_running_config(self):
        self.assertEqual(self.snapshot.hostname, "DZ-TEST-AQ-LF25-02")
        self.assertEqual(self.snapshot.warnings, [])

    def test_hostname_falls_back_to_prompt_when_grep_is_empty(self):
        outputs = dict(AQ, **{"sh run | i hostname": ""})
        snapshot = AquariusDriver().collect(FakeDevice("192.0.2.25", outputs, prompt="DZ-TEST-AQ-LF100-01#"))
        self.assertEqual(snapshot.hostname, "DZ-TEST-AQ-LF100-01")
        self.assertEqual(len(snapshot.lldp), 5)
        self.assertTrue(any("приглашения CLI" in w for w in snapshot.warnings))

    def test_lldp(self):
        rows = [(r["local_port"], r["remote_host"], r["remote_port"]) for r in self.snapshot.lldp]
        self.assertEqual(rows, [
            ("eth-0-49", "HuaweiTest", "100GE1/0/2"),
            ("eth-0-53", "DZ-TEST-AQ-SPINE-01", "eth-0-2"),
            ("eth-0-54", "DZ-TEST-AQ-SPINE-02", "eth-0-2"),
            ("eth-0-55", "DZ-TEST-AQ-LF25-01", "eth-0-55"),
            ("eth-0-56", "DZ-TEST-AQ-LF25-01", "eth-0-56"),
        ])

    def test_signal_all_lanes(self):
        signals = {s["local_port"]: s for s in self.snapshot.signals}
        self.assertEqual(signals["eth-0-49"]["TX"], "-0.57, -0.53, -0.55, -0.58")
        self.assertEqual(signals["eth-0-49"]["RX"], "-0.12, 0.24, 0.38, -0.18")
        self.assertEqual(signals["eth-0-1"]["RX"], "-40.00")          # SFP, одна линия, нет света
        self.assertEqual(len(signals), 6)

    def test_interface_status(self):
        status = {i["interface"]: i["status"] for i in self.snapshot.interfaces}
        self.assertEqual(status["eth-0-49"], "up")
        self.assertEqual(status["eth-0-1"], "admin down")
        self.assertEqual(len(status), 56)
        self.assertEqual(self.snapshot.warnings, [])


class KornfeldTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = KornfeldDriver().collect(FakeDevice("192.0.2.31", KF))

    def test_hostname_from_running_config(self):
        self.assertEqual(KornfeldDriver.commands["hostname"], "show running-configuration | grep hostname")
        self.assertEqual(self.snapshot.hostname, "MC-LAG-SW-1")

    def test_hostname_parser(self):
        self.assertEqual(hostname_from_config_or_prompt("hostname DZ-TEST-AQ-LF100-01\n"), "DZ-TEST-AQ-LF100-01")
        self.assertEqual(hostname_from_config_or_prompt("SW-3#"), "SW-3")
        self.assertIsNone(hostname_from_config_or_prompt(""))

    def test_lldp(self):
        rows = [(r["local_port"], r["remote_host"], r["remote_port"]) for r in self.snapshot.lldp]
        self.assertEqual(rows, [
            ("eth0", "DZ-DEMO-CTOR-08.demo.com", "Gi1/0/14"),
            ("Ethernet49", "sw100-2", "Ethernet1"),
            ("Ethernet53", "sw100-1", "Ethernet1"),
        ])

    def test_lldp_mac_port_id_uses_description(self):
        out = ("Interface:   Ethernet5,via: LLDP\n  Chassis:\n    SysName:      srv-01\n  Port\n"
               "    PortID:       mac 0c:42:a1:b2:c3:d4\n    PortDescr:    ens1f0np0\n")
        rows = KornfeldDriver().parse_lldp("SW-3#", out)
        self.assertEqual(rows[0]["remote_port"], "ens1f0np0")

    def test_signal_lanes_and_skips(self):
        signals = {s["local_port"]: s for s in self.snapshot.signals}
        self.assertEqual(sorted(signals), ["Ethernet49", "Ethernet53"])   # NOT-PRESENT и DAC без DDM пропущены
        self.assertEqual(signals["Ethernet49"]["RX"], "0.354, 0.507, 0.93, 0.683")
        self.assertEqual(signals["Ethernet53"]["TX"], "-0.543, -0.499, -0.526, -0.54")

    def test_interface_status_is_oper(self):
        status = {i["interface"]: i["status"] for i in self.snapshot.interfaces}
        self.assertEqual((status["Ethernet1"], status["Ethernet49"], status["Management0"]), ("down", "up", "up"))


class EndToEndTests(unittest.TestCase):
    def test_both_vendors_through_engine(self):
        devices = {"192.0.2.25": AQ, "192.0.2.31": KF}

        class Dev(FakeDevice):
            def __init__(self, ip, username, password):
                super().__init__(ip, devices[ip])
            def connect(self):
                return True
            def disconnect(self):
                pass

        rows = [
            dict(local_host="DZ-TEST-AQ-LF25-02", local_port="eth-0-53", remote_host="DZ-TEST-AQ-SPINE-01", remote_port="eth-0-2"),
            dict(local_host="DZ-TEST-AQ-LF25-02", local_port="eth-0-1", remote_host="srv-1", remote_port="eth0"),
            dict(local_host="MC-LAG-SW-1", local_port="Ethernet49", remote_host="sw100-2", remote_port="Ethernet1"),
            dict(local_host="MC-LAG-SW-1", local_port="Ethernet53", remote_host="sw100-2", remote_port="Ethernet1"),
        ]
        tmp = Path(tempfile.mkdtemp())
        pd.DataFrame(rows).to_excel(tmp / "t.xlsx", index=False)
        (tmp / "ips.txt").write_text("192.0.2.25\n192.0.2.31\n")
        saved = (engine.Device, engine.credential_pairs)
        try:
            engine.Device, engine.credential_pairs = Dev, (lambda: [("u", "p")])
            result, checked, skipped = engine.main(str(tmp / "t.xlsx"), ip_file=tmp / "ips.txt", output_dir=tmp,
                                                   output_name="r.xlsx", workers=2)
        finally:
            engine.Device, engine.credential_pairs = saved
        from classes import result_io
        df = result_io.read_sheet(result, "all")
        self.assertEqual((checked, skipped), (2, 0))
        self.assertEqual(list(df["status"]), ["OK", "Нет LLDP-соседа; Порт не в Up; Нет сигнала", "OK", "Другой хост"])
        devices_df = result_io.read_sheet(result, "devices")
        self.assertEqual(sorted(devices_df["vendor"]), ["Aquarius", "Kornfeld"])


if __name__ == "__main__":
    unittest.main()


class InterfaceStatusHuaweiCiscoTests(unittest.TestCase):
    def test_huawei_protocol_column(self):
        from classes.vendors.huawei import HuaweiDriver
        self.assertEqual(HuaweiDriver.commands["status"], "display interface brief")
        rows = HuaweiDriver().parse_interface_status((FX / "huawei_ce6866/display_interface_brief.txt").read_text(encoding="utf-8"))
        status = {r["interface"]: r["status"] for r in rows}
        self.assertEqual(len(status), 45)
        self.assertEqual((status["100GE1/0/1"], status["100GE1/0/2"], status["100GE1/0/32"], status["LoopBack0"]),
                         ("up", "down", "admin down", "up"))
        self.assertNotIn("Interface", status)

    def test_cisco_status_with_reason(self):
        from classes.vendors.cisco import CiscoDriver
        self.assertEqual(CiscoDriver.commands["status"], "sh int brief | i Eth")
        rows = CiscoDriver().parse_interface_status((FX / "cisco_nxos/sh_int_brief_i_eth.txt").read_text(encoding="utf-8"))
        status = {r["interface"]: r["status"] for r in rows}
        self.assertEqual(len(status), 54)
        self.assertEqual(status["Eth1/5"], "up")
        self.assertEqual(status["Eth1/2"], "admin down")
        self.assertEqual(status["Eth1/1"], "down (Link not connected)")
        self.assertEqual(status["Eth1/49"], "down (XCVR not inserted)")

    def test_port_status_reaches_excel(self):
        from classes.excel_handler import ExcelHandler
        from classes import result_io
        tmp = Path(tempfile.mkdtemp())
        pd.DataFrame([dict(local_host="leaf", local_port="Ethernet1/1", remote_host="srv", remote_port="eth0"),
                      dict(local_host="leaf", local_port="Ethernet1/5", remote_host="srv-5", remote_port="eth0")]
                     ).to_excel(tmp / "t.xlsx", index=False)
        lldp = [dict(local_host="leaf", local_port="Eth1/5", remote_host="srv-5", remote_port="eth0", ip_address="192.0.2.9")]
        status = {"192.0.2.9": [{"interface": "Eth1/1", "status": "down (Link not connected)"},
                                {"interface": "Eth1/5", "status": "up"}]}
        result = ExcelHandler(tmp / "t.xlsx", output_dir=tmp, output_name="r.xlsx").populate_and_compare(
            lldp, [], status, [{"ip": "192.0.2.9", "status": "checked", "local_host": "leaf", "reason_code": "OK"}])
        df = result_io.read_sheet(result, "all")
        self.assertEqual(list(df["port_status"]), ["down (Link not connected)", "up"])
        self.assertEqual(list(df["status"]), ["Нет LLDP-соседа; Порт не в Up", "OK"])
