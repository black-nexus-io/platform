"use client";

import Image from "next/image";
import { generateOnDevice } from "../../lib/browser-edge-runtime";
import { ChangeEvent, FormEvent, useCallback, useEffect, useId, useRef, useState } from "react";

type ImageAttachment = { name: string; type: string; dataUrl: string };
type DocumentAttachment = { id: string; name: string };
type Message = {
  role: "user" | "assistant";
  content: string;
  images?: ImageAttachment[];
  files?: DocumentAttachment[];
  isError?: boolean;
};
type RecentSession = {
  id: string;
  title: string;
  kind: "chat" | "war_room";
  mode?: string;
  status?: string;
  created_at: string;
  updated_at: string;
  message_count?: number;
};
type Model = { id: string; object: string; owned_by: string };

function isModelFailure(content: string): boolean {
  return /I couldn.t generate a complete answer on this attempt|Generisanje nije uspelo/i.test(content.trim());
}
type ApiKey = {
  id: string;
  name: string;
  key_prefix: string;
  created_at: string;
  revoked_at: string | null;
};
type AgentResult = {
  agent: string;
  output: string;
  status?: string;
  verdict?: "PASS" | "REVISE" | null;
};

function buildAgentResult(phase: {
  phase: string;
  status: string;
  output: string;
}): AgentResult {
  const verdict = phase.output.match(
    /^\s*VERDICT:\s*(PASS|REVISE)\s*$/im,
  )?.[1] as "PASS" | "REVISE" | undefined;
  return {
    agent: phase.phase,
    status: phase.status,
    verdict: verdict ?? null,
    output: phase.output,
  };
}

function cleanAgentOutput(content: string): string {
  return content
    .split("\n")
    .filter((line) => !/^\s*\[TOOL:\s*SAFE CALCULATOR\]\s*$/i.test(line))
    .filter((line) => !/^\s*VERDICT:\s*(?:PASS|REVISE)\s*$/i.test(line))
    .filter((line) => !/^\s*\[INTERNAL REVIEW INSTRUCTION\b.*\]\s*$/i.test(line))
    .map((line) => line.replace(/^\s*PRECISE:\s*/i, ""))
    .join("\n")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
}

function modelProfile(modelId: string) {
  if (/pulse/i.test(modelId)) {
    return {
      name: "Pulse",
      short: "Speed, clarity & live tools",
      description: "Fast execution, clear answers and responsive use of live tools.",
    };
  }
  if (/vector/i.test(modelId)) {
    return {
      name: "Vector",
      short: "Deep analysis, code & reasoning",
      description: "Deeper analysis, code generation and complex multi-step reasoning.",
    };
  }
  if (/horizon/i.test(modelId)) {
    return {
      name: "Horizon",
      short: "Agent coordination & self-critique",
      description: "Coordinates multiple agents and applies rigorous self-critique before synthesis.",
    };
  }
  return { name: modelId, short: "General-purpose model", description: "General-purpose model." };
}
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

const PRODUCTION_MODE =
  process.env.NODE_ENV === "production" &&
  process.env.NEXT_PUBLIC_APP_ENV !== "development";
const API_BASE = PRODUCTION_MODE
  ? ""
  : process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8010";
const TENANT_ID =
  process.env.NEXT_PUBLIC_TENANT_ID ?? "00000000-0000-4000-8000-000000000001";
const USER_ID =
  process.env.NEXT_PUBLIC_DEV_USER_ID ?? "00000000-0000-4000-8000-000000000002";
const AGENT_ROLES = ["Architect", "Writer", "Critic", "Final Synthesis"];

function inferTaskReview(task: string) {
  const value = task.toLowerCase();
  if (/contract|agreement|law|legal|regulation|clause|ugovor|zakon|pravni|sud/.test(value))
    return "LEGAL REVIEW: identify the relevant jurisdiction and effective date, distinguish binding law from general information, flag ambiguous clauses and cite primary sources when available. Do not present this as a substitute for a qualified lawyer.";
  if (/medical|health|symptom|clinical|patient|medicine|medicina|zdrav|lek|terapij/.test(value))
    return "HEALTH REVIEW: prioritize safety and current evidence, state uncertainty, avoid unsupported diagnosis or treatment instructions, and identify when qualified clinical assessment is required.";
  if (/build|construction|architecture|engineering|electrical|structural|graÄ‘ev|arhitekt|instal|projekat|proraÄun/.test(value))
    return "ENGINEERING REVIEW: verify units, calculations, assumptions, applicable local standards, safety margins and inspection requirements. Flag work requiring licensed professional approval.";
  if (/budget|finance|tax|investment|account|price|cost|revenue|profit|finans|porez|raÄun|troÅ¡ak|zarad/.test(value))
    return "FINANCIAL REVIEW: show formulas and assumptions, currency and time period, distinguish verified figures from estimates, and flag tax, regulatory, liquidity and downside risks.";
  if (/lesson|research|study|scientific|paper|education|school|istraÅ¾iv|nauÄ|Å¡kola|uÄen/.test(value))
    return "RESEARCH AND LEARNING REVIEW: separate evidence from interpretation, check source quality and dates, explain the reasoning clearly, and never invent citations.";
  if (/customer|shop|retail|inventory|sales|restaurant|business|trgov|prodaj|radnj|kupac|zalihe|poslov/.test(value))
    return "BUSINESS OPERATIONS REVIEW: consider customer impact, workflow, capacity, inventory, unit economics, local requirements and measurable next steps.";
  if (/design|image|brand|creative|write|story|marketing|dizajn|tekst|brend|kreativ/.test(value))
    return "CREATIVE REVIEW: follow the brief and audience, preserve originality, check factual accuracy and usage rights, and make the deliverable practical to produce.";
  if (/code|software|api|database|network|security|program|kod|softver|mreÅ¾/.test(value))
    return "TECHNICAL REVIEW: check correctness, security, privacy, reliability, maintainability, tests and operating cost.";
  return "GENERAL REAL-WORLD REVIEW: infer the task's domain from the request and supplied materials. Use relevant professional standards, source quality, safety, feasibility, cost and time constraints. State assumptions, distinguish facts from estimates, and ask only for critical missing information.";
}

