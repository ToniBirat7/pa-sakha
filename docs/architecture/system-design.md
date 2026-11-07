# System design

Status: target architecture for v1 (first 6-9 months), derived from [../research/00-synthesis.md](../research/00-synthesis.md).
Built so far (2026-09-29): the raw layer with row-level security and envelope encryption ([ADR 0017](../adr/0017-envelope-encryption-and-crypto-shred-scope.md)); sign-in ([ADR 0019](../adr/0019-native-auth-broker-and-mobile-redirect.md)); the model registry, router, metering and decider; metadata-only tracing ([ADR 0020](../adr/0020-metadata-only-tracing.md)); the sealed memory store with write gate, in-app retrieval, consolidation and compiled pages ([ADR 0021](../adr/0021-sealed-memory-store-and-in-app-retrieval.md)); items, rituals, nudges, approvals, audit log, conversation, Google Calendar read; the web app, the Android app and the desktop pill as text-capture shells.
Proposed on 2026-09-29 (the replan): the life loop in section 4.5 and ADRs 0024 to 0027, accepted that day; built since: the goal hierarchy, the sealed retrieval index, document and link capture, the eval gate ([progress log](../plan/progress-log.md)).
Proposed on 2026-10-01 (the second replan): section 4.6 and ADRs 0028 to 0031; built so far: question cards and the rule that keeps untrusted words out of later prompts.
Every component choice links to an ADR; an ADR in Proposed state can still change this page.
Model and vendor names here are examples; code picks them from the model registry, never by hard-coded id.

## 1. Principles

1. Memory is the product: Postgres is the single system of record; everything else is a rebuildable index, cache or view ([ADR 0006](../adr/0006-memory-architecture.md)).
2. The hot path reads, background jobs write: a user turn never waits on memory consolidation.
3. Every memory item and every tool argument carries provenance; untrusted content can inform, never instruct ([ADR 0010](../adr/0010-agent-safety.md)).
4. Anything that touches another person or cannot be undone needs the user's explicit approval.
5. Models are swappable config: tiers, fallbacks, prices and budgets live in a registry ([ADR 0004](../adr/0004-model-strategy.md)).
6. Voice is a thin front over a deep agent back; the persona has one voice and one brain ([ADR 0007](../adr/0007-voice-architecture.md)).
7. Per-user encryption from the first commit; deleting a user destroys their key ([ADR 0009](../adr/0009-security-privacy-baseline.md)).
8. Boring, few moving parts: one Python service plus durable workflows until measured load says otherwise ([ADR 0005](../adr/0005-backend-stack.md)).

## 2. Context

```mermaid
flowchart LR
  subgraph Clients
    AND[Android app<br/>Expo]
    WIN[Windows widget<br/>Tauri + React, Rust audio]
    WEB[Web app<br/>onboarding, memory, settings]
    TG[Telegram bot<br/>concierge, secondary chat]
    LATER[Later: iOS, macOS,<br/>browser extension]
  end

  subgraph Region["Primary region (ADR 0013)"]
    LK[LiveKit SFU]
    VA[Voice agent<br/>STT router, fast front LLM, TTS]
    API[API service<br/>FastAPI + DBOS workflows]
    AG[Agent runtime<br/>Pydantic AI, router, Decider]
    MEM[Memory service<br/>write gate, retrieval, compiler]
    POL[Policy engine<br/>sinks, HITL tiers, budgets]
    SAFE[Safety service<br/>crisis, age, disclosures]
    CG[Connector gateway<br/>token vault, pinned schemas]
    PG[(Postgres + pgvector<br/>RLS, per-user DEKs)]
    OBJ[(Object storage<br/>encrypted blobs)]
    KMS[KMS]
  end

  subgraph External
    LLM[LLM providers<br/>ZDR where available]
    STT[STT / TTS vendors]
    GOOG[Google APIs]
    LONG[Long-tail connectors<br/>Composio or Nango]
  end

  AND & WIN --> LK --> VA
  AND & WIN & WEB & TG --> API
  VA -->|ask_sakha_brain| AG
  API --> AG
  AG --> MEM & POL & SAFE & CG
  MEM --> PG & OBJ
  API --> PG
  PG -.-> KMS
  AG --> LLM
  VA --> STT & LLM
  CG --> GOOG & LONG
```

## 3. Components

