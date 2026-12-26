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
    """Return readable tokens; keep original Arabic orthography for callers."""
    tokens = []
    for token in _TOKEN_PATTERN.findall(text or ""):
        value = token if any("\u0600" <= char <= "\u06FF" for char in token) else token.lower()
        if len(value) > 1 and value.lower() not in _STOP_WORDS:
            tokens.append(value)
    return tokens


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


def _cosine_dense(left, right) -> float | None:
    if not isinstance(left, (list, tuple)) or not isinstance(right, (list, tuple)):
        return None
    if not left or len(left) != len(right):
        return None
    try:
        a = [float(value) for value in left]
        b = [float(value) for value in right]
    except (TypeError, ValueError):
        return None
    if not all(math.isfinite(value) for value in a + b):
        return None
    norm_a = math.sqrt(sum(value * value for value in a))
    norm_b = math.sqrt(sum(value * value for value in b))
    if norm_a <= 0 or norm_b <= 0:
        return None
    return max(0.0, min(1.0, sum(x * y for x, y in zip(a, b)) / (norm_a * norm_b)))



def expand_parent_context(
    chunks: list[dict],
    selected: list[dict],
    window: int = 2,
    max_context_chars: int = 2600,
) -> list[dict]:
    """Attach nearby same-section chunks to each retrieved child without changing its evidence."""
    if not chunks or not selected or window <= 0:
        return [dict(item) for item in selected]

    positions = {
        (item.get("document_id"), item.get("chunk_id")): index
        for index, item in enumerate(chunks)
        if item.get("chunk_id") is not None
    }
    expanded = []
    for hit in selected:
        position = positions.get((hit.get("document_id"), hit.get("chunk_id")))
        if position is None:
            expanded.append(dict(hit))
            continue

        section = (hit.get("structure") or {}).get("section")
        kind = (hit.get("structure") or {}).get("kind")
        page = hit.get("page_number")
        parent_parts = []
        parent_ids = []
        parent_pages = []
        used_chars = 0

        for distance in range(1, window + 1):
            for candidate_index in (position - distance, position + distance):
                if candidate_index < 0 or candidate_index >= len(chunks):
                    continue
                candidate = chunks[candidate_index]
                candidate_structure = candidate.get("structure") or {}
                if candidate.get("document_id") != hit.get("document_id"):
                    continue
                if candidate_structure.get("section") != section:
                    continue
                if candidate_structure.get("kind") != kind:
                    continue
                if section is None and candidate.get("page_number") != page:
                    continue
                content = " ".join(str(candidate.get("content", "")).split())
                if not content or candidate.get("chunk_id") in parent_ids:
                    continue
                remaining = max_context_chars - used_chars
                if remaining <= 0:
                    break
                content = content[:remaining]
                parent_parts.append({
                    "chunk_id": candidate.get("chunk_id"),
                    "page_number": candidate.get("page_number"),
                    "content": content,
                })
                parent_ids.append(candidate.get("chunk_id"))
                if isinstance(candidate.get("page_number"), int):
                    parent_pages.append(candidate["page_number"])
                used_chars += len(content)
            if used_chars >= max_context_chars:
                break

        # Keep neighboring passages in document order, not distance-search order.
        parent_parts.sort(key=lambda item: positions.get((hit.get("document_id"), item["chunk_id"]), position))
        expanded.append({
            **hit,
            "parent_context": parent_parts,
            "parent_chunk_ids": parent_ids,
            "parent_page_numbers": sorted(set(parent_pages)),
        })
    return expanded


