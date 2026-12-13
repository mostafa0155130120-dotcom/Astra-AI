from app.agents.graph import extract_url, route


def test_extract_url_trims_sentence_and_markdown_punctuation():
    assert extract_url("Read this: (https://example.com/article).") == "https://example.com/article"


def test_route_sends_explicit_urls_to_browser_agent():
    assert route("Summarize https://example.com/article") == "browser"
