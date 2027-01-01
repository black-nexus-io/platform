"""Unsloth QLoRA SFT + DPO training for BLACK NEXUS local model adapters.

Input: JSONL exported from /api/v1/knowledge/training-export.jsonl.
Only verified source chunks and explicitly opted-in preference pairs are accepted.
Run on a compatible NVIDIA CUDA machine; this script does not upload data.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON on line {line_number}") from exc
        if not isinstance(row, dict):
            raise ValueError(f"Line {line_number} must contain a JSON object")
        rows.append(row)
    return rows


def prepare_datasets(rows: list[dict[str, Any]]) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    sft: list[dict[str, str]] = []
    dpo: list[dict[str, str]] = []
    for row in rows:
        metadata = row.get("metadata") or {}
        if metadata.get("training_opt_in") is not True:
            continue
        kind = metadata.get("kind")
        if kind == "verified_source":
            if (
                metadata.get("verified") is not True
                or metadata.get("license_attested") is not True
                or not metadata.get("source")
                or not metadata.get("sha256")
                or not metadata.get("domain_slug")
                or not metadata.get("jurisdiction")
            ):
                continue
            text_value = row.get("text")
            if isinstance(text_value, str) and len(text_value.strip()) >= 80:
                sft.append({"text": text_value.strip()})
        elif kind == "dpo":
            prompt, chosen, rejected = row.get("prompt"), row.get("chosen"), row.get("rejected")
            if all(isinstance(value, str) and value.strip() for value in (prompt, chosen, rejected)):
                dpo.append({"prompt": prompt.strip(), "chosen": chosen.strip(), "rejected": rejected.strip()})
    if not sft:
        raise ValueError("No verified, training-approved source chunks found. Verify documents and export again.")
    if not dpo:
        raise ValueError("No opted-in DPO pairs found. Collect War Room/Arena preferences with Training Data Vault enabled.")
    return sft, dpo


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, required=True, help="JSONL from the private training export endpoint")
    parser.add_argument("--output", type=Path, default=Path("artifacts/nexus-adapter"))
    parser.add_argument("--base-model", default="unsloth/Qwen2.5-3B-Instruct-bnb-4bit")
    parser.add_argument("--max-seq-length", type=int, default=2048)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    rows = read_jsonl(args.data)
    sft_rows, dpo_rows = prepare_datasets(rows)
    print(f"Validated dataset: {len(sft_rows)} verified source chunks; {len(dpo_rows)} opt-in DPO pairs.")
    if args.dry_run:
        return

    import torch
    from datasets import Dataset
    from trl import DPOConfig, DPOTrainer, SFTConfig, SFTTrainer
    from unsloth import FastLanguageModel

    if not torch.cuda.is_available():
        raise RuntimeError("QLoRA training requires a compatible NVIDIA CUDA runtime.")
    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=args.base_model,
        max_seq_length=args.max_seq_length,
        dtype=None,
        load_in_4bit=True,
    )
    model = FastLanguageModel.get_peft_model(
        model,
        r=16,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
        lora_alpha=16,
        lora_dropout=0,
        bias="none",
        use_gradient_checkpointing="unsloth",
        random_state=3407,
        use_rslora=False,
    )

    sft_dataset = Dataset.from_list(sft_rows)
    sft_args = SFTConfig(
        output_dir=str(args.output / "sft"),
        max_seq_length=args.max_seq_length,
        dataset_text_field="text",
        per_device_train_batch_size=1,
        gradient_accumulation_steps=8,
        learning_rate=2e-4,
        num_train_epochs=1,
        logging_steps=5,
        save_strategy="epoch",
        optim="adamw_8bit",
        report_to="none",
    )
    sft_trainer = SFTTrainer(model=model, tokenizer=tokenizer, train_dataset=sft_dataset, args=sft_args)
    sft_trainer.train()

    dpo_dataset = Dataset.from_list(dpo_rows)
    dpo_args = DPOConfig(
        output_dir=str(args.output / "dpo"),
        per_device_train_batch_size=1,
        gradient_accumulation_steps=8,
        learning_rate=5e-6,
        num_train_epochs=1,
        logging_steps=5,
        save_strategy="epoch",
        beta=0.1,
        max_length=args.max_seq_length,
        max_prompt_length=min(1024, args.max_seq_length // 2),
        optim="adamw_8bit",
        report_to="none",
    )
    dpo_trainer = DPOTrainer(model=model, ref_model=None, args=dpo_args,
                             train_dataset=dpo_dataset, tokenizer=tokenizer)
    dpo_trainer.train()

    args.output.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(str(args.output / "adapter"))
    tokenizer.save_pretrained(str(args.output / "adapter"))
    (args.output / "training-manifest.json").write_text(
        json.dumps({
            "base_model": args.base_model,
            "method": "Unsloth QLoRA SFT followed by DPO",
            "verified_source_chunks": len(sft_rows),
            "opt_in_dpo_pairs": len(dpo_rows),
            "input_sha256": __import__("hashlib").sha256(args.data.read_bytes()).hexdigest(),
        }, indent=2), encoding="utf-8")
    print(f"Adapter saved to {args.output / 'adapter'}")


if __name__ == "__main__":
    main()
