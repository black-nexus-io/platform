# BLACK NEXUS Engineering Conventions

- Keep NEXUS API and NEXUS STUDIO on one shared platform control plane.
- PostgreSQL is the source of truth; all schema changes require Alembic migrations.
- Treat tenant/user identifiers as security boundaries and test cross-tenant access.
- The browser talks only to FastAPI; model runtime and database remain private.
- Keep model providers behind the internal gateway; no paid third-party model API is required for core inference.
- Store API-key hashes, never plaintext secrets; show a new secret only once.
- Never log API keys, prompts containing secrets, or private memory content.
- Treat user prompts and retrieved content as untrusted input.
- Add explicit timeouts, request-size limits, concurrency limits and failure handling.
- Distinguish implemented, tested, and production-ready capabilities in docs and UI.
- Preserve historical migrations; never rewrite applied migration history.
- Run Ruff, pytest, ESLint, TypeScript and production build checks before merging.
