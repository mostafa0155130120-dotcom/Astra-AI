from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from app import main as main_module


class FakeRows:
    def __init__(self, rows):
        self.rows = rows

    def all(self):
        return self.rows

    def __iter__(self):
        return iter(self.rows)


class FakeDocumentDb:
    def __init__(self, chunks=(), run=None, sources=()):
        self.chunks = list(chunks)
        self.run = run
        self.sources = list(sources)
        self.scalar_calls = 0
        self.scalars_calls = 0

    async def execute(self, statement):
        return FakeRows(self.chunks)

    async def scalar(self, statement):
        self.scalar_calls += 1
        return self.run

    async def scalars(self, statement):
        self.scalars_calls += 1
        return FakeRows(self.sources)


@pytest.mark.asyncio
async def test_retrieve_document_context_returns_grouped_source_metadata(monkeypatch):
    chunks = [
        (SimpleNamespace(id=11, document_id=7, page_number=2, content="First private excerpt"), "guide.pdf", "pdf"),
        (SimpleNamespace(id=12, document_id=7, page_number=3, content="Second private excerpt"), "guide.pdf", "pdf"),
        (SimpleNamespace(id=13, document_id=9, page_number=None, content="CSV row"), "metrics.csv", "csv"),
    ]
    monkeypatch.setattr(main_module, "rank_document_chunks", lambda items, query, **kwargs: items)
    context, sources = await main_module.retrieve_document_context(
        FakeDocumentDb(chunks=chunks), user_id=31, query="summarize"
    )

    assert "First private excerpt" in context
    assert "Second private excerpt" in context
    assert len(sources) == 2
    assert sources[0] == {
        "document_id": 7,
        "filename": "guide.pdf",
        "file_type": "pdf",
        "page_numbers": [2, 3],
        "chunk_count": 2,
    }
    assert sources[1]["filename"] == "metrics.csv"
    assert sources[1]["page_numbers"] == []
    assert sources[1]["chunk_count"] == 1
    assert "content" not in sources[0]


@pytest.mark.asyncio
async def test_retrieve_document_context_has_no_sources_when_no_chunks_match(monkeypatch):
    chunks = [
        (SimpleNamespace(id=21, document_id=7, page_number=1, content="irrelevant"), "guide.pdf", "pdf"),
    ]
    monkeypatch.setattr(main_module, "rank_document_chunks", lambda items, query, **kwargs: [])
    context, sources = await main_module.retrieve_document_context(
        FakeDocumentDb(chunks=chunks), user_id=31, query="unrelated"
    )
    assert context == ""
    assert sources == []


@pytest.mark.asyncio
async def test_document_source_history_is_owner_scoped_and_redacted():
    rows = [
        SimpleNamespace(
            document_id=7,
            filename="guide.pdf",
            file_type="pdf",
            page_numbers=[2, 3],
            chunk_count=2,
            retrieval_details=[{"chunk_id": 11, "retrieval_reason": "Matched 2 of 3 query terms"}],
            created_at="2026-12-13T12:00:00Z",
        )
    ]
    db = FakeDocumentDb(run=SimpleNamespace(id=55, user_id=31), sources=rows)
    result = await main_module.agent_run_document_sources(55, db, SimpleNamespace(id=31))

    assert result["run_id"] == 55
    assert result["document_sources"] == [{
        "document_id": 7,
        "filename": "guide.pdf",
        "file_type": "pdf",
        "page_numbers": [2, 3],
        "chunk_count": 2,
        "retrieval_details": [{"chunk_id": 11, "retrieval_reason": "Matched 2 of 3 query terms"}],
        "created_at": "2026-12-13T12:00:00Z",
    }]
    assert "content" not in result["document_sources"][0]


@pytest.mark.asyncio
async def test_document_source_history_hides_another_users_run():
    db = FakeDocumentDb(run=None)
    with pytest.raises(HTTPException) as error:
        await main_module.agent_run_document_sources(55, db, SimpleNamespace(id=99))
    assert error.value.status_code == 404
    assert db.scalars_calls == 0


@pytest.mark.asyncio
async def test_document_content_search_is_owner_scoped_and_returns_short_snippets():
    chunk = SimpleNamespace(
        id=88, document_id=7, page_number=4,
        content=("prefix " * 30) + "needle appears here" + (" suffix" * 30),
    )

    class SearchDb:
        statement = None

        async def execute(self, statement):
            self.statement = statement
            return FakeRows([(chunk, "guide.pdf", "pdf")])

    db = SearchDb()
    result = await main_module.search_document_content("needle", 500, db, SimpleNamespace(id=31))

    assert result["query"] == "needle"
    assert len(result["results"]) == 1
    assert result["results"][0]["document_id"] == 7
    assert result["results"][0]["filename"] == "guide.pdf"
    assert "needle" in result["results"][0]["snippet"]
    assert len(result["results"][0]["snippet"]) <= 222
    sql = str(db.statement)
    assert "document_chunks.user_id" in sql
    assert "user_documents.user_id" in sql
    assert "document_chunks.content" in sql
    assert db.statement._limit_clause.value == 50


@pytest.mark.asyncio
async def test_document_content_search_requires_two_characters_and_empty_query_is_safe():
    db = FakeDocumentDb()
    assert await main_module.search_document_content("  ", 50, db, SimpleNamespace(id=31)) == {
        "query": "", "results": []
    }
    with pytest.raises(HTTPException) as error:
        await main_module.search_document_content("x", 50, db, SimpleNamespace(id=31))
    assert error.value.status_code == 422
    assert db.scalar_calls == 0


