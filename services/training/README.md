# BLACK NEXUS 1 — offline fine-tuning pipeline

This is a local/offline training workflow. It does not run inside Render, does not upload user data, and does not automatically publish weights. Use a rented NVIDIA CUDA GPU (RunPod or Colab); this project cannot run QLoRA on the local AMD RX 550.

## 1. Export approved material

1. In Studio, enable Training Data Vault opt-in.
2. Add source documents you have rights to use, confirm their licence, jurisdiction and edition, then mark each one **Verified for training**.
3. Collect DPO preference pairs through Studio feedback / War Room.
4. Download the signed-in user's `training-export.jsonl` from the Knowledge Base training export endpoint.

Only opt-in records are exported. Never include personal data, patient data, confidential material, passwords, API keys, privileged legal material or content whose licence does not permit model training.

## 2. Prepare and filter the data

From `services/training`:

```bash
python prepare_dataset.py --input black-nexus-verified-training.jsonl --output prepared
```

The preparation step:
- accepts SFT chunks only when `verified`, `license_attested`, source hash, domain, jurisdiction and explicit opt-in metadata are present;
- removes duplicates, short chunks, likely emails/phone numbers and obvious secret strings;
- splits SFT data by source-document hash to reduce train/test leakage;
- places DPO pairs in `prepared/dpo_review_queue.jsonl` instead of trusting a thumbs-up as proof of factual accuracy.

Review each DPO pair against its source. Keep only examples whose chosen answer is factually grounded and whose rejected answer is demonstrably worse. In the review queue, set both `metadata.verified` and `metadata.reviewed_for_training` to `true` for approved pairs. Do not approve a pair just because it sounds fluent.

Then rerun preparation, passing the reviewed queue:

```bash
python prepare_dataset.py --input black-nexus-verified-training.jsonl --reviewed-dpo prepared/dpo_review_queue.jsonl --output prepared
```

The reviewed file replaces raw DPO candidates during this pass, avoiding duplicate shadowing. Check `prepared/manifest.json`; training is intentionally blocked until at least one approved DPO pair exists.

## 3. Train on one NVIDIA GPU

Create a CUDA environment using a current Unsloth-supported PyTorch/CUDA combination, then:

```bash
pip install -r requirements.txt
python train_nexus.py --prepared-dir prepared --base-model unsloth/Qwen2.5-3B-Instruct-bnb-4bit --output artifacts/black-nexus-1 --dry-run
python train_nexus.py --prepared-dir prepared --base-model unsloth/Qwen2.5-3B-Instruct-bnb-4bit --output artifacts/black-nexus-1
```

Defaults use 4-bit QLoRA, gradient checkpointing, SFT followed by DPO, batch size 1 and gradient accumulation 8. Adjust epochs and sequence length to the rented GPU's memory. GPU rental prices, startup time and total cost vary; a few dollars is not guaranteed.

For a different supported base model, pass its Unsloth model ID with `--base-model`. Fine-tune and evaluate each model family separately; do not assume one adapter is interchangeable across architectures.

## 4. Export and validate

The training script saves:
- `artifacts/black-nexus-1/adapter/` — LoRA adapter;
- `artifacts/black-nexus-1/black-nexus-1-q4_k_m.gguf` — merged Q4_K_M GGUF;
- `artifacts/black-nexus-1/training-manifest.json` — dataset counts, base model and export hash reference.

Before deploying the GGUF, run a held-out evaluation for factuality, citation correctness, refusal/safety behavior, language quality, tool use and regression against the unmodified base model. DPO can improve preference alignment but cannot guarantee elimination of hallucinations. Keep the original model available for rollback. Copy the GGUF to the self-hosted Ollama machine and register it with a reviewed Modelfile; do not commit model weights to Git.
## Free Colab / Kaggle GPU path (0 € target)

Prepare the verified dataset as described above, upload the resulting `prepared/` folder to a free Colab or Kaggle GPU notebook, and select an NVIDIA T4 runtime when available. Run:

```bash
python train_free_gpu.py --prepared-dir prepared --output artifacts/black-nexus-1
```

The launcher checks for CUDA, reports the GPU/VRAM, installs Unsloth unless `--skip-install` is supplied, then runs the same verified SFT → DPO → Q4_K_M export pipeline. Its T4-oriented defaults use Qwen2.5 1.5B, sequence length 1024, batch size 1 and gradient accumulation 8. Increase model size or sequence length only after confirming available VRAM.

Free GPU availability, session duration, usage quotas and network access are controlled by Google/Kaggle and are not guaranteed. The launcher makes no paid API or GPU rental calls. If a free GPU is unavailable, it exits with a clear error; it does not silently switch to paid compute. Keep the dataset and model artifact in your own Drive/Kaggle storage because notebook runtimes are temporary.
