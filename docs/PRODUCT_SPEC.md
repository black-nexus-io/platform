# Product Specification — Nexus Dossier Engine

**Version:** 0.2
**Status:** Approved MVP scope
**Primary customer:** Mid-market B2B companies (approximately 50–1,000 employees)
**Workflows:** New Vendor Onboarding + Vendor Renewal
**Primary outcome:** End-to-end Vendor Review Workflow and evidence-backed Vendor Dossier

## 1. Locked product decisions

| Decision | Approved |
|---|---|
| Customer segment | Mid-market |
| Workflow | Both onboarding and renewal |
| Product outcome | Complete review workflow and evidence-backed dossier |
| Database | PostgreSQL is mandatory |
| Local development | Docker Engine and Docker Compose are mandatory |
| AI inference | Self-hosted open-weight model through internal Model Gateway |
| Decision authority | Authorized human reviewer |

Both review types share the same vendor, document, extraction, evidence, findings, review, and report capabilities. Renewal adds historical comparison and evidence freshness checks.

## 2. Customer and users

Target organizations have recurring supplier relationships and document-heavy vendor approval or renewal processes. Initial industries: IT/SaaS, manufacturing/distribution, logistics/transport, professional services, and construction/engineering.

Primary daily user: Procurement or Vendor Manager. Economic buyer: Head of Procurement, COO, or CFO. Influencers: Compliance, Risk, Security, and IT reviewers.

The first release is not optimized for banks, insurers, public-sector procurement, or other highly regulated buyers requiring specialized certifications and integrations.

## 3. Problem

Teams manually collect and review vendor documents, extract facts, check dates and certificates, compare statements, identify missing evidence, ask follow-up questions, and prepare approval packs. Information is fragmented across PDFs, Word files, spreadsheets, and questionnaires.

This creates slow and inconsistent review cycles, repeated manual work, missed or expired evidence, conflicting facts, weak traceability, and poor visibility into unresolved questions.

NDE reduces preparation effort while keeping evidence, uncertainty, and human decision-making visible.

## 4. Product outcome

NDE converts a controlled vendor document set into:
1. Structured vendor profile and review context.
2. Extracted facts, entities, dates, obligations, certificates, and financial indicators.
3. Document inventory with processing and freshness status.
4. Cross-document comparisons and, for renewals, comparison with the previous dossier.
5. Potential contradictions, missing evidence, expired/undated items, and unresolved questions.
6. Evidence references to source file and page, sheet/cell, or section where available.
7. Draft executive summary, findings register, and recommended follow-up actions.
8. Human review record with decisions, comments, and reviewer identity.
9. Exportable, versioned dossier and audit history.

The system distinguishes source-backed facts, model interpretations, reviewer decisions, and unknown information.

## 5. Supported review types

### 5.1 New Vendor Onboarding

Purpose: prepare a first-time review before a new or materially expanded supplier relationship.

Required intake:
- Vendor legal/display name.
- Vendor category and service/product description.
- Internal business owner or requesting team.
- Intended relationship and business purpose.
- Review date and optional target decision date.
- Applicable review checklist/template.

Behavior:
- Create a new vendor review case.
- Accept the initial document package.
- Extract and classify information against the selected checklist.
- Identify missing, unclear, inconsistent, or potentially stale evidence.
- Generate a dossier for human assessment.

### 5.2 Vendor Renewal

Purpose: reassess an existing vendor relationship at renewal or scheduled review.

Required intake:
- Existing vendor record and prior approved dossier, if available.
- Renewal/review date and review reason.
- Current service scope and internal owner.
- Updated document package.
- Applicable checklist/template.

Additional behavior:
- Link renewal case to the vendor and prior dossier.
- Compare current evidence and extracted facts with the prior review.
- Highlight changed values, new documents, missing previously supplied documents, and stale/expired evidence.
- Preserve prior dossiers as immutable historical context.
- Never silently overwrite previous findings or decisions.

If no prior dossier exists, user may create a first recorded renewal-style review only after explicitly marking the absence of history. The report must disclose that no historical comparison was possible.

## 6. MVP workflow

1. User enters the organization workspace.
2. User creates a vendor review and selects Onboarding or Renewal.
3. User enters required intake fields and selects a versioned checklist.
4. User uploads supported documents.
5. System validates file type, size, integrity, and access; records metadata.
6. Isolated worker extracts text, tables, and available page/sheet/section coordinates.
7. Bounded AI workflow extracts schema-validated facts with evidence references or explicit unknown status.
8. System compares documents, checklist requirements, dates, and (for renewal) prior dossier values.
9. System generates findings: missing evidence, potential contradiction, stale/expired evidence, changed information, or follow-up question.
10. Human reviewer accepts, edits, dismisses, or requests clarification for each finding.
11. System generates a versioned dossier with executive summary, vendor profile, document inventory, findings, evidence register, open questions, and reviewer record.
12. Authorized user exports dossier and retrieves its version and audit history.

## 7. Supported MVP formats

PDF (text-based), DOCX, TXT, CSV, and XLSX. Scanned PDFs may be marked unsupported until OCR is separately accepted. Encrypted, corrupt, oversized, scan-only, and unsupported files must receive explicit status and actionable error information. The system must never claim that unextracted content was processed.

## 8. Dossier contents

