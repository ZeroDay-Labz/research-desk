"""Semantic Scholar: AI-curated paper graph with one-sentence TLDRs."""

from __future__ import annotations

from ..db.models import Source
from .base import Provider, clean_text

FIELDS = "title,authors,year,venue,abstract,externalIds,url,openAccessPdf,citationCount,isOpenAccess,tldr,publicationTypes"


def parse_paper(p: dict) -> Source:
    ext = p.get("externalIds") or {}
    ids = {"s2": p.get("paperId", "")}
    if ext.get("PubMed"):
        ids["pmid"] = str(ext["PubMed"])
    if ext.get("ArXiv"):
        ids["arxiv"] = ext["ArXiv"]
    if ext.get("PubMedCentral"):
        ids["pmcid"] = "PMC" + str(ext["PubMedCentral"]).removeprefix("PMC")
    types = p.get("publicationTypes") or []
    stype = "review" if "Review" in types else ("preprint" if ext.get("ArXiv") and not ext.get("DOI") else "article")
    return Source(
        title=clean_text(p.get("title") or "Untitled"),
        authors=[a.get("name", "") for a in p.get("authors") or [] if a.get("name")],
        year=p.get("year"),
        venue=p.get("venue") or "",
        abstract=clean_text(p.get("abstract")),
        doi=ext.get("DOI", ""),
        url=p.get("url") or "",
        pdf_url=(p.get("openAccessPdf") or {}).get("url") or "",
        source_type=stype,
        provider="semantic_scholar",
        external_ids={k: v for k, v in ids.items() if v},
        citation_count=p.get("citationCount"),
        is_open_access=bool(p.get("isOpenAccess")),
        tldr=clean_text((p.get("tldr") or {}).get("text")),
    )


class SemanticScholarProvider(Provider):
    key = "semantic_scholar"
    label = "Semantic Scholar"
    description = "AI paper graph with TLDR summaries"
    min_interval = 1.1

    def _headers(self) -> dict:
        key = self.settings.semantic_scholar_api_key
        return {"x-api-key": key} if key else {}

    def search(self, query: str, limit: int = 20) -> list[Source]:
        data = self.get(
            "https://api.semanticscholar.org/graph/v1/paper/search",
            params={"query": query, "limit": limit, "fields": FIELDS},
            headers=self._headers(),
        ).json()
        return [parse_paper(p) for p in data.get("data") or []]

    def related(self, paper_ref: str, kind: str = "references", limit: int = 30) -> list[Source]:
        """kind: 'references' or 'citations'. paper_ref like 'DOI:10.x/y' or an S2 id."""
        data = self.get(
            f"https://api.semanticscholar.org/graph/v1/paper/{paper_ref}/{kind}",
            params={"limit": limit, "fields": FIELDS},
            headers=self._headers(),
        ).json()
        key = "citedPaper" if kind == "references" else "citingPaper"
        return [parse_paper(item[key]) for item in data.get("data") or [] if item.get(key, {}).get("title")]
