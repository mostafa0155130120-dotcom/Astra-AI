from typing import TypedDict

class AstraState(TypedDict, total=False):
    user_id: str
    message: str
    agent: str
    response: str
