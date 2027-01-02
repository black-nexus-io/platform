"""Unsloth QLoRA SFT + DPO and Q4_K_M GGUF export for BLACK NEXUS.

Run only on a CUDA GPU machine (RunPod/Colab). Training data stays local.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from prepare_dataset import read_jsonl


def load_prepared(directory: Path) -> tuple[list[dict[str, str]], list[dict[str, str]], list[dict[str, str]], list[dict[str, str]]]:
    sft_train = [{"text": row["text"]} for row in read_jsonl(directory / "sft_train.jsonl")]
    sft_eval = [{"text": row["text"]} for row in read_jsonl(directory / "sft_validation.jsonl")]
    dpo_train = [
        {key: row[key] for key in ("prompt", "chosen", "rejected")}
        for row in read_jsonl(directory / "dpo_train.jsonl")
    ]
    dpo_eval = [
        {key: row[key] for key in ("prompt", "chosen", "rejected")}
        for row in read_jsonl(directory / "dpo_validation.jsonl")
    ]
    if not sft_train:
        raise ValueError("No clean SFT training rows. Run prepare_dataset.py and verify the source metadata.")
    if not dpo_train:
        raise ValueError(
            "No human-reviewed DPO pairs. Review prepared/dpo_review_queue.jsonl, "
            "set metadata.verified=true and metadata.reviewed_for_training=true, "
            "then rerun prepare_dataset.py with --reviewed-dpo."
        )
    return sft_train, sft_eval, dpo_train, dpo_eval


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--prepared-dir", type=Path, default=Path("prepared"))
    parser.add_argument("--output", type=Path, default=Path("artifacts/black-nexus-1"))
    parser.add_argument("--base-model", default="unsloth/Qwen2.5-3B-Instruct-bnb-4bit")
    parser.add_argument("--max-seq-length", type=int, default=2048)
    parser.add_argument("--sft-epochs", type=float, default=1.0)
    parser.add_argument("--dpo-epochs", type=float, default=1.0)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    sft_train, sft_eval, dpo_train, dpo_eval = load_prepared(args.prepared_dir)
    print(
        f"Validated: SFT train={len(sft_train)}, SFT validation={len(sft_eval)}, "
        f"DPO train={len(dpo_train)}, DPO validation={len(dpo_eval)}"
    )
    if args.dry_run:
        return

    import torch
    from datasets import Dataset
    from trl import DPOConfig, DPOTrainer, SFTConfig, SFTTrainer
    from unsloth import FastLanguageModel

    if not torch.cuda.is_available():
        raise RuntimeError("Unsloth QLoRA requires an NVIDIA CUDA GPU. CPU/AMD Radeon training is not supported by this run script.")

    args.output.mkdir(parents=True, exist_ok=True)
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

    sft_args = SFTConfig(
        output_dir=str(args.output / "sft"),
        max_seq_length=args.max_seq_length,
        dataset_text_field="text",
        per_device_train_batch_size=1,
        per_device_eval_batch_size=1,
        gradient_accumulation_steps=8,
        learning_rate=2e-4,
        num_train_epochs=args.sft_epochs,
        logging_steps=5,
        save_strategy="epoch",
        eval_strategy="epoch" if sft_eval else "no",
        optim="adamw_8bit",
        report_to="none",
    )
    sft_trainer = SFTTrainer(
        model=model,
        tokenizer=tokenizer,
        train_dataset=Dataset.from_list(sft_train),
        eval_dataset=Dataset.from_list(sft_eval) if sft_eval else None,
        args=sft_args,
    )
    sft_trainer.train()

    dpo_args = DPOConfig(
        output_dir=str(args.output / "dpo"),
        per_device_train_batch_size=1,
        per_device_eval_batch_size=1,
        gradient_accumulation_steps=8,
        learning_rate=5e-6,
        num_train_epochs=args.dpo_epochs,
        logging_steps=5,
        save_strategy="epoch",
        eval_strategy="epoch" if dpo_eval else "no",
        beta=0.1,
        max_length=args.max_seq_length,
        max_prompt_length=min(1024, args.max_seq_length // 2),
        optim="adamw_8bit",
        report_to="none",
    )
    dpo_trainer = DPOTrainer(
        model=model,
        ref_model=None,
        args=dpo_args,
        train_dataset=Dataset.from_list(dpo_train),
        eval_dataset=Dataset.from_list(dpo_eval) if dpo_eval else None,
        tokenizer=tokenizer,
    )
    dpo_trainer.train()

    adapter_dir = args.output / "adapter"
    model.save_pretrained(str(adapter_dir))
    tokenizer.save_pretrained(str(adapter_dir))

    gguf_dir = args.output / "gguf"
    gguf_dir.mkdir(parents=True, exist_ok=True)
    if not hasattr(model, "save_pretrained_gguf"):
        raise RuntimeError("This Unsloth build does not expose save_pretrained_gguf; upgrade Unsloth before export.")
    model.save_pretrained_gguf(str(gguf_dir), tokenizer, quantization_method="q4_k_m")
    candidates = sorted(gguf_dir.rglob("*.gguf"), key=lambda item: item.stat().st_size, reverse=True)
    if not candidates:
        raise RuntimeError("Unsloth finished training but no GGUF file was produced.")
    final_gguf = args.output / "black-nexus-1-q4_k_m.gguf"
    candidates[0].replace(final_gguf)

    manifest = {
        "model_name": "BLACK NEXUS 1",
        "base_model": args.base_model,
        "method": "Unsloth QLoRA SFT followed by DPO",
        "quantization": "Q4_K_M",
        "sft_train_rows": len(sft_train),
        "sft_validation_rows": len(sft_eval),
        "dpo_train_pairs": len(dpo_train),
        "dpo_validation_pairs": len(dpo_eval),
        "prepared_manifest_sha256": hashlib.sha256((args.prepared_dir / "manifest.json").read_bytes()).hexdigest(),
        "gguf_file": final_gguf.name,
        "gguf_bytes": final_gguf.stat().st_size,
        "note": "Evaluate factuality, citation accuracy, safety and regressions on a held-out test set before deployment.",
    }
    (args.output / "training-manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
