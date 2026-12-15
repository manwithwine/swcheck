from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


class VendorCommandError(RuntimeError):
    def __init__(self, role, command, original, hostname=None):
        super().__init__(f"{role}: {command}: {original}")
        self.role = role
        self.command = command
        self.original = original
        self.hostname = hostname


class VendorParserError(RuntimeError):
    def __init__(self, role, original, hostname=None):
        super().__init__(f"{role}: {original}")
        self.role = role
        self.original = original
        self.hostname = hostname


# Типовые ответы CLI на неподдерживаемую/ошибочную команду. Без этой проверки
# "% Invalid input detected" считался нормальным выводом: устройство попадало в
# checked, hostname становился "^", а все его связи уходили в LLDP_MISSING.
CLI_ERROR_PATTERN = re.compile(
    r"^\s*(?:"
    r"%\s*(?:invalid|unknown|incomplete|ambiguous|unrecognized|bad|error)\b"
    r"|error:\s*(?:unrecognized|wrong parameter|incomplete|too many|unknown)"
    r"|invalid input detected"
    r"|unrecognized command"
    r")",
    re.IGNORECASE | re.MULTILINE,
)

# Специальная «команда»: взять hostname из приглашения CLI (SW-1#). Используется
# как запасной вариант (hostname_prompt_fallback) или как основная команда для
# платформ без hostname в конфиге. Выполняется через Netmiko find_prompt().
PROMPT_COMMAND = "<prompt>"

# Без этих данных проверка устройства не имеет смысла: ошибка = COMMAND_FAILED.
REQUIRED_ROLES = frozenset({"hostname", "lldp"})


def cli_error_line(output: str) -> str | None:
    """Первая строка с ошибкой CLI или None."""
    match = CLI_ERROR_PATTERN.search(output or "")
    if not match:
        return None
    start = output.rfind("\n", 0, match.start()) + 1
    end = output.find("\n", match.start())
    return output[start:end if end != -1 else None].strip()


@dataclass
class DeviceSnapshot:
    ip_address: str
    vendor: str
    hostname: str | None = None
    lldp: list[dict[str, Any]] = field(default_factory=list)
    signals: list[dict[str, Any]] = field(default_factory=list)
    interfaces: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


