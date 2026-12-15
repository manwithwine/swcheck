"""SWCHECK object-oriented CLI.

Legacy direct execution remains available in main.py. This CLI exposes the same
workspace model as the GUI: object -> source/IPs -> runs -> optional GitLab.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from classes.integrations import load_integrations, publish_run
from classes.project_context import ProjectContext
from classes.workspaces import WorkspaceManager


def _manager(args):
    return WorkspaceManager(args.projects_dir) if getattr(args, "projects_dir", None) else WorkspaceManager()


def _require(manager, key):
    ws = manager.get(key)
    if not ws:
        raise SystemExit(f"Объект '{key}' не найден. Используйте: swcheck_cli.py object list")
    return ws


def cmd_object_list(args):
    items = _manager(args).list()
    if not items:
        print("Объекты пока не созданы.")
        return
    for ws in items:
        latest = ws.latest_run()
        suffix = f" · last={latest.get('run_id')}" if latest else ""
        print(f"{ws.key}\t{ws.name}{suffix}")


def _read_ips_file(path):
    if not path:
        return []
    return [x.strip() for x in Path(path).read_text(encoding="utf-8").splitlines() if x.strip()]


def cmd_object_create(args):
    ws = _manager(args).create(args.name, table=args.table, ips=_read_ips_file(args.ips))
    print(f"Создан объект: {ws.name} ({ws.key})")
    print(ws.path)


def cmd_object_show(args):
    ws = _require(_manager(args), args.object)
    print(json.dumps({
        "name": ws.name,
        "key": ws.key,
        "path": str(ws.path),
        "source_table": str(ws.source_table) if ws.source_table.exists() else None,
        "ips": ws.read_ips(),
        "latest_run": ws.latest_run(),
    }, ensure_ascii=False, indent=2))


def cmd_object_set_table(args):
    ws = _require(_manager(args), args.object)
    print(ws.set_source_table(args.table))


def cmd_object_set_ips(args):
    ws = _require(_manager(args), args.object)
    ips = _read_ips_file(args.ips)
    ws.write_ips(ips)
    print(f"Сохранено IP: {len(ips)}")


def _publish_if_requested(args, ws, result_file, retry, checked, skipped):
    if not args.publish_gitlab:
        return None
    settings = load_integrations().get("gitlab", {})
    if not settings.get("enabled"):
        raise RuntimeError("GitLab integration отключена в настройках")
    result = publish_run(
        settings,
        str(result_file),
        ProjectContext.from_input(str(ws.source_table), explicit_name=ws.name),
        retry=retry,
        checked=checked,
        skipped=skipped,
    )
    meta = ws.load_meta()
    if result.get("issue_iid"):
        meta.setdefault("gitlab", {})["issue_iid"] = result["issue_iid"]
        meta["gitlab"]["issue_web_url"] = result.get("issue_web_url")
        ws.save_meta(meta)
    print(f"GitLab: package={result['package_name']}/{result['package_version']} issue=#{result.get('issue_iid')}")
    return result


def _run_workspace(args, retry=False):
    ws = _require(_manager(args), args.object)
    if not ws.source_table.exists():
        raise SystemExit("У объекта нет source/com_table.xlsx")
    if not ws.read_ips():
        raise SystemExit("У объекта пустой ips.txt")

    source = ws.source_table
    parent = None
    latest = ws.latest_completed_run()
    if retry:
        if not latest:
            raise SystemExit("Нет завершённого run для retry")
        source = Path(latest["result_file"])
        parent = latest.get("run_id")

    run_id, run_dir = ws.create_run(retry=retry, parent_run_id=parent)
    debug_dir = run_dir / "debug" if args.debug else None
    try:
        from main import main as run_engine
        result_file, checked, skipped = run_engine(
            str(source),
            retry_only=retry,
            workers=args.workers,
            ip_file=ws.ips_file,
            debug=args.debug,
            debug_dir=str(debug_dir) if debug_dir else None,
            output_dir=run_dir,
            output_name="com_result.xlsx",
            hosts_hint_file=latest.get("result_file") if latest else None,
            retry_all_devices=getattr(args, "all_devices", False),
            use_vendor_cache=not args.no_vendor_cache,
        )
        if not result_file:
            raise RuntimeError("Проверка не выполнена: нет устройств для опроса (см. вывод выше)")
        ws.finalize_run(run_id, result_file=result_file, checked=checked, skipped=skipped,
                        debug_dir=str(debug_dir) if debug_dir else None)
        print(f"Run: {run_id}")
        print(f"Result: {result_file}")
    except Exception as exc:
        ws.fail_run(run_id, str(exc))
        raise
    # Сбой GitLab не делает проверку неуспешной: локальный run уже completed.
    try:
        _publish_if_requested(args, ws, result_file, retry, checked, skipped)
    except Exception as exc:
        print(f"GitLab: публикация не выполнена, локальный результат сохранён: {exc}")


def cmd_check(args):
    _run_workspace(args, retry=False)


def cmd_retry(args):
    _run_workspace(args, retry=True)


def cmd_history(args):
    ws = _require(_manager(args), args.object)
    runs = ws.runs()
    if not runs:
        print("История пуста.")
        return
    for run in runs:
        summary = run.get("summary", {})
        print(
            f"{run.get('run_id')}  {run.get('status','?'):9}  retry={run.get('retry',False)}  "
            f"links={summary.get('Всего связей','?')}  ok={summary.get('Полностью корректно','?')}  "
            f"problems={summary.get('Требуют внимания','?')}"
        )


def build_parser():
    parser = argparse.ArgumentParser(prog="swcheck_cli.py", description="SWCHECK CLI для объектов и повторных проверок")
    parser.add_argument("--projects-dir", help="Альтернативный каталог объектов (по умолчанию <SWCHECK>/projects)")
    subs = parser.add_subparsers(dest="command", required=True)

    obj = subs.add_parser("object", help="Управление объектами")
    obj_sub = obj.add_subparsers(dest="object_command", required=True)
    p = obj_sub.add_parser("list"); p.set_defaults(func=cmd_object_list)
    p = obj_sub.add_parser("create"); p.add_argument("name"); p.add_argument("--table"); p.add_argument("--ips"); p.set_defaults(func=cmd_object_create)
    p = obj_sub.add_parser("show"); p.add_argument("object"); p.set_defaults(func=cmd_object_show)
    p = obj_sub.add_parser("set-table"); p.add_argument("object"); p.add_argument("table"); p.set_defaults(func=cmd_object_set_table)
    p = obj_sub.add_parser("set-ips"); p.add_argument("object"); p.add_argument("ips"); p.set_defaults(func=cmd_object_set_ips)

    for name, func, help_text in (("check", cmd_check, "Полная проверка объекта"), ("retry", cmd_retry, "Повторить только Problems последнего run")):
        p = subs.add_parser(name, help=help_text)
        p.add_argument("object")
        p.add_argument("--workers", type=int, default=6)
        p.add_argument("--debug", action="store_true")
        p.add_argument("--publish-gitlab", action="store_true")
        p.add_argument("--no-vendor-cache", action="store_true", help="Всегда определять вендора заново")
        if name == "retry":
            p.add_argument("--all-devices", action="store_true", help="Опросить все IP, а не только нужные для Problems")
        p.set_defaults(func=func)

    p = subs.add_parser("history", help="История runs объекта"); p.add_argument("object"); p.set_defaults(func=cmd_history)
    return parser


def cli():
    args = build_parser().parse_args()
    args.func(args)


if __name__ == "__main__":
    cli()
