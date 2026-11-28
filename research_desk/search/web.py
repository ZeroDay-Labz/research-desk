"""General web search through DuckDuckGo's HTML endpoint."""

from __future__ import annotations

from urllib.parse import parse_qs, unquote, urlparse

from lxml import html as lxml_html

from ..db.models import Source
from .base import Provider, ProviderError, clean_text

BROWSER_UA = "Mozilla/5.0 (X11; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0"


def _real_url(href: str) -> str:
    if href.startswith("//"):
        href = "https:" + href
    parsed = urlparse(href)
    if "duckduckgo.com" in parsed.netloc and parsed.path.startswith("/l/"):
        target = parse_qs(parsed.query).get("uddg", [""])[0]
        return unquote(target)
    return href


def parse_results(page: str) -> list[Source]:
    doc = lxml_html.fromstring(page)
    results = []
    for block in doc.xpath('//div[contains(@class, "result") and .//a[contains(@class,"result__a")]]'):
        classes = block.get("class", "")
        if "result--ad" in classes or "result__body" in classes.split():
            continue
        link = block.xpath('.//a[contains(@class,"result__a")]')
        if not link:
            continue
        url = _real_url(link[0].get("href", ""))
        if not url.startswith("http") or "duckduckgo.com/y.js" in url:
            continue
        snippet = block.xpath('.//*[contains(@class,"result__snippet")]')
        host = urlparse(url).netloc.removeprefix("www.")
        results.append(
            Source(
                title=clean_text(link[0].text_content()) or url,
                venue=host,
                abstract=clean_text(snippet[0].text_content()) if snippet else "",
                url=url,
                source_type="web",
                provider="web",
            )
        )
    seen: set[str] = set()
    unique = []
    for r in results:
        if r.url not in seen:
            seen.add(r.url)
            unique.append(r)
    return unique


class WebProvider(Provider):
    key = "web"
    label = "Web"
    description = "General web search (DuckDuckGo)"
    min_interval = 1.0

    def search(self, query: str, limit: int = 20) -> list[Source]:
        self._throttle()
        try:
            resp = self.client.post(
                "https://html.duckduckgo.com/html/",
                data={"q": query},
                headers={"User-Agent": BROWSER_UA, "Accept": "text/html"},
            )
        except Exception as exc:
            raise ProviderError(f"Web search failed ({exc.__class__.__name__})") from exc
        if resp.status_code != 200:
            raise ProviderError(f"Web search unavailable (HTTP {resp.status_code})")
        results = parse_results(resp.text)
        if not results and "anomaly" in resp.text.lower():
            raise ProviderError("Web search asked for a CAPTCHA; try again in a minute")
        return results[:limit]
