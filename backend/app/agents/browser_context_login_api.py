"""Owner-scoped manual sign-in lifecycle for persistent Browserbase Contexts."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from cryptography.fernet import Fernet, InvalidToken
from app.agents.browserbase_live_login import BrowserbaseLiveLoginProvider
from app.core.config import settings
from app.db import get_db
from app.dependencies import current_user
from app.models import BrowserContextLoginLease, BrowserContextRecord, User

router = APIRouter()
LOGIN_SESSION_SECONDS = 300
LIVE_VIEW_TTL_SECONDS = 240
CONTEXT_SYNC_GRACE_SECONDS = 10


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


def _require_provider():
    if not (settings.browserbase_enabled and settings.browserbase_api_key and settings.browserbase_project_id):
        raise HTTPException(status_code=503, detail="Cloud browser execution is not configured.")


def _provider() -> BrowserbaseLiveLoginProvider:
    _require_provider()
    return BrowserbaseLiveLoginProvider(settings.browserbase_api_key, settings.browserbase_project_id)


def _encrypt(value: str) -> str:
    return _context_fernet().encrypt(value.encode("utf-8")).decode("utf-8")


def _decrypt_session_id(lease: BrowserContextLoginLease) -> str:
    if not lease.encrypted_session_id:
        raise HTTPException(status_code=503, detail="The active sign-in session is unavailable.")
    try:
        return _context_fernet().decrypt(lease.encrypted_session_id.encode("utf-8")).decode("utf-8")
    except (InvalidToken, ValueError, UnicodeDecodeError) as exc:
        raise HTTPException(status_code=503, detail="The active sign-in session could not be decrypted.") from exc


async def _owned_context(db: AsyncSession, context_id: int, user_id: int):
    record = await db.scalar(
        select(BrowserContextRecord)
        .where(BrowserContextRecord.id == context_id, BrowserContextRecord.user_id == user_id)
        .with_for_update()
    )
    if record is None:
        raise HTTPException(status_code=404, detail="Browser Context not found.")
    return record


async def _lease_for_update(db: AsyncSession, context_id: int):
    return await db.scalar(
        select(BrowserContextLoginLease)
        .where(BrowserContextLoginLease.context_id == context_id)
        .with_for_update()
    )


@router.post("/contexts/{context_id}/login-session")
async def start_manual_login_session(
    context_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(current_user),
):
    """Open a short-lived Live View; credentials are entered by the user directly."""
    record = await _owned_context(db, context_id, user.id)
    _require_provider()
    lease = await _lease_for_update(db, context_id)
    now = datetime.now(timezone.utc)

    if record.status == "syncing":
        sync_available_at = lease.sync_available_at if lease is not None else None
        if sync_available_at is not None and sync_available_at.tzinfo is None:
            sync_available_at = sync_available_at.replace(tzinfo=timezone.utc)
        if lease is None or sync_available_at is None or now < sync_available_at:
            raise HTTPException(status_code=409, detail="The saved login is syncing. Wait briefly before opening another session.")
        record.status = "ready"
        lease.sync_available_at = None
        await db.commit()

    if record.status == "starting":
        raise HTTPException(status_code=409, detail="A previous sign-in initialization did not finish. The Context remains locked for safe recovery.")

    expired_authentication = bool(
        record.status == "authenticating"
        and lease is not None
        and lease.expires_at is not None
        and now >= (lease.expires_at.replace(tzinfo=timezone.utc) if lease.expires_at.tzinfo is None else lease.expires_at)
    )
    recover_finishing = record.status == "finishing" and lease is not None and bool(lease.encrypted_session_id)
    if expired_authentication or recover_finishing:
        if lease is None or not lease.encrypted_session_id:
            raise HTTPException(status_code=409, detail="The previous sign-in session needs manual recovery.")
        previous_session_id = _decrypt_session_id(lease)
        record.status = "finishing"
        await db.commit()
        try:
            await _provider().release_session(previous_session_id)
        except Exception as exc:
            record.status = "authenticating"
            await db.commit()
            raise HTTPException(status_code=502, detail="The expired sign-in session could not be safely closed.") from exc
        lease.encrypted_session_id = None
        lease.expires_at = None
        lease.sync_available_at = datetime.now(timezone.utc) + timedelta(seconds=CONTEXT_SYNC_GRACE_SECONDS)
        record.status = "syncing"
        await db.commit()
        raise HTTPException(status_code=409, detail="The previous sign-in session expired and was closed. Wait briefly for Context sync.")

    if record.status != "ready":
        raise HTTPException(status_code=409, detail="This Browser Context is already in use or is not ready.")
    if lease and lease.encrypted_session_id:
        raise HTTPException(status_code=409, detail="An active sign-in session already exists for this Context.")

    remote_context_id = _decrypt_context_id(record)
    if lease is None:
        lease = BrowserContextLoginLease(context_id=context_id)
        db.add(lease)
    record.status = "starting"
    await db.commit()

    # If the provider's create response is ambiguous, keep the Context locked.
    # This avoids opening a second writer while an untracked remote session may exist.
    try:
        remote_session_id = await _provider().create_manual_login_session(
            remote_context_id, record.hostname
        )
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail="Browserbase session creation could not be confirmed. The Context remains locked for safe recovery.",
        ) from exc

    lease.encrypted_session_id = _encrypt(remote_session_id)
    lease.expires_at = datetime.now(timezone.utc) + timedelta(seconds=LOGIN_SESSION_SECONDS)
    lease.sync_available_at = None
    record.status = "authenticating"
    await db.commit()

    try:
        live_view_url = await _provider().get_live_view_url(remote_session_id)
    except Exception as exc:
        record.status = "finishing"
        await db.commit()
        try:
            await _provider().release_session(remote_session_id)
        except Exception as release_exc:
            raise HTTPException(
                status_code=502,
                detail="Live View setup failed and remote release could not be confirmed. The Context remains locked.",
            ) from release_exc
        lease.encrypted_session_id = None
        lease.expires_at = None
        record.status = "ready"
        await db.commit()
        raise HTTPException(status_code=502, detail="A secure manual sign-in Live View could not be created.") from exc

    return {
        "context_id": record.id,
        "hostname": record.hostname,
        "status": "authenticating",
        "live_view_url": live_view_url,
        "expires_in_seconds": LIVE_VIEW_TTL_SECONDS,
        "instructions": "Complete sign-in yourself in the Live View. Do not share passwords or one-time codes with Astra.",
    }


@router.post("/contexts/{context_id}/login-session/finish")
async def finish_manual_login_session(
    context_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(current_user),
):
    """Release the user's Live View and place the Context into a sync cooldown."""
    record = await _owned_context(db, context_id, user.id)
    _require_provider()
    lease = await _lease_for_update(db, context_id)
    if record.status not in {"authenticating", "finishing"} or lease is None or not lease.encrypted_session_id:
        raise HTTPException(status_code=409, detail="There is no active manual sign-in session to finish.")

    remote_session_id = _decrypt_session_id(lease)
    record.status = "finishing"
    await db.commit()
    try:
        await _provider().release_session(remote_session_id)
    except Exception as exc:
        record.status = "authenticating"
        await db.commit()
        raise HTTPException(status_code=502, detail="The Live View could not be confirmed closed; the Context remains locked.") from exc

    lease.encrypted_session_id = None
    lease.expires_at = None
    lease.sync_available_at = datetime.now(timezone.utc) + timedelta(seconds=CONTEXT_SYNC_GRACE_SECONDS)
    record.status = "syncing"
    await db.commit()
    return {
        "context_id": record.id,
        "status": "syncing",
        "retry_after_seconds": CONTEXT_SYNC_GRACE_SECONDS,
        "message": "The Browserbase session was released. Wait for the saved login state to sync before reuse.",
    }

