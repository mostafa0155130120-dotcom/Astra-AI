import pytest

from app.agents import graph as graph_module
from app.agents.graph import build_collaboration_plan, graph, route


def test_explicit_research_then_action_plan_routes_to_coordinator():
    message = "Research the latest AI agent trends and create an action plan"
    assert build_collaboration_plan(message) == ["research", "task"]
    assert route(message) == "coordinator"


def test_single_specialist_requests_do_not_trigger_collaboration():
    assert route("Research the latest AI agent trends") == "research"
    assert route("Plan my weekly study schedule") == "task"


def test_collaboration_plan_is_bounded_to_the_intended_handoff():
    assert build_collaboration_plan(
        "Research current RAG techniques and turn the findings into tasks"
    ) == ["research", "task"]


@pytest.mark.asyncio
async def test_coordinator_runs_research_then_task_and_passes_handoff(monkeypatch):
    calls = []

    async def fake_collect(query):
        assert "Astra AI backend uses FastAPI" not in query
        calls.append(("search", query))
        return [{
            "title": "Research source",
            "url": "https://research.example/article",
            "domain": "research.example",
            "snippet": "Search lead",
            "content": "Evidence about current agent workflows.",
            "status": "page_fetched",
        }]

    async def fake_generate_text(prompt):
        if "You are Astra AI's research specialist" in prompt:
            calls.append(("research", prompt))
            assert "Astra AI backend uses FastAPI" in prompt
            return "Finding: use explicit bounded handoffs. [S1] https://research.example/article"
        if "You are Astra AI's task specialist" in prompt:
            calls.append(("task", prompt))
            assert "Finding: use explicit bounded handoffs." in prompt
            assert "Astra AI backend uses FastAPI" in prompt
            assert "[S1]" in prompt
            return "1. Define agent responsibilities. 2. Add integration tests."
        if "You are Astra's collaboration coordinator" in prompt:
            calls.append(("coordinator", prompt))
            assert "=== RESEARCH AGENT OUTPUT ===" in prompt
            assert "=== TASK AGENT OUTPUT ===" in prompt
            assert "https://research.example/article" in prompt
            return "Research findings [S1], followed by an implementation plan."
        raise AssertionError("Unexpected prompt type")

    monkeypatch.setattr(graph_module, "collect_research_sources", fake_collect)
    monkeypatch.setattr(graph_module, "generate_text", fake_generate_text)

    result = await graph.ainvoke({
        "user_id": "7",
        "message": "Research the latest AI agent trends and create an action plan",
        "memory_context": "Relevant saved memory: Astra AI backend uses FastAPI.",
        "selected_agent": "coordinator",
    })

    assert result["agent"] == "coordinator"
    assert result["agents_used"] == ["research", "task"]
    assert result["response"] == "Research findings [S1], followed by an implementation plan."
    assert [call[0] for call in calls] == ["search", "research", "task", "coordinator"]
