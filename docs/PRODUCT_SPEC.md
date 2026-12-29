# Product Specification — Nexus Dossier Engine

**Status:** Draft 0.1  
**Division:** Nexus Agents + Nexus API  
**Initial customer:** B2B teams handling document-heavy operational decisions

## 1. The operational problem
Teams repeatedly collect information from contracts, policies, proposals, reports, spreadsheets, and internal procedures. They manually extract facts, compare versions, identify missing information and contradictions, and assemble a report for a manager or client. This work is slow, difficult to audit, and easy to repeat inconsistently.

## 2. Product outcome
Nexus Dossier Engine converts an approved document set into a review-ready dossier with:
1. A structured executive summary.
2. Extracted facts and entities.
3. Cross-document comparisons.
4. Contradictions, gaps, and unresolved questions.
5. Evidence references pointing to the source document and page/section.
6. A draft report and action list.
7. A human review and approval record.

The promise is not “AI that does everything.” It is a measurable reduction in the time required to produce a defensible, evidence-linked business dossier.

## 3. Initial workflow
1. A user creates a workspace and a case.
2. The user uploads supported documents (initially PDF, DOCX, TXT, CSV/XLSX).
3. The system validates file type/size, scans and extracts text, and records document metadata.
4. The user selects a dossier template and analysis objective.
5. Nexus Agents plans a bounded workflow: classify, extract, compare, verify citations, draft.
6. The system generates a dossier with evidence links and confidence/uncertainty markers.
7. A reviewer accepts, edits, or rejects findings.
8. The approved dossier is exported as PDF/DOCX and retained with an audit trail.

## 4. Initial use cases
- Vendor and supplier due-diligence packs based on supplied documents.
- Contract and policy comparison, including changed clauses and missing terms.
- Proposal and tender evaluation against a supplied requirements checklist.
- Internal audit evidence packs.
- Multi-document operational research briefs.

The first go-to-market wedge should be one use case selected after customer interviews. The platform should not market all five as equally mature on day one.

## 5. Out of scope for v1
- Autonomous payments, purchasing, contract signing, or sending external communications.
- Unrestricted browsing or access to customer SaaS accounts.
- Training foundation models from scratch.
- Claims of guaranteed factual correctness.
- Replacing legal, financial, compliance, or other regulated professional judgement.
- Dependence on paid external model APIs for core inference.

## 6. Product quality requirements
- Every factual claim in a generated dossier must have a source reference or be marked as an inference/question.
- If evidence is missing or contradictory, the system must say so rather than invent an answer.
- Tenant/workspace data isolation must be tested.
- Uploaded files must be access-controlled and encrypted in transit and at rest where supported by deployment.
- Jobs must be resumable and idempotent where practical.
- Every run must record model/runtime version, prompt/template version, input document IDs, and review status.
- The user must be able to delete a case and its derived artifacts according to the configured retention policy.

## 7. Success measures for pilot
- Time from upload to first reviewable dossier.
- Reviewer time saved compared with the customer's current process.
- Percentage of material findings with valid evidence references.
- Unsupported-claim rate found during QA.
- Extraction success rate by file type.
- Job completion rate and median/p95 processing time.
- Cost per completed dossier on the target self-hosted hardware.

A pilot is not considered successful based on demo quality alone. It must pass customer-defined acceptance tests on real, permissioned documents.
