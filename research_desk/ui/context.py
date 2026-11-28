"""Shared application state and actions used by every view."""

from __future__ import annotations

import re
import webbrowser
from pathlib import Path

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QGuiApplication

from ..clip import pdf as pdftools
from ..clip.extractor import clip_url, extract_from_html
from ..config import Settings, files_dir
from ..db.models import Source
from ..db.repository import Repository
from ..export.citations import FORMATS
from ..search.aggregator import SearchAggregator
from ..search.arxiv import ArxivProvider
from ..search.crossref import CrossrefProvider
from ..workers import run_async

DOI_RE = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)?(10\.\d{4,9}/\S+)$", re.I)
ARXIV_RE = re.compile(r"^(?:arxiv:\s*|https?://arxiv\.org/(?:abs|pdf)/)?(\d{4}\.\d{4,5}(?:v\d+)?)(?:\.pdf)?$", re.I)


class AppContext(QObject):
    library_changed = Signal()            # sources added / removed / counts changed
    source_changed = Signal(int)          # one source's fields changed
    projects_changed = Signal()
    tags_changed = Signal()
    notes_changed = Signal(object)        # source_id or None
    open_pdf_requested = Signal(object)   # Source
    open_url_requested = Signal(str)
    select_source_requested = Signal(int)
    busy_changed = Signal(bool, str)

    def __init__(self, repo: Repository, settings: Settings) -> None:
        super().__init__()
        self.repo = repo
        self.settings = settings
        self.search = SearchAggregator(settings, repo)
        self.toasts = None  # set by MainWindow: ToastHost
        self._busy = 0
        self._pdf_jobs: set[int] = set()

    # ---------------------------------------------------------------- feedback
    def toast(self, text: str, kind: str = "info", **kw) -> None:
        if self.toasts is not None:
            self.toasts.show(text, kind, **kw)

    def _begin(self, message: str) -> None:
        self._busy += 1
        self.busy_changed.emit(True, message)

    def _end(self) -> None:
        self._busy = max(0, self._busy - 1)
        self.busy_changed.emit(self._busy > 0, "")

    # ---------------------------------------------------------------- library
    def add_to_library(self, src: Source, project_id: int | None = None, quiet: bool = False) -> int:
        existed = self.repo.find_existing(src) is not None
        sid = self.repo.add_source(src, project_id=project_id)
        src.id = sid
        self.library_changed.emit()
        if project_id is not None:
            self.projects_changed.emit()
        if not quiet:
            where = ""
            if project_id is not None:
                proj = self.repo.get_project(project_id)
                where = f" to {proj.name}" if proj else ""
            self.toast(("Already in your library — updated" if existed else "Added to library") + where,
                       "success", action="View", on_action=lambda: self.select_source_requested.emit(sid))
        return sid

    def add_many(self, sources: list[Source], project_id: int | None = None) -> None:
        for s in sources:
            s.id = self.repo.add_source(s, project_id=project_id)
        self.library_changed.emit()
        self.projects_changed.emit()
        self.toast(f"Added {len(sources)} source{'s' if len(sources) != 1 else ''} to library", "success")

    def delete_sources(self, ids: list[int]) -> None:
        for sid in ids:
            src = self.repo.get_source(sid)
            if src and src.pdf_path and Path(src.pdf_path).is_relative_to(files_dir()):
                Path(src.pdf_path).unlink(missing_ok=True)
        self.repo.delete_sources(ids)
        self.library_changed.emit()
        self.projects_changed.emit()
        self.tags_changed.emit()
        self.toast(f"Deleted {len(ids)} source{'s' if len(ids) != 1 else ''}")

    def set_starred(self, sid: int, value: bool) -> None:
        self.repo.set_starred(sid, value)
        self.source_changed.emit(sid)
        self.library_changed.emit()

    def set_read_status(self, sid: int, status: str) -> None:
        self.repo.set_read_status(sid, status)
        self.source_changed.emit(sid)
        self.library_changed.emit()

    def add_tag(self, sid: int, name: str) -> None:
        self.repo.add_tag(sid, name)
        self.source_changed.emit(sid)
        self.tags_changed.emit()

    def remove_tag(self, sid: int, name: str) -> None:
        self.repo.remove_tag(sid, name)
        self.source_changed.emit(sid)
        self.tags_changed.emit()

    def add_to_project(self, project_id: int, ids: list[int]) -> None:
        n = self.repo.add_to_project(project_id, ids)
        proj = self.repo.get_project(project_id)
        self.projects_changed.emit()
        for sid in ids:
            self.source_changed.emit(sid)
        if proj:
            self.toast(f"Added {n} to {proj.name}" if n else f"Already in {proj.name}", "success" if n else "info")

    def remove_from_project(self, project_id: int, ids: list[int]) -> None:
        self.repo.remove_from_project(project_id, ids)
        self.projects_changed.emit()
        self.library_changed.emit()
        for sid in ids:
            self.source_changed.emit(sid)

    # ---------------------------------------------------------------- citations
    def copy_citation(self, sources: list[Source], fmt: str) -> None:
        text = "\n\n".join(FORMATS[fmt](s) for s in sources)
        QGuiApplication.clipboard().setText(text)
        label = {"bibtex": "BibTeX", "ris": "RIS", "apa": "APA", "mla": "MLA"}[fmt]
        self.toast(f"{label} citation copied to clipboard", "success")

    # ---------------------------------------------------------------- links
    def open_external(self, url: str) -> None:
        if url:
            webbrowser.open(url)

    def copy_text(self, text: str, what: str = "Copied") -> None:
        QGuiApplication.clipboard().setText(text)
        self.toast(what, "success")

    # ---------------------------------------------------------------- PDFs
    def fetch_pdf(self, src: Source, open_after: bool = True) -> None:
        if src.id is None:
            src.id = self.add_to_library(src, quiet=True)
        sid = src.id
        if sid in self._pdf_jobs:
            return
        self._pdf_jobs.add(sid)
        self._begin("Looking for an open-access PDF…")

        def work() -> tuple[str, str]:
            path = pdftools.fetch_pdf(src, self.settings, files_dir(), self.search.client)
            text = ""
            try:
                text = pdftools.extract_text(path)
            except Exception:  # noqa: BLE001 - text extraction is a bonus
                pass
            self.repo.set_pdf(sid, str(path), text)
            return str(path), text

        def done(result) -> None:
            self._pdf_jobs.discard(sid)
            self._end()
            self.source_changed.emit(sid)
            self.library_changed.emit()
            self.toast("PDF saved and indexed for search", "success")
            if open_after:
                fresh = self.repo.get_source(sid)
                if fresh:
                    self.open_pdf_requested.emit(fresh)

        def failed(msg: str) -> None:
            self._pdf_jobs.discard(sid)
            self._end()
            self.toast(msg, "warning", timeout=6500,
                       action="Open page" if src.link else "", on_action=lambda: self.open_url_requested.emit(src.link))

        run_async(work, on_done=done, on_error=failed)

    def import_pdf_files(self, paths: list[str], project_id: int | None = None) -> None:
        if not paths:
            return
        self._begin(f"Importing {len(paths)} PDF{'s' if len(paths) > 1 else ''}…")

        def work() -> list[int]:
            ids = []
            for p in paths:
                stored = pdftools.import_pdf(Path(p), files_dir())
                meta = pdftools.metadata_from_pdf(stored)
                if meta.doi:
                    try:  # enrich with Crossref metadata when a DOI is printed in the PDF
                        found = CrossrefProvider(self.search.client, self.settings).by_doi(meta.doi)
                        if found:
                            found.source_type = found.source_type if found.source_type != "other" else "pdf"
                            meta = found
                    except Exception:  # noqa: BLE001
                        pass
                meta.pdf_path = str(stored)
                meta.full_text = pdftools.extract_text(stored)
                sid = self.repo.add_source(meta, project_id=project_id)
                self.repo.set_pdf(sid, str(stored), meta.full_text)
                ids.append(sid)
            return ids

        def done(ids: list[int]) -> None:
            self._end()
            self.library_changed.emit()
            self.projects_changed.emit()
            self.toast(f"Imported {len(ids)} PDF{'s' if len(ids) != 1 else ''}", "success",
                       action="View", on_action=lambda: self.select_source_requested.emit(ids[0]))

        def failed(msg: str) -> None:
            self._end()
            self.toast(f"Import failed: {msg}", "error")

        run_async(work, on_done=done, on_error=failed)

    # ---------------------------------------------------------------- quick add
    def quick_add(self, text: str, project_id: int | None = None) -> None:
        """Add a DOI, arXiv id, or URL to the library."""
        text = text.strip()
        if not text:
            return
        self._begin("Looking up…")

        def work() -> Source:
            if m := DOI_RE.match(text):
                src = CrossrefProvider(self.search.client, self.settings).by_doi(m.group(1))
                if src is None:
                    raise ValueError("DOI not found on Crossref")
                return src
            if m := ARXIV_RE.match(text):
                found = ArxivProvider(self.search.client, self.settings).by_id(m.group(1))
                if not found:
                    raise ValueError("arXiv id not found")
                return found[0]
            if text.startswith(("http://", "https://")):
                return clip_url(text, self.search.client)
            raise ValueError("Enter a DOI (10.xxxx/…), an arXiv id, or a web address")

        def done(src: Source) -> None:
            self._end()
            sid = self.add_to_library(src, project_id=project_id)
            self.select_source_requested.emit(sid)

        def failed(msg: str) -> None:
            self._end()
            self.toast(msg, "error", timeout=6000)

        run_async(work, on_done=done, on_error=failed)

    def clip_html(self, html: str, url: str, project_id: int | None = None) -> None:
        self._begin("Clipping page…")

        def done(src: Source) -> None:
            self._end()
            sid = self.add_to_library(src, project_id=project_id)
            self.select_source_requested.emit(sid)

        def failed(msg: str) -> None:
            self._end()
            self.toast(f"Could not clip this page: {msg}", "error")

        run_async(extract_from_html, html, url, on_done=done, on_error=failed)

    def shutdown(self) -> None:
        self.search.close()
        self.repo.close()
