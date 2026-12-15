"""Диалоги GUI."""
from __future__ import annotations

from classes.i18n import get_language, tr

import ipaddress

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFileDialog, QGridLayout, QHBoxLayout, QLineEdit, QMessageBox,
    QPlainTextEdit, QVBoxLayout, QWidget,
)

from gui import data, theme
from gui.widgets import Card, button, label


class BaseDialog(QDialog):
    def __init__(self, parent, title: str, size=(560, 440)):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setWindowIcon(theme.app_icon())
        self.resize(*size)
        self.setModal(True)
        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(24, 22, 24, 20)
        self.root.setSpacing(12)
        self.root.addWidget(label(title, "title"))

    def add_actions(self, ok_text: str = "Сохранить", on_ok=None) -> None:
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(button(tr('Отмена'), None, self.reject))
        ok = button(tr(ok_text), "primary", on_ok or self.accept)
        ok.setDefault(True)
        row.addWidget(ok)
        self.root.addLayout(row)


class IpDialog(BaseDialog):
    def __init__(self, parent, ips: list[str]):
        super().__init__(parent, tr('Устройства для проверки'), (520, 520))
        self.root.addWidget(label(tr('Один IP-адрес управления на строку. Пустые строки и пробелы игнорируются.'), "muted", wrap=True))
        self.editor = QPlainTextEdit("\n".join(ips))
        self.editor.setProperty("role", "code")
        self.editor.setPlaceholderText("10.10.4.11\n10.10.4.12")
        self.root.addWidget(self.editor, 1)
        self.add_actions(on_ok=self._validate)

    def values(self) -> list[str]:
        seen, result = set(), []
        for line in self.editor.toPlainText().splitlines():
            value = line.strip()
            if value and value not in seen:
                seen.add(value)
                result.append(value)
        return result

    def _validate(self):
        values = self.values()
        if not values:
            QMessageBox.warning(self, tr('IP-адреса'), tr('Введите хотя бы один IP-адрес.'))
            return
        bad = []
        for value in values:
            try:
                ipaddress.ip_address(value)
            except ValueError:
                bad.append(value)
        if bad:
            answer = QMessageBox.question(
                self, tr('IP-адреса'),
                tr('Не похожи на IP-адрес:\n') + "\n".join(bad[:10]) + tr('\n\nСохранить как есть (например, это DNS-имена)?'),
            )
            if answer != QMessageBox.Yes:
                return
        self.accept()


class CredentialsDialog(BaseDialog):
    def __init__(self, parent):
        super().__init__(parent, tr('Доступ к устройствам'), (520, 420))
        self.root.addWidget(label(
            tr('Сначала пробуется основная пара. Резервная — если основная не подошла. Хранятся в файле .env в каталоге данных SWCHECK.'), "muted", wrap=True))
        pairs = data.load_credentials()
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)
        self.fields = []
        for row, (caption, (user, password)) in enumerate(zip((tr('Основная пара'), tr('Резервная пара · опционально')), pairs)):
            grid.addWidget(label(caption, "small"), row * 2, 0, 1, 2)
            u = QLineEdit(user)
            u.setPlaceholderText(tr('Логин'))
            p = QLineEdit(password)
            p.setPlaceholderText(tr('Пароль'))
            p.setEchoMode(QLineEdit.Password)
            grid.addWidget(u, row * 2 + 1, 0)
            grid.addWidget(p, row * 2 + 1, 1)
            self.fields.append((u, p))
        self.root.addLayout(grid)
        self.show_pw = QCheckBox(tr('Показать пароли'))
        self.show_pw.toggled.connect(self._toggle)
        self.root.addWidget(self.show_pw)
        self.root.addStretch()
        self.add_actions(on_ok=self._save)

    def _toggle(self, visible: bool):
        for _, p in self.fields:
            p.setEchoMode(QLineEdit.Normal if visible else QLineEdit.Password)

    def _save(self):
        pairs = [(u.text().strip(), p.text()) for u, p in self.fields]
        if not pairs[0][0] or not pairs[0][1]:
            QMessageBox.warning(self, tr('Доступ'), tr('Для основной пары укажите и логин, и пароль.'))
            return
        if bool(pairs[1][0]) != bool(pairs[1][1]):
            QMessageBox.warning(self, tr('Доступ'), tr('Для резервной пары заполните оба поля или оставьте оба пустыми.'))
            return
        data.save_credentials(pairs)
        self.accept()


