"""Markdown notes with autosave and a live preview."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QSplitter,
    QStackedWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ..db.models import Note
from .context import AppContext
from .theme import theme
from .widgets.common import EmptyState, push_button, tool_button

NOTE_TEMPLATE = """# Key findings
-

## Methods
-

## Questions / follow-ups
-
"""


class NotesPanel(QWidget):
    """Notes attached to one source or one project."""

    def __init__(self, ctx: AppContext, wide: bool = False) -> None:
        super().__init__()
        self.ctx = ctx
        self.source_id: int | None = None
        self.project_id: int | None = None
        self.current: Note | None = None
        self._loading = False
        self.wide = wide

        self.save_timer = QTimer(self)
        self.save_timer.setSingleShot(True)
        self.save_timer.setInterval(500)
        self.save_timer.timeout.connect(self._save)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 8, 0, 0)
        root.setSpacing(8)

        bar = QHBoxLayout()
        bar.setSpacing(6)
        self.new_btn = push_button("New note", "plus")
        self.new_btn.clicked.connect(lambda: self.new_note())
        self.template_btn = push_button("From template", "layers", kind="Ghost")
        self.template_btn.clicked.connect(lambda: self.new_note(NOTE_TEMPLATE))
        bar.addWidget(self.new_btn)
        bar.addWidget(self.template_btn)
        bar.addStretch(1)
        self.status = QLabel("")
        self.status.setObjectName("Muted")
        bar.addWidget(self.status)
        self.preview_btn = tool_button("eye", "Preview (Ctrl+E)", checkable=True)
        self.preview_btn.toggled.connect(self._toggle_preview)
        self.delete_btn = tool_button("trash", "Delete note")
        self.delete_btn.clicked.connect(self._delete)
        bar.addWidget(self.preview_btn)
        bar.addWidget(self.delete_btn)
        root.addLayout(bar)

        self.list = QListWidget()
        self.list.setObjectName("NoteList")
        self.list.currentItemChanged.connect(self._on_pick)

        self.title = QLineEdit()
        self.title.setPlaceholderText("Note title (optional)")
        self.title.setStyleSheet("font-weight: 650; font-size: 11pt; background: transparent; border: none; padding: 4px 2px;")
        self.title.textEdited.connect(self._dirty)

        self.editor = QPlainTextEdit()
        self.editor.setObjectName("NoteEditor")
        self.editor.setPlaceholderText("Write in Markdown…  # headings, - lists, **bold**, > quotes")
        self.editor.textChanged.connect(self._dirty)
        self.editor.setTabStopDistance(24)
        self.preview = QTextBrowser()
        self.preview.setObjectName("NotePreview")
        self.preview.setOpenExternalLinks(True)
        self.edit_stack = QStackedWidget()
        self.edit_stack.addWidget(self.editor)
        self.edit_stack.addWidget(self.preview)

        editor_box = QWidget()
        ev = QVBoxLayout(editor_box)
        ev.setContentsMargins(0, 0, 0, 0)
        ev.setSpacing(4)
        ev.addWidget(self.title)
        ev.addWidget(self.edit_stack, 1)

        self.empty = EmptyState("note", "No notes yet",
                                "Capture findings, quotes and questions. Notes are searchable from the library.",
                                "Write a note")
        self.empty.action.connect(lambda: self.new_note())

        self.body_stack = QStackedWidget()
        if wide:
            split = QSplitter(Qt.Orientation.Horizontal)
            split.addWidget(self.list)
            split.addWidget(editor_box)
            split.setSizes([220, 600])
            split.setChildrenCollapsible(False)
            self.body_stack.addWidget(split)
        else:
            col = QWidget()
            cv = QVBoxLayout(col)
            cv.setContentsMargins(0, 0, 0, 0)
            cv.setSpacing(6)
            cv.addWidget(self.list)
            cv.addWidget(editor_box, 1)
            self.body_stack.addWidget(col)
        self.body_stack.addWidget(self.empty)
        root.addWidget(self.body_stack, 1)

        ctx.notes_changed.connect(self._external_change)
        QShortcut(QKeySequence("Ctrl+E"), self, activated=self.preview_btn.toggle)
        QShortcut(QKeySequence("Ctrl+S"), self, activated=self._save)

    # ------------------------------------------------------------------ data
    def load(self, source_id: int | None = None, project_id: int | None = None) -> None:
        self._save()
        self.source_id, self.project_id = source_id, project_id
        self.reload()

    def reload(self, select_id: int | None = None) -> None:
        notes = self.ctx.repo.list_notes(source_id=self.source_id, project_id=self.project_id)
        self._loading = True
        self.list.clear()
        for n in notes:
            item = QListWidgetItem(n.display_title)
            item.setData(Qt.ItemDataRole.UserRole, n.id)
            item.setToolTip(f"Edited {n.updated_at.replace('T', ' ')[:16]}")
            item.setSizeHint(QSize(0, 34))
            self.list.addItem(item)
        self._loading = False
        if not self.wide:
            self.list.setFixedHeight(min(len(notes), 4) * 36 + 6)
        self.body_stack.setCurrentIndex(0 if notes else 1)
        self.delete_btn.setEnabled(bool(notes))
        self.preview_btn.setEnabled(bool(notes))
        if not notes:
            self.current = None
            return
        row = 0
        if select_id is not None:
            row = next((i for i in range(self.list.count())
                        if self.list.item(i).data(Qt.ItemDataRole.UserRole) == select_id), 0)
        self.list.setCurrentRow(row)

    def _emit_changed(self) -> None:
        self.ctx.notes_origin = self
        self.ctx.notes_changed.emit(self.source_id)
        self.ctx.notes_origin = None

    def _external_change(self, source_id) -> None:
        if getattr(self.ctx, "notes_origin", None) is self or source_id != self.source_id:
            return
        if self.source_id is None and self.project_id is None:
            return
        self.reload(select_id=self.current.id if self.current else None)

    def _on_pick(self, item: QListWidgetItem | None, _prev=None) -> None:
        if self._loading:
            return
        self._save()
        if item is None:
            return
        self.current = self.ctx.repo.get_note(item.data(Qt.ItemDataRole.UserRole))
        if self.current is None:
            return
        self._loading = True
        self.title.setText(self.current.title)
        self.editor.setPlainText(self.current.body)
        self._render_preview()
        self._loading = False
        self.status.setText("")

    def new_note(self, body: str = "") -> None:
        self._save()
        note = self.ctx.repo.create_note(body=body, source_id=self.source_id, project_id=self.project_id)
        self._emit_changed()
        self.reload(select_id=note.id)
        self.preview_btn.setChecked(False)
        self.editor.setFocus()
        if body:
            cursor = self.editor.textCursor()
            cursor.setPosition(body.index("- ") + 2)
            self.editor.setTextCursor(cursor)

    def _dirty(self) -> None:
        if self._loading or self.current is None:
            return
        self.status.setText("Editing…")
        self.save_timer.start()

    def _save(self) -> None:
        self.save_timer.stop()
        if self.current is None or self._loading:
            return
        body, title = self.editor.toPlainText(), self.title.text()
        if body == self.current.body and title == self.current.title:
            return
        self.ctx.repo.update_note(self.current.id, body=body, title=title)
        self.current.body, self.current.title = body, title
        item = self.list.currentItem()
        if item is not None:
            item.setText(self.current.display_title)
        self.status.setText("Saved")
        self._render_preview()
        self._emit_changed()

    def _delete(self) -> None:
        if self.current is None:
            return
        self.ctx.repo.delete_note(self.current.id)
        self.current = None
        self._emit_changed()
        self.reload()
        self.ctx.toast("Note deleted")

    def _toggle_preview(self, on: bool) -> None:
        self._save()
        self._render_preview()
        self.edit_stack.setCurrentIndex(1 if on else 0)

    def _render_preview(self) -> None:
        p = theme.palette
        self.preview.document().setDefaultStyleSheet(
            f"h1,h2,h3 {{ color: {p.text}; }} a {{ color: {p.accent}; }} "
            f"code {{ background: {p.surface2}; }} blockquote {{ color: {p.text2}; }}"
        )
        self.preview.setMarkdown(self.editor.toPlainText() or "*Empty note*")


class ProjectNotesDialog(QDialog):
    def __init__(self, ctx: AppContext, project_id: int, name: str, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{name} · Notes")
        self.resize(980, 640)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 18)
        title = QLabel(f"{name}")
        title.setObjectName("PageTitle")
        sub = QLabel("Project notes: research questions, outlines, synthesis across sources.")
        sub.setObjectName("PageSubtitle")
        lay.addWidget(title)
        lay.addWidget(sub)
        self.panel = NotesPanel(ctx, wide=True)
        self.panel.load(project_id=project_id)
        lay.addWidget(self.panel, 1)

    def done(self, r: int) -> None:
        self.panel._save()
        super().done(r)
