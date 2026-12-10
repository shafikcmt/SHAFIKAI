"""Web search adapters. Free-first: Tavily's free plan or a self-hosted SearXNG (no key).

Pick one with WEB_SEARCH_BACKEND (none | tavily | searxng | mock). Keys come from the
environment only and are never sent to the browser. Results are trimmed before they reach the
model, and each workspace has a daily search cap so a free quota is not used up by one user.
"""

from dataclasses import dataclass

import httpx
from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

TIMEOUT = httpx.Timeout(10.0, connect=5.0)
MAX_RESULTS = 5


class SearchError(Exception):
    """Search failed. The message is safe to show to the user."""


@dataclass(frozen=True)
class SearchResult:
    title: str
    url: str
    snippet: str


def _tavily(query: str) -> list[SearchResult]:
    key = settings.TAVILY_API_KEY
    if not key:
        raise SearchError("Web search is not set up yet (missing Tavily key).")
    res = httpx.post(
        "https://api.tavily.com/search",
        headers={"Authorization": f"Bearer {key}"},
        json={"query": query, "max_results": MAX_RESULTS, "search_depth": "basic"},
        timeout=TIMEOUT,
    )
    if res.status_code in (401, 403):
        raise SearchError("The search provider rejected the API key.")
    if res.status_code == 429 or res.status_code == 432:
        raise SearchError("The free search quota is used up for now. Try again later.")
    res.raise_for_status()
    return [
        SearchResult(r.get("title", ""), r.get("url", ""), r.get("content", ""))
        for r in res.json().get("results", [])[:MAX_RESULTS]
    ]


def _searxng(query: str) -> list[SearchResult]:
    base = settings.SEARXNG_URL
    if not base:
        raise SearchError("Web search is not set up yet (missing SearXNG address).")
    res = httpx.get(
        f"{base.rstrip('/')}/search",
        params={"q": query, "format": "json"},
        timeout=TIMEOUT,
    )
    res.raise_for_status()
    return [
        SearchResult(r.get("title", ""), r.get("url", ""), r.get("content", ""))
        for r in res.json().get("results", [])[:MAX_RESULTS]
    ]


def _mock(query: str) -> list[SearchResult]:
    return [
        SearchResult(f"Result {i} for {query}", f"https://example.com/{i}", "Example snippet.")
        for i in (1, 2)
    ]


BACKENDS = {"tavily": _tavily, "searxng": _searxng, "mock": _mock}


def _take_quota(workspace_id) -> bool:
    key = f"search-quota:{workspace_id}:{timezone.now().date().isoformat()}"
    cache.add(key, 0, 60 * 60 * 25)
    try:
        used = cache.incr(key)
    except ValueError:
        cache.set(key, 1, 60 * 60 * 25)
        used = 1
    return used <= settings.WEB_SEARCH_DAILY_LIMIT


def search(query: str, *, workspace_id) -> list[SearchResult]:
    backend = BACKENDS.get(settings.WEB_SEARCH_BACKEND)
    if backend is None:
        raise SearchError("Web search is not set up on this server yet.")
    if not _take_quota(workspace_id):
        raise SearchError("This workspace has used today's web searches. Try again tomorrow.")
    try:
        return backend(query)
    except SearchError:
        raise
    except (httpx.HTTPError, ValueError) as exc:
        raise SearchError("The search provider did not answer. Try again shortly.") from exc


def format_results(results: list[SearchResult]) -> str:
    if not results:
        return "No results found."
    return "\n".join(
        f"{i}. {r.title[:150]} — {r.url[:300]}\n   {r.snippet[:400]}"
        for i, r in enumerate(results, 1)
    )
