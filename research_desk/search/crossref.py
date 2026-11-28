"""Crossref: DOI registration metadata for journals, books and conference papers."""

from __future__ import annotations

from ..db.models import Source
from .base import Provider, clean_text

TYPE_MAP = {
    "journal-article": "article", "posted-content": "preprint", "book": "book",
    "book-chapter": "chapter", "dataset": "dataset", "dissertation": "thesis",
    "proceedings-article": "article", "monograph": "book", "edited-book": "book",
}


def parse_item(it: dict) -> Source:
    authors = []
    for a in it.get("author", []):
        name = " ".join(p for p in (a.get("given"), a.get("family")) if p) or a.get("name", "")
        if name:
            authors.append(name)
    year = None
    for key in ("published", "issued", "published-print", "published-online", "created"):
        parts = (it.get(key) or {}).get("date-parts") or [[None]]
        if parts and parts[0] and parts[0][0]:
            year = int(parts[0][0])
            break
    pdf = next((ln["URL"] for ln in it.get("link", []) if ln.get("content-type") == "application/pdf"), "")
    title = (it.get("title") or ["Untitled"])[0]
    subtitle = (it.get("subtitle") or [""])[0]
    if subtitle:
        title = f"{title}: {subtitle}"
    return Source(
        title=clean_text(title),
        authors=authors,
        year=year,
        venue=clean_text((it.get("container-title") or [""])[0]),
        abstract=clean_text(it.get("abstract")),
        doi=it.get("DOI", ""),
        url=it.get("URL", ""),
        pdf_url=pdf,
        source_type=TYPE_MAP.get(it.get("type", ""), "other"),
        provider="crossref",
        citation_count=it.get("is-referenced-by-count"),
    )


class CrossrefProvider(Provider):
    key = "crossref"
    label = "Crossref"
    description = "Publisher metadata for any DOI"
    min_interval = 0.1

    def search(self, query: str, limit: int = 20) -> list[Source]:
        data = self.get(
            "https://api.crossref.org/works",
            params={"query": query, "rows": limit,
                    "select": "DOI,title,subtitle,author,issued,published,container-title,abstract,URL,link,type,is-referenced-by-count"},
        ).json()
        return [parse_item(it) for it in data.get("message", {}).get("items", [])]

    def by_doi(self, doi: str) -> Source | None:
        resp = self.get(f"https://api.crossref.org/works/{doi}")
        msg = resp.json().get("message")
        return parse_item(msg) if msg else None
