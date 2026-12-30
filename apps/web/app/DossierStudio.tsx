"use client";
import { useCallback, useEffect, useState } from "react";
type Api = (path: string, init?: RequestInit) => Promise<unknown>;
type Workspace = {
  checklist: {
    id: string;
    key: string;
    label: string;
    required: boolean;
    documents: {
      id: string;
      filename: string;
      status: string;
      sha256: string;
      size_bytes: number;
    }[];
  }[];
  documents: {
    id: string;
    filename: string;
    mime_type: string;
    size_bytes: number;
    sha256: string;
    status: string;
  }[];
  report: null | {
    id: string;
    version: number;
    status: string;
    executive_summary: string;
    vendor_profile: Record<string, unknown>;
    assessment: Record<string, unknown>;
  };
  findings: {
    id: string;
    title: string;
    severity: string;
    description: string;
    document_id: string | null;
    page_reference: string | null;
    source_excerpt: string | null;
    source_filename: string | null;
    secondary_source_filename: string | null;
    source_location: Record<string, unknown> | null;
    secondary_source_location: Record<string, unknown> | null;
    secondary_source_excerpt: string | null;
    finding_type: string | null;
    origin: string;
    confidence: number | null;
    review_status: string;
  }[];
};
export default function DossierStudio({
  caseId,
  api,
  apiUrl,
  tenantId,
  userId,
}: {
  caseId: string;
  api: Api;
  apiUrl: string;
  tenantId: string;
  userId: string;
}) {
  const [data, setData] = useState<Workspace | null>(null),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [processingResult, setProcessingResult] = useState("");
  const [manualFindingOpen, setManualFindingOpen] = useState(false);
  const [selectedChecklistKey, setSelectedChecklistKey] = useState(
    "company_registration",
  );
  const [summary, setSummary] = useState(""),
    [findingTitle, setFindingTitle] = useState(""),
    [findingDescription, setFindingDescription] = useState(""),
    [findingSeverity, setFindingSeverity] = useState("medium"),
    [findingDocument, setFindingDocument] = useState(""),
    [findingPage, setFindingPage] = useState("");
  const load = useCallback(async () => {
    try {
      const next = (await api(
        `/api/v1/review-cases/${caseId}/workspace`,
      )) as Workspace;
      setData(next);
      setSummary(next.report?.executive_summary ?? "");
      setError("");
    } catch (e) {
      setError(
        e instanceof Error ? e.message : "Unable to load dossier workspace",
      );
    }
  }, [api, caseId]);
  useEffect(() => {
    void load();
  }, [load]);
  async function upload(file: File, checklistItemKey: string) {
    setBusy(true);
    setError("");
    try {
      const form = new FormData();
      form.append("file", file);
      form.append("checklist_item_key", checklistItemKey);
      await api(`/api/v1/review-cases/${caseId}/documents`, {
        method: "POST",
        body: form,
        headers: {},
      });
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Upload failed");
    } finally {
      setBusy(false);
    }
  }
  async function processDocuments() {
    const firstDocument = data?.documents[0];
    if (!firstDocument) return;
    setBusy(true);
    setError("");
    setProcessingResult(
      "Extracting evidence and running local model analysis…",
    );
    try {
      const result = (await api(
        `/api/v1/documents/${firstDocument.id}/process`,
        {
          method: "POST",
        },
      )) as {
        documents_processed: number;
        blocks_extracted: number;
        findings_created: number;
        verified_vendor_facts: number;
      };
      setProcessingResult(
        `Analysis complete · ${result.documents_processed} documents · ${result.blocks_extracted} evidence blocks · ${result.findings_created} findings · ${result.verified_vendor_facts} verified facts. Human review required.`,
      );
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Local AI processing failed");
      setProcessingResult("");
    } finally {
      setBusy(false);
    }
  }
  async function saveReport() {
    setBusy(true);
    try {
      await api(`/api/v1/review-cases/${caseId}/dossier`, {
        method: "PUT",
        body: JSON.stringify({
          executive_summary: summary,
          vendor_profile: {},
          assessment: {},
        }),
      });
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save dossier");
    } finally {
      setBusy(false);
    }
  }
  async function approveDossier() {
    setBusy(true);
    try {
      await api("/api/v1/review-cases/" + caseId + "/dossier/approve", {
        method: "POST",
      });
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Dossier approval failed");
    } finally {
      setBusy(false);
    }
  }
  async function addFinding() {
    setBusy(true);
    try {
      await api(`/api/v1/review-cases/${caseId}/dossier/findings`, {
        method: "POST",
        body: JSON.stringify({
          title: findingTitle,
          description: findingDescription,
          severity: findingSeverity,
          document_id: findingDocument || null,
          page_reference: findingPage || null,
        }),
      });
      setFindingTitle("");
      setFindingDescription("");
      setFindingPage("");
      setManualFindingOpen(false);
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not add finding");
    } finally {
      setBusy(false);
    }
  }
  async function reviewFinding(id: string, decision: "approved" | "rejected") {
    setBusy(true);
    try {
      await api(`/api/v1/dossier/findings/${id}/review?decision=${decision}`, {
        method: "POST",
      });
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Review action failed");
    } finally {
      setBusy(false);
    }
  }
  async function exportDossier() {
    setBusy(true);
    try {
      const response = await fetch(
        apiUrl.replace(/\/$/, "") +
          "/api/v1/review-cases/" +
          caseId +
          "/dossier/export",
        {
          headers: { "X-Tenant-ID": tenantId, "X-Dev-User-ID": userId },
          cache: "no-store",
        },
      );
      if (!response.ok) {
        const body = await response.json().catch(() => null);
        throw new Error(
          body?.detail ?? "Export failed (" + response.status + ")",
        );
      }
      const objectUrl = URL.createObjectURL(await response.blob());
      const anchor = document.createElement("a");
      anchor.href = objectUrl;
      anchor.download = "vendor-dossier-" + caseId + ".pdf";
      anchor.click();
      URL.revokeObjectURL(objectUrl);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Dossier export failed");
    } finally {
      setBusy(false);
    }
  }
  if (!data)
    return (
      <section className="dossier-studio">
        <p>{error || "Loading dossier workspace…"}</p>
      </section>
    );
  return (
    <section className="dossier-studio">
      <div className="studio-heading">
        <div>
          <p className="eyebrow">03 / EVIDENCE & REPORTING</p>
          <h2>Vendor Dossier Studio</h2>
        </div>
        <button
          className="button button-secondary"
          disabled={busy || !data.report}
          onClick={() => void exportDossier()}
        >
          EXPORT PDF
        </button>
      </div>
      {error && (
        <p className="studio-error" role="alert">
          {error}
        </p>
      )}
      <div className="studio-columns">
        <section className="studio-column evidence-column">
          <p className="eyebrow">01 / EVIDENCE</p>
          <h3>Required documents</h3>
          <div className="checklist">
            {data.checklist.map((item) => (
              <div className="checklist-item" key={item.id}>
                <div className="checkmark">
                  {item.documents.length ? "✓" : "—"}
                </div>
                <div>
                  <strong>{item.label}</strong>
                  <small>
                    {item.documents.length
                      ? item.documents.map((d) => d.filename).join(", ")
                      : "Awaiting evidence"}
                  </small>
                </div>
              </div>
            ))}
          </div>
          <label className="upload-zone">
            <span>+ UPLOAD DOCUMENT</span>
            <small>PDF · DOCX · TXT · CSV · XLSX · max 20 MiB</small>
            <select
              value={selectedChecklistKey}
              onChange={(e) => setSelectedChecklistKey(e.target.value)}
              aria-label="Document checklist category"
            >
              {data.checklist.map((item) => (
                <option key={item.key} value={item.key}>
                  {item.label}
                </option>
              ))}
            </select>
            <input
              type="file"
              accept=".pdf,.docx,.txt,.csv,.xlsx"
              disabled={busy}
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) void upload(file, selectedChecklistKey);
                e.currentTarget.value = "";
              }}
            />
          </label>
          <h3 className="subheading">Uploaded files</h3>
          {data.documents.length > 0 && (
            <div className="processing-panel">
              <button
                className="button button-primary"
                disabled={
                  busy ||
                  data.documents.every((doc) => doc.status === "processed")
                }
                onClick={() => void processDocuments()}
              >
                RUN LOCAL AI ANALYSIS
              </button>
              <small>
                All case documents are compared together. Model output remains
                unapproved until a reviewer acts.
              </small>
              {processingResult && <p role="status">{processingResult}</p>}
            </div>
          )}
          {data.documents.map((doc) => (
            <div className="document-row" key={doc.id}>
              <strong>{doc.filename}</strong>
              <small>
                {doc.status} · {(doc.size_bytes / 1024).toFixed(0)} KB
              </small>
              <code>{doc.sha256.slice(0, 16)}…</code>
            </div>
          ))}
        </section>
        <section className="studio-column report-column">
          <p className="eyebrow">02 / DOSSIER REPORT</p>
          <h3>Vendor review memorandum</h3>
          <div className="report-paper">
            <div className="report-brand">
              BLACK NEXUS <span>VENDOR DUE DILIGENCE</span>
            </div>
            <h2>Vendor Dossier</h2>
            <p className="report-meta">
              CONTROLLED DOCUMENT · VERSION {data.report?.version ?? 1}
            </p>
            <label>
              Executive summary
              <textarea
                rows={10}
                value={summary}
                onChange={(e) => setSummary(e.target.value)}
                placeholder="Record the evidence-backed executive summary. Do not include unsupported conclusions."
              />
            </label>
            <div className="report-section">
              <h4>Evidence register</h4>
              <p>
                {data.documents.length} source document(s) recorded with SHA-256
                integrity hashes.
              </p>
            </div>
            <div className="report-section">
              <h4>Assessment status</h4>
              <p>
                Findings require reviewer disposition before dossier export.
              </p>
            </div>
            <button
              className="button button-primary"
              disabled={busy || !summary.trim()}
              onClick={() => void saveReport()}
            >
              SAVE DOSSIER VERSION
            </button>
            <button
              className="button button-secondary"
              disabled={
                busy ||
                !data.report ||
                data.findings.some(
                  (finding) => finding.review_status === "pending",
                )
              }
              onClick={() => void approveDossier()}
            >
              APPROVE DOSSIER
            </button>
            <p className="report-meta">
              {data.report?.status === "approved"
                ? "REVIEWER APPROVED"
                : "AWAITING FINAL REVIEWER APPROVAL"}
            </p>
          </div>
        </section>
        <section className="studio-column findings-column">
          <p className="eyebrow">03 / HUMAN REVIEW</p>
          <h3>Findings & decisions</h3>
          <button
            className="button button-secondary manual-finding-trigger"
            disabled={busy}
            onClick={() => setManualFindingOpen(true)}
          >
            + MANUAL FINDING
          </button>
          {data.findings.length === 0 && (
            <p className="empty-studio">No findings recorded.</p>
          )}
          {data.findings.map((f) => (
            <article className="finding-card" key={f.id}>
              <div className="finding-meta">
                <span>{f.severity.toUpperCase()}</span>
                <span>{f.review_status.toUpperCase()}</span>
              </div>
              <h4>{f.title}</h4>
              <p>{f.description}</p>
              <small className="finding-source">
                {f.source_filename ??
                  (f.document_id
                    ? (data.documents.find((d) => d.id === f.document_id)
                        ?.filename ?? "Source document")
                    : "Checklist evidence")}
                {f.page_reference ? ` · ${f.page_reference}` : ""}
              </small>
              {f.secondary_source_filename && (
                <small className="finding-source">
                  Compared source: {f.secondary_source_filename}
                </small>
              )}
              {f.source_excerpt && (
                <blockquote className="evidence-quote">
                  “{f.source_excerpt}”
                </blockquote>
              )}
              {f.secondary_source_excerpt && (
                <blockquote className="evidence-quote">
                  “{f.secondary_source_excerpt}”
                </blockquote>
              )}
              <small className="finding-origin">
                {f.origin.toUpperCase()}{" "}
                {f.finding_type
                  ? `· ${f.finding_type.replaceAll("_", " ").toUpperCase()}`
                  : ""}{" "}
                {f.confidence !== null
                  ? `· ${Math.round(f.confidence * 100)}% confidence`
                  : ""}
              </small>
              {f.review_status === "pending" && (
                <div className="finding-actions">
                  <button
                    disabled={busy}
                    onClick={() => void reviewFinding(f.id, "approved")}
                  >
                    APPROVE
                  </button>
                  <button
                    disabled={busy}
                    onClick={() => void reviewFinding(f.id, "rejected")}
                  >
                    REJECT
                  </button>
                </div>
              )}
            </article>
          ))}
        </section>
      </div>
      {manualFindingOpen && (
        <div
          className="modal-backdrop"
          role="presentation"
          onClick={(event) => {
            if (event.target === event.currentTarget) {
              setManualFindingOpen(false);
            }
          }}
        >
          <section
            className="modal-panel manual-finding-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="manual-finding-title"
          >
            <div className="modal-heading">
              <div>
                <p className="eyebrow">HUMAN REVIEW / MANUAL ENTRY</p>
                <h2 id="manual-finding-title">Record a finding</h2>
              </div>
              <button
                className="modal-close"
                aria-label="Close manual finding form"
                onClick={() => setManualFindingOpen(false)}
              >
                ×
              </button>
            </div>
            <p className="modal-description">
              Add a reviewer observation and, where available, link it to a
              source document and exact page or section.
            </p>
            <div className="finding-create modal-form">
              <input
                value={findingTitle}
                onChange={(e) => setFindingTitle(e.target.value)}
                placeholder="Finding title"
                aria-label="Finding title"
              />
              <textarea
                rows={4}
                value={findingDescription}
                onChange={(e) => setFindingDescription(e.target.value)}
                placeholder="Describe the evidence and its implications"
                aria-label="Finding description"
              />
              <select
                value={findingSeverity}
                onChange={(e) => setFindingSeverity(e.target.value)}
                aria-label="Finding severity"
              >
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
                <option value="critical">Critical</option>
                <option value="informational">Informational</option>
              </select>
              <select
                value={findingDocument}
                onChange={(e) => setFindingDocument(e.target.value)}
                aria-label="Source document"
              >
                <option value="">No source document</option>
                {data.documents.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.filename}
                  </option>
                ))}
              </select>
              <input
                value={findingPage}
                onChange={(e) => setFindingPage(e.target.value)}
                placeholder="Page / section reference"
                aria-label="Page or section reference"
              />
              <div className="modal-actions">
                <button
                  className="button button-secondary"
                  disabled={busy}
                  onClick={() => setManualFindingOpen(false)}
                >
                  CANCEL
                </button>
                <button
                  className="button button-primary"
                  disabled={
                    busy || !findingTitle.trim() || !findingDescription.trim()
                  }
                  onClick={() => void addFinding()}
                >
                  SAVE FINDING
                </button>
              </div>
            </div>
          </section>
        </div>
      )}
    </section>
  );
}
