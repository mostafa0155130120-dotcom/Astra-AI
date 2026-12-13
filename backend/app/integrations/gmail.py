import base64
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from urllib.parse import urlencode

import httpx
import jwt
from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models import GmailConnection, User


GMAIL_SEND_SCOPE = "https://www.googleapis.com/auth/gmail.send"
OAUTH_SCOPES = f"openid email {GMAIL_SEND_SCOPE}"


def _fernet() -> Fernet:
    key = settings.integration_encryption_key
    if not key:
        raise HTTPException(status_code=503, detail="Gmail integration encryption key is not configured")
    try:
        return Fernet(key.encode())
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Gmail integration encryption key is invalid") from exc


def _oauth_config() -> tuple[str, str, str]:
    client_id = settings.google_oauth_client_id
    client_secret = settings.google_oauth_client_secret
    redirect_uri = settings.google_oauth_redirect_uri
    if not client_id or not client_secret or not redirect_uri:
        raise HTTPException(status_code=503, detail="Google OAuth credentials and redirect URI are not configured")
    return client_id, client_secret, redirect_uri


def build_authorization_url(user_id: int) -> str:
    client_id, _, redirect_uri = _oauth_config()
    state = jwt.encode(
        {"sub": str(user_id), "purpose": "gmail-connect", "exp": datetime.now(timezone.utc) + timedelta(minutes=10)},
        settings.secret_key,
        algorithm="HS256",
    )
    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": OAUTH_SCOPES,
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
        "state": state,
    }
    return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params)


async def complete_oauth(code: str, state: str, db: AsyncSession) -> dict:
    client_id, client_secret, redirect_uri = _oauth_config()
    try:
        claims = jwt.decode(state, settings.secret_key, algorithms=["HS256"])
        if claims.get("purpose") != "gmail-connect":
            raise ValueError("Invalid OAuth state purpose")
        user_id = int(claims["sub"])
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid or expired OAuth state") from exc

    async with httpx.AsyncClient(timeout=15) as client:
        token_response = await client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": client_id,
                "client_secret": client_secret,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            },
        )
        if token_response.status_code != 200:
            raise HTTPException(status_code=502, detail="Google OAuth token exchange failed")
        token_data = token_response.json()
        refresh_token = token_data.get("refresh_token")
        if not refresh_token:
            raise HTTPException(status_code=400, detail="Google did not return a refresh token; reconnect and grant offline access")
        access_token = token_data["access_token"]
        profile_response = await client.get(
            "https://www.googleapis.com/oauth2/v2/userinfo",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if profile_response.status_code != 200:
            raise HTTPException(status_code=502, detail="Could not verify the connected Google account")
        email = profile_response.json().get("email")
        if not email:
            raise HTTPException(status_code=502, detail="Google account email was not returned")

    user = await db.scalar(select(User).where(User.id == user_id))
    if user is None:
        raise HTTPException(status_code=400, detail="The Astra user for this OAuth session no longer exists")
    existing = await db.scalar(select(GmailConnection).where(GmailConnection.user_id == user_id))
    encrypted = _fernet().encrypt(refresh_token.encode()).decode()
    if existing:
        existing.email = email
        existing.encrypted_refresh_token = encrypted
        existing.scopes = token_data.get("scope", OAUTH_SCOPES)
    else:
        db.add(GmailConnection(
            user_id=user_id,
            email=email,
            encrypted_refresh_token=encrypted,
            scopes=token_data.get("scope", OAUTH_SCOPES),
        ))
    await db.commit()
    return {"connected": True, "email": email}


async def send_gmail_message(user_id: int, to: list[str], subject: str, body: str, db: AsyncSession) -> dict:
    connection = await db.scalar(select(GmailConnection).where(GmailConnection.user_id == user_id))
    if not connection:
        raise HTTPException(status_code=409, detail="Connect a Gmail account before sending email")
    client_id, client_secret, _ = _oauth_config()
    try:
        refresh_token = _fernet().decrypt(connection.encrypted_refresh_token.encode()).decode()
    except (InvalidToken, ValueError) as exc:
        raise HTTPException(status_code=503, detail="Stored Gmail credentials could not be decrypted") from exc

    async with httpx.AsyncClient(timeout=20) as client:
        token_response = await client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "client_id": client_id,
                "client_secret": client_secret,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            },
        )
        if token_response.status_code != 200:
            raise HTTPException(status_code=502, detail="Could not refresh Gmail access token")
        message = EmailMessage()
        message["To"] = ", ".join(to)
        message["Subject"] = subject
        message.set_content(body)
        raw = base64.urlsafe_b64encode(message.as_bytes()).decode().rstrip("=")
        response = await client.post(
            "https://gmail.googleapis.com/gmail/v1/users/me/messages/send",
            headers={"Authorization": f"Bearer {token_response.json()['access_token']}"},
            json={"raw": raw},
        )
        if response.status_code not in (200, 201):
            raise HTTPException(status_code=502, detail="Gmail could not send the message")
        data = response.json()
        return {"sent": True, "message_id": data.get("id"), "thread_id": data.get("threadId"), "account": connection.email}



def is_gmail_approval_expired(created_at, now=None) -> bool:
    """Expire unsent Gmail approvals after 30 minutes; naive DB timestamps are UTC."""
    from datetime import datetime, timedelta, timezone

    current = now or datetime.now(timezone.utc)
    created = created_at
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    return current - created > timedelta(minutes=30)
