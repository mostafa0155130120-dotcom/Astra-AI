from cryptography.fernet import Fernet

from app.core.config import settings
from app.integrations.gmail import _fernet, build_authorization_url


def test_gmail_authorization_url_uses_offline_read_only_consent(monkeypatch):
    monkeypatch.setattr(settings, "google_oauth_client_id", "test-client-id")
    monkeypatch.setattr(settings, "google_oauth_client_secret", "test-client-secret")
    monkeypatch.setattr(settings, "google_oauth_redirect_uri", "https://example.test/integrations/gmail/callback")
    url = build_authorization_url(42)

    assert url.startswith("https://accounts.google.com/o/oauth2/v2/auth?")
    assert "access_type=offline" in url
    assert "prompt=consent" in url
    assert "gmail.readonly" in url
    assert "gmail.send" not in url
    assert "gmail.modify" not in url


def test_gmail_refresh_token_encryption_round_trip(monkeypatch):
    key = Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "integration_encryption_key", key)

    encrypted = _fernet().encrypt(b"refresh-token")
    assert _fernet().decrypt(encrypted) == b"refresh-token"
    assert b"refresh-token" not in encrypted


from datetime import datetime, timedelta, timezone

from app.integrations.gmail import is_gmail_approval_expired


def test_gmail_approval_expires_after_thirty_minutes():
    now = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)
    assert not is_gmail_approval_expired(now - timedelta(minutes=29), now)
    assert is_gmail_approval_expired(now - timedelta(minutes=31), now)


def test_gmail_approval_expiry_treats_naive_database_timestamp_as_utc():
    now = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)
    created_at = (now - timedelta(minutes=31)).replace(tzinfo=None)
    assert is_gmail_approval_expired(created_at, now)


from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app import main as main_module
from app.schemas import GmailSendRequest


class FakeApprovalDb:
    def __init__(self, approval=None, connection=None):
        self.approval = approval
        self.connection = connection
        self.added = None
        self.commits = 0

    async def scalar(self, statement):
        return self.connection if self.connection is not None else self.approval

    def add(self, item):
        self.added = item

    async def commit(self):
        self.commits += 1

    async def flush(self):
        if self.added is not None and getattr(self.added, "id", None) is None:
            self.added.id = 91

    async def refresh(self, item):
        if getattr(item, "id", None) is None:
            item.id = 91


@pytest.mark.asyncio
async def test_gmail_draft_creation_stores_pending_approval_without_sending(monkeypatch):
    monkeypatch.setattr(main_module.settings, "gmail_send_enabled", True)
    db = FakeApprovalDb(connection=SimpleNamespace(email="owner@example.com"))
    user = SimpleNamespace(id=8)
    payload = GmailSendRequest(
        to=["recipient@example.com"], subject="Project update", body="The draft body."
    )

    result = await main_module.create_gmail_approval(payload, db, user)

    assert result["approval_id"] == 91
    assert result["status"] == "pending"
    assert db.added.action == "gmail.send"
    assert db.added.approved is None
    assert db.added.payload["to"] == ["recipient@example.com"]
    assert db.commits == 1


@pytest.mark.asyncio
async def test_gmail_approval_sends_once_and_rejects_replay(monkeypatch):
    monkeypatch.setattr(main_module.settings, "gmail_send_enabled", True)
    approval = SimpleNamespace(
        id=12,
        user_id=8,
        action="gmail.send",
        approved=None,
        created_at=datetime.now(timezone.utc),
        payload={"to": ["recipient@example.com"], "subject": "Hello", "body": "Draft"},
    )
    db = FakeApprovalDb(approval=approval)
    calls = []

    async def fake_send(user_id, to, subject, body, session):
        calls.append((user_id, to, subject, body))
        return {"sent": True, "message_id": "msg-123", "thread_id": "thread-123", "account": "owner@example.com"}

    monkeypatch.setattr(main_module, "send_gmail_message", fake_send)
    monkeypatch.setattr(main_module, "is_gmail_approval_expired", lambda created_at: False)

    result = await main_module.approve_gmail_send(12, db, SimpleNamespace(id=8))

    assert result["status"] == "sent"
    assert result["verified"] is True
    assert approval.action == "gmail.send.sent"
    assert approval.approved is True
    assert calls == [(8, ["recipient@example.com"], "Hello", "Draft")]
    with pytest.raises(HTTPException) as error:
        await main_module.approve_gmail_send(12, db, SimpleNamespace(id=8))
    assert error.value.status_code == 409
    assert len(calls) == 1


@pytest.mark.asyncio
async def test_ambiguous_gmail_send_failure_consumes_approval_to_prevent_duplicate():
    approval = SimpleNamespace(
        id=13,
        user_id=8,
        action="gmail.send",
        approved=None,
        created_at=datetime.now(timezone.utc),
        payload={"to": ["recipient@example.com"], "subject": "Hello", "body": "Draft"},
    )
    db = FakeApprovalDb(approval=approval)
    calls = 0

    async def failing_send(*args):
        nonlocal calls
        calls += 1
        raise RuntimeError("connection dropped after request")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(main_module.settings, "gmail_send_enabled", True)
    monkeypatch.setattr(main_module, "send_gmail_message", failing_send)
    monkeypatch.setattr(main_module, "is_gmail_approval_expired", lambda created_at: False)
    try:
        with pytest.raises(HTTPException) as error:
            await main_module.approve_gmail_send(13, db, SimpleNamespace(id=8))
        assert error.value.status_code == 502
        assert approval.action == "gmail.send.outcome_unknown"
        with pytest.raises(HTTPException) as replay_error:
            await main_module.approve_gmail_send(13, db, SimpleNamespace(id=8))
        assert replay_error.value.status_code == 409
        assert calls == 1
    finally:
        monkeypatch.undo()



