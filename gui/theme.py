"""Темы оформления, шрифты IBM Plex и общий QSS.

Темы:
  brand            — светлая фирменная: оранжевый — главные действия, синий — навигация и ссылки;
  brand_dark       — тёмная фирменная: те же роли цветов на графитовом фоне;
  solarized_light  — Solarized Light.
«Как в системе» выбирает brand или brand_dark по теме ОС.

Цвета задаются только здесь: QSS и виджеты, которые рисуют сами
(значок, графики), берут их через current()/color().
Ключи с суффиксом _qss могут быть градиентом (qlineargradient) — только для QSS.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QGuiApplication, QIcon, QPalette

from app_paths import resource_path

BRAND = {
    "name": "brand", "dark": False,
    "page_qss": "qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #F2F5F9, stop:1 #FAFBFD)",
    "bg": "#F4F6FA", "surface": "#FFFFFF", "surface_alt": "#F6F8FB",
    "border": "#D6DEE8", "line": "#E7ECF2",
    "text": "#172433", "text_2": "#2F4053", "muted": "#566475", "faint": "#95A2B1",
    # синий — ссылки, фокус, второстепенные действия
    "accent": "#1767B8", "accent_hover": "#2477C9", "accent_pressed": "#0F5296", "on_accent": "#FFFFFF",
    # оранжевый — главные действия (белый текст: контраст ~4.5:1)
    "primary_qss": "qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #D9640F, stop:1 #C4520A)",
    "primary_hover_qss": "qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #EE7A22, stop:1 #D15E0E)",
    "primary_pressed": "#B04908", "on_primary": "#FFFFFF", "on_primary_sub": "#FFF1E6",
    "secondary_bg": "#E9F2FC", "secondary_hover": "#DCEAF9", "secondary_border": "#1767B8",
    "secondary_title": "#0E3E70", "secondary_sub": "#2C4D70",
    "accent_soft": "#E9F2FC", "accent_soft_border": "#B9D3EE", "selection": "#FFF0E2",
    "brand": "#EF7D1A", "brand_soft": "#FFF3E8", "brand_text": "#B0520A",
    "ok": "#1F7A43", "ok_soft": "#E3F3E8", "ok_bar": "#3DA866",
    "bad": "#C0392B", "bad_soft": "#FBE4E1", "bad_bar": "#DD4B3A", "bad_border": "#EDBDB6",
    "warn": "#566475", "warn_soft": "#EBEFF4",
    "neutral_soft": "#ECF0F5",
    "chip_on_bg": "#133A63", "chip_on_text": "#FFFFFF",
    "progress_qss": "qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #F08A2C, stop:1 #D85F0E)",
    "sidebar_qss": "qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #143D68, stop:1 #0B2643)",
    "sidebar_text": "#FFFFFF", "sidebar_muted": "#AFC3DA",
    "sidebar_hover": "rgba(255, 255, 255, 22)", "sidebar_checked": "rgba(255, 255, 255, 36)",
    "sidebar_checked_border": "rgba(255, 255, 255, 64)",
    "sidebar_ok": "#8EE0AE", "sidebar_bad": "#FFB066", "sidebar_info": "#FFFFFF",
}

SOLARIZED_LIGHT = {
    "name": "solarized_light", "dark": False,
    "page_qss": "#FDF6E3",
    "bg": "#FDF6E3", "surface": "#FFFCF4", "surface_alt": "#F7F0DC",
    "border": "#E4DCC5", "line": "#EEE8D5",
    "text": "#073642", "text_2": "#2B4D57", "muted": "#586E75", "faint": "#93A1A1",
    "accent": "#1F72AD", "accent_hover": "#268BD2", "accent_pressed": "#195E8F", "on_accent": "#FFFFFF",
    "primary_qss": "#CB4B16", "primary_hover_qss": "#D9581F",
    "primary_pressed": "#A83C10", "on_primary": "#FFFFFF", "on_primary_sub": "#FCE9DD",
    "secondary_bg": "#E5EEF2", "secondary_hover": "#DAE7EE", "secondary_border": "#268BD2",
    "secondary_title": "#0B4D7A", "secondary_sub": "#2B5A72",
    "progress_qss": "#CB4B16",
    "accent_soft": "#E5EEF2", "accent_soft_border": "#BFD6E3", "selection": "#EEE8D5",
    "brand": "#CB4B16", "brand_soft": "#F8E3D3", "brand_text": "#A83C10",
    "ok": "#5F6E00", "ok_soft": "#EEF0D2", "ok_bar": "#859900",
    "bad": "#C02B28", "bad_soft": "#F8DED6", "bad_bar": "#DC322F", "bad_border": "#E9B9A9",
    "warn": "#657B83", "warn_soft": "#EEE8D5",
    "neutral_soft": "#EEE8D5",
    "chip_on_bg": "#073642", "chip_on_text": "#FDF6E3",
    "sidebar_qss": "#EEE8D5",
    "sidebar_text": "#073642", "sidebar_muted": "#586E75",
    "sidebar_hover": "rgba(7, 54, 66, 18)", "sidebar_checked": "#FFFCF4", "sidebar_checked_border": "#E4DCC5",
    "sidebar_ok": "#5F6E00", "sidebar_bad": "#C02B28", "sidebar_info": "#1F72AD",
}

BRAND_DARK = {
    # Тот же фирменный набор, что у brand, на графитовом фоне: оранжевый — главные действия,
    # синий — ссылки и второстепенное, тёмно-синий сайдбар.
    "name": "brand_dark", "dark": True,
    "page_qss": "qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #111923, stop:1 #0D141C)",
    "bg": "#10171F", "surface": "#18212C", "surface_alt": "#141C26",
    "border": "#2B3846", "line": "#222D39",
    "text": "#E7ECF2", "text_2": "#C4CED9", "muted": "#8D9BAB", "faint": "#617080",
    "accent": "#5AA6F0", "accent_hover": "#73B5F4", "accent_pressed": "#3B8CDB", "on_accent": "#0B1520",
    "primary_qss": "qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #D9640F, stop:1 #C4520A)",
    "primary_hover_qss": "qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #EE7A22, stop:1 #D15E0E)",
    "primary_pressed": "#B04908", "on_primary": "#FFFFFF", "on_primary_sub": "#FFE9D6",
    "secondary_bg": "#1A2B3D", "secondary_hover": "#203550", "secondary_border": "#5AA6F0",
    "secondary_title": "#E7ECF2", "secondary_sub": "#A8B8C9",
    "accent_soft": "#1A2A3B", "accent_soft_border": "#2E4B6A", "selection": "#3A2A1B",
    "brand": "#F08A2C", "brand_soft": "#33251A", "brand_text": "#F5A35A",
    "ok": "#5DCB8B", "ok_soft": "#16301F", "ok_bar": "#3DA866",
    "bad": "#F2786A", "bad_soft": "#3A1F1F", "bad_bar": "#DD4B3A", "bad_border": "#6B3532",
    "warn": "#8D9BAB", "warn_soft": "#222D39",
    "neutral_soft": "#222D39",
    "chip_on_bg": "#2F6FB0", "chip_on_text": "#FFFFFF",
    "progress_qss": "qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #F08A2C, stop:1 #D85F0E)",
    "sidebar_qss": "qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #10304F, stop:1 #0A1D31)",
    "sidebar_text": "#FFFFFF", "sidebar_muted": "#9FB3CA",
    "sidebar_hover": "rgba(255, 255, 255, 18)", "sidebar_checked": "rgba(255, 255, 255, 30)",
    "sidebar_checked_border": "rgba(255, 255, 255, 56)",
    "sidebar_ok": "#8EE0AE", "sidebar_bad": "#FFB066", "sidebar_info": "#FFFFFF",
}

THEMES = {"brand": BRAND, "brand_dark": BRAND_DARK, "solarized_light": SOLARIZED_LIGHT}
THEME_TITLES = [
    ("system", "Как в системе (Фирменная светлая / тёмная)"),
    ("brand", "Фирменная светлая — оранжевый и синий"),
    ("brand_dark", "Фирменная тёмная — графит, оранжевый и синий"),
    ("solarized_light", "Solarized светлая"),
]
# Старые значения из swcheck_config.json
# solarized_dark убрана в v2.8 — сохранённый выбор переходит на brand_dark.
_ALIASES = {"light": "brand", "aero": "brand", "dark": "brand_dark", "solarized_dark": "brand_dark"}


def canonical(mode: str) -> str:
    return _ALIASES.get(mode, mode)

SANS = "IBM Plex Sans"
MONO = "IBM Plex Mono"
_FALLBACK_SANS = ["Segoe UI", "Noto Sans", "DejaVu Sans", "sans-serif"]
_FALLBACK_MONO = ["Consolas", "DejaVu Sans Mono", "monospace"]

_current = BRAND


def current() -> dict:
    return _current


def color(key: str) -> QColor:
    return QColor(_current[key])


def load_fonts() -> None:
    """Подключает встроенные шрифты. Без них остаются системные (Segoe UI / DejaVu)."""
    folder = Path(resource_path("assets/fonts"))
    for path in sorted(folder.glob("*.ttf")):
        QFontDatabase.addApplicationFont(str(path))


def app_icon() -> QIcon:
    icon = QIcon()
    for name in ("assets/icon.ico", "assets/icon.png"):
        path = Path(resource_path(name))
        if path.exists():
            icon.addFile(str(path))
    return icon


def mono_font(size: int = 10) -> QFont:
    font = QFont(MONO)
    font.setFamilies([MONO, *_FALLBACK_MONO])
    font.setStyleHint(QFont.Monospace)
    font.setPointSize(size)
    return font


def port_font() -> QFont:
    font = QFont("Consolas")
    font.setFamilies(["Consolas", "DejaVu Sans Mono", MONO])
    font.setPointSize(11)
    return font


def system_is_dark() -> bool:
    hints = QGuiApplication.styleHints()
    if not hasattr(hints, "colorScheme"):  # Qt < 6.5
        return False
    return hints.colorScheme() == Qt.ColorScheme.Dark


def resolve(mode: str) -> dict:
    mode = canonical(mode)
    if mode in THEMES:
        return THEMES[mode]
    return BRAND_DARK if system_is_dark() else BRAND


def apply(app, mode: str = "system") -> dict:
    global _current
    _current = resolve(mode)
    p = _current

    palette = QPalette()
    for role, key in (
        (QPalette.Window, "bg"), (QPalette.WindowText, "text"), (QPalette.Base, "surface"),
        (QPalette.AlternateBase, "surface_alt"), (QPalette.Text, "text"), (QPalette.Button, "surface"),
        (QPalette.ButtonText, "text"), (QPalette.Highlight, "selection"), (QPalette.HighlightedText, "text"),
        (QPalette.ToolTipBase, "surface"), (QPalette.ToolTipText, "text"), (QPalette.PlaceholderText, "faint"),
    ):
        palette.setColor(role, QColor(p[key]))
    app.setPalette(palette)

    font = QFont(SANS)
    font.setFamilies([SANS, *_FALLBACK_SANS])
    font.setPointSize(10)
    app.setFont(font)
    app.setStyleSheet(build_qss(p))
    return p


def build_qss(p: dict) -> str:
    sans = ", ".join(f'"{name}"' for name in [SANS, *_FALLBACK_SANS[:-1]])
    mono = ", ".join(f'"{name}"' for name in [MONO, *_FALLBACK_MONO[:-1]])
    pill = "border-radius: 10px; padding: 2px 9px; font-size: 9pt; font-weight: 600;"
    return f"""
