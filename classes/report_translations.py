"""Reversible display vocabulary for result workbooks.

Never translate endpoint names or hardware output. Keep the existing Russian
labels as the canonical input to filters and saved summary dictionaries.
"""
import re

TRANSLATIONS = {
    "Проблемы": "Problems",
    "Все связи": "All",
    "Устройства": "Devices",
    "Вне плана": "Unplanned",
    "Всего связей": "Total links",
    "Полностью корректно": "Correct links",
    "Требуют внимания": "Require attention",
    "Опрошено": "Polled",
    "Не опрашивалось (retry)": "Skipped (retry)",
    "Ошибка авторизации SSH": "SSH authentication failed",
    "Устройство недоступно": "Device unreachable",
    "Вендор не поддерживается": "Unsupported vendor",
    "Ошибка команды на устройстве": "Device command failed",
    "Ошибка разбора вывода": "Output parsing failed",
    "Устройство не опрошено": "Device not polled",
    "Сосед найден на другом порту": "Neighbor found on another port",
    "Нет LLDP-соседа": "No LLDP neighbor",
    "Другой хост и порт": "Wrong host and port",
    "Другой хост": "Wrong host",
    "Другой порт": "Wrong port",
    "Порт не в Up": "Port down",
    "Сигнал вне нормы": "Signal out of range",
    "Сигнал на границе нормы": "Borderline signal",
    "Нет сигнала": "No signal",
    "Нет данных": "No data",
    "Вне порога": "Outside threshold",
    "линии": "lanes",
    "Файл не найден": "File not found",
    "Нет обязательных колонок": "Missing required columns",
    "Развёрнуто строк (проверка со стороны коммутатора)": "Rows reversed to check from the switch side",
    "TX в норме, RX нет: проверьте приёмную жилу/кросс или передатчик на другой стороне":
        "TX is normal, no RX: check the receive fiber, patch panel or remote transmitter",
    "Нет сигнала в обе стороны: кабель не подключён или модуль/порт выключен":
        "No signal in either direction: check the cable, module and port state",
}

_REVERSE = {en: ru for ru, en in TRANSLATIONS.items()}
_HINTS = (
    ("Кабели перепутаны местами: {}", "Swapped cables: {}"),
    ("Ожидаемый {} виден на {}", "Expected neighbor {} found on {}"),
    ("Подключённый {} по плану должен быть на {}", "Connected neighbor {} should be on {}"),
    ("подключённый {} по плану должен быть на {}", "connected neighbor {} should be on {}"),
    ("Сигнал в норме, LLDP нет: проверьте LLDP-агент на {}", "Signal is normal but LLDP is missing: check the LLDP agent on {}"),
)


def _part(text, english):
    vocabulary = TRANSLATIONS if english else _REVERSE
    if text in vocabulary:
        return vocabulary[text]
    for ru, en in _HINTS:
        source, target = (ru, en) if english else (en, ru)
        match = re.fullmatch("(.+?)".join(map(re.escape, source.split("{}"))), text)
        if match:
            return target.format(*match.groups())
    return text


def canonical_report_text(value):
    if not isinstance(value, str):
        return value
    return "; ".join(_part(part, False) for part in value.split("; "))


def display_report_text(value):
    from classes.i18n import get_language
    if not isinstance(value, str) or get_language() != "en":
        return value
    return "; ".join(_part(part, True) for part in value.split("; "))
