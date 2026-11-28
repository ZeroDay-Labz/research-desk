"""Common provider plumbing: HTTP client, rate limiting and error types."""

from __future__ import annotations

import html
import re
import threading
import time
from typing import ClassVar

import httpx

from .. import USER_AGENT
from ..config import Settings
from ..db.models import Source


class ProviderError(Exception):
    """A provider failed in a way worth showing to the user."""


class RateLimited(ProviderError):
    pass


def make_client(timeout: float = 20.0) -> httpx.Client:
    return httpx.Client(
        timeout=httpx.Timeout(timeout, connect=10.0),
        headers={"User-Agent": USER_AGENT, "Accept": "application/json, */*;q=0.5"},
        follow_redirects=True,
    )


def clean_text(text: str | None) -> str:
    """Strip HTML/JATS markup and collapse whitespace."""
    if not text:
        return ""
    text = re.sub(r"<jats:title>.*?</jats:title>", " ", text, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def to_int(value) -> int | None:
    try:
        return int(str(value)[:4]) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


class Provider:
    """Base class for a search provider."""

    key: ClassVar[str] = ""
    label: ClassVar[str] = ""
    description: ClassVar[str] = ""
    min_interval: ClassVar[float] = 0.0  # seconds between requests

    _locks: ClassVar[dict[str, threading.Lock]] = {}
    _last_call: ClassVar[dict[str, float]] = {}

    def __init__(self, client: httpx.Client, settings: Settings) -> None:
        self.client = client
        self.settings = settings

    def _throttle(self) -> None:
        lock = self._locks.setdefault(self.key, threading.Lock())
        with lock:
            wait = self.min_interval - (time.monotonic() - self._last_call.get(self.key, 0.0))
            if wait > 0:
                time.sleep(wait)
            self._last_call[self.key] = time.monotonic()

    def get(self, url: str, **kwargs) -> httpx.Response:
        self._throttle()
        try:
            resp = self.client.get(url, **kwargs)
        except httpx.TimeoutException as exc:
            raise ProviderError(f"{self.label} timed out") from exc
        except httpx.HTTPError as exc:
            raise ProviderError(f"{self.label}: network error ({exc.__class__.__name__})") from exc
        if resp.status_code == 429:
            raise RateLimited(f"{self.label} is rate-limiting requests; try again shortly")
        if resp.status_code >= 400:
            raise ProviderError(f"{self.label} returned HTTP {resp.status_code}")
        return resp

    def search(self, query: str, limit: int = 20) -> list[Source]:
        raise NotImplementedError
