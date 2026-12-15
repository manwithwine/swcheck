import os
import time
import warnings
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

try:
    from cryptography.utils import CryptographyDeprecationWarning
    warnings.filterwarnings("ignore", category=CryptographyDeprecationWarning, module=r"paramiko(?:\..*)?$")
except ImportError:
    pass

from dotenv import load_dotenv
from app_paths import ENV_FILE, IP_FILE
from classes.i18n import tr
from classes.device import Device
from classes.credentials import credential_pairs
from classes.diagnostics import DebugRecorder
from classes.excel_handler import DEVICE_STATUS_CHECKED, DEVICE_STATUS_NOT_POLLED, ExcelHandler
from classes.reason_codes import COMMAND_FAILED, PARSER_FAILED, UNSUPPORTED_VENDOR
from classes.vendors import detect_driver, get_driver
from classes.vendors.base import VendorCommandError, VendorParserError

load_dotenv(dotenv_path=ENV_FILE)


def read_ip_addresses(file_path=IP_FILE):
    path = Path(file_path)
    if not path.exists():
        return []
    return [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _skipped(ip, code, error, driver=None, hostname=None):
    return {"ip": ip, "status": "skipped", "reason_code": code,
            "vendor": getattr(driver, "display_name", None), "local_host": hostname, "error": error}


class RunCancelled(RuntimeError):
    """Проверка остановлена пользователем."""


def _collect(device, driver, debug, on_command=None):
    snapshot = driver.collect(device, debug=debug, on_command=on_command)
    return {
        "ip": device.ip, "status": "checked", "reason_code": "OK", "vendor": snapshot.vendor,
        "lldp": snapshot.lldp, "signals": snapshot.signals,
        "interface_status": snapshot.interfaces, "local_host": snapshot.hostname,
        "error": "; ".join(snapshot.warnings),
    }


def process_device(ip, credentials, debug=None, vendor_hint=None, on_stage=None, cancel_event=None, on_vendor=None):
    """Подключение, определение вендора и сбор данных с одного устройства.

    vendor_hint — вендор из листа Devices прошлого результата. С ним этап
    определения (до трёх probe-команд) пропускается. Если команды
    известного драйвера не прошли (например, IP теперь у другого
    устройства), вендор определяется заново и сбор повторяется один раз.
    """
    def stage(text):
        if on_stage:
            on_stage(ip, text)

    if cancel_event is not None and cancel_event.is_set():
        return {"ip": ip, "status": "cancelled", "reason_code": None, "error": tr("остановлено")}

    device = None
    last_error = ""
    last_reason = None

    stage("Подключение по SSH")
    for username, password in credentials:
        candidate = Device(ip, username=username, password=password)
        if candidate.connect():
            device = candidate
            break
        last_error = candidate.last_error or tr("неизвестная ошибка")
        last_reason = candidate.last_reason_code
        if debug:
            debug.error(ip, "connect", f"{last_reason}: {last_error}")

    if device is None:
        return _skipped(ip, last_reason, last_error)

    def on_command(role, command):
        stage(f"Сбор: {command}")

    def collect(driver):
        if on_vendor:
            on_vendor(ip, driver.display_name)
        return _collect(device, driver, debug, on_command)

    driver = get_driver(vendor_hint) if vendor_hint else None
    try:
        if driver:
            try:
                return collect(driver)
            except VendorCommandError as exc:
                if debug:
                    debug.error(ip, "vendor_hint", tr("{driver_name} из прошлого run не подошёл: {exc}").format(driver_name=driver.display_name, exc=exc))
                cached = driver
                stage("Определение вендора")
                driver = detect_driver(device, debug=debug)
                if not driver or driver.vendor_id == cached.vendor_id:
                    raise
        else:
            stage("Определение вендора")
            driver = detect_driver(device, debug=debug)
        if not driver:
            return _skipped(ip, UNSUPPORTED_VENDOR, tr("Неподдерживаемый или неопределённый вендор"))
        return collect(driver)
    except VendorCommandError as exc:
        return _skipped(ip, COMMAND_FAILED, str(exc), driver, exc.hostname)
    except VendorParserError as exc:
        return _skipped(ip, PARSER_FAILED, str(exc), driver, exc.hostname)
    except Exception as exc:
        if debug:
            debug.error(ip, "unexpected", str(exc))
        return _skipped(ip, COMMAND_FAILED, str(exc), driver)
    finally:
        device.disconnect()


NOT_POLLED_STATUS = "not_polled"


def _clean(value):
    return value.strip() if isinstance(value, str) and value.strip() else None


def load_known_devices(*paths):
    """IP -> {"hostname", "vendor"} из листа Devices предыдущих результатов.

    Используется для трёх вещей:
      * связи недоступного сейчас устройства получают его причину
        (DEVICE_UNREACHABLE/SSH_AUTH_FAILED), а не LLDP_MISSING;
      * retry опрашивает только устройства, нужные для строк Problems;
      * известный вендор позволяет пропустить определение вендора.
    Первый файл в списке имеет приоритет.
    """
    import pandas as pd

    known = {}
    for path in paths:
        if not path or not Path(path).exists():
            continue
        try:
            from classes import result_io
            devices = result_io.read_sheet(path, "devices")
            if devices is None:
                continue
        except Exception as exc:
            print(tr("Не удалось прочитать Devices из {path}: {exc}").format(path=path, exc=exc))
            continue
        for row in devices.to_dict("records"):
            ip = _clean(row.get("ip_address"))
            if not ip:
                continue
            item = known.setdefault(ip, {"hostname": None, "vendor": None})
            item["hostname"] = item["hostname"] or _clean(row.get("hostname"))
            # "checked"/"not_polled" — файлы прошлых версий, остальное — текущий текст.
            if row.get("status") in ("checked", NOT_POLLED_STATUS, DEVICE_STATUS_CHECKED, DEVICE_STATUS_NOT_POLLED):
                item["vendor"] = item["vendor"] or _clean(row.get("vendor"))
    return known


def load_known_hosts(*paths):
    """Совместимость: IP -> hostname."""
    return {ip: item["hostname"] for ip, item in load_known_devices(*paths).items() if item["hostname"]}


def retry_targets(ips, problem_rows, known):
    """IP, которые нужно опросить для retry.

    Нужны устройства, встречающиеся в строках Problems с любой стороны
    (local — сама проверка, remote — проверка развёрнутых строк и
    подсказки). IP без известного hostname опрашиваются всегда: иначе
    можно молча пропустить нужное устройство.
    """
    from classes.interface_matcher import canonical_host

    needed = set()
    for row in problem_rows:
        for column in ("local_host", "remote_host"):
            host = canonical_host(row.get(column))
            if host:
                needed.add(host)
    selected = []
    for ip in ips:
        host = canonical_host((known.get(ip) or {}).get("hostname"))
        if host is None or host in needed:
            selected.append(ip)
    return selected


def main(com_table_path, progress_callback=None, retry_only=False, workers=6, ip_file=IP_FILE,
         debug=False, debug_dir=None, output_dir=None, output_name=None, hosts_hint_file=None,
         retry_all_devices=False, use_vendor_cache=True, event_callback=None, cancel_event=None):
    """Полный прогон: опрос устройств -> сравнение -> Excel.

    event_callback(dict) — события для живой таблицы GUI:
      {"type": "plan", "ips": [...]}                    — список к опросу;
      {"type": "stage", "ip", "text"}                   — текущий этап устройства;
      {"type": "done", "ip", "result", "elapsed"}       — устройство обработано.
    cancel_event (threading.Event) — остановка: новые устройства не берутся,
    начатые доходят до конца, затем RunCancelled. Excel не создаётся.
    """
    def emit(event):
        if event_callback:
            event_callback(event)

    ips = read_ip_addresses(ip_file)
    if not ips:
        print(tr("Отсутствуют IP-адреса в {ip_file}").format(ip_file=ip_file))
        return None, 0, 0

    known = load_known_devices(com_table_path, hosts_hint_file)
    all_ips = list(ips)
    if retry_only and not retry_all_devices:
        excel = ExcelHandler(com_table_path, retry_only=True)
        selected = retry_targets(ips, excel.load_source_dataframe().to_dict("records"), known)
        if len(selected) < len(ips):
            print(tr("Retry: опрашиваются {selected_count} из {count} устройств (только нужные для Problems)").format(selected_count=len(selected), count=len(ips)))
        ips = selected
        if not ips:
            print(tr("Retry: нет устройств, связанных со строками Problems"))
            return None, 0, 0
    credentials = credential_pairs()
    if not credentials:
        raise RuntimeError(tr("Не заданы DEVICE_USERNAME/DEVICE_PASSWORD"))

    recorder = None
    if debug:
        recorder = DebugRecorder(debug_dir) if debug_dir else DebugRecorder.create_for_input(com_table_path)
        recorder.write_run_metadata(input=str(Path(com_table_path).resolve()), ips=ips, retry_only=retry_only, workers=workers)
        print(tr("DEBUG: raw CLI-output сохраняется в {run_dir}").format(run_dir=recorder.run_dir))

    workers = max(1, min(int(workers), 16, len(ips)))
    print(tr("Устройств: {count}; параллельных SSH-сессий: {workers}").format(count=len(ips), workers=workers))
    emit({"type": "plan", "ips": list(ips),
          "hosts": {ip: (known.get(ip) or {}).get("hostname") for ip in ips}})
    results = []
    checked = skipped = done = 0
    started = {}

    def run_one(ip):
        started[ip] = time.monotonic()
        return process_device(
            ip, credentials, recorder,
            (known.get(ip) or {}).get("vendor") if use_vendor_cache else None,
            on_stage=lambda dev_ip, text: emit({"type": "stage", "ip": dev_ip, "text": text}),
            on_vendor=lambda dev_ip, vendor: emit({"type": "vendor", "ip": dev_ip, "vendor": vendor}),
            cancel_event=cancel_event,
        )

    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="swcheck") as pool:
        future_map = {pool.submit(run_one, ip): ip for ip in ips}
        for future in as_completed(future_map):
            ip = future_map[future]
            if future.cancelled():
                continue
            result = future.result()
            emit({"type": "done", "ip": ip, "result": result,
                  "elapsed": time.monotonic() - started.get(ip, time.monotonic())})
            if result["status"] == "cancelled":
                continue
            results.append(result); done += 1
            if cancel_event is not None and cancel_event.is_set():
                for other in future_map:
                    other.cancel()
            if result["status"] == "checked":
                checked += 1; print(f"[OK] {ip} · {result.get('vendor', 'Unknown')}")
            else:
                skipped += 1; print(f"[SKIP] {ip} · {result.get('reason_code')} · {result.get('error', tr('ошибка'))}")
            if progress_callback:
                progress_callback(done, len(ips), ip, result["status"])

    if cancel_event is not None and cancel_event.is_set():
        print(tr("Проверка остановлена пользователем: обработано {done} из {count}").format(done=done, count=len(ips)))
        raise RunCancelled(tr("Остановлено пользователем: обработано {done} из {count} устройств").format(done=done, count=len(ips)))

    for result in results:
        known_host = (known.get(result["ip"]) or {}).get("hostname")
        if result["status"] != "checked" and not result.get("local_host") and known_host:
            result["local_host"] = known_host
            result["error"] = (result.get("error", "") + " " + tr("(hostname из предыдущего результата)")).strip()

    # Устройства, пропущенные retry, переносятся в Devices с прошлыми
    # hostname/vendor: следующий retry сможет снова отфильтровать IP.
    polled = {result["ip"] for result in results}
    carried = [
        {"ip": ip, "status": NOT_POLLED_STATUS, "reason_code": "OK",
         "local_host": (known.get(ip) or {}).get("hostname"),
         "vendor": (known.get(ip) or {}).get("vendor"),
         "error": tr("не требовался для retry (данные из прошлого результата)")}
        for ip in all_ips if ip not in polled
    ]

    parsed_data, parsed_signal_data, interface_status_data = [], [], {}
    for result in results:
        if result["status"] != "checked":
            continue
        parsed_data.extend(result.get("lldp", [])); parsed_signal_data.extend(result.get("signals", []))
        if result.get("interface_status"):
            interface_status_data[result["ip"]] = result["interface_status"]

    excel = ExcelHandler(com_table_path, retry_only=retry_only, output_dir=output_dir, output_name=output_name)
    result_file = excel.populate_and_compare(parsed_data, parsed_signal_data, interface_status_data, device_results=results + carried)
    print(tr("Результат сохранен в файл {result_file}").format(result_file=result_file))
    return result_file, checked, skipped


