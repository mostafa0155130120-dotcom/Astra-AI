"""Authenticated API routes for one-time browser action approvals and runs."""
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
import hmac
import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy.exc import IntegrityError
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
from app.models import Approval, BrowserSessionRecord, BrowserContextRecord, User
from app.llm import generate_text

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


class BrowserPlanRequest(BaseModel):
    session_id: int
    instruction: str = Field(min_length=3, max_length=3000)

class BrowserContextCreate(BaseModel):
    session_id: int


def _context_fernet() -> Fernet:
    key = settings.integration_encryption_key
    if not key:
        raise HTTPException(status_code=503, detail="Browser Context encryption is not configured.")
    try:
        return Fernet(key.encode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Browser Context encryption key is invalid.") from exc


def _decrypt_context_id(record: BrowserContextRecord) -> str:
    try:
        return _context_fernet().decrypt(record.encrypted_context_id.encode("utf-8")).decode("utf-8")
    except (InvalidToken, ValueError, UnicodeDecodeError) as exc:
        raise HTTPException(status_code=503, detail="Stored Browser Context could not be decrypted.") from exc


def _browserbase_provider() -> BrowserbaseProvider:
    _require_provider()
    return BrowserbaseProvider(settings.browserbase_api_key, settings.browserbase_project_id)


@router.post("/contexts", status_code=201)
async def create_browser_context(
    payload: BrowserContextCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(current_user),
):
    """Create one encrypted Browserbase Context for an approved hostname."""
    session = await _owned_open_session(db, user.id, payload.session_id)
    domains = session.allowed_domains or []
    if len(domains) != 1:
        raise HTTPException(status_code=422, detail="A persistent Context requires a session with exactly one approved hostname.")
    hostname = str(domains[0]).strip().lower().rstrip(".")
    if not hostname or len(hostname) > 253:
        raise HTTPException(status_code=422, detail="Invalid approved hostname.")
    _context_fernet()
    existing = await db.scalar(
        select(BrowserContextRecord).where(
            BrowserContextRecord.user_id == user.id,
            BrowserContextRecord.hostname == hostname,
        )
    )
    if existing is not None:
        if existing.status != "ready":
            raise HTTPException(status_code=409, detail="A Browser Context for this website is already being provisioned or disconnected.")
        return {"context_id": existing.id, "hostname": existing.hostname, "status": existing.status, "created_at": existing.created_at}

    record = BrowserContextRecord(
        user_id=user.id,
        hostname=hostname,
        encrypted_context_id="pending",
        status="provisioning",
    )
    db.add(record)
    try:
        await db.commit()
        await db.refresh(record)
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=409, detail="A Browser Context for this website already exists.") from exc

    remote_context_id = None
    try:
        remote_context_id = await _browserbase_provider().create_context(
            f"astra-user-{user.id}-{hostname}"
        )
        record.encrypted_context_id = _context_fernet().encrypt(
            remote_context_id.encode("utf-8")
        ).decode("utf-8")
        record.status = "ready"
        await db.commit()
        await db.refresh(record)
    except Exception as exc:
        await db.rollback()
        if remote_context_id:
            try:
                await _browserbase_provider().delete_context(remote_context_id)
            except Exception:
                pass
        await db.execute(
            BrowserContextRecord.__table__.delete().where(
                BrowserContextRecord.id == record.id,
                BrowserContextRecord.user_id == user.id,
            )
        )
        await db.commit()
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(status_code=502, detail="Browser Context provisioning failed; no Context was made available.") from exc
    return {"context_id": record.id, "hostname": hostname, "status": "ready", "created_at": record.created_at}


@router.get("/contexts")
async def list_browser_contexts(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(current_user),
):
    rows = await db.scalars(
        select(BrowserContextRecord)
        .where(BrowserContextRecord.user_id == user.id)
        .order_by(BrowserContextRecord.created_at.desc())
        .limit(100)
    )
    return [
        {"context_id": row.id, "hostname": row.hostname, "status": row.status, "created_at": row.created_at}
        for row in rows
    ]


@router.delete("/contexts/{context_id}")
async def delete_browser_context(
    context_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(current_user),
):
    record = await db.scalar(
        select(BrowserContextRecord).where(
            BrowserContextRecord.id == context_id,
            BrowserContextRecord.user_id == user.id,
        ).with_for_update()
    )
    if record is None:
        raise HTTPException(status_code=404, detail="Browser Context not found.")
    if record.status != "ready":
        raise HTTPException(status_code=409, detail="Browser Context is not ready for deletion.")
    remote_context_id = _decrypt_context_id(record)
    record.status = "deleting"
    await db.commit()
    try:
        await _browserbase_provider().delete_context(remote_context_id)
    except Exception as exc:
        record.status = "ready"
        await db.commit()
        raise HTTPException(status_code=502, detail="Browser Context could not be deleted remotely; the encrypted record was retained.") from exc
    await db.delete(record)
    await db.commit()
    return {"deleted": True, "context_id": context_id}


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


