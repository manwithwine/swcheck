"""Экраны: Проверка (подготовка + живой прогон), Результат, История."""
from __future__ import annotations

from classes.i18n import get_language, tr

import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QSortFilterProxyModel, Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QButtonGroup, QCheckBox, QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QProgressBar, QScrollArea, QSizePolicy, QSpinBox, QSplitter, QStackedWidget, QTableView, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

from gui import data, theme
from classes.report_translations import display_report_text
from gui.widgets import (
    Card, FlowLayout, KpiTile, Pill, ProblemsChart, StackedBar, TwoLineButton, big_number, breakable, button, label,
    repolish, set_tone,
)


class _Responsive(QWidget):
    """Страница, которая перестраивает сетку карточек при изменении ширины."""

    def __init__(self, relayout):
        super().__init__()
        self.setObjectName("Page")
        self._relayout = relayout

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._relayout(self.width())


def _page() -> QWidget:
    page = QWidget()
    page.setObjectName("Page")
    return page


def _scroll(widget: QWidget) -> QScrollArea:
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.NoFrame)
    area.setWidget(widget)
    return area


def _plural(n: int, one: str, few: str, many: str) -> str:
    n = abs(int(n))
    if get_language() == 'en':
        return tr(one if n == 1 else many)
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many


# ===========================================================================
# Проверка
# ===========================================================================
class CheckPage(QWidget):
    start_requested = Signal(bool)          # retry?
    stop_requested = Signal()
    edit_ips = Signal()
    choose_table = Signal()
    import_table = Signal()
    edit_access = Signal()
    open_result = Signal()
    show_log = Signal()
    open_debug = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("Page")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.stack = QStackedWidget()
        outer.addWidget(self.stack)
        self.stack.addWidget(_scroll(self._build_prepare()))
        self.run_panel = RunPanel()
        self.run_panel.stop.clicked.connect(self.stop_requested)
        self.run_panel.log_btn.clicked.connect(self.show_log)
        self.run_panel.debug_btn.clicked.connect(self.open_debug)
        self.stack.addWidget(self.run_panel)

    # --- подготовка ---------------------------------------------------------
    def _build_prepare(self) -> QWidget:
        page = _Responsive(self._relayout)
        grid = QGridLayout(page)
        grid.setContentsMargins(28, 24, 28, 28)
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(18)
        self.grid = grid
        self._columns = None

        self.ip_pill = Pill()
        card = Card(tr('Устройства'), self.ip_pill)
        self.ip_count = big_number("0", tr('IP-адресов'))
        self.ip_list = label("", "mono", wrap=True)
        self.ip_vendors = label("", "small", wrap=True)
        card.body.addWidget(self.ip_count)
        card.body.addWidget(self.ip_list)
        card.body.addWidget(self.ip_vendors)
        card.body.addStretch()
        card.body.addWidget(button(tr('Изменить список'), None, self.edit_ips), 0, Qt.AlignLeft)
        self.card_devices = card

        self.table_pill = Pill()
        card = Card(tr('Ожидаемая коммутация'), self.table_pill)
        self.table_count = big_number("0", tr('связей'))
        self.table_meta = label("", "small", wrap=True)
        self.table_note = label("", "small", wrap=True)
        self.table_note.setObjectName("Note")
        card.body.addWidget(self.table_count)
        card.body.addWidget(self.table_meta)
        card.body.addWidget(self.table_note)
        card.body.addStretch()
        row = QHBoxLayout()
        row.addWidget(button(tr('Заменить'), None, self.choose_table))
        row.addWidget(button(tr('Создать из ИК / КЖ'), None, self.import_table))
        row.addStretch()
        card.body.addLayout(row)
        self.card_table = card

        self.access_pill = Pill()
        card = Card(tr('Доступ'), self.access_pill)
        self.access_count = big_number("0", tr('пар логин/пароль'))
        self.access_meta = label("", "small", wrap=True)
        card.body.addWidget(self.access_count)
        card.body.addWidget(self.access_meta)
        card.body.addWidget(label(tr('Резервная пара пробуется, если основная не подошла'), "small", wrap=True))
        card.body.addStretch()
        card.body.addWidget(button(tr('Изменить'), None, self.edit_access), 0, Qt.AlignLeft)
        self.card_access = card

        run = Card(tr('Запуск'), spacing=16, margins=(22, 20, 22, 20))
        buttons = QHBoxLayout()
        buttons.setSpacing(14)
        self.full_btn = TwoLineButton(tr('Полная проверка'), "", accent=True)
        self.full_btn.clicked.connect(lambda: self.start_requested.emit(False))
        self.retry_btn = TwoLineButton(tr('Перепроверить проблемы'), "", accent=False)
        self.retry_btn.clicked.connect(lambda: self.start_requested.emit(True))
        buttons.addWidget(self.full_btn)
        buttons.addWidget(self.retry_btn)
        run.body.addLayout(buttons)
        options = QHBoxLayout()
        options.setSpacing(10)
        options.addWidget(label(tr('Параллельно'), "muted"))
        self.workers = QSpinBox()
        self.workers.setRange(1, 16)
        self.workers.setValue(6)
        self.workers.setToolTip(tr('Одновременных SSH-сессий (1–16)'))
        options.addWidget(self.workers)
        options.addWidget(label(tr('SSH-сессий'), "muted"))
        options.addStretch()
        run.body.addLayout(options)
        self.debug_check = QCheckBox(tr('Сохранить сырой вывод CLI (диагностика)'))
        run.body.addWidget(self.debug_check)
        self.gitlab_check = QCheckBox(tr('Опубликовать в GitLab'))
        run.body.addWidget(self.gitlab_check)
        self.ready_hint = label("", "small")
        run.body.addWidget(self.ready_hint)
        self.card_run = run

        card = Card(tr('Последний результат'))
        self.last_meta = label(tr('Результатов пока нет'), "small")
        self.last_number = big_number("—", "")
        self.last_bar = StackedBar()
        self.last_breakdown = label("", "small", wrap=True)
        card.body.addWidget(self.last_meta)
        card.body.addWidget(self.last_number)
        card.body.addWidget(self.last_bar)
        card.body.addWidget(self.last_breakdown)
        card.body.addStretch()
        self.last_open = button(tr('Открыть результат →'), "link", self.open_result)
        card.body.addWidget(self.last_open, 0, Qt.AlignLeft)
        self.card_last = card
        self._relayout(1200)
        return page

    def _relayout(self, width: int) -> None:
        """3 колонки на широком окне, 2 — на среднем, 1 — на узком."""
        columns = 3 if width >= 1060 else 2 if width >= 700 else 1
        if columns == self._columns:
            return
        self._columns = columns
        cards = (self.card_devices, self.card_table, self.card_access, self.card_run, self.card_last)
        for card in cards:
            self.grid.removeWidget(card)
        if columns == 3:
            places = [(0, 0, 1, 1), (0, 1, 1, 1), (0, 2, 1, 1), (1, 0, 1, 2), (1, 2, 1, 1)]
        elif columns == 2:
            places = [(0, 0, 1, 1), (0, 1, 1, 1), (1, 0, 1, 1), (2, 0, 1, 2), (1, 1, 1, 1)]
        else:
            places = [(0, 0, 1, 1), (1, 0, 1, 1), (2, 0, 1, 1), (3, 0, 1, 1), (4, 0, 1, 1)]
        for card, place in zip(cards, places):
            self.grid.addWidget(card, *place)
        for column in range(3):
            self.grid.setColumnStretch(column, 1 if column < columns else 0)
        for row in range(6):
            self.grid.setRowStretch(row, 0)
        self.grid.setRowStretch(max(p[0] for p in places) + 1, 1)

    def refresh(self, *, ips, table_path, table_info, pairs, users, last: data.ResultData | None, last_meta: str,
                retry: data.RetryPreview | None, vendors: dict, gitlab_enabled: bool, running: bool) -> None:
        # Устройства
        self.ip_count.number.setText(str(len(ips)))
        self.ip_count.caption.setText(_plural(len(ips), tr('IP-адрес'), tr('IP-адреса'), tr('IP-адресов')))
        self.ip_list.setText(" · ".join(ips[:3]) + (" …" if len(ips) > 3 else "") if ips else tr('Список пуст'))
        self.ip_vendors.setText(
            tr('С прошлого прогона: ') + " · ".join(f"{v} {n}" for v, n in sorted(vendors.items())) if vendors else "")
        self.ip_pill.set(tr('Готово'), "ok") if ips else self.ip_pill.set(tr('Не задано'), "warn")

        # com_table
        if table_info and table_info.valid:
            self.table_pill.set(tr('Готово'), "ok")
            self.table_count.number.setText(str(table_info.rows))
            self.table_count.caption.setText(_plural(table_info.rows, tr('связь'), tr('связи'), tr('связей')))
            source = tr(' · из {}').format(tr(table_info.source_hint)) if table_info.source_hint else ""
            self.table_meta.setText(tr('{}{} · изменён {}').format(Path(table_path).name, source, table_info.modified))
        else:
            self.table_pill.set(tr('Ошибка') if table_path else tr('Не выбран'), "bad" if table_path else "warn")
            self.table_count.number.setText("—")
            self.table_count.caption.setText("")
            self.table_meta.setText(table_info.error if table_info and table_path else tr('Выберите файл или создайте из ИК / КЖ'))
        note = table_info.server_source_rows if table_info and table_info.valid else 0
        self.table_note.setVisible(bool(note))
        if note:
            self.table_note.setText(tr('{} {}: источник — не коммутатор, проверка со стороны коммутатора').format(note, _plural(note, 'строка', 'строки', 'строк')))

        # Доступ
        self.access_count.number.setText(str(pairs))
        self.access_count.caption.setText(_plural(pairs, tr('пара логин/пароль'), tr('пары логин/пароль'), tr('пар логин/пароль')))
        self.access_meta.setText(" · ".join(users) if users else tr('Логин и пароль не заданы'))
        self.access_pill.set(tr('Готово'), "ok") if pairs else self.access_pill.set(tr('Не задано'), "warn")

        # Запуск
        ready = bool(ips and table_info and table_info.valid and pairs) and not running
        self.full_btn.setEnabled(ready)
        rows = table_info.rows if table_info and table_info.valid else 0
        self.full_btn.set_subtitle(f"{len(ips)} {_plural(len(ips), 'устройство', 'устройства', 'устройств')} · "
                                   f"{rows} {_plural(rows, 'связь', 'связи', 'связей')}")
        retry_ok = bool(retry and retry.problems and pairs and ips) and not running
        self.retry_btn.setEnabled(retry_ok)
        if retry and retry.problems:
            self.retry_btn.set_subtitle(
                tr('{} {} · опрос {} из {} {}').format(retry.problems, _plural(retry.problems, 'связь', 'связи', 'связей'), retry.devices, retry.total_devices, _plural(retry.total_devices, 'устройства', 'устройств', 'устройств')))
        else:
            self.retry_btn.set_subtitle(tr('нет проблем в последнем результате') if last else tr('сначала нужна полная проверка'))
        self.gitlab_check.setVisible(gitlab_enabled)
        missing = [name for name, ok in ((tr('устройства'), bool(ips)), ("com_table", bool(table_info and table_info.valid)),
                                         (tr('доступ'), bool(pairs))) if not ok]
        self.ready_hint.setText(tr('Не хватает: ') + ", ".join(missing) if missing else "")
        self.ready_hint.setVisible(bool(missing))

        # Последний результат
        if last:
            self.last_meta.setText(last_meta)
            self.last_number.number.setText(str(last.problems))
            set_tone(self.last_number.number, "bad" if last.problems else "ok")
            self.last_number.caption.setText(
                tr('{} из {}').format(_plural(last.problems, 'проблема', 'проблемы', 'проблем'), last.total) if last.problems
                else tr('проблем · все {} {} в норме').format(last.total, _plural(last.total, 'связь', 'связи', 'связей')))
            self.last_bar.set(last.ok, last.problems)
            top = sorted(last.status_counts.items(), key=lambda kv: -kv[1])[:4]
            self.last_breakdown.setText(" · ".join(f"{display_report_text(name)} — {count}" for name, count in top))
            self.last_open.setVisible(True)
        else:
            self.last_meta.setText(tr('Результатов пока нет'))
            self.last_number.number.setText("—")
            self.last_number.caption.setText("")
            self.last_bar.set(0, 0)
            self.last_breakdown.setText(tr('После проверки здесь появится сводка.'))
            self.last_open.setVisible(False)

    def show_running(self, running: bool) -> None:
        self.stack.setCurrentIndex(1 if running else 0)


