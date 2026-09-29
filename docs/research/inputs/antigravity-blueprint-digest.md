# Antigravity blueprint digest (2026-09-29)

Input pasted by the founder on 2026-09-29 with the second brief ([../../product/brief-2026-09-29.md](../../product/brief-2026-09-29.md)).
Title: "PA-Sakha: Sovereign Digital Clone and Outcome-Owning Personal Life Manager, Master Architectural Blueprint and System Design Specification", written by an AI tool (Antigravity).
This is a digest of its claims, not an endorsement; verdicts are in [../review-of-antigravity-blueprint.md](../review-of-antigravity-blueprint.md).

## 1. Philosophy

- A "tri-temporal" framing: relate the past (episodic memory), see the future (goal hierarchy and planning), act in the present (proactive agency and accountability).
- Positions Sakha externally as an outcome-owning personal manager and accountability partner, citing our ADRs 0006, 0009, 0010, 0017 and 0021.

## 2. Topology

- Surfaces: Android (Expo), a desktop floating pill (Tauri), a web companion.
- A FastAPI ingestion gateway (`/v1/events/capture`), WorkOS sign-in, a "quarantine governor" for untrusted content.
- Storage: Postgres (events, bi-temporal facts, episodes, pages, playbook items) and S3 for encrypted raw media, all sealed per user.
- Three processing paths: hot (under 150 ms, in-process decrypt and BM25/entity ranking), warm (seconds: speech to text, document parsing, write gate), cold (a nightly 03:00 Nepal time "dreaming" job).
- A "hybrid sovereign" model router: an on-device intent and privacy router picks a local small model or a frontier cloud model under zero data retention.

## 3. Surfaces

- Mobile: Today screen with a capture box and voice button over LiveKit; morning plan and evening check-in cards; at most 3 daily commitments with Done, Later and Drop; share target; a quick settings tile that opens a floating voice sheet without the full app; inexact ritual alarms and an exact-alarm prompt for timed reminders; notification buttons that act without opening the app.
- Desktop: a borderless pill with idle, listening, thinking and clarifying states; global hotkey with Silero VAD; drag and drop of files; an "active screen sensor" reading window titles and running OCR on request, with a hard privacy filter for banking, password managers, private windows and messaging apps.
- Web: memory explorer, bulk document upload with split-screen citations, a core identity editor, a time-travel slider over the knowledge graph.

## 4. Ingestion

- Capture returns HTTP 202 in under 50 ms; a background worker extracts; a crisis screen runs first.
- Voice: LiveKit to a Mumbai worker, Silero VAD v6, code-mixed Nepali and English speech to text (Sarvam Saaras v3, or Whisper large v3 turbo with a LoRA), plus "prosody and affect tagging" (energy, fatigue, frustration).
- Documents: a dual pass (PaddleOCR PP-StructureV3 for layout, then Qwen2.5-VL 7B or Gemini 1.5 Flash on 300 DPI pages), chunked by section with page and bounding-box provenance.
- Browsing: a Manifest V3 Chrome extension with Readability; processed on device.
- A four-gate write path: exact quote check, an instruction-shape regex (including "sadhai" and "hamesha"), trust and sensitivity gating (inferred facts commit at confidence 0.90 or more), and single-valued slot conflict resolution by trust.

## 5. Memory hierarchy and context

- Five tiers: core identity (core.md, style.md; user-edited only; cached prompt prefix), procedural (routines.md, playbook.md with helpful and harmful counters), semantic graph and entity dossiers, episodic stream (events to daily and weekly summaries), working context (at most 12 turns and 4,000 tokens).
- Bi-temporal facts (world time and system time) answer point-in-time questions.
- Nightly consolidation: cross-script alias merging ("Aama", Devanagari, "Mom"), retiring expired facts, playbook scoring, delta page compilation, and a "profile churn" metric that pauses compilation for founder review above 15%.

## 6. Dialogue and autonomy

- Three regimes chosen by a utility formula (value of information minus cost of interruption): one in-session question with 2-3 tap choices; batched deferral to the next ritual with no pushes; silent reversible defaults with one-tap undo.
- A five-level goal ladder: life vision (3-10 years), yearly objectives, quarterly milestones, weekly sprints, a daily plan of 3; filled with examples about the founder.
- A dual-LLM pattern: a tool-less quarantined reader emits opaque handles; the tool-using planner needs human confirmation for any action that consumes one.

## 7. Models and languages

- On-device: Qwen 2.5 3B or Llama 3.2 3B on 6 GB GPUs (75-95 tokens per second), the founder's "Atri Code" CPU/GPU split for Gemma 4 26B MoE (14-21 tokens per second), Llama 3.2 1B on phones with KleidiAI (2.5x faster).
- Cloud: Claude 3.5 Sonnet, Gemini 1.5 Pro, Sarvam Saaras v3.
- Nepali: a finite-state transducer normalizing romanised spellings, dual-script tokens for key entities, regional speech vendors and a local Whisper LoRA on 300 hours.
- Crypto: our ADR 0017 envelope format and row-bound associated data; no plaintext indexes; "2,000 facts decrypted and ranked in under 120 ms"; crypto-shredding.
- Clients: SQLCipher, hybrid logical clocks and delta-state CRDTs for offline sync with field-level last-write-wins.

## 8. Status and queue

- Claims: clean `main` at `0b6b926`, 490 Python tests, 18 Android native tests, 22 Playwright tests.
- Queue: phase 1 quick capture (#41), desktop voice (#45, #38), phone testing (#43); phase 2 multimodal artifact and chunk tables, the OCR and VLM pipeline, slot supersession; phase 3 the dialogue policy, nightly dreaming and playbook loops; phase 4 local models and Kathmandu to Mumbai LiveKit latency.
