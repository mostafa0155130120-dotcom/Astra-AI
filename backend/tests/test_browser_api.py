from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.agents import browser_api
from app.agents.browser_approval import browser_action_digest
from app.agents.browser_automation import BrowserAction, BrowserActionKind
from app.agents.browserbase_provider import (
    BrowserbaseActionReceipt,
    BrowserbaseRunReceipt,
)


class FakeDb:
    def __init__(self, scalar_values=None):
        self.scalar_values = list(scalar_values or [])
        self.added = None
        self.commits = 0

    def add(self, item):
        self.added = item

    async def scalar(self, statement):
        return self.scalar_values.pop(0)

    async def commit(self):
        self.commits += 1

    async def refresh(self, item):
        item.id = 91


def test_browser_action_digest_is_keyed_and_changes_with_exact_action():
    action = BrowserAction(BrowserActionKind.FILL, selector="#password", value="secret")
    digest = browser_action_digest(action, b"strong-test-signing-key-32-bytes!!")
    assert digest != browser_action_digest(
        BrowserAction(BrowserActionKind.FILL, selector="#password", value="other"),
        b"strong-test-signing-key-32-bytes!!",
    )
    assert digest != browser_action_digest(action, b"different-test-signing-key-32bytes")


@pytest.mark.asyncio
async def test_browser_approval_persists_digest_not_sensitive_input():
    session = SimpleNamespace(
        id=23, status="ready", allowed_domains=["example.com"], user_id=5
    )
    db = FakeDb([session])
    payload = browser_api.BrowserApprovalCreate(
        session_id=23,
        action=browser_api.BrowserActionPayload(
            kind="fill", selector="#password", value="secret-value"
        ),
    )
    result = await browser_api.create_browser_approval(payload, db, SimpleNamespace(id=5))

    assert result["status"] == "pending"
    assert db.added.action == "browser.action"
    assert "secret-value" not in repr(db.added.payload)
    assert db.added.payload["session_id"] == 23
    assert len(db.added.payload["action_digest"]) == 64


@pytest.mark.asyncio
async def test_browser_approval_rejects_action_changed_after_request():
    key = browser_api.settings.secret_key.encode("utf-8")
    original = BrowserAction(BrowserActionKind.FILL, selector="#email", value="a@example.com")
    approval = SimpleNamespace(
        id=91,
        action="browser.action",
        approved=None,
        payload={
            "session_id": 23,
            "action_digest": browser_action_digest(original, key),
        },
        created_at=datetime.now(timezone.utc),
    )
    session = SimpleNamespace(
        id=23, status="ready", allowed_domains=["example.com"], user_id=5
    )
    db = FakeDb([approval, session])
    changed = browser_api.BrowserApprovalDecision(
        action=browser_api.BrowserActionPayload(
            kind="fill", selector="#email", value="other@example.com"
        )
    )
    with pytest.raises(HTTPException) as error:
        await browser_api.approve_browser_action(91, changed, db, SimpleNamespace(id=5))
    assert error.value.status_code == 409
    assert approval.approved is None
    assert db.commits == 0


@pytest.mark.asyncio
async def test_browser_run_consumes_exact_approval_before_provider_dispatch(monkeypatch):
    monkeypatch.setattr(browser_api, "_require_provider", lambda: None)
    session = SimpleNamespace(
        id=23, status="ready", allowed_domains=["example.com"], user_id=5
    )
    action = BrowserAction(BrowserActionKind.CLICK, selector="#continue")
    approval = SimpleNamespace(
        id=91,
        action="browser.action",
        approved=True,
        payload={
            "session_id": 23,
            "action_digest": browser_action_digest(
                action, browser_api.settings.secret_key.encode("utf-8")
            ),
        },
        created_at=datetime.now(timezone.utc),
    )
    # The third scalar lookup is the saved Browserbase Context lookup.
    db = FakeDb([session, approval, None])
    captured = {}

    class FakeProvider:
        def __init__(self, api_key, project_id):
            captured["configured"] = bool(api_key and project_id)

        async def run_actions(self, user_id, allowed_domains, actions, *, approved_action_indexes, cookie_policy, context_id=None, persist_context=False):
            captured["context_id"] = context_id
            captured["persist_context"] = persist_context
            captured["user_id"] = user_id
            captured["approved_indexes"] = approved_action_indexes
            captured["cookie_policy"] = cookie_policy
            return BrowserbaseRunReceipt(
                provider="browserbase",
                provider_session_id="remote-1",
                status="completed",
                actions=(
                    BrowserbaseActionReceipt(
                        action_id="a1",
                        kind="click",
                        status="completed",
                        verified=False,
                        origin="https://example.com",
                        title="Example",
                        snapshot=None,
                        completed_at=datetime.now(timezone.utc).isoformat(),
                        note="Action dispatched; outcome not independently verified.",
                    ),
                ),
                note="ephemeral",
            )

    monkeypatch.setattr(browser_api, "BrowserbaseProvider", FakeProvider)
    payload = browser_api.BrowserRunRequest(
        session_id=23,
        actions=[browser_api.BrowserActionPayload(kind="click", selector="#continue")],
        approvals=[browser_api.BrowserApprovalBinding(action_index=0, approval_id=91)],
    )
    result = await browser_api.run_browser_actions(payload, db, SimpleNamespace(id=5))

    assert result["status"] == "completed"
    assert approval.action == "browser.action.consumed"
    assert approval.approved is False
    assert db.commits == 1
    assert captured["approved_indexes"] == {0}
    assert captured["user_id"] == "5"
    assert captured["cookie_policy"] == "reject_optional"
    assert captured["context_id"] is None
    assert captured["persist_context"] is False

