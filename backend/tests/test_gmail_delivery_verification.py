from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app import main as main_module


class FakeApprovalDb:
    def __init__(self, approval):
        self.approval = approval
        self.commits = 0

    async def scalar(self, statement):
        return self.approval

    async def commit(self):
        self.commits += 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "provider_result",
    [
        {"sent": False, "message_id": "provider-id"},
        {"sent": True, "message_id": None},
        {"sent": True},
        None,
    ],
)
async def test_gmail_unverifiable_provider_result_is_not_reported_as_sent(
    monkeypatch, provider_result
):
    approval = SimpleNamespace(
        id=41,
        user_id=8,
        action="gmail.send",
        approved=None,
        created_at=datetime.now(timezone.utc),
        payload={
            "to": ["recipient@example.com"],
            "subject": "Hello",
            "body": "Approved draft",
        },
    )
    db = FakeApprovalDb(approval)
    calls = 0

    async def fake_send(*args):
        nonlocal calls
        calls += 1
        return provider_result

    monkeypatch.setattr(main_module, "send_gmail_message", fake_send)
    monkeypatch.setattr(main_module, "is_gmail_approval_expired", lambda created_at: False)

    with pytest.raises(HTTPException) as error:
        await main_module.approve_gmail_send(41, db, SimpleNamespace(id=8))

    assert error.value.status_code == 502
    assert approval.action == "gmail.send.outcome_unknown"
    assert approval.approved is True
    assert calls == 1
    trace = approval.payload["execution_trace"]
    assert len(trace) == 1
    assert trace[0]["tool"] == "gmail.send"
    assert trace[0]["risk"] == "high"
    assert trace[0]["external_side_effect"] is True
    assert trace[0]["status"] == "outcome_unknown"
    assert trace[0]["verification"] == "unconfirmed"
    assert trace[0]["automatic_retry"] is False
    assert trace[0]["completed_at"]

    with pytest.raises(HTTPException) as replay_error:
        await main_module.approve_gmail_send(41, db, SimpleNamespace(id=8))

    assert replay_error.value.status_code == 409
    assert calls == 1


@pytest.mark.asyncio
async def test_gmail_verified_provider_result_records_message_id(monkeypatch):
    approval = SimpleNamespace(
        id=42,
        user_id=8,
        action="gmail.send",
        approved=None,
        created_at=datetime.now(timezone.utc),
        payload={
            "to": ["recipient@example.com"],
            "subject": "Hello",
            "body": "Approved draft",
        },
    )
    db = FakeApprovalDb(approval)

    async def fake_send(*args):
        return {
            "sent": True,
            "message_id": "provider-message-42",
            "thread_id": "thread-42",
            "account": "owner@example.com",
        }

    monkeypatch.setattr(main_module, "send_gmail_message", fake_send)
    monkeypatch.setattr(main_module, "is_gmail_approval_expired", lambda created_at: False)

    result = await main_module.approve_gmail_send(42, db, SimpleNamespace(id=8))

    assert result["status"] == "sent"
    assert result["verified"] is True
    assert result["verification"] == {
        "provider_sent": True,
        "message_id_present": True,
        "approval_consumed": True,
    }
    assert approval.action == "gmail.send.sent"
    assert approval.payload["delivery"]["message_id"] == "provider-message-42"
    trace = approval.payload["execution_trace"]
    assert len(trace) == 1
    assert trace[0]["status"] == "completed"
    assert trace[0]["verification"] == "verified"
    assert trace[0]["message_id"] == "provider-message-42"
    assert trace[0]["automatic_retry"] is False