class SettingsDialog(BaseDialog):

    def __init__(self, parent):
        super().__init__(parent, tr('Настройки'), (640, 640))
        from classes.integrations import load_integrations

        self.integrations = load_integrations()
        config = data.load_gui_config()

        view = Card(tr('Оформление'))
        row = QHBoxLayout()
        row.addWidget(label(tr('Тема'), "muted"))
        self.theme_box = QComboBox()
        for key, title in theme.THEME_TITLES:
            self.theme_box.addItem(tr(title), key)
        saved = theme.canonical(config.get("theme", "system"))
        self.theme_box.setCurrentIndex(max(0, self.theme_box.findData(saved)))
        row.addWidget(self.theme_box)
        row.addStretch()
        view.body.addLayout(row)
        language = QHBoxLayout()
        language.addWidget(label(tr("Язык"), "muted"))
        self.language_box = QComboBox()
        self.language_box.addItem("Русский", "ru")
        self.language_box.addItem("English", "en")
        self.language_box.setCurrentIndex(self.language_box.findData(get_language()))
        self.language_box.setEnabled(not getattr(parent, "worker", None))
        language.addWidget(self.language_box)
        language.addStretch()
        view.body.addLayout(language)
        self.root.addWidget(view)

        gl = self.integrations["gitlab"]
        card = Card(tr('GitLab · опционально'))
        self.gl_enabled = QCheckBox(tr('Публиковать результаты в GitLab (Generic Package + Issue объекта)'))
        self.gl_auto = QCheckBox(tr('Публиковать каждый завершённый прогон автоматически'))
        self.gl_issue = QCheckBox(tr('Вести одну Issue с историей проверок объекта'))
        self.gl_url = QLineEdit(gl.get("url", ""))
        self.gl_url.setPlaceholderText("https://gitlab.example.local")
        self.gl_project = QLineEdit(str(gl.get("project_id", "")))
        self.gl_project.setPlaceholderText("Project ID")
        self.gl_token = QLineEdit(gl.get("token", ""))
        self.gl_token.setPlaceholderText("Project Access Token (scope api)")
        self.gl_token.setEchoMode(QLineEdit.Password)
        self.gl_enabled.setChecked(bool(gl.get("enabled")))
        self.gl_auto.setChecked(bool(gl.get("auto_publish")))
        self.gl_issue.setChecked(bool(gl.get("create_issue", True)))
        for widget in (self.gl_enabled, self.gl_auto, self.gl_issue, self.gl_url, self.gl_project, self.gl_token):
            card.body.addWidget(widget)
        test_row = QHBoxLayout()
        self.gl_status = label(tr('Не проверено'), "small")
        test_row.addWidget(self.gl_status, 1)
        test_row.addWidget(button(tr('Проверить'), None, self._test_gitlab))
        card.body.addLayout(test_row)
        self.root.addWidget(card)

        nb = self.integrations["netbox"]
        card = Card(tr('NetBox · подготовлено, в проверке пока не используется'))
        self.nb_enabled = QCheckBox(tr('Использовать NetBox'))
        self.nb_url = QLineEdit(nb.get("url", ""))
        self.nb_url.setPlaceholderText("https://netbox.example.local")
        self.nb_token = QLineEdit(nb.get("token", ""))
        self.nb_token.setPlaceholderText("API token")
        self.nb_token.setEchoMode(QLineEdit.Password)
        self.nb_enabled.setChecked(bool(nb.get("enabled")))
        for widget in (self.nb_enabled, self.nb_url, self.nb_token):
            card.body.addWidget(widget)
        self.root.addWidget(card)
        self.root.addStretch()
        self.add_actions(on_ok=self._save)

    def _current(self) -> dict:
        return {
            "netbox": {"enabled": self.nb_enabled.isChecked(), "url": self.nb_url.text().strip(),
                       "token": self.nb_token.text().strip()},
            "gitlab": {"enabled": self.gl_enabled.isChecked(), "url": self.gl_url.text().strip(),
                       "project_id": self.gl_project.text().strip(), "token": self.gl_token.text().strip(),
                       "auto_publish": self.gl_auto.isChecked(), "create_issue": self.gl_issue.isChecked()},
        }

    def _test_gitlab(self):
        from classes.integrations import test_gitlab
        ok, message = test_gitlab(self._current()["gitlab"])
        self.gl_status.setText(("✓ " if ok else "✕ ") + message)
        self.gl_status.setProperty("tone", "ok" if ok else "bad")
        self.gl_status.style().unpolish(self.gl_status)
        self.gl_status.style().polish(self.gl_status)

    def selected_theme(self) -> str:
        return self.theme_box.currentData()

    def _save(self):
        from classes.integrations import save_integrations
        save_integrations(self._current())
        data.save_gui_config(theme=self.selected_theme())
        self.accept()


