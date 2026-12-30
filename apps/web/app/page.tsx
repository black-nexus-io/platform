"use client";

import Image from "next/image";
import DossierStudio from "./DossierStudio";
import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";

type Vendor = {
  id: string;
  legal_name: string;
  display_name: string | null;
  category: string | null;
  description: string | null;
  status: string;
  archived_at: string | null;
};
type ReviewCase = {
  id: string;
  vendor_id: string;
  review_type: "onboarding" | "renewal";
  status: string;
  review_date: string;
  review_reason: string | null;
  business_owner: string | null;
  service_scope: string | null;
};
type Notice = { kind: "success" | "error"; message: string };

const states = [
  "DRAFT",
  "DOCUMENTS_UPLOADED",
  "PROCESSING",
  "READY_FOR_REVIEW",
  "IN_REVIEW",
  "APPROVED",
  "REJECTED",
  "DOSSIER_EXPORTED",
];
const nextStates: Record<string, string[]> = {
  DRAFT: ["DOCUMENTS_UPLOADED"],
  DOCUMENTS_UPLOADED: ["PROCESSING"],
  PROCESSING: ["READY_FOR_REVIEW"],
  READY_FOR_REVIEW: ["IN_REVIEW"],
  IN_REVIEW: ["APPROVED", "REJECTED"],
  APPROVED: ["DOSSIER_EXPORTED"],
  REJECTED: [],
  DOSSIER_EXPORTED: [],
};