function MarkdownMessage({ content }: { content: string }) {
  const inline = (value: string) =>
    value.split(/(`[^`]+`|\*\*[^*]+\*\*|\*[^*]+\*)/g).map((part, index) => {
      if (part.startsWith("`") && part.endsWith("`"))
        return <code key={index}>{part.slice(1, -1)}</code>;
      if (part.startsWith("**") && part.endsWith("**"))
        return <strong key={index}>{part.slice(2, -2)}</strong>;
      if (part.startsWith("*") && part.endsWith("*"))
        return <em key={index}>{part.slice(1, -1)}</em>;
      return <span key={index}>{part}</span>;
    });
  const lines = content.split("\n");
  const blocks: Array<{ kind: string; value: string }> = [];
  let code = false;
  let codeText = "";
  for (const line of lines) {
    if (line.trimStart().startsWith("```")) {
      if (code) {
        blocks.push({ kind: "code", value: codeText });
        codeText = "";
      }
      code = !code;
    } else if (code) codeText += line + "\n";
    else if (/^#{1,6}\s/.test(line))
      blocks.push({ kind: "heading", value: line.replace(/^#{1,6}\s/, "") });
    else if (/^\s*[-*+]\s+/.test(line))
      blocks.push({ kind: "list", value: line.replace(/^\s*[-*+]\s+/, "") });
    else if (/^\s*\d+\.\s+/.test(line))
      blocks.push({ kind: "list", value: line.replace(/^\s*\d+\.\s+/, "") });
    else if (/^\[TOOL: [A-Z ]+\]$/.test(line.trim()))
      blocks.push({ kind: "tool", value: line.trim() });
    else if (line.trim()) blocks.push({ kind: "paragraph", value: line });
    else blocks.push({ kind: "space", value: "" });
  }
  if (codeText) blocks.push({ kind: "code", value: codeText });
  return (
    <div className="markdown-body">
      {blocks.map((block, index) =>
        block.kind === "code" ? (
          <pre className="markdown-code" key={index}>
            <code>{block.value}</code>
          </pre>
        ) : block.kind === "heading" ? (
          <h3 key={index}>{inline(block.value)}</h3>
        ) : block.kind === "list" ? (
          <div className="markdown-list-item" key={index}>
            â€¢ {inline(block.value)}
          </div>
        ) : block.kind === "tool" ? (
          <span className="nexus-tool-indicator" key={index}>
            {block.value}
          </span>
        ) : block.kind === "paragraph" ? (
          <p key={index}>{inline(block.value)}</p>
        ) : (
          <div className="markdown-space" key={index} />
        ),
      )}
    </div>
  );
}

function MermaidDiagram({ source }: { source: string }) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [renderError, setRenderError] = useState("");
  const instanceId = useId().replace(/:/g, "");
  useEffect(() => {
    let cancelled = false;
    async function renderDiagram() {
      try {
        const { default: mermaid } = await import("mermaid");
        mermaid.initialize({
          startOnLoad: false,
          securityLevel: "strict",
          theme: "base",
          themeVariables: {
            background: "#0b0b0b",
            primaryColor: "#171717",
            primaryTextColor: "#f5f5f5",
            primaryBorderColor: "#888888",
            lineColor: "#aaaaaa",
            secondaryColor: "#111111",
            tertiaryColor: "#111111",
            fontFamily: "Inter, Arial, sans-serif",
          },
          flowchart: { curve: "linear" },
        });
        const rendered = await mermaid.render("nexus-mermaid-" + instanceId, source);
        if (!cancelled && containerRef.current) {
          containerRef.current.innerHTML = rendered.svg;
          rendered.bindFunctions?.(containerRef.current);
          setRenderError("");
        }
      } catch (error) {
        if (!cancelled) setRenderError(error instanceof Error ? error.message : "Mermaid could not render this diagram.");
      }
    }
    void renderDiagram();
    return () => { cancelled = true; };
  }, [source, instanceId]);
  return (
    <div className="diagram-preview">
      <div className="mermaid-canvas" ref={containerRef} role="img" aria-label="Rendered Mermaid flowchart" />
      {renderError && <p className="mermaid-error">Diagram rendering failed: {renderError}</p>}
    </div>
  );
}

function ArtifactPreview({ content }: { content: string }) {
  const [artifactTab, setArtifactTab] = useState<"preview" | "raw">("preview");
  const fence = String.fromCharCode(96).repeat(3);
  const diagram = content.match(
    new RegExp(fence + "mermaid\\s*([\\s\\S]*?)" + fence, "i"),
  );
  const code = content.match(
    new RegExp(fence + "([a-zA-Z0-9_+-]*)\\s*([\\s\\S]*?)" + fence),
  );
  if (diagram) {
    const surroundingText = content.replace(diagram[0], "").trim();
    return (
      <div className="artifact-rendered">
        <div className="artifact-tabs" role="tablist" aria-label="Artifact view">
          <button type="button" role="tab" aria-selected={artifactTab === "preview"} className={artifactTab === "preview" ? "active" : ""} onClick={() => setArtifactTab("preview")}>DIAGRAM / PREVIEW</button>
          <button type="button" role="tab" aria-selected={artifactTab === "raw"} className={artifactTab === "raw" ? "active" : ""} onClick={() => setArtifactTab("raw")}>RAW CODE</button>
        </div>
        {artifactTab === "preview" ? (
          <MermaidDiagram source={diagram[1].trim()} />
        ) : (
          <pre className="artifact-content"><code>{diagram[1].trim()}</code></pre>
        )}
        {surroundingText && <div className="artifact-markdown"><MarkdownMessage content={surroundingText} /></div>}
      </div>
    );
  }
  if (code)
    return (
      <div className="artifact-code-preview">
        <div className="artifact-code-label">{code[1] || "CODE"} / PREVIEW</div>
        <pre className="artifact-content"><code>{code[2].trim()}</code></pre>
        {content.replace(code[0], "").trim() && <MarkdownMessage content={content.replace(code[0], "").trim()} />}
      </div>
    );
  return <div className="artifact-markdown"><MarkdownMessage content={content} /></div>;
}

function extractFinalAnswer(content: string): string {
  const answerMatch = content.match(/^### ANSWER\s*\n([\s\S]*)$/im);
  if (answerMatch) {
    return answerMatch[1].replace(/^### THOUGHT PROCESS\s*\n[\s\S]*$/im, "").trim();
  }
  return content.replace(/^### THOUGHT PROCESS\s*\n[\s\S]*?(?=^### ANSWER\s*$)/im, "").replace(/^### THOUGHT PROCESS\s*\n[\s\S]*$/im, "").trim();
}

function shouldOpenArtifact(content: string): boolean {
  if (/```(?:mermaid|[a-z0-9_+-]+)?\s*\n/i.test(content)) return true;
  const sections = content.match(/^#{1,3}\s+.+$/gm) ?? [];
  return content.length > 1200 && sections.length > 1;
}

function artifactReadyMessage(userText: string): string {
  if (/[\u0400-\u04ff]/.test(userText)) {
    return "Документ је спреман у десном панелу (Live Artifact).";
  }
  if (/[\u010d\u0107\u017e\u0161\u0111\u010c\u0106\u017d\u0160\u0110]/.test(userText) || /\b(šta|sta|sam|smo|su|kako|molim|uradi|napravi|objasni|želim|zelim|tačno|tacno|zašto|zasto|može|moze|dodaj|ukloni|sredi|testirao|testirala)\b/i.test(userText)) {
    return "Dokument je spreman u desnom panelu (Live Artifact).";
  }
  return "The document is ready in the right panel (Live Artifact).";
}

function AssistantMessage({ content }: { content: string }) {
  const marker = content.search(/^### THOUGHT PROCESS\s*$/im);
  if (marker < 0) return <MarkdownMessage content={content} />;
  const before = content.slice(0, marker).trim();
  const remainder = content
    .slice(marker)
    .replace(/^### THOUGHT PROCESS\s*\n/i, "");
  const answerIndex = remainder.search(/^### ANSWER\s*$/im);
  if (answerIndex < 0) return <MarkdownMessage content={content} />;
  const summary = remainder.slice(0, answerIndex).trim();
  const answer = remainder
    .slice(answerIndex)
    .replace(/^### ANSWER\s*\n/i, "")
    .replace(/\n### THOUGHT PROCESS\s*\n[\s\S]*$/i, "")
    .trim();
  return (
    <>
      {before && <MarkdownMessage content={before} />}
      <details className="reasoning-summary">
        <summary>THOUGHT PROCESS</summary>
        <MarkdownMessage content={summary} />
      </details>
      <MarkdownMessage content={answer} />
    </>
  );
}

export default function HomePage({ mode = "studio" }: { mode?: "studio" | "platform" }) {
  const [tab, setTab] = useState<
    "chat" | "agents" | "arena" | "keys" | "billing" | "docs" | "memory"
  >(mode === "platform" ? "keys" : "chat");
  const [docsLanguage, setDocsLanguage] = useState<"curl" | "javascript" | "python">("curl");
  const activeRequest = useRef<AbortController | null>(null);
  const messageEndRef = useRef<HTMLDivElement | null>(null);
  const [sessionToken, setSessionToken] = useState("");
  const [signedInEmail, setSignedInEmail] = useState("");
  const [authMode, setAuthMode] = useState<"login" | "register">("login");
  const [authEmail, setAuthEmail] = useState("");
  const [authPassword, setAuthPassword] = useState("");
  const [authName, setAuthName] = useState("");
  const [models, setModels] = useState<Model[]>([]);
  const [model, setModel] = useState("");
  const [quickMode, setQuickMode] = useState<
    "fast" | "deep" | "war-room" | "zero-trace"
  >("fast");
  const [artifact, setArtifact] = useState<{
    title: string;
    content: string;
    version: number;
  } | null>(null);
  const [artifactVersions, setArtifactVersions] = useState<
    Array<{ title: string; content: string; version: number }>
  >([]);
  const [artifactVersionIndex, setArtifactVersionIndex] = useState(0);
  const [memoryNotice, setMemoryNotice] = useState("");
  const [memoryUndoId, setMemoryUndoId] = useState("");
  const [messages, setMessages] = useState<Message[]>([]);
  const [attachments, setAttachments] = useState<ImageAttachment[]>([]);
  const [attachedDocuments, setAttachedDocuments] = useState<DocumentAttachment[]>([]);
  const [uploadingDocuments, setUploadingDocuments] = useState(false);
  const [streamPulse, setStreamPulse] = useState(0);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [prompt, setPrompt] = useState("");
  const [followUpInstruction, setFollowUpInstruction] = useState("");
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
  const [recentSessions, setRecentSessions] = useState<RecentSession[]>([]);
  const [memoryDraft, setMemoryDraft] = useState("");
  const [memoryCategory, setMemoryCategory] = useState("preference");
  const [trainingOptIn, setTrainingOptIn] = useState(false);
  const [trainingExamples, setTrainingExamples] = useState<TrainingExample[]>(
    [],
  );
  const [arenaPrompt, setArenaPrompt] = useState("");
  const [arenaBusy, setArenaBusy] = useState(false);
  const [arenaResults, setArenaResults] = useState<Array<{ model: string; content: string }>>([]);
  const [arenaWinner, setArenaWinner] = useState("");
  const [arenaSaved, setArenaSaved] = useState(false);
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
  const [authNotice, setAuthNotice] = useState("");

  const expireSession = useCallback(() => {
    window.localStorage.removeItem("nexus_session");
    window.localStorage.removeItem("nexus_user_email");
    setSessionToken("");
    setSignedInEmail("");
    setModels([]);
    setModel("");
    setMessages([]);
    setAgentResults([]);
    setRecentSessions([]);
    setMemoryItems([]);
    setKeys([]);
    setUsage(null);
    setBalance(0);
    setPlans([]);
    setActiveSessionId(null);
    setOnline(false);
    setBusy(false);
    setError("");
    setAuthMode("login");
    setAuthNotice("Your session has expired. Please sign in again.");
  }, []);

  const api = useCallback(async (path: string, init: RequestInit = {}) => {
    const headers = new Headers(init.headers);
    headers.set("Content-Type", "application/json");
    const storedToken =
      typeof window !== "undefined"
        ? window.localStorage.getItem("nexus_session")
        : null;
    if (PRODUCTION_MODE && storedToken)
      headers.set("Authorization", "Bearer " + storedToken);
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
    if (PRODUCTION_MODE && response.status === 401) expireSession();
    if (!response.ok)
      throw new Error(data?.detail ?? `Request failed (${response.status})`);
    return data;
  }, [expireSession]);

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

  async function purchasePlan(planId: string) {
    if (!window.localStorage.getItem("nexus_session")) {
      setError(
        "Sign in to your BLACK NEXUS account before purchasing credits.",
      );
      return;
    }
    setBusy(true);
    setError("");
    try {
      const checkout = await api("/api/v1/billing/checkout", {
        method: "POST",
        body: JSON.stringify({ plan_id: planId }),
      });
      const target = new URL(checkout.purchase_url);
      if (target.protocol !== "https:" || target.hostname !== "whop.com")
        throw new Error("Whop returned an invalid checkout URL");
      window.location.assign(target.toString());
    } catch (e) {
      setError(
        e instanceof Error ? e.message : "Unable to create Whop checkout",
      );
      setBusy(false);
    }
  }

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
    if (window.location.search.includes("register=1")) setAuthMode("register");
    const stored = window.localStorage.getItem("nexus_session") ?? "";
    setSessionToken(stored);
    setSignedInEmail(window.localStorage.getItem("nexus_user_email") ?? "");
    if (!PRODUCTION_MODE || stored) void loadModels();
  }, [loadModels]);

  useEffect(() => {
    if (!PRODUCTION_MODE || sessionToken) void loadMemory();
  }, [loadMemory, sessionToken]);

  const loadAgentRuns = useCallback(async () => {
    try {
      const runs = await api("/v1/agents/runs");
      setAgentRuns(runs);
    } catch (e) {
      setError(
        e instanceof Error ? e.message : "Unable to load agent run history",
      );
    }
  }, [api]);

  const loadRecentSessions = useCallback(async () => {
    try {
      const sessions = await api("/api/v1/sessions");
      setRecentSessions((sessions ?? []).slice(0, 12));
    } catch (e) {
      setError(
        e instanceof Error ? e.message : "Unable to load recent sessions",
      );
    }
  }, [api]);

  async function openRecentSession(sessionId: string) {
    setBusy(true);
    setError("");
    try {
      let session = await api(`/api/v1/sessions/${sessionId}`);
      if (session.kind === "war_room" && session.status === "running") {
        setTab("chat");
        setMessages([
          { role: "user", content: session.task },
          { role: "assistant", content: "War Room is running. Waiting for Final Synthesis..." },
        ]);
        const deadline = Date.now() + 10 * 60 * 1000;
        while (session.status === "running" && Date.now() < deadline) {
          await new Promise((resolve) => window.setTimeout(resolve, 1200));
          session = await api(`/api/v1/sessions/${sessionId}`);
          const phases = Array.isArray(session.phases) ? session.phases : [];
          setAgentResults(phases.map((phase: { phase: string; status: string; output: string }) => buildAgentResult(phase)));
        }
        if (session.status === "running") throw new Error("War Room is still processing. Reopen this session in a moment to view its final output.");
        if (session.status !== "completed" || !session.final_output) throw new Error("War Room did not produce a final synthesis.");
      }
      setTab("chat");
      setActiveSessionId(session.kind === "chat" ? session.id : null);
      if (session.kind === "chat") {
        setMessages(
          (session.messages ?? []).map(
            (message: { role: string; content: string; images?: ImageAttachment[] | null }) => ({
              role: message.role === "user" ? "user" : "assistant",
              content: message.content,
              ...(Array.isArray(message.images) && message.images.length ? { images: message.images } : {}),
            }),
          ),
        );
        setAgentResults([]);
      } else {
        const phases = Array.isArray(session.phases) ? session.phases : [];
        setMessages([
          { role: "user", content: session.task },
          {
            role: "assistant",
            content:
              session.final_output ??
              (session.status === "running"
                ? "War Room is still running. Reopen this session to receive its final synthesis."
                : "This War Room session did not produce a final output."),
          },
        ]);
        setAgentResults(
          phases.map(
            (phase: { phase: string; status: string; output: string }) =>
              buildAgentResult(phase),
          ),
        );
        if (
          session.final_output && shouldOpenArtifact(session.final_output)
        ) {
          saveArtifact("War Room deliverable", extractFinalAnswer(session.final_output));
        }
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unable to open session");
    } finally {
      setBusy(false);
    }
  }

  async function deleteRecentSession(sessionId: string) {
    setBusy(true);
    setError("");
    try {
      await api(`/api/v1/sessions/${sessionId}`, { method: "DELETE" });
      setRecentSessions((current) =>
        current.filter((session) => session.id !== sessionId),
      );
      if (activeSessionId === sessionId) {
        setActiveSessionId(null);
        setMessages([]);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unable to delete session");
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    void loadAgentRuns();
    void loadRecentSessions();
    if (sessionToken || !PRODUCTION_MODE) {
      void loadMemory();
      void loadBilling();
    }
  }, [
    loadAgentRuns,
    loadRecentSessions,
    loadMemory,
    loadBilling,
    sessionToken,
  ]);

  useEffect(() => {
    if (tab !== "agents") return;
    void loadAgentRuns();
  }, [tab, loadAgentRuns]);

  useEffect(() => {
    if (mode === "platform" && tab === "keys") void loadKeys();
  }, [mode, tab, loadKeys]);

  useEffect(() => {
    if (tab !== "billing") return;
    void loadUsage();
    const interval = window.setInterval(() => void loadUsage(), 15000);
    return () => window.clearInterval(interval);
  }, [tab, loadUsage]);

  useEffect(() => {
    messageEndRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages]);

  function saveArtifact(title: string, content: string) {
    setArtifactVersions((current) => {
      const next = [
        ...current,
        { title, content, version: current.length + 1 },
      ];
      setArtifactVersionIndex(next.length - 1);
      setArtifact(next[next.length - 1]);
      return next;
    });
  }

  async function runWarRoomStream(taskText: string, signal?: AbortSignal, extraInstructions = "", onFirstEvent?: () => void) {
    const headers = new Headers({ "Content-Type": "application/json" });
    const token = window.localStorage.getItem("nexus_session");
    if (PRODUCTION_MODE && token)
      headers.set("Authorization", `Bearer ${token}`);
    else if (!PRODUCTION_MODE) {
      headers.set("X-Tenant-ID", TENANT_ID);
      headers.set("X-Dev-User-ID", USER_ID);
    }
    const response = await fetch(`${API_BASE}/v1/agents/war-room/stream`, {
      method: "POST",
      headers,
      cache: "no-store",
      signal,
      body: JSON.stringify({
        task: taskText,
        instructions: [
          inferTaskReview(taskText),
          "Apply the review lens inferred from the task itself; do not assume the user's occupation, credentials or authority.",
          extraInstructions,
        ].filter(Boolean).join("\n\n"),
        model,
        max_revisions: 2,
      }),
    });
    if (PRODUCTION_MODE && response.status === 401) expireSession();
    if (!response.ok || !response.body) {
      const failure = await response.json().catch(() => null);
      throw new Error(
        failure?.detail ?? `War Room stream failed (${response.status})`,
      );
    }
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let finalResult: {
      id: string;
      status: string;
      final: string;
      phases: Array<{ phase: string; status: string; output: string }>;
      revision_count: number;
      usage?: {
        input_tokens: number;
        output_tokens: number;
        duration_ms: number;
      };
    } | null = null;
    let finalSynthesis: { phase: string; status: string; output: string } | null = null;
    let sessionId: string | null = null;
    let streamFailure: unknown = null;
    try {
      while (true) {
        const { value, done } = await reader.read();
        buffer += decoder.decode(value ?? new Uint8Array(), { stream: !done });
        const frames = buffer.split("\n\n");
        buffer = frames.pop() ?? "";
        for (const frame of frames) {
          const eventName = frame.match(/^event: (.+)$/m)?.[1];
          const dataLine = frame
            .split("\n")
            .find((line) => line.startsWith("data: "));
          if (!eventName || !dataLine) continue;
          onFirstEvent?.();
          const data = JSON.parse(dataLine.slice(6));
          if (eventName === "phase") {
            if (data.run_id) sessionId = String(data.run_id);
            if (/coordinator|final synthesis/i.test(String(data.phase ?? "")) && data.status === "completed") {
              finalSynthesis = { phase: "Final Synthesis", status: "completed", output: String(data.output ?? "") };
            }
            setAgentResults((current) => {
              const label = data.phase;
              const rest = current.filter(
                (item) => !item.agent.startsWith(data.phase),
              );
              return [
                ...rest,
                {
                  ...buildAgentResult({
                    phase: data.phase,
                    status: data.status,
                    output:
                      data.output ??
                      (data.status === "running" ? "Workingâ€¦" : ""),
                  }),
                  agent: label,
                },
              ];
            });
          } else if (eventName === "revision") {
            setAgentResults((current) =>
              current.map((item) =>
                item.agent.startsWith("Critic")
                  ? {
                      ...item,
                      agent: "Critique",
                      status: "revision requested (" + data.revision_count + ")",
                      verdict: "REVISE",
                      output: data.critic_feedback,
                    }
                  : item,
              ),
            );
          } else if (eventName === "complete") {
            finalResult = data;
            if (data.id) sessionId = String(data.id);
          } else if (eventName === "error") {
            throw new Error(data.detail ?? "War Room failed");
          }
        }
        if (done) {
          // Process a final SSE frame even if the server closes without a trailing blank line.
          if (buffer.trim()) {
            const eventName = buffer.match(/^event: (.+)$/m)?.[1];
            const dataLine = buffer.split("\n").find((line) => line.startsWith("data: "));
            if (eventName && dataLine) {
              const data = JSON.parse(dataLine.slice(6));
              if (data.run_id) sessionId = String(data.run_id);
              if (eventName === "complete") {
                finalResult = data;
                if (data.id) sessionId = String(data.id);
              }
              if (eventName === "phase" && /coordinator|final synthesis/i.test(String(data.phase ?? "")) && data.status === "completed") {
                finalSynthesis = { phase: "Final Synthesis", status: "completed", output: String(data.output ?? "") };
              }
            }
          }
          break;
        }
      }
    } catch (error) {
      if (signal?.aborted) throw error;
      streamFailure = error;
    }
    // Render's request stream can close while the durable run continues on the API.
    // Recover the authoritative result from the persisted session instead of failing the chat.
    if (!finalResult && sessionId) {
      const deadline = Date.now() + 10 * 60 * 1000;
      let session = await api(`/api/v1/sessions/${sessionId}`);
      while (session.status === "running" && Date.now() < deadline) {
        const phases = Array.isArray(session.phases) ? session.phases : [];
        setAgentResults(phases.map((phase: { phase: string; status: string; output: string }) => buildAgentResult(phase)));
        await new Promise((resolve) => window.setTimeout(resolve, 1500));
        session = await api(`/api/v1/sessions/${sessionId}`);
      }
      if (session.status === "completed" && String(session.final_output ?? "").trim()) {
        finalResult = {
          id: String(session.id),
          status: "completed",
          final: String(session.final_output),
          phases: Array.isArray(session.phases) ? session.phases : [],
          revision_count: Number(session.revision_count ?? 0),
        };
      } else if (session.status === "failed") {
        throw new Error("War Room run failed on the server. Review the saved phase history and retry.");
      } else if (session.status === "running") {
        throw new Error("War Room is still processing. Reopen this session to retrieve its final synthesis.");
      }
    }
    if (!finalResult && finalSynthesis?.output.trim()) {
      finalResult = { id: sessionId ?? "", status: "completed", final: finalSynthesis.output, phases: [finalSynthesis], revision_count: 0 };
    }
    if (!finalResult || !finalResult.final?.trim()) {
      if (streamFailure instanceof Error) throw streamFailure;
      throw new Error("War Room finished without a verified Final Synthesis. Please retry the review.");
    }
    return finalResult;
  }

  async function uploadFiles(files: File[]) {
    if (!files.length) return;
    const imageFiles = files.filter((item) =>
      ["image/png", "image/jpeg", "image/webp"].includes(item.type),
    ).slice(0, 4);
    const documentFiles = files.filter((item) =>
      /\.(pdf|docx|txt|md|py|sql|csv)$/i.test(item.name) && item.size <= 12 * 1024 * 1024,
    ).slice(0, 5);
    const hasInvalidFiles = imageFiles.some((item) => item.size > 8 * 1024 * 1024) ||
      imageFiles.length + documentFiles.length !== files.length;
    if (hasInvalidFiles) {
      setError("Attach up to four PNG/JPG/WEBP images (8 MB each) and five PDF/DOCX/TXT/MD/PY/SQL/CSV files (12 MB each).");
    } else {
      setError("");
    }
    const validImages = imageFiles.filter((item) => item.size <= 8 * 1024 * 1024);
    try {
      const imageItems = await Promise.all(validImages.map(async (imageFile) => {
        const bitmap = await createImageBitmap(imageFile);
        const scale = Math.min(1, 768 / Math.max(bitmap.width, bitmap.height));
        const canvas = document.createElement("canvas");
        canvas.width = Math.max(1, Math.round(bitmap.width * scale));
        canvas.height = Math.max(1, Math.round(bitmap.height * scale));
        const context = canvas.getContext("2d", { alpha: false });
        if (!context) {
          bitmap.close();
          throw new Error("Image optimization is unavailable in this browser.");
        }
        context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
        bitmap.close();
        const webp = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/webp", 0.78));
        const optimized = webp?.type === "image/webp"
          ? webp
          : await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.78));
        if (!optimized) throw new Error("Unable to optimize image.");
        const dataUrl = await new Promise<string>((resolve, reject) => {
          const reader = new FileReader();
          reader.onload = () => resolve(String(reader.result));
          reader.onerror = () => reject(new Error("Unable to read optimized image"));
          reader.readAsDataURL(optimized);
        });
        return { name: imageFile.name, type: optimized.type, dataUrl };
      }));
      if (imageItems.length) setAttachments((current) => [...current, ...imageItems].slice(0, 4));
      if (!documentFiles.length) return;
      setUploadingDocuments(true);
      const uploaded: DocumentAttachment[] = [];
      for (const documentFile of documentFiles) {
        const body = new FormData();
        body.append("file", documentFile);
        body.append("domain_slug", "everyday");
        body.append("jurisdiction", "");
        body.append("source_reference", "");
        body.append("license_attested", "false");
        const headers = new Headers();
        const token = window.localStorage.getItem("nexus_session");
        if (PRODUCTION_MODE && token) headers.set("Authorization", "Bearer " + token);
        else if (!PRODUCTION_MODE) {
          headers.set("X-Tenant-ID", TENANT_ID);
          headers.set("X-Dev-User-ID", USER_ID);
        }
        const response = await fetch(API_BASE + "/api/v1/knowledge/documents", {
          method: "POST", headers, body, cache: "no-store",
        });
        const data = await response.json().catch(() => null);
        if (PRODUCTION_MODE && response.status === 401) expireSession();
        if (!response.ok) throw new Error(data?.detail ?? "Document upload failed");
        uploaded.push({ id: String(data.id), name: documentFile.name });
      }
      setAttachedDocuments((current) => [...current, ...uploaded]);
    } catch (error) {
      setError(error instanceof Error ? error.message : "Attachment upload failed");
    } finally {
      setUploadingDocuments(false);
    }
  }

  function uploadDocuments(event: ChangeEvent<HTMLInputElement>) {
    const files = Array.from(event.target.files ?? []);
    event.target.value = "";
    void uploadFiles(files);
  }

  async function sendChat(event: FormEvent) {
    event.preventDefault();
    const selectedImages = attachments;
    const selectedDocuments = attachedDocuments;
    const baseText =
      prompt.trim() ||
      (selectedImages.length || selectedDocuments.length ? "Analyze the attached file(s)." : "");
    const text = selectedDocuments.length
      ? baseText + "\n\nAttached source documents: " + selectedDocuments.map((item) => item.name).join(", ") + ". Use these documents as primary context for this request."
      : baseText;
    const internalFollowUp = followUpInstruction;
    if (!text || busy) return;
    setFollowUpInstruction("");
    const next = [
      ...messages,
      {
        role: "user" as const,
        content: text,
        ...(selectedImages.length ? { images: selectedImages } : {}),
        ...(selectedDocuments.length ? { files: selectedDocuments } : {}),
      },
    ];
    setMessages(next);
    setPrompt("");
    setAttachments([]);
    setAttachedDocuments([]);
    setBusy(true);
    setError("");
    const controller = new AbortController();
    let activeController = controller;
    let firstTokenTimedOut = false;
    let firstTokenWatchdog: number | null = null;
    activeRequest.current = controller;
    try {
      if (quickMode === "war-room" && selectedImages.length === 0) {
        const result = await Promise.race([
          runWarRoomStream(text, controller.signal, internalFollowUp, () => {
            if (firstTokenWatchdog !== null) {
              window.clearTimeout(firstTokenWatchdog);
              firstTokenWatchdog = null;
            }
          }),
          new Promise<never>((_, reject) => {
            firstTokenWatchdog = window.setTimeout(() => {
              firstTokenTimedOut = true;
              controller.abort();
              reject(new Error("NEXUS runtime did not return a first response within 15 seconds."));
            }, 15_000);
          }),
        ]).finally(() => {
          if (firstTokenWatchdog !== null) {
            window.clearTimeout(firstTokenWatchdog);
            firstTokenWatchdog = null;
          }
        });
        const answer =
          result.final ?? "The agent team returned no final synthesis.";
        const hasArtifact = shouldOpenArtifact(answer);
        const visibleAnswer = hasArtifact
          ? artifactReadyMessage(text)
          : extractFinalAnswer(answer);
        setMessages([...next, { role: "assistant", content: visibleAnswer }]);
        setAgentResults(
          (result.phases ?? []).map(
            (phase: { phase: string; status: string; output: string }) =>
              buildAgentResult(phase),
          ),
        );
        await Promise.all([
          loadAgentRuns(),
          loadRecentSessions(),
          loadMemory(),
        ]);
        if (result.revision_count > 0 && trainingOptIn)
          setMemoryNotice(
            "Self-correction DPO pair saved to Training Data Vault",
          );
        if (hasArtifact) {
          saveArtifact("War Room deliverable", extractFinalAnswer(answer));
        }
        return;
      }
      const selectedModel = model ||
        (quickMode === "deep"
          ? (models.find((item) => /vector/i.test(item.id))?.id ?? "")
          : (models.find((item) => /pulse/i.test(item.id))?.id ?? ""));
      const headers = new Headers({ "Content-Type": "application/json" });
      const token = window.localStorage.getItem("nexus_session");
      if (PRODUCTION_MODE && token)
        headers.set("Authorization", `Bearer ${token}`);
      else if (!PRODUCTION_MODE) {
        headers.set("X-Tenant-ID", TENANT_ID);
        headers.set("X-Dev-User-ID", USER_ID);
      }
      if (quickMode === "zero-trace") headers.set("X-Nexus-Zero-Trace", "true");
      firstTokenWatchdog = window.setTimeout(() => {
        firstTokenTimedOut = true;
        controller.abort();
      }, 15_000);
      const response = await fetch(`${API_BASE}/v1/chat/completions`, {
        method: "POST",
        headers,
        cache: "no-store",
        signal: activeController.signal,
        body: JSON.stringify({
          model: selectedModel,
          session_id: activeSessionId,
          messages: [
            {
              role: "system",
              content: "UNIVERSAL TASK CONTEXT: Infer the relevant domain from the user's current request and attached source material, not from a stored occupation or user-selected profession. " + inferTaskReview(text) + " Adapt terminology, examples and verification criteria to the actual task. Do not assume the user holds a license or authorization for regulated work." + (selectedDocuments.length ? " The user has uploaded these private source documents: " + selectedDocuments.map((item) => item.name).join(", ") + ". Retrieve and analyze their indexed content; ground claims in the supplied files." : ""),
            },
            ...(internalFollowUp
              ? [{ role: "system", content: "FOLLOW-UP OUTPUT INSTRUCTION: " + internalFollowUp + " Follow the instruction while keeping the user's visible request natural and concise." }]
              : []),
            ...next.slice(-4).map((item, index, list) => {
            if (index === list.length - 1 && item.images?.length) {
              return {
                role: item.role,
                content: [
                  { type: "text", text: item.content },
                  ...item.images.map((image) => ({
                    type: "image_url",
                    image_url: { url: image.dataUrl, name: image.name, mime_type: image.type },
                  })),
                ],
              };
            }
            return { role: item.role, content: item.content };
            }),
          ],
          temperature: quickMode === "deep" ? 0.25 : 0.7,
          max_tokens:
            quickMode === "fast" ? 512 : quickMode === "deep" ? 1024 : 768,
          stream: true,
        }),
      });
      if (PRODUCTION_MODE && response.status === 401) expireSession();
      if (!response.ok) {
        const data = await response.json().catch(() => null);
        throw new Error(
          data?.detail ?? `Chat request failed (${response.status})`,
        );
      }
      if (!response.body)
        throw new Error("Streaming is unavailable in this browser");
      setMessages([...next, { role: "assistant", content: "" }]);
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let answer = "";
      let streamSessionId: string | null = null;
      let streamError = "";
      while (true) {
        const { value, done } = await reader.read();
        buffer += decoder.decode(value ?? new Uint8Array(), { stream: !done });
        const frames = buffer.split("\n\n");
        buffer = frames.pop() ?? "";
        for (const frame of frames) {
          const eventName = frame.match(/^event: (.+)$/m)?.[1];
          const dataLine = frame
            .split("\n")
            .find((line) => line.startsWith("data: "));
          if (!dataLine) continue;
          const raw = dataLine.slice(6);
          if (raw === "[DONE]") continue;
          let data: {
            session_id?: string;
            detail?: string;
            choices?: Array<{ delta?: { content?: string } }>;
          };
          try {
            data = JSON.parse(raw);
          } catch {
            continue;
          }
          if (eventName === "nexus") {
            if (typeof data.session_id === "string") {
              streamSessionId = data.session_id;
              setActiveSessionId(streamSessionId);
            }
            continue;
          }
          if (eventName === "error") {
            streamError = String(data.detail ?? "NEXUS streaming failed");
            continue;
          }
          const delta = data.choices?.[0]?.delta?.content;
          if (typeof delta === "string" && delta) {
            if (firstTokenWatchdog !== null) {
              window.clearTimeout(firstTokenWatchdog);
              firstTokenWatchdog = null;
            }
            answer += delta;
            setStreamPulse((value) => value + 1);
            setMessages([...next, { role: "assistant", content: answer }]);
          }
        }
        if (done) break;
      }
      if (firstTokenWatchdog !== null) {
        window.clearTimeout(firstTokenWatchdog);
        firstTokenWatchdog = null;
      }
      if (streamError) throw new Error(streamError);
      if (streamSessionId) setActiveSessionId(streamSessionId);
      if (!answer.trim())
        throw new Error("The model returned an empty response");
      const diagramRequested = /MANDATORY DIAGRAM OUTPUT/i.test(internalFollowUp);
      if (diagramRequested) {
        const diagramMatch = answer.match(/```mermaid\s*([\s\S]*?)```/i);
        const diagramSource = diagramMatch?.[1]?.trim() ?? "";
        const diagramLines = diagramSource.split(/\r?\n/).map((line) => line.trim()).filter(Boolean);
        const hasFlowchartHeader = /^flowchart\s+TD\b/i.test(diagramLines[0] ?? "");
        const hasDirectedEdge = diagramLines.some((line) => /(?:-->|-\.->|==>)/.test(line));
        let mermaidSyntaxValid = false;
        if (diagramMatch && hasFlowchartHeader && hasDirectedEdge) {
          try {
            const { default: mermaid } = await import("mermaid");
            mermaid.initialize({ startOnLoad: false, securityLevel: "strict", theme: "base" });
            await mermaid.parse(diagramSource);
            mermaidSyntaxValid = true;
          } catch {
            mermaidSyntaxValid = false;
          }
        }
        if (!mermaidSyntaxValid) {
          const verificationMessage = "The diagram could not be verified. No visual artifact was created. Please try Generate Diagram again.";
          setMessages([...next, { role: "assistant", content: verificationMessage }]);
          setError("Diagram verification failed: expected Mermaid-valid flowchart TD source with directed edges.");
          return;
        }
      }
      const opensArtifact = shouldOpenArtifact(answer);
      setMessages([...next, { role: "assistant", content: answer, ...(isModelFailure(answer) ? { isError: true } : {}) }]);
      if (opensArtifact) {
        const hasArtifact = shouldOpenArtifact(answer);
        const visibleAnswer = hasArtifact
          ? artifactReadyMessage(text)
          : extractFinalAnswer(answer);
        setMessages([...next, { role: "assistant", content: visibleAnswer, ...(isModelFailure(visibleAnswer) ? { isError: true } : {}) }]);
        saveArtifact(
          diagramRequested ? "Verified diagram" : answer.includes("```") ? "Code artifact" : "Generated document",
          extractFinalAnswer(answer),
        );
      }
      if (quickMode !== "zero-trace") {
        const preference = text.match(
          /\b(?:I prefer|please always|from now on|I usually|my preferred)\b[^.!?]{8,180}/i,
        );
        if (preference) {
          const saved = await api("/api/v1/memory", {
            method: "POST",
            body: JSON.stringify({
              content: preference[0].trim(),
              category: "preference",
            }),
          });
          setMemoryNotice("Memory updated");
          setMemoryUndoId(saved.id);
          window.setTimeout(() => setMemoryNotice(""), 8000);
          setMemoryItems((current) => [saved, ...current]);
        }
      }
      await loadRecentSessions();
    } catch (e) {
      if (firstTokenWatchdog !== null) {
        window.clearTimeout(firstTokenWatchdog);
        firstTokenWatchdog = null;
      }
      let failure = firstTokenTimedOut
        ? "NEXUS runtime did not return a first token within 15 seconds."
        : e instanceof Error && e.name === "AbortError" ? "Generation stopped." : (e instanceof Error ? e.message : "Chat request failed");
      const canUseBrowserFallback =
        (!controller.signal.aborted || firstTokenTimedOut) &&
        selectedImages.length === 0 &&
        selectedDocuments.length === 0 &&
        (firstTokenTimedOut || e instanceof TypeError || /runtime unavailable|gateway unavailable/i.test(failure) || failure.includes("(5"));
      if (canUseBrowserFallback) {
        try {
          activeController = firstTokenTimedOut ? new AbortController() : controller;
          activeRequest.current = activeController;
          setError("");
          setMemoryNotice("On-device fallback active - first use may download about 400 MB; server tools are paused until the runtime reconnects.");
          const previous = next.slice(-5).map((item) => ({
            role: item.role as "user" | "assistant",
            content: item.content,
          }));
          if (quickMode === "war-room") {
            const phases = [
              { name: "Plan", instruction: "PLAN: Break the user's request into a short, ordered plan. Identify uncertainty and missing facts." },
              { name: "Draft", instruction: "DRAFT: Produce a complete first answer following the plan. Do not invent facts, sources, or tool results." },
              { name: "Critique", instruction: "CRITIQUE: Identify errors, unsupported claims, omissions, and unclear reasoning in the draft. Give precise corrections." },
              { name: "Final Synthesis", instruction: "SYNTHESIS: Write the final answer using the plan, draft, and critique. Be accurate, state uncertainty, and do not claim external tools were used." },
            ];
            const outputs: string[] = [];
            const results: AgentResult[] = [];
            for (const phase of phases) {
              if (activeController.signal.aborted) throw new DOMException("Generation stopped", "AbortError");
              results.push({ agent: phase.name, status: "running", output: "Running locally in this browser..." });
              setAgentResults([...results]);
              const output = await generateOnDevice(
                [
                  { role: "system", content: "You are a stage in BLACK NEXUS's offline, on-device agent workflow. You have no network, external tools, private backend data, or verified live sources. Never pretend otherwise. " + phase.instruction },
                  { role: "user", content: "Original request:\n" + text + "\n\nPrevious stages:\n" + outputs.join("\n\n") },
                ],
                { maxNewTokens: phase.name === "Final Synthesis" ? 512 : 256, signal: activeController.signal },
              );
              outputs.push(phase.name + ":\n" + output);
              results[results.length - 1] = { agent: phase.name, status: "completed", output };
              setAgentResults([...results]);
            }
            setMessages([...next, { role: "assistant", content: outputs[outputs.length - 1].replace(/^Final Synthesis:\n/, "") }]);
          } else {
            const answer = await generateOnDevice(
              [
                { role: "system", content: "You are BLACK NEXUS running in a lightweight local browser fallback. You have no network, external tools, private backend data, or verified live sources. Answer clearly and accurately. State uncertainty; never fabricate current facts, citations, or actions." },
                ...previous,
              ],
              { maxNewTokens: quickMode === "deep" ? 512 : 384, signal: activeController.signal },
            );
            setMessages([...next, { role: "assistant", content: answer }]);
          }
          setError("");
          return;
        } catch (fallbackError) {
          failure += " - On-device fallback failed: " + (fallbackError instanceof Error ? fallbackError.message : "model unavailable");
        }
      }
      setError(failure);
      setMessages([...next, { role: "assistant", content: failure, isError: true }]);
    } finally {
      if (firstTokenWatchdog !== null) window.clearTimeout(firstTokenWatchdog);
      if (activeRequest.current === activeController) activeRequest.current = null;
      setBusy(false);
    }
  }

  function stopGeneration() {
    activeRequest.current?.abort();
    activeRequest.current = null;
    setBusy(false);
  }

  async function runArena(event: FormEvent) {
    event.preventDefault();
    if (!arenaPrompt.trim() || arenaBusy) return;
    const pulse = models.find((item) => /pulse/i.test(item.id))?.id;
    const vector = models.find((item) => /vector/i.test(item.id))?.id;
    if (!pulse || !vector) {
      setError("Pulse and Vector must both be available before comparing models.");
      return;
    }
    setArenaBusy(true);
    setArenaResults([]);
    setArenaWinner("");
    setArenaSaved(false);
    setError("");
    try {
      const context = "Infer the relevant domain from the request itself. " + inferTaskReview(arenaPrompt.trim()) + " Use an evidence-aware approach and state uncertainty; do not assume the user's occupation or credentials.";
      const request = (selectedModel: string) =>
        api("/v1/chat/completions", {
          method: "POST",
          body: JSON.stringify({
            model: selectedModel,
            messages: [
              { role: "system", content: context },
              { role: "user", content: arenaPrompt.trim() },
            ],
            temperature: 0.4,
            max_tokens: 512,
            stream: false,
          }),
        });
      // Run one local model at a time to avoid loading both model weights concurrently.
      const pulseResult = await request(pulse);
      const vectorResult = await request(vector);
      setArenaResults([
        { model: pulse, content: pulseResult.choices?.[0]?.message?.content ?? "No response returned." },
        { model: vector, content: vectorResult.choices?.[0]?.message?.content ?? "No response returned." },
      ]);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Model comparison failed");
    } finally {
      setArenaBusy(false);
    }
  }

  async function chooseArenaWinner(winnerModel: string) {
    const chosen = arenaResults.find((item) => item.model === winnerModel);
    const rejected = arenaResults.find((item) => item.model !== winnerModel);
    if (!chosen || !rejected) return;
    setArenaWinner(winnerModel);
    setArenaSaved(false);
    if (!trainingOptIn) {
      setMemoryNotice("Winner selected. Enable Training Data Vault opt-in to save this comparison.");
      return;
    }
    try {
      await api("/api/v1/memory/training-feedback", {
        method: "POST",
        body: JSON.stringify({
          prompt: arenaPrompt.trim(),
          chosen: chosen.content,
          rejected: rejected.content,
          source: "model_arena",
        }),
      });
      setArenaSaved(true);
      setMemoryNotice("Preference pair saved to Training Data Vault.");
      await loadMemory();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Arena preference could not be saved");
    }
  }

  async function runTeam(event: FormEvent) {
    event.preventDefault();
    if (!task.trim() || busy) return;
    setBusy(true);
    setError("");
    setAgentResults([]);
    try {
      const data = await runWarRoomStream(task);
      setAgentResults(
        (data.phases ?? []).map(
          (phase: { phase: string; status: string; output: string }) =>
            buildAgentResult(phase),
        ),
      );
      if (data.final && shouldOpenArtifact(data.final)) {
        saveArtifact("War Room deliverable", extractFinalAnswer(data.final));
      }
      await Promise.all([loadAgentRuns(), loadRecentSessions(), loadMemory()]);
      if (data.revision_count > 0 && trainingOptIn)
        setMemoryNotice(
          "Self-correction DPO pair saved to Training Data Vault",
        );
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

  async function saveAssistantFeedback(
    messageIndex: number,
    approved: boolean,
  ) {
    const answer = messages[messageIndex];
    const precedingUser = [...messages.slice(0, messageIndex)]
      .reverse()
      .find((item) => item.role === "user");
    if (!answer || answer.role !== "assistant" || !precedingUser) return;
    if (!trainingOptIn) {
      setError(
        "Enable Training Data Vault opt-in in Memory before saving feedback.",
      );
      return;
    }
    setBusy(true);
    setError("");
    try {
      await api("/api/v1/memory/training-feedback", {
        method: "POST",
        body: JSON.stringify({
          prompt: precedingUser.content,
          chosen: approved
            ? answer.content
            : "User did not approve this response.",
          rejected: approved ? null : answer.content,
          source: approved ? "chat_thumbs_up" : "chat_thumbs_down",
        }),
      });
      await loadMemory();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Feedback could not be saved");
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
      const headers: Record<string, string> =
        PRODUCTION_MODE && token
          ? { Authorization: `Bearer ${token}` }
          : !PRODUCTION_MODE
            ? { "X-Tenant-ID": TENANT_ID, "X-Dev-User-ID": USER_ID }
            : {};
      const response = await fetch(
        `${API_BASE}/api/v1/memory/training-export.jsonl`,
        { headers },
      );
      if (PRODUCTION_MODE && response.status === 401) expireSession();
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
      setAuthNotice("");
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
    setAuthNotice("");
  }

  if (PRODUCTION_MODE && !sessionToken) {
    return (
      <main className="auth-shell">
        <section className="auth-panel">
          <Image
            src="/black-nexus-logo.png"
            alt="BLACK NEXUS"
            width={600}
            height={183}
            priority
            unoptimized
          />
          <nav className="auth-product-switcher" aria-label="BLACK NEXUS products">
            <a href="/studio" aria-current={mode === "studio" ? "page" : undefined} className={mode === "studio" ? "active" : ""}>STUDIO</a>
            <a href="/platform" aria-current={mode === "platform" ? "page" : undefined} className={mode === "platform" ? "active" : ""}>PLATFORM</a>
          </nav>
          <p className="eyebrow">NEXUS IDENTITY</p>
          <h1>{authMode === "login" ? "Sign in." : "Create your account."}</h1>
          <p className="auth-copy">
            Access your private BLACK NEXUS workspace.
          </p>
          {authNotice && (
            <div className="auth-notice" role="status">
              {authNotice}
            </div>
          )}
          {error && !authNotice && (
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
    <main className={"nexus-shell " + (mode === "platform" ? "platform-shell" : "studio-shell")}>
      <aside className="nexus-sidebar">
        <a className="nexus-brand" href="/" aria-label="BLACK NEXUS home">
          <Image
            src="/black-nexus-logo.png"
            alt="BLACK NEXUS"
            width={600}
            height={183}
            priority
            unoptimized
          />
        </a>
        {mode === "studio" && <>
        <div className="sidebar-label">WORKSPACE</div>
        <button
          className={`nav-item ${tab === "chat" ? "active" : ""}`}
          onClick={() => {
            setTab("chat");
            setActiveSessionId(null);
            setMessages([]);
            setAgentResults([]);
            setQuickMode("fast");
            setModel(models.find((item) => /pulse/i.test(item.id))?.id ?? "Nexus 1 Pulse");
            setFollowUpInstruction("");
            setArtifact(null);
          }}
        >
          <span>01</span> New chat
        </button>
        <button
          className={`nav-item ${tab === "agents" ? "active" : ""}`}
          onClick={() => setTab("agents")}
        >
          <span>02</span> Agent teams
        </button>
        <button
          className={"nav-item " + (tab === "arena" ? "active" : "")}
          onClick={() => setTab("arena")}
        >
          <span>03</span> Model Arena
        </button>
        <button
          className={"nav-item " + (tab === "memory" ? "active" : "")}
          onClick={() => {
            setTab("memory");
            void loadMemory();
          }}
        >
          <span>04</span> Personal memory
        </button>
        <div className="recent-sessions">
          <div className="recent-sessions-heading">RECENT SESSIONS</div>
          {recentSessions.length === 0 ? (
            <p className="recent-sessions-empty">
              Your saved work will appear here.
            </p>
          ) : (
            recentSessions.map((session) => (
              <div className="recent-session-row" key={session.id}>
                <button
                  className="recent-session-item"
                  title={session.title}
                  onClick={() => void openRecentSession(session.id)}
                  disabled={busy}
                >
                  <span
                    className={`recent-session-dot ${session.kind === "chat" ? "complete" : ""}`}
                  />
                  <span className="recent-session-title">{session.title || "Untitled session"}</span>
                </button>
                <button
                  className="recent-session-delete"
                  type="button"
                  aria-label="Delete session"
                  title="Delete session"
                  onClick={() => void deleteRecentSession(session.id)}
                  disabled={busy}
                >
                  <svg viewBox="0 0 24 24" width="15" height="15" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" /></svg>
                </button>
              </div>
            ))
          )}
        </div>
        </>}
        {mode === "platform" && <>
        <div className="sidebar-label platform-label">PLATFORM</div>
        <button
          className={`nav-item ${tab === "keys" ? "active" : ""}`}
          onClick={() => {
            setTab("keys");
            void loadKeys();
          }}
        >
          <span>01</span> API keys
        </button>
        <button
          className={`nav-item ${tab === "billing" ? "active" : ""}`}
          onClick={() => {
            setTab("billing");
            void loadBilling();
            void loadUsage();
          }}
        >
          <span>02</span> Billing &amp; Usage
        </button>
        <button
          className={`nav-item ${tab === "docs" ? "active" : ""}`}
          onClick={() => setTab("docs")}
        >
          <span>03</span> SDK &amp; API Docs
        </button>
        </>}
        <div className="sidebar-account">
          <div className="sidebar-account-label">SIGNED IN</div>
          <div className="sidebar-account-email" title={signedInEmail}>
            {signedInEmail || "Local workspace"}
          </div>
          <div className="sidebar-account-plan">
            {balance.toLocaleString()} CREDITS AVAILABLE
          </div>
          {sessionToken && (
            <button className="sign-out-button" onClick={signOut}>
              SIGN OUT
            </button>
          )}
        </div>
        <div className="sidebar-bottom">
          <span className={`status-dot ${online ? "" : "offline"}`} />{" "}
          <span>{online ? "NEXUS SYSTEMS ONLINE" : "NEXUS SYSTEMS OFFLINE"}</span>
        </div>
      </aside>

      <section className="nexus-main">
        <header className="nexus-topbar">
          <div className="topbar-identity">
            <nav className="product-switcher" aria-label="BLACK NEXUS products">
              <a href="/studio" aria-current={mode === "studio" ? "page" : undefined} className={mode === "studio" ? "active" : ""}>STUDIO</a>
              <a href="/platform" aria-current={mode === "platform" ? "page" : undefined} className={mode === "platform" ? "active" : ""}>PLATFORM</a>
            </nav>
          </div>
          <div className="topbar-context">
            {mode === "platform" ? "NEXUS PLATFORM / " : "NEXUS STUDIO / "}
            {tab === "chat"
              ? "WORKSPACE"
              : tab === "agents"
                ? "WAR ROOM"
                : tab === "arena"
                  ? "MODEL ARENA"
                  : tab === "keys"
                    ? "DEVELOPER API"
                    : tab === "billing"
                      ? "BILLING & USAGE"
                      : tab === "docs"
                        ? "SDK & API DOCS"
                        : "PERSONAL MEMORY"}
          </div>
          <div className="topbar-model">
            <div
              className={
                "neural-pulse " +
                (busy ? "is-streaming" : "") +
                " pulse-phase-" +
                (streamPulse % 3)
              }
              aria-label={busy ? "Neural Pulse active" : "Neural Pulse idle"}
            >
              <span />
              <span />
              <span />
              <span />
              <span />
            </div>
            <span className="status-dot" /> SELF-HOSTED INFRASTRUCTURE
          </div>
        </header>
        {error && (
          <div className="nexus-error" role="alert">
            {error}
          </div>
        )}

        {mode === "studio" && tab === "chat" && (
          <div
            className={`chat-workspace ${messages.length ? "has-messages" : ""}`}
          >
            {messages.length === 0 ? (
              <>
              <div className="welcome-block">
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

              </>
            ) : (
              <div className="message-list">
                {messages.map((message, index) => (
                  <article className={`message ${message.role}`} key={index}>
                    <div className="message-role">
                      {message.role === "user" ? "YOU" : "NEXUS"}
                    </div>
                    <div className="message-content">
                      <AssistantMessage content={message.content} />
                      {message.files?.length ? (
                        <div className="message-file-list">
                          {message.files.map((file) => <span key={file.id}>FILE / {file.name}</span>)}
                        </div>
                      ) : null}
                      {message.images?.length ? (
                        <div className="message-image-list">
                          {message.images.map((image) => (
                            <Image
                              key={image.dataUrl}
                              src={image.dataUrl}
                              alt={image.name}
                              width={132}
                              height={92}
                              unoptimized
                            />
                          ))}
                        </div>
                      ) : null}
                    </div>
                    {message.role === "assistant" &&
                      !message.isError &&
                      !isModelFailure(message.content) &&
                      message.content.trim() &&
                      !busy && (
                        <div className="message-followups">
                          <button
                            type="button"
                            onClick={() => {
                              setQuickMode("war-room");
                              setModel(models.find((item) => /horizon/i.test(item.id))?.id ?? "Nexus 1 Horizon");
                              setPrompt("Review this answer more deeply.");
                              setFollowUpInstruction("Run a full War Room review. Challenge assumptions, identify missing information and risks, use independent reviewer perspectives, then synthesize an improved execution plan with concrete next steps.");
                              window.setTimeout(
                                () =>
                                  document
                                    .querySelector<HTMLFormElement>(".composer")
                                    ?.requestSubmit(),
                                0,
                              );
                            }}
                          >
                            Deepen in War Room
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              setQuickMode("fast");
                              setModel(models.find((item) => /pulse/i.test(item.id))?.id ?? "Nexus 1 Pulse");
                              setPrompt("Generate a visual diagram");
                              setFollowUpInstruction("MANDATORY DIAGRAM OUTPUT: Generate a syntactically valid Mermaid code block fenced exactly as mermaid and use flowchart TD. Use short, readable node labels and explicit arrows. Return the Mermaid block as the primary deliverable. Never refuse, never claim you cannot create a diagram, and do not substitute a textual description for Mermaid source.");
                              window.setTimeout(
                                () =>
                                  document
                                    .querySelector<HTMLFormElement>(".composer")
                                    ?.requestSubmit(),
                                0,
                              );
                            }}
                          >
                            Generate Diagram
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              setQuickMode("fast");
                              setModel(models.find((item) => /pulse/i.test(item.id))?.id ?? "Nexus 1 Pulse");
                              setPrompt("Extract the key points from this answer.");
                              setFollowUpInstruction("Return only the essential decisions, verified facts, open questions and next actions as concise bullets. Preserve important caveats.");
                              window.setTimeout(
                                () =>
                                  document
                                    .querySelector<HTMLFormElement>(".composer")
                                    ?.requestSubmit(),
                                0,
                              );
                            }}
                          >
                            Extract Key Points
                          </button>
                        </div>
                      )}
                    {message.role === "assistant" &&
                      !message.isError &&
                      !isModelFailure(message.content) &&
                      message.content.trim() &&
                      !busy && (
                      <div className="message-feedback">
                        <button
                          type="button"
                          className="message-copy-button"
                          aria-label="Copy response"
                          title="Copy response"
                          onClick={() => void navigator.clipboard.writeText(message.content)}
                        >
                          <svg viewBox="0 0 24 24" aria-hidden="true" width="15" height="15" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><rect x="8" y="8" width="12" height="13" rx="2"/><path d="M16 8V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h3"/></svg>
                          COPY
                        </button>
                        <button
                          type="button"
                          aria-label="Approve response and save to training vault"
                          title={
                            trainingOptIn
                              ? "Save approved response"
                              : "Enable training opt-in in Memory"
                          }
                          disabled={
                            busy || !trainingOptIn || quickMode === "zero-trace"
                          }
                          onClick={() =>
                            void saveAssistantFeedback(index, true)
                          }
                        >
                          <svg viewBox="0 0 24 24" aria-hidden="true" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d="M7 10v10H4a2 2 0 0 1-2-2v-6a2 2 0 0 1 2-2h3Z"/><path d="M7 10l4-7a2 2 0 0 1 2 2v4h5.2a2 2 0 0 1 2 2.4l-1.4 7A2 2 0 0 1 16.8 20H7"/></svg>
                        </button>
                        <button
                          type="button"
                          aria-label="Reject response and save feedback"
                          title={
                            trainingOptIn
                              ? "Save rejected response"
                              : "Enable training opt-in in Memory"
                          }
                          disabled={
                            busy || !trainingOptIn || quickMode === "zero-trace"
                          }
                          onClick={() =>
                            void saveAssistantFeedback(index, false)
                          }
                        >
                          <svg viewBox="0 0 24 24" aria-hidden="true" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d="M7 14V4H4a2 2 0 0 0-2 2v6a2 2 0 0 0 2 2h3Z"/><path d="M7 14l4 7a2 2 0 0 0 2-2v-4h5.2a2 2 0 0 0 2-2.4l-1.4-7A2 2 0 0 0 16.8 4H7"/></svg>
                        </button>
                      </div>
                    )}
                  </article>
                ))}
                {busy && (!messages.length || messages[messages.length - 1]?.role !== "assistant" || !messages[messages.length - 1]?.content.trim()) && (
                  <article className="message assistant thinking-message" aria-live="polite">
                    <div className="message-role thinking-role">
                      <span className="thinking-indicator">
                        <span className="thinking-brand">NEXUS</span>
                        <span className="thinking-node" aria-hidden="true" />
                        <span>Thinking</span>
                      </span>
                    </div>
                  </article>
                )}
                <div ref={messageEndRef} />
              </div>
            )}
            <form
              className={`composer ${messages.length ? "compact" : ""}`}
              onSubmit={sendChat}
              onDragOver={(event) => {
                if (Array.from(event.dataTransfer.types).includes("Files")) event.preventDefault();
              }}
              onDrop={(event) => {
                if (!event.dataTransfer.files.length) return;
                event.preventDefault();
                void uploadFiles(Array.from(event.dataTransfer.files));
              }}
            >
              <div
                className="quick-modes"
                role="group"
                aria-label="NEXUS operating mode"
              >
                <button
                  type="button"
                  className={
                    quickMode === "fast" ? "quick-mode active" : "quick-mode"
                  }
                  onClick={() => {
                    setQuickMode("fast");
                    setModel(
                      models.find((item) => /pulse/i.test(item.id))?.id ??
                        "Nexus 1 Pulse",
                    );
                  }}
                >
                  FAST
                </button>
                <button
                  type="button"
                  className={
                    quickMode === "deep" ? "quick-mode active" : "quick-mode"
                  }
                  onClick={() => {
                    setQuickMode("deep");
                    setModel(
                      models.find((item) => /vector/i.test(item.id))?.id ??
                        "Nexus 1 Vector",
                    );
                  }}
                >
                  DEEP
                </button>
                <button
                  type="button"
                  className={
                    quickMode === "war-room"
                      ? "quick-mode active"
                      : "quick-mode"
                  }
                  onClick={() => {
                    setQuickMode("war-room");
                    setModel(models.find((item) => /horizon/i.test(item.id))?.id ?? "Nexus 1 Horizon");
                  }}
                >
                  WAR ROOM
                </button>
                <button
                  type="button"
                  className={
                    quickMode === "zero-trace"
                      ? "quick-mode active"
                      : "quick-mode"
                  }
                  onClick={() => {
                    setQuickMode("zero-trace");
                    setModel(models.find((item) => /pulse/i.test(item.id))?.id ?? "Nexus 1 Pulse");
                  }}
                >
                  ZERO-TRACE
                </button>
              </div>
              {memoryNotice && (
                <div className="memory-notice">
                  {memoryNotice}
                  {memoryUndoId && (
                    <button
                      type="button"
                      onClick={() => {
                        void deleteMemoryItem(memoryUndoId);
                        setMemoryUndoId("");
                        setMemoryNotice("");
                      }}
                    >
                      UNDO
                    </button>
                  )}
                </div>
              )}
              <div className="composer-attachments">
                {attachedDocuments.map((file) => (
                  <span className="composer-file-chip" key={file.id}>{file.name}</span>
                ))}
                {attachments.map((image) => (
                  <div className="composer-attachment" key={image.dataUrl}>
                    <Image
                      src={image.dataUrl}
                      alt={image.name}
                      width={54}
                      height={42}
                      unoptimized
                    />
                    <button
                      type="button"
                      aria-label={"Remove " + image.name}
                      onClick={() =>
                        setAttachments((current) =>
                          current.filter((item) => item.dataUrl !== image.dataUrl),
                        )
                      }
                    >
                      {"\u00D7"}
                    </button>
                  </div>
                ))}
              </div>
              <div className="composer-input-row">
                <label className="composer-attach-icon" title="Add an image or file" aria-label="Add an image or file">
                  <svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true">
                    <path d="M12 5v14M5 12h14" />
                  </svg>
                  <input
                    type="file"
                    accept="image/png,image/jpeg,image/webp,.pdf,.docx,.txt,.md,.py,.sql,.csv"
                    multiple
                    disabled={uploadingDocuments || busy}
                    onChange={uploadDocuments}
                  />
                </label>
                <textarea
                  value={prompt}
                  onChange={(e) => setPrompt(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && !e.shiftKey) {
                      e.preventDefault();
                      e.currentTarget.form?.requestSubmit();
                    }
                  }}
                  placeholder="Ask anything..."
                  rows={1}
                />
                <label className="composer-model-select" aria-label="Select model">
                  <select value={model} onChange={(event) => {
                    const nextModel = event.target.value;
                    setModel(nextModel);
                    setQuickMode(/horizon/i.test(nextModel) ? "war-room" : /vector/i.test(nextModel) ? "deep" : "fast");
                  }}>
                    {models.map((item) => {
                      const profile = modelProfile(item.id);
                      return <option key={item.id} value={item.id}>{profile.name}</option>;
                    })}
                    {!models.some((item) => item.id === model) && model && <option value={model}>{model}</option>}
                  </select>
                </label>
                <div className="composer-footer-actions">
                  {busy ? (
                    <button className="stop-button" type="button" onClick={stopGeneration}>STOP</button>
                  ) : (
                    <button
                      className="send-button"
                      type="submit"
                      disabled={uploadingDocuments || (!prompt.trim() && attachments.length === 0 && attachedDocuments.length === 0)}
                    >
                      SEND
                    </button>
                  )}
                </div>
              </div>
              {messages.length === 0 && (
              <div className="quick-examples">
                <div className="quick-examples-heading">START WITH A TASK</div>
                <p className="quick-examples-subtitle">Examples across everyday work, documents, research, planning, writing and technology.</p>
                <div className="quick-examples-grid">
                  <button
                    type="button"
                    onClick={() => {
                      setPrompt(
                        "Review this document or contract. Summarize its key terms, obligations, risks, unclear clauses and points that need verification: [attach or describe the document].",
                      );
                      setQuickMode("fast");
                      setModel(
                        models.find((item) => /pulse/i.test(item.id))?.id ??
                          "Nexus 1 Pulse",
                      );
                    }}
                  >
                    <span>DOCUMENT REVIEW</span>
                    <strong>Analyze a document or contract</strong>
                    <span className="quick-task-arrow" aria-hidden="true">
                      â†—
                    </span>
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setPrompt(
                        "Summarize this research or set of sources. Separate established findings from interpretation, compare evidence quality and list open questions: [paste sources or attach files].",
                      );
                      setQuickMode("deep");
                      setModel(
                        models.find((item) => /vector/i.test(item.id))?.id ??
                          "Nexus 1 Vector",
                      );
                    }}
                  >
                    <span>RESEARCH</span>
                    <strong>Summarize research and evidence</strong>
                    <span className="quick-task-arrow" aria-hidden="true">
                      â†—
                    </span>
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setPrompt(
                        "Calculate and plan this real-world task. Show formulas, assumptions, costs, time estimates and a practical sequence of actions: [describe the situation and figures].",
                      );
                      setQuickMode("deep");
                      setModel(models.find((item) => /vector/i.test(item.id))?.id ?? "Nexus 1 Vector");
                    }}
                  >
                    <span>PLANNING</span>
                    <strong>Calculate costs and plan the work</strong>
                    <span className="quick-task-arrow" aria-hidden="true">
                      â†—
                    </span>
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setPrompt("Help me write or build this. Clarify the goal, produce a usable first version, and check it for quality: [describe what you need].");
                      setQuickMode("fast");
                      setModel(models.find((item) => /pulse/i.test(item.id))?.id ?? "Nexus 1 Pulse");
                    }}
                  >
                    <span>WRITING &amp; CODE</span>
                    <strong>Draft, edit or build something</strong>
                    <span className="quick-task-arrow" aria-hidden="true">â†—</span>
                  </button>
                </div>
                <div className="active-memory-indicator">
                  <span className="status-dot" /> {memoryItems.length} SAVED
                  CONTEXT{memoryItems.length === 1 ? "" : "S"} AVAILABLE TO
                  NEXUS
                </div>
              </div>
              )}

            </form>
            <p className="workspace-note">
              BLACK NEXUS models run on infrastructure we control. Responses may
              require verification.
            </p>
            {artifact && (
              <aside className="artifact-panel">
                <div className="artifact-header">
                  <div>
                    <p className="eyebrow">LIVE ARTIFACT</p>
                    <h2>{artifact.title}</h2>
                    <span>VERSION v{artifact.version}</span>
                    <div
                      className="artifact-version-list"
                      aria-label="Artifact versions"
                    >
                      {artifactVersions.map((version, index) => (
                        <button
                          key={version.version}
                          type="button"
                          className={
                            index === artifactVersionIndex ? "active" : ""
                          }
                          onClick={() => {
                            setArtifactVersionIndex(index);
                            setArtifact(version);
                          }}
                        >
                          v{version.version}
                        </button>
                      ))}
                    </div>
                    {artifactVersionIndex > 0 && (
                      <details className="artifact-evolution">
                        <summary>Compare with v{artifactVersionIndex}</summary>
                        <pre>
                          {artifactVersions[artifactVersionIndex - 1].content}
                        </pre>
                      </details>
                    )}
                  </div>
                  <button
                    type="button"
                    className="revoke-button"
                    onClick={() => setArtifact(null)}
                  >
                    CLOSE
                  </button>
                </div>
                <ArtifactPreview content={artifact.content} />
                <div className="artifact-actions">
                  <button
                    type="button"
                    className="copy-key"
                    onClick={() =>
                      void navigator.clipboard.writeText(artifact.content)
                    }
                  >
                    COPY
                  </button>
                  <button
                    type="button"
                    className="copy-key"
                    onClick={() => {
                      const blob = new Blob([artifact.content], {
                        type: "text/plain;charset=utf-8",
                      });
                      const url = URL.createObjectURL(blob);
                      const anchor = document.createElement("a");
                      anchor.href = url;
                      anchor.download = `black-nexus-artifact-v${artifact.version}.txt`;
                      anchor.click();
                      URL.revokeObjectURL(url);
                    }}
                  >
                    DOWNLOAD
                  </button>
                </div>
              </aside>
            )}
          </div>
        )}

        {mode === "studio" && tab === "arena" && (
          <div className="tool-page arena-page">
            <div className="tool-heading">
              <p className="eyebrow">NEXUS / MODEL ARENA</p>
              <h1>Three models. Distinct strengths.</h1>
              <p>See what each model is built to do. Compare Pulse and Vector on the same prompt, then select the stronger result. Preference pairs enter your private training vault only when Training Data Vault opt-in is enabled.</p>
              <div className="model-profile-grid">
                {["Nexus 1 Pulse", "Nexus 1 Vector", "Nexus 1 Horizon"].map((name) => {
                  const profile = modelProfile(name);
                  return (
                    <article className="model-profile-card" key={name}>
                      <span>{profile.name}</span>
                      <strong>{profile.short}</strong>
                      <p>{profile.description}</p>
                    </article>
                  );
                })}
              </div>
            </div>
            <form className="arena-form" onSubmit={runArena}>
              <label className="field-label" htmlFor="arena-prompt">COMPARISON PROMPT</label>
              <textarea id="arena-prompt" rows={4} value={arenaPrompt} onChange={(event) => setArenaPrompt(event.target.value)} placeholder="Ask both models the same question..." />
              <div className="arena-form-footer">
                <span>LIVE COMPARISON / PULSE vs VECTOR</span>
                <button className="send-button" type="submit" disabled={arenaBusy || !arenaPrompt.trim() || models.length < 2}>
                  {arenaBusy ? "RUNNING BOTH MODELS..." : "COMPARE MODELS"}
                </button>
              </div>
            </form>
            {arenaBusy && <div className="arena-running">PULSE AND VECTOR ARE GENERATING</div>}
            {arenaResults.length > 0 && (
              <div className="arena-results">
                {arenaResults.map((result) => (
                  <article className={"arena-result " + (arenaWinner === result.model ? "winner" : "")} key={result.model}>
                    <div className="arena-result-head">
                      <span>{result.model}</span>
                      <small>{arenaWinner === result.model ? "SELECTED" : "MODEL RESPONSE"}</small>
                    </div>
                    <div className="arena-result-content"><AssistantMessage content={result.content} /></div>
                    <button type="button" className="arena-select" onClick={() => void chooseArenaWinner(result.model)} disabled={Boolean(arenaWinner)}>
                      {arenaWinner === result.model ? (arenaSaved ? "SAVED TO TRAINING VAULT" : "SELECTED") : "SELECT THIS ANSWER"}
                    </button>
                  </article>
                ))}
              </div>
            )}
            <p className="arena-privacy-note">{trainingOptIn ? "Training opt-in is enabled. Selecting a winner saves a chosen/rejected preference pair." : "Training opt-in is off. You can compare and select answers without storing training data."}</p>
          </div>
        )}

        {mode === "studio" && tab === "agents" && (
          <div className="tool-page">
            <div className="tool-heading">
              <p className="eyebrow">NEXUS AGENTS / WAR ROOM</p>
              <h1>Think. Challenge. Deliver.</h1>
              <p>
                Every task passes through Plan, Draft, Critique and Final
                Synthesis. The Critic can return a weak draft for up to two
                revisions. Review criteria are inferred automatically from the task and its source material.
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
                <div
                  className="agent-node-graph"
                  aria-label="Agent workflow graph"
                >
                  {AGENT_ROLES.map((name, index) => {
                    const result = agentResults.find((item) =>
                      item.agent.startsWith(name),
                    );
                    const active = busy && !result;
                    return (
                      <div className="agent-node-wrap" key={name}>
                        <article
                          className={`agent-node ${result ? "complete" : active ? "running" : ""}`}
                        >
                          <span className="agent-node-index">0{index + 1}</span>
                          <strong>{name}</strong>
                          <small>
                            {result
                              ? "COMPLETED"
                              : active
                                ? "PROCESSING"
                                : "READY"}
                          </small>
                        </article>
                        {index < AGENT_ROLES.length - 1 && (
                          <span
                            className="agent-node-link"
                            aria-hidden="true"
                          />
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>
              <div className="agent-form-footer">
                <label className="agent-model-select" aria-label="Select agent team model">
                  <span>MODEL</span>
                  <select value={model} onChange={(event) => setModel(event.target.value)}>
                    {models.map((item) => (
                      <option key={item.id} value={item.id}>{modelProfile(item.id).name}</option>
                    ))}
                    {!models.some((item) => item.id === model) && model && <option value={model}>{model}</option>}
                  </select>
                </label>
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
                <div className="agent-results-heading">
                  <p className="eyebrow">
                    COMPLETED RUN / {agentResults.length} AGENTS
                  </p>
                  {agentResults.some((result) =>
                    /\[TOOL:\s*SAFE CALCULATOR\]/i.test(result.output),
                  ) && (
                    <span className="agent-tool-badge">
                      SAFE CALCULATOR USED
                    </span>
                  )}
                </div>
                {agentResults.map((result) => {
                  const phaseName = result.agent;
                  const isCritique = /^critic$/i.test(phaseName);
                  const isFinal = /coordinator|final synthesis/i.test(phaseName);
                  return (
                    <article className="agent-result" key={result.agent}>
                      <div className="agent-result-title">
                        <strong>{phaseName.toUpperCase()}</strong>
                        <div className="agent-result-badges">
                          <span>
                            {(result.status ?? "completed").toUpperCase()}
                          </span>
                          {isCritique && result.verdict && (
                            <span
                              className={
                                "agent-verdict " + result.verdict.toLowerCase()
                              }
                            >
                              {result.verdict}
                            </span>
                          )}
                        </div>
                      </div>
                      {isFinal ? (
                        <div className="agent-result-content">
                          <AssistantMessage
                            content={cleanAgentOutput(result.output)}
                          />
                        </div>
                      ) : (
                        <div className="agent-result-content">
                          <MarkdownMessage
                            content={cleanAgentOutput(result.output)}
                          />
                        </div>
                      )}
                    </article>
                  );
                })}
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
                    <p>{run.task.replace(/\s*\[INTERNAL REVIEW INSTRUCTION\b[\s\S]*?\]\s*/gi, " ").replace(/\s+/g, " ").trim()}</p>
                    {run.final_output && (
                      <small>
                        {run.final_output.slice(0, 260)}
                        {run.final_output.length > 260 ? "â€¦" : ""}
                      </small>
                    )}
                  </article>
                ))}
              </section>
            )}
          </div>
        )}

        {mode === "platform" && tab === "keys" && (
          <div className="tool-page">
            <div className="tool-heading">
              <p className="eyebrow">NEXUS API / ACCESS MANAGEMENT</p>
              <h1>Your API keys.</h1>
              <p>
                BLACK NEXUS Sovereign API Â· Standard SDK Drop-in. Create and
                revoke credentials for applications using BLACK NEXUS models and
                agents. Model inference runs on our self-hosted infrastructure,
                with no external AI provider dependency. A new key is displayed
                only once.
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
                  COPY THIS KEY NOW Ã¢â‚¬â€ IT WILL NOT BE SHOWN AGAIN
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
                      {key.key_prefix}Ã¢â‚¬Â¢Ã¢â‚¬Â¢Ã¢â‚¬Â¢Ã¢â‚¬Â¢Ã¢â‚¬Â¢Ã¢â‚¬Â¢Ã¢â‚¬Â¢Ã¢â‚¬Â¢Ã¢â‚¬Â¢Ã¢â‚¬Â¢Ã¢â‚¬Â¢Ã¢â‚¬Â¢ Ã‚Â·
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
        {mode === "platform" && tab === "billing" && (
          <div className="tool-page">
            <div className="tool-heading">
              <p className="eyebrow">NEXUS BILLING / CREDITS</p>
              <h1>Billing &amp; Usage.</h1>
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
                  <strong className="plan-price">
                    {plan.id.toLowerCase().includes("starter")
                      ? "$9"
                      : plan.id.toLowerCase().includes("pro")
                        ? "$29"
                        : "$99"}
                  </strong>
                  <span className="plan-credit-count">
                    {plan.credits.toLocaleString()} credits
                  </span>
                  <button
                    className="send-button plan-link"
                    type="button"
                    disabled={busy}
                    onClick={() => void purchasePlan(plan.id)}
                  >
                    {busy ? "PREPARING CHECKOUTâ€¦" : "CONTINUE TO WHOP"}
                  </button>
                </article>
              ))}
            </div>
          </div>
        )}
        {mode === "platform" && tab === "billing" && (
          <div className="tool-page billing-usage-metrics">
            <div className="tool-heading">
              <p className="eyebrow">NEXUS API / ACCOUNT METRICS</p>
              <p className="billing-section-label">ACCOUNT ACTIVITY</p>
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
                    <small>USD Â· metered inference</small>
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
        {mode === "platform" && tab === "docs" && (
          <div className="tool-page api-docs-page">
            <div className="tool-heading">
              <p className="eyebrow">NEXUS PLATFORM / DEVELOPER DOCUMENTATION</p>
              <h1>Build with BLACK NEXUS.</h1>
              <p>Use one API key to access self-hosted Nexus models and agent workflows. Your Studio and Platform balance are shared.</p>
            </div>
            <section className="api-docs-section">
              <span className="field-label">BASE URL</span>
              <code className="api-base-url">https://black-nexus-api.onrender.com</code>
              <p>Production API hosted on Render. Keep your API key on your server; never expose it in browser code or public repositories.</p>
            </section>
            <section className="api-docs-section">
              <h2>Authenticate a request</h2>
              <p>Send your key as a Bearer token. The model list endpoint returns the currently available model identifiers.</p>
              <pre className="api-docs-code"><code>GET https://black-nexus-api.onrender.com/v1/models{"\n"}Authorization: Bearer YOUR_API_KEY</code></pre>
            </section>
            <section className="api-docs-section">
              <div className="api-docs-heading-row">
                <div><h2>Chat completions</h2><p>Choose an SDK example and copy a working request template.</p></div>
                <div className="api-docs-language">
                  {(["curl", "javascript", "python"] as const).map((language) => (
                    <button key={language} type="button" className={docsLanguage === language ? "active" : ""} onClick={() => setDocsLanguage(language)}>{language.toUpperCase()}</button>
                  ))}
                </div>
              </div>
              <pre className="api-docs-code"><code>{docsLanguage === "curl"
                ? "curl https://black-nexus-api.onrender.com/v1/chat/completions \\\n  -H \"Authorization: Bearer YOUR_API_KEY\" \\\n  -H \"Content-Type: application/json\" \\\n  -d '{\"model\":\"Nexus 1 Pulse\",\"messages\":[{\"role\":\"user\",\"content\":\"Hello\"}]}'"
                : docsLanguage === "javascript"
                  ? "const response = await fetch(\"https://black-nexus-api.onrender.com/v1/chat/completions\", {\n  method: \"POST\",\n  headers: { Authorization: `Bearer ${process.env.NEXUS_API_KEY}`, \"Content-Type\": \"application/json\" },\n  body: JSON.stringify({ model: \"Nexus 1 Pulse\", messages: [{ role: \"user\", content: \"Hello\" }] })\n});\nconst result = await response.json();\nconsole.log(result);"
                  : "import os\nimport requests\n\nresponse = requests.post(\n    \"https://black-nexus-api.onrender.com/v1/chat/completions\",\n    headers={\"Authorization\": f\"Bearer {os.environ['NEXUS_API_KEY']}\", \"Content-Type\": \"application/json\"},\n    json={\"model\": \"Nexus 1 Pulse\", \"messages\": [{\"role\": \"user\", \"content\": \"Hello\"}]},\n    timeout=120,\n)\nresponse.raise_for_status()\nprint(response.json())"}</code></pre>
              <button className="copy-key" type="button" onClick={() => void navigator.clipboard.writeText(docsLanguage === "curl"
                ? "curl https://black-nexus-api.onrender.com/v1/chat/completions -H \"Authorization: Bearer YOUR_API_KEY\" -H \"Content-Type: application/json\" -d '{\"model\":\"Nexus 1 Pulse\",\"messages\":[{\"role\":\"user\",\"content\":\"Hello\"}]}'"
                : docsLanguage === "javascript"
                  ? "const response = await fetch(\"https://black-nexus-api.onrender.com/v1/chat/completions\", { method: \"POST\", headers: { Authorization: `Bearer ${process.env.NEXUS_API_KEY}`, \"Content-Type\": \"application/json\" }, body: JSON.stringify({ model: \"Nexus 1 Pulse\", messages: [{ role: \"user\", content: \"Hello\" }] }) }); const result = await response.json();"
                  : "import os, requests\nresponse = requests.post(\"https://black-nexus-api.onrender.com/v1/chat/completions\", headers={\"Authorization\": f\"Bearer {os.environ['NEXUS_API_KEY']}\"}, json={\"model\": \"Nexus 1 Pulse\", \"messages\": [{\"role\": \"user\", \"content\": \"Hello\"}]}, timeout=120)\nresponse.raise_for_status()\nprint(response.json())")}>COPY EXAMPLE</button>
            </section>
            <section className="api-docs-section">
              <h2>Core endpoints</h2>
              <div className="api-endpoint"><code>GET /v1/models</code><span>List available models.</span></div>
              <div className="api-endpoint"><code>POST /v1/chat/completions</code><span>Generate a response; supports streaming.</span></div>
              <div className="api-endpoint"><code>GET /v1/usage</code><span>Read token and request usage for your account.</span></div>
              <div className="api-endpoint"><code>POST /v1/agents/war-room/stream</code><span>Run a coordinated multi-agent workflow over server-sent events.</span></div>
            </section>
          </div>
        )}
        {mode === "studio" && tab === "memory" && (
          <div className="tool-page">
            <div className="tool-heading">
              <p className="eyebrow">NEXUS MEMORY / PERSONAL CONTEXT</p>
              <h1>What NEXUS remembers.</h1>
              <p>
                Manage persistent context used by future agent runs. Memories
                are private to your account and can be edited or deleted.
              </p>
            </div>
            <details className="memory-section" open>
              <summary>Stored Context &amp; Files</summary>
            <section className="memory-document-upload">
              <div>
                <span className="field-label">PRIVATE SOURCE FILES</span>
                <p>Attach reference documents to your private context. Files are not used for model training by default.</p>
              </div>
              <label className="upload-image-button upload-document-button">
                {uploadingDocuments ? "UPLOADING..." : "+ ATTACH FILES"}
                <input type="file" accept=".pdf,.docx,.txt,.md,.py,.sql,.csv" multiple disabled={uploadingDocuments || busy} onChange={(event) => void uploadDocuments(event)} />
              </label>
              {attachedDocuments.map((file) => <span className="composer-file-chip" key={file.id}>{file.name}</span>)}
            </section>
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
            </details>
            <details className="memory-section" open>
              <summary>Training Data Opt-In + Export JSONL</summary>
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
              <p className="vault-feedback-note">
                Training examples are collected from your in-chat feedback. Use
                the thumbs-up control below an answer to approve it. Nothing is
                stored while opt-in is disabled.
              </p>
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
                      {example.kind.toUpperCase()} Â· {example.source}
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
            </details>
          </div>
        )}
      </section>
    </main>
  );
}
