"""Aquarius (AQ-N6000, AqNOS 7.x).

AQ-N3000 исторически обслуживается драйвером B4TECH (другой набор команд) —
его маркер проверяется в registry раньше, поэтому сюда попадают остальные
модели с «Aquarius» в show version.

Команды и форматы — по выводу AQ-N6000 7.7.1 (tests/fixtures/aquarius_n6000).
hostname — из «sh run | i hostname», запасной вариант — приглашение CLI.
"""
import re

from classes.vendors.base import BaseVendorDriver, hostname_from_config_or_prompt


class AquariusDriver(BaseVendorDriver):
    vendor_id = "aquarius"
    display_name = "Aquarius"
    detection_probes = (("show version", ("Aquarius",)),)
    pre_commands = ("terminal length 0",)
    hostname_prompt_fallback = True
    commands = {
        # «hostname DZ-TEST-AQ-LF100-01» -> DZ-TEST-AQ-LF100-01
        "hostname": "sh run | i hostname",
        "lldp": "show lldp neighbor brief",
        "signal": "show transceiver status",
        "status": "show int status | i eth-",
    }

    # Port eth-0-49 chan 2 transceiver diagnostic information:   (QSFP, по линиям)
    # Port eth-0-1 transceiver diagnostic information:           (SFP, одна линия)
    _DIAG = re.compile(r"^\s*Port\s+(\S+)(?:\s+chan\s+(\d+))?\s+transceiver diagnostic information:", re.IGNORECASE)
    _POWER = re.compile(r"^\s*(Tx|Rx)Power\(dBm\)\s+(\S+)", re.IGNORECASE)
    _STATUS = re.compile(r"^(eth-\S+)\s+(admin down|\S+)", re.IGNORECASE)

    def parse_hostname(self, hostname_output: str) -> str | None:
        return hostname_from_config_or_prompt(hostname_output)

    def parse_lldp(self, hostname_output: str, lldp_output: str) -> list[dict]:
        """Блоки «Local Port / Remote Port / System Name», разделённые строкой из «-»."""
        local_host = self.parse_hostname(hostname_output)
        if not local_host:
            return []
        parsed, current = [], {}

        def flush():
            if all(current.get(k) for k in ("local_port", "remote_host", "remote_port")):
                parsed.append({"local_host": local_host, **current})

        for line in (lldp_output or "").splitlines():
            stripped = line.strip()
            if stripped.startswith("---"):
                flush()
                current = {}
                continue
            if ":" not in stripped:
                continue
            key, value = (part.strip() for part in stripped.split(":", 1))
            if key == "Local Port":
                current["local_port"] = value
            elif key == "Remote Port":
                current["remote_port"] = value
            elif key == "System Name":
                current["remote_host"] = value
        flush()
        return parsed

    def parse_signal(self, hostname_output: str, signal_output: str) -> list[dict]:
        """TX/RX по каждой линии (chan 1..4) из таблиц диагностики."""
        local_host = self.parse_hostname(hostname_output)
        if not local_host:
            return []
        ports: dict[str, dict[str, dict[int, str]]] = {}
        port = lane = None
        for line in (signal_output or "").splitlines():
            header = self._DIAG.match(line)
            if header:
                port, lane = header.group(1), int(header.group(2) or 1)
                ports.setdefault(port, {"TX": {}, "RX": {}})
                continue
            power = self._POWER.match(line)
            if power and port:
                ports[port][power.group(1).upper()][lane] = power.group(2)
        result = []
        for name, values in ports.items():
            tx = [values["TX"][k] for k in sorted(values["TX"])]
            rx = [values["RX"][k] for k in sorted(values["RX"])]
            if tx or rx:
                result.append({"local_host": local_host, "local_port": name,
                               "TX": ", ".join(tx) or None, "RX": ", ".join(rx) or None})
        return result

    def parse_interface_status(self, status_output: str) -> list[dict]:
        """eth-0-49  up  full ... | eth-0-1  admin down  auto ..."""
        parsed = []
        for line in (status_output or "").splitlines():
            match = self._STATUS.match(line.strip())
            if match:
                parsed.append({"interface": match.group(1), "status": match.group(2)})
        return parsed
