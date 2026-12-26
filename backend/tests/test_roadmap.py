from types import SimpleNamespace
from unittest.mock import AsyncMock
from app.agents import graph as g
from app.agents.data_analysis import build_csv_analysis_context
from app.agents.document_intelligence import chunk_document_pages, chunk_table_rows
from app import main


def test_sheet_boundaries_survive_structured_upload():
    rows = chunk_table_rows([["Product", "Sales"], ["A", 100], ["B", 200]], "Sales")
    rows += chunk_table_rows([["Employee", "Salary"], ["C", 1000], ["D", 2000]], "Payroll")
    report = build_csv_analysis_context([("test.xlsx", [(r["content"],r["structure"]) for r in rows])], "sum Sales")
    assert "Result: 300\n" in report and "3300" not in report
    assert "worksheet: Payroll" in report


def test_section_metadata_filters_administrative_passages():
    rows = chunk_document_pages([(i, title+"\n"+"A long paragraph of supporting details. "*5)
        for i,title in enumerate(["Table of Contents","Methodology","References"],1)])
    assert [c["page_number"] for c in main.select_document_overview_chunks(rows)] == [2]


def test_overview_has_per_document_coverage():
    rows = [{"document_id": n, "content":"A"*150} for n in [1]*50+[2]+[3]*50]
    assert {c["document_id"] for c in main.select_document_overview_chunks(rows)} == {1,2,3}


def test_research_answer_without_citations_cannot_pass():
    check = g.validate_research_citations("An uncited fact.", [{"url":"https://example.org/"}])
    assert check["status"] == "warning"


async def test_graph_retains_checks_and_only_searches_user_request(monkeypatch):
    search = AsyncMock(return_value=[{"url":"https://example.org/", "status":"page_fetched","content":"Example"}])
    monkeypatch.setattr(g, "collect_research_sources", search)
    monkeypatch.setattr(g, "generate_text", AsyncMock(return_value="Example [S1]"))
    output = await g.graph.ainvoke({"message":"latest news\nPRIVATE FILE", "original_user_message":"latest news", "selected_agent":"research"})
    search.assert_awaited_once_with("latest news")
    assert output["quality_checks"]["citations_found"] == 1


async def test_graph_retains_workflow_outcome(monkeypatch):
    monkeypatch.setattr(g, "generate_text", AsyncMock(return_value="1. Write a test."))
    result = await g.graph.ainvoke({"message":"Review this code and create tasks"})
    assert result["workflow_status"] == "completed"
    assert result["workflow_trace"][-1]["agent"] == "task"


async def test_precise_followup_does_not_repeat_overview(monkeypatch):
    rows = [(SimpleNamespace(id=i,document_id=1,page_number=i,content="Unrelated paragraph. "*8 if i!=8 else "Accuracy: 87.76%"),"test.pdf","pdf") for i in range(1,24)]
    db = SimpleNamespace(execute=AsyncMock(return_value=SimpleNamespace(all=lambda: rows)))
    monkeypatch.setattr(main, "embed_texts", AsyncMock(return_value=None))
    context,_=await main.retrieve_document_context(db,1,"explain the file exact accuracy?",document_ids=[1],current_request="exact accuracy?")
    assert "87.76%" in context