@pytest.mark.asyncio
async def test_browser_approval_can_be_rejected_without_running_provider():
    approval = SimpleNamespace(
        id=91,
        action="browser.action",
        approved=None,
        payload={"session_id": 23, "action_digest": "opaque"},
        created_at=datetime.now(timezone.utc),
    )
    db = FakeDb([approval])
    result = await browser_api.reject_browser_action(91, db, SimpleNamespace(id=5))
    assert result["status"] == "rejected"
    assert approval.approved is False
    assert approval.action == "browser.action.rejected"
    assert db.commits == 1

@pytest.mark.asyncio
async def test_browser_planner_returns_validated_review_only_plan(monkeypatch):
    monkeypatch.setattr(browser_api.settings, "google_api_key", "test-key")
    async def fake_generate_text(prompt):
        assert "example.com" in prompt
        return '{"explanation":"Open the approved site and inspect it.","actions":[{"kind":"navigate","url":"https://example.com"},{"kind":"snapshot"},{"kind":"click","selector":"#continue"}]}'
    monkeypatch.setattr(browser_api, "generate_text", fake_generate_text)
    session = SimpleNamespace(id=23, status="ready", allowed_domains=["example.com"], user_id=5)
    result = await browser_api.create_browser_action_plan(
        browser_api.BrowserPlanRequest(session_id=23, instruction="Open example.com and read the page"),
        FakeDb([session]),
        SimpleNamespace(id=5),
    )
    assert result["auto_execution"] is False
    assert result["actions"] == [
        {"kind":"navigate","url":"https://example.com"},
        {"kind":"snapshot"},
        {"kind":"click","selector":"#continue"},
    ]
    assert result["requires_approval_indexes"] == [2]


@pytest.mark.asyncio
async def test_browser_planner_rejects_actions_outside_user_allowlist(monkeypatch):
    monkeypatch.setattr(browser_api.settings, "google_api_key", "test-key")
    async def fake_generate_text(prompt):
        return '{"explanation":"unsafe","actions":[{"kind":"navigate","url":"https://evil.example"}]}'
    monkeypatch.setattr(browser_api, "generate_text", fake_generate_text)
    session = SimpleNamespace(id=23, status="ready", allowed_domains=["example.com"], user_id=5)
    with pytest.raises(HTTPException) as exc:
        await browser_api.create_browser_action_plan(
            browser_api.BrowserPlanRequest(session_id=23, instruction="Open the site"),
            FakeDb([session]),
            SimpleNamespace(id=5),
        )
    assert exc.value.status_code == 422


@pytest.mark.asyncio
async def test_browser_planner_requires_server_side_ai_provider(monkeypatch):
    monkeypatch.setattr(browser_api.settings, "google_api_key", None)
    session = SimpleNamespace(id=23, status="ready", allowed_domains=["example.com"], user_id=5)
    with pytest.raises(HTTPException) as exc:
        await browser_api.create_browser_action_plan(
            browser_api.BrowserPlanRequest(session_id=23, instruction="Open the site"),
            FakeDb([session]),
            SimpleNamespace(id=5),
        )
    assert exc.value.status_code == 503


@pytest.mark.asyncio
async def test_browser_context_is_owner_scoped_and_encrypted(monkeypatch):
    from cryptography.fernet import Fernet
    from app.models import BrowserContextRecord

    session = SimpleNamespace(id=44, status="ready", allowed_domains=["example.com"], user_id=5)
    db = FakeDb([session, None])
    encryption_key = Fernet.generate_key().decode()
    monkeypatch.setattr(browser_api.settings, "integration_encryption_key", encryption_key)
    monkeypatch.setattr(browser_api, "_require_provider", lambda: None)

    class FakeProvider:
        async def create_context(self, name):
            assert name == "astra-user-5-example.com"
            return "remote-context-secret"

    monkeypatch.setattr(browser_api, "_browserbase_provider", lambda: FakeProvider())
    result = await browser_api.create_browser_context(
        browser_api.BrowserContextCreate(session_id=44), db, SimpleNamespace(id=5)
    )

    assert result["context_id"] == 91
    assert result["hostname"] == "example.com"
    assert isinstance(db.added, BrowserContextRecord)
    assert db.added.user_id == 5
    assert db.added.status == "ready"
    assert "remote-context-secret" not in db.added.encrypted_context_id
    assert Fernet(encryption_key.encode()).decrypt(
        db.added.encrypted_context_id.encode()
    ).decode() == "remote-context-secret"


