"""Shared GUI/CLI language. Workspace files and connection settings stay untouched."""
from functools import lru_cache
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from app_paths import APP_DIR

LANGUAGE_FILE = APP_DIR / "language.txt"
LANGUAGES = ("ru", "en")


def _load_language():
    try:
        lang = LANGUAGE_FILE.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError):
        return "ru"
    return lang if lang in LANGUAGES else "ru"


_language = _load_language()


def get_language():
    return _language


def set_language(lang: str, persist: bool = True):
    global _language
    if lang not in LANGUAGES:
        raise ValueError(f"Unsupported language: {lang!r}")
    if persist:
        with NamedTemporaryFile(dir=LANGUAGE_FILE.parent, delete=False) as tmp:
            path = Path(tmp.name)
        try:
            path.write_text(lang + "\n", encoding="utf-8")
            os.replace(path, LANGUAGE_FILE)
        finally:
            path.unlink(missing_ok=True)
    _language = lang


@lru_cache(maxsize=1)
def _catalog():
    from classes.cli_translations import TRANSLATIONS as cli
    from classes.report_translations import TRANSLATIONS as report
    from gui.translations import TRANSLATIONS as gui
    return {**cli, **report, **gui, **_messages}


_messages = {
    "SSH подключён, CLI-приглашение не получено: {exc}": "SSH connected but no CLI prompt received: {exc}",
    "Нет активного подключения для выполнения команд.": "No active connection for running commands.",
    "Неподходящее CLI-приглашение: {prompt!r}": "Unexpected CLI prompt: {prompt!r}",
    "Не удалось подключиться к {ip}: {error}": "Could not connect to {ip}: {error}",
    "формат не распознан": "unrecognized file format",
    "Одновременно выбраны ИК и КЖ. Создавайте com_table отдельно для каждого типа источника.":
        "You selected installation workbooks and cable schedules together. Create a separate com_table for each type.",
}


def tr(text: str) -> str:
    """Translate presentation strings only. Format after lookup to preserve user data."""
    if _language == "ru" or not isinstance(text, str):
        return text
    return _catalog().get(text, text)