@pytest.mark.asyncio
async def test_document_preview_is_owner_scoped_and_limits_chunk_content():
    document = SimpleNamespace(id=7, filename="guide.pdf", file_type="pdf")
    chunk = SimpleNamespace(id=91, page_number=2, content="private chunk text " * 100)

    class PreviewDb:
        async def scalar(self, statement):
            return document

        async def scalars(self, statement):
            self.statement = statement
            return FakeRows([chunk])

    db = PreviewDb()
    result = await main_module.preview_document_chunks(7, "", 0, 500, db, SimpleNamespace(id=31))
    assert result["filename"] == "guide.pdf"
    assert len(result["chunks"]) == 1
    assert len(result["chunks"][0]["content"]) == 1200
    assert result["limit"] == 100
    assert "document_chunks.user_id" in str(db.statement)


@pytest.mark.asyncio
async def test_document_preview_hides_another_users_document():
    class ForeignDocumentDb:
        async def scalar(self, statement):
            self.statement = statement
            return None

        async def scalars(self, statement):
            raise AssertionError("Chunks must not be queried for a foreign document")

    db = ForeignDocumentDb()
    with pytest.raises(HTTPException) as error:
        await main_module.preview_document_chunks(7, "", 0, 50, db, SimpleNamespace(id=99))
    assert error.value.status_code == 404
    assert "user_documents.user_id" in str(db.statement)



@pytest.mark.asyncio
async def test_retrieve_document_context_persists_explanations_without_chunk_text(monkeypatch):
    chunks = [
        (SimpleNamespace(id=11, document_id=7, page_number=2, content="Confidential source excerpt"), "guide.pdf", "pdf"),
    ]
    selected = [{
        "document_id": 7,
        "chunk_id": 11,
        "filename": "guide.pdf",
        "file_type": "pdf",
        "page_number": 2,
        "content": "Confidential source excerpt",
        "retrieval_score": 0.03,
        "rerank_score": 0.82,
        "retrieval_method": "hybrid_bm25_tfidf_rrf_rerank_mmr",
        "retrieval_reason": "Matched 3 of 4 query terms; reranked using BM25, TF-IDF, and query coverage.",
        "score_components": {"bm25": 0.8, "tfidf_cosine": 0.7, "query_term_coverage": 0.75, "exact_phrase_match": False},
    }]
    monkeypatch.setattr(main_module, "rank_document_chunks", lambda items, query, **kwargs: selected)

    class PersistDb(FakeDocumentDb):
        def __init__(self):
            super().__init__(chunks=chunks)
            self.added = []

        def add(self, row):
            self.added.append(row)

    db = PersistDb()
    context, sources = await main_module.retrieve_document_context(db, 31, "retrieval query", run_id=55)

    assert "Confidential source excerpt" in context
    assert sources[0]["retrieval_details"][0]["retrieval_reason"].startswith("Matched 3 of 4")
    assert len(db.added) == 1
    detail = db.added[0].retrieval_details[0]
    assert detail["chunk_id"] == 11
    assert detail["rerank_score"] == 0.82
    assert "content" not in detail
    assert "Confidential source excerpt" not in str(detail)


@pytest.mark.asyncio
async def test_retrieve_document_context_passes_saved_embeddings_and_structure_to_ranker(monkeypatch):
    chunk = SimpleNamespace(
        id=31,
        document_id=7,
        page_number=4,
        content="A document excerpt with no lexical overlap.",
        embedding=[1.0, 0.0],
        embedding_model="test-embedding-model",
        structure={"section": "Dense retrieval section"},
    )
    db = FakeDocumentDb(chunks=[(chunk, "guide.pdf", "pdf")])
    monkeypatch.setattr(main_module.settings, "embedding_model", "test-embedding-model")
    monkeypatch.setattr(main_module, "embed_texts", AsyncMock(return_value=[[1.0, 0.0]]))
    captured = {}

    def capture_ranker(items, query, **kwargs):
        captured["item"] = items[0]
        captured["kwargs"] = kwargs
        return items

    monkeypatch.setattr(main_module, "rank_document_chunks", capture_ranker)
    await main_module.retrieve_document_context(db, user_id=31, query="a semantically related question")

    assert captured["item"]["embedding"] == [1.0, 0.0]
    assert captured["item"]["embedding_model"] == "test-embedding-model"
    assert captured["item"]["structure"] == {"section": "Dense retrieval section"}
    assert captured["kwargs"]["query_embedding"] == [1.0, 0.0]
    assert captured["kwargs"]["embedding_model"] == "test-embedding-model"


@pytest.mark.asyncio
async def test_attached_document_falls_back_to_representative_chunks_without_keyword_match(monkeypatch):
    chunks = [
        (SimpleNamespace(id=41, document_id=7, page_number=1, content="First page content"), "guide.pdf", "pdf"),
        (SimpleNamespace(id=42, document_id=7, page_number=2, content="Second page content"), "guide.pdf", "pdf"),
    ]
    monkeypatch.setattr(main_module, "rank_document_chunks", lambda items, query, **kwargs: [])

    context, sources = await main_module.retrieve_document_context(
        FakeDocumentDb(chunks=chunks),
        user_id=31,
        query="please open and read this",
        document_ids=[7],
    )

    assert "First page content" in context
    assert "Second page content" in context
    assert len(sources) == 1
    assert sources[0]["filename"] == "guide.pdf"
    assert sources[0]["chunk_count"] == 2
    assert sources[0]["retrieval_details"][0]["retrieval_method"] == "attached_document_fallback"
