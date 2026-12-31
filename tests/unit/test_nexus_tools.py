from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "services" / "model-gateway"))

from nexus_tools import _analyze, _calculate, _public_url


def test_safe_calculator_handles_arithmetic_and_functions() -> None:
    assert _calculate("2 * (3 + 4)") == 14
    assert _calculate("sqrt(81) + 1") == 10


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