@pytest.mark.asyncio
async def test_gmail_approval_status_exposes_redacted_execution_history():
    approval = SimpleNamespace(
        id=43,
        user_id=8,
        action="gmail.send.sent",
        approved=True,
        created_at=datetime.now(timezone.utc),
        payload={
            "to": ["recipient@example.com"],
            "subject": "Hello",
            "body": "Do not expose this private body",
            "delivery": {
                "message_id": "provider-message-43",
                "thread_id": "thread-43",
                "account": "owner@example.com",
            },
            "execution_trace": [{
                "tool": "gmail.send",
                "status": "completed",
                "verification": "verified",
            }],
        },
    )
    db = FakeApprovalDb(approval)

    result = await main_module.get_gmail_approval_status(43, db, SimpleNamespace(id=8))

    assert result["status"] == "sent"
    assert result["approved"] is True
    assert result["delivery"]["message_id"] == "provider-message-43"
    assert result["execution_trace"][0]["verification"] == "verified"
    assert "body" not in result


@pytest.mark.asyncio
async def test_gmail_approval_status_does_not_disclose_other_users_approval():
    class MissingApprovalDb:
        async def scalar(self, statement):
            return None

    with pytest.raises(HTTPException) as error:
        await main_module.get_gmail_approval_status(43, MissingApprovalDb(), SimpleNamespace(id=999))

    assert error.value.status_code == 404


@pytest.mark.asyncio
async def test_agent_run_failure_is_persisted_after_chat_transaction_rollback():
    from app.main import _mark_agent_run_failed

    failed_run = SimpleNamespace(
        id=91,
        user_id=8,
        status="running",
        output_text=None,
    )

    class FailureStateDb:
        def __init__(self):
            self.commits = 0
            self.statement = None

        async def scalar(self, statement):
            self.statement = statement
            return failed_run

        async def commit(self):
            self.commits += 1

    db = FailureStateDb()
    await _mark_agent_run_failed(db, 91, 8)

    assert failed_run.status == "failed"
    assert failed_run.output_text == "Agent execution failed. See server logs for diagnostics."
    assert db.commits == 1
    assert db.statement is not None


@pytest.mark.asyncio
async def test_agent_run_failure_persistence_is_safe_when_run_is_missing():
    from app.main import _mark_agent_run_failed

    class MissingRunDb:
        async def scalar(self, statement):
            return None

        async def commit(self):
            raise AssertionError("No row means no commit is required.")

    await _mark_agent_run_failed(MissingRunDb(), 999, 8)


def test_persist_tool_execution_logs_stores_only_allowlisted_metadata():
    from app.main import _persist_tool_execution_logs

    class CaptureDb:
        def __init__(self):
            self.rows = []

        def add(self, row):
            self.rows.append(row)

    db = CaptureDb()
    rows = _persist_tool_execution_logs(
        db,
        user_id=8,
        run_id=91,
        trace=[{
            "tool": "task.create",
            "operation": "create",
            "status": "completed",
            "verified": True,
            "attempts": "invalid",
            "result_count": 2,
            "description": "private task content",
            "body": "private email body",
            "access_token": "never-store-this",
        }],
    )

    assert len(rows) == 1
    assert db.rows == rows
    row = rows[0]
    assert row.user_id == 8
    assert row.agent_run_id == 91
    assert row.tool == "task.create"
    assert row.status == "completed"
    assert row.verified is True
    assert row.attempts == 1
    assert row.details == {"result_count": 2}
    assert "private task content" not in str(row.details)
    assert "never-store-this" not in str(row.details)


def test_persist_tool_execution_logs_skips_incomplete_trace_entries():
    from app.main import _persist_tool_execution_logs

    class CaptureDb:
        def __init__(self):
            self.rows = []

        def add(self, row):
            self.rows.append(row)

    db = CaptureDb()
    rows = _persist_tool_execution_logs(
        db, 8, 91, [{"tool": "task.create", "status": "completed"}]
    )
    assert rows == []
    assert db.rows == []


@pytest.mark.asyncio
async def test_tool_execution_history_is_scoped_to_the_authenticated_run_owner():
    from app.main import get_agent_tool_executions

    run = SimpleNamespace(id=91, user_id=8, status="completed")
    record = SimpleNamespace(
        id=4,
        tool="task.create",
        operation="create",
        status="completed",
        verified=True,
        attempts=1,
        details={"result_count": 1},
        created_at=datetime.now(timezone.utc),
    )

    class ScalarRows:
        def __iter__(self):
            return iter([record])

    class HistoryDb:
        async def scalar(self, statement):
            return run

        async def scalars(self, statement):
            return ScalarRows()

    result = await get_agent_tool_executions(91, HistoryDb(), SimpleNamespace(id=8))
    assert result["run_id"] == 91
    assert result["status"] == "completed"
    assert result["tool_executions"][0]["tool"] == "task.create"
    assert result["tool_executions"][0]["verified"] is True


