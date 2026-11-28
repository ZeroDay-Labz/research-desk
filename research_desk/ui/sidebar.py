"""Left navigation: Discover, library collections, projects and tags."""

from __future__ import annotations

import contextlib
import json

from PySide6.QtCore import QModelIndex, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QStyle,
    QStyledItemDelegate,
    QVBoxLayout,
    QWidget,
)

from .context import AppContext
from .icons import app_icon, icon, pixmap
from .source_list import MIME
from .theme import theme
from .widgets.common import push_button, refresh_icons, tool_button

KindRole = Qt.ItemDataRole.UserRole + 10
ValueRole = Qt.ItemDataRole.UserRole + 11
CountRole = Qt.ItemDataRole.UserRole + 12
IconRole = Qt.ItemDataRole.UserRole + 13
ColorRole = Qt.ItemDataRole.UserRole + 14

NAV = [("search", "Discover", "search"), ("browser", "Browser", "globe")]
COLLECTIONS = [
    ("all", "All sources", "library"),
    ("starred", "Starred", "star"),
    ("unread", "Unread", "inbox"),
    ("pdfs", "With PDF", "file-text"),
    ("notes", "With notes", "note"),
    ("recent", "Recently added", "clock"),
]


class SidebarDelegate(QStyledItemDelegate):
    def sizeHint(self, option, index: QModelIndex) -> QSize:  # noqa: N802
        kind = index.data(KindRole)
        if kind == "header":
            return QSize(option.rect.width(), 34)
        if kind == "spacer":
            return QSize(option.rect.width(), 8)
        if kind == "hint":
            return QSize(option.rect.width(), 30)
        return QSize(option.rect.width(), 32)

    def paint(self, painter: QPainter, option, index: QModelIndex) -> None:
        kind = index.data(KindRole)
        if kind in ("header", "spacer", "hint"):
            return  # headers are real widgets
        p = theme.palette
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(option.rect).adjusted(8, 1, -8, -1)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hover = bool(option.state & QStyle.StateFlag.State_MouseOver)
        drop = index.data(Qt.ItemDataRole.UserRole + 20)
        if selected or hover or drop:
            path = QPainterPath()
            path.addRoundedRect(r, 8, 8)
            if drop:
                c = QColor(p.accent)
                c.setAlphaF(0.30)
                painter.fillPath(path, c)
            else:
                painter.fillPath(path, QColor(p.accent_soft) if selected else QColor(p.surface2))
        x = r.left() + 10
        cy = r.center().y()
        if kind == "project":
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(index.data(ColorRole)))
            painter.drawRoundedRect(QRectF(x + 3, cy - 5, 10, 10), 3, 3)
        elif kind == "tag":
            painter.drawPixmap(int(x), int(cy - 8), pixmap("tag", p.muted if not selected else p.accent, 16))
        else:
            name = index.data(IconRole)
            painter.drawPixmap(int(x), int(cy - 8), pixmap(name, p.accent if selected else p.text2, 16))
        x += 26
        count = index.data(CountRole)
        font = QFont(option.font)
        font.setWeight(QFont.Weight.DemiBold if selected else QFont.Weight.Medium)
        painter.setFont(font)
        painter.setPen(QColor(p.text if selected else p.text2))
        count_w = 0
        if count:
            small = QFont(option.font)
            small.setPointSizeF(8.5)
            count_w = QFontMetrics(small).horizontalAdvance(str(count)) + 8
        fm = QFontMetrics(font)
        text_w = r.right() - x - count_w - 8
        painter.drawText(QRectF(x, r.top(), text_w, r.height()), Qt.AlignmentFlag.AlignVCenter,
                         fm.elidedText(index.data(Qt.ItemDataRole.DisplayRole), Qt.TextElideMode.ElideRight, int(text_w)))
        if count:
            small = QFont(option.font)
            small.setPointSizeF(8.5)
            painter.setFont(small)
            painter.setPen(QColor(p.muted))
            painter.drawText(QRectF(r.right() - count_w - 6, r.top(), count_w, r.height()),
                             Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, str(count))
        painter.restore()


