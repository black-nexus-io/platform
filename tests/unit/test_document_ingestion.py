"""Unit tests for upload validation and document integrity helpers."""

import hashlib

import pytest
from fastapi import HTTPException

from app.document_routes import _checklist_key, sha256_digest, validate_upload_metadata


def test_sha256_digest_matches_standard_digest() -> None:
    content = b"%PDF-1.7 example"
    assert sha256_digest(content) == hashlib.sha256(content).hexdigest()


@pytest.mark.parametrize(
    ("filename", "mime"),
    [
        ("registration.pdf", "application/pdf"),
        (
            "contract.docx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ),
        ("notes.txt", "text/plain"),
        ("costs.csv", "text/csv"),
        ("financials.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    ],
)
def test_allowed_upload_metadata(filename: str, mime: str) -> None:
    validate_upload_metadata(filename, mime, 1024)


def test_rejects_unsupported_extension() -> None:
    with pytest.raises(HTTPException) as exc:
        validate_upload_metadata("payload.exe", "application/octet-stream", 100)
    assert exc.value.status_code == 415


def test_rejects_mismatched_mime_type() -> None:
    with pytest.raises(HTTPException) as exc:
        validate_upload_metadata("report.pdf", "text/plain", 100)
    assert exc.value.status_code == 415


def test_rejects_empty_and_oversized_files() -> None:
    with pytest.raises(HTTPException) as empty:
        validate_upload_metadata("empty.txt", "text/plain", 0)
    assert empty.value.status_code == 422
    with pytest.raises(HTTPException) as large:
        validate_upload_metadata("large.txt", "text/plain", 20 * 1024 * 1024 + 1)
    assert large.value.status_code == 413


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        ("ISO-27001-certificate.pdf", "iso_27001"),
        ("cyber-insurance.pdf", "cyber_insurance"),
        ("DPA-SLA.docx", "dpa_sla"),
        ("financial-statements.xlsx", "financial_statements"),
        ("company-registration.pdf", "company_registration"),
        ("miscellaneous.pdf", ""),
    ],
)
def test_document_filename_checklist_mapping(filename: str, expected: str) -> None:
    assert _checklist_key(filename) == expected
