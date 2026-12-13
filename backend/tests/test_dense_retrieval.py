from app.agents.retrieval import rank_document_chunks


def test_dense_retrieval_finds_semantic_candidate_without_lexical_overlap():
    chunks = [
        {
            "content": "The feline rested on the sofa.",
            "embedding": [0.99, 0.10, 0.0],
            "embedding_model": "gemini-embedding-001",
        },
        {
            "content": "A database query optimizer chooses an execution plan.",
            "embedding": [0.0, 0.1, 0.99],
            "embedding_model": "gemini-embedding-001",
        },
    ]
    results = rank_document_chunks(
        chunks,
        "domestic cat sleeping",
        query_embedding=[1.0, 0.0, 0.0],
        embedding_model="gemini-embedding-001",
        limit=1,
    )
    assert len(results) == 1
    assert "feline" in results[0]["content"]
    assert results[0]["retrieval_method"] == "dense_hybrid_gemini_bm25_tfidf_rrf_rerank_mmr"
    assert results[0]["score_components"]["dense_cosine"] > 0.9
    assert "dense semantic similarity contributed" in results[0]["retrieval_reason"]
    assert "embedding" not in results[0]


def test_dense_retrieval_ignores_vectors_from_a_different_model():
    chunks = [{
        "content": "A cat is a domestic animal.",
        "embedding": [1.0, 0.0, 0.0],
        "embedding_model": "another-model",
    }]
    results = rank_document_chunks(
        chunks,
        "cat domestic animal",
        query_embedding=[1.0, 0.0, 0.0],
        embedding_model="gemini-embedding-001",
    )
    assert results
    assert results[0]["retrieval_method"] == "hybrid_bm25_tfidf_rrf_rerank_mmr"
    assert results[0]["score_components"]["dense_cosine"] == 0.0


def test_dense_retrieval_rejects_invalid_vector_dimensions_and_non_finite_values():
    chunks = [
        {"content": "matching lexical content", "embedding": [1.0], "embedding_model": "gemini-embedding-001"},
        {"content": "matching lexical content", "embedding": [float("nan"), 0.0], "embedding_model": "gemini-embedding-001"},
    ]
    results = rank_document_chunks(
        chunks,
        "matching lexical content",
        query_embedding=[1.0, 0.0],
        embedding_model="gemini-embedding-001",
    )
    assert results
    assert all(item["retrieval_method"] == "hybrid_bm25_tfidf_rrf_rerank_mmr" for item in results)


from app.agents.retrieval import expand_parent_context


def test_parent_context_expands_only_within_same_document_and_section():
    chunks = [
        {"document_id": 1, "chunk_id": 10, "page_number": 1, "content": "opening context", "structure": {"kind": "paragraph", "section": "Intro"}},
        {"document_id": 1, "chunk_id": 11, "page_number": 1, "content": "matched evidence", "structure": {"kind": "paragraph", "section": "Intro"}},
        {"document_id": 1, "chunk_id": 12, "page_number": 2, "content": "supporting context", "structure": {"kind": "paragraph", "section": "Intro"}},
        {"document_id": 1, "chunk_id": 13, "page_number": 2, "content": "different section", "structure": {"kind": "paragraph", "section": "Results"}},
        {"document_id": 2, "chunk_id": 20, "page_number": 1, "content": "another user's document", "structure": {"kind": "paragraph", "section": "Intro"}},
    ]
    selected = [{"document_id": 1, "chunk_id": 11, "page_number": 1, "content": "matched evidence", "structure": {"kind": "paragraph", "section": "Intro"}}]
    expanded = expand_parent_context(chunks, selected, window=2)
    assert expanded[0]["content"] == "matched evidence"
    assert {part["chunk_id"] for part in expanded[0]["parent_context"]} == {10, 12}
    assert 20 not in expanded[0]["parent_chunk_ids"]
    assert expanded[0]["parent_page_numbers"] == [1, 2]


def test_parent_context_does_not_cross_unsectioned_page_boundaries_or_table_types():
    chunks = [
        {"document_id": 1, "chunk_id": 1, "page_number": 1, "content": "paragraph", "structure": {"kind": "paragraph", "section": None}},
        {"document_id": 1, "chunk_id": 2, "page_number": 2, "content": "other page", "structure": {"kind": "paragraph", "section": None}},
        {"document_id": 1, "chunk_id": 3, "page_number": 2, "content": "table row", "structure": {"kind": "table_row", "section": "Metrics"}},
    ]
    selected = [{"document_id": 1, "chunk_id": 2, "page_number": 2, "content": "other page", "structure": {"kind": "paragraph", "section": None}}]
    expanded = expand_parent_context(chunks, selected, window=2)
    assert expanded[0]["parent_context"] == []


def test_parent_context_respects_character_budget_and_preserves_child_evidence():
    chunks = [
        {"document_id": 1, "chunk_id": 1, "page_number": 1, "content": "x" * 100, "structure": {"kind": "paragraph", "section": "A"}},
        {"document_id": 1, "chunk_id": 2, "page_number": 1, "content": "matched", "structure": {"kind": "paragraph", "section": "A"}},
        {"document_id": 1, "chunk_id": 3, "page_number": 1, "content": "y" * 100, "structure": {"kind": "paragraph", "section": "A"}},
    ]
    selected = [{"document_id": 1, "chunk_id": 2, "page_number": 1, "content": "matched", "structure": {"kind": "paragraph", "section": "A"}}]
    expanded = expand_parent_context(chunks, selected, window=2, max_context_chars=80)
    assert expanded[0]["content"] == "matched"
    assert sum(len(part["content"]) for part in expanded[0]["parent_context"]) <= 80
