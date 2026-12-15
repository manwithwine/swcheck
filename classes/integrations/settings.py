from __future__ import annotations
import json
from app_paths import INTEGRATIONS_FILE

DEFAULTS = {
    "netbox": {"enabled": False, "url": "", "token": ""},
    "gitlab": {
        "enabled": False,
        "url": "",
        "project_id": "",
        "token": "",
        "auto_publish": False,
        "create_issue": True,
    },
}


def load_integrations():
    data = json.loads(json.dumps(DEFAULTS))
    try:
        saved = json.loads(INTEGRATIONS_FILE.read_text(encoding="utf-8"))
        for section in data:
            if isinstance(saved.get(section), dict):
                data[section].update(saved[section])
    except Exception:
        pass
    return data


def save_integrations(data):
    INTEGRATIONS_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