class NewObjectDialog(BaseDialog):
    def __init__(self, parent):
        super().__init__(parent, tr('Новый объект'), (560, 360))
        self.root.addWidget(label(
            tr('Объект — площадка или этап проекта: свой com_table, список IP и история прогонов.'), "muted", wrap=True))
        self.root.addWidget(label(tr('Название'), "small"))
        self.name = QLineEdit()
        self.name.setPlaceholderText(tr('Например: SKALA-POD4'))
        self.root.addWidget(self.name)
        self.root.addWidget(label(tr('com_table · можно добавить позже'), "small"))
        row = QHBoxLayout()
        self.table = QLineEdit()
        self.table.setPlaceholderText(tr('Путь к com_table.xlsx'))
        row.addWidget(self.table, 1)
        row.addWidget(button(tr('Выбрать…'), None, self._pick))
        self.root.addLayout(row)
        self.root.addStretch()
        self.add_actions(tr('Создать'), self._check)

    def _pick(self):
        path, _ = QFileDialog.getOpenFileName(self, "com_table", "", "Excel (*.xlsx)")
        if path:
            self.table.setText(path)

    def _check(self):
        if not self.name.text().strip():
            QMessageBox.warning(self, tr('Новый объект'), tr('Укажите название объекта.'))
            return
        self.accept()


class LogDialog(BaseDialog):
    def __init__(self, parent, text: str):
        super().__init__(parent, tr('Журнал проверки'), (900, 620))
        view = QPlainTextEdit(text or tr('Журнал пуст.'))
        view.setReadOnly(True)
        view.setProperty("role", "code")
        view.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.root.addWidget(view, 1)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(button(tr('Закрыть'), "primary", self.accept))
        self.root.addLayout(row)


HELP_TEXT = """\
Рабочий цикл: ИК / КЖ → com_table → проверка → проблемы → исправление → retry → 0 проблем.

1. Объект. Создайте объект для площадки или этапа: у него свой com_table, список IP и история.
   Режим «Без объекта» — разовая проверка: результат сохраняется рядом с com_table.

2. Подготовка.
   • Устройства — IP управления коммутаторов, по одному на строку.
   • Ожидаемая коммутация — готовый com_table или «Создать из ИК / КЖ».
   • Доступ — основная и резервная пары логин/пароль.

3. Проверка. «Полная проверка» опрашивает все устройства. Во время прогона видно этап каждого
   устройства; ошибка одного устройства не останавливает остальные. «Остановить» — начатые
   устройства дорабатывают, результат не создаётся.

4. Результат. Фильтры по статусам, поиск, справа — детали связи: стойка, ПП, сигнал по линиям,
   подсказка, где искать проблему. Полный отчёт — «Открыть Excel» (листы «Проблемы», «Все связи»,
   «Устройства», «Вне плана»).

5. Retry. «Перепроверить проблемы» берёт строки Problems последнего результата и опрашивает
   только связанные с ними устройства. Вендор берётся из прошлого результата.

Строки «сервер → коммутатор» из КЖ проверяются со стороны коммутатора и в результате
записываются от его имени.
"""


class HelpDialog(BaseDialog):
    def __init__(self, parent):
        super().__init__(parent, tr('Как пользоваться SWCHECK'), (760, 600))
        view = QPlainTextEdit(tr(HELP_TEXT))
        view.setReadOnly(True)
        self.root.addWidget(view, 1)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(button(tr('Закрыть'), "primary", self.accept))
        self.root.addLayout(row)


def import_commutation(parent, target_path=None) -> str | None:
    """Создать com_table из ИК / КЖ. Возвращает путь сохранённого файла или None."""
    import pandas as pd
    from classes.tk_parser import extract_commutation_data

    paths, _ = QFileDialog.getOpenFileNames(parent, tr('Выбрать ИК или КЖ'), "", "Excel (*.xlsx *.xlsm)")
    if not paths:
        return None
    rows, detected, errors = extract_commutation_data(paths)
    if not rows:
        QMessageBox.warning(parent, tr('Формат не распознан'),
                            tr('Не удалось получить данные коммутации.\n\n') + "\n".join(errors[:8]))
        return None
    out = target_path
    if not out:
        out, _ = QFileDialog.getSaveFileName(parent, tr('Сохранить com_table'), "com_table.xlsx", "Excel (*.xlsx)")
        if not out:
            return None
        if not out.lower().endswith(".xlsx"):
            out += ".xlsx"
    with pd.ExcelWriter(out, engine="openpyxl") as writer:
        pd.DataFrame(rows).to_excel(writer, index=False, sheet_name="Коммутация")
    if errors:
        QMessageBox.information(parent, "com_table", tr('Создано связей: {} ({}).\n\nНе распознано:\n').format(len(rows), ', '.join(sorted(detected))) + "\n".join(errors[:8]))
    return str(out)
