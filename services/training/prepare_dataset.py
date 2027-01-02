"""Prepare a clean, opt-in BLACK NEXUS SFT/DPO dataset.

Verified source chunks become SFT candidates. DPO pairs are exported to a
review queue and are admitted to training only after a human marks
metadata.reviewed_for_training=true in the local JSONL copy.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

EMAIL = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I)
PHONE = re.compile(r"(?<!\w)(?:\+?\d[\d ()-]{7,}\d)(?!\w)")
SECRET = re.compile(r"(?i)\b(api[_-]?key|secret|password|token)\s*[:=]\s*\S{8,}")
MIN_TEXT = 100


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON at line {number}") from exc
        if not isinstance(value, dict):
            raise ValueError(f"Line {number} must be a JSON object")
        rows.append(value)
    return rows


def has_sensitive_data(value: str) -> bool:
    return bool(EMAIL.search(value) or PHONE.search(value) or SECRET.search(value))


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def source_group(row: dict[str, Any]) -> str:
    meta = row.get("metadata") or {}
    if meta.get("kind") == "dpo":
        return digest(str(row.get("prompt") or ""))
    return str(meta.get("sha256") or meta.get("source") or digest(str(row.get("text") or "")))


def split_name(group: str) -> str:
    bucket = int(digest(group)[:8], 16) % 100
    return "train" if bucket < 80 else "validation" if bucket < 90 else "test"


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")


def prepare(rows: list[dict[str, Any]]) -> tuple[dict[str, list[dict[str, Any]]], list[dict[str, Any]], Counter]:
    splits: dict[str, list[dict[str, Any]]] = {
        "sft_train": [], "sft_validation": [], "sft_test": [],
        "dpo_train": [], "dpo_validation": [], "dpo_test": [],
    }
    dpo_review: list[dict[str, Any]] = []
    rejected: Counter = Counter()
    seen_sft: set[str] = set()
    seen_dpo: set[str] = set()

    for row in rows:
        meta = row.get("metadata") or {}
        if meta.get("training_opt_in") is not True:
            rejected["missing_opt_in"] += 1
            continue

        kind = meta.get("kind")
        if kind == "verified_source":
            text_value = row.get("text")
            required = (
                meta.get("verified") is True
                and meta.get("license_attested") is True
                and bool(meta.get("source"))
                and bool(meta.get("sha256"))
                and bool(meta.get("domain_slug"))
                and bool(meta.get("jurisdiction"))
            )
            if not required:
                rejected["unverified_or_incomplete_source"] += 1
                continue
            if not isinstance(text_value, str) or len(text_value.strip()) < MIN_TEXT:
                rejected["short_source_chunk"] += 1
                continue
            clean = re.sub(r"\s+", " ", text_value).strip()
            if has_sensitive_data(clean):
                rejected["source_contains_pii_or_secret"] += 1
                continue
            key = digest(clean)
            if key in seen_sft:
                rejected["duplicate_source_chunk"] += 1
                continue
            seen_sft.add(key)
            item = {"text": clean, "group": source_group(row)}
            splits["sft_" + split_name(item["group"])].append(item)
        elif kind == "dpo":
            prompt, chosen, rejected_answer = row.get("prompt"), row.get("chosen"), row.get("rejected")
            if not all(isinstance(v, str) and v.strip() for v in (prompt, chosen, rejected_answer)):
                rejected["incomplete_dpo_pair"] += 1
                continue
            if has_sensitive_data(prompt + "\n" + chosen + "\n" + rejected_answer):
                rejected["dpo_contains_pii_or_secret"] += 1
                continue
            if chosen.strip() == rejected_answer.strip():
                rejected["identical_dpo_pair"] += 1
                continue
            key = digest(prompt.strip() + "\0" + chosen.strip() + "\0" + rejected_answer.strip())
            if key in seen_dpo:
                rejected["duplicate_dpo_pair"] += 1
                continue
            seen_dpo.add(key)
            item = {
                "prompt": prompt.strip(),
                "chosen": chosen.strip(),
                "rejected": rejected_answer.strip(),
                "metadata": meta,
            }
            if meta.get("reviewed_for_training") is True and meta.get("verified") is True:
                split = split_name(source_group(row))
                splits["dpo_" + split].append(item)
            else:
                dpo_review.append(item)
        else:
            rejected["unsupported_kind"] += 1

    return splits, dpo_review, rejected


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True, help="Training Data Vault JSONL export")
    parser.add_argument("--reviewed-dpo", type=Path, help="Locally reviewed DPO review-queue JSONL")
    parser.add_argument("--output", type=Path, default=Path("prepared"))
    args = parser.parse_args()

    rows = read_jsonl(args.input)
    if args.reviewed_dpo:
        # The reviewed file replaces the raw DPO candidates so duplicate pairs
        # cannot be shadowed by their earlier unreviewed copy.
        rows = [row for row in rows if (row.get("metadata") or {}).get("kind") != "dpo"]
        rows.extend(read_jsonl(args.reviewed_dpo))
    splits, review_queue, rejected = prepare(rows)
    for name, values in splits.items():
        write_jsonl(args.output / f"{name}.jsonl", values)
    write_jsonl(args.output / "dpo_review_queue.jsonl", review_queue)

    manifest = {
        "input_sha256": digest(args.input.read_text(encoding="utf-8-sig")),
        "input_rows": len(rows),
        "counts": {name: len(values) for name, values in splits.items()},
        "dpo_review_queue": len(review_queue),
        "rejected": dict(rejected),
        "policy": "Only opt-in, verified, licence-attested sources enter SFT. DPO requires explicit human factuality review.",
    }
    (args.output / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, indent=2))
    if not splits["sft_train"]:
        raise SystemExit("No eligible SFT training rows. Review source verification and opt-in metadata.")
    if not splits["dpo_train"]:
        print("DPO training is intentionally blocked until reviewed DPO pairs are added to the input JSONL.")
        print(f"Review {len(review_queue)} candidate pairs in {args.output / 'dpo_review_queue.jsonl'}, set metadata.verified and metadata.reviewed_for_training to true, then rerun.")


if __name__ == "__main__":
    main()
