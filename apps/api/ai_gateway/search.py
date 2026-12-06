"""Web search adapter. Only a deterministic mock exists in M3; live search needs its own flag."""

from django.conf import settings


def web_search(query: str) -> list[dict]:
    if getattr(settings, "SEARCH_PROVIDER", "mock") != "mock":
        raise RuntimeError("No live search provider is configured")
    return [
        {"title": f"Result {i} for {query}", "url": f"https://example.com/{i}", "snippet": query}
        for i in (1, 2)
    ]
