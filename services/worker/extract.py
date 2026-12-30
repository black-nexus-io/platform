"""Deterministic document text extraction with exact source locators."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from typing import Any

from docx import Document as DocxDocument
from openpyxl import load_workbook  # type: ignore[import-untyped]
from pypdf import PdfReader


@dataclass(frozen=True, slots=True)
class ExtractedBlock:
    ordinal: int
    text: str
    source_location: dict[str, Any]


def _split(
    text: str, location: dict[str, Any], ordinal: int, limit: int = 1800
) -> list[ExtractedBlock]:
    normalized = text.replace("\x00", "").strip()
    if not normalized:
        return []
    blocks: list[ExtractedBlock] = []
    start = 0
    while start < len(normalized):
        end = min(start + limit, len(normalized))
        if end < len(normalized):
            boundary = normalized.rfind(" ", start, end)
            if boundary > start + limit // 2:
                end = boundary
        piece = normalized[start:end].strip()
        if piece:
            leading = len(normalized[start:end]) - len(normalized[start:end].lstrip())
            actual_start = start + leading
            actual_end = actual_start + len(piece)
            loc = dict(location)
            loc.update({"char_start": actual_start, "char_end": actual_end})
            blocks.append(
                ExtractedBlock(ordinal=len(blocks) + ordinal, text=piece, source_location=loc)
            )
        start = max(end, start + 1)
    return blocks


def extract_document(filename: str, content: bytes) -> list[ExtractedBlock]:
    """Extract PDF, DOCX, TXT, CSV and XLSX into stable, traceable text blocks."""
    suffix = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    result: list[ExtractedBlock] = []
    if suffix == "pdf":
        reader = PdfReader(io.BytesIO(content), strict=True)
        if reader.is_encrypted:
            raise ValueError("Encrypted PDFs are not supported")
        for page_no, page in enumerate(reader.pages, start=1):
            text = page.extract_text(extraction_mode="layout") or ""
            result.extend(_split(text, {"kind": "pdf_page", "page": page_no}, len(result)))
    elif suffix == "docx":
        doc = DocxDocument(io.BytesIO(content))
        for index, paragraph in enumerate(doc.paragraphs):
            if paragraph.text.strip():
                result.extend(
                    _split(
                        paragraph.text,
                        {
                            "kind": "docx_paragraph",
                            "paragraph": index,
                            "style": paragraph.style.name
                            if paragraph.style is not None
                            else "Normal",
                        },
                        len(result),
                    )
                )
        for table_no, table in enumerate(doc.tables):
            for row_no, row in enumerate(table.rows):
                for col_no, cell in enumerate(row.cells):
                    value = "\n".join(p.text for p in cell.paragraphs).strip()
                    if value:
                        result.extend(
                            _split(
                                value,
                                {
                                    "kind": "docx_table_cell",
                                    "table": table_no,
                                    "row": row_no,
                                    "column": col_no,
                                },
                                len(result),
                            )
                        )
    elif suffix == "txt":
        text = content.decode("utf-8-sig")
        for line_no, line in enumerate(text.splitlines(), start=1):
            if line.strip():
                result.extend(_split(line, {"kind": "text_line", "line": line_no}, len(result)))
    elif suffix == "csv":
        text = content.decode("utf-8-sig")
        sample = text[:8192]
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        except csv.Error:
            dialect = csv.excel
        for row_no, row in enumerate(csv.reader(io.StringIO(text), dialect), start=1):
            for col_no, value in enumerate(row, start=1):
                if value.strip():
                    result.extend(
                        _split(
                            value,
                            {"kind": "csv_cell", "row": row_no, "column": col_no},
                            len(result),
                        )
                    )
    elif suffix == "xlsx":
        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        try:
            for sheet in workbook.worksheets:
                for row in sheet.iter_rows():
                    for cell in row:
                        if cell.value is not None:
                            value = str(cell.value).strip()
                            if value:
                                result.extend(
                                    _split(
                                        value,
                                        {
                                            "kind": "xlsx_cell",
                                            "sheet": sheet.title,
                                            "cell": cell.coordinate,
                                            "row": cell.row,
                                            "column": cell.column,
                                        },
                                        len(result),
                                    )
                                )
        finally:
            workbook.close()
    else:
        raise ValueError("Unsupported document format")
    if not result:
        raise ValueError("No extractable text found; scanned/image-only documents require OCR")
    return result
