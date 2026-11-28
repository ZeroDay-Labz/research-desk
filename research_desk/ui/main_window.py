"""The main window: sidebar + pages, shortcuts, drag-and-drop, persistence."""

from __future__ import annotations

from PySide6.QtCore import QByteArray, QSettings, Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QProgressBar,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .. import APP_NAME, ORG_NAME
from ..db.models import Source
from .browser_view import BrowserPage
from .command_palette import Command, CommandPalette
from .context import AppContext
from .dialogs import QuickAddDialog, SettingsDialog, ask_project, ask_text, confirm
from .icons import app_icon, icon
from .library_view import LibraryPage
from .notes_editor import ProjectNotesDialog
from .pdf_viewer import ReaderPage
from .search_view import SearchPage
from .sidebar import COLLECTIONS, Sidebar, build_project_menu
from .theme import theme
from .widgets.common import Kbd, ToastHost

PAGE_SEARCH, PAGE_LIBRARY, PAGE_BROWSER, PAGE_READER = range(4)


class DropOverlay(QFrame):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.hide()
        lay = QVBoxLayout(self)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label = QLabel("Drop PDFs to import them into your library")
        self.label.setStyleSheet("font-size: 15pt; font-weight: 650; background: transparent;")
        lay.addWidget(self.label)

    def restyle(self, *_a) -> None:
        p = theme.palette
        self.setStyleSheet(
            f"DropOverlay {{ background: {p.accent_soft}; border: 2px dashed {p.accent}; border-radius: 18px; }}"
        )


