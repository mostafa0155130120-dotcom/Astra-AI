from app.agents.retrieval import rank_document_chunks, tokenize


def test_hybrid_retrieval_returns_relevant_chunks_with_method_metadata():
    chunks = [
        {"content": "Python list comprehensions create lists from iterables."},
        {"content": "SQL joins combine rows from related database tables."},
        {"content": "A Python dictionary stores key value pairs."},
    ]

    results = rank_document_chunks(chunks, "Python dictionaries and key value pairs", limit=2)

    assert results
    assert "dictionary" in results[0]["content"].lower()
    assert results[0]["retrieval_method"] == "hybrid_bm25_tfidf_rrf_rerank_mmr"
    assert results[0]["rerank_score"] > 0
    assert results[0]["retrieval_reason"]
    assert results[0]["retrieval_score"] > 0


def test_hybrid_retrieval_mmr_reduces_near_duplicate_results():
    chunks = [
        {"content": "Python dictionaries store key value pairs for fast lookup."},
        {"content": "Python dictionaries store key value pairs and support lookup."},
        {"content": "A relational database uses tables, rows, and SQL joins."},
    ]

    results = rank_document_chunks(chunks, "Python dictionary key value lookup", limit=2)

    assert len(results) == 2
    assert results[0]["content"] != results[1]["content"]


def test_hybrid_retrieval_handles_empty_and_stopword_queries():
    assert rank_document_chunks([], "python") == []
    assert rank_document_chunks([{"content": "some content"}], "the and in") == []
    assert tokenize("Python AND SQL") == ["python", "sql"]


def test_include_all_preserves_order_for_summary_requests():
    chunks = [{"content": "first"}, {"content": "second"}]
    assert rank_document_chunks(chunks, "summary", limit=2, include_all=True) == chunks


def test_contextual_query_uses_recent_user_turns_for_followups():
    from app.agents.retrieval import build_contextual_query

    query = build_contextual_query(
        "What are its disadvantages?",
        [
            {"role": "user", "content": "Explain retrieval augmented generation."},
            {"role": "assistant", "content": "RAG combines retrieval and generation."},
            {"role": "user", "content": "How does hybrid retrieval work?"},
        ],
    )
    assert "Explain retrieval augmented generation" in query
    assert "How does hybrid retrieval work" in query
    assert query.endswith("What are its disadvantages?")


def test_contextual_query_ignores_assistant_turns_and_bounds_input():
    from app.agents.retrieval import build_contextual_query

    query = build_contextual_query(
        "follow up",
        [{"role": "assistant", "content": "do not include this"}],
    )
    assert query == "follow up"
    assert len(build_contextual_query("x" * 2000, [])) <= 1800

