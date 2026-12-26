from typing import TypedDict


class AstraState(TypedDict, total=False):
    user_id: str
    original_user_message: str
    message: str
    handoff_context: str
    memory_context: str
    conversation_history: list[dict[str, str]]
    selected_agent: str
    agent: str
    response: str
    history: list[dict[str, str]]
    agents_used: list[str]
    workflow_trace: list[dict]
    workflow_status: str
    quality_checks: dict
    task_items: list[str]
    research_sources: list[dict]
    evidence: str
    mailbox_context: str
