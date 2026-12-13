"""Authenticated API routes for one-time browser action approvals and runs."""
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
import hmac
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.browser_approval import browser_action_digest
from app.agents.browser_automation import (
    BrowserAction,
    BrowserActionKind,
    BrowserPolicyError,
    action_requires_approval,
    validate_action,
)
from app.agents.browserbase_provider import BrowserbaseProvider, BrowserProviderError
from app.core.config import settings
from app.db import get_db
from app.dependencies import current_user
from app.models import Approval, BrowserSessionRecord, User

router = APIRouter(prefix="/browser", tags=["browser"])
APPROVAL_TTL_SECONDS = 120


class BrowserActionPayload(BaseModel):
    kind: Literal["navigate", "snapshot", "click", "fill", "select_option", "press", "scroll"]
    url: str | None = Field(default=None, max_length=2048)
    selector: str | None = Field(default=None, max_length=500)
    value: str | None = Field(default=None, max_length=4000)

    def to_action(self) -> BrowserAction:
        return BrowserAction(
            kind=BrowserActionKind(self.kind),
            url=self.url,
            selector=self.selector,
            value=self.value,
        )


class BrowserApprovalCreate(BaseModel):
    session_id: int
    action: BrowserActionPayload


class BrowserApprovalDecision(BaseModel):
    action: BrowserActionPayload


class BrowserApprovalBinding(BaseModel):
    action_index: int = Field(ge=0, le=19)
    approval_id: int


class BrowserRunRequest(BaseModel):
    session_id: int
    actions: list[BrowserActionPayload] = Field(min_length=1, max_length=20)
    approvals: list[BrowserApprovalBinding] = Field(default_factory=list, max_length=20)
    cookie_policy: Literal["reject_optional", "accept_all", "ask"] = "reject_optional"


def _approval_expired(created_at: datetime) -> bool:
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) >= created_at + timedelta(seconds=APPROVAL_TTL_SECONDS)


async def _owned_open_session(db: AsyncSession, user_id: int, session_id: int):
    session = await db.scalar(
        select(BrowserSessionRecord).where(
            BrowserSessionRecord.id == session_id,
            BrowserSessionRecord.user_id == user_id,
        )
    )
    if session is None:
        raise HTTPException(status_code=404, detail="Browser session not found")
    if session.status == "closed":
        raise HTTPException(status_code=409, detail="Browser session is closed")
    return session