QWidget {{ color: {p['text']}; font-family: {sans}; font-size: 10pt; }}
QMainWindow, QDialog {{ background: {p['bg']}; }}
QWidget#Page {{ background: {p['page_qss']}; }}
QToolTip {{ background: {p['surface']}; color: {p['text']}; border: 1px solid {p['border']}; padding: 6px; }}

/* --- каркас ------------------------------------------------------------ */
QWidget#Header {{ background: {p['surface']}; border-bottom: 1px solid {p['border']}; }}
QFrame#Card {{ background: {p['surface']}; border: 1px solid {p['border']}; border-radius: 12px; }}
QFrame#Inset {{ background: {p['surface_alt']}; border: none; border-radius: 8px; }}
QFrame#Hint {{ background: {p['brand_soft']}; border: none; border-left: 3px solid {p['brand']}; border-radius: 6px; }}
QLabel#Note {{ background: {p['accent_soft']}; color: {p['text_2']}; border-radius: 6px; padding: 6px 8px; font-size: 9pt; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
QSplitter::handle {{ background: transparent; }}

/* --- сайдбар ------------------------------------------------------------- */
QWidget#Sidebar {{ background: {p['sidebar_qss']}; }}
QWidget#Sidebar QLabel {{ color: {p['sidebar_text']}; }}
QWidget#Sidebar QLabel[role="eyebrow"], QWidget#Sidebar QLabel[role="small"] {{ color: {p['sidebar_muted']}; }}
QWidget#Sidebar QLabel[tone="ok"] {{ color: {p['sidebar_ok']}; }}
QWidget#Sidebar QLabel[tone="bad"] {{ color: {p['sidebar_bad']}; }}
QWidget#Sidebar QLabel[tone="info"] {{ color: {p['sidebar_info']}; }}
QWidget#Sidebar QPushButton[kind="ghost"] {{ color: {p['sidebar_text']}; }}
QWidget#Sidebar QPushButton[kind="ghost"]:hover {{ background: {p['sidebar_hover']}; }}
QWidget#Sidebar QPushButton[kind="dashed"] {{ color: {p['sidebar_text']}; border: 1px dashed {p['sidebar_muted']}; background: transparent; }}
QWidget#Sidebar QPushButton[kind="dashed"]:hover {{ background: {p['sidebar_hover']}; }}
QPushButton[kind="object"] {{ background: transparent; border: 1px solid transparent; border-radius: 9px;
    text-align: left; padding: 8px 10px; }}
