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


def test_filtered_aggregate_only_uses_matching_rows():
    rows = [
        ["City", "Score"],
        ["Cairo", "10"],
        ["Giza", "20"],
        ["Cairo", "30"],
    ]
    report = answer_table_question("scores.csv", rows, "sum Score where City = Cairo")
    assert "Result: 40" in report
    assert "Valid numeric values: 2 of 2 rows" in report
    assert "City = cairo" in report


def test_numeric_comparison_filter_is_applied_before_average():
    rows = [
        ["City", "Score"],
        ["Cairo", "10"],
        ["Giza", "20"],
        ["Cairo", "30"],
    ]
    report = answer_table_question("scores.csv", rows, "average Score where Score >= 20")
    assert "Result: 25" in report
    assert "Valid numeric values: 2 of 2 rows" in report


def test_top_n_returns_ranked_rows_and_respects_explicit_filter():
    rows = [
        ["City", "Score"],
        ["Cairo", "10"],
        ["Giza", "40"],
        ["Cairo", "30"],
        ["Alex", "20"],
    ]
    report = answer_table_question("scores.csv", rows, "top 2 by Score where City = Cairo")
    assert "Top 2 rows ranked by Score" in report
    assert "Cairo | 30" in report
    assert "Cairo | 10" in report
    assert "Giza | 40" not in report


def test_top_n_requires_an_explicit_numeric_ranking_column():
    rows = [["City", "Score"], ["Cairo", "10"], ["Giza", "20"]]
    report = answer_table_question("scores.csv", rows, "top 2")
    assert "name the ranking column" in report


def test_arabic_top_n_and_numeric_filter_are_supported():
    rows = [
        ["القسم", "الإيراد"],
        ["مبيعات", "100"],
        ["دعم", "50"],
        ["مبيعات", "250"],
    ]
    report = answer_table_question(
        "finance.csv", rows, "أعلى 2 حسب الإيراد حيث الإيراد >= 100"
    )
    assert "Top 2 rows ranked by الإيراد" in report
    assert "مبيعات | 250" in report
    assert "مبيعات | 100" in report


def test_bottom_n_ranks_lowest_values_and_keeps_missing_values_last():
    rows = [
        ["Student", "Score"],
        ["Ali", "30"],
        ["Mona", "10"],
        ["Sara", ""],
        ["Omar", "20"],
    ]
    report = answer_table_question("scores.csv", rows, "lowest 2 by Score")
    assert "Bottom 2 rows ranked by Score (ascending)" in report
    assert "Mona | 10" in report
    assert "Omar | 20" in report
    assert "Ali | 30" not in report
    assert "Sara" not in report


def test_arabic_bottom_n_ranking_is_supported():
    rows = [["القسم", "الإيراد"], ["مبيعات", "100"], ["دعم", "50"], ["تسويق", "25"]]
    report = answer_table_question("finance.csv", rows, "أقل 2 حسب الإيراد")
    assert "Bottom 2 rows ranked by الإيراد (ascending)" in report
    assert "تسويق | 25" in report
    assert "دعم | 50" in report


def test_grouped_aggregate_can_compare_multiple_categorical_dimensions():
    rows = [
        ["City", "Region", "Score"],
        ["Cairo", "North", "10"],
        ["Cairo", "South", "20"],
        ["Giza", "North", "30"],
        ["Cairo", "North", "30"],
    ]
    report = answer_table_question("scores.csv", rows, "average Score by City and Region")
    assert "Grouped by: City + Region" in report
    assert "Cairo / North: 20 (n=2)" in report
    assert "Cairo / South: 20 (n=1)" in report
    assert "Giza / North: 30 (n=1)" in report


def test_multi_dimension_grouping_respects_filters_before_aggregation():
    rows = [
        ["City", "Region", "Score"],
        ["Cairo", "North", "10"],
        ["Cairo", "South", "20"],
        ["Giza", "North", "30"],
    ]
    report = answer_table_question(
        "scores.csv", rows, "sum Score by City and Region where City = Cairo"
    )
    assert "Valid numeric values: 2 of 2 rows" in report
    assert "Cairo / North: 10 (n=1)" in report
    assert "Cairo / South: 20 (n=1)" in report
    assert "Giza / North" not in report

