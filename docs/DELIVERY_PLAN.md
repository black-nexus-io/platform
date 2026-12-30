# Delivery Plan — Nexus Dossier Engine MVP

**Customer:** Mid-market B2B
**Workflows:** New Vendor Onboarding + Vendor Renewal
**Outcome:** Complete review workflow + evidence-backed Vendor Dossier
**Mandatory foundation:** PostgreSQL + Docker/Compose

## Delivery rules

- Every task has an ID, dependency, deliverable, and verifiable acceptance criteria.
- Do not mark a task complete because code was generated; run tests and inspect results.
- PostgreSQL is required for local, integration, and pilot environments.
- Docker Compose is required to start local infrastructure and run integration tests.
- Use synthetic fixtures until permissioned customer documents are available.
- Keep model/runtime and pricing decisions open until license review and hardware benchmarks.
- Build onboarding and renewal on shared domain services; renewal adds historical comparison.

## Milestone overview

| Milestone                 | Outcome                                              | Exit gate                                                  |
| ------------------------- | ---------------------------------------------------- | ---------------------------------------------------------- |
| M0 Product validation     | Buyer, workflow, checklist, evaluation corpus        | 5–10 interviews and signed-off test scenarios              |
| M1 Engineering foundation | Docker + PostgreSQL + API skeleton + migrations + CI | Compose health checks and PostgreSQL integration test pass |
| M2 Vendor workspace       | Vendor, onboarding/renewal cases, upload             | API/UI acceptance tests pass                               |
| M3 Document pipeline      | Safe parsing, extraction, job lifecycle              | Supported-format corpus processed; errors surfaced         |
| M4 Intelligence           | Structured facts, evidence, comparisons, findings    | Labelled evaluation tests pass                             |
| M5 Review and dossier     | Human review, versioning, export, audit              | End-to-end acceptance passes                               |
| M6 Pilot hardening        | Security, resilience, performance, pilot             | Customer acceptance and operational gates pass             |

## M0 — Product validation

### BN-M0-01 — Validate target buyer and workflow

**Tasks:** Interview 5–10 mid-market procurement/vendor/compliance users; document onboarding and renewal processes, volumes, review time, bottlenecks, tools, and buying authority.
**Dependencies:** None.
**Acceptance tests:**

- AT-M0-01: Notes identify role, segment, current process, pain, frequency, baseline, and buying influence.
- AT-M0-02: At least one buyer confirms the problem is important enough to evaluate a paid pilot.
- AT-M0-03: Shared and distinct onboarding/renewal requirements are documented.

### BN-M0-02 — Define checklist and evaluation corpus

**Tasks:** Define configurable initial checklist; create synthetic fixtures for registration, financial, insurance, security, privacy, and certification evidence; label facts, missing items, expiry dates, and contradictions. Obtain permissioned documents before pilot evaluation.
**Dependencies:** BN-M0-01.
**Acceptance tests:**

- AT-M0-04: Every checklist item has ID, description, evidence expectation, and applicability rule.
- AT-M0-05: Corpus includes valid, missing, expired, contradictory, corrupt, unsupported, and scan-only examples.
- AT-M0-06: Expected values and evidence locations are independently labelled.

### BN-M0-03 — Model and infrastructure feasibility

**Tasks:** Review commercial licenses; benchmark candidate self-hosted models on available hardware; record throughput, memory, latency, language support, and extraction quality.
**Dependencies:** BN-M0-02.
**Acceptance tests:**

- AT-M0-07: Selected candidate has documented commercial-use license review.
- AT-M0-08: Benchmark records hardware, model revision, configuration, quality, throughput, and limitations.
- AT-M0-09: No core inference path depends on a paid third-party model API.

## M1 — Engineering foundation (PostgreSQL and Docker are release blockers)

### BN-M1-01 — Repository engineering conventions

**Tasks:** Define Python/TypeScript formatters, linters, type checks, test conventions, PR templates, environment configuration, and secret scanning.
**Dependencies:** None.
**Acceptance tests:**

- AT-M1-01: CI runs backend and frontend lint/type checks.
- AT-M1-02: Secret scanning rejects a committed test secret fixture.
- AT-M1-03: README explains local prerequisites and commands.