@pytest.mark.asyncio
async def test_tool_execution_history_returns_not_found_for_another_users_run():
    from app.main import get_agent_tool_executions

    class MissingRunDb:
        async def scalar(self, statement):
            return None

        async def scalars(self, statement):
            raise AssertionError("Must not query logs for a run the user does not own.")

    with pytest.raises(HTTPException) as error:
        await get_agent_tool_executions(91, MissingRunDb(), SimpleNamespace(id=999))
    assert error.value.status_code == 404


@pytest.mark.asyncio
async def test_agent_run_failure_persists_safe_tool_trace_after_rollback():
    from app.main import _mark_agent_run_failed

    class CaptureDb:
        def __init__(self):
            self.added = []
            self.committed = False

        def add(self, row):
            self.added.append(row)

        async def scalar(self, statement):
            return SimpleNamespace(id=91, user_id=8, status="running", output_text=None)

        async def commit(self):
            self.committed = True

    db = CaptureDb()
    trace = [{
        "tool": "task.complete",
        "operation": "update",
        "status": "completed",
        "verified": True,
        "attempts": 1,
        "task_description": "private task details",
    }]
    await _mark_agent_run_failed(db, 91, 8, trace)

    assert db.committed is True
    assert len(db.added) == 1
    assert db.added[0].user_id == 8
    assert db.added[0].agent_run_id == 91
    assert db.added[0].status == "completed"
    assert db.added[0].details == {}


@pytest.mark.asyncio
async def test_conversation_agent_runs_returns_recent_redacted_runs_with_limit():
    from app.main import conversation_agent_runs

    conversation = SimpleNamespace(id=17, user_id=8)
    runs = [
        SimpleNamespace(id=92, agent="research", status="completed", created_at=datetime.now(timezone.utc)),
        SimpleNamespace(id=91, agent="coding", status="failed", created_at=datetime.now(timezone.utc)),
    ]

    class RunRows:
        def __iter__(self):
            return iter(runs)

    class ConversationRunsDb:
        def __init__(self):
            self.run_statement = None

        async def scalar(self, statement):
            return conversation

        async def scalars(self, statement):
            self.run_statement = statement
            return RunRows()

    db = ConversationRunsDb()
    result = await conversation_agent_runs(17, db, SimpleNamespace(id=8))

    assert [item["run_id"] for item in result] == [92, 91]
    assert result[0]["agent"] == "research"
    assert result[0]["status"] == "completed"
    assert all("input_text" not in item and "output_text" not in item for item in result)
    assert db.run_statement._limit_clause.value == 50
    statement = str(db.run_statement).lower()
    assert "order by" in statement
    assert "created_at desc" in statement
    assert "agent_runs.conversation_id" in statement
    assert "agent_runs.user_id" in statement


@pytest.mark.asyncio
async def test_conversation_agent_runs_returns_empty_list_when_no_runs_exist():
    from app.main import conversation_agent_runs

    class EmptyRows:
        def __iter__(self):
            return iter([])

    class EmptyRunsDb:
        async def scalar(self, statement):
            return SimpleNamespace(id=17, user_id=8)

        async def scalars(self, statement):
            return EmptyRows()

    result = await conversation_agent_runs(17, EmptyRunsDb(), SimpleNamespace(id=8))
    assert result == []


@pytest.mark.asyncio
async def test_conversation_agent_runs_hides_conversations_owned_by_other_users():
    from app.main import conversation_agent_runs

    class ForeignConversationDb:
        async def scalar(self, statement):
            return None

        async def scalars(self, statement):
            raise AssertionError("Must not query runs for a conversation the user does not own.")

    with pytest.raises(HTTPException) as error:
        await conversation_agent_runs(17, ForeignConversationDb(), SimpleNamespace(id=999))
    assert error.value.status_code == 404