class SidebarList(QListWidget):
    sources_dropped = Signal(str, object, list)  # kind, value, source ids

    def __init__(self) -> None:
        super().__init__()
        self.setItemDelegate(SidebarDelegate(self))
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DropOnly)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._drop_item: QListWidgetItem | None = None

    def _set_drop(self, item: QListWidgetItem | None) -> None:
        if self._drop_item is item:
            return
        if self._drop_item is not None:
            with contextlib.suppress(RuntimeError):
                self._drop_item.setData(Qt.ItemDataRole.UserRole + 20, False)
        self._drop_item = item
        if item is not None:
            item.setData(Qt.ItemDataRole.UserRole + 20, True)

    def dragEnterEvent(self, e) -> None:  # noqa: N802
        if e.mimeData().hasFormat(MIME):
            e.acceptProposedAction()
        else:
            e.ignore()

    def dragMoveEvent(self, e) -> None:  # noqa: N802
        item = self.itemAt(e.position().toPoint())
        if item is not None and item.data(KindRole) in ("project", "tag", "collection") and \
                (item.data(KindRole) != "collection" or item.data(ValueRole) == "starred"):
            self._set_drop(item)
            e.acceptProposedAction()
        else:
            self._set_drop(None)
            e.ignore()

    def dragLeaveEvent(self, e) -> None:  # noqa: N802
        self._set_drop(None)
        super().dragLeaveEvent(e)

    def dropEvent(self, e) -> None:  # noqa: N802
        item = self.itemAt(e.position().toPoint())
        self._set_drop(None)
        if item is None or not e.mimeData().hasFormat(MIME):
            e.ignore()
            return
        ids = json.loads(bytes(e.mimeData().data(MIME)).decode())
        self.sources_dropped.emit(item.data(KindRole), item.data(ValueRole), ids)
        e.acceptProposedAction()


