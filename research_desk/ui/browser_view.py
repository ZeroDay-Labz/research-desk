"""Built-in web browser: read pages, clip them, and capture PDF downloads into the library."""

from __future__ import annotations

import tempfile
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtWebEngineCore import (
    QWebEngineDownloadRequest,
    QWebEnginePage,
    QWebEngineProfile,
    QWebEngineSettings,
)
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QMenu,
    QProgressBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..config import data_dir
from .context import AppContext
from .icons import icon
from .theme import theme
from .widgets.common import amp, push_button, refresh_icons, tool_button

QUICK_LINKS = [
    ("Google Scholar", "https://scholar.google.com", "Cross-disciplinary scholarly search"),
    ("PubMed", "https://pubmed.ncbi.nlm.nih.gov", "Biomedical literature"),
    ("arXiv", "https://arxiv.org", "Physics, maths, CS preprints"),
    ("bioRxiv", "https://www.biorxiv.org", "Biology preprints"),
    ("medRxiv", "https://www.medrxiv.org", "Health sciences preprints"),
    ("Semantic Scholar", "https://www.semanticscholar.org", "AI-powered paper discovery"),
    ("Europe PMC", "https://europepmc.org", "Life sciences, open full text"),
    ("Cochrane Library", "https://www.cochranelibrary.com", "Systematic reviews"),
    ("ClinicalTrials.gov", "https://clinicaltrials.gov", "Registered clinical studies"),
]


def start_page_html() -> str:
    p = theme.palette
    cards = "".join(
        f"<a class='card' href='{url}'><div class='t'>{name}</div><div class='d'>{desc}</div></a>"
        for name, url, desc in QUICK_LINKS
    )
    return f"""<!doctype html><html><head><meta charset='utf-8'><style>
    body {{ background:{p.bg}; color:{p.text}; font-family:'{theme.font_family}',sans-serif; margin:0; }}
    .wrap {{ max-width:860px; margin:72px auto; padding:0 32px; }}
    h1 {{ font-size:28px; margin:0 0 8px; font-weight:750; }}
    p {{ color:{p.text2}; margin:0 0 28px; line-height:1.5; }}
    .grid {{ display:grid; grid-template-columns:repeat(3,1fr); gap:12px; }}
    .card {{ display:block; text-decoration:none; background:{p.surface}; border:1px solid {p.border};
             border-radius:12px; padding:16px 18px; color:{p.text}; transition:all .15s; }}
    .card:hover {{ border-color:{p.accent}; transform:translateY(-1px); }}
    .t {{ font-weight:650; margin-bottom:4px; }} .d {{ color:{p.muted}; font-size:13px; }}
    .tip {{ margin-top:28px; color:{p.muted}; font-size:13px; }}
    kbd {{ background:{p.surface2}; border:1px solid {p.border_strong}; border-radius:4px; padding:1px 5px; }}
    </style></head><body><div class='wrap'>
    <h1>Research browser</h1>
    <p>Browse journals and databases, then press <b>Clip page</b> to save the page into your library
    with its full text, authors and DOI. PDFs you download here are imported automatically.</p>
    <div class='grid'>{cards}</div>
    <div class='tip'>Tip: sign in to your institution's library proxy here; the session is remembered.</div>
    </div></body></html>"""