def rank_document_chunks(
    chunks: list[dict],
    query: str,
    limit: int = 6,
    include_all: bool = False,
    query_embedding: list[float] | None = None,
    embedding_model: str | None = None,
) -> list[dict]:
    """Fuse dense and lexical retrieval, then explain reranking and apply MMR diversity."""
    if not chunks or limit <= 0:
        return []
    if include_all:
        if len(chunks) <= limit:
            selected = chunks
        elif limit == 1:
            selected = [chunks[0]]
        else:
            indices = [round(index * (len(chunks) - 1) / (limit - 1)) for index in range(limit)]
            selected = [chunks[index] for index in indices]
        return [{key: value for key, value in item.items() if key not in {"embedding", "embedding_model"}} for item in selected]

    query_terms = [normalize_token(term) for term in tokenize(query)]
    compact_query = _compact_for_matching(query)
    compact_query_terms = [term for term in re.findall(r"[\w.]+", compact_query) if len(term) > 1]
    query_terms = list(dict.fromkeys(query_terms + compact_query_terms))
    if not query_terms and query_embedding is None:
        return []

    tokenized = []
    for item in chunks:
        content = str(item.get("content", "") or "")
        terms = [normalize_token(term) for term in tokenize(content)]
        compact_content = _compact_for_matching(content)
        terms.extend(term for term in query_terms if term and term in compact_content)
        tokenized.append(terms)
    bm25 = _bm25_scores(tokenized, query_terms) if query_terms else [0.0] * len(chunks)
    vectors = _tfidf_vectors(tokenized) if query_terms else [{} for _ in chunks]
    query_counts = Counter(query_terms)
    query_vector = {term: float(count) for term, count in query_counts.items()}
    query_norm = math.sqrt(sum(value * value for value in query_vector.values())) or 1.0
    query_vector = {term: value / query_norm for term, value in query_vector.items()}
    cosine_scores = [_cosine_sparse(query_vector, vector) for vector in vectors]

    dense_scores = []
    for item in chunks:
        stored = item.get("embedding")
        stored_model = item.get("embedding_model")
        if embedding_model and stored_model != embedding_model:
            dense_scores.append(None)
        else:
            dense_scores.append(_cosine_dense(query_embedding, stored) if query_embedding is not None else None)
    has_dense = any(score is not None for score in dense_scores)

    bm25_order = sorted(range(len(chunks)), key=lambda i: (-bm25[i], i))
    cosine_order = sorted(range(len(chunks)), key=lambda i: (-cosine_scores[i], i))
    dense_order = sorted(
        (i for i, score in enumerate(dense_scores) if score is not None and score > 0),
        key=lambda i: (-dense_scores[i], i),
    )
    bm25_rank = {index: rank + 1 for rank, index in enumerate(bm25_order) if bm25[index] > 0}
    cosine_rank = {index: rank + 1 for rank, index in enumerate(cosine_order) if cosine_scores[index] > 0}
    dense_rank = {index: rank + 1 for rank, index in enumerate(dense_order)}
    query_text = " ".join((query or "").lower().split())
    max_bm25 = max(bm25, default=0.0) or 1.0
    candidates = []
    for index, item in enumerate(chunks):
        rrf_score = (1 / (60 + bm25_rank[index]) if index in bm25_rank else 0.0)
        rrf_score += (1 / (60 + cosine_rank[index]) if index in cosine_rank else 0.0)
        rrf_score += (1 / (60 + dense_rank[index]) if index in dense_rank else 0.0)
        if rrf_score <= 0:
            continue

        content = " ".join((item.get("content", "") or "").lower().split())
        present_terms = set(query_terms) & set(tokenized[index])
        coverage = len(present_terms) / max(len(set(query_terms)), 1) if query_terms else 0.0
        phrase_match = bool(query_text and len(query_text) > 3 and query_text in content)
        bm25_normalized = bm25[index] / max_bm25
        cosine_normalized = max(0.0, min(1.0, cosine_scores[index]))
        dense_normalized = dense_scores[index] or 0.0
        if has_dense:
            rerank_score = (
                0.20 * bm25_normalized
                + 0.15 * cosine_normalized
                + 0.35 * dense_normalized
                + 0.20 * coverage
                + 0.10 * float(phrase_match)
            )
            method = "dense_hybrid_gemini_bm25_tfidf_rrf_rerank_mmr"
            explanation = "Gemini dense similarity, BM25, TF-IDF, and query coverage"
        else:
            rerank_score = (
                0.30 * bm25_normalized
                + 0.25 * cosine_normalized
                + 0.30 * coverage
                + 0.15 * float(phrase_match)
            )
            method = "hybrid_bm25_tfidf_rrf_rerank_mmr"
            explanation = "BM25, TF-IDF, and query coverage"

        candidates.append({
            **{key: value for key, value in item.items() if key not in {"embedding", "embedding_model"}},
            "_source_index": index,
            "retrieval_score": round(rrf_score, 6),
            "rerank_score": round(rerank_score, 6),
            "retrieval_method": method,
            "score_components": {
                "bm25": round(bm25_normalized, 4),
                "tfidf_cosine": round(cosine_normalized, 4),
                "dense_cosine": round(dense_normalized, 4),
                "query_term_coverage": round(coverage, 4),
                "exact_phrase_match": phrase_match,
            },
            "retrieval_reason": (
                f"Matched {len(present_terms)} of {len(set(query_terms))} query terms"
                + ("; exact phrase found" if phrase_match else "")
                + ("; dense semantic similarity contributed" if has_dense and dense_scores[index] is not None else "")
                + f"; reranked using {explanation}."
            ),
        })

    selected = []
    remaining = candidates[:]
    while remaining and len(selected) < limit:
        best_position = 0
        best_value = float("-inf")
        for position, candidate in enumerate(remaining):
            index = candidate["_source_index"]
            redundancy = max(
                (_jaccard(set(tokenized[index]), set(tokenized[chosen_index])) for _, chosen_index, _ in selected),
                default=0.0,
            )
            value = 0.82 * candidate["rerank_score"] - 0.18 * redundancy
            if value > best_value:
                best_value = value
                best_position = position
        candidate = remaining.pop(best_position)
        selected.append((candidate["rerank_score"], candidate["_source_index"], candidate))

    return [{key: value for key, value in item.items() if key != "_source_index"} for _, _, item in selected]
