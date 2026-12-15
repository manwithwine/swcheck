"""Подсказки, разворот строк, лист Unplanned, retry только нужных устройств, кэш вендора."""
import tempfile
import unittest
from pathlib import Path

import pandas as pd

import main as engine
from classes.excel_handler import ExcelHandler
from classes.vendors.base import VendorCommandError

CHECKED = lambda host, ip="192.0.2.1": {"ip": ip, "status": "checked", "local_host": host, "reason_code": "OK"}


def run_compare(rows, lldp, device_results, signals=(), extra_cols=None):
    tmp = Path(tempfile.mkdtemp())
    src = tmp / "com_table.xlsx"
    df = pd.DataFrame(rows)
    df.to_excel(src, index=False)
    result = ExcelHandler(src, output_dir=tmp, output_name="result.xlsx").populate_and_compare(
        lldp, list(signals), {}, device_results)
    from classes import result_io
    unplanned = result_io.read_sheet(result, "unplanned")
    return {"All": result_io.read_sheet(result, "all"),
            "Unplanned": unplanned if unplanned is not None else pd.DataFrame(columns=["local_port"]),
            "Summary": result_io.summarize(result), "sheets": result_io.sheet_names(result)}


def link(lh, lp, rh, rp, **extra):
    return dict(local_host=lh, local_port=lp, remote_host=rh, remote_port=rp, **extra)


class HintTests(unittest.TestCase):
    def test_missing_optics_is_separate_from_link_result(self):
        rows = [link("leaf-1", "xe3", "srv-01", "eth1"),
                link("leaf-1", "xe4", "srv-02", "eth1")]
        signals = [
            dict(local_host="leaf-1", local_port="xe3", TX="-,-,-,-", RX="-,-,-,-"),
            dict(local_host="leaf-1", local_port="xe4", TX="-,-,-,-", RX="-1.0,-11.8,-1.3,-1.2"),
        ]
        result = run_compare(rows, rows, [CHECKED("leaf-1")], signals)["All"]
        self.assertEqual(result["status"].tolist(), ["OK", "Сигнал вне нормы"])
        self.assertEqual(result["status_RX"].tolist(), ["No Data", "BAD"])

    def test_swapped_server_cables(self):
        rows = [link("leaf-1", "xe14", "srv-07", "eth1"), link("leaf-1", "xe15", "srv-08", "eth1")]
        lldp = [link("leaf-1", "xe15", "srv-07", "eth1"), link("leaf-1", "xe16", "srv-08", "eth1")]
        all_ = run_compare(rows, lldp, [CHECKED("leaf-1")])["All"]
        self.assertEqual(all_.loc[0, "status"], "Сосед найден на другом порту")
        self.assertIn("srv-07:eth1 виден на leaf-1:xe15", all_.loc[0, "hint"])
        # xe15: ждём srv-08, видим srv-07; srv-08 найден на xe16, srv-07 по плану на xe14
        self.assertEqual(all_.loc[1, "status"], "Другой хост")
        self.assertIn("leaf-1:xe16", all_.loc[1, "hint"])
        self.assertIn("по плану должен быть на leaf-1:xe14", all_.loc[1, "hint"])

    def test_lldp_missing_with_good_signal_points_to_lldp_agent(self):
        rows = [link("leaf-1", "xe3", "srv-stor-02", "ens2f0")]
        signals = [dict(local_host="leaf-1", local_port="xe3", TX="-2.0", RX="-2.6")]
        all_ = run_compare(rows, [], [CHECKED("leaf-1")], signals)["All"]
        self.assertEqual(all_.loc[0, "status"], "Нет LLDP-соседа")
        self.assertIn("LLDP-агент", all_.loc[0, "hint"])

    def test_no_rx_light_hint(self):
        rows = [link("ce", "100GE1/0/4", "spine-01", "100GE1/0/12")]
        signals = [dict(local_host="ce", local_port="100GE1/0/4", TX="0.6, 0.6, 0.5, 1.0", RX="-40.00, -40.00, -40.00, -40.00")]
        all_ = run_compare(rows, [], [CHECKED("ce")], signals)["All"]
        self.assertEqual(all_.loc[0, "status"], "Нет LLDP-соседа; Нет сигнала")
        self.assertIn("RX нет", all_.loc[0, "hint"])
        self.assertEqual(all_.loc[0, "current_RX"], "-40.00, -40.00, -40.00, -40.00")  # все линии в Excel