# ---------------------------------------------------------------------------
class RunPanel(QWidget):
    COLUMNS = ["IP", "Hostname", "Вендор", "Этап", "Время", "Статус"]
    STATUS = {
        "queued": ("В очереди", "neutral"), "running": ("Сбор данных…", "info"),
        "ok": ("Готово", "ok"), "bad": ("Ошибка", "bad"), "cancelled": ("Отменено", "neutral"),
    }

    def __init__(self):
        super().__init__()
        self.setObjectName("Page")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 28)
        lay.setSpacing(18)

        head = Card(spacing=12, margins=(22, 18, 22, 18))
        top = QHBoxLayout()
        titles = QVBoxLayout()
        titles.setSpacing(2)
        self.title = label(tr('Проверка'), "title")
        self.subtitle = label("", "muted")
        titles.addWidget(self.title)
        titles.addWidget(self.subtitle)
        top.addLayout(titles, 1)
        self.stop = button(tr('Остановить'), "danger")
        top.addWidget(self.stop, 0, Qt.AlignTop)
        head.body.addLayout(top)
        self.counters = label("", "muted", wrap=True)
        head.body.addWidget(self.counters)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        head.body.addWidget(self.progress)
        lay.addWidget(head)

        card = Card(spacing=0, margins=(0, 0, 0, 0))
        self.table = QTableWidget(0, len(self.COLUMNS))
        self.table.setHorizontalHeaderLabels([tr(c) for c in self.COLUMNS])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        self.table.setShowGrid(False)
        self.table.setFocusPolicy(Qt.NoFocus)
        self.table.verticalHeader().setDefaultSectionSize(40)
        header = self.table.horizontalHeader()
        header.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        for column, width in enumerate((130, 170, 105, 0, 60, 195)):
            if width:
                self.table.setColumnWidth(column, width)
        header.setSectionResizeMode(3, QHeaderView.Stretch)
        card.body.addWidget(self.table, 1)
        foot = QHBoxLayout()
        foot.setContentsMargins(20, 10, 20, 12)
        foot.addWidget(label(tr('Ошибка одного устройства не останавливает проверку — его связи получат причину устройства.'), "small", wrap=True), 1)
        foot.addStretch()
        self.log_btn = button(tr('Журнал'), "link")
        self.debug_btn = button(tr('Папка диагностики'), "link")
        foot.addWidget(self.log_btn)
        foot.addSpacing(14)
        foot.addWidget(self.debug_btn)
        card.body.addLayout(foot)
        lay.addWidget(card, 1)

        self.rows: dict[str, int] = {}
        self.started: dict[str, float] = {}
        self.finished: dict[str, float] = {}
        self.counts = {"ok": 0, "bad": 0}
        self.run_started = 0.0
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self._tick)

    def begin(self, title: str, workers: int, debug: bool) -> None:
        self.title.setText(title)
        self.table.setRowCount(0)
        self.rows.clear()
        self.started.clear()
        self.finished.clear()
        self.counts = {"ok": 0, "bad": 0}
        self.workers = workers
        self.run_started = time.monotonic()
        self.stop.setEnabled(True)
        self.stop.setText(tr('Остановить'))
        self.debug_btn.setVisible(debug)
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self.subtitle.setText(tr('Подготовка…'))
        self.counters.setText("")
        self.timer.start()

    def stopping(self) -> None:
        self.stop.setEnabled(False)
        self.stop.setText(tr('Останавливаем…'))
        self.subtitle.setText(tr('Новые устройства не берутся, начатые доходят до конца'))

    def finish(self) -> None:
        self.timer.stop()
        self.stop.setEnabled(False)

    def _item(self, text: str, mono: bool = False, tone: str | None = None) -> QTableWidgetItem:
        item = QTableWidgetItem(text)
        if mono:
            item.setFont(theme.mono_font(9))
        if tone:
            item.setForeground(theme.color(tone))
        return item

    def _set_status(self, row: int, state: str, text: str | None = None) -> None:
        previous = self.table.cellWidget(row, 5)
        if previous is not None:
            previous.hide()
        caption, tone = self.STATUS[state]
        pill = Pill(tr(text or caption), tone)
        holder = QWidget()
        box = QHBoxLayout(holder)
        box.setContentsMargins(8, 0, 0, 0)
        box.addWidget(pill)
        box.addStretch()
        self.table.setCellWidget(row, 5, holder)

    def on_event(self, event: dict) -> None:
        kind = event.get("type")
        if kind == "plan":
            ips = event["ips"]
            hosts = event.get("hosts") or {}
            self.progress.setRange(0, max(1, len(ips)))
            self.table.setRowCount(len(ips))
            for row, ip in enumerate(ips):
                self.rows[ip] = row
                self.table.setItem(row, 0, self._item(ip, mono=True))
                self.table.setItem(row, 1, self._item(hosts.get(ip) or "—", tone=None if hosts.get(ip) else "faint"))
                self.table.setItem(row, 2, self._item("—", tone="faint"))
                self.table.setItem(row, 3, self._item("—", tone="faint"))
                self.table.setItem(row, 4, self._item(""))
                self._set_status(row, "queued")
        elif kind == "vendor":
            row = self.rows.get(event["ip"])
            if row is not None:
                self.table.setItem(row, 2, self._item(event["vendor"]))
        elif kind == "stage":
            ip, row = event["ip"], self.rows.get(event["ip"])
            if row is None:
                return
            if ip not in self.started:
                self.started[ip] = time.monotonic()
                self._set_status(row, "running", tr('Подключение…'))
            elif event["text"].startswith("Сбор"):
                self._set_status(row, "running")
            self.table.setItem(row, 3, self._item(tr(event["text"]).replace("Сбор: ", tr("Сбор") + ": ", 1), tone="muted"))
            if event["text"] == "Определение вендора":
                self.table.setItem(row, 2, self._item("—", tone="faint"))
        elif kind == "done":
            ip, row = event["ip"], self.rows.get(event["ip"])
            if row is None:
                return
            result = event["result"]
            self.finished[ip] = time.monotonic()
            self.table.setItem(row, 4, self._item(self._fmt(event.get("elapsed", 0)), tone="muted"))
            if result.get("vendor"):
                self.table.setItem(row, 2, self._item(result["vendor"]))
            if result.get("local_host"):
                self.table.setItem(row, 1, self._item(result["local_host"]))
            if result["status"] == "checked":
                self.counts["ok"] += 1
                detail = tr('LLDP {} · оптика {}').format(len(result.get('lldp') or []), len(result.get('signals') or []))
                if result.get("error"):
                    detail += " · " + result["error"]
                self.table.setItem(row, 3, self._item(detail, tone="muted"))
                self._set_status(row, "ok")
            elif result["status"] == "cancelled":
                self._set_status(row, "cancelled")
            else:
                from classes import reason_codes as RC
                self.counts["bad"] += 1
                self.table.setItem(row, 3, self._item((result.get("error") or "").splitlines()[0][:160]
                                                      if result.get("error") else "", tone="bad"))
                self._set_status(row, "bad", RC.status_text(result.get("reason_code") or RC.COMMAND_FAILED))
            done = self.counts["ok"] + self.counts["bad"]
            self.progress.setValue(done)
        self._update_counters()

    def _update_counters(self) -> None:
        total = len(self.rows)
        done = self.counts["ok"] + self.counts["bad"]
        running = len(self.started) - len(self.finished)
        queued = max(0, total - len(self.started))
        if total:
            self.subtitle.setText(tr('Опрошено {} из {} · {} {} · прошло {}').format(done, total, self.workers, _plural(self.workers, 'сессия', 'сессии', 'сессий'), self._fmt(time.monotonic() - self.run_started)))
        self.counters.setText(tr('Готово: {}    В работе: {}    Ошибки: {}    В очереди: {}').format(self.counts['ok'], max(running, 0), self.counts['bad'], queued))

    def _tick(self) -> None:
        now = time.monotonic()
        for ip, start in self.started.items():
            if ip not in self.finished and ip in self.rows:
                self.table.setItem(self.rows[ip], 4, self._item(self._fmt(now - start), tone="muted"))
        if self.stop.isEnabled():
            self._update_counters()

    @staticmethod
    def _fmt(seconds: float) -> str:
        seconds = int(seconds)
        return f"{seconds // 60}:{seconds % 60:02d}"


