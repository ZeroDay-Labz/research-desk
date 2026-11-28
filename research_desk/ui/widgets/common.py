"""Small reusable widgets: flow layout, toasts, empty states, tag editor, icon buttons."""

from __future__ import annotations

from PySide6.QtCore import (
    QEasingCurve,
    QPoint,
    QPropertyAnimation,
    QRect,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import QColor, QPainter, QPainterPath
from PySide6.QtWidgets import (
    QCompleter,
    QFrame,
    QGraphicsDropShadowEffect,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..icons import icon, pixmap
from ..theme import rgba, theme


# --------------------------------------------------------------------------- layout
class FlowLayout(QLayout):
    """Lays children out left-to-right, wrapping onto new lines (for chips and tags)."""

    def __init__(self, parent: QWidget | None = None, spacing: int = 6) -> None:
        super().__init__(parent)
        self._items = []
        self._spacing = spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item) -> None:  # noqa: N802 - Qt API
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, i):  # noqa: N802
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):  # noqa: N802
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self):  # noqa: N802
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return self._layout(QRect(0, 0, width, 0), dry=True)

    def setGeometry(self, rect: QRect) -> None:  # noqa: N802
        super().setGeometry(rect)
        self._layout(rect, dry=False)

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.minimumSize()

    def minimumSize(self) -> QSize:  # noqa: N802
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        return size

    def _layout(self, rect: QRect, dry: bool) -> int:
        x, y, line_h = rect.x(), rect.y(), 0
        for item in self._items:
            if item.widget() is not None and not item.widget().isVisibleTo(self.parentWidget()):
                continue
            hint = item.sizeHint()
            if x + hint.width() > rect.right() + 1 and line_h > 0:
                x = rect.x()
                y += line_h + self._spacing
                line_h = 0
            if not dry:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x += hint.width() + self._spacing
            line_h = max(line_h, hint.height())
        return y + line_h - rect.y()

    def clear(self) -> None:
        while self._items:
            item = self._items.pop()
            if item.widget():
                item.widget().deleteLater()


# --------------------------------------------------------------------------- buttons
def tool_button(name: str, tip: str = "", size: int = 18, checkable: bool = False) -> QToolButton:
    btn = QToolButton()
    btn.setProperty("iconName", name)
    btn.setIcon(icon(name, theme.palette.text2, size, active=theme.palette.text))
    btn.setIconSize(QSize(size, size))
    btn.setToolTip(tip)
    btn.setCheckable(checkable)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    return btn


def amp(text: str) -> str:
    """Escape '&' so Qt shows it literally instead of as a mnemonic underline."""
    return text.replace("&", "&&")


def push_button(text: str, name: str | None = None, kind: str = "", tip: str = "") -> QPushButton:
    btn = QPushButton(text)
    if kind:
        btn.setObjectName(kind)
    if name:
        btn.setProperty("iconName", name)
        color = theme.palette.accent_text if kind == "Primary" else theme.palette.text2
        btn.setIcon(icon(name, color, 16))
        btn.setIconSize(QSize(16, 16))
    if tip:
        btn.setToolTip(tip)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    return btn


def refresh_icons(root: QWidget) -> None:
    """Re-tint every button that carries an `iconName` property (after a theme switch)."""
    p = theme.palette
    for w in [root, *root.findChildren(QWidget)]:
        name = w.property("iconName")
        if not name or not hasattr(w, "setIcon"):
            continue
        if isinstance(w, QPushButton):
            color = p.accent_text if w.objectName() == "Primary" else p.text2
            w.setIcon(icon(name, color, w.iconSize().width()))
        else:
            w.setIcon(icon(name, p.text2, w.iconSize().width(), active=p.text))


