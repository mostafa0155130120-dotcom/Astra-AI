import asyncio
from urllib.parse import urlparse

from ddgs import DDGS


MAX_RESULTS = 5
SEARCH_TIMEOUT_SECONDS = 10
_SEARCH_INTENT_TERMS = (
    "latest", "current", "today", "yesterday", "news", "search", "research",
    "weather", "price", "prices", "release", "recent", "this week", "this month",
    "ابحث", "دور على", "اخر", "آخر", "اليوم", "النهارده", "حاليا", "حاليًا",
    "اخبار", "أخبار", "مصادر", "بحث عن", "سعر", "اسعار", "أسعار", "طقس", "الطقس",
)


def should_search_web(query: str) -> bool:
    text = " ".join((query or "").lower().split())
    return any(term in text for term in _SEARCH_INTENT_TERMS)


def _normalize_result(item: dict) -> dict[str, str] | None:
    title = str(item.get("title") or "").strip()
    url = str(item.get("url") or item.get("href") or "").strip()
    snippet = str(item.get("snippet") or item.get("body") or "").strip()
    parsed = urlparse(url)
    if (not title or parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname
            or parsed.username is not None or parsed.password is not None):
        return None
    return {"title": title, "url": url, "snippet": snippet[:1200]}


def _search_sync(query: str) -> list[dict[str, str]]:
    results = DDGS(timeout=8).text(query, max_results=MAX_RESULTS, backend="auto")
    normalized = []
    for item in results or []:
        title = str(item.get("title") or "").strip()
        url = str(item.get("href") or "").strip()
        snippet = str(item.get("body") or "").strip()
        normalized_item = _normalize_result({"title": title, "url": url, "snippet": snippet})
        if normalized_item:
            normalized.append(normalized_item)
        if len(normalized) >= MAX_RESULTS:
            break
    return normalized


async def search_web(query: str) -> list[dict[str, str]]:
    """Run a small, keyless metasearch request without blocking the API event loop."""
    cleaned_query = " ".join((query or "").split())[:400]
    if not cleaned_query:
        return []
    try:
        raw_results = await asyncio.wait_for(
            asyncio.to_thread(_search_sync, cleaned_query),
            timeout=SEARCH_TIMEOUT_SECONDS,
        )
        normalized = []
        for item in raw_results or []:
            if not isinstance(item, dict):
                continue
            result = _normalize_result(item)
            if result:
                normalized.append(result)
            if len(normalized) >= MAX_RESULTS:
                break
        return normalized
    except Exception:
        return []