@pytest.mark.asyncio
async def test_legacy_gmail_send_endpoint_cannot_bypass_approval():
    from fastapi import HTTPException
    from app.main import gmail_send
    from app.schemas import GmailSendRequest

    class FakeUser:
        id = 7

    payload = GmailSendRequest(
        to=["recipient@example.com"],
        subject="Test",
        body="This must not be sent directly.",
    )

    with pytest.raises(HTTPException) as error:
        await gmail_send(payload, db=None, user=FakeUser())

    assert error.value.status_code == 409
    assert "approval" in error.value.detail.lower()


@pytest.mark.asyncio
async def test_email_agent_creates_pending_approval_only_for_explicit_send_request(monkeypatch):
    from app import main as main_module

    monkeypatch.setattr(main_module.settings, "gmail_send_enabled", True)
    db = FakeApprovalDb(connection=SimpleNamespace(email="owner@example.com"))

    async def fake_generate_text(prompt):
        assert "Draft content" in prompt
        return '{"subject":"Project update","body":"Hello, here is the update."}'

    monkeypatch.setattr(main_module, "generate_text", fake_generate_text)
    result = await main_module.prepare_email_approval_from_agent(
        "Send an email to recipient@example.com about the project update",
        "Draft content",
        8,
        db,
    )

    assert result == {
        "approval_id": 91,
        "status": "pending",
        "to": ["recipient@example.com"],
        "subject": "Project update",
        "body": "Hello, here is the update.",
    }
    assert db.added.action == "gmail.send"
    assert db.added.approved is None


@pytest.mark.asyncio
async def test_email_agent_does_not_create_approval_without_explicit_send_intent():
    from app import main as main_module

    db = FakeApprovalDb(connection=SimpleNamespace(email="owner@example.com"))
    result = await main_module.prepare_email_approval_from_agent(
        "Write an email to recipient@example.com about the project",
        "Draft content",
        8,
        db,
    )

    assert result is None
    assert db.added is None


@pytest.mark.asyncio
async def test_email_agent_requires_explicit_recipient_before_creating_approval():
    from app import main as main_module

    db = FakeApprovalDb(connection=SimpleNamespace(email="owner@example.com"))
    result = await main_module.prepare_email_approval_from_agent(
        "Send an email about the project update", "Draft content", 8, db
    )

    assert result == {"status": "needs_recipient"}
    assert db.added is None



def test_gmail_search_query_defaults_to_recent_inbox_and_supports_unread_and_sent():
    from app.integrations.gmail import gmail_search_query

    assert gmail_search_query("اتشيك على الميل بتاعي") == "in:inbox newer_than:14d"
    assert gmail_search_query("show unread emails") == "in:inbox is:unread newer_than:30d"
    assert gmail_search_query("show sent emails") == "in:sent newer_than:30d"
    assert gmail_search_query("اقرا ايملات النهارده") == "in:inbox newer_than:1d"


def test_gmail_read_request_detection_supports_arabic_and_english():
    from app.integrations.gmail import is_gmail_read_request

    assert is_gmail_read_request("اتشيك للميل بتاعي")
    assert is_gmail_read_request("Check my inbox")
    assert is_gmail_read_request("اقرا ايملات النهارده")
    assert not is_gmail_read_request("Write an email to my professor")


def test_gmail_message_body_decoder_extracts_plain_text_and_ignores_attachments():
    import base64
    from app.integrations.gmail import _decode_gmail_body

    encoded = base64.urlsafe_b64encode("Hello from Gmail".encode()).decode().rstrip("=")
    payload = {
        "mimeType": "multipart/mixed",
        "parts": [
            {"mimeType": "text/plain", "body": {"data": encoded}},
            {"mimeType": "application/pdf", "filename": "private.pdf", "body": {"attachmentId": "att-1"}},
        ],
    }
    assert _decode_gmail_body(payload) == "Hello from Gmail"


@pytest.mark.asyncio
async def test_gmail_send_approval_is_disabled_by_default_in_read_only_phase():
    from app import main as main_module

    db = FakeApprovalDb(connection=SimpleNamespace(email="owner@example.com"))
    payload = GmailSendRequest(to=["recipient@example.com"], subject="Hello", body="Draft")
    with pytest.raises(HTTPException) as error:
        await main_module.create_gmail_approval(payload, db, SimpleNamespace(id=8))
    assert error.value.status_code == 403
    assert "read-only" in error.value.detail
    assert db.added is None



@pytest.mark.asyncio
async def test_gmail_access_refuses_connections_without_readonly_scope(monkeypatch):
    from app.integrations.gmail import _get_gmail_access_token, GMAIL_READ_SCOPE

    connection = SimpleNamespace(scopes="openid email https://www.googleapis.com/auth/gmail.send")
    with pytest.raises(HTTPException) as error:
        await _get_gmail_access_token(connection)
    assert error.value.status_code == 409
    assert GMAIL_READ_SCOPE in error.value.detail or "read-only" in error.value.detail


@pytest.mark.asyncio
async def test_gmail_search_endpoint_uses_authenticated_user_and_bounded_limit(monkeypatch):
    from app import main as main_module

    calls = []
    async def fake_search(user_id, query, db, max_results):
        calls.append((user_id, query, max_results))
        return {"account": "owner@example.com", "query": query, "messages": [], "result_count": 0}

    monkeypatch.setattr(main_module, "search_gmail_messages", fake_search)
    result = await main_module.gmail_search(q="from:alerts@example.com", limit=99, db=object(), user=SimpleNamespace(id=77))
    assert result["account"] == "owner@example.com"
    assert calls == [(77, "from:alerts@example.com", 20)]

