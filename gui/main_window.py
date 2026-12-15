"""Главное окно SWCHECK: объекты слева, вкладки Проверка / Результат / История."""
from __future__ import annotations

from classes.i18n import get_language, set_language, tr

import os
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QThreadPool, Qt
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QDialog, QFileDialog, QHBoxLayout, QLabel, QMainWindow, QMessageBox,
    QPushButton, QScrollArea, QStackedWidget, QVBoxLayout, QWidget,
)

from app_paths import IP_FILE
from classes.workspaces import WorkspaceManager
from gui import data, dialogs, theme
from gui.pages import CheckPage, HistoryPage, ResultsPage
from gui.widgets import AppMark, button, label, repolish, set_tone
from gui.workers import CheckWorker, PublishWorker

NO_OBJECT = "__no_object__"


def open_path(path, parent=None) -> None:
    """Открыть файл или папку средствами ОС (Windows / Linux / macOS)."""
    try:
        target = Path(path).expanduser().resolve()
        if not target.exists():
            raise FileNotFoundError(tr('Не найдено: {}').format(target))
        if sys.platform.startswith("win"):
            os.startfile(str(target))  # noqa: S606 — штатный способ Windows
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(target)])
        else:
            subprocess.Popen(["xdg-open", str(target)])
    except Exception as exc:  # noqa: BLE001
        QMessageBox.warning(parent, tr('Не удалось открыть'), str(exc))


class ObjectButton(QPushButton):
    def __init__(self, key: str, name: str):
        super().__init__()
        self.key = key
        self.setProperty("kind", "object")
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(1)
        self.name = QLabel(name)
        self.name.setStyleSheet("font-weight: 600;")
        self.state = label("", "small")
        for lab in (self.name, self.state):
            lab.setAttribute(Qt.WA_TransparentForMouseEvents)
            lay.addWidget(lab)
        self.setMinimumHeight(54)

    def set_state(self, text: str, tone: str | None = None) -> None:
        self.state.setText(text)
        set_tone(self.state, tone)


