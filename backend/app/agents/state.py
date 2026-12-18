from typing import TypedDict


class AstraState(TypedDict, total=False):
    user_id: str
    message: str
    handoff_context: str
    memory_context: str
    conversation_history: list[dict[str, str]]
    selected_agent: str
    orchestrate: bool
    agent: str
    response: str
    agents_used: list[str]
    workflow_trace: list[dict[str, str]]
    workflow_status: str
    quality_checks: dict
    research_sources: list[dict[str, str]]
    task_items: list[str]

