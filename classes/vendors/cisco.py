import re
from classes.vendors.base import BaseVendorDriver


class CiscoDriver(BaseVendorDriver):
    vendor_id = "cisco"
    display_name = "Cisco"
    detection_probes = (("show version", ("Cisco",)),)
    pre_commands = ("terminal length 0",)
    commands = {
        "hostname": "show hostname",
        "lldp": "show lldp neighbors",
        "signal": "show interface transceiver details",
        "status": "sh int brief | i Eth",
    }

    @staticmethod
    def _hostname(raw: str) -> str | None:
        for line in raw.splitlines():
            value = line.strip()
            if value and not value.lower().startswith("command:"):
                return value.split()[0]
        return None

    # Позиции колонок NX-OS по умолчанию; при наличии заголовка берутся из него.
    _DEFAULT_COLUMNS = {"local": 21, "hold": 37, "port": 60}
    _SKIP_PREFIXES = ("capability codes", "(r)", "(w)", "total entries", "device id")

    @classmethod
    def _columns_from_header(cls, line: str) -> dict | None:
        lower = line.lower()
        positions = {
            "local": lower.find("local intf"),
            "hold": lower.find("hold-time"),
            "port": lower.find("port id"),
        }
        return positions if all(pos > 0 for pos in positions.values()) else None

    def parse_lldp(self, hostname_output: str, lldp_output: str) -> list[dict]:
        """Табличный 'show lldp neighbors' NX-OS/IOS.

        Учитывает:
          * служебную шапку 'Capability codes' (раньше давала мусорную связь);
          * перенос длинного Device ID на отдельную строку — частый случай для
            серверов с FQDN (раньше такая связь терялась -> LLDP_MISSING).
        """
        local_host = self._hostname(hostname_output)
        if not local_host:
            return []
        columns = dict(self._DEFAULT_COLUMNS)
        parsed, pending_device = [], None

        for source_line in (lldp_output or "").splitlines():
            line = source_line.rstrip()
            stripped = line.strip()
            if not stripped:
                continue
            lower = stripped.lower()
            if lower.startswith("device id"):
                columns = self._columns_from_header(line) or columns
                continue
            if lower.startswith(self._SKIP_PREFIXES):
                continue

            # Перенесённый Device ID: одно слово с начала строки, без колонок.
            if not line.startswith(" ") and len(stripped.split()) == 1:
                pending_device = stripped
                continue

            if line.startswith(" ") and pending_device:
                remote_host, pending_device = pending_device, None
            else:
                remote_host = line[:columns["local"]].strip()
                pending_device = None

            local_port = line[columns["local"]:columns["hold"]].strip()
            remote_port = line[columns["port"]:].strip()
            if local_port and remote_host and remote_port:
                parsed.append({
                    "local_host": local_host,
                    "local_port": local_port,
                    "remote_host": remote_host,
                    "remote_port": remote_port,
                })
        return parsed

    _DOM_PORT = re.compile(r"^Eth(?:ernet)?\d+(?:/\d+)+(?:\s*[:(].*)?$", re.IGNORECASE)
    _DOM_LANE = re.compile(r"^(?:Lane|Channel)(?:\s+Number)?\s*:?\s*(\d+)\b", re.IGNORECASE)
    _DOM_POWER = re.compile(r"^(Tx|Rx)\s+Power\s+([+-]?\d+(?:\.\d+)?)\s+dBm\b", re.IGNORECASE)

    def parse_signal(self, hostname_output: str, signal_output: str) -> list[dict]:
        hostname = self._hostname(hostname_output)
        if not hostname:
            return []

        ports = {}
        interface = None
        lane = 0
        for line in (signal_output or "").splitlines():
            text = line.strip()
            if self._DOM_PORT.fullmatch(text):
                interface = re.match(r"Eth(?:ernet)?\d+(?:/\d+)+", text, re.IGNORECASE)[0]
                lane = 0
            elif interface and (match := self._DOM_LANE.match(text)):
                lane = int(match[1])
                ports.setdefault(interface, {}).setdefault(lane, {})
            elif interface and (match := self._DOM_POWER.match(text)):
                ports.setdefault(interface, {}).setdefault(lane, {})[match[1].upper()] = match[2]

        return [
            {
                "local_host": hostname,
                "local_port": interface,
                "TX": ",".join(lanes[lane].get("TX", "-") for lane in sorted(lanes)),
                "RX": ",".join(lanes[lane].get("RX", "-") for lane in sorted(lanes)),
            }
            for interface, lanes in ports.items()
            if any(lanes.values())
        ]

    # Eth1/1   1   eth  trunk  down   Link not connected   auto(D) 1
    _STATUS = re.compile(r"^(Eth\S+)\s+\S+\s+\S+\s+\S+\s+(up|down)\b\s*(.*?)\s{2,}\S", re.IGNORECASE)

    def parse_interface_status(self, status_output: str) -> list[dict]:
        """NX-OS «show interface brief»: Status; для down — с причиной из колонки Reason."""
        parsed = []
        for line in (status_output or "").splitlines():
            match = self._STATUS.match(line.strip())
            if not match:
                continue
            interface, status, reason = match.groups()
            status = status.lower()
            if status == "down" and reason.lower() == "administratively down":
                status = "admin down"
            elif status == "down" and reason and reason.lower() != "none":
                status = f"down ({reason})"
            parsed.append({"interface": interface, "status": status})
        return parsed