QPushButton[kind="object"]:hover {{ background: {p['sidebar_hover']}; }}
QPushButton[kind="object"]:checked {{ background: {p['sidebar_checked']}; border: 1px solid {p['sidebar_checked_border']};
    border-left: 3px solid {p['brand']}; }}

/* --- текст --------------------------------------------------------------- */
QLabel {{ background: transparent; }}
QLabel[role="brand"] {{ font-size: 13pt; font-weight: 700; letter-spacing: 1px; }}
QLabel[role="eyebrow"] {{ color: {p['muted']}; font-size: 8pt; font-weight: 600; letter-spacing: 1px; }}
QLabel[role="title"] {{ font-size: 14pt; font-weight: 700; }}
QLabel[role="h2"] {{ font-size: 11pt; font-weight: 600; }}
QLabel[role="big"] {{ font-size: 21pt; font-weight: 700; }}
QLabel[role="muted"] {{ color: {p['muted']}; }}
QLabel[role="small"] {{ color: {p['muted']}; font-size: 9pt; }}
QLabel[role="field"] {{ color: {p['muted']}; font-size: 9pt; }}
QLabel[role="mono"] {{ font-family: {mono}; font-size: 9pt; color: {p['text_2']}; }}
QLabel[role="port"] {{ font-family: "Consolas", "DejaVu Sans Mono", {mono}; font-size: 11pt; }}
QLabel[tone="ok"] {{ color: {p['ok']}; }}
QLabel[tone="bad"] {{ color: {p['bad']}; }}
QLabel[tone="warn"] {{ color: {p['warn']}; }}
QLabel[tone="info"] {{ color: {p['accent']}; }}
QLabel[tone="brand"] {{ color: {p['brand_text']}; }}