class MainWindow(QMainWindow):
    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self.qs = QSettings(ORG_NAME, "ResearchDesk")
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(app_icon())
        self.setMinimumSize(1100, 680)
        self.setAcceptDrops(True)
        self._previous_page = PAGE_LIBRARY

        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        outer.addLayout(body, 1)

        self.sidebar = Sidebar(ctx)
        body.addWidget(self.sidebar)
        self.pages = QStackedWidget()
        self.search_page = SearchPage(ctx)
        self.library_page = LibraryPage(ctx)
        # The browser (Chromium) is created on first use: faster startup, less memory
        self._browser: BrowserPage | None = None
        self._browser_slot = QWidget()
        self.reader_page = ReaderPage(ctx)
        for page in (self.search_page, self.library_page, self._browser_slot, self.reader_page):
            self.pages.addWidget(page)
        body.addWidget(self.pages, 1)

        # status bar
        status = QFrame()
        status.setObjectName("StatusBar")
        status.setFixedHeight(28)
        sl = QHBoxLayout(status)
        sl.setContentsMargins(14, 0, 14, 0)
        sl.setSpacing(10)
        self.busy_bar = QProgressBar()
        self.busy_bar.setRange(0, 0)
        self.busy_bar.setFixedWidth(80)
        self.busy_bar.setTextVisible(False)
        self.busy_bar.setVisible(False)
        self.status_text = QLabel("")
        self.status_text.setObjectName("StatusText")
        sl.addWidget(self.busy_bar)
        sl.addWidget(self.status_text, 1)
        hint = QLabel("Command palette")
        hint.setObjectName("StatusText")
        sl.addWidget(hint)
        sl.addWidget(Kbd("Ctrl K"))
        outer.addWidget(status)

        self.toasts = ToastHost(self)
        ctx.toasts = self.toasts
        self.palette_overlay = CommandPalette(self, self._commands)
        self.drop_overlay = DropOverlay(self)

        # wiring
        self.sidebar.navigate.connect(self._navigate)
        self.sidebar.new_project.connect(self.new_project)
        self.sidebar.quick_add.connect(self.quick_add)
        self.sidebar.open_settings.connect(self.open_settings)
        self.sidebar.toggle_theme.connect(self.toggle_theme)
        self.sidebar.project_menu.connect(self._project_menu)
        self.sidebar.tag_menu.connect(self._tag_menu)
        self.library_page.request_discover.connect(lambda: self.sidebar.select("search"))
        self.library_page.request_quick_add.connect(self.quick_add)
        self.library_page.project_notes.connect(self.project_notes)
        self.library_page.project_actions.connect(self._project_menu)
        self.reader_page.back.connect(self._leave_reader)
        ctx.open_pdf_requested.connect(self.open_reader)
        ctx.open_url_requested.connect(self.open_browser)
        ctx.select_source_requested.connect(self.reveal_source)
        ctx.busy_changed.connect(self._busy)
        ctx.library_changed.connect(self._update_status)
        theme.changed.connect(self.drop_overlay.restyle)
        self.drop_overlay.restyle()

        self._shortcuts()
        self._restore()
        self._update_status()

    # ------------------------------------------------------------------ navigation
    def _navigate(self, kind: str, value) -> None:
        if self.pages.currentIndex() == PAGE_READER:
            self.reader_page.leave()
        if kind == "search":
            self.pages.setCurrentIndex(PAGE_SEARCH)
            QTimer.singleShot(0, self.search_page.focus_search)
        elif kind == "browser":
            self.browser_page  # noqa: B018 - make sure it exists before showing it
            self.pages.setCurrentIndex(PAGE_BROWSER)
        elif kind == "collection":
            self.library_page.show_collection(value)
            self.pages.setCurrentIndex(PAGE_LIBRARY)
        elif kind == "project":
            self.library_page.show_project(value)
            self.pages.setCurrentIndex(PAGE_LIBRARY)
        elif kind == "tag":
            self.library_page.show_tag(value)
            self.pages.setCurrentIndex(PAGE_LIBRARY)

    def open_reader(self, src: Source) -> None:
        if self.pages.currentIndex() != PAGE_READER:
            self._previous_page = self.pages.currentIndex()
        if self.reader_page.open_source(src):
            self.pages.setCurrentIndex(PAGE_READER)

    def _leave_reader(self) -> None:
        self.reader_page.leave()
        self.pages.setCurrentIndex(self._previous_page)

    @property
    def browser_page(self) -> BrowserPage:
        if self._browser is None:
            current = self.pages.currentIndex()
            self._browser = BrowserPage(self.ctx)
            self.pages.removeWidget(self._browser_slot)
            self.pages.insertWidget(PAGE_BROWSER, self._browser)
            self._browser_slot.deleteLater()
            self.pages.setCurrentIndex(current)
        return self._browser

    def open_browser(self, url: str) -> None:
        self.sidebar.select("browser")
        self.browser_page.open_url(url)

    def reveal_source(self, sid: int) -> None:
        kind, value = self.sidebar.current()
        in_view = kind in ("collection", "project", "tag") and self.library_page.list.source_model.row_of(sid) >= 0
        if not in_view:
            self.sidebar.select("collection", "all")
        self.library_page.select_after_reload(sid)
        self.pages.setCurrentIndex(PAGE_LIBRARY)

    # ------------------------------------------------------------------ actions
    def new_project(self) -> None:
        result = ask_project(self)
        if result:
            proj = self.ctx.repo.create_project(*result)
            self.ctx.projects_changed.emit()
            self.sidebar.select("project", proj.id)
            self.ctx.toast(f"Created project {proj.name}", "success")

    def quick_add(self) -> None:
        dlg = QuickAddDialog(self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            kind, value = self.sidebar.current()
            self.ctx.quick_add(dlg.value(), project_id=value if kind == "project" else None)

    def import_pdfs(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, "Import PDFs", "", "PDF files (*.pdf)")
        kind, value = self.sidebar.current()
        self.ctx.import_pdf_files(paths, project_id=value if kind == "project" else None)

    def open_settings(self) -> None:
        dlg = SettingsDialog(self, self.ctx.settings)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            dlg.apply()
            self.search_page.chips.sync_from_settings()
            self.search_page.hero_chips.sync_from_settings()
            self.ctx.toast("Settings saved", "success")

    def toggle_theme(self) -> None:
        self.ctx.settings.theme = "light" if theme.palette.name == "dark" else "dark"
        self.ctx.settings.save()
        theme.apply(QApplication.instance(), self.ctx.settings.theme)

    def project_notes(self, project_id: int) -> None:
        proj = self.ctx.repo.get_project(project_id)
        if proj:
            ProjectNotesDialog(self.ctx, project_id, proj.name, self).exec()

    def _project_menu(self, project_id: int, pos) -> None:
        handlers = {
            "notes": self.project_notes,
            "edit": self._edit_project,
            "export": self._export_project,
            "delete": self._delete_project,
        }
        build_project_menu(self, self.ctx, project_id, handlers).exec(pos)

    def _edit_project(self, project_id: int) -> None:
        proj = self.ctx.repo.get_project(project_id)
        if not proj:
            return
        result = ask_project(self, proj.name, proj.description, proj.color, editing=True)
        if result:
            name, desc, color = result
            self.ctx.repo.update_project(project_id, name=name, description=desc, color=color)
            self.ctx.projects_changed.emit()

    def _export_project(self, project_id: int) -> None:
        proj = self.ctx.repo.get_project(project_id)
        if not proj:
            return
        sources = self.ctx.repo.list_sources(project_id=project_id)
        if not sources:
            self.ctx.toast("This project has no sources to export yet")
            return
        menu = QMenu(self)
        for fmt, label in (("bibtex", "BibTeX"), ("ris", "RIS"), ("apa", "APA"), ("mla", "MLA")):
            menu.addAction(label, lambda f=fmt: self.library_page.export_file(f, sources, proj.name))
        menu.exec(self.cursor().pos())

    def _delete_project(self, project_id: int) -> None:
        proj = self.ctx.repo.get_project(project_id)
        if proj and confirm(self, "Delete project?",
                            f"“{proj.name}” and its project notes will be deleted. "
                            "Its sources stay in your library.", "Delete project"):
            self.ctx.repo.delete_project(project_id)
            if self.sidebar.current() == ("project", project_id):
                self.sidebar._current_key = ("collection", "all")
            self.ctx.projects_changed.emit()
            self.ctx.toast(f"Deleted {proj.name}")

    def _tag_menu(self, tag: str, pos) -> None:
        p = theme.palette
        menu = QMenu(self)
        menu.addAction(icon("edit", p.text2, 14), "Rename tag…", lambda: self._rename_tag(tag))
        menu.addAction(icon("trash", p.danger, 14), "Delete tag", lambda: self._delete_tag(tag))
        menu.exec(pos)

    def _rename_tag(self, tag: str) -> None:
        new = ask_text(self, "Rename tag", "New name", tag)
        if new:
            self.ctx.repo.rename_tag(tag, new)
            if self.sidebar.current() == ("tag", tag):
                self.sidebar._current_key = ("tag", new.lstrip("#").strip())
            self.ctx.tags_changed.emit()
            self.ctx.library_changed.emit()

    def _delete_tag(self, tag: str) -> None:
        if confirm(self, "Delete tag?", f"#{tag} will be removed from every source.", "Delete"):
            self.ctx.repo.delete_tag(tag)
            if self.sidebar.current() == ("tag", tag):
                self.sidebar._current_key = ("collection", "all")
            self.ctx.tags_changed.emit()
            self.ctx.library_changed.emit()

    # ------------------------------------------------------------------ palette
    def _commands(self) -> list[Command]:
        p = theme.palette
        cmds = [
            Command("Search for research", "Action", "search", lambda: self.sidebar.select("search")),
            Command("New project", "Action", "folder", self.new_project, "Ctrl+Shift+N"),
            Command("Add by DOI, arXiv id or link", "Action", "link", self.quick_add, "Ctrl+L"),
            Command("Import PDF files", "Action", "upload", self.import_pdfs, "Ctrl+I"),
            Command("Open browser", "Action", "globe", lambda: self.sidebar.select("browser")),
            Command("Toggle light / dark theme", "Action", "sun" if p.name == "dark" else "moon", self.toggle_theme),
            Command("Settings", "Action", "settings", self.open_settings, "Ctrl+,"),
        ]
        for key, label, ic in COLLECTIONS:
            cmds.append(Command(label, "Go to", ic, lambda k=key: self.sidebar.select("collection", k)))
        for proj in self.ctx.repo.list_projects():
            cmds.append(Command(proj.name, "Project", "folder", lambda pid=proj.id: self.sidebar.select("project", pid),
                                color=proj.color))
        for tag in self.ctx.repo.list_tags():
            cmds.append(Command(f"# {tag.name}", "Tag", "tag", lambda t=tag.name: self.sidebar.select("tag", t)))
        for src in self.ctx.repo.list_sources(limit=1500):
            cmds.append(Command(src.title, "Paper", "file-text" if src.pdf_path else "book-open",
                                lambda sid=src.id: self.reveal_source(sid), src.short_authors(2)))
        return cmds

    # ------------------------------------------------------------------ chrome
    def _shortcuts(self) -> None:
        def sc(seq, fn) -> None:
            QShortcut(QKeySequence(seq), self, activated=fn, context=Qt.ShortcutContext.ApplicationShortcut)

        sc("Ctrl+K", self.palette_overlay.open)
        sc("Ctrl+P", self.palette_overlay.open)
        sc("Ctrl+L", self.quick_add)
        sc("Ctrl+I", self.import_pdfs)
        sc("Ctrl+Shift+N", self.new_project)
        sc("Ctrl+Shift+L", self.toggle_theme)
        sc("Ctrl+,", self.open_settings)
        sc("Ctrl+1", lambda: self.sidebar.select("search"))
        sc("Ctrl+2", lambda: self.sidebar.select("collection", "all"))
        sc("Ctrl+3", lambda: self.sidebar.select("browser"))
        sc("Ctrl+Shift+C", lambda: self.pages.currentIndex() == PAGE_BROWSER and self.browser_page.clip())
        sc("Ctrl+N", self._new_note)
        sc("Ctrl+F", self._focus_find)

    def _new_note(self) -> None:
        if self.pages.currentIndex() == PAGE_LIBRARY:
            self.library_page.detail.focus_notes()
        elif self.pages.currentIndex() == PAGE_SEARCH:
            self.search_page.detail.focus_notes()
        elif self.pages.currentIndex() == PAGE_READER:
            self.reader_page.notes.new_note()

    def _focus_find(self) -> None:
        i = self.pages.currentIndex()
        if i == PAGE_SEARCH:
            self.search_page.focus_search()
        elif i == PAGE_LIBRARY:
            self.library_page.search.setFocus()
            self.library_page.search.selectAll()
        elif i == PAGE_BROWSER:
            self.browser_page.url.setFocus()
            self.browser_page.url.selectAll()
        elif i == PAGE_READER:
            self.reader_page.find.setFocus()

    def _busy(self, busy: bool, message: str) -> None:
        self.busy_bar.setVisible(busy)
        if message:
            self.status_text.setText(message)
        if not busy:
            self._update_status()

    def _update_status(self) -> None:
        if self.busy_bar.isVisible():
            return
        c = self.ctx.repo.collection_counts()
        projects = len(self.ctx.repo.list_projects())
        self.status_text.setText(
            f"{_n(c['all'], 'source')}  ·  {_n(c['pdfs'], 'PDF')}  ·  {_n(projects, 'project')}  ·  {c['unread']} unread"
        )

    # drag & drop PDFs
    def _pdf_paths(self, e) -> list[str]:
        md = e.mimeData()
        if not md.hasUrls():
            return []
        return [u.toLocalFile() for u in md.urls() if u.isLocalFile() and u.toLocalFile().lower().endswith(".pdf")]

    def dragEnterEvent(self, e) -> None:  # noqa: N802
        if self._pdf_paths(e):
            e.acceptProposedAction()
            self.drop_overlay.setGeometry(self.rect().adjusted(16, 16, -16, -16))
            self.drop_overlay.show()
            self.drop_overlay.raise_()

    def dragLeaveEvent(self, e) -> None:  # noqa: N802
        self.drop_overlay.hide()

    def dropEvent(self, e) -> None:  # noqa: N802
        self.drop_overlay.hide()
        paths = self._pdf_paths(e)
        if paths:
            kind, value = self.sidebar.current()
            self.ctx.import_pdf_files(paths, project_id=value if kind == "project" else None)
            e.acceptProposedAction()

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self.toasts.reposition()
        if self.palette_overlay.isVisible():
            self.palette_overlay.open()

    # persistence
    def _restore(self) -> None:
        geo = self.qs.value("window/geometry")
        if isinstance(geo, QByteArray) and not geo.isEmpty():
            self.restoreGeometry(geo)
        else:
            self.resize(1440, 900)
        for name, split in (("search", self.search_page.splitter), ("library", self.library_page.splitter)):
            state = self.qs.value(f"window/split_{name}")
            if isinstance(state, QByteArray):
                split.restoreState(state)
        counts = self.ctx.repo.collection_counts()
        if counts["all"]:
            self.sidebar.select("collection", "all")
        else:
            self.sidebar.select("search")

    def closeEvent(self, e) -> None:  # noqa: N802
        self.reader_page.leave()
        self.library_page.detail.notes._save()
        self.search_page.detail.notes._save()
        self.qs.setValue("window/geometry", self.saveGeometry())
        self.qs.setValue("window/split_search", self.search_page.splitter.saveState())
        self.qs.setValue("window/split_library", self.library_page.splitter.saveState())
        self.qs.sync()
        if self._browser is not None:
            self._browser.shutdown()
        super().closeEvent(e)


def _n(count: int, noun: str) -> str:
    return f"{count} {noun}{'' if count == 1 else 's'}"
