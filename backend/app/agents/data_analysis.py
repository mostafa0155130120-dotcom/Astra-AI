import json
import math
import re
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


def _normalize_query(value: str) -> str:
    text = str(value or "").casefold().translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    return " ".join(text.split())


def _table_rows_from_chunks(chunks: list) -> list[list[str]]:
    """Decode current structured chunks and legacy serialized CSV row chunks."""
    structured = []
    legacy = []
    for item in chunks:
        if isinstance(item, tuple) and len(item) == 2:
            content, structure = item
        else:
            content, structure = item, {}
        structure = structure if isinstance(structure, dict) else {}
        headers = structure.get("headers")
        values = structure.get("values")
        if isinstance(headers, list) and isinstance(values, list):
            structured.append((
                structure.get("row_number", 0),
                [str(value) if value is not None else "" for value in headers],
                [str(value) if value is not None else "" for value in values],
            ))
        elif isinstance(content, str):
            legacy.extend(decode_csv_rows([content]))
    if structured:
        structured.sort(key=lambda item: item[0] if isinstance(item[0], int) else 0)
        headers = structured[0][1]
        return [headers] + [values for _, _, values in structured]
    return legacy


def _apply_explicit_filters(
    headers: list[str], records: list[list[str]], query: str
) -> tuple[list[list[str]], list[str]]:
    """Apply only filters that explicitly name a column and comparison value."""
    normalized_query = _normalize_query(query)
    filters = []
    for index, header in enumerate(headers):
        normalized_header = _normalize_query(header)
        if not normalized_header:
            continue
        pattern = (
            r"(?<!\w)" + re.escape(normalized_header)
            + r"\s*(>=|<=|!=|=|>|<|\bis\b|\bequals?\b|يساوي)\s*([^,;؟?]+)"
        )
        match = re.search(pattern, normalized_query)
        if not match:
            continue
        operator = match.group(1)
        raw_value = match.group(2).strip()
        raw_value = re.split(
            r"\s+(?:and|or|by|per|حسب|و|ثم)\s+",
            raw_value,
            maxsplit=1,
        )[0].strip().strip("'\"")
        if not raw_value:
            continue
        filters.append((index, header, operator, raw_value))

    filtered = records
    descriptions = []
    for index, header, operator, expected in filters:
        def matches(row):
            if index >= len(row):
                return False
            actual = str(row[index]).strip()
            actual_number, expected_number = _number(actual), _number(expected)
            if actual_number is not None and expected_number is not None:
                return {
                    "=": actual_number == expected_number,
                    "is": actual_number == expected_number,
                    "equals": actual_number == expected_number,
                    "equal": actual_number == expected_number,
                    "يساوي": actual_number == expected_number,
                    "!=": actual_number != expected_number,
                    ">": actual_number > expected_number,
                    "<": actual_number < expected_number,
                    ">=": actual_number >= expected_number,
                    "<=": actual_number <= expected_number,
                }[operator]
            if operator in {"=", "is", "equal", "equals", "يساوي"}:
                return actual.casefold() == expected.casefold()
            if operator == "!=":
                return actual.casefold() != expected.casefold()
            return False

        filtered = [row for row in filtered if matches(row)]
        descriptions.append(f"{header} {operator} {expected}")

    return filtered, descriptions


def _top_n_request(query: str) -> int | None:
    normalized = _normalize_query(query)
    patterns = (
        r"\btop\s+(\d{1,2})\b",
        r"\b(?:highest|largest|best|lowest|smallest|worst)\s+(\d{1,2})\b",
        r"\b(?:أعلى|اعلى|اكبر|أكبر|افضل|أفضل|أقل|اقل|أدنى|ادنى|أصغر|اصغر|أسوأ|اسوأ)\s+(\d{1,2})\b",
        r"\b(?:اول|أول)\s+(\d{1,2})\b",
    )
    for pattern in patterns:
        match = re.search(pattern, normalized)
        if match:
            return min(max(int(match.group(1)), 1), 50)
    return None


def _top_n_descending(query: str) -> bool:
    normalized = _normalize_query(query)
    ascending_cues = ("lowest", "smallest", "worst", "أقل", "اقل", "أدنى", "ادنى", "أصغر", "اصغر", "أسوأ", "اسوأ")
    return not any(_normalize_query(cue) in normalized for cue in ascending_cues)


def _top_n_column(headers: list[str], query: str) -> int | None:
    normalized_query = _normalize_query(query)
    ranking_clause = normalized_query
    cue = re.search(r"\b(?:by|حسب)\b", normalized_query)
    if cue:
        ranking_clause = re.split(
            r"\s+(?:where|when|حيث|اذا|إذا|with|filter)\s+",
            normalized_query[cue.end():],
            maxsplit=1,
        )[0]
    matches = [
        (index, _normalize_query(header))
        for index, header in enumerate(headers)
        if _normalize_query(header)
        and re.search(r"(?<!\w)" + re.escape(_normalize_query(header)) + r"(?!\w)", ranking_clause)
    ]
    if not matches:
        matches = [
            (index, _normalize_query(header))
            for index, header in enumerate(headers)
            if _normalize_query(header)
            and re.search(r"(?<!\w)" + re.escape(_normalize_query(header)) + r"(?!\w)", normalized_query)
        ]
    return max(matches, key=lambda item: ranking_clause.find(item[1]))[0] if matches else None


