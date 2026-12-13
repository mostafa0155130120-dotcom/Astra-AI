from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.config import settings
from app.core.security import hash_password, verify_password, create_access_token
from app.db import Base, engine, get_db
from app.dependencies import current_user
from app.models import User, Conversation, Message, Memory, Task, AgentRun, UserDocument, DocumentChunk
from app.schemas import RegisterRequest, LoginRequest, TokenResponse, ChatRequest, TaskCreate, MemoryCreate
from app.agents.graph import graph, route
from app.agents.tools import execute_native_agent
from app.llm import generate_text
from io import BytesIO, StringIO
from pathlib import Path
import secrets
import logging
import csv
from pypdf import PdfReader
from docx import Document as DocxDocument

logger = logging.getLogger(__name__)

async def localize_native_response(user_message: str, action_result: str) -> str:
    """Present deterministic task/memory results in the language used by the user."""
    prompt = (
        "You are Astra AI's response formatter. Rewrite the action result below in the "
        "primary language used in the user's message. Detect that language yourself; "
        "never default to Arabic. Keep the meaning exact, preserve every ID, number, "
        "status, name, date, and user-provided text. Do not add facts, omit details, "
        "or claim an action that the result does not confirm. Return only the final "
        "user-facing response.\n\n"
        f"User message:\n{user_message}\n\n"
        f"Confirmed action result:\n{action_result}"
    )
    try:
        localized = await generate_text(prompt)
    except Exception:
        logger.exception("Could not localize native agent response; returning confirmed action result")
        return action_result
    if localized.startswith("Astra AI is running, but no LLM provider key is configured"):
        return action_result
    return localized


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

@app.post("/auth/guest", response_model=TokenResponse)
async def create_guest_session(db: AsyncSession = Depends(get_db)):
    """Create an isolated anonymous workspace for a guest visitor."""
    guest_email = f"guest-{secrets.token_hex(16)}@guest.astra.local"
    guest_password = secrets.token_urlsafe(32)
    user = User(email=guest_email, password_hash=hash_password(guest_password))
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return TokenResponse(access_token=create_access_token(str(user.id), expires_minutes=24 * 60))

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

@app.post("/documents")
async def upload_document(file: UploadFile = File(...), db: AsyncSession = Depends(get_db), user: User = Depends(current_user)):
    filename = Path(file.filename or "upload").name
    suffix = Path(filename).suffix.lower()
    if suffix not in {".pdf", ".txt", ".docx", ".csv"}:
        raise HTTPException(status_code=415, detail="Supported formats: PDF, DOCX, TXT, CSV")
    raw = await file.read()
    if not raw or len(raw) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="File must be non-empty and no larger than 10 MB")
    pages = []
    try:
        if suffix == ".pdf":
            reader = PdfReader(BytesIO(raw))
            if reader.is_encrypted:
                raise HTTPException(status_code=400, detail="Password-protected PDFs are not supported")
            pages = [(i + 1, page.extract_text() or "") for i, page in enumerate(reader.pages)]
        elif suffix == ".docx":
            docx_file = DocxDocument(BytesIO(raw))
            text_content = "\n".join(p.text for p in docx_file.paragraphs if p.text.strip())
            pages = [(None, text_content)]
        elif suffix == ".csv":
            csv_text = raw.decode("utf-8-sig")
            rows = list(csv.reader(StringIO(csv_text)))
            if not rows:
                raise HTTPException(status_code=400, detail="The CSV file is empty.")
            header = rows[0]
            formatted = [" | ".join(header)]
            formatted.extend(" | ".join(row) for row in rows[1:])
            pages = [(None, "\n".join(formatted))]
        else:
            pages = [(None, raw.decode("utf-8-sig"))]
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=400, detail="Could not read this file. Check that it is a valid, text-based document.")
    chunks = []
    for page_no, page_text in pages:
        cleaned = " ".join(page_text.split())
        for start in range(0, len(cleaned), 900):
            piece = cleaned[start:start + 1100]
            if len(piece.strip()) >= 20:
                chunks.append((page_no, piece))
    if not chunks:
        raise HTTPException(status_code=400, detail="No readable text found. Scanned PDFs need OCR before upload.")
    doc = UserDocument(user_id=user.id, filename=filename, file_type=suffix[1:], chunk_count=len(chunks))
    db.add(doc)
    await db.flush()
    for page_no, content in chunks:
        db.add(DocumentChunk(document_id=doc.id, user_id=user.id, page_number=page_no, content=content))
    await db.commit()
    return {"id": doc.id, "filename": filename, "file_type": doc.file_type, "chunk_count": len(chunks), "message": "Document indexed successfully"}

