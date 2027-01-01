"use client";

import Image from "next/image";
import { FormEvent, useCallback, useEffect, useState } from "react";

type ImageAttachment = { name: string; type: string; dataUrl: string };
type Message = {
  role: "user" | "assistant";
  content: string;
  images?: ImageAttachment[];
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
    .map((line) => line.replace(/^\s*PRECISE:\s*/i, ""))
    .join("\n")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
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
type KnowledgeDocument = {
  id: string;
  title: string;
  filename: string;
  mime_type: string;
  byte_size: number;
  verified_for_training: boolean;
  domain_slug: string;
  jurisdiction: string;
  source_reference: string | null;
  license_attested: boolean;
  status: string;
  created_at: string | null;
};
type DomainPack = {
  slug: string;
  name: string;
  description: string;
  sources: Array<{ title: string; publisher: string; url: string; jurisdiction: string; verification_status: string }>;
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

const PROFESSION_OPTIONS = [
  "Pravo", "Medicina", "Građevina i arhitektura", "Finansije", "Obrazovanje",
  "Biznis i trgovina", "Kreativna industrija", "Inženjering", "Nauka",
  "Svakodnevni život", "AI entuzijasti", "Zanati", "Poljoprivreda",
  "Ugostiteljstvo", "Javna uprava", "Transport i logistika", "Bezbednost",
  "Mediji", "Nekretnine", "Sport i fitnes",
  "Advokat", "Sudija", "Tužilac", "Pravni savetnik", "Notar", "Paralegal",
  "Lekar opšte prakse", "Hirurg", "Medicinska sestra", "Farmaceut", "Stomatolog",
  "Fizioterapeut", "Psiholog", "Veterinar", "Medicinski istraživač",
  "Građevinski inženjer", "Arhitekta", "Geodeta", "Projektant", "Elektroinženjer",
  "Mašinski inženjer", "Vodoinstalater", "Električar", "Zidar", "Stolar",
  "Keramičar", "Bravar", "Automehaničar", "Tehničar",
  "Računovođa", "Finansijski analitičar", "Revizor", "Ekonomista", "Bankar",
  "Poreski savetnik", "Investicioni analitičar", "Preduzetnik",
  "Nastavnik", "Profesor", "Vaspitač", "Instruktor", "Istraživač", "Student",
  "Vlasnik radnje", "Prodavac", "Trgovac", "Menadžer prodaje", "Ugostitelj",
  "Kuvar", "Frizer", "Kozmetičar", "Zanatlija", "Poljoprivrednik",
  "Dizajner", "Grafički dizajner", "Fotograf", "Video montažer", "Pisac",
  "Novinar", "Muzičar", "Umetnik", "Marketing stručnjak", "Prevodilac",
  "Softverski inženjer", "Web developer", "DevOps inženjer", "Data scientist",
  "AI istraživač", "Cybersecurity analitičar", "Mrežni inženjer",
  "Naučnik", "Laboratorijski tehničar", "Ekolog", "Konsultant",
  "Roditelj", "Organizator domaćinstva", "Freelancer", "AI entuzijasta"
];

const PROFESSION_GUIDANCE = (profession: string) => {
  const value = profession.toLowerCase();
  if (/advokat|sudij|tužil|prav|notar/.test(value))
    return "LEGAL REVIEW: identify jurisdiction and date; distinguish law from general information; flag uncertainty and conflicts; cite primary legal sources; do not replace licensed legal counsel.";
  if (/lek|medic|hirurg|farmac|stomat|psiholog|fizioter|veterin/.test(value))
    return "HEALTHCARE REVIEW: prioritize patient safety, current clinical evidence, scope of practice, contraindications and escalation; do not diagnose or prescribe from incomplete information; identify where licensed clinical judgment is required.";
  if (/građev|arhitekt|geodet|projekt|inženjer|električar|vodoinstal|zidar|stolar|bravar/.test(value))
    return "ENGINEERING REVIEW: check applicable local codes, site conditions, units, structural and electrical safety, tolerances, maintainability and inspection requirements; flag calculations requiring a licensed engineer.";
  if (/račun|finans|ekonom|bank|reviz|porez|invest/.test(value))
    return "FINANCE REVIEW: state assumptions, currency, time horizon, tax and regulatory dependencies; distinguish estimates from verified figures; identify downside, liquidity and compliance risks.";
  if (/nastav|profesor|vaspit|instruktor|student/.test(value))
    return "EDUCATION REVIEW: align with learning objectives, learner level, evidence, accessibility and assessment; explain concepts clearly and avoid fabricated references.";
  if (/prodav|trgov|radnj|ugost|kuvar|frizer|kozmet|poljopriv|preduzet|menadžer/.test(value))
    return "OPERATIONS REVIEW: prioritize customer outcomes, practical workflow, stock or capacity, unit economics, local rules, service quality and measurable next steps.";
  if (/dizajn|fotograf|video|pisac|novinar|muz|umet|marketing|prevod/.test(value))
    return "CREATIVE REVIEW: assess audience, brief, originality, clarity, accessibility, factual accuracy, usage rights and production constraints.";
  if (/softver|developer|devops|data|ai |cyber|mrež|tehnič/.test(value))
    return "TECHNICAL REVIEW: assess correctness, security, privacy, reliability, maintainability, interoperability, testing and operational cost.";
  return "PRACTICAL REVIEW: use real-world context, safety, applicable local rules, feasibility, cost, time and clear next actions. State assumptions and ask for missing critical facts.";
};

function professionTasks(profession: string) {
  const value = profession.toLowerCase();
  if (/advokat|prav|sudij|notar/.test(value)) return ["Summarise a legal document and flag clauses to verify", "Prepare a jurisdiction-aware case research checklist", "Draft a client update in plain language"];
  if (/lek|medic|farmac|stomat|psiholog/.test(value)) return ["Summarise clinical literature and evidence limits", "Create a patient-safe appointment checklist", "Organise a non-identifying case note for review"];
  if (/građev|arhitekt|inženjer|električar|vodoinstal/.test(value)) return ["Review a project brief for risks and missing inputs", "Create a site inspection and safety checklist", "Compare materials, cost assumptions and trade-offs"];
  if (/račun|finans|ekonom|bank|porez/.test(value)) return ["Analyse a budget and show key assumptions", "Prepare a month-end reconciliation checklist", "Compare scenarios and downside risks"];
  if (/nastav|profesor|student|vaspit/.test(value)) return ["Build a lesson plan with measurable outcomes", "Explain a difficult concept at the right level", "Create a study plan and self-assessment"];
  if (/prodav|trgov|radnj|ugost|preduzet|menadžer/.test(value)) return ["Improve a customer journey for a small business", "Review pricing, margin and stock assumptions", "Create a simple daily operations checklist"];
  if (/dizajn|fotograf|video|pisac|novinar|umet|marketing/.test(value)) return ["Turn a brief into a production-ready creative plan", "Review content for audience fit and originality", "Create a realistic publishing workflow"];
  return ["Plan a real-world task from brief to delivery", "Review a decision for risks, costs and constraints", "Create a practical checklist for the next workday"];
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
            • {inline(block.value)}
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

function DiagramPreview({ source }: { source: string }) {
  const nodes = new Map<string, string>();
  const edges: Array<[string, string]> = [];
  for (const rawLine of source.split("\n")) {
    const line = rawLine.trim();
    if (!line || /^(flowchart|graph)\s/i.test(line) || line.startsWith("%%"))
      continue;
    const parts = line.split(/\s*-->\s*/);
    let previous = "";
    for (const part of parts) {
      const match = part.match(
        /^([A-Za-z0-9_]+)(?:\[([^\]]+)\]|\{([^}]+)\})?$/,
      );
      if (!match) continue;
      const id = match[1];
      nodes.set(id, (match[2] || match[3] || id).slice(0, 42));
      if (previous) edges.push([previous, id]);
      previous = id;
    }
  }
  const items = Array.from(nodes.entries());
  const width = Math.max(300, items.length * 220 + 40);
  return (
    <div className="diagram-preview">
      {items.length ? (
        <svg
          viewBox={"0 0 " + width + " 150"}
          role="img"
          aria-label="Generated flowchart"
        >
          <defs>
            <marker
              id="nexus-arrow"
              markerWidth="8"
              markerHeight="8"
              refX="6"
              refY="3"
              orient="auto"
            >
              <path d="M0,0 L0,6 L7,3 z" fill="#aaa" />
            </marker>
          </defs>
          {edges.map(([from, to], index) => {
            const a = items.findIndex(([id]) => id === from);
            const b = items.findIndex(([id]) => id === to);
            return (
              <line
                key={from + "-" + to + "-" + index}
                x1={a * 220 + 190}
                y1="72"
                x2={b * 220 + 30}
                y2="72"
                stroke="#777"
                strokeWidth="1.5"
                markerEnd="url(#nexus-arrow)"
              />
            );
          })}
          {items.map(([id, label], index) => (
            <g key={id}>
              <rect
                x={index * 220 + 20}
                y="40"
                width="170"
                height="64"
                rx="7"
                fill="#171717"
                stroke="#777"
              />
              <text
                x={index * 220 + 105}
                y="76"
                fill="#eee"
                fontSize="12"
                textAnchor="middle"
              >
                {label}
              </text>
            </g>
          ))}
        </svg>
      ) : (
        <p>
          Diagram source could not be parsed. Review the Mermaid code below.
        </p>
      )}
      <pre>{source}</pre>
    </div>
  );
}

function ArtifactPreview({ content }: { content: string }) {
  const fence = String.fromCharCode(96).repeat(3);
  const diagram = content.match(
    new RegExp(fence + "mermaid\\s*([\\s\\S]*?)" + fence, "i"),
  );
  const code = content.match(
    new RegExp(fence + "([a-zA-Z0-9_+-]*)\\s*([\\s\\S]*?)" + fence),
  );
  if (diagram) return <DiagramPreview source={diagram[1].trim()} />;
  if (code)
    return (
      <div className="artifact-code-preview">
        <div className="artifact-code-label">{code[1] || "CODE"} / PREVIEW</div>
        <pre className="artifact-content">
          <code>{code[2].trim()}</code>
        </pre>
        {content.replace(code[0], "").trim() && (
          <MarkdownMessage content={content.replace(code[0], "").trim()} />
        )}
      </div>
    );
  return <pre className="artifact-content">{content}</pre>;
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
  const answer = remainder.slice(answerIndex).replace(/^### ANSWER\s*\n/i, "");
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

export default function HomePage() {
  const [tab, setTab] = useState<
    "chat" | "agents" | "arena" | "keys" | "docs" | "billing" | "memory" | "knowledge"
  >("chat");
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
  const [profession, setProfession] = useState("");
  const [professionDraft, setProfessionDraft] = useState("");
  const [professionMemoryId, setProfessionMemoryId] = useState("");
  const [professionSaving, setProfessionSaving] = useState(false);
  const [arenaPrompt, setArenaPrompt] = useState("");
  const [arenaBusy, setArenaBusy] = useState(false);
  const [arenaResults, setArenaResults] = useState<Array<{ model: string; content: string }>>([]);
  const [arenaWinner, setArenaWinner] = useState("");
  const [arenaSaved, setArenaSaved] = useState(false);
  const [knowledgeDocuments, setKnowledgeDocuments] = useState<KnowledgeDocument[]>([]);
  const [domainPacks, setDomainPacks] = useState<DomainPack[]>([]);
  const [knowledgeFile, setKnowledgeFile] = useState<File | null>(null);
  const [knowledgeUploading, setKnowledgeUploading] = useState(false);
  const [knowledgeDomainSlug, setKnowledgeDomainSlug] = useState("everyday");
  const [knowledgeJurisdiction, setKnowledgeJurisdiction] = useState("");
  const [knowledgeSourceReference, setKnowledgeSourceReference] = useState("");
  const [knowledgeLicenseAttested, setKnowledgeLicenseAttested] = useState(false);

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
      const savedProfession = (items ?? []).find(
        (item: MemoryItem) => item.category === "profession",
      );
      const savedProfessionValue = savedProfession
        ? savedProfession.content.replace(/^Profession:\s*/i, "")
        : "";
      setProfession(savedProfessionValue);
      setProfessionDraft(savedProfessionValue);
      setProfessionMemoryId(savedProfession?.id ?? "");
      setTrainingOptIn(Boolean(preference.enabled));
      setTrainingExamples(dataset.examples ?? []);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unable to load memory");
    }
  }, [api]);

  const loadKnowledge = useCallback(async () => {
    try {
      const [documents, packs] = await Promise.all([
        api("/api/v1/knowledge/documents"),
        api("/api/v1/knowledge/domain-packs"),
      ]);
      setKnowledgeDocuments(documents ?? []);
      setDomainPacks(packs ?? []);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unable to load Knowledge Base");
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
      const session = await api(`/api/v1/sessions/${sessionId}`);
      setTab("chat");
      setActiveSessionId(session.kind === "chat" ? session.id : null);
      if (session.kind === "chat") {
        setMessages(
          (session.messages ?? []).map(
            (message: { role: string; content: string }) => ({
              role: message.role === "user" ? "user" : "assistant",
              content: message.content,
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
              "This War Room session has no final output yet.",
          },
        ]);
        setAgentResults(
          phases.map(
            (phase: { phase: string; status: string; output: string }) =>
              buildAgentResult(phase),
          ),
        );
        if (
          session.final_output &&
          (session.final_output.length > 900 ||
            session.final_output.includes("```"))
        ) {
          saveArtifact("War Room deliverable", session.final_output);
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
    if (tab !== "billing") return;
    void loadUsage();
    const interval = window.setInterval(() => void loadUsage(), 15000);
    return () => window.clearInterval(interval);
  }, [tab, loadUsage]);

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

  async function runWarRoomStream(taskText: string) {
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
      body: JSON.stringify({
        task: profession
          ? taskText + "\n\nPROFESSIONAL CONTEXT: The user's role is " + profession + ". " + PROFESSION_GUIDANCE(profession) + " Apply this review lens without inventing credentials or replacing licensed professional judgment."
          : taskText,
        model,
        max_revisions: 2,
      }),
    });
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
        const data = JSON.parse(dataLine.slice(6));
        if (eventName === "phase") {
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
                    (data.status === "running" ? "Working…" : ""),
                }),
                agent: label,
              },
            ];
          });
        } else if (eventName === "revision") {
          setAgentResults((current) =>
            current.map((item) =>
              item.agent.startsWith("Critique")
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
        } else if (eventName === "error") {
          throw new Error(data.detail ?? "War Room failed");
        }
      }
      if (done) break;
    }
    if (!finalResult)
      throw new Error("War Room stream ended without a completion event");
    return finalResult;
  }

  async function sendChat(event: FormEvent) {
    event.preventDefault();
    const selectedImages = attachments;
    const text =
      prompt.trim() ||
      (selectedImages.length ? "Analyze the attached image(s)." : "");
    const internalFollowUp = followUpInstruction;
    if (!text || busy) return;
    setFollowUpInstruction("");
    const next = [
      ...messages,
      {
        role: "user" as const,
        content: text,
        ...(selectedImages.length ? { images: selectedImages } : {}),
      },
    ];
    setMessages(next);
    setPrompt("");
    setAttachments([]);
    setBusy(true);
    setError("");
    try {
      if (quickMode === "war-room") {
        const warRoomTask = internalFollowUp
          ? text + "\n\n[INTERNAL REVIEW INSTRUCTION: " + internalFollowUp + "]"
          : text;
        const result = await runWarRoomStream(warRoomTask);
        const answer =
          result.final ?? "The agent team returned no final synthesis.";
        const reasoning = answer.match(
          /^### THOUGHT PROCESS\s*\n([\s\S]*?)\n### ANSWER\s*\n/i,
        );
        const visibleAnswer =
          answer.length > 900 || answer.includes("```")
            ? reasoning
              ? `### THOUGHT PROCESS\n${reasoning[1]}\n### ANSWER\nThe complete War Room deliverable is ready in Live Artifact.`
              : "Your War Room deliverable is ready in Live Artifact. Open the panel to review the full result and versions."
            : answer;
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
        if (answer.length > 900 || answer.includes("```")) {
          saveArtifact("War Room deliverable", answer);
        }
        return;
      }
      const selectedModel = selectedImages.length
        ? (models.find((item) => /vector/i.test(item.id))?.id ?? model)
        : model ||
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
      const response = await fetch(`${API_BASE}/v1/chat/completions`, {
        method: "POST",
        headers,
        cache: "no-store",
        body: JSON.stringify({
          model: selectedModel,
          session_id: activeSessionId,
          messages: [
            ...(profession
              ? [{
                  role: "system",
                  content: "PROFESSIONAL CONTEXT: The user's role is " + profession + ". " + PROFESSION_GUIDANCE(profession) + " Tailor terminology, examples, task suggestions and verification criteria to this role. Do not assume the user is licensed or authorized to perform regulated work.",
                }]
              : []),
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
                    image_url: { url: image.dataUrl },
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
            answer += delta;
            setStreamPulse((value) => value + 1);
            setMessages([...next, { role: "assistant", content: answer }]);
          }
        }
        if (done) break;
      }
      if (streamError) throw new Error(streamError);
      if (streamSessionId) setActiveSessionId(streamSessionId);
      if (!answer.trim())
        throw new Error("The model returned an empty response");
      const opensArtifact = answer.length > 900 || answer.includes("```");
      if (opensArtifact) {
        const reasoning = answer.match(
          /^### THOUGHT PROCESS\s*\n([\s\S]*?)\n### ANSWER\s*\n/i,
        );
        const visibleAnswer = reasoning
          ? `### THOUGHT PROCESS\n${reasoning[1]}\n### ANSWER\nThe complete deliverable is ready in Live Artifact.`
          : "Your deliverable is ready in Live Artifact. Open the panel to review the complete result.";
        setMessages([...next, { role: "assistant", content: visibleAnswer }]);
        saveArtifact(
          answer.includes("```") ? "Code artifact" : "Generated document",
          answer,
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
      setError(e instanceof Error ? e.message : "Chat request failed");
    } finally {
      setBusy(false);
    }
  }

  async function saveProfession() {
    const value = professionDraft.trim().slice(0, 120);
    if (!value || professionSaving) return;
    setProfessionSaving(true);
    setError("");
    try {
      const content = "Profession: " + value;
      const saved = professionMemoryId
        ? await api("/api/v1/memory/" + professionMemoryId, {
            method: "PATCH",
            body: JSON.stringify({ content, category: "profession" }),
          })
        : await api("/api/v1/memory", {
            method: "POST",
            body: JSON.stringify({ content, category: "profession" }),
          });
      setProfession(value);
      setProfessionDraft(value);
      setProfessionMemoryId(saved.id);
      setMemoryItems((current) => [
        saved,
        ...current.filter((item) => item.id !== saved.id && item.category !== "profession"),
      ]);
      setMemoryNotice("Profession saved to your private account memory.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Profession could not be saved");
    } finally {
      setProfessionSaving(false);
    }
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
      const context = profession
        ? "Professional context: " + profession + ". " + PROFESSION_GUIDANCE(profession)
        : "Use a practical, evidence-aware approach and state uncertainty.";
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
      if (
        data.final &&
        (data.final.length > 900 || data.final.includes("```"))
      ) {
        saveArtifact("War Room deliverable", data.final);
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

  async function uploadKnowledgeDocument(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!knowledgeFile) return;
    setKnowledgeUploading(true);
    setError("");
    try {
      const form = event.currentTarget;
      const body = new FormData();
      body.append("file", knowledgeFile);
      body.append("domain_slug", knowledgeDomainSlug);
      body.append("jurisdiction", knowledgeJurisdiction.trim());
      body.append("source_reference", knowledgeSourceReference.trim());
      body.append("license_attested", String(knowledgeLicenseAttested));
      const headers = new Headers();
      const storedToken = window.localStorage.getItem("nexus_session");
      if (PRODUCTION_MODE && storedToken) headers.set("Authorization", "Bearer " + storedToken);
      else if (!PRODUCTION_MODE) {
        headers.set("X-Tenant-ID", TENANT_ID);
        headers.set("X-Dev-User-ID", USER_ID);
      }
      const response = await fetch(API_BASE + "/api/v1/knowledge/documents", {
        method: "POST", headers, body, cache: "no-store",
      });
      const data = await response.json().catch(() => null);
      if (!response.ok) throw new Error(data?.detail ?? "Document upload failed");
      setKnowledgeFile(null);
      setKnowledgeJurisdiction("");
      setKnowledgeSourceReference("");
      setKnowledgeLicenseAttested(false);
      form.reset();
      await loadKnowledge();
      setMemoryNotice("Document indexed in your private Knowledge Base.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Document upload failed");
    } finally {
      setKnowledgeUploading(false);
    }
  }

  async function setKnowledgeTrainingApproval(document: KnowledgeDocument) {
    setBusy(true);
    setError("");
    try {
      await api("/api/v1/knowledge/documents/" + document.id + "/training-approval", {
        method: "PUT",
        body: JSON.stringify({ approved: !document.verified_for_training }),
      });
      await loadKnowledge();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Document approval failed");
    } finally {
      setBusy(false);
    }
  }

  async function deleteKnowledgeDocument(id: string) {
    setBusy(true);
    setError("");
    try {
      await api("/api/v1/knowledge/documents/" + id, { method: "DELETE" });
      await loadKnowledge();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Document deletion failed");
    } finally {
      setBusy(false);
    }
  }

  async function exportVerifiedTrainingData() {
    setError("");
    try {
      const headers = new Headers();
      const storedToken = window.localStorage.getItem("nexus_session");
      if (PRODUCTION_MODE && storedToken) headers.set("Authorization", "Bearer " + storedToken);
      else if (!PRODUCTION_MODE) {
        headers.set("X-Tenant-ID", TENANT_ID);
        headers.set("X-Dev-User-ID", USER_ID);
      }
      const response = await fetch(API_BASE + "/api/v1/knowledge/training-export.jsonl", {
        headers, cache: "no-store",
      });
      if (!response.ok) {
        const data = await response.json().catch(() => null);
        throw new Error(data?.detail ?? "Training export failed");
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = "black-nexus-verified-training.jsonl";
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Training export failed");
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
            src="/black-nexus-logo.png"
            alt="BLACK NEXUS"
            width={600}
            height={183}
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
            src="/black-nexus-logo.png"
            alt="BLACK NEXUS"
            width={600}
            height={183}
            priority
            unoptimized
          />
        </a>
        <div className="sidebar-label">WORKSPACE / EVERY PROFESSION</div>
        <button
          className={`nav-item ${tab === "chat" ? "active" : ""}`}
          onClick={() => {
            setTab("chat");
            setActiveSessionId(null);
            setMessages([]);
            setAgentResults([]);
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
        <button
          className={"nav-item " + (tab === "knowledge" ? "active" : "")}
          onClick={() => {
            setTab("knowledge");
            void loadKnowledge();
          }}
        >
          <span>05</span> Knowledge Base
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
                  <span>{session.title || "Untitled session"}</span>
                </button>
                <button
                  className="recent-session-delete"
                  type="button"
                  aria-label={`Delete ${session.title || "session"}`}
                  title="Delete session"
                  onClick={() => void deleteRecentSession(session.id)}
                  disabled={busy}
                >
                  ×
                </button>
              </div>
            ))
          )}
        </div>
        <div className="sidebar-label platform-label">DEVELOPER</div>
        <button
          className={`nav-item ${tab === "keys" ? "active" : ""}`}
          onClick={() => {
            setTab("keys");
            void loadKeys();
          }}
        >
          <span>06</span> API keys
        </button>
        <button
          className={`nav-item ${tab === "billing" ? "active" : ""}`}
          onClick={() => {
            setTab("billing");
            void loadBilling();
            void loadUsage();
          }}
        >
          <span>07</span> Billing &amp; Usage
        </button>
        <button
          className={"nav-item " + (tab === "docs" ? "active" : "")}
          onClick={() => setTab("docs")}
        >
          <span>08</span> API Docs
        </button>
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
                ? "WAR ROOM"
                : tab === "arena"
                  ? "MODEL ARENA"
                  : tab === "keys"
                    ? "DEVELOPER API"
                    : tab === "docs"
                      ? "SDK & API DOCS"
                      : tab === "knowledge"
                        ? "KNOWLEDGE BASE"
                        : tab === "billing"
                          ? "BILLING & USAGE"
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

        {tab === "chat" && (
          <div
            className={`chat-workspace ${messages.length ? "has-messages" : ""}`}
          >
            <section className="profession-strip" aria-label="Professional context">
              <div className="profession-strip-copy">
                <span className="eyebrow">UNIVERSAL PROFESSION &amp; ROLE ENGINE</span>
                <strong>{profession ? "Working context: " + profession : "Set your profession or role"}</strong>
                <small>Search an industry or role, or enter any exact occupation. Your choice is saved privately and tunes chat, task suggestions and War Room checks.</small>
              </div>
              <div className="profession-strip-controls">
                <input
                  list="nexus-profession-options"
                  value={professionDraft}
                  onChange={(event) => setProfessionDraft(event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key === "Enter") {
                      event.preventDefault();
                      void saveProfession();
                    }
                  }}
                  placeholder="e.g. Civil engineer, lawyer, shop owner..."
                  aria-label="Search or enter your profession"
                  maxLength={120}
                />
                <datalist id="nexus-profession-options">
                  {PROFESSION_OPTIONS.map((item) => <option key={item} value={item} />)}
                </datalist>
                <button type="button" onClick={() => void saveProfession()} disabled={professionSaving || !professionDraft.trim()}>
                  {professionSaving ? "SAVING..." : "SAVE ROLE"}
                </button>
              </div>
            </section>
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
              <div className="profession-task-suggestions">
                <span className="field-label">{profession ? "SUGGESTED FOR " + profession.toUpperCase() : "START WITH A REAL-WORLD TASK"}</span>
                {professionTasks(profession || "everyday life").map((suggestion) => (
                  <button key={suggestion} type="button" onClick={() => setPrompt(suggestion)}>
                    {suggestion}
                  </button>
                ))}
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
                      message.content.trim() &&
                      !busy && (
                        <div className="message-followups">
                          <button
                            type="button"
                            onClick={() => {
                              setQuickMode("war-room");
                              setPrompt("Please review the previous answer more deeply and give me a stronger, practical plan.");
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
                              setPrompt("Please turn the previous answer into a clear visual process diagram.");
                              setFollowUpInstruction("Return a valid Mermaid flowchart in a fenced mermaid code block. Use concise labeled nodes and directional connections; include a short explanation only if useful.");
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
                              setPrompt("Please extract the most important points from the previous answer.");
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
                      message.content.trim() &&
                      !busy && (
                      <div className="message-feedback">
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
                          👍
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
                          👎
                        </button>
                      </div>
                    )}
                  </article>
                ))}
                {busy && (
                  <div className="thinking-line">
                    <span /> NEXUS IS THINKING
                  </div>
                )}
              </div>
            )}
            <form className={`composer ${messages.length ? "compact" : ""}`} onSubmit={sendChat}>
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
                        model,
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
                        model,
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
                    setModel(models.find((item) => /vector/i.test(item.id))?.id ?? model);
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
                    setModel(models.find((item) => /pulse/i.test(item.id))?.id ?? model);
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
                <label className="upload-image-button">
                  + ADD IMAGE
                  <input
                    type="file"
                    accept="image/png,image/jpeg,image/webp"
                    multiple
                    onChange={(event) => {
                      const files = Array.from(event.target.files ?? []);
                      const valid = files
                        .filter(
                          (file) =>
                            ["image/png", "image/jpeg", "image/webp"].includes(
                              file.type,
                            ) && file.size <= 8 * 1024 * 1024,
                        )
                        .slice(0, 4);
                      if (valid.length !== files.length)
                        setError(
                          "Images must be PNG, JPG or WEBP and no larger than 8 MB each (maximum 4).",
                        );
                      void Promise.all(
                        valid.map(
                          (file) =>
                            new Promise<ImageAttachment>((resolve, reject) => {
                              const reader = new FileReader();
                              reader.onload = () =>
                                resolve({
                                  name: file.name,
                                  type: file.type,
                                  dataUrl: String(reader.result),
                                });
                              reader.onerror = () =>
                                reject(new Error("Unable to read image"));
                              reader.readAsDataURL(file);
                            }),
                        ),
                      )
                        .then((items) =>
                          setAttachments((current) =>
                            [...current, ...items].slice(0, 4),
                          ),
                        )
                        .catch(() =>
                          setError(
                            "Unable to read one of the selected images.",
                          ),
                        );
                      event.target.value = "";
                    }}
                  />
                </label>
                <label className="composer-model-select" aria-label="Select model">
                  <span>MODEL</span>
                  <select value={model} onChange={(event) => setModel(event.target.value)}>
                    {models.map((item) => <option key={item.id} value={item.id}>{item.id}</option>)}
                  </select>
                </label>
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
                          current.filter(
                            (item) => item.dataUrl !== image.dataUrl,
                          ),
                        )
                      }
                    >
                      ×
                    </button>
                  </div>
                ))}
              </div>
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
              {messages.length === 0 && (
              <div className="quick-examples">
                <div className="quick-examples-heading">START WITH A TASK</div>
                <div className="quick-examples-grid">
                  <button
                    type="button"
                    onClick={() => {
                      setPrompt(
                        "Summarize this idea into a clear, actionable one-page brief: [describe your idea].",
                      );
                      setQuickMode("fast");
                      setModel(
                        models.find((item) => /pulse/i.test(item.id))?.id ??
                          model,
                      );
                    }}
                  >
                    <span>FAST</span>
                    <strong>Turn an idea into a brief</strong>
                    <span className="quick-task-arrow" aria-hidden="true">
                      ↗
                    </span>
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setPrompt(
                        "Analyze this problem deeply. Compare possible approaches, assumptions, risks and recommend a practical solution: [describe the problem].",
                      );
                      setQuickMode("deep");
                      setModel(
                        models.find((item) => /vector/i.test(item.id))?.id ??
                          model,
                      );
                    }}
                  >
                    <span>DEEP REASONING</span>
                    <strong>Analyze a difficult problem</strong>
                    <span className="quick-task-arrow" aria-hidden="true">
                      ↗
                    </span>
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setPrompt(
                        "Create a complete execution plan for this objective, challenge it, revise weaknesses and deliver the final result: [describe the objective].",
                      );
                      setQuickMode("war-room");
                    }}
                  >
                    <span>WAR ROOM</span>
                    <strong>Build an execution plan</strong>
                    <span className="quick-task-arrow" aria-hidden="true">
                      ↗
                    </span>
                  </button>
                </div>
                <div className="active-memory-indicator">
                  <span className="status-dot" /> {memoryItems.length} SAVED
                  CONTEXT{memoryItems.length === 1 ? "" : "S"} AVAILABLE TO
                  NEXUS
                </div>
              </div>
              )}
              <div className="composer-footer">
                <button
                  className="send-button"
                  type="submit"
                  disabled={
                    busy || (!prompt.trim() && attachments.length === 0)
                  }
                >
                  {busy ? "WORKING..." : "SEND"}
                </button>
              </div>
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

        {tab === "arena" && (
          <div className="tool-page arena-page">
            <div className="tool-heading">
              <p className="eyebrow">NEXUS / MODEL ARENA</p>
              <h1>Two models. One question.</h1>
              <p>Run Pulse and Vector on the same prompt, compare their answers side by side, then select the stronger result. Preference pairs enter your private training vault only when Training Data Vault opt-in is enabled.</p>
            </div>
            <form className="arena-form" onSubmit={runArena}>
              <label className="field-label" htmlFor="arena-prompt">COMPARISON PROMPT</label>
              <textarea id="arena-prompt" rows={4} value={arenaPrompt} onChange={(event) => setArenaPrompt(event.target.value)} placeholder="Ask both models the same question..." />
              <div className="arena-form-footer">
                <span>MODEL EVALUATION / PULSE vs VECTOR</span>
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

        {tab === "agents" && (
          <div className="tool-page">
            <div className="tool-heading">
              <p className="eyebrow">NEXUS AGENTS / WAR ROOM</p>
              <h1>Think. Challenge. Deliver.</h1>
              <p>
                Every task passes through Plan, Draft, Critique and Final
                Synthesis. The Critic can return a weak draft for up to two
                revisions. {profession ? "The review lens is adapted for " + profession + "." : "Set a profession in Workspace to apply role-specific review criteria."}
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
                  const isCritique = /^critique$/i.test(phaseName);
                  const isFinal = /final synthesis/i.test(phaseName);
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
                BLACK NEXUS Sovereign API · Standard SDK Drop-in. Create and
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
        {tab === "docs" && (
          <div className="tool-page">
            <div className="tool-heading">
              <p className="eyebrow">DEVELOPER / INTEGRATION REFERENCE</p>
              <h1>Build on BLACK NEXUS.</h1>
              <p>Technical integration is kept separate from the universal professional workspace. Create an API key in Developer → API keys, then use the OpenAI-compatible endpoint.</p>
            </div>
            <section className="developer-doc-card">
              <span className="field-label">BASE URL</span>
              <code>https://black-nexus-api.onrender.com/v1</code>
              <span className="field-label">CHAT COMPLETIONS / CURL</span>
              <pre>{"curl https://black-nexus-api.onrender.com/v1/chat/completions \\\n  -H \"Authorization: Bearer nx_YOUR_KEY\" \\\n  -H \"Content-Type: application/json\" \\\n  -d '{\"model\":\"Nexus 1 Pulse\",\"messages\":[{\"role\":\"user\",\"content\":\"Hello\"}]}'"}</pre>
              <span className="field-label">PYTHON / OPENAI SDK</span>
              <pre>{"from openai import OpenAI\n\nclient = OpenAI(\n    base_url=\"https://black-nexus-api.onrender.com/v1\",\n    api_key=\"nx_YOUR_KEY\",\n)\n\nresponse = client.chat.completions.create(\n    model=\"Nexus 1 Pulse\",\n    messages=[{\"role\": \"user\", \"content\": \"Hello\"}],\n)\nprint(response.choices[0].message.content)"}</pre>
              <span className="field-label">AVAILABLE MODELS</span>
              <ul><li>Nexus 1 Pulse — fast execution</li><li>Nexus 1 Vector — deeper analysis and multimodal work</li><li>Nexus 1 Horizon — synthesis and orchestration</li></ul>
              <span className="field-label">CORE ENDPOINTS</span>
              <ul><li><code>GET /v1/models</code> — list available models</li><li><code>POST /v1/chat/completions</code> — chat and streaming completions</li><li><code>POST /v1/agents/war-room/stream</code> — multi-agent review</li></ul>
            </section>
          </div>
        )}

        {tab === "billing" && (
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
                    {busy ? "PREPARING CHECKOUT…" : "CONTINUE TO WHOP"}
                  </button>
                </article>
              ))}
            </div>
          </div>
        )}
        {tab === "billing" && (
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
        {tab === "knowledge" && (
          <div className="tool-page knowledge-page">
            <div className="tool-heading">
              <p className="eyebrow">NEXUS KNOWLEDGE / PRIVATE SOURCES</p>
              <h1>Your source library.</h1>
              <p>
                Upload your own manuals, scripts, laws and reference documents.
                Retrieved passages are isolated to your account and cited in model responses.
                Files up to 12 MB are supported: PDF, DOCX, TXT, MD, PY, SQL and CSV. Add the jurisdiction and source details so NEXUS can distinguish standards that vary by country.
              </p>
            </div>
            <form className="knowledge-upload-form" onSubmit={uploadKnowledgeDocument}>
              <label className="field-label" htmlFor="knowledge-file">ADD A PRIVATE SOURCE</label>
              <input
                id="knowledge-file"
                type="file"
                accept=".pdf,.docx,.txt,.md,.py,.sql,.csv"
                onChange={(event) => setKnowledgeFile(event.target.files?.[0] ?? null)}
              />
              <label className="field-label" htmlFor="knowledge-domain">INDUSTRY / DOMAIN PACK</label>
              <select id="knowledge-domain" value={knowledgeDomainSlug} onChange={(event) => setKnowledgeDomainSlug(event.target.value)}>
                {domainPacks.map((pack) => <option key={pack.slug} value={pack.slug}>{pack.name}</option>)}
              </select>
              <label className="field-label" htmlFor="knowledge-jurisdiction">JURISDICTION / COUNTRY</label>
              <input
                id="knowledge-jurisdiction"
                value={knowledgeJurisdiction}
                onChange={(event) => setKnowledgeJurisdiction(event.target.value)}
                placeholder="e.g. Montenegro, EU, United States, International"
                maxLength={120}
                required
              />
              <label className="field-label" htmlFor="knowledge-reference">SOURCE REFERENCE (OPTIONAL)</label>
              <input
                id="knowledge-reference"
                value={knowledgeSourceReference}
                onChange={(event) => setKnowledgeSourceReference(event.target.value)}
                placeholder="Official URL, document number, author or edition"
                maxLength={1000}
              />
              <label className="knowledge-license-attestation">
                <input type="checkbox" checked={knowledgeLicenseAttested} onChange={(event) => setKnowledgeLicenseAttested(event.target.checked)} />
                <span>I have the right to upload and process this document and have removed sensitive personal data.</span>
              </label>
              <button className="send-button" type="submit" disabled={!knowledgeFile || !knowledgeJurisdiction.trim() || !knowledgeLicenseAttested || knowledgeUploading}>
                {knowledgeUploading ? "INDEXING SOURCE..." : "UPLOAD & INDEX"}
              </button>
            </form>
            <div className="key-list-heading">
              <span>YOUR PRIVATE DOCUMENTS / {knowledgeDocuments.length}</span>
              <button onClick={() => void loadKnowledge()}>REFRESH</button>
            </div>
            {knowledgeDocuments.length === 0 ? (
              <p className="empty-keys">No source documents uploaded yet.</p>
            ) : (
              <div className="knowledge-document-list">
                {knowledgeDocuments.map((document) => (
                  <article className="knowledge-document" key={document.id}>
                    <div className="knowledge-document-main">
                      <strong>{document.title}</strong>
                      <small>{document.filename} · {(document.byte_size / 1024).toFixed(0)} KB · {document.status}</small>
                      <small>{document.domain_slug} · {document.jurisdiction}{document.source_reference ? " · " + document.source_reference : ""}</small>
                      <small>{document.verified_for_training ? "Verified for training" : "Private retrieval only — not approved for training"}</small>
                    </div>
                    <div className="knowledge-document-actions">
                      <button
                        className="send-button"
                        type="button"
                        onClick={() => void setKnowledgeTrainingApproval(document)}
                        disabled={busy || !trainingOptIn}
                        title={!trainingOptIn ? "Enable Training Data Vault opt-in first" : "Explicitly approve or revoke this source for training"}
                      >
                        {document.verified_for_training ? "REVOKE TRAINING" : "VERIFY FOR TRAINING"}
                      </button>
                      <button className="revoke-button" type="button" onClick={() => void deleteKnowledgeDocument(document.id)} disabled={busy}>
                        DELETE
                      </button>
                    </div>
                  </article>
                ))}
              </div>
            )}
            <div className="key-list-heading knowledge-pack-heading">
              <span>DOMAIN KNOWLEDGE PACKS / OFFICIAL SOURCE DIRECTORY</span>
              <span>{domainPacks.length} INDUSTRIES</span>
            </div>
            <p className="knowledge-disclaimer">
              These packs catalogue authoritative source portals; they are not full-text mirrors.
              Jurisdiction, edition, effective date and reuse rights must be checked before relying on or approving a document for training.
            </p>
            <div className="domain-pack-grid">
              {domainPacks.map((pack) => (
                <article className="domain-pack" key={pack.slug}>
                  <strong>{pack.name}</strong>
                  <p>{pack.description}</p>
                  <ul>
                    {pack.sources.map((source) => (
                      <li key={source.url}>
                        <a href={source.url} target="_blank" rel="noreferrer">{source.title}</a>
                        <small>{source.publisher} · {source.jurisdiction}</small>
                      </li>
                    ))}
                  </ul>
                </article>
              ))}
            </div>
            <section className="training-vault knowledge-training-export">
              <div className="key-list-heading">
                <span>FINE-TUNING DATASET EXPORT</span>
                <button onClick={() => void exportVerifiedTrainingData()} disabled={!trainingOptIn}>
                  EXPORT VERIFIED JSONL
                </button>
              </div>
              <p className="knowledge-disclaimer">
                Export is available only with Training Data Vault opt-in. It combines explicitly opted-in
                War Room/Arena preference pairs with documents you have individually verified for training.
              </p>
            </section>
          </div>
        )}
      </section>
    </main>
  );
}
