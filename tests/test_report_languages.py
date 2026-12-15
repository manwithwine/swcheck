import tempfile
import unittest
from pathlib import Path

import pandas as pd

from classes import reason_codes as rc, result_io
from classes.excel_handler import ExcelHandler
from classes.i18n import get_language, set_language
from classes.report_translations import canonical_report_text, display_report_text
from gui.data import load_result, retry_preview
from main import load_known_devices


class ReportLanguageTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(set_language, get_language(), persist=False)

    def test_roundtrip(self):
        set_language("en", persist=False)
        for value in [
            *rc.STATUS_LABELS.values(),
            "Нет LLDP-соседа; Порт не в Up",
            "Ожидаемый leaf-1.1:ce18 виден на sw:xe3; подключённый node:eno1 по плану должен быть на leaf:ce10",
            "Кабели перепутаны местами: leaf:ce18 ↔ leaf:ce10",
        ]:
            translated = display_report_text(value)
            self.assertNotRegex(translated, "[А-Яа-я]")
            self.assertEqual(value, canonical_report_text(translated))

    def test_cross_language_retry_and_device_cache(self):
        for source, target in (("ru", "en"), ("en", "ru")):
            with self.subTest(source=source), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                plan = root / "plan.xlsx"
                links = [dict(local_host="leaf", local_port="ce1", remote_host="node", remote_port="eno1"),
                         dict(local_host="leaf", local_port="ce2", remote_host="node", remote_port="eno2")]
                pd.DataFrame(links).to_excel(plan, index=False)
                devices = [dict(ip="192.0.2.1", local_host="leaf", status="checked", vendor="B4COM"),
                           dict(ip="192.0.2.2", local_host="edge", status="not_polled", vendor="Huawei")]
                set_language(source, persist=False)
                result = ExcelHandler(plan, output_dir=root, output_name="one.xlsx").populate_and_compare(
                    [links[0], dict(links[1], local_port="ce3")], [], {}, devices)
                expected = "Problems" if source == "en" else "Проблемы"
                self.assertEqual(result_io.sheet_names(result)[0], expected)
                raw = pd.read_excel(result, sheet_name=expected)
                self.assertEqual(raw.loc[0, "status"], "Neighbor found on another port" if source == "en"
                                 else "Сосед найден на другом порту")
                set_language(target, persist=False)
                history = load_result(result)
                self.assertEqual((history.ok, history.problems, history.devices_checked, history.devices_total),
                                 (1, 1, 1, 1))
                self.assertIn("leaf:ce3", history.all.loc[1, "hint"])
                self.assertEqual(load_known_devices(result)["192.0.2.2"]["vendor"], "Huawei")
                preview = retry_preview(result, ["192.0.2.1", "192.0.2.2"])
                self.assertEqual((preview.problems, preview.devices), (1, 1))
                retry = ExcelHandler(result, retry_only=True, output_dir=root, output_name="two.xlsx")
                self.assertEqual(retry.load_source_dataframe().local_port.tolist(), ["ce2"])
                fixed = retry.populate_and_compare(links, [], {}, devices)
                self.assertEqual(result_io.sheet_names(fixed)[0], "Problems" if target == "en" else "Проблемы")
                self.assertEqual(load_result(fixed).problems, 0)
