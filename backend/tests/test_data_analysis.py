from app.agents.data_analysis import analyze_csv_rows, build_csv_analysis_context, decode_csv_rows


def test_decode_csv_rows():
    rows = decode_csv_rows(['["name", "score"]', '["Mona", "10"]'])
    assert rows == [["name", "score"], ["Mona", "10"]]


def test_analyze_csv_rows_calculates_numeric_statistics():
    report = analyze_csv_rows(
        "grades.csv",
        [["student", "score"], ["Ali", "10"], ["Mona", "20"], ["Sara", "30"]],
    )
    assert "Rows: 3" in report
    assert "mean=20" in report
    assert "median=20" in report
    assert "min=10" in report
    assert "max=30" in report


def test_analyze_csv_rows_summarizes_categories():
    report = analyze_csv_rows(
        "students.csv",
        [["city"], ["Cairo"], ["Cairo"], ["Giza"]],
    )
    assert "Cairo (2)" in report
    assert "unique=2" in report


def test_build_csv_analysis_context_skips_invalid_rows():
    report = build_csv_analysis_context([("data.csv", ["not json", '["x"]', '["x","1"]'])])
    assert "Dataset: data.csv" in report


from app.agents.document_intelligence import chunk_table_rows
from app.agents.data_analysis import answer_table_question


def test_structured_table_chunks_feed_profile_and_query_calculations():
    chunks = chunk_table_rows(
        [["City", "Score"], ["Cairo", "10"], ["Giza", "20"], ["Cairo", "30"]],
        "Students",
    )
    serialized = [(item["content"], item["structure"]) for item in chunks]
    report = build_csv_analysis_context([("scores.csv", serialized)], query="average Score by City")
    assert "Dataset: scores.csv" in report
    assert "Result: 20" in report
    assert "Grouped by: City" in report
    assert "Cairo: 20 (n=2)" in report
    assert "Giza: 20 (n=1)" in report


def test_structured_table_calculations_support_arabic_sum_and_grouping():
    rows = [
        ["القسم", "الإيراد"],
        ["مبيعات", "100"],
        ["دعم", "50"],
        ["مبيعات", "25"],
    ]
    report = answer_table_question("finance.csv", rows, "ما مجموع الإيراد حسب القسم؟")
    assert "Operation: sum" in report
    assert "Result: 175" in report
    assert "Grouped by: القسم" in report
    assert "مبيعات: 125" in report


def test_structured_table_count_and_missing_column_are_explicit():
    rows = [["Name", "Score"], ["A", "10"], ["B", "20"]]
    assert "row count = 2" in answer_table_question("scores.csv", rows, "How many rows?")
    report = answer_table_question("scores.csv", rows, "sum Revenue")
    assert "was not run" in report
    assert "Name, Score" in report


def test_legacy_serialized_csv_rows_remain_supported():
    report = build_csv_analysis_context([
        ("legacy.csv", ['["student", "score"]', '["Ali", "10"]', '["Mona", "20"]'])
    ], query="sum score")
    assert "Result: 30" in report
