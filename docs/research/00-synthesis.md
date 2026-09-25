# 00 - Research synthesis

Date: 2026-09-25.
Inputs: eight research reports in this folder (3,800+ lines, sources inline), the founder brief ([../product/brief-original.md](../product/brief-original.md)), and the Antigravity draft ([inputs/antigravity-plan-digest.md](inputs/antigravity-plan-digest.md)).
This page is the short version; each claim links to the report that carries the sources.
Model names, prices and platform rules go stale monthly; re-verify before any contract or launch price.

## The answer in ten lines

1. The idea is sound, but "an AI that remembers you" is no longer the product: ChatGPT, Claude, Gemini, Siri and Meta all ship memory, mostly free ([01](01-competitors.md)).
2. The open space is an outcome-owning personal manager: it runs a daily ritual on the user's own goals, keeps them accountable, and proves progress weekly ([01](01-competitors.md), [08](08-business-and-gtm.md)).
3. Retention, not technology, is the business risk: AI apps churn about 30% faster than other apps, and OpenAI retired its proactive morning brief (Pulse) in June 2026 ([08](08-business-and-gtm.md)).
4. Build on API frontier models plus small on-device models; do not train or fine-tune in year one; personalization lives in memory, not weights ([04](04-llm-and-agent-stack.md)).
5. Memory is the moat and the risk: Postgres as the system of record, facts with provenance and validity windows, compiled markdown pages, and a strict write gate against sycophancy and poisoning ([03](03-memory-and-personalization.md)).
6. The "Hello Sakha" wake word works on desktop and (with costs) Android, never on iOS for a third-party app ([05](05-voice-and-clients.md)).
7. Most "gradual discovery" data (Instagram follows, YouTube and Chrome history, places) is not reachable through official APIs from South Asia; use the conversation, a browser extension, and user-uploaded exports ([06](06-connectors-and-data.md)).
8. Sakha is legally a companion chatbot in New York and California: launch 18+, disclose AI, publish a crisis protocol, never claim therapy ([07](07-privacy-legal-safety.md)).
9. Realistic unit economics: about $2.70 / $7.40 / $23 per light / medium / heavy user per month on a balanced model mix; 55-70% blended gross margin, not 80% ([04](04-llm-and-agent-stack.md), [08](08-business-and-gtm.md)).
10. Nepal-specific blockers are operational, not technical: company structure and outward investment, payments (no Stripe), Windows code signing, and the USD 500/year dollar-card cap ([07](07-privacy-legal-safety.md), [05](05-voice-and-clients.md), [08](08-business-and-gtm.md)).

## Reports

| # | Report | One-line takeaway |
|---|---|---|
| 01 | [Competitors](01-competitors.md) | Memory is commoditized; hardware and pure companions failed; coaching-first, cross-app, locally aware manager is open |
| 02 | [Open source](02-open-source.md) | Nothing is drop-in; borrow patterns (OpenClaw memory files, Hermes skills), watch 2026 license traps |
| 03 | [Memory and personalization](03-memory-and-personalization.md) | Three-layer memory on Postgres, provenance on every fact, own eval set (SakhaMemBench) in month one |
| 04 | [LLM and agent stack](04-llm-and-agent-stack.md) | API models + router + Decider; Python, Pydantic AI, DBOS; deferred tools; cost model |
| 05 | [Voice and clients](05-voice-and-clients.md) | Cascaded voice with Dump and Talk modes; Expo + Tauri; iOS wake word impossible; Nepali vendor gaps |
| 06 | [Connectors and data](06-connectors-and-data.md) | Google sensitive scopes first, Gmail read needs CASA; WhatsApp bans AI assistants; no scraping |
| 07 | [Privacy, legal, safety](07-privacy-legal-safety.md) | Companion laws apply; 18+; zero-knowledge claim is false; per-user keys; plan-then-execute |
| 08 | [Business and GTM](08-business-and-gtm.md) | Retention is the problem; $9.99/$19.99 global; concierge test before MVP; Weekly Ritual Users |
| - | [Review of the Antigravity plan](review-of-antigravity-plan.md) | Verdict per item: keep, change, drop |

## Where the reports disagreed, and what was decided

