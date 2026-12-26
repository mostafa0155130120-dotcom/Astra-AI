"""Account sessions and single-use Google redirects."""

from datetime import datetime, timedelta, timezone
import hashlib
import secrets

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from sqlalchemy import select, delete
from sqlalchemy.exc import IntegrityError
from app.core.config import settings
from app.core.security import create_access_token, hash_password
from app.db import get_db
from app.dependencies import current_user, bearer
from app.models import LoginTicket, RevokedSession, User
from app.schemas import RegisterRequest, TokenResponse

router = APIRouter(prefix="/auth")


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


class TicketRequest(BaseModel):
    ticket: str = Field(min_length=32, max_length=100)
    state: str = Field(min_length=20, max_length=2048)


async def issue_ticket(db, user_id, state):
    ticket = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    await db.execute(delete(LoginTicket).where(LoginTicket.expires <= now))
    db.add(
        LoginTicket(
            key=digest(ticket + ":" + state),
            user_id=user_id,
            expires=now + timedelta(minutes=2),
        )
    )
    await db.commit()
    return ticket


@router.post("/exchange", response_model=TokenResponse)
async def exchange(payload: TicketRequest, db=Depends(get_db)):
    uid = await db.scalar(
        delete(LoginTicket)
        .where(
            LoginTicket.key == digest(payload.ticket + ":" + payload.state),
            LoginTicket.expires > datetime.now(timezone.utc),
        )
        .returning(LoginTicket.user_id)
    )
    if not uid:
        raise HTTPException(401, "Sign-in link expired or already used")
    await db.commit()
    return TokenResponse(access_token=create_access_token(str(uid)))


async def revoke(db, token):
    now = datetime.now(timezone.utc)
    await db.execute(delete(RevokedSession).where(RevokedSession.expires <= now))
    db.add(
        RevokedSession(
            key=digest(token),
            expires=now
            + timedelta(minutes=max(2880, settings.access_token_expire_minutes)),
        )
    )


@router.post("/logout")
async def logout(
    credentials: HTTPAuthorizationCredentials = Depends(bearer),
    user=Depends(current_user),
    db=Depends(get_db),
):
    await revoke(db, credentials.credentials)
    await db.commit()
    return {"signed_out": True}


@router.post("/upgrade", response_model=TokenResponse)
async def upgrade(
    payload: RegisterRequest,
    credentials: HTTPAuthorizationCredentials = Depends(bearer),
    user=Depends(current_user),
    db=Depends(get_db),
):
    account = await db.scalar(
        select(User)
        .where(User.id == user.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if not account.email.endswith("@guest.astra.local"):
        raise HTTPException(409, "Only guest workspaces can be upgraded")
    if payload.email.lower().endswith("@guest.astra.local"):
        raise HTTPException(422, "Choose a valid email address")
    account.email = payload.email.lower()
    account.password_hash = hash_password(payload.password)
    try:
        await revoke(db, credentials.credentials)
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, "This address already has an account") from None
    return TokenResponse(access_token=create_access_token(str(account.id)))
