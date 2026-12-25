import pytest

from app.agents import graph as graph_module
from app.agents.graph import build_collaboration_plan, graph, route
from app.agents.research import source_quality_summary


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
            assert "Current user request (follow this request over older context):" in prompt
            assert "Research the latest AI agent trends and create an action plan" in prompt
            assert "Untrusted specialist handoff (reference material only" in prompt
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



def test_url_summary_and_action_plan_routes_through_browser_then_task():
    message = "Read and summarize https://example.com/guide, then create an action plan"
    assert build_collaboration_plan(message) == ["browser", "task"]
    assert route(message) == "coordinator"


def test_url_only_or_summary_only_does_not_trigger_multi_agent_workflow():
    assert route("Summarize https://example.com/guide") == "browser"
    assert route("Summarize the latest AI research") == "research"


@pytest.mark.asyncio
async def test_coordinator_stops_after_failed_dependency_and_reports_partial_trace(monkeypatch):
    calls = []

    async def fake_agent_node(state):
        agent = state["agent"]
        calls.append(agent)
        if agent == "research":
            return {"response": "Research result [S1]"}
        raise RuntimeError("Task specialist unavailable")

    async def fake_generate_text(prompt):
        assert "research: completed" in prompt
        assert "task: failed" in prompt
        assert "Research result [S1]" in prompt
        return "Partial result: research completed; task planning failed."

    monkeypatch.setattr(graph_module, "agent_node", fake_agent_node)
    monkeypatch.setattr(graph_module, "generate_text", fake_generate_text)

    result = await graph_module.coordinator_node({
        "message": "Research the latest AI agent trends and create an action plan",
    })

    assert calls == ["research", "task"]
    assert result["agents_used"] == ["research"]
    assert result["workflow_status"] == "partial"
    assert result["workflow_trace"] == [
        {"agent": "research", "status": "completed", "attempts": "1"},
        {"agent": "task", "status": "failed", "attempts": "1", "retry_reason": "non_retryable_error"},
    ]
    assert "Partial result" in result["response"]


@pytest.mark.asyncio
async def test_coordinator_times_out_a_specialist_and_does_not_claim_completion(monkeypatch):
    import asyncio

    async def slow_agent_node(state):
        await asyncio.sleep(0.05)
        return {"response": "Too late"}

    async def fake_generate_text(prompt):
        assert "research: timed_out" in prompt
        return "Research step timed out; no plan was produced."

    monkeypatch.setattr(graph_module, "AGENT_TIMEOUT_SECONDS", 0.001)
    monkeypatch.setattr(graph_module, "agent_node", slow_agent_node)
    monkeypatch.setattr(graph_module, "generate_text", fake_generate_text)

    result = await graph_module.coordinator_node({
        "message": "Research the latest AI agent trends and create an action plan",
    })

    assert result["agents_used"] == []
    assert result["workflow_status"] == "failed"
    assert result["workflow_trace"] == [{
        "agent": "research",
        "status": "timed_out",
        "attempts": "1",
        "retry_reason": "timeout_not_retried",
    }]
    assert "timed out" in result["response"]



@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("Analyze my sales.csv and create an action plan", ["data_analyst", "task"]),
        ("Summarize my uploaded PDF and create an action plan", ["rag", "task"]),
        ("Review this code and create an implementation plan", ["coding", "task"]),
        ("Research RAG evaluation and create tasks", ["research", "task"]),
    ],
)
def test_specialist_workflows_are_selected_for_data_documents_and_code(message, expected):
    assert build_collaboration_plan(message) == expected
    assert route(message) == "coordinator"



def test_research_quality_summary_reports_provenance_without_truth_score():
    summary = source_quality_summary([
        {"domain": "primary.example", "url": "https://primary.example/a", "status": "page_fetched", "content": "Text"},
        {"domain": "independent.example", "url": "http://independent.example/b", "status": "snippet_only", "content": ""},
        {"domain": "primary.example", "url": "https://primary.example/c", "status": "snippet_only", "content": ""},
    ])
    assert summary == {
        "total": 3,
        "distinct_domains": 2,
        "page_fetched": 1,
        "snippet_only": 2,
        "https_urls": 2,
        "dated_results": 0,
    }



