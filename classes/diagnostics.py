"""Optional raw CLI diagnostics for SWCHECK runs."""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from threading import Lock


def _safe(value: str) -> str:
    value = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(value or "").strip())
    return value.strip("_")[:80] or "unknown"


class DebugRecorder:
    def __init__(self, run_dir: str | Path):
        self.run_dir = Path(run_dir).resolve()
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self._lock = Lock()

    @classmethod
    def create_for_input(cls, input_file: str | Path):
        base = Path(input_file).resolve().parent / "swcheck_debug"
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        candidate = base / stamp
        index = 2
        while candidate.exists():
            candidate = base / f"{stamp}_{index}"
            index += 1
        return cls(candidate)

    def write_run_metadata(self, **data):
        with self._lock:
            (self.run_dir / "run.json").write_text(
                json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
            )

    def record(self, ip: str, phase: str, command: str, output: str):
        device_dir = self.run_dir / _safe(ip)
        device_dir.mkdir(parents=True, exist_ok=True)
        name = f"{_safe(phase)}__{_safe(command)}.txt"
        body = f"COMMAND: {command}\nPHASE: {phase}\n\n{output or ''}"
        with self._lock:
            (device_dir / name).write_text(body, encoding="utf-8", errors="replace")

    def error(self, ip: str, phase: str, detail: str):
        device_dir = self.run_dir / _safe(ip)
        device_dir.mkdir(parents=True, exist_ok=True)
        with self._lock:
            path = device_dir / "errors.txt"
            with path.open("a", encoding="utf-8") as fh:
                fh.write(f"[{phase}] {detail}\n")
