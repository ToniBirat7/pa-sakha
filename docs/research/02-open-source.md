# 02 - Open-source landscape for pa-sakha (as of 2026-09-25)

## How to read this document

Scope: open-source projects pa-sakha could build on, fork, embed, or learn from.
Star counts, SPDX license, last push date, and archived status were pulled live with `gh api repos/OWNER/REPO` on 2026-09-25 unless noted.
Where GitHub reports `NOASSERTION`, the actual LICENSE file was read and the real terms are stated.
Stars are a popularity signal, not a quality signal; several 2026 projects gained six-figure stars in weeks during the "claw" hype cycle.
Claims not verified against a primary source are marked "(unverified)".

## TL;DR

1. Nothing on GitHub is a drop-in pa-sakha.
The closest projects (OpenClaw, Hermes Agent, nanobot, ZeroClaw) are single-user, self-hosted daemons for technical users, not multi-tenant consumer products.
2. Borrow patterns, not codebases, for the agent core.
OpenClaw's markdown memory layout plus "dreaming" consolidation and Hermes' self-written skills are the two ideas most worth copying.
3. Memory is the most crowded and most over-marketed area.
Every vendor claims 90%+ on LoCoMo or LongMemEval using its own judge prompt; a plain full-context baseline and even a plain filesystem agent beat several "memory layers" in the original papers.
4. Three license traps surfaced in 2026: Screenpipe moved from MIT to a commercial source-available license (June 2026), Picovoice killed its Porcupine free tier (June 30, 2026), and TEN Framework forbids running on end-user devices.
5. Two components in the prior "Antigravity" draft are now wrong: KuzuDB was archived in October 2025 after Apple acquired the team, and Porcupine is no longer free to use.
6. Nepali language support is the silent gap: most open STT, TTS, and turn-detection models skip Nepali, so pa-sakha must plan for Whisper-family STT and custom TTS work for its home market.

## 1. Personal assistant agents and "personal AI OS" projects

### 1.1 Snapshot table