QLabel[pill="ok"] {{ color: {p['ok']}; background: {p['ok_soft']}; {pill} }}
QLabel[pill="bad"] {{ color: {p['bad']}; background: {p['bad_soft']}; {pill} }}
QLabel[pill="warn"] {{ color: {p['brand_text']}; background: {p['brand_soft']}; {pill} }}
QLabel[pill="info"] {{ color: {p['accent']}; background: {p['accent_soft']}; {pill} }}
QLabel[pill="neutral"] {{ color: {p['muted']}; background: {p['neutral_soft']}; {pill} }}

/* --- кнопки ------------------------------------------------------------- */
QPushButton {{ background: {p['surface']}; color: {p['text']}; border: 1px solid {p['border']};
    border-radius: 8px; padding: 7px 14px; min-height: 22px; }}
QPushButton:hover {{ background: {p['surface_alt']}; border-color: {p['accent_soft_border']}; }}
QPushButton:disabled {{ color: {p['faint']}; background: {p['surface_alt']}; }}
QPushButton[kind="primary"] {{ background: {p['primary_qss']}; color: {p['on_primary']}; border: none; font-weight: 600; }}
QPushButton[kind="primary"]:hover {{ background: {p['primary_hover_qss']}; }}
QPushButton[kind="primary"]:pressed {{ background: {p['primary_pressed']}; }}
QPushButton[kind="primary"]:disabled {{ background: {p['neutral_soft']}; color: {p['faint']}; }}
QPushButton[kind="danger"] {{ color: {p['bad']}; border: 1px solid {p['bad_border']}; }}
QPushButton[kind="ghost"] {{ background: transparent; border: none; color: {p['text_2']}; text-align: left; padding: 8px 10px; }}
QPushButton[kind="ghost"]:hover {{ background: {p['neutral_soft']}; }}
QPushButton[kind="link"] {{ background: transparent; border: none; color: {p['accent']}; padding: 2px 0; font-weight: 600; text-align: left; }}
QPushButton[kind="link"]:hover {{ text-decoration: underline; }}

