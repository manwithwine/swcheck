"""Writable data paths and bundled resource paths for SWCHECK."""
from pathlib import Path
import os
import sys


def source_dir() -> Path:
    return Path(__file__).resolve().parent


def application_dir() -> Path:
    """Writable SWCHECK data directory.

    Source/PyCharm keeps the historical project-local behavior. Frozen builds
    use an OS user-data directory unless SWCHECK_HOME is explicitly set.
    """
    override = os.getenv("SWCHECK_HOME", "").strip()
    if override:
        path = Path(override).expanduser().resolve()
    elif not getattr(sys, "frozen", False):
        path = source_dir()
    elif sys.platform.startswith("win"):
        base = Path(os.getenv("LOCALAPPDATA") or Path.home())
        path = base / "SWCHECK"
    else:
        base = Path(os.getenv("XDG_DATA_HOME") or (Path.home() / ".local" / "share"))
        path = base / "SWCHECK"
    path.mkdir(parents=True, exist_ok=True)
    return path


def resource_path(relative_name: str) -> Path:
    """Path to bundled/static resource (PyInstaller-safe)."""
    base = Path(getattr(sys, "_MEIPASS", source_dir()))
    return base / relative_name


APP_DIR = application_dir()
CONFIG_FILE = APP_DIR / "swcheck_config.json"
IP_FILE = APP_DIR / "ip.txt"
ENV_FILE = APP_DIR / ".env"
INTEGRATIONS_FILE = APP_DIR / "integrations.json"
WORKSPACES_DIR = APP_DIR / "projects"
