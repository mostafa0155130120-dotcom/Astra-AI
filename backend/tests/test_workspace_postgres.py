"""Integration test against a disposable real Postgres database only."""

import asyncio
import os
import uuid
from io import BytesIO
from unittest.mock import AsyncMock
import httpx
import pytest
from openpyxl import Workbook
from app import main, llm
from app.core.config import settings


@pytest.mark.skipif(
    os.getenv("ASTRA_TEST_DATABASE") != "disposable",
    reason="Requires disposable PostgreSQL",
)
async def test_workspace_lifecycle(monkeypatch):
    monkeypatch.setattr(settings, "google_api_key", None)
    monkeypatch.setattr(settings, "local_model", None)
    async with (
        main.lifespan(main.app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=main.app), base_url="http://test"
        ) as client,
    ):

        async def guest():
            token = (await client.post("/auth/guest")).json()["access_token"]
            return {"Authorization": "Bearer " + token}

        h, other = await guest(), await guest()

        async def post(message, key, **kwargs):
            return await client.post(
                "/chat",
                headers=h,
                json={"message": message, "client_message_id": key, **kwargs},
            )

        results = await asyncio.gather(
            *[post("add task read notes", "same-key") for _ in range(4)]
        )
        assert all(r.status_code in (200, 409) for r in results)
        first = next(r.json() for r in results if r.status_code == 200)
        assert (await post("add task read notes", "same-key")).json() == first
        event = await client.get("/runs/same-key/events", headers=h)
        assert event.headers["content-type"].startswith("text/event-stream")
        assert '"status": "completed"' in event.text
        assert len((await client.get("/tasks", headers=h)).json()) == 1
        assert (await client.get("/tasks", headers=other)).json() == []
        assert (await client.get("/runs/same-key", headers=other)).status_code == 404
        assert (await post("hello", "different")).status_code == 503
        assert (await client.get("/runs/different", headers=h)).json()[
            "status"
        ] == "failed"
        assert (await post("check my inbox", "unlinked")).status_code == 409
        workbook = Workbook()
        for sheet, key, amount in [
            (workbook.active, "Sales", 300),
            (workbook.create_sheet(), "Payroll", 3000),
        ]:
            sheet.title = key
            sheet.append([key])
            sheet.append([amount])
        stream = BytesIO()
        workbook.save(stream)
        upload = await client.post(
            "/documents", headers=h, files={"file": ("book.xlsx", stream.getvalue())}
        )
        doc = upload.json()["id"]
        assert (await client.get(f"/documents/{doc}", headers=other)).status_code == 404
        offline = await post("sum Sales", "no-model", attachment_ids=[doc])
        assert (
            offline.status_code == 200 and "Result: 300" in offline.json()["response"]
        )
        assert offline.json()["quality_checks"]["mode"] == "local_evidence"
        prompts = []
        pending = asyncio.Event()
        unblock = asyncio.Event()

        async def tokens(prompt):
            prompts.append(prompt)
            yield "Test "
            if "wait for cancel" in prompt:
                pending.set()
                await unblock.wait()
            yield "answer"

        monkeypatch.setattr(llm, "_tokens", tokens)
        reply = await post(
            "analyze this xlsx sum Sales", "spreadsheet", attachment_ids=[doc]
        )
        assert reply.status_code == 200 and "Result: 300\n" in prompts[-1]
        assert reply.json()["document_sources"][0]["document_id"] == doc
        conversation = reply.json()["conversation_id"]
        history = (
            await client.get(f"/conversations/{conversation}/messages", headers=h)
        ).json()
        assert (
            history[-1]["result"]["document_sources"]
            == reply.json()["document_sources"]
        )
        assert (
            await post("اشرح الملف", "explain-1", conversation_id=conversation)
        ).status_code == 200
        assert (
            await post("افتكر إن عندي امتحان", "memory-1", conversation_id=conversation)
        ).json()["tool_trace"][0]["verified"]
        saved = (await client.get("/memories", headers=h)).json()[0]
        edit = "/memories/" + str(saved["id"])
        revised = {"content": "private seminar", "category": "school"}
        assert (
            await client.patch(edit, headers=other, json=revised)
        ).status_code == 404
        assert (await client.patch(edit, headers=h, json=revised)).status_code == 200
        await post("seminar information", "memory-2")
        assert "private seminar" in prompts[-1]
        await post("seminar information", "memory-3", use_memory=False)
        assert "private seminar" not in prompts[-1]
        mailbox = AsyncMock(return_value="MAIL_SAMPLE")
        monkeypatch.setattr(main, "build_gmail_context", mailbox)
        await post("Draft an email", "draft-mail")
        mailbox.assert_not_called()
        await post("check my inbox", "read-mail")
        assert "MAIL_SAMPLE" in prompts[-1] and mailbox.await_count == 1
        request = asyncio.create_task(post("wait for cancel", "abort-run"))
        await asyncio.wait_for(pending.wait(), 5)
        assert (await client.get("/runs/abort-run", headers=h)).json()[
            "partial"
        ] == "Test "
        assert (await client.delete("/runs/abort-run", headers=h)).json()[
            "status"
        ] == "cancelled"
        unblock.set()
        assert (await request).status_code == 409
        creds = {
            "email": uuid.uuid4().hex + "@example.com",
            "password": uuid.uuid4().hex,
        }
        upgraded = await client.post("/auth/upgrade", headers=h, json=creds)
        assert upgraded.status_code == 200
        assert (await client.get("/auth/me", headers=h)).status_code == 401
        h = {"Authorization": "Bearer " + upgraded.json()["access_token"]}
        assert len((await client.get("/tasks", headers=h)).json()) == 1
        uid = (await client.get("/auth/me", headers=h)).json()["id"]
        async with main.SessionLocal() as session:
            ticket = await main.auth.issue_ticket(session, uid, "a" * 30)
        for state, expected in [("b", 401), ("a", 200), ("a", 401)]:
            assert (
                await client.post(
                    "/auth/exchange", json={"ticket": ticket, "state": state * 30}
                )
            ).status_code == expected
        assert (await client.post("/auth/logout", headers=h)).status_code == 200
        assert (await client.get("/auth/me", headers=h)).status_code == 401
