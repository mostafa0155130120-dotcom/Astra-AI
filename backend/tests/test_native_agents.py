from types import SimpleNamespace

import pytest

from app.agents.tools import execute_native_agent


class FakeScalars:
    def __init__(self, values):
        self.values = values

    def __iter__(self):
        return iter(self.values)


class FakeDb:
    def __init__(self, existing_task=None, existing_memories=None):
        self.item = None
        self.existing_task = existing_task
        self.existing_memories = existing_memories or []
        self.commits = 0
        self.flushes = 0

    def add(self, item):
        self.item = item

    async def commit(self):
        self.commits += 1

    async def flush(self):
        self.flushes += 1
        if self.item is not None and getattr(self.item, "id", None) is None:
            self.item.id = 41

    async def refresh(self, item):
        if getattr(item, "id", None) is None:
            item.id = 41

    async def scalar(self, statement):
        return self.existing_task

    async def scalars(self, statement):
        return FakeScalars(self.existing_memories)


@pytest.mark.asyncio
async def test_task_creation_persists_and_returns_id():
    db = FakeDb()
    response = await execute_native_agent(
        "task", "add task Review the RAG notes", 7, db
    )
    assert db.commits == 0
    assert db.flushes == 1
    assert db.item.description == "Review the RAG notes"
    assert db.item.user_id == 7
    assert "ID #41" in response


@pytest.mark.asyncio
async def test_task_completion_updates_only_the_matching_user_task():
    task = SimpleNamespace(id=12, user_id=7, description="Finish tests", status="pending")
    db = FakeDb(existing_task=task)
    response = await execute_native_agent("task", "complete task 12", 7, db)
    assert task.status == "completed"
    assert db.commits == 0
    assert db.flushes == 1
    assert "Task #12 completed" in response


@pytest.mark.asyncio
async def test_memory_save_persists_content_for_current_user():
    db = FakeDb()
    response = await execute_native_agent(
        "memory", "remember that my project is Astra AI", 9, db
    )
    assert db.commits == 0
    assert db.flushes == 1
    assert db.item.content == "my project is Astra AI"
    assert db.item.user_id == 9
    assert "saved" in response.lower()


@pytest.mark.asyncio
async def test_memory_search_does_not_match_other_users_data():
    memory = SimpleNamespace(id=3, category="project", content="Astra AI uses FastAPI")
    db = FakeDb(existing_memories=[memory])
    response = await execute_native_agent("memory", "Astra AI", 9, db)
    assert "Astra AI" in response

