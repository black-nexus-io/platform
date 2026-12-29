# Nexus Dossier Engine

**Black Nexus | Nexus Agents + Nexus API**

Nexus Dossier Engine turns a controlled collection of business documents into a traceable operational dossier: structured findings, cross-document comparisons, contradictions, evidence references, and a review-ready report.

## Product boundary
- Self-hosted open-weight models; no paid third-party model API is required for inference.
- Customer documents remain within the deployment boundary.
- Every material finding must point to source evidence.
- Human approval is required before an output is treated as an approved business decision.
- Initial release focuses on document-bounded research and analysis, not unrestricted autonomous access to customer systems.

## Stack
- Web: Next.js + TypeScript
- API and orchestration: Python + FastAPI
- Model serving: local inference runtime; vLLM for suitable GPU deployments, Ollama for local development
- Data: PostgreSQL + pgvector; S3-compatible object storage
- Background jobs: Redis-backed worker queue
- Deployment: Docker Compose for development; containerized deployment for customer infrastructure

## Repository status
Planning scaffold only. No production application code or model weights are included yet.

See docs/PRODUCT_SPEC.md, docs/ARCHITECTURE.md, docs/PACKAGES.md, docs/REPOSITORY_STRUCTURE.md, and docs/DELIVERY_PLAN.md.
