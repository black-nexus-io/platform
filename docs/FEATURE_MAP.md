# BLACK NEXUS ? Feature Map & UI Guardrails

Status: source-of-truth product and interface contract. Update this document in the same change as any route, navigation, layout, model-execution or interaction change.

## 1. Application routes

| Route | Product surface | Purpose | Primary components |
|---|---|---|---|
| `/` | Public entry | Explain BLACK NEXUS and route visitors to the two products | Public landing page, product entry links |
| `/studio` | NEXUS STUDIO | Chat, model selection, agent teams and personal context | `StudioShell` in studio mode, sidebar, product switcher, chat composer, messages, Live Artifact |
| `/platform` | NEXUS PLATFORM | Developer API credentials, usage and documentation | `StudioShell` in platform mode, sidebar, product switcher, API keys, billing/usage and SDK/API docs |

Both product surfaces use the same account/session, model gateway and credit context. The product switcher navigates between `/studio` and `/platform` without introducing a second brand identity.

## 2. Navigation and tabs

### NEXUS STUDIO

| Sidebar item | Internal tab | Responsibility |
|---|---|---|
| New chat | `chat` | Start or continue a model conversation |
| 02 Agent teams | `agents` | Configure and run specialist agent teams / War Room |
| Model Arena | `arena` | Compare available models and their responses |
| 04 Personal memory | `memory` | Manage stored context, private source files, training opt-in and JSONL export |
| Recent sessions | Session list | Reopen prior conversations and their artifacts |

### NEXUS PLATFORM

| Sidebar item | Internal tab | Responsibility |
|---|---|---|
| API keys | `keys` | Create, inspect and revoke tenant-scoped API keys |
| Billing & Usage | `billing` | Review credits, usage and billing information |
| SDK & API Docs | `docs` | Read API guidance and language examples |

## 3. Hard UI guardrails

These are invariants, not optional styling preferences.

1. **One logo.** The official BLACK NEXUS mark appears only at the top of the left sidebar. Never render a second wordmark/logo in the topbar beside the product switcher. Preserve the supplied monochrome geometric N mark and its orbital arcs/endpoints; do not substitute a generic N or lightning mark.
2. **Persistent product switcher.** `STUDIO | PLATFORM` remains visible in the topbar on every tab, including `04 Personal memory`, and on both product surfaces. The topbar must not be hidden by tab-specific content or scrolling.
3. **One system status.** The bottom of the left sidebar contains exactly one status indicator: `? NEXUS SYSTEMS ONLINE` when healthy, or the corresponding `OFFLINE` state when not healthy. Do not add a duplicate `CONNECTING TO NEXUS` indicator.
4. **Compact composer.** One `+ ATTACH` control handles supported images and documents. `SEND` sits in the lower composer row beside the active model selector. `Enter` submits; `Shift+Enter` inserts a newline. Keep the composer keyboard accessible and prevent duplicate submission while a request is active.
5. **One active model state.** Mode and model must agree: FAST ? `Nexus 1 Pulse`; DEEP ? `Nexus 1 Vector`; WAR ROOM ? `Nexus 1 Horizon`. Any shortcut that changes mode must also update the selected model. Agent Teams exposes an active Pulse / Vector / Horizon selector, not static model text.
6. **Markdown-first text.** Render assistant and artifact prose as Markdown. Never expose raw Markdown delimiters such as `**` when they should be rendered as emphasis. Code blocks remain code; Mermaid blocks are rendered as diagrams.
7. **Response actions.** Every completed, non-empty assistant answer exposes Copy beside the feedback controls. Copy uses the actual response content.
8. **Personal memory simplicity.** The memory page has two primary disclosure sections only: `Stored Context & Files` and `Training Data Opt-In + Export JSONL`. Existing data controls remain available inside those sections; do not create additional competing top-level panels.
9. **Customer-facing language.** Prefer ordinary outcome-oriented language. Avoid exposing internal agent architecture, provider details or implementation jargon unless the user explicitly opens technical documentation.
10. **Responsive and accessible controls.** Navigation and controls have accessible names, keyboard focus, visible active states and sensible mobile layouts. Do not rely on color alone for status.