@pytest.mark.asyncio
async def test_browser_context_requires_exactly_one_approved_hostname():
    session = SimpleNamespace(id=44, status="ready", allowed_domains=["example.com", "other.com"], user_id=5)
    db = FakeDb([session])
    with pytest.raises(HTTPException) as error:
        await browser_api.create_browser_context(
            browser_api.BrowserContextCreate(session_id=44), db, SimpleNamespace(id=5)
        )
    assert error.value.status_code == 422
    assert db.commits == 0


@pytest.mark.asyncio
async def test_browser_context_decrypt_failure_fails_closed(monkeypatch):
    from app.models import BrowserContextRecord

    record = BrowserContextRecord(
        user_id=5,
        hostname="example.com",
        encrypted_context_id="not-a-valid-fernet-token",
        status="ready",
    )
    monkeypatch.setattr(
        browser_api.settings,
        "integration_encryption_key",
        "MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=",
    )
    with pytest.raises(HTTPException) as error:
        browser_api._decrypt_context_id(record)
    assert error.value.status_code == 503


@pytest.mark.asyncio
async def test_browser_run_reuses_owner_context_read_only_and_releases_lock(monkeypatch):
    monkeypatch.setattr(browser_api, "_require_provider", lambda: None)
    session = SimpleNamespace(
        id=23, status="ready", allowed_domains=["example.com"], user_id=5
    )
    context_record = SimpleNamespace(
        id=77, user_id=5, hostname="example.com", encrypted_context_id="encrypted",
        status="ready",
    )
    db = FakeDb([session, context_record])
    monkeypatch.setattr(browser_api, "_decrypt_context_id", lambda record: "remote-context-77")
    captured = {}

    class FakeProvider:
        def __init__(self, api_key, project_id):
            pass

        async def run_actions(
            self, user_id, allowed_domains, actions, *, approved_action_indexes,
            cookie_policy, context_id=None, persist_context=False,
        ):
            captured["context_id"] = context_id
            captured["persist_context"] = persist_context
            captured["status_during_run"] = context_record.status
            return BrowserbaseRunReceipt(
                provider="browserbase",
                provider_session_id="remote-session",
                status="completed",
                actions=(),
                note="test receipt",
            )

    monkeypatch.setattr(browser_api, "BrowserbaseProvider", FakeProvider)
    payload = browser_api.BrowserRunRequest(
        session_id=23,
        actions=[browser_api.BrowserActionPayload(kind="snapshot")],
    )

    result = await browser_api.run_browser_actions(payload, db, SimpleNamespace(id=5))

    assert result["status"] == "completed"
    assert captured == {
        "context_id": "remote-context-77",
        "persist_context": False,
        "status_during_run": "in_use",
    }
    assert context_record.status == "ready"
    assert db.commits == 3


@pytest.mark.asyncio
async def test_browser_run_retains_context_recovery_lock_after_provider_failure(monkeypatch):
    monkeypatch.setattr(browser_api, "_require_provider", lambda: None)
    session = SimpleNamespace(
        id=23, status="ready", allowed_domains=["example.com"], user_id=5
    )
    context_record = SimpleNamespace(
        id=78, user_id=5, hostname="example.com", encrypted_context_id="encrypted",
        status="ready",
    )
    db = FakeDb([session, context_record])
    monkeypatch.setattr(browser_api, "_decrypt_context_id", lambda record: "remote-context-78")

    class FailingProvider:
        def __init__(self, api_key, project_id):
            pass

        async def run_actions(
            self, user_id, allowed_domains, actions, *, approved_action_indexes,
            cookie_policy, context_id=None, persist_context=False,
        ):
            raise browser_api.BrowserProviderError("remote execution outcome is ambiguous")

    monkeypatch.setattr(browser_api, "BrowserbaseProvider", FailingProvider)
    payload = browser_api.BrowserRunRequest(
        session_id=23,
        actions=[browser_api.BrowserActionPayload(kind="snapshot")],
    )

    with pytest.raises(HTTPException) as error:
        await browser_api.run_browser_actions(payload, db, SimpleNamespace(id=5))

    assert error.value.status_code == 502
    assert context_record.status == "execution_recovery_required"
    assert db.commits == 3

