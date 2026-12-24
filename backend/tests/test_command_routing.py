import pytest
from app.agents.graph import route
from app.agents.commands import TASK_COMPLETE

@pytest.mark.parametrize("message,agent", [
    ("add task research AI papers", "task"),
    ("add task finish chapter 3", "task"),
    ("Remember that my email is a@b.com", "memory"),
    ("أنجز المهمة رقم 3", "task"),
    ("Tell me about planets", "research"),
    ("update my profile", "research"),
])
def test_route(message, agent):
    assert route(message) == agent

def test_create_does_not_complete():
    assert not TASK_COMPLETE.search("add task finish chapter 3")
    assert TASK_COMPLETE.search("mark task 3 as done").group(1) == "3"
