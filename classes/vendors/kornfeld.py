"""YADRO Kornfeld (Kornfeld OS на базе SONiC, CLI Klish).

Команды и форматы — по выводу Kornfeld D1156, OS 1.8.0 (tests/fixtures/kornfeld_d1156).
hostname — из «show running-configuration | grep hostname», запасной вариант — приглашение CLI.

Имена портов — SONiC: Ethernet0/1/..., у 100G-портов номер идёт с шагом 4
(Ethernet49, 53, 57...), поэтому номер Ethernet НЕ равен номеру порта на
панели. В com_table нужно указывать имя как в CLI (Ethernet53), правило
portN == EthernetN намеренно не вводится.
"""
import re

from classes.vendors.base import BaseVendorDriver, hostname_from_config_or_prompt


class KornfeldDriver(BaseVendorDriver):
    vendor_id = "kornfeld"
    display_name = "Kornfeld"
    detection_probes = (("show version", ("Kornfeld", "YADRO", "Yadro")),)
    pre_commands = ("terminal length 0",)
    hostname_prompt_fallback = True
    commands = {
        # «hostname MC-LAG-SW-1» -> MC-LAG-SW-1
        "hostname": "show running-configuration | grep hostname",
        "lldp": "show lldp neighbor",
        "signal": "show int transceiver dom",
        "status": "show interface status | grep Eth|Mana",
    }

    _INTERFACE = re.compile(r"^\s*Interface:\s*([^,\s]+)", re.IGNORECASE)
    _FIELD = re.compile(r"^\s*(SysName|PortID|PortDescr|ChassisID):\s*(.*?)\s*$")
    _MAC = re.compile(r"^(?:mac\s+)?([0-9a-f]{2}[:-]){5}[0-9a-f]{2}$", re.IGNORECASE)
    _PORT_HEADER = re.compile(r"^(Ethernet\d+|Management\d+|eth\d+)\s*$")
    _POWER = re.compile(r"^\s*(rx|tx) power(?: lane (\d+))? \(dBm\)\s+(\S+)", re.IGNORECASE)
    _STATUS = re.compile(r"^(Ethernet\d+|Management\d+)\s+(\S+)\s+(\S+)")

    def parse_hostname(self, hostname_output: str) -> str | None:
        return hostname_from_config_or_prompt(hostname_output)

    def parse_lldp(self, hostname_output: str, lldp_output: str) -> list[dict]:
        """Блоки lldpd: Interface → SysName → PortID / PortDescr.

        Если PortID — MAC-адрес (так часто отвечают серверы), удалённым портом
        считается PortDescr.
        """
        local_host = self.parse_hostname(hostname_output)
        if not local_host:
            return []
        parsed, current = [], None

        def flush():
            if not current:
                return
            remote_port = current.get("PortID", "")
            if (not remote_port or self._MAC.match(remote_port)) and current.get("PortDescr"):
                remote_port = current["PortDescr"]
            if current.get("local_port") and current.get("SysName") and remote_port:
                parsed.append({"local_host": local_host, "local_port": current["local_port"],
                               "remote_host": current["SysName"], "remote_port": remote_port})

        for line in (lldp_output or "").splitlines():
            interface = self._INTERFACE.match(line)
            if interface:
                flush()
                current = {"local_port": interface.group(1)}
                continue
            field = self._FIELD.match(line)
            if field and current is not None and field.group(1) not in current:
                current[field.group(1)] = field.group(2)
        flush()
        return parsed

    def parse_signal(self, hostname_output: str, signal_output: str) -> list[dict]:
        """«rx/tx power lane N (dBm)» по каждому порту; NOT-PRESENT и DAC без DDM пропускаются."""
        local_host = self.parse_hostname(hostname_output)
        if not local_host:
            return []
        ports: dict[str, dict[str, dict[int, str]]] = {}
        port = None
        for line in (signal_output or "").splitlines():
            header = self._PORT_HEADER.match(line.strip())
            if header:
                port = header.group(1)
                continue
            power = self._POWER.match(line)
            if power and port:
                lane = int(power.group(2) or 1)
                ports.setdefault(port, {"TX": {}, "RX": {}})[power.group(1).upper()][lane] = power.group(3)
        result = []
        for name, values in ports.items():
            tx = [values["TX"][k] for k in sorted(values["TX"])]
            rx = [values["RX"][k] for k in sorted(values["RX"])]
            result.append({"local_host": local_host, "local_port": name,
                           "TX": ", ".join(tx) or None, "RX": ", ".join(rx) or None})
        return result

    def parse_interface_status(self, status_output: str) -> list[dict]:
        """Name  Admin  Oper ... → статус = Oper (up/down)."""
        parsed = []
        for line in (status_output or "").splitlines():
            match = self._STATUS.match(line.strip())
            if match:
                parsed.append({"interface": match.group(1), "status": match.group(3)})
        return parsed
