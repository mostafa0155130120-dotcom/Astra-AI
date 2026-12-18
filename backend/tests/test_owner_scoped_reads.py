from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app import main as main_module


class RecordingDb:
    def __init__(self):
        self.statements = []

    async def scalars(self, statement):
        self.statements.append(statement)
        return []

    async def scalar(self, statement):
        self.statements.append(statement)
        return None

    async def execute(self, statement):
        self.statements.append(statement)
        return SimpleNamespace(all=lambda: [])


def assert_query_is_owner_scoped(statement, user_id):
    compiled = statement.compile()
    sql = str(compiled).lower()
    assert "user_id" in sql
    assert user_id in compiled.params.values()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("endpoint", "args"),
    [
        (main_module.list_documents, {"q": "", "file_type": None}),
        (main_module.list_memories, {}),
        (main_module.list_tasks, {}),
        (main_module.conversations, {"q": ""}),
        (main_module.list_browser_sessions, {}),
    ],
)
async def test_personal_collection_reads_are_scoped_to_authenticated_owner(endpoint, args):
    db = RecordingDb()
    owner = SimpleNamespace(id=37)

    await endpoint(db=db, user=owner, **args)

    assert len(db.statements) == 1
    assert_query_is_owner_scoped(db.statements[0], owner.id)


@pytest.mark.asyncio
async def test_document_content_search_scopes_both_chunks_and_parent_documents():
    db = RecordingDb()
    owner = SimpleNamespace(id=37)

    await main_module.search_document_content(q="invoice", db=db, user=owner)

    assert len(db.statements) == 1
    statement = db.statements[0]
    compiled = statement.compile()
    sql = str(compiled).lower()
    assert "document_chunks.user_id" in sql
    assert "user_documents.user_id" in sql
    assert list(compiled.params.values()).count(owner.id) >= 2


@pytest.mark.asyncio
async def test_conversation_messages_first_resolves_conversation_for_owner():
    db = RecordingDb()
    owner = SimpleNamespace(id=37)

    with pytest.raises(HTTPException) as error:
        await main_module.messages(conversation_id=902, db=db, user=owner)
    assert error.value.status_code == 404

    assert len(db.statements) == 1
    assert_query_is_owner_scoped(db.statements[0], owner.id)

