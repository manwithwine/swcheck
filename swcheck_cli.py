"""SWCHECK object-oriented CLI.

Legacy direct execution remains available in main.py. This CLI exposes the same
workspace model as the GUI: object -> source/IPs -> runs -> optional GitLab.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from classes.i18n import tr
from classes.cli_language import add_language_option, apply_language_option

from classes.integrations import load_integrations, publish_run
from classes.project_context import ProjectContext
from classes.workspaces import WorkspaceManager


def _manager(args):
    return WorkspaceManager(args.projects_dir) if getattr(args, "projects_dir", None) else WorkspaceManager()


def _require(manager, key):
    ws = manager.get(key)
    if not ws:
        raise SystemExit(tr("Объект '{key}' не найден. Используйте: swcheck_cli.py object list").format(key=key))
    return ws


def cmd_object_list(args):
    items = _manager(args).list()
    if not items:
        print(tr("Объекты пока не созданы."))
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
    print(tr("Создан объект: {name} ({key})").format(name=ws.name, key=ws.key))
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
    print(tr("Сохранено IP: {count}").format(count=len(ips)))


def _publish_if_requested(args, ws, result_file, retry, checked, skipped):
    if not args.publish_gitlab:
        return None
    settings = load_integrations().get("gitlab", {})
    if not settings.get("enabled"):
        raise RuntimeError(tr("GitLab integration отключена в настройках"))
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
        raise SystemExit(tr("У объекта нет source/com_table.xlsx"))
    if not ws.read_ips():
        raise SystemExit(tr("У объекта пустой ips.txt"))

    source = ws.source_table
    parent = None
    latest = ws.latest_completed_run()
    if retry:
        if not latest:
            raise SystemExit(tr("Нет завершённого run для retry"))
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
            raise RuntimeError(tr("Проверка не выполнена: нет устройств для опроса (см. вывод выше)"))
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
        print(tr("GitLab: публикация не выполнена, локальный результат сохранён: {exc}").format(exc=exc))


def cmd_check(args):
    _run_workspace(args, retry=False)


def cmd_retry(args):
    _run_workspace(args, retry=True)


def cmd_history(args):
    ws = _require(_manager(args), args.object)
    runs = ws.runs()
    if not runs:
        print(tr("История пуста."))
        return
    for run in runs:
        summary = run.get("summary", {})
        print(
            f"{run.get('run_id')}  {run.get('status','?'):9}  retry={run.get('retry',False)}  "
            f"links={summary.get('Всего связей','?')}  ok={summary.get('Полностью корректно','?')}  "
            f"problems={summary.get('Требуют внимания','?')}"
        )


def _standalone_console():
    """Only pause a packaged Windows app with its own interactive console."""
    if (sys.platform != "win32" or not getattr(sys, "frozen", False)
            or os.environ.get("CI") or not sys.stdin or not sys.stdout
            or not sys.stdin.isatty() or not sys.stdout.isatty()):
        return False
    import ctypes

    # An existing PowerShell/cmd session also has a shell attached.
    pids = (ctypes.c_ulong * 2)()
    return ctypes.windll.kernel32.GetConsoleProcessList(pids, len(pids)) == 1


def build_parser():
    frozen = getattr(sys, "frozen", False)
    prog = Path(sys.executable).name if frozen else "swcheck_cli.py"
    command = (".\\" if sys.platform == "win32" else "./") + prog if frozen else "python swcheck_cli.py"
    parser = argparse.ArgumentParser(
        prog=prog,
        description=tr("SWCHECK CLI для объектов и повторных проверок"),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            tr("Откройте терминал в папке программы и выполните команду.\n") +
            tr("Примеры (замените demo-lab на имя своего объекта):\n\n") +
            f"  {command} object list\n"
            f"  {command} check demo-lab\n"
            f"  {command} retry demo-lab\n"
            f"  {command} history demo-lab\n"
            f"  {command} check --help"
        ),
    )
    add_language_option(parser)
    parser.add_argument("--projects-dir", help=tr("Альтернативный каталог объектов (по умолчанию <SWCHECK>/projects)"))
    subs = parser.add_subparsers(dest="command", required=True)

    obj = subs.add_parser("object", help=tr("Управление объектами"))
    obj_sub = obj.add_subparsers(dest="object_command", required=True)
    p = obj_sub.add_parser("list"); p.set_defaults(func=cmd_object_list)
    p = obj_sub.add_parser("create"); p.add_argument("name"); p.add_argument("--table"); p.add_argument("--ips"); p.set_defaults(func=cmd_object_create)
    p = obj_sub.add_parser("show"); p.add_argument("object"); p.set_defaults(func=cmd_object_show)
    p = obj_sub.add_parser("set-table"); p.add_argument("object"); p.add_argument("table"); p.set_defaults(func=cmd_object_set_table)
    p = obj_sub.add_parser("set-ips"); p.add_argument("object"); p.add_argument("ips"); p.set_defaults(func=cmd_object_set_ips)

    for name, func, help_text in (("check", cmd_check, tr("Полная проверка объекта")), ("retry", cmd_retry, tr("Повторить только Problems последнего run"))):
        p = subs.add_parser(name, help=help_text)
        p.add_argument("object")
        p.add_argument("--workers", type=int, default=6)
        p.add_argument("--debug", action="store_true")
        p.add_argument("--publish-gitlab", action="store_true")
        p.add_argument("--no-vendor-cache", action="store_true", help=tr("Всегда определять вендора заново"))
        if name == "retry":
            p.add_argument("--all-devices", action="store_true", help=tr("Опросить все IP, а не только нужные для Problems"))
        p.set_defaults(func=func)

    p = subs.add_parser("history", help=tr("История runs объекта")); p.add_argument("object"); p.set_defaults(func=cmd_history)
    return parser


def cli():
    apply_language_option()
    parser = build_parser()
    if len(sys.argv) == 1 and _standalone_console():
        parser.print_help()
        try:
            input(tr("\nНажмите Enter, чтобы закрыть окно..."))
        except (EOFError, KeyboardInterrupt):
            pass
        return
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    cli()
