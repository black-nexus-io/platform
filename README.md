# BLACK NEXUS — Independent Self-Hosted AI Platform

BLACK NEXUS is a unified platform for self-hosted open-weight models and autonomous AI agents. Its first two products share one core engine: **NEXUS API** for developers and businesses, and **NEXUS STUDIO** for everyday users.

## Platform pillars

- **NEXUS MODELS:** self-hosted open-weight inference.
- **NEXUS AGENTS:** specialist orchestration and persistent memory.
- **NEXUS CLOUD:** compute, hosting, storage and operations.
- **NEXUS API:** OpenAI-compatible REST API, `nx_` credentials, metering and billing.
- **NEXUS STUDIO:** public chat and multi-agent workspace.
- **NEXUS BUSINESS:** subscriptions, billing and customer operations.

## Stack

Next.js 15 + TypeScript · Python 3.12 + FastAPI · PostgreSQL 16 + pgvector · Ollama · Redis · Docker Compose.

## Local MVP

1. Configure `.env` using `.env.example`.
2. Start PostgreSQL and supporting infrastructure using the repository Compose configuration.
3. Start Ollama and pull a supported model; local default is `qwen2.5:3b`.
4. Apply Alembic migrations to the configured PostgreSQL database.
5. Start FastAPI on port `8010` and NEXUS STUDIO on port `3000` using the npm and Python environment scripts already in this repository.

- Studio: http://localhost:3000
- API docs: http://localhost:8010/docs
- API readiness: http://localhost:8010/health/ready
- Ollama: http://localhost:11434 (local runtime only; do not expose publicly)

## Current MVP endpoints

| Endpoint | Purpose |
| --- | --- |
| `GET /v1/models` | List locally available models |
| `POST /v1/chat/completions` | OpenAI-compatible non-streaming chat |
| `POST /v1/agents/run` | Run a bounded specialist-agent team |
| `POST /v1/keys` | Create a tenant-scoped API key |
| `GET /v1/keys` | List owned API keys |
| `DELETE /v1/keys/{id}` | Revoke a key |

API keys are stored as hashes and plaintext is returned only once. Key creation and management currently use the existing verified-principal and tenant-membership layer. Local Studio development identity is enabled only when `APP_ENV=development` and `DEV_AUTH_ENABLED=true`.

## Not production-ready yet

Bearer-key enforcement for inference, usage ledger, persistent agent memory, production authentication, quotas, billing, rate limiting, abuse controls, streaming and load testing remain required production gates. The current sequential agent runner is an MVP, not yet a durable autonomous agent platform.

## Migration note

Historical Alembic migrations remain immutable to preserve database lineage and upgrade compatibility. Do not rewrite applied migrations or drop pre-existing tables without a reviewed data migration and verified backup.