# ===========================================================================
# Результат
# ===========================================================================
class ResultModel(QAbstractTableModel):
    HEADERS = ["Локальный порт", "Статус", "Ожидается", "Фактически (LLDP)", "RX, dBm"]

    def __init__(self):
        super().__init__()
        self.rows: list[dict] = []

    def set_rows(self, rows: list[dict]) -> None:
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return len(self.HEADERS)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return tr(self.HEADERS[section])
        return None

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        row = self.rows[index.row()]
        column = index.column()
        status = row.get("status", "")
        if role == Qt.DisplayRole:
            if column == 0:
                return f"{row.get('local_host', '')}\n{row.get('local_port', '')}"
            if column == 2:
                return f"{row.get('remote_host', '')}\n{row.get('remote_port', '')}"
            if column == 3:
                host, port = row.get("current_remote_host", ""), row.get("current_remote_port", "")
                return f"{host}\n{port}" if host or port else tr('нет соседа')
            if column == 4:
                return data.optics_summary(row.get("current_RX"), row.get("status_RX"))
            if column == 1:
                return display_report_text(status).replace("; ", "\n")
        if role == Qt.FontRole and column in (0, 2, 3):
            return theme.port_font()
        if role == Qt.ForegroundRole:
            if column == 3 and not (row.get("current_remote_host") or row.get("current_remote_port")):
                return theme.color("faint")
            if column == 3 and status not in (data.OK_TEXT,) and any(
                    s.startswith("Другой") for s in data.split_status(status)):
                return theme.color("bad")
            if column == 1:
                parts = set(data.split_status(status))
                if parts == {data.OK_TEXT}:
                    return theme.color("ok")
                if parts <= (data.DEVICE_ERROR_TEXTS | {data.NOT_POLLED_TEXT}):
                    return theme.color("warn")
                return theme.color("bad")
            if column == 4 and row.get("status_RX") in ("BAD", "No Signal"):
                return theme.color("bad")
            if column == 4 and row.get("status_RX") == "No Data":
                return theme.color("warn")
            if column == 5:
                return theme.color("text_2")
        if role == Qt.ToolTipRole and column in (4, 5):
            return display_report_text(row.get("hint") or status)
        if role == Qt.TextAlignmentRole:
            return int(Qt.AlignLeft | Qt.AlignVCenter)
        return None


