"""Download PDFs, find open-access copies, and extract text for full-text search."""

from __future__ import annotations

import hashlib
import re
import shutil
from pathlib import Path
from urllib.parse import urljoin

import httpx
from pypdf import PdfReader

from .. import USER_AGENT
from ..config import Settings
from ..db.models import Source, normalize_title
from ..search.unpaywall import UnpaywallProvider

MAX_PAGES = 300
MAX_CHARS = 2_000_000


class PdfNotFound(Exception):
    pass


def candidate_urls(src: Source, settings: Settings, client: httpx.Client) -> list[str]:
    urls: list[str] = []
    if src.pdf_url:
        urls.append(src.pdf_url)
    arxiv = src.external_ids.get("arxiv")
    if arxiv:
        urls.append(f"https://arxiv.org/pdf/{arxiv}")
    pmcid = src.external_ids.get("pmcid")
    if pmcid:
        urls.append(f"https://europepmc.org/articles/{pmcid}?pdf=render")
    if src.doi and settings.unpaywall_email:
        try:
            found = UnpaywallProvider(client, settings).pdf_for_doi(src.doi)
            if found:
                urls.append(found)
        except Exception:  # noqa: BLE001 - Unpaywall is a best-effort fallback
            pass
    seen: set[str] = set()
    return [u for u in urls if not (u in seen or seen.add(u))]


def safe_filename(src: Source) -> str:
    base = normalize_title(src.title)[:60].replace(" ", "-") or "document"
    digest = hashlib.sha1((src.doi or src.url or src.title).encode()).hexdigest()[:8]
    return f"{base}-{digest}.pdf"


def _download(url: str, dest: Path, client: httpx.Client) -> bool:
    headers = {"User-Agent": USER_AGENT, "Accept": "application/pdf,*/*;q=0.8"}
    with client.stream("GET", url, headers=headers, timeout=60) as resp:
        if resp.status_code >= 400:
            return False
        first = b""
        tmp = dest.with_suffix(".part")
        with tmp.open("wb") as fh:
            for chunk in resp.iter_bytes(65536):
                if not first:
                    first = chunk[:1024]
                    if b"%PDF" not in first:
                        # Landing page: look for a citation_pdf_url and follow it once
                        body = chunk + resp.read()
                        m = re.search(rb'citation_pdf_url["\']\s+content=["\']([^"\']+)', body)
                        tmp.unlink(missing_ok=True)
                        if m and url != (nxt := urljoin(str(resp.url), m.group(1).decode())):
                            return _download(nxt, dest, client)
                        return False
                fh.write(chunk)
        tmp.replace(dest)
        return True


def fetch_pdf(src: Source, settings: Settings, folder: Path, client: httpx.Client) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / safe_filename(src)
    errors = []
    for url in candidate_urls(src, settings, client):
        try:
            if _download(url, dest, client):
                return dest
        except httpx.HTTPError as exc:
            errors.append(f"{url}: {exc.__class__.__name__}")
    hint = "" if settings.unpaywall_email else " Add your email in Settings to enable Unpaywall lookups."
    raise PdfNotFound("No open-access PDF could be found for this source." + hint)


def import_pdf(path: Path, folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha1(path.read_bytes()).hexdigest()[:8]
    dest = folder / f"{path.stem[:60]}-{digest}.pdf"
    if not dest.exists():
        shutil.copy2(path, dest)
    return dest


def extract_text(path: Path) -> str:
    reader = PdfReader(str(path))
    parts: list[str] = []
    total = 0
    for page in reader.pages[:MAX_PAGES]:
        try:
            text = page.extract_text() or ""
        except Exception:  # noqa: BLE001 - malformed pages shouldn't stop extraction
            continue
        parts.append(text)
        total += len(text)
        if total > MAX_CHARS:
            break
    return re.sub(r"[ \t]+", " ", "\n".join(parts)).strip()


def metadata_from_pdf(path: Path) -> Source:
    reader = PdfReader(str(path))
    meta = reader.metadata or {}
    title = (meta.get("/Title") or "").strip()
    first_text = ""
    try:
        first_text = reader.pages[0].extract_text() or ""
    except Exception:  # noqa: BLE001
        pass
    if not title or title.lower().endswith((".doc", ".docx", ".pdf", ".tex")) or len(title) < 4:
        lines = [ln.strip() for ln in first_text.splitlines() if len(ln.strip()) > 12]
        title = lines[0][:200] if lines else path.stem.replace("_", " ").replace("-", " ")
    author = (meta.get("/Author") or "").strip()
    authors = [a.strip() for a in re.split(r";|,| and ", author) if a.strip()] if author else []
    doi_match = re.search(r"\b(10\.\d{4,9}/[^\s\"'<>]+)", first_text)
    year = None
    created = str(meta.get("/CreationDate") or "")
    m = re.search(r"(19|20)\d{2}", created)
    if m:
        year = int(m.group(0))
    return Source(
        title=title,
        authors=authors,
        year=year,
        doi=doi_match.group(1).rstrip(".,;") if doi_match else "",
        source_type="pdf",
        provider="import",
    )
