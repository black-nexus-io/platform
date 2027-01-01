# BLACK NEXUS model training

This is an offline, opt-in training pipeline. It does not run inside the production API and never uploads user documents or model weights.

## Data path

1. Upload source documents to Studio → Knowledge Base.
2. Review extracted text and mark a document **Verified for training** only when you have rights to use it and have checked provenance, edition/date, jurisdiction and accuracy.
3. Enable Training Data Vault opt-in in Studio → Personal memory. War Room/Arena preference pairs are recorded only while that preference is enabled.
4. Download `/api/v1/knowledge/training-export.jsonl` while signed in. The endpoint refuses export unless training opt-in is enabled. It includes only verified source chunks and that user's opt-in DPO examples.
5. Validate without training: `python train_nexus.py --data black-nexus-verified-training.jsonl --dry-run`.
6. Train on a CUDA machine: install `requirements.txt`, then run the same command without `--dry-run`.

## Model targets

- Pulse/Horizon family: Qwen2.5 3B Instruct (default).
- Vector family: pass a compatible Unsloth Gemma 3 4B Instruct 4-bit model with `--base-model`.

Run a separate adapter job per base model. Do not merge adapters into production until they pass held-out factuality, citation, safety, regression and profession-specific evaluations. The script is a reproducible starting pipeline, not a claim that any model has already been fine-tuned.

## Data quality and privacy gates

- SFT source text is accepted only when metadata marks it verified, license-attested, jurisdiction-tagged and training-opted-in.
- DPO pairs are accepted only when the user opted in and both chosen/rejected responses are present.
- Never include patient identifiers, personal data, privileged legal material, confidential company data, copyrighted material without permission, or data whose licence does not allow model training.
- Keep train/validation/test splits by source document to reduce leakage.
- Seeded Domain Knowledge Packs are an official-source directory only. They are not a claim that those sites have been crawled, mirrored or ingested. Confirm jurisdiction and current source edition before relying on a reference.
