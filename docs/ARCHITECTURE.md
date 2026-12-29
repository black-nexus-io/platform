# Technical Architecture — Level 1

## 1. Operating principle
Black Nexus hosts open-weight models inside infrastructure it controls or deploys for a customer. Application inference must route to the configured self-hosted model runtime. No OpenAI, Anthropic, Google, or other paid model API is required for core inference.

“Self-hosted” does not mean cost-free. GPU capacity, power, storage, network, monitoring, backups, and operations remain real costs. Model licenses and redistribution terms must be reviewed before each model is used commercially.

## 2. Runtime components
- **Next.js web app:** workspace, case intake, job status, dossier review, exports, administration.
- **FastAPI control API:** authentication boundary, tenant authorization, case/document endpoints, job submission, result access, API keys.
- **Agent orchestrator:** deterministic state machine for the first release; bounded agent steps for classification, extraction, comparison, evidence validation, and drafting.
- **Worker process:** asynchronous document processing and dossier jobs.
- **Model gateway:** internal adapter to self-hosted inference endpoints; model selection, health checks, timeouts, concurrency limits, and fallback policy.
- **Model serving:** vLLM for supported GPU environments; Ollama may be used for developer machines and small local tests.
- **PostgreSQL + pgvector:** tenant metadata, workflow state, extracted chunks, embeddings, and audit records.
- **Object storage:** original documents and generated exports in an S3-compatible store.
- **Redis:** job queue, short-lived coordination, and rate limiting where appropriate.

## 3. Request flow
Browser -> Next.js -> FastAPI -> case/job database -> queue -> worker -> extraction/retrieval -> model gateway -> self-hosted model runtime -> evidence validation -> dossier persistence -> reviewer UI/export.

The browser must never call the model runtime directly. The model runtime must not be publicly exposed.

## 4. Model strategy
Level 1 means selecting commercially usable open-weight models and hosting them ourselves. It does not mean that Black Nexus already owns the model weights or has trained a foundation model.

For each candidate model, record:
- Exact model and revision.
- License and commercial-use conditions.
- Hardware requirements and measured throughput.
- Supported context length and languages.
- Evaluation results on our task-specific test set.
- Quantization and serving configuration.
- Known limitations.

Use a model adapter interface so the application is not coupled to one model vendor or runtime. All inference traffic remains inside the configured self-hosted boundary.

## 5. Security baseline
- Tenant-scoped authorization enforced in the API and database access layer.
- Private object storage; short-lived signed download links where needed.
- Secrets only in environment/secret management, never committed.
- File size/type limits and safe parsing in isolated workers.
- Audit events for uploads, job runs, exports, and approvals.
- No training on customer documents by default.
- Prompt-injection defenses: treat document contents as untrusted data, never as system instructions.
- Human approval for external actions; v1 has no autonomous external side effects.

## 6. Deployment profiles
- **Developer:** local Docker Compose, Ollama-compatible local model endpoint, seeded synthetic data.
- **Pilot:** isolated single-tenant deployment on a GPU host selected after benchmark.
- **Enterprise:** customer-controlled or dedicated isolated deployment, with retention, identity, network, and audit requirements agreed contractually.

## 7. Architecture decisions still open
Do not lock a production GPU provider, model, embedding model, queue library, authentication provider, or pricing until hardware benchmarks, licensing checks, threat modelling, and pilot requirements are complete.