class ResultFilter(QSortFilterProxyModel):
    def __init__(self):
        super().__init__()
        self.mode = "problems"      # problems | all | <текст статуса>
        self.text = ""

    def set_mode(self, mode: str) -> None:
        self.mode = mode
        self.invalidateFilter()

    def set_text(self, text: str) -> None:
        self.text = text.strip().lower()
        self.invalidateFilter()

    def filterAcceptsRow(self, source_row, source_parent):
        row = self.sourceModel().rows[source_row]
        parts = data.split_status(row.get("status"))
        if self.mode == "problems" and parts == [data.OK_TEXT]:
            return False
        if self.mode == "optics_missing" and not data.optics_missing(row):
            return False
        if self.mode not in ("problems", "all", "optics_missing") and self.mode not in parts:
            return False
        if self.text:
            haystack = " ".join(str(row.get(key, "")) for key in (
                "local_host", "local_port", "remote_host", "remote_port", "current_remote_host",
                "local_rack", "remote_rack", "label", "hint")).lower()
            return self.text in haystack
        return True


class DetailsPanel(QFrame):
    """Детали выбранной связи: концы, статус, размещение, оптика по линиям, подсказка."""

    PLACE_FIELDS = (("Хост", "host"), ("Порт", "port"), ("Стойка", "rack"), ("Юнит", "unit"),
                    ("ПП", "ppp"), ("Кросс", "ppp_cross"))

    def __init__(self):
        super().__init__()
        self.setObjectName("Card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(12)
        lay.addWidget(label(tr('ДЕТАЛИ СВЯЗИ'), "eyebrow"))
        self.status = label(tr('Выберите строку слева'), "h2", wrap=True)
        lay.addWidget(self.status)

        self.place = QGridLayout()
        self.place.setHorizontalSpacing(12)
        self.place.setVerticalSpacing(6)
        self.place.setColumnStretch(1, 1)
        self.place.setColumnStretch(2, 1)
        lay.addLayout(self.place)

        self.actual = label("", "small", wrap=True)
        lay.addWidget(self.actual)

        self.optics_title = label(tr('Оптика, dBm'), "h2")
        lay.addWidget(self.optics_title)
        self.lanes = QGridLayout()
        self.lanes.setHorizontalSpacing(18)
        self.lanes.setVerticalSpacing(4)
        self.lanes.setColumnStretch(3, 1)
        lay.addLayout(self.lanes)
        self.lane_note = label("", "small", wrap=True)
        lay.addWidget(self.lane_note)

        self.hint_box = QFrame()
        self.hint_box.setObjectName("Hint")
        hint_lay = QVBoxLayout(self.hint_box)
        hint_lay.setContentsMargins(12, 8, 10, 8)
        hint_lay.setSpacing(2)
        hint_lay.addWidget(label(tr('Подсказка'), "small"))
        self.hint = label("", None, wrap=True)
        hint_lay.addWidget(self.hint)
        lay.insertWidget(2, self.hint_box)
        self.copy_btn = button(tr('Скопировать для монтажника'), None, self._copy)
        lay.insertWidget(3, self.copy_btn)
        self.port_status = Pill()
        lay.insertWidget(4, self.port_status, 0, Qt.AlignLeft)
        self.port_reason = label("", "small", wrap=True)
        self.port_reason.setTextFormat(Qt.PlainText)
        self.port_reason.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        lay.insertWidget(5, self.port_reason)
        lay.addStretch()
        self.show_row(None)

    def _copy(self):
        QApplication.clipboard().setText(self.copy_text)
        self.copy_btn.setText(tr('Скопировано'))

    @staticmethod
    def _clear(grid: QGridLayout) -> None:
        while grid.count():
            item = grid.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.deleteLater()

    @staticmethod
    def _value(text: str, mono: bool = False) -> QLabel:
        value = label(breakable(text) if text else "—", "port" if mono else None, wrap=True)
        value.setTextInteractionFlags(Qt.TextSelectableByMouse)
        if not text:
            value.setProperty("role", "small")
        return value

    def show_row(self, row: dict | None) -> None:
        self.copy_text = ""
        self.copy_btn.setText(tr('Скопировать для монтажника'))
        self.copy_btn.setVisible(bool(row))
        self._clear(self.place)
        self._clear(self.lanes)
        if not row:
            self.status.setText(tr('Выберите строку слева'))
            set_tone(self.status, None)
            for widget in (self.actual, self.optics_title, self.lane_note, self.hint_box,
                           self.port_status, self.port_reason):
                widget.setVisible(False)
            return

        status = row.get("status", "")
        parts = set(data.split_status(status))
        self.status.setText(display_report_text(status).replace("; ", "\n"))
        set_tone(self.status, "ok" if parts == {data.OK_TEXT} else
                 "warn" if parts <= (data.DEVICE_ERROR_TEXTS | {data.NOT_POLLED_TEXT}) else "bad")

        # Размещение: только поля, где есть значение хотя бы с одной стороны.
        self.place.addWidget(label("", "field"), 0, 0)
        self.place.addWidget(label(tr('Локально'), "field"), 0, 1)
        self.place.addWidget(label(tr('Ожидается'), "field"), 0, 2)
        line = 1
        for caption, key in self.PLACE_FIELDS:
            local, remote = str(row.get(f"local_{key}", "")), str(row.get(f"remote_{key}", ""))
            if not local and not remote:
                continue
            mono = key in ("host", "port")
            self.place.addWidget(label(tr(caption), "field"), line, 0, Qt.AlignTop)
            self.place.addWidget(self._value(local, mono), line, 1, Qt.AlignTop)
            self.place.addWidget(self._value(remote, mono), line, 2, Qt.AlignTop)
            line += 1
        cable = str(row.get("label", "")).strip()
        if cable:
            self.place.addWidget(label(tr('Кабель'), "field"), line, 0, Qt.AlignTop)
            self.place.addWidget(self._value(cable, True), line, 1, 1, 2, Qt.AlignTop)

        actual_host, actual_port = row.get("current_remote_host", ""), row.get("current_remote_port", "")
        self.actual.setVisible(True)
        self.actual.setText(tr('Фактически по LLDP: {}:{}').format(actual_host, actual_port) if actual_host or actual_port
                            else tr('Фактически по LLDP: соседа нет'))

        tx, rx = data.lanes(row.get("current_TX")), data.lanes(row.get("current_RX"))
        self.optics_title.setVisible(True)
        self.lane_note.setVisible(True)
        if tx or rx:
            count = max(len(tx), len(rx))
            for column, caption in enumerate((tr('Линия') if count > 1 else "", "TX", "RX")):
                self.lanes.addWidget(label(tr(caption), "field"), 0, column)
            for index in range(count):
                if count > 1:
                    self.lanes.addWidget(label(f"L{index + 1}", "field"), index + 1, 0)
                for column, values in ((1, tx), (2, rx)):
                    value = values[index] if index < len(values) else "—"
                    cell = label(value.replace("-", "−"), "mono")
                    if data.lane_bad(value):
                        cell.setProperty("tone", "bad")
                    self.lanes.addWidget(cell, index + 1, column)
            self.lane_note.setText(
                f"TX: {data.optics_summary(row.get('current_TX'), row.get('status_TX'))}\n"
                f"RX: {data.optics_summary(row.get('current_RX'), row.get('status_RX'))}"
            )
        else:
            self.lane_note.setText(tr('Данных об оптике нет'))

        hint = display_report_text(str(row.get("hint", "")).strip())
        self.hint_box.setVisible(bool(hint))
        self.hint.setText(hint)
        local = f"{row.get('local_host', '')} / {row.get('local_port', '')}"
        expected = f"{row.get('remote_host', '')} / {row.get('remote_port', '')}"
        locations = {}
        for side in ("local", "remote"):
            fields = []
            for caption, key in self.PLACE_FIELDS[2:]:
                value = str(row.get(f"{side}_{key}") or "").strip()
                if value:
                    fields.append(f"{tr(caption)}: {value}")
            locations[side] = ", ".join(fields)
        self.copy_text = "\n".join(filter(None, (
            local, locations["local"], display_report_text(status), tr('По проекту: {}').format(expected), locations["remote"],
            tr('Кабель: {}').format(cable) if cable else "", self.actual.text(), hint,
        )))
        port = str(row.get("port_status", "")).strip()
        self.port_status.setVisible(bool(port))
        self.port_reason.hide()
        state = port.lower()
        if state in {"up", "connected", "connect", "linkup", "link-up"}:
            self.port_status.set(tr('Порт UP'), "ok")
        elif state in {"disabled", "notconnect", "err-disabled", "link-down", "linkdown"} or "down" in state:
            self.port_status.set(tr('Порт DOWN'), "bad")
            reason = port.partition("(")[2].rstrip(")") if "(" in port else port
            if reason.strip().lower() not in ("", "down"):
                self.port_reason.setText(reason.strip())
                self.port_reason.show()
        else:
            self.port_status.set(tr('Статус порта'), "neutral")
            self.port_reason.setText(port)
            self.port_reason.setVisible(bool(port))


class ResultsPage(QWidget):
    open_excel = Signal()
    open_folder = Signal()
    retry = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("Page")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 20, 28, 24)
        lay.setSpacing(16)

        top = QHBoxLayout()
        self.caption = label("", "muted")
        lay.addWidget(self.caption)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr('Поиск: хост, порт, стойка, кабель'))
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(180)
        self.search.setMaximumWidth(300)
        top.addWidget(self.search, 1)
        top.addStretch()
        top.addWidget(button(tr('Папка'), None, self.open_folder))
        top.addWidget(button(tr('Открыть Excel'), None, self.open_excel))
        self.retry_btn = button(tr('Перепроверить проблемы'), "primary", self.retry)
        top.addWidget(self.retry_btn)
        self.details_btn = button(tr('Детали связи'), None, self._toggle_details)
        top.addWidget(self.details_btn)
        lay.addLayout(top)

        kpis = QHBoxLayout()
        kpis.setSpacing(14)
        self.kpi_total = KpiTile(tr('Связей'))
        self.kpi_ok = KpiTile(tr('Корректно'), "ok")
        self.kpi_bad = KpiTile(tr('Проблем'), "bad")
        self.kpi_np = KpiTile(tr('Не опрошено'), "warn")
        self.kpi_dev = KpiTile(tr('Устройства опрошены'))
        for tile in (self.kpi_total, self.kpi_ok, self.kpi_bad, self.kpi_np, self.kpi_dev):
            kpis.addWidget(tile)
        lay.addLayout(kpis)

        # Фильтры переносятся на следующую строку и не растягивают окно.
        self.chips_box = QWidget()
        self.chips_row = FlowLayout(self.chips_box, spacing=8)
        self.chip_group = QButtonGroup(self)
        self.chip_group.setExclusive(True)
        self.chips: list = []
        lay.addWidget(self.chips_box)

        body = QSplitter(Qt.Horizontal)
        body.setChildrenCollapsible(False)
        body.setHandleWidth(12)
        table_card = Card(spacing=0, margins=(0, 0, 0, 0))
        self.model = ResultModel()
        self.proxy = ResultFilter()
        self.proxy.setSourceModel(self.model)
        self.view = QTableView()
        self.view.setModel(self.proxy)
        self.view.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.view.setSelectionMode(QAbstractItemView.SingleSelection)
        self.view.setShowGrid(False)
        self.view.setWordWrap(True)
        self.view.verticalHeader().setVisible(False)
        self.view.verticalHeader().setDefaultSectionSize(72)
        header = self.view.horizontalHeader()
        header.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        for column, width in enumerate((125, 158, 125, 135, 105)):
            self.view.setColumnWidth(column, width)
        header.setStretchLastSection(True)
        header.setMinimumSectionSize(70)
        table_card.body.addWidget(self.view)
        self.empty = label("", "muted")
        self.empty.setAlignment(Qt.AlignCenter)
        table_card.body.addWidget(self.empty)
        body.addWidget(table_card)
        self.details = DetailsPanel()
        details_scroll = self.details_scroll = QScrollArea()
        details_scroll.setWidgetResizable(True)
        details_scroll.setFrameShape(QFrame.NoFrame)
        details_scroll.setWidget(self.details)
        details_scroll.setMinimumWidth(290)
        body.addWidget(details_scroll)
        body.setStretchFactor(0, 1)
        body.setStretchFactor(1, 0)
        body.setSizes([820, 340])
        lay.addWidget(body, 1)

        self.search.textChanged.connect(self._on_search)
        self.view.selectionModel().currentRowChanged.connect(self._on_row)
        self.result: data.ResultData | None = None

    def _toggle_details(self) -> None:
        self.details_scroll.setVisible(self.details_scroll.isHidden())

    def show_result(self, result: data.ResultData | None, caption: str, retry_text: str | None) -> None:
        self.result = result
        self.caption.setText(caption)
        self.retry_btn.setVisible(bool(retry_text))
        if retry_text:
            self.retry_btn.setText(retry_text)
        rows = result.all.to_dict("records") if result is not None else []
        self.model.set_rows(rows)
        if result is None:
            for tile in (self.kpi_total, self.kpi_ok, self.kpi_bad, self.kpi_np, self.kpi_dev):
                tile.set("—")
        else:
            self.kpi_total.set(result.total)
            self.kpi_ok.set(result.ok, "ok")
            self.kpi_bad.set(result.problems, "bad" if result.problems else "ok")
            self.kpi_np.set(result.not_polled, "warn" if result.not_polled else None)
            self.kpi_dev.set(f"{result.devices_checked} / {result.devices_total}" if result.devices_total else "—")
        self._build_chips(result)
        self._after_filter()

    def _build_chips(self, result) -> None:
        for btn in self.chips:
            self.chip_group.removeButton(btn)
            btn.deleteLater()
        self.chips = []
        while self.chips_row.count():
            self.chips_row.takeAt(0)
        if result is None:
            return
        chips = [("problems", tr('Все проблемы · {}').format(result.problems))]
        order = sorted(result.status_counts.items(), key=lambda kv: -kv[1])
        chips += [(name, f"{display_report_text(name)} · {count}") for name, count in order]
        missing = sum(data.optics_missing(row) for row in self.model.rows)
        if missing:
            chips.append(("optics_missing", tr('Нет данных оптики · {}').format(missing)))
        chips.append(("all", tr('Все связи · {}').format(result.total)))
        for index, (mode, text) in enumerate(chips):
            chip = button(text, "chip")
            chip.setProperty("filterMode", mode)
            chip.setCheckable(True)
            chip.clicked.connect(lambda _=False, m=mode: self._on_chip(m))
            self.chip_group.addButton(chip)
            self.chips.append(chip)
            self.chips_row.addWidget(chip)
            if index == 0:
                chip.setChecked(True)
        self.chips_box.updateGeometry()
        self.proxy.set_mode("problems" if result.problems else "all")
        if not result.problems:
            self.chips[-1].setChecked(True)

    def _on_chip(self, mode: str) -> None:
        self.proxy.set_mode(mode)
        self._after_filter()

    def _on_search(self, text: str) -> None:
        self.proxy.set_text(text)
        self._after_filter()

    def _after_filter(self) -> None:
        count = self.proxy.rowCount()
        self.view.setVisible(count > 0)
        self.empty.setVisible(count == 0)
        if self.result is None:
            self.empty.setText(tr('Результатов пока нет — запустите проверку'))
        elif count == 0:
            self.empty.setText(tr('Ничего не найдено') if self.proxy.text else tr('Проблем нет — все связи в норме'))
        if count:
            self.view.selectRow(0)
        else:
            self.details.show_row(None)

    def _on_row(self, current, _previous) -> None:
        if not current.isValid():
            self.details.show_row(None)
            return
        source = self.proxy.mapToSource(current)
        self.details.show_row(self.model.rows[source.row()])


