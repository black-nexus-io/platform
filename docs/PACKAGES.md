# Shared Packages

Shared packages are introduced only when a contract is used by more than one application or service.

Planned packages:
- `packages/contracts`: versioned OpenAPI-derived request/response types and schemas.
- `packages/sdk-typescript`: NEXUS API TypeScript client after bearer authentication and usage contracts stabilize.
- `packages/sdk-python`: Python client after the REST contract stabilizes.

The FastAPI OpenAPI schema is the current source of truth. Avoid duplicating endpoint contracts manually until generation is automated.
