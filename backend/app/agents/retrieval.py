import math
import re
from collections import Counter

_TOKEN_PATTERN = re.compile(r"[\\w\\u0600-\\u06FF]+", re.UNICODE)
_STOP_WORDS = {
    "the", "a", "an", "and", "or", "to", "of", "in", "on", "for", "is", "are",
    "was", "were", "be", "with", "by", "from", "as", "at", "it", "this", "that",
    "what", "which", "who", "how", "when", "where", "why", "please", "me", "my",
    "في", "من", "على", "عن", "الى", "إلى", "ما", "ماذا", "كيف", "هل", "هو", "هي",
    "ده", "دي", "دا", "اللي", "مع", "او", "أو", "و", "يا", "لو", "كان", "كانت",
}


def tokenize(text: str) -> list[str]:
    return [
        token.lower()
        for token in _TOKEN_PATTERN.findall(text or "")
        if len(token) > 1 and token.lower() not in _STOP_WORDS
    ]


def rank_document_chunks(
    chunks: list[dict],
    query: str,
    limit: int = 6,
    include_all: bool = False,
) -> list[dict]:
    """Rank user-owned chunks with a small BM25-style lexical scorer."""
    if not chunks or limit <= 0:
        return []

    if include_all:
        return chunks[:limit]

    query_terms = set(tokenize(query))
    if not query_terms:
        return []

    tokenized = [tokenize(item.get("content", "")) for item in chunks]
    document_frequency = Counter(
        term for terms in tokenized for term in set(terms)
    )
    total_documents = len(chunks)
    ranked = []

    for index, (item, terms) in enumerate(zip(chunks, tokenized)):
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
            score += inverse_frequency * (
                frequency * 2.2 / (frequency + 1.2)
            )
        content = item.get("content", "").lower()
        if query.strip().lower() in content and len(query.strip()) > 3:
            score += 2.0
        if score > 0:
            ranked.append((score, index, item))

    ranked.sort(key=lambda result: (-result[0], result[1]))
    return [
        {**item, "retrieval_score": round(score, 4)}
        for score, _, item in ranked[:limit]
    ]
