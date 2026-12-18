from types import SimpleNamespace

import pytest

from app.agents import graph as graph_module
from app.agents.memory_context import retrieve_memory_context
from app.agents.graph import graph, route


class MemoryDb:
    async def scalars(self, statement):
        return [
            SimpleNamespace(
                id=12,
                user_id=7,
                category="project",
                content="Astra AI backend uses FastAPI and LangGraph",
                created_at=None,
            )
        ]


@pytest.mark.asyncio
async def test_task_agent_uses_relevant_memory_context(monkeypatch):
    memory_context = await retrieve_memory_context(
        MemoryDb(), 7, "Plan the next steps for my Astra AI backend"
    )
    assert route("Plan the next steps for my Astra AI backend") == "task"

    captured = {}

    async def fake_generate_text(prompt):
        captured["prompt"] = prompt
        return "1. Review the backend. 2. Add tests."

    monkeypatch.setattr(graph_module, "generate_text", fake_generate_text)
    result = await graph.ainvoke({
        "user_id": "7",
        "message": (
            "Plan the next steps for my Astra AI backend\n\n"
            + memory_context
        ),
        "selected_agent": "task",
    })

    assert result["agent"] == "task"
    assert "Astra AI backend uses FastAPI and LangGraph" in captured["prompt"]
    assert "You are Astra Tasks" in captured["prompt"]
    assert "Plan the next steps" in captured["prompt"]


@pytest.mark.asyncio
async def test_research_agent_receives_fetched_source_evidence(monkeypatch):
    async def fake_collect(query):
        assert "latest AI news" in query
        return [{
            "title": "Official AI update",
            "url": "https://official.example/news",
            "domain": "official.example",
            "snippet": "Search lead",
            "content": "The publisher page says the update was released.",
            "status": "page_fetched",
        }]

    captured = {}

    async def fake_generate_text(prompt):
        captured["prompt"] = prompt
        return "The publisher reports an update. [S1]"

    monkeypatch.setattr(graph_module, "collect_research_sources", fake_collect)
    monkeypatch.setattr(graph_module, "generate_text", fake_generate_text)
    result = await graph.ainvoke({
        "user_id": "7",
        "message": "Research the latest AI news",
        "selected_agent": "research",
    })

    assert result["agent"] == "research"
    assert "[S1] PAGE FETCHED" in captured["prompt"]
    assert "https://official.example/news" in captured["prompt"]
    assert "not independently verified" in captured["prompt"]

