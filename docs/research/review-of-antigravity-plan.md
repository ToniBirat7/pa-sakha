# Review of the Antigravity plan

Date: 2026-09-25.
Input: [inputs/antigravity-plan-digest.md](inputs/antigravity-plan-digest.md).
Verdicts: Keep (adopt as is), Change (right idea, wrong detail), Drop (do not do), Later (sound, but not before product-market fit).
Evidence lives in the numbered reports; this page only records the verdict.

## Summary

The draft names the right problems (memory tiers, tool overload, human approval, privacy, cost routing) but it is written for 2024 models and a 2024 ecosystem, it builds seven data stores and two voice engines before any user exists, and two of its headline claims (zero-knowledge privacy and 80% margins) would be false in production.
Its best ideas survive: bi-temporal facts, background consolidation, human-in-the-loop risk tiers, dynamic tool loading, quarantined reading of untrusted content, and crisis handling.

## Product and business

| Draft item | Verdict | Why | Source |
|---|---|---|---|
| Four pillars (intake, accountability, career, execution) | Keep | Matches the outcome-owning manager positioning | [01](01-competitors.md), [08](08-business-and-gtm.md) |
| Competitor post-mortems | Change | Headlines right (Limitless, Dot); Pi was a license deal and relaunched; Rabbit and Friend are alive; misses the 2026 big-tech wave and the WhatsApp AI ban | [01 section 4](01-competitors.md) |
| 3-question Day 1 intake | Change | Keep the speed; use 6-8 questions and deliver a first plan within 24 hours | [08 section 9.4](08-business-and-gtm.md) |
| Morning, midday and evening check-ins | Change | User-chosen times, at most 2-3 touchpoints a day, a hard nudge budget; Pulse shows inferred proactivity fails | [03 section 5](03-memory-and-personalization.md) |
| $15-20/month, 80%+ gross margin | Change | $9.99 Plus and $19.99 Pro; realistic blended margin 55-70% | [04 section 7](04-llm-and-agent-stack.md), [08 section 8](08-business-and-gtm.md) |
| COGS $0.44 / $2.50 / $7.52 | Change | Only reachable on a frugal open-weight stack; balanced stack is $2.71 / $7.42 / $22.97 | [04 section 7.3](04-llm-and-agent-stack.md) |
| 16-week, 4-phase infrastructure roadmap | Drop | Builds storage, orchestration, HUD and sync before retention is proven; replaced by concierge test then core loop | [08 section 8.2](08-business-and-gtm.md) |

## Memory

| Draft item | Verdict | Why | Source |
|---|---|---|---|
| Five tiers as vocabulary (working, episodic, semantic, procedural, persona) | Keep | Standard taxonomy | [03 section 7](03-memory-and-personalization.md) |
| Bi-temporal facts (valid_from, valid_to, never delete) | Keep | The most important idea in the draft; implemented as Postgres columns | [03 section 2.3](03-memory-and-personalization.md) |
| KuzuDB knowledge graph | Drop | Archived 2025-10-10; entity and relation tables in Postgres instead | [02](02-open-source.md), [03](03-memory-and-personalization.md) |
| SQLCipher + sqlite-vec + LanceDB + DuckDB + KuzuDB + Redis + vault | Drop | Seven stores to keep consistent on every edit and delete; Postgres server-side, SQLite cache on device | [03 section 7](03-memory-and-personalization.md) |
| Obsidian-style markdown vault | Change | Markdown pages are compiled views stored in Postgres and exportable, not the source of truth | [03 section 8](03-memory-and-personalization.md) |
| Ebbinghaus decay scoring | Drop | Weak evidence; decay-based deletion harms a life assistant; rank by relevance, recency, importance, trust | [03 section 2.4](03-memory-and-personalization.md) |
| Global 03:00 consolidation job | Change | Per user in local night, only when there was activity, with jitter; plus post-session extraction | [03 section 8.3](03-memory-and-personalization.md) |
| Procedural TCA rules | Change | Only from the user's own direct request, user-confirmed, visible | [07 section 5.2](07-privacy-legal-safety.md) |
| Big Five traits, chronobiology, bias multipliers | Drop | Weakly actionable, sensitive, noisy; use confirmable preferences and observed routines | [03 section 7](03-memory-and-personalization.md) |
| Redis semantic cache | Drop | Personal answers rarely repeat; use provider prompt caching | [03](03-memory-and-personalization.md), [02](02-open-source.md) |
| Missing: provenance, write gate, correction UI, evals | Add | The largest gaps in the draft | [03 section 7](03-memory-and-personalization.md) |

