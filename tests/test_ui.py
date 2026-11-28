"""Offscreen UI tests: build the real window and drive it without network access."""

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, Qt

from research_desk.config import Settings
from research_desk.db.models import Source
from research_desk.db.repository import Repository
from research_desk.ui.context import AppContext
from research_desk.ui.main_window import PAGE_LIBRARY, PAGE_SEARCH, MainWindow
from research_desk.ui.theme import theme


@pytest.fixture
def window(qtbot, qapp):
    theme.apply(qapp, "dark")
    ctx = AppContext(Repository(":memory:"), Settings())
    w = MainWindow(ctx)
    w.show()
    yield w
    # Delete the window (and its signal connections) before closing the database
    w.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    w.close()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    ctx.shutdown()


def paper(i, **kw):
    return Source(title=f"Paper number {i} about enzymes", authors=["Ada Lovelace"], year=2020 + i,
                  doi=f"10.1/{i}", abstract="Catalysis kinetics.", **kw)


def test_starts_on_discover_when_library_empty(window):
    assert window.pages.currentIndex() == PAGE_SEARCH


def test_add_sources_flows_into_library_and_sidebar(window, qtbot):
    ctx = window.ctx
    proj = ctx.repo.create_project("Enzymes")
    ctx.projects_changed.emit()
    ctx.add_to_library(paper(1), project_id=proj.id, quiet=True)
    ctx.add_to_library(paper(2), quiet=True)
    window.sidebar.select("collection", "all")
    assert window.pages.currentIndex() == PAGE_LIBRARY
    assert len(window.library_page.list.source_model.sources) == 2
    window.sidebar.select("project", proj.id)
    assert len(window.library_page.list.source_model.sources) == 1
    assert window.library_page.title.text() == "Enzymes"


def test_library_filter_and_detail_panel(window, qtbot):
    ctx = window.ctx
    sid = ctx.add_to_library(paper(1), quiet=True)
    ctx.add_to_library(Source(title="Unrelated astronomy", doi="10.1/x"), quiet=True)
    window.sidebar.select("collection", "all")
    window.library_page.search.setText("enzymes")
    qtbot.waitUntil(lambda: len(window.library_page.list.source_model.sources) == 1, timeout=2000)
    window.library_page.list.select_source_id(sid)
    detail = window.library_page.detail
    assert detail.src.id == sid
    assert "enzymes" in detail.title.text()
    ctx.add_tag(sid, "kinetics")
    assert "kinetics" in ctx.repo.tags_for_source(sid)


def test_notes_autosave(window, qtbot):
    ctx = window.ctx
    sid = ctx.add_to_library(paper(1), quiet=True)
    window.sidebar.select("collection", "all")
    window.library_page.list.select_source_id(sid)
    notes = window.library_page.detail.notes
    notes.new_note()
    notes.editor.setPlainText("# Finding\nRate doubles at 37C")
    qtbot.waitUntil(lambda: "Rate doubles" in (ctx.repo.list_notes(source_id=sid)[0].body), timeout=3000)
    assert [s.id for s in ctx.repo.list_sources(query="doubles")] == [sid]


def test_palette_and_theme_toggle(window):
    window.ctx.add_to_library(paper(3), quiet=True)
    titles = [c.title for c in window._commands()]
    assert "Paper number 3 about enzymes" in titles
    window.palette_overlay.open()
    window.palette_overlay.input.setText("enzymes")
    assert window.palette_overlay.list.count() >= 1
    window.palette_overlay.close_palette()
    before = theme.palette.name
    window.toggle_theme()
    assert theme.palette.name != before
    window.toggle_theme()


def test_browser_is_created_on_first_use(window):
    assert window._browser is None
    window.sidebar.select("browser")
    assert window._browser is not None
    assert window.pages.currentWidget() is window.browser_page
    window.sidebar.select("search")
    assert window.pages.currentIndex() == PAGE_SEARCH