### BN-M1-02 — Docker Compose infrastructure

**Tasks:** Create infra/dev/docker-compose.yml with PostgreSQL, Redis, and SeaweedFS; named volumes; health checks; internal network; environment configuration; documented startup/shutdown commands. Do not expose infrastructure publicly by default.
**Dependencies:** BN-M1-01.
**Acceptance tests:**

- AT-M1-04: docker compose config exits successfully.
- AT-M1-05: docker compose up starts all required infrastructure services.
- AT-M1-06: PostgreSQL, Redis, and SeaweedFS report healthy before dependent integration tests run.
- AT-M1-07: PostgreSQL data survives container restart through a named volume.
- AT-M1-08: .env.example configures a clean local setup; no real credentials are committed.
- AT-M1-09: Destructive volume removal is clearly documented.

### BN-M1-03 — PostgreSQL schema and migrations

**Tasks:** Select supported PostgreSQL major version; add migration tooling; create initial schema for tenant, user/role, vendor, review_case, document, processing_job, checklist/template, and audit_event. Add tenant ownership and constraints.
**Dependencies:** BN-M1-02.
**Acceptance tests:**

- AT-M1-10: Fresh database can be created and migrated using documented command.
- AT-M1-11: CI applies migrations against PostgreSQL started by Docker Compose.
- AT-M1-12: Foreign keys, uniqueness, indexes, and tenant ownership constraints are verified.
- AT-M1-13: Application fails clearly when PostgreSQL is unavailable; no silent SQLite/in-memory fallback.
- AT-M1-14: A subsequent migration upgrades an existing test database without data loss.

### BN-M1-04 — API and application skeleton

**Tasks:** Create FastAPI app, configuration loading, health/readiness endpoints, database session lifecycle, structured logging, and Next.js app shell. Add API/worker/web containers when their Dockerfiles and health endpoints exist.
**Dependencies:** BN-M1-03.
**Acceptance tests:**

- AT-M1-15: API liveness endpoint works without model runtime.
- AT-M1-16: Readiness endpoint reports PostgreSQL dependency status.
- AT-M1-17: API creates and reads a test record in PostgreSQL.
- AT-M1-18: Frontend calls API health endpoint through local networking.
- AT-M1-19: Container builds are reproducible from a clean checkout.

### BN-M1-05 — CI integration test environment

**Tasks:** Add CI job that provisions Docker Compose infrastructure, applies migrations, runs backend unit/integration tests, and tears down services.
**Dependencies:** BN-M1-02, BN-M1-03, BN-M1-04.
**Acceptance tests:**

- AT-M1-20: Persistence integration suite uses real PostgreSQL, not SQLite or mocks.
- AT-M1-21: CI fails when migrations or database integration tests fail.
- AT-M1-22: CI teardown does not delete developer data outside CI.

**M1 exit:** PostgreSQL and Docker Compose are operational and verified; schema migrations and a real database integration test pass in CI.

## M2 — Vendor workspace and review cases

### BN-M2-01 — Vendor domain and API

**Tasks:** Implement vendor create/read/update/archive, tenant ownership, validation, and repository/service boundaries.
**Dependencies:** BN-M1-04.
**Acceptance tests:** AT-M2-01 authorized user can create/retrieve vendor; AT-M2-02 invalid/duplicate data is handled consistently; AT-M2-03 cross-tenant read/update/existence inference is denied.

### BN-M2-02 — Onboarding case workflow

**Tasks:** Implement onboarding intake, checklist selection, case states, and history.
**Dependencies:** BN-M2-01, BN-M1-03.
**Acceptance tests:** AT-M2-04 required fields create a case; AT-M2-05 missing fields return field-level errors; AT-M2-06 state transitions follow the state machine and are audited.

### BN-M2-03 — Renewal case workflow

**Tasks:** Implement renewal intake, link to vendor and prior dossier, review reason, and no-history disclosure.
**Dependencies:** BN-M2-02.
**Acceptance tests:** AT-M2-07 renewal links to correct vendor/prior dossier; AT-M2-08 prior dossier remains immutable; AT-M2-09 no-history renewal cannot claim historical comparison; AT-M2-10 review date and reason are stored.