| Project | Stars | License (real) | Last push | Latest release | Maturity | Fit for pa-sakha |
|---|---|---|---|---|---|---|
| [OpenClaw](https://github.com/openclaw/openclaw) | 390k | MIT (OpenClaw Foundation) | 2026-09-25 | v2026.9.6 (2026-09-23) | High velocity, security-troubled | Learn from memory + skills; do not fork as product core |
| [Hermes Agent](https://github.com/NousResearch/hermes-agent) | 249k | MIT | 2026-09-25 | v2026.9.24 | High velocity | Learn from self-improving skills loop |
| [nanobot](https://github.com/HKUDS/nanobot) | 48.6k | MIT | 2026-09-25 | v0.3.5 | Small, readable | Good reference implementation to read end to end |
| [NanoClaw](https://github.com/nanocoai/nanoclaw) | 30.8k | MIT | 2026-09-25 | n/a | Small, container-isolated | Reference for per-user sandboxing |
| [ZeroClaw](https://github.com/zeroclaw-labs/zeroclaw) | 32.9k | Apache-2.0 | 2026-09-25 | v0.8.5 | Rust rewrite, tiny footprint | Reference for Rust on-device agent runtime |
| [Moltis](https://github.com/moltis-org/moltis) | 2.9k | MIT | 2026-09-22 | n/a | Early | Rust single-binary sandboxed agent server |
| [Leon](https://github.com/leon-ai/leon) | 17.5k | MIT | 2026-09-24 | none (2.0 dev preview) | Rewrite in progress, spare-time project | Low; watch only |
| [Open Interpreter](https://github.com/openinterpreter/openinterpreter) | 68k | Apache-2.0 | 2026-09-25 | rust-v0.0.45 | Pivoted to a coding agent | Low |
| [01 (Open Interpreter)](https://github.com/openinterpreter/01) | 5.2k | AGPL-3.0 | 2024-11-01 | stale | Abandoned | None |
| [Khoj](https://github.com/khoj-ai/khoj) | 37.5k | AGPL-3.0 | 2026-08-02 | 2.0.0-beta.28 (2026-03) | Mature but slowing | Product reference only (AGPL) |
| [Jan](https://github.com/janhq/jan) | 44.7k | Apache-2.0 (Menlo Research) | 2026-09-25 | v0.8.4 | Mature desktop local-LLM app | Reference for local model UX |
| [AnythingLLM](https://github.com/Mintplex-Labs/anything-llm) | 66.5k | MIT | 2026-09-25 | v1.16.2 | Mature | Reference for RAG + desktop packaging |
| [Open WebUI](https://github.com/open-webui/open-webui) | 153k | BSD-3 plus branding clause | 2026-09-25 | v0.11.4 | Mature | Avoid as base (branding clause) |
| [Rowboat](https://github.com/rowboatlabs/rowboat) | 18k | Apache-2.0 | 2026-09-25 | n/a | Growing | "AI coworker with memory"; worth a read |
| [Letta](https://github.com/letta-ai/letta) + [letta-code](https://github.com/letta-ai/letta-code) | 24.9k + 3.4k | Apache-2.0 | 2026-09-10 / 2026-09-25 | 0.16.8 (2026-05) / v0.33.1 | Mature platform, focus shifting to letta-code | Candidate memory/agent server, see section 2 |
| [Home Assistant](https://github.com/home-assistant/core) Assist | 91k | Apache-2.0 | 2026-09-25 | n/a | Very mature | Reference for local voice pipeline and Wyoming protocol |
| [OVOS](https://github.com/OpenVoiceOS/ovos-core) | 294 | Apache-2.0 | 2026-09-25 | 2.1.1 (2025-11) | Niche, community | Low |
| [Mycroft core](https://github.com/MycroftAI/mycroft-core) | 6.6k | Apache-2.0 | archived | archived | Dead | None |
| [Willow](https://github.com/HeyWillow/willow) | 3.1k | Apache-2.0 | 2026-09-01 | 0.4.3 (2026-07) | Niche ESP32 hardware | Low |

### 1.2 OpenClaw (formerly Clawd / Clawdbot / Moltbot)

History: launched November 2025 by Peter Steinberger as "Clawd", renamed Moltbot after Anthropic trademark contact in late December 2025, renamed OpenClaw on 2026-01-29 ([OpenClaw history](https://openclawroadmap.com/about-history.php), [Wikipedia](https://en.wikipedia.org/wiki/OpenClaw)).
Steinberger joined OpenAI on 2026-02-14 and the project moved to an independent foundation ([aimultiple](https://aimultiple.com/moltbot)); the LICENSE file now reads "Copyright (c) 2026 OpenClaw Foundation", MIT.
Architecture: a local gateway daemon wired to chat apps (WhatsApp, Telegram, and others), with skills from the ClawHub directory (reported 13.7k skills, [aimagicx](https://www.aimagicx.com/blog/openclaw-alternatives-comparison-2026)).
Memory design ([docs](https://docs.openclaw.ai/concepts/memory)): plain markdown in `~/.openclaw/workspace` with `USER.md` (stable preferences), `MEMORY.md` (durable facts loaded at session start), `memory/YYYY-MM-DD.md` daily notes, and `DREAMS.md` for a background "dreaming" job that promotes short-term notes to long-term memory.
Before context compaction it runs a silent turn that tells the agent to flush important context to memory files.
Retrieval is hybrid vector plus keyword search over those files.
Security record is poor: CVE-2026-25253 (CVSS 8.8, one-click RCE), thousands of exposed control panels leaking API keys, malicious skills in the directory ([Kaspersky](https://www.kaspersky.com/blog/moltbot-enterprise-risk-management/55317/), [Palo Alto Networks](https://www.paloaltonetworks.com/blog/ai-security/why-moltbot-may-signal-ai-crisis/), [Vectra](https://www.vectra.ai/blog/clawdbot-to-moltbot-to-openclaw-when-automation-becomes-a-digital-backdoor)).
Fit: OpenClaw proves massive demand for "an AI that actually does things", and its memory file layout is a validated, cheap pattern.
It is not a base for pa-sakha: single-user trust model, shell-level tool access, a skill supply chain with known malware, and no consumer onboarding or voice-first UX.
Its daemon-in-chat-apps distribution model (WhatsApp, Telegram) is worth copying as an extra channel, not as the primary surface.

### 1.3 Hermes Agent (Nous Research)

Released 2026-02-25, MIT, now 249k stars ([aibuilderclub](https://www.aibuilderclub.com/blog/hermes-nous-research-self-improving-agent), GitHub API).
Core ideas ([docs](https://hermes-agent.nousresearch.com/docs/)): SQLite FTS5 cross-session recall with LLM summarization, agent-curated memory with periodic "nudges" to save, autonomous skill creation and refinement, skills compatible with the agentskills.io format, and short-lived isolated sub-agents with focused context.
Gateway to 20+ messaging platforms and real-time voice in CLI, Telegram, and Discord; optional user modeling via Honcho ([yuv.ai](https://yuv.ai/blog/hermes-agent)).
Fit: the "learning loop writes its own skills" is the closest open implementation of the founder's self-improvement idea.
Risk: an August 2026 paper found that all 21 evolved self-improving agent configurations it tested authored unsafe artifacts, and 15 caused harm in fresh sessions ([arXiv 2608.12851](https://arxiv.org/abs/2608.12851)).
Lesson for pa-sakha: self-written skills and procedures must pass a review gate (automated evals plus human-visible diffs) before they become active.

### 1.4 The lightweight "claw" clones

nanobot (Python, about 4k lines, MCP support), NanoClaw (about 700 lines TypeScript, mandatory container isolation per chat group), ZeroClaw (Rust, 3.4 MB binary, under 5 MB RAM), and Moltis (Rust, sandboxed) all appeared within weeks of OpenClaw ([lushbinary](https://lushbinary.com/blog/zeroclaw-openclaw-personal-ai-agents-compared-2026/), [aimagicx](https://www.aimagicx.com/blog/openclaw-alternatives-comparison-2026)).
They are useful as readable reference code for an agent loop, tool dispatch, and per-user sandboxing.
ZeroClaw is the most interesting for pa-sakha's desktop client because a tiny Rust agent runtime could sit inside a Tauri shell.

### 1.5 Older assistants and chat shells

Leon is in a "2.0 developer preview" rewrite built in the author's spare time ([README](https://github.com/leon-ai/leon)); not a dependency candidate.
Open Interpreter pivoted to "a coding agent for open models"; its 01 voice device repo (AGPL) has been untouched since November 2024.
Khoj is AGPL, has had no stable release since the 2.0 betas (latest beta March 2026), and is a good product reference for "second brain + automations" but cannot be embedded in a closed product without AGPL obligations.
Open WebUI's license (BSD-3 plus clause 4) forbids removing "Open WebUI" branding once a deployment exceeds 50 end users in 30 days without written permission (LICENSE file, read 2026-09-25); this rules it out as a white-label base.
Jan (Apache-2.0) and AnythingLLM (MIT) are permissive and well packaged; useful references for local model download and management UX on desktop.
Mycroft is archived; OVOS and Willow survive as small hobbyist communities.
Home Assistant Assist is the most mature open local voice pipeline (Wyoming protocol, microWakeWord on ESP32-S3); study its pipeline design, but it is home-automation centric.

## 2. Memory systems

### 2.1 Snapshot table

| Project | Stars | License | Last push | Latest release | Storage | Fit |
|---|---|---|---|---|---|---|
| [Mem0](https://github.com/mem0ai/mem0) | 66k | Apache-2.0 | 2026-09-25 | active | vector + optional graph | Strong fallback; widest adoption |
| [Letta](https://github.com/letta-ai/letta) | 24.9k | Apache-2.0 | 2026-09-10 | 0.16.8 | Postgres, memory blocks | Good ideas (core memory blocks, sleep-time agents), heavy platform |
| [Graphiti](https://github.com/getzep/graphiti) | 31.2k | Apache-2.0 | 2026-09-24 | v0.30.2 | Neo4j, FalkorDB, Neptune (Kuzu deprecated) | Best bi-temporal fact model; needs graph DB |
| [Zep](https://github.com/getzep/zep) | 4.9k | Apache-2.0 | 2026-09-18 | n/a | examples only | Repo is now examples; Zep proper is a cloud product |
| [Cognee](https://github.com/topoteretes/cognee) | 31k | Apache-2.0 | 2026-09-25 | v1.6.1 | graph + vector, pluggable | Solid, KG-first, more ETL flavored |
| [Hindsight](https://github.com/vectorize-io/hindsight) | 29.2k | MIT | 2026-09-25 | v0.10.1 | Postgres + pgvector | Top candidate to evaluate (see below) |
| [Supermemory](https://github.com/supermemoryai/supermemory) | 30.9k | MIT | 2026-09-24 | server-v0.0.8 | self-host server is very young | Watch |
| [MemOS](https://github.com/MemTensor/MemOS) | 11.6k | Apache-2.0 | 2026-09-23 | v2.0.34 | multi-store "memory OS" | Research-heavy; watch |
| [MemPalace](https://github.com/MemPalace/mempalace) | 59.3k | MIT | 2026-09-25 | v3.10.0 | ChromaDB default, SQLite temporal ER graph | Verbatim-storage baseline worth benchmarking |
| [Memori](https://github.com/MemoriLabs/Memori) | 16.9k | Apache-2.0 | 2026-09-18 | n/a | SQL-native | Simple SQL-first option |
| [Honcho](https://github.com/plastic-labs/honcho) | 7.3k | AGPL-3.0 | 2026-09-25 | n/a | Postgres | User-modeling ideas; AGPL risk |
| [basic-memory](https://github.com/basicmachines-co/basic-memory) | 4k | AGPL-3.0 | 2026-09-24 | v0.23.2 | markdown + SQLite index via MCP | Closest to founder's "lots of md" idea; AGPL means reference only |
| [LangMem](https://github.com/langchain-ai/langmem) | 1.7k | MIT | 2026-09-09 | n/a | LangGraph store | Low traction |
| [A-MEM](https://github.com/agiresearch/A-mem) | 1.2k | MIT | 2025-12-12 | n/a | Zettelkasten-style notes | Research reference only |
| [Memobase](https://github.com/memodb-io/memobase) | 2.9k | Apache-2.0 | 2026-01-11 | n/a | user profile slots | Stalled; the profile-slot idea is good |
| [txtai](https://github.com/neuml/txtai) | 13k | Apache-2.0 | 2026-09-25 | active | embeddings DB + graph | General semantic search toolkit |

### 2.2 Published benchmark numbers and why they are unreliable

The original Mem0 paper (April 2025) reported LLM-as-judge scores on LoCoMo of 66.9% for Mem0, 68.4% for Mem0 with graph, 66.0% for Zep, 58.1% for LangMem, 52.9% for OpenAI memory, 60.5% for the best RAG setup, and 72.9% for a plain full-context baseline ([arXiv 2504.19413, Table 2](https://arxiv.org/html/2504.19413)).
Mem0's real advantage in that paper was cost and latency: p95 of 1.44 s versus 17.1 s for full context, and over 90% fewer tokens.
Zep replied that Mem0 had misconfigured Zep and re-reported 75.14% on LoCoMo, and also argued LoCoMo is too short (16k to 26k tokens per conversation, which fits in context) and has label errors ([Zep blog, 2025-05-06](https://blog.getzep.com/lies-damn-lies-statistics-is-mem0-really-sota-in-agent-memory/)).
Mem0's CTO in turn argued Zep's earlier 84% LoCoMo claim should be 58.44% ([getzep/zep-papers issue 5](https://github.com/getzep/zep-papers/issues/5)).
Letta showed a gpt-4o-mini agent that just stores history in files and searches them scores 74.0% on LoCoMo, beating the specialized tools, and concluded that such retrieval benchmarks say little about real memory ([Letta, 2025-08-12](https://www.letta.com/blog/benchmarking-ai-agent-memory/)).
The 2026 self-reported numbers keep climbing: Mem0 92.5% LoCoMo and 94.4% LongMemEval, Zep 71.2% LongMemEval with gpt-4o, ByteRover publishing both 92.2% and 96.1% for LoCoMo, and Mem0 64.1% on BEAM-1M ([Mem0 benchmark roundup, read 2026-09-25](https://mem0.ai/blog/ai-memory-benchmarks-in-2026)).
Other LongMemEval claims: Mastra Observational Memory 94.87%, Hindsight 91.4% (with Gemini 3 Pro), EmergenceMem 86%, Supermemory about 85%, and a solo project "agentmemory" 96.2% ([Hindsight paper](https://arxiv.org/pdf/2512.12818), [agentmemory](https://github.com/JordanMcCann/agentmemory), aggregated by search; individual numbers unverified).
MemPalace reports retrieval recall, not QA accuracy: 96.6% R@5 raw on LongMemEval and 88.9% R@10 on LoCoMo, and explicitly refuses to compare against vendors because methods differ ([README](https://github.com/MemPalace/mempalace)).
On the newer LifeBench (long-horizon, multi-source), MemOS scored 55.2% and Hindsight 41.0% even though Hindsight scores around 90% on LoCoMo and LongMemEval ([LifeBench, arXiv 2603.03781](https://arxiv.org/pdf/2603.03781), unverified beyond abstract).
Core critiques, collected in [dreaming.press (2026-06-30)](https://dreaming.press/posts/how-to-read-an-agent-memory-benchmark.html) and [dev.to](https://dev.to/gde03/the-ai-memory-benchmark-everyone-quotes-forbids-saying-i-dont-know-o1n):
- Each vendor writes its own LLM judge prompt, and scores swing many points on judge wording alone.
- Answer model, judge model, and retrieval settings differ across every published number.
- LoCoMo fits in a modern context window, so it tests retrieval inside the window, not memory pressure.
- LoCoMo penalizes "I don't know", which rewards confident guessing.
- The most important baseline (full context, or a filesystem agent) is usually omitted from marketing charts.
Conclusion for pa-sakha: do not pick a memory vendor from leaderboards.
Build a private eval set from pa-sakha's own jobs (birthday recall, preference updates, contradicting facts over time, "what did I promise X last week") and run candidates with one fixed judge.
Use LongMemEval and LoCoMo only as smoke tests and regression checks.

### 2.3 The Karpathy "LLM wiki" pattern

Published by Andrej Karpathy as a GitHub gist on 2026-04-04 ([gist](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f), [overview](https://datasciencedojo.com/blog/llm-wiki-tutorial/)).
Three layers: `raw/` immutable sources, `wiki/` LLM-written interlinked entity pages, and a schema file (CLAUDE.md-style) that tells the agent how to maintain it.
Three operations: ingest, query, lint.
The key idea is compile-time knowledge: the agent pre-digests sources into entity pages so answers compound instead of being re-retrieved from raw chunks every time.
This matches the founder's "hell lots of md" vision almost exactly, and it converges with OpenClaw (USER.md, MEMORY.md, daily notes, dreaming) and Letta's filesystem result.
Fit: adopt it as pa-sakha's canonical memory representation per user (people pages, goals pages, projects, routines, preferences), with a vector plus keyword index derived from it, and a bi-temporal fact table for things that change.

### 2.4 Individual memory notes

Graphiti is the most principled model of changing facts (validity windows, provenance back to "episodes", hybrid semantic + BM25 + graph search, MCP server) but requires Neo4j, FalkorDB, or Neptune, and it notes that LLMs without reliable structured output cause ingestion failures ([README](https://github.com/getzep/graphiti)).
Its Kuzu backend is marked deprecated, which matters for any on-device plan.
Hindsight (MIT) splits memory into retain, recall (semantic, BM25, graph, temporal in parallel with RRF and cross-encoder rerank), and reflect, stores in Postgres + pgvector, and ships an embedded Python mode ([README](https://github.com/vectorize-io/hindsight)).
It is the best permissive candidate for a server-side memory engine that fits a Postgres stack.
Letta's "core memory blocks" (always-in-context persona and user blocks the agent edits) and "sleep-time" background agents are the right mental model for the persona layer, even if pa-sakha does not run the Letta server.
Mem0 is the pragmatic fallback: Apache-2.0, huge adoption, simple API, but its extraction pipeline adds an LLM call per write.
basic-memory is conceptually ideal (markdown files as source of truth, SQLite index, MCP) but AGPL-3.0; read it, do not link it.
Honcho (AGPL-3.0) focuses on theory-of-mind style user modeling and is what Hermes plugs into; same AGPL caveat.

## 3. Lifelogging and capture

| Project | Stars | License (real) | Last push | Notes | Fit |
|---|---|---|---|---|---|
| [Screenpipe](https://github.com/screenpipe/screenpipe) | 21.7k | Screenpipe Commercial License (was MIT) | 2026-09-25 | 24/7 screen + audio capture | Avoid; commercial use needs paid license |
| [Omi](https://github.com/BasedHardware/omi) | 13.6k | MIT | 2026-09-25 | Wearable + Flutter app + FastAPI backend | Strong reference for mobile audio + memory extraction |
| [OpenRecall](https://github.com/openrecall/openrecall) | 2.9k | AGPL-3.0 | 2025-09-24 | Recall clone | Reference only |
| [Windrecorder](https://github.com/yuka-friends/Windrecorder) | 3.9k | GPL-2.0 | 2026-09-25 | Windows screen memory | Reference only |
| [ActivityWatch](https://github.com/ActivityWatch/activitywatch) | 19k | MPL-2.0 | 2026-09-24 | App/window/AFK tracking, REST API | Embed or integrate for productivity patterns |
| [Dayflow](https://github.com/JerryZLiu/Dayflow) | 7.2k | MIT | 2026-09-25 | Screen to work-journal timeline | Pattern reference for "what did I do today" |
| [Smart Connections](https://github.com/brianpetro/obsidian-smart-connections) | 5.5k | custom (NOASSERTION) | 2026-09-24 | Obsidian semantic links | UX reference |
| [Obsidian Copilot](https://github.com/logancyang/obsidian-copilot) | 7.8k | AGPL-3.0 | 2026-09-25 | Agents inside Obsidian | UX reference |

Screenpipe changed its source license from MIT to the "Screenpipe Commercial License" in June 2026 ([announcement, 2026-06-09](https://screenpipe.com/blog/screenpipe-license-update)).
The LICENSE file defines commercial use as any business, revenue-supporting, or for-profit use after a 7-day evaluation and explicitly prohibits embedding it in a product offered to customers or building a competing product without a paid license.
pa-sakha must not build on current Screenpipe source; older MIT-era commits may be usable but that path is legally murky (unverified, get counsel).
Omi (MIT) is the most relevant open reference: Flutter mobile app with BLE audio capture, native Swift macOS app, Python FastAPI backend with Firestore and Redis, Deepgram STT, and an app/plugin ecosystem ([README](https://github.com/BasedHardware/omi)).
Omi is proof that Flutter can handle continuous audio and BLE on mobile at consumer scale (claims 300k+ users per [omi.me](https://www.omi.me/), unverified).
ActivityWatch is the best fit for the founder's "productivity patterns" discovery: watchers for active window, AFK, and browser tabs feed a local REST API with buckets and a query language ([README](https://github.com/ActivityWatch/activitywatch)).
MPL-2.0 is file-level copyleft, so bundling unmodified aw-server-rust and talking to it over HTTP is low risk.
Caveat: the last tagged release is v0.13.2 from October 2024 even though commits continue, and Wayland window tracking is a known weak spot on Linux (unverified).
Full screen recording (Recall-style) is a privacy and trust liability for a consumer companion; recommend activity metadata (app, title, URL, duration) by default and opt-in screenshots only.

## 4. Voice stack

### 4.1 Orchestration frameworks

| Project | Stars | License (real) | Last push | Latest | Fit |
|---|---|---|---|---|---|
| [Pipecat](https://github.com/pipecat-ai/pipecat) | 15.9k | BSD-2-Clause | 2026-09-25 | v1.11.0 (2026-09-18) | Recommended server voice pipeline |
| [LiveKit Agents](https://github.com/livekit/agents) + [LiveKit server](https://github.com/livekit/livekit) | 14.4k + 21.1k | Apache-2.0 | 2026-09-25 | agents 1.8.2 | Recommended WebRTC transport; agents framework is an equal alternative |
| [TEN Framework](https://github.com/TEN-framework/ten-framework) | 11.1k | Apache-2.0 plus Agora restrictions | 2026-09-24 | n/a | Avoid |
| [Vocode](https://github.com/vocodedev/vocode-core) | 3.8k | MIT | 2024-11-15 | stale | Dead |
| [Unmute (Kyutai)](https://github.com/kyutai-labs/unmute) | 1.5k | MIT | 2026-09-09 | n/a | Reference for STT+LLM+TTS cascade |

Pipecat is a Python frame-pipeline framework with plug-in STT, LLM, TTS, and transports; it reached 1.x and ships the open Smart Turn model.
Smart Turn v3.2 is BSD-2, about 8 MB int8 on CPU, 10 to 100 ms inference, 23 languages including Hindi, Bengali, and Marathi but not Nepali ([smart-turn](https://github.com/pipecat-ai/smart-turn)).
LiveKit's turn detector is under the "LiveKit Model License", supports 14 languages including Hindi but not Nepali ([HF card](https://huggingface.co/livekit/turn-detector)); check its terms before using it outside LiveKit Agents.
TEN Framework's LICENSE adds Agora conditions to Apache-2.0: you may not host it on end-user devices, including mobile, and may not deploy it in a way that competes with Agora (LICENSE file, read 2026-09-25); that disqualifies it for pa-sakha.

### 4.2 Wake word

| Project | Stars | License | Last push | Notes |
|---|---|---|---|---|
| [openWakeWord](https://github.com/dscripka/openWakeWord) | 2.8k | Code Apache-2.0, bundled models CC BY-NC-SA 4.0 | 2025-12-30 | Custom models trained from synthetic TTS data |
| [microWakeWord](https://github.com/OHF-Voice/micro-wake-word) | 0.9k | Apache-2.0 | 2026-07-06 | TFLite Micro, runs on ESP32-S3; tiny and power-efficient |
| [Porcupine](https://github.com/Picovoice/porcupine) | 4.9k | SDK Apache-2.0, but engine requires a paid AccessKey | 2026-09-10 | Free tier ended 2026-06-30 |
| sherpa-onnx keyword spotting | 15k (repo) | Apache-2.0 | 2026-09-22 | Open-vocabulary KWS on iOS/Android/desktop (unverified quality) |

Picovoice confirmed its Free Tier is discontinued and free AccessKeys stop working after 2026-06-30; "the SDK does not run without a valid key" and no non-commercial tier is planned ([Home Assistant community, 2026-06-04](https://community.home-assistant.io/t/fyi-picovoice-confirmed-free-tier-accesskeys-will-stop-working-after-june-30-2026/1012744)).
Porcupine also validates keys against Picovoice servers ([Picovoice FAQ](https://picovoice.ai/docs/faq/general/)), which is a dependency and privacy concern for an always-listening feature.
openWakeWord's code is Apache-2.0 but its pre-trained models are CC BY-NC-SA 4.0 ([README](https://github.com/dscripka/openWakeWord)), so pa-sakha must train its own "Hello Sakha" model; its target is under 5% false rejects and under 0.5 false accepts per hour.
Custom training uses Piper-generated synthetic speech; community reports it is weaker on non-English wake phrases than Porcupine, so budget for real recordings of Nepali and Indian English accents.
Recommendation: train a custom openWakeWord or microWakeWord model on synthetic plus crowd-recorded "Hello Sakha" samples, run it on-device, and gate with Silero VAD.

### 4.3 VAD, STT, TTS, and speech-to-speech models

| Component | Project | Stars | License | Last push | Notes |
|---|---|---|---|---|---|
| VAD | [Silero VAD](https://github.com/snakers4/silero-vad) | 10.3k | MIT | 2026-09-23 | v6.2.3; the default choice everywhere |
| STT | [whisper.cpp](https://github.com/ggml-org/whisper.cpp) | 53.9k | MIT | 2026-09-24 | v1.9.4; runs on desktop and mobile |
| STT | [faster-whisper](https://github.com/SYSTRAN/faster-whisper) | 25.6k | MIT | 2025-11-19 | CTranslate2; slowing maintenance |
| STT | [Moonshine](https://github.com/moonshine-ai/moonshine) | 11.1k | MIT (legacy non-English non-streaming models are non-commercial) | 2026-08-31 | v2 streaming (Feb 2026), 8 languages, per-language models |
| STT/TTS | [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) | 15k | Apache-2.0 | 2026-09-22 | One runtime for ASR, TTS, KWS, diarization on mobile |
| STT | [Kyutai STT](https://github.com/kyutai-labs/delayed-streams-modeling) | 3k | Apache-2.0 code | 2026-01-26 | English and French only |
| TTS | [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) | 9k | Apache-2.0 weights | 2025-08-06 | 82M params; includes Hindi, no Nepali (language list unverified) |
| TTS | [Piper (piper1-gpl)](https://github.com/OHF-Voice/piper1-gpl) | 5.7k | GPL-3.0 | 2026-09-17 | Original MIT repo archived; has a Nepali voice |
| TTS | [Kyutai Pocket TTS](https://github.com/kyutai-labs/pocket-tts) | 9.7k | MIT | 2026-09-25 | 100M params, real-time on CPU (Jan 2026) |
| TTS | [Sesame CSM](https://github.com/SesameAILabs/csm) | 14.7k | Apache-2.0 | 2025-05-27 | 1B, English, needs CUDA, no Maya/Miles voices released |
| TTS | [Chatterbox](https://github.com/resemble-ai/chatterbox) | 26.6k | MIT | 2026-07-21 | High quality, GPU |
| S2S | [Moshi](https://github.com/kyutai-labs/moshi) | 11.2k | Apache-2.0 code | 2026-09-09 | Full-duplex; research-grade for a product |
| S2S | [Ultravox](https://github.com/fixie-ai/ultravox) | 4.6k | MIT code | 2025-12-12 | Speech-in LLM; weights inherit base model license |
| S2S | [Qwen3-Omni](https://github.com/QwenLM/Qwen3-Omni) | 4k | Apache-2.0 | 2026-04-23 | Open omni model; heavy |

Piper's original repo `rhasspy/piper` (MIT) is archived and development moved to `OHF-Voice/piper1-gpl`, which is GPL-3.0 (GitHub API).
Shipping the new Piper engine inside a closed app triggers GPL obligations; running Piper-format VITS voices through sherpa-onnx (Apache-2.0) avoids the engine license, but each voice model has its own license to check.
Piper does have a Nepali (`ne`) voice folder ([piper-voices](https://huggingface.co/rhasspy/piper-voices/tree/main)), which is rare and valuable.
Kyutai open-sourced TTS and Unmute on 2025-07-03 (32 users at 350 ms on one L40S) and the STT models are English and French only ([Kyutai on X](https://x.com/kyutai_labs/status/1940767331921416302), [Kyutai STT](https://kyutai.org/stt/)).
Moonshine v2 (Feb 2026) is a streaming encoder that does most of its work while the user speaks ([arXiv 2602.12241](https://arxiv.org/abs/2602.12241)); its language set does not include Nepali (unverified).
Sesame CSM is a base audio generator, English-only, CUDA-only, with no text generation and no released production voices ([README](https://github.com/SesameAILabs/csm)); it is not a ready product voice.
Nepali reality check: Whisper-family models are the only mainstream open STT covering Nepali, and quality is likely weak without fine-tuning (unverified; see the voice research doc).
For pa-sakha's first market, plan a cloud STT/TTS vendor for quality plus a fine-tuned Whisper or sherpa-onnx model for offline and cost fallback.

## 5. Agent frameworks and MCP

### 5.1 Frameworks

| Framework | Stars | License | Latest release | Language | Fit |
|---|---|---|---|---|---|
| [LangGraph](https://github.com/langchain-ai/langgraph) | 42.3k | MIT | 1.2.12 (2026-09-21) | Py/JS | Mature graph state machines, durable checkpoints |
| [Pydantic AI](https://github.com/pydantic/pydantic-ai) | 20.2k | MIT | v2.50.0 (2026-09-25) | Py | Typed tools, model-agnostic, Logfire tracing |
| [OpenAI Agents SDK](https://github.com/openai/openai-agents-python) | 29.7k | MIT | v0.22.3 | Py/JS | Good realtime voice agent support; still 0.x |
| [Claude Agent SDK (Py)](https://github.com/anthropics/claude-agent-sdk-python) | 8.2k | MIT wrapper | v0.2.159 | Py/TS | Claude Code harness; TS package is under Anthropic Commercial Terms |
| [Mastra](https://github.com/mastra-ai/mastra) | 28.3k | Apache-2.0 except `ee/` dirs | @mastra/core 1.71.0 | TS | Best TS option; has observational memory |
| [Google ADK](https://github.com/google/adk-python) | 21.6k | Apache-2.0 | v2.9.2 | Py | Solid, Gemini-leaning |
| [Agno](https://github.com/agno-agi/agno) | 42.3k | Apache-2.0 | v3.0.11 | Py | Fast-moving, batteries included |
| [CrewAI](https://github.com/crewAIInc/crewAI) | 59k | MIT | 1.15.22 | Py | Role-based multi-agent; less control |
| [smolagents](https://github.com/huggingface/smolagents) | 29.5k | Apache-2.0 | v1.26.0 (2026-05) | Py | Code-agent research; slowing |
| [DSPy](https://github.com/stanfordnlp/dspy) | 38.3k | MIT | 3.4.0 (2026-09-25) | Py | Prompt/program optimization for self-improvement loops |

The Claude Agent SDK TypeScript repository's LICENSE says "All rights reserved. Use is subject to Anthropic's Commercial Terms of Service" (LICENSE.md, read 2026-09-25); it is free to use with Anthropic's API but it is not open source and ties the harness to one vendor.
Mastra's `ee/` directories (auth, agent-builder, editor) are under a separate enterprise license (LICENSE file).
Opinion: frameworks are the least differentiated layer; pick one that is typed, model-agnostic, and debuggable, and keep business logic in plain functions so the framework is replaceable.
pa-sakha does not need an "actor mesh plus LangGraph" as the Antigravity draft proposed; a single async Python service with a durable job queue and one agent loop per request is enough for the first year.
DSPy is the relevant tool for the founder's "self-improvement loops": it optimizes prompts and few-shot examples against a metric, which is safer than letting the agent rewrite its own instructions freely.

### 5.2 MCP ecosystem

The MCP spec version 2026-07-28 made the protocol core stateless (requests land on any server instance), hardened OAuth (RFC 9207 issuer validation, Client ID Metadata Documents instead of Dynamic Client Registration), added multi round-trip requests for mid-call user input, header-based routing, list caching with TTLs, and graduated Tasks to an official extension ([MCP blog, 2026-07-28](https://blog.modelcontextprotocol.io/posts/2026-07-28/)).
Roots, Sampling, Logging, and the legacy HTTP+SSE transport are deprecated with at least 12 months of support.
The official registry ([registry.modelcontextprotocol.io](https://registry.modelcontextprotocol.io/), [repo](https://github.com/modelcontextprotocol/registry), 7.3k stars) launched in preview on 2025-09-08; no GA announcement was found as of this writing.
The reference servers repo (90.6k stars) is moving from MIT to Apache-2.0 (LICENSE file).
MCP governance reportedly moved to a Linux Foundation hosted foundation in late 2025 (unverified in this pass).
Fit: use MCP as pa-sakha's internal connector contract so first-party connectors and third-party remote servers look the same to the agent.
Do not let users install arbitrary MCP servers or skills in the consumer product; the OpenClaw skill-malware episode shows why.
Combine with tool retrieval (surface 5 to 10 relevant tools per turn) once the connector count grows.

## 6. Local and embedded databases

| DB | Stars | License (real) | Last push / release | Status | Fit |
|---|---|---|---|---|---|
| [Kuzu](https://github.com/kuzudb/kuzu) | 4k | MIT | archived 2025-10-10 | Dead; team acqui-hired by Apple | Do not use |
| [LadybugDB](https://github.com/LadybugDB/ladybug) | 1.8k | MIT | v0.20.4 (2026-09-10) | Active Kuzu fork, 20+ releases since Nov 2025 | Only if an embedded graph is truly needed |
| [RyuGraph](https://github.com/predictable-labs/ryugraph) | 146 | MIT | last push 2026-01-20 | Stalled fork | Avoid |
| [FalkorDB](https://github.com/FalkorDB/FalkorDB) | 6.3k | SSPL-1.0 | v4.20.7 | Active | Server graph option; SSPL is a SaaS risk |
| [sqlite-vec](https://github.com/asg017/sqlite-vec) | 8.1k | Apache-2.0 / MIT | v0.1.9 (2026-03-31), 0.1.10 alphas | Pre-1.0, single maintainer | On-device vector index; acceptable at personal scale |
| [LanceDB](https://github.com/lancedb/lancedb) | 11.5k | Apache-2.0 | v0.39.0 (2026-09-17) | Active, company-backed | On-device vector store alternative; Lance Graph in development |
| [DuckDB](https://github.com/duckdb/duckdb) | 41.7k | MIT | v1.5.5 (2026-07-22) | Very mature | Analytics over activity logs |
| [SurrealDB](https://github.com/surrealdb/surrealdb) | 33.1k | BSL 1.1 (no Database-as-a-Service) | v3.1.6 | Active | Avoid for core; BSL |
| [PGlite](https://github.com/electric-sql/pglite) | 16.1k | Apache-2.0 | 0.5.8 (2026-08-26) | Pre-1.0 | Postgres in WASM; same schema as server |
| [libSQL](https://github.com/tursodatabase/libsql) | 17.2k | MIT | server release 2025-02 | Maintenance mode as Turso rewrites | Avoid new adoption |
| [Turso (Rust rewrite)](https://github.com/tursodatabase/turso) | 24.4k | MIT | v0.7.2 (2026-07-30) | Beta | Watch; not production for pa-sakha yet |
| [SQLCipher](https://github.com/sqlcipher/sqlcipher) | 7.3k | BSD-3 | 2026-09-15 | Mature | Encrypted local SQLite |

Kuzu: repo archived 2025-10-10; Apple acquired the team, confirmed via a European Commission filing in February 2026 ([gdotv, 2026-05-28](https://gdotv.com/blog/kuzu-legacy-embedded-graph-database-landscape/), [The Data Quarry](https://thedataquarry.com/blog/from-kuzu-to-ladybug/)).
LadybugDB is the community successor, repositioned as a "graph lakehouse" interoperating with DuckDB, Arrow, and Parquet ([LadybugDB](https://ladybugdb.com/)); Graphiti already marks its Kuzu backend deprecated.
Other successors listed by gdotv: Lance Graph (by ex-Kuzu staff at LanceDB), Raphtory, TuringDB, and FalkorDBLite.
Opinion: a personal knowledge graph for one user is small (thousands to low hundreds of thousands of facts); a `facts` table with `valid_from`, `valid_to`, `recorded_at`, and entity foreign keys in SQLite or Postgres covers the bi-temporal need without a graph engine.
Add a graph DB only if multi-hop queries become a proven bottleneck.
On the server, Postgres + pgvector (Hindsight's choice) is the boring, scalable default; on device, SQLite (SQLCipher) + sqlite-vec or LanceDB.

## 7. Desktop and mobile shells

| Shell | Stars | License | Latest | Notes |
|---|---|---|---|---|
| [Tauri](https://github.com/tauri-apps/tauri) | 111k | Apache-2.0 / MIT | v2.11.6 (2026-09-19); v3.0.0-alpha.2 (2026-09-21) | Small binaries, Rust core; v3 alpha just started |
| [Electron](https://github.com/electron/electron) | 123k | MIT | v44.4.5 (2026-09-23) | Heavy but most predictable across OSes |
| [Flutter](https://github.com/flutter/flutter) | 179k | BSD-3 | active | Omi's mobile app uses it |
| [React Native](https://github.com/react/react-native) | 127k | MIT | v0.87.1 (2026-08-26) | New Architecture default; repo moved to `react/` org |
| [Expo](https://github.com/expo/expo) | 52k | MIT | active | Best RN DX; native modules via Expo Modules |
| [Compose Multiplatform](https://github.com/JetBrains/compose-multiplatform) | 19.4k | Apache-2.0 | v1.12.1 (2026-09-22) | Kotlin-first; iOS stable (unverified date) |

Tauri v2 desktop is mature and has official global-shortcut, autostart, and positioner plugins, all desktop-only; biometric, deep-link, store, SQL, stronghold, and updater also run on Android and iOS ([plugin table](https://v2.tauri.app/plugin/)).
Tauri has no official microphone or audio plugin; audio capture would be done in Rust (for example with `cpal`, unverified choice) or in the webview.
Tauri mobile has no tray, menu, or global shortcut, and its mobile support is described as newer and less mature than desktop ([Tauri docs](https://v2.tauri.app/plugin/global-shortcut/), [rustify](https://rustify.rs/articles/rust-tauri-v2-desktop-app-tutorial-2026)).
A Tauri 3.0 alpha started shipping on 2026-09-13 (GitHub releases), so a v2 to v3 migration will land during pa-sakha's first year; budget for it.
Always-on-top, transparent, frameless windows for a Grammarly-like floating bubble are supported in Tauri's window config (unverified per-OS quirks, especially on Linux Wayland compositors and macOS full-screen spaces).
Mobile recommendation: do not use Tauri for mobile, because wake word, background audio, BLE, and OS assistant integrations all need deep native code.
React Native + Expo shares TypeScript with a Tauri web UI and has on-device inference options such as [react-native-executorch](https://github.com/software-mansion/react-native-executorch) (MIT, 1.7k stars).
Flutter is a proven fallback (Omi), and KMP/Compose is attractive if the team is Kotlin-heavy.
Beware [Cactus](https://github.com/cactus-compute/cactus) (on-device inference for mobile): its license only grants use to organizations with under $2M in funding and under $2M revenue and terminates automatically when either threshold is crossed (LICENSE file, read 2026-09-25).

## 8. Other supporting OSS worth knowing

Local LLM runtimes: [llama.cpp](https://github.com/ggml-org/llama.cpp) (MIT, 129k), [Ollama](https://github.com/ollama/ollama) (MIT, 182k), [MLC LLM](https://github.com/mlc-ai/mlc-llm) (Apache-2.0, 23k) are all permissive and active.
PII: [Presidio](https://github.com/data-privacy-stack/presidio) (MIT, 11k) moved from the `microsoft` org to `data-privacy-stack` (GitHub redirect observed 2026-09-25).
Sync: [Electric](https://github.com/electric-sql/electric) (Apache-2.0), [Zero](https://github.com/rocicorp/mono) (Apache-2.0), [Automerge](https://github.com/automerge/automerge) (MIT), [Yjs](https://github.com/yjs/yjs), [Evolu](https://github.com/evoluhq/evolu) (MIT, E2E encrypted local-first), and [PowerSync](https://github.com/powersync-ja/powersync-service) (license NOASSERTION; check terms before use).
Evals and observability: [Langfuse](https://github.com/langfuse/langfuse) (MIT core, `ee/` separate, copyright now ClickHouse, Inc. per LICENSE), [promptfoo](https://github.com/promptfoo/promptfoo) (MIT), [DeepEval](https://github.com/confident-ai/deepeval) (Apache-2.0), [Inspect](https://github.com/UKGovernmentBEIS/inspect_ai) (MIT), [Phoenix](https://github.com/Arize-ai/phoenix) (Elastic License 2.0, fine internally, not as a hosted service).
Memory benchmarks: [LongMemEval](https://github.com/xiaowu0162/LongMemEval) (MIT, ICLR 2025) and [LoCoMo](https://github.com/snap-research/locomo) (no license declared, last push 2024-08; check before redistributing).

## 9. Corrections to the prior "Antigravity" draft (OSS-related only)

| Draft choice | Status in Sept 2026 | Correction |
|---|---|---|
| KuzuDB bi-temporal KG | Archived 2025-10-10, Apple acquired team | Bi-temporal facts table in SQLite/Postgres; LadybugDB only if needed |
| Porcupine wake word (implied) | Free tier ended 2026-06-30, keys phone home | Custom openWakeWord or microWakeWord model |
| Silero VAD v5 | v6.2.3 is current | Use v6 |
| sqlite-vec | Still 0.1.x, alpha tags | Fine at personal scale; keep LanceDB as fallback |
| LangGraph + actor mesh | Overengineered for year one | One agent service; framework as thin layer |
| Tauri v2 + Svelte 5 | Valid for desktop; v3 alpha started | Keep for desktop, not mobile |
| Llama 3.2 / Qwen 2.5 local SLMs | Superseded model generations (unverified exact successors here) | Re-select on-device models at build time |
| Redis semantic cache | Low value for a personal assistant (queries rarely repeat across users) | Skip initially; use provider prompt caching |
| LanceDB + DuckDB + sqlite-vec + Kuzu together | Four stores on device is too many | SQLite(+vec) on device, Postgres(+pgvector) on server, DuckDB only for analytics |

## 10. Build vs borrow matrix

Legend for license risk: Low = MIT/Apache/BSD/MPL; Medium = copyleft or custom terms that need care; High = would force source disclosure or block commercial use.

| Subsystem | Recommended OSS component | Why | License risk | Fallback |
|---|---|---|---|---|
| Voice pipeline (server) | Pipecat (BSD-2) over LiveKit server (Apache-2.0) WebRTC | Frame-based pipeline, vendor-neutral STT/LLM/TTS plugins, open Smart Turn, 1.x and very active | Low | LiveKit Agents 1.8 (Apache-2.0); avoid TEN (on-device ban) |
| VAD and turn-taking | Silero VAD v6 (MIT) + Smart Turn v3.2 (BSD-2) | Tiny, CPU-friendly, multilingual; Hindi/Bengali present, Nepali to fine-tune | Low | LiveKit turn detector (LiveKit Model License, check terms) |
| STT | Cloud vendor for quality; whisper.cpp (MIT) or sherpa-onnx (Apache-2.0) on device | Whisper family is the only broad open option covering Nepali | Low | Moonshine v2 (MIT) for English low latency; faster-whisper on server |
| TTS | Cloud vendor for quality; Kokoro (Apache-2.0) or Pocket TTS (MIT) offline for English/Hindi; Nepali via Piper-format voice run in sherpa-onnx | Permissive, CPU-capable | Medium for Piper engine (GPL-3.0) and per-voice licenses | Commission or fine-tune a Nepali voice |
| Wake word | Custom "Hello Sakha" model with openWakeWord (Apache code) or microWakeWord (Apache) | Only permissive path now that Porcupine free tier is gone | Low for code; High if you ship openWakeWord's bundled NC models | Porcupine paid license; sherpa-onnx KWS |
| Memory (canonical store) | Build: per-user markdown vault (Karpathy LLM wiki + OpenClaw layout) + bi-temporal facts table | This is the product's moat and is simple to own | None | basic-memory design as reference only (AGPL) |
| Memory (retrieval/consolidation engine) | Evaluate Hindsight (MIT, Postgres+pgvector) on pa-sakha's own eval set | Retain/recall/reflect maps to the founder's layered memory; permissive; fits Postgres | Low | Mem0 (Apache-2.0); Graphiti (Apache-2.0) if a graph DB is accepted |
| Persona / self-improvement | Build, borrowing Letta core-memory blocks, Hermes skill loop, DSPy optimization | Must be gated by evals; Skill Misevolution paper shows unsafe drift | Low | Letta server (Apache-2.0) |
| Orchestration | Pydantic AI (MIT) in a single async Python service | Typed tool calls, model-agnostic, good tracing, fast release cadence | Low | LangGraph 1.2 (MIT); Mastra (Apache-2.0 minus `ee/`) if the backend is TS |
| Connectors | MCP (2026-07-28 spec) as internal contract; first-party connectors for Google, Microsoft, WhatsApp-style channels | Stateless spec suits multi-tenant scale; registry still preview | Low | Direct REST integrations behind the same tool interface |
| Productivity capture | ActivityWatch (MPL-2.0) watchers + own browser extension | Proven local activity data with REST API | Low (file-level copyleft) | Own lightweight watcher; never Screenpipe (commercial license) |
| Desktop shell | Tauri v2 (Apache/MIT) with a transparent always-on-top bubble window | Small footprint, Rust core for audio and wake word, global shortcut plugin | Low | Electron (MIT) if Linux/Wayland overlay or audio issues bite |
| Mobile shell | React Native + Expo (MIT) with native modules for wake word, audio, background | Shares TS with desktop web UI; deep native access | Low | Flutter (BSD-3), proven by Omi; KMP/Compose if Kotlin team |
| On-device DB | SQLite via SQLCipher (BSD-3) + sqlite-vec (Apache/MIT) | One encrypted file, tiny, adequate at personal scale | Low | LanceDB (Apache-2.0); PGlite (Apache-2.0) for schema parity |
| Server DB | Postgres + pgvector | Boring, scalable, what Hindsight and most memory engines target | Low | Add graph DB (Neo4j or LadybugDB) only if multi-hop proves necessary; avoid SSPL FalkorDB and BSL SurrealDB for core |
| Sync | Build a simple server-authoritative event log with per-device SQLite cache; Automerge (MIT) for concurrent markdown edits | Few sync engines fit "markdown vault + facts table" cleanly | Low | Electric (Apache-2.0) or Evolu (MIT, E2E); check PowerSync terms |
| Local LLM | llama.cpp (MIT) desktop, ExecuTorch/react-native-executorch (MIT) or MLC (Apache) mobile | Permissive, active | Low | Ollama for dev; avoid Cactus (funding-capped license) |
| Evals and tracing | Langfuse (MIT core) self-hosted + promptfoo (MIT) + own memory eval set; LongMemEval as regression | Permissive, self-hostable, covers traces and red-teaming | Low (Phoenix is ELv2, internal only) | Inspect (MIT), DeepEval (Apache-2.0) |

## 11. Recommendations for pa-sakha

1. Own the memory representation, borrow the machinery.
The per-user markdown vault plus a bi-temporal facts table is the product, and no OSS package should own its schema.
2. Run a 2-week memory bake-off on a private eval set of 200 to 500 pa-sakha-style questions with one fixed judge: full-context baseline, filesystem agent, Hindsight, Mem0, and Graphiti.
Pick on accuracy, cost per user per month, and latency, not on vendor leaderboards.
3. Copy OpenClaw's memory file conventions and pre-compaction flush, and Hermes' skill loop, but put every self-written skill behind an eval gate and a user-visible change log.
4. Treat licenses as architecture: ban AGPL, SSPL, BSL, Screenpipe's license, TEN, Cactus, and openWakeWord's bundled models from the shipped product via a CI license scanner from day one.
5. Train the "Hello Sakha" wake word in-house now; it is a long-lead item needing real accent data from Nepal and India.
6. Plan Nepali speech as a first-class workstream: open models largely skip Nepali, so it is both a gap and a moat for a Nepal-based team.
7. Keep the agent framework thin and replaceable; Pydantic AI or LangGraph are both fine, and switching later must cost days, not months.
8. Tauri for desktop, React Native + Expo for mobile, and accept that wake word and audio need native code on both.

## 12. Explicit risks

- License drift: 2026 already saw Screenpipe relicense and Picovoice end its free tier; any VC-backed "open" dependency can change terms. Mitigation: pin versions, prefer foundation-governed or Apache/MIT projects with many contributors.
- Hype-driven dependencies: OpenClaw and Hermes have hundreds of thousands of stars but release daily and carry real CVEs; avoid deep coupling.
- Benchmark theater: memory vendors' numbers are not comparable; decisions made on them will be wrong.
- Single-maintainer risk: sqlite-vec (pre-1.0, one maintainer) and ActivityWatch (no tagged release since Oct 2024) could stall; keep abstraction boundaries so they can be swapped.
- Tauri 3 migration and Tauri mobile immaturity could cost engineering time in year one.
- Self-improvement loops can learn unsafe behaviors (arXiv 2608.12851); require evals, rollback, and human review for persona and skill changes.
- Nepali language coverage in open voice models is thin; quality in the home market may lag English unless the team invests in data.
