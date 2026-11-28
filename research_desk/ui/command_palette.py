"""Ctrl+K palette: fuzzy-jump to any action, project, tag or source."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QEvent, QSize, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)
from rapidfuzz import fuzz, process, utils

from .icons import icon
from .theme import theme


@dataclass
class Command:
    title: str
    group: str
    icon_name: str
    run: Callable[[], None]
    hint: str = ""
    color: str = ""


class CommandPalette(QWidget):
    """An overlay drawn inside the main window (no separate top-level window)."""

    def __init__(self, parent: QWidget, provider: Callable[[], list[Command]]) -> None:
        super().__init__(parent)
        self.provider = provider
        self.commands: list[Command] = []
        self.hide()
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setObjectName("PaletteOverlay")
        self.setStyleSheet("#PaletteOverlay { background: rgba(0, 0, 0, 110); }")

        self.box = QFrame(self)
        self.box.setObjectName("Palette")
        shadow = QGraphicsDropShadowEffect(self.box)
        shadow.setBlurRadius(48)
        shadow.setOffset(0, 12)
        shadow.setColor(QColor(0, 0, 0, 140))
        self.box.setGraphicsEffect(shadow)
        lay = QVBoxLayout(self.box)
        lay.setContentsMargins(0, 0, 0, 8)
        lay.setSpacing(0)
        self.input = QLineEdit()
        self.input.setObjectName("PaletteInput")
        self.input.setPlaceholderText("Type a command, project, tag or paper title…")
        self.input.textChanged.connect(self._filter)
        self.input.installEventFilter(self)
        lay.addWidget(self.input)
        self.list = QListWidget()
        self.list.setIconSize(QSize(16, 16))
        self.list.itemActivated.connect(self._run_item)
        self.list.itemClicked.connect(self._run_item)
        lay.addWidget(self.list, 1)
        self.footer = QLabel("↑↓ to navigate   ↵ to run   esc to close")
        self.footer.setObjectName("Muted")
        self.footer.setStyleSheet("padding: 6px 16px 0; font-size: 8.5pt; background: transparent;")
        lay.addWidget(self.footer)

    def open(self) -> None:
        self.commands = self.provider()
        p = theme.palette
        self.list.setStyleSheet(
            f"QListWidget {{ background: transparent; padding: 6px; }}"
            f"QListWidget::item {{ padding: 7px 10px; border-radius: 8px; color: {p.text2}; }}"
            f"QListWidget::item:selected {{ background: {p.accent_soft}; color: {p.text}; }}"
        )
        self.setGeometry(self.parentWidget().rect())
        w = min(640, self.width() - 80)
        self.box.setGeometry((self.width() - w) // 2, max(60, self.height() // 7), w, min(460, self.height() - 140))
        self.input.clear()
        self._filter("")
        self.show()
        self.raise_()
        self.input.setFocus()

    def close_palette(self) -> None:
        self.hide()
        if self.parentWidget():
            self.parentWidget().setFocus()

    def mousePressEvent(self, e) -> None:  # noqa: N802
        if not self.box.geometry().contains(e.position().toPoint()):
            self.close_palette()

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if obj is self.input and event.type() == QEvent.Type.KeyPress:
            key = event.key()
            if key == Qt.Key.Key_Escape:
                self.close_palette()
                return True
            if key in (Qt.Key.Key_Down, Qt.Key.Key_Up):
                row = self.list.currentRow() + (1 if key == Qt.Key.Key_Down else -1)
                self.list.setCurrentRow(max(0, min(self.list.count() - 1, row)))
                return True
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                item = self.list.currentItem()
                if item:
                    self._run_item(item)
                return True
        return super().eventFilter(obj, event)

    def _filter(self, text: str) -> None:
        self.list.clear()
        if text.strip():
            labels = [f"{c.title} {c.group}" for c in self.commands]
            matches = process.extract(text, labels, scorer=fuzz.WRatio, processor=utils.default_process,
                                      limit=40, score_cutoff=50)
            picked = [self.commands[i] for _label, _score, i in matches]
        else:
            picked = [c for c in self.commands if c.group in ("Action", "Go to")][:30]
        p = theme.palette
        for c in picked:
            item = QListWidgetItem(icon(c.icon_name if not c.color else "dot", c.color or p.text2, 16),
                                   f"{c.title}")
            item.setData(Qt.ItemDataRole.UserRole, c)
            item.setToolTip(c.hint or c.group)
            item.setSizeHint(QSize(0, 34))
            self.list.addItem(item)
            item.setText(f"{c.title}    ·  {c.group}" if c.group not in ("Action",) else c.title)
        if self.list.count():
            self.list.setCurrentRow(0)

    def _run_item(self, item: QListWidgetItem) -> None:
        cmd: Command = item.data(Qt.ItemDataRole.UserRole)
        self.close_palette()
        cmd.run()
