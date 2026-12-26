import secrets
from datetime import datetime, timedelta, timezone
import jwt
from pwdlib import PasswordHash
from app.core.config import settings

_password_hash = PasswordHash.recommended()

class InvalidTokenError(Exception):
    pass

def hash_password(password: str) -> str:
    return _password_hash.hash(password)

def verify_password(password: str, password_hash: str) -> bool:
    return _password_hash.verify(password, password_hash)

def create_access_token(subject: str, expires_minutes: int | None = None) -> str:
    now = datetime.now(timezone.utc)
    lifetime = expires_minutes if expires_minutes is not None else settings.access_token_expire_minutes
    payload = {"jti":secrets.token_urlsafe(16), "sub": subject, "iat": now, "exp": now + timedelta(minutes=lifetime), "iss": "astra-ai", "typ": "access"}
    return jwt.encode(payload, settings.secret_key, algorithm="HS256")

def decode_access_token(token: str) -> str:
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=["HS256"], issuer="astra-ai", options={"require": ["sub", "iat", "exp", "iss"]})
        if payload.get("typ") != "access":
            raise InvalidTokenError("Invalid token type")
        return str(payload["sub"])
    except jwt.PyJWTError as exc:
        raise InvalidTokenError("Invalid or expired token") from exc
