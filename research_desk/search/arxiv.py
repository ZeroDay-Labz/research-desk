"""arXiv: preprints in physics, maths, CS, quantitative biology and more."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from ..db.models import Source
from .base import Provider, clean_text

NS = {"a": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}


def parse_feed(xml_text: str) -> list[Source]:
    root = ET.fromstring(xml_text)
    results = []
    for e in root.findall("a:entry", NS):
        abs_url = (e.findtext("a:id", "", NS) or "").strip()
        arxiv_id = re.sub(r"^https?://arxiv\.org/abs/", "", abs_url)
        pdf = ""
        for link in e.findall("a:link", NS):
            if link.get("title") == "pdf" or link.get("type") == "application/pdf":
                pdf = link.get("href", "")
        published = e.findtext("a:published", "", NS) or e.findtext("a:updated", "", NS)
        category = e.find("arxiv:primary_category", NS)
        venue = "arXiv" + (f" · {category.get('term')}" if category is not None else "")
        results.append(
            Source(
                title=clean_text(e.findtext("a:title", "", NS)),
                authors=[clean_text(a.findtext("a:name", "", NS)) for a in e.findall("a:author", NS)],
                year=int(published[:4]) if published[:4].isdigit() else None,
                venue=venue,
                abstract=clean_text(e.findtext("a:summary", "", NS)),
                doi=e.findtext("arxiv:doi", "", NS) or "",
                url=abs_url.replace("http://", "https://"),
                pdf_url=pdf.replace("http://", "https://"),
                source_type="preprint",
                provider="arxiv",
                external_ids={"arxiv": re.sub(r"v\d+$", "", arxiv_id)},
                is_open_access=True,
            )
        )
    return results


class ArxivProvider(Provider):
    key = "arxiv"
    label = "arXiv"
    description = "Preprints: physics, maths, CS, q-bio"
    min_interval = 3.0  # arXiv asks for one request every 3 seconds

    def search(self, query: str, limit: int = 20) -> list[Source]:
        terms = " AND ".join(f"all:{t}" for t in re.findall(r"[\w\-]+", query)) or "all:*"
        resp = self.get(
            "https://export.arxiv.org/api/query",
            params={"search_query": terms, "max_results": limit, "sortBy": "relevance"},
        )
        return parse_feed(resp.text)

    def by_id(self, arxiv_id: str) -> list[Source]:
        resp = self.get("https://export.arxiv.org/api/query", params={"id_list": arxiv_id})
        return parse_feed(resp.text)
