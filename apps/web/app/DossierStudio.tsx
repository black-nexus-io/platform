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
    [busy, setBusy] = useState(false);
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
        <p>{error || "Loading dossier workspaceâ€¦"}</p>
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
                  {item.documents.length ? "âœ“" : "â€”"}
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
            <small>PDF Â· DOCX Â· TXT Â· CSV Â· XLSX Â· max 20 MiB</small>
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
          {data.documents.map((doc) => (
            <div className="document-row" key={doc.id}>
              <strong>{doc.filename}</strong>
              <small>
                {doc.status} Â· {(doc.size_bytes / 1024).toFixed(0)} KB
              </small>
              <code>{doc.sha256.slice(0, 16)}â€¦</code>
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
              CONTROLLED DOCUMENT Â· VERSION {data.report?.version ?? 1}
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
          <div className="finding-create">
            <strong>Record a finding</strong>
            <input
              value={findingTitle}
              onChange={(e) => setFindingTitle(e.target.value)}
              placeholder="Finding title"
            />
            <textarea
              rows={3}
              value={findingDescription}
              onChange={(e) => setFindingDescription(e.target.value)}
              placeholder="Describe the evidence and its implications"
            />
            <select
              value={findingSeverity}
              onChange={(e) => setFindingSeverity(e.target.value)}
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
            />
            <button
              className="button button-secondary"
              disabled={
                busy || !findingTitle.trim() || !findingDescription.trim()
              }
              onClick={() => void addFinding()}
            >
              ADD FINDING
            </button>
          </div>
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
              <small>
                {f.document_id
                  ? (data.documents.find((d) => d.id === f.document_id)
                      ?.filename ?? "Source document")
                  : "No source document"}
                {f.page_reference ? ` Â· ${f.page_reference}` : ""}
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
    </section>
  );
}
