from __future__ import annotations

import json
import re
import shutil
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from app_paths import WORKSPACES_DIR
from classes.i18n import tr
from classes.project_context import slugify as _slugify


def slugify(value: str) -> str:
    return _slugify(value, default="object")


@dataclass
class Workspace:
    key: str
    name: str
    path: Path

    @property
    def metadata_path(self) -> Path:
        return self.path / "workspace.json"

    @property
    def source_dir(self) -> Path:
        return self.path / "source"

    @property
    def source_table(self) -> Path:
        return self.source_dir / "com_table.xlsx"

    @property
    def ips_file(self) -> Path:
        return self.path / "ips.txt"

    @property
    def runs_dir(self) -> Path:
        return self.path / "runs"

    def load_meta(self) -> dict:
        try:
            return json.loads(self.metadata_path.read_text(encoding="utf-8"))
        except Exception:
            return {"name": self.name, "key": self.key}

    def save_meta(self, data: dict) -> None:
        data = dict(data)
        data.setdefault("name", self.name)
        data.setdefault("key", self.key)
        self.metadata_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def set_source_table(self, source: str | Path) -> Path:
        source = Path(source).expanduser().resolve()
        self.source_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, self.source_table)
        meta = self.load_meta()
        meta["source_original"] = str(source)
        meta["source_updated_at"] = datetime.now(timezone.utc).isoformat()
        self.save_meta(meta)
        return self.source_table

    def read_ips(self) -> list[str]:
        try:
            return [x.strip() for x in self.ips_file.read_text(encoding="utf-8").splitlines() if x.strip()]
        except Exception:
            return []

    def write_ips(self, ips: list[str]) -> None:
        self.ips_file.write_text("\n".join(ips), encoding="utf-8")

    def runs(self) -> list[dict]:
        items = []
        if not self.runs_dir.exists():
            return items
        for run_dir in sorted(self.runs_dir.glob("run-*"), reverse=True):
            manifest = run_dir / "run.json"
            try:
                data = json.loads(manifest.read_text(encoding="utf-8"))
            except Exception:
                data = {"run_id": run_dir.name}
            data["path"] = str(run_dir)
            result = run_dir / "com_result.xlsx"
            if result.exists():
                data["result_file"] = str(result)
            items.append(data)
        return items

    def latest_run(self) -> dict | None:
        runs = self.runs()
        return runs[0] if runs else None

    def latest_completed_run(self) -> dict | None:
        """Последний run с готовым результатом (failed/running пропускаются)."""
        for run in self.runs():
            if run.get("status") == "completed" and run.get("result_file"):
                return run
        return None

    def create_run(self, *, retry: bool, parent_run_id: str | None = None) -> tuple[str, Path]:
        self.runs_dir.mkdir(parents=True, exist_ok=True)
        existing = []
        for p in self.runs_dir.glob("run-*"):
            try:
                existing.append(int(p.name.split("-", 1)[1]))
            except Exception:
                pass
        number = (max(existing) if existing else 0) + 1
        run_id = f"run-{number:04d}"
        run_dir = self.runs_dir / run_id
        run_dir.mkdir(parents=True, exist_ok=False)
        data = {
            "schema": 1,
            "run_id": run_id,
            "object": {"name": self.name, "key": self.key},
            "created_at": datetime.now(timezone.utc).isoformat(),
            "retry": bool(retry),
            "parent_run_id": parent_run_id,
            "status": "running",
        }
        (run_dir / "run.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return run_id, run_dir

    def fail_run(self, run_id: str, detail: str = "") -> None:
        run_dir = self.runs_dir / run_id
        manifest_path = run_dir / "run.json"
        if not manifest_path.exists(): return
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        data["status"] = "failed"
        if detail: data["error"] = detail[-2000:]
        manifest_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def finalize_run(self, run_id: str, *, result_file: str | Path, checked: int, skipped: int, debug_dir: str | None = None) -> dict:
        run_dir = self.runs_dir / run_id
        manifest_path = run_dir / "run.json"
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        data.update({"status": "completed", "checked": checked, "skipped": skipped, "result_file": "com_result.xlsx"})
        if debug_dir:
            data["debug_dir"] = str(debug_dir)
        try:
            from classes.result_io import summarize
            data["summary"] = summarize(result_file)
        except Exception as exc:  # сводка не должна ломать сохранение run
            data["summary"] = {}
            data["summary_error"] = str(exc)
        manifest_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return data


class WorkspaceManager:
    def __init__(self, root: str | Path = WORKSPACES_DIR):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def list(self) -> list[Workspace]:
        result = []
        for path in sorted(self.root.iterdir() if self.root.exists() else []):
            if not path.is_dir() or not (path / "workspace.json").exists():
                continue
            try:
                meta = json.loads((path / "workspace.json").read_text(encoding="utf-8"))
                result.append(Workspace(meta.get("key", path.name), meta.get("name", path.name), path))
            except Exception:
                continue
        return result

    def get(self, key: str) -> Workspace | None:
        if not key or Path(key).name != key:
            return None
        path = self.root / key
        meta_path = path / "workspace.json"
        if not meta_path.exists():
            return None
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        return Workspace(meta.get("key", key), meta.get("name", key), path)

    def create(self, name: str, *, table: str | Path | None = None, ips: list[str] | None = None) -> Workspace:
        key = slugify(name)
        path = self.root / key
        if path.exists():
            raise FileExistsError(tr("Объект '{name}' уже существует").format(name=name))
        path.mkdir(parents=True)
        ws = Workspace(key=key, name=name.strip(), path=path)
        ws.source_dir.mkdir(parents=True, exist_ok=True)
        ws.runs_dir.mkdir(parents=True, exist_ok=True)
        ws.save_meta({"name": ws.name, "key": ws.key, "created_at": datetime.now(timezone.utc).isoformat()})
        ws.write_ips(ips or [])
        if table:
            ws.set_source_table(table)
        return ws
