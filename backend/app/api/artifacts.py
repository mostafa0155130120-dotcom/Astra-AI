"""Stateless, authenticated exports of explicitly submitted editor content."""

from io import BytesIO
import csv
import re
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from app.dependencies import current_user

router = APIRouter(prefix="/artifacts")


class Export(BaseModel):
    text: str = Field(min_length=1, max_length=65000)
    format: Literal["docx", "xlsx", "pptx", "csv"]


def rows(text):
    lines = [line.strip().strip("|") for line in text.splitlines() if line.strip()]
    if len(lines) > 2000:
        raise HTTPException(413, "Maximum 2000 rows")
    separator = (
        "|" if any("|" in line for line in lines) else "\t" if "\t" in text else ","
    )
    for row in csv.reader(lines, delimiter=separator):
        if len(row) > 100:
            raise HTTPException(413, "Maximum 100 columns")
        if separator == "|" and all(
            re.fullmatch(r"\s*:?-+:?\s*", cell) for cell in row
        ):
            continue
        yield [
            ("'" if cell.lstrip().startswith(("=", "+", "-", "@")) else "")
            + cell.strip()
            for cell in row
        ]


@router.post("/export")
def export(payload: Export, user=Depends(current_user)):
    fmt = payload.format
    text = re.sub(r"[\x00-\x08\x0b-\x1f]", "", payload.text)
    stream = BytesIO()
    mime = "application/vnd.openxmlformats-officedocument."
    if fmt == "docx":
        from docx import Document
        from docx.oxml import OxmlElement

        doc = Document()
        for line in text.splitlines():
            heading = re.match(r"^(#{1,3})\s+(.+)", line)
            p = (
                doc.add_heading(heading[2], len(heading[1]))
                if heading
                else doc.add_paragraph(line)
            )
            if re.search(r"[\u0600-\u06ff]", line):
                p._p.get_or_add_pPr().append(OxmlElement("w:bidi"))
        doc.save(stream)
        mime += "wordprocessingml.document"
    elif fmt == "pptx":
        from pptx import Presentation
        from pptx.util import Pt
        import textwrap

        deck = Presentation()
        for part in re.split(r"(?m)(?=^#{1,3} )", text):
            if not part.strip():
                continue
            lines = part.strip().splitlines()
            title = lines.pop(0).lstrip("# ") if lines[0].startswith("#") else "Astra"
            if len(title) > 70:
                lines.insert(0, title)
                title = "Astra"
            body = [x for line in lines for x in textwrap.wrap(line, 57)] or [""]
            for i in range(0, len(body), 9):
                if len(deck.slides) >= 40:
                    raise HTTPException(413, "Maximum 40 slides")
                slide = deck.slides.add_slide(deck.slide_layouts[1])
                slide.shapes.title.text = title
                slide.shapes.title.text_frame.paragraphs[0].font.size = Pt(28)
                frame = slide.placeholders[1].text_frame
                frame.text = "\n".join(body[i : i + 9])
                for p in frame.paragraphs:
                    p.font.size = Pt(18)
        if not len(deck.slides):
            raise HTTPException(422, "No slide content")
        deck.save(stream)
        mime += "presentationml.presentation"
    elif fmt == "xlsx":
        from openpyxl import Workbook

        workbook = Workbook()
        sheet = workbook.active
        for row in rows(text):
            sheet.append(row)
        sheet.freeze_panes = "A2"
        workbook.save(stream)
        mime += "spreadsheetml.sheet"
    else:
        from io import StringIO

        buffer = StringIO()
        csv.writer(buffer).writerows(rows(text))
        stream.write(buffer.getvalue().encode("utf-8-sig"))
        mime = "text/csv"
    return Response(
        stream.getvalue(),
        media_type=mime,
        headers={
            "Content-Disposition": f'attachment; filename="Astra.{fmt}"',
            "Cache-Control": "no-store",
        },
    )
