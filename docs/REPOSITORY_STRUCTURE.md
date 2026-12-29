# Repository Structure

Initial monorepo: nexus-dossier-engine

\`\`\`text
nexus-dossier-engine/
├── apps/
│   ├── web/                    # Next.js + TypeScript customer application
│   └── api/                    # FastAPI application and API schemas
├── services/
│   ├── orchestrator/           # Bounded workflow state machine and agent steps
│   ├── worker/                 # Async document and dossier jobs
│   └── model-gateway/          # Internal adapter to self-hosted inference
├── packages/
│   └── contracts/              # Shared OpenAPI/client contracts and examples
├── infra/
│   ├── dev/                    # Local Docker Compose and developer config
│   ├── containers/             # Production container definitions
│   └── observability/          # Metrics, logs, dashboards, alerts
├── docs/
│   ├── PRODUCT_SPEC.md
│   ├── ARCHITECTURE.md
│   ├── PACKAGES.md
│   ├── REPOSITORY_STRUCTURE.md
│   ├── DELIVERY_PLAN.md
│   └── adr/                    # Architecture decision records
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── security/
│   └── acceptance/
├── .github/
│   └── workflows/              # CI: lint, typecheck, tests, security checks
├── .env.example
├── .gitignore
└── README.md
\`\`\`

Keep the first implementation deliberately small. Add a service only when it has a clear deployment, scaling, or security boundary. Do not create empty agent departments or speculative microservices merely to make the architecture look large.

## Repository ownership proposal
GitHub organization: black-nexus-ai (proposed; availability and creation not yet confirmed)

Repository: nexus-dossier-engine

Visibility: private during development. Publish selected SDKs or documentation separately only after a security and IP review.
