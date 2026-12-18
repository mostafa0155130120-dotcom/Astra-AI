from types import SimpleNamespace

import pytest

from app.agents.memory_context import retrieve_memory_context


class FakeMemoryDb:
    def __init__(self, memories):
        self.memories = memories
        self.statement = None

    async def scalars(self, statement):
        self.statement = statement
        compiled = statement.compile()
        user_id = next(
            value for key, value in compiled.params.items()
            if "user_id" in key
        )
        return [
            memory for memory in self.memories
            if memory.user_id == user_id
        ]


@pytest.mark.asyncio
async def test_memory_context_is_relevant_and_scoped_to_authenticated_user():
    db = FakeMemoryDb([
        SimpleNamespace(
            id=1,
            user_id=7,
            category="project",
            content="Astra AI backend uses FastAPI and LangGraph",
            created_at=None,
        ),
        SimpleNamespace(
            id=2,
            user_id=7,
            category="learning",
            content="I am studying German at A1 level",
            created_at=None,
        ),
        SimpleNamespace(
            id=3,
            user_id=8,
            category="project",
            content="Astra AI backend uses Django and Celery",
            created_at=None,
        ),
    ])

    context = await retrieve_memory_context(db, 7, "Help me update Astra AI backend")

    assert "[Memory #1 | project]" in context
    assert "FastAPI and LangGraph" in context
    assert "German" not in context
    assert "Django and Celery" not in context
    assert 7 in db.statement.compile().params.values()


@pytest.mark.asyncio
async def test_memory_context_returns_empty_when_no_relevant_memory_exists():
    db = FakeMemoryDb([
        SimpleNamespace(
            id=1,
            user_id=7,
            category="learning",
            content="I am studying German at A1 level",
            created_at=None,
        )
    ])

    assert await retrieve_memory_context(db, 7, "Explain database indexing") == ""


@pytest.mark.asyncio
async def test_memory_context_does_not_query_without_meaningful_terms():
    db = FakeMemoryDb([])
    assert await retrieve_memory_context(db, 7, "what is it") == ""
    assert db.statement is None

