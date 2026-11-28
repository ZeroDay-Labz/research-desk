"""Turn a web page into a clean library source using trafilatura."""

from __future__ import annotations

import re
import warnings
from urllib.parse import urlparse

import httpx

from .. import USER_AGENT
from ..db.models import Source

with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    import trafilatura

DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s\"'<>]+)", re.I)


def _meta(page: str, name: str) -> list[str]:
    pattern = rf'<meta[^>]+(?:name|property)=["\']{re.escape(name)}["\'][^>]*content=["\']([^"\']*)["\']'
    alt = rf'<meta[^>]+content=["\']([^"\']*)["\'][^>]*(?:name|property)=["\']{re.escape(name)}["\']'
    return re.findall(pattern, page, flags=re.I) + re.findall(alt, page, flags=re.I)


def extract_from_html(page: str, url: str) -> Source:
    doc = trafilatura.bare_extraction(page, url=url, with_metadata=True, include_comments=False,
                                      favor_precision=True)
    data = doc.as_dict() if hasattr(doc, "as_dict") else (doc or {})
    text = trafilatura.extract(page, url=url, output_format="markdown", include_comments=False,
                               include_links=False, favor_precision=True) or data.get("text") or ""

    # Scholarly pages expose Highwire/Dublin Core tags; prefer them when present
    title = (_meta(page, "citation_title") or [data.get("title") or ""])[0]
    authors = _meta(page, "citation_author")
    if not authors and data.get("author"):
        authors = [a.strip() for a in re.split(r";|\band\b", data["author"]) if a.strip()]
    doi = (_meta(page, "citation_doi") or _meta(page, "dc.identifier") or [""])[0]
    if not doi.startswith("10.") and "doi.org/10." not in doi:
        m = DOI_RE.search(url)
        doi = m.group(1) if m else ""
    year = None
    date = (_meta(page, "citation_publication_date") or _meta(page, "citation_date")
            or [data.get("date") or ""])[0]
    m = re.search(r"(19|20)\d{2}", date or "")
    if m:
        year = int(m.group(0))
    venue = (_meta(page, "citation_journal_title") or [data.get("sitename") or urlparse(url).netloc])[0]
    pdf = (_meta(page, "citation_pdf_url") or [""])[0]
    abstract = (_meta(page, "citation_abstract") or _meta(page, "description")
                or [data.get("description") or ""])[0]
    is_paper = bool(_meta(page, "citation_title"))
    return Source(
        title=title.strip() or urlparse(url).netloc,
        authors=authors,
        year=year,
        venue=venue.removeprefix("www."),
        abstract=abstract.strip(),
        doi=doi,
        url=url,
        pdf_url=pdf,
        source_type="article" if is_paper else "web",
        provider="clip",
        full_text=text.strip(),
    )


def clip_url(url: str, client: httpx.Client | None = None) -> Source:
    own = client is None
    client = client or httpx.Client(follow_redirects=True, timeout=25)
    try:
        resp = client.get(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,*/*"})
        if resp.status_code in (401, 403, 429):
            raise ValueError(
                f"{urlparse(url).netloc} refused automated access (HTTP {resp.status_code}). "
                "Open the page in the Browser tab and use “Clip page” instead."
            )
        resp.raise_for_status()
        if "pdf" in resp.headers.get("content-type", ""):
            raise ValueError("That link is a PDF; use “Import PDF from URL” instead.")
        return extract_from_html(resp.text, str(resp.url))
    finally:
        if own:
            client.close()
