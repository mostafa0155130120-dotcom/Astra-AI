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


class _FakeResponse:
    def __init__(self, status=200, content_type="text/plain", payload=b"hello"):
        self.status = status
        self._content_type = content_type
        self._payload = payload
        self.headers = type("Headers", (), {"get_content_charset": lambda self: "utf-8"})()

    def getheader(self, name, default=None):
        return self._content_type if name.lower() == "content-type" else default

    def read(self, size):
        return self._payload[:size]


class _FakeConnection:
    def __init__(self, response):
        self.response = response
        self.closed = False

    def request(self, *args, **kwargs):
        return None

    def getresponse(self):
        return self.response

    def close(self):
        self.closed = True


def test_extract_page_refuses_redirects(monkeypatch):
    connection = _FakeConnection(_FakeResponse(status=302))
    monkeypatch.setattr(page_fetch, "_parse_and_pin", lambda url: ("https", "example.com", 443, "93.184.216.34", "/"))
    monkeypatch.setattr(page_fetch, "_PinnedHTTPSConnection", lambda *args: connection)
    with pytest.raises(ValueError, match="redirects"):
        page_fetch._extract_page("https://example.com")
    assert connection.closed


def test_extract_page_rejects_oversized_response(monkeypatch):
    payload = b"x" * (page_fetch.MAX_RESPONSE_BYTES + 1)
    connection = _FakeConnection(_FakeResponse(payload=payload))
    monkeypatch.setattr(page_fetch, "_parse_and_pin", lambda url: ("https", "example.com", 443, "93.184.216.34", "/"))
    monkeypatch.setattr(page_fetch, "_PinnedHTTPSConnection", lambda *args: connection)
    with pytest.raises(ValueError, match="larger than the allowed"):
        page_fetch._extract_page("https://example.com")
    assert connection.closed


def test_extract_page_reads_plain_text(monkeypatch):
    connection = _FakeConnection(_FakeResponse(payload=b"Page content"))
    monkeypatch.setattr(page_fetch, "_parse_and_pin", lambda url: ("https", "example.com", 443, "93.184.216.34", "/"))
    monkeypatch.setattr(page_fetch, "_PinnedHTTPSConnection", lambda *args: connection)
    assert page_fetch._extract_page("https://example.com") == {
        "url": "https://example.com",
        "title": "example.com",
        "text": "Page content",
    }
    assert connection.closed


def test_html_parser_does_not_unblock_on_mismatched_closing_tag():
    parser = page_fetch._PageTextParser()
    parser.feed("<iframe>hidden</script>still hidden</iframe><p>visible</p>")
    assert " ".join(" ".join(parser.parts).split()) == "visible"


def test_html_parser_handles_nested_blocked_tags():
    parser = page_fetch._PageTextParser()
    parser.feed("<iframe>outer<svg>inner</svg>still outer</iframe><p>visible</p>")
    assert " ".join(" ".join(parser.parts).split()) == "visible"



def test_abort_connection_shuts_down_active_socket():
    class FakeSocket:
        def __init__(self):
            self.shutdown_called = False
            self.closed = False

        def shutdown(self, how):
            self.shutdown_called = True

        def close(self):
            self.closed = True

    sock = FakeSocket()
    connection = type("Connection", (), {"sock": sock})()
    page_fetch._abort_connection(connection)
    assert sock.shutdown_called
    assert sock.closed


def test_abort_connection_tolerates_missing_socket():
    connection = type("Connection", (), {"sock": None})()
    page_fetch._abort_connection(connection)



def test_dns_lookup_has_a_hard_wait_deadline(monkeypatch):
    import time

    def stalled_lookup(*args, **kwargs):
        time.sleep(0.15)
        return []

    monkeypatch.setattr(socket, "getaddrinfo", stalled_lookup)
    monkeypatch.setattr(page_fetch, "DNS_TIMEOUT_SECONDS", 0.01)
    with pytest.raises(TimeoutError, match="lookup timed out"):
        page_fetch._resolve_public_ip("slow.example", 443)


def test_dns_lookup_rejects_when_bounded_capacity_is_exhausted(monkeypatch):
    class NoCapacity:
        def acquire(self, blocking=False):
            return False

    monkeypatch.setattr(page_fetch, "_DNS_SLOTS", NoCapacity())
    with pytest.raises(TimeoutError, match="capacity"):
        page_fetch._resolve_public_ip("busy.example", 443)


def test_redirect_validates_each_destination(monkeypatch):
    seen=[]
    def resolve(host,port):
        seen.append(host)
        if host!="public.example":
            raise ValueError("private destination")
        return "93.184.216.34"
    monkeypatch.setattr(page_fetch,"_resolve_public_ip",resolve)
    def redirect(url):
        response=_FakeResponse(status=302)
        response.getheader=lambda header:url
        return _FakeConnection(response)
    connections=iter([redirect("/second"),_FakeConnection(_FakeResponse()),redirect("https://private.example/")])
    monkeypatch.setattr(page_fetch,"_PinnedHTTPSConnection",lambda *a:next(connections))
    assert page_fetch._extract_page("https://public.example/start")["url"]=="https://public.example/second"
    with pytest.raises(ValueError,match="private destination"):
        page_fetch._extract_page("https://public.example/start")
    assert seen==["public.example"]*3+["private.example"]
