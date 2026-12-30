"use client";

import Image from "next/image";
import { FormEvent, useCallback, useEffect, useState } from "react";

type Message = { role: "user" | "assistant"; content: string };
type Model = { id: string; object: string; owned_by: string };
type ApiKey = {
  id: string;
  name: string;
  key_prefix: string;
  created_at: string;
  revoked_at: string | null;
};
type AgentResult = { agent: string; output: string };
type MemoryItem = {
  id: string;
  content: string;
  category: string;
  created_at: string | null;
  updated_at: string | null;
};
type TrainingExample = {
  id: string;
  kind: string;
  prompt: string;
  chosen: string;
  rejected: string | null;
  source: string;
  created_at: string;
};
type Usage = {
  summary: {
    request_count: number;
    input_tokens: number;
    output_tokens: number;
    total_tokens: number;
    total_duration_ms: number;
    total_cost_usd: number;
  };
  recent: Array<{
    id: string;
    endpoint: string;
    model: string;
    input_tokens: number;
    output_tokens: number;
    duration_ms: number;
    total_cost_usd: number;
    created_at: string;
  }>;
  balance_credits: number;
  billing_enabled: boolean;
};

const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8010";
const PRODUCTION_MODE =
  process.env.NODE_ENV === "production" &&
  process.env.NEXT_PUBLIC_APP_ENV !== "development";
const TENANT_ID =
  process.env.NEXT_PUBLIC_TENANT_ID ?? "00000000-0000-4000-8000-000000000001";
const USER_ID =
  process.env.NEXT_PUBLIC_DEV_USER_ID ?? "00000000-0000-4000-8000-000000000002";
const AGENT_ROLES = ["Architect", "Writer", "Critic", "Final Synthesis"];

