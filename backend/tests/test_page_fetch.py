import asyncio
import socket

import pytest

from app.agents import page_fetch


def test_parse_and_pin_rejects_non_http_schemes():
    with pytest.raises(ValueError, match="Only HTTP and HTTPS"):
        page_fetch._parse_and_pin("file:///etc/passwd")


@pytest.mark.parametrize("url", [
    "http://localhost/",
    "http://127.0.0.1/",
    "http://[::1]/",
    "http://169.254.169.254/latest/meta-data/",
    "https://user:pass@example.com/",
])
def test_parse_and_pin_rejects_local_or_credential_urls(url, monkeypatch):
    with pytest.raises(ValueError):
        page_fetch._parse_and_pin(url)


def test_parse_and_pin_rejects_nonstandard_ports(monkeypatch):
    monkeypatch.setattr(page_fetch, "_resolve_public_ip", lambda host, port: "93.184.216.34")
    with pytest.raises(ValueError, match="standard website ports"):
        page_fetch._parse_and_pin("https://example.com:8443/")


def test_resolve_public_ip_rejects_mixed_public_and_private_dns(monkeypatch):
    public = ("public.example", None, None, None, ("93.184.216.34", 443))
    private = ("public.example", None, None, None, ("10.0.0.8", 443))
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args, **kwargs: [public, private])
    with pytest.raises(ValueError, match="private or reserved"):
        page_fetch._resolve_public_ip("public.example", 443)


def test_parse_and_pin_returns_pinned_ip_and_request_target(monkeypatch):
    monkeypatch.setattr(page_fetch, "_resolve_public_ip", lambda host, port: "93.184.216.34")
    result = page_fetch._parse_and_pin("https://Example.com/path?q=1#section")
    assert result == ("https", "example.com", 443, "93.184.216.34", "/path?q=1")


def test_html_parser_omits_scripts_and_styles():
    parser = page_fetch._PageTextParser()
    parser.feed("<html><title>Example</title><body><p>Hello</p><script>ignore me</script><style>hidden</style></body></html>")
    assert " ".join(parser.title_parts) == "Example"
    assert " ".join(" ".join(parser.parts).split()) == "Hello"


def test_fetch_webpage_returns_safe_error_on_failure(monkeypatch):
    def fail(url):
        raise ValueError("private destination")

    monkeypatch.setattr(page_fetch, "_extract_page", fail)
    result = asyncio.run(page_fetch.fetch_webpage("https://example.com"))
    assert result == {"error": "The webpage could not be safely fetched or was not readable."}
