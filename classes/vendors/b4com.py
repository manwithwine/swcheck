import re
from classes.vendors.base import BaseVendorDriver


class B4COMDriver(BaseVendorDriver):
    vendor_id = "b4com"
    display_name = "B4COM"
    detection_probes = (("show ver | i BCOM", ("BCOM",)),)
    pre_commands = ("terminal length 0",)
    commands = {
        "hostname": "show hostname",
        "lldp": "show lldp neighbors detail",
        "signal": "sh int transceiver",
        "status": "sh int brief | i xe|ce",
    }

    @staticmethod
    def _remove_service_lines(output: str) -> str:
        return "\n".join(
            line for line in (output or "").splitlines()
            if not line.strip().lower().startswith("! [execution timestamp")
        )

    def clean_raw(self, command_role: str, output: str) -> str:
        return self._remove_service_lines(output)

    @staticmethod
    def _hostname(raw: str) -> str | None:
        for line in raw.splitlines():
            value = line.strip()
            if value and not value.lower().startswith("command:"):
                return value.split()[0]
        return None

    def parse_lldp(self, hostname_output: str, lldp_output: str) -> list[dict]:
        local_host = self._hostname(hostname_output)
        parsed = []
        current = {"local_port": None, "remote_port": None, "remote_host": None, "port_id_is_mac": False}
        for line in lldp_output.splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            if stripped.startswith("Interface Name"):
                current["local_port"] = stripped.split(":", 1)[1].strip()
            elif stripped.startswith("System Name"):
                current["remote_host"] = stripped.split(":", 1)[1].strip()
            elif stripped.startswith("Port id type"):
                content = stripped.split(":", 1)[1].strip()
                if "MAC address" in content:
                    current["port_id_is_mac"] = True
                else:
                    match = re.search(r"\[(.*?)\]", content)
                    if match:
                        current["remote_port"] = match.group(1).strip()
            elif stripped.startswith("Port Description") and current["port_id_is_mac"]:
                current["remote_port"] = stripped.split(":", 1)[1].strip()
                current["port_id_is_mac"] = False

            if local_host and all(current.get(k) for k in ("local_port", "remote_host", "remote_port")):
                parsed.append({
                    "local_host": local_host,
                    "local_port": current["local_port"],
                    "remote_host": current["remote_host"],
                    "remote_port": current["remote_port"],
                })
                current = {"local_port": None, "remote_port": None, "remote_host": None, "port_id_is_mac": False}
        return parsed

    def parse_signal(self, hostname_output: str, signal_output: str) -> list[dict]:
        hostname = self._hostname(hostname_output)
        if not hostname:
            return []
        ports = {}
        columns = {}
        current_interface = None
        aliases = {"txpower": "TX", "rxpower": "RX", "txpwr": "TX", "rxpwr": "RX"}

        for line in signal_output.splitlines():
            tokens = line.replace("*", "").split()
            if not tokens:
                continue
            if tokens[0].lower() in {"intf", "interface"}:
                columns = {
                    index - len(tokens): aliases[token.lower()]
                    for index, token in enumerate(tokens)
                    if token.lower() in aliases
                }
                current_interface = None
                continue
            if not columns:
                continue

            if re.fullmatch(r"(?:ce|xe)\d+", tokens[0], re.IGNORECASE):
                current_interface = tokens[0]
            elif not current_interface or not tokens[0].isdigit():
                continue

            if len(tokens) <= -min(columns):
                continue
            for index, direction in columns.items():
                value = tokens[index]
                if re.fullmatch(r"[+-]?(?:\d+(?:\.\d+)?|\.\d+)|--?", value):
                    lanes = ports.setdefault(current_interface, {"TX": [], "RX": []})
                    lanes[direction].append(value)

        return [
            {
                "local_host": hostname,
                "local_port": interface,
                "TX": ",".join(lanes["TX"]),
                "RX": ",".join(lanes["RX"]),
            }
            for interface, lanes in ports.items()
        ]

    def parse_interface_status(self, status_output: str) -> list[dict]:
        parsed = []
        for line in status_output.splitlines():
            stripped = line.strip()
            if re.match(r"^(ce\d+|xe\d+)\s+", stripped):
                parts = re.split(r"\s+", stripped)
                if len(parts) >= 5:
                    parsed.append({"interface": parts[0], "status": parts[4]})
        return parsed
