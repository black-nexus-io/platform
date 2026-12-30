from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "demo" / "fixtures" / "acme-cloud-services"
API = os.getenv("NDE_API_URL", "http://127.0.0.1:8010").rstrip("/")
TENANT_ID = os.getenv("NDE_TENANT_ID", "00000000-0000-4000-8000-000000000001")
USER_ID = os.getenv("NDE_DEV_USER_ID", "00000000-0000-4000-8000-000000000002")
HEADERS = {"X-Tenant-ID": TENANT_ID, "X-Dev-User-ID": USER_ID}


def main() -> None:
    with httpx.Client(base_url=API, headers=HEADERS, timeout=240.0) as client:
        vendors = client.get("/api/v1/vendors").raise_for_status().json()
        vendor = next(
            (item for item in vendors if item["legal_name"] == "Acme Cloud Services Ltd."), None
        )
        if vendor is None:
            vendor = (
                client.post(
                    "/api/v1/vendors",
                    json={
                        "legal_name": "Acme Cloud Services Ltd.",
                        "display_name": "Acme Cloud Services",
                        "registration_number": "8842917",
                        "category": "Cloud infrastructure",
                        "description": "Fictional vendor used for the M4 Dossier Studio demonstration.",
                    },
                )
                .raise_for_status()
                .json()
            )

        review_case = (
            client.post(
                "/api/v1/review-cases",
                json={
                    "vendor_id": vendor["id"],
                    "review_type": "onboarding",
                    "review_date": date.today().isoformat(),
                    "review_reason": "M4 live demo — intentionally inconsistent evidence pack",
                    "business_owner": "Procurement Operations",
                    "service_scope": "Managed cloud hosting, infrastructure operations and customer data processing.",
                },
            )
            .raise_for_status()
            .json()
        )

        uploads = [
            ("vendor_profile.txt", "company_registration", "text/plain"),
            ("executed_order_form.txt", "dpa_sla", "text/plain"),
            ("security_register.csv", "cyber_insurance", "text/csv"),
        ]
        document_ids: list[str] = []
        for filename, checklist_key, mime in uploads:
            content = (FIXTURES / filename).read_bytes()
            response = client.post(
                f"/api/v1/review-cases/{review_case['id']}/documents",
                data={"checklist_item_key": checklist_key},
                files={"file": (filename, content, mime)},
            )
            response.raise_for_status()
            document_ids.append(response.json()["id"])

        processed = client.post(f"/api/v1/documents/{document_ids[0]}/process")
        processed.raise_for_status()
        workspace = client.get(f"/api/v1/review-cases/{review_case['id']}/workspace")
        workspace.raise_for_status()
        result = {
            "vendor": vendor["legal_name"],
            "review_case_id": review_case["id"],
            "review_status": workspace.json().get("report", {}).get("status"),
            "documents_uploaded": len(document_ids),
            "processing": processed.json(),
            "findings": workspace.json().get("findings", []),
            "human_review_required": True,
            "next_step": "Open the case in Dossier Studio, approve or reject each finding, approve the dossier, then export its PDF.",
        }
        print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
