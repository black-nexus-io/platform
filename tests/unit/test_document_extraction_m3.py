from __future__ import annotations

from io import BytesIO

from docx import Document as DocxDocument
from openpyxl import Workbook  # type: ignore[import-untyped]
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from services.worker.extract import extract_document


def test_txt_locations_and_exact_text() -> None:
    blocks = extract_document("evidence.txt", b"Vendor: Northwind Ltd\nRegistration: 12345")
    assert [item.text for item in blocks] == ["Vendor: Northwind Ltd", "Registration: 12345"]
    assert blocks[0].source_location["line"] == 1
    assert blocks[1].source_location["line"] == 2


def test_csv_has_row_and_column_coordinates() -> None:
    blocks = extract_document("evidence.csv", b"field,value\nname,Northwind Ltd\nid,12345\n")
    assert any(
        item.text == "Northwind Ltd"
        and item.source_location
        == {"kind": "csv_cell", "row": 2, "column": 2, "char_start": 0, "char_end": 13}
        for item in blocks
    )


def test_docx_paragraph_and_table_coordinates() -> None:
    doc = DocxDocument()
    doc.add_paragraph("Vendor: Northwind Ltd")
    table = doc.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Registration"
    table.cell(0, 1).text = "12345"
    buffer = BytesIO()
    doc.save(buffer)
    blocks = extract_document("evidence.docx", buffer.getvalue())
    assert blocks[0].source_location["kind"] == "docx_paragraph"
    assert any(
        item.text == "12345"
        and item.source_location["kind"] == "docx_table_cell"
        and item.source_location["column"] == 1
        for item in blocks
    )


def test_xlsx_has_sheet_and_cell_coordinates() -> None:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Vendor"
    sheet["B3"] = "Northwind Ltd"
    buffer = BytesIO()
    workbook.save(buffer)
    blocks = extract_document("evidence.xlsx", buffer.getvalue())
    assert blocks[0].text == "Northwind Ltd"
    assert blocks[0].source_location["sheet"] == "Vendor"
    assert blocks[0].source_location["cell"] == "B3"


def test_pdf_has_one_based_page_reference() -> None:
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=letter)
    pdf.drawString(72, 720, "Vendor: Northwind Ltd")
    pdf.showPage()
    pdf.save()
    blocks = extract_document("evidence.pdf", buffer.getvalue())
    assert any(
        "Northwind Ltd" in item.text and item.source_location["page"] == 1 for item in blocks
    )


def test_unsupported_and_image_only_files_fail_closed() -> None:
    try:
        extract_document("image.png", b"not a supported document")
    except ValueError as exc:
        assert "Unsupported" in str(exc)
    else:
        raise AssertionError("unsupported format was accepted")