| Topic | Positions | Resolution |
|---|---|---|
| Beachhead | 01: Nepal students and early-career plus diaspora. 08: global English adults 20-32 with executive-function struggles; Nepal as lab | Founder chose hybrid ([ADR 0002](../adr/0002-beachhead-and-positioning.md)) |
| First surfaces | 05: Android and Windows desktop in parallel. 08: one mobile app first | Founder chose Android + Windows desktop ([ADR 0003](../adr/0003-first-surfaces.md)) |
| "Jev-like model" | 03: JEPA world models. 04: TypeSafe AI's Jev decision model | Founder confirmed TypeSafe AI's Jev; trial behind a Decider interface ([ADR 0004](../adr/0004-model-strategy.md)) |
| Composio pricing | 06 cited a competitor blog (13-16x increase). 04 cited the official page | Official page wins: 100k free calls, then $0.0003/call (verified 2026-09-25); 06 corrected |
| Voice framework | 02: Pipecat over LiveKit. 05: LiveKit Agents | Bake-off in the voice milestone ([ADR 0007](../adr/0007-voice-architecture.md)) |
| Global price | 04: $15-20 with caps. 08: $9.99 Plus, $19.99 Pro | $9.99 / $19.99 proposed, validated in beta ([open questions](../plan/open-questions.md)) |
| Nepal outward investment | 08: 2025 rules let IT companies invest abroad. 07: residents generally barred; lawyer first | Treated as a lawyer question, not a fact ([open questions](../plan/open-questions.md)) |
| Region | 05: AWS Mumbai (35 ms from Kathmandu). IdeaBin precedent: Singapore | Mumbai accepted: LiveKit Cloud `india`, AWS ap-south-1, RDS or Aurora since Neon has no India region ([ADR 0013](../adr/0013-hosting-region.md)) |

## Numbers worth remembering

| Fact | Value | Source |
|---|---|---|
| Ping Kathmandu to Mumbai / Singapore / US | 35 ms / 72 ms / 266-371 ms | [05](05-voice-and-clients.md) |
| Realistic voice target (end of speech to first audio) | p50 about 850 ms, p95 under 1.6 s | [05](05-voice-and-clients.md) |
| Voice cost per minute, Dump vs Talk | $0.002-0.007 vs $0.03-0.10 | [05](05-voice-and-clients.md) |
| COGS per user-month, balanced stack | $2.71 / $7.42 / $22.97 (light / medium / heavy) | [04](04-llm-and-agent-stack.md) |
| COGS per user-month, frugal stack | $0.87 / $2.68 / $9.18 | [04](04-llm-and-agent-stack.md) |
| AI app 12-month retention vs non-AI | 21.1% vs 30.7% | [08](08-business-and-gtm.md) |
| Android share of mobile, Nepal / India | 74.5% / 92.8% | [05](05-voice-and-clients.md) |
| Windows share of desktop, Nepal | 77% | [05](05-voice-and-clients.md) |
| Gmail read (restricted scope) CASA cost | about USD 540-4,500 per year, 4-12+ weeks | [06](06-connectors-and-data.md) |
| Unverified Google app cap | 100 users lifetime | [06](06-connectors-and-data.md) |
| Memory profiles raising sycophancy | up to +45% agreement for one model | [03](03-memory-and-personalization.md) |

## What we will not do (evidence-backed)

- No hardware for at least two to three years ([01](01-competitors.md)).
- No model training; no per-user fine-tuning before strong evidence ([04](04-llm-and-agent-stack.md), [03](03-memory-and-personalization.md)).
- No scraping, userbots, Accessibility-API harvesting, or SMS reading ([06](06-connectors-and-data.md)).
- No "zero-knowledge" marketing claim ([07](07-privacy-legal-safety.md)).
- No therapy, counselling or treatment claims; no users under 18 at launch ([07](07-privacy-legal-safety.md)).
- No graph database, no seven-store architecture, no global 03:00 batch ([03](03-memory-and-personalization.md)).
- No third-party MCP marketplace in v1 ([07](07-privacy-legal-safety.md)).
- No ads, ever ([01](01-competitors.md), [08](08-business-and-gtm.md)).

## Known gaps in this research

- Every agent hit its web-search budget; items marked "(unverified)" in each report need a check before building on them.
- Nepali and code-mixed quality for STT, TTS, extraction and embeddings is unmeasured; the first benchmarks are milestone work, not desk research.
- Tokenization cost of Devanagari text is unmeasured and may change South Asia pricing.
- Legal questions for counsel are listed in [07 section 11](07-privacy-legal-safety.md).