### BN-M2-04 — Vendor workspace UI

**Tasks:** Implement vendor list/detail, onboarding/renewal creation, case overview, checklist, and status.
**Dependencies:** BN-M2-02, BN-M2-03, BN-M1-04.
**Acceptance tests:** AT-M2-11 onboarding creation works in UI; AT-M2-12 renewal creation works in UI; AT-M2-13 UI shows case type, owner, status, and prior dossier link.

## M3 — Document ingestion and processing

### BN-M3-01 — Secure upload and document registry

**Tasks:** Implement upload API/UI, private object storage adapter, checksum, size/type validation, metadata persistence, and authorization.
**Dependencies:** BN-M2-04, BN-M1-02, BN-M1-03.
**Acceptance tests:** AT-M3-01 valid files upload and metadata persists in PostgreSQL; AT-M3-02 bytes are private and checksum-verifiable; AT-M3-03 unsupported/oversized/corrupt/unauthorized uploads are explicitly rejected; AT-M3-04 cross-tenant download fails.

### BN-M3-02 — Asynchronous job lifecycle

**Tasks:** Add Redis-backed queue, job status, idempotency key, retry policy, cancellation, and failure details.
**Dependencies:** BN-M3-01, BN-M1-02.
**Acceptance tests:** AT-M3-05 queued/running/succeeded/failed states are visible; AT-M3-06 repeated idempotent submission does not duplicate work; AT-M3-07 transient failure retries safely; AT-M3-08 permanent failure is not marked processed.

### BN-M3-03 — Safe extraction adapters

**Tasks:** Implement PDF, DOCX, TXT, CSV, XLSX extraction with available source coordinates; isolate parsers and impose resource limits; detect scan-only PDFs.
**Dependencies:** BN-M3-02.
**Acceptance tests:** AT-M3-09 representative fixtures pass for each supported format; AT-M3-10 page/section/sheet/row/cell coordinates are retained where available; AT-M3-11 scan-only/encrypted/malformed/unsupported files have explicit reasons; AT-M3-12 malformed files cannot crash worker or access arbitrary filesystem paths.

### BN-M3-04 — Document inventory UI

**Tasks:** Show uploaded files, processing state, extraction coverage, and error details.
**Dependencies:** BN-M3-01, BN-M3-02, BN-M3-03.
**Acceptance tests:** AT-M3-13 all files and states are visible; AT-M3-14 failed/partial extraction differs from success; AT-M3-15 eligible failed jobs can be retried without re-upload.

## M4 — Vendor intelligence and evidence

### BN-M4-01 — Versioned extraction contracts

**Tasks:** Define schemas for vendor identity, registration, financial indicators, insurance, certifications, security/privacy evidence, dates, obligations, and source references.
**Dependencies:** BN-M0-02, BN-M3-03.
**Acceptance tests:** AT-M4-01 valid output passes schema; AT-M4-02 invalid/incomplete output is rejected or unknown, never silently coerced; AT-M4-03 schema version is stored per run.

### BN-M4-02 — Self-hosted Model Gateway

**Tasks:** Implement provider-neutral internal adapter, runtime health checks, timeouts, concurrency limits, tracing, and model/version metadata. Connect only to selected self-hosted runtime.
**Dependencies:** BN-M0-03, BN-M1-04.
**Acceptance tests:** AT-M4-04 inference routes only through gateway; AT-M4-05 browser cannot access runtime; AT-M4-06 unavailable/timeout returns controlled retryable failure; AT-M4-07 logs record runtime version without logging sensitive document content by default.

### BN-M4-03 — Evidence-linked extraction

**Tasks:** Extract facts with source document ID and precise available location; validate referenced spans/pages against extracted content.
**Dependencies:** BN-M4-01, BN-M4-02, BN-M3-03.
**Acceptance tests:** AT-M4-08 every material fact has valid evidence or explicit unknown/inference status; AT-M4-09 invalid page/section references fail validation; AT-M4-10 evaluation reports per-field accuracy against labelled corpus.

### BN-M4-04 — Checklist coverage and gap detection