@app.get("/documents")
async def list_documents(db: AsyncSession = Depends(get_db), user: User = Depends(current_user)):
    rows = await db.scalars(select(UserDocument).where(UserDocument.user_id == user.id).order_by(UserDocument.created_at.desc()))
    return [{"id":d.id,"filename":d.filename,"file_type":d.file_type,"chunk_count":d.chunk_count,"created_at":d.created_at} for d in rows]

@app.delete("/documents/{document_id}")
async def delete_document(document_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(current_user)):
    doc = await db.scalar(select(UserDocument).where(UserDocument.id == document_id, UserDocument.user_id == user.id))
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found")
    chunks = await db.scalars(select(DocumentChunk).where(DocumentChunk.document_id == doc.id, DocumentChunk.user_id == user.id))
    for chunk in chunks:
        await db.delete(chunk)
    await db.delete(doc)
    await db.commit()
    return {"deleted": True}

async def retrieve_document_context(db: AsyncSession, user_id: int, query: str):
    rows = await db.scalars(select(DocumentChunk).where(DocumentChunk.user_id == user_id))
    chunks = list(rows)
    if not chunks:
        return ""
    summary_request = any(term in query.lower() for term in ["summarize", "summary", "لخص", "تلخيص", "ملخص"])
    terms = {w.strip(".,!?؟،:;()[]{}").lower() for w in query.split() if len(w) > 2}
    scored = []
    for chunk in chunks:
        words = {w.strip(".,!?؟،:;()[]{}").lower() for w in chunk.content.split()}
        score = len(terms & words)
        doc = await db.scalar(select(UserDocument).where(UserDocument.id == chunk.document_id, UserDocument.user_id == user_id))
        scored.append((score, doc.filename if doc else "Document", chunk.page_number, chunk.content))
    if summary_request:
        selected = scored[:12]
    else:
        scored.sort(key=lambda item: item[0], reverse=True)
        selected = [item for item in scored if item[0] > 0][:6]
        if not selected:
            selected = scored[:3]
    return "\n\n".join(f"[Source: {name}" + (f", page {page}" if page else "") + f"]\n{content}" for _, name, page, content in selected)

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
        agent_message = payload.message
        effective_agent = payload.selected_agent if payload.selected_agent != "auto" else route(payload.message)
        native_answer = await execute_native_agent(effective_agent, payload.message, user.id, db)
        if native_answer is not None:
            answer = await localize_native_response(payload.message, native_answer)
            run.agent = effective_agent
        else:
            if effective_agent in {"rag", "data_analyst"}:
                context = await retrieve_document_context(db, user.id, payload.message)
                if context:
                    agent_message += "\n\nUse the following excerpts from this user's uploaded files as the source data. For data-analysis requests, calculate only from the provided rows, explain the method, and cite the filename and page shown in each source label. If the excerpts do not contain enough data, say so clearly.\n\n" + context
                else:
                    agent_message += "\n\nNo uploaded file excerpts were found. Ask the user to upload a PDF, DOCX, TXT, or CSV file first."
            result = await graph.ainvoke({"user_id":str(user.id),"message":agent_message,"selected_agent":effective_agent})
            answer = result.get("response", "I could not generate a response.")
            run.agent = result.get("agent", effective_agent)
        run.status = "completed"
        run.output_text = answer
        db.add(Message(conversation_id=conversation.id, role="assistant", content=answer))
        await db.commit()
        return {"conversation_id":conversation.id,"agent":run.agent,"response":answer}
    except Exception:
        logger.exception("Astra chat request failed")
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
