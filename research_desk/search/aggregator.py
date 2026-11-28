"""Fan a query out to several providers in parallel and merge the results."""

from __future__ import annotations

import json
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field

import httpx

from ..config import Settings
from ..db.models import Source
from ..db.repository import Repository
from .arxiv import ArxivProvider
from .base import Provider, make_client
from .crossref import CrossrefProvider
from .europepmc import EuropePMCProvider
from .openalex import OpenAlexProvider
from .pubmed import PubMedProvider
from .semantic_scholar import SemanticScholarProvider
from .web import WebProvider

SCHOLARLY: list[type[Provider]] = [
    OpenAlexProvider, PubMedProvider, ArxivProvider, EuropePMCProvider,
    CrossrefProvider, SemanticScholarProvider,
]
PROVIDERS: dict[str, type[Provider]] = {p.key: p for p in [*SCHOLARLY, WebProvider]}

RRF_K = 60


@dataclass
class SearchOutcome:
    query: str
    results: list[Source] = field(default_factory=list)
    errors: dict[str, str] = field(default_factory=dict)
    counts: dict[str, int] = field(default_factory=dict)


def merge_results(per_provider: dict[str, list[Source]]) -> list[Source]:
    """De-duplicate across providers and rank with reciprocal rank fusion."""
    merged: dict[str, Source] = {}
    for _provider, results in per_provider.items():
        for rank, src in enumerate(results):
            key = src.dedupe_key()
            contribution = 1.0 / (RRF_K + rank + 1)
            if key in merged:
                merged[key].merge(src)
                merged[key].score += contribution
            else:
                src.score = contribution
                merged[key] = src
    # Second pass: DOI-less records whose title+year matches a DOI'd record
    by_title: dict[str, Source] = {}
    final: list[Source] = []
    for src in merged.values():
        tkey = Source(title=src.title, year=src.year).dedupe_key()
        if tkey in by_title:
            by_title[tkey].merge(src)
            by_title[tkey].score += src.score
            continue
        by_title[tkey] = src
        final.append(src)
    for src in final:
        # Small boosts: richer records and open access float up a little
        if src.abstract:
            src.score *= 1.05
        if src.pdf_url or src.is_open_access:
            src.score *= 1.03
    final.sort(key=lambda s: s.score, reverse=True)
    return final


class SearchAggregator:
    def __init__(self, settings: Settings, repo: Repository | None = None,
                 client: httpx.Client | None = None) -> None:
        self.settings = settings
        self.repo = repo
        self.client = client or make_client()
        self._pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="search")

    def provider(self, key: str) -> Provider:
        return PROVIDERS[key](self.client, self.settings)

    def _cached_search(self, key: str, query: str, limit: int) -> list[Source]:
        cache_key = f"{key}|{limit}|{query.strip().lower()}"
        if self.repo is not None:
            cached = self.repo.cache_get(cache_key)
            if cached is not None:
                return [Source.from_dict(d) for d in json.loads(cached)]
        results = self.provider(key).search(query, limit)
        if self.repo is not None:
            self.repo.cache_put(cache_key, json.dumps([r.to_dict() for r in results]))
        return results

    def search(
        self,
        query: str,
        providers: list[str] | None = None,
        limit: int | None = None,
        on_provider_done: Callable[[str, int, str], None] | None = None,
    ) -> SearchOutcome:
        keys = [k for k in (providers or self.settings.enabled_providers) if k in PROVIDERS]
        limit = limit or self.settings.results_per_provider
        outcome = SearchOutcome(query=query)
        per_provider: dict[str, list[Source]] = {}
        futures = {self._pool.submit(self._cached_search, k, query, limit): k for k in keys}
        for fut in as_completed(futures):
            key = futures[fut]
            try:
                per_provider[key] = fut.result()
                outcome.counts[key] = len(per_provider[key])
                if on_provider_done:
                    on_provider_done(key, len(per_provider[key]), "")
            except Exception as exc:  # noqa: BLE001 - show any provider failure to the user
                outcome.errors[key] = str(exc) or exc.__class__.__name__
                if on_provider_done:
                    on_provider_done(key, 0, outcome.errors[key])
        # Merge in a stable provider order so ties are deterministic
        ordered = {k: per_provider[k] for k in keys if k in per_provider}
        outcome.results = merge_results(ordered)
        return outcome

    def close(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)
        self.client.close()
