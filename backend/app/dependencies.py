import hashlib
from app.models import RevokedSession
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.security import decode_access_token, InvalidTokenError
from app.db import get_db
from app.models import User

bearer = HTTPBearer(auto_error=False)

async def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer), db: AsyncSession = Depends(get_db)) -> User:
    if credentials is None:
        raise HTTPException(status_code=401, detail="Authentication required")
    try:
        user_id = int(decode_access_token(credentials.credentials))
    except (InvalidTokenError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    if await db.get(RevokedSession, hashlib.sha256(credentials.credentials.encode()).hexdigest()):
        raise HTTPException(status_code=401, detail="Session revoked")
    user = await db.scalar(select(User).where(User.id == user_id))
    if user is None:
        raise HTTPException(status_code=401, detail="User not found")
    return user
