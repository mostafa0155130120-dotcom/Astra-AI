import re


def _looks_like_heading(line: str) -> bool:
    value = " ".join((line or "").split()).strip()
    if not value or len(value) > 120 or len(value.split()) > 14:
        return False
    if re.search(r"\d+[.,]\d+|\d+%|\.{3,}",value):
        return False
    if value[-1:] in ".!?،؛:;":
        return False
    words = value.split()
    return (
        value.isupper()
        or bool(re.match(r"^(?:chapter|section|part|appendix)\s+[\w.-]+", value, re.I))
        or (len(words) <= 10 and sum(word[:1].isupper() for word in words) >= max(1, len(words) - 1))
        or bool(re.match(r"^\d+(?:\.\d+){0,4}\s+\S", value))
    )


def chunk_text_blocks(blocks: list[dict], max_chars: int = 1100, overlap: int = 180) -> list[dict]:
    """Create paragraph chunks while retaining page and nearest heading provenance."""
    chunks = []
    section = None
    pending = []

    def flush(page_number):
        nonlocal pending
        text = " ".join(" ".join(str(item).split()) for item in pending).strip()
        pending = []
        if len(text) < 20:
            return
        start = 0
        while start < len(text):
            end = min(start + max_chars, len(text))
            if end < len(text):
                boundary = text.rfind(" ", start + max_chars // 2, end)
                if boundary > start:
                    end = boundary
            piece = text[start:end].strip()
            if len(piece) >= 20:
                chunks.append({
                    "page_number": page_number,
                    "content": piece,
                    "structure": {"kind": "paragraph", "section": section},
                })
            if end >= len(text):
                break
            start = max(start + 1, end - overlap)

    current_page = None
    for block in blocks:
        page_number = block.get("page_number")
        if current_page is not None and page_number != current_page:
            flush(current_page)
        current_page = page_number
        kind = block.get("kind", "paragraph")
        value = " ".join(str(block.get("text", "")).split()).strip()
        if not value:
            continue
        if kind == "heading":
            flush(page_number)
            section = value[:200]
        else:
            pending.append(value)
            if sum(len(item) for item in pending) >= max_chars:
                flush(page_number)
    flush(current_page)
    return chunks


def chunk_table_rows(rows: list[list], table_name: str = "Table") -> list[dict]:
    """Represent each data row as labelled values so column meaning survives retrieval."""
    normalized = [["" if value is None else str(value).strip() for value in row] for row in rows]
    normalized = [row for row in normalized if any(value for value in row)]
    if not normalized:
        return []
    column_count = max(len(row) for row in normalized)
    headers = [
        (normalized[0][index] if index < len(normalized[0]) else "") or f"Column {index + 1}"
        for index in range(column_count)
    ]
    headers = [value[:120] for value in headers]
    chunks = []
    for row_number, row in enumerate(normalized[1:], start=2):
        pairs = [
            f"{headers[index]}: {value}"
            for index, value in enumerate(row)
            if value and index < len(headers)
        ]
        if not pairs:
            continue
        content = f"Table: {table_name} | Row {row_number}\n" + " | ".join(pairs)
        chunks.append({
            "page_number": None,
            "content": content[:4000],
            "structure": {
                "kind": "table_row",
                "section": str(table_name)[:200],
                "row_number": row_number,
                "columns": [headers[index] for index, value in enumerate(row) if value and index < len(headers)],
                "headers": headers,
                "values": [row[index] if index < len(row) else "" for index in range(len(headers))],
            },
        })
    return chunks


def chunk_document_pages(pages: list[tuple[int | None, str]], max_chars: int = 1100) -> list[dict]:
    """Split extracted page text on paragraph/heading boundaries with source page metadata."""
    blocks = []
    page_kinds = {}
    for page_number, page_text in pages:
        lines = [x.strip() for x in (page_text or "").splitlines() if x.strip()]
        first = " ".join(lines[:3]).lower()
        if page_number==1 and sum(key in page_text.lower() for key in
            ("submitted","student","course","instructor","اسم الطالب","رقم الطالب","المقرر"))>=2:
            page_kinds[page_number]="cover"
        elif re.match(r"^(?:[ivx]+ |\d+ )?(?:list of (?:tables|figures|abbreviations)|table of contents|فهرس المحتويات|قائمة الأشكال|قائمة الجداول)",first):
            page_kinds[page_number]="front_matter"
        elif re.match(r"^(?:\d+ )?(?:references|bibliography|المراجع)\b",first) or (
            re.match(r"^(?:\d+ )?\[\d+\]",first) and re.search(r"\b(?:19|20)\d\d\b",page_text) and "Proc." in page_text):
            page_kinds[page_number]="references"
        for line in lines:
            if page_number and re.fullmatch(r"\d{1,4}|[ivx]{1,6}",line,re.I):
                continue
            value = " ".join(line.split())
            blocks.append({"page_number":page_number,
                "kind":"heading" if _looks_like_heading(value) else "paragraph","text":value})
    chunks=chunk_text_blocks(blocks,max_chars=max_chars)
    for chunk in chunks:
        if chunk["page_number"] in page_kinds:
            chunk["structure"]["page_kind"]=page_kinds[chunk["page_number"]]
    return chunks
