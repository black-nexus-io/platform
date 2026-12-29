# Engineering Conventions

## Scope

These conventions apply to the Nexus Dossier Engine repository. Keep changes scoped to this repository; do not modify sibling projects.

## Toolchain

- Python: 3.12; Ruff for linting and formatting; mypy in strict mode; pytest for tests.
- TypeScript: ESLint 9 with typescript-eslint; TypeScript compiler for type checks; Prettier for formatting.
- Infrastructure: Docker Engine and Docker Compose v2. PostgreSQL is mandatory; SQLite and in-memory substitutes are not accepted for integration tests.
- Configuration: environment variables loaded from an untracked `.env`; `.env.example` contains placeholders only.

## Commands

```powershell
# Python quality checks
python -m pip install ruff mypy pytest
ruff check .
ruff format --check .
mypy apps/api services tests
pytest

# TypeScript quality checks (after the web app and tsconfig are added)
npm ci
npm run lint:web
npm run typecheck:web
npm run format:check

# Local infrastructure
Copy-Item .env.example .env
docker compose -f infra/dev/docker-compose.yml config
docker compose -f infra/dev/docker-compose.yml up -d
docker compose -f infra/dev/docker-compose.yml ps
```

## Code conventions

- Prefer small, typed functions and explicit domain contracts.
- Python uses type annotations; public functions and classes require docstrings where behavior is not self-evident.
- TypeScript uses strict compiler settings; avoid `any` and implicit unsafe casts.
- Keep API, domain, infrastructure, and presentation concerns separated.
- Validate all external input at boundaries. Treat uploaded document contents as untrusted data.
- Never log secrets, access tokens, or raw customer document content by default.
- PostgreSQL schema changes must be migration-managed from the first schema change.
- Tests use synthetic fixtures by default; customer files require explicit permission.

## Git and review

- Use short imperative commit subjects, e.g. `feat: add vendor review endpoint` or `chore: add local compose infrastructure`.
- Pull requests must describe intent, scope, test evidence, security/privacy impact, and migration or rollback considerations.
- Do not merge with failing required checks or unresolved critical security findings.
- Never commit `.env`, credentials, private keys, customer documents, model weights, or generated exports.

## Secrets

GitHub Actions runs Gitleaks against repository history. A detected credential blocks the quality workflow. Use dummy values only in explicitly named test fixtures and never use real credentials in tests or examples.
