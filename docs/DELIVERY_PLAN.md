# BLACK NEXUS Delivery Plan

## Phase 1 — Core MVP

- Unified FastAPI control plane and NEXUS STUDIO workspace.
- Ollama-backed model catalogue and chat completions.
- Sequential specialist-agent orchestration.
- Tenant-scoped `nx_` API key lifecycle.
- PostgreSQL migrations, readiness checks and developer documentation.

## Phase 2 — Secure API and usage

- Bearer API-key authentication on inference and agent endpoints.
- Per-request usage ledger with model, tenant, key, token counts, latency and outcome.
- Quotas, rate limiting, key scopes, audit events and usage dashboard.
- API integration examples and client SDK foundation.

## Phase 3 — Persistent NEXUS AGENTS

- Durable agent run state and resumability.
- User/tenant-scoped memory with explicit opt-in, retention and deletion.
- Retrieval evaluation using pgvector; memory isolation tests.
- Agent definitions, tool permissioning and execution budgets.

## Phase 4 — NEXUS BUSINESS and CLOUD

- Production identity and self-service account onboarding.
- Subscription, prepaid-credit or usage billing design and reconciliation.
- GPU capacity management, observability, backup/restore and deployment automation.
- Security review, load testing and commercial model-license review.

## Release rule

A feature is not complete because its UI exists. Require automated tests, authorization tests, database migration checks and end-to-end verification against the self-hosted runtime. Do not expose local development identity or internal model-runtime ports publicly.
