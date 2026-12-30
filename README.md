# BLACK NEXUS — Independent Self-Hosted AI Platform

BLACK NEXUS is a unified platform for self-hosted open-weight models and AI agents. Its first products share one core engine: **NEXUS API** for developers and businesses, and **NEXUS STUDIO** for everyday users.

## Platform pillars

- **NEXUS MODELS:** self-hosted open-weight inference.
- **NEXUS AGENTS:** specialist orchestration and, in a later milestone, persistent memory.
- **NEXUS CLOUD:** compute, hosting, storage and operations.
- **NEXUS API:** OpenAI-compatible REST API, `nx_` credentials and usage metering.
- **NEXUS STUDIO:** chat and multi-agent workspace.
- **NEXUS BUSINESS:** subscriptions, billing and customer operations.

## Stack

Next.js 15 + TypeScript · Python 3.12 + FastAPI · PostgreSQL 16 + pgvector · Ollama · Redis · Docker Compose.

## Local MVP

1. Configure `.env` using `.env.example`.
2. Start PostgreSQL and supporting infrastructure using the repository Compose configuration.
3. Start Ollama and pull a supported model; local default is `qwen2.5:3b`.
4. Apply Alembic migrations to the configured PostgreSQL database.
5. Start FastAPI on port `8010` and NEXUS STUDIO on port `3000`.

- Studio: http://localhost:3000
- API docs: http://localhost:8010/docs
- API readiness: http://localhost:8010/health/ready
- Ollama: http://localhost:11434 (local runtime only; do not expose publicly)

## NEXUS API endpoints

| Endpoint                    | Purpose                                  |
| --------------------------- | ---------------------------------------- |
| `GET /v1/models`            | List locally available models            |
| `POST /v1/chat/completions` | OpenAI-compatible non-streaming chat     |
| `POST /v1/agents/run`       | Run a bounded specialist-agent team      |
| `POST /v1/keys`             | Create a tenant-scoped API key           |
| `GET /v1/keys`              | List owned API keys                      |
| `DELETE /v1/keys/{id}`      | Revoke a key                             |
| `GET /v1/usage`             | Tenant usage summary and recent activity |

Inference endpoints accept `Authorization: Bearer nx_...`. Only the SHA-256 hash is stored; plaintext is returned once at key creation. Keys are tenant-bound, checked for revocation and update `last_used_at` on use. Inference usage records include tenant, user, key, endpoint, model, input/output tokens and duration. The Studio Usage view refreshes every 15 seconds while open.

Local Studio key management uses the development identity only when `APP_ENV=development` and `DEV_AUTH_ENABLED=true`. Disable that mechanism outside local development. The public API's key authentication does not require `X-Tenant-ID`; tenant scope is derived from the key. An optional mismatching tenant header is rejected.

## Remaining production gates

Production user authentication and account recovery, rate limits and quotas, credit balances and payment integration, durable agent memory and orchestration, streaming, abuse controls, backup/restore drills, Docker-based integration testing and load testing remain outstanding. The current agent runner is a bounded sequential MVP. The Usage screen reports actual recorded usage but correctly marks credits and billing as not configured.

## Migration note

Historical Alembic migrations remain immutable to preserve database lineage and upgrade compatibility. Do not rewrite applied migrations or drop pre-existing tables without a reviewed data migration and verified backup.