class BrowserPage(QWidget):
    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self.profile = QWebEngineProfile("ResearchDesk", self)
        storage = data_dir() / "browser"
        self.profile.setPersistentStoragePath(str(storage))
        self.profile.setCachePath(str(storage / "cache"))
        self.profile.downloadRequested.connect(self._on_download)
        self.page = QWebEnginePage(self.profile, self)
        self.page.settings().setAttribute(QWebEngineSettings.WebAttribute.PdfViewerEnabled, True)
        self.page.settings().setAttribute(QWebEngineSettings.WebAttribute.PluginsEnabled, True)
        self._downloads: list[QWebEngineDownloadRequest] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        bar = QFrame()
        bar.setObjectName("Toolbar")
        b = QHBoxLayout(bar)
        b.setContentsMargins(14, 10, 14, 10)
        b.setSpacing(6)
        self.back_btn = tool_button("arrow-left", "Back (Alt+Left)")
        self.fwd_btn = tool_button("arrow-right", "Forward (Alt+Right)")
        self.reload_btn = tool_button("refresh", "Reload (F5)")
        self.home_btn = tool_button("sparkles", "Start page")
        self.url = QLineEdit()
        self.url.setObjectName("UrlBar")
        self.url.setPlaceholderText("Enter a web address or search the web")
        self.url.returnPressed.connect(self._go)
        self.ext_btn = tool_button("external", "Open in your web browser")
        self.clip_btn = push_button("Clip page", "scissors", kind="Primary",
                                    tip="Save this page to your library with full text (Ctrl+Shift+C)")
        self.clip_btn.clicked.connect(lambda: self.clip())
        self.clip_more = tool_button("chevron-down", "Clip into a project")
        self.clip_menu = QMenu(self)
        self.clip_menu.aboutToShow.connect(self._fill_clip_menu)
        self.clip_more.setMenu(self.clip_menu)
        self.clip_more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        for w in (self.back_btn, self.fwd_btn, self.reload_btn, self.home_btn):
            b.addWidget(w)
        b.addWidget(self.url, 1)
        b.addWidget(self.ext_btn)
        b.addWidget(self.clip_btn)
        b.addWidget(self.clip_more)
        root.addWidget(bar)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setRange(0, 100)
        self.progress.setVisible(False)
        root.addWidget(self.progress)

        self.view = QWebEngineView()
        self.view.setPage(self.page)
        root.addWidget(self.view, 1)

        self.back_btn.clicked.connect(self.view.back)
        self.fwd_btn.clicked.connect(self.view.forward)
        self.reload_btn.clicked.connect(self.view.reload)
        self.home_btn.clicked.connect(self.home)
        self.ext_btn.clicked.connect(lambda: self.ctx.open_external(self.current_url()))
        self.view.urlChanged.connect(self._url_changed)
        self.view.loadStarted.connect(lambda: self.progress.setVisible(True))
        self.view.loadProgress.connect(self.progress.setValue)
        self.view.loadFinished.connect(lambda _ok: (self.progress.setVisible(False), self._update_buttons()))
        self._on_start = True
        self.home()
        theme.changed.connect(self._restyle)

    def shutdown(self) -> None:
        """Pages must be destroyed before their profile, or QtWebEngine complains."""
        import shiboken6

        self.view.setPage(None)
        if shiboken6.isValid(self.page):
            shiboken6.delete(self.page)

    def _restyle(self, *_a) -> None:
        refresh_icons(self)
        if self._on_start:
            self.home()

    # ------------------------------------------------------------------ nav
    def home(self) -> None:
        self._on_start = True
        self.view.setHtml(start_page_html(), QUrl("about:blank"))
        self.url.clear()
        self._update_buttons()

    def open_url(self, url: str) -> None:
        if not url:
            return
        self._on_start = False
        self.view.setUrl(QUrl.fromUserInput(url))

    def current_url(self) -> str:
        u = self.view.url().toString()
        return "" if u in ("about:blank", "") else u

    def _go(self) -> None:
        text = self.url.text().strip()
        if not text:
            return
        if " " in text or "." not in text:
            url = QUrl("https://duckduckgo.com/")
            url.setQuery(f"q={QUrl.toPercentEncoding(text).data().decode()}")
            self.open_url(url.toString())
        else:
            self.open_url(text)

    def _url_changed(self, url: QUrl) -> None:
        s = url.toString()
        if s and s != "about:blank":
            self._on_start = False
            self.url.setText(s)
            self.url.setCursorPosition(0)
        self._update_buttons()

    def _update_buttons(self) -> None:
        h = self.view.history()
        self.back_btn.setEnabled(h.canGoBack())
        self.fwd_btn.setEnabled(h.canGoForward())
        has = bool(self.current_url())
        self.clip_btn.setEnabled(has)
        self.clip_more.setEnabled(has)
        self.ext_btn.setEnabled(has)

    # ------------------------------------------------------------------ clipping
    def clip(self, project_id: int | None = None) -> None:
        url = self.current_url()
        if not url:
            return
        if url.lower().split("?")[0].endswith(".pdf"):
            self.view.page().download(QUrl(url))
            return
        self.page.toHtml(lambda html: self.ctx.clip_html(html, url, project_id))

    def _fill_clip_menu(self) -> None:
        self.clip_menu.clear()
        p = theme.palette
        for proj in self.ctx.repo.list_projects():
            self.clip_menu.addAction(icon("dot", proj.color, 14), f"Clip into {amp(proj.name)}",
                                     lambda pid=proj.id: self.clip(pid))
        if not self.clip_menu.actions():
            a = self.clip_menu.addAction(icon("folder", p.muted, 14), "No projects yet")
            a.setEnabled(False)

    def _on_download(self, req: QWebEngineDownloadRequest) -> None:
        name = req.downloadFileName() or "download.pdf"
        is_pdf = name.lower().endswith(".pdf") or "pdf" in (req.mimeType() or "")
        if not is_pdf:
            self.ctx.toast("Only PDF downloads are captured. Opening in your web browser instead.", "info")
            self.ctx.open_external(req.url().toString())
            req.cancel()
            return
        tmp = Path(tempfile.mkdtemp(prefix="rd-dl-"))
        req.setDownloadDirectory(str(tmp))
        req.setDownloadFileName(name if name.lower().endswith(".pdf") else name + ".pdf")
        self._downloads.append(req)

        def finished() -> None:
            if req.state() == QWebEngineDownloadRequest.DownloadState.DownloadCompleted:
                self.ctx.import_pdf_files([str(Path(req.downloadDirectory()) / req.downloadFileName())])
            elif req.state() == QWebEngineDownloadRequest.DownloadState.DownloadInterrupted:
                self.ctx.toast(f"Download failed: {req.interruptReasonString()}", "error")
            if req in self._downloads:
                self._downloads.remove(req)

        req.isFinishedChanged.connect(finished)
        req.accept()
        self.ctx.toast(f"Downloading {name}…")
