"""Library: everything you've saved, filtered by collection, project or tag."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..db.models import READ_STATES, Source
from ..export.citations import export
from .context import AppContext
from .detail_panel import DetailPanel
from .icons import icon
from .sidebar import COLLECTIONS
from .source_list import SourceListView
from .theme import theme
from .widgets.common import ColorDot, EmptyState, SearchField, amp, push_button, refresh_icons

EMPTY = {
    "all": ("library", "Your library is empty",
            "Search in Discover and add papers, import PDFs by dragging them here, or clip pages from the browser."),
    "starred": ("star", "No starred sources", "Star the papers that matter most to find them here."),
    "unread": ("inbox", "Inbox zero", "Everything in your library has been read or is in progress."),
    "pdfs": ("file-text", "No PDFs yet", "Use “Find PDF” on any source, or drop PDF files onto the window."),
    "notes": ("note", "No notes yet", "Open a source and use the Notes tab to capture your thinking."),
    "recent": ("clock", "Nothing added recently", "New sources you save will appear here."),
    "project": ("folder", "This project is empty",
                "Add sources from Discover, or drag library items onto the project in the sidebar."),
    "tag": ("tag", "No sources with this tag", ""),
    "search": ("search", "No matches", "Try a different word. Search covers titles, authors, abstracts, PDF text, notes and tags."),
}

SORTS = {"added": "Date added", "year": "Year", "title": "Title", "citations": "Citations"}


class LibraryPage(QWidget):
    request_discover = Signal()
    request_quick_add = Signal()
    project_notes = Signal(int)
    project_actions = Signal(int, object)

    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self.collection = "all"
        self.project_id: int | None = None
        self.tag: str | None = None
        self._pending_select: int | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        header = QFrame()
        header.setObjectName("Toolbar")
        hv = QVBoxLayout(header)
        hv.setContentsMargins(26, 20, 22, 14)
        hv.setSpacing(12)
        top = QHBoxLayout()
        top.setSpacing(10)
        self.dot = ColorDot("#7c6cf2", 14)
        top.addWidget(self.dot)
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        self.title = QLabel("All sources")
        self.title.setObjectName("PageTitle")
        self.subtitle = QLabel("")
        self.subtitle.setObjectName("PageSubtitle")
        self.subtitle.setWordWrap(True)
        title_col.addWidget(self.title)
        title_col.addWidget(self.subtitle)
        top.addLayout(title_col, 1)
        self.notes_btn = push_button("Project notes", "note")
        self.notes_btn.clicked.connect(lambda: self.project_id and self.project_notes.emit(self.project_id))
        self.proj_more = push_button("", "more", kind="Ghost")
        self.proj_more.clicked.connect(lambda: self.project_id and self.project_actions.emit(
            self.project_id, self.proj_more.mapToGlobal(self.proj_more.rect().bottomLeft())))
        self.import_btn = push_button("Import PDF", "upload")
        self.import_btn.clicked.connect(self._import)
        self.add_btn = push_button("Add", "plus", kind="Primary", tip="Add by DOI, arXiv id or link (Ctrl+L)")
        self.add_btn.clicked.connect(self.request_quick_add)
        for w in (self.notes_btn, self.proj_more, self.import_btn, self.add_btn):
            top.addWidget(w, 0, Qt.AlignmentFlag.AlignTop)
        hv.addLayout(top)

        tools = QHBoxLayout()
        tools.setSpacing(8)
        self.search = SearchField("Filter: titles, authors, abstracts, PDF text, notes, tags…")
        self.search.setMaximumWidth(520)
        self.search_timer = QTimer(self)
        self.search_timer.setSingleShot(True)
        self.search_timer.setInterval(180)
        self.search_timer.timeout.connect(self.reload)
        self.search.textChanged.connect(lambda _t: self.search_timer.start())
        tools.addWidget(self.search, 1)
        tools.addStretch(0)
        self.sort = QComboBox()
        for k, label in SORTS.items():
            self.sort.addItem(f"Sort: {label}", k)
        self.sort.currentIndexChanged.connect(self.reload)
        tools.addWidget(self.sort)
        self.export_btn = push_button("Export", "download")
        export_menu = QMenu(self)
        export_menu.addAction("BibTeX (.bib)…", lambda: self.export_file("bibtex"))
        export_menu.addAction("RIS (.ris), for Zotero, EndNote, Mendeley…", lambda: self.export_file("ris"))
        export_menu.addAction("APA reference list (.md)…", lambda: self.export_file("apa"))
        export_menu.addAction("MLA works cited (.md)…", lambda: self.export_file("mla"))
        self.export_btn.setMenu(export_menu)
        tools.addWidget(self.export_btn)
        hv.addLayout(tools)
        root.addWidget(header)

        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(12, 10, 12, 0)
        lv.setSpacing(6)
        self.bulk = QWidget()
        bl = QHBoxLayout(self.bulk)
        bl.setContentsMargins(10, 0, 10, 0)
        self.bulk_label = QLabel("")
        self.bulk_label.setObjectName("Muted")
        bl.addWidget(self.bulk_label, 1)
        self.bulk_star = push_button("Star", "star", kind="Ghost")
        self.bulk_star.clicked.connect(lambda: self._bulk("star"))
        self.bulk_read = push_button("Mark read", "check", kind="Ghost")
        self.bulk_read.clicked.connect(lambda: self._bulk("read"))
        self.bulk_proj = push_button("Add to project", "folder", kind="Ghost")
        self.bulk_proj_menu = QMenu(self)
        self.bulk_proj_menu.aboutToShow.connect(self._fill_bulk_projects)
        self.bulk_proj.setMenu(self.bulk_proj_menu)
        self.bulk_delete = push_button("Delete", "trash", kind="Ghost")
        self.bulk_delete.clicked.connect(lambda: self._bulk("delete"))
        for b in (self.bulk_star, self.bulk_read, self.bulk_proj, self.bulk_delete):
            bl.addWidget(b)
        self.bulk.setVisible(False)
        lv.addWidget(self.bulk)

        self.list_stack = QStackedWidget()
        self.list = SourceListView(mode="library")
        self.list.selectionModel().selectionChanged.connect(self._on_selection)
        self.list.customContextMenuRequested.connect(self._context_menu)
        self.list.doubleClicked.connect(self._open_item)
        self.list_stack.addWidget(self.list)
        self.empty = EmptyState("library", "", "", "Discover research")
        self.empty.action.connect(self.request_discover)
        self.list_stack.addWidget(self.empty)
        lv.addWidget(self.list_stack, 1)
        split.addWidget(left)

        self.detail = DetailPanel(ctx)
        split.addWidget(self.detail)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        split.setSizes([620, 480])
        self.splitter = split
        root.addWidget(split, 1)

        QShortcut(QKeySequence.StandardKey.Delete, self.list, activated=lambda: self._bulk("delete"))
        QShortcut(QKeySequence("S"), self.list, activated=lambda: self._bulk("toggle_star"))
        QShortcut(QKeySequence("R"), self.list, activated=lambda: self._bulk("cycle_read"))

        ctx.library_changed.connect(self.reload)
        ctx.source_changed.connect(self._on_source_changed)
        ctx.projects_changed.connect(self._refresh_header)
        ctx.notes_changed.connect(self._on_notes_changed)
        theme.changed.connect(self._on_theme)

    def _on_notes_changed(self, _sid) -> None:
        if self.collection == "notes":
            self.reload()

    def _on_theme(self, _p) -> None:
        refresh_icons(self)
        self.list.viewport().update()

    # ------------------------------------------------------------------ state
    def show_collection(self, collection: str) -> None:
        self.collection, self.project_id, self.tag = collection, None, None
        self._refresh_header()
        self.reload()

    def show_project(self, project_id: int) -> None:
        self.collection, self.project_id, self.tag = "all", project_id, None
        self._refresh_header()
        self.reload()

    def show_tag(self, tag: str) -> None:
        self.collection, self.project_id, self.tag = "all", None, tag
        self._refresh_header()
        self.reload()

    def select_after_reload(self, source_id: int) -> None:
        self._pending_select = source_id
        self.reload()

    def _refresh_header(self) -> None:
        is_project = self.project_id is not None
        self.notes_btn.setVisible(is_project)
        self.proj_more.setVisible(is_project)
        self.dot.setVisible(is_project)
        if is_project:
            proj = self.ctx.repo.get_project(self.project_id)
            if proj is None:
                self.show_collection("all")
                return
            self.title.setText(proj.name)
            self.dot.color = QColor(proj.color or theme.palette.accent)
            self.dot.update()
            self._desc = proj.description
        elif self.tag:
            self.title.setText(f"# {self.tag}")
            self._desc = ""
        else:
            self.title.setText(next(lbl for k, lbl, _ in COLLECTIONS if k == self.collection))
            self._desc = ""

    def reload(self) -> None:
        query = self.search.text().strip()
        sort = self.sort.currentData()
        if query and sort == "added":
            sort = "relevance"
        sources = self.ctx.repo.list_sources(collection=self.collection, project_id=self.project_id,
                                             tag=self.tag, query=query, sort=sort)
        current = self.list.current_source()
        keep = self._pending_select or (current.id if current else None)
        self._pending_select = None
        self.list.source_model.set_sources(sources)
        n = len(sources)
        noun = f"{n} source{'s' if n != 1 else ''}"
        desc = getattr(self, "_desc", "")
        self.subtitle.setText(f"{noun}  ·  {desc}" if desc else (f"{noun} matching “{query}”" if query else noun))
        self.export_btn.setEnabled(n > 0)
        if not sources:
            key = "search" if query else ("project" if self.project_id else ("tag" if self.tag else self.collection))
            ic, title, text = EMPTY[key]
            self.empty.set_content(ic, title, text)
            if self.empty.button:
                self.empty.button.setVisible(key in ("all", "project"))
            self.list_stack.setCurrentIndex(1)
            self.detail.show_source(None)
            return
        self.list_stack.setCurrentIndex(0)
        row = self.list.source_model.row_of(keep) if keep else -1
        self.list.setCurrentIndex(self.list.source_model.index(max(row, 0)))

    def _on_source_changed(self, sid: int) -> None:
        row = self.list.source_model.row_of(sid)
        if row < 0:
            return
        fresh = self.ctx.repo.get_source(sid)
        if fresh is None:
            return
        # if it no longer belongs in this view (e.g. un-starred in Starred) reload
        if (self.collection == "starred" and not fresh.starred) or (self.collection == "unread" and fresh.read_status != "unread") \
                or (self.tag and self.tag not in fresh.tags):
            QTimer.singleShot(0, self.reload)
            return
        self.list.source_model.sources[row] = fresh
        self.list.source_model.refresh_row(row)

    def _on_selection(self, *_a) -> None:
        sel = self.list.selected_sources()
        self.bulk.setVisible(len(sel) > 1)
        self.bulk_label.setText(f"{len(sel)} selected")
        self.detail.show_source(self.list.current_source() if sel else None)

    def _open_item(self, idx) -> None:
        src: Source = self.list.source_model.sources[idx.row()]
        if src.pdf_path:
            self.ctx.open_pdf_requested.emit(src)
        elif src.source_type == "web" and src.url:
            self.ctx.open_url_requested.emit(src.url)
        else:
            self.ctx.fetch_pdf(src)

    # ------------------------------------------------------------------ actions
    def _selected_ids(self) -> list[int]:
        return [s.id for s in self.list.selected_sources() if s.id is not None]

    def _bulk(self, action: str, project_id: int | None = None) -> None:
        sel = self.list.selected_sources()
        ids = [s.id for s in sel if s.id is not None]
        if not ids:
            return
        if action == "delete":
            from .dialogs import confirm

            noun = f"{len(ids)} sources" if len(ids) > 1 else f"“{sel[0].title[:70]}”"
            if confirm(self, "Delete from library?", f"{noun} and attached notes will be permanently removed.", "Delete"):
                self.ctx.delete_sources(ids)
        elif action == "star":
            for sid in ids:
                self.ctx.repo.set_starred(sid, True)
            self.ctx.library_changed.emit()
        elif action == "toggle_star":
            for s in sel:
                self.ctx.repo.set_starred(s.id, not s.starred)
            self.ctx.library_changed.emit()
        elif action == "read":
            for sid in ids:
                self.ctx.repo.set_read_status(sid, "read")
            self.ctx.library_changed.emit()
        elif action == "cycle_read":
            for s in sel:
                nxt = READ_STATES[(READ_STATES.index(s.read_status) + 1) % len(READ_STATES)]
                self.ctx.repo.set_read_status(s.id, nxt)
            self.ctx.library_changed.emit()
        elif action == "project" and project_id is not None:
            self.ctx.add_to_project(project_id, ids)

    def _set_many(self, ids: list[int], starred: bool | None = None, status: str | None = None) -> None:
        for sid in ids:
            if starred is not None:
                self.ctx.repo.set_starred(sid, starred)
            if status is not None:
                self.ctx.repo.set_read_status(sid, status)
        self.ctx.library_changed.emit()

    def _fill_bulk_projects(self) -> None:
        self.bulk_proj_menu.clear()
        for proj in self.ctx.repo.list_projects():
            self.bulk_proj_menu.addAction(icon("dot", proj.color, 14), amp(proj.name),
                                          lambda pid=proj.id: self._bulk("project", pid))

    def _context_menu(self, pos) -> None:
        idx = self.list.indexAt(pos)
        if not idx.isValid():
            return
        sel = self.list.selected_sources()
        src = self.list.current_source()
        ids = [s.id for s in sel]
        p = theme.palette
        menu = QMenu(self)
        if src and src.pdf_path:
            menu.addAction(icon("book-open", p.text2, 14), "Read PDF", lambda: self.ctx.open_pdf_requested.emit(src))
        elif src:
            menu.addAction(icon("file-text", p.text2, 14), "Find PDF", lambda: self.ctx.fetch_pdf(src))
        if src and src.link:
            menu.addAction(icon("globe", p.text2, 14), "Open in built-in browser",
                           lambda: self.ctx.open_url_requested.emit(src.link))
            menu.addAction(icon("external", p.text2, 14), "Open in web browser", lambda: self.ctx.open_external(src.link))
        menu.addSeparator()
        all_starred = all(s.starred for s in sel)
        menu.addAction(icon("star", p.text2, 14), "Unstar" if all_starred else "Star",
                       lambda: self._set_many(ids, starred=not all_starred))
        status = menu.addMenu(icon("check", p.text2, 14), "Mark as")
        for st in READ_STATES:
            status.addAction(st.title(), lambda st=st: self._set_many(ids, status=st))
        proj_menu = menu.addMenu(icon("folder", p.text2, 14), "Add to project")
        for proj in self.ctx.repo.list_projects():
            proj_menu.addAction(icon("dot", proj.color, 14), amp(proj.name),
                                lambda pid=proj.id: self.ctx.add_to_project(pid, ids))
        proj_menu.setEnabled(bool(proj_menu.actions()))
        if self.project_id is not None:
            menu.addAction(icon("x", p.text2, 14), "Remove from this project",
                           lambda: self.ctx.remove_from_project(self.project_id, ids))
        cite = menu.addMenu(icon("quote", p.text2, 14), "Copy citation")
        for fmt, label in (("apa", "APA"), ("mla", "MLA"), ("bibtex", "BibTeX"), ("ris", "RIS")):
            cite.addAction(label, lambda f=fmt: self.ctx.copy_citation(sel, f))
        menu.addSeparator()
        menu.addAction(icon("trash", p.danger, 14), "Delete…", lambda: self._bulk("delete"))
        menu.exec(self.list.viewport().mapToGlobal(pos))

    def _import(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, "Import PDFs", "", "PDF files (*.pdf)")
        if paths:
            self.ctx.import_pdf_files(paths, project_id=self.project_id)

    def export_file(self, fmt: str, sources: list[Source] | None = None, name: str | None = None) -> None:
        sources = sources if sources is not None else (self.list.selected_sources()
                                                       if len(self.list.selected_sources()) > 1
                                                       else self.list.source_model.sources)
        if not sources:
            return
        ext = {"bibtex": "bib", "ris": "ris", "apa": "md", "mla": "md"}[fmt]
        base = (name or self.title.text()).strip("# ").replace(" ", "_") or "library"
        path, _ = QFileDialog.getSaveFileName(self, "Export bibliography", f"{base}.{ext}", f"*.{ext}")
        if not path:
            return
        full = [self.ctx.repo.get_source(s.id) or s for s in sources]
        text = export(full, fmt)
        if fmt in ("apa", "mla"):
            text = "\n".join(f"- {line}" for line in text.strip().split("\n\n")) + "\n"
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        self.ctx.toast(f"Exported {len(full)} reference{'s' if len(full) != 1 else ''}", "success")
