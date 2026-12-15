"""Небольшие переиспользуемые виджеты. Стили — в theme.build_qss()."""
from __future__ import annotations

from classes.i18n import tr

from PySide6.QtCore import QPoint, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QLayout, QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from app_paths import resource_path
from gui import theme


def repolish(widget: QWidget) -> None:
    """Применить QSS после смены динамического свойства."""
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


def label(text: str = "", role: str | None = None, tone: str | None = None, wrap: bool = False) -> QLabel:
    lab = QLabel(text)
    if role:
        lab.setProperty("role", role)
    if tone:
        lab.setProperty("tone", tone)
    lab.setWordWrap(wrap)
    return lab


def set_tone(lab: QLabel, tone: str | None) -> None:
    lab.setProperty("tone", tone or "")
    repolish(lab)


def button(text: str, kind: str | None = None, handler=None) -> QPushButton:
    btn = QPushButton(text)
    if kind:
        btn.setProperty("kind", kind)
    btn.setCursor(Qt.PointingHandCursor)
    if handler:
        btn.clicked.connect(handler)
    return btn


class Pill(QLabel):
    def __init__(self, text: str = "", tone: str = "neutral"):
        super().__init__(text)
        self.setAlignment(Qt.AlignCenter)
        self.set(text, tone)

    def set(self, text: str, tone: str = "neutral") -> None:
        self.setText(text)
        self.setProperty("pill", tone)
        repolish(self)


class Card(QFrame):
    """Карточка с заголовком (и, опционально, плашкой справа)."""

    def __init__(self, title: str | None = None, pill: Pill | None = None, spacing: int = 10, margins=(20, 18, 20, 18)):
        super().__init__()
        self.setObjectName("Card")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(*margins)
        self.body.setSpacing(spacing)
        if title:
            head = QHBoxLayout()
            head.addWidget(label(title, "h2"))
            head.addStretch()
            if pill is not None:
                head.addWidget(pill)
            self.body.addLayout(head)


def big_number(value: str, caption: str) -> QWidget:
    """«487 связей»: крупное число + подпись на одной линии."""
    box = QWidget()
    row = QHBoxLayout(box)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(8)
    number = label(value, "big")
    cap = label(caption, "muted")
    row.addWidget(number, 0, Qt.AlignBottom)
    row.addWidget(cap, 0, Qt.AlignBottom)
    row.addStretch()
    box.number, box.caption = number, cap
    return box