QPushButton[kind="tab"] {{ background: transparent; border: none; border-bottom: 3px solid transparent;
    border-radius: 0; color: {p['muted']}; padding: 0 14px; min-height: 56px; }}
QPushButton[kind="tab"]:hover {{ color: {p['text']}; background: transparent; }}
QPushButton[kind="tab"]:checked {{ color: {p['text']}; font-weight: 600; border-bottom: 3px solid {p['brand']}; }}
QPushButton[kind="tab"]:disabled {{ color: {p['faint']}; background: transparent; }}

QPushButton[kind="chip"] {{ border-radius: 14px; padding: 4px 12px; min-height: 18px; font-size: 9pt; }}
QPushButton[kind="chip"]:checked {{ background: {p['chip_on_bg']}; color: {p['chip_on_text']}; border-color: {p['chip_on_bg']}; }}

QPushButton[kind="run"] {{ padding: 0; border-radius: 10px; }}
QPushButton[kind="run"][accent="true"] {{ background: {p['primary_qss']}; border: none; }}
QPushButton[kind="run"][accent="true"]:hover {{ background: {p['primary_hover_qss']}; }}
QPushButton[kind="run"][accent="true"]:pressed {{ background: {p['primary_pressed']}; }}
QPushButton[kind="run"][accent="false"] {{ background: {p['secondary_bg']}; border: 1px solid {p['secondary_border']}; }}
QPushButton[kind="run"][accent="false"]:hover {{ background: {p['secondary_hover']}; }}
QPushButton[kind="run"]:disabled {{ background: {p['neutral_soft']}; border: 1px solid {p['border']}; }}

/* --- поля --------------------------------------------------------------- */
QLineEdit, QPlainTextEdit, QSpinBox, QComboBox {{ background: {p['surface']}; border: 1px solid {p['border']};
    border-radius: 7px; padding: 6px 8px; selection-background-color: {p['accent']}; selection-color: {p['on_accent']}; }}
QLineEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QComboBox:focus {{ border: 1px solid {p['accent']}; }}
QComboBox QAbstractItemView {{ background: {p['surface']}; border: 1px solid {p['border']}; selection-background-color: {p['selection']}; selection-color: {p['text']}; }}
QPlainTextEdit[role="code"] {{ font-family: {mono}; font-size: 9pt; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid {p['faint']}; border-radius: 4px; background: {p['surface']}; }}
QCheckBox::indicator:checked {{ background: {p['accent']}; border-color: {p['accent']}; }}

/* --- прогресс ----------------------------------------------------------- */
QProgressBar {{ background: {p['neutral_soft']}; border: none; border-radius: 4px; max-height: 8px; min-height: 8px; }}
QProgressBar::chunk {{ background: {p['progress_qss']}; border-radius: 4px; }}

/* --- таблицы ------------------------------------------------------------ */
QTableView {{ background: {p['surface']}; border: none; gridline-color: {p['line']};
    selection-background-color: {p['selection']}; selection-color: {p['text']}; outline: 0; }}
QTableView::item {{ padding: 4px 10px; border-bottom: 1px solid {p['line']}; }}
QTableView::item:selected {{ background: {p['selection']}; color: {p['text']}; }}
QHeaderView::section {{ background: {p['surface_alt']}; color: {p['muted']}; border: none;
    border-bottom: 1px solid {p['line']}; padding: 8px 10px; font-size: 9pt; font-weight: 600; }}
QTableCornerButton::section {{ background: {p['surface_alt']}; border: none; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {p['border']}; border-radius: 4px; min-height: 30px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {p['border']}; border-radius: 4px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
"""
