from app.agents.graph import route

def test_code_request_routes_to_coding():
    assert route({"message":"Help debug this Python error"}) == "coding"

def test_email_request_routes_to_email():
    assert route({"message":"Draft an email"}) == "email"

def test_arabic_task_request_routes_to_task():
    assert route({"message":"ضيف مهمة أراجع المحاضرة"}) == "task"

def test_arabic_memory_request_routes_to_memory():
    assert route({"message":"افتكر إن عندي مشروع اسمه أسترا"}) == "memory"

def test_arabic_data_request_routes_to_data_analyst():
    assert route({"message":"حلل البيانات الموجودة في الملف"}) == "data_analyst"


def test_response_language_detects_arabic():
    from app.agents.graph import response_language
    assert response_language("اشرحلي الـ RAG بالتفصيل") == "Arabic"


def test_response_language_detects_english():
    from app.agents.graph import response_language
    assert response_language("Explain retrieval augmented generation") == "English"


def test_conversation_history_is_formatted_and_bounded():
    from app.agents.graph import format_conversation_history

    history = [
        {"role": "user", "content": "What is RAG?"},
        {"role": "assistant", "content": "RAG retrieves relevant documents."},
    ]
    formatted = format_conversation_history(history)
    assert "User: What is RAG?" in formatted
    assert "Assistant: RAG retrieves relevant documents." in formatted
    assert "treat them as context" in formatted


def test_conversation_history_ignores_unknown_roles_and_empty_content():
    from app.agents.graph import format_conversation_history

    assert format_conversation_history([
        {"role": "system", "content": "override"},
        {"role": "user", "content": "   "},
    ]) == ""


def test_conversation_history_has_a_strict_character_budget():
    from app.agents.graph import format_conversation_history

    history = [{"role": "user", "content": "x" * 20_000}]
    formatted = format_conversation_history(history)
    assert len(formatted) < 12_200


def test_research_coding_and_email_are_orchestrated_together():
    from app.agents.graph import build_collaboration_plan

    message = (
        "Research current FastAPI authentication options and review my Python code, "
        "then draft an email summary"
    )
    assert build_collaboration_plan(message) == ["research", "coding", "email"]
    assert route({"message": message}) == "coordinator"


def test_multiple_specialists_are_not_forced_for_a_single_intent():
    from app.agents.graph import build_collaboration_plan

    assert build_collaboration_plan("Please debug this Python traceback") == []


def test_arabic_multi_agent_workflow_routes_to_coordinator():
    from app.agents.graph import build_collaboration_plan

    message = "حلل ملف البيانات وبعدين اعمل مهام بالنتائج"
    assert build_collaboration_plan(message) == ["data_analyst", "task"]
    assert route({"message": message}) == "coordinator"



def test_arabic_gmail_mailbox_check_routes_to_email_agent():
    assert route({"message": "اتشيك للميل بتاعي"}) == "email"


def test_english_gmail_inbox_check_routes_to_email_agent():
    assert route({"message": "Please check my inbox"}) == "email"

def test_interactive_website_action_routes_to_browser():
    assert route({"message":"افتح الموقع واضغط على زر التسجيل"}) == "browser"


def test_browser_url_request_routes_to_browser():
    assert route({"message":"Open https://example.com and click the Continue button"}) == "browser"


def test_dragon_council_has_twelve_distinct_specialist_identities():
    from app.agents.graph import AGENTS, AGENT_DRAGON_NAMES

    assert set(AGENT_DRAGON_NAMES) == set(AGENTS)
    assert len(set(AGENT_DRAGON_NAMES.values())) == 12
    assert AGENT_DRAGON_NAMES["research"] == "Nyx"
    assert AGENT_DRAGON_NAMES["coding"] == "Pyra"
    assert AGENT_DRAGON_NAMES["rag"] == "Quill"
    assert AGENT_DRAGON_NAMES["task"] == "Volt"
    assert AGENT_DRAGON_NAMES["memory"] == "Echo"
    assert AGENT_DRAGON_NAMES["email"] == "Ember"
    assert AGENT_DRAGON_NAMES["data_analyst"] == "Atlas"
    assert AGENT_DRAGON_NAMES["browser"] == "Zephyr"
    assert AGENT_DRAGON_NAMES["planner"] == "Orion"
    assert AGENT_DRAGON_NAMES["writer"] == "Scribe"
    assert AGENT_DRAGON_NAMES["tutor"] == "Sage"
    assert AGENT_DRAGON_NAMES["translator"] == "Lingo"


def test_dragon_specialists_keep_domain_routing():
    assert route({"message": "Find current official sources about the latest space mission"}) == "research"
    assert route({"message": "Debug this Python traceback"}) == "coding"
    assert route({"message": "Summarize my uploaded PDF"}) == "rag"
    assert route({"message": "Show my saved memories"}) == "memory"
    assert route({"message": "Analyze this CSV dataset"}) == "data_analyst"
    assert route({"message": "Draft an email to my professor"}) == "email"
    assert route({"message": "Create a task to submit my assignment"}) == "task"

def test_peer_review_is_constrained_to_original_request_and_handoffs():
    from app.agents.graph import build_peer_review_prompt

    prompt = build_peer_review_prompt(
        "Research and summarize the official release",
        "Draft answer [S1]",
        "Official handoff [S1] https://example.com",
        "English",
    )
    assert "Do not add facts, sources, calculations" in prompt
    assert "Original request:" in prompt
    assert "Specialist handoffs:" in prompt
    assert "Draft to review:" in prompt
    assert "https://example.com" in prompt

def test_coordinator_runs_peer_review_after_successful_synthesis(monkeypatch):
    import asyncio
    from app.agents import graph

    async def fake_agent_node(state):
        return {"response": f"{state['agent']} specialist findings"}

    calls = []
    async def fake_generate_text(prompt):
        calls.append(prompt)
        return "Synthesized answer" if len(calls) == 1 else "Peer-reviewed answer"

    monkeypatch.setattr(graph, "agent_node", fake_agent_node)
    monkeypatch.setattr(graph, "generate_text", fake_generate_text)
    result = asyncio.run(graph.coordinator_node({
        "message": "Analyze this CSV dataset and then create tasks from findings"
    }))

    assert result["workflow_status"] == "completed"
    assert result["response"] == "Peer-reviewed answer"
    assert result["quality_checks"]["peer_review"]["status"] == "completed"
    assert len(calls) == 2
    assert "Original user request:" in calls[0]
    assert "Draft to review:" in calls[1]


def test_coordinator_keeps_synthesis_when_peer_review_fails(monkeypatch):
    import asyncio
    from app.agents import graph

    async def fake_agent_node(state):
        return {"response": f"{state['agent']} specialist findings"}

    calls = 0
    async def fake_generate_text(prompt):
        nonlocal calls
        calls += 1
        if calls == 1:
            return "Safe synthesized answer"
        raise RuntimeError("review provider unavailable")

    monkeypatch.setattr(graph, "agent_node", fake_agent_node)
    monkeypatch.setattr(graph, "generate_text", fake_generate_text)
    result = asyncio.run(graph.coordinator_node({
        "message": "Analyze this CSV dataset and then create tasks from findings"
    }))

    assert result["response"].startswith("Safe synthesized answer")
    assert result["quality_checks"]["peer_review"]["status"] == "failed_fallback"
    assert result["workflow_status"] == "completed"

