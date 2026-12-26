from types import SimpleNamespace
from unittest.mock import AsyncMock
from app.agents import graph as g
from app.agents.data_analysis import build_csv_analysis_context
from app.agents.document_intelligence import chunk_document_pages, chunk_table_rows
from app import main


def test_sheet_boundaries_survive_structured_upload():
    rows = chunk_table_rows([["Product", "Sales"], ["A", 100], ["B", 200]], "Sales")
    rows += chunk_table_rows(
        [["Employee", "Salary"], ["C", 1000], ["D", 2000]], "Payroll"
    )
    report = build_csv_analysis_context(
        [("test.xlsx", [(r["content"], r["structure"]) for r in rows])], "sum Sales"
    )
    assert "Result: 300\n" in report and "3300" not in report
    assert "worksheet: Payroll" in report


def test_section_metadata_filters_administrative_passages():
    rows = chunk_document_pages(
        [
            (i, title + "\n" + "A long paragraph of supporting details. " * 5)
            for i, title in enumerate(
                ["Table of Contents", "Methodology", "References"], 1
            )
        ]
    )
    assert [c["page_number"] for c in main.select_document_overview_chunks(rows)] == [2]


def test_overview_has_per_document_coverage():
    rows = [{"document_id": n, "content": "A" * 150} for n in [1] * 50 + [2] + [3] * 50]
    assert {c["document_id"] for c in main.select_document_overview_chunks(rows)} == {
        1,
        2,
        3,
    }


def test_research_answer_without_citations_cannot_pass():
    check = g.validate_research_citations(
        "An uncited fact.", [{"url": "https://example.org/"}]
    )
    assert check["status"] == "warning"


async def test_graph_retains_checks_and_only_searches_user_request(monkeypatch):
    search = AsyncMock(
        return_value=[
            {
                "url": "https://example.org/",
                "status": "page_fetched",
                "content": "Example",
            }
        ]
    )
    monkeypatch.setattr(g, "collect_research_sources", search)
    monkeypatch.setattr(g, "generate_text", AsyncMock(return_value="Example [S1]"))
    output = await g.graph.ainvoke(
        {
            "message": "latest news\nPRIVATE FILE",
            "original_user_message": "latest news",
            "selected_agent": "research",
        }
    )
    search.assert_awaited_once_with("latest news")
    assert output["quality_checks"]["citations_found"] == 1


async def test_graph_retains_workflow_outcome(monkeypatch):
    monkeypatch.setattr(g, "generate_text", AsyncMock(return_value="1. Write a test."))
    result = await g.graph.ainvoke({"message": "Review this code and create tasks"})
    assert result["workflow_status"] == "completed"
    assert result["workflow_trace"][-1]["agent"] == "task"


async def test_precise_followup_does_not_repeat_overview(monkeypatch):
    rows = [
        (
            SimpleNamespace(
                id=i,
                document_id=1,
                page_number=i,
                content="Unrelated paragraph. " * 8 if i != 8 else "Accuracy: 87.76%",
            ),
            "test.pdf",
            "pdf",
        )
        for i in range(1, 24)
    ]
    db = SimpleNamespace(
        execute=AsyncMock(return_value=SimpleNamespace(all=lambda: rows))
    )
    monkeypatch.setattr(main, "embed_texts", AsyncMock(return_value=None))
    context, _ = await main.retrieve_document_context(
        db,
        1,
        "explain the file exact accuracy?",
        document_ids=[1],
        current_request="exact accuracy?",
    )
    assert "87.76%" in context


def test_bounded_math():
    from app.agents.calculator import calculate

    assert calculate("احسب (٥+٣)×٢") == "16"
    assert calculate("calculate 2^10 / 2") == "512"
    assert calculate("1/0") is None
    assert calculate("3**999999") is None
    assert calculate("print(42)") is None


def test_scanned_pdf_and_image():
    import shutil, pytest
    from PIL import Image, ImageDraw, ImageFont
    from io import BytesIO
    from app.agents.ingestion import parse_file

    if not all(shutil.which(x) for x in ["pdftoppm", "tesseract"]):
        pytest.skip("OCR binaries required")
    image = Image.new("RGB", (1100, 400), "white")
    ImageDraw.Draw(image).text(
        (52, 120),
        "Astra optical test 7394",
        font=ImageFont.load_default(size=65),
        fill="black",
    )
    for ext in ["png", "pdf"]:
        buf = BytesIO()
        image.save(buf, format=ext.upper())
        rows = parse_file(
            buf.getvalue(), "scan." + ext, None, None, main._extract_pdf_page_text
        )
        assert "7394" in rows[0]["content"]


