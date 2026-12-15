"""Рендер экранов GUI в PNG на демо-данных (без оборудования и без показа окна).

    python tools/render_screens.py               # PNG в ./screens
    python tools/render_screens.py --out D:\\tmp\\shots
    python tools/render_screens.py --show        # открыть окно с демо-данными

Демо-объекты создаются во временном SWCHECK_HOME: реальные объекты,
.env и настройки пользователя не затрагиваются. Результаты Excel строит
настоящий ExcelHandler, поэтому экраны показывают реальный формат.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def build_demo(home: Path) -> None:
    import pandas as pd

    from classes.excel_handler import ExcelHandler
    from classes.workspaces import WorkspaceManager

    random.seed(7)
    (home / ".env").write_text("DEVICE_USERNAME1=pnr-admin\nDEVICE_PASSWORD1=demo\nDEVICE_USERNAME2=admin\nDEVICE_PASSWORD2=demo\n",
                               encoding="utf-8")
    manager = WorkspaceManager(home / "projects")
    tmp = home / "demo_src"
    tmp.mkdir(exist_ok=True)

    leafs = ["leaf-1.1-r10u34", "leaf-1.2-r10u35", "leaf-2.1-r11u34", "leaf-2.2-r11u35"]
    ips = {f"192.0.2.{11 + i}": host for i, host in enumerate(leafs + ["spine-01", "spine-02"])}
    rows, lldp, signals = [], [], []
    for li, leaf in enumerate(leafs):
        for port in range(1, 13):
            server = f"srv-gpu-{li * 12 + port:02d}"
            rows.append(dict(local_host=leaf, local_rack=f"R{10 + li // 2}", local_unit=34 + li % 2, local_port=f"xe{port}",
                             local_ppp=f"PP-{li + 1}:{port}", remote_host=server, remote_rack=f"R{12 + li}",
                             remote_unit=port + 2, remote_ppp=f"PP-S{li + 1}:{port}", remote_port="eth1"))
        for spine_i, spine in enumerate(["spine-01", "spine-02"]):
            rows.append(dict(local_host=leaf, local_rack=f"R{10 + li // 2}", local_unit=34 + li % 2,
                             local_port=f"ce{49 + spine_i}", remote_host=spine, remote_rack="R09", remote_unit=20 + spine_i,
                             remote_port=f"100GE1/0/{li + 1}"))
    table = pd.DataFrame(rows)
    table_path = tmp / "com_table.xlsx"
    table.to_excel(table_path, index=False)

    def actual(problems: bool):
        lldp, signals = [], []
        for row in rows:
            remote_host, remote_port = row["remote_host"], row["remote_port"]
            rx = f"{random.uniform(-3.5, -0.5):.2f}"
            tx = f"{random.uniform(-2.5, 0.5):.2f}"
            if row["local_port"].startswith("ce"):
                rx = ", ".join(f"{random.uniform(-2, 0.5):.2f}" for _ in range(4))
                tx = ", ".join(f"{random.uniform(-1.5, 0.8):.2f}" for _ in range(4))
            if problems:
                key = (row["local_host"], row["local_port"])
                if key == ("leaf-1.1-r10u34", "xe5"):
                    remote_host = "srv-gpu-06"
                elif key == ("leaf-1.1-r10u34", "xe6"):
                    remote_host = "srv-gpu-05"
                elif key == ("leaf-1.2-r10u35", "xe3"):
                    signals.append(dict(local_host=row["local_host"], local_port=row["local_port"], TX=tx, RX=rx))
                    continue
                elif key == ("leaf-2.1-r11u34", "xe9"):
                    lldp.append(dict(local_host=row["local_host"], local_port="xe10", remote_host="srv-gpu-33", remote_port="eth1"))
                    continue
                elif key == ("leaf-2.1-r11u34", "ce49"):
                    rx = "-0.81, -0.66, -12.40, -0.70"
                elif key == ("leaf-2.2-r11u35", "xe7"):
                    rx = "-40.00"
                    signals.append(dict(local_host=row["local_host"], local_port=row["local_port"], TX=tx, RX=rx))
                    continue
            lldp.append(dict(local_host=row["local_host"], local_port=row["local_port"],
                             remote_host=remote_host, remote_port=remote_port))
            if remote_host.startswith("spine"):  # спайн тоже видит leaf
                lldp.append(dict(local_host=remote_host, local_port=remote_port,
                                 remote_host=row["local_host"], remote_port=row["local_port"]))
            signals.append(dict(local_host=row["local_host"], local_port=row["local_port"], TX=tx, RX=rx))
        return lldp, signals

    def devices(failed: set[str] = frozenset()):
        result = []
        for ip, host in ips.items():
            if host.startswith("spine"):
                result.append({"ip": ip, "status": "checked", "local_host": host, "vendor": "Huawei", "reason_code": "OK"})
                continue
            if host in failed:
                result.append({"ip": ip, "status": "skipped", "local_host": host, "reason_code": "DEVICE_UNREACHABLE",
                               "error": "TCP 22: таймаут 30 с"})
            else:
                result.append({"ip": ip, "status": "checked", "local_host": host, "vendor": "B4COM", "reason_code": "OK"})
        return result

    def add_run(ws, retry, parent, source, lldp, signals, device_results, created):
        run_id, run_dir = ws.create_run(retry=retry, parent_run_id=parent)
        result = ExcelHandler(source, retry_only=retry, output_dir=run_dir, output_name="com_result.xlsx") \
            .populate_and_compare(lldp, signals, {}, device_results)
        checked = sum(1 for d in device_results if d["status"] == "checked")
        ws.finalize_run(run_id, result_file=result, checked=checked, skipped=len(device_results) - checked)
        manifest = run_dir / "run.json"
        meta = json.loads(manifest.read_text(encoding="utf-8"))
        meta["created_at"] = created
        manifest.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        return run_id, result

    pod = manager.create("DEMO-LAB", table=table_path, ips=list(ips))
    lldp, signals = actual(problems=True)
    r1, f1 = add_run(pod, False, None, pod.source_table, lldp, signals, devices({"leaf-2.2-r11u35"}), "2026-10-01T09:02:00+00:00")
    r2, f2 = add_run(pod, True, r1, f1, lldp, signals, devices(), "2026-10-01T12:40:00+00:00")

    core = manager.create("DEMO-CORE", table=table_path, ips=list(ips))
    lldp_ok, signals_ok = actual(problems=False)
    add_run(core, False, None, core.source_table, lldp_ok, signals_ok, devices(), "2026-09-30T08:15:00+00:00")
    manager.create("LAB-AQUARIUS")
    (home / "swcheck_config.json").write_text(json.dumps({"workspace_key": "demo-lab"}), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", default="screens")
    parser.add_argument("--show", action="store_true", help="показать окно вместо рендера в PNG")
    args = parser.parse_args()

    home = Path(tempfile.mkdtemp(prefix="swcheck_demo_"))
    os.environ["SWCHECK_HOME"] = str(home)
    for key in list(os.environ):
        if key.startswith("DEVICE_"):
            os.environ.pop(key)
    if not args.show:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    build_demo(home)

    from PySide6.QtWidgets import QApplication

    from gui import data, theme
    from gui.main_window import MainWindow

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    theme.load_fonts()
    theme.apply(app, "brand")
    window = MainWindow()
    window.resize(1320, 840)
    window.show()
    if args.show:
        sys.exit(app.exec())

    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)

    def shot(name: str) -> None:
        for _ in range(3):
            app.processEvents()
        window.grab().save(str(out / f"{name}.png"))
        print(out / f"{name}.png")

    def screens(suffix: str) -> None:
        window.set_tab(0)
        shot(f"1_check{suffix}")
        panel = window.check_page.run_panel
        window.check_page.show_running(True)
        panel.begin("Полная проверка · run-0003", 6, debug=False)
        ips = [f"192.0.2.{11 + i}" for i in range(6)]
        hosts = dict(zip(ips, ["leaf-1.1-r10u34", "leaf-1.2-r10u35", "leaf-2.1-r11u34", "leaf-2.2-r11u35", "spine-01", "spine-02"]))
        panel.on_event({"type": "plan", "ips": ips, "hosts": hosts})
        panel.on_event({"type": "stage", "ip": ips[0], "text": "Подключение по SSH"})
        panel.on_event({"type": "done", "ip": ips[0], "elapsed": 19, "result": {
            "status": "checked", "vendor": "B4COM", "local_host": hosts[ips[0]], "lldp": [1] * 14, "signals": [1] * 14}})
        panel.on_event({"type": "stage", "ip": ips[1], "text": "Подключение по SSH"})
        panel.on_event({"type": "vendor", "ip": ips[1], "vendor": "B4COM"})
        panel.on_event({"type": "stage", "ip": ips[1], "text": "Сбор: sh int transceiver"})
        panel.on_event({"type": "stage", "ip": ips[2], "text": "Подключение по SSH"})
        panel.on_event({"type": "stage", "ip": ips[2], "text": "Определение вендора"})
        panel.on_event({"type": "stage", "ip": ips[3], "text": "Подключение по SSH"})
        panel.on_event({"type": "done", "ip": ips[3], "elapsed": 30, "result": {
            "status": "skipped", "reason_code": "DEVICE_UNREACHABLE", "local_host": hosts[ips[3]],
            "error": "TCP connection to device failed: timeout 30 s"}})
        panel.on_event({"type": "stage", "ip": ips[4], "text": "Подключение по SSH"})
        panel.on_event({"type": "done", "ip": ips[4], "elapsed": 11, "result": {
            "status": "skipped", "reason_code": "SSH_AUTH_FAILED", "local_host": None,
            "error": "Authentication to device failed."}})
        panel.timer.stop()
        shot(f"2_running{suffix}")
        window.check_page.show_running(False)

        window.set_tab(1)
        view = window.results_page.view
        for row in range(window.results_page.proxy.rowCount()):
            index = window.results_page.proxy.index(row, 0)
            source = window.results_page.proxy.mapToSource(index)
            if window.results_page.model.rows[source.row()].get("hint", "").startswith("Кабели"):
                view.selectRow(row)
                break
        shot(f"3_results{suffix}")
        window.set_tab(2)
        shot(f"4_history{suffix}")

    for mode in ("brand", "brand_dark", "solarized_light"):
        window.apply_theme(mode)
        window.select_object("demo-lab")
        window.resize(1320, 840)
        screens(f"_{mode}")
    # Узкое окно — проверка переноса карточек и фильтров.
    window.apply_theme("brand")
    window.resize(1000, 700)
    window.set_tab(0)
    shot("7_check_narrow")
    window.set_tab(1)
    shot("8_results_narrow")
    window.resize(1320, 840)
    window.select_object("demo-core")
    window.set_tab(1)
    shot("5_results_clean")
    window.select_object("lab-aquarius")
    window.set_tab(0)
    shot("6_empty_object")
    print(f"Готово: {out}")


if __name__ == "__main__":
    main()