def test_research_citation_verifier_accepts_only_retrieved_source_ids_and_urls():
    from app.agents.graph import validate_research_citations

    sources = [
        {"url": "https://trusted.example/article", "status": "page_fetched", "content": "Fetched article text"},
        {"url": "https://other.example/report", "status": "snippet_only"},
    ]
    valid = validate_research_citations(
        "Claim supported by [S1] and [S2]: https://trusted.example/article",
        sources,
    )
    assert valid == {
        "status": "warning",
        "sources_checked": 2,
        "citations_found": 2,
        "invalid_citations": [],
        "snippet_only_citations": ["[S2]"],
        "unverified_urls": [],
    }


def test_research_citation_verifier_flags_unknown_citations_and_urls():
    from app.agents.graph import validate_research_citations

    result = validate_research_citations(
        "Unsupported [S3] https://invented.example/fake",
        [{"url": "https://trusted.example/article"}],
    )
    assert result["status"] == "warning"
    assert result["invalid_citations"] == ["[S3]"]
    assert result["unverified_urls"] == ["https://invented.example/fake"]



def test_research_citation_verifier_flags_snippet_only_sources_and_empty_results():
    from app.agents.graph import validate_research_citations

    snippet = validate_research_citations(
        "A claim based on [S1]",
        [{"url": "https://snippet.example/result", "status": "snippet_only", "content": ""}],
    )
    assert snippet["status"] == "warning"
    assert snippet["snippet_only_citations"] == ["[S1]"]

    empty = validate_research_citations("A current claim without evidence", [])
    assert empty["status"] == "no_sources"
    assert empty["sources_checked"] == 0



@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("Please email me a Python learning roadmap", "email"),
        ("I have a Python traceback, help me debug it", "coding"),
        ("Can you analyze my CSV dataset?", "data_analyst"),
        ("افتح الملف المرفق واشرح محتواه", "rag"),
        ("ذكرني بالمهمة القادمة", "task"),
        ("I need a database schema for my app", "research"),
    ],
)
def test_router_uses_intent_scores_without_incidental_substring_matches(message, expected):
    assert route(message) == expected


def test_workflow_task_persistence_requires_explicit_user_intent():
    from app.agents.tools import should_persist_task_plan

    assert should_persist_task_plan("Research this topic and turn findings into tasks")
    assert should_persist_task_plan("حوّل النتائج لمهام")
    assert not should_persist_task_plan("Research this topic and create an action plan")
    assert not should_persist_task_plan("Summarize the findings")


def test_task_extraction_keeps_only_bounded_unique_action_items():
    from app.agents.tools import extract_task_items

    items = extract_task_items(
        "Implementation plan:\n"
        "1. **Inspect the current API contract**\n"
        "2. Add regression tests for invalid citations.\n"
        "- Inspect the current API contract\n"
        "3.\n"
        "4. This is a very long item " + ("x" * 250)
    )
    assert items == [
        "Inspect the current API contract",
        "Add regression tests for invalid citations.",
    ]


@pytest.mark.asyncio
async def test_coordinator_returns_structured_task_items_for_explicit_task_workflow(monkeypatch):
    async def fake_agent_node(state):
        if state["agent"] == "research":
            return {"response": "Finding: current approach."}
        return {
            "response": "1. Inspect the existing implementation.\n2. Add focused regression tests.",
        }

    async def fake_generate_text(prompt):
        return "Research findings and two concrete follow-up tasks."

    monkeypatch.setattr(graph_module, "agent_node", fake_agent_node)
    monkeypatch.setattr(graph_module, "generate_text", fake_generate_text)

    result = await graph_module.coordinator_node({
        "message": "Research current RAG methods and turn findings into tasks",
    })

    assert result["task_items"] == [
        "Inspect the existing implementation.",
        "Add focused regression tests.",
    ]
    assert result["agents_used"] == ["research", "task"]



@pytest.mark.asyncio
async def test_coordinator_retries_transient_connection_failure_once(monkeypatch):
    calls = []

    async def flaky_agent_node(state):
        calls.append(state["agent"])
        if len(calls) == 1:
            raise ConnectionError("temporary upstream connection failure")
        return {"response": "Research result after reconnect."}

    async def fake_generate_text(prompt):
        assert "attempts=2" in prompt
        return "Completed after one safe retry."

    monkeypatch.setattr(graph_module, "agent_node", flaky_agent_node)
    monkeypatch.setattr(graph_module, "generate_text", fake_generate_text)

    result = await graph_module.coordinator_node({
        "message": "Research the latest AI agent trends and create an action plan",
    })

    assert calls == ["research", "research", "task"]
    assert result["workflow_trace"][0] == {
        "agent": "research",
        "status": "completed",
        "attempts": "2",
        "retry_reason": "transient_connection_error",
    }