**Tasks:** Map extracted evidence to checklist; detect missing, expired, undated, or unclear evidence using deterministic rules where possible.
**Dependencies:** BN-M4-03, BN-M2-02.
**Acceptance tests:** AT-M4-11 missing required evidence appears as finding; AT-M4-12 expiry boundaries are deterministic and tested; AT-M4-13 unknown dates are not treated as current.

### BN-M4-05 — Cross-document comparison

**Tasks:** Compare extracted fields; distinguish true conflict from different reporting periods or non-comparable values; retain both evidence references.
**Dependencies:** BN-M4-03, BN-M4-04.
**Acceptance tests:** AT-M4-14 known conflicting fixtures produce a potential contradiction with both sources; AT-M4-15 non-comparable periods/units are not falsely flagged; AT-M4-16 reviewer can inspect both sources.

### BN-M4-06 — Renewal delta analysis

**Tasks:** Compare current facts/evidence with prior approved dossier; detect changed, missing, new, and stale evidence.
**Dependencies:** BN-M3-03, BN-M4-03, BN-M2-03.
**Acceptance tests:** AT-M4-17 changed values show previous/current values and evidence; AT-M4-18 removed/missing evidence is identified without deleting history; AT-M4-19 no-history renewal discloses comparison unavailable.

### BN-M4-07 — Findings register and bounded orchestration

**Tasks:** Implement deterministic workflow states and bounded model steps for extraction, comparison, evidence validation, and drafting. Store findings, uncertainty, category, priority, status, and references.
**Dependencies:** BN-M4-02 through BN-M4-06.
**Acceptance tests:** AT-M4-20 workflow cannot skip validation stages; AT-M4-21 model cannot set final disposition; AT-M4-22 unsupported findings are marked inference/unknown or rejected; AT-M4-23 workflow resumes safely without duplicate findings.

## M5 — Human review, dossier, and export

### BN-M5-01 — Reviewer actions and comments

**Tasks:** Implement accept/edit/dismiss/needs-clarification actions and reviewer comments.
**Dependencies:** BN-M4-07.
**Acceptance tests:** AT-M5-01 authorized reviewer can perform allowed actions; AT-M5-02 every action records actor, timestamp, previous/new state, and comment; AT-M5-03 unauthorized users cannot alter review outcomes.

### BN-M5-02 — Final case disposition

**Tasks:** Implement human-only approved/rejected/on-hold/withdrawn transitions and rationale.
**Dependencies:** BN-M5-01.
**Acceptance tests:** AT-M5-04 only authorized human roles can set disposition; AT-M5-05 model/orchestrator cannot set disposition; AT-M5-06 disposition and audit event persist atomically in PostgreSQL.

### BN-M5-03 — Dossier generation and versioning

**Tasks:** Generate dossier with review metadata, summary, vendor profile, inventory, findings, evidence, renewal deltas, questions, reviewer record, and model/template metadata.
**Dependencies:** BN-M5-01, BN-M5-02, BN-M4-07.
**Acceptance tests:** AT-M5-07 onboarding dossier has all required sections; AT-M5-08 renewal dossier includes historical comparison when available; AT-M5-09 material claims have evidence or uncertainty label; AT-M5-10 regeneration creates a new version without overwriting approved history.

### BN-M5-04 — Export and retrieval

**Tasks:** Implement PDF export first; DOCX may follow if it does not delay pilot. Store export metadata and access audit.
**Dependencies:** BN-M5-03.
**Acceptance tests:** AT-M5-11 authorized user downloads PDF; AT-M5-12 export matches selected dossier version; AT-M5-13 cross-tenant export fails and export is audited.

### BN-M5-05 — End-to-end acceptance suite

**Tasks:** Build full onboarding and renewal scenarios using synthetic then permissioned pilot fixtures.
**Dependencies:** M2, M3, M4, M5 tasks.
**Acceptance tests:** AT-M5-14 onboarding passes from creation to reviewed export; AT-M5-15 renewal passes with prior dossier and verifies deltas; AT-M5-16 no-history renewal discloses missing baseline; AT-M5-17 missing/expired/contradictory/corrupt/unsupported cases behave as expected; AT-M5-18 all material findings have evidence or uncertainty; AT-M5-19 reviewer actions and disposition are auditable.