export default function HomePage() {
  const [tab, setTab] = useState<
    "chat" | "agents" | "keys" | "usage" | "billing" | "memory"
  >("chat");
  const [sessionToken, setSessionToken] = useState("");
  const [signedInEmail, setSignedInEmail] = useState("");
  const [authMode, setAuthMode] = useState<"login" | "register">("login");
  const [authEmail, setAuthEmail] = useState("");
  const [authPassword, setAuthPassword] = useState("");
  const [authName, setAuthName] = useState("");
  const [models, setModels] = useState<Model[]>([]);
  const [model, setModel] = useState("");
  const [messages, setMessages] = useState<Message[]>([]);
  const [prompt, setPrompt] = useState("");
  const [task, setTask] = useState("");

  const [agentResults, setAgentResults] = useState<AgentResult[]>([]);
  const [agentRuns, setAgentRuns] = useState<
    Array<{
      id: string;
      task: string;
      status: string;
      revision_count: number;
      created_at: string;
      final_output: string | null;
    }>
  >([]);
  const [memoryItems, setMemoryItems] = useState<MemoryItem[]>([]);
  const [memoryDraft, setMemoryDraft] = useState("");
  const [memoryCategory, setMemoryCategory] = useState("preference");
  const [trainingOptIn, setTrainingOptIn] = useState(false);
  const [trainingExamples, setTrainingExamples] = useState<TrainingExample[]>(
    [],
  );
  const [trainingPrompt, setTrainingPrompt] = useState("");
  const [trainingChosen, setTrainingChosen] = useState("");
  const [trainingRejected, setTrainingRejected] = useState("");
  const [keys, setKeys] = useState<ApiKey[]>([]);
  const [newKey, setNewKey] = useState("");
  const [usage, setUsage] = useState<Usage | null>(null);
  const [balance, setBalance] = useState(0);
  const [plans, setPlans] = useState<
    Array<{ id: string; name: string; credits: number; checkout_url: string }>
  >([]);
  const [keyName, setKeyName] = useState("My application");
  const [busy, setBusy] = useState(false);
  const [online, setOnline] = useState(false);
  const [error, setError] = useState("");

  const api = useCallback(async (path: string, init: RequestInit = {}) => {
    const headers = new Headers(init.headers);
    headers.set("Content-Type", "application/json");
    const storedToken =
      typeof window !== "undefined"
        ? window.localStorage.getItem("nexus_session")
        : null;
    if (storedToken) headers.set("Authorization", "Bearer " + storedToken);
    else if (!PRODUCTION_MODE) {
      headers.set("X-Tenant-ID", TENANT_ID);
      headers.set("X-Dev-User-ID", USER_ID);
    }
    const response = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers,
      cache: "no-store",
    });
    const data =
      response.status === 204 ? null : await response.json().catch(() => null);
    if (!response.ok)
      throw new Error(data?.detail ?? `Request failed (${response.status})`);
    return data;
  }, []);

  const loadModels = useCallback(async () => {
    try {
      const data = await api("/v1/models");
      setModels(data.data ?? []);
      setModel(
        (current) => current || data.default || data.data?.[0]?.id || "",
      );
      setOnline(true);
      setError("");
    } catch (e) {
      setOnline(false);
      setError(e instanceof Error ? e.message : "Unable to reach NEXUS API");
    }
  }, [api]);

  const loadUsage = useCallback(async () => {
    try {
      setUsage(await api("/v1/usage"));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unable to load usage");
    }
  }, [api]);

  const loadBilling = useCallback(async () => {
    try {
      const [b, p] = await Promise.all([
        api("/api/v1/billing/balance"),
        api("/api/v1/billing/plans"),
      ]);
      setBalance(b.balance_credits ?? 0);
      setPlans(p.plans ?? []);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unable to load billing");
    }
  }, [api]);

  const loadKeys = useCallback(async () => {
    try {
      setKeys(await api("/v1/keys"));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unable to load API keys");
    }
  }, [api]);

  const loadMemory = useCallback(async () => {
    try {
      const [items, preference, dataset] = await Promise.all([
        api("/api/v1/memory"),
        api("/api/v1/memory/training-preference"),
        api("/api/v1/memory/training-dataset"),
      ]);
      setMemoryItems(items ?? []);
      setTrainingOptIn(Boolean(preference.enabled));
      setTrainingExamples(dataset.examples ?? []);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unable to load memory");
    }
  }, [api]);

  useEffect(() => {
    const stored = window.localStorage.getItem("nexus_session") ?? "";
    setSessionToken(stored);
    setSignedInEmail(window.localStorage.getItem("nexus_user_email") ?? "");
    if (!PRODUCTION_MODE || stored) void loadModels();
  }, [loadModels]);

  const loadAgentRuns = useCallback(async () => {
    try {
      setAgentRuns(await api("/v1/agents/runs"));
    } catch (e) {
      setError(
        e instanceof Error ? e.message : "Unable to load agent run history",
      );
    }
  }, [api]);

  useEffect(() => {
    if (tab !== "agents") return;
    void loadAgentRuns();
  }, [tab, loadAgentRuns]);

  useEffect(() => {
    if (tab !== "usage") return;
    void loadUsage();
    const interval = window.setInterval(() => void loadUsage(), 15000);
    return () => window.clearInterval(interval);
  }, [tab, loadUsage]);

  async function sendChat(event: FormEvent) {
    event.preventDefault();
    const text = prompt.trim();
    if (!text || busy) return;
    const next = [...messages, { role: "user" as const, content: text }];
    setMessages(next);
    setPrompt("");
    setBusy(true);
    setError("");
    try {
      const data = await api("/v1/chat/completions", {
        method: "POST",
        body: JSON.stringify({
          model,
          messages: next,
          temperature: 0.7,
          max_tokens: 2048,
        }),
      });
      setMessages([
        ...next,
        {
          role: "assistant",
          content:
            data.choices?.[0]?.message?.content ?? "No response returned.",
        },
      ]);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Chat request failed");
    } finally {
      setBusy(false);
    }
  }

  async function runTeam(event: FormEvent) {
    event.preventDefault();
    if (!task.trim() || busy) return;
    setBusy(true);
    setError("");
    setAgentResults([]);
    try {
      const data = await api("/v1/agents/war-room", {
        method: "POST",
        body: JSON.stringify({ task, model, max_revisions: 2 }),
      });
      setAgentResults(
        (data.phases ?? []).map(
          (phase: { phase: string; status: string; output: string }) => ({
            agent: `${phase.phase} · ${phase.status}`,
            output: phase.output,
          }),
        ),
      );
      await loadAgentRuns();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Agent run failed");
    } finally {
      setBusy(false);
    }
  }

  async function createMemory(event: FormEvent) {
    event.preventDefault();
    if (!memoryDraft.trim()) return;
    setBusy(true);
    setError("");
    try {
      await api("/api/v1/memory", {
        method: "POST",
        body: JSON.stringify({
          content: memoryDraft,
          category: memoryCategory,
        }),
      });
      setMemoryDraft("");
      await loadMemory();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Memory save failed");
    } finally {
      setBusy(false);
    }
  }

  async function updateMemoryItem(item: MemoryItem) {
    setBusy(true);
    setError("");
    try {
      await api(`/api/v1/memory/${item.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          content: item.content,
          category: item.category,
        }),
      });
      await loadMemory();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Memory update failed");
    } finally {
      setBusy(false);
    }
  }

  async function deleteMemoryItem(id: string) {
    setBusy(true);
    setError("");
    try {
      await api(`/api/v1/memory/${id}`, { method: "DELETE" });
      await loadMemory();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Memory delete failed");
    } finally {
      setBusy(false);
    }
  }

  async function changeTrainingOptIn(enabled: boolean) {
    setBusy(true);
    setError("");
    try {
      const result = await api("/api/v1/memory/training-preference", {
        method: "PUT",
        body: JSON.stringify({ enabled }),
      });
      setTrainingOptIn(result.enabled);
    } catch (e) {
      setError(
        e instanceof Error ? e.message : "Training preference update failed",
      );
    } finally {
      setBusy(false);
    }
  }

  async function saveTrainingFeedback(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api("/api/v1/memory/training-feedback", {
        method: "POST",
        body: JSON.stringify({
          prompt: trainingPrompt,
          chosen: trainingChosen,
          rejected: trainingRejected || null,
          source: "user_confirmation",
        }),
      });
      setTrainingPrompt("");
      setTrainingChosen("");
      setTrainingRejected("");
      await loadMemory();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Training example save failed");
    } finally {
      setBusy(false);
    }
  }

  async function deleteTrainingExample(id: string) {
    setBusy(true);
    setError("");
    try {
      await api(`/api/v1/memory/training-dataset/${id}`, { method: "DELETE" });
      await loadMemory();
    } catch (e) {
      setError(
        e instanceof Error ? e.message : "Training example delete failed",
      );
    } finally {
      setBusy(false);
    }
  }

  async function exportTrainingData() {
    try {
      const token = window.localStorage.getItem("nexus_session");
      const headers: Record<string, string> = token
        ? { Authorization: `Bearer ${token}` }
        : { "X-Tenant-ID": TENANT_ID, "X-Dev-User-ID": USER_ID };
      const response = await fetch(
        `${API_BASE}/api/v1/memory/training-export.jsonl`,
        { headers },
      );
      if (!response.ok) throw new Error("Training export failed");
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = "black-nexus-training.jsonl";
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Training export failed");
    }
  }

  async function createKey(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const data = await api("/v1/keys", {
        method: "POST",
        body: JSON.stringify({ name: keyName }),
      });
      setNewKey(data.key);
      await loadKeys();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Key creation failed");
    } finally {
      setBusy(false);
    }
  }

  async function revokeKey(id: string) {
    setBusy(true);
    setError("");
    try {
      await api(`/v1/keys/${id}`, { method: "DELETE" });
      await loadKeys();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Key revocation failed");
    } finally {
      setBusy(false);
    }
  }

  async function authenticate(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const body =
        authMode === "register"
          ? { email: authEmail, password: authPassword, display_name: authName }
          : { email: authEmail, password: authPassword };
      const response = await fetch(API_BASE + "/api/v1/auth/" + authMode, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const data = await response.json().catch(() => null);
      if (!response.ok)
        throw new Error(data?.detail ?? "Authentication failed");
      window.localStorage.setItem("nexus_session", data.access_token);
      window.localStorage.setItem(
        "nexus_user_email",
        data.user?.email ?? authEmail,
      );
      setSignedInEmail(data.user?.email ?? authEmail);
      setSessionToken(data.access_token);
      setError("");
      void loadModels();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Authentication failed");
    } finally {
      setBusy(false);
    }
  }

  function signOut() {
    window.localStorage.removeItem("nexus_session");
    window.localStorage.removeItem("nexus_user_email");
    setSessionToken("");
    setSignedInEmail("");
    setMessages([]);
    setAgentResults([]);
    setKeys([]);
    setUsage(null);
    setBalance(0);
    setPlans([]);
    setError("");
  }

  if (PRODUCTION_MODE && !sessionToken) {
    return (
      <main className="auth-shell">
        <section className="auth-panel">
          <Image
            src="/black-nexus-mark.svg"
            alt="BLACK NEXUS"
            width={64}
            height={64}
            priority
            unoptimized
          />
          <p className="eyebrow">NEXUS IDENTITY</p>
          <h1>{authMode === "login" ? "Sign in." : "Create your account."}</h1>
          <p className="auth-copy">
            Access your private BLACK NEXUS workspace.
          </p>
          {error && (
            <div className="nexus-error" role="alert">
              {error}
            </div>
          )}
          <form onSubmit={authenticate}>
            {authMode === "register" && (
              <label className="auth-field">
                NAME
                <input
                  value={authName}
                  onChange={(e) => setAuthName(e.target.value)}
                  required
                  maxLength={200}
                />
              </label>
            )}
            <label className="auth-field">
              EMAIL
              <input
                type="email"
                value={authEmail}
                onChange={(e) => setAuthEmail(e.target.value)}
                required
              />
            </label>
            <label className="auth-field">
              PASSWORD
              <input
                type="password"
                value={authPassword}
                onChange={(e) => setAuthPassword(e.target.value)}
                required
                minLength={authMode === "register" ? 12 : 1}
                maxLength={256}
              />
            </label>
            <button
              className="send-button auth-submit"
              type="submit"
              disabled={busy}
            >
              {busy
                ? "PLEASE WAIT..."
                : authMode === "login"
                  ? "SIGN IN"
                  : "CREATE ACCOUNT"}
            </button>
          </form>
          <button
            className="auth-switch"
            onClick={() =>
              setAuthMode(authMode === "login" ? "register" : "login")
            }
          >
            {authMode === "login"
              ? "Create an account"
              : "Already have an account? Sign in"}
          </button>
        </section>
      </main>
    );
  }

  return (
    <main className="nexus-shell">
      <aside className="nexus-sidebar">
        <a className="nexus-brand" href="/" aria-label="BLACK NEXUS home">
          <Image
            src="/black-nexus-mark.svg"
            alt="BLACK NEXUS"
            width={64}
            height={64}
            priority
            unoptimized
          />
        </a>
        <div className="sidebar-label">WORKSPACE</div>
        <button
          className={`nav-item ${tab === "chat" ? "active" : ""}`}
          onClick={() => setTab("chat")}
        >
          <span>01</span> New chat
        </button>
        <button
          className={`nav-item ${tab === "agents" ? "active" : ""}`}
          onClick={() => setTab("agents")}
        >
          <span>02</span> Agent teams
        </button>
        <div className="sidebar-label platform-label">DEVELOPER</div>
        <button
          className={`nav-item ${tab === "keys" ? "active" : ""}`}
          onClick={() => {
            setTab("keys");
            void loadKeys();
          }}
        >
          <span>03</span> API keys
        </button>
        <button
          className={`nav-item ${tab === "usage" ? "active" : ""}`}
          onClick={() => {
            setTab("usage");
            void loadUsage();
          }}
        >
          <span>04</span> Usage
        </button>
        <button
          className={`nav-item ${tab === "billing" ? "active" : ""}`}
          onClick={() => {
            setTab("billing");
            void loadBilling();
          }}
        >
          <span>05</span> Billing
        </button>
        <button
          className={`nav-item ${tab === "memory" ? "active" : ""}`}
          onClick={() => {
            setTab("memory");
            void loadMemory();
          }}
        >
          <span>06</span> Memory
        </button>
        <div className="sidebar-account">
          <div className="sidebar-account-label">SIGNED IN</div>
          <div className="sidebar-account-email" title={signedInEmail}>
            {signedInEmail || "Development session"}
          </div>
          {sessionToken && (
            <button className="sign-out-button" onClick={signOut}>
              SIGN OUT
            </button>
          )}
        </div>
        <div className="sidebar-bottom">
          <span className={`status-dot ${online ? "" : "offline"}`} />{" "}
          <span>{online ? "NEXUS SYSTEMS ONLINE" : "CONNECTING TO NEXUS"}</span>
        </div>
      </aside>

      <section className="nexus-main">
        <header className="nexus-topbar">
          <div className="topbar-context">
            BLACK NEXUS <span>/</span>{" "}
            {tab === "chat"
              ? "STUDIO"
              : tab === "agents"
                ? "AGENT TEAMS"
                : tab === "keys"
                  ? "DEVELOPER API"
                  : tab === "billing"
                    ? "BILLING"
                    : tab === "memory"
                      ? "MEMORY & TRAINING"
                      : "USAGE"}
          </div>
          <div className="topbar-model">
            <span className="status-dot" /> SELF-HOSTED INFRASTRUCTURE
          </div>
        </header>
        {error && (
          <div className="nexus-error" role="alert">
            {error}
          </div>
        )}

        {tab === "chat" && (
          <div
            className={`chat-workspace ${messages.length ? "has-messages" : ""}`}
          >
            {messages.length === 0 ? (
              <div className="welcome-block">
                <div className="welcome-mark">N.</div>
                <p className="eyebrow">YOUR INTELLIGENCE WORKSPACE</p>
                <h1>
                  Purpose meets
                  <br />
                  <span>intelligence.</span>
                </h1>
                <p className="welcome-copy">
                  Think, build and solve with self-hosted AI models and
                  autonomous agent teams.
                </p>
              </div>
            ) : (
              <div className="message-list">
                {messages.map((message, index) => (
                  <article className={`message ${message.role}`} key={index}>
                    <div className="message-role">
                      {message.role === "user" ? "YOU" : "NEXUS"}
                    </div>
                    <div className="message-content">{message.content}</div>
                  </article>
                ))}
                {busy && (
                  <div className="thinking-line">
                    <span /> NEXUS IS THINKING
                  </div>
                )}
              </div>
            )}
            <form className="composer" onSubmit={sendChat}>
              <textarea
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    e.currentTarget.form?.requestSubmit();
                  }
                }}
                placeholder="Ask anything. Build something. Solve a problem..."
                rows={3}
              />
              <div className="composer-footer">
                <label className="model-select-label">
                  MODEL{" "}
                  <select
                    value={model}
                    onChange={(e) => setModel(e.target.value)}
                  >
                    {models.map((item) => (
                      <option key={item.id} value={item.id}>
                        {item.id}
                      </option>
                    ))}
                  </select>
                </label>
                <button
                  className="send-button"
                  type="submit"
                  disabled={busy || !prompt.trim()}
                >
                  {busy ? "WORKING..." : "SEND"}
                </button>
              </div>
            </form>
            <p className="workspace-note">
              BLACK NEXUS models run on infrastructure we control. Responses may
              require verification.
            </p>
          </div>
        )}

        {tab === "agents" && (
          <div className="tool-page">
            <div className="tool-heading">
              <p className="eyebrow">NEXUS AGENTS / WAR ROOM</p>
              <h1>Think. Challenge. Deliver.</h1>
              <p>
                Every task passes through Plan, Draft, Critique and Final
                Synthesis. The Critic can return a weak draft for up to two
                revisions.
              </p>
            </div>
            <form className="agent-form" onSubmit={runTeam}>
              <label className="field-label" htmlFor="agent-task">
                YOUR TASK
              </label>
              <textarea
                id="agent-task"
                rows={6}
                value={task}
                onChange={(e) => setTask(e.target.value)}
                placeholder="Describe the outcome you want the agent team to deliver..."
              />
              <div className="agent-picker">
                <span className="field-label">WAR ROOM SEQUENCE</span>
                <div className="agent-options">
                  {AGENT_ROLES.map((name) => (
                    <span key={name} className="agent-option selected">
                      {name}
                    </span>
                  ))}
                </div>
              </div>
              <div className="agent-form-footer">
                <span>MODEL / {model || "Loading model..."}</span>
                <button
                  className="send-button"
                  type="submit"
                  disabled={busy || !task.trim()}
                >
                  {busy ? "RUNNING TEAM..." : "RUN AGENT TEAM"}
                </button>
              </div>
            </form>
            {agentResults.length > 0 && (
              <section className="agent-results">
                <p className="eyebrow">
                  COMPLETED RUN / {agentResults.length} AGENTS
                </p>
                {agentResults.map((result) => (
                  <article className="agent-result" key={result.agent}>
                    <div className="agent-result-title">
                      {result.agent.toUpperCase()} <span>COMPLETED</span>
                    </div>
                    <p>{result.output}</p>
                  </article>
                ))}
              </section>
            )}
            {agentRuns.length > 0 && (
              <section className="agent-results">
                <p className="eyebrow">
                  DURABLE RUN HISTORY / {agentRuns.length}
                </p>
                {agentRuns.map((run) => (
                  <article className="agent-result" key={run.id}>
                    <div className="agent-result-title">
                      {run.status.toUpperCase()}{" "}
                      <span>{run.revision_count} REVISIONS</span>
                    </div>
                    <p>{run.task}</p>
                    {run.final_output && (
                      <small>
                        {run.final_output.slice(0, 260)}
                        {run.final_output.length > 260 ? "…" : ""}
                      </small>
                    )}
                  </article>
                ))}
              </section>
            )}
          </div>
        )}

        {tab === "keys" && (
          <div className="tool-page">
            <div className="tool-heading">
              <p className="eyebrow">NEXUS API / ACCESS MANAGEMENT</p>
              <h1>Your API keys.</h1>
              <p>
                Create and revoke credentials for applications using BLACK NEXUS
                models and agents. A new key is displayed only once.
              </p>
            </div>
            <form className="key-create-form" onSubmit={createKey}>
              <label className="field-label" htmlFor="key-name">
                KEY NAME
              </label>
              <div className="key-create-row">
                <input
                  id="key-name"
                  value={keyName}
                  onChange={(e) => setKeyName(e.target.value)}
                  maxLength={100}
                />
                <button
                  className="send-button"
                  type="submit"
                  disabled={busy || !keyName.trim()}
                >
                  CREATE KEY
                </button>
              </div>
            </form>
            {newKey && (
              <div className="new-key-panel">
                <p className="eyebrow">
                  COPY THIS KEY NOW â€” IT WILL NOT BE SHOWN AGAIN
                </p>
                <code>{newKey}</code>
                <button
                  className="copy-key"
                  onClick={() => void navigator.clipboard.writeText(newKey)}
                >
                  COPY KEY
                </button>
              </div>
            )}
            <div className="key-list-heading">
              <span>YOUR CREDENTIALS</span>
              <button onClick={() => void loadKeys()}>REFRESH</button>
            </div>
            {keys.length === 0 ? (
              <p className="empty-keys">No API keys created yet.</p>
            ) : (
              keys.map((key) => (
                <div className="key-row" key={key.id}>
                  <div>
                    <strong>{key.name}</strong>
                    <small>
                      {key.key_prefix}â€¢â€¢â€¢â€¢â€¢â€¢â€¢â€¢â€¢â€¢â€¢â€¢ Â·
                      Created {new Date(key.created_at).toLocaleDateString()}
                    </small>
                  </div>
                  {key.revoked_at ? (
                    <span className="revoked-label">REVOKED</span>
                  ) : (
                    <button
                      className="revoke-button"
                      disabled={busy}
                      onClick={() => void revokeKey(key.id)}
                    >
                      REVOKE
                    </button>
                  )}
                </div>
              ))
            )}
          </div>
        )}
        {tab === "billing" && (
          <div className="tool-page">
            <div className="tool-heading">
              <p className="eyebrow">NEXUS BILLING / CREDITS</p>
              <h1>Account balance.</h1>
              <p>
                Manage prepaid inference credits and continue to secure Whop
                checkout.
              </p>
            </div>
            <section className="balance-panel">
              <span className="field-label">AVAILABLE CREDITS</span>
              <strong>{balance.toLocaleString()}</strong>
              <small>Credits are deducted from metered inference usage.</small>
            </section>
            <div className="key-list-heading">
              <span>ADD CREDITS</span>
              <button onClick={() => void loadBilling()}>REFRESH</button>
            </div>
            <div className="plans-grid">
              {plans.map((plan) => (
                <article className="plan-card" key={plan.id}>
                  <p className="eyebrow">{plan.id.toUpperCase()}</p>
                  <h2>{plan.name}</h2>
                  <strong>{plan.credits.toLocaleString()} credits</strong>
                  {plan.checkout_url ? (
                    <a
                      className="send-button plan-link"
                      href={plan.checkout_url}
                      target="_blank"
                      rel="noreferrer"
                    >
                      CONTINUE TO WHOP
                    </a>
                  ) : (
                    <span className="status-pill">CHECKOUT NOT CONFIGURED</span>
                  )}
                </article>
              ))}
            </div>
          </div>
        )}
        {tab === "usage" && (
          <div className="tool-page">
            <div className="tool-heading">
              <p className="eyebrow">NEXUS API / ACCOUNT METRICS</p>
              <h1>Usage & billing.</h1>
              <p>
                Track inference activity, token consumption and request duration
                across your tenant.
              </p>
            </div>
            {usage ? (
              <>
                <div className="usage-grid">
                  <article className="usage-card">
                    <span>TOTAL COST</span>
                    <strong className="whitespace-nowrap">
                      ${Number(usage.summary.total_cost_usd).toFixed(4)}
                    </strong>
                    <small>USD · metered inference</small>
                  </article>
                  <article className="usage-card">
                    <span>TOTAL TOKENS</span>
                    <strong>
                      {usage.summary.total_tokens.toLocaleString()}
                    </strong>
                    <small>Input + output</small>
                  </article>
                  <article className="usage-card">
                    <span>TOTAL RUNS</span>
                    <strong>
                      {usage.summary.request_count.toLocaleString()}
                    </strong>
                    <small>Completed requests</small>
                  </article>
                </div>
                <div className="key-list-heading">
                  <span>REQUEST HISTORY</span>
                  <button onClick={() => void loadUsage()}>REFRESH</button>
                </div>
                <div className="usage-table-wrap">
                  <table className="usage-table">
                    <thead>
                      <tr>
                        <th>TIME</th>
                        <th>TOTAL COST</th>
                        <th>INPUT TOKENS</th>
                        <th>OUTPUT TOKENS</th>
                        <th>TIMING</th>
                        <th>TYPE</th>
                        <th>STATUS</th>
                      </tr>
                    </thead>
                    <tbody>
                      {usage.recent.map((item) => (
                        <tr key={item.id}>
                          <td>{new Date(item.created_at).toLocaleString()}</td>
                          <td>${Number(item.total_cost_usd).toFixed(6)}</td>
                          <td>{item.input_tokens.toLocaleString()}</td>
                          <td>{item.output_tokens.toLocaleString()}</td>
                          <td>{item.duration_ms} ms</td>
                          <td>
                            {item.endpoint.includes("agents")
                              ? "AGENT RUN"
                              : "CHAT"}
                          </td>
                          <td>COMPLETED</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {usage.recent.length === 0 && (
                  <p className="empty-keys">
                    No inference requests recorded yet.
                  </p>
                )}
              </>
            ) : (
              <p className="empty-keys">Loading usage metrics?</p>
            )}
          </div>
        )}
        {tab === "memory" && (
          <div className="tool-page">
            <div className="tool-heading">
              <p className="eyebrow">NEXUS MEMORY / PERSONAL CONTEXT</p>
              <h1>What NEXUS remembers.</h1>
              <p>
                Manage persistent context used by future agent runs. Memories
                are private to your account and can be edited or deleted.
              </p>
            </div>
            <form className="memory-create-form" onSubmit={createMemory}>
              <label className="field-label" htmlFor="memory-content">
                ADD A MEMORY
              </label>
              <textarea
                id="memory-content"
                rows={3}
                value={memoryDraft}
                onChange={(e) => setMemoryDraft(e.target.value)}
                placeholder="Example: Prefer concise technical explanations and self-hosted tools."
              />
              <div className="memory-form-row">
                <select
                  value={memoryCategory}
                  onChange={(e) => setMemoryCategory(e.target.value)}
                >
                  <option value="preference">Preference</option>
                  <option value="project">Project</option>
                  <option value="rule">Rule</option>
                  <option value="workflow">Workflow</option>
                  <option value="correction">Correction</option>
                </select>
                <button
                  className="send-button"
                  type="submit"
                  disabled={busy || !memoryDraft.trim()}
                >
                  SAVE MEMORY
                </button>
              </div>
            </form>
            <div className="key-list-heading">
              <span>STORED MEMORY / {memoryItems.length}</span>
              <button onClick={() => void loadMemory()}>REFRESH</button>
            </div>
            {memoryItems.length === 0 ? (
              <p className="empty-keys">No saved memories yet.</p>
            ) : (
              <div className="memory-list">
                {memoryItems.map((item) => (
                  <article className="memory-item" key={item.id}>
                    <div className="memory-item-meta">
                      <span>{item.category.toUpperCase()}</span>
                      <small>
                        {item.updated_at
                          ? new Date(item.updated_at).toLocaleString()
                          : ""}
                      </small>
                    </div>
                    <textarea
                      value={item.content}
                      rows={3}
                      onChange={(e) =>
                        setMemoryItems((current) =>
                          current.map((entry) =>
                            entry.id === item.id
                              ? { ...entry, content: e.target.value }
                              : entry,
                          ),
                        )
                      }
                    />
                    <div className="memory-item-actions">
                      <select
                        value={item.category}
                        onChange={(e) =>
                          setMemoryItems((current) =>
                            current.map((entry) =>
                              entry.id === item.id
                                ? { ...entry, category: e.target.value }
                                : entry,
                            ),
                          )
                        }
                      >
                        <option value="preference">Preference</option>
                        <option value="project">Project</option>
                        <option value="rule">Rule</option>
                        <option value="workflow">Workflow</option>
                        <option value="correction">Correction</option>
                      </select>
                      <button
                        className="send-button"
                        onClick={() => void updateMemoryItem(item)}
                        disabled={busy}
                      >
                        SAVE CHANGES
                      </button>
                      <button
                        className="revoke-button"
                        onClick={() => void deleteMemoryItem(item.id)}
                        disabled={busy}
                      >
                        DELETE
                      </button>
                    </div>
                  </article>
                ))}
              </div>
            )}
            <section className="training-vault">
              <div className="key-list-heading">
                <span>TRAINING DATA VAULT</span>
                <span
                  className={
                    trainingOptIn ? "status-pill status-enabled" : "status-pill"
                  }
                >
                  {trainingOptIn ? "OPTED IN" : "DISABLED"}
                </span>
              </div>
              <label className="training-optin">
                <input
                  type="checkbox"
                  checked={trainingOptIn}
                  onChange={(e) => void changeTrainingOptIn(e.target.checked)}
                  disabled={busy}
                />
                <span>
                  <strong>
                    Allow BLACK NEXUS to store my explicit confirmations and
                    corrections for model training.
                  </strong>
                  <small>
                    Off by default. No examples are collected unless you enable
                    this setting. You can turn it off at any time.
                  </small>
                </span>
              </label>
              <form className="training-form" onSubmit={saveTrainingFeedback}>
                <label className="field-label" htmlFor="training-prompt">
                  PROMPT / USER INPUT
                </label>
                <textarea
                  id="training-prompt"
                  rows={2}
                  value={trainingPrompt}
                  onChange={(e) => setTrainingPrompt(e.target.value)}
                  placeholder="The original instruction or prompt..."
                />
                <label className="field-label" htmlFor="training-chosen">
                  CONFIRMED GOOD RESPONSE (SFT / DPO CHOSEN)
                </label>
                <textarea
                  id="training-chosen"
                  rows={3}
                  value={trainingChosen}
                  onChange={(e) => setTrainingChosen(e.target.value)}
                  placeholder="The response you approve..."
                />
                <label className="field-label" htmlFor="training-rejected">
                  OPTIONAL REJECTED RESPONSE (DPO)
                </label>
                <textarea
                  id="training-rejected"
                  rows={3}
                  value={trainingRejected}
                  onChange={(e) => setTrainingRejected(e.target.value)}
                  placeholder="A response you want the model to avoid..."
                />
                <button
                  className="send-button"
                  type="submit"
                  disabled={
                    busy ||
                    !trainingOptIn ||
                    !trainingPrompt.trim() ||
                    !trainingChosen.trim()
                  }
                >
                  SAVE TRAINING EXAMPLE
                </button>
              </form>
              <div className="key-list-heading">
                <span>SAVED EXAMPLES / {trainingExamples.length}</span>
                <button onClick={() => void exportTrainingData()}>
                  EXPORT JSONL
                </button>
              </div>
              {trainingExamples.slice(0, 8).map((example) => (
                <article className="training-example" key={example.id}>
                  <div className="training-example-head">
                    <span>
                      {example.kind.toUpperCase()} · {example.source}
                    </span>
                    <button
                      className="revoke-button"
                      onClick={() => void deleteTrainingExample(example.id)}
                      disabled={busy}
                    >
                      DELETE
                    </button>
                  </div>
                  <p>{example.prompt}</p>
                  <small>{example.chosen}</small>
                  {example.rejected && (
                    <small className="training-rejected">
                      REJECTED: {example.rejected}
                    </small>
                  )}
                </article>
              ))}
            </section>
          </div>
        )}
      </section>
    </main>
  );
}