_TOKEN_PATTERN = re.compile(r"\w+", re.UNICODE)
_ARABIC_DIACRITICS = re.compile(r"[\u064B-\u065F\u0670\u0640]")
_OCR_DECIMAL = re.compile(r"(?<![\d.,])(?:\d[ \t]+){1,5}\d[ \t]*[.,][ \t]*\d(?:[ \t]+\d(?![\d.,])){0,5}(?:[ \t]*%)?(?![\d.,])")
_NUMERIC_PATTERN = re.compile(r"\d+(?:[.,]\d+)?%?")
_STOP_WORDS = {"the","a","an","and","or","to","of","in","on","for","is","are","was","were","be","with","by","from","as","at","it","this","that","what","which","who","how","when","where","why","please","me","my","في","من","على","عن","الى","إلى","ما","ماذا","كيف","هل","هو","هي","ده","دي","دا","اللي","مع","او","أو","و","يا","لو","كان","كانت"}
_NORMALIZED_STOP_WORDS = {"الي","علي","او","في","من","عن","ما","ماذا","كيف","هل","هو","هي","ده","دي","دا","اللي","مع","يا","لو","كان","كانت","هذا","هذه"}


def clean_extracted_text(text: str) -> str:
    """Repair common PDF extraction artifacts while preserving ordinary word boundaries."""
    value = str(text or "").replace("\u00a0", " ").replace("\u200b", "")
    value = _OCR_DECIMAL.sub(lambda match: re.sub(r"\s+", "", match.group(0)), value)
    value = re.sub(r"(?<=\d)\s+(?=%)", "", value)
    return re.sub(r"[ \t]+", " ", value).strip()


def normalize_arabic(text: str) -> str:
    cleaned = _ARABIC_DIACRITICS.sub("", text or "")
    return cleaned.replace("أ","ا").replace("إ","ا").replace("آ","ا").replace("ٱ","ا").replace("ى","ي").replace("ة","ه").replace("ؤ","و").replace("ئ","ي")


def normalize_token(token: str) -> str:
    normalized = normalize_arabic(token.lower())
    if len(normalized) >= 5 and normalized.startswith("ال"):
        normalized = normalized[2:]
    return normalized


def build_document_sources(selected_chunks: list[dict], max_snippet_chars: int = 240) -> list[dict]:
    sources = []
    for idx, item in enumerate(selected_chunks, start=1):
        raw_content = " ".join(clean_extracted_text(item.get("content") or "").split())
        snippet = raw_content[:max_snippet_chars] + ("…" if len(raw_content) > max_snippet_chars else "")
        filename = str(item.get("filename") or "document")
        page = item.get("page_number")
        label = f"{filename}, page {page}" if page else filename
        sources.append({"id":f"doc-{idx}","type":"document","title":label,"filename":filename,"file_type":str(item.get("file_type") or ""),"page_number":page,"snippet":snippet,"score":item.get("retrieval_score")})
    return sources


def _compact_for_matching(text: str) -> str:
    """Compact whitespace only for fallback matching against legacy character-spaced PDF text."""
    normalized = normalize_arabic(clean_extracted_text(text).lower())
    return re.sub(r"\s+", "", normalized)
