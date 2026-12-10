import httpx
import pytest

from search import backends as web


class FakeResponse:
    def __init__(self, status: int, data: dict) -> None:
        self.status_code = status
        self._data = data

    def json(self) -> dict:
        return self._data

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("x", request=None, response=None)  # type: ignore[arg-type]


def test_tavily_results_are_trimmed_and_key_is_sent(settings, monkeypatch) -> None:
    settings.WEB_SEARCH_BACKEND = "tavily"
    settings.TAVILY_API_KEY = "tvly-test-key"
    seen = {}

    def fake_post(url, headers, json, timeout):
        seen.update(url=url, auth=headers["Authorization"], query=json["query"])
        results = [
            {"title": f"T{i}", "url": f"https://x/{i}", "content": "c" * 900} for i in range(9)
        ]
        return FakeResponse(200, {"results": results})

    monkeypatch.setattr(httpx, "post", fake_post)
    results = web.search("cotton price", workspace_id="ws1")
    assert seen == {
        "url": "https://api.tavily.com/search",
        "auth": "Bearer tvly-test-key",
        "query": "cotton price",
    }
    assert len(results) == web.MAX_RESULTS
    text = web.format_results(results)
    assert "1. T0 — https://x/0" in text and "c" * 401 not in text


def test_missing_key_and_provider_errors_are_friendly(settings, monkeypatch) -> None:
    settings.WEB_SEARCH_BACKEND = "tavily"
    settings.TAVILY_API_KEY = None
    with pytest.raises(web.SearchError, match="missing Tavily key"):
        web.search("x", workspace_id="ws1")

    settings.TAVILY_API_KEY = "k"
    monkeypatch.setattr(httpx, "post", lambda *a, **k: FakeResponse(432, {}))
    with pytest.raises(web.SearchError, match="free search quota"):
        web.search("x", workspace_id="ws1")

    def boom(*a, **k):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(httpx, "post", boom)
    with pytest.raises(web.SearchError, match="did not answer"):
        web.search("x", workspace_id="ws1")


def test_searxng_needs_no_key(settings, monkeypatch) -> None:
    settings.WEB_SEARCH_BACKEND = "searxng"
    settings.SEARXNG_URL = "http://searxng:8080/"
    calls = []

    def fake_get(url, params, timeout):
        calls.append((url, params))
        return FakeResponse(200, {"results": [{"title": "A", "url": "https://a", "content": "s"}]})

    monkeypatch.setattr(httpx, "get", fake_get)
    assert web.search("q", workspace_id="ws1")[0].url == "https://a"
    assert calls == [("http://searxng:8080/search", {"q": "q", "format": "json"})]


def test_daily_cap_per_workspace(settings) -> None:
    settings.WEB_SEARCH_BACKEND = "mock"
    settings.WEB_SEARCH_DAILY_LIMIT = 2
    web.search("a", workspace_id="ws1")
    web.search("b", workspace_id="ws1")
    with pytest.raises(web.SearchError, match="today's web searches"):
        web.search("c", workspace_id="ws1")
    assert web.search("d", workspace_id="ws2")  # other workspaces are not affected


def test_search_off_by_default(settings) -> None:
    settings.WEB_SEARCH_BACKEND = "none"
    with pytest.raises(web.SearchError, match="not set up"):
        web.search("x", workspace_id="ws1")