## 4. Chat execution and model guardrails

### Mode-to-model contract

| Mode | Required model |
|---|---|
| FAST | `Nexus 1 Pulse` |
| DEEP | `Nexus 1 Vector` |
| WAR ROOM | `Nexus 1 Horizon` |

Model aliases may map to installed Ollama model names internally. The visible mode and model selector must remain synchronized.

### Empty-response and timeout protection

- A whitespace-only primary response is a failed attempt, not a successful completion.
- Primary model errors, empty output and cold-start timeouts invoke the local `qwen2.5:3b` fallback through the Model Gateway / API fallback path.
- The fallback must be checked for non-empty output before returning it.
- If both attempts fail, return an explicit, actionable failure message. Never silently persist or render an empty assistant answer.
- Streaming must not emit a successful completion marker until a complete primary or fallback answer exists.
- Keep-alive is best-effort: the local Ollama proxy discovers installed models and refreshes their residency every 240 seconds. A ping failure is logged and must not take down the proxy or a user request.

### Execution verification for diagrams

The `Generate Diagram` action submits the user-visible prompt `Generate a visual diagram` and a separate, explicit output instruction. The model must return a fenced Mermaid block using `flowchart TD` and valid directed edges.

Acceptance rules:

- A response is not a verified diagram unless a fenced `mermaid` block exists.
- The block must start with `flowchart TD` and contain at least one directed edge.
- The Mermaid renderer must parse/render the block into SVG in the Live Artifact panel. A syntax/render error is a failed artifact, not a successful diagram.
- Never save a prose-only answer as a diagram artifact or label an unrendered code block as a verified visual.
- Surrounding prose is rendered with the normal Markdown renderer; raw Markdown markers must not leak into the visible text.
- Keep raw source available as an explicit secondary view only after a valid Mermaid artifact is identified.

## 5. Shared component responsibilities

| Component / area | Contract |
|---|---|
| Left sidebar | Official logo, product-appropriate navigation, account/credit context and one system status |
| `nexus-topbar` | Persistent `STUDIO | PLATFORM` switcher and current page context; no logo |
| Chat composer | Prompt input, unified attachment, active model selector and lower-row Send |
| Message list | User and assistant messages, Markdown rendering, completed-response Copy and feedback |
| `MermaidDiagram` | Strict Mermaid render to SVG; surface rendering errors and never claim invalid source is verified |
| `ArtifactPreview` | Markdown for prose, SVG Mermaid preview for verified diagrams, code preview for code artifacts |
| Agent Teams | Agent run state/results and selectable Pulse / Vector / Horizon model |
| Personal memory | Two primary sections, private context/file controls and explicit training opt-in/export |
| Platform API keys | Tenant-scoped credential lifecycle; one-time secret display and revocation |
| Billing & Usage | Credit balance and usage visibility; do not imply unsupported billing state |
| SDK & API Docs | Accurate endpoint and SDK examples matching the implemented API |

## 6. Verification gates before merge/deploy

1. `npm run typecheck:web` and ESLint for changed web files pass.
2. `npm run build:web` completes successfully.
3. `pytest tests/unit -q` passes, plus focused tests for any changed gateway/API behavior.
4. `python -m compileall` passes for changed Python modules.
5. `git diff --check` is clean.
6. Inspect route and component changes against the guardrails in sections 1?5.
7. After deployment, verify `/`, `/studio` and `/platform` return HTTP 200 and confirm the deployment is `Ready` before assigning the production alias.
8. A successful build or health check is not proof of a real authenticated model-generation request. Report live inference verification separately.

## 7. Change-control rule

Any change that adds a route/tab, moves a primary control, changes the mode/model mapping, alters fallback behavior, or changes diagram generation must update this map and include a test or explicit manual verification evidence. If an implementation conflicts with a guardrail, the guardrail takes precedence until this document is deliberately revised.
