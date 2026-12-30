# BLACK NEXUS Repository Structure

```text
black-nexus/
├── apps/
│   ├── web/                 # NEXUS STUDIO — Next.js + TypeScript
│   └── api/                 # NEXUS API and platform control plane — FastAPI
├── services/
│   ├── model-gateway/       # Provider-neutral self-hosted inference adapter
│   └── worker/              # Background jobs and agent execution foundations
├── packages/                # Shared contracts and SDKs
├── infra/                   # Docker Compose, containers and observability
├── docs/                    # Product, architecture, security and operations
├── tests/                   # Unit, integration, security and acceptance tests
└── scripts/                 # Build and developer tooling
```

## Module boundaries

- `apps/web`: presentation and user interactions only; never connects directly to Ollama or PostgreSQL.
- `apps/api`: identity boundary, API key lifecycle, model catalogue, inference proxy, agent orchestration and usage controls.
- `services/model-gateway`: only component allowed to communicate with the model runtime; applies timeouts, concurrency and model policy.
- `services/worker`: durable asynchronous work, agent runs and memory maintenance.
- `packages`: versioned API contracts and future client SDKs.
- `infra`: private networking, secrets, persistent volumes, backups and deployment configuration.

Keep the initial deployment a modular monolith plus bounded supporting services. Split services only when scaling, security or deployment boundaries justify it.
