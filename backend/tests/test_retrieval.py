from app.agents.retrieval import rank_document_chunks, tokenize


def test_tokenize_removes_common_words_and_keeps_arabic():
    assert tokenize("What is RAG في أسترا؟") == ["rag", "أسترا"]


def test_rank_document_chunks_prefers_matching_content():
    chunks = [
        {"filename": "a.txt", "content": "A short note about cooking."},
        {"filename": "b.txt", "content": "RAG retrieval uses embeddings and ranking."},
        {"filename": "c.txt", "content": "A guide to RAG retrieval and citations."},
    ]
    ranked = rank_document_chunks(chunks, "RAG retrieval citations", limit=2)
    assert [item["filename"] for item in ranked] == ["c.txt", "b.txt"]
    assert ranked[0]["retrieval_score"] > 0


def test_rank_document_chunks_does_not_fall_back_to_unrelated_chunks():
    chunks = [{"content": "The document is about gardening."}]
    assert rank_document_chunks(chunks, "quantum chromodynamics") == []


def test_summary_mode_preserves_document_order():
    chunks = [{"content": "first"}, {"content": "second"}]
    assert rank_document_chunks(chunks, "anything", limit=2, include_all=True) == chunks



def test_hybrid_reranker_explains_term_coverage_and_phrase_matches():
    chunks = [
        {"filename": "partial.txt", "content": "RAG uses retrieval methods."},
        {"filename": "exact.txt", "content": "RAG retrieval improves citations and retrieval quality."},
        {"filename": "unrelated.txt", "content": "Gardening and plant care."},
    ]
    ranked = rank_document_chunks(chunks, "RAG retrieval improves citations", limit=2)

    assert ranked[0]["filename"] == "exact.txt"
    assert ranked[0]["retrieval_method"] == "hybrid_bm25_tfidf_rrf_rerank_mmr"
    assert ranked[0]["rerank_score"] > 0
    assert ranked[0]["score_components"]["query_term_coverage"] >= 0.75
    assert "Matched" in ranked[0]["retrieval_reason"]
    assert "reranked" in ranked[0]["retrieval_reason"]


def test_hybrid_reranker_returns_no_reason_for_unmatched_chunks():
    chunks = [{"filename": "garden.txt", "content": "flowers and trees"}]
    assert rank_document_chunks(chunks, "quantum chromodynamics") == []


def test_reranker_preserves_source_metadata_and_does_not_mutate_input():
    chunk = {
        "document_id": 5,
        "chunk_id": 17,
        "filename": "guide.pdf",
        "page_number": 3,
        "content": "Astra RAG retrieval uses BM25 and TF-IDF.",
    }
    ranked = rank_document_chunks([chunk], "Astra RAG retrieval", limit=1)
    assert ranked[0]["document_id"] == 5
    assert ranked[0]["chunk_id"] == 17
    assert ranked[0]["page_number"] == 3
    assert "_source_index" not in ranked[0]
    assert "retrieval_reason" not in chunk

