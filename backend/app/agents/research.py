import asyncio
from urllib.parse import urlparse

from ddgs import DDGS


MAX_RESULTS = 5
SEARCH_TIMEOUT_SECONDS = 10


def _search_sync(query: str) -> list[dict[str, str]]:
    results = DDGS(timeout=8).text(query, max_results=MAX_RESULTS, backend="auto")
    normalized = []
    for item in results or []:
        title = str(item.get("title") or "").strip()
        url = str(item.get("href") or "").strip()
        snippet = str(item.get("body") or "").strip()
        parsed = urlparse(url)
        if not title or parsed.scheme not in {"http", "https"} or not parsed.netloc:
            continue
        normalized.append({"title": title, "url": url, "snippet": snippet[:1200]})
        if len(normalized) >= MAX_RESULTS:
            break
    return normalized


async def search_web(query: str) -> list[dict[str, str]]:
    """Run a small, keyless metasearch request without blocking the API event loop."""
    cleaned_query = " ".join((query or "").split())[:400]
    if not cleaned_query:
        return []
    try:
        return await asyncio.wait_for(
            asyncio.to_thread(_search_sync, cleaned_query),
            timeout=SEARCH_TIMEOUT_SECONDS,
        )
    except Exception:
        return []
