"""Right-hand panel showing everything about one source, plus actions."""

from __future__ import annotations

import html

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..db.models import READ_STATES, Source
from ..workers import run_async
from .context import AppContext
from .icons import icon
from .notes_editor import NotesPanel
from .source_list import PROVIDER_LABELS, SourceListView
from .theme import theme
from .widgets.common import (
    Badge,
    EmptyState,
    FlowLayout,
    TagEditor,
    amp,
    push_button,
    refresh_icons,
    tool_button,
)

READ_LABELS = {"unread": "Unread", "reading": "Reading", "read": "Read"}


class SelectableLabel(QLabel):
    def __init__(self, text: str = "", object_name: str = "") -> None:
        super().__init__(text)
        self.setWordWrap(True)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse
                                     | Qt.TextInteractionFlag.LinksAccessibleByMouse)
        self.setOpenExternalLinks(True)
        if object_name:
            self.setObjectName(object_name)


class RelatedTab(QWidget):
    """References and citing papers via Semantic Scholar."""

    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self.src: Source | None = None
        self.kind = "references"
        self._loaded_for: tuple | None = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 10, 0, 0)
        lay.setSpacing(8)
        seg = QFrame()
        seg.setObjectName("SegmentBar")
        sl = QHBoxLayout(seg)
        sl.setContentsMargins(3, 3, 3, 3)
        sl.setSpacing(2)
        self.ref_btn = QPushButton("References")
        self.cit_btn = QPushButton("Cited by")
        for b, k in ((self.ref_btn, "references"), (self.cit_btn, "citations")):
            b.setObjectName("Segment")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=k: self.show_kind(k))
            sl.addWidget(b)
        self.ref_btn.setChecked(True)
        top = QHBoxLayout()
        top.addWidget(seg)
        top.addStretch(1)
        self.add_all = push_button("Add selected", "plus", kind="Ghost")
        self.add_all.clicked.connect(self._add_selected)
        top.addWidget(self.add_all)
        lay.addLayout(top)
        self.hint = QLabel("")
        self.hint.setObjectName("Muted")
        self.hint.setWordWrap(True)
        lay.addWidget(self.hint)
        self.list = SourceListView(mode="search")
        self.list.doubleClicked.connect(lambda idx: self._add([self.list.source_model.sources[idx.row()]]))
        lay.addWidget(self.list, 1)

    def set_source(self, src: Source | None) -> None:
        self.src = src
        self.list.source_model.set_sources([])
        self._loaded_for = None
        self.hint.setText("")

    def ensure_loaded(self) -> None:
        if self.src is None:
            return
        key = (self.src.dedupe_key(), self.kind)
        if self._loaded_for == key:
            return
        self._loaded_for = key
        ref = self._paper_ref(self.src)
        if not ref:
            self.hint.setText("Needs a DOI, arXiv, PubMed or Semantic Scholar id to look up related papers.")
            return
        self.hint.setText("Loading from Semantic Scholar…")
        provider = self.ctx.search.provider("semantic_scholar")
        kind = self.kind
        target = self.src

        def done(results: list[Source]) -> None:
            if self.src is not target or self.kind != kind:
                return
            self.list.source_model.set_sources(results, self.ctx.repo.library_keys())
            noun = "references" if kind == "references" else "citing papers"
            self.hint.setText(f"{len(results)} {noun}. Double-click to add one to your library." if results
                              else f"No {noun} found.")

        def failed(msg: str) -> None:
            if self.src is target:
                self._loaded_for = None
                self.hint.setText(msg + " (A free Semantic Scholar API key in Settings raises the limit.)")

        run_async(provider.related, ref, kind, 40, on_done=done, on_error=failed)

    @staticmethod
    def _paper_ref(src: Source) -> str:
        if s2 := src.external_ids.get("s2"):
            return s2
        if src.doi:
            return f"DOI:{src.doi}"
        if ax := src.external_ids.get("arxiv"):
            return f"ARXIV:{ax}"
        if pm := src.external_ids.get("pmid"):
            return f"PMID:{pm}"
        return ""

    def show_kind(self, kind: str) -> None:
        self.kind = kind
        self.ref_btn.setChecked(kind == "references")
        self.cit_btn.setChecked(kind == "citations")
        self.ensure_loaded()

    def _add(self, sources: list[Source]) -> None:
        if not sources:
            return
        if len(sources) == 1:
            self.ctx.add_to_library(sources[0])
        else:
            self.ctx.add_many(sources)
        self.list.source_model.library_keys = self.ctx.repo.library_keys()
        self.list.viewport().update()

    def _add_selected(self) -> None:
        self._add(self.list.selected_sources())