class Sidebar(QWidget):
    navigate = Signal(str, object)  # kind ("search"|"browser"|"collection"|"project"|"tag"), value
    new_project = Signal()
    quick_add = Signal()
    open_settings = Signal()
    toggle_theme = Signal()
    project_menu = Signal(int, object)  # project id, global pos
    tag_menu = Signal(str, object)

    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self.setObjectName("Sidebar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedWidth(248)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 16, 0, 12)
        lay.setSpacing(6)

        brand = QHBoxLayout()
        brand.setContentsMargins(18, 0, 14, 8)
        brand.setSpacing(10)
        logo = QLabel()
        logo.setPixmap(app_icon().pixmap(30, 30))
        brand.addWidget(logo)
        names = QVBoxLayout()
        names.setSpacing(0)
        t = QLabel("Research Desk")
        t.setObjectName("AppTitle")
        s = QLabel("Scientific workspace")
        s.setObjectName("AppSubtitle")
        names.addWidget(t)
        names.addWidget(s)
        brand.addLayout(names, 1)
        lay.addLayout(brand)

        self.list = SidebarList()
        self.list.currentItemChanged.connect(self._on_current)
        self.list.customContextMenuRequested.connect(self._context_menu)
        self.list.sources_dropped.connect(self._on_drop)
        lay.addWidget(self.list, 1)

        bottom = QVBoxLayout()
        bottom.setContentsMargins(10, 6, 10, 0)
        bottom.setSpacing(2)
        self.add_btn = push_button("  Add by DOI / link", "link", kind="SidebarButton")
        self.add_btn.clicked.connect(self.quick_add)
        self.settings_btn = push_button("  Settings", "settings", kind="SidebarButton")
        self.settings_btn.clicked.connect(self.open_settings)
        row = QHBoxLayout()
        row.setSpacing(4)
        row.addWidget(self.settings_btn, 1)
        self.theme_btn = tool_button("sun", "Toggle light / dark (Ctrl+Shift+L)")
        self.theme_btn.clicked.connect(self.toggle_theme)
        row.addWidget(self.theme_btn)
        bottom.addWidget(self.add_btn)
        bottom.addLayout(row)
        lay.addLayout(bottom)

        self._items: dict[tuple[str, object], QListWidgetItem] = {}
        self._current_key: tuple[str, object] = ("search", None)
        self.rebuild()
        ctx.library_changed.connect(self.refresh_counts)
        ctx.projects_changed.connect(self.rebuild)
        ctx.tags_changed.connect(self.rebuild)
        ctx.notes_changed.connect(self._on_notes_changed)
        theme.changed.connect(self._restyle)
        self._restyle()

    def _on_notes_changed(self, _sid) -> None:
        self.refresh_counts()

    def _restyle(self, *_a) -> None:
        refresh_icons(self)
        self.theme_btn.setIcon(icon("sun" if theme.palette.name == "dark" else "moon", theme.palette.text2, 18))
        self.theme_btn.setProperty("iconName", "sun" if theme.palette.name == "dark" else "moon")
        self.rebuild()

    # ------------------------------------------------------------------ build
    def _add(self, kind: str, value, text: str = "", icon_name: str = "", color: str = "",
             count: int | None = None) -> QListWidgetItem:
        item = QListWidgetItem(text)
        item.setData(KindRole, kind)
        item.setData(ValueRole, value)
        item.setData(IconRole, icon_name)
        item.setData(ColorRole, color)
        item.setData(CountRole, count)
        if kind in ("header", "spacer", "hint"):
            item.setFlags(Qt.ItemFlag.NoItemFlags)
        self.list.addItem(item)
        if kind not in ("header", "spacer", "hint"):
            self._items[(kind, value)] = item
        return item

    def _header(self, text: str, add_cb=None, add_tip: str = "") -> None:
        item = self._add("header", text)
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(20, 10, 12, 2)
        lbl = QLabel(text.upper())
        lbl.setObjectName("SidebarHeader")
        h.addWidget(lbl)
        h.addStretch(1)
        if add_cb:
            b = tool_button("plus", add_tip, size=14)
            b.setFixedSize(22, 22)
            b.clicked.connect(add_cb)
            h.addWidget(b)
        self.list.setItemWidget(item, w)

    def rebuild(self) -> None:
        self.list.blockSignals(True)
        self.list.clear()
        self._items.clear()
        counts = self.ctx.repo.collection_counts()
        for key, label, ic in NAV:
            self._add(key, None, label, ic)
        self._header("Library")
        for key, label, ic in COLLECTIONS:
            self._add("collection", key, label, ic, count=counts.get(key) or None)
        self._header("Projects", self.new_project.emit, "New project (Ctrl+Shift+N)")
        projects = self.ctx.repo.list_projects()
        for proj in projects:
            self._add("project", proj.id, proj.name, color=proj.color, count=proj.source_count or None)
        if not projects:
            hint = self._add("hint", None)
            w = QLabel("No projects yet. Click + to start one.")
            w.setObjectName("Muted")
            w.setStyleSheet("padding-left: 20px; font-size: 9pt;")
            self.list.setItemWidget(hint, w)
        tags = self.ctx.repo.list_tags()
        if tags:
            self._header("Tags")
            for tag in tags:
                self._add("tag", tag.name, tag.name, count=tag.source_count or None)
        item = self._items.get(self._current_key) or self._items[("search", None)]
        self.list.setCurrentItem(item)
        self.list.blockSignals(False)
        if self._current_key not in self._items:
            self._current_key = ("collection", "all")
            self.list.setCurrentItem(self._items[self._current_key])

    def refresh_counts(self) -> None:
        counts = self.ctx.repo.collection_counts()
        for key, _label, _ic in COLLECTIONS:
            item = self._items.get(("collection", key))
            if item:
                item.setData(CountRole, counts.get(key) or None)
        for proj in self.ctx.repo.list_projects():
            item = self._items.get(("project", proj.id))
            if item:
                item.setData(CountRole, proj.source_count or None)

    # ------------------------------------------------------------------ events
    def _on_current(self, item: QListWidgetItem | None, _prev=None) -> None:
        if item is None or item.data(KindRole) in ("header", "spacer", "hint"):
            return
        self._current_key = (item.data(KindRole), item.data(ValueRole))
        self.navigate.emit(item.data(KindRole), item.data(ValueRole))

    def select(self, kind: str, value=None) -> None:
        item = self._items.get((kind, value))
        if item is not None:
            if self.list.currentItem() is item:
                self.navigate.emit(kind, value)
            else:
                self.list.setCurrentItem(item)

    def current(self) -> tuple[str, object]:
        return self._current_key

    def _context_menu(self, pos) -> None:
        item = self.list.itemAt(pos)
        if item is None:
            return
        kind = item.data(KindRole)
        if kind == "project":
            self.project_menu.emit(item.data(ValueRole), self.list.viewport().mapToGlobal(pos))
        elif kind == "tag":
            self.tag_menu.emit(item.data(ValueRole), self.list.viewport().mapToGlobal(pos))

    def _on_drop(self, kind: str, value, ids: list[int]) -> None:
        if not ids:
            return
        if kind == "project":
            self.ctx.add_to_project(value, ids)
        elif kind == "tag":
            for sid in ids:
                self.ctx.repo.add_tag(sid, value)
                self.ctx.source_changed.emit(sid)
            self.ctx.tags_changed.emit()
            self.ctx.toast(f"Tagged {len(ids)} with #{value}", "success")
        elif kind == "collection" and value == "starred":
            for sid in ids:
                self.ctx.set_starred(sid, True)
            self.ctx.toast(f"Starred {len(ids)}", "success")


def build_project_menu(parent, ctx: AppContext, project_id: int, handlers: dict) -> QMenu:
    p = theme.palette
    menu = QMenu(parent)
    menu.addAction(icon("note", p.text2, 14), "Project notes", lambda: handlers["notes"](project_id))
    menu.addAction(icon("edit", p.text2, 14), "Edit project…", lambda: handlers["edit"](project_id))
    menu.addAction(icon("download", p.text2, 14), "Export bibliography…", lambda: handlers["export"](project_id))
    menu.addSeparator()
    menu.addAction(icon("trash", p.danger, 14), "Delete project", lambda: handlers["delete"](project_id))
    return menu
