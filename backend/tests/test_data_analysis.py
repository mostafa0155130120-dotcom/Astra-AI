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