class OrientationAndUnplannedTests(unittest.TestCase):
    def test_server_source_row_is_flipped_with_context_columns(self):
        rows = [link("srv-3", "eth1", "sw-ok", "xe3", local_rack="R12", remote_rack="R10", label="C-001")]
        lldp = [link("sw-ok", "xe3", "srv-3.pak.local", "eth1")]
        all_ = run_compare(rows, lldp, [CHECKED("sw-ok")])["All"]
        row = all_.loc[0]
        self.assertEqual((row["local_host"], row["local_port"], row["remote_host"]), ("sw-ok", "xe3", "srv-3"))
        self.assertEqual((row["local_rack"], row["remote_rack"], row["label"]), ("R10", "R12", "C-001"))
        self.assertEqual(row["status"], "OK")
        self.assertNotIn("swapped", all_.columns)

    def test_unplanned_neighbors(self):
        rows = [link("leaf-1", "xe1", "srv-1", "eth0"), link("srv-2", "eth0", "leaf-1", "xe2")]
        lldp = [link("leaf-1", "xe1", "srv-1", "eth0"), link("leaf-1", "xe2", "srv-2", "eth0"),
                link("leaf-1", "xe9", "srv-1", "eth1"), link("leaf-1", "xe48", "srv-2", "eth0")]
        sheets = run_compare(rows, lldp, [CHECKED("leaf-1")])
        unplanned = sheets["Unplanned"]
        self.assertEqual(sorted(unplanned["local_port"]), ["xe48", "xe9"])
        self.assertEqual(unplanned.set_index("local_port").loc["xe48", "planned_for_remote"], "leaf-1:xe2")


class OutputFormatTests(unittest.TestCase):
    def test_summary_and_devices_have_text_statuses(self):
        rows = [link("leaf-1", "xe1", "srv-1", "eth0"), link("leaf-1", "xe2", "srv-2", "eth0"),
                link("leaf-2", "xe1", "srv-3", "eth0")]
        results = [CHECKED("leaf-1"),
                   {"ip": "192.0.2.2", "status": "skipped", "local_host": "leaf-2", "reason_code": "SSH_AUTH_FAILED"}]
        sheets = run_compare(rows, [link("leaf-1", "xe1", "srv-1", "eth0")], results)
        summary = sheets["Summary"]
        self.assertEqual(sheets["sheets"], ["Проблемы", "Все связи", "Устройства"])  # без пустого «Вне плана»
        self.assertEqual((summary["Всего связей"], summary["Полностью корректно"], summary["Требуют внимания"]), (3, 1, 2))
        self.assertEqual(summary["Нет LLDP-соседа"], 1)
        self.assertEqual(summary["Ошибка авторизации SSH"], 1)

    def test_legacy_v1_result_as_retry_input(self):
        tmp = Path(tempfile.mkdtemp())
        old = tmp / "com_result_v1.xlsx"
        legacy = pd.DataFrame([dict(link("leaf-1", "xe1", "srv-1", "eth0"), status="Линк отсутствует",
                                    reason_code="LLDP_MISSING", reason_comment="...")])
        with pd.ExcelWriter(old) as writer:
            legacy.to_excel(writer, sheet_name="All", index=False)
            legacy.to_excel(writer, sheet_name="Problems", index=False)
        result = ExcelHandler(old, retry_only=True, output_dir=tmp, output_name="r.xlsx").populate_and_compare(
            [link("leaf-1", "xe1", "srv-1", "eth0")], [], {}, [CHECKED("leaf-1")])
        from classes import result_io
        df = result_io.read_sheet(result, "all")
        self.assertEqual(df.loc[0, "status"], "OK")
        self.assertFalse({"reason_code", "reason_comment"} & set(df.columns))