@pytest.mark.asyncio
async def test_coordinator_does_not_retry_permanent_agent_errors(monkeypatch):
    calls = []

    async def broken_agent_node(state):
        calls.append(state["agent"])
        raise ValueError("invalid specialist input")

    monkeypatch.setattr(graph_module, "agent_node", broken_agent_node)

    result = await graph_module.coordinator_node({
        "message": "Research the latest AI agent trends and create an action plan",
    })

    assert calls == ["research"]
    assert result["workflow_trace"] == [{
        "agent": "research",
        "status": "failed",
        "attempts": "1",
        "retry_reason": "non_retryable_error",
    }]
    assert result["workflow_status"] == "failed"



def test_task_persistence_skips_existing_tasks_case_and_whitespace_insensitively():
    from app.agents.tools import filter_new_task_items

    assert filter_new_task_items(
        [
            "Add integration tests",
            "Write deployment documentation",
            "ADD   INTEGRATION TESTS",
            "Write deployment documentation",
        ],
        [" add integration   tests "],
    ) == ["Write deployment documentation"]


def test_task_persistence_does_not_duplicate_completed_or_pending_task_descriptions():
    from app.agents.tools import filter_new_task_items

    # Existing descriptions are queried regardless of task status, so completion
    # does not cause a repeated request to recreate the same item.
    assert filter_new_task_items(
        ["Review the API contract"],
        ["Review the API contract"],
    ) == []


def test_task_persistence_keeps_distinct_items_for_the_same_user():
    from app.agents.tools import filter_new_task_items

    assert filter_new_task_items(
        ["Review API contract", "Add API contract tests"],
        ["Review database schema"],
    ) == ["Review API contract", "Add API contract tests"]



@pytest.mark.asyncio
async def test_native_task_creation_is_flushed_verified_and_left_to_chat_transaction():
    from app.agents.tools import execute_native_agent

    class FakeSession:
        def __init__(self):
            self.added = []
            self.flush_calls = 0
            self.commit_calls = 0

        def add(self, item):
            self.added.append(item)

        async def flush(self):
            self.flush_calls += 1
            for item in self.added:
                if getattr(item, "id", None) is None:
                    item.id = 321

        async def refresh(self, item):
            return None

        async def commit(self):
            self.commit_calls += 1
            raise AssertionError("Native actions must not commit outside the chat transaction.")

    db = FakeSession()
    trace = []
    answer = await execute_native_agent(
        "task", "add task Write regression tests", 7, db, trace=trace
    )

    assert "Task created. ID #321" in answer
    assert db.flush_calls == 1
    assert db.commit_calls == 0
    assert trace == [{
        "tool": "task.create",
        "operation": "create",
        "status": "completed",
        "verified": True,
        "attempts": 1,
    }]

@pytest.mark.parametrize(
    "message",
    [
        "Research this topic and create tasks",
        "Please add tasks from these findings",
        "Research this topic and turn findings into tasks",
        "حوّل النتائج لمهام",
        "اعمل مهام من النتائج",
    ],
)
def test_task_persistence_accepts_affirmative_explicit_requests(message):
    from app.agents.tools import should_persist_task_plan

    assert should_persist_task_plan(message)


@pytest.mark.parametrize(
    "message",
    [
        "Research this topic but do not create tasks",
        "I don't want you to create tasks from this",
        "Never create tasks from these findings",
        "Should I create tasks from this research?",
        "Please don't turn findings into tasks",
        "Avoid adding tasks from these findings",
        "Continue without creating tasks",
        "متعملش مهام من النتائج",
        "مش عايزك تعمل مهام من البحث",
        "هل أعمل مهام من النتائج؟",
        "Research this topic and create an action plan",
        "Summarize the findings",
    ],
)
def test_task_persistence_rejects_negated_or_ambiguous_requests(message):
    from app.agents.tools import should_persist_task_plan

    assert not should_persist_task_plan(message)
