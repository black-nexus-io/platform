from __future__ import annotations

import pytest
from pydantic import ValidationError
from services.model_gateway.gateway import AnalysisResult, LocalModelGateway


def test_gateway_supports_only_known_provider_protocols() -> None:
    assert (
        LocalModelGateway(provider="ollama", base_url="http://localhost:11434").provider == "ollama"
    )
    assert (
        LocalModelGateway(provider="vllm", base_url="http://localhost:8000/v1").provider == "vllm"
    )
    with pytest.raises(ValueError):
        LocalModelGateway(provider="external-paid-api")


def test_structured_output_rejects_invalid_severity_and_confidence() -> None:
    with pytest.raises(ValidationError):
        AnalysisResult.model_validate(
            {
                "findings": [
                    {
                        "finding_type": "risk_signal",
                        "title": "X",
                        "severity": "unknown",
                        "description": "Y",
                        "confidence": 1.4,
                    }
                ]
            }
        )


def test_structured_output_requires_exact_evidence_fields_for_facts() -> None:
    with pytest.raises(ValidationError):
        AnalysisResult.model_validate(
            {"vendor_facts": [{"field_key": "registration_number", "value": "123"}]}
        )


def test_gateway_fills_missing_quotes_only_from_the_referenced_source_block() -> None:
    from services.model_gateway.gateway import ground_model_evidence

    result = AnalysisResult.model_validate(
        {
            "findings": [
                {
                    "finding_type": "contradiction",
                    "title": "Conflicting effective dates",
                    "severity": "high",
                    "description": "The agreement dates differ.",
                    "evidence_block_id": "block-a",
                    "evidence_quote": None,
                    "secondary_evidence_block_id": "block-b",
                    "secondary_evidence_quote": "not a real quote",
                    "checklist_item_key": None,
                    "confidence": 0.9,
                }
            ]
        }
    )
    blocks = [
        {"block_id": "block-a", "text": "Effective date: 1 February 2026."},
        {"block_id": "block-b", "text": "Effective date: 1 March 2026."},
    ]

    grounded = ground_model_evidence(result, blocks)
    finding = grounded.findings[0]
    assert finding.evidence_quote == blocks[0]["text"]
    assert finding.secondary_evidence_quote == blocks[1]["text"]
    assert finding.evidence_quote in blocks[0]["text"]
    assert finding.secondary_evidence_quote in blocks[1]["text"]
