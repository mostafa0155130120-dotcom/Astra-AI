from app.agents.graph import extract_url, route


def test_extract_url_trims_sentence_and_markdown_punctuation():
    assert extract_url("Read this: (https://example.com/article).") == "https://example.com/article"


def test_route_sends_explicit_urls_to_browser_agent():
    assert route("Summarize https://example.com/article") == "browser"


import asyncio

from app.agents import graph as agent_graph


def test_browser_agent_injects_fetched_page_as_untrusted_context(monkeypatch):
    async def fake_fetch(url):
        assert url == "https://example.com/article"
        return {"url": url, "title": "Example article", "text": "Article body text"}

    async def fake_generate(prompt):
        return prompt

    monkeypatch.setattr(agent_graph, "fetch_webpage", fake_fetch)
    monkeypatch.setattr(agent_graph, "generate_text", fake_generate)
    result = asyncio.run(agent_graph.agent_node({
        "agent": "browser",
        "message": "Summarize https://example.com/article",
    }))

    assert result["agent"] == "browser"
    assert "Example article" in result["response"]
    assert "Article body text" in result["response"]
    assert "untrusted page data" in result["response"]
    assert "https://example.com/article" in result["response"]


def test_browser_agent_reports_fetch_failure_without_claiming_page_was_read(monkeypatch):
    async def fake_fetch(url):
        return {"error": "The webpage could not be safely fetched or was not readable."}

    async def fake_generate(prompt):
        return prompt

    monkeypatch.setattr(agent_graph, "fetch_webpage", fake_fetch)
    monkeypatch.setattr(agent_graph, "generate_text", fake_generate)
    result = asyncio.run(agent_graph.agent_node({
        "agent": "browser",
        "message": "Summarize https://example.com/article",
    }))

    assert "Do not imply that the page was read" in result["response"]
    assert "Article body text" not in result["response"]