class KpiTile(QFrame):
    def __init__(self, caption: str, tone: str | None = None):
        super().__init__()
        self.setObjectName("Card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(2)
        lay.addWidget(label(caption, "small"))
        self.value = label("—", "big", tone)
        lay.addWidget(self.value)

    def set(self, value, tone: str | None = None) -> None:
        self.value.setText(str(value))
        set_tone(self.value, tone)


class TwoLineButton(QPushButton):
    """Большая кнопка запуска: заголовок + пояснение.

    Текст рисуется самой кнопкой (не вложенными QLabel): так он не обрезается
    отступами QSS и всегда имеет контрастный цвет из темы.
    """

    def __init__(self, title: str, subtitle: str, accent: bool):
        super().__init__()
        self.setProperty("kind", "run")
        self.setProperty("accent", "true" if accent else "false")
        self.accent = accent
        self.title_text = title
        self.subtitle_text = subtitle
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMinimumHeight(84)
        self.setAccessibleName(title)

    def set_subtitle(self, text: str) -> None:
        self.subtitle_text = text
        self.setToolTip(text)
        self.update()

    def sizeHint(self):
        return QSize(260, 84)

    def paintEvent(self, _event):
        from PySide6.QtGui import QFont, QFontMetrics
        from PySide6.QtWidgets import QStyle, QStyleOptionButton

        painter = QPainter(self)
        option = QStyleOptionButton()
        self.initStyleOption(option)
        option.text = ""
        self.style().drawControl(QStyle.CE_PushButtonBevel, option, painter, self)

        t = theme.current()
        if not self.isEnabled():
            title_color, sub_color = t["faint"], t["faint"]
        elif self.accent:
            title_color, sub_color = t["on_primary"], t["on_primary_sub"]
        else:
            title_color, sub_color = t["secondary_title"], t["secondary_sub"]

        rect = self.rect().adjusted(20, 0, -20, 0)
        title_font = QFont(self.font())
        title_font.setPointSizeF(13)
        title_font.setBold(True)
        sub_font = QFont(self.font())
        sub_font.setPointSizeF(9.5)
        title_h = QFontMetrics(title_font).height()
        sub_h = QFontMetrics(sub_font).height()
        top = (self.height() - title_h - 4 - sub_h) // 2

        painter.setRenderHint(QPainter.TextAntialiasing)
        painter.setFont(title_font)
        painter.setPen(QColor(title_color))
        painter.drawText(QRect(rect.left(), top, rect.width(), title_h), Qt.AlignLeft | Qt.AlignVCenter,
                         QFontMetrics(title_font).elidedText(self.title_text, Qt.ElideRight, rect.width()))
        painter.setFont(sub_font)
        painter.setPen(QColor(sub_color))
        painter.drawText(QRect(rect.left(), top + title_h + 4, rect.width(), sub_h), Qt.AlignLeft | Qt.AlignVCenter,
                         QFontMetrics(sub_font).elidedText(self.subtitle_text, Qt.ElideRight, rect.width()))


class AppMark(QWidget):
    """Значок SWCHECK (assets/icon.png, пиксель-арт 32x32, сохранён в 256x256).

    При 32 px и масштабе экрана 100% уменьшение ровно в 8 раз даёт чёткие пиксели;
    при других масштабах Qt сглаживает — без «рваных» пикселей.
    """

    def __init__(self, size: int = 32):
        super().__init__()
        self.setFixedSize(size, size)
        self._pixmap = QPixmap(resource_path("assets/icon.png"))

    def paintEvent(self, _event):
        if self._pixmap.isNull():
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawPixmap(self.rect(), self._pixmap)


class FlowLayout(QLayout):
    """Раскладка «в строку с переносом» (кнопки-фильтры не растягивают окно)."""

    def __init__(self, parent=None, spacing: int = 8):
        super().__init__(parent)
        self._items = []
        self._spacing = spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, index):
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index):
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientations(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._layout(QRect(0, 0, width, 0), apply=False)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._layout(rect, apply=True)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        return size

    def _layout(self, rect, apply: bool) -> int:
        x, y, line_height = rect.x(), rect.y(), 0
        for item in self._items:
            hint = item.sizeHint()
            if x + hint.width() > rect.right() + 1 and line_height:
                x = rect.x()
                y += line_height + self._spacing
                line_height = 0
            if apply:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x += hint.width() + self._spacing
            line_height = max(line_height, hint.height())
        return y + line_height - rect.y()


def breakable(text: str) -> str:
    """Разрешить перенос длинных путей вида LX8/U25/LX8-E13.E18/25 после «/»."""
    return str(text).replace("/", "/\u200b")


class StackedBar(QWidget):
    """Тонкая полоса OK / проблемы."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(8)
        self.ok = 0
        self.bad = 0

    def set(self, ok: int, bad: int) -> None:
        self.ok, self.bad = ok, bad
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect())
        path = QPainterPath()
        path.addRoundedRect(rect, 4, 4)
        p.setClipPath(path)
        p.fillRect(rect, theme.color("neutral_soft"))
        total = self.ok + self.bad
        if total:
            ok_w = rect.width() * self.ok / total
            bad_w = rect.width() - ok_w
            if self.bad and bad_w < 3:  # видимая отметка даже для 1 проблемы из 1000
                bad_w, ok_w = 3, rect.width() - 3
            p.fillRect(QRectF(0, 0, ok_w, rect.height()), theme.color("ok_bar"))
            p.fillRect(QRectF(ok_w, 0, bad_w, rect.height()), theme.color("bad_bar"))


class ProblemsChart(QWidget):
    """Столбцы «проблем на прогон» для истории объекта."""

    def __init__(self):
        super().__init__()
        self.items: list[tuple[str, int]] = []
        self.setMinimumHeight(170)

    def set_items(self, items: list[tuple[str, int]]) -> None:
        self.items = items[-12:]
        self.update()

    def sizeHint(self):
        return QSize(600, 170)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if not self.items:
            p.setPen(theme.color("muted"))
            p.drawText(self.rect(), Qt.AlignCenter, tr('Прогонов пока нет'))
            return
        top, bottom = 22, 24
        height = self.height() - top - bottom
        gap = 16
        width = (self.width() - gap * (len(self.items) - 1)) / len(self.items)
        width = min(width, 180)
        peak = max(value for _, value in self.items) or 1
        font = p.font()
        for index, (caption, value) in enumerate(self.items):
            x = index * (width + gap)
            bar_h = max(3, height * value / peak) if value else 3
            y = top + height - bar_h
            tone = "bad_bar" if value else "ok_bar"
            path = QPainterPath()
            path.addRoundedRect(QRectF(x, y, width, bar_h), 5, 5)
            p.fillPath(path, theme.color(tone))
            font.setBold(True)
            p.setFont(font)
            p.setPen(theme.color("bad" if value else "ok"))
            p.drawText(QRectF(x, y - 20, width, 18), Qt.AlignLeft | Qt.AlignVCenter, str(value))
            font.setBold(False)
            p.setFont(font)
            p.setPen(theme.color("muted"))
            p.drawText(QRectF(x, top + height + 4, width, 18), Qt.AlignLeft | Qt.AlignVCenter, caption)
