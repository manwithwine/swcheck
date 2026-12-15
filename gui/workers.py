"""Фоновые задачи GUI: прогон проверки и публикация в GitLab.

Сигналы Qt из рабочего потока доставляются в GUI-поток автоматически
(queued connection), поэтому слоты окна безопасно трогают виджеты.
"""
from __future__ import annotations

from classes.i18n import tr

import io
import sys
import threading
import traceback
from contextlib import redirect_stdout

from PySide6.QtCore import QObject, QRunnable, Signal


class CheckSignals(QObject):
    event = Signal(object)        # dict из main.main(event_callback=...)
    finished = Signal(object)     # dict: result_file, checked, skipped, log, debug_dir
    failed = Signal(str, str)     # message, log
    cancelled = Signal(str)       # log


class _TeeLog(io.StringIO):
    """Захват журнала движка (print) для окна «Журнал»."""


class CheckWorker(QRunnable):
    def __init__(self, *, com_table_path: str, ip_file, retry_only: bool, workers: int, debug: bool,
                 debug_dir=None, output_dir=None, output_name=None, hosts_hint_file=None):
        super().__init__()
        self.kwargs = dict(
            retry_only=retry_only, workers=workers, ip_file=ip_file, debug=debug, debug_dir=debug_dir,
            output_dir=output_dir, output_name=output_name, hosts_hint_file=hosts_hint_file,
        )
        self.com_table_path = com_table_path
        self.cancel_event = threading.Event()
        self.signals = CheckSignals()

    def cancel(self) -> None:
        self.cancel_event.set()

    def run(self) -> None:
        log = _TeeLog()
        try:
            import main as engine
            with redirect_stdout(log):
                result_file, checked, skipped = engine.main(
                    self.com_table_path,
                    event_callback=self.signals.event.emit,
                    cancel_event=self.cancel_event,
                    **self.kwargs,
                )
            if not result_file:
                self.signals.failed.emit(tr('Проверка не выполнена: нет устройств для опроса.'), log.getvalue())
                return
            self.signals.finished.emit({
                "result_file": str(result_file), "checked": checked, "skipped": skipped,
                "log": log.getvalue(), "debug_dir": self.kwargs.get("debug_dir"),
            })
        except Exception as exc:  # noqa: BLE001 — показываем пользователю, traceback в журнале
            import main as engine
            if isinstance(exc, engine.RunCancelled):
                self.signals.cancelled.emit(log.getvalue() + f"\n{exc}")
                return
            self.signals.failed.emit(str(exc) or exc.__class__.__name__, log.getvalue() + "\n" + traceback.format_exc())


class PublishSignals(QObject):
    finished = Signal(object)
    failed = Signal(str)


class PublishWorker(QRunnable):
    def __init__(self, settings, result_file, project, retry, checked, skipped):
        super().__init__()
        self.args = (settings, result_file, project)
        self.kwargs = dict(retry=retry, checked=checked, skipped=skipped)
        self.signals = PublishSignals()

    def run(self) -> None:
        try:
            from classes.integrations import publish_run
            self.signals.finished.emit(publish_run(*self.args, **self.kwargs))
        except Exception:  # noqa: BLE001
            self.signals.failed.emit(traceback.format_exc())


def _stdout_safe() -> None:
    """В оконной сборке PyInstaller sys.stdout = None; print() это переживает,
    но redirect_stdout должен иметь куда вернуть поток."""
    if sys.stdout is None:
        sys.stdout = io.StringIO()


_stdout_safe()
