"""Filesystem locations and persisted user settings."""

from __future__ import annotations

from dataclasses import dataclass, field, fields
from pathlib import Path

from platformdirs import user_data_dir
from PySide6.QtCore import QSettings

from . import ORG_NAME

DEFAULT_PROVIDERS = ["openalex", "pubmed", "arxiv", "europepmc", "crossref", "semantic_scholar"]


def data_dir() -> Path:
    path = Path(user_data_dir(ORG_NAME, appauthor=False))
    path.mkdir(parents=True, exist_ok=True)
    return path


def files_dir(base: Path | None = None) -> Path:
    path = (base or data_dir()) / "files"
    path.mkdir(parents=True, exist_ok=True)
    return path


def database_path(base: Path | None = None) -> Path:
    return (base or data_dir()) / "library.sqlite3"


@dataclass
class Settings:
    """User preferences. Stored with QSettings so they survive restarts."""

    theme: str = "dark"  # dark | light
    unpaywall_email: str = ""
    ncbi_api_key: str = ""
    openalex_api_key: str = ""
    semantic_scholar_api_key: str = ""
    enabled_providers: list[str] = field(default_factory=lambda: list(DEFAULT_PROVIDERS))
    results_per_provider: int = 20

    @classmethod
    def load(cls, qsettings: QSettings | None = None) -> Settings:
        qs = qsettings or QSettings(ORG_NAME, "ResearchDesk")
        s = cls()
        for f in fields(cls):
            key = f"prefs/{f.name}"
            if not qs.contains(key):
                continue
            value = qs.value(key)
            default = getattr(s, f.name)
            if isinstance(default, list):
                if isinstance(value, str):
                    value = [v for v in value.split(",") if v]
                value = list(value or [])
            elif isinstance(default, int):
                try:
                    value = int(value)
                except (TypeError, ValueError):
                    value = default
            else:
                value = "" if value is None else str(value)
            setattr(s, f.name, value)
        return s

    def save(self, qsettings: QSettings | None = None) -> None:
        qs = qsettings or QSettings(ORG_NAME, "ResearchDesk")
        for f in fields(self):
            value = getattr(self, f.name)
            if isinstance(value, list):
                value = ",".join(value)
            qs.setValue(f"prefs/{f.name}", value)
        qs.sync()
