"""Plain data objects shared by the database, search providers and UI."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass, field
from typing import Any

SOURCE_TYPES = {
    "article": "Article",
    "preprint": "Preprint",
    "review": "Review",
    "book": "Book",
    "chapter": "Chapter",
    "dataset": "Dataset",
    "thesis": "Thesis",
    "web": "Web page",
    "pdf": "PDF",
    "other": "Other",
}

READ_STATES = ("unread", "reading", "read")


def normalize_doi(doi: str | None) -> str:
    if not doi:
        return ""
    doi = doi.strip()
    doi = re.sub(r"^(https?://)?(dx\.)?doi\.org/", "", doi, flags=re.I)
    doi = re.sub(r"^doi:\s*", "", doi, flags=re.I)
    return doi.lower()


def normalize_title(title: str) -> str:
    text = unicodedata.normalize("NFKD", title or "").encode("ascii", "ignore").decode()
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


@dataclass
class Source:
    """A paper, preprint, web page or PDF, either a search result or a library item."""

    title: str
    authors: list[str] = field(default_factory=list)
    year: int | None = None
    venue: str = ""
    abstract: str = ""
    doi: str = ""
    url: str = ""
    pdf_url: str = ""
    source_type: str = "article"
    provider: str = ""
    providers: list[str] = field(default_factory=list)
    external_ids: dict[str, str] = field(default_factory=dict)
    citation_count: int | None = None
    is_open_access: bool = False
    tldr: str = ""
    # Library-only fields
    id: int | None = None
    starred: bool = False
    read_status: str = "unread"
    pdf_path: str = ""
    full_text: str = ""
    added_at: str = ""
    updated_at: str = ""
    tags: list[str] = field(default_factory=list)
    # Transient: search relevance
    score: float = 0.0

    def __post_init__(self) -> None:
        self.doi = normalize_doi(self.doi)
        if self.provider and self.provider not in self.providers:
            self.providers.append(self.provider)

    # ---- identity ---------------------------------------------------------
    def dedupe_key(self) -> str:
        if self.doi:
            return f"doi:{self.doi}"
        return f"title:{normalize_title(self.title)}|{self.year or ''}"

    # ---- display helpers ----------------------------------------------------
    @property
    def authors_text(self) -> str:
        return ", ".join(self.authors)

    def short_authors(self, limit: int = 3) -> str:
        if not self.authors:
            return ""
        if len(self.authors) <= limit:
            return ", ".join(self.authors)
        return ", ".join(self.authors[:limit]) + " et al."

    @property
    def type_label(self) -> str:
        return SOURCE_TYPES.get(self.source_type, self.source_type.title())

    @property
    def link(self) -> str:
        if self.url:
            return self.url
        if self.doi:
            return f"https://doi.org/{self.doi}"
        return ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Source:
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in data.items() if k in known})

    def merge(self, other: Source) -> None:
        """Fill gaps in this record with data from another record of the same work."""
        if len(other.abstract) > len(self.abstract):
            self.abstract = other.abstract
        if len(other.authors) > len(self.authors):
            self.authors = list(other.authors)
        for attr in ("venue", "doi", "url", "pdf_url", "tldr"):
            if not getattr(self, attr) and getattr(other, attr):
                setattr(self, attr, getattr(other, attr))
        if not self.year and other.year:
            self.year = other.year
        if other.citation_count is not None:
            self.citation_count = max(self.citation_count or 0, other.citation_count)
        self.is_open_access = self.is_open_access or other.is_open_access
        for key, value in other.external_ids.items():
            self.external_ids.setdefault(key, value)
        for p in other.providers:
            if p not in self.providers:
                self.providers.append(p)


@dataclass
class Project:
    name: str
    description: str = ""
    color: str = "#7c6cf2"
    id: int | None = None
    created_at: str = ""
    updated_at: str = ""
    source_count: int = 0


@dataclass
class Note:
    body: str = ""
    title: str = ""
    source_id: int | None = None
    project_id: int | None = None
    id: int | None = None
    created_at: str = ""
    updated_at: str = ""

    @property
    def display_title(self) -> str:
        if self.title.strip():
            return self.title.strip()
        for line in self.body.splitlines():
            line = line.strip().lstrip("#").strip()
            if line:
                return line[:80]
        return "Untitled note"


@dataclass
class Tag:
    name: str
    color: str = ""
    id: int | None = None
    source_count: int = 0
