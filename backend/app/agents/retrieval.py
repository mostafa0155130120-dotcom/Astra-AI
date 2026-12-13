import math
import re
from collections import Counter

def build_contextual_query(current_query: str, history: list[dict[str, str]] | None) -> str:
    """Augment short follow-up retrieval queries with a few recent user turns."""
    current = " ".join((current_query or "").split())[:800]
    if not current:
        return ""
    prior = []
    for item in (history or [])[-8:]:
        if str(item.get("role", "")).lower() != "user":
            continue
        content = " ".join(str(item.get("content", "")).split())
        if content and content != current:
            prior.append(content[:400])
    return " ".join(prior[-3:] + [current])[-1800:]


_TOKEN_PATTERN = re.compile(r"\w+", re.UNICODE)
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


def _bm25_scores(tokenized: list[list[str]], query_terms: list[str]) -> list[float]:
    total = len(tokenized)
    document_frequency = Counter(term for terms in tokenized for term in set(terms))
    scores = []
    average_length = sum(map(len, tokenized)) / max(total, 1)
    for terms in tokenized:
        frequencies = Counter(terms)
        length_norm = 1.2 * (1 - 0.75 + 0.75 * len(terms) / max(average_length, 1))
        score = 0.0
        for term in set(query_terms):
            frequency = frequencies.get(term, 0)
            if frequency:
                df = document_frequency[term]
                inverse_frequency = math.log(1 + (total - df + 0.5) / (df + 0.5))
                score += inverse_frequency * (frequency * 2.2 / (frequency + length_norm))
        scores.append(score)
    return scores


def _tfidf_vectors(tokenized: list[list[str]]) -> list[dict[str, float]]:
    total = len(tokenized)
    document_frequency = Counter(term for terms in tokenized for term in set(terms))
    vectors = []
    for terms in tokenized:
        counts = Counter(terms)
        vector = {
            term: (1 + math.log(count)) * (math.log((total + 1) / (document_frequency[term] + 1)) + 1)
            for term, count in counts.items()
        }
        norm = math.sqrt(sum(value * value for value in vector.values())) or 1.0
        vectors.append({term: value / norm for term, value in vector.items()})
    return vectors


def _cosine_sparse(left: dict[str, float], right: dict[str, float]) -> float:
    if len(left) > len(right):
        left, right = right, left
    return sum(value * right.get(term, 0.0) for term, value in left.items())


def _jaccard(left: set[str], right: set[str]) -> float:
    union = left | right
    return len(left & right) / len(union) if union else 0.0


def rank_document_chunks(
    chunks: list[dict],
    query: str,
    limit: int = 6,
    include_all: bool = False,
) -> list[dict]:
    """Hybrid lexical retrieval with RRF candidate fusion, feature reranking, and MMR diversity."""
    if not chunks or limit <= 0:
        return []
    if include_all:
        return [
            {
                **item,
                "retrieval_score": 1.0,
                "rerank_score": 1.0,
                "retrieval_method": "full_document_summary",
                "retrieval_reason": "Included to preserve full-document summary coverage.",
                "score_components": {"coverage": 1.0, "phrase_match": 0.0},
            }
            for item in chunks[:limit]
        ]

    query_terms = tokenize(query)
    if not query_terms:
        return []

    tokenized = [tokenize(item.get("content", "")) for item in chunks]
    bm25 = _bm25_scores(tokenized, query_terms)
    vectors = _tfidf_vectors(tokenized)
    query_counts = Counter(query_terms)
    query_vector = {term: float(count) for term, count in query_counts.items()}
    query_norm = math.sqrt(sum(value * value for value in query_vector.values())) or 1.0
    query_vector = {term: value / query_norm for term, value in query_vector.items()}
    cosine_scores = [_cosine_sparse(query_vector, vector) for vector in vectors]

    bm25_order = sorted(range(len(chunks)), key=lambda i: (-bm25[i], i))
    cosine_order = sorted(range(len(chunks)), key=lambda i: (-cosine_scores[i], i))
    bm25_rank = {index: rank + 1 for rank, index in enumerate(bm25_order) if bm25[index] > 0}
    cosine_rank = {index: rank + 1 for rank, index in enumerate(cosine_order) if cosine_scores[index] > 0}

    query_text = " ".join((query or "").lower().split())
    candidates = []
    max_bm25 = max(bm25, default=0.0) or 1.0
    for index, item in enumerate(chunks):
        rrf_score = (1 / (60 + bm25_rank[index]) if index in bm25_rank else 0.0)
        rrf_score += (1 / (60 + cosine_rank[index]) if index in cosine_rank else 0.0)
        if rrf_score <= 0:
            continue

        content = " ".join((item.get("content", "") or "").lower().split())
        present_terms = set(query_terms) & set(tokenized[index])
        coverage = len(present_terms) / max(len(set(query_terms)), 1)
        phrase_match = bool(query_text and len(query_text) > 3 and query_text in content)
        bm25_normalized = bm25[index] / max_bm25
        cosine_normalized = max(0.0, min(1.0, cosine_scores[index]))
        # A lightweight second-stage reranker combines lexical relevance, term coverage,
        # and exact-phrase evidence. It deliberately does not claim semantic embedding search.
        rerank_score = (
            0.30 * bm25_normalized
            + 0.25 * cosine_normalized
            + 0.30 * coverage
            + 0.15 * float(phrase_match)
        )
        candidates.append({
            **item,
            "retrieval_score": round(rrf_score, 6),
            "rerank_score": round(rerank_score, 6),
            "retrieval_method": "hybrid_bm25_tfidf_rrf_rerank_mmr",
            "score_components": {
                "bm25": round(bm25_normalized, 4),
                "tfidf_cosine": round(cosine_normalized, 4),
                "query_term_coverage": round(coverage, 4),
                "exact_phrase_match": phrase_match,
            },
            "retrieval_reason": (
                f"Matched {len(present_terms)} of {len(set(query_terms))} query terms"
                + ("; exact phrase found" if phrase_match else "")
                + "; reranked using BM25, TF-IDF, and query coverage."
            ),
        })

    # Maximal Marginal Relevance discourages returning near-duplicate chunks.
    selected = []
    remaining = candidates[:]
    while remaining and len(selected) < limit:
        best_position = 0
        best_value = float("-inf")
        for position, candidate in enumerate(remaining):
            index = chunks.index(next(
                original for original in chunks
                if original is candidate or (
                    original.get("document_id") == candidate.get("document_id")
                    and original.get("chunk_id") == candidate.get("chunk_id")
                    and original.get("content") == candidate.get("content")
                )
            ))
            redundancy = max(
                (
                    _jaccard(set(tokenized[index]), set(tokenized[chosen_index]))
                    for _, chosen_index, _ in selected
                ),
                default=0.0,
            )
            value = 0.82 * candidate["rerank_score"] - 0.18 * redundancy
            if value > best_value:
                best_value = value
                best_position = position
        candidate = remaining.pop(best_position)
        original_index = next(
            i for i, original in enumerate(chunks)
            if original.get("document_id") == candidate.get("document_id")
            and original.get("chunk_id") == candidate.get("chunk_id")
            and original.get("content") == candidate.get("content")
        )
        selected.append((candidate["rerank_score"], original_index, candidate))

    return [item for _, _, item in selected]
