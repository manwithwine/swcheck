"""Слой данных GUI (gui/data.py) — без PySide6."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd

from classes.excel_handler import ExcelHandler
from gui import data


def link(lh, lp, rh, rp):
    return dict(local_host=lh, local_port=lp, remote_host=rh, remote_port=rp)


class GuiDataTests(unittest.TestCase):
    def make_result(self):
        tmp = Path(tempfile.mkdtemp())
        rows = [link("leaf-1", "xe1", "srv-1", "eth0"), link("leaf-1", "xe2", "srv-2", "eth0"),
                link("leaf-2", "xe1", "srv-3", "eth0")]
        pd.DataFrame(rows).to_excel(tmp / "t.xlsx", index=False)
        devices = [{"ip": "10.0.0.1", "status": "checked", "local_host": "leaf-1", "vendor": "B4COM", "reason_code": "OK"},
                   {"ip": "10.0.0.2", "status": "skipped", "local_host": "leaf-2", "reason_code": "DEVICE_UNREACHABLE"}]
        path = ExcelHandler(tmp / "t.xlsx", output_dir=tmp, output_name="r.xlsx").populate_and_compare(
            [link("leaf-1", "xe1", "srv-1", "eth0")],
            [dict(local_host="leaf-1", local_port="xe2", TX="-1.0", RX="-2.0, -40.00")], {}, devices)
        return path, tmp

    def test_load_result_counts(self):
        path, _ = self.make_result()
        result = data.load_result(path)
        self.assertEqual((result.total, result.ok, result.problems, result.not_polled), (3, 1, 2, 1))
        self.assertEqual((result.devices_checked, result.devices_total), (1, 2))
        self.assertEqual(result.status_counts, {"Нет LLDP-соседа": 1, "Сигнал вне нормы": 1, "Устройство недоступно": 1})

    def test_retry_preview_and_vendors(self):
        path, _ = self.make_result()
        preview = data.retry_preview(path, ["10.0.0.1", "10.0.0.2", "10.0.0.3"])
        self.assertEqual((preview.problems, preview.devices, preview.total_devices), (2, 3, 3))
        self.assertEqual(data.known_vendors(path), {"B4COM": 1})

    def test_lanes(self):
        self.assertEqual(data.lanes("-0.82, -0.63"), ["-0.82", "-0.63"])
        self.assertEqual(data.worst_lane("-0.81, -0.66, -12.40, -0.70"), "-12.40 · 4 линии")
        self.assertTrue(data.lane_bad("-12.40"))
        self.assertTrue(data.lane_bad("-40.00"))
        self.assertFalse(data.lane_bad("+0.61"))

    def test_validate_table_counts_server_source_rows(self):
        tmp = Path(tempfile.mkdtemp())
        pd.DataFrame([link("srv-1", "eth0", "leaf-1", "xe1"), link("leaf-1", "xe2", "srv-2", "eth0")]).to_excel(
            tmp / "t.xlsx", index=False)
        info = data.validate_com_table(tmp / "t.xlsx", {"leaf-1"})
        self.assertEqual((info.valid, info.rows, info.server_source_rows), (True, 2, 1))
        self.assertFalse(data.validate_com_table(tmp / "missing.xlsx").valid)

    def test_credentials_roundtrip(self):
        env = Path(tempfile.mkdtemp()) / ".env"
        with mock.patch.object(data, "ENV_FILE", env), mock.patch.dict("os.environ", {}, clear=False):
            data.save_credentials([("admin", "p@ss=1"), ("", "")])
            self.assertEqual(data.load_credentials(), [("admin", "p@ss=1"), ("", "")])
            self.assertEqual(data.credential_pairs_count(), 1)


if __name__ == "__main__":
    unittest.main()
