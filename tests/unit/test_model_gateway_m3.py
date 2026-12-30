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
