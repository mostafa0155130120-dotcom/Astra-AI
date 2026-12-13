import json
import math
import statistics
from collections import Counter


def decode_csv_rows(serialized_rows: list[str]) -> list[list[str]]:
    rows = []
    for item in serialized_rows:
        try:
            row = json.loads(item)
        except (TypeError, ValueError):
            continue
        if isinstance(row, list):
            rows.append([str(value) for value in row])
    return rows


def _number(value: str):
    try:
        parsed = float(value.strip().replace(",", ""))
    except (AttributeError, ValueError):
        return None
    return parsed if math.isfinite(parsed) else None


def analyze_csv_rows(filename: str, rows: list[list[str]]) -> str:
    """Create deterministic, bounded descriptive statistics from CSV rows."""
    if len(rows) < 2:
        return f"{filename}: the CSV needs a header and at least one data row."

    headers = [str(value).strip() or f"column_{index + 1}" for index, value in enumerate(rows[0])]
    records = [row for row in rows[1:] if any(str(value).strip() for value in row)]
    if not records:
        return f"{filename}: no non-empty data rows were found."

    report = [
        f"Dataset: {filename}",
        f"Rows: {len(records)}",
        f"Columns: {len(headers)}",
        "Column analysis:",
    ]

    for index, header in enumerate(headers[:30]):
        values = [
            str(row[index]).strip()
            for row in records
            if index < len(row) and str(row[index]).strip()
        ]
        if not values:
            report.append(f"- {header}: no values")
            continue

        numeric_values = [value for value in (_number(item) for item in values) if value is not None]
        if numeric_values and len(numeric_values) / len(values) >= 0.8:
            mean_value = statistics.mean(numeric_values)
            median_value = statistics.median(numeric_values)
            report.append(
                f"- {header} (numeric, n={len(numeric_values)}): "
                f"mean={mean_value:.4g}, median={median_value:.4g}, "
                f"min={min(numeric_values):.4g}, max={max(numeric_values):.4g}"
            )
        else:
            counts = Counter(values)
            common = ", ".join(
                f"{value} ({count})" for value, count in counts.most_common(5)
            )
            report.append(
                f"- {header} (categorical, n={len(values)}, unique={len(counts)}): "
                f"most common: {common}"
            )

    if len(headers) > 30:
        report.append(f"- {len(headers) - 30} additional columns omitted from this preview.")
    if len(records) > 5000:
        report.append("Statistics were computed from the first 5,000 rows only.")
    return "\n".join(report)


def build_csv_analysis_context(documents: list[tuple[str, list[str]]]) -> str:
    reports = []
    for filename, serialized_rows in documents:
        rows = decode_csv_rows(serialized_rows[:5001])
        if rows:
            reports.append(analyze_csv_rows(filename, rows))
    return "\n\n".join(reports)
