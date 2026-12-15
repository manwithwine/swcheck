from __future__ import annotations

import importlib
import pkgutil
from functools import lru_cache

from classes.vendors.base import BaseVendorDriver

# Keep the proven legacy detection order. These probes are intentionally
# transport-level and are NOT vendor collection commands.
LEGACY_DETECTION_COMMANDS = (
    "show version",
    "show ver | i BCOM",
    "dis version | i HUAWEI",
)


@lru_cache(maxsize=1)
def driver_classes() -> list[type[BaseVendorDriver]]:
    """Auto-discover vendor modules.

    A new vendor still lives in one module under classes/vendors/. Registry
    editing is not required. Detection commands declared by new drivers are
    appended after the proven legacy probes.
    """
    package = importlib.import_module("classes.vendors")
    for module in pkgutil.iter_modules(package.__path__):
        if module.name in {"base", "registry"} or module.name.startswith("_"):
            continue
        importlib.import_module(f"classes.vendors.{module.name}")

    found = []
    for cls in BaseVendorDriver.__subclasses__():
        if cls.vendor_id != "unknown":
            found.append(cls)
    return sorted(found, key=lambda cls: cls.vendor_id)


def get_driver(vendor_id: str) -> BaseVendorDriver | None:
    for cls in driver_classes():
        if (
            cls.vendor_id.lower() == str(vendor_id).lower()
            or cls.display_name.lower() == str(vendor_id).lower()
        ):
            return cls()
    return None


def _probe_commands(classes: list[type[BaseVendorDriver]]) -> list[str]:
    """Legacy probes first, then any extra probe needed by future drivers."""
    commands = list(LEGACY_DETECTION_COMMANDS)
    for cls in classes:
        for command, _markers in cls.detection_probes:
            if command not in commands:
                commands.append(command)
    return commands


def _meaningful_detection_output(command: str, output: str) -> str:
    """Remove obvious command echo/error noise before marker matching.

    This is defensive only. Detection uses Netmiko send_command(), matching
    the old working implementation, so command echo normally isn't returned.
    """
    useful = []
    command_l = command.strip().lower()
    for source_line in (output or "").splitlines():
        line = source_line.strip()
        lower = line.lower()
        if not line:
            continue
        # Prompt+echo: <host>show ver | i BCOM or host#show version
        if command_l and lower.endswith(command_l):
            continue
        if lower.startswith("error:") or "unrecognized command" in lower:
            continue
        if line == "^":
            continue
        useful.append(source_line)
    return "\n".join(useful)


def detect_driver(device, debug=None) -> BaseVendorDriver | None:
    """Detect CLI family before selecting a vendor driver.

    Important compatibility rule:
      * detection commands ALWAYS use connection.send_command(), even when
        they contain a pipe. This is exactly how the original working
        Device.detect_vendor() behaved.
      * vendor pre_commands are executed later by driver.collect() and are
        therefore the first commands of the data-collection phase.
    """
    classes = driver_classes()

    for command in _probe_commands(classes):
        try:
            output = device.send_detection_command(command)
            if debug:
                debug.record(device.ip, "detection", command, output)
        except Exception as exc:
            if debug:
                debug.error(device.ip, "detection", f"{command}: {exc}")
            continue

        meaningful = _meaningful_detection_output(command, output)

        # Keep legacy marker behaviour and avoid false positives from image
        # filenames. B4TECH show version may contain a lowercase image path
        # such as bcom-cs-2100-...bin, which is not a B4COM marker.
        if "Huawei" in meaningful or "HUAWEI" in meaningful:
            return get_driver("huawei")
        if "Cisco" in meaningful or "CISCO" in meaningful:
            return get_driver("cisco")
        if "B4TECH" in meaningful or "AQ-N3000" in meaningful:
            return get_driver("b4tech")
        if "BCOM" in meaningful:
            return get_driver("b4com")

        # Future driver-specific detection stays plugin-driven.
        for cls in classes:
            candidate = cls()
            if candidate.matches_detection(command, meaningful):
                return candidate

    return None
