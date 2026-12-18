from app.agents.graph import route


def test_task_intent_wins_over_generic_search_word():
    assert route("Search my tasks and show pending items") == "task"


def test_data_analysis_intent_wins_over_generic_search_word():
    assert route("Search this CSV and analyze the data") == "data_analyst"


def test_url_routes_to_browser():
    assert route("Research this page https://example.com/article") == "browser"


def test_email_and_document_intents_route_to_specialists():
    assert route("Write a professional email to my professor") == "email"
    assert route("Summarize my uploaded PDF document") == "rag"


def test_explicit_rag_request_routes_to_knowledge_agent():
    assert route("Explain RAG retrieval") == "rag"