class BaseVendorDriver(ABC):
    vendor_id = "unknown"
    display_name = "Unknown"
    detection_probes: tuple[tuple[str, tuple[str, ...]], ...] = ()
    pre_commands: tuple[str, ...] = ()
    # Если команда hostname ничего не дала — взять имя из приглашения CLI.
    hostname_prompt_fallback = False
    commands: dict[str, str] = {}

    def matches_detection(self, command: str, output: str) -> bool:
        output_lower = (output or "").lower()
        for probe_command, markers in self.detection_probes:
            if command == probe_command and any(marker.lower() in output_lower for marker in markers):
                return True
        return False

    def clean_raw(self, command_role: str, output: str) -> str:
        return output or ""

    def prepare_session(self, device, debug=None) -> list[str]:
        warnings = []
        for command in self.pre_commands:
            try:
                output = device.send_command(command)
                if debug:
                    debug.record(device.ip, "pre", command, output)
            except Exception as exc:
                if debug:
                    debug.error(device.ip, "pre", f"{command}: {exc}")
                raise VendorCommandError("pre", command, exc) from exc
            error_line = cli_error_line(output)
            if error_line:
                warnings.append(f"pre: {command}: {error_line}")
                if debug:
                    debug.error(device.ip, "pre", f"{command}: {error_line}")
        return warnings

    def collect(self, device, debug=None, on_command=None) -> DeviceSnapshot:
        """on_command(role, command) вызывается перед каждой командой сбора —
        для живого прогресса в GUI. Не влияет на результат."""
        warnings = self.prepare_session(device, debug=debug) or []
        raw: dict[str, str] = {}
        hostname = None

        for role, command in self.commands.items():
            if on_command:
                on_command(role, command)
            try:
                if command == PROMPT_COMMAND:
                    output = device.find_prompt()
                else:
                    output = device.send_command(command)
                if debug:
                    debug.record(device.ip, role, command, output)
                raw[role] = self.clean_raw(role, output)
            except Exception as exc:
                if debug:
                    debug.error(device.ip, role, f"{command}: {exc}")
                raise VendorCommandError(role, command, exc, hostname=hostname) from exc

            error_line = cli_error_line(output)
            if error_line:
                if debug:
                    debug.error(device.ip, role, f"{command}: {error_line}")
                if role in REQUIRED_ROLES:
                    raise VendorCommandError(role, command, error_line, hostname=hostname)
                # Сигнал/статус портов опциональны: устройство проверяется
                # дальше, а причина видна на листе Devices.
                warnings.append(f"{role}: {command}: {error_line}")
                raw[role] = ""
                continue

            if role == "hostname":
                try:
                    hostname = self.parse_hostname(raw[role])
                except Exception as exc:
                    if debug:
                        debug.error(device.ip, "parse_hostname", str(exc))
                    raise VendorParserError("hostname", exc) from exc
                if not hostname and self.hostname_prompt_fallback and command != PROMPT_COMMAND:
                    # Пустой вывод «show run | i hostname» (pipe-команды отправляются
                    # с ожиданием по времени) не должен оставить устройство без связей.
                    prompt = device.find_prompt()
                    if debug:
                        debug.record(device.ip, role, PROMPT_COMMAND, prompt)
                    hostname = self.parse_hostname(prompt)
                    if hostname:
                        raw[role] = prompt
                        warnings.append(f"hostname: «{command}» без результата, имя взято из приглашения CLI")

        try:
            lldp = self.parse_lldp(raw.get("hostname", ""), raw.get("lldp", ""))
        except Exception as exc:
            if debug:
                debug.error(device.ip, "parse_lldp", str(exc))
            raise VendorParserError("lldp", exc, hostname=hostname) from exc

        try:
            signals = self.parse_signal(raw.get("hostname", ""), raw.get("signal", ""))
        except Exception as exc:
            if debug:
                debug.error(device.ip, "parse_signal", str(exc))
            raise VendorParserError("signal", exc, hostname=hostname) from exc

        try:
            interfaces = self.parse_interface_status(raw.get("status", ""))
        except Exception as exc:
            if debug:
                debug.error(device.ip, "parse_status", str(exc))
            raise VendorParserError("status", exc, hostname=hostname) from exc

        if not hostname:
            for entry in [*lldp, *signals]:
                if entry.get("local_host"):
                    hostname = entry["local_host"]
                    break

        for entry in lldp:
            entry.setdefault("ip_address", device.ip)
        for entry in signals:
            entry.setdefault("ip_address", device.ip)

        return DeviceSnapshot(
            ip_address=device.ip,
            vendor=self.display_name,
            hostname=hostname,
            lldp=lldp,
            signals=signals,
            interfaces=interfaces,
            warnings=warnings,
        )

    def parse_hostname(self, hostname_output: str) -> str | None:
        return None

    @abstractmethod
    def parse_lldp(self, hostname_output: str, lldp_output: str) -> list[dict]:
        raise NotImplementedError

    def parse_signal(self, hostname_output: str, signal_output: str) -> list[dict]:
        return []

    def parse_interface_status(self, status_output: str) -> list[dict]:
        return []


_CONFIG_HOSTNAME = re.compile(r"^\s*hostname\s+(\S+)", re.MULTILINE)


def hostname_from_config_or_prompt(output: str) -> str | None:
    """'hostname MC-LAG-SW-1' -> 'MC-LAG-SW-1'; без такой строки — приглашение 'MC-LAG-SW-1#'."""
    match = _CONFIG_HOSTNAME.search(output or "")
    if match:
        return match.group(1)
    for line in reversed((output or "").splitlines()):
        value = line.strip()
        if value.endswith(("#", ">")) and " " not in value.rstrip("#> "):
            return value.rstrip("#> ").strip() or None
    return None
