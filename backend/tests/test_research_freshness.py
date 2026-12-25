from datetime import datetime, timedelta, timezone

from app.agents import research


def test_parse_rfc822_publication_date_to_utc():
    value = research._parse_date("Tue, 24 Dec 2026 10:30:00 GMT")
    assert value == "2026-12-24T10:30:00+00:00"


def test_parse_invalid_publication_date_without_guessing():
    assert research._parse_date("not-a-date") is None


def test_normalize_result_keeps_publication_date_and_provider():
    item = research._normalize_result({
        "title": "Recent release",
        "url": "https://example.com/releases",
        "snippet": "A release note",
        "published_at": "2026-12-24T10:00:00Z",
        "provider": "google_news_rss",
        "source_type": "news",
    })
    assert item["published_at"] == "2026-12-24T10:00:00+00:00"
    assert item["provider"] == "google_news_rss"
    assert item["source_type"] == "news"


def test_freshness_ranking_prefers_newer_dated_result():
    now = datetime.now(timezone.utc)
    old = (now - timedelta(days=90)).isoformat()
    recent = (now - timedelta(hours=2)).isoformat()
    results = [
        {"title": "AI update", "url": "https://old.example/a", "snippet": "AI update", "domain": "old.example", "published_at": old},
        {"title": "AI update", "url": "https://new.example/a", "snippet": "AI update", "domain": "new.example", "published_at": recent},
    ]
    ranked = research._rank_and_dedupe(results, "latest AI update")
    assert ranked[0]["domain"] == "new.example"


def test_freshness_and_general_cache_ttls_are_distinct():
    assert research._cache_ttl("latest AI news") < research._cache_ttl("explain neural networks")


def test_news_rss_fallback_is_used_when_primary_provider_fails(monkeypatch):
    monkeypatch.setattr(research, "DDGS", lambda **kwargs: type("Broken", (), {
        "text": lambda *args, **inner: (_ for _ in ()).throw(RuntimeError("provider down"))
    })())
    monkeypatch.setattr(research, "_search_google_news_rss", lambda query: [{
        "title": "Fresh story", "url": "https://news.example/story",
        "snippet": "A current report", "published_at": "Tue, 24 Dec 2026 10:30:00 GMT",
        "provider": "google_news_rss", "source_type": "news",
    }])
    results = research._search_sync("latest AI news")
    assert results[0]["provider"] == "google_news_rss"

def test_normalize_result_preserves_rss_publisher_domain():
    item = research._normalize_result({
        "title": "Publisher story",
        "url": "https://news.google.com/rss/articles/example",
        "domain": "publisher.example",
        "snippet": "Story text",
    })
    assert item["domain"] == "publisher.example"


def test_natural_arabic_current_facts_trigger_live_search():
    assert research.should_search_web("مين الرئيس الحالي؟")
    assert research.is_freshness_query("مين الرئيس الحالي؟")