def _validate_for_session(action: BrowserAction, allowed_domains: list[str]) -> BrowserAction:
    try:
        return validate_action(action, frozenset(allowed_domains), approved=True)
    except (BrowserPolicyError, PermissionError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _require_provider():
    if not (
        settings.browserbase_enabled
        and settings.browserbase_api_key
        and settings.browserbase_project_id
    ):
        raise HTTPException(
            status_code=503,
            detail="Cloud browser execution is not configured. The Browserbase adapter remains disabled.",
        )


@router.post("/approvals")
async def create_browser_approval(
    payload: BrowserApprovalCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(current_user),
):
    """Create a pending approval without storing the submitted value in the database."""
    session = await _owned_open_session(db, user.id, payload.session_id)
    action = _validate_for_session(payload.action.to_action(), session.allowed_domains or [])
    if not action_requires_approval(action.kind):
        raise HTTPException(status_code=422, detail="This read-only browser action does not require approval")

    digest = browser_action_digest(action, settings.secret_key.encode("utf-8"))
    approval = Approval(
        user_id=user.id,
        action="browser.action",
        payload={"session_id": session.id, "action_digest": digest},
        approved=None,
    )
    db.add(approval)
    await db.commit()
    await db.refresh(approval)
    return {
        "approval_id": approval.id,
        "session_id": session.id,
        "status": "pending",
        "expires_in_seconds": APPROVAL_TTL_SECONDS,
        "action": payload.action.model_dump(),
    }


@router.get("/approvals")
async def list_browser_approvals(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(current_user),
):
    rows = await db.scalars(
        select(Approval)
        .where(Approval.user_id == user.id, Approval.action == "browser.action", Approval.approved.is_(None))
        .order_by(Approval.created_at.desc())
        .limit(50)
    )
    pending = []
    for row in rows:
        if _approval_expired(row.created_at):
            row.approved = False
            row.action = "browser.action.expired"
            continue
        pending.append({
            "approval_id": row.id,
            "session_id": (row.payload or {}).get("session_id"),
            "status": "pending",
            "created_at": row.created_at,
            "expires_in_seconds": max(
                0,
                int((row.created_at.replace(tzinfo=timezone.utc) if row.created_at.tzinfo is None else row.created_at)
                    .__add__(timedelta(seconds=APPROVAL_TTL_SECONDS)).timestamp()
                    - datetime.now(timezone.utc).timestamp()),
            ),
        })
    await db.commit()
    return pending


@router.post("/approvals/{approval_id}/approve")
async def approve_browser_action(
    approval_id: int,
    payload: BrowserApprovalDecision,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(current_user),
):
    approval = await db.scalar(
        select(Approval).where(
            Approval.id == approval_id,
            Approval.user_id == user.id,
        ).with_for_update()
    )
    if approval is None or approval.action != "browser.action" or approval.approved is not None:
        raise HTTPException(status_code=404, detail="Pending browser approval not found")
    if _approval_expired(approval.created_at):
        approval.approved = False
        approval.action = "browser.action.expired"
        await db.commit()
        raise HTTPException(status_code=410, detail="Browser approval has expired")

    session_id = (approval.payload or {}).get("session_id")
    session = await _owned_open_session(db, user.id, session_id)
    action = _validate_for_session(payload.action.to_action(), session.allowed_domains or [])
    digest = browser_action_digest(action, settings.secret_key.encode("utf-8"))
    expected = (approval.payload or {}).get("action_digest", "")
    if not hmac.compare_digest(str(expected), digest):
        raise HTTPException(status_code=409, detail="The action changed after the approval was created")

    approval.approved = True
    await db.commit()
    return {"approval_id": approval.id, "status": "approved", "session_id": session.id}


@router.post("/approvals/{approval_id}/reject")
async def reject_browser_action(
    approval_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(current_user),
):
    approval = await db.scalar(
        select(Approval).where(
            Approval.id == approval_id,
            Approval.user_id == user.id,
        ).with_for_update()
    )
    if approval is None or approval.action != "browser.action" or approval.approved is not None:
        raise HTTPException(status_code=404, detail="Pending browser approval not found")
    if _approval_expired(approval.created_at):
        approval.approved = False
        approval.action = "browser.action.expired"
        await db.commit()
        raise HTTPException(status_code=410, detail="Browser approval has expired")
    approval.approved = False
    approval.action = "browser.action.rejected"
    await db.commit()
    return {"approval_id": approval.id, "status": "rejected"}


@router.post("/runs")
async def run_browser_actions(
    payload: BrowserRunRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(current_user),
):
    _require_provider()
    session = await _owned_open_session(db, user.id, payload.session_id)
    actions = [
        _validate_for_session(item.to_action(), session.allowed_domains or [])
        for item in payload.actions
    ]
    required_indexes = {
        index for index, action in enumerate(actions) if action_requires_approval(action.kind)
    }
    bindings = {item.action_index: item.approval_id for item in payload.approvals}
    if len(bindings) != len(payload.approvals) or set(bindings) != required_indexes:
        raise HTTPException(
            status_code=409,
            detail="Every state-changing action must have exactly one matching approved grant.",
        )

    approved_indexes: set[int] = set()
    for index in sorted(required_indexes):
        approval = await db.scalar(
            select(Approval).where(
                Approval.id == bindings[index],
                Approval.user_id == user.id,
            ).with_for_update()
        )
        if (
            approval is None
            or approval.action != "browser.action"
            or approval.approved is not True
            or (approval.payload or {}).get("session_id") != session.id
        ):
            raise HTTPException(status_code=409, detail=f"Action {index + 1} has no valid approval")
        if _approval_expired(approval.created_at):
            approval.approved = False
            approval.action = "browser.action.expired"
            await db.commit()
            raise HTTPException(status_code=410, detail=f"Approval for action {index + 1} has expired")
        expected = (approval.payload or {}).get("action_digest", "")
        actual = browser_action_digest(actions[index], settings.secret_key.encode("utf-8"))
        if not hmac.compare_digest(str(expected), actual):
            raise HTTPException(status_code=409, detail=f"Action {index + 1} differs from the approved action")
        approval.approved = False
        approval.action = "browser.action.consumed"
        approved_indexes.add(index)

    # Consume all grants atomically before any external side effect. A failed
    # provider call is not silently retried with the same approval.
    await db.commit()

    provider = BrowserbaseProvider(
        settings.browserbase_api_key,
        settings.browserbase_project_id,
    )
    try:
        receipt = await provider.run_actions(
            str(user.id),
            set(session.allowed_domains or []),
            actions,
            approved_action_indexes=approved_indexes,
            cookie_policy=payload.cookie_policy,
        )
    except BrowserProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except (BrowserPolicyError, PermissionError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return asdict(receipt)
