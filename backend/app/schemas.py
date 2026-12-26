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
    client_message_id: str | None = Field(default=None, min_length=8, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    message: str = Field(min_length=1, max_length=12000)
    conversation_id: int | None = None
    attachment_ids: list[int] = Field(default_factory=list, max_length=10)
    use_memory: bool = True
    selected_agent: Literal["auto", "research", "coding", "rag", "task", "memory", "email", "data_analyst", "browser"] = "auto"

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
