import re
from classes.vendors.base import BaseVendorDriver


class B4TECHDriver(BaseVendorDriver):
    vendor_id = "b4tech"
    display_name = "B4TECH"
    # Aquarius AQ-N3000 uses the same CLI/parsing logic as B4TECH.
    detection_probes = (("show version", ("B4TECH", "AQ-N3000")),)
    pre_commands = ("terminal length 0",)
    commands = {
        "hostname": "show run | i hostname",
        "lldp": "show lldp neigh br",
        "signal": "sh transceiver detail",
        "status": "show int status",
    }

    @staticmethod
    def _hostname(raw: str) -> str | None:
        for line in raw.splitlines():
            stripped = line.strip()
            if stripped.startswith("hostname "):
                return stripped.replace("hostname ", "", 1).strip()
            if stripped and not stripped.lower().startswith("command:"):
                return stripped.split()[0]
        return None

    def parse_lldp(self, hostname_output: str, lldp_output: str) -> list[dict]:
        local_host = self._hostname(hostname_output)
        parsed, current = [], {}
        for line in lldp_output.splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            if "Local Port" in stripped:
                current["local_port"] = stripped.split(":", 1)[1].strip()
            elif "Remote Port" in stripped:
                current["remote_port"] = stripped.split(":", 1)[1].strip()
            elif "System Name" in stripped:
                # Домен отрезается при сравнении (canonical_host), а не здесь:
                # иначе имена вида Leaf-1.1-R10U34 схлопываются.
                current["remote_host"] = stripped.split(":", 1)[1].strip()
            if local_host and all(current.get(k) for k in ("local_port", "remote_host", "remote_port")):
                parsed.append({"local_host": local_host, **current})
                current = {}
        return parsed

    def parse_signal(self, hostname_output: str, signal_output: str) -> list[dict]:
        local_host = self._hostname(hostname_output)
        if not local_host:
            return []
        port_data, current_port = {}, None
        lines = signal_output.splitlines()
        i = 0
        while i < len(lines):
            line = lines[i].strip()
            if "Port eth-0-" in line and "transceiver info:" in line:
                parts = line.split()
                if len(parts) >= 2:
                    current_port = parts[1]
                    port_data.setdefault(current_port, {"TX": "-40.00", "RX": "-40.00"})
            elif current_port and "Optical" in line and i + 2 < len(lines) and "Transmit Power" in lines[i+1] and "(dBm)" in lines[i+2]:
                for j in range(i + 4, min(i + 15, len(lines))):
                    data = lines[j].strip()
                    if data.startswith(current_port):
                        parts = data.split()
                        if len(parts) >= 2:
                            port_data[current_port]["TX"] = parts[1].replace("--", "").replace("++", "").strip()
                        break
                    if data.startswith("---"):
                        break
            elif current_port and "Optical" in line and i + 2 < len(lines) and "Receive Power" in lines[i+1] and "(dBm)" in lines[i+2]:
                for j in range(i + 4, min(i + 15, len(lines))):
                    data = lines[j].strip()
                    if data.startswith(current_port):
                        parts = data.split()
                        if len(parts) >= 2:
                            port_data[current_port]["RX"] = parts[1].replace("--", "").replace("++", "").strip()
                        break
                    if data.startswith("---"):
                        break
            i += 1
        return [{"local_host": local_host, "local_port": port, "TX": data["TX"], "RX": data["RX"]} for port, data in port_data.items()]

    def parse_interface_status(self, status_output: str) -> list[dict]:
        parsed = []
        for line in status_output.splitlines():
            stripped = line.strip()
            if stripped.startswith("eth-0-"):
                parts = stripped.split()
                if len(parts) >= 2:
                    parsed.append({"interface": parts[0], "status": parts[1]})
        return parsed