class SearchField(QLineEdit):
    """A line edit with a magnifier drawn inside it, Escape to clear."""

    def __init__(self, placeholder: str = "Search", hero: bool = False) -> None:
        super().__init__()
        self.setPlaceholderText(placeholder)
        self.setObjectName("SearchHero" if hero else "SearchSmall")
        self.setClearButtonEnabled(True)
        self._hero = hero

    def keyPressEvent(self, e) -> None:  # noqa: N802
        if e.key() == Qt.Key.Key_Escape and self.text():
            self.clear()
            return
        super().keyPressEvent(e)

    def paintEvent(self, e) -> None:  # noqa: N802
        super().paintEvent(e)
        p = QPainter(self)
        size = 18 if self._hero else 15
        x = 14 if self._hero else 10
        color = theme.palette.accent if self.hasFocus() else theme.palette.muted
        p.drawPixmap(x, (self.height() - size) // 2, pixmap("search", color, size))
        p.end()


class Kbd(QLabel):
    def __init__(self, text: str) -> None:
        super().__init__(text)
        self.setObjectName("Kbd")


# --------------------------------------------------------------------------- empty state
class EmptyState(QWidget):
    action = Signal()

    def __init__(self, icon_name: str, title: str, text: str, action_text: str = "") -> None:
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.setSpacing(10)
        self._icon_name = icon_name
        self.badge = QLabel()
        self.badge.setFixedSize(64, 64)
        self.badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.badge, 0, Qt.AlignmentFlag.AlignHCenter)
        self.title = QLabel(title)
        self.title.setObjectName("EmptyTitle")
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.title)
        self.text = QLabel(text)
        self.text.setObjectName("EmptyText")
        self.text.setWordWrap(True)
        self.text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.text.setMaximumWidth(380)
        lay.addWidget(self.text, 0, Qt.AlignmentFlag.AlignHCenter)
        self.button = None
        if action_text:
            self.button = push_button(action_text, kind="Primary")
            self.button.clicked.connect(self.action)
            lay.addSpacing(6)
            lay.addWidget(self.button, 0, Qt.AlignmentFlag.AlignHCenter)
        self.restyle()
        theme.changed.connect(self.restyle)

    def set_content(self, icon_name: str, title: str, text: str) -> None:
        self._icon_name = icon_name
        self.title.setText(title)
        self.text.setText(text)
        self.restyle()

    def restyle(self, *_a) -> None:
        p = theme.palette
        self.badge.setStyleSheet(f"background: {p.accent_soft}; border-radius: 32px;")
        self.badge.setPixmap(pixmap(self._icon_name, p.accent, 28))


# --------------------------------------------------------------------------- toasts
class Toast(QFrame):
    def __init__(self, parent: QWidget, text: str, kind: str = "info", action: str = "",
                 on_action=None) -> None:
        super().__init__(parent)
        self.setObjectName("Toast")
        p = theme.palette
        color = {"success": p.success, "error": p.danger, "warning": p.warning}.get(kind, p.accent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 10, 10, 10)
        lay.setSpacing(10)
        dot = QLabel()
        name = {"success": "check", "error": "x", "warning": "sparkles"}.get(kind, "sparkles")
        dot.setPixmap(pixmap(name, color, 16, stroke=2.4))
        lay.addWidget(dot)
        label = QLabel(text)
        label.setObjectName("ToastText")
        label.setWordWrap(True)
        label.setMaximumWidth(360)
        lay.addWidget(label, 1)
        if action and on_action:
            btn = push_button(action, kind="Ghost")
            btn.setStyleSheet(f"color: {p.accent}; padding: 3px 8px;")
            btn.clicked.connect(on_action)
            btn.clicked.connect(self.dismiss)
            lay.addWidget(btn)
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(28)
        shadow.setOffset(0, 6)
        shadow.setColor(QColor(0, 0, 0, 110))
        self.setGraphicsEffect(shadow)
        self.adjustSize()

    def dismiss(self) -> None:
        effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(effect)
        anim = QPropertyAnimation(effect, b"opacity", self)
        anim.setDuration(220)
        anim.setStartValue(1.0)
        anim.setEndValue(0.0)
        anim.finished.connect(self.deleteLater)
        anim.start()