| Component | Responsibility | Choice (ADR) |
|---|---|---|
| Android app | Capture widget, quick settings tile, default-assistant role, push, Dump mode, rituals, memory page | Expo React Native ([0008](../adr/0008-client-stack.md)) |
| Windows widget | Floating pill, global hotkey, opt-in wake word, Dump and Talk, active-app context (opt-in) | Tauri v2 + React, audio in Rust via LiveKit Rust SDK ([0008](../adr/0008-client-stack.md)) |
| Web app | Review and manage: onboarding, today (capture, rituals, items), conversation and approvals, "What Sakha knows", export, settings, account deletion, billing later | React, shared TypeScript core ([0008](../adr/0008-client-stack.md)) |
| Telegram bot | Concierge pilot channel; later a secondary chat surface in South Asia (WhatsApp bans AI assistants) | Official Bot API ([0012](../adr/0012-data-sources-and-connectors.md)) |
| Voice agent | VAD-gated STT, per-language vendor routing, fast front LLM with one `ask_sakha_brain` tool, streaming TTS, barge-in | LiveKit transport; Pipecat vs LiveKit Agents bake-off ([0007](../adr/0007-voice-architecture.md)) |
| API service | REST and sync feed for clients, auth, billing webhooks, hosts DBOS workflows | FastAPI + DBOS in one deployable ([0005](../adr/0005-backend-stack.md)) |
| Agent runtime | Turn routing, tool loop, skills per job-to-be-done, sub-agents for bulk content | Pydantic AI, own thin orchestration ([0004](../adr/0004-model-strategy.md), [0005](../adr/0005-backend-stack.md)) |
| Decider | Typed small decisions: route tier, notify or not, store memory or not | Interface; cheap LLM structured output first, TypeSafe Jev trial, distilled classifier later ([0004](../adr/0004-model-strategy.md)) |
| Memory service | Raw events, facts, entities, episodes, compiled pages, playbook; write gate; hybrid retrieval | Postgres + pgvector + full-text ([0006](../adr/0006-memory-architecture.md)) |
| Policy engine | Deterministic checks on every side-effecting call: taint, sink, tier, budget | Own code, no LLM ([0010](../adr/0010-agent-safety.md)) |
| Safety service | Crisis detection (rules + classifier), disclosures, age gate, minor signals | ([0011](../adr/0011-user-safety-and-compliance.md)) |
| Connector gateway | OAuth token vault, per-user binding, pinned tool schemas, push-channel renewal, rate limits | In-house for Google, Microsoft, Telegram; managed long tail ([0012](../adr/0012-data-sources-and-connectors.md)) |
| Auth | Sign-in for web, Android, desktop; 18+ confirmation at signup | WorkOS AuthKit, system browser + PKCE ([0016](../adr/0016-auth-workos-authkit.md)) |
| Model registry | Tiers, models, fallbacks, prices, per-user budgets, ZDR flags | Config, reloadable ([0004](../adr/0004-model-strategy.md)) |
| Observability | OTel GenAI spans, cost per user per day, eval dashboards | Logfire or self-hosted Langfuse ([0004](../adr/0004-model-strategy.md)) |

## 4. Core flows

### 4.1 Brain dump (the wedge)

```mermaid
sequenceDiagram
  participant U as User
  participant C as Client (widget / app)
  participant V as Voice agent
  participant A as API + agent
  participant M as Memory
  U->>C: hotkey, widget tap, or "Hello Sakha"
  C->>C: on-device VAD gates uplink
  C->>V: audio (WebRTC)
  V->>V: streaming STT (language-routed)
  V-->>C: live transcript
  U->>C: stops talking
  V->>A: transcript as event (source=user, trust=user_direct)
  A->>M: append raw event (sync, < 50 ms)
  A-->>C: short acknowledgement ("Got it.")
  A->>A: extract tasks, commitments, notes, people (DBOS workflow)
  A-->>C: sorted result ("Got it: 3 tasks, 1 reminder")
  A->>M: warm-path extraction behind write gate (async)
```

Dump mode is listen-only, costs about $0.002-0.007 per minute, and is the default ([05 section 1.8](../research/05-voice-and-clients.md)).
Talk mode (full duplex with barge-in) is metered and belongs to the paid Pro tier.

### 4.2 Daily rituals

- Morning plan at a user-chosen time: 3 priorities that fit today's calendar, one-tap accept.
- Evening check-in under 2 minutes: done, moved, one line of reflection.
- Sunday weekly review: outcomes, commitments kept, one goal question.
- Each ritual is a durable workflow per user in the user's time zone; a missed run is retried, never duplicated.
- Unprompted nudges beyond rituals obey a daily budget (start at 3) and must cite what the user said ([03 section 5](../research/03-memory-and-personalization.md)).

### 4.3 Acting on the user's behalf

```mermaid
sequenceDiagram
  participant P as Planner (sees user request + trusted memory)
  participant Q as Quarantined reader (no tools)
  participant E as Policy engine
  participant U as User
  participant T as Tool
  P->>Q: read email / web / invite (untrusted)
  Q-->>P: typed fields only (dates, names, amounts), tagged untrusted
  P->>E: proposed call send_email(to, body)
  E->>E: tier = sensitive; args tainted? recipient new?
  E->>U: approval card with exact recipient and content
  U-->>E: approve (or edit, or reject)
  E->>T: execute with the approved arguments only
  E->>E: append audit record (args, provenance, approver, model)
```

