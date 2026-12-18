import asyncio

from app.agents import research


def test_search_web_normalizes_and_limits_results(monkeypatch):
    def fake_search(query):
        assert query == "latest AI news"
        return [
            {"title": "A", "url": "https://example.com/a", "snippet": "summary"},
            {"title": "Bad URL", "url": "javascript:alert(1)", "snippet": "ignore"},
        ]

    monkeypatch.setattr(research, "_search_sync", fake_search)
    results = asyncio.run(research.search_web("  latest   AI news  "))
    assert results == [
        {"title": "A", "url": "https://example.com/a", "snippet": "summary", "domain": "example.com"}
    ]


def test_search_web_returns_empty_on_provider_failure(monkeypatch):
    def fail_search(query):
        raise RuntimeError("provider unavailable")

    monkeypatch.setattr(research, "_search_sync", fail_search)
    assert asyncio.run(research.search_web("current weather")) == []


def test_search_web_skips_empty_query(monkeypatch):
    def should_not_run(query):
        raise AssertionError("search should not run for an empty query")

    monkeypatch.setattr(research, "_search_sync", should_not_run)
    assert asyncio.run(research.search_web("   ")) == []


def test_should_search_web_for_freshness_requests():
    assert research.should_search_web("What are the latest AI news?")
    assert research.should_search_web("ابحث عن آخر أخبار الذكاء الاصطناعي")


def test_should_not_search_web_for_general_explanations():
    assert not research.should_search_web("Explain how a neural network works")
    assert not research.should_search_web("اشرحلي يعني ايه RAG")

