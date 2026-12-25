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


def test_general_conversation_routes_to_registered_general_agent():
    from app.agents.graph import AGENTS, GRAPH_NODES, route

    message = "اشرحلي الفرق بين Machine Learning وDeep Learning بالمصري وباختصار"
    assert route({"message": message}) == "general"
    assert "general" in AGENTS
    assert "general" in GRAPH_NODES
