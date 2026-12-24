from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import UploadFile
from docx import Document as DocxDocument
from openpyxl import Workbook
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app import main


class UploadDb:
    def __init__(self):
        self.items = []

    def add(self, item):
        if isinstance(item, main.UserDocument):
            item.id = 501
        self.items.append(item)

    async def flush(self):
        return None

    async def commit(self):
        return None

    @property
    def document_chunks(self):
        return [item for item in self.items if isinstance(item, main.DocumentChunk)]


def _pdf_bytes():
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})
    })
    stream = DecodedStreamObject()
    stream.set_data(
        b"BT /F1 12 Tf 72 720 Td "
        b"(Astra PDF upload regression test contains readable retrieval text.) Tj ET"
    )
    page[NameObject("/Contents")] = writer._add_object(stream)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def _docx_bytes():
    document = DocxDocument()
    document.add_paragraph(
        "Astra DOCX upload regression test contains readable retrieval text."
    )
    output = BytesIO()
    document.save(output)
    return output.getvalue()


def _xlsx_bytes():
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Validation"
    sheet.append(["Name", "Score"])
    sheet.append(["Astra", 95])
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("filename", "payload"),
    [
        ("validation.pdf", _pdf_bytes),
        ("validation.txt", lambda: b"Astra TXT upload regression test contains readable retrieval text."),
        ("validation.docx", _docx_bytes),
        ("validation.csv", lambda: b"Name,Score" + bytes([10]) + b"Astra,95" + bytes([10])),
        ("validation.xlsx", _xlsx_bytes),
    ],
)
async def test_upload_document_persists_structured_chunks(monkeypatch, filename, payload):
    db = UploadDb()
    monkeypatch.setattr(main, "embed_texts", AsyncMock(return_value=None))
    upload = UploadFile(filename=filename, file=BytesIO(payload()))

    result = await main.upload_document(
        file=upload,
        db=db,
        user=SimpleNamespace(id=77),
    )

    assert result["id"] == 501
    assert result["file_type"] == filename.rsplit(".", 1)[-1]
    assert result["chunk_count"] > 0
    assert len(db.document_chunks) == result["chunk_count"]
    assert all(chunk.user_id == 77 for chunk in db.document_chunks)
    assert all(chunk.content and isinstance(chunk.structure, dict) for chunk in db.document_chunks)
    assert result["embedding_status"] == "pending_lexical_fallback"
