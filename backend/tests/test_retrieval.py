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
