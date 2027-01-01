from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "services" / "model-gateway"))

from nexus_tools import _analyze, _calculate, _public_url
from gateway_service import _requested_arithmetic_expression

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "apps" / "api"))
from app.platform_routes import _apply_response_language_policy


def test_response_language_policy_covers_serbian_and_rag_definition() -> None:
    messages = [
        {"role": "system", "content": "You are Nexus 1 Vector. Analyze systematically."},
        {"role": "user", "content": "Objasni šta je RAG."},
    ]
    _apply_response_language_policy(messages)
    assert "same language" in messages[0]["content"].lower()
    assert "Serbian" in messages[0]["content"]
    assert "Retrieval-Augmented Generation" in messages[0]["content"]
    assert "Never invent a different expansion of RAG" in messages[0]["content"]


def test_safe_calculator_handles_arithmetic_and_functions() -> None:
    assert _calculate("2 * (3 + 4)") == 14
    assert _calculate("sqrt(81) + 1") == 10


def test_safe_calculator_parses_european_thousands_and_decimals() -> None:
    assert _calculate("18.450 * 0,21 + 340") == pytest.approx(4214.5)
    assert _calculate("1.234.567,89 + 0,11") == pytest.approx(1234568)


def test_calculator_request_extraction_keeps_european_number_format() -> None:
    messages = [{"role": "user", "content": "Izračunaj 18.450 * 0,21 + 340 i objasni uštedu."}]
    assert _requested_arithmetic_expression(messages) == "18.450 * 0,21 + 340"


def test_safe_calculator_rejects_code_execution() -> None:
    with pytest.raises(ValueError):
        _calculate("__import__('os').system('whoami')")


def test_data_analyzer_summarizes_numeric_columns() -> None:
    result = _analyze('[{"revenue": 10}, {"revenue": 20}, {"revenue": 30}]')
    assert result["row_count"] == 3
    assert result["numeric_columns"]["revenue"]["mean"] == 20


def test_url_fetch_rejects_loopback_and_local_hosts() -> None:
    with pytest.raises(ValueError):
        _public_url("http://127.0.0.1:8010/health")
    with pytest.raises(ValueError):
        _public_url("file:///etc/passwd")


def test_safe_calculator_handles_european_format():
    assert _calculate("18.450 * 0,71 + 340") == 13439.5


def test_calculator_auto_detects_expression_without_command_word():
    assert _requested_arithmetic_expression([
        {"role": "user", "content": "18.450 * 0,71 + 340"}
    ]) == "18.450 * 0,71 + 340"


def test_calculator_does_not_extract_arithmetic_from_unrelated_prose():
    assert _requested_arithmetic_expression([
        {"role": "user", "content": "Explain why 2 + 2 equals 4"}
    ]) is None
