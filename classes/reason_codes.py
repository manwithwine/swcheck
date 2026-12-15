"""Коды причин — ВНУТРЕННИЕ идентификаторы проверки.

В Excel коды не выводятся: колонка status содержит короткий текст из
STATUS_LABELS (несколько проблем — через "; "). Коды нужны логике: отбор
Problems, подсчёт Summary, подсказки.
"""
OK = "OK"
LLDP_MISSING = "LLDP_MISSING"
WRONG_REMOTE_HOST = "WRONG_REMOTE_HOST"
WRONG_REMOTE_PORT = "WRONG_REMOTE_PORT"
WRONG_REMOTE_HOST_AND_PORT = "WRONG_REMOTE_HOST_AND_PORT"
LOCAL_INTERFACE_DOWN = "LOCAL_INTERFACE_DOWN"
SIGNAL_WARNING = "SIGNAL_WARNING"
SIGNAL_CRITICAL = "SIGNAL_CRITICAL"
SIGNAL_UNAVAILABLE = "SIGNAL_UNAVAILABLE"
DEVICE_UNREACHABLE = "DEVICE_UNREACHABLE"
SSH_AUTH_FAILED = "SSH_AUTH_FAILED"
COMMAND_FAILED = "COMMAND_FAILED"
PARSER_FAILED = "PARSER_FAILED"
UNSUPPORTED_VENDOR = "UNSUPPORTED_VENDOR"
LOCAL_DEVICE_NOT_POLLED = "LOCAL_DEVICE_NOT_POLLED"
NEIGHBOR_ON_OTHER_PORT = "NEIGHBOR_ON_OTHER_PORT"

ORDER = [
    SSH_AUTH_FAILED, DEVICE_UNREACHABLE, UNSUPPORTED_VENDOR,
    COMMAND_FAILED, PARSER_FAILED, LOCAL_DEVICE_NOT_POLLED,
    NEIGHBOR_ON_OTHER_PORT, LLDP_MISSING, WRONG_REMOTE_HOST_AND_PORT, WRONG_REMOTE_HOST, WRONG_REMOTE_PORT,
    LOCAL_INTERFACE_DOWN, SIGNAL_CRITICAL, SIGNAL_WARNING, SIGNAL_UNAVAILABLE,
]

def join_codes(codes):
    unique = []
    for code in ORDER:
        if code in codes and code not in unique:
            unique.append(code)
    return ";".join(unique) if unique else OK


# Human-readable descriptions for engineers. Machine-readable codes are kept
# stable for filters, GitLab manifests and future API integrations.
RU_COMMENTS = {
    OK: "Проверка пройдена, отклонений не обнаружено",
    LLDP_MISSING: "LLDP-сосед на ожидаемом локальном порту не обнаружен",
    WRONG_REMOTE_HOST: "Обнаружен другой удалённый хост",
    WRONG_REMOTE_PORT: "Удалённый хост совпадает, но порт не соответствует ожидаемому",
    WRONG_REMOTE_HOST_AND_PORT: "Не совпадают удалённый хост и удалённый порт",
    LOCAL_INTERFACE_DOWN: "Локальный интерфейс не находится в рабочем состоянии Up/Connected",
    SIGNAL_WARNING: "Уровень оптического сигнала находится в зоне предупреждения",
    SIGNAL_CRITICAL: "Уровень сигнала хотя бы одной линии вне допустимого диапазона",
    SIGNAL_UNAVAILABLE: "Трансивер сообщил об отсутствии оптического сигнала",
    DEVICE_UNREACHABLE: "Устройство недоступно по SSH или истёк таймаут подключения",
    SSH_AUTH_FAILED: "Ошибка SSH-аутентификации",
    COMMAND_FAILED: "Команда сбора данных завершилась ошибкой",
    PARSER_FAILED: "Полученный вывод не удалось корректно разобрать",
    UNSUPPORTED_VENDOR: "Вендор/CLI-family не определён или пока не поддерживается",
    NEIGHBOR_ON_OTHER_PORT: "На порту нет соседа, а ожидаемый сосед виден на другом порту (см. hint)",
    LOCAL_DEVICE_NOT_POLLED: (
        "Локальное устройство не опрошено: его нет среди успешно опрошенных "
        "(недоступно, ошибка или IP не указан в списке)"
    ),
}

def comment_for(code):
    return RU_COMMENTS.get(code, f"Неизвестный код: {code}")

def explain_codes(value):
    """Translate a semicolon-separated reason_code string for Excel/UI."""
    if value is None:
        return RU_COMMENTS[OK]
    codes = [item.strip() for item in str(value).split(";") if item.strip()]
    if not codes:
        codes = [OK]
    return "; ".join(comment_for(code) for code in codes)


# Короткий текст для колонки status в Excel. Порядок вывода — ORDER.
STATUS_LABELS = {
    OK: "OK",
    SSH_AUTH_FAILED: "Ошибка авторизации SSH",
    DEVICE_UNREACHABLE: "Устройство недоступно",
    UNSUPPORTED_VENDOR: "Вендор не поддерживается",
    COMMAND_FAILED: "Ошибка команды на устройстве",
    PARSER_FAILED: "Ошибка разбора вывода",
    LOCAL_DEVICE_NOT_POLLED: "Устройство не опрошено",
    NEIGHBOR_ON_OTHER_PORT: "Сосед найден на другом порту",
    LLDP_MISSING: "Нет LLDP-соседа",
    WRONG_REMOTE_HOST_AND_PORT: "Другой хост и порт",
    WRONG_REMOTE_HOST: "Другой хост",
    WRONG_REMOTE_PORT: "Другой порт",
    LOCAL_INTERFACE_DOWN: "Порт не в Up",
    SIGNAL_CRITICAL: "Сигнал вне нормы",
    SIGNAL_WARNING: "Сигнал на границе нормы",
    SIGNAL_UNAVAILABLE: "Нет сигнала",
}


def split_codes(value):
    return [item.strip() for item in str(value or "").split(";") if item.strip()]


def status_text(value):
    """'LLDP_MISSING;SIGNAL_UNAVAILABLE' -> 'Нет LLDP-соседа; Нет сигнала'."""
    codes = split_codes(value) or [OK]
    return "; ".join(STATUS_LABELS.get(code, code) for code in codes)