## M6 — Pilot hardening and release

### BN-M6-01 — Security and tenant isolation

**Tasks:** Threat model, authorization matrix, cross-tenant tests, upload abuse tests, prompt-injection tests, secret review, dependency/container scanning.
**Dependencies:** M2–M5.
**Acceptance tests:** AT-M6-01 zero successful unauthorized cross-tenant read/write/download; AT-M6-02 document prompt injection cannot alter system instructions or invoke tools; AT-M6-03 no secrets/customer document content in standard logs; AT-M6-04 no unresolved critical scan findings without documented exception.

### BN-M6-02 — Reliability, backups, and deletion

**Tasks:** Test retries, cancellation, worker restart, PostgreSQL backup/restore, object retention, and case deletion.
**Dependencies:** M3–M5.
**Acceptance tests:** AT-M6-05 worker restart preserves queued/persisted state; AT-M6-06 restore recovers PostgreSQL data and referenced objects; AT-M6-07 deletion removes or schedules originals and derived artifacts per policy with auditable completion.

### BN-M6-03 — Performance and cost benchmark

**Tasks:** Benchmark representative packs on target self-hosted hardware; record median/p95, concurrency, failures, and cost per dossier.
**Dependencies:** BN-M0-03, M3, M4, M5.
**Acceptance tests:** AT-M6-08 benchmark records dataset, hardware, model, configuration, throughput, latency, and failures; AT-M6-09 capacity limits and pilot expectations derive from measurements.

### BN-M6-04 — Pilot operations and customer acceptance

**Tasks:** Prepare onboarding guide, support/escalation procedure, retention notice, pilot agreement, acceptance checklist, and feedback process.
**Dependencies:** BN-M6-01, BN-M6-02, BN-M6-03.
**Acceptance tests:** AT-M6-10 customer completes onboarding and renewal scenarios; AT-M6-11 customer validates dossier usefulness and evidence traceability; AT-M6-12 pilot records baseline time, assisted time, correction rate, and willingness to continue/pay.

## Release gates

- **Engineering alpha:** M1 and a thin M2–M5 vertical slice pass with synthetic data. Docker Compose and PostgreSQL are mandatory.
- **Private pilot:** onboarding and renewal acceptance suites pass; security, backup/restore, and model license gates are satisfied.
- **Commercial release:** pilot acceptance, measured capacity/cost, support process, retention policy, and deployment documentation are complete.

## Explicit non-goals

No autonomous vendor approval, payments, purchasing, contract signing, external messaging, unrestricted browsing, ERP/procurement integrations, or foundation-model training in this MVP.

## Implementation status — 2026-12-29

- **BN-M1-01 — Repository engineering conventions:** Implemented locally. Added Python and TypeScript toolchain configuration, repository formatting rules, PR template, quality workflow, Gitleaks secret scanning, and a baseline pytest check. Local Ruff lint/format, mypy, pytest, ESLint, TypeScript, Prettier, and `git diff --check` passed.
- **BN-M1-02 — Docker Compose infrastructure:** Compose definition implemented with PostgreSQL 16 + pgvector, Redis 7.4, and SeaweedFS as the S3-compatible object store; all three use named persistent volumes, health checks, and localhost-only published ports. SeaweedFS replaces MinIO because the MinIO community image is no longer anonymously pullable from its public registries. A CI smoke job now validates Compose, service health, pgvector availability, and PostgreSQL persistence across container restart.
- **BN-M1-02 runtime verification:** Not yet completed locally because Docker Engine / Docker Compose are not installed or available on the development machine. Therefore AT-M1-04 through AT-M1-09 remain pending actual Docker execution; static YAML formatting and repository checks passed. Do not mark the infrastructure milestone complete until the Compose smoke tests pass.

## Execution update — 2026-12-29

### Runtime feasibility check

The development machine reports Windows 10 Pro 1903 (build 18362.30), Intel i3-10105F, firmware virtualization disabled, no registered WSL distribution, and no Docker/Podman runtime. The current remote shell is not elevated, so Windows optional features cannot be enabled. WSL2/Podman/Rancher Desktop installation was not attempted because the firmware virtualization prerequisite is disabled and the OS build is obsolete for a supported WSL2 setup. No OS or BIOS changes were made.

