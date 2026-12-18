from app.agents.document_intelligence import (
    chunk_document_pages,
    chunk_table_rows,
    chunk_text_blocks,
)


def test_pdf_like_text_keeps_page_and_heading_context():
    chunks = chunk_document_pages([
        (1, "1. Introduction\n" + ("A useful paragraph about retrieval systems. " * 8)),
        (2, "2. Evaluation\n" + ("Evaluation measures ranking quality and relevance. " * 8)),
    ])
    assert chunks
    assert chunks[0]["page_number"] == 1
    assert chunks[0]["structure"]["section"] == "1. Introduction"
    assert any(item["page_number"] == 2 and item["structure"]["section"] == "2. Evaluation" for item in chunks)


def test_table_rows_preserve_header_value_relationships():
    chunks = chunk_table_rows(
        [["Name", "Score"], ["Astra", 95], ["Orion", 88]],
        "Results",
    )
    assert len(chunks) == 2
    assert "Name: Astra" in chunks[0]["content"]
    assert "Score: 95" in chunks[0]["content"]
    assert chunks[0]["structure"]["kind"] == "table_row"
    assert chunks[0]["structure"]["row_number"] == 2
    assert chunks[0]["structure"]["section"] == "Results"


def test_text_chunking_splits_large_paragraphs_and_keeps_section():
    text = " ".join(["semantic retrieval preserves context"] * 180)
    chunks = chunk_text_blocks([
        {"page_number": 4, "kind": "heading", "text": "Retrieval"},
        {"page_number": 4, "kind": "paragraph", "text": text},
    ], max_chars=300, overlap=40)
    assert len(chunks) > 1
    assert all(chunk["structure"]["section"] == "Retrieval" for chunk in chunks)
    assert all(chunk["page_number"] == 4 for chunk in chunks)

