import asyncio

from app.agents import research


def test_clean_search_query_removes_conversational_prefixes():
    assert research.clean_search_query("Could you please search for open-weight AI models?") == "open-weight AI models"
    assert research.clean_search_query("ابحث لي عن أحدث أخبار الذكاء الاصطناعي") == "أحدث أخبار الذكاء الاصطناعي"


def test_search_results_are_deduplicated_and_cached(monkeypatch):
    research._SEARCH_CACHE.clear()
    calls = []

    def fake_search(query):
        calls.append(query)
        return [
            {"title":"Open-weight AI model guide","url":"https://example.com/guide/?utm_source=test","snippet":"Detailed overview of open-weight AI models."},
            {"title":"Duplicate guide","url":"https://example.com/guide/","snippet":"Duplicate URL."},
            {"title":"Secondary note","url":"https://other.example/models","snippet":"More information about models."},
        ]

    monkeypatch.setattr(research, "_search_sync", fake_search)
    first = asyncio.run(research.search_web_with_status("Could you please search for open-weight AI models?"))
    second = asyncio.run(research.search_web_with_status("search for open-weight AI models"))

    assert first["status"] == "ok"
    assert first["query"] == "open-weight AI models"
    assert first["cached"] is False
    assert len(first["results"]) == 2
    assert second["cached"] is True
    assert len(calls) == 1
    sources = research.build_web_sources(first["results"])
    assert sources[0]["type"] == "web"
    assert sources[0]["domain"] == "example.com"


def test_search_reports_timeout_status(monkeypatch):
    research._SEARCH_CACHE.clear()

    def slow_search(query):
        raise asyncio.TimeoutError()

    monkeypatch.setattr(research, "_search_sync", slow_search)
    outcome = asyncio.run(research.search_web_with_status("unique timeout query 24680"))
    assert outcome["status"] == "timeout"
    assert outcome["results"] == []
    assert outcome["error"]


def test_search_skips_empty_query():
    outcome = asyncio.run(research.search_web_with_status("   "))
    assert outcome["status"] == "skipped"
    assert outcome["results"] == []