export default function HomePage() {
  const [apiUrl, setApiUrl] = useState(
    process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8010",
  );
  const [tenantId, setTenantId] = useState(
    process.env.NEXT_PUBLIC_TENANT_ID ?? "00000000-0000-4000-8000-000000000001",
  );
  const [userId, setUserId] = useState(
    process.env.NEXT_PUBLIC_DEV_USER_ID ??
      "00000000-0000-4000-8000-000000000002",
  );
  const [vendors, setVendors] = useState<Vendor[]>([]);
  const [cases, setCases] = useState<ReviewCase[]>([]);
  const [selectedVendor, setSelectedVendor] = useState("");
  const [selectedCase, setSelectedCase] = useState("");
  const [notice, setNotice] = useState<Notice | null>(null);
  const [busy, setBusy] = useState(false);
  const [systemOnline, setSystemOnline] = useState(false);
  const [showSettings, setShowSettings] = useState(false);
  const [showVendorModal, setShowVendorModal] = useState(false);
  const [showCaseModal, setShowCaseModal] = useState(false);
  const [showArchived, setShowArchived] = useState(false);
  const [vendorForm, setVendorForm] = useState({
    legal_name: "",
    display_name: "",
    category: "",
    description: "",
  });
  const [caseForm, setCaseForm] = useState({
    review_type: "onboarding",
    review_date: new Date().toISOString().slice(0, 10),
    review_reason: "",
    business_owner: "",
    service_scope: "",
  });

  const api = useCallback(
    async (path: string, init: RequestInit = {}) => {
      const headers = new Headers(init.headers);
      if (!(init.body instanceof FormData))
        headers.set("Content-Type", "application/json");
      if (tenantId) headers.set("X-Tenant-ID", tenantId);
      if (userId) headers.set("X-Dev-User-ID", userId);
      const response = await fetch(`${apiUrl.replace(/\/$/, "")}${path}`, {
        ...init,
        headers,
        cache: "no-store",
      });
      const body =
        response.status === 204
          ? null
          : await response.json().catch(() => null);
      if (!response.ok)
        throw new Error(body?.detail ?? `Request failed (${response.status})`);
      return body;
    },
    [apiUrl, tenantId, userId],
  );

  const refresh = useCallback(async () => {
    if (!tenantId || !userId) return;
    const [vendorRows, caseRows] = (await Promise.all([
      api("/api/v1/vendors"),
      api("/api/v1/review-cases"),
    ])) as [Vendor[], ReviewCase[]];
    setVendors(vendorRows);
    setCases(caseRows);
    const acme = vendorRows.find(
      (vendor) => vendor.legal_name === "Acme Cloud Services Ltd.",
    );
    setSelectedVendor(
      (current) => current || acme?.id || vendorRows[0]?.id || "",
    );
    setSelectedCase(
      (current) =>
        current ||
        caseRows.find((item) => item.vendor_id === acme?.id)?.id ||
        caseRows[0]?.id ||
        "",
    );
  }, [api, tenantId, userId]);

  useEffect(() => {
    void refresh()
      .then(() => setSystemOnline(true))
      .catch(() => setSystemOnline(false));
  }, [refresh]);

  const activeVendors = useMemo(
    () => vendors.filter((vendor) => showArchived || !vendor.archived_at),
    [vendors, showArchived],
  );
  const currentCase = cases.find((item) => item.id === selectedCase);
  const selectedVendorRecord = vendors.find(
    (item) => item.id === selectedVendor,
  );
  const vendorForCase = (id: string) =>
    vendors.find((vendor) => vendor.id === id)?.legal_name ?? "Unknown vendor";

  async function run(
    action: () => Promise<unknown>,
    success: string,
  ): Promise<boolean> {
    setBusy(true);
    setNotice(null);
    try {
      await action();
      await refresh();
      setNotice({ kind: "success", message: success });
      return true;
    } catch (error) {
      setSystemOnline(false);
      setNotice({
        kind: "error",
        message: error instanceof Error ? error.message : "Unexpected error",
      });
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function createVendor(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const createdSuccessfully = await run(async () => {
      const created = await api("/api/v1/vendors", {
        method: "POST",
        body: JSON.stringify(vendorForm),
      });
      setSelectedVendor(created.id);
      setVendorForm({
        legal_name: "",
        display_name: "",
        category: "",
        description: "",
      });
    }, "Vendor created.");
    if (createdSuccessfully) setShowVendorModal(false);
  }

  async function createCase(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedVendor) return;
    const createdSuccessfully = await run(async () => {
      const created = await api("/api/v1/review-cases", {
        method: "POST",
        body: JSON.stringify({ ...caseForm, vendor_id: selectedVendor }),
      });
      setSelectedCase(created.id);
    }, "Review case created.");
    if (createdSuccessfully) setShowCaseModal(false);
  }

  async function updateCaseState(state: string) {
    if (!selectedCase) return;
    await run(
      () =>
        api(`/api/v1/review-cases/${selectedCase}`, {
          method: "PATCH",
          body: JSON.stringify({ status: state }),
        }),
      `Review moved to ${state.replaceAll("_", " ")}.`,
    );
  }

  async function archiveVendor(id: string) {
    await run(
      () => api(`/api/v1/vendors/${id}/archive`, { method: "POST" }),
      "Vendor archived.",
    );
  }

  return (
    <main className="workspace">
      <header className="topbar">
        <a className="brand" href="#">
          <Image
            className="brand-logo"
            src="/black-nexus-logo.webp"
            alt="Black Nexus"
            width={480}
            height={146}
            priority
          />
        </a>
        <div className="topbar-right">
          <span
            className={
              "live-indicator " + (systemOnline ? "online" : "offline")
            }
          >
            <i /> SYSTEM // {systemOnline ? "ONLINE" : "OFFLINE"}
          </span>
          <button
            className="button button-secondary topbar-action"
            onClick={() => setShowSettings(true)}
          >
            SETTINGS
          </button>
          <button
            className="button button-primary topbar-action"
            onClick={() => setShowVendorModal(true)}
          >
            + NEW VENDOR
          </button>
          <button
            className="button button-primary topbar-action"
            onClick={() => setShowCaseModal(true)}
          >
            + NEW REVIEW CASE
          </button>
        </div>
      </header>

      <section className="page-heading">
        <div>
          <p className="eyebrow">VENDOR OPERATIONS / CONTROLLED REVIEW</p>
          <h1>Vendor workspace</h1>
          <p className="subtitle">
            One place to manage vendor records, run onboarding and renewal
            reviews, and move decisions through a traceable workflow.
          </p>
        </div>
        <div className="heading-meta">
          <span className="meta-label">ACTIVE RECORDS</span>
          <strong>
            {vendors
              .filter((v) => !v.archived_at)
              .length.toString()
              .padStart(2, "0")}
          </strong>
        </div>
      </section>

      {notice && (
        <div className={`notice ${notice.kind}`} role="status">
          {notice.message}
        </div>
      )}

      <div className="stats-row">
        <div className="stat-card">
          <span>ALL VENDORS</span>
          <strong>{vendors.length}</strong>
          <small>Across this tenant</small>
        </div>
        <div className="stat-card">
          <span>OPEN REVIEWS</span>
          <strong>
            {
              cases.filter(
                (item) =>
                  !["APPROVED", "REJECTED", "DOSSIER_EXPORTED"].includes(
                    item.status,
                  ),
              ).length
            }
          </strong>
          <small>Awaiting a final outcome</small>
        </div>
        <div className="stat-card">
          <span>COMPLETED</span>
          <strong>
            {
              cases.filter((item) =>
                ["APPROVED", "DOSSIER_EXPORTED"].includes(item.status),
              ).length
            }
          </strong>
          <small>Approved or exported</small>
        </div>
        <div className="stat-card">
          <span>ARCHIVED</span>
          <strong>{vendors.filter((item) => item.archived_at).length}</strong>
          <small>Retained for audit history</small>
        </div>
      </div>

      <div className="content-grid">
        <section className="panel vendor-panel">
          <div className="panel-header">
            <div>
              <p className="eyebrow">01 / DIRECTORY</p>
              <h2>Vendors</h2>
            </div>
            <label className="toggle">
              <input
                type="checkbox"
                checked={showArchived}
                onChange={(e) => setShowArchived(e.target.checked)}
              />{" "}
              Show archived
            </label>
          </div>
          <div className="vendor-list">
            {activeVendors.length === 0 ? (
              <div className="empty-state">
                No vendors yet. Create the first vendor from the header.
              </div>
            ) : (
              activeVendors.map((vendor) => (
                <button
                  key={vendor.id}
                  className={`vendor-row ${selectedVendor === vendor.id ? "selected" : ""}`}
                  onClick={() => setSelectedVendor(vendor.id)}
                >
                  <span className="vendor-avatar">
                    {(vendor.display_name || vendor.legal_name)
                      .slice(0, 1)
                      .toUpperCase()}
                  </span>
                  <span className="vendor-copy">
                    <strong>{vendor.display_name || vendor.legal_name}</strong>
                    <small>
                      {vendor.category || "Uncategorised"} · {vendor.legal_name}
                    </small>
                  </span>
                  <span
                    className={`status-pill ${vendor.archived_at ? "archived" : "active"}`}
                  >
                    {vendor.archived_at ? "Archived" : "Active"}
                  </span>
                </button>
              ))
            )}
          </div>
          {selectedVendorRecord && !selectedVendorRecord.archived_at && (
            <div className="vendor-actions">
              <span>Selected: {selectedVendorRecord.legal_name}</span>
              <button
                className="button button-secondary"
                disabled={busy}
                onClick={() => archiveVendor(selectedVendorRecord.id)}
              >
                Archive vendor
              </button>
            </div>
          )}
        </section>

        <section className="panel review-panel">
          <div className="panel-header">
            <div>
              <p className="eyebrow">02 / GOVERNANCE</p>
              <h2>Review workflow</h2>
            </div>
            <span className="workflow-caption">ONBOARDING + RENEWAL</span>
          </div>
          <div className="case-layout">
            <div className="case-list">
              {cases.length === 0 ? (
                <div className="empty-state">
                  No review cases yet. Start a review from the header.
                </div>
              ) : (
                cases.map((item) => (
                  <button
                    key={item.id}
                    className={`case-row ${selectedCase === item.id ? "selected" : ""}`}
                    onClick={() => setSelectedCase(item.id)}
                  >
                    <span className="case-type">
                      {item.review_type === "onboarding" ? "ONB" : "REN"}
                    </span>
                    <span className="case-copy">
                      <strong>{vendorForCase(item.vendor_id)}</strong>
                      <small>
                        {item.review_type} · {item.review_date}
                      </small>
                    </span>
                    <span className="case-state">
                      {item.status.replaceAll("_", " ")}
                    </span>
                  </button>
                ))
              )}
            </div>
            <div className="case-detail">
              {currentCase ? (
                <>
                  <div className="detail-top">
                    <div>
                      <span className="eyebrow">SELECTED REVIEW</span>
                      <h3>{vendorForCase(currentCase.vendor_id)}</h3>
                    </div>
                    <span className="status-pill review">
                      {currentCase.status.replaceAll("_", " ")}
                    </span>
                  </div>
                  <div className="workflow-track">
                    {states.map((state, index) => (
                      <div
                        key={state}
                        className={`track-step ${states.indexOf(currentCase.status) >= index ? "reached" : ""}`}
                      >
                        <i />
                        <span>{state.replaceAll("_", " ")}</span>
                      </div>
                    ))}
                  </div>
                  <dl className="detail-facts">
                    <div>
                      <dt>Review type</dt>
                      <dd>{currentCase.review_type}</dd>
                    </div>
                    <div>
                      <dt>Review date</dt>
                      <dd>{currentCase.review_date}</dd>
                    </div>
                    <div>
                      <dt>Business owner</dt>
                      <dd>{currentCase.business_owner || "Not assigned"}</dd>
                    </div>
                    <div>
                      <dt>Scope</dt>
                      <dd>{currentCase.service_scope || "Not specified"}</dd>
                    </div>
                  </dl>
                  <div className="transition-actions">
                    <span>VALID NEXT ACTION</span>
                    {(nextStates[currentCase.status] ?? []).length ? (
                      nextStates[currentCase.status].map((state) => (
                        <button
                          key={state}
                          className="button button-secondary"
                          disabled={busy}
                          onClick={() => updateCaseState(state)}
                        >
                          {state.replaceAll("_", " ")}
                        </button>
                      ))
                    ) : (
                      <small>No further transitions available.</small>
                    )}
                  </div>
                </>
              ) : (
                <div className="empty-detail">
                  <span className="detail-icon">↗</span>
                  <h3>Select a review</h3>
                  <p>
                    Choose a case to inspect its status and available next
                    actions.
                  </p>
                </div>
              )}
            </div>
          </div>
        </section>
      </div>
      {currentCase && (
        <DossierStudio
          caseId={currentCase.id}
          api={api}
          apiUrl={apiUrl}
          tenantId={tenantId}
          userId={userId}
        />
      )}
      {showSettings && (
        <div
          className="modal-backdrop"
          role="presentation"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) setShowSettings(false);
          }}
        >
          <section
            className="modal-panel settings-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="settings-title"
          >
            <div className="modal-heading">
              <div>
                <p className="eyebrow">SYSTEM CONFIGURATION</p>
                <h2 id="settings-title">Settings / Environment</h2>
              </div>
              <button
                className="modal-close"
                onClick={() => setShowSettings(false)}
                aria-label="Close settings"
              >
                ×
              </button>
            </div>
            <p className="modal-description">
              Local development connection and explicit tenant identity. These
              values are not displayed in the workspace.
            </p>
            <section className="settings-fields">
              <div className="connection-title">
                <span className="connection-dot" />
                <div>
                  <strong>API connection</strong>
                  <small>Development identity · explicit tenant scope</small>
                </div>
              </div>
              <label>
                API URL
                <input
                  value={apiUrl}
                  onChange={(e) => setApiUrl(e.target.value)}
                  placeholder="http://localhost:8000"
                />
              </label>
              <label>
                Tenant ID
                <input
                  value={tenantId}
                  onChange={(e) => setTenantId(e.target.value)}
                  placeholder="Tenant UUID"
                />
              </label>
              <label>
                Development user ID
                <input
                  value={userId}
                  onChange={(e) => setUserId(e.target.value)}
                  placeholder="User UUID"
                />
              </label>
              <button
                className="button button-secondary connect-button"
                onClick={() =>
                  refresh()
                    .then(() =>
                      setNotice({
                        kind: "success",
                        message: "Connected to Vendor Review API.",
                      }),
                    )
                    .catch((e: Error) =>
                      setNotice({ kind: "error", message: e.message }),
                    )
                }
              >
                Connect
              </button>
            </section>

            <div className="modal-actions">
              <button
                className="button button-secondary"
                onClick={() => setShowSettings(false)}
              >
                Close
              </button>
              <button
                className="button button-primary"
                onClick={() =>
                  refresh()
                    .then(() => {
                      setNotice({
                        kind: "success",
                        message: "Connected to Vendor Review API.",
                      });
                      setShowSettings(false);
                    })
                    .catch((e: Error) =>
                      setNotice({ kind: "error", message: e.message }),
                    )
                }
              >
                Test connection
              </button>
            </div>
          </section>
        </div>
      )}
      {showVendorModal && (
        <div
          className="modal-backdrop"
          role="presentation"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) setShowVendorModal(false);
          }}
        >
          <section
            className="modal-panel"
            role="dialog"
            aria-modal="true"
            aria-labelledby="vendor-modal-title"
          >
            <div className="modal-heading">
              <div>
                <p className="eyebrow">VENDOR DIRECTORY / NEW RECORD</p>
                <h2 id="vendor-modal-title">Add vendor</h2>
              </div>
              <button
                className="modal-close"
                onClick={() => setShowVendorModal(false)}
                aria-label="Close"
              >
                ×
              </button>
            </div>
            <form className="form-block modal-form" onSubmit={createVendor}>
              <div className="form-title">
                <h3>Add vendor</h3>
                <span>New record</span>
              </div>
              <label>
                Legal name
                <input
                  required
                  value={vendorForm.legal_name}
                  onChange={(e) =>
                    setVendorForm({ ...vendorForm, legal_name: e.target.value })
                  }
                  placeholder="e.g. Acme Services Ltd"
                />
              </label>
              <div className="field-pair">
                <label>
                  Display name
                  <input
                    value={vendorForm.display_name}
                    onChange={(e) =>
                      setVendorForm({
                        ...vendorForm,
                        display_name: e.target.value,
                      })
                    }
                    placeholder="Optional"
                  />
                </label>
                <label>
                  Category
                  <input
                    value={vendorForm.category}
                    onChange={(e) =>
                      setVendorForm({ ...vendorForm, category: e.target.value })
                    }
                    placeholder="e.g. IT services"
                  />
                </label>
              </div>
              <label>
                Description
                <textarea
                  rows={2}
                  value={vendorForm.description}
                  onChange={(e) =>
                    setVendorForm({
                      ...vendorForm,
                      description: e.target.value,
                    })
                  }
                  placeholder="Scope or short vendor summary"
                />
              </label>
              <button
                className="button button-primary"
                disabled={busy || !tenantId || !userId}
              >
                Create vendor <span>↗</span>
              </button>
            </form>
          </section>
        </div>
      )}
      {showCaseModal && (
        <div
          className="modal-backdrop"
          role="presentation"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) setShowCaseModal(false);
          }}
        >
          <section
            className="modal-panel"
            role="dialog"
            aria-modal="true"
            aria-labelledby="case-modal-title"
          >
            <div className="modal-heading">
              <div>
                <p className="eyebrow">GOVERNANCE / NEW REVIEW</p>
                <h2 id="case-modal-title">Start a review</h2>
              </div>
              <button
                className="modal-close"
                onClick={() => setShowCaseModal(false)}
                aria-label="Close"
              >
                ×
              </button>
            </div>
            <form className="form-block modal-form" onSubmit={createCase}>
              <div className="form-title">
                <h3>Start a review</h3>
                <span>New case</span>
              </div>
              <label>
                Vendor
                <select
                  required
                  value={selectedVendor}
                  onChange={(e) => setSelectedVendor(e.target.value)}
                >
                  <option value="">Select vendor</option>
                  {vendors
                    .filter((v) => !v.archived_at)
                    .map((vendor) => (
                      <option key={vendor.id} value={vendor.id}>
                        {vendor.display_name || vendor.legal_name}
                      </option>
                    ))}
                </select>
              </label>
              <div className="field-pair">
                <label>
                  Review type
                  <select
                    value={caseForm.review_type}
                    onChange={(e) =>
                      setCaseForm({ ...caseForm, review_type: e.target.value })
                    }
                  >
                    <option value="onboarding">Onboarding</option>
                    <option value="renewal">Renewal</option>
                  </select>
                </label>
                <label>
                  Review date
                  <input
                    type="date"
                    required
                    value={caseForm.review_date}
                    onChange={(e) =>
                      setCaseForm({ ...caseForm, review_date: e.target.value })
                    }
                  />
                </label>
              </div>
              <div className="field-pair">
                <label>
                  Business owner
                  <input
                    value={caseForm.business_owner}
                    onChange={(e) =>
                      setCaseForm({
                        ...caseForm,
                        business_owner: e.target.value,
                      })
                    }
                    placeholder="Owner name"
                  />
                </label>
                <label>
                  Review reason
                  <input
                    value={caseForm.review_reason}
                    onChange={(e) =>
                      setCaseForm({
                        ...caseForm,
                        review_reason: e.target.value,
                      })
                    }
                    placeholder="Reason for review"
                  />
                </label>
              </div>
              <label>
                Service scope
                <textarea
                  rows={2}
                  value={caseForm.service_scope}
                  onChange={(e) =>
                    setCaseForm({ ...caseForm, service_scope: e.target.value })
                  }
                  placeholder="Services, systems, or data involved"
                />
              </label>
              <button
                className="button button-primary"
                disabled={busy || !selectedVendor || !tenantId || !userId}
              >
                Create review case <span>↗</span>
              </button>
            </form>
          </section>
        </div>
      )}
      <footer className="footer">
        <span>BLACK NEXUS / NEXUS DOSSIER ENGINE</span>
        <span>
          Human decision authority · Evidence-led workflow · Tenant-scoped
          records
        </span>
      </footer>
    </main>
  );
}
