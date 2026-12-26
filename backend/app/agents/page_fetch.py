"""SSRF-conscious, read-only HTML/text page fetching for the Browser agent.

Every hop is validated and non-public destinations are refused. The reader pins
the TCP connection to an IP address that passed validation, rather than letting
the HTTP client resolve the hostname a second time.
"""
import asyncio
import http.client
import ipaddress
import queue
import socket
import ssl
import threading
import time
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit, urlunsplit


MAX_RESPONSE_BYTES = 512 * 1024
MAX_TEXT_CHARS = 20_000
FETCH_TIMEOUT_SECONDS = 12
CONNECT_TIMEOUT_SECONDS = 6
DNS_TIMEOUT_SECONDS = 3
MAX_CONCURRENT_DNS_LOOKUPS = 4
_DNS_SLOTS = threading.BoundedSemaphore(MAX_CONCURRENT_DNS_LOOKUPS)
_ALLOWED_SCHEMES = {"http": 80, "https": 443}
_BLOCKED_TAGS = {"script", "style", "noscript", "svg", "iframe", "form", "template"}


class _PageTextParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.title_parts = []
        self._blocked_stack = []
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        if tag in _BLOCKED_TAGS:
            self._blocked_stack.append(tag)
        if tag == "title":
            self._in_title = True

    def handle_endtag(self, tag):
        # Only a matching closing tag may end a blocked region. Malformed
        # markup therefore errs on the side of suppressing more content.
        if tag in _BLOCKED_TAGS and self._blocked_stack and self._blocked_stack[-1] == tag:
            self._blocked_stack.pop()
        if tag == "title":
            self._in_title = False
        if tag in {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "section"}:
            self.parts.append("\n")

    def handle_data(self, data):
        if self._blocked_stack:
            return
        value = data.strip()
        if not value:
            return
        if self._in_title:
            self.title_parts.append(value)
            return
        self.parts.append(value)


class _PinnedHTTPConnection(http.client.HTTPConnection):
    def __init__(self, host, port, pinned_ip, timeout):
        super().__init__(host=host, port=port, timeout=timeout)
        self._pinned_ip = pinned_ip

    def connect(self):
        self.sock = socket.create_connection(
            (self._pinned_ip, self.port), self.timeout, self.source_address
        )


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, host, port, pinned_ip, timeout):
        super().__init__(host=host, port=port, timeout=timeout, context=ssl.create_default_context())
        self._pinned_ip = pinned_ip

    def connect(self):
        raw_socket = socket.create_connection(
            (self._pinned_ip, self.port), self.timeout, self.source_address
        )
        try:
            self.sock = self._context.wrap_socket(raw_socket, server_hostname=self.host)
        except Exception:
            raw_socket.close()
            raise


def _resolve_public_ip(host: str, port: int) -> str:
    try:
        literal = ipaddress.ip_address(host)
        addresses = [literal]
    except ValueError:
        if not _DNS_SLOTS.acquire(blocking=False):
            raise TimeoutError("DNS lookup capacity is temporarily exhausted.")
        result_queue = queue.Queue(maxsize=1)

        def resolve():
            try:
                result_queue.put((socket.getaddrinfo(host, port, type=socket.SOCK_STREAM), None))
            except Exception as exc:
                result_queue.put((None, exc))
            finally:
                _DNS_SLOTS.release()

        # The OS resolver is blocking and cannot be cancelled reliably. Isolate
        # it in a daemon thread, bound the number of outstanding lookups, and
        # stop waiting after a strict deadline so stalled DNS cannot occupy an
        # agent worker or create unbounded resolver threads.
        threading.Thread(target=resolve, name="astra-page-dns", daemon=True).start()
        try:
            records, error = result_queue.get(timeout=DNS_TIMEOUT_SECONDS)
        except queue.Empty as exc:
            raise TimeoutError("The website hostname lookup timed out.") from exc
        if error is not None:
            if isinstance(error, OSError):
                raise ValueError("The website hostname could not be resolved.") from error
            raise ValueError("The website hostname could not be resolved.") from error
        addresses = []
        for record in records:
            try:
                addresses.append(ipaddress.ip_address(record[4][0].split("%", 1)[0]))
            except ValueError as exc:
                raise ValueError("The website returned an invalid network address.") from exc

    unique = list(dict.fromkeys(addresses))
    if not unique:
        raise ValueError("The website did not resolve to an address.")
    # Reject the entire DNS answer if any record is not globally routable.
    if any(not address.is_global or address.is_multicast or address.is_unspecified
           or address.is_loopback or address.is_link_local or address.is_private
           or address.is_reserved or getattr(address, "ipv4_mapped", None) is not None
           for address in unique):
        raise ValueError("Access to private or reserved network addresses is blocked.")
    return str(unique[0])


