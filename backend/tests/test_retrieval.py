from app.agents.retrieval import clean_extracted_text, rank_document_chunks, tokenize


def test_tokenize_removes_common_words_and_keeps_arabic():
    assert tokenize("What is RAG في أسترا؟") == ["rag", "أسترا"]


def test_rank_document_chunks_prefers_matching_content():
    chunks = [
        {"filename": "a.txt", "content": "A short note about cooking."},
        {"filename": "b.txt", "content": "RAG retrieval uses embeddings and ranking."},
        {"filename": "c.txt", "content": "A guide to RAG retrieval and citations."},
    ]
    ranked = rank_document_chunks(chunks, "RAG retrieval citations", limit=2)
    assert [item["filename"] for item in ranked] == ["c.txt", "b.txt"]
    assert ranked[0]["retrieval_score"] > 0


def test_rank_document_chunks_does_not_fall_back_to_unrelated_chunks():
    chunks = [{"content": "The document is about gardening."}]
    assert rank_document_chunks(chunks, "quantum chromodynamics") == []


def test_summary_mode_preserves_document_order():
    chunks = [{"content": "first"}, {"content": "second"}]
    assert rank_document_chunks(chunks, "anything", limit=2, include_all=True) == chunks


def test_clean_extracted_text_repairs_spaced_pdf_words_and_percentages():
    extracted = "C o n v o l u t i o n a l N e u r a l N e t w o r k s 8 7 . 7 6 %"
    cleaned = clean_extracted_text(extracted)
    assert "C o n v o l u t i o n a l" in cleaned
    assert "87.76%" in cleaned


def test_retrieval_matches_ocr_spaced_model_names_and_metrics():
    chunks = [{
        "filename": "Technical_Report_corrected.pdf",
        "file_type": "pdf",
        "page_number": 2,
        "content": "V i T pre-trained models achieve 8 7 . 7 6 % top-1 accuracy; CNN baseline is 8 7 . 5 4 %.",
    }]
    ranked = rank_document_chunks(chunks, "What is the ViT top-1 accuracy 87.76%?", limit=3)
    assert len(ranked) == 1
    assert ranked[0]["page_number"] == 2
    assert "V i T" in ranked[0]["content"]
    assert ranked[0]["retrieval_score"] > 0


def test_retrieval_matches_spaced_gflops_value():
    chunks = [{
        "filename": "report.pdf",
        "file_type": "pdf",
        "page_number": 2,
        "content": "S w i n T r a n s f o r m e r reaches 8 3 . 5 % with 1 5 . 4 G F L O P s.",
    }]
    ranked = rank_document_chunks(chunks, "Swin Transformer 15.4 GFLOPs", limit=2)
    assert len(ranked) == 1
    assert ranked[0]["page_number"] == 2


def test_retrieval_normalizes_arabic_variants_and_builds_sources():
    from app.agents.retrieval import build_document_sources

    chunks = [
        {"filename":"plan.pdf","file_type":"pdf","page_number":3,"content":"تفاصيل المشروع الجديد وموعد التسليم في يناير."},
        {"filename":"other.txt","file_type":"txt","page_number":None,"content":"ملاحظات عن الطبخ والوصفات."},
    ]
    ranked = rank_document_chunks(chunks, "موعد تسليم مشروع", limit=3)
    assert len(ranked) == 1
    assert ranked[0]["filename"] == "plan.pdf"
    sources = build_document_sources(ranked)
    assert sources[0]["type"] == "document"
    assert sources[0]["title"] == "plan.pdf, page 3"
    assert sources[0]["score"] > 0


def test_summary_mode_samples_across_the_entire_document():
    chunks = [{"content": f"page {index}", "page_number": index + 1} for index in range(10)]
    selected = rank_document_chunks(chunks, "summarize report", limit=4, include_all=True)
    assert [item["page_number"] for item in selected] == [1, 4, 7, 10]


def test_compact_matching_removes_ocr_glyph_spacing():
    from app.agents.retrieval import _compact_for_matching
    assert _compact_for_matching("S w i n T r a n s f o r m e r") == "swintransformer"


def test_ocr_spaced_acronym_can_be_retrieved_without_other_matching_words():
    chunks = [{"filename":"report.pdf","page_number":5,"content":"C N N"}]
    ranked = rank_document_chunks(chunks, "CNN", limit=1)
    assert len(ranked) == 1
    assert ranked[0]["page_number"] == 5
