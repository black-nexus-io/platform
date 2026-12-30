# BLACK NEXUS Product Specification

## Product thesis

BLACK NEXUS is an independent, self-hosted AI platform. It operates open-weight models and agent systems on infrastructure under its control and exposes the same engine through a developer API and a general-purpose workspace.

## Users and products

**NEXUS STUDIO — individuals and teams**
- Chat with available BLACK NEXUS models.
- Select models and manage conversation context.
- Delegate tasks to a team of specialist agents.
- Later: saved conversations, persistent memory, files, tools and team workspaces.

**NEXUS API — developers and businesses**
- OpenAI-compatible model discovery and chat completions.
- Agent execution endpoint.
- Tenant-scoped API keys with one-time secret display and revocation.
- Later: bearer-key enforcement, usage ledger, quotas, billing, rate limits, SDKs and streaming.

## Shared core

Both products share identity and tenant isolation, policy enforcement, model gateway, agent orchestration, PostgreSQL persistence, usage accounting and operational telemetry. No product may call Ollama directly from the browser.

## MVP acceptance

- Studio loads the locally available model catalogue.
- Studio sends a prompt through FastAPI to Ollama and displays the response.
- Studio executes a bounded multi-agent task and displays each agent result.
- Authorized tenant members can create, list and revoke `nx_` API keys.
- API and Studio have health checks and documented local setup.

## Explicit non-goals for the first MVP

Foundation-model training, multi-region cloud, arbitrary tool execution, autonomous external actions, public self-signup, paid subscriptions, production billing and claims of production-grade persistent memory.
