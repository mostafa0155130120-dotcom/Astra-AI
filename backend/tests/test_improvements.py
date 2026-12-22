import asyncio
from types import SimpleNamespace

import pytest

from app.agents import graph as agent_graph
from app.agents import research
from app.agents.retrieval import build_document_sources, rank_document_chunks
from app.agents.tools import execute_native_agent, retrieve_relevant_memories
from app import llm
from app.main import _decode_text_bytes, _extract_pdf_page_text


def test_word_boundary_routing_avoids_false_positives():
    # "explain" contains "plan" and "profile" contains "file"; neither should hijack routing.
    assert agent_graph.route("Please explain how my user profile works") == "research"
    assert agent_graph.route("Write a Python function to parse CSV") in {"coding", "data_analyst"}
    assert agent_graph.route("Check the status of my task list") == "task"


def test_analyze_intent_detects_secondary_task_handoff():
    intent = agent_graph.analyze_intent("Summarize my PDF report and create an action plan of tasks")
    assert intent["agent"] == "rag"
    assert "task" in intent["secondary_agents"]


def test_arabic_language_preserved_when_english_context_is_injected(monkeypatch):
    captured = {}

    async def fake_generate(prompt):
        captured["prompt"] = prompt
        return "هذا ملخص بالعربية"

    monkeypatch.setattr(agent_graph, "generate_text", fake_generate)

    long_english_context = (
        "Use only the following retrieved excerpts from this user's uploaded files as supporting evidence. "
        "Cite each claim with the exact filename and page label. "
        "Statistics computed deterministically: mean=42, median=40, min=10, max=99, rows=120."
    ) * 5

    result = asyncio.run(
        agent_graph.agent_node({
            "agent": "rag",
            "user_message": "لخص لي الملف المرفوع بالعربي",
            "message": "لخص لي الملف المرفوع بالعربي",
            "context": long_english_context,
            "sources": [{"id": "doc-1", "type": "document", "title": "notes.pdf, page 1"}],
        })
    )

    assert result["language"] == "Arabic"
    assert "required response language is Arabic" in captured["prompt"]
    assert result["sources"][0]["title"] == "notes.pdf, page 1"


def test_research_cleans_query_dedupes_urls_and_caches(monkeypatch):
    research._SEARCH_CACHE.clear()
    calls = []

    def fake_search(query):
        calls.append(query)
        return [
            {
                "title": "Open AI Model Guide",
                "url": "https://example.com/guide/?utm_source=test",
                "snippet": "Detailed overview of open-weight AI models released recently.",
            },
            {
                "title": "Duplicate Guide",
                "url": "https://example.com/guide/",
                "snippet": "Should be deduplicated.",
            },
            {
                "title": "Secondary note",
                "url": "https://other.example/models",
                "snippet": "More info.",
            },
        ]

    monkeypatch.setattr(research, "_search_sync", fake_search)

    first = asyncio.run(
        research.search_web_with_status("Could you please search for open-weight AI models?")
    )
    second = asyncio.run(
        research.search_web_with_status("search for open-weight AI models")
    )

    assert first["status"] == "ok"
    assert first["query"] == "open-weight AI models"
    assert first["cached"] is False
    assert len(first["results"]) == 2
    assert second["cached"] is True
    assert len(calls) == 1

    sources = research.build_web_sources(first["results"])
    assert sources[0]["type"] == "web"
    assert sources[0]["domain"] == "example.com"


def test_research_reports_timeout_status(monkeypatch):
    research._SEARCH_CACHE.clear()

    def slow_search(query):
        raise asyncio.TimeoutError()

    monkeypatch.setattr(research, "_search_sync", slow_search)
    outcome = asyncio.run(research.search_web_with_status("unique timeout query 12345"))
    assert outcome["status"] == "timeout"
    assert outcome["results"] == []
    assert outcome["error"]


def test_retrieval_normalizes_arabic_variants_and_builds_sources():
    chunks = [
        {
            "filename": "plan.pdf",
            "file_type": "pdf",
            "page_number": 3,
            "content": "تفاصيل المشروع الجديد وموعد التسليم في يناير.",
        },
        {
            "filename": "other.txt",
            "file_type": "txt",
            "page_number": None,
            "content": "ملاحظات عن الطبخ والوصفات.",
        },
    ]
    # Query omits definite article 'ال' and uses slightly different wording.
    ranked = rank_document_chunks(chunks, "موعد تسليم مشروع", limit=3)
    assert len(ranked) == 1
    assert ranked[0]["filename"] == "plan.pdf"

    sources = build_document_sources(ranked)
    assert sources[0]["type"] == "document"
    assert sources[0]["title"] == "plan.pdf, page 3"
    assert sources[0]["score"] > 0


def test_decode_text_bytes_supports_arabic_cp1256():
    arabic = "مرحبا بالعالم"
    raw = arabic.encode("cp1256")
    assert _decode_text_bytes(raw) == arabic


def test_llm_missing_key_message_is_localized(monkeypatch):
    monkeypatch.setattr(llm.settings, "google_api_key", None)
    ar = asyncio.run(llm.generate_text_with_meta("مرحبا", target_language="Arabic"))
    en = asyncio.run(llm.generate_text_with_meta("Hello", target_language="English"))
    assert ar["ok"] is False and "GOOGLE_API_KEY" in ar["text"] and "مفتاح" in ar["text"]
    assert en["ok"] is False and "GOOGLE_API_KEY" in en["text"] and "not configured" in en["warning"]


class _FakeScalars:
    def __init__(self, values):
        self.values = values

    def __iter__(self):
        return iter(self.values)


class _FakeDb:
    def __init__(self, memories=None):
        self.memories = memories or []
        self.added = None
        self.commits = 0

    def add(self, item):
        self.added = item

    async def commit(self):
        self.commits += 1

    async def refresh(self, item):
        item.id = 99

    async def scalars(self, statement):
        return _FakeScalars(self.memories)


@pytest.mark.asyncio
async def test_retrieve_relevant_memories_matches_arabic_normalized():
    memories = [
        SimpleNamespace(id=1, category="project", content="مشروع Astra AI يستخدم FastAPI"),
        SimpleNamespace(id=2, category="general", content="أفضل شرب القهوة صباحا"),
    ]
    matches = await retrieve_relevant_memories(_FakeDb(memories), 1, "تفاصيل المشروع Astra")
    assert len(matches) == 1
    assert matches[0]["id"] == 1


@pytest.mark.asyncio
async def test_arabic_task_priority_detection():
    db = _FakeDb()
    response = await execute_native_agent("task", "أضف لي مهمة عاجل تسليم التقرير", 5, db)
    assert db.commits == 1
    assert db.added.priority == 5
    assert "#99" in response


def test_pdf_extraction_prefers_layout_when_plain_text_has_spaced_glyphs():
    class FakePage:
        def extract_text(self, extraction_mode=None):
            if extraction_mode == "layout":
                return "CNN compares with Vision Transformer and reports 87.76% accuracy."
            return "C N N c o m p a r e s w i t h V i s i o n T r a n s f o r m e r"

    assert _extract_pdf_page_text(FakePage()) == "CNN compares with Vision Transformer and reports 87.76% accuracy."