def answer_table_question(filename: str, rows: list[list[str]], query: str, tables=None) -> str:
    """Compute explicit single-column aggregates, optionally grouped by a named category."""
    if len(rows) < 2:
        return ""
    headers = [str(value).strip() or f"column_{index + 1}" for index, value in enumerate(rows[0])]
    normalized_query = _normalize_query(query)
    normalized_headers = [_normalize_query(header) for header in headers]
    matched_columns = [
        (index, header)
        for index, header in enumerate(normalized_headers)
        if header and re.search(r"(?<!\w)" + re.escape(header) + r"(?!\w)", normalized_query)
    ]
    operation = None
    operation_terms = {
        "sum": ("sum", "total", "كمية", "مجموع", "اجمالي", "إجمالي"),
        "average": ("average", "avg", "mean", "متوسط", "المتوسط"),
        "median": ("median","الوسيط","وسيط"),
        "iqr": ("iqr","interquartile range","المدى الربيعي"),
        "minimum": ("minimum", "min", "lowest", "smallest", "اقل", "أقل", "ادنى", "أدنى"),
        "maximum": ("maximum", "max", "highest", "largest", "اعلى", "أعلى", "اكبر", "أكبر"),
        "count": ("count", "how many", "عدد", "كام", "كم عدد"),
    }
    for candidate, terms in operation_terms.items():
        if any(re.search(r"(?<!\w)"+re.escape(_normalize_query(term))+r"(?!\w)", normalized_query) for term in terms):
            operation = candidate
            break
    if operation is None and _top_n_request(query) is not None:
        operation = "top"
    if operation is None:
        return ""
    records = [row for row in rows[1:] if any(str(value).strip() for value in row)]
    source_rows = {id(row): n for n,row in enumerate(rows[1:],2)}
    records, applied_filters = _apply_explicit_filters(headers, records, query)
    top_n = _top_n_request(query)
    if top_n is not None:
        sort_index = _top_n_column(headers, query)
        if sort_index is None:
            return (
                f"Deterministic selection for {filename} was not run: name the ranking column, "
                f"for example 'top 5 by Score'. Available columns: {', '.join(headers[:30])}."
            )
        if not any(sort_index < len(row) and _number(str(row[sort_index])) is not None for row in records):
            return f"Deterministic selection for {filename} was not run: '{headers[sort_index]}' has no numeric values to rank."
        descending = _top_n_descending(query)
        missing_sort_value = float("-inf") if descending else float("inf")
        records = sorted(
            records,
            key=lambda row: (
                _number(str(row[sort_index]))
                if sort_index < len(row) and _number(str(row[sort_index])) is not None
                else missing_sort_value
            ),
            reverse=descending,
        )[:top_n]
        selection = [f"{'Top' if descending else 'Bottom'} {len(records)} rows ranked by {headers[sort_index]} ({'descending' if descending else 'ascending'})"]
        if applied_filters:
            selection.append("Filters: " + "; ".join(applied_filters))
        selection.extend([" | ".join(headers), *[" | ".join(row[index] if index < len(row) else "" for index in range(len(headers))) for row in records]])
        return "\n".join(selection)
    if operation == "count" and not matched_columns:
        return f"Deterministic calculation for {filename}: row count = {len(records)}."
    if not matched_columns:
        return (
            f"Deterministic calculation for {filename} was not run: the question does not name a column exactly. "
            f"Available columns: {', '.join(headers[:30])}."
        )
    matched_columns.sort(key=lambda item: normalized_query.find(item[1]))
    numeric_candidates = []
    for index, header in matched_columns:
        valid = [
            (source_rows[id(row)], _number(str(row[index])), row)
            for row_index, row in enumerate(records, start=2)
            if index < len(row) and _number(str(row[index])) is not None
        ]
        if valid:
            numeric_candidates.append((index, header, valid))
    if operation != "count" and not numeric_candidates:
        return f"Deterministic calculation for {filename}: none of the named columns contains valid numeric values."
    if numeric_candidates:
        target_index, _, numeric_records = numeric_candidates[0]
    else:
        target_index, _ = matched_columns[0]
        numeric_records = []
    if operation == "count":
        return f"Deterministic calculation for {filename}: non-empty values in '{headers[target_index]}' = {sum(bool(str(row[target_index]).strip()) for row in records if target_index < len(row))}."
    if not numeric_records:
        return f"Deterministic calculation for {filename}: '{headers[target_index]}' has no valid numeric values."
    values = [value for _, value, _ in numeric_records]
    def iqr(numbers):
        if len(numbers)==1:
            return 0.0
        q1,_,q3 = statistics.quantiles(numbers,n=4,method="inclusive")
        return q3-q1

    if operation == "median":
        result,label = statistics.median(values),"median"
    elif operation == "iqr":
        result,label = iqr(values),"IQR (inclusive linear interpolation)"
    elif operation == "sum":
        result, label = math.fsum(values), "sum"
    elif operation == "average":
        result, label = statistics.mean(values), "average"
    elif operation == "minimum":
        row_index, result, _ = min(numeric_records, key=lambda item: item[1])
        label = f"minimum (source row {row_index})"
    else:
        row_index, result, _ = max(numeric_records, key=lambda item: item[1])
        label = f"maximum (source row {row_index})"
    output = [
        f"Deterministic calculation for {filename}:",
        *(["- Applied filters: " + "; ".join(applied_filters)] if applied_filters else []),
        f"- Column: {headers[target_index]}",
        f"- Operation: {label}",
        f"- Result: {result:.15g}",
        f"- Valid numeric values: {len(values)} of {len(records)} rows",
    ]
    group_terms = (" by ", " per ", " حسب ", " لكل ", "group by", "grouped by")
    if any(term in f" {normalized_query} " for term in group_terms):
        group_columns = [
            (index, header) for index, header in matched_columns
            if index != target_index and all(
                index >= len(row) or _number(str(row[index])) is None
                for row in records
            )
        ]
        if group_columns:
            group_indexes = [index for index, _ in group_columns[:3]]
            output.append("- Grouped by: " + " + ".join(headers[index] for index in group_indexes))
            groups = {}
            for row in records:
                if target_index >= len(row) or any(index >= len(row) for index in group_indexes):
                    continue
                key = tuple(str(row[index]).strip() or "(blank)" for index in group_indexes)
                number = _number(str(row[target_index]))
                if number is not None:
                    groups.setdefault(key, []).append(number)
            points=[]
            for key, group_values in sorted(
                groups.items(), key=lambda item: tuple(part.casefold() for part in item[0])
            )[:30]:
                if operation == "sum":
                    grouped_result = math.fsum(group_values)
                elif operation == "median":
                    grouped_result = statistics.median(group_values)
                elif operation == "iqr":
                    grouped_result = iqr(group_values)
                elif operation == "average":
                    grouped_result = statistics.mean(group_values)
                elif operation == "minimum":
                    grouped_result = min(group_values)
                elif operation == "maximum":
                    grouped_result = max(group_values)
                else:
                    grouped_result = len(group_values)
                points.append({"label":" / ".join(key)[:120],"value":grouped_result,"count":len(group_values)})
                output.append(f"  - {' / '.join(key)}: {grouped_result:.15g} (n={len(group_values)})")
            if len(groups)>30:
                output.append("Only the first 30 groups are shown.")
            if points and tables is not None and len(tables)<10:
                tables.append({"dataset":filename,"column":headers[target_index][:120],"operation":operation,
                               "points":points,"total_groups":len(groups)})
    return "\n".join(output)


