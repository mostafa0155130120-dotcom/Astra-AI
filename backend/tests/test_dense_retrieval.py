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
