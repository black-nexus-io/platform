# Commercial Packages — Draft

All quotas below are initial packaging hypotheses for customer discovery, not published offers or final prices. Price only after measuring infrastructure cost per completed dossier and validating willingness to pay.

## 1. Evaluation
For a qualified prospect validating one workflow.
- One isolated evaluation workspace.
- Up to 25 supplied documents per evaluation.
- One agreed dossier template and acceptance checklist.
- Human-reviewed sample output.
- No production SLA.
- Time-limited pilot; scope agreed in writing.

## 2. Team
For a department with a repeatable document workflow.
- One workspace; up to 5 named users.
- Initial planning allowance: 100 dossier jobs/month.
- Initial planning allowance: 1,000 source pages/month.
- Standard dossier templates and PDF/DOCX export.
- Review and approval history.
- Standard support window.
- Usage limits adjusted after GPU benchmark.

## 3. Business
For multiple teams and higher operational volume.
- Multiple workspaces; up to 25 named users.
- Initial planning allowance: 500 dossier jobs/month.
- Initial planning allowance: 5,000 source pages/month.
- Role-based access and configurable retention.
- API access, service accounts, and webhook notifications.
- Priority processing queue and operational reporting.
- Quotas and concurrency set by deployment capacity.

## 4. Enterprise / Dedicated
For organizations requiring dedicated isolation or deployment control.
- Dedicated tenant or customer-controlled deployment.
- SSO/identity integration subject to implementation scope.
- Custom retention, audit, and network controls.
- Custom model/runtime selection from approved self-hosted models.
- Agreed concurrency, capacity, support, and recovery objectives.
- Contracted implementation and support.

## 5. Nexus API commercial unit
Do not sell raw “tokens” as the main business outcome. Expose API operations such as:
- POST /v1/cases
- POST /v1/cases/{case_id}/documents
- POST /v1/dossiers
- GET /v1/jobs/{job_id}
- GET /v1/dossiers/{dossier_id}
- POST /v1/dossiers/{dossier_id}/reviews

Commercial measurement can combine completed dossier jobs, source pages processed, reserved concurrency, storage, and dedicated infrastructure. Publish exact quotas and prices only after load and cost testing.

## 6. Pricing gate
Before setting public prices, measure GPU and CPU cost per page and per completed dossier, average and p95 job duration, queue wait time at target concurrency, storage and egress cost, human support/onboarding effort, and gross margin under realistic peak usage.

Never promise unlimited usage on a finite self-hosted GPU fleet.