if __name__ == "__main__":
    import argparse
    from classes.cli_language import apply_language_option, add_language_option
    apply_language_option()
    parser = argparse.ArgumentParser(description="SWCHECK network connectivity checker")
    add_language_option(parser)
    parser.add_argument("com_table", help=tr("com_table.xlsx или предыдущий com_result_vN.xlsx"))
    parser.add_argument("--retry-problems", action="store_true", help=tr("Проверить только лист Problems предыдущего результата"))
    parser.add_argument("--workers", type=int, default=6, help=tr("Параллельные SSH-сессии (1-16, default: 6)"))
    parser.add_argument("--ips", default=str(IP_FILE), help=tr("Файл со списком IP-адресов"))
    parser.add_argument("--debug", action="store_true", help=tr("Сохранить raw CLI-output в <папка input>/swcheck_debug/<timestamp>/"))
    parser.add_argument("--publish-gitlab", action="store_true", help=tr("Опубликовать завершённый прогон в настроенный GitLab"))
    parser.add_argument("--project-name", help=tr("Имя проекта SWCHECK; по умолчанию имя каталога input-файла"))
    parser.add_argument("--retry-all-devices", action="store_true",
                        help=tr("При --retry-problems опрашивать все IP, а не только нужные для Problems"))
    parser.add_argument("--no-vendor-cache", action="store_true",
                        help=tr("Не брать вендора из прошлого результата, всегда определять заново"))
    args = parser.parse_args()

    result_file, checked, skipped = main(args.com_table, retry_only=args.retry_problems, workers=args.workers,
                                         ip_file=args.ips, debug=args.debug,
                                         retry_all_devices=args.retry_all_devices,
                                         use_vendor_cache=not args.no_vendor_cache)
    if args.publish_gitlab and result_file:
        from classes.integrations import load_integrations, publish_run
        from classes.project_context import ProjectContext
        settings = load_integrations().get("gitlab", {})
        if not settings.get("enabled"):
            raise RuntimeError(tr("GitLab integration отключена в настройках"))
        published = publish_run(settings, result_file, ProjectContext.from_input(args.com_table, args.project_name),
                                retry=args.retry_problems, checked=checked, skipped=skipped)
        print(f"GitLab package: {published['package_name']} / {published['package_version']}")
        if published.get("issue_iid"):
            print(f"GitLab issue: #{published['issue_iid']}")