def _parse_and_pin(url: str):
    if not isinstance(url, str) or not url.strip() or any(ord(ch) < 32 for ch in url):
        raise ValueError("Please provide a valid public website URL.")
    try:
        parsed = urlsplit(url.strip())
        scheme = parsed.scheme.lower()
        if scheme not in _ALLOWED_SCHEMES:
            raise ValueError("Only HTTP and HTTPS website links are supported.")
        if parsed.username is not None or parsed.password is not None:
            raise ValueError("URLs containing login credentials are not supported.")
        host = parsed.hostname
        if not host:
            raise ValueError("The URL does not contain a valid hostname.")
        host = host.rstrip(".").encode("idna").decode("ascii").lower()
        port = parsed.port or _ALLOWED_SCHEMES[scheme]
    except (UnicodeError, ValueError) as exc:
        if isinstance(exc, ValueError) and str(exc).startswith(("Only ", "URLs ", "The URL")):
            raise
        raise ValueError("Please provide a valid public website URL.") from exc

    if port != _ALLOWED_SCHEMES[scheme]:
        raise ValueError("Only standard website ports 80 and 443 are supported.")
    pinned_ip = _resolve_public_ip(host, port)
    target = urlunsplit(("", "", parsed.path or "/", parsed.query, ""))
    return scheme, host, port, pinned_ip, target


def _abort_connection(connection):
    """Interrupt an in-flight socket operation from the deadline timer."""
    sock = getattr(connection, "sock", None)
    if sock is not None:
        try:
            sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            sock.close()
        except OSError:
            pass


def _extract_page(url: str) -> dict[str, str]:
    deadline = time.monotonic() + FETCH_TIMEOUT_SECONDS
    seen=set()
    for _ in range(4):
        if url in seen:
            break
        seen.add(url)
        result=_read_hop(url,deadline)
        if "redirect" not in result:
            return result
        destination=urljoin(url,result["redirect"])
        if urlsplit(url).scheme=="https" and urlsplit(destination).scheme!="https":
            raise ValueError("Unsafe redirect")
        url=destination
    raise ValueError("Too many redirects")


def _read_hop(url,deadline):
    connection = None
    timer = None
    try:
        scheme, host, port, pinned_ip, target = _parse_and_pin(url)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("The webpage fetch deadline expired.")
        connection_type = _PinnedHTTPSConnection if scheme == "https" else _PinnedHTTPConnection
        connection = connection_type(host, port, pinned_ip, min(CONNECT_TIMEOUT_SECONDS, remaining))
        # Per-operation socket timeouts alone permit slow-drip responses. This
        # timer enforces one absolute deadline and shuts down an active socket.
        timer = threading.Timer(remaining, _abort_connection, args=(connection,))
        timer.daemon = True
        timer.start()
        host_header = f"[{host}]" if ":" in host else host
        connection.request(
            "GET",
            target,
            headers={
                "Host": host_header if port == _ALLOWED_SCHEMES[scheme] else f"{host_header}:{port}",
                "User-Agent": "AstraAI-Reader/1.0",
                "Accept": "text/html,application/xhtml+xml,text/plain",
                "Accept-Encoding": "identity",
                "Connection": "close",
            },
        )
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("The webpage fetch deadline expired.")
        if getattr(connection, "sock", None) is not None:
            connection.sock.settimeout(remaining)
        response = connection.getresponse()
        if 300 <= response.status < 400:
            location=response.getheader("Location")
            if response.status in (301,302,303,307,308) and location and len(location)<4096:
                return {"redirect":location}
            raise ValueError("This page redirects without a usable destination.")
        if response.status < 200 or response.status >= 300:
            raise ValueError(f"The website returned HTTP {response.status}.")
        content_type = response.getheader("Content-Type", "").split(";", 1)[0].strip().lower()
        if content_type not in {"text/html", "application/xhtml+xml", "text/plain"}:
            raise ValueError("This link does not point to a readable HTML or text page.")
        content_length = response.getheader("Content-Length")
        if content_length:
            try:
                if int(content_length) > MAX_RESPONSE_BYTES:
                    raise ValueError("The webpage is larger than the allowed reading limit.")
            except ValueError as exc:
                if str(exc).startswith("The webpage"):
                    raise
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("The webpage fetch deadline expired.")
        if getattr(connection, "sock", None) is not None:
            connection.sock.settimeout(remaining)
        raw = response.read(MAX_RESPONSE_BYTES + 1)
        if len(raw) > MAX_RESPONSE_BYTES:
            raise ValueError("The webpage is larger than the allowed reading limit.")
        charset = response.headers.get_content_charset() or "utf-8"
        decoded = raw.decode(charset, errors="replace")
        if content_type == "text/plain":
            title = host
            text = decoded
        else:
            parser = _PageTextParser()
            parser.feed(decoded)
            title = " ".join(parser.title_parts).strip() or host
            text = " ".join(" ".join(parser.parts).split())
        text = text[:MAX_TEXT_CHARS].strip()
        if not text:
            raise ValueError("No readable text was found on this webpage.")
        return {"url": url, "title": title[:300], "text": text}
    finally:
        if timer is not None:
            timer.cancel()
        if connection is not None:
            connection.close()


async def fetch_webpage(url: str) -> dict[str, str] | None:
    """Fetch one public HTML/text page with strict time and response-size limits."""
    try:
        return await asyncio.wait_for(
            asyncio.to_thread(_extract_page, url),
            timeout=FETCH_TIMEOUT_SECONDS,
        )
    except asyncio.TimeoutError:
        return {"error": "The webpage took too long to respond."}
    except Exception:
        # Keep network details and internal destination information out of prompts.
        return {"error": "The webpage could not be safely fetched or was not readable."}
