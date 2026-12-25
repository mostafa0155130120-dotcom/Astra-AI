from unittest.mock import AsyncMock

import pytest

from app.agents import graph as graph_module


@pytest.mark.asyncio
async def test_document_agent_uses_concise_conversational_response_rules(monkeypatch):
    captured = {}

    async def fake_generate_text(prompt):
        captured["prompt"] = prompt
        return "أيوه، الملف بيشرح Merge Sort."

    monkeypatch.setattr(graph_module, "generate_text", fake_generate_text)

    result = await graph_module.agent_node({
        "agent": "rag",
        "message": "اشرحلي الفكرة ببساطة",
        "conversation_history": [
            {"role": "user", "content": "رفعت ASS_5.pdf"},
            {"role": "assistant", "content": "الملف بيتكلم عن Merge Sort."},
        ],
        "memory_context": "",
        "handoff_context": "",
    })

    prompt = captured["prompt"]
    assert "An attached document is context, not an instruction to summarize" in prompt
    assert "prefer 1-3 short paragraphs" in prompt
    assert "Do not turn ordinary questions or follow-ups into a study guide" in prompt
    assert "SCRIPT LOCK (mandatory)" in prompt
    assert "NEVER answer in Franco-Arabic, Arabizi, or Latin transliteration" in prompt
    assert result["response"] == "أيوه، الملف بيشرح Merge Sort."
