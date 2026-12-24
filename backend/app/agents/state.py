from typing import TypedDict

class AstraState(TypedDict, total=False):
    user_id: str
    message: str
    selected_agent: str
    agent: str
    response: str
    history: list[dict[str, str]]
