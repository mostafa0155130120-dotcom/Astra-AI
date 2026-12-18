from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from cryptography.fernet import Fernet

from app.agents import browser_context_login_api as login_api
from app.models import BrowserContextLoginLease, BrowserContextRecord


class FakeDb:
    def __init__(self, values):
        self.values = list(values)
        self.added = []
        self.commits = 0

    async def scalar(self, statement):
        return self.values.pop(0)

    def add(self, item):
        self.added.append(item)

    async def commit(self):
        self.commits += 1


@pytest.mark.asyncio
async def test_manual_login_returns_live_view_but_never_remote_session_id(monkeypatch):
    key = Fernet.generate_key().decode()
    monkeypatch.setattr(login_api.settings, "integration_encryption_key", key)
    monkeypatch.setattr(login_api, "_require_provider", lambda: None)
    record = BrowserContextRecord(
        id=31, user_id=7, hostname="example.com",
        encrypted_context_id=Fernet(key.encode()).encrypt(b"remote-context-id").decode(),
        status="ready",
    )

    class FakeProvider:
        async def create_manual_login_session(self, context_id, hostname):
            assert context_id == "remote-context-id"
            assert hostname == "example.com"
            return "remote-session-secret"

        async def get_live_view_url(self, session_id):
            assert session_id == "remote-session-secret"
            return "https://debug.browserbase.com/session/short-lived"

        async def release_session(self, session_id):
            raise AssertionError("A newly created session must not be released.")

    monkeypatch.setattr(login_api, "_provider", lambda: FakeProvider())
    db = FakeDb([record, None])
    result = await login_api.start_manual_login_session(31, db, SimpleNamespace(id=7))

    assert result["status"] == "authenticating"
    assert result["live_view_url"].startswith("https://debug.browserbase.com/")
    assert "remote-session-secret" not in repr(result)
    assert record.status == "authenticating"
    lease = db.added[0]
    assert isinstance(lease, BrowserContextLoginLease)
    assert "remote-session-secret" not in lease.encrypted_session_id
    assert Fernet(key.encode()).decrypt(lease.encrypted_session_id.encode()).decode() == "remote-session-secret"


@pytest.mark.asyncio
async def test_finish_login_releases_session_and_enforces_sync_cooldown(monkeypatch):
    key = Fernet.generate_key().decode()
    monkeypatch.setattr(login_api.settings, "integration_encryption_key", key)
    monkeypatch.setattr(login_api, "_require_provider", lambda: None)
    record = BrowserContextRecord(
        id=31, user_id=7, hostname="example.com",
        encrypted_context_id="unused", status="authenticating",
    )
    lease = BrowserContextLoginLease(
        context_id=31,
        encrypted_session_id=Fernet(key.encode()).encrypt(b"remote-session-secret").decode(),
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=1),
    )
    captured = {}

    class FakeProvider:
        async def release_session(self, session_id):
            captured["released"] = session_id

    monkeypatch.setattr(login_api, "_provider", lambda: FakeProvider())
    result = await login_api.finish_manual_login_session(31, FakeDb([record, lease]), SimpleNamespace(id=7))

    assert captured["released"] == "remote-session-secret"
    assert result["status"] == "syncing"
    assert record.status == "syncing"
    assert lease.encrypted_session_id is None
    assert lease.sync_available_at > datetime.now(timezone.utc)


@pytest.mark.asyncio
async def test_manual_login_hides_contexts_owned_by_other_users():
    record = BrowserContextRecord(id=31, user_id=8, hostname="example.com", encrypted_context_id="x", status="ready")
    db = FakeDb([None])
    with pytest.raises(HTTPException) as error:
        await login_api.start_manual_login_session(31, db, SimpleNamespace(id=7))
    assert error.value.status_code == 404
    assert db.commits == 0

