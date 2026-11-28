"""OpenAlex: a free, open index of ~250M scholarly works."""

from __future__ import annotations

from ..db.models import Source
from .base import Provider, clean_text

TYPE_MAP = {
    "article": "article", "preprint": "preprint", "review": "review", "book": "book",
    "book-chapter": "chapter", "dataset": "dataset", "dissertation": "thesis",
}


def rebuild_abstract(inverted: dict[str, list[int]] | None) -> str:
    if not inverted:
        return ""
    positions: dict[int, str] = {}
    for word, idxs in inverted.items():
        for i in idxs:
            positions[i] = word
    return " ".join(positions[i] for i in sorted(positions))


def parse_work(w: dict) -> Source:
    primary = w.get("primary_location") or {}
    best = w.get("best_oa_location") or {}
    venue = ((primary.get("source") or {}).get("display_name")) or ""
    ids = {k: str(v).rsplit("/", 1)[-1] for k, v in (w.get("ids") or {}).items()
           if k in {"openalex", "pmid", "pmcid", "mag"} and v}
    if ids.get("pmcid") and not ids["pmcid"].upper().startswith("PMC"):
        ids["pmcid"] = "PMC" + ids["pmcid"]
    pdf = best.get("pdf_url") or primary.get("pdf_url") or ""
    landing = primary.get("landing_page_url") or best.get("landing_page_url") or ""
    oa = w.get("open_access") or {}
    return Source(
        title=clean_text(w.get("display_name") or w.get("title") or "Untitled"),
        authors=[a["author"]["display_name"] for a in w.get("authorships", [])
                 if a.get("author", {}).get("display_name")],
        year=w.get("publication_year"),
        venue=venue,
        abstract=clean_text(rebuild_abstract(w.get("abstract_inverted_index"))),
        doi=w.get("doi") or "",
        url=landing,
        pdf_url=pdf,
        source_type=TYPE_MAP.get(w.get("type") or "", "article"),
        provider="openalex",
        external_ids=ids,
        citation_count=w.get("cited_by_count"),
        is_open_access=bool(oa.get("is_oa")),
    )


class OpenAlexProvider(Provider):
    key = "openalex"
    label = "OpenAlex"
    description = "Broad coverage across every discipline"
    min_interval = 0.12

    def search(self, query: str, limit: int = 20) -> list[Source]:
        params = {"search": query, "per-page": min(limit, 50)}
        if self.settings.openalex_api_key:
            params["api_key"] = self.settings.openalex_api_key
        data = self.get("https://api.openalex.org/works", params=params).json()
        return [parse_work(w) for w in data.get("results", [])]

    @staticmethod
    def parse(payload: dict) -> list[Source]:
        return [parse_work(w) for w in payload.get("results", [])]
