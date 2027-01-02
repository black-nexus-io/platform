"""Free-tier Colab/Kaggle launcher for BLACK NEXUS QLoRA + DPO.

This orchestrates the existing verified-data preparation and training pipeline.
It requires a free NVIDIA CUDA runtime (e.g. Colab/Kaggle T4); availability and
quotas are controlled by the provider. No paid endpoint is called.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def detect_environment() -> str:
    if os.environ.get("COLAB_RELEASE_TAG") or Path("/content").exists():
        return "Google Colab"
    if Path("/kaggle/working").exists():
        return "Kaggle"
    return "local CUDA"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepared-dir", type=Path, default=Path("prepared"))
    parser.add_argument("--output", type=Path, default=Path("artifacts/black-nexus-1"))
    parser.add_argument(
        "--base-model",
        default="unsloth/Qwen2.5-1.5B-Instruct-bnb-4bit",
        help="Use 1.5B for T4 memory headroom; override only after checking VRAM.",
    )
    parser.add_argument("--max-seq-length", type=int, default=1024)
    parser.add_argument("--sft-epochs", type=float, default=1.0)
    parser.add_argument("--dpo-epochs", type=float, default=1.0)
    parser.add_argument(
        "--skip-install",
        action="store_true",
        help="Skip installing/upgrading Unsloth in the current notebook runtime.",
    )
    args = parser.parse_args()

    os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

    prepared = args.prepared_dir.resolve()
    required = [
        prepared / "manifest.json",
        prepared / "sft_train.jsonl",
        prepared / "dpo_train.jsonl",
    ]
    missing = [str(path) for path in required if not path.is_file()]
    if missing:
        raise SystemExit(
            "Prepared dataset is incomplete. Run prepare_dataset.py first. Missing: "
            + ", ".join(missing)
        )

    print(f"Environment: {detect_environment()}")
    print(f"Prepared dataset: {prepared}")
    print("Checking free NVIDIA CUDA runtime…")
    try:
        import torch
    except ImportError as exc:
        raise SystemExit(
            "PyTorch is not installed. Use a Colab/Kaggle GPU notebook and rerun."
        ) from exc

    if not torch.cuda.is_available():
        raise SystemExit(
            "No NVIDIA CUDA GPU is available. Select a free T4 GPU runtime in Colab "
            "or enable a GPU accelerator in Kaggle. CPU/AMD training is not supported."
        )

    props = torch.cuda.get_device_properties(0)
    vram_gib = props.total_memory / (1024**3)
    print(f"GPU: {props.name} · VRAM: {vram_gib:.1f} GiB")
    if vram_gib < 14:
        print(
            "WARNING: less than 14 GiB VRAM detected. Reduce sequence length or use "
            "a smaller base model if CUDA runs out of memory."
        )

    if not args.skip_install:
        print("Installing/upgrading Unsloth and its compatible training dependencies…")
        subprocess.check_call(
            [sys.executable, "-m", "pip", "install", "--upgrade", "unsloth"]
        )

    command = [
        sys.executable,
        str(ROOT / "train_nexus.py"),
        "--prepared-dir",
        str(prepared),
        "--output",
        str(args.output.resolve()),
        "--base-model",
        args.base_model,
        "--max-seq-length",
        str(args.max_seq_length),
        "--sft-epochs",
        str(args.sft_epochs),
        "--dpo-epochs",
        str(args.dpo_epochs),
    ]
    print("Starting QLoRA SFT → reviewed-pair DPO → Q4_K_M GGUF export.")
    subprocess.check_call(command)
    model_path = args.output.resolve() / "black-nexus-1-q4_k_m.gguf"
    if not model_path.is_file() or model_path.stat().st_size == 0:
        raise SystemExit("Training command completed without the expected GGUF artifact.")
    print(f"SUCCESS: {model_path} ({model_path.stat().st_size:,} bytes)")
    print("Evaluate held-out factuality, citation accuracy and safety before deployment.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
