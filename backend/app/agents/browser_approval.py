"""Short-lived, single-use approval grants bound to one browser action.

This in-memory store is a testable policy primitive, not durable production
storage. A production implementation must persist grants transactionally and
consume them atomically before dispatching the approved action.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
from uuid import uuid4

from app.agents.browser_automation import BrowserAction, action_requires_approval


DEFAULT_APPROVAL_TTL_SECONDS = 120


@dataclass
class _ApprovalGrant:
    user_id: str
    session_id: str
    action_digest: str
    expires_at: datetime
    consumed: bool = False


def browser_action_digest(action: BrowserAction, signing_key: bytes) -> str:
    """Return a keyed digest without persisting sensitive form values."""
    if len(signing_key) < 32:
        raise ValueError("Browser approval signing key must contain at least 32 bytes.")
    payload = json.dumps(
        {
            "kind": str(getattr(action.kind, "value", action.kind)),
            "url": action.url,
            "selector": action.selector,
            "value": action.value,
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hmac.new(signing_key, payload, hashlib.sha256).hexdigest()


class BrowserApprovalStore:
    def __init__(self, signing_key: bytes, ttl_seconds: int = DEFAULT_APPROVAL_TTL_SECONDS) -> None:
        if len(signing_key) < 32:
            raise ValueError("Browser approval signing key must contain at least 32 bytes.")
        if ttl_seconds < 1 or ttl_seconds > 600:
            raise ValueError("Browser approval lifetime must be between 1 and 600 seconds.")
        self._key = signing_key
        self._ttl = ttl_seconds
        self._grants: dict[str, _ApprovalGrant] = {}

    def _digest(self, action: BrowserAction) -> str:
        return browser_action_digest(action, self._key)

    def issue(
        self, user_id: str, session_id: str, action: BrowserAction, *, now: datetime | None = None
    ) -> dict[str, str | int]:
        if not user_id or not session_id:
            raise ValueError("A user and browser session are required for approval.")
        if not action_requires_approval(action.kind):
            raise ValueError("Read-only browser actions do not require approval grants.")
        issued_at = now or datetime.now(timezone.utc)
        approval_id = uuid4().hex
        expires_at = issued_at + timedelta(seconds=self._ttl)
        self._grants[approval_id] = _ApprovalGrant(
            user_id=str(user_id),
            session_id=session_id,
            action_digest=self._digest(action),
            expires_at=expires_at,
        )
        return {"approval_id": approval_id, "expires_in_seconds": self._ttl}

    def consume(
        self,
        approval_id: str,
        user_id: str,
        session_id: str,
        action: BrowserAction,
        *,
        now: datetime | None = None,
    ) -> bool:
        grant = self._grants.get(approval_id)
        if grant is None or grant.consumed:
            return False
        current_time = now or datetime.now(timezone.utc)
        if current_time >= grant.expires_at:
            return False
        if grant.user_id != str(user_id) or grant.session_id != session_id:
            return False
        if not hmac.compare_digest(grant.action_digest, self._digest(action)):
            return False
        grant.consumed = True
        return True