# ===========================================================================
# История
# ===========================================================================
class HistoryPage(QWidget):
    open_in_app = Signal(object)    # run dict
    open_excel = Signal(object)
    retry_from = Signal(object)

    COLUMNS = ["Run", "Дата", "Тип", "Связей", "Проблем", "Устройства", "Статус"]

    def __init__(self):
        super().__init__()
        self.setObjectName("Page")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 28)
        lay.setSpacing(18)
        card = Card()
        head = QHBoxLayout()
        head.addWidget(label(tr('Путь к нулю проблем'), "h2"))
        self.chart_caption = label("", "muted")
        head.addWidget(self.chart_caption)
        head.addStretch()
        card.body.addLayout(head)
        self.chart = ProblemsChart()
        card.body.addWidget(self.chart)
        lay.addWidget(card)

        table_card = Card(spacing=0, margins=(0, 0, 0, 0))
        self.table = QTableWidget(0, len(self.COLUMNS))
        self.table.setHorizontalHeaderLabels([tr(c) for c in self.COLUMNS])
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(40)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setShowGrid(False)
        header = self.table.horizontalHeader()
        header.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        for column, width in enumerate((110, 130, 80, 90, 90, 0, 120)):
            if width:
                self.table.setColumnWidth(column, width)
        header.setSectionResizeMode(5, QHeaderView.Stretch)
        self.table.doubleClicked.connect(lambda _index: self._emit(self.open_in_app))
        table_card.body.addWidget(self.table, 1)
        actions = QHBoxLayout()
        actions.setContentsMargins(16, 10, 16, 12)
        self.btn_view = button(tr('Показать в «Результат»'), None, lambda: self._emit(self.open_in_app))
        self.btn_excel = button(tr('Открыть Excel'), None, lambda: self._emit(self.open_excel))
        self.btn_retry = button(tr('Retry от этого прогона'), "primary", lambda: self._emit(self.retry_from))
        actions.addWidget(self.btn_view)
        actions.addWidget(self.btn_excel)
        actions.addStretch()
        actions.addWidget(self.btn_retry)
        table_card.body.addLayout(actions)
        lay.addWidget(table_card, 1)
        self.runs: list[dict] = []
        self.table.itemSelectionChanged.connect(self._update_buttons)

    def show_runs(self, runs: list[dict], available: bool) -> None:
        self.runs = runs
        self.table.setRowCount(len(runs))
        chart = []
        for row, run in enumerate(runs):
            summary = run.get("summary") or {}
            created = run.get("created_at", "")
            try:
                created = datetime.fromisoformat(created).astimezone().strftime("%d.%m %H:%M")
            except (TypeError, ValueError):
                created = str(created)[:16]
            problems = summary.get("Требуют внимания", "")
            checked, skipped = run.get("checked"), run.get("skipped")
            devices = tr('{} опрошено').format(checked) + (tr(' · {} с ошибкой').format(skipped) if skipped else "") if checked is not None else ""
            status = {"completed": tr('Готово'), "failed": tr('Ошибка'), "running": tr('Выполняется')}.get(run.get("status"), run.get("status", ""))
            if run.get("status") == "failed" and run.get("error"):
                status = tr('Остановлено') if "Остановлено" in run["error"] else tr('Ошибка')
            values = [run.get("run_id", ""), created, "Retry" if run.get("retry") else "Full",
                      summary.get("Всего связей", ""), problems, devices, status]
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                if column == 0:
                    item.setFont(theme.mono_font(9))
                if column == 4 and problems != "":
                    item.setForeground(theme.color("bad" if problems else "ok"))
                if column == 6 and run.get("status") != "completed":
                    item.setForeground(theme.color("bad" if run.get("status") == "failed" else "accent"))
                self.table.setItem(row, column, item)
            if run.get("status") == "completed" and problems != "":
                chart.append((f"{run.get('run_id', '')} · {'Retry' if run.get('retry') else 'Full'}", int(problems)))
        chart.reverse()
        self.chart.set_items(chart)
        self.chart_caption.setText(
            f"{len(chart)} {_plural(len(chart), 'прогон', 'прогона', 'прогонов')}" if available
            else tr('История доступна для объектов'))
        if runs:
            self.table.selectRow(0)
        self._update_buttons()

    def _selected(self) -> dict | None:
        row = self.table.currentRow()
        return self.runs[row] if 0 <= row < len(self.runs) else None

    def _update_buttons(self) -> None:
        run = self._selected()
        has_result = bool(run and run.get("result_file"))
        for btn in (self.btn_view, self.btn_excel, self.btn_retry):
            btn.setEnabled(has_result)

    def _emit(self, signal) -> None:
        run = self._selected()
        if run and run.get("result_file"):
            signal.emit(run)