class Sidebar(QWidget):
    def __init__(self, window: "MainWindow"):
        super().__init__()
        self.main = window
        self.setObjectName("Sidebar")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedWidth(236)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 18, 14, 14)
        lay.setSpacing(14)

        brand = QHBoxLayout()
        brand.setSpacing(10)
        brand.addWidget(AppMark(32))
        brand.addWidget(label("SWCHECK", "brand"))
        brand.addStretch()
        lay.addLayout(brand)

        lay.addWidget(label(tr('ОБЪЕКТЫ'), "eyebrow"))
        self.list_box = QWidget()
        self.list_layout = QVBoxLayout(self.list_box)
        self.list_layout.setContentsMargins(0, 0, 0, 0)
        self.list_layout.setSpacing(4)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.list_box)
        lay.addWidget(scroll, 1)
        lay.addWidget(button(tr('+ Новый объект'), "dashed", window.create_object))
        lay.addWidget(button(tr('Настройки'), "ghost", window.show_settings))
        lay.addWidget(button(tr('Справка'), "ghost", window.show_help))

        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons: dict[str, ObjectButton] = {}

    def rebuild(self, objects, selected_key: str) -> None:
        for btn in self.buttons.values():
            self.group.removeButton(btn)
            btn.deleteLater()
        self.buttons.clear()
        while self.list_layout.count():
            item = self.list_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for ws in objects:
            self._add(ws.key, ws.name)
        self._add(NO_OBJECT, tr('Без объекта'))
        self.buttons[NO_OBJECT].set_state(tr('разовая проверка по файлу'))
        self.list_layout.addStretch()
        if selected_key in self.buttons:
            self.buttons[selected_key].setChecked(True)

    def _add(self, key: str, name: str) -> None:
        btn = ObjectButton(key, name)
        btn.clicked.connect(lambda _=False, k=key: self.main.select_object(k))
        self.group.addButton(btn)
        self.buttons[key] = btn
        self.list_layout.addWidget(btn)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("SWCHECK")
        self.setWindowIcon(theme.app_icon())
        self.resize(1320, 840)
        self.setMinimumSize(960, 640)

        self.manager = WorkspaceManager()
        self.config = data.load_gui_config()
        self.ws = None
        self.key = self.config.get("workspace_key") or NO_OBJECT
        self.pool = QThreadPool.globalInstance()
        self.worker: CheckWorker | None = None
        self.active = {}            # параметры текущего прогона
        self.last_log = ""
        self.shown_result: str | None = None

        self._build_ui()

    def _build_ui(self):
        central = QWidget()
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.sidebar = Sidebar(self)
        root.addWidget(self.sidebar)

        main = QWidget()
        main.setObjectName("Page")
        main_lay = QVBoxLayout(main)
        main_lay.setContentsMargins(0, 0, 0, 0)
        main_lay.setSpacing(0)
        main_lay.addWidget(self._build_header())
        self.stack = QStackedWidget()
        self.check_page = CheckPage()
        self.results_page = ResultsPage()
        self.history_page = HistoryPage()
        for page in (self.check_page, self.results_page, self.history_page):
            self.stack.addWidget(page)
        main_lay.addWidget(self.stack, 1)
        root.addWidget(main, 1)
        self.setCentralWidget(central)

        cp = self.check_page
        cp.start_requested.connect(lambda retry: self.start_check(retry))
        cp.stop_requested.connect(self.stop_check)
        cp.edit_ips.connect(self.edit_ips)
        cp.choose_table.connect(self.choose_table)
        cp.import_table.connect(self.import_table)
        cp.edit_access.connect(self.edit_access)
        cp.open_result.connect(lambda: self.set_tab(1))
        cp.show_log.connect(lambda: dialogs.LogDialog(self, self.last_log).exec())
        cp.open_debug.connect(lambda: self.active.get("debug_dir") and open_path(self.active["debug_dir"], self))
        rp = self.results_page
        rp.open_excel.connect(lambda: self.shown_result and open_path(self.shown_result, self))
        rp.open_folder.connect(lambda: self.shown_result and open_path(Path(self.shown_result).parent, self))
        rp.retry.connect(lambda: self.start_check(True, from_result=self.shown_result))
        hp = self.history_page
        hp.open_in_app.connect(self._history_view)
        hp.open_excel.connect(lambda run: open_path(run["result_file"], self))
        hp.retry_from.connect(lambda run: self.start_check(True, from_result=run["result_file"], parent_run_id=run.get("run_id")))

        self.reload_objects()

    # ------------------------------------------------------------------ каркас
    def _build_header(self) -> QWidget:
        header = QWidget()
        header.setObjectName("Header")
        header.setAttribute(Qt.WA_StyledBackground, True)
        header.setFixedHeight(62)
        row = QHBoxLayout(header)
        row.setContentsMargins(28, 0, 28, 0)
        row.setSpacing(24)
        self.title = label("", "title")
        row.addWidget(self.title)
        self.tabs = QButtonGroup(self)
        self.tabs.setExclusive(True)
        tabs = QHBoxLayout()
        tabs.setSpacing(2)
        for index, caption in enumerate((tr('Проверка'), tr('Результат'), tr('История'))):
            tab = button(caption, "tab")
            tab.setCheckable(True)
            tab.clicked.connect(lambda _=False, i=index: self.set_tab(i))
            self.tabs.addButton(tab, index)
            tabs.addWidget(tab)
        row.addLayout(tabs)
        row.addStretch()
        self.folder_btn = button(tr('Папка объекта'), None, self.open_object_folder)
        row.addWidget(self.folder_btn)
        return header

    def set_tab(self, index: int) -> None:
        self.tabs.button(index).setChecked(True)
        self.stack.setCurrentIndex(index)

    # ------------------------------------------------------------------ объекты
    def reload_objects(self) -> None:
        objects = self.manager.list()
        keys = {ws.key for ws in objects}
        if self.key != NO_OBJECT and self.key not in keys:
            self.key = objects[0].key if objects else NO_OBJECT
        self.sidebar.rebuild(objects, self.key)
        self.select_object(self.key)

    def select_object(self, key: str) -> None:
        if self.worker and key != self.key:
            QMessageBox.information(self, tr('Идёт проверка'), tr('Дождитесь окончания проверки или остановите её.'))
            self.sidebar.buttons[self.key].setChecked(True)
            return
        self.key = key
        self.ws = self.manager.get(key) if key != NO_OBJECT else None
        data.save_gui_config(workspace_key=None if key == NO_OBJECT else key)
        if key in self.sidebar.buttons:
            self.sidebar.buttons[key].setChecked(True)
        self.title.setText(self.ws.name if self.ws else tr('Без объекта'))
        self.folder_btn.setText(tr('Папка объекта') if self.ws else tr('Папка com_table'))
        self.tabs.button(2).setEnabled(self.ws is not None)
        self.refresh_all()
        self.set_tab(0 if self.stack.currentIndex() == 2 and not self.ws else self.stack.currentIndex())

    def create_object(self) -> None:
        dlg = dialogs.NewObjectDialog(self)
        if dlg.exec() != QDialog.Accepted:
            return
        try:
            ws = self.manager.create(dlg.name.text().strip(), table=dlg.table.text().strip() or None, ips=[])
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, tr('Новый объект'), str(exc))
            return
        self.key = ws.key
        self.reload_objects()
        self.set_tab(0)

    def open_object_folder(self) -> None:
        if self.ws:
            open_path(self.ws.path, self)
        elif self.table_path():
            open_path(Path(self.table_path()).parent, self)

    # ------------------------------------------------------------------ состояние объекта
    def ips_file(self) -> Path:
        return self.ws.ips_file if self.ws else IP_FILE

    def table_path(self) -> str | None:
        if self.ws:
            return str(self.ws.source_table) if self.ws.source_table.exists() else None
        path = self.config.get("com_table_path")
        return path if path and Path(path).exists() else None

    def latest_result(self) -> tuple[str | None, dict | None]:
        if self.ws:
            run = self.ws.latest_completed_run()
            return (run.get("result_file"), run) if run else (None, None)
        path = self.config.get("last_result_file")
        return (path, None) if path and Path(path).exists() else (None, None)

    @staticmethod
    def _run_caption(run: dict | None, path: str | None) -> str:
        if run:
            from datetime import datetime
            try:
                when = datetime.fromisoformat(run.get("created_at", "")).astimezone().strftime("%d.%m %H:%M")
            except (TypeError, ValueError):
                when = ""
            return f"{run.get('run_id')} · {'Retry' if run.get('retry') else tr('Полная')} · {when}"
        return Path(path).name if path else ""

    def refresh_all(self) -> None:
        self.refresh_sidebar_states()
        self.refresh_check()
        path, run = self.latest_result()
        self.show_result(path, run)
        self.history_page.show_runs(self.ws.runs() if self.ws else [], self.ws is not None)

    def refresh_sidebar_states(self) -> None:
        for key, btn in self.sidebar.buttons.items():
            if key == NO_OBJECT:
                continue
            ws = self.manager.get(key)
            run = ws.latest_completed_run() if ws else None
            if self.worker and key == self.key:
                btn.set_state(tr('идёт проверка…'), "info")
            elif not run:
                btn.set_state(tr('ещё не запускался'))
            else:
                problems = (run.get("summary") or {}).get("Требуют внимания")
                if problems == 0:
                    btn.set_state(tr('{} · без проблем').format(run.get('run_id')), "ok")
                elif problems:
                    btn.set_state(tr('{} · проблем: {}').format(run.get('run_id'), problems), "bad")
                else:
                    btn.set_state(run.get("run_id", ""))

    def refresh_check(self) -> None:
        ips = data.read_ip_list(self.ips_file())
        path, run = self.latest_result()
        table = self.table_path()
        info = data.validate_com_table(table, data.known_switch_hosts(path)) if table else None
        pairs = data.load_credentials()
        users = [user + (tr(' (резервная)') if index else "") for index, (user, pw) in enumerate(pairs) if user and pw]
        last = None
        if path:
            try:
                last = data.load_result(path)
            except Exception:  # noqa: BLE001 — битый/открытый файл не должен ломать окно
                last = None
        from classes.integrations import load_integrations
        gitlab = load_integrations().get("gitlab", {})
        self.check_page.refresh(
            ips=ips, table_path=table, table_info=info, pairs=len(users), users=users, last=last,
            last_meta=self._run_caption(run, path), retry=data.retry_preview(path, ips),
            vendors=data.known_vendors(path), gitlab_enabled=bool(gitlab.get("enabled")),
            running=self.worker is not None,
        )
        if self.ws:
            expected = self.ws.source_table
            self.check_page.table_meta.setToolTip(str(expected))
            self.folder_btn.setToolTip(str(self.ws.path))
            if not table:
                self.check_page.table_meta.setText(tr('Файл не найден:\n{}').format(expected))
        else:
            self.check_page.table_meta.setToolTip(table or "")
            self.folder_btn.setToolTip(str(Path(table).parent) if table else "")

    def show_result(self, path: str | None, run: dict | None = None) -> None:
        self.shown_result = path
        self.shown_run = run
        result = None
        if path:
            try:
                result = data.load_result(path)
            except Exception as exc:  # noqa: BLE001
                QMessageBox.warning(self, tr('Результат'), tr('Не удалось прочитать {}:\n{}').format(path, exc))
        retry_text = None
        if result and result.problems:
            preview = data.retry_preview(path, data.read_ip_list(self.ips_file()))
            if preview:
                retry_text = tr('Перепроверить {} · {} устр.').format(preview.problems, preview.devices)
        caption = self._run_caption(run, path) if path else ""
        if result is not None and run and run.get("retry"):
            caption += tr('\nПовторно проверено связей: {}').format(result.total)
            if run.get("parent_run_id"):
                caption += tr(' · из {}').format(run['parent_run_id'])
        self.results_page.show_result(result, caption, retry_text)

    def _history_view(self, run: dict) -> None:
        self.show_result(run.get("result_file"), run)
        self.set_tab(1)

    # ------------------------------------------------------------------ подготовка
    def edit_ips(self) -> None:
        dlg = dialogs.IpDialog(self, data.read_ip_list(self.ips_file()))
        if dlg.exec() == QDialog.Accepted:
            data.write_ip_list(self.ips_file(), dlg.values())
            self.refresh_check()

    def _set_table(self, path: str) -> None:
        info = data.validate_com_table(path)
        if not info.valid:
            QMessageBox.warning(self, "com_table", tr('Файл не подходит:\n{}').format(info.error))
            return
        if self.ws:
            self.ws.set_source_table(path)
        else:
            self.config["com_table_path"] = str(Path(path).resolve())
            data.save_gui_config(com_table_path=self.config["com_table_path"])
        self.refresh_check()

    def choose_table(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, tr('Выбрать com_table'), "", "Excel (*.xlsx)")
        if path:
            self._set_table(path)

    def import_table(self) -> None:
        target = None
        if self.ws:
            self.ws.source_dir.mkdir(parents=True, exist_ok=True)
            target = str(self.ws.source_dir / "com_table_import.xlsx")
        out = dialogs.import_commutation(self, target)
        if out:
            self._set_table(out)

    def edit_access(self) -> None:
        if dialogs.CredentialsDialog(self).exec() == QDialog.Accepted:
            self.refresh_check()

    def show_settings(self) -> None:
        dlg = dialogs.SettingsDialog(self)
        if dlg.exec() == QDialog.Accepted:
            self.apply_theme(dlg.selected_theme())
            language = dlg.language_box.currentData()
            if language != get_language() and not self.worker:
                try:
                    set_language(language)
                except OSError as exc:
                    QMessageBox.warning(self, tr("Настройки"), str(exc))
                    return
                self._retranslate()
            else:
                self.refresh_check()

    def _retranslate(self):
        """Recreate labels without changing the workspace or historical retry source."""
        tab = self.stack.currentIndex()
        path, run = self.shown_result, self.shown_run
        workers = self.check_page.workers.value()
        debug = self.check_page.debug_check.isChecked()
        publish = self.check_page.gitlab_check.isChecked()
        search = self.results_page.search.text()
        mode = self.results_page.proxy.mode
        details = not self.results_page.details_scroll.isHidden()
        selected = self.results_page.view.currentIndex().row()
        history = self.history_page.table.currentRow()
        self.tabs.deleteLater()
        self._build_ui()
        if path != self.shown_result:
            self.show_result(path, run)
        self.check_page.workers.setValue(workers)
        self.check_page.debug_check.setChecked(debug)
        self.check_page.gitlab_check.setChecked(publish)
        self.results_page.search.setText(search)
        for chip in self.results_page.chips:
            if chip.property("filterMode") == mode:
                chip.click()
                break
        self.results_page.details_scroll.setVisible(details)
        if selected >= 0:
            self.results_page.view.selectRow(selected)
        if history >= 0:
            self.history_page.table.selectRow(history)
        self.set_tab(tab)

    def show_help(self) -> None:
        dialogs.HelpDialog(self).exec()

    def apply_theme(self, mode: str) -> None:
        self.config["theme"] = mode
        theme.apply(QApplication.instance(), mode)
        for widget in QApplication.instance().allWidgets():
            if widget.property("pill") or widget.property("tone"):
                repolish(widget)
            QWidget.update(widget)

    # ------------------------------------------------------------------ прогон
    def start_check(self, retry: bool, from_result: str | None = None, parent_run_id: str | None = None) -> None:
        if self.worker:
            return
        latest, latest_run = self.latest_result()
        if retry:
            source = from_result or latest
            if not source:
                QMessageBox.information(self, "Retry", tr('Нет результата для повторной проверки.'))
                return
            preview = data.retry_preview(source, data.read_ip_list(self.ips_file()))
            if not preview or not preview.problems:
                QMessageBox.information(self, "Retry", tr('В результате нет проблем для повторной проверки.'))
                return
            if parent_run_id is None and latest_run and source == latest:
                parent_run_id = latest_run.get("run_id")
        else:
            source = self.table_path()
            if not source:
                return

        cp = self.check_page
        debug = cp.debug_check.isChecked()
        output_dir = output_name = debug_dir = run_id = None
        if self.ws:
            run_id, run_dir = self.ws.create_run(retry=retry, parent_run_id=parent_run_id)
            output_dir, output_name = str(run_dir), "com_result.xlsx"
            if debug:
                debug_dir = str(run_dir / "debug")
        elif debug:
            from classes.diagnostics import DebugRecorder
            debug_dir = str(DebugRecorder.create_for_input(source).run_dir)

        self.active = {"retry": retry, "run_id": run_id, "debug_dir": debug_dir, "source": source,
                       "publish": cp.gitlab_check.isVisible() and cp.gitlab_check.isChecked()}
        worker = CheckWorker(
            com_table_path=str(source), ip_file=self.ips_file(), retry_only=retry, workers=cp.workers.value(),
            debug=debug, debug_dir=debug_dir, output_dir=output_dir, output_name=output_name,
            hosts_hint_file=latest,
        )
        worker.signals.event.connect(cp.run_panel.on_event)
        worker.signals.finished.connect(self._finished)
        worker.signals.failed.connect(self._failed)
        worker.signals.cancelled.connect(self._cancelled)
        self.worker = worker
        title = (tr('Перепроверка проблем') if retry else tr('Полная проверка')) + (f" · {run_id}" if run_id else "")
        cp.run_panel.begin(title, cp.workers.value(), debug)
        cp.show_running(True)
        self.set_tab(0)
        self.refresh_sidebar_states()
        self.pool.start(worker)

    def stop_check(self) -> None:
        if self.worker:
            self.worker.cancel()
            self.check_page.run_panel.stopping()

    def _end_run(self, log: str) -> None:
        self.last_log = log
        self.worker = None
        self.check_page.run_panel.finish()
        self.check_page.show_running(False)

    def _finished(self, outcome: dict) -> None:
        self._end_run(outcome.get("log", ""))
        result_file = outcome["result_file"]
        run = None
        if self.ws and self.active.get("run_id"):
            run = self.ws.finalize_run(self.active["run_id"], result_file=result_file, checked=outcome["checked"],
                                       skipped=outcome["skipped"], debug_dir=outcome.get("debug_dir"))
            run["result_file"] = result_file
        else:
            self.config["last_result_file"] = result_file
            data.save_gui_config(last_result_file=result_file)
        self.refresh_all()
        self.show_result(result_file, run)
        self.set_tab(1)
        self._maybe_publish(result_file, outcome)

    def _failed(self, message: str, log: str) -> None:
        if self.ws and self.active.get("run_id"):
            self.ws.fail_run(self.active["run_id"], message)
        self._end_run(log)
        self.refresh_all()
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Critical)
        box.setWindowTitle(tr('Ошибка проверки'))
        box.setText(message)
        log_btn = box.addButton(tr('Журнал'), QMessageBox.ActionRole)
        box.addButton(QMessageBox.Close)
        box.exec()
        if box.clickedButton() is log_btn:
            dialogs.LogDialog(self, log).exec()

    def _cancelled(self, log: str) -> None:
        if self.ws and self.active.get("run_id"):
            self.ws.fail_run(self.active["run_id"], "Остановлено пользователем")
        self._end_run(log)
        self.refresh_all()

    def _maybe_publish(self, result_file: str, outcome: dict) -> None:
        from classes.integrations import load_integrations
        from classes.project_context import ProjectContext
        settings = load_integrations().get("gitlab", {})
        if not settings.get("enabled") or not (settings.get("auto_publish") or self.active.get("publish")):
            return
        project = ProjectContext.from_input(self.active.get("source") or result_file, self.ws.name if self.ws else None)
        publisher = PublishWorker(settings, result_file, project, self.active.get("retry"),
                                  outcome["checked"], outcome["skipped"])
        publisher.signals.finished.connect(self._published)
        publisher.signals.failed.connect(lambda text: QMessageBox.warning(
            self, "GitLab", tr('Локальный результат сохранён, но публикация не выполнена.\n\n') + text[-1500:]))
        self.pool.start(publisher)

    def _published(self, result: dict) -> None:
        if self.ws and result.get("issue_iid"):
            meta = self.ws.load_meta()
            meta.setdefault("gitlab", {}).update(issue_iid=result["issue_iid"], issue_web_url=result.get("issue_web_url"))
            self.ws.save_meta(meta)
        self.statusBar().showMessage(tr('GitLab: опубликовано {}').format(result.get('package_version')), 8000)

    def closeEvent(self, event) -> None:
        if self.worker:
            answer = QMessageBox.question(self, tr('Идёт проверка'), tr('Остановить проверку и закрыть окно?'))
            if answer != QMessageBox.Yes:
                event.ignore()
                return
            self.worker.cancel()
        super().closeEvent(event)


def run() -> None:
    app = QApplication(sys.argv)
    from gui.standard_translator import install_standard_translator
    install_standard_translator(app)
    app.setApplicationName("SWCHECK")
    app.setStyle("Fusion")
    theme.load_fonts()
    app.setWindowIcon(theme.app_icon())
    mode = data.load_gui_config().get("theme", "system")
    theme.apply(app, mode)
    window = MainWindow()

    hints = app.styleHints()
    if hasattr(hints, "colorSchemeChanged"):
        hints.colorSchemeChanged.connect(
            lambda _scheme: window.config.get("theme", "system") == "system" and window.apply_theme("system"))
    window.show()
    sys.exit(app.exec())