## Models and orchestration

| Draft item | Verdict | Why | Source |
|---|---|---|---|
| Gemini 1.5 / Claude 3.5 / o3-mini tiers | Change | Four to six generations stale; model choice is config in a registry | [04 section 1](04-llm-and-agent-stack.md) |
| On-device Llama 3.2 / Qwen 2.5 | Change | Re-select at build time (Gemma 4, Qwen 3.x small, Apple Foundation Models, Gemini Nano) | [04 section 2.3](04-llm-and-agent-stack.md) |
| Routing score formula | Change | A cheap Decider per turn with escalation and per-user budgets; tune thresholds from logs | [04 section 3](04-llm-and-agent-stack.md) |
| 90% of requests handled locally | Drop | Not realistic for a deep agent; on-device handles wake word, VAD, masking, simple intents | [04](04-llm-and-agent-stack.md) |
| Actor mesh (AnyIO/Tokio) + LangGraph | Drop | One async Python service plus durable workflows (DBOS) | [04 section 4.5](04-llm-and-agent-stack.md) |
| Dynamic tool RAG (5-8 tools) | Keep | Now a platform feature (deferred tools, tool search); build a portable version | [04 section 5](04-llm-and-agent-stack.md) |
| HITL tiers (read, reversible write, sensitive write) | Keep | Adopted as is | [04 section 4.3](04-llm-and-agent-stack.md), [07](07-privacy-legal-safety.md) |
| Cryptographic audit ledger | Change | Append-only table with restricted deletes first; hash chaining is optional polish | [04 section 4.3](04-llm-and-agent-stack.md) |
| Governor-worker injection defense | Keep | Formalized as plan-then-execute with provenance tags and deterministic sink policy | [07 section 5.2](07-privacy-legal-safety.md) |

## Voice and clients

| Draft item | Verdict | Why | Source |
|---|---|---|---|
| 410 ms glass-to-glass | Change | Not achievable from Nepal with a cloud brain; p50 about 850 ms, p95 under 1.6 s | [05 section 1.3](05-voice-and-clients.md) |
| Dual engine (S2S for banter, cascade for tools) | Drop | Two prompt stacks and two voices for one persona; one cascade with a front/back split | [05 section 7](05-voice-and-clients.md) |
| Cartesia and Deepgram Flux | Change | No Nepali support; per-language vendor routing after a benchmark | [05 section 1.5](05-voice-and-clients.md) |
| Silero VAD + AEC + local barge-in | Keep | Use Silero v6 | [02](02-open-source.md), [05](05-voice-and-clients.md) |
| Wake word everywhere | Change | Desktop yes, Android opt-in with costs, iOS never | [05 section 3](05-voice-and-clients.md) |
| Tauri v2 desktop | Keep | Audio in Rust, not the webview; plan for Tauri 3 | [05](05-voice-and-clients.md), [02](02-open-source.md) |
| Svelte 5 | Change | React, to share code with React Native and web | [05 section 7](05-voice-and-clients.md) |
| React Native Nitro or KMP | Change | Expo (React Native New Architecture) | [05 section 6](05-voice-and-clients.md) |
| Mobile in the last phase | Drop | Android is where South Asian users are; ships first | [05 section 8.1](05-voice-and-clients.md) |

## Privacy and safety

| Draft item | Verdict | Why | Source |
|---|---|---|---|
| Zero-knowledge sync, "cannot decrypt under subpoena" | Drop | False when cloud LLMs and server agents read plaintext; FTC deception risk; honest claim instead | [07 section 4.3](07-privacy-legal-safety.md) |
| Argon2id, XChaCha20-Poly1305 | Change | Per-user envelope encryption with KMS and crypto-shredding | [07 section 4.2](07-privacy-legal-safety.md) |
| Presidio PII masking | Change | OpenAI privacy-filter model on device for logs and analytics | [04 section 2.3](04-llm-and-agent-stack.md), [07 section 4.6](07-privacy-legal-safety.md) |
| Crisis detection with hotlines | Keep | Expanded into a published crisis protocol, 18+, companion-law disclosures | [07 section 2.5](07-privacy-legal-safety.md) |
| "Not a clinician" framing | Keep | Strengthened: never therapy or counselling in any copy | [07 section 2.4](07-privacy-legal-safety.md) |
| Missing: vendor retention (ZDR), third-party data, age gating, companion laws | Add | See report 07 | [07](07-privacy-legal-safety.md) |