def build_csv_analysis_context(documents: list[tuple[str, list]], query: str = "", tables=None) -> str:
    """Profile uploaded CSV/XLSX data and add exact, deterministic requested calculations."""
    reports = []
    for filename, serialized_rows in documents:
        groups = {}
        legacy = []
        for item in serialized_rows:
            if isinstance(item,tuple) and len(item)==2 and isinstance(item[1],dict) and "values" in item[1]:
                groups.setdefault(item[1].get("section") or "default", []).append(item)
            else:
                legacy.append(item)
        sheets = [(name, _table_rows_from_chunks(group)) for name,group in groups.items()]
        name, rows = "default", []
        for row in _table_rows_from_chunks(legacy):
            if len(row)>=2 and row[0]=="__ASTRA_WORKSHEET__":
                if rows:
                    sheets.append((name,rows))
                name,rows = row[1] or "unnamed", []
            else:
                rows.append(row)
        if rows:
            sheets.append((name,rows))
        has_sheet_markers = filename.lower().endswith(".xlsx") or len(sheets)>1
        for sheet_name, sheet_rows in sheets:
            if not sheet_rows:
                continue
            report_name = filename if not has_sheet_markers else f"{filename} — worksheet: {sheet_name}"
            if len(sheet_rows)>5001:
                reports.append(f"{report_name}: only the first 5000 rows are included.")
            reports.append(analyze_csv_rows(report_name, sheet_rows[:5001]))
            question_result = answer_table_question(report_name, sheet_rows[:5001], query, tables=tables)
            if question_result:
                reports.append(question_result)
    return "\n\n".join(reports)
