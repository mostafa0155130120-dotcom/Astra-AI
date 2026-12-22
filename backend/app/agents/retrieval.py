import math
import re
from collections import Counter

_TOKEN_PATTERN = re.compile(r"\w+", re.UNICODE)
_ARABIC_DIACRITICS = re.compile(r"[\u064B-\u065F\u0670\u0640]")
_STOP_WORDS = {
    "the", "a", "an", "and", "or", "to", "of", "in", "on", "for", "is", "are",
    "was", "were", "be", "with", "by", "from", "as", "at", "it", "this", "that",
    "what", "which", "who", "how", "when", "where", "why", "please", "me", "my",
    "في", "من", "على", "عن", "الى", "إلى", "ما", "ماذا", "كيف", "هل", "هو", "هي",
    "ده", "دي", "دا", "اللي", "مع", "او", "أو", "و", "يا", "لو", "كان", "كانت",
}
_NORMALIZED_STOP_WORDS = {
    "الي", "علي", "او", "في", "من", "عن", "ما", "ماذا", "كيف", "هل", "هو", "هي",
    "ده", "دي", "دا", "اللي", "مع", "يا", "لو", "كان", "كانت", "هذا", "هذه",
}


def normalize_arabic(text: str) -> str:
    """Normalize common Arabic orthographic variants for better lexical recall."""
    cleaned = _ARABIC_DIACRITICS.sub("", text or "")
    return (
        cleaned.replace("أ", "ا")
        .replace("إ", "ا")
        .replace("آ", "ا")
        .replace("ٱ", "ا")
        .replace("ى", "ي")
        .replace("ة", "ه")
        .replace("ؤ", "و")
        .replace("ئ", "ي")
    )


def normalize_token(token: str) -> str:
    """Normalize a single token for BM25 matching, including light Arabic 'ال' stripping."""
    normalized = normalize_arabic(token.lower())
    if len(normalized) >= 5 and normalized.startswith("ال"):
        normalized = normalized[2:]
    return normalized


def tokenize(text: str) -> list[str]:
    return [
        token.lower()
        for token in _TOKEN_PATTERN.findall(text or "")
        if len(token) > 1 and token.lower() not in _STOP_WORDS
    ]


def _match_tokens(text: str) -> list[str]:
    tokens = []
    for raw in _TOKEN_PATTERN.findall(text or ""):
        lowered = raw.lower()
        if len(lowered) <= 1 or lowered in _STOP_WORDS:
            continue
        norm = normalize_token(lowered)
        if len(norm) <= 1 or norm in _NORMALIZED_STOP_WORDS:
            continue
        tokens.append(norm)
    return tokens


def rank_document_chunks(
    chunks: list[dict],
    query: str,
    limit: int = 6,
    include_all: bool = False,
) -> list[dict]:
    """Rank user-owned chunks with BM25 scoring and Arabic orthographic normalization."""
    if not chunks or limit <= 0:
        return []

    if include_all:
        return chunks[:limit]

    query_terms = set(_match_tokens(query))
    if not query_terms:
        return []

    tokenized = [_match_tokens(item.get("content", "")) for item in chunks]
    doc_lengths = [len(terms) for terms in tokenized]
    avgdl = (sum(doc_lengths) / len(doc_lengths)) if doc_lengths else 1.0
    avgdl = max(avgdl, 1.0)

    document_frequency = Counter(
        term for terms in tokenized for term in set(terms)
    )
    total_documents = len(chunks)
    norm_query = normalize_arabic(query.strip().lower())
    k1 = 1.5
    b = 0.75
    ranked = []

    for index, (item, terms, doc_len) in enumerate(zip(chunks, tokenized, doc_lengths)):
        frequencies = Counter(terms)
        score = 0.0
        for term in query_terms:
            frequency = frequencies.get(term, 0)
            if not frequency:
                continue
            df = document_frequency[term]
            inverse_frequency = math.log(
                1 + (total_documents - df + 0.5) / (df + 0.5)
            )
            denominator = frequency + k1 * (1 - b + b * (doc_len / avgdl))
            score += inverse_frequency * (frequency * (k1 + 1) / denominator)

        content_norm = normalize_arabic(item.get("content", "").lower())
        if len(norm_query) > 3 and norm_query in content_norm:
            score += 2.0

        if score > 0:
            ranked.append((score, index, item))

    ranked.sort(key=lambda result: (-result[0], result[1]))
    seen_fingerprints: set[str] = set()
    results = []
    for score, _, item in ranked:
        fingerprint = " ".join(normalize_arabic(item.get("content", "")).lower().split())[:200]
        if fingerprint in seen_fingerprints:
            continue
        seen_fingerprints.add(fingerprint)
        results.append({**item, "retrieval_score": round(score, 4)})
        if len(results) >= limit:
            break
    return results


def build_document_sources(selected_chunks: list[dict], max_snippet_chars: int = 240) -> list[dict]:
    """Convert ranked document chunks into structured source entries for UI citations."""
    sources = []
    for idx, item in enumerate(selected_chunks, start=1):
        raw_content = " ".join(str(item.get("content") or "").split())
        snippet = raw_content[:max_snippet_chars] + ("…" if len(raw_content) > max_snippet_chars else "")
        filename = str(item.get("filename") or "document")
        page = item.get("page_number")
        label = f"{filename}, page {page}" if page else filename
        sources.append({
            "id": f"doc-{idx}",
            "type": "document",
            "title": label,
            "filename": filename,
            "file_type": str(item.get("file_type") or ""),
            "page_number": page,
            "snippet": snippet,
            "score": item.get("retrieval_score"),
        })
    return sources
