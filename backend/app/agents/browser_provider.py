"""Provider contract and deterministic mock for isolated browser sessions.

The mock is for backend tests only. It does not open a network connection or
perform real browser automation. Production providers must enforce egress policy
outside this process and implement the same ownership and receipt contract.
"""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Protocol
from urllib.parse import urlsplit
from uuid import uuid4

from app.agents.browser_automation import (
    BrowserAction,
    BrowserActionKind,
    BrowserRunBudget,
    validate_action,
)


MAX_SNAPSHOT_CHARS = 12_000


@dataclass(frozen=True)
class BrowserSession:
    session_id: str
    user_id: str
    allowed_domains: frozenset[str]
    created_at: str


@dataclass(frozen=True)
class BrowserReceipt:
    action_id: str
    session_id: str
    kind: str
    status: str
    verified: bool
    origin: str | None
    title: str | None
    snapshot: str | None
    completed_at: str
    note: str


class BrowserProvider(Protocol):
    async def create_session(self, user_id: str, allowed_domains: set[str]) -> BrowserSession: ...
    async def execute(
        self, user_id: str, session_id: str, action: BrowserAction, *, approved: bool = False
    ) -> BrowserReceipt: ...
    async def close_session(self, user_id: str, session_id: str) -> bool: ...


@dataclass
class _MockSessionState:
    session: BrowserSession
    current_url: str | None = None
    title: str | None = None
    action_count: int = 0
    closed: bool = False


class MockBrowserProvider:
    """In-memory fake provider with strict per-user session ownership."""

    def __init__(self) -> None:
        self._sessions: dict[str, _MockSessionState] = {}

    async def create_session(self, user_id: str, allowed_domains: set[str]) -> BrowserSession:
        if not user_id or not user_id.strip():
            raise ValueError("A user identity is required to create a browser session.")
        if not allowed_domains:
            raise ValueError("At least one explicitly approved domain is required.")
        session = BrowserSession(
            session_id=uuid4().hex,
            user_id=str(user_id),
            allowed_domains=frozenset(allowed_domains),
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        self._sessions[session.session_id] = _MockSessionState(session=session)
        return session

    def _owned_state(self, user_id: str, session_id: str) -> _MockSessionState:
        state = self._sessions.get(session_id)
        if state is None or state.session.user_id != str(user_id):
            raise PermissionError("Browser session not found.")
        if state.closed:
            raise PermissionError("Browser session is closed.")
        return state

    async def execute(
        self, user_id: str, session_id: str, action: BrowserAction, *, approved: bool = False
    ) -> BrowserReceipt:
        state = self._owned_state(user_id, session_id)
        validated = validate_action(action, state.session.allowed_domains, approved=approved)
        BrowserRunBudget().validate_count(state.action_count + 1)
        state.action_count += 1

        if validated.kind is BrowserActionKind.NAVIGATE:
            state.current_url = validated.url
            host = urlsplit(validated.url).hostname or "page"
            state.title = f"Mock page: {host}"
        elif state.current_url is None and validated.kind is not BrowserActionKind.SCROLL:
            raise RuntimeError("Navigate to an approved website before interacting with its page.")

        origin = None
        if state.current_url:
            parsed = urlsplit(state.current_url)
            origin = f"{parsed.scheme}://{parsed.netloc}"

        snapshot = None
        if validated.kind is BrowserActionKind.SNAPSHOT:
            snapshot = f"Mock snapshot for {origin or 'blank page'}"
            snapshot = snapshot[:MAX_SNAPSHOT_CHARS]

        return BrowserReceipt(
            action_id=uuid4().hex,
            session_id=session_id,
            kind=validated.kind.value,
            status="completed",
            verified=True,
            origin=origin,
            title=state.title,
            snapshot=snapshot,
            completed_at=datetime.now(timezone.utc).isoformat(),
            note="Mock provider receipt; no real website was accessed or changed.",
        )

    async def close_session(self, user_id: str, session_id: str) -> bool:
        state = self._owned_state(user_id, session_id)
        state.closed = True
        state.current_url = None
        state.title = None
        return True