class DetailPanel(QWidget):
    """Shows a Source. Works for search results (not yet saved) and library items."""

    added = Signal(int)

    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self.src: Source | None = None
        self.setObjectName("DetailPanel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setMinimumWidth(380)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.stack = QStackedWidget()
        outer.addWidget(self.stack)

        self.empty = EmptyState("book-open", "Nothing selected",
                                "Pick a source to see its abstract, notes, tags and related papers.")
        self.stack.addWidget(self.empty)

        content = QWidget()
        root = QVBoxLayout(content)
        root.setContentsMargins(24, 22, 24, 16)
        root.setSpacing(10)

        self.badges = QHBoxLayout()
        self.badges.setSpacing(6)
        root.addLayout(self.badges)

        self.title = SelectableLabel("", "DetailTitle")
        root.addWidget(self.title)
        self.authors = SelectableLabel("", "DetailMeta")
        root.addWidget(self.authors)
        self.venue = SelectableLabel("", "Muted")
        root.addWidget(self.venue)

        # action row
        actions = QHBoxLayout()
        actions.setSpacing(6)
        self.add_btn = push_button("Add to library", "plus", kind="Primary")
        self.add_btn.clicked.connect(self._add_clicked)
        self.add_menu = QMenu(self)
        self.add_btn_arrow = tool_button("chevron-down", "Add to a project")
        self.add_btn_arrow.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.add_btn_arrow.setMenu(self.add_menu)
        self.add_menu.aboutToShow.connect(self._fill_add_menu)
        self.pdf_btn = push_button("Find PDF", "file-text")
        self.pdf_btn.clicked.connect(self._pdf_clicked)
        self.open_btn = tool_button("external", "Open publisher page in your web browser")
        self.open_btn.clicked.connect(lambda: self.src and self.ctx.open_external(self.src.link))
        self.web_btn = tool_button("globe", "Open in the built-in browser (to clip it)")
        self.web_btn.clicked.connect(lambda: self.src and self.ctx.open_url_requested.emit(self.src.link))
        self.cite_btn = tool_button("quote", "Copy citation")
        self.cite_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        cite_menu = QMenu(self)
        for fmt, label in (("apa", "APA 7th"), ("mla", "MLA 9th"), ("bibtex", "BibTeX"), ("ris", "RIS")):
            cite_menu.addAction(label, lambda f=fmt: self.src and self.ctx.copy_citation([self.src], f))
        self.cite_btn.setMenu(cite_menu)
        self.star_btn = tool_button("star", "Star")
        self.star_btn.clicked.connect(self._toggle_star)
        self.more_btn = tool_button("more", "More")
        self.more_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.more_menu = QMenu(self)
        self.more_menu.aboutToShow.connect(self._fill_more_menu)
        self.more_btn.setMenu(self.more_menu)
        self.web_btn.hide()
        for b in (self.add_btn, self.add_btn_arrow, self.pdf_btn):
            b.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            actions.addWidget(b)
        actions.addStretch(1)
        for b in (self.star_btn, self.cite_btn, self.open_btn, self.more_btn):
            actions.addWidget(b)
        root.addLayout(actions)

        # library-only: read state, projects, tags
        self.library_box = QWidget()
        lb = QVBoxLayout(self.library_box)
        lb.setContentsMargins(0, 4, 0, 0)
        lb.setSpacing(8)
        status_row = QHBoxLayout()
        status_row.setSpacing(6)
        self.status_seg = QFrame()
        self.status_seg.setObjectName("SegmentBar")
        ss = QHBoxLayout(self.status_seg)
        ss.setContentsMargins(3, 3, 3, 3)
        ss.setSpacing(2)
        self.status_buttons: dict[str, QPushButton] = {}
        for state in READ_STATES:
            b = QPushButton(READ_LABELS[state])
            b.setObjectName("Segment")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, s=state: self._set_status(s))
            ss.addWidget(b)
            self.status_buttons[state] = b
        status_row.addWidget(self.status_seg)
        status_row.addStretch(1)
        lb.addLayout(status_row)

        self.projects_wrap = QWidget()
        self.projects_flow = FlowLayout(self.projects_wrap, spacing=6)
        lb.addWidget(self.projects_wrap)
        self.tags = TagEditor()
        self.tags.added.connect(lambda t: self.src and self.src.id and self.ctx.add_tag(self.src.id, t))
        self.tags.removed.connect(lambda t: self.src and self.src.id and self.ctx.remove_tag(self.src.id, t))
        lb.addWidget(self.tags)
        root.addWidget(self.library_box)

        # tabs
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        overview = QScrollArea()
        overview.setWidgetResizable(True)
        overview.setFrameShape(QFrame.Shape.NoFrame)
        ov = QWidget()
        self.ov_layout = QVBoxLayout(ov)
        self.ov_layout.setContentsMargins(0, 12, 8, 12)
        self.ov_layout.setSpacing(12)
        self.tldr = QFrame()
        self.tldr.setObjectName("TldrBox")
        tl = QVBoxLayout(self.tldr)
        tl.setContentsMargins(14, 10, 14, 12)
        tl.setSpacing(4)
        tlh = QLabel("TL;DR")
        tlh.setObjectName("SectionLabel")
        self.tldr_text = SelectableLabel()
        tl.addWidget(tlh)
        tl.addWidget(self.tldr_text)
        self.ov_layout.addWidget(self.tldr)
        self.abstract_label = QLabel("ABSTRACT")
        self.abstract_label.setObjectName("SectionLabel")
        self.ov_layout.addWidget(self.abstract_label)
        self.abstract = SelectableLabel()
        self.abstract.setStyleSheet("line-height: 150%;")
        self.ov_layout.addWidget(self.abstract)
        ids_label = QLabel("IDENTIFIERS")
        ids_label.setObjectName("SectionLabel")
        self.ov_layout.addWidget(ids_label)
        self.identifiers = SelectableLabel()
        self.ov_layout.addWidget(self.identifiers)
        self.ov_layout.addStretch(1)
        overview.setWidget(ov)
        self.tabs.addTab(overview, "Overview")

        self.notes = NotesPanel(ctx)
        self.notes_locked = EmptyState("note", "Save to take notes",
                                       "Add this source to your library to attach notes and tags.",
                                       "Add to library")
        self.notes_locked.action.connect(self._add_clicked)
        self.notes_stack = QStackedWidget()
        self.notes_stack.addWidget(self.notes)
        self.notes_stack.addWidget(self.notes_locked)
        self.tabs.addTab(self.notes_stack, "Notes")

        self.related = RelatedTab(ctx)
        self.tabs.addTab(self.related, "Related")
        self.tabs.currentChanged.connect(self._tab_changed)
        root.addWidget(self.tabs, 1)

        self.stack.addWidget(content)
        ctx.source_changed.connect(self._on_source_changed)
        ctx.projects_changed.connect(self._on_projects_changed)
        ctx.notes_changed.connect(self._on_notes_changed)
        theme.changed.connect(self._on_theme)

    def _on_projects_changed(self) -> None:
        if self.src is not None and self.src.id is not None:
            self._fill_library_box()

    def _on_notes_changed(self, _sid) -> None:
        self._update_notes_tab_title()

    def _on_theme(self, _p) -> None:
        refresh_icons(self)
        self.show_source(self.src)

    # ------------------------------------------------------------------ show
    def show_source(self, src: Source | None) -> None:
        if src is not None and src.id is not None:
            fresh = self.ctx.repo.get_source(src.id)
            src = fresh or src
        elif src is not None:
            existing = self.ctx.repo.find_existing(src)
            if existing is not None:
                fresh = self.ctx.repo.get_source(existing)
                if fresh is not None:
                    fresh.tldr = fresh.tldr or src.tldr
                    src = fresh
        changed = self.src is None or src is None or self.src.dedupe_key() != src.dedupe_key() or self.src.id != src.id
        self.src = src
        if src is None:
            self.stack.setCurrentIndex(0)
            return
        self.stack.setCurrentIndex(1)
        p = theme.palette

        while self.badges.count():
            w = self.badges.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.badges.addWidget(Badge(src.type_label, p.info if src.source_type == "preprint" else p.text2))
        if src.is_open_access:
            self.badges.addWidget(Badge("Open access", p.success))
        if src.citation_count:
            self.badges.addWidget(Badge(f"{src.citation_count:,} citations", p.warning))
        if src.pdf_path:
            self.badges.addWidget(Badge("PDF saved", p.danger))
        self.badges.addStretch(1)

        self.title.setText(html.escape(src.title))
        authors = src.authors
        if len(authors) > 12:
            text = ", ".join(authors[:12]) + f" and {len(authors) - 12} more"
        else:
            text = ", ".join(authors)
        self.authors.setText(html.escape(text) if text else "<i>Unknown authors</i>")
        venue_bits = [b for b in (src.venue, str(src.year) if src.year else "") if b]
        self.venue.setText(html.escape("  ·  ".join(venue_bits)))
        self.venue.setVisible(bool(venue_bits))

        in_lib = src.id is not None
        self.add_btn.setVisible(not in_lib)
        self.add_btn_arrow.setVisible(not in_lib)
        self.pdf_btn.setText("Read PDF" if src.pdf_path else "Find PDF")
        self.pdf_btn.setObjectName("Primary" if in_lib and src.pdf_path else "")
        self.pdf_btn.style().unpolish(self.pdf_btn)
        self.pdf_btn.style().polish(self.pdf_btn)
        self.pdf_btn.setIcon(icon("book-open" if src.pdf_path else "file-text",
                                  p.accent_text if in_lib and src.pdf_path else p.text2, 16))
        self.pdf_btn.setProperty("iconName", None)
        self.open_btn.setEnabled(bool(src.link))
        self.web_btn.setEnabled(bool(src.link))
        self.star_btn.setVisible(in_lib)
        self.star_btn.setIcon(icon("star-filled" if src.starred else "star",
                                   p.warning if src.starred else p.text2, 18))
        self.star_btn.setToolTip("Unstar" if src.starred else "Star")
        self.library_box.setVisible(in_lib)

        # overview
        self.tldr.setVisible(bool(src.tldr))
        self.tldr_text.setText(html.escape(src.tldr))
        abstract = src.abstract or (src.full_text[:1500] + "…" if src.full_text else "")
        self.abstract_label.setText("ABSTRACT" if src.abstract else ("EXCERPT" if abstract else "ABSTRACT"))
        self.abstract.setText(html.escape(abstract) if abstract else
                              f"<span style='color:{p.muted}'>No abstract available.</span>")
        rows = []
        if src.doi:
            rows.append(f"DOI&nbsp;&nbsp;<a href='https://doi.org/{html.escape(src.doi)}' style='color:{p.accent}'>{html.escape(src.doi)}</a>")
        labels = {"pmid": ("PubMed", "https://pubmed.ncbi.nlm.nih.gov/{}/"),
                  "pmcid": ("PMC", "https://pmc.ncbi.nlm.nih.gov/articles/{}/"),
                  "arxiv": ("arXiv", "https://arxiv.org/abs/{}"),
                  "openalex": ("OpenAlex", "https://openalex.org/{}"),
                  "s2": ("Semantic Scholar", "https://www.semanticscholar.org/paper/{}")}
        for key, (label, pattern) in labels.items():
            if v := src.external_ids.get(key):
                rows.append(f"{label}&nbsp;&nbsp;<a href='{pattern.format(html.escape(v))}' style='color:{p.accent}'>{html.escape(v)}</a>")
        if src.url and not src.doi:
            rows.append(f"URL&nbsp;&nbsp;<a href='{html.escape(src.url)}' style='color:{p.accent}'>{html.escape(src.url[:70])}</a>")
        if src.providers:
            rows.append(f"<span style='color:{p.muted}'>Found via {', '.join(PROVIDER_LABELS.get(k, k) for k in src.providers)}</span>")
        if src.added_at:
            rows.append(f"<span style='color:{p.muted}'>Added {src.added_at[:10]}</span>")
        self.identifiers.setText("<br>".join(rows) or "—")

        if in_lib:
            self._fill_library_box()
            self.notes_stack.setCurrentIndex(0)
            if changed:
                self.notes.load(source_id=src.id)
        else:
            self.notes_stack.setCurrentIndex(1)
        self._update_notes_tab_title()
        if changed:
            self.related.set_source(src)
            if self.tabs.currentIndex() == 2:
                self.related.ensure_loaded()

    def _fill_library_box(self) -> None:
        src = self.src
        if src is None or src.id is None:
            return
        for state, b in self.status_buttons.items():
            b.setChecked(state == src.read_status)
        self.projects_flow.clear()
        p = theme.palette
        for proj in self.ctx.repo.projects_for_source(src.id):
            chip = QPushButton(amp(proj.name))
            chip.setObjectName("Chip")
            chip.setIcon(icon("dot", proj.color, 14))
            chip.setIconSize(QSize(14, 14))
            chip.setToolTip(f"Remove from {proj.name}")
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.clicked.connect(lambda _=False, pid=proj.id: self.ctx.remove_from_project(pid, [src.id]))
            self.projects_flow.addWidget(chip)
        add = QPushButton("Add to project")
        add.setObjectName("Chip")
        add.setIcon(icon("folder", p.text2, 14))
        add.setIconSize(QSize(14, 14))
        add.setCursor(Qt.CursorShape.PointingHandCursor)
        menu = QMenu(add)
        menu.aboutToShow.connect(lambda m=menu: self._fill_project_menu(m))
        add.setMenu(menu)
        self.projects_flow.addWidget(add)
        known = [t.name for t in self.ctx.repo.list_tags()]
        self.tags.set_tags(src.tags, known)

    def _fill_project_menu(self, menu: QMenu, adding_new_source: bool = False) -> None:
        menu.clear()
        projects = self.ctx.repo.list_projects()
        current = {p.id for p in self.ctx.repo.projects_for_source(self.src.id)} if self.src and self.src.id else set()
        for proj in projects:
            act = menu.addAction(icon("dot", proj.color, 14), amp(proj.name))
            act.setEnabled(proj.id not in current)
            act.triggered.connect(lambda _=False, pid=proj.id: self._add_to_project(pid))
        if projects:
            menu.addSeparator()
        menu.addAction(icon("plus", theme.palette.text2, 14), "New project…", self._new_project_and_add)

    def _fill_add_menu(self) -> None:
        self._fill_project_menu(self.add_menu, adding_new_source=True)

    def _new_project_and_add(self) -> None:
        from .dialogs import ask_project

        result = ask_project(self)
        if result:
            proj = self.ctx.repo.create_project(*result)
            self.ctx.projects_changed.emit()
            self._add_to_project(proj.id)

    def _add_to_project(self, project_id: int) -> None:
        if self.src is None:
            return
        if self.src.id is None:
            sid = self.ctx.add_to_library(self.src, project_id=project_id)
            self.added.emit(sid)
            self.show_source(self.ctx.repo.get_source(sid))
        else:
            self.ctx.add_to_project(project_id, [self.src.id])

    def _fill_more_menu(self) -> None:
        m = self.more_menu
        m.clear()
        src = self.src
        if src is None:
            return
        p = theme.palette
        if src.link:
            m.addAction(icon("globe", p.text2, 14), "Open in built-in browser (to clip)",
                        lambda: self.ctx.open_url_requested.emit(src.link))
            m.addSeparator()
        if src.doi:
            m.addAction(icon("link", p.text2, 14), "Copy DOI", lambda: self.ctx.copy_text(src.doi, "DOI copied"))
        if src.link:
            m.addAction(icon("link", p.text2, 14), "Copy link", lambda: self.ctx.copy_text(src.link, "Link copied"))
        if src.id is not None:
            if src.pdf_path:
                m.addAction(icon("refresh", p.text2, 14), "Re-download PDF", lambda: self.ctx.fetch_pdf(src))
            m.addSeparator()
            m.addAction(icon("trash", p.danger, 14), "Delete from library", self._delete)

    # ------------------------------------------------------------------ actions
    def _add_clicked(self) -> None:
        if self.src is None or self.src.id is not None:
            return
        sid = self.ctx.add_to_library(self.src)
        self.added.emit(sid)
        self.show_source(self.ctx.repo.get_source(sid))

    def _pdf_clicked(self) -> None:
        if self.src is None:
            return
        if self.src.pdf_path:
            self.ctx.open_pdf_requested.emit(self.src)
        else:
            was_new = self.src.id is None
            self.ctx.fetch_pdf(self.src)
            if was_new and self.src.id is not None:
                self.added.emit(self.src.id)
                self.show_source(self.ctx.repo.get_source(self.src.id))

    def _toggle_star(self) -> None:
        if self.src and self.src.id:
            self.ctx.set_starred(self.src.id, not self.src.starred)

    def _set_status(self, status: str) -> None:
        if self.src and self.src.id:
            self.ctx.set_read_status(self.src.id, status)

    def _delete(self) -> None:
        from .dialogs import confirm

        if self.src and self.src.id and confirm(self, "Delete source?",
                                                f"“{self.src.title[:80]}” and its notes will be removed.", "Delete"):
            self.ctx.delete_sources([self.src.id])
            self.show_source(None)

    def _on_source_changed(self, sid: int) -> None:
        if self.src is not None and self.src.id == sid:
            self.show_source(self.src)

    def _tab_changed(self, i: int) -> None:
        if i == 2:
            self.related.ensure_loaded()

    def _update_notes_tab_title(self) -> None:
        n = len(self.ctx.repo.list_notes(source_id=self.src.id)) if self.src and self.src.id else 0
        self.tabs.setTabText(1, f"Notes  {n}" if n else "Notes")

    def focus_notes(self) -> None:
        if self.src is not None:
            self.tabs.setCurrentIndex(1)
            if self.src.id is not None:
                self.notes.new_note()
