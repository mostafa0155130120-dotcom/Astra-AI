"""Opt-in live smoke test for the public webpage fetcher.

This test intentionally uses a stable public example domain and is run by the
dedicated GitHub Actions validation step, not by the ordinary unit-test suite.
"""
import asyncio

from app.agents.page_fetch import fetch_webpage


def test_live_fetch_example_domain():
    result = asyncio.run(fetch_webpage("https://example.com/"))

    assert "error" not in result, result
    assert result["url"] == "https://example.com/"
    assert result["title"]
    assert "Example Domain" in result["title"]
    assert "documentation examples" in result["text"].lower()

