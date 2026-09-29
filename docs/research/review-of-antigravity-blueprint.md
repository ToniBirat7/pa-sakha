# Review of the Antigravity blueprint (2026-09-29)

Date: 2026-09-29.
Input: [inputs/antigravity-blueprint-digest.md](inputs/antigravity-blueprint-digest.md), pasted with the founder's second brief ([../product/brief-2026-09-29.md](../product/brief-2026-09-29.md)).
Verdicts: Keep, Change (right idea, wrong detail), Drop, Later (sound, not before the brain passes its evals), Wrong (a false statement of fact).
Evidence lives in the numbered reports, mainly [13](13-memory-architecture-2026.md) and [14](14-evals-and-testing.md); the earlier draft was reviewed in [review-of-antigravity-plan.md](review-of-antigravity-plan.md).

## Summary

The blueprint restates the founder's vision well and mostly re-describes decisions already in this repo (sealed memory, the write gate, bi-temporal facts, the dual-LLM quarantine, rituals).
Its new ideas worth keeping are the goal ladder from life vision to a daily plan, the three-regime ask-or-act policy, "dreaming" consolidation, and document ingestion with page-level provenance.
It is wrong or stale on facts: model names two generations old, test counts, the founder's own measured speeds, and a benchmark claim about Zep.
It has no evaluation plan, which is the founder's first question; [report 14](14-evals-and-testing.md) supplies one.

## Facts about this repo and the founder

| Claim | Verdict | Evidence |
|---|---|---|
| 490 passing Python tests | Keep (true) | `pytest --collect-only`: 490 collected, 2026-09-29 |
| 18 Android native tests | Wrong | 49 jest-expo tests in `apps/mobile/src` |
| 22 Playwright tests | Wrong | 11 tests in `apps/web/e2e` |
| Clean `main` at `0b6b926` | Wrong (stale) | `main` is at `cc43d06`; unfinished widget work is parked on branch `park/41-widget-and-tile-keyboard` |
| Atri Code runs Gemma 4 26B MoE at 14-21 tokens per second on 6 GB | Wrong | The founder's CV reports a stable 5-8 tokens per second |
| Example goals (ETH Zurich or Cambridge SOP, "Prof. X", First-Class Honours at 75%) | Wrong (invented) | Not in the brief or the CV; real goals come from the founder's own onboarding, never from a generated document |

## Philosophy and product

| Item | Verdict | Why |
|---|---|---|
| Past, future, present framing | Keep | Matches the brief: relate the past, plan the future, act now; now the organizing idea of [vision.md](../product/vision.md) |
| Outcome-owning manager positioning, no therapy claims | Keep | Already ADR 0002, 0009, 0011 |
| "Sovereign digital clone" as a name | Change | Internal shorthand is fine; product copy never says "digital clone" (ADR 0009, 0011) |
| Goal ladder: vision, yearly, quarterly, weekly, daily 3 | Keep | Becomes the life model in [ADR 0024](../adr/0024-life-model-and-goal-hierarchy.md); planning reads the goal subtree ([13 section 2](13-memory-architecture-2026.md)) |
| Three-regime ask, defer or act policy | Keep, change the formula | Research basis is Horvitz's mixed-initiative regimes and expected information gain, not the blueprint's formula ([13 section 6](13-memory-architecture-2026.md)); thresholds are tuned on our own accept and dismiss logs and scored by the clarify-or-act suite ([14 section 3.3](14-evals-and-testing.md)) |
| Zero push notifications for deferred questions | Keep | Matches the nudge budget; unsolicited items only at boundaries: after a capture, at a ritual, after a calendar event |

## Capture and ingestion