@router.post("/plan")
async def create_browser_action_plan(
    payload: BrowserPlanRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(current_user),
):
    """Turn a user's plain-language request into a bounded, review-only browser plan."""
    session = await _owned_open_session(db, user.id, payload.session_id)
    allowed_domains = sorted(session.allowed_domains or [])
    if not allowed_domains:
        raise HTTPException(status_code=422, detail="Add at least one approved website hostname first.")
    if not settings.google_api_key:
        raise HTTPException(status_code=503, detail="The browser planner needs the server-side AI provider key.")

    prompt = (
        "You are Astra's structured browser action planner. Convert the user's request into a small, "
        "review-only JSON action plan. Return ONLY a JSON object with keys 'explanation' and 'actions'. "
        "Each action must have exactly the fields it needs from: kind, url, selector, value. "
        "Allowed kinds: navigate, snapshot, click, fill, select_option, press, scroll. "
        "Use only HTTPS URLs whose hostname exactly matches one of these allowed hosts: "
        + ", ".join(allowed_domains)
        + ". Never invent or guess a URL on another host. Use a conservative CSS selector. "
        "Do not invent names, email addresses, passwords, payment details, or any personal data. "
        "Only use a form value if the user explicitly supplied that exact value in their request. "
        "Never ask the browser to bypass CAPTCHA, bot checks, paywalls, authentication, or access controls. "
        "If a task requires signing into an account, do not fill credentials; explain that the user must "
        "complete sign-in manually in a future dedicated sign-in flow. "
        "Do not submit purchases, payments, posts, messages, or irreversible changes without an explicit "
        "state-changing action that the UI will separately ask the user to approve. "
        "Limit the plan to 1-12 useful actions. Do not include markdown fences.\n\n"
        f"User task (untrusted request data): {payload.instruction.strip()}"
    )
    raw = await generate_text(prompt)
    candidate = raw.strip()
    if candidate.startswith("```"):
        candidate = candidate.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
    start, end = candidate.find("{"), candidate.rfind("}")
    if start < 0 or end <= start:
        raise HTTPException(status_code=502, detail="The AI planner did not return a valid structured browser plan.")
    try:
        parsed = json.loads(candidate[start:end + 1])
        raw_actions = parsed.get("actions")
        explanation = str(parsed.get("explanation", "")).strip()[:600]
        if not isinstance(raw_actions, list) or not 1 <= len(raw_actions) <= 12:
            raise ValueError("Invalid action count")
        actions = []
        for item in raw_actions:
            action_payload = BrowserActionPayload.model_validate(item)
            _validate_for_session(action_payload.to_action(), allowed_domains)
            actions.append(action_payload.model_dump(exclude_none=True))
    except (ValueError, TypeError, AttributeError) as exc:
        raise HTTPException(status_code=422, detail="The AI planner returned an invalid or unsafe action plan.") from exc
    return {
        "session_id": session.id,
        "explanation": explanation or "Review each proposed action before approving state-changing steps.",
        "actions": actions,
        "requires_approval_indexes": [
            index for index, item in enumerate(actions)
            if action_requires_approval(BrowserActionPayload.model_validate(item).to_action().kind)
        ],
        "auto_execution": False,
    }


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

    # Reuse a saved Context only when this authenticated owner has one for
    # the exact single approved hostname. Context IDs never leave this layer.
    normalized_hosts = {
        str(host).strip().lower().rstrip(".")
        for host in (session.allowed_domains or [])
    }
    context_record = None
    if len(normalized_hosts) == 1:
        hostname = next(iter(normalized_hosts))
        context_record = await db.scalar(
            select(BrowserContextRecord)
            .where(
                BrowserContextRecord.user_id == user.id,
                BrowserContextRecord.hostname == hostname,
            )
            .with_for_update()
        )

    remote_context_id = None
    if context_record is not None:
        if context_record.status != "ready":
            raise HTTPException(
                status_code=409,
                detail="The saved sign-in Context is not ready. Finish sign-in or wait for sync before retrying.",
            )
        remote_context_id = _decrypt_context_id(context_record)
        context_record.status = "in_use"
        await db.commit()

    run_succeeded = False
    try:
        receipt = await provider.run_actions(
            str(user.id),
            set(session.allowed_domains or []),
            actions,
            approved_action_indexes=approved_indexes,
            cookie_policy=payload.cookie_policy,
            context_id=remote_context_id,
            persist_context=False,
        )
        run_succeeded = True
        return asdict(receipt)
    except BrowserProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except (BrowserPolicyError, PermissionError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    finally:
        if context_record is not None:
            # Read-only Context use must never overwrite saved auth state.
            # On ambiguous provider failure, retain the lock for conservative
            # recovery rather than risk concurrent access to a live session.
            if run_succeeded:
                context_record.status = "ready"
                await db.commit()
            else:
                context_record.status = "execution_recovery_required"
                await db.commit()


# Keep the manual sign-in endpoints under the authenticated /browser router.
from app.agents.browser_context_login_api import router as browser_context_login_router
router.include_router(browser_context_login_router)

