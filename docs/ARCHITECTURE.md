# BLACK NEXUS Core Platform Architecture

**Product:** Independent self-hosted AI platform — Level 1 independence.

## Product structure

- **BLACK NEXUS:** parent company and shared core platform.
- **NEXUS MODELS:** open-weight models served on infrastructure controlled by BLACK NEXUS.
- **NEXUS AGENTS:** orchestrated specialist agents with persistent, user-scoped memory.
- **NEXUS CLOUD:** compute, networking, storage, deployment and observability.
- **NEXUS API:** OpenAI-compatible REST API, API credentials, usage metering and billing.
- **NEXUS STUDIO:** public consumer workspace for chat and multi-agent tasks.
- **NEXUS BUSINESS:** subscriptions, billing, customer and internal operations.

NEXUS API and NEXUS STUDIO are the first two product surfaces. They must use the same identity, model gateway, agent runtime, policy layer, persistence and metering services. No duplicated inference stack.

## Architecture

```text
                         BLACK NEXUS CORE
                                |
              +-----------------+-----------------+
              |                                   |
          NEXUS API                           NEXUS STUDIO
       REST / API keys                      Web workspace
              |                                   |
              +-----------------+-----------------+
                                |
                     FastAPI control plane
                                |
          +---------------------+---------------------+
          |                     |                     |
     Identity & IAM       Usage / Billing       Agent Orchestrator
          |                     |                     |
          +---------------------+---------------------+
                                |
                        Model Gateway
                                |
                      Ollama (local MVP)
                                |
                 Open-weight model runtime

       PostgreSQL 16 + pgvector / Redis / object storage
```

## Technology baseline

- Web: Next.js 15, React 19, TypeScript.
- API/control plane: Python 3.12, FastAPI, Pydantic.
- Persistence: PostgreSQL 16, SQLAlchemy, Alembic, pgvector.
- Inference: Ollama for local MVP; provider-neutral adapter for later vLLM deployments.
- Supporting infrastructure: Redis, S3-compatible storage, Docker Compose.

## MVP scope

1. Model catalogue from the locally running Ollama instance.
2. OpenAI-compatible non-streaming `POST /v1/chat/completions`.
3. `POST /v1/agents/run` with bounded sequential specialist roles.
4. Tenant-scoped `nx_` API key creation, listing and revocation.
5. NEXUS STUDIO chat, model selection, agent-team execution and API-key management.
6. PostgreSQL as the source of truth; health/readiness endpoints.

## Production gates — not yet complete

- Enforce bearer API keys on all developer inference requests; retain a separate verified session path for Studio.
- Persist per-request usage ledger entries and expose usage/limits to account owners.
- Add durable, tenant/user-scoped agent memory with explicit retention and deletion controls.
- Production identity, rate limits, quotas, abuse controls, billing integration and webhook reconciliation.
- Streaming responses, cancellation, request idempotency, audit trails and operational metrics.
- Threat model, license review, load tests, backup/restore drills and production deployment review.

The local development identity is not production authentication. A successful local Ollama call does not establish commercial readiness. Level 1 independence means self-hosting commercially permitted open-weight models; it does not mean BLACK NEXUS owns or has trained a foundation model. GPU, power, storage and operations remain real costs.

## Data and migration policy

PostgreSQL is authoritative. Schema changes are migration-managed. Existing pre-platform migrations are retained as immutable historical database lineage because later migrations depend on them; they are not part of the active product domain or public API. Do not drop their tables or volumes without a separately approved data migration and verified backup.
