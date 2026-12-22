from typing import Any, TypedDict


class AstraState(TypedDict, total=False):
    user_id: str
    message: str
    user_message: str
    context: str
    selected_agent: str
    agent: str
    routing_reason: str
    secondary_agents: list[str]
    response: str
    language: str
    sources: list[dict[str, Any]]
    warnings: list[str]
    trace: list[dict[str, Any]]
