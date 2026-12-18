from datetime import datetime, timedelta, timezone

import pytest

from app.agents.browser_automation import BrowserAction, BrowserActionKind
from app.agents.browser_approval import BrowserApprovalStore


KEY = b"test-only-browser-approval-signing-key-32-bytes"


def test_approval_grant_is_bound_to_user_session_and_exact_action():
    store = BrowserApprovalStore(KEY)
    action = BrowserAction(BrowserActionKind.FILL, selector="#email", value="user@example.com")
    grant = store.issue("user-1", "session-1", action)
    approval_id = grant["approval_id"]

    assert store.consume(approval_id, "user-1", "session-1", action) is True
    assert store.consume(approval_id, "user-1", "session-1", action) is False


@pytest.mark.parametrize("changed_action", [
    BrowserAction(BrowserActionKind.CLICK, selector="#email"),
    BrowserAction(BrowserActionKind.FILL, selector="#other", value="user@example.com"),
    BrowserAction(BrowserActionKind.FILL, selector="#email", value="other@example.com"),
])
def test_approval_grant_cannot_be_reused_for_a_changed_action(changed_action):
    store = BrowserApprovalStore(KEY)
    original = BrowserAction(BrowserActionKind.FILL, selector="#email", value="user@example.com")
    grant = store.issue("user-1", "session-1", original)
    assert store.consume(grant["approval_id"], "user-1", "session-1", changed_action) is False
    assert store.consume(grant["approval_id"], "user-1", "session-1", original) is True


def test_approval_grant_cannot_cross_users_or_sessions():
    store = BrowserApprovalStore(KEY)
    action = BrowserAction(BrowserActionKind.CLICK, selector="#submit")
    grant = store.issue("user-1", "session-1", action)
    approval_id = grant["approval_id"]
    assert store.consume(approval_id, "user-2", "session-1", action) is False
    assert store.consume(approval_id, "user-1", "session-2", action) is False
    assert store.consume(approval_id, "user-1", "session-1", action) is True


def test_approval_grant_expires_and_cannot_be_consumed_after_expiry():
    store = BrowserApprovalStore(KEY, ttl_seconds=30)
    now = datetime(2026, 12, 13, tzinfo=timezone.utc)
    action = BrowserAction(BrowserActionKind.PRESS, selector="#submit", value="Enter")
    grant = store.issue("user-1", "session-1", action, now=now)
    assert store.consume(
        grant["approval_id"], "user-1", "session-1", action,
        now=now + timedelta(seconds=30),
    ) is False


def test_read_only_action_cannot_receive_approval_grant():
    store = BrowserApprovalStore(KEY)
    with pytest.raises(ValueError, match="do not require"):
        store.issue("user-1", "session-1", BrowserAction(BrowserActionKind.SNAPSHOT))


def test_approval_store_rejects_weak_keys_and_unbounded_ttl():
    with pytest.raises(ValueError, match="32 bytes"):
        BrowserApprovalStore(b"short")
    with pytest.raises(ValueError, match="between 1 and 600"):
        BrowserApprovalStore(KEY, ttl_seconds=601)

