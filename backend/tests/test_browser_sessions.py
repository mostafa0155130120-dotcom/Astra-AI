from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app import main as main_module
from app.schemas import BrowserSessionCreate


class FakeBrowserSessionDb:
    def __init__(self, session=None, rows=None):
        self.session = session
        self.rows = rows or []
        self.added = None
        self.commits = 0

    def add(self, item):
        self.added = item

    async def commit(self):
        self.commits += 1

    async def refresh(self, item):
        if getattr(item, "id", None) is None:
            item.id = 41

    async def scalar(self, statement):
        return self.session

    async def scalars(self, statement):
        return self.rows


@pytest.mark.asyncio
async def test_browser_session_creation_saves_normalized_allowlist_without_starting_provider():
    db = FakeBrowserSessionDb()
    result = await main_module.create_browser_session(
        BrowserSessionCreate(allowed_domains=["Example.COM", "example.com"]),
        db,
        SimpleNamespace(id=7),
    )
    assert result["session_id"] == 41
    assert result["status"] == "provider_not_configured"
    assert result["allowed_domains"] == ["example.com"]
    assert result["can_execute"] is False
    assert db.added.user_id == 7
    assert db.commits == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("domain", [
    "https://example.com",
    "*.example.com",
    "example.com/path",
    "127.0.0.1",
    "example.com:444",
    "example.com?redirect=evil.test",
    "example.com@evil.test",
])
async def test_browser_session_rejects_unsafe_or_non_hostname_allowlist_entries(domain):
    db = FakeBrowserSessionDb()
    with pytest.raises(HTTPException) as error:
        await main_module.create_browser_session(
            BrowserSessionCreate(allowed_domains=[domain]),
            db,
            SimpleNamespace(id=7),
        )
    assert error.value.status_code == 422
    assert db.added is None


@pytest.mark.asyncio
async def test_browser_session_list_returns_only_rows_from_owner_scoped_query():
    row = SimpleNamespace(
        id=12,
        status="provider_not_configured",
        allowed_domains=["example.com"],
        created_at=datetime.now(timezone.utc),
        closed_at=None,
    )
    db = FakeBrowserSessionDb(rows=[row])
    result = await main_module.list_browser_sessions(db, SimpleNamespace(id=7))
    assert len(result) == 1
    assert result[0]["session_id"] == 12
    assert result[0]["can_execute"] is False


@pytest.mark.asyncio
async def test_browser_session_close_is_idempotent_for_own_session():
    row = SimpleNamespace(
        id=12, user_id=7, status="provider_not_configured", closed_at=None
    )
    db = FakeBrowserSessionDb(session=row)
    result = await main_module.close_browser_session(12, db, SimpleNamespace(id=7))
    assert result == {"session_id": 12, "status": "closed", "can_execute": False}
    assert row.status == "closed"
    assert row.closed_at is not None
    assert db.commits == 1

    result = await main_module.close_browser_session(12, db, SimpleNamespace(id=7))
    assert result["status"] == "closed"
    assert db.commits == 1


@pytest.mark.asyncio
async def test_browser_session_close_does_not_disclose_another_users_session():
    db = FakeBrowserSessionDb(session=None)
    with pytest.raises(HTTPException) as error:
        await main_module.close_browser_session(12, db, SimpleNamespace(id=99))
    assert error.value.status_code == 404

