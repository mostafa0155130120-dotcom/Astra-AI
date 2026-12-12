from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.config import settings
from app.core.security import hash_password, verify_password, create_access_token
from app.db import Base, engine, get_db
from app.dependencies import current_user
from app.models import User, Conversation, Message, Memory, Task, AgentRun
from app.schemas import RegisterRequest, LoginRequest, TokenResponse, ChatRequest, TaskCreate, MemoryCreate
from app.agents.graph import graph

@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()

app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.allowed_origins, allow_credentials=True, allow_methods=["GET","POST","PATCH","DELETE"], allow_headers=["Authorization","Content-Type"])

@app.get("/health")
async def health():
    return {"status":"ok","service":"astra-api"}

@app.get("/ready")
async def ready(db: AsyncSession = Depends(get_db)):
    try:
        await db.execute(text("SELECT 1"))
        return {"status":"ready","database":"ok"}
    except Exception:
        raise HTTPException(status_code=503, detail="Database unavailable")

@app.post("/auth/register", response_model=TokenResponse)
async def register(payload: RegisterRequest, db: AsyncSession = Depends(get_db)):
    email = payload.email.lower()
    if await db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status_code=409, detail="Email already registered")
    user = User(email=email, password_hash=hash_password(payload.password))
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return TokenResponse(access_token=create_access_token(str(user.id)))

@app.post("/auth/login", response_model=TokenResponse)
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db)):
    user = await db.scalar(select(User).where(User.email == payload.email.lower()))
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    return TokenResponse(access_token=create_access_token(str(user.id)))

@app.get("/auth/me")
async def me(user: User = Depends(current_user)):
    return {"id":user.id,"email":user.email}

@app.post("/chat")
async def chat(payload: ChatRequest, db: AsyncSession = Depends(get_db), user: User = Depends(current_user)):
    if payload.conversation_id:
        conversation = await db.scalar(select(Conversation).where(Conversation.id == payload.conversation_id, Conversation.user_id == user.id))
        if conversation is None:
            raise HTTPException(status_code=404, detail="Conversation not found")
    else:
        conversation = Conversation(user_id=user.id, title=payload.message[:80])
        db.add(conversation)
        await db.flush()
    run = AgentRun(user_id=user.id, agent="supervisor", status="running", input_text=payload.message)
    db.add(run)
    db.add(Message(conversation_id=conversation.id, role="user", content=payload.message))
    await db.commit()
    try:
        result = await graph.ainvoke({"user_id":str(user.id),"message":payload.message,"selected_agent":payload.selected_agent})
        answer = result.get("response", "I could not generate a response.")
        run.status = "completed"
        run.agent = result.get("agent","supervisor")
        run.output_text = answer
        db.add(Message(conversation_id=conversation.id, role="assistant", content=answer))
        await db.commit()
        return {"conversation_id":conversation.id,"agent":run.agent,"response":answer}
    except Exception:
        await db.rollback()
        raise HTTPException(status_code=502, detail="Agent execution failed")

@app.get("/conversations")
async def conversations(db: AsyncSession = Depends(get_db), user: User = Depends(current_user)):
    rows = await db.scalars(select(Conversation).where(Conversation.user_id == user.id).order_by(Conversation.created_at.desc()))
    return [{"id":c.id,"title":c.title,"created_at":c.created_at} for c in rows]

@app.get("/conversations/{conversation_id}/messages")
async def messages(conversation_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(current_user)):
    conversation = await db.scalar(select(Conversation).where(Conversation.id == conversation_id, Conversation.user_id == user.id))
    if conversation is None: raise HTTPException(status_code=404, detail="Conversation not found")
    rows = await db.scalars(select(Message).where(Message.conversation_id == conversation_id).order_by(Message.created_at))
    return [{"role":m.role,"content":m.content,"created_at":m.created_at} for m in rows]

@app.get("/memories")
async def list_memories(db: AsyncSession = Depends(get_db), user: User = Depends(current_user)):
    rows = await db.scalars(select(Memory).where(Memory.user_id == user.id).order_by(Memory.created_at.desc()))
    return [{"id":m.id,"category":m.category,"content":m.content} for m in rows]

@app.post("/memories")
async def add_memory(payload: MemoryCreate, db: AsyncSession = Depends(get_db), user: User = Depends(current_user)):
    item = Memory(user_id=user.id, category=payload.category, content=payload.content)
    db.add(item); await db.commit(); await db.refresh(item)
    return {"id":item.id,"category":item.category,"content":item.content}

@app.delete("/memories/{memory_id}")
async def delete_memory(memory_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(current_user)):
    item = await db.scalar(select(Memory).where(Memory.id == memory_id, Memory.user_id == user.id))
    if item is None: raise HTTPException(status_code=404, detail="Memory not found")
    await db.delete(item); await db.commit()
    return {"deleted":True}

@app.get("/tasks")
async def list_tasks(db: AsyncSession = Depends(get_db), user: User = Depends(current_user)):
    rows = await db.scalars(select(Task).where(Task.user_id == user.id).order_by(Task.created_at.desc()))
    return [{"id":t.id,"description":t.description,"status":t.status,"priority":t.priority} for t in rows]

@app.post("/tasks")
async def add_task(payload: TaskCreate, db: AsyncSession = Depends(get_db), user: User = Depends(current_user)):
    item = Task(user_id=user.id, description=payload.description, priority=payload.priority)
    db.add(item); await db.commit(); await db.refresh(item)
    return {"id":item.id,"description":item.description,"status":item.status,"priority":item.priority}

@app.patch("/tasks/{task_id}/complete")
async def complete_task(task_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(current_user)):
    item = await db.scalar(select(Task).where(Task.id == task_id, Task.user_id == user.id))
    if item is None: raise HTTPException(status_code=404, detail="Task not found")
    item.status = "completed"; await db.commit()
    return {"id":item.id,"status":item.status}
