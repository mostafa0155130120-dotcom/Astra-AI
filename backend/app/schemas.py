from typing import Literal
from pydantic import BaseModel, EmailStr, Field

class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)

class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"

class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=12000)
    conversation_id: int | None = None
    browser_session_id: int | None = None
    # Every normal chat request is planned by the coordinator automatically.
    orchestrate: bool = True
    selected_agent: Literal["auto", "research", "coding", "rag", "task", "memory", "email", "data_analyst", "browser", "planner", "writer", "tutor", "translator"] = "auto"

class TaskCreate(BaseModel):
    description: str = Field(min_length=1, max_length=4000)
    priority: int = Field(default=3, ge=1, le=5)

class MemoryCreate(BaseModel):
    category: str = Field(default="general", min_length=1, max_length=80)
    content: str = Field(min_length=1, max_length=4000)


class GmailSendRequest(BaseModel):
    to: list[EmailStr] = Field(min_length=1, max_length=20)
    subject: str = Field(min_length=1, max_length=998)
    body: str = Field(min_length=1, max_length=50000)


class BrowserSessionCreate(BaseModel):
    allowed_domains: list[str] = Field(min_length=1, max_length=10)


class BrowserSessionResponse(BaseModel):
    session_id: int
    status: str
    allowed_domains: list[str]
    can_execute: bool = False
    message: str


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetConfirm(BaseModel):
    token: str = Field(min_length=32, max_length=256)
    password: str = Field(min_length=10, max_length=128)

