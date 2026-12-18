from types import SimpleNamespace

import pytest

from app.agents.tools import execute_native_agent


class FakeScalars:
    def __init__(self, values):
        self.values = values

    def __iter__(self):
        return iter(self.values)


class FakeDb:
    def __init__(self, item=None):
        self.item = item
        self.deleted = None
        self.commits = 0
        self.flushes = 0

    async def scalar(self, statement):
        return None if self.deleted is not None else self.item

    async def delete(self, item):
        self.deleted = item

    async def scalars(self, statement):
        return FakeScalars([])

    async def commit(self):
        self.commits += 1

    async def flush(self):
        self.flushes += 1


@pytest.mark.asyncio
async def test_task_agent_deletes_task_by_id():
    task = SimpleNamespace(id=12, user_id=5, description="Old task")
    db = FakeDb(item=task)
    response = await execute_native_agent("task", "delete task 12", 5, db)
    assert db.deleted is task
    assert db.commits == 0
    assert db.flushes == 1
    assert "deleted" in response.lower()


@pytest.mark.asyncio
async def test_memory_agent_deletes_memory_by_id():
    memory = SimpleNamespace(id=7, user_id=5, content="Old note")
    db = FakeDb(item=memory)
    response = await execute_native_agent("memory", "delete memory 7", 5, db)
    assert db.deleted is memory
    assert db.commits == 0
    assert db.flushes == 1
    assert "deleted" in response.lower()


@pytest.mark.asyncio
@pytest.mark.parametrize("message", ["Should I delete task 12?", "Please do not delete task 12"])
async def test_task_delete_is_not_triggered_by_questions_or_negations(message):
    task = SimpleNamespace(id=12, user_id=5, description="Keep this task")
    db = FakeDb(item=task)
    response = await execute_native_agent("task", message, 5, db)
    assert db.deleted is None
    assert db.flushes == 0
    assert response is None


@pytest.mark.asyncio
@pytest.mark.parametrize("message", ["Should I forget memory 7?", "Please do not delete memory 7"])
async def test_memory_delete_is_not_triggered_by_questions_or_negations(message):
    memory = SimpleNamespace(id=7, user_id=5, content="Keep this note")
    db = FakeDb(item=memory)
    await execute_native_agent("memory", message, 5, db)
    assert db.deleted is None
    assert db.flushes == 0


@pytest.mark.asyncio
async def test_task_delete_does_not_claim_success_when_id_is_missing():
    db = FakeDb(item=None)
    response = await execute_native_agent("task", "delete task 999", 5, db)
    assert db.deleted is None
    assert db.commits == 0
    assert "could not find" in response.lower()

@pytest.mark.asyncio
async def test_task_planning_falls_through_to_the_task_llm_agent():
    db = FakeDb()
    response = await execute_native_agent(
        "task",
        "Plan a weekly study schedule for AI and German",
        5,
        db,
    )
    assert response is None
    assert db.commits == 0

@pytest.mark.asyncio
@pytest.mark.parametrize(
    "message",
    [
        "Please do not add task Keep this item",
        "I don't want to create task Keep this item",
        "Should I add task Keep this item?",
        "Can you explain how to create task reminders?",
    ],
)
async def test_task_creation_requires_a_direct_imperative_command(message):
    db = FakeDb()
    response = await execute_native_agent("task", message, 5, db)
    assert response is None
    assert db.item is None
    assert db.flushes == 0


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "message",
    [
        "Please don't remember that my password is secret",
        "Should I remember that my project is Astra?",
        "Do not save memory about this",
    ],
)
async def test_memory_save_requires_a_direct_imperative_command(message):
    db = FakeDb()
    response = await execute_native_agent("memory", message, 5, db)
    assert response is not None
    assert db.item is None
    assert db.flushes == 0


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "message",
    [
        "Should I complete task 12?",
        "Please do not complete task 12",
        "Can you explain how to complete task 12?",
    ],
)
async def test_task_completion_requires_a_direct_imperative_command(message):
    task = SimpleNamespace(id=12, user_id=5, description="Keep this task", status="pending")
    db = FakeDb(item=task)
    response = await execute_native_agent("task", message, 5, db)
    assert task.status == "pending"
    assert db.flushes == 0
    assert response is None


