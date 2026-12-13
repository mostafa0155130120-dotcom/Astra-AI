from app.agents.data_analysis import analyze_csv_rows


def test_csv_profile_reports_missing_values_and_duplicate_rows():
    report = analyze_csv_rows(
        "quality.csv",
        [
            ["name", "score"],
            ["Ali", "10"],
            ["Mona", ""],
            ["Ali", "10"],
        ],
    )
    assert "Duplicate rows: 1" in report
    assert "missing=1" in report


def test_csv_profile_reports_pearson_correlation_for_aligned_numeric_columns():
    report = analyze_csv_rows(
        "correlation.csv",
        [
            ["hours", "score"],
            ["1", "10"],
            ["2", "20"],
            ["3", "30"],
        ],
    )
    assert "hours vs score: r=1.000 (n=3)" in report
    assert "not causation" in report
