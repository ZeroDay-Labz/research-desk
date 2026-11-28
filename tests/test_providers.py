import json

from research_desk.db.models import Source
from research_desk.search.aggregator import merge_results
from research_desk.search.arxiv import parse_feed
from research_desk.search.crossref import parse_item
from research_desk.search.europepmc import parse_result
from research_desk.search.openalex import OpenAlexProvider, rebuild_abstract
from research_desk.search.pubmed import parse_articles
from research_desk.search.web import parse_results


def test_openalex(fixture_text):
    results = OpenAlexProvider.parse(json.loads(fixture_text("openalex.json")))
    assert len(results) == 3
    r = results[0]
    assert r.title == "CRISPR off-target detection with DISCOVER-seq"
    assert r.doi == "10.1038/s41596-020-0309-5"
    assert r.venue == "Nature Protocols"
    assert r.authors[0] == "Beeke Wienert"
    assert r.external_ids["pmcid"] == "PMC7305837"
    assert r.is_open_access and r.citation_count >= 1
    assert rebuild_abstract({"world": [1], "hello": [0]}) == "hello world"


def test_arxiv(fixture_text):
    results = parse_feed(fixture_text("arxiv.xml"))
    assert len(results) == 3
    r = results[0]
    assert r.source_type == "preprint"
    assert r.pdf_url.startswith("https://arxiv.org/pdf/")
    assert r.external_ids["arxiv"] == "2202.07171"
    assert r.year == 2022 and r.authors


def test_pubmed(fixture_text):
    results = parse_articles(fixture_text("pubmed_fetch.xml"))
    assert len(results) == 3
    assert all(r.external_ids.get("pmid") for r in results)
    assert all(r.title and r.venue and r.year for r in results)


def test_crossref(fixture_text):
    items = json.loads(fixture_text("crossref.json"))["message"]["items"]
    r = parse_item(items[0])
    assert r.title == "My CRISPR Book"
    assert r.authors == ["Kevin Davies"]
    assert r.year == 2020 and r.venue == "The CRISPR Journal"
    assert r.pdf_url.endswith("crispr.2020.29108.kda")


def test_europepmc(fixture_text):
    rows = json.loads(fixture_text("europepmc.json"))["resultList"]["result"]
    results = [parse_result(r) for r in rows]
    assert results[0].authors and results[0].doi == "10.1007/10_2026_363"
    assert all(r.url for r in results)


def test_web(fixture_text):
    results = parse_results(fixture_text("ddg.html"))
    assert len(results) >= 5
    assert results[0].url.startswith("https://")
    assert all(r.source_type == "web" for r in results)


def test_merge_dedupes_and_ranks():
    a1 = Source(title="Shared paper", doi="10.1/x", provider="openalex", year=2021)
    a2 = Source(title="Shared Paper.", doi="10.1/X", provider="pubmed", abstract="long abstract",
                year=2021)
    b = Source(title="Only once", provider="openalex")
    c = Source(title="shared paper", year=2021, provider="arxiv", pdf_url="https://x/pdf")
    merged = merge_results({"openalex": [a1, b], "pubmed": [a2], "arxiv": [c]})
    assert len(merged) == 2
    top = merged[0]
    assert top.title == "Shared paper"
    assert set(top.providers) == {"openalex", "pubmed", "arxiv"}
    assert top.abstract == "long abstract" and top.pdf_url
