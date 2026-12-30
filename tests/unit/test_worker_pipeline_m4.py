from __future__ import annotations

from types import SimpleNamespace

from services.worker.pipeline import _build_case_findings, _executive_summary_draft


def test_acme_case_findings_are_source_grounded_and_detect_both_conflicts() -> None:
    vendor_doc = "vendor-doc"
    order_doc = "order-doc"
    csv_doc = "csv-doc"
    rows = [
        (
            "v1",
            vendor_doc,
            "Company registration number: 8842917",
            {"kind": "text_line", "line": 5},
        ),
        (
            "v2",
            vendor_doc,
            "FY2025 audited financial statements were signed by Northbridge Audit LLP on 14 February 2026.",
            {"kind": "text_line", "line": 9},
        ),
        ("o1", order_doc, "Effective date: 1 February 2026.", {"kind": "text_line", "line": 8}),
        (
            "o2",
            order_doc,
            "Annual recurring service fee: EUR 24,000 excluding VAT.",
            {"kind": "text_line", "line": 10},
        ),
        (
            "c1",
            csv_doc,
            "Same 2026 annual cloud hosting agreement; effective date 1 March 2026; annual recurring service fee EUR 30,000 excluding VAT",
            {"kind": "csv_cell", "row": 2, "column": 3},
        ),
        ("c2", csv_doc, "ISO27001", {"kind": "csv_cell", "row": 5, "column": 2}),
        ("c3", csv_doc, "ISO 27001 certification", {"kind": "csv_cell", "row": 5, "column": 3}),
        (
            "c4",
            csv_doc,
            "Not certified; certification audit planned for Q3 2027",
            {"kind": "csv_cell", "row": 5, "column": 4},
        ),
        (
            "c5",
            csv_doc,
            "Cyber liability insurance limit EUR 5,000,000",
            {"kind": "csv_cell", "row": 3, "column": 3},
        ),
        (
            "d1",
            order_doc,
            "The Data Processing Agreement (DPA) was executed by both parties on 15 January 2026.",
            {"kind": "text_line", "line": 13},
        ),
    ]
    source_blocks = [
        SimpleNamespace(
            id=block_id,
            document_id=document_id,
            text_content=text,
            source_location=location,
        )
        for block_id, document_id, text, location in rows
    ]
    evidence = [
        {
            "block_id": block_id,
            "document_id": document_id,
            "filename": document_id,
            "text": text,
        }
        for block_id, document_id, text, _ in rows
    ]
    checklist = [
        {"key": "company_registration", "label": "Company registration", "required": True},
        {"key": "financial_statements", "label": "Financial statements", "required": True},
        {"key": "iso_27001", "label": "ISO 27001 certificate", "required": True},
        {"key": "cyber_insurance", "label": "Cyber insurance", "required": True},
        {"key": "dpa_sla", "label": "Data processing agreement / SLA", "required": True},
    ]

    findings = _build_case_findings(checklist, evidence, source_blocks)
    contradictions = [item for item in findings if item.finding_type == "contradiction"]
    missing = [item for item in findings if item.finding_type == "missing_item"]

    assert {item.title for item in contradictions} == {
        "Conflicting effective dates",
        "Conflicting annual service fees",
    }
    assert len(missing) == 1
    assert missing[0].checklist_item_key == "iso_27001"
    assert missing[0].evidence_quote == "Not certified; certification audit planned for Q3 2027"
    for finding in contradictions:
        assert finding.evidence_quote in {item.text_content for item in source_blocks}
        assert finding.secondary_evidence_quote in {item.text_content for item in source_blocks}


def test_executive_summary_draft_is_explicitly_pending_human_review() -> None:
    from services.model_gateway.gateway import ModelFinding

    findings = [
        ModelFinding(
            finding_type="contradiction",
            title="Conflicting effective dates",
            severity="critical",
            description="Two dates conflict.",
            evidence_block_id="a",
            evidence_quote="date A",
            secondary_evidence_block_id="b",
            secondary_evidence_quote="date B",
            confidence=1.0,
        )
    ]
    summary = _executive_summary_draft("Acme Cloud Services Ltd.", 3, findings)
    assert "Acme Cloud Services Ltd." in summary
    assert "1 cross-document contradiction" in summary
    assert "pending human review" in summary