def test_editor_downloads_reopen_with_content():
    from io import BytesIO
    from docx import Document
    from openpyxl import load_workbook
    from pptx import Presentation
    from app.api.artifacts import export, Export

    def render(fmt):
        return BytesIO(
            export(
                Export(format=fmt, text="# تقرير\n|Item|Value|\n|---|---|\n|A|=1+1|"),
                user=object(),
            ).body
        )

    assert Document(render("docx")).paragraphs[0].text == "تقرير"
    assert Presentation(render("pptx")).slides[0].shapes.title.text == "تقرير"
    assert load_workbook(render("xlsx")).active["B3"].value == "'=1+1"
    assert b"'=1+1" in render("csv").getvalue()


async def test_multi_query_search_and_multi_url_browser(monkeypatch):
    from app.agents import research

    async def collect(q):
        return [
            {
                "title": q,
                "url": "https://example.org/" + str(len(q)),
                "domain": "example.org",
                "snippet": "Evidence",
                "status": "page_fetched",
            }
        ]

    monkeypatch.setattr(research, "collect_research_sources", collect)
    assert len(await research.deep_research("deep research on tokens")) == 3

    async def fetch(url):
        return {"title": "Document", "url": url, "text": "body " + url}

    monkeypatch.setattr(g, "fetch_webpage", fetch)
    model = AsyncMock(return_value="Two references.")
    monkeypatch.setattr(g, "generate_text", model)
    await g.agent_node(
        {
            "agent": "browser",
            "message": "compare https://one.example https://two.example",
        }
    )
    assert "body https://two.example" in model.await_args.args[0]


def test_pdf_admin_and_decimal_columns():
    from app.agents.retrieval import clean_extracted_text

    assert clean_extracted_text("77.9 − 76.5 1.4 points") == "77.9 − 76.5 1.4 points"
    assert clean_extracted_text("8 7 . 7 6 %") == "87.76%"
    pages = [
        (1, "Student ID submitted for course " + "metadata " * 22),
        (2, "Abstract\n" + "These are key results. " * 10),
        (3, "ii\nList of Figures\n" + "Figure one .... " * 12),
        (4, "Results\n" + "The data show a clear pattern. " * 12),
    ]
    selected = main.select_document_overview_chunks(chunk_document_pages(pages))
    assert [x["page_number"] for x in selected] == [2, 4]


async def test_no_remote_ai_when_key_left_in_environment(monkeypatch):
    import pytest
    from app import llm
    from app.agents import embeddings

    monkeypatch.setattr(llm.settings, "local_model", None)
    monkeypatch.setattr(llm.settings, "google_api_key", "unused")
    monkeypatch.setattr(llm.settings, "allow_remote_ai", False)
    with pytest.raises(llm.ModelUnavailable):
        await llm.generate_text("private")
    assert not embeddings.embeddings_enabled()


def test_exact_aggregates_and_group_chart():
    from app.agents.data_analysis import answer_table_question

    rows = [
        ["City", "Sales"],
        ["A", "10"],
        ["B", "12"],
        ["A", "13"],
        ["B", "15"],
        ["A", "100"],
    ]
    tables = []
    answer = answer_table_question("data", rows, "median Sales by City", tables)
    assert "Result: 13\n" in answer
    assert tables[0]["points"] == [
        {"label": "A", "value": 13, "count": 3},
        {"label": "B", "value": 13.5, "count": 2},
    ]
    assert "Result: 3\n" in answer_table_question("data", rows, "IQR Sales")
    assert "source row 5" in answer_table_question(
        "data", rows, "max Sales where City=B"
    )
    assert not answer_table_question("data", rows, "summarize Sales")


def test_round_trip_slide_sources_json_and_docx_order():
    from app.agents.ingestion import parse_file
    from app.api.artifacts import export, Export
    from docx import Document
    from io import BytesIO

    body = export(
        Export(format="pptx", text="# First\nHi\n# Second\nData"), user=object()
    ).body
    slides = parse_file(body, "slides.pptx", None, None, None)
    assert slides[1]["page_number"] == 2 and "Data" in slides[1]["content"]
    result = parse_file(
        '{"label":"بيانات"}'.encode(), "data.json", main._decode_text_bytes, None, None
    )
    assert "بيانات" in result[0]["content"]
    doc = Document()
    doc.add_paragraph("Before")
    doc.add_table(1, 1).cell(0, 0).text = "Table"
    doc.add_paragraph("After")
    stream = BytesIO()
    doc.save(stream)
    assert main._extract_docx_text(stream.getvalue()).splitlines() == [
        "Before",
        "Table",
        "After",
    ]
