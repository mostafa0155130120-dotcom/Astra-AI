from types import SimpleNamespace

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
