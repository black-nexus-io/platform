# Nexus Dossier Engine

**Black Nexus | Nexus Agents + Nexus API**

Nexus Dossier Engine is a B2B vendor review product for mid-market companies. It supports **New Vendor Onboarding** and **Vendor Renewal**, producing evidence-backed Vendor Dossiers with human review.

## Mandatory infrastructure

PostgreSQL 16 + pgvector is the system of record. Docker Engine and Docker Compose v2 are required for the reproducible local stack and PostgreSQL integration tests. SQLite and in-memory database fallbacks are not supported.

The Compose stack includes PostgreSQL, Redis, SeaweedFS (S3-compatible object storage), FastAPI, and Next.js. Published ports bind to localhost only.

## Stack

- Web: Next.js + TypeScript
- API: Python 3.12 + FastAPI
- Persistence: PostgreSQL 16 + pgvector, Alembic migrations
- Infrastructure: Docker Compose v2, Redis 7.4, SeaweedFS (S3-compatible object storage)
- Quality: Ruff, mypy, pytest, ESLint, TypeScript, Prettier, Gitleaks, GitHub Actions

## Local prerequisites

- Docker Engine and Docker Compose v2
- Python 3.12
- Node.js 22 and npm

## Configure and start

```powershell
Copy-Item .env.example .env
docker compose -f infra/dev/docker-compose.yml config
docker compose -f infra/dev/docker-compose.yml up -d --build --wait
docker compose -f infra/dev/docker-compose.yml ps
```

The API container applies Alembic migrations before starting. Service URLs:

- Web: http://localhost:3000
- API liveness: http://localhost:8000/health/live
- API readiness (PostgreSQL): http://localhost:8000/health/ready
- PostgreSQL: localhost:5432
- Redis: localhost:6379
- SeaweedFS S3 API: http://localhost:9000

The SeaweedFS administrative interfaces are not published to the host.

Manual migration command from the repository root:

```powershell
$env:DATABASE_URL = "postgresql+psycopg://nexus:local-dev-only@localhost:5432/nexus"
$env:PYTHONPATH = "apps/api"
alembic -c apps/api/alembic.ini upgrade head
```

## Run checks

```powershell
npm ci
npm run lint:web
npm run typecheck:web
npm run build:web
npm run format:check

python -m pip install -r apps/api/requirements.txt ruff mypy
$env:PYTHONPATH = "apps/api"
ruff check .
ruff format --check .
mypy apps/api services tests
pytest tests/unit
pytest tests/integration
```

The PostgreSQL integration suite requires the Compose database and a valid `DATABASE_URL`. CI starts the full Compose stack, applies Alembic migrations, runs the integration tests against real PostgreSQL, checks pgvector and Redis, and verifies named-volume persistence.

Stop without deleting data:

```powershell
docker compose -f infra/dev/docker-compose.yml down
```

Destructive — removes local database, Redis, and object-storage volumes:

```powershell
docker compose -f infra/dev/docker-compose.yml down -v
```

## Engineering and product boundaries

See `docs/ENGINEERING_CONVENTIONS.md`, `docs/PRODUCT_SPEC.md`, `docs/ARCHITECTURE.md`, and `docs/DELIVERY_PLAN.md`. Model inference remains behind the internal gateway; the API skeleton does not call paid third-party model APIs. Material findings must be evidence-linked or explicitly labelled inference/unknown. Only authorized human reviewers may set final vendor disposition.

## Current implementation status

M1 repository conventions, initial Compose stack, PostgreSQL schema and first Alembic migration, FastAPI health/readiness API, and Next.js shell are implemented in the working tree. Runtime acceptance remains dependent on Docker being available. See DELIVERY_PLAN for the exact status and CI gates.

Vendor and review-case APIs require trusted authentication middleware to set an
`app.auth.VerifiedPrincipal` on the request state. No production identity
verifier is configured yet; requests without a verified principal are rejected.
Tenant selection through `X-Tenant-ID` is treated as untrusted and is accepted
only when the principal has an active membership and active user record.