class ToastHost:
    """Stacks toasts in the bottom-right corner of a window."""

    def __init__(self, window: QWidget) -> None:
        self.window = window
        self.toasts: list[Toast] = []

    def show(self, text: str, kind: str = "info", timeout: int = 3800, action: str = "",
             on_action=None) -> None:
        toast = Toast(self.window, text, kind, action, on_action)
        toast.destroyed.connect(lambda *_: self._forget(toast))
        self.toasts.append(toast)
        while len(self.toasts) > 4:
            self.toasts.pop(0).deleteLater()
        toast.show()
        toast.raise_()
        self.reposition(animate_last=True)
        QTimer.singleShot(timeout, lambda: toast.dismiss() if toast in self.toasts else None)

    def _forget(self, toast: Toast) -> None:
        if toast in self.toasts:
            self.toasts.remove(toast)
            try:
                self.reposition()
            except RuntimeError:  # window already destroyed during shutdown
                pass

    def reposition(self, animate_last: bool = False) -> None:
        margin = 18
        y = self.window.height() - margin - 26  # leave room for the status bar
        for i, toast in enumerate(reversed(self.toasts)):
            try:
                toast.adjustSize()
                target = QPoint(self.window.width() - toast.width() - margin, y - toast.height())
            except RuntimeError:
                continue
            if animate_last and i == 0:
                start = QPoint(target.x(), target.y() + 24)
                toast.move(start)
                anim = QPropertyAnimation(toast, b"pos", toast)
                anim.setDuration(260)
                anim.setEasingCurve(QEasingCurve.Type.OutCubic)
                anim.setStartValue(start)
                anim.setEndValue(target)
                anim.start()
            else:
                toast.move(target)
            y = target.y() - 8


# --------------------------------------------------------------------------- tags
class TagChip(QFrame):
    removed = Signal(str)
    clicked = Signal(str)

    def __init__(self, name: str, removable: bool = True) -> None:
        super().__init__()
        self.name = name
        p = theme.palette
        self.setStyleSheet(
            f"TagChip {{ background: {p.accent_soft}; border-radius: 11px; }}"
            f"QLabel {{ color: {p.text}; font-size: 9pt; background: transparent; }}"
        )
        lay = QHBoxLayout(self)
        lay.setContentsMargins(9, 2, 4 if removable else 9, 2)
        lay.setSpacing(2)
        label = QLabel(f"# {name}")
        lay.addWidget(label)
        if removable:
            x = QToolButton()
            x.setIcon(icon("x", p.text2, 12))
            x.setIconSize(QSize(12, 12))
            x.setStyleSheet("padding: 1px; border-radius: 8px;")
            x.setCursor(Qt.CursorShape.PointingHandCursor)
            x.clicked.connect(lambda: self.removed.emit(self.name))
            lay.addWidget(x)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        self.clicked.emit(self.name)
        super().mouseReleaseEvent(e)


class TagEditor(QWidget):
    added = Signal(str)
    removed = Signal(str)
    activated = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.flow = FlowLayout(self, spacing=6)
        self.input = QLineEdit()
        self.input.setObjectName("TagInput")
        self.input.setPlaceholderText("+ Add tag")
        self.input.setFixedWidth(96)
        self.input.returnPressed.connect(self._commit)
        self.completer = QCompleter([])
        self.completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.input.setCompleter(self.completer)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)

    def set_tags(self, tags: list[str], known: list[str] | None = None) -> None:
        while self.flow.count():
            item = self.flow.takeAt(0)
            w = item.widget()
            if w is not None and w is not self.input:
                w.deleteLater()
        for t in tags:
            chip = TagChip(t)
            chip.removed.connect(self.removed)
            chip.clicked.connect(self.activated)
            self.flow.addWidget(chip)
        self.flow.addWidget(self.input)
        if known is not None:
            self.completer.model().setStringList([k for k in known if k not in tags])
        self.updateGeometry()

    def _commit(self) -> None:
        text = self.input.text().strip()
        self.input.clear()
        for part in text.split(","):
            if part.strip():
                self.added.emit(part.strip())


# --------------------------------------------------------------------------- misc
class Badge(QLabel):
    """A small rounded pill label."""

    def __init__(self, text: str, color: str | None = None) -> None:
        super().__init__(text)
        self.set_color(color)

    def set_color(self, color: str | None) -> None:
        p = theme.palette
        c = color or p.muted
        self.setStyleSheet(
            f"background: {rgba(c, 0.14)}; color: {c}; border-radius: 9px;"
            "padding: 2px 8px; font-size: 8.5pt; font-weight: 600;"
        )


class ColorDot(QWidget):
    def __init__(self, color: str, size: int = 10) -> None:
        super().__init__()
        self.color = QColor(color)
        self.setFixedSize(size, size)

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addEllipse(0, 0, self.width(), self.height())
        p.fillPath(path, self.color)
        p.end()


def hline() -> QFrame:
    line = QFrame()
    line.setFixedHeight(1)
    line.setStyleSheet(f"background: {theme.palette.border};")
    return line