def test_agent_run_conversation_link_migration_is_additive_and_idempotent():
    from sqlalchemy import create_engine, inspect, text
    from app.main import _ensure_agent_run_conversation_column

    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE conversations (id INTEGER PRIMARY KEY)"))
        connection.execute(text(
            "CREATE TABLE agent_runs (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL)"
        ))
        _ensure_agent_run_conversation_column(connection)
        _ensure_agent_run_conversation_column(connection)
        columns = {column["name"] for column in inspect(connection).get_columns("agent_runs")}
        indexes = {index["name"] for index in inspect(connection).get_indexes("agent_runs")}

    assert "conversation_id" in columns
    assert "ix_agent_runs_conversation_id" in indexes
    engine.dispose()


@pytest.mark.asyncio
async def test_conversation_list_is_owner_scoped_and_limited_to_recent_50():
    from app.main import conversations

    rows = [
        SimpleNamespace(id=31, title="Newest", created_at=datetime.now(timezone.utc)),
        SimpleNamespace(id=30, title="Previous", created_at=datetime.now(timezone.utc)),
    ]

    class ConversationRows:
        def __iter__(self):
            return iter(rows)

    class ConversationListDb:
        statement = None

        async def scalars(self, statement):
            self.statement = statement
            return ConversationRows()

    db = ConversationListDb()
    result = await conversations("", db, SimpleNamespace(id=8))

    assert [item["id"] for item in result] == [31, 30]
    assert result[0]["title"] == "Newest"
    assert db.statement._limit_clause.value == 50
    sql = str(db.statement)
    assert "conversations.user_id" in sql
    assert "conversations.created_at DESC" in sql
    assert "conversations.id DESC" in sql


@pytest.mark.asyncio
async def test_conversation_list_returns_empty_list_when_user_has_no_chats():
    from app.main import conversations

    class EmptyConversationRows:
        def __iter__(self):
            return iter([])

    class EmptyConversationListDb:
        async def scalars(self, statement):
            return EmptyConversationRows()

    assert await conversations("", EmptyConversationListDb(), SimpleNamespace(id=999)) == []


@pytest.mark.asyncio
async def test_conversation_search_filters_owned_titles_and_message_content():
    from app.main import conversations

    class SearchRows:
        def __iter__(self):
            return iter([SimpleNamespace(id=41, title="Research notes", created_at=datetime.now(timezone.utc))])

    class SearchDb:
        statement = None

        async def scalars(self, statement):
            self.statement = statement
            return SearchRows()

    db = SearchDb()
    result = await conversations("quantum", db, SimpleNamespace(id=8))
    sql = str(db.statement).lower()

    assert result[0]["id"] == 41
    assert "conversations.user_id" in sql
    assert "conversations.title" in sql
    assert "messages.content" in sql
    assert "like" in sql
    assert "messages.conversation_id" in sql
    assert db.statement._limit_clause.value == 50


@pytest.mark.asyncio
async def test_rename_conversation_trims_title_and_checks_owner():
    from app.main import rename_conversation

    conversation = SimpleNamespace(id=41, user_id=8, title="Old title")

    class RenameDb:
        committed = False

        async def scalar(self, statement):
            return conversation

        async def commit(self):
            self.committed = True

    db = RenameDb()
    result = await rename_conversation(41, "  Updated title  ", db, SimpleNamespace(id=8))
    assert result == {"id": 41, "title": "Updated title"}
    assert conversation.title == "Updated title"
    assert db.committed is True


@pytest.mark.asyncio
async def test_rename_conversation_rejects_blank_or_overlong_titles():
    from app.main import rename_conversation

    class UnusedDb:
        async def scalar(self, statement):
            raise AssertionError("Invalid title must be rejected before querying.")

    for title in ("   ", "x" * 201):
        with pytest.raises(HTTPException) as error:
            await rename_conversation(41, title, UnusedDb(), SimpleNamespace(id=8))
        assert error.value.status_code == 422


