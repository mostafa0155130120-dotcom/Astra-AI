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


def test_xlsx_analysis_profiles_every_tagged_worksheet():
    from app.agents.data_analysis import build_csv_analysis_context
    import json

    rows = [
        ["__ASTRA_WORKSHEET__", "Sales"],
        ["amount", "region"],
        ["100", "East"],
        ["200", "West"],
        ["__ASTRA_WORKSHEET__", "Costs"],
        ["cost", "department"],
        ["40", "Ops"],
        ["60", "Sales"],
    ]
    report = build_csv_analysis_context([
        ("business.xlsx", [json.dumps(row) for row in rows])
    ])

    assert "worksheet: Sales" in report
    assert "worksheet: Costs" in report
    assert "mean=150" in report
    assert "mean=50" in report


def test_csv_analysis_remains_compatible_without_worksheet_markers():
    from app.agents.data_analysis import build_csv_analysis_context
    import json

    rows = [["score"], ["10"], ["20"]]
    report = build_csv_analysis_context([
        ("scores.csv", [json.dumps(row) for row in rows])
    ])
    assert "Dataset: scores.csv" in report
    assert "mean=15" in report

