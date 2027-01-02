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


def test_training_pipeline_requires_verified_sft_and_human_reviewed_dpo() -> None:
    module_path = Path(__file__).parents[2] / "services" / "training" / "prepare_dataset.py"
    spec = importlib.util.spec_from_file_location("nexus_prepare_dataset", module_path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    rows = [
        {"text": "A verified source excerpt with useful factual detail. " * 8,
         "metadata": {"kind": "verified_source", "source": "manual.pdf", "sha256": "abc",
                      "domain_slug": "law", "jurisdiction": "Montenegro", "license_attested": True,
                      "verified": True, "training_opt_in": True}},
        {"prompt": "Question about verified material", "chosen": "Supported answer", "rejected": "Weak answer",
         "metadata": {"kind": "dpo", "training_opt_in": True}},
        {"text": "Unverified content " * 8,
         "metadata": {"kind": "verified_source", "source": "unverified.txt", "sha256": "def",
                      "domain_slug": "law", "jurisdiction": "Montenegro", "license_attested": True,
                      "verified": False, "training_opt_in": True}},
        {"prompt": "No consent", "chosen": "A", "rejected": "B",
         "metadata": {"kind": "dpo", "training_opt_in": False}},
    ]
    splits, review_queue, rejected = module.prepare(rows)
    assert sum(len(splits[f"sft_{name}"]) for name in ("train", "validation", "test")) == 1
    assert sum(len(splits[f"dpo_{name}"]) for name in ("train", "validation", "test")) == 0
    assert len(review_queue) == 1
    assert rejected["unverified_or_incomplete_source"] == 1

    approved = dict(rows[1])
    approved["metadata"] = rows[1]["metadata"] | {"verified": True, "reviewed_for_training": True}
    approved_splits, _, _ = module.prepare([rows[0], approved])
    assert sum(len(approved_splits[f"dpo_{name}"]) for name in ("train", "validation", "test")) == 1
