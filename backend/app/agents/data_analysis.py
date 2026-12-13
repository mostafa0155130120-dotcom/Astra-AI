import json
import math
import statistics
from collections import Counter
from itertools import combinations


def decode_csv_rows(serialized_rows: list[str]) -> list[list[str]]:
    rows = []
    for item in serialized_rows:
        try:
            row = json.loads(item)
        except (TypeError, ValueError):
            continue
        if isinstance(row, list):
            rows.append([str(value) if value is not None else "" for value in row])
    return rows


def _number(value: str):
    try:
        parsed = float(value.strip().replace(",", ""))
    except (AttributeError, ValueError):
        return None
    return parsed if math.isfinite(parsed) else None


def _pearson(left: list[float], right: list[float]) -> float | None:
    if len(left) != len(right) or len(left) < 2:
        return None
    left_mean = statistics.mean(left)
    right_mean = statistics.mean(right)
    numerator = sum((a - left_mean) * (b - right_mean) for a, b in zip(left, right))
    left_sum = sum((a - left_mean) ** 2 for a in left)
    right_sum = sum((b - right_mean) ** 2 for b in right)
    denominator = math.sqrt(left_sum * right_sum)
    if denominator == 0:
        return None
    return numerator / denominator


def analyze_csv_rows(filename: str, rows: list[list[str]]) -> str:
    """Create deterministic, bounded data profiling from CSV rows."""
    if len(rows) < 2:
        return f"{filename}: the CSV needs a header and at least one data row."

    headers = [str(value).strip() or f"column_{index + 1}" for index, value in enumerate(rows[0])]
    records = [row for row in rows[1:] if any(str(value).strip() for value in row)]
    if not records:
        return f"{filename}: no non-empty data rows were found."

    duplicate_count = len(records) - len({tuple(row) for row in records})
    report = [
        f"Dataset: {filename}",
        f"Rows: {len(records)}",
        f"Columns: {len(headers)}",
        f"Duplicate rows: {duplicate_count}",
        "Column analysis:",
    ]
    numeric_columns: list[tuple[str, int, list[float]]] = []

    for index, header in enumerate(headers[:30]):
        raw_values = [
            str(row[index]).strip()
            for row in records
            if index < len(row)
        ]
        nonempty = [value for value in raw_values if value]
        missing = len(records) - len(nonempty)
        numeric_values = [value for value in (_number(item) for item in nonempty) if value is not None]
        if not nonempty:
            report.append(f"- {header}: no values; missing={missing}/{len(records)}")
            continue

        if numeric_values and len(numeric_values) / len(nonempty) >= 0.8:
            mean_value = statistics.mean(numeric_values)
            median_value = statistics.median(numeric_values)
            std_value = statistics.pstdev(numeric_values) if len(numeric_values) > 1 else 0.0
            numeric_columns.append((header, index, numeric_values))
            report.append(
                f"- {header} (numeric, n={len(numeric_values)}, missing={missing}): "
                f"mean={mean_value:.4g}, median={median_value:.4g}, "
                f"std={std_value:.4g}, min={min(numeric_values):.4g}, max={max(numeric_values):.4g}"
            )
        else:
            counts = Counter(nonempty)
            common = ", ".join(
                f"{value} ({count})" for value, count in counts.most_common(5)
            )
            report.append(
                f"- {header} (categorical, n={len(nonempty)}, missing={missing}, unique={len(counts)}): "
                f"most common: {common}"
            )

    if len(numeric_columns) >= 2:
        correlations = []
        # Pair only aligned complete observations; never silently pair values from different rows.
        for (left_name, left_index, _), (right_name, right_index, _) in combinations(numeric_columns[:8], 2):
            pairs = [
                (_number(str(row[left_index]).strip()), _number(str(row[right_index]).strip()))
                for row in records
                if left_index < len(row) and right_index < len(row)
            ]
            valid = [(a, b) for a, b in pairs if a is not None and b is not None]
            coefficient = _pearson([a for a, _ in valid], [b for _, b in valid])
            if coefficient is not None:
                correlations.append(f"{left_name} vs {right_name}: r={coefficient:.3f} (n={len(valid)})")
            if len(correlations) >= 12:
                break
        if correlations:
            report.append("Pearson correlations (linear association, not causation):")
            report.extend(f"- {item}" for item in correlations)

    if len(headers) > 30:
        report.append(f"- {len(headers) - 30} additional columns omitted from this preview.")
    if len(records) > 5000:
        report.append("Statistics were computed from the first 5,000 rows only.")
    return "\n".join(report)


def build_csv_analysis_context(documents: list[tuple[str, list[str]]]) -> str:
    """Profile CSV data and every non-empty worksheet in uploaded XLSX workbooks."""
    reports = []
    for filename, serialized_rows in documents:
        rows = decode_csv_rows(serialized_rows)
        if not rows:
            continue

        sheets: list[tuple[str, list[list[str]]]] = []
        current_name = "default"
        current_rows: list[list[str]] = []
        has_sheet_markers = any(
            len(row) >= 2 and row[0] == "__ASTRA_WORKSHEET__"
            for row in rows
        )
        if has_sheet_markers:
            for row in rows:
                if len(row) >= 2 and row[0] == "__ASTRA_WORKSHEET__":
                    if current_rows:
                        sheets.append((current_name, current_rows))
                    current_name = row[1] or "unnamed"
                    current_rows = []
                else:
                    current_rows.append(row)
            if current_rows:
                sheets.append((current_name, current_rows))
        else:
            sheets.append((current_name, rows))

        for sheet_name, sheet_rows in sheets:
            if sheet_rows:
                report_name = filename if not has_sheet_markers else f"{filename} — worksheet: {sheet_name}"
                reports.append(analyze_csv_rows(report_name, sheet_rows[:5001]))
    return "\n\n".join(reports)
