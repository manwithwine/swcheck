from __future__ import annotations

import hashlib
import json
import mimetypes
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib import error, parse, request

from app_paths import APP_DIR
from classes.i18n import tr
from classes.project_context import ProjectContext

STATE_FILE = APP_DIR / "gitlab_state.json"


class GitLabError(RuntimeError):
    pass


class GitLabClient:
    """Minimal GitLab API client for SWCHECK run publication."""

    def __init__(self, url: str, project_id: str, token: str):
        self.base_url = url.rstrip("/")
        self.project_id = str(project_id).strip()
        self.token = token.strip()
        if not self.base_url.startswith(("http://", "https://")):
            raise ValueError(tr("Некорректный GitLab URL"))
        if not self.project_id or not self.token:
            raise ValueError(tr("Не заполнены Project ID или token"))

    @property
    def api_base(self):
        return f"{self.base_url}/api/v4/projects/{parse.quote(self.project_id, safe='')}"

    @property
    def headers(self):
        return {"PRIVATE-TOKEN": self.token, "Accept": "application/json"}

    def _request(self, method: str, url: str, data=None, headers=None):
        merged = dict(self.headers)
        if headers:
            merged.update(headers)
        req = request.Request(url, data=data, headers=merged, method=method)
        try:
            with request.urlopen(req, timeout=15) as response:
                body = response.read()
                ctype = response.headers.get("Content-Type", "")
                if "application/json" in ctype and body:
                    return response.status, json.loads(body.decode("utf-8"))
                return response.status, body
        except error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            raise GitLabError(f"GitLab HTTP {exc.code}: {body[:500]}") from exc
        except error.URLError as exc:
            raise GitLabError(tr("GitLab недоступен: {reason}").format(reason=exc.reason)) from exc

    def get_project(self):
        return self._request("GET", self.api_base)[1]

    def upload_generic_file(self, package_name: str, package_version: str, path: str | Path):
        path = Path(path)
        endpoint = (
            f"{self.api_base}/packages/generic/"
            f"{parse.quote(package_name, safe='')}/"
            f"{parse.quote(package_version, safe='')}/"
            f"{parse.quote(path.name, safe='')}"
        )
        data = path.read_bytes()
        return self._request("PUT", endpoint, data=data, headers={"Content-Type": "application/octet-stream"})

    def list_swcheck_issues(self):
        query = parse.urlencode({"labels": "swcheck", "state": "all", "per_page": 100})
        return self._request("GET", f"{self.api_base}/issues?{query}")[1]

    def create_issue(self, title: str, description: str, labels: str = "swcheck"):
        payload = parse.urlencode({"title": title, "description": description, "labels": labels}).encode()
        return self._request("POST", f"{self.api_base}/issues", data=payload, headers={"Content-Type": "application/x-www-form-urlencoded"})[1]

    def add_issue_note(self, issue_iid: int, body: str):
        payload = parse.urlencode({"body": body}).encode()
        return self._request("POST", f"{self.api_base}/issues/{issue_iid}/notes", data=payload, headers={"Content-Type": "application/x-www-form-urlencoded"})[1]


def _load_state():
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_state(data):
    STATE_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _sha256(path: Path):
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_summary(result_file: Path):
    try:
        from classes.result_io import summarize
        return summarize(result_file)
    except Exception:
        return {}


def publish_run(settings: dict, result_file: str, project: ProjectContext, *, retry=False, checked=0, skipped=0):
    """Publish immutable run files and update one project tracking issue.

    Storage: Generic Package Registry.
    Human workflow: one GitLab Issue per SWCHECK project, one note per run/recheck.
    """
    result_path = Path(result_file).resolve()
    client = GitLabClient(settings["url"], settings["project_id"], settings["token"])
    project_info = client.get_project()

    now = datetime.now(timezone.utc)
    run_id = now.strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:6]
    # Generic package version kept conservative and filename-safe.
    package_version = now.strftime("%Y%m%d.%H%M%S") + "." + str(int(uuid.uuid4().hex[:4], 16))
    package_name = f"swcheck-{project.key}"
    summary = _read_summary(result_path)
    state = _load_state()
    state_key = f"{settings['project_id']}:{project.key}"
    project_state = state.get(state_key, {})

    manifest = {
        "schema": 1,
        "run_id": run_id,
        "project": {"name": project.name, "key": project.key},
        "created_at": now.isoformat(),
        "retry": bool(retry),
        "parent_run_id": project_state.get("last_run_id"),
        "source": Path(project.source_path).name,
        "result": result_path.name,
        "result_sha256": _sha256(result_path),
        "devices": {"checked": checked, "skipped": skipped},
        "summary": summary,
        "gitlab": {"project_id": settings["project_id"], "package": package_name, "version": package_version},
    }
    manifest_path = result_path.with_name(f"{result_path.stem}_{run_id}_manifest.json")
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    client.upload_generic_file(package_name, package_version, result_path)
    client.upload_generic_file(package_name, package_version, manifest_path)

    total = summary.get("Всего связей", "?")
    ok = summary.get("Полностью корректно", "?")
    problems = summary.get("Требуют внимания", "?")
    package_page = f"{project_info.get('web_url', client.base_url)}/-/packages"
    note = (
        f"### {tr('Повторная проверка') if retry else tr('Проверка')} SWCHECK `{run_id}`\n\n"
        f"- {tr('Всего связей')}: **{total}**\n"
        f"- {tr('Полностью корректно')}: **{ok}**\n"
        f"- {tr('Требуют внимания')}: **{problems}**\n"
        f"- {tr('Устройств проверено')}: **{checked}**, {tr('недоступно')}: **{skipped}**\n"
        f"- Package: `{package_name}` / `{package_version}`\n"
        f"- {tr('Файл')}: `{result_path.name}`\n\n"
        f"[{tr('Открыть Package Registry')}]({package_page})"
    )

    issue_iid = project_state.get("issue_iid")
    issue_web_url = project_state.get("web_url")
    if settings.get("create_issue", True):
        marker = f"swcheck-project:{project.key}"
        if not issue_iid:
            try:
                for issue in client.list_swcheck_issues():
                    if marker in (issue.get("description") or ""):
                        issue_iid = issue.get("iid")
                        issue_web_url = issue.get("web_url")
                        break
            except GitLabError:
                pass
        if issue_iid:
            try:
                client.add_issue_note(issue_iid, note)
            except GitLabError:
                issue_iid = None
        if not issue_iid:
            issue = client.create_issue(
                f"[SWCHECK] {project.name}",
                f"{tr('Автоматическая история проверок SWCHECK.')}\n\n`{marker}`\n\n{note}",
            )
            issue_iid = issue.get("iid")
            issue_web_url = issue.get("web_url")

    state[state_key] = {
        "issue_iid": issue_iid,
        "web_url": issue_web_url,
        "last_run_id": run_id,
        "last_package_version": package_version,
    }
    _save_state(state)

    return {
        "run_id": run_id,
        "package_name": package_name,
        "package_version": package_version,
        "issue_iid": issue_iid,
        "project_web_url": project_info.get("web_url"),
        "issue_web_url": issue_web_url,
        "manifest": str(manifest_path),
    }
