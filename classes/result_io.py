"""Структура файла результата и чтение старых версий.

Текущий формат (v2):
    Проблемы   — связи, требующие внимания (открывается первым);
    Все связи  — полный результат;
    Устройства — опрошенные/неопрошенные устройства;
    Вне плана  — LLDP-соседи на портах, которых нет в com_table (только если есть).

Прошлые версии писали листы All/Problems/OK/Summary/Devices/Unplanned —
читатели ниже понимают оба варианта, поэтому старые результаты годятся
для retry и истории.
"""
from __future__ import annotations

import pandas as pd

from classes import reason_codes as RC
from classes.report_translations import canonical_report_text

SHEETS = {
    "problems": ("Проблемы", "Problems"),
    "all": ("Все связи", "All"),
    "devices": ("Устройства", "Devices"),
    "unplanned": ("Вне плана", "Unplanned"),
}
PROBLEMS, ALL, DEVICES, UNPLANNED = (SHEETS[k][0] for k in ("problems", "all", "devices", "unplanned"))

TOTAL, OK_COUNT, PROBLEMS_COUNT = "Всего связей", "Полностью корректно", "Требуют внимания"


def sheet_names(path) -> list[str]:
    with pd.ExcelFile(path) as workbook:
        return list(workbook.sheet_names)


def find_sheet(names, key: str) -> str | None:
    for candidate in SHEETS[key]:
        if candidate in names:
            return candidate
    return None


def read_sheet(path, key: str, names=None) -> pd.DataFrame | None:
    names = names if names is not None else sheet_names(path)
    name = find_sheet(names, key)
    if not name:
        return None
    df = pd.read_excel(path, sheet_name=name)
    for column in ("status", "hint"):
        if column in df:
            df[column] = df[column].map(canonical_report_text)
    return df


def status_series(df: pd.DataFrame) -> pd.Series:
    """Текст статуса строки; для старых файлов — из reason_code."""
    if "reason_code" in df.columns:
        return df["reason_code"].apply(RC.status_text)
    if "status" in df.columns:
        return df["status"].fillna("").astype(str)
    return pd.Series([RC.STATUS_LABELS[RC.OK]] * len(df), index=df.index)


def summarize(path) -> dict:
    """Сводка результата: всего / корректно / требуют внимания + число строк по каждому статусу."""
    df = read_sheet(path, "all")
    if df is None:
        return {}
    ok_text = RC.STATUS_LABELS[RC.OK]
    statuses = status_series(df)
    problems = int((statuses != ok_text).sum())
    summary = {TOTAL: int(len(df)), OK_COUNT: int(len(df) - problems), PROBLEMS_COUNT: problems}
    counts: dict[str, int] = {}
    for value in statuses:
        for part in (p.strip() for p in str(value).split(";")):
            if part and part != ok_text:
                counts[part] = counts.get(part, 0) + 1
    order = [RC.STATUS_LABELS[c] for c in RC.ORDER]
    for name in sorted(counts, key=lambda n: order.index(n) if n in order else len(order)):
        summary[name] = counts[name]
    return summary