Tiers: read-only runs autonomously; reversible writes on the user's own data run with an undo window; any send, share, purchase, delete, or first contact with a new person needs per-action approval ([ADR 0010](../adr/0010-agent-safety.md)).

### 4.4 Memory write and read

- Hot path: append event; apply explicit "remember", "forget" and corrections immediately; create tasks transactionally.
- Warm path (after a session goes idle): cheap-model extraction, trust gate, reconcile (add, reinforce, supersede, conflict), inferred facts land as pending.
- Cold path (user's local night, only after activity): merge duplicates, recompile affected pages as delta edits, update the playbook from feedback, lint for contradictions.
- Read path: stable cached prefix (persona, `core.md`, style summary, tools), then dynamic context; pre-retrieval runs in parallel with STT finishing, under 150 ms, capped at 2-3K tokens.
- Detail and data model: [03 section 8](../research/03-memory-and-personalization.md).
- Proposed on 2026-09-29 ([ADR 0026](../adr/0026-sealed-per-user-retrieval-index.md)): a per-session decrypted cache now, then a sealed per-user index (postings, int8 vectors, alias map) before any user passes 5,000 facts; all writers for one user run on one queue with a concurrency of one; consolidation writes a shadow version and promotes it after checks.

### 4.5 The life loop (proposed 2026-09-29)

The second founder brief ([brief-2026-09-29.md](../product/brief-2026-09-29.md)) makes one loop the product: capture anything, understand it against the person's life model, clarify only what blocks, plan, get approval, act, review.

```mermaid
flowchart LR
  CAP[Capture<br/>text, voice note, image,<br/>document, link] --> UND[Understand<br/>extract items, facts, goals;<br/>link to the life model]
  UND --> AMB{Blocking<br/>ambiguity?}
  AMB -- "in session" --> ASK[Ask one question<br/>with tap choices]
  AMB -- "person left" --> DEFER[Hold for the next ritual]
  AMB -- "no, or reversible" --> PLAN
  ASK --> PLAN[Plan<br/>goal subtree to the day's 3]
  DEFER --> PLAN
  PLAN --> APPR{Needs approval?<br/>ADR 0010 tiers}
  APPR -- yes --> CARD[Approval card<br/>canonical arguments]
  APPR -- "no (reversible)" --> ACT[Act, with undo]
  CARD --> ACT
  ACT --> REV[Review<br/>evening, weekly; feedback<br/>to playbook and evals]
  REV --> UND
```

- Capture ([ADR 0025](../adr/0025-universal-capture-and-document-ingestion.md)): one endpoint for every modality; raw bytes sealed in object storage, extracted text sealed per chunk with page and box provenance; documents, screenshots and links are untrusted content read by the quarantined reader.
- Life model ([ADR 0024](../adr/0024-life-model-and-goal-hierarchy.md)): vision, values, goals, projects, milestones, tasks and routines as one item hierarchy; people as entities; facts bi-temporal with `retired_at`; `vision.md`, `goals/*.md` and `recent.md` pages.
- Clarify or act: one question per turn at most, three a day outside rituals, chosen by expected information gain; unsolicited items only at boundaries (after a capture, at a ritual, after a calendar event) ([13 section 6](../research/13-memory-architecture-2026.md)).
- Approvals render the sealed canonical arguments (recipient, full body), never a model's summary of them.
- Prompt layout, in order: a global block shared by all users (tools, persona, safety policy), a per-user stable block (`core.md`, `style.md`, `vision.md`, `recent.md`, `index.md`), a session block (date, agenda, open commitments, active goal subtree), the conversation, and last the retrieved facts with ids and the exact time; each stable prefix must clear the provider's cache minimum (4,096 tokens on Gemini 3.x Flash and Haiku 4.5) ([13 section 4](../research/13-memory-architecture-2026.md)).
- Every step has an eval suite and a pass bar before it ships ([ADR 0027](../adr/0027-eval-program-as-release-gate.md), [report 14 section 11](../research/14-evals-and-testing.md)).

### 4.6 Asking, sources and state (proposed 2026-10-01)

The third founder brief ([brief-2026-10-01.md](../product/brief-2026-10-01.md)) adds three rules to the loop: ask instead of assuming, say what is seen and what is not, and keep state correct across turns, devices and deploys.

- Asking ([ADR 0028](../adr/0028-questions-instead-of-guesses.md)): the "ask one question" box above is a stored, sealed `questions` row asked through the `ask_user` tool (tier `ask`: no approval, never in crisis mode), with two to four answers and always the person's own words; one a turn and three waiting at most, held by the Guard; the answer is claimed once and becomes the person's next message.
- Sources ([ADR 0029](../adr/0029-context-sources-and-coverage-map.md)): conversation, guided questions per life area, single shared items, the calendar, guided imports of the person's own exports (signals kept, rows not), then open MCP servers and device signals after the brain gate; no aggregator; third-party tools stay out through Phase B.
  A coverage map compiled from facts, items and connections says per life area: live, snapshot, told, or not seen.
- State ([ADR 0030](../adr/0030-turn-state-that-survives.md)): taint ends with its turn, so a message that carried someone else's words is stored marked and later prompts read a clean form or a placeholder; messages and captures carry client-made ids; approvals run exactly once in the time zone they were made in; a turn runs as an ids-only workflow.
- Clients ([ADR 0031](../adr/0031-client-software-one-inbox.md)): one inbox of questions, approvals and facts to confirm, drawn from typed cards generated from the API schema; the pill captures and answers one question, the phone runs rituals and notifications, the web reviews; push carries an id and no content.

## 5. Data model (summary)

| Group | Tables | Notes |
|---|---|---|
| Raw | `events`, `sessions`, `attachments`, `document_chunks` (proposed, ADR 0025) | Immutable, encrypted content columns; file bytes sealed in object storage |
| Curated | `facts`, `fact_versions`, `entities`, `relations`, `episodes` | Provenance, trust, domain, confidence, validity window, status on every fact |
| Compiled | `pages`, `playbook_items` | `core.md`, `style.md`, `people/*.md`, `projects/*.md`, `areas/*.md` (one page per life area, read whole by the chat model's `read_page` tool; never health or money, [report 53](../research/53-zero-miss-extraction.md) section 5), `routines.md`, `playbook.md`, `index.md`, `log.md` |
| Operational | `items` (tasks, reminders, commitments, notes; proposed: vision, values, goals, projects, milestones, routines with `parent_id`, ADR 0024), `extractions`, `contacts` | Exact semantics, not memory; a reminder is an item with `remind_at` |
| Derived | `memory_index_segments` (proposed, ADR 0026) | Sealed, rebuildable per-user retrieval index |
| Feedback | `feedback`, `nudges`, `approvals`, `audit_log` | Implicit labels for evals and later distillation |
| Platform | `users`, `devices`, `connections`, `subscriptions`, `user_keys` | Tokens encrypted with the user's DEK |

All user tables carry `user_id` with row-level security (enabled and forced, scoped by transaction-local `app.user_id`, accessed as the `pa_sakha_app` role); content columns are sealed with a per-user data key wrapped by a root key (local in dev and test, KMS in staging and production) and bound to their user, table, column and row id ([ADR 0017](../adr/0017-envelope-encryption-and-crypto-shred-scope.md)).

## 6. Scale and multi-tenancy

- Per-user isolation by `user_id` plus RLS; no per-user databases.
- Background work is activity-gated and jittered per user; nightly jobs on intimate content use synchronous ZDR endpoints, because the Anthropic and OpenAI batch APIs are not ZDR-eligible ([13 section 7](../research/13-memory-architecture-2026.md)); batch pricing only for content that is not intimate.
- Prompt caching depends on a stable prefix; `core.md` is regenerated only when a core fact changes.
- Split the worker process out of the API only when measured load requires it; workflow code does not change.
- Temporal is the upgrade path for durable execution when a team and more than about 100k active users exist ([04 section 4.4](../research/04-llm-and-agent-stack.md)).

## 7. Target repository layout

```
apps/
  android-ios/        Expo app (Android first, iOS later from the same code)
  desktop/            Tauri v2 + React; src-tauri/ holds Rust audio, hotkey, wake word
  web/                React web app
  telegram-bot/       Concierge and secondary chat channel
packages/
  ts-core/            Shared TypeScript: API client (generated), domain types, state
  ui/                 Shared React components and design tokens
  core-py/            Domain, memory, agents, policy, safety (Python); migrations/ holds the Alembic schema
services/
  api/                FastAPI + DBOS workflows (one deployable)
  voice/              Voice agent (Python)
evals/                SakhaMemBench, tool trajectories, safety and injection suites
tools/cost-model/     Unit economics model
tools/license-check/  Dependency license gate (ADR 0014, ADR 0018)
infra/                Local compose, IaC
docs/                 Research, ADRs, plan, architecture
```

## 8. Deferred on purpose

iOS and macOS clients, the browser extension, Gmail read (needs CASA), desktop activity tracking, screen OCR, on-device model inference beyond VAD and wake word, graph retrieval, per-user fine-tuning, self-hosted models, confidential computing enclaves.
Each has a trigger in [../plan/implementation-plan.md](../plan/implementation-plan.md).
