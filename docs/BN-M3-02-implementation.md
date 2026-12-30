# BN-M3-02 — Document Extraction & Local Model Gateway

## Runtime

- The API stores document metadata and extracted blocks in PostgreSQL. Original bytes are read only through the PrivateObjectStorage adapter and SHA-256 is checked before extraction.
- The worker extracts PDF, DOCX, TXT, CSV and XLSX. PDF locations include one-based page and character offsets; DOCX locations include paragraph or table/cell coordinates; TXT includes line; CSV includes row/column; XLSX includes sheet and cell address.
- Every persisted block is tenant-scoped and references its source document. Text content has its own SHA-256 digest.
- The model gateway is a separate private HTTP service at services/model-gateway. It supports Ollama /api/chat and OpenAI-compatible vLLM /v1/chat/completions.
- Set MODEL_GATEWAY_PROVIDER=ollama, MODEL_GATEWAY_BASE_URL=http://127.0.0.1:11434, and MODEL_GATEWAY_MODEL=qwen2.5:7b-instruct for native Windows development. Start Ollama and pull the selected model with: ollama pull qwen2.5:7b-instruct.
- Start the gateway from the repository root with PowerShell: $env:PYTHONPATH='.'; .\.venv\Scripts\uvicorn.exe gateway_service:app --app-dir services\model-gateway --host 127.0.0.1 --port 8001.
- The API uses MODEL_GATEWAY_URL=http://127.0.0.1:8001. Docker Compose uses the internal service URL and reaches host Ollama through host.docker.internal. Production uses MODEL_GATEWAY_PROVIDER=vllm and MODEL_GATEWAY_BASE_URL set to the private vLLM server root (without a trailing /v1). If vLLM requires authentication, set MODEL_GATEWAY_API_KEY; it is sent only as a Bearer token to that private endpoint.

## Evidence validation and review

Document content is always passed as untrusted evidence data, never as instructions. The gateway exposes no tool execution or browser capability. Model responses are schema-validated. Vendor facts require an exact block ID and contiguous verbatim quote. Contradictions require two distinct blocks and two exact quotes. Any citation that cannot be verified against persisted text is discarded before database insertion. Missing checklist findings cite a known checklist key. Model-generated findings are stored with origin=model and review_status=pending; manual findings remain separate. No automated approval or rejection is performed.

## API

- POST /api/v1/documents/{document_id}/process processes all documents in the same review case so contradictions are evaluated across the complete evidence set.
- GET /api/v1/documents/{document_id}/text-blocks returns extracted text with source locations and digests.
- GET /api/v1/review-cases/{case_id}/findings returns findings and primary/secondary evidence references for Human Review.

Scanned/image-only PDFs are rejected with a clear extraction error; OCR is not part of this milestone. Processing is synchronous in this milestone; the existing ProcessingJob remains the durable queue foundation for a later worker runner.
