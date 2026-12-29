# Technical Architecture — Nexus Dossier Engine MVP

**Status:** Approved architectural baseline
**Scope:** Vendor Onboarding + Vendor Renewal

## 1. Operating principles

- Core inference runs through a Black Nexus-controlled self-hosted open-weight model runtime. No paid third-party model API is required.
- PostgreSQL is mandatory and is the system of record.
- Docker Engine and Docker Compose are mandatory for local development and integration tests.
- Start with a modular monolith/control API and bounded worker/orchestrator processes; avoid premature microservices.
- Deterministic application code owns permissions, validation, workflow state, evidence integrity, and audit. Models assist with extraction and analysis, not business decisions.

Self-hosting is not cost-free. GPU, power, storage, network, monitoring, backups, and operations remain real costs. Review model licenses before commercial use.

## 2. Runtime components

- Next.js + TypeScript: workspace, vendor records, onboarding/renewal intake, upload, job status, findings, review, dossier, and export UI.
- FastAPI: authentication boundary, tenant authorization, vendor/case/document APIs, job submission, results, reviewer actions, and API access.
- PostgreSQL (mandatory): tenant/user metadata, vendors, cases, document metadata, jobs, facts, findings, evidence, dossier versions, review actions, and audit events. Use schema migrations from the first change.
- Redis: asynchronous job queue and short-lived coordination; included in Docker Compose development profile.
- Private S3-compatible object storage: originals and exports; use SeaweedFS locally as the S3-compatible object store.
- Worker: safe parsing, extraction, chunking, and bounded dossier processing.
- Orchestrator: deterministic state machine for classification, extraction, comparison, evidence validation, drafting, and review-ready completion.
- Model Gateway: internal adapter for self-hosted inference, health checks, timeouts, concurrency limits, and telemetry.
- Model runtime: Ollama for local development/small tests; vLLM for supported GPU pilot deployments after benchmark and license review.
- Docker Compose: reproducible local service topology, health checks, persistent volumes, and service networking.

## 3. Request and processing flow

Browser -> Next.js -> FastAPI -> PostgreSQL case/job state -> Redis queue -> worker -> safe extraction -> orchestrator -> internal Model Gateway -> self-hosted model runtime -> deterministic evidence validation -> PostgreSQL findings/dossier state -> reviewer UI/export.

Browser never calls model runtime directly. Model runtime is not publicly exposed. PostgreSQL is never replaced by local JSON/files or an in-memory database for application state.

## 4. Mandatory Docker development baseline

Repository must contain infra/dev/docker-compose.yml and a documented .env.example.

Required initial infrastructure services:

- PostgreSQL: supported major version, persistent named volume, health check, application credentials.
- Redis: health check and service networking.
- SeaweedFS: private local S3-compatible storage, persistent named volume, health check.

Add application services when Dockerfiles and health endpoints exist: api, worker, web. Model runtime may be an opt-in Compose profile because model weights and GPU resources are substantial; it remains reachable only through the internal Model Gateway.

Do not publish PostgreSQL, Redis, object-storage administration, or model-runtime ports to an untrusted public interface.

Document at minimum:

- docker compose -f infra/dev/docker-compose.yml up -d
- docker compose -f infra/dev/docker-compose.yml ps
- docker compose -f infra/dev/docker-compose.yml logs -f
- docker compose -f infra/dev/docker-compose.yml down
- docker compose -f infra/dev/docker-compose.yml down -v (destructive: removes local data volumes)

## 5. Data and persistence rules

- PostgreSQL is the authoritative system of record.
- Use migration-managed schema changes; no manual-only schema setup.
- Use tenant identifiers on tenant-owned records and enforce authorization in every data access path.
- Store file bytes in object storage; store metadata, ownership, checksums, processing state, and object keys in PostgreSQL.
- Store evidence as structured references to document ID and page/section/sheet/cell/character range where available.
- Preserve prior dossier versions and review decisions; renewal creates a new case linked to the prior dossier rather than overwriting it.
- Use transactions for reviewer disposition and audit event writes.
- Add pgvector only when a defined retrieval requirement and evaluation justify it.

## 6. Security baseline

Tenant-scoped authorization; private object storage and short-lived downloads; secrets only in environment/secret management; file size/type limits and safe parsing in isolated workers; audit events for uploads, jobs, exports, reviewer actions, and approvals; no training on customer documents by default; document content treated as untrusted data; human approval for external actions; documented and tested backup, retention, deletion, and restore procedures before pilot.

## 7. Model strategy

Level 1 means selecting commercially usable open-weight models and hosting them ourselves. It does not mean Black Nexus already owns model weights or has trained a foundation model.

For every candidate, record exact model/revision, license, commercial-use terms, hardware, throughput, context length, language coverage, evaluation results, quantization, serving configuration, and limitations. Keep inference behind a provider-neutral internal adapter.

## 8. Deployment profiles

- Developer: Docker Compose with PostgreSQL, Redis, SeaweedFS, application services as available, synthetic fixtures, and optional Ollama profile.
- Pilot: isolated deployment on selected GPU host; PostgreSQL backups, private object storage, monitoring, access controls, and documented retention.
- Enterprise: dedicated or customer-controlled deployment with identity, network, retention, audit, and support requirements agreed contractually.

## 9. Decisions intentionally open

Do not lock production GPU provider, exact model, embedding model, queue library, authentication provider, or pricing until licensing review, threat modelling, hardware benchmarks, and pilot requirements are complete. PostgreSQL and Docker are not open decisions; they are mandatory.