@pytest.mark.asyncio
async def test_rename_conversation_hides_other_users_conversations():
    from app.main import rename_conversation

    class ForeignDb:
        async def scalar(self, statement):
            return None

    with pytest.raises(HTTPException) as error:
        await rename_conversation(41, "Updated", ForeignDb(), SimpleNamespace(id=999))
    assert error.value.status_code == 404


@pytest.mark.asyncio
async def test_delete_conversation_deletes_only_owned_conversation():
    from app.main import delete_conversation

    conversation = SimpleNamespace(id=41, user_id=8)

    class DeleteDb:
        deleted = None
        committed = False

        async def scalar(self, statement):
            return conversation

        async def delete(self, item):
            self.deleted = item

        async def commit(self):
            self.committed = True

    db = DeleteDb()
    result = await delete_conversation(41, db, SimpleNamespace(id=8))
    assert result == {"deleted": True, "conversation_id": 41}
    assert db.deleted is conversation
    assert db.committed is True


@pytest.mark.asyncio
async def test_delete_conversation_hides_other_users_conversations():
    from app.main import delete_conversation

    class ForeignDb:
        async def scalar(self, statement):
            return None

        async def delete(self, item):
            raise AssertionError("Must not delete another user's conversation.")

    with pytest.raises(HTTPException) as error:
        await delete_conversation(41, ForeignDb(), SimpleNamespace(id=999))
    assert error.value.status_code == 404


class FakeRAGHistoryDb:
    def __init__(self, run=None, rows=None):
        self.run = run
        self.rows = rows or []
        self.added = []

    async def scalar(self, statement):
        return self.run

    async def scalars(self, statement):
        return self.rows

    def add(self, item):
        self.added.append(item)


def test_retrieve_document_context_persists_only_selected_document_provenance(monkeypatch):
    captured = []

    class FakeQueryResult:
        def all(self):
            return [
                (SimpleNamespace(id=101, page_number=3, content="selected passage"), 12, "report.pdf", "pdf"),
                (SimpleNamespace(id=102, page_number=3, content="another passage"), 12, "report.pdf", "pdf"),
            ]

    class FakeDb(FakeRAGHistoryDb):
        async def execute(self, statement):
            return FakeQueryResult()

        def add(self, item):
            captured.append(item)

    monkeypatch.setattr(main_module, "rank_document_chunks", lambda chunks, query, **kwargs: chunks[:2])

    import asyncio
    context, sources = asyncio.run(main_module.retrieve_document_context(FakeDb(), 8, "find it", run_id=55))

    assert "selected passage" in context
    assert sources[0]["filename"] == "report.pdf"
    assert sources[0]["chunk_count"] == 2
    assert len(captured) == 1
    assert captured[0].user_id == 8
    assert captured[0].agent_run_id == 55
    assert captured[0].document_id == 12
    assert captured[0].filename == "report.pdf"
    assert captured[0].chunks_used == 2
    assert captured[0].page_numbers == [3]
    assert not hasattr(captured[0], "content")


@pytest.mark.asyncio
async def test_agent_run_document_history_is_owner_scoped():
    row = SimpleNamespace(
        document_id=12, filename="report.pdf", file_type="pdf", chunks_used=2,
        page_numbers=[3], created_at=datetime.now(timezone.utc), user_id=8,
    )
    db = FakeRAGHistoryDb(run=SimpleNamespace(id=55), rows=[row])
    result = await main_module.get_agent_run_documents(55, db, SimpleNamespace(id=8))
    assert result["run_id"] == 55
    assert result["documents"][0]["filename"] == "report.pdf"
    assert result["documents"][0]["chunks_used"] == 2


@pytest.mark.asyncio
async def test_agent_run_document_history_hides_foreign_runs():
    db = FakeRAGHistoryDb(run=None, rows=[])
    with pytest.raises(HTTPException) as error:
        await main_module.get_agent_run_documents(55, db, SimpleNamespace(id=9))
    assert error.value.status_code == 404
    assert db.rows == []