Every dossier includes:
1. Review metadata: case ID, review type, vendor, owner, timestamps, and template version.
2. Executive summary and limitations.
3. Vendor profile and extracted facts.
4. Document inventory, upload date, processing status, and content coverage.
5. Findings register with category, description, configured priority, status, evidence, and uncertainty.
6. Cross-document comparison.
7. Renewal delta section when prior dossier exists.
8. Missing evidence and open questions.
9. Suggested follow-up actions (draft suggestions only).
10. Human review record and final reviewer disposition.
11. Model/runtime, prompt, schema, and template version metadata.

Every material factual claim must link to source evidence. Claims without sufficient evidence must be labelled inference, unverified, or unknown.

## 9. Review states and decision authority

The MVP case workflow uses these persisted states:

- `DRAFT`
- `DOCUMENTS_UPLOADED`
- `PROCESSING`
- `READY_FOR_REVIEW`
- `IN_REVIEW`
- `APPROVED`
- `REJECTED`
- `DOSSIER_EXPORTED`

Allowed transitions are server-validated: `DRAFT → DOCUMENTS_UPLOADED → PROCESSING → READY_FOR_REVIEW → IN_REVIEW`; an `IN_REVIEW` case may become `APPROVED` or `REJECTED`; an `APPROVED` case may become `DOSSIER_EXPORTED`. `REJECTED` and `DOSSIER_EXPORTED` are terminal. Only a tenant member with the reviewer role may approve or reject. Every mutation and state transition is recorded in the same PostgreSQL transaction as its audit event.

Finding states: pending, accepted, edited, dismissed, needs_clarification.

Only an authorized human reviewer may set final disposition. Record reviewer identity, timestamp, decision, and rationale where required. AI recommendations never change case disposition.

## 10. Functional requirements

- FR-01: create, view, update, and archive vendor records.
- FR-02: create onboarding and renewal cases.
- FR-03: link renewal cases to prior vendor and dossier.
- FR-04: upload and validate supported document types.
- FR-05: persist tenant, vendor, case, document metadata, jobs, facts, findings, evidence, reviews, dossier versions, and audit events in PostgreSQL.
- FR-06: store original documents and exports in private object storage.
- FR-07: process documents asynchronously with visible job status.
- FR-08: extract structured facts using versioned schemas.
- FR-09: attach source evidence to extracted facts and findings.
- FR-10: compare facts across documents and against prior dossier for renewals.
- FR-11: identify missing, stale, expired, conflicting, and unverified evidence.
- FR-12: support reviewer actions and comments.
- FR-13: generate and export versioned dossiers.
- FR-14: enforce tenant-scoped authorization.
- FR-15: provide audit history and case/document deletion under retention policy.
- FR-16: run local infrastructure and integration tests through Docker Compose.

## 11. Mandatory infrastructure and quality requirements

### PostgreSQL — mandatory
PostgreSQL is the system of record, not an optional adapter. It stores tenant/user metadata, vendors, review cases, document metadata, jobs, extracted facts, findings, evidence references, dossier versions, reviewer actions, and audit events. Schema changes must use migrations from the first schema change. pgvector may be enabled when semantic retrieval is implemented; it does not replace PostgreSQL.

### Docker — mandatory
Docker Engine and Docker Compose are required for reproducible local development and integration testing. The repository must include a versioned Compose configuration and documented commands. At minimum, local infrastructure starts PostgreSQL and Redis; private object storage and application services are added as implementation tasks land. Developers must not need a separately installed PostgreSQL server.

### Reliability and security
- Tenant-scoped authorization enforced server-side.
- Private object storage and short-lived authorized downloads.
- TLS in deployed environments; encryption at rest for database and object storage in pilot/production.
- Safe file validation and isolated parsing.
- Secrets supplied through environment/secret management; never committed.
- Idempotent job submission and safe retry behavior.
- Audit events for uploads, processing, exports, reviewer actions, and disposition changes.
- Customer documents are not used for model training by default.
- Treat document content as untrusted input; never execute embedded instructions.
- Configurable retention and deletion of originals and derived artifacts.
- No direct browser access to model runtime.

## 12. Out of scope

Autonomous vendor approval or final risk scoring; purchasing, payments, contract signing, or external communications; unrestricted browsing or customer SaaS access; automated sanctions/adverse-media screening or legal entity verification; arbitrary scanned-document OCR; ERP/procurement/GRC integrations; foundation-model training; replacing professional judgement; paid third-party model APIs for core inference.

## 13. Controlled MVP acceptance targets

These are proposed release gates to validate on a versioned, permissioned test corpus, not claims of current performance.

- 100% of material findings have a valid source reference or are explicitly labelled inference/unknown.
- 100% of reviewer actions and final disposition changes record actor and timestamp.
- 100% of renewal cases with a prior dossier show traceable comparison; cases without one disclose the missing history.
- Zero successful cross-tenant access attempts in the security suite.
- Zero silent acceptance of corrupt, unsupported, or unprocessed files.
- At least 95% successful processing of valid files in the agreed supported-format corpus.
- At least 95% exact-match accuracy for defined structured fields on the labelled evaluation corpus, reported per field.
- All mandatory local infrastructure services start through Docker Compose, and integration tests run against the PostgreSQL service started by Compose.

## 14. Pilot success measures

Measure time to first reviewable dossier, reviewer time saved versus baseline, material findings with valid evidence, unsupported-claim rate, extraction accuracy by field and file type, job completion and median/p95 latency, reviewer correction/dismissal rates, cost per dossier on selected self-hosted hardware, and willingness to continue/pay.

A pilot succeeds only when customer-defined quality, security, and operational acceptance tests pass on permissioned documents. Demo quality alone is insufficient.
