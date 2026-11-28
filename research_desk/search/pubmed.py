"""PubMed via NCBI E-utilities: biomedical and life-science literature."""

from __future__ import annotations

import xml.etree.ElementTree as ET

from ..db.models import Source
from .base import Provider, clean_text, to_int

EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"


def _text(el: ET.Element | None) -> str:
    return clean_text("".join(el.itertext())) if el is not None else ""


def parse_articles(xml_text: str) -> list[Source]:
    root = ET.fromstring(xml_text)
    results = []
    for art in root.iter("PubmedArticle"):
        citation = art.find("MedlineCitation")
        article = citation.find("Article") if citation is not None else None
        if article is None:
            continue
        pmid = citation.findtext("PMID", "")
        parts = []
        for ab in article.findall("Abstract/AbstractText"):
            label = ab.get("Label")
            txt = _text(ab)
            parts.append(f"{label.title()}: {txt}" if label else txt)
        authors = []
        for a in article.findall("AuthorList/Author"):
            if a.findtext("CollectiveName"):
                authors.append(a.findtext("CollectiveName"))
            else:
                name = " ".join(p for p in (a.findtext("ForeName"), a.findtext("LastName")) if p)
                if name:
                    authors.append(name)
        pubdate = article.find("Journal/JournalIssue/PubDate")
        year = None
        if pubdate is not None:
            year = to_int(pubdate.findtext("Year")) or to_int((pubdate.findtext("MedlineDate") or "")[:4])
        ids = {"pmid": pmid}
        doi = ""
        for aid in art.findall("PubmedData/ArticleIdList/ArticleId"):
            kind = aid.get("IdType")
            if kind == "doi":
                doi = aid.text or ""
            elif kind == "pmc" and aid.text:
                ids["pmcid"] = aid.text
        pub_types = {pt.text for pt in article.findall("PublicationTypeList/PublicationType")}
        stype = "review" if pub_types & {"Review", "Systematic Review", "Meta-Analysis"} else "article"
        results.append(
            Source(
                title=_text(article.find("ArticleTitle")) or "Untitled",
                authors=authors,
                year=year,
                venue=article.findtext("Journal/Title", "") or "",
                abstract=" ".join(parts),
                doi=doi,
                url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                source_type=stype,
                provider="pubmed",
                external_ids=ids,
                is_open_access="pmcid" in ids,
            )
        )
    return results


class PubMedProvider(Provider):
    key = "pubmed"
    label = "PubMed"
    description = "Biomedical & life-science studies"
    min_interval = 0.35  # NCBI allows 3 req/s without a key

    def _params(self, **extra) -> dict:
        params = {"tool": "ResearchDesk", **extra}
        if self.settings.ncbi_api_key:
            params["api_key"] = self.settings.ncbi_api_key
        return params

    def search(self, query: str, limit: int = 20) -> list[Source]:
        data = self.get(
            f"{EUTILS}/esearch.fcgi",
            params=self._params(db="pubmed", term=query, retmax=limit, retmode="json", sort="relevance"),
        ).json()
        ids = data.get("esearchresult", {}).get("idlist", [])
        if not ids:
            return []
        resp = self.get(
            f"{EUTILS}/efetch.fcgi", params=self._params(db="pubmed", id=",".join(ids), retmode="xml")
        )
        by_pmid = {s.external_ids.get("pmid"): s for s in parse_articles(resp.text)}
        return [by_pmid[i] for i in ids if i in by_pmid]  # keep relevance order
