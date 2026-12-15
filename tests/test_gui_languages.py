"""Exercise a real window in an isolated data directory."""
import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


@unittest.skipUnless(importlib.util.find_spec("PySide6"), "GUI dependencies required")
class GuiLanguageTests(unittest.TestCase):
    def test_workspace_and_copy_survive_language_switch(self):
        with tempfile.TemporaryDirectory() as home:
            subprocess.run(
                [sys.executable, "-c", _SCENARIO],
                cwd=Path(__file__).resolve().parents[1],
                env=dict(os.environ, SWCHECK_HOME=home, QT_QPA_PLATFORM="offscreen"),
                check=True, timeout=60,
            )


_SCENARIO = """
from gui.main_window import QApplication, MainWindow, dialogs, set_language
from classes.i18n import get_language, LANGUAGE_FILE

app = QApplication([])
window = MainWindow()
assert get_language() == "ru"
ws = window.manager.create("Стенд", ips=["192.0.2.1"])
window.key = ws.key
window.reload_objects()
window.check_page.workers.setValue(3)
window.check_page.debug_check.setChecked(True)
window.set_tab(2)
for language, title in [("en", "History"), ("ru", "История")]:
    set_language(language)
    window._retranslate()
    app.processEvents()
    assert dialogs.SettingsDialog(window).language_box.currentData() == language
    assert LANGUAGE_FILE.read_text().strip() == language
    assert window.tabs.button(2).text() == title
    assert window.stack.currentIndex() == 2
    assert window.title.text() == "Стенд"
    assert window.check_page.workers.value() == 3
    assert window.check_page.debug_check.isChecked()
    details = window.results_page.details
    details.show_row(dict(status="Другой порт", local_rack="Шкаф-12", label="K-001",
                          hint="Кабели перепутаны местами: A / B"))
    assert "Шкаф-12" in details.copy_text and "K-001" in details.copy_text
    assert ("Wrong port" if language == "en" else "Другой порт") in details.copy_text
    assert ("Swapped cables" if language == "en" else "Кабели перепутаны") in details.copy_text
window.close()
"""
