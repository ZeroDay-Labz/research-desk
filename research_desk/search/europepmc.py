"""Europe PMC: life-science literature with rich open-access full text links."""

from __future__ import annotations

from ..db.models import Source
from .base import Provider, clean_text, to_int


def parse_result(r: dict) -> Source:
    ids = {}
    if r.get("pmid"):
        ids["pmid"] = r["pmid"]
    if r.get("pmcid"):
        ids["pmcid"] = r["pmcid"]
    pdf = ""
    url = ""
    for ft in (r.get("fullTextUrlList") or {}).get("fullTextUrl", []):
        free = ft.get("availabilityCode") in {"OA", "F"}
        if ft.get("documentStyle") == "pdf" and free and not pdf:
            pdf = ft.get("url", "")
        if ft.get("documentStyle") in {"html", "doi"} and not url:
            url = ft.get("url", "")
    if r.get("pmcid") and not pdf and r.get("isOpenAccess") == "Y":
        pdf = f"https://europepmc.org/articles/{r['pmcid']}?pdf=render"
    if not url:
        if r.get("pmid"):
            url = f"https://europepmc.org/article/MED/{r['pmid']}"
        elif r.get("id"):
            url = f"https://europepmc.org/article/{r.get('source', 'MED')}/{r['id']}"
    authors = []
    for a in (r.get("authorList") or {}).get("author", []):
        name = a.get("fullName") or " ".join(p for p in (a.get("firstName"), a.get("lastName")) if p)
        if a.get("firstName") and a.get("lastName"):
            name = f"{a['firstName']} {a['lastName']}"
        if name:
            authors.append(name)
    if not authors and r.get("authorString"):
        authors = [a.strip().rstrip(".") for a in r["authorString"].split(",") if a.strip()]
    pub_types = set((r.get("pubTypeList") or {}).get("pubType", []))
    source_type = "preprint" if r.get("source") == "PPR" else (
        "review" if pub_types & {"review", "Review", "systematic-review"} else "article")
    return Source(
        title=clean_text(r.get("title") or "Untitled").rstrip("."),
        authors=authors,
        year=to_int(r.get("pubYear")),
        venue=((r.get("journalInfo") or {}).get("journal") or {}).get("title", "")
        or r.get("bookOrReportDetails", {}).get("publisher", ""),
        abstract=clean_text(r.get("abstractText")),
        doi=r.get("doi") or "",
        url=url,
        pdf_url=pdf,
        source_type=source_type,
        provider="europepmc",
        external_ids=ids,
        citation_count=r.get("citedByCount"),
        is_open_access=r.get("isOpenAccess") == "Y",
    )


class EuropePMCProvider(Provider):
    key = "europepmc"
    label = "Europe PMC"
    description = "Life sciences with open full text"
    min_interval = 0.1

    def search(self, query: str, limit: int = 20) -> list[Source]:
        data = self.get(
            "https://www.ebi.ac.uk/europepmc/webservices/rest/search",
            params={"query": query, "format": "json", "resultType": "core", "pageSize": limit},
        ).json()
        return [parse_result(r) for r in (data.get("resultList") or {}).get("result", [])]
