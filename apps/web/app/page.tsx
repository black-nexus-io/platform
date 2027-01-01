"use client";

import Image from "next/image";
import { useState } from "react";

const plans = [
  {
    name: "Starter",
    price: "$9",
    credits: "100K",
    href: "https://whop.com/checkout/plan_1RQ2S28Qdqq5c",
    detail: "For individual builders",
  },
  {
    name: "Pro",
    price: "$29",
    credits: "1M",
    href: "https://whop.com/checkout/plan_C5cqr2qRIbeQM",
    detail: "For serious workloads",
    featured: true,
  },
  {
    name: "Business",
    price: "$99",
    credits: "5M",
    href: "https://whop.com/checkout/plan_PxyUFh0CEpIAW",
    detail: "For teams and products",
  },
];

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ??
  "https://black-nexus-api.onrender.com";

const professionShowcases = [
  { name: "Medicine", role: "Clinicians and care teams", task: "Summarise current evidence for a clinical question and prepare a patient-safe checklist.", review: "Evidence quality · patient safety · contraindications · escalation" },
  { name: "Law", role: "Lawyers and legal professionals", task: "Review a contract clause, identify ambiguities and prepare jurisdiction-specific research questions.", review: "Jurisdiction · primary sources · dates · legal uncertainty" },
  { name: "Construction", role: "Engineers, architects and trades", task: "Review a project brief, surface missing site information and create an inspection checklist.", review: "Local codes · units · structural safety · tolerances" },
  { name: "Finance", role: "Accountants and finance teams", task: "Compare budget scenarios, show assumptions and identify cash-flow risks.", review: "Reconciliation · tax dependencies · liquidity · downside" },
  { name: "Education", role: "Teachers, professors and students", task: "Build a lesson or study plan with clear learning outcomes and assessment.", review: "Learning objectives · evidence · accessibility · assessment" },
  { name: "Trade & Retail", role: "Shop owners and sales teams", task: "Improve repeat-customer workflow and review pricing, stock and margins.", review: "Customer outcomes · inventory · unit economics · local rules" },
  { name: "Crafts", role: "Independent trades and service workers", task: "Turn a customer request into a materials list, quote structure and delivery checklist.", review: "Measurements · materials · safety · workmanship" },
  { name: "Creative", role: "Artists, designers and media", task: "Turn a creative brief into a production plan matched to a specific audience.", review: "Originality · audience · factual accuracy · usage rights" },
  { name: "Science", role: "Researchers and laboratory teams", task: "Structure a literature review, compare methods and identify evidence gaps.", review: "Methodology · reproducibility · uncertainty · sources" },
  { name: "Everyday life", role: "Personal planning and daily decisions", task: "Organise a move, household budget, learning goal or complex personal task.", review: "Practicality · cost · time · safety · next actions" },
  { name: "AI enthusiasts", role: "Curious users and independent experimenters", task: "Compare model outputs, test prompts and document repeatable experiments.", review: "Reproducibility · model limits · privacy · evaluation" },
];

const stages = [
  {
    name: "PLAN",
    role: "Architect",
    text: "Breaks the objective into a clear execution strategy, assumptions and constraints.",
  },
  {
    name: "DRAFT",
    role: "Writer",
    text: "Produces the first complete solution using the selected Nexus model and available tools.",
  },
  {
    name: "CRITIQUE",
    role: "Critic",
    text: "Challenges the draft, checks weak assumptions and requests revisions where needed.",
  },
  {
    name: "FINAL SYNTHESIS",
    role: "Coordinator",
    text: "Combines the strongest work into one structured, actionable result.",
  },
];

