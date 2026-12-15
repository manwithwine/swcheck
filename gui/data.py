"""Данные для GUI без зависимостей от Qt (тестируются без PySide6).

Здесь: чтение/валидация com_table и результата, предпросмотр retry,
учётные данные, настройки GUI. Сетевой движок — в main.py.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import pandas as pd
from dotenv import dotenv_values

from app_paths import CONFIG_FILE, ENV_FILE
from classes import reason_codes as RC
from classes import result_io
from classes.i18n import tr
from classes.tk_parser import REQUIRED_COM_TABLE_COLUMNS

OK_TEXT = RC.STATUS_LABELS[RC.OK]
NOT_POLLED_TEXT = RC.STATUS_LABELS[RC.LOCAL_DEVICE_NOT_POLLED]
DEVICE_ERROR_TEXTS = {RC.STATUS_LABELS[c] for c in (
    RC.DEVICE_UNREACHABLE, RC.SSH_AUTH_FAILED, RC.COMMAND_FAILED, RC.PARSER_FAILED, RC.UNSUPPORTED_VENDOR)}


# ---------------------------------------------------------------------------
# Простые файлы
# ---------------------------------------------------------------------------
def read_ip_list(path) -> list[str]:
    target = Path(path)
    if not target.exists():
        return []
    try:
        return [x.strip() for x in target.read_text(encoding="utf-8").splitlines() if x.strip()]
    except OSError:
        return []


def write_ip_list(path, ips: list[str]) -> None:
    Path(path).write_text("\n".join(ips) + ("\n" if ips else ""), encoding="utf-8")


def load_gui_config() -> dict:
    try:
        return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_gui_config(**updates) -> None:
    data = load_gui_config()
    data.update(updates)
    CONFIG_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------------------------------------------------------------------------
# Учётные данные (.env рядом с данными SWCHECK)
# ---------------------------------------------------------------------------
def load_credentials() -> list[tuple[str, str]]:
    """[(user1, pass1), (user2, pass2)] — пустые строки, если не заданы."""
    values = dotenv_values(ENV_FILE) if ENV_FILE.exists() else {}
    user1 = values.get("DEVICE_USERNAME1") or values.get("DEVICE_USERNAME") or ""
    pass1 = values.get("DEVICE_PASSWORD1") or values.get("DEVICE_PASSWORD") or ""
    return [(user1, pass1), (values.get("DEVICE_USERNAME2") or "", values.get("DEVICE_PASSWORD2") or "")]


def save_credentials(pairs: list[tuple[str, str]]) -> None:
    """Пишет .env и обновляет окружение текущего процесса (движок читает os.environ)."""
    lines = []
    for number, (user, password) in enumerate(pairs, start=1):
        key_user, key_pass = f"DEVICE_USERNAME{number}", f"DEVICE_PASSWORD{number}"
        if user and password:
            lines += [f"{key_user}={user}", f"{key_pass}={password}"]
            os.environ[key_user], os.environ[key_pass] = user, password
        else:
            os.environ.pop(key_user, None)
            os.environ.pop(key_pass, None)
    ENV_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    try:
        os.chmod(ENV_FILE, 0o600)
    except OSError:
        pass


def credential_pairs_count() -> int:
    return sum(1 for user, password in load_credentials() if user and password)


# ---------------------------------------------------------------------------
# com_table
# ---------------------------------------------------------------------------
@dataclass
class TableInfo:
    valid: bool
    rows: int = 0
    modified: str | None = None
    error: str | None = None
    source_hint: str = ""          # "ИК" / "КЖ" / "результат SWCHECK"
    server_source_rows: int = 0    # строки, где источник не похож на коммутатор


def validate_com_table(path, switch_hosts: set[str] | None = None) -> TableInfo:
    """Пригоден ли Excel для запуска. Обязательны только 4 колонки связи."""
    if not path or not Path(path).exists():
        return TableInfo(False, error=tr("Файл не найден"))
    try:
        sheets = result_io.sheet_names(path)
        all_sheet = result_io.find_sheet(sheets, "all")
        df = pd.read_excel(path, sheet_name=all_sheet or 0)
        missing = [c for c in REQUIRED_COM_TABLE_COLUMNS if c not in df.columns]
        if missing:
            return TableInfo(False, error=tr("Нет обязательных колонок") + ": " + ", ".join(missing))
        useful = df.dropna(subset=REQUIRED_COM_TABLE_COLUMNS, how="any")
        for column in REQUIRED_COM_TABLE_COLUMNS:
            useful = useful[useful[column].astype(str).str.strip().ne("")]
        if all_sheet:
            hint = "результат SWCHECK"
        elif "label" in df.columns:
            hint = "КЖ"
        elif "local_ppp_cross" in df.columns:
            hint = "ИК"
        else:
            hint = ""
        server_rows = 0
        if switch_hosts:
            from classes.interface_matcher import canonical_host
            server_rows = int(sum(
                1 for local, remote in zip(useful["local_host"], useful["remote_host"])
                if canonical_host(local) not in switch_hosts and canonical_host(remote) in switch_hosts
            ))
        modified = datetime.fromtimestamp(Path(path).stat().st_mtime).strftime("%d.%m %H:%M")
        return TableInfo(True, rows=len(useful), modified=modified, source_hint=hint, server_source_rows=server_rows)
    except Exception as exc:
        return TableInfo(False, error=str(exc))


# ---------------------------------------------------------------------------
# Результат проверки
# ---------------------------------------------------------------------------
def split_status(value) -> list[str]:
    return [part.strip() for part in str(value or "").split(";") if part.strip()]


@dataclass
class ResultData:
    path: str
    all: pd.DataFrame
    devices: pd.DataFrame
    summary: dict
    unplanned_count: int = 0
    status_counts: dict = field(default_factory=dict)  # текст статуса -> число строк (только проблемные)

    @property
    def total(self) -> int:
        return int(self.summary.get("Всего связей", len(self.all)))

    @property
    def ok(self) -> int:
        return int(self.summary.get("Полностью корректно", 0))

    @property
    def problems(self) -> int:
        return int(self.summary.get("Требуют внимания", 0))

    @property
    def not_polled(self) -> int:
        return int(sum(
            1 for value in self.all.get("status", [])
            if set(split_status(value)) & (DEVICE_ERROR_TEXTS | {NOT_POLLED_TEXT})
        ))

    @property
    def devices_checked(self) -> int:
        return int((self.devices.get("status", pd.Series(dtype=str)) == "Опрошено").sum())

    @property
    def devices_total(self) -> int:
        statuses = self.devices.get("status", pd.Series(dtype=str))
        return int((statuses != "Не опрашивалось (retry)").sum())


def _text(value) -> str:
    if value is None:
        return ""
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    return str(value).strip()


def display_value(value) -> str:
    """Значение ячейки для показа: 38.0 -> '38', NaN -> ''."""
    if value is None:
        return ""
    if isinstance(value, float):
        if value != value:  # NaN
            return ""
        if value.is_integer():
            return str(int(value))
    text = str(value).strip()
    if text.endswith(".0") and text[:-2].lstrip("-").isdigit():
        return text[:-2]
    return text


def load_result(path) -> ResultData:
    """Читает com_result.xlsx (текущий формат и листы прошлых версий)."""
    names = result_io.sheet_names(path)
    all_df = result_io.read_sheet(path, "all", names)
    if all_df is None:
        all_df = pd.read_excel(path, sheet_name=0)
    devices = result_io.read_sheet(path, "devices", names)
    unplanned = result_io.read_sheet(path, "unplanned", names)
    all_df["status"] = result_io.status_series(all_df)
    all_df = all_df.astype(object).map(display_value) if hasattr(all_df, "map") else all_df.astype(object).applymap(display_value)
    devices = devices.fillna("") if devices is not None else pd.DataFrame()
    summary = result_io.summarize(path)
    counts = {key: value for key, value in summary.items()
              if key not in (result_io.TOTAL, result_io.OK_COUNT, result_io.PROBLEMS_COUNT)}
    return ResultData(str(path), all_df, devices, summary, len(unplanned) if unplanned is not None else 0, counts)


def lanes(value) -> list[str]:
    """'-0.82, -0.63' -> ['-0.82', '-0.63']."""
    return [part.strip() for part in _text(value).split(",") if part.strip()]


def lane_bad(value) -> bool:
    """Значение линии вне нормы или «нет света» (те же пороги, что в Excel)."""
    from classes.excel_handler import NO_SIGNAL_DBM, SIGNAL_MAX_DBM, SIGNAL_MIN_DBM
    if str(value).strip() == "--":
        return True
    try:
        number = float(str(value).strip().lstrip("+"))
    except ValueError:
        return False
    return number <= NO_SIGNAL_DBM or not SIGNAL_MIN_DBM <= number <= SIGNAL_MAX_DBM


def worst_lane(value) -> str:
    numbers = []
    for part in lanes(value):
        try:
            numbers.append(float(part.lstrip("+")))
        except ValueError:
            pass
    if not numbers:
        return _text(value)
    worst = min(numbers)
    return f"{worst:.2f}" + (f" · {len(numbers)} {tr('линии')}" if len(numbers) > 1 else "")


def optics_summary(value, status) -> str:
    from classes.excel_handler import NO_SIGNAL_DBM, SIGNAL_MIN_DBM, SIGNAL_MAX_DBM

    readings = []
    for lane, token in enumerate(lanes(value), 1):
        if token == "--":
            readings.append((lane, NO_SIGNAL_DBM))
            continue
        try:
            readings.append((lane, float(token)))
        except ValueError:
            continue
    if not readings:
        return tr("Нет данных")
    if status == "No Signal" or all(power <= NO_SIGNAL_DBM for _, power in readings):
        return tr("Нет сигнала")
    lane, power = max(
        readings, key=lambda reading: max(SIGNAL_MIN_DBM - reading[1], reading[1] - SIGNAL_MAX_DBM)
    )
    if lane_bad(power):
        return f"L{lane}: {power:.2f}\n{tr('Вне порога')}"
    return worst_lane(value)


def optics_missing(row: dict) -> bool:
    return any(row.get(key) == "No Data" for key in ("status_TX", "status_RX"))


# ---------------------------------------------------------------------------
# Предпросмотр retry
# ---------------------------------------------------------------------------
@dataclass
class RetryPreview:
    problems: int
    devices: int
    total_devices: int


def retry_preview(result_path, ips: list[str]) -> RetryPreview | None:
    """Сколько связей и устройств затронет retry (та же логика, что в движке)."""
    if not result_path or not Path(result_path).exists():
        return None
    from main import load_known_devices, retry_targets

    try:
        problems = result_io.read_sheet(result_path, "problems")
    except Exception:
        return None
    if problems is None:
        return None
    known = load_known_devices(result_path)
    targets = retry_targets(ips, problems.to_dict("records"), known) if len(problems) else []
    return RetryPreview(len(problems), len(targets), len(ips))


def known_vendors(result_path) -> dict[str, int]:
    """Вендор -> число устройств из листа Devices."""
    if not result_path or not Path(result_path).exists():
        return {}
    try:
        devices = result_io.read_sheet(result_path, "devices")
    except Exception:
        return {}
    if devices is None:
        return {}
    counts: dict[str, int] = {}
    for vendor in devices.get("vendor", []):
        if isinstance(vendor, str) and vendor.strip():
            counts[vendor] = counts.get(vendor, 0) + 1
    return counts


def known_switch_hosts(result_path) -> set[str]:
    if not result_path or not Path(result_path).exists():
        return set()
    from classes.interface_matcher import canonical_host
    try:
        devices = result_io.read_sheet(result_path, "devices")
    except Exception:
        return set()
    if devices is None:
        return set()
    return {canonical_host(h) for h in devices.get("hostname", []) if isinstance(h, str) and h.strip()}
