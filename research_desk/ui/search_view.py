"""Discover: federated search across scholarly databases and the web."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..db.models import Source
from ..search.aggregator import SCHOLARLY, SearchOutcome
from ..workers import run_async
from .context import AppContext
from .detail_panel import DetailPanel
from .icons import icon
from .source_list import SourceListView
from .theme import theme
from .widgets.common import EmptyState, FlowLayout, SearchField, amp, push_button, refresh_icons

EXAMPLES = [
    "CRISPR off-target effects",
    "microplastics human health",
    "protein structure prediction deep learning",
    "long COVID cognitive impairment",
    "gut microbiome depression",
    "perovskite solar cell stability",
]

TYPE_FILTERS = {"all": "All types", "article": "Articles", "review": "Reviews", "preprint": "Preprints"}
SORTS = {"relevance": "Best match", "newest": "Newest first", "cited": "Most cited"}


class ScopeToggle(QFrame):
    changed = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("SegmentBar")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.setSpacing(2)
        self.buttons: dict[str, QPushButton] = {}
        for key, label, ic in (("scholarly", "Scholarly", "book-open"), ("web", "Web", "globe")):
            b = QPushButton(label)
            b.setObjectName("Segment")
            b.setCheckable(True)
            b.setProperty("iconName", ic)
            b.setIcon(icon(ic, theme.palette.text2, 15))
            b.setIconSize(QSize(15, 15))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: self.set_scope(k, emit=True))
            lay.addWidget(b)
            self.buttons[key] = b
        self.scope = "scholarly"
        self.buttons["scholarly"].setChecked(True)

    def set_scope(self, key: str, emit: bool = False) -> None:
        self.scope = key
        for k, b in self.buttons.items():
            b.setChecked(k == key)
        if emit:
            self.changed.emit(key)


class ProviderChips(QWidget):
    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self.flow = FlowLayout(self, spacing=6)
        self.chips: dict[str, QPushButton] = {}
        for cls in SCHOLARLY:
            chip = QPushButton(cls.label)
            chip.setObjectName("Chip")
            chip.setCheckable(True)
            chip.setChecked(cls.key in ctx.settings.enabled_providers)
            chip.setToolTip(cls.description)
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.toggled.connect(self._persist)
            self.flow.addWidget(chip)
            self.chips[cls.key] = chip

    def selected(self) -> list[str]:
        return [k for k, c in self.chips.items() if c.isChecked()]

    def _persist(self) -> None:
        sel = self.selected()
        if not sel:
            return
        self.ctx.settings.enabled_providers = sel
        self.ctx.settings.save()

    def sync_from_settings(self) -> None:
        for k, c in self.chips.items():
            c.blockSignals(True)
            c.setChecked(k in self.ctx.settings.enabled_providers)
            c.blockSignals(False)

    def set_status(self, key: str, count: int | None, error: str = "") -> None:
        chip = self.chips.get(key)
        if chip is None:
            return
        base = next(c.label for c in SCHOLARLY if c.key == key)
        p = theme.palette
        if error:
            chip.setText(f"{base}  ·  unavailable")
            chip.setToolTip(error)
            chip.setIcon(icon("x", p.danger, 12))
        elif count is None:
            chip.setText(base)
            chip.setToolTip(next(c.description for c in SCHOLARLY if c.key == key))
            chip.setIcon(icon("dot", p.muted, 12) if chip.isChecked() else icon("dot", "#00000000", 12))
        else:
            chip.setText(f"{base}  ·  {count}")
            chip.setIcon(icon("check", p.success, 12))
        chip.setIconSize(QSize(12, 12))

    def reset(self) -> None:
        for k, chip in self.chips.items():
            base = next(c.label for c in SCHOLARLY if c.key == k)
            chip.setText(base)
            chip.setIcon(icon("dot", "#00000000", 12))


class SearchPage(QWidget):
    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self.generation = 0
        self.outcome: SearchOutcome | None = None
        self.stack = QStackedWidget()
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(self.stack)
        self._build_hero()
        self._build_results()
        ctx.library_changed.connect(self._refresh_library_marks)
        theme.changed.connect(self._on_theme)

    def _on_theme(self, _p) -> None:
        refresh_icons(self)

    # ------------------------------------------------------------------ hero
    def _build_hero(self) -> None:
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(40, 40, 40, 40)
        outer.addStretch(2)
        col = QWidget()
        col.setMaximumWidth(760)
        v = QVBoxLayout(col)
        v.setSpacing(14)
        title = QLabel("Discover research")
        title.setObjectName("HeroTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub = QLabel("Search hundreds of millions of papers, studies and preprints from OpenAlex, PubMed, arXiv, "
                     "Europe PMC, Crossref and Semantic Scholar at once, or search the open web.")
        sub.setObjectName("HeroSubtitle")
        sub.setWordWrap(True)
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(title)
        v.addWidget(sub)
        v.addSpacing(10)
        self.hero_field = SearchField("Search papers, topics, authors, DOIs…", hero=True)
        self.hero_field.returnPressed.connect(lambda: self.run_search(self.hero_field.text()))
        v.addWidget(self.hero_field)
        row = QHBoxLayout()
        self.hero_scope = ScopeToggle()
        self.hero_scope.changed.connect(self._hero_scope_changed)
        row.addWidget(self.hero_scope, 0, Qt.AlignmentFlag.AlignTop)
        row.addSpacing(10)
        self.hero_chips = ProviderChips(self.ctx)
        row.addWidget(self.hero_chips, 1)
        v.addLayout(row)
        v.addSpacing(18)
        try_label = QLabel("TRY")
        try_label.setObjectName("SectionLabel")
        try_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(try_label)
        ex = QWidget()
        exf = FlowLayout(ex, spacing=8)
        for q in EXAMPLES:
            b = QPushButton(q)
            b.setObjectName("Chip")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, q=q: self.run_search(q))
            exf.addWidget(b)
        exwrap = QHBoxLayout()
        exwrap.addStretch(1)
        ex.setMaximumWidth(640)
        ex.setMinimumWidth(640)
        exwrap.addWidget(ex)
        exwrap.addStretch(1)
        v.addLayout(exwrap)
        h = QHBoxLayout()
        h.addStretch(1)
        h.addWidget(col, 10)
        h.addStretch(1)
        outer.addLayout(h)
        outer.addStretch(3)
        self.stack.addWidget(page)

    def _hero_scope_changed(self, scope: str) -> None:
        self.hero_chips.setVisible(scope == "scholarly")

    # ------------------------------------------------------------------ results
    def _build_results(self) -> None:
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        top = QFrame()
        top.setObjectName("Toolbar")
        tv = QVBoxLayout(top)
        tv.setContentsMargins(22, 16, 22, 10)
        tv.setSpacing(10)
        row = QHBoxLayout()
        row.setSpacing(10)
        self.field = SearchField("Search papers, topics, authors, DOIs…", hero=True)
        self.field.returnPressed.connect(lambda: self.run_search(self.field.text()))
        row.addWidget(self.field, 1)
        self.scope = ScopeToggle()
        self.scope.changed.connect(lambda _s: self.run_search(self.field.text()))
        row.addWidget(self.scope, 0, Qt.AlignmentFlag.AlignVCenter)
        tv.addLayout(row)
        self.chips = ProviderChips(self.ctx)
        for chip in self.chips.chips.values():
            chip.toggled.connect(lambda _c: self.run_search(self.field.text()))
        tv.addWidget(self.chips)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.setVisible(False)
        v.addWidget(top)
        v.addWidget(self.progress)

        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(12, 12, 12, 0)
        lv.setSpacing(8)
        filters = QHBoxLayout()
        filters.setContentsMargins(10, 0, 10, 0)
        filters.setSpacing(8)
        self.summary = QLabel("")
        self.summary.setObjectName("Muted")
        filters.addWidget(self.summary, 1)
        self.type_combo = QComboBox()
        for k, label in TYPE_FILTERS.items():
            self.type_combo.addItem(label, k)
        self.type_combo.currentIndexChanged.connect(self._apply_filters)
        self.year_from = QSpinBox()
        self.year_from.setRange(0, 2100)
        self.year_from.setSpecialValueText("Any year")
        self.year_from.setPrefix("Since ")
        self.year_from.setValue(0)
        self.year_from.setFixedWidth(110)
        self.year_from.valueChanged.connect(self._apply_filters)
        self.oa_only = QCheckBox("Open access")
        self.oa_only.toggled.connect(self._apply_filters)
        self.sort_combo = QComboBox()
        for k, label in SORTS.items():
            self.sort_combo.addItem(label, k)
        self.sort_combo.currentIndexChanged.connect(self._apply_filters)
        for w in (self.type_combo, self.year_from, self.oa_only, self.sort_combo):
            filters.addWidget(w)
        lv.addLayout(filters)
        actions = QHBoxLayout()
        actions.setContentsMargins(10, 0, 10, 0)
        self.selection_label = QLabel("")
        self.selection_label.setObjectName("Muted")
        actions.addWidget(self.selection_label, 1)
        self.add_sel = push_button("Add selected", "plus")
        self.add_sel.clicked.connect(self._add_selected)
        self.add_sel_proj = push_button("Add to project", "folder")
        self.proj_menu = QMenu(self)
        self.proj_menu.aboutToShow.connect(self._fill_proj_menu)
        self.add_sel_proj.setMenu(self.proj_menu)
        actions.addWidget(self.add_sel)
        actions.addWidget(self.add_sel_proj)
        self.actions_row = QWidget()
        self.actions_row.setLayout(actions)
        self.actions_row.setVisible(False)
        lv.addWidget(self.actions_row)

        self.results_stack = QStackedWidget()
        self.list = SourceListView(mode="search")
        self.list.selectionModel().selectionChanged.connect(self._on_selection)
        self.list.customContextMenuRequested.connect(self._context_menu)
        self.list.doubleClicked.connect(lambda idx: self.detail._add_clicked())
        self.results_stack.addWidget(self.list)
        self.no_results = EmptyState("search", "No results", "Try broader terms, fewer filters, or more sources.")
        self.results_stack.addWidget(self.no_results)
        lv.addWidget(self.results_stack, 1)
        split.addWidget(left)

        self.detail = DetailPanel(self.ctx)
        self.detail.added.connect(lambda _sid: self._refresh_library_marks())
        split.addWidget(self.detail)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        split.setSizes([640, 460])
        self.splitter = split
        v.addWidget(split, 1)
        self.stack.addWidget(page)

    # ------------------------------------------------------------------ search
    def focus_search(self) -> None:
        f = self.hero_field if self.stack.currentIndex() == 0 else self.field
        f.setFocus()
        f.selectAll()

    def run_search(self, query: str) -> None:
        query = query.strip()
        if not query:
            return
        if self.stack.currentIndex() == 0:
            self.scope.set_scope(self.hero_scope.scope)
            for k, chip in self.chips.chips.items():
                chip.blockSignals(True)
                chip.setChecked(self.hero_chips.chips[k].isChecked())
                chip.blockSignals(False)
        self.stack.setCurrentIndex(1)
        self.field.setText(query)
        scope = self.scope.scope
        self.chips.setVisible(scope == "scholarly")
        providers = ["web"] if scope == "web" else self.chips.selected()
        if not providers:
            self.ctx.toast("Select at least one source to search", "warning")
            return
        self.generation += 1
        gen = self.generation
        self.progress.setVisible(True)
        self.chips.reset()
        for k in providers:
            self.chips.set_status(k, None)
        self.summary.setText(f"Searching {len(providers)} source{'s' if len(providers) > 1 else ''}…")
        self.list.source_model.set_sources([])
        self.results_stack.setCurrentIndex(0)
        self.detail.show_source(None)

        def work(progress):
            return self.ctx.search.search(query, providers,
                                          on_provider_done=lambda k, n, e: progress((k, n, e)))

        def on_progress(info) -> None:
            if gen == self.generation:
                k, n, e = info
                self.chips.set_status(k, n, e)

        def done(outcome: SearchOutcome) -> None:
            if gen != self.generation:
                return
            self.progress.setVisible(False)
            self.outcome = outcome
            self._apply_filters()
            if outcome.errors and not outcome.results:
                self.ctx.toast("; ".join(outcome.errors.values()), "error", timeout=7000)
            elif outcome.errors and scope == "scholarly":
                names = ", ".join(next(c.label for c in SCHOLARLY if c.key == k) for k in outcome.errors)
                self.ctx.toast(f"Some sources were unavailable: {names}", "warning")

        def failed(msg: str) -> None:
            if gen == self.generation:
                self.progress.setVisible(False)
                self.summary.setText("")
                self.ctx.toast(f"Search failed: {msg}", "error")

        run_async(work, on_done=done, on_error=failed, on_progress=on_progress)

    def _filtered(self) -> list[Source]:
        if self.outcome is None:
            return []
        items = list(self.outcome.results)
        t = self.type_combo.currentData()
        if t != "all":
            items = [s for s in items if s.source_type == t]
        if (y := self.year_from.value()) > 0:
            items = [s for s in items if (s.year or 0) >= y]
        if self.oa_only.isChecked():
            items = [s for s in items if s.is_open_access or s.pdf_url]
        sort = self.sort_combo.currentData()
        if sort == "newest":
            items.sort(key=lambda s: s.year or 0, reverse=True)
        elif sort == "cited":
            items.sort(key=lambda s: s.citation_count or 0, reverse=True)
        return items

    def _apply_filters(self) -> None:
        if self.outcome is None:
            return
        items = self._filtered()
        total = len(self.outcome.results)
        self.list.source_model.set_sources(items, self.ctx.repo.library_keys())
        shown = f"{len(items)} of {total}" if len(items) != total else f"{total}"
        self.summary.setText(f"{shown} results for “{self.outcome.query}”")
        if not items:
            self.results_stack.setCurrentIndex(1)
        else:
            self.results_stack.setCurrentIndex(0)
            self.list.setCurrentIndex(self.list.source_model.index(0))

    def _on_selection(self, *_a) -> None:
        sel = self.list.selected_sources()
        self.actions_row.setVisible(len(sel) > 1)
        self.selection_label.setText(f"{len(sel)} selected" if len(sel) > 1 else "")
        self.detail.show_source(self.list.current_source() if sel else None)

    def _refresh_library_marks(self) -> None:
        self.list.source_model.library_keys = self.ctx.repo.library_keys()
        self.list.viewport().update()

    def _add_selected(self, project_id: int | None = None) -> None:
        sel = self.list.selected_sources()
        if sel:
            self.ctx.add_many(sel, project_id)
            self._refresh_library_marks()

    def _fill_proj_menu(self) -> None:
        self.proj_menu.clear()
        for proj in self.ctx.repo.list_projects():
            self.proj_menu.addAction(icon("dot", proj.color, 14), amp(proj.name),
                                     lambda pid=proj.id: self._add_selected(pid))
        if not self.proj_menu.actions():
            a = self.proj_menu.addAction("No projects yet")
            a.setEnabled(False)

    def _context_menu(self, pos) -> None:
        idx = self.list.indexAt(pos)
        if not idx.isValid():
            return
        sel = self.list.selected_sources()
        p = theme.palette
        menu = QMenu(self)
        menu.addAction(icon("plus", p.text2, 14), f"Add {len(sel)} to library" if len(sel) > 1 else "Add to library",
                       self._add_selected)
        sub = menu.addMenu(icon("folder", p.text2, 14), "Add to project")
        for proj in self.ctx.repo.list_projects():
            sub.addAction(icon("dot", proj.color, 14), amp(proj.name), lambda pid=proj.id: self._add_selected(pid))
        sub.setEnabled(bool(sub.actions()))
        cite = menu.addMenu(icon("quote", p.text2, 14), "Copy citation")
        for fmt, label in (("apa", "APA"), ("mla", "MLA"), ("bibtex", "BibTeX"), ("ris", "RIS")):
            cite.addAction(label, lambda f=fmt: self.ctx.copy_citation(sel, f))
        src = self.list.current_source()
        if src and src.link:
            menu.addSeparator()
            menu.addAction(icon("globe", p.text2, 14), "Open in built-in browser",
                           lambda: self.ctx.open_url_requested.emit(src.link))
            menu.addAction(icon("external", p.text2, 14), "Open in web browser",
                           lambda: self.ctx.open_external(src.link))
        menu.exec(self.list.viewport().mapToGlobal(pos))
