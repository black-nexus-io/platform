# Initial Delivery Plan

## Phase 0 — Product and feasibility gate
- Interview 5–10 document-heavy B2B teams.
- Select one first workflow (recommended candidates: vendor due diligence or contract/policy comparison).
- Collect permissioned sample documents and define expected outputs.
- Choose one commercially usable open-weight model after license and hardware review.
- Benchmark on the actual development/pilot hardware.
- Define acceptance tests before implementation.

**Exit:** one buyer profile, one workflow, sample dataset, signed-off acceptance checklist, and viable inference benchmark.

## Phase 1 — Thin vertical slice
- Upload a small document set.
- Extract text and metadata.
- Run one bounded analysis workflow.
- Produce a dossier with source citations.
- Allow reviewer edits and approval.
- Export one report format.
- Record audit events.

**Exit:** end-to-end workflow passes acceptance tests on a representative dataset.

## Phase 2 — Pilot hardening
- Tenant isolation and authorization tests.
- File handling and prompt-injection tests.
- Job retries, cancellation, and observability.
- Load test and GPU capacity measurement.
- Backup, deletion, and retention checks.
- Pilot onboarding and support procedure.

**Exit:** customer pilot passes agreed security, quality, and performance gates.

## Phase 3 — Commercial release
- Publish measured packages and capacity limits.
- Launch Nexus API with versioned contracts and API key management.
- Add billing integration only after payment and tax feasibility is confirmed.
- Establish support, incident response, and model update procedures.

## Phase 4 — Expansion
- Add further document workflows based on paid customer demand.
- Add additional self-hosted models only when evaluation shows measurable benefit.
- Consider Nexus Studio B2C products after B2B gross margin reliably funds the required GPU capacity.

## Working rule
No phase is marked complete without evidence: passing tests, benchmark results, customer acceptance, or documented operational checks.
