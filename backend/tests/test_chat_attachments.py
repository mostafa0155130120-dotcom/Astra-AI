import pytest
from pydantic import ValidationError

from app.schemas import ChatRequest


def test_chat_request_accepts_bounded_attachment_ids():
    payload = ChatRequest(message="Explain this file", attachment_ids=[3, 7])
    assert payload.attachment_ids == [3, 7]


def test_chat_request_rejects_more_than_ten_attachments():
    with pytest.raises(ValidationError):
        ChatRequest(message="Review these", attachment_ids=list(range(1, 12)))


def test_chat_request_defaults_to_no_attachments():
    payload = ChatRequest(message="Hello")
    assert payload.attachment_ids == []