export default function LandingPage() {
  const [activeStage, setActiveStage] = useState(0);
  const [activeProfession, setActiveProfession] = useState(0);
  return (
    <main className="landing">
      <header className="landing-nav">
        <a className="landing-brand" href="/" aria-label="BLACK NEXUS home">
          <Image
            src="/black-nexus-logo.png"
            alt="BLACK NEXUS"
            width={600}
            height={183}
          />
        </a>
        <nav className="landing-links" aria-label="Main navigation">
          <a href="#models">Models</a>
          <a href="#professions">Professions</a>
          <a href="#war-room">War Room</a>
          <a href="#api">Developer API</a>
          <a href="#pricing">Pricing</a>
        </nav>
        <div className="landing-actions">
          <a className="landing-signin" href="/studio">
            Sign In
          </a>
          <a className="landing-launch" href="/studio">
            LAUNCH STUDIO <span>↗</span>
          </a>
        </div>
      </header>

      <section className="landing-hero">
        <div className="landing-hero-grid" aria-hidden="true" />
        <div className="landing-kicker">
          <span /> INDEPENDENT INTELLIGENCE INFRASTRUCTURE
        </div>
        <h1>
          Sovereign AI Infrastructure <em>&amp;</em> Multi-Agent Intelligence.
        </h1>
        <p className="landing-lede">
          BLACK NEXUS combines self-hosted models, autonomous multi-agent
          orchestration and the BLACK NEXUS Sovereign API · Standard SDK
          Drop-in. All model inference runs on our self-hosted infrastructure,
          with no external AI provider dependency.
        </p>
        <div className="landing-hero-actions">
          <a className="landing-launch" href="/studio">
            LAUNCH STUDIO <span>↗</span>
          </a>
          <a className="landing-secondary" href="#war-room">
            EXPLORE THE SYSTEM <span>↓</span>
          </a>
        </div>
        <div className="landing-hero-foot">
          <span>SELF-HOSTED MODEL RUNTIME</span>
          <span>MULTI-AGENT ORCHESTRATION</span>
          <span>DEVELOPER-READY API</span>
        </div>
      </section>

      <section className="landing-section profession-showcase" id="professions">
        <div className="landing-section-head">
          <span className="landing-index">01 / REAL-WORLD WORK</span>
          <h2>One workspace.<br /><em>Every profession.</em></h2>
          <p>BLACK NEXUS adapts to the user's actual role, from regulated professions and skilled trades to business, creative work, research and everyday life. Developers have a separate technical workspace.</p>
        </div>
        <div className="profession-demo">
          <div className="profession-demo-tabs" role="tablist" aria-label="Profession examples">
            {professionShowcases.map((item, index) => (
              <button key={item.name} type="button" role="tab" aria-selected={activeProfession === index} className={activeProfession === index ? "active" : ""} onClick={() => setActiveProfession(index)}>
                {item.name}
              </button>
            ))}
          </div>
          <article className="profession-demo-detail">
            <div className="profession-demo-top">
              <span className="model-number">ROLE / {String(activeProfession + 1).padStart(2, "0")}</span>
              <span className="console-live"><i /> ROLE CONTEXT ACTIVE</span>
            </div>
            <h3>{professionShowcases[activeProfession].name}</h3>
            <p className="profession-demo-role">{professionShowcases[activeProfession].role}</p>
            <div className="profession-demo-grid">
              <div><span className="field-label">EXAMPLE TASK</span><p>{professionShowcases[activeProfession].task}</p></div>
              <div><span className="field-label">WAR ROOM REVIEW LENS</span><p>{professionShowcases[activeProfession].review}</p></div>
            </div>
            <a className="landing-secondary" href="/studio">SET YOUR ROLE IN STUDIO <span>→</span></a>
          </article>
        </div>
      </section>

      <section className="landing-section war-room-section" id="war-room">
        <div className="landing-section-head">
          <span className="landing-index">01 / ORCHESTRATION</span>
          <h2>
            Reasoning is a process.
            <br />
            <em>Not a single response.</em>
          </h2>
          <p>
            War Room turns a complex objective into a sequence of specialized
            roles. Each stage has a defined responsibility and the critique
            stage can request a revision before synthesis.
          </p>
        </div>
        <div className="war-room-console">
          <div className="console-top">
            <span>BLACK NEXUS / WAR ROOM</span>
            <span className="console-live">
              <i /> WORKFLOW SEQUENCE
            </span>
          </div>
          <div className="war-room-flow">
            {stages.map((stage, index) => (
              <button
                key={stage.name}
                type="button"
                className={
                  activeStage === index ? "war-stage active" : "war-stage"
                }
                onClick={() => setActiveStage(index)}
              >
                <span className="war-stage-no">0{index + 1}</span>
                <strong>{stage.name}</strong>
                <small>{stage.role}</small>
                <span className="war-stage-arrow">{index < 3 ? "→" : "↗"}</span>
              </button>
            ))}
          </div>
          <div className="war-stage-detail">
            <span>
              STAGE 0{activeStage + 1} /{" "}
              {stages[activeStage].role.toUpperCase()}
            </span>
            <p>{stages[activeStage].text}</p>
            <div className="war-stage-progress">
              {stages.map((stage, index) => (
                <button
                  key={stage.name}
                  aria-label={"Show " + stage.name}
                  className={index <= activeStage ? "done" : ""}
                  onClick={() => setActiveStage(index)}
                />
              ))}
            </div>
          </div>
        </div>
      </section>

      <section className="landing-section" id="models">
        <div className="landing-section-head">
          <span className="landing-index">02 / MODEL FAMILY</span>
          <h2>
            NEXUS <em>MODELS</em>
          </h2>
          <p>
            Purpose-built model roles, presented through one consistent BLACK
            NEXUS workspace.
          </p>
        </div>
        <div className="model-cards">
          <article className="model-card">
            <span className="model-number">N / 01</span>
            <div className="model-orbit orbit-pulse">
              <b />
            </div>
            <h3>Nexus 1 Pulse</h3>
            <p className="model-role">THE FAST EXECUTOR</p>
            <p>
              Responsive everyday execution for quick answers, structured drafts
              and routine tasks.
            </p>
            <span className="model-tag">SPEED / EXECUTION</span>
          </article>
          <article className="model-card">
            <span className="model-number">N / 02</span>
            <div className="model-orbit orbit-vector">
              <b />
            </div>
            <h3>Nexus 1 Vector</h3>
            <p className="model-role">THE DEEP REASONER</p>
            <p>
              Extended analysis, technical problem-solving and code-oriented
              work where detail matters.
            </p>
            <span className="model-tag">REASONING / CODE</span>
          </article>
          <article className="model-card">
            <span className="model-number">N / 03</span>
            <div className="model-orbit orbit-horizon">
              <b />
            </div>
            <h3>Nexus 1 Horizon</h3>
            <p className="model-role">THE COORDINATOR</p>
            <p>
              Multi-agent coordination across planning, drafting, critique and
              final synthesis.
            </p>
            <span className="model-tag">COORDINATION / SYNTHESIS</span>
          </article>
        </div>
        <div className="tool-strip">
          <span>INTEGRATED TOOLS</span>
          <b>WEB SEARCH · URL FETCH · SAFE CALCULATOR · DATA ANALYZER</b>
        </div>
      </section>

      <section className="landing-section capabilities-section">
        <div className="landing-section-head">
          <span className="landing-index">03 / PLATFORM CAPABILITIES</span>
          <h2>
            NEXT-GEN <em>CAPABILITIES</em>
          </h2>
          <p>
            Designed as an intelligence system with controls and continuity, not
            just a chat interface.
          </p>
        </div>
        <div className="capability-list">
          <article>
            <span>01</span>
            <div>
              <h3>Self-Correction War Room</h3>
              <p>
                Specialized agents review work, surface weaknesses and iterate
                before presenting a consolidated result.
              </p>
            </div>
            <b>↗</b>
          </article>
          <article>
            <span>02</span>
            <div>
              <h3>Persistent Cognitive Memory</h3>
              <p>
                Account-level context can be saved and managed to give future
                sessions useful continuity.
              </p>
            </div>
            <b>↗</b>
          </article>
          <article>
            <span>03</span>
            <div>
              <h3>Zero-Trace Privacy Mode</h3>
              <p>
                A dedicated mode designed to run without persistent memory or
                training-feedback capture.
              </p>
            </div>
            <b>↗</b>
          </article>
        </div>
      </section>

      <section className="landing-section api-section" id="api">
        <div className="landing-section-head">
          <span className="landing-index">04 / FOR DEVELOPERS</span>
          <h2>
            NEXUS <em>API</em>
          </h2>
          <p>
            BLACK NEXUS Sovereign API · Standard SDK Drop-in. Familiar SDK
            integration; inference stays on our self-hosted infrastructure, with
            no external AI provider dependency.
          </p>
        </div>
        <div className="api-code-panel">
          <div className="code-panel-head">
            <span>REQUEST / CHAT COMPLETIONS</span>
            <button
              className="code-copy"
              type="button"
              onClick={() =>
                navigator.clipboard.writeText(
                  document.getElementById("nexus-curl")?.textContent ?? "",
                )
              }
            >
              COPY
            </button>
          </div>
          <pre>
            <code id="nexus-curl">{`API_BASE_URL="${API_BASE_URL}"

curl "${API_BASE_URL}/v1/chat/completions" \\\n  -H "Authorization: Bearer nx_..." \\\n  -H "Content-Type: application/json" \\\n  -d '{
    "model": "nexus-1-pulse",
    "messages": [
      {"role": "user", "content": "Hello, Nexus."}
    ]
  }'`}</code>
          </pre>
          <div className="code-divider" />
          <div className="code-panel-head code-python-head">
            <span>PYTHON / STANDARD SDK</span>
            <button
              className="code-copy"
              type="button"
              onClick={() =>
                navigator.clipboard.writeText(
                  document.getElementById("nexus-python")?.textContent ?? "",
                )
              }
            >
              COPY
            </button>
          </div>
          <pre>
            <code id="nexus-python">{`from openai import OpenAI

client = OpenAI(
    base_url="${API_BASE_URL}/v1",
    api_key="nx_...",
)

response = client.chat.completions.create(
    model="nexus-1-pulse",
    messages=[{"role": "user", "content": "Hello, Nexus."}],
)
print(response.choices[0].message.content)`}</code>
          </pre>
          <div className="code-panel-foot">
            <span>REPLACE THE HOST AND KEY WITH YOUR STUDIO CREDENTIALS.</span>
            <a href="/studio">CREATE API KEY ↗</a>
          </div>
        </div>
      </section>

      <section className="landing-section pricing-section" id="pricing">
        <div className="landing-section-head">
          <span className="landing-index">05 / ACCESS</span>
          <h2>
            Transparent access.
            <br />
            <em>Measured by usage.</em>
          </h2>
          <p>
            Start with a free registration allowance, then add prepaid credits
            when your workload grows.
          </p>
        </div>
        <div className="pricing-cards">
          <article className="pricing-card free-card">
            <span className="pricing-label">START HERE</span>
            <h3>Free Trial</h3>
            <div className="pricing-amount">$0</div>
            <p className="pricing-credit">10,000 credits</p>
            <p className="pricing-detail">
              Included with account registration. No payment required to get
              started.
            </p>
            <a className="pricing-cta secondary-cta" href="/studio?register=1">
              CREATE FREE ACCOUNT ↗
            </a>
          </article>
          {plans.map((plan) => (
            <article
              className={
                plan.featured ? "pricing-card featured" : "pricing-card"
              }
              key={plan.name}
            >
              <span className="pricing-label">
                {plan.featured ? "MOST CAPABLE" : plan.name.toUpperCase()}
              </span>
              <h3>{plan.name}</h3>
              <div className="pricing-amount">
                {plan.price}
                <small> USD</small>
              </div>
              <p className="pricing-credit">{plan.credits} credits</p>
              <p className="pricing-detail">
                {plan.detail}. Prepaid usage credits for BLACK NEXUS inference.
              </p>
              <a
                className="pricing-cta"
                href={plan.href}
                target="_blank"
                rel="noreferrer"
              >
                BUY CREDITS ↗
              </a>
            </article>
          ))}
        </div>
        <p className="pricing-note">
          Credits are consumed by model and agent usage. Check current usage and
          balance inside Studio.
        </p>
      </section>

      <section className="landing-cta">
        <span className="landing-index">
          BLACK NEXUS / YOUR INTELLIGENCE LAYER
        </span>
        <h2>
          Build with intelligence
          <br />
          <em>you can control.</em>
        </h2>
        <a className="landing-launch" href="/studio">
          LAUNCH STUDIO <span>↗</span>
        </a>
      </section>
      <footer className="landing-footer">
        <a className="landing-brand" href="/" aria-label="BLACK NEXUS home">
          <Image
            src="/black-nexus-logo.png"
            alt="BLACK NEXUS"
            width={600}
            height={183}
          />
        </a>
        <span>INDEPENDENT AI INFRASTRUCTURE</span>
        <a href="/studio">STUDIO ↗</a>
        <span>© {new Date().getFullYear()} BLACK NEXUS</span>
      </footer>
    </main>
  );
}