class RetryTests(unittest.TestCase):
    def test_retry_targets_only_needed_devices(self):
        known = {"10.0.0.1": {"hostname": "leaf-1"}, "10.0.0.2": {"hostname": "leaf-2"},
                 "10.0.0.3": {"hostname": "spine-1"}}
        problems = [link("leaf-1", "xe1", "srv-1", "eth0"), link("srv-9", "eth0", "spine-1", "ce1")]
        ips = ["10.0.0.1", "10.0.0.2", "10.0.0.3", "10.0.0.4"]
        self.assertEqual(engine.retry_targets(ips, problems, known), ["10.0.0.1", "10.0.0.3", "10.0.0.4"])

    def test_vendor_hint_falls_back_to_detection(self):
        calls = []

        class FakeDevice:
            def __init__(self, ip, username, password):
                self.ip = ip
            def connect(self):
                return True
            def disconnect(self):
                pass

        class Driver:
            def __init__(self, vendor_id, ok):
                self.vendor_id, self.display_name, self.ok = vendor_id, vendor_id, ok
            def collect(self, device, debug=None, on_command=None):
                calls.append(self.vendor_id)
                if not self.ok:
                    raise VendorCommandError("lldp", "show x", "% Invalid input")
                from classes.vendors.base import DeviceSnapshot
                return DeviceSnapshot(ip_address=device.ip, vendor=self.display_name, hostname="sw")

        saved = (engine.Device, engine.get_driver, engine.detect_driver)
        try:
            engine.Device = FakeDevice
            engine.get_driver = lambda vendor: Driver("b4com", ok=False)
            engine.detect_driver = lambda device, debug=None: Driver("b4tech", ok=True)
            result = engine.process_device("192.0.2.5", [("u", "p")], vendor_hint="B4COM")
        finally:
            engine.Device, engine.get_driver, engine.detect_driver = saved
        self.assertEqual(calls, ["b4com", "b4tech"])
        self.assertEqual((result["status"], result["vendor"]), ("checked", "b4tech"))

    def test_known_devices_include_carried_rows(self):
        tmp = Path(tempfile.mkdtemp()) / "prev.xlsx"
        with pd.ExcelWriter(tmp) as writer:
            pd.DataFrame([
                {"ip_address": "10.0.0.1", "hostname": "leaf-1", "vendor": "B4COM", "status": "checked"},
                {"ip_address": "10.0.0.2", "hostname": "leaf-2", "vendor": "Huawei", "status": "not_polled"},
                {"ip_address": "10.0.0.3", "hostname": "spine-1", "vendor": None, "status": "skipped"},
            ]).to_excel(writer, sheet_name="Devices", index=False)
        known = engine.load_known_devices(tmp)
        self.assertEqual(known["10.0.0.2"], {"hostname": "leaf-2", "vendor": "Huawei"})
        self.assertEqual(known["10.0.0.3"], {"hostname": "spine-1", "vendor": None})


class EventsAndCancelTests(unittest.TestCase):
    def setUp(self):
        from classes.vendors.base import DeviceSnapshot
        self.saved = (engine.Device, engine.detect_driver, engine.credential_pairs)

        class FakeDevice:
            def __init__(self, ip, username, password):
                self.ip = ip
            def connect(self):
                return True
            def disconnect(self):
                pass

        class Driver:
            vendor_id = display_name = "fake"
            def collect(self, device, debug=None, on_command=None):
                if on_command:
                    on_command("lldp", "show lldp")
                return DeviceSnapshot(ip_address=device.ip, vendor="fake", hostname="sw-" + device.ip[-1])

        engine.Device = FakeDevice
        engine.detect_driver = lambda device, debug=None: Driver()
        engine.credential_pairs = lambda: [("u", "p")]
        self.tmp = Path(tempfile.mkdtemp())
        pd.DataFrame([link("sw-1", "xe1", "srv", "eth0")]).to_excel(self.tmp / "t.xlsx", index=False)
        (self.tmp / "ips.txt").write_text("10.0.0.1\n10.0.0.2\n10.0.0.3\n")

    def tearDown(self):
        engine.Device, engine.detect_driver, engine.credential_pairs = self.saved

    def test_events_sequence(self):
        events = []
        engine.main(str(self.tmp / "t.xlsx"), ip_file=self.tmp / "ips.txt", output_dir=self.tmp,
                    output_name="r.xlsx", workers=1, event_callback=events.append)
        self.assertEqual(events[0]["type"], "plan")
        done = [e for e in events if e["type"] == "done"]
        self.assertEqual(len(done), 3)
        stages = [e["text"] for e in events if e["type"] == "stage" and e["ip"] == "10.0.0.1"]
        self.assertEqual(stages, ["Подключение по SSH", "Определение вендора", "Сбор: show lldp"])

    def test_cancel_stops_new_devices_and_skips_excel(self):
        import threading
        cancel = threading.Event()

        def on_event(event):
            if event["type"] == "done":
                cancel.set()

        with self.assertRaises(engine.RunCancelled):
            engine.main(str(self.tmp / "t.xlsx"), ip_file=self.tmp / "ips.txt", output_dir=self.tmp,
                        output_name="r.xlsx", workers=1, event_callback=on_event, cancel_event=cancel)
        self.assertFalse((self.tmp / "r.xlsx").exists())


if __name__ == "__main__":
    unittest.main()