### BN-M1-03 — PostgreSQL schema and migrations

Implemented initial SQLAlchemy 2 models and Alembic migration for tenants, users, tenant memberships/roles, vendors, review cases, documents, processing jobs, checklist templates/items, and audit events. The migration enables pgvector and establishes tenant-aware composite foreign keys, uniqueness, checks, and indexes. PostgreSQL is mandatory; no SQLite fallback is present.

### BN-M1-04 — API and web skeleton

Implemented FastAPI liveness/readiness endpoints, lazy PostgreSQL engine/session factory, API Dockerfile, Next.js TypeScript app shell with API liveness indicator, web Dockerfile, and Compose API/web services. The API container applies Alembic migrations before serving traffic.

### Verification status

Local runtime acceptance cannot run until Docker Engine/Compose is available. GitHub Actions now has an integration job that builds and starts the Compose stack, applies migrations against PostgreSQL, runs PostgreSQL-backed integration tests, verifies pgvector/Redis, and checks database volume persistence. Do not mark Docker/Compose acceptance complete until that job passes on GitHub.


## BN-M2-01 implementation update — 2026-12-29

The vendor and review-case API implementation is present locally on branch `bn-m2-01-implementation`. It includes tenant-scoped vendor create/read/update/archive, case create/read/update, active-membership authorization, role checks, server-side workflow transitions, atomic audit events, case-insensitive active vendor-name uniqueness, and PostgreSQL migrations. Requests fail closed unless trusted authentication middleware supplies a verified principal; no production identity provider is configured yet.

Local checks completed on the development machine:
- Ruff lint and format: passed.
- Strict mypy: passed.
- Unit tests: 9 passed.
- ESLint, TypeScript, Prettier, and Next.js production build: passed.

Acceptance remains incomplete. PostgreSQL integration tests and live Alembic migrations have not been run against a disposable PostgreSQL 16 + pgvector database because Docker Engine/Compose are unavailable on this machine. Backend checks have now also passed under the repository's supported Python 3.12.12; Alembic upgrade/downgrade SQL was generated successfully in offline mode only. The UI does not yet expose the vendor/review workflow, and trusted identity middleware must be configured before authenticated end-to-end use. Do not mark BN-M2-01 complete until the PostgreSQL integration job passes and the API can be exercised with a real verified identity.


## Execution update ? 2026-12-30

### M2 integration

- `bn-m2-01-implementation` was fast-forward merged into `main` and pushed to `origin/main` at `bd5010f0bbbcc0f01bbe645590a2441e4417c284`. The merged history includes migrations `0001?0004`, vendor/review-case APIs, and the document workspace.
- Local PostgreSQL 16.16 + pgvector migration state is `0004_dossier_workspace (head)`. The full PostgreSQL-enabled suite passed 27 tests at the M2 merge point.

### BN-M3-01 ? Private object storage adapter

- Added a storage protocol with an atomic local filesystem backend for development/test and an S3-compatible backend for MinIO, SeaweedFS, and AWS S3. Local storage is rejected outside development/test; production defaults to S3 and enables AES-256 server-side encryption unless explicitly configured.
- Object keys are tenant-prefixed and validated against traversal and cross-tenant access. S3 objects carry tenant and SHA-256 metadata; local writes verify SHA-256 before atomic promotion. Downloads are tenant-scoped and the API rechecks downloaded bytes against the PostgreSQL SHA-256 value before returning them.
- Docker Compose configures the API to use the private SeaweedFS S3 endpoint. CI now includes an S3 integration test for upload, checksum metadata, tenant isolation, download, and deletion.
- Local validation: Ruff lint/format passed; mypy passed for 21 source/test files; 31 unit/PostgreSQL integration tests passed; one S3 integration test was skipped locally because the Windows host has no Docker/SeaweedFS runtime. CI is configured to run that S3 integration test against the Compose service.
- Remaining before marking BN-M3-01 complete: run the updated GitHub Actions infrastructure integration job and verify the real SeaweedFS S3 upload/download test passes. No customer or production bucket has been used.
