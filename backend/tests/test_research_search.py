from app.agents import tools as web_tools


def test_parse_google_news_rss():
    payload = b"""<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel><item>
      <title>Example AI announcement</title>
      <link>https://news.google.com/rss/articles/example</link>
      <description><![CDATA[<p>Short summary</p>]]></description>
      <pubDate>Sun, 13 Dec 2026 08:00:00 GMT</pubDate>
      <source url="https://example.com">Example Publisher</source>
    </item></channel></rss>"""
    results = web_tools._parse_google_news_rss(payload)
    assert len(results) == 1
    assert results[0]["title"] == "Example AI announcement"
    assert results[0]["publisher"] == "Example Publisher"
    assert results[0]["search_provider"] == "Google News RSS (fallback)"
    assert "Short summary" in results[0]["body"]


async def test_search_uses_rss_fallback_when_ddgs_fails(monkeypatch):
    async def fail_to_thread(*args, **kwargs):
        raise RuntimeError("simulated DDGS outage")

    async def fake_rss(query):
        assert query == "latest AI research"
        return [{
            "title": "Fallback result",
            "href": "https://news.google.com/rss/articles/example",
            "body": "Candidate summary",
            "published": "Sun, 13 Dec 2026 08:00:00 GMT",
            "publisher": "Example Publisher",
            "search_provider": "Google News RSS (fallback)",
        }]

    monkeypatch.setattr(web_tools.asyncio, "to_thread", fail_to_thread)
    monkeypatch.setattr(web_tools, "_search_google_news_rss", fake_rss)
    results = await web_tools._search_web("latest AI research", news=False)
    assert len(results) == 1
    assert results[0]["search_provider"] == "Google News RSS (fallback)"


def test_fallback_queries_extract_named_items():
    queries = web_tools._fallback_search_queries(
        "For each development (Amazon Ergo, Google MedGemma 2, and GPT-6.3 Astra): verify it"
    )
    assert queries == ["Amazon Ergo", "Google MedGemma 2", "GPT-6.3 Astra"]
