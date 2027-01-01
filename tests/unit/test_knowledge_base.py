from __future__ import annotations

import importlib.util
from pathlib import Path

from app.knowledge_routes import _chunks, _extract_text, router


def test_knowledge_routes_are_registered() -> None:
    paths = {getattr(route, "path", "") for route in router.routes}
    assert "/api/v1/knowledge/documents" in paths
    assert "/api/v1/knowledge/search" in paths
    assert "/api/v1/knowledge/domain-packs" in paths


def test_plain_text_extraction_and_chunking_preserve_page_metadata() -> None:
    text, pages = _extract_text("reference.txt", b"Verified reference material. " * 80)
    chunks = _chunks(pages, size=180, overlap=30)
    assert text.startswith("Verified reference")
    assert chunks
    assert all(page is None for page, _ in chunks)
    assert all(len(chunk) >= 40 for _, chunk in chunks)


def test_training_pipeline_accepts_only_opted_in_verified_sources_and_dpo() -> None:
    module_path = Path(__file__).parents[2] / "services" / "training" / "train_nexus.py"
    spec = importlib.util.spec_from_file_location("nexus_training", module_path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    rows = [
        {"text": "A verified source excerpt " * 8,
         "metadata": {"kind": "verified_source", "source": "manual.pdf", "sha256": "abc",
                      "domain_slug": "law", "jurisdiction": "Montenegro", "license_attested": True,
                      "verified": True, "training_opt_in": True}},
        {"prompt": "Question", "chosen": "Supported answer", "rejected": "Weak answer",
         "metadata": {"kind": "dpo", "training_opt_in": True}},
        {"text": "Unverified content " * 8,
         "metadata": {"kind": "verified_source", "source": "unverified.txt", "sha256": "def",
                      "domain_slug": "law", "jurisdiction": "Montenegro", "license_attested": True,
                      "verified": False, "training_opt_in": True}},
        {"prompt": "No consent", "chosen": "A", "rejected": "B",
         "metadata": {"kind": "dpo", "training_opt_in": False}},
    ]
    sft, dpo = module.prepare_datasets(rows)
    assert len(sft) == 1
    assert len(dpo) == 1
