"""Bounded upload parsing. No remote OCR or hosted storage dependency."""

from io import BytesIO, StringIO
import csv
import shutil
import subprocess
import zipfile
from pathlib import Path
from fastapi import HTTPException
from openpyxl import load_workbook
from pypdf import PdfReader
from app.agents.document_intelligence import chunk_document_pages, chunk_table_rows

FORMATS = {
    ".pdf",
    ".docx",
    ".txt",
    ".md",
    ".csv",
    ".xlsx",
    ".png",
    ".jpg",
    ".jpeg",
    ".pptx",
    ".json",
}


def check_archive(raw):
    with zipfile.ZipFile(BytesIO(raw)) as archive:
        entries = archive.infolist()
        if len(entries) > 2500 or sum(x.file_size for x in entries) > 50_000_000:
            raise HTTPException(
                413, "Office file expands beyond the safe processing limit"
            )


def ocr(raw, page=None):
    if not shutil.which("tesseract") or (page and not shutil.which("pdftoppm")):
        raise HTTPException(
            422, "OCR unavailable on this server. Upload a searchable file."
        )
    if page:
        raw = subprocess.run(
            [
                "pdftoppm",
                "-scale-to",
                "1800",
                "-singlefile",
                "-f",
                str(page),
                "-l",
                str(page),
                "-png",
                "-",
            ],
            input=raw,
            capture_output=True,
            check=True,
            timeout=12,
        ).stdout
    else:
        from PIL import Image

        with Image.open(BytesIO(raw)) as image:
            if (
                image.format not in {"PNG", "JPEG"}
                or image.width * image.height > 12_000_000
            ):
                raise HTTPException(413, "Use a PNG or JPEG up to 12 megapixels")
            image.verify()
    langs = (
        subprocess.run(["tesseract", "--list-langs"], capture_output=True, timeout=4)
        .stdout.decode()
        .splitlines()
    )
    lang = "+".join(x for x in ("eng", "ara") if x in langs)
    if not lang:
        raise HTTPException(422, "Missing OCR language files")
    output = subprocess.run(
        ["tesseract", "stdin", "stdout", "-l", lang],
        input=raw,
        capture_output=True,
        check=True,
        timeout=18,
    )
    return output.stdout.decode(errors="replace").strip()


def parse_file(raw, filename, decode, docx_text, pdf_text):
    suffix = Path(filename).suffix.lower()
    if suffix in {".docx", ".xlsx", ".pptx"}:
        check_archive(raw)
    if suffix == ".pptx":
        from pptx import Presentation

        presentation = Presentation(BytesIO(raw))
        if len(presentation.slides) > 200:
            raise HTTPException(413, "Maximum 200 slides")
        slides = []
        for n, slide in enumerate(presentation.slides, 1):
            lines = []
            for shape in slide.shapes:
                if shape.has_text_frame:
                    lines.append(shape.text)
                if shape.has_table:
                    lines.extend(
                        " | ".join(c.text for c in row.cells)
                        for row in shape.table.rows
                    )
            text = "\n".join(lines).strip()
            if text:
                slides.extend(
                    {
                        "content": text[i : i + 1100],
                        "page_number": n,
                        "structure": {"section": f"Slide {n}", "kind": "slide"},
                    }
                    for i in range(0, len(text), 1100)
                )
        return slides
    if suffix == ".json":
        import json

        content = json.dumps(json.loads(decode(raw)), ensure_ascii=False)
        if len(content) > 2000000:
            raise HTTPException(413, "Split this JSON into smaller files")
        return [
            {
                "content": content[i : i + 1100],
                "structure": {"kind": "json"},
                "page_number": None,
            }
            for i in range(0, len(content), 1100)
        ]
    if suffix in {".jpg", ".jpeg", ".png"}:
        content = ocr(raw)
        return (
            [
                {
                    "content": content[:30000],
                    "structure": {"kind": "ocr"},
                    "page_number": 1,
                }
            ]
            if content
            else []
        )
    if suffix == ".pdf":
        reader = PdfReader(BytesIO(raw))
        if reader.is_encrypted:
            raise HTTPException(400, "Password-protected PDFs are not supported")
        if len(reader.pages) > 300:
            raise HTTPException(413, "PDF exceeds 300 pages")
        pages = []
        scanned = set()
        for number, page in enumerate(reader.pages, 1):
            content = pdf_text(page)
            if (
                not content.strip()
                and "/Resources" in page
                and "/XObject" in page["/Resources"]
            ):
                if len(scanned) >= 8:
                    raise HTTPException(
                        413, "Split scanned PDFs into groups of up to eight pages"
                    )
                content = ocr(raw, number)
                scanned.add(number)
            pages.append((number, content))
        chunks = chunk_document_pages(pages)
        for row in chunks:
            if row["page_number"] in scanned:
                row["structure"]["ocr"] = True
        return chunks
    if suffix in {".docx", ".txt", ".md"}:
        content = docx_text(raw) if suffix == ".docx" else decode(raw)
        chunks = chunk_document_pages([(None, content)])
        if not chunks and content.strip():
            return [
                {
                    "content": content.strip()[:4000],
                    "structure": {"kind": "paragraph"},
                    "page_number": None,
                }
            ]
        return chunks

    chunks = []
    cells = 0

    def add_table(source, name):
        nonlocal cells
        rows = []
        for row in source:
            cells += len(row)
            if cells > 250_000 or len(row) > 256 or len(rows) >= 5001:
                raise HTTPException(
                    413,
                    "Limit each sheet to 5000 data rows, 256 columns and the workbook to 250000 cells",
                )
            rows.append(["" if x is None else str(x) for x in row])
        chunks.extend(chunk_table_rows(rows, name))

    if suffix == ".csv":
        add_table(csv.reader(StringIO(decode(raw))), Path(filename).stem)
    elif suffix == ".xlsx":
        workbook = load_workbook(BytesIO(raw), read_only=True, data_only=True)
        try:
            if len(workbook.worksheets) > 20:
                raise HTTPException(413, "Workbook exceeds 20 worksheets")
            for sheet in workbook.worksheets:
                add_table(sheet.iter_rows(values_only=True), sheet.title)
        finally:
            workbook.close()
    return chunks
