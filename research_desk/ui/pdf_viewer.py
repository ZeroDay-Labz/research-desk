"""Built-in PDF reader with in-document search and side-by-side notes."""

from __future__ import annotations

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtPdf import QPdfDocument, QPdfSearchModel
from PySide6.QtPdfWidgets import QPdfView
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSplitter, QVBoxLayout, QWidget

from ..db.models import Source
from .context import AppContext
from .notes_editor import NotesPanel
from .theme import theme
from .widgets.common import SearchField, push_button, refresh_icons, tool_button


class ReaderPage(QWidget):
    back = Signal()

    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self.src: Source | None = None
        self.doc = QPdfDocument(self)
        self.search_model = QPdfSearchModel(self)
        self.search_model.setDocument(self.doc)
        self.result_index = -1

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        bar = QFrame()
        bar.setObjectName("Toolbar")
        b = QHBoxLayout(bar)
        b.setContentsMargins(14, 10, 14, 10)
        b.setSpacing(6)
        self.back_btn = tool_button("arrow-left", "Back (Esc)")
        self.back_btn.clicked.connect(self.back)
        b.addWidget(self.back_btn)
        self.title = QLabel("")
        self.title.setStyleSheet("font-weight: 650;")
        self.title.setMinimumWidth(120)
        b.addWidget(self.title, 1)
        self.prev_btn = tool_button("chevron-left", "Previous page")
        self.prev_btn.clicked.connect(lambda: self._jump(self.view.pageNavigator().currentPage() - 1))
        self.page_label = QLabel("")
        self.page_label.setObjectName("Muted")
        self.page_label.setMinimumWidth(64)
        self.page_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.next_btn = tool_button("chevron-right", "Next page")
        self.next_btn.clicked.connect(lambda: self._jump(self.view.pageNavigator().currentPage() + 1))
        for w in (self.prev_btn, self.page_label, self.next_btn):
            b.addWidget(w)
        b.addSpacing(8)
        self.zoom_out = tool_button("zoom-out", "Zoom out (Ctrl+-)")
        self.zoom_out.clicked.connect(lambda: self._zoom(1 / 1.15))
        self.fit_btn = push_button("Fit width", kind="Ghost")
        self.fit_btn.clicked.connect(lambda: self.view.setZoomMode(QPdfView.ZoomMode.FitToWidth))
        self.zoom_in = tool_button("zoom-in", "Zoom in (Ctrl+=)")
        self.zoom_in.clicked.connect(lambda: self._zoom(1.15))
        for w in (self.zoom_out, self.fit_btn, self.zoom_in):
            b.addWidget(w)
        b.addSpacing(8)
        self.find = SearchField("Find in document")
        self.find.setFixedWidth(220)
        self.find.returnPressed.connect(self._find_next)
        self.find.textChanged.connect(self._find_changed)
        b.addWidget(self.find)
        self.find_label = QLabel("")
        self.find_label.setObjectName("Muted")
        b.addWidget(self.find_label)
        b.addSpacing(8)
        self.read_btn = push_button("Mark read", "check")
        self.read_btn.clicked.connect(self._mark_read)
        b.addWidget(self.read_btn)
        self.notes_btn = push_button("Notes", "note")
        self.notes_btn.setCheckable(True)
        self.notes_btn.setChecked(True)
        self.notes_btn.toggled.connect(lambda on: self.notes_box.setVisible(on))
        b.addWidget(self.notes_btn)
        root.addWidget(bar)

        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        self.view = QPdfView()
        self.view.setDocument(self.doc)
        self.view.setPageMode(QPdfView.PageMode.MultiPage)
        self.view.setZoomMode(QPdfView.ZoomMode.FitToWidth)
        self.view.setPageSpacing(14)
        self.view.setDocumentMargins(self.view.documentMargins())
        if hasattr(self.view, "setSearchModel"):
            self.view.setSearchModel(self.search_model)
        self.view.pageNavigator().currentPageChanged.connect(self._update_page)
        split.addWidget(self.view)
        self.notes_box = QFrame()
        self.notes_box.setObjectName("Panel")
        nl = QVBoxLayout(self.notes_box)
        nl.setContentsMargins(16, 12, 16, 12)
        heading = QLabel("NOTES")
        heading.setObjectName("SectionLabel")
        nl.addWidget(heading)
        self.notes = NotesPanel(ctx)
        nl.addWidget(self.notes, 1)
        split.addWidget(self.notes_box)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 1)
        split.setSizes([900, 380])
        root.addWidget(split, 1)

        QShortcut(QKeySequence("Ctrl+="), self, activated=lambda: self._zoom(1.15))
        QShortcut(QKeySequence("Ctrl++"), self, activated=lambda: self._zoom(1.15))
        QShortcut(QKeySequence("Ctrl+-"), self, activated=lambda: self._zoom(1 / 1.15))
        QShortcut(QKeySequence("Ctrl+F"), self, activated=lambda: (self.find.setFocus(), self.find.selectAll()))
        QShortcut(QKeySequence("Escape"), self, activated=self.back)
        theme.changed.connect(self._restyle)
        self._restyle()

    def _restyle(self, *_a) -> None:
        refresh_icons(self)
        self.view.setStyleSheet(f"QPdfView {{ background: {theme.palette.bg}; border: none; }}")

    def open_source(self, src: Source) -> bool:
        self.notes._save()
        self.src = src
        self.doc.close()
        status = self.doc.load(src.pdf_path)
        if status != QPdfDocument.Error.None_:
            self.ctx.toast("Could not open this PDF (it may be missing or damaged).", "error")
            return False
        self.title.setText(src.title)
        self.title.setToolTip(src.title)
        self.view.setZoomMode(QPdfView.ZoomMode.FitToWidth)
        self._jump(0)
        self.notes.load(source_id=src.id)
        self.find.clear()
        self._update_read_btn()
        if src.read_status == "unread" and src.id is not None:
            self.ctx.set_read_status(src.id, "reading")
            src.read_status = "reading"
            self._update_read_btn()
        return True

    def _update_read_btn(self) -> None:
        done = self.src is not None and self.src.read_status == "read"
        self.read_btn.setText("Read ✓" if done else "Mark read")

    def _mark_read(self) -> None:
        if self.src and self.src.id is not None:
            new = "reading" if self.src.read_status == "read" else "read"
            self.ctx.set_read_status(self.src.id, new)
            self.src.read_status = new
            self._update_read_btn()
            if new == "read":
                self.ctx.toast("Marked as read", "success")

    def _jump(self, page: int) -> None:
        if self.doc.pageCount() == 0:
            return
        page = max(0, min(page, self.doc.pageCount() - 1))
        self.view.pageNavigator().jump(page, QPointF(), self.view.zoomFactor())
        self._update_page(page)

    def _update_page(self, page: int) -> None:
        self.page_label.setText(f"{page + 1} / {self.doc.pageCount()}")

    def _zoom(self, factor: float) -> None:
        self.view.setZoomMode(QPdfView.ZoomMode.Custom)
        self.view.setZoomFactor(max(0.25, min(5.0, self.view.zoomFactor() * factor)))

    def _find_changed(self, text: str) -> None:
        self.search_model.setSearchString(text)
        self.result_index = -1
        self.find_label.setText("")

    def _find_next(self) -> None:
        n = self.search_model.rowCount()
        if n == 0:
            self.find_label.setText("No matches" if self.find.text() else "")
            return
        self.result_index = (self.result_index + 1) % n
        link = self.search_model.resultAtIndex(self.result_index)
        self.view.pageNavigator().jump(link)
        if hasattr(self.view, "setCurrentSearchResultIndex"):
            self.view.setCurrentSearchResultIndex(self.result_index)
        self.find_label.setText(f"{self.result_index + 1} of {n}")

    def leave(self) -> None:
        self.notes._save()