| Item | Verdict | Why |
|---|---|---|
| One capture endpoint, 202 in under 50 ms, background extraction | Keep | [ADR 0025](../adr/0025-universal-capture-and-document-ingestion.md) |
| Crisis screen before anything else | Keep | Already built (#34) |
| Voice: LiveKit, Silero VAD v6, code-mixed speech to text | Keep | Silero VAD v6.0 shipped 2025-08-25, v6.2 on 2025-12-10 ([releases](https://github.com/snakers4/silero-vad/releases), checked 2026-09-29); the vendor is chosen by the speech benchmark (#25) |
| Prosody and affect tagging (fatigued, frustrated) | Drop | Emotion inference from voice is prohibited in workplaces and education in the EU ([AI Act Article 5(1)(f)](https://artificialintelligenceact.eu/article/5/)) and needs disclosure everywhere else in the EU from 2026-08-02 ([Article 50(3)](https://artificialintelligenceact.eu/article/50/)); Sakha's users are students and workers; ask how the day went instead |
| PaddleOCR PP-StructureV3 plus Qwen2.5-VL 7B dual pass | Change | Outdated: frontier multimodal models led on real Devanagari scans (Gemini 2.5 Flash 86.3 chrF++ against 40.5 for a Qwen2.5-VL derivative), and PaddleOCR-VL 1.6 is the license-clean self-host option ([13 section 5](13-memory-architecture-2026.md)); pick the tier with the documents suite (S16) |
| Section-level chunks with page and box provenance | Keep | Sealed `document_chunks` in ADR 0025 |
| Chrome extension for browsing context | Later | Already an M7 item with a trigger |
| Desktop "active screen sensor" (window titles, OCR) | Drop | Background observation of other apps conflicts with ADR 0012; a user-pressed "send this screen to Sakha" is a capture like any other and stays in scope |

## Memory and context

| Item | Verdict | Why |
|---|---|---|
| Four-gate write path (quote check, instruction shape, trust, slot conflicts) | Keep (already built) | `pa_sakha_core.memory.gate`; the instruction regex is one signal, never the defense (ADR 0010 taint and approvals are) |
| Inferred facts commit at self-reported confidence 0.90 | Change | Model confidence is poorly calibrated (the founder measured a model saying 1.00 on 9 of 10 false negatives); gate by source and sensitivity, and use code-checked evidence |
| Five tiers with at most 12 turns and 4,000 tokens of working context | Change | Tier names are standard; the numbers are unsourced; compaction triggers on token budgets, and a stable prefix under 4,096 tokens does not cache on Gemini 3.x Flash or Haiku 4.5 ([13 section 4](13-memory-architecture-2026.md)) |
| Bi-temporal ledger | Keep, complete it | Add `facts.retired_at` (system-time end) (ADR 0024) |
| "Zep's bi-temporal model is state of the art" | Wrong | Zep scores 71.2% on LongMemEval-S against 84-95% for newer designs ([13 section 1.2](13-memory-architecture-2026.md)); the schema idea is right, the product is not the leader |
| "2,000 facts decrypted and ranked in under 120 ms" | Keep, with a limit | True at 2,000 facts, but tokenizing every fact per query passes 150 ms near 10,000 facts, and our measurement gave 1.45 s at 100,000; hence the sealed per-user index in [ADR 0026](../adr/0026-sealed-per-user-retrieval-index.md) |
| Nightly "dreaming" | Keep, change | Per user in their local night, activity-gated (already the rule); write a shadow version, run checks, then promote (the Anthropic dreams pattern, [13 section 1.4](13-memory-architecture-2026.md)) |
| Pause compilation above 15% churn "for founder review" | Drop | The 15% has no source, and the founder must never read a user's profile; the user reviews large changes, and the alarm is calibrated on pilot data |
| ACE playbook with helpful and harmful counters | Keep | True to the ACE paper ([arXiv 2510.04618](https://arxiv.org/html/2510.04618)); feed it only explicit accept, edit and reject signals |
| Cross-script alias merging ("Aama", Devanagari, "Mom") | Keep | Do it at write time with the model; deterministic matching scored 0% on cross-lingual canonicalization in a 2026 study ([13 section 1.2](13-memory-architecture-2026.md)) |
| Romanised Nepali finite-state transducer | Change | No ready Nepali informal-romanization transducer exists ([13 section 8](13-memory-architecture-2026.md)); write-time model canonicalization first; the founder's own `ne_roman_to_devnagari_conversion` package is a candidate for query-time normalization, to be measured |
| Time-travel slider in the web app | Later | `retired_at` makes the query cheap; the UI waits for demand |

## Models and runtime

| Item | Verdict | Why |
|---|---|---|
| Claude 3.5 Sonnet, Gemini 1.5 Pro | Wrong (outdated) | The registry holds current tiers (GPT-6, Claude 5.x, Gemini 3.x); code picks tiers, never ids (ADR 0004) |
| On-device router and small models doing much of the work | Change | Gemma 4 E2B and E4B (128K context, audio on device) are the current small models ([Gemma 4 docs](https://ai.google.dev/gemma/docs/core), checked 2026-09-29); on device they suit VAD, wake word, masking and offline capture, not the planner (report 04) |
| Mobile llama.cpp TurboModule with Llama 3.2 1B | Later | No product need before the brain passes its evals |
| Batch APIs for nightly work (also our own system design) | Change | Anthropic's Batch API is not ZDR-eligible (29-day retention) ([retention](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention), checked 2026-09-29), nor is OpenAI's; intimate consolidation runs on ZDR synchronous endpoints; the cost model is re-run ([13 section 7](13-memory-architecture-2026.md)) |

## Clients and sync

| Item | Verdict | Why |
|---|---|---|
| Quick settings tile opens a floating voice sheet, not the full app | Later | Right idea; built with Android voice (#40), after the brain gate |
| Notification buttons act without opening the app | Keep | Built for Done and Later (#39); works while the app process can run its listener |
| SQLCipher, hybrid logical clocks, CRDT sync | Drop for v1 | Server-side consolidation needs server plaintext anyway, and v1 has no multi-writer offline editing; a client outbox with idempotent ids instead ([13 section 8](13-memory-architecture-2026.md)) |

## Crypto and privacy

| Item | Verdict | Why |
|---|---|---|
| Envelope format, row-bound AAD, no plaintext index, crypto-shred | Keep (already ADR 0017, 0021) | Restated correctly |
| "Mathematical privacy guarantees" | Change | Cloud models read plaintext during a turn; the honest claim stays as in report 07 |
| Embeddings as a plaintext column | Drop | Embeddings invert to text (Vec2Text recovers 92% of short inputs); vectors live only inside the sealed per-user index (ADR 0026) |

## What the blueprint is missing

- An evaluation program: suites, scorers, pass bars, cadence and cost ([14](14-evals-and-testing.md), [ADR 0027](../adr/0027-eval-program-as-release-gate.md)).
- The founder's own work (labels, personas, recordings, documents) and hours.
- Approval rendering: approvals must show the canonical arguments, never a model's summary of them ([13 section 6.3](13-memory-architecture-2026.md)).
- Retention risk: proactive features are the likeliest churn driver; boundary timing and budgets are necessary, not proven sufficient.
