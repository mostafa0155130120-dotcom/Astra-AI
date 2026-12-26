"""User-scoped receipts survive disconnects. A row lock serializes cancel vs commit."""

from datetime import datetime, timezone, timedelta
import hashlib
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from app.db import get_db
from app.dependencies import current_user
from app.models import AgentRun, RunReceipt

router = APIRouter(prefix="/runs")


def fingerprint(payload):
    return hashlib.sha256(payload.model_dump_json().encode()).hexdigest()


async def replay(db, user_id, payload):
    key = payload.client_message_id
    if not key:
        return
    receipt = await db.get(RunReceipt, (user_id, key))
    if not receipt:
        return
    if receipt.fingerprint != fingerprint(payload):
        raise HTTPException(409, "This message ID belongs to a different request")
    if receipt.response:
        return receipt.response
    run = await db.get(AgentRun, receipt.run_id)
    raise HTTPException(
        409, f"Request already {run.status}. Check its status before retrying."
    )


async def locked_run(db, user_id, run_id):
    return await db.scalar(
        select(AgentRun)
        .where(AgentRun.id == run_id, AgentRun.user_id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


@router.get("/{key}")
async def status(key: str, db=Depends(get_db), user=Depends(current_user)):
    receipt = await db.get(RunReceipt, (user.id, key))
    if not receipt:
        raise HTTPException(404, "Run not found")
    run = await db.get(AgentRun, receipt.run_id)
    if run.status == "running" and receipt.updated_at < datetime.now(
        timezone.utc
    ) - timedelta(minutes=6):
        run = await locked_run(db, user.id, receipt.run_id)
        if run and run.status == "running":
            run.status = "failed"
            await db.commit()
    return {
        "status": run.status,
        "conversation_id": run.conversation_id,
        "partial": receipt.partial if run.status == "running" else "",
        "result": receipt.response,
    }


@router.delete("/{key}")
async def cancel(key: str, db=Depends(get_db), user=Depends(current_user)):
    receipt = await db.get(RunReceipt, (user.id, key))
    if not receipt:
        raise HTTPException(404, "Run not found")
    run = await locked_run(db, user.id, receipt.run_id)
    if run.status == "running":
        run.status = "cancelled"
        await db.commit()
    return {"status": run.status}


@router.get("/{key}/events")
async def events(key: str, user=Depends(current_user)):
    """Snapshots allow reconnection without replaying a tool or duplicating text."""
    from fastapi.responses import StreamingResponse
    from app.db import SessionLocal
    import asyncio
    import json
    from types import SimpleNamespace

    owner = SimpleNamespace(id=user.id)

    async def stream():
        previous = None
        for i in range(120):
            async with SessionLocal() as session:
                try:
                    snapshot = await status(key, session, owner)
                except HTTPException as exc:
                    if exc.status_code != 404 or i >= 10:
                        return
                    snapshot = None
            if snapshot and snapshot != previous:
                yield "data: " + json.dumps(snapshot, ensure_ascii=False) + "\n\n"
                previous = snapshot
                if snapshot["status"] != "running":
                    return
            elif i % 15 == 0:
                yield ": keepalive\n\n"
            await asyncio.sleep(0.75)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )
