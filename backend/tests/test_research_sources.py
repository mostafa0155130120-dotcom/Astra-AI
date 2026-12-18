import asyncio

from app.agents import research


def _result(title, url):
    return {
        "title": title,
        "url": url,
        "snippet": f"Lead for {title}",
        "domain": url.split("/")[2].removeprefix("www."),
    }


def test_collect_research_sources_fetches_diverse_domains_and_marks_snippets(monkeypatch):
    results = [
        _result("One", "https://one.example/a"),
        _result("One duplicate domain", "https://one.example/b"),
        _result("Two", "https://two.example/a"),
        _result("Three", "https://three.example/a"),
        _result("Four", "https://four.example/a"),
    ]
    monkeypatch.setattr(research, "search_web", lambda query: asyncio.sleep(0, result=results))
    fetched_urls = []

    async def fake_fetch(url):
        fetched_urls.append(url)
        if url.endswith("/a") and "one.example" in url:
            return {"title": "Fetched One", "url": url, "text": "Primary page evidence."}
        if "two.example" in url:
            return {"title": "Fetched Two", "url": url, "text": "Independent page evidence."}
        return {"error": "unavailable"}

    monkeypatch.setattr("app.agents.page_fetch.fetch_webpage", fake_fetch)
    sources = asyncio.run(research.collect_research_sources("research topic"))

    assert fetched_urls == [
        "https://one.example/a",
        "https://two.example/a",
        "https://three.example/a",
    ]
    assert sources[0]["status"] == "page_fetched"
    assert sources[0]["title"] == "Fetched One"
    assert sources[1]["status"] == "snippet_only"
    assert sources[2]["status"] == "page_fetched"
    assert sources[3]["status"] == "snippet_only"
    assert sources[4]["status"] == "snippet_only"
    assert "Primary page evidence." == sources[0]["content"]


def test_collect_research_sources_returns_empty_when_search_fails(monkeypatch):
    monkeypatch.setattr(research, "search_web", lambda query: asyncio.sleep(0, result=[]))
    assert asyncio.run(research.collect_research_sources("research topic")) == []


def test_format_research_context_distinguishes_fetched_pages_from_snippets():
    context = research.format_research_context([
        {
            "title": "Fetched source",
            "url": "https://source.example/page",
            "domain": "source.example",
            "snippet": "A short lead",
            "content": "Full page text",
            "status": "page_fetched",
        },
        {
            "title": "Snippet source",
            "url": "https://snippet.example/page",
            "domain": "snippet.example",
            "snippet": "Only a search preview",
            "content": "",
            "status": "snippet_only",
        },
    ])

    assert "[S1] PAGE FETCHED" in context
    assert "[S2] SEARCH SNIPPET ONLY" in context
    assert "not independently verified" in context
    assert "https://source.example/page" in context

