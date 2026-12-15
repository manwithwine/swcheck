import re
from classes.vendors.base import BaseVendorDriver


class HuaweiDriver(BaseVendorDriver):
    vendor_id = "huawei"
    display_name = "Huawei"
    detection_probes = (("dis version | i HUAWEI", ("HUAWEI", "Huawei")),)
    pre_commands = ("screen-length 0 temporary",)
    commands = {
        "hostname": "display sysname",
        "lldp": "display lldp neighbor brief",
        "signal": "display interface transceiver brief",
        "status": "display interface brief",
    }

    @staticmethod
    def _clean_common(output: str) -> str:
        return (output or "").replace(
            "Info: The configuration takes effect on the current user terminal interface only.", ""
        )

    def clean_raw(self, command_role: str, output: str) -> str:
        output = self._clean_common(output)
        if command_role == "hostname":
            return output.replace("Command: display sysname", "").strip()
        if command_role == "lldp":
            output = output.replace("Command: display lldp neighbor brief", "")
            lines = [line for line in output.splitlines()
                     if not (line.strip().startswith("Local") or "--" in line)]
            return "\n".join(lines).strip()
        # Signal is intentionally kept close to raw output; the parser below
        # implements the previously working Huawei cleanup/parser behavior.
        return output.strip()

    @staticmethod
    def _hostname(raw: str) -> str | None:
        for line in (raw or "").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith(("Command:", "Info:")):
                continue
            return stripped.split()[0]
        return None

    def parse_hostname(self, hostname_output: str) -> str | None:
        return self._hostname(hostname_output)

    def parse_lldp(self, hostname_output: str, lldp_output: str) -> list[dict]:
        # Preserve the old fixed-width Huawei parser that was already used in production.
        local_host = self._hostname(hostname_output)
        parsed = []
        for line in lldp_output.splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            local_port = stripped[0:24].strip()
            remote_port = stripped[35:65].strip()
            remote_host = stripped[65:].strip()
            if local_host and local_port and remote_host and remote_port:
                parsed.append({
                    "local_host": local_host,
                    "local_port": local_port,
                    "remote_host": remote_host,
                    "remote_port": remote_port,
                })
        return parsed

    _BLOCK_HEADER = re.compile(r"^\s*(\S+)\s+transceiver diagnostic information:", re.IGNORECASE)
    _NUMBER = re.compile(r"[-+]?\d+(?:\.\d+)?")

    @classmethod
    def _lane_values(cls, text: str) -> list[str]:
        """'-0.77|-0.67  (Lane0|Lane1)' -> ['-0.77', '-0.67']."""
        text = re.sub(r"\([^)]*\)", " ", text)  # убрать (Lane0|Lane1)
        return [value.lstrip("+") for value in cls._NUMBER.findall(text)]

    def parse_signal(self, hostname_output: str, signal_output: str) -> list[dict]:
        """Разбор блоков 'X transceiver diagnostic information'.

        Для многолинейных модулей (40G/100G) Huawei печатает значения в
        несколько строк: 'Lane0|Lane1' и строкой ниже 'Lane2|Lane3'.
        Старый парсер брал только первую строку, а статус — только Lane0,
        поэтому мёртвая линия 2/3 давала GOOD. Теперь собираются все линии.
        """
        local_host = self._hostname(hostname_output)
        if not local_host:
            return []

        parsed, current, field = [], None, None

        def flush():
            if current and (current["TX"] or current["RX"]):
                parsed.append({
                    "local_host": local_host,
                    "local_port": current["port"],
                    "TX": ", ".join(current["TX"]) or None,
                    "RX": ", ".join(current["RX"]) or None,
                })

        for source_line in (signal_output or "").splitlines():
            header = self._BLOCK_HEADER.match(source_line)
            if header:
                flush()
                current, field = {"port": header.group(1), "TX": [], "RX": []}, None
                continue
            if current is None:
                continue
            line = source_line.strip()
            if ":" in line:
                label, value = line.split(":", 1)
                label = label.lower()
                if label.startswith("current rx power"):
                    field = "RX"
                elif label.startswith("current tx power"):
                    field = "TX"
                else:
                    field = None
                    continue
                current[field].extend(self._lane_values(value))
            elif field and line and not re.fullmatch(r"-{3,}", line):
                # Продолжение многолинейного значения: '0.24|0.09 (Lane2|Lane3)'
                current[field].extend(self._lane_values(line))
            else:
                field = None
        flush()
        return parsed

    # 100GE1/0/1   up   up   0.01% ...   |   100GE1/0/32   *down   down   0% ...
    _STATUS = re.compile(r"^(\S+)\s+([*^]?(?:up|down))\s+(\S+)", re.IGNORECASE)

    def parse_interface_status(self, status_output: str) -> list[dict]:
        """Статус = колонка Protocol («up(s)» -> «up»); PHY «*down» -> «admin down»."""
        parsed = []
        for line in (status_output or "").splitlines():
            match = self._STATUS.match(line.strip())
            if not match:
                continue
            interface, phy, protocol = match.groups()
            protocol = re.sub(r"\(.*\)$", "", protocol).lower()
            if protocol not in ("up", "down"):
                continue
            if protocol == "up":
                status = "up"
            elif phy.startswith("*"):
                status = "admin down"
            else:
                status = "down"
            parsed.append({"interface": interface, "status": status})
        return parsed
