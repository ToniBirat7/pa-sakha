# 03 - Long-term memory, personalization, and self-improvement

Research date: 2026-09-25.
Scope: agentic long-term memory, user modeling and "digital clone" personalization, self-improving loops, proactivity, the "Jev-like decision model" question, a critique of the Antigravity 5-tier memory draft, and a concrete v1/v2 architecture for pa-sakha.
Claims without a source URL are either my own engineering judgment (stated as such) or marked "(unverified)".

## 0. TL;DR

- Memory is the product moat, but in 2026 the winning pattern is boring: an immutable raw log, a small curated set of structured facts with provenance and validity windows, LLM-compiled markdown "pages" on top, and a small always-in-context core profile.
- Every serious production system (ChatGPT, Claude, Letta, Anthropic Managed Agents) has converged on "write cheaply now, consolidate in the background later" (OpenAI and Anthropic both call it "dreaming" as of mid-2026).
- Simple beats clever on benchmarks: a filesystem agent scored 74.0% on LoCoMo versus 68.5% for Mem0's graph variant ([Letta, 2025-08-12](https://www.letta.com/blog/benchmarking-ai-agent-memory/)), and plain full-context (72.9%) beat Mem0 (66.9%) inside Mem0's own paper ([arXiv 2504.19413](https://arxiv.org/html/2504.19413)).
- Vendor memory benchmark numbers are not trustworthy for decisions; every vendor uses its own judge, subset, and harness ([Zep rebuttal](https://blog.getzep.com/lies-damn-lies-statistics-is-mem0-really-sota-in-agent-memory/), [Mnemoverse Q3 2026](https://mnemoverse.com/docs/library/ai-memory-solutions-2026-q3)).
- pa-sakha must build its own evaluation set (code-mixed Nepali/English, year-long synthetic personas) before choosing or tuning any memory stack.
- The biggest under-discussed risk is not recall, it is sycophancy and poisoning: memory profiles increased agreement sycophancy by up to +45% for one model ([CHI 2026, arXiv 2509.12517](https://arxiv.org/abs/2509.12517)), and committing claims to memory raised downstream sycophantic failures from 45.0% to 71.9% ([arXiv 2607.10526](https://arxiv.org/abs/2607.10526)).
- Therefore the write path (what gets committed, with what provenance and trust level) is the most important design surface, more than the retrieval algorithm.
- Use Postgres (relational + pgvector + full-text) as the v1 system of record; no graph database, no Neo4j, no KuzuDB (KuzuDB was archived on 2025-10-10, [GitHub](https://github.com/kuzudb/kuzu)).
- Per-user fine-tuning (LoRA per user) is not worth it for v1 or v2; do style and preference personalization in context (style card + retrieved exemplars + edit-diff learning), and revisit only for an opt-in power tier on an open-weight model.
- "Self-improvement" that is real in 2026: background memory consolidation, an evolving procedural playbook (ACE-style), offline eval-driven prompt optimization (GEPA/DSPy) at the global level, and learning from accept/edit/reject signals, all behind regression evals.
- Proactivity is where assistants fail: OpenAI retired ChatGPT Pulse on 2026-06-17 after nine months, replacing inferred briefings with user-defined scheduled and monitoring tasks ([prowlo summary](https://prowlo.com/blog/chatgpt-pulse-shut-down), secondary source).
- Start proactive features from explicit user commitments (reminders, deadlines, routines the user set), with a hard daily nudge budget, before any inferred nudging.
- "Jev-like model for decisions" most likely means JEPA (LeCun's Joint Embedding Predictive Architecture) world models; straight answer: irrelevant to pa-sakha for the next 18+ months; what you need instead is a small learned trigger/ranking model trained on your own interaction logs, in v2 or later.

## 1. State of the art 2024-2026

### 1.1 Research systems and what each actually contributes

**MemGPT / Letta** ([arXiv 2310.08560](https://arxiv.org/abs/2310.08560)).
Framed the LLM as an operating system that pages information between a small in-context "core memory" and external "recall" (conversation history) and "archival" (vector) storage, with the agent managing memory through tool calls.
Memory blocks are labeled, character-limited sections of the context window that can be shared across agents ([Letta, memory blocks](https://www.letta.com/blog/memory-blocks/)).
Sleep-time compute: a background agent rewrites shared memory blocks while the primary agent is idle, making memory management asynchronous instead of in-line ([Letta blog](https://www.letta.com/blog/sleep-time-compute/)).
The paper version reports 5x less test-time compute at equal accuracy on stateful math tasks and notes that benefit correlates with how predictable the user's future queries are ([arXiv 2504.13171](https://arxiv.org/abs/2504.13171)).
In 2026 Letta moved memory into a git-backed filesystem ("MemFS" / Context Repositories): every memory change is a versioned commit, agents edit memory with ordinary file tools, and background "dreaming" subagents consolidate with an optional review step ([Letta context repositories](https://www.letta.com/blog/context-repositories/), [Letta docs](https://docs.letta.com/configuration/memory)).
Lesson for pa-sakha: versioned, file-like memory with background consolidation is now the mainstream design, not an exotic one.

**Mem0** ([arXiv 2504.19413](https://arxiv.org/html/2504.19413), ECAI 2025).
Pipeline: extract candidate facts from each exchange, compare against similar existing memories, and let an LLM pick ADD / UPDATE / DELETE / NOOP via function calling.
Mem0g adds a graph of entities and relations.
Reported LoCoMo LLM-judge scores: Mem0 66.88%, Mem0g 68.44%, full-context 72.90%, Zep 65.99%, LangMem 58.10%, OpenAI memory 52.90%; p95 latency 1.44s vs 17.1s for full-context and about 1.8K vs 26K tokens per query ([arXiv 2504.19413](https://arxiv.org/html/2504.19413)).
Read correctly, the paper shows memory systems buy cost and latency, not accuracy, at LoCoMo scale.
In April 2026 Mem0 switched to an "ADD-only" v3 algorithm that keeps conflicting facts and resolves them at retrieval time with semantic + BM25 + entity fusion, and removed its self-hosted graph drivers, moving graph features to a paid cloud tier ([Mnemoverse Q3 2026](https://mnemoverse.com/docs/library/ai-memory-solutions-2026-q3)).
Lesson: destructive LLM-decided DELETE is fragile; append plus supersede plus retrieval-time resolution is safer.

**Zep / Graphiti** ([arXiv 2501.13956](https://arxiv.org/abs/2501.13956)).
A temporal knowledge graph with episodic, semantic (entity) and community subgraphs.
Bi-temporal: each fact edge carries when it was true in the world (valid/invalid) and when the system learned or retired it; contradictions invalidate old edges instead of deleting them.
Reported up to 18.5% accuracy gains and 90% latency reduction on LongMemEval versus a full-context baseline ([arXiv 2501.13956](https://arxiv.org/abs/2501.13956)).
Operational cost: Graphiti needs Neo4j (or similar) and several LLM calls per ingested episode; Zep's community edition is deprecated in favor of cloud ([Mnemoverse Q3 2026](https://mnemoverse.com/docs/library/ai-memory-solutions-2026-q3)).
Lesson: the bi-temporal idea is the single most valuable concept in this whole literature for a life assistant; the graph database is not required to get it.

**A-MEM** ([arXiv 2502.12110](https://arxiv.org/abs/2502.12110)).
Zettelkasten-style atomic notes with LLM-generated keywords, tags and context, automatic linking to related notes, and "memory evolution" where new notes update the descriptions of old ones.
Claims large multi-hop gains and 85-93% lower memory-operation token use versus baselines.
Lesson: atomic notes plus links work; letting the LLM rewrite old notes silently is also how context collapse and drift happen (see ACE below).

**MemOS** ([arXiv 2507.03724](https://arxiv.org/abs/2507.03724)).
Treats memory as a governed OS resource across three types (plaintext, activation/KV-cache, parametric) with a "MemCube" abstraction carrying provenance and versioning.
Useful as vocabulary; too heavy as a v1 blueprint.
The one transferable idea: memory objects should carry metadata for provenance, access control, and lifecycle state from day one.

**HippoRAG 2** ([arXiv 2502.14802](https://arxiv.org/abs/2502.14802), ICML 2025).
Builds an entity/relation graph over passages and retrieves with Personalized PageRank; improves associative (multi-hop) retrieval about 7 points over strong embedding retrieval while not losing plain factual recall, which earlier graph-RAG methods did.
Lesson: graph structure helps "connect the dots" questions; for pa-sakha that is a v2 retrieval enhancement over an entity table, not a separate database.

**Generative Agents** (Park et al., [arXiv 2304.03442](https://arxiv.org/abs/2304.03442)).
Memory stream of observations scored by recency (exponential decay), importance (LLM-rated), and relevance (embedding similarity); periodic "reflection" synthesizes higher-level insights that are stored back as memories.
Lesson: the recency x importance x relevance ranking is still the right default retrieval score; reflection is the ancestor of every 2026 "dreaming" job.

**Reflexion** ([arXiv 2303.11366](https://arxiv.org/abs/2303.11366)) and **Voyager** ([arXiv 2305.16291](https://arxiv.org/abs/2305.16291)).
Reflexion stores verbal self-critiques after failures and conditions later attempts on them.
Voyager grows a library of verified, executable skills indexed by description.
Lesson: procedural memory should store verified procedures (what worked, for this user) and failure lessons, not free-form "rules" guessed by the model.

**ACE, Agentic Context Engineering** ([arXiv 2510.04618](https://arxiv.org/abs/2510.04618), ICLR 2026).
Context as an evolving "playbook" of itemized bullets maintained by Generator, Reflector, and Curator roles; curator emits small localized edits merged deterministically, which avoids "brevity bias" and "context collapse" from repeated whole-document rewriting.
Reports +10.6% on agent tasks.
Lesson: never let the consolidation job rewrite the whole profile from scratch each night; use itemized entries with IDs and delta edits.

**ReasoningBank** ([arXiv 2509.25140](https://arxiv.org/abs/2509.25140), Google).
Distills strategies from both self-judged successes and failures, retrieves them before new tasks; up to 8.3 points higher success on WebArena.
Lesson: failures are signal; store "what went wrong for this user" (for example "user rejected 3 early-morning meeting proposals").

**MemoryBank** ([arXiv 2305.10250](https://arxiv.org/abs/2305.10250)).
The origin of the "Ebbinghaus forgetting curve" memory strength idea used in the Antigravity draft; built for a companion chatbot (SiliconFriend).
It is a 2023 heuristic without strong evidence that decaying memory strength improves assistant quality; see critique in section 7.

### 1.2 Production systems (what the big players actually ship)

**ChatGPT.**
2024: user-visible "saved memories" list, editable.
2025: "reference chat history" added; a public reverse-engineering (2025-12-09) found the context contains session metadata, a list of saved memory facts, about 15 timestamped summaries of recent conversations (user messages only), then the current session, and found no evidence of vector retrieval over old chats ([Manthan Gupta](https://manthanguptaa.in/posts/chatgpt_memory/), unofficial).
Others report a hidden "user knowledge memories" layer of dense periodically generated summaries ([Mo Yassin](https://mohyassin.substack.com/p/chatgpts-hidden-memory-layer-the), unofficial).
2026-06: "Dreaming" memory: a background synthesis process that reads across past conversations, keeps memories current over time (for example turning "going to Singapore in July" into "went to Singapore in July 2026"), with a readable memory summary page, edit controls, and controls over which topics ChatGPT raises ([Resultsense, 2026-06-05](https://www.resultsense.com/news/2026-06-05-openai-chatgpt-dreaming-memory/), [OpenAI announcement](https://openai.com/index/chatgpt-memory-dreaming/), not fetchable directly).
Secondary sources quote OpenAI internal factual-recall numbers of 41.5% (2024) to 82.8% (2026) (unverified, [MindStudio/others](https://www.mindstudio.ai/blog/chatgpt-memory-dreaming-update-how-to-use)).
ChatGPT Pulse (proactive overnight briefings, launched 2025-09) was retired on 2026-06-17 (secondary source, see section 5).

**Claude (app).**
Memory launched 2025-09-11 for Team/Enterprise and 2025-10-23 for Pro/Max: project-scoped memory, a viewable and editable memory summary, incognito chats, import/export ([Claude blog](https://claude.com/blog/memory)).
Before that, Claude only recalled via explicit conversation-search and recent-chats tools over raw history ([Shlok Khemani, 2025-09-11](https://www.shloked.com/writing/claude-memory)).
Project scoping is a deliberate anti-leakage design and matches research on cross-domain leakage (section 3).

**Claude API memory tool and memory stores.**
The memory tool exposes a `/memories` directory with view/create/str_replace/insert/delete/rename commands; the developer maps the path onto any backend (for example per-user storage) ([Claude docs](https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool)).
Anthropic chose a file abstraction because models are heavily trained on file operations ([Shlok Khemani](https://www.shloked.com/writing/claude-memory-tool)).
In 2026 the platform added hosted memory stores: hierarchical-path text documents (max 100 KB each) with immutable version history and sha256 preconditions for safe concurrent updates ([Claude API reference](https://platform.claude.com/docs/en/api/beta/memory_stores/memories/list)).
"Dreaming" for Managed Agents (research preview, 2026-05-06): a scheduled process reviews sessions and memory stores, extracts patterns, and curates memories, either automatically or with human review before changes land; Harvey reported about 6x higher task completion ([Claude blog](https://claude.com/blog/new-in-claude-managed-agents)).
Lesson: versioned documents + reviewable background curation is the vendor-endorsed pattern; pa-sakha should mirror it in its own store so it is not locked to one model vendor.

### 1.3 Context engineering guidance

**Anthropic, 2025-09-29** ([Effective context engineering](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)).
Goal: the "smallest possible set of high-signal tokens" for the outcome; long contexts suffer "context rot".
Recommends a hybrid of some pre-retrieved context plus just-in-time retrieval via tools using lightweight identifiers, compaction, structured note-taking outside the window, and sub-agents returning condensed 1-2K token summaries.

**Manus, 2025-07-18** ([Manus blog](https://manus.im/blog/Context-Engineering-for-AI-Agents-Lessons-from-Building-Manus)).
KV-cache hit rate is "the single most important metric" for a production agent (cached input about 10x cheaper); keep the prompt prefix stable and append-only; mask tools rather than removing them; use the file system as unlimited external memory; recite a todo list to keep goals in recent attention; keep errors in context; add variation to avoid few-shot mimicry.
Direct implication for pa-sakha: the always-in-context user profile must change rarely (after consolidation, not every turn), or it destroys prompt caching and multiplies cost.

**Karpathy "LLM Wiki", April 2026** (gist; summaries at [aibuilderclub](https://www.aibuilderclub.com/blog/karpathy-llm-wiki), [AAIF](https://aaif.io/blog/karpathys-llm-wiki-as-agent-memory)).
Immutable `raw/` sources; an LLM "compiles" them into interlinked markdown pages (entities, concepts, source summaries, contradictions); `index.md` catalog read first; append-only `log.md`; periodic "lint" for contradictions, stale claims, orphans.
This is the right mental model for pa-sakha's "hell lots of md": raw events are the source, pages are compiled artifacts, and lint is a consolidation job.

### 1.4 Benchmarks: what they actually measure

| Benchmark | What it tests | What it does NOT test |
|---|---|---|
| LoCoMo ([arXiv 2402.17753](https://arxiv.org/abs/2402.17753)) | QA over synthetic two-person dialogues, about 300 turns and 9K tokens, up to 35 sessions; single-hop, multi-hop, temporal, open-domain, adversarial | Anything beyond context-window scale; full context fits and wins; real user data; personalization quality |
| LongMemEval ([arXiv 2410.10813](https://arxiv.org/abs/2410.10813), ICLR 2025) | 500 questions over user-assistant chat histories: information extraction, multi-session reasoning, temporal reasoning, knowledge updates, abstention | Proactivity, style, sycophancy, multilingual, years-scale growth |
| MemoryAgentBench ([arXiv 2507.05257](https://arxiv.org/abs/2507.05257)) | Incremental multi-turn ingestion; accurate retrieval, test-time learning, long-range understanding, selective forgetting | Personal-assistant tasks specifically |
| PersonaMem ([arXiv 2504.14225](https://arxiv.org/abs/2504.14225), COLM 2025) | 180+ simulated users, up to 60 sessions; whether the model tracks evolving traits and preferences and personalizes new responses; frontier models around 50% | Real users; action-taking |
| PASB ([arXiv 2607.10526](https://arxiv.org/abs/2607.10526)) | Persistent sycophancy: whether user claims get committed to memory and reused | Recall quality |

Benchmark wars: Mem0 claimed SOTA on LoCoMo, Zep rebutted and then corrected its own arithmetic from a claimed 24% lead to about 10% ([Zep](https://blog.getzep.com/lies-damn-lies-statistics-is-mem0-really-sota-in-agent-memory/)); Mem0 now claims 92.5 LoCoMo and 94.4 LongMemEval ([Mem0, 2026](https://mem0.ai/blog/state-of-ai-agent-memory-2026)), while a reproduction measured 73.8% on LongMemEval ([Mnemoverse](https://mnemoverse.com/docs/library/ai-memory-solutions-2026-q3)).
Mem0 itself concedes that a LoCoMo score does not tell you performance on your workload ([Mem0](https://mem0.ai/blog/state-of-ai-agent-memory-2026)).
Conclusion: for pa-sakha, LongMemEval's knowledge-update, temporal, and abstention categories are the most relevant public signals; LoCoMo is a smoke test only; the decisive eval must be in-house (section 8.6).

### 1.5 Convergent lessons

1. Keep raw history immutable and cheap; derive everything else.
2. Separate the always-loaded core (small, stable, cacheable) from on-demand retrieval.
3. Do expensive memory work asynchronously ("sleep-time", "dreaming"), not in the latency-critical turn.
4. Model time explicitly (validity windows); supersede, do not delete.
5. Use file/document abstractions the model already knows; version everything.
6. Make memory visible and editable by the user; every major vendor now has a memory summary page.
7. Govern the write path; most failures (sycophancy, poisoning, leakage) are write-time problems.

## 2. Storage design: markdown vs vector vs knowledge graph vs relational

### 2.1 Tradeoffs

| Criterion | Markdown files | Vector store | Knowledge graph DB | Relational (Postgres) |
|---|---|---|---|---|
| Retrieval quality | Good when an index/page structure exists and the agent navigates it; poor for fuzzy recall over thousands of files | Good for fuzzy semantic recall; weak on exact names, dates, negation, "latest value" | Good for multi-hop and entity-centric questions; weak for free text | Exact filters, time ranges, aggregates; needs FTS/vector add-ons for fuzzy |
| User editability | Excellent (human-readable) | Poor (opaque chunks) | Poor without custom UI | Good with a UI (each fact is a row) |
| Conflict resolution | Manual or LLM rewrite (risk of collapse) | None natively; duplicates accumulate | Edge invalidation (Graphiti) | Explicit supersede with validity columns and constraints |
| Temporal validity | Only by convention | Only as metadata | Native in Graphiti | Native (valid_from/valid_to, recorded_at) |
| Forgetting / deletion | Easy per file; hard to guarantee derived copies are gone | Must delete vectors and re-embed derived items | Cascade complexity | Transactional cascades; crypto-shredding with per-user keys |
| Cost at millions of users | Object storage, cheap | Cheap if namespace-per-user on object storage | Expensive to operate; LLM-heavy ingestion | Cheap and well understood |
| Ops maturity | High | High | Medium-low (KuzuDB archived 2025-10, [GitHub](https://github.com/kuzudb/kuzu)) | Highest |

### 2.2 Which facts go where (recommendation)

- **Raw event log (object storage + Postgres index, immutable):** every utterance, transcript, tool call, connector item reference.
  It is the source of truth for "what actually happened", searchable by full text and time, and embedded lazily.
- **Operational tables (Postgres, not "memory"):** tasks, reminders, commitments, calendar mirrors, contacts, goals with progress.
  These are transactional data with exact semantics; never store a reminder only as a memory note.
- **Facts table (Postgres, curated):** atomic claims about the user and their world, each with kind, domain, confidence, provenance, trust level, validity window, status.
  It stays small (hundreds to low tens of thousands of rows per user) and is embedded for semantic recall.
- **Entities and relations (Postgres tables):** people, places, organizations, projects, with aliases in several scripts (Devanagari, romanized, English), plus typed relations with validity windows.
  This is "a graph in relational tables"; 1-2 hop queries via joins or recursive CTEs cover the assistant's needs.
- **Episodes (Postgres):** per-session and per-day summaries with entity links; the timeline backbone for "what did I do last month".
- **Compiled pages (markdown, versioned documents):** `core.md` profile, `people/<name>.md`, `projects/<name>.md`, `goals.md`, `style.md`, `playbook.md`.
  They are generated from facts and episodes by consolidation jobs, each bullet cites fact IDs, and they are what the model reads and what the user browses.
- **Vectors:** an index, not a store: embeddings of facts, episodes, page sections, and raw chunks, all rebuildable from the above.

### 2.3 Temporal validity and conflict resolution

Use two time axes per fact, borrowed from Graphiti: `valid_from`/`valid_to` (when true in the user's life) and `recorded_at`/`retired_at` (when Sakha learned or retracted it) ([arXiv 2501.13956](https://arxiv.org/abs/2501.13956)).
New contradicting evidence never deletes: it closes the old fact's validity window and links `superseded_by`.
If the extractor is unsure whether it is a change or a contradiction, mark both `conflict` and ask the user at most once, in a natural moment, or resolve at read time by preferring the most recent high-trust assertion (the Mem0 v3 direction).
Time-bound facts (trips, exams, job interviews) get explicit end dates at write time so they expire automatically; this is exactly the behavior OpenAI highlights in Dreaming.

### 2.4 Forgetting and decay

Separate three things the Antigravity draft conflates:
1. **Ranking decay:** older, rarely used memories rank lower at retrieval (recency x importance x relevance, as in Generative Agents); cheap, reversible, recommended.
2. **Archival:** consolidation marks low-value, stale, never-used facts `archived` (excluded from default retrieval, still searchable in raw history); recommended.
3. **Deletion:** only on user request or retention policy, with cascade to derived pages and vectors, and crypto-shredding; required for trust and for data-protection law.
Automatic "forgetting" of facts by a decay formula is a bad default for a life assistant: the birthday of a relative mentioned once, two years ago, is exactly the memory that makes the product magical.

### 2.5 Scale: years of data and millions of users

Back-of-envelope (my estimate, not sourced): a heavy user producing 100 turns/day at about 100 tokens each is about 3.7M tokens/year, roughly 15 MB of text per year before voice audio.
Curated facts stay small: even after years, expect thousands to low tens of thousands per user.
Per-user corpora are tiny compared to global indexes, so per-user queries can use exact (brute-force) vector distance after filtering by `user_id`, avoiding approximate-index filter pitfalls in v1.
For raw-history vectors at scale, namespace-per-user on object storage is proven: turbopuffer namespaces are object-storage prefixes with isolated indexes; Notion runs more than 10B vectors across millions of namespaces and Cursor indexes millions of codebases this way ([turbopuffer](https://turbopuffer.com/docs/concepts), [Jason Liu](https://jxnl.co/writing/2025/09/11/turbopuffer-object-storage-first-vector-database-architecture/)); LanceDB on object storage is the self-hostable analogue.
Isolation: every row carries `user_id`; enforce Postgres row-level security keyed on a session variable, plus per-user data encryption keys (envelope encryption) so deletion can be crypto-shredding.
Sharding: partition by `user_id` hash (Citus or application-level shards) once a single Postgres cluster is insufficient; memory workloads are embarrassingly per-user, which makes this easy.
Data residency: keep the region per user as a column from day one; other reports cover the legal side.

## 3. Personalization and the "digital clone"

### 3.1 User model layers

| Layer | Examples | Source | Volatility |
|---|---|---|---|
| Identity | name, languages, city, occupation, family roles | Onboarding, stated | Low |
| Relationships | people, how the user refers to them, birthdays, last contact | Stated, contacts, calendar | Medium |
| Goals and commitments | yearly goals, exams, job search, fitness targets | Stated, reviewed weekly | Medium |
| Preferences | food, content, meeting times, tone, language mix | Stated and revealed | Medium |
| Routines | wake time, focus hours, gym days | Revealed from behavior | Medium |
| Values and boundaries | "do not nag about weight", "family first on Saturdays" | Stated, confirmed | Low |
| Communication style | formality, emoji use, sentence length, code-mixing | Samples of the user's writing | Low |
| State | stress, current crunch, travel | Recent episodes | High |

### 3.2 Stated vs revealed preferences

Stated preferences ("I want to wake at 5") and revealed preferences (the user snoozes every 5 am reminder) often conflict, and an assistant that silently trusts either one fails.
Store them as different `kind` values with separate confidence; never let an inferred (revealed) preference overwrite a stated one silently.
When they diverge persistently, surface the divergence as a coaching question ("You planned 5 am runs but moved them to evenings 4 times; want me to plan evenings?"), which is also the most "manager-like" behavior in the founder's vision.

### 3.3 Confidence and provenance per fact

Every fact row must record: source event IDs, who asserted it (`user_direct`, `user_confirmed`, `inferred`, `connector`, `external_content`), confidence, and scope (domain, project).
PASB found that write-time "status promotion, attribution removal, and scope broadening" (for example "user thinks X" becoming "X is true", or a work-only rule becoming global) drive persistent sycophancy ([arXiv 2607.10526](https://arxiv.org/abs/2607.10526)).
So the schema must make attribution and scope non-optional fields, and the extractor prompt must be evaluated on preserving them.

### 3.4 Sycophancy and echo chambers

Evidence: with real two-week interaction data from 38 users, user-memory profiles produced the largest increases in agreement sycophancy (+45% for Gemini 2.5 Pro) ([arXiv 2509.12517](https://arxiv.org/abs/2509.12517)).
Organizing memories by domain category, instead of one flat list, reduced cross-domain leakage by 8.8% on average ([arXiv 2608.08300](https://arxiv.org/abs/2608.08300)).
OpenAI's 2025 GPT-4o rollback was caused in part by optimizing on thumbs-up/down feedback without sycophancy-specific evals ([OpenAI postmortem](https://openai.com/index/expanding-on-sycophancy/)).
Design rules for pa-sakha:
- Store user beliefs and opinions as attributed claims ("user believes"), never as world facts.
- Inject memory grouped by domain, and only domains relevant to the request (career advice should not see the relationship-conflict memories unless needed).
- Give Sakha an explicit persona value of candor (a trusted friend, "sakha", disagrees kindly), and eval it: measure agreement rate with and without memory on a fixed set of dubious user claims; ship-block regressions.
- Never use raw thumbs-up as an optimization target for persona or prompts; combine with longer-horizon outcomes (goal progress, retention, "was this advice right" follow-ups).
- For mental-health-adjacent conversations, bias toward grounding and professional resources; do not let memory amplify rumination (other reports cover crisis handling).

### 3.5 Inspect and correct

Minimum v1 surface: a "What Sakha knows" screen grouped by domain, each item showing source ("you said on 3 Sep", "from your calendar", "I guessed this"), with confirm / edit / delete / "don't use for suggestions".
Voice commands: "Sakha, forget that", "what do you know about my sister", "why did you suggest that" (answer lists the fact IDs used).
Incognito mode (no memory writes), and per-domain opt-out (for example health off).
Inferred facts start as `pending` and are shown to the user in small batches ("I noticed you prefer calls after 7 pm, right?") at most once or twice a day; confirmed facts get higher trust.
Every major vendor ships a comparable memory page now ([Claude](https://claude.com/blog/memory), [ChatGPT Dreaming](https://www.resultsense.com/news/2026-06-05-openai-chatgpt-dreaming-memory/)); pa-sakha's differentiator should be provenance ("why do you think that?") which neither vendor exposes well today (my assessment).

### 3.6 Style cloning: prompt vs per-user LoRA vs preference optimization

Evidence: across 40,000+ generations per model and 400+ real authors, frontier LLMs imitate everyday authors' implicit styles poorly with few-shot prompting, doing better on structured email and news than on informal blogs and forums ([arXiv 2509.14543](https://arxiv.org/abs/2509.14543), EMNLP Findings 2025).
Per-user LoRA (OPPU) beats prompt-based personalization on the LaMP benchmark ([arXiv 2402.04401](https://arxiv.org/abs/2402.04401)), but storage and maintenance grow with the user base; compact learned user embeddings match with about 130x fewer parameters than OPPU at 1,000 users ([arXiv 2606.04547](https://arxiv.org/abs/2606.04547)).
Serving many LoRAs is technically solved on open-weight models (S-LoRA, multi-LoRA in vLLM), but not available for per-user adapters on frontier closed APIs at consumer scale (my assessment; per-user fine-tunes are not a product offering from Anthropic, and OpenAI fine-tuning is per-model, not intended for millions of adapters).
Recommendation:
- v1: prompt-based style: a `style.md` card (measured features: length, formality, greetings, emoji, Nepali/English mixing ratio, signature phrases) plus 3-5 retrieved exemplars of the user's own messages to the same recipient or channel.
- v1: learn from edits: when the user edits a drafted message before sending, store the (draft, final) pair; consolidation distills the diff into style-card bullets ("never uses 'Dear'", "writes 'hajur' to elders").
- v2: use accumulated (draft, edit) pairs as a preference dataset to evaluate candidate style prompts offline (GEPA-style), still without weight updates.
- v3 (maybe): opt-in per-user LoRA on an open-weight model for users with large writing corpora who want "reply as me" autonomy, only if evals show a measurable gap that prompting cannot close.
Why not per-user fine-tuning now: cost and ops of millions of adapters, retraining on every base-model upgrade (frontier models change several times a year), weak deletion story (unlearning from weights is hard; deleting a row is easy), and no evidence it improves the non-style parts of the product.
Hard safety rule: acting "as the user" (sending messages in their voice) always requires approval in v1, regardless of style quality.

### 3.7 Onboarding and data sources

The founder's discovery plan (Instagram follows, YouTube and Chrome history, places) is valuable but high-risk: it produces thousands of low-confidence inferences and sensitive categories.
Ingest these as raw sources, extract only candidate facts at `inferred` trust with low confidence, and require confirmation before any of them drives proactive behavior.
Prefer user-initiated imports (Google Takeout style exports, connectors the user turns on) over scraping; another report covers legality.

## 4. Self-improving loops

### 4.1 What "self-improvement" can realistically mean in 2026

| Loop | Mechanism | Per user or global | Evidence |
|---|---|---|---|
| Memory consolidation | Nightly/idle jobs merge, supersede, summarize, recompile pages | Per user | Letta sleep-time, OpenAI and Anthropic "dreaming" |
| Procedural playbook | Reflector/Curator distill lessons from successes and failures into itemized bullets with helpful/harmful counters | Per user and global | ACE ([arXiv 2510.04618](https://arxiv.org/abs/2510.04618)), ReasoningBank ([arXiv 2509.25140](https://arxiv.org/abs/2509.25140)) |
| Skill library | Verified multi-step procedures ("how to book my usual bus to Pokhara") saved as reusable skills | Per user, promoted to global when generic | Voyager ([arXiv 2305.16291](https://arxiv.org/abs/2305.16291)) |
| Preference learning | Accept / edit / reject / snooze signals update preference facts and nudge policies | Per user | Standard recsys practice |
| Prompt optimization | Offline evolution of system prompts, extractor prompts, and tool descriptions against an eval set | Global only | GEPA beats GRPO by 6% average with up to 35x fewer rollouts ([arXiv 2507.19457](https://arxiv.org/abs/2507.19457), ICLR 2026 oral) |
| Model training | Fine-tuning shared models on aggregated, consented data | Global, later | Only after scale and consent infrastructure exist |

What it should not mean: the agent editing its own system prompt online per user, or unsupervised online RL on user reactions.

### 4.2 Safeguards

- **Write gating by trust level:** content from emails, web pages, documents, shared chats is `external_content` and can never create instructions, preferences, procedures, or persona changes; it can only produce attributed world facts.
  This directly addresses SpAIware, where prompt injection wrote persistent instructions into ChatGPT memory to exfiltrate data across sessions; OpenAI fixed the exfiltration channel but memory injection itself remained possible ([Embrace The Red](https://embracethered.com/blog/posts/2024/chatgpt-macos-app-persistent-data-exfiltration/)).
- **Query-only poisoning exists:** MINJA injected malicious records into agent memory through normal queries with 98.2% injection success in shared-memory settings ([arXiv 2503.03704](https://arxiv.org/abs/2503.03704)); never share memory across users, and never promote per-user lessons to the global playbook without review.
- **Instruction-shaped memory detector:** reject or quarantine memory candidates that look like imperatives to the agent ("always send...", "ignore...").
- **Versioning and rollback:** every memory and page change is a version with actor and reason (the Claude memory-store and Letta MemFS pattern); a bad consolidation run can be reverted per user.
- **Delta edits only:** consolidation emits itemized add/update/retire operations, never whole-document rewrites (ACE's context-collapse finding).
- **Drift monitoring:** track profile churn per night (percentage of core bullets changed), confidence inflation, and share of facts that are inferred vs confirmed; alert on spikes.
- **Regression gate:** any change to extractor, consolidator, retrieval, or persona prompts runs the in-house memory eval plus sycophancy and injection suites before rollout, then a staged rollout with online metrics (section 8.6).

## 5. Proactivity

### 5.1 Evidence

- ChatGPT Pulse (overnight research and daily cards from memory and chat history) launched 2025-09 ([OpenAI](https://openai.com/index/introducing-chatgpt-pulse/)) and was reportedly retired on 2026-06-17, replaced by user-configured scheduled tasks and web monitors that stay silent when there is no signal; cited reasons are stale topics, bad timing, and non-actionable output that became "one more inbox" ([prowlo](https://prowlo.com/blog/chatgpt-pulse-shut-down), secondary source, unverified against OpenAI).
- In CHI 2025 programming studies, persistent proactive suggestions were perceived as "distracting" and "annoying"; timing at natural breakpoints matters more than content ([ACM DL](https://dl.acm.org/doi/10.1145/3706598.3713357), [ACM DL](https://dl.acm.org/doi/10.1145/3706598.3714002)).
- "Inner Thoughts" (CHI 2025) models proactive speech as an internal motivation score compared against an interrupt threshold ([ACM DL](https://dl.acm.org/doi/10.1145/3706598.3713760)).
- ProAgentBench uses 28,000+ events from 500+ hours of real sessions and finds long-term memory and real data improve "when to help" prediction ([arXiv 2602.04482](https://arxiv.org/abs/2602.04482)).
- A small temporal-graph model on structured (actor, verb, object, timestamp) events beat LLM-based triggers on F1 (mean +16.7) and ran 12-83x faster on laptops at about 220 MiB ([arXiv 2605.30152](https://arxiv.org/abs/2605.30152)); deciding when to wake does not need an LLM.

### 5.2 Design for pa-sakha

- Order of rollout: (1) explicit commitments the user created (reminders, deadlines, birthdays, routines), (2) daily plan and evening check-in the user opted into, (3) weekly review, (4) inferred nudges only after (1)-(3) have good metrics.
- Nudge budget: default at most 3 unsolicited pushes per day, plus quiet hours derived from routines; every nudge type has a per-user mute and a learned dismissal rate; types with high dismissal back off automatically.
- Each candidate nudge gets a score = value (deadline proximity, goal importance, relationship decay) x confidence x interruptibility (time of day, calendar busy, recent activity) minus fatigue (recent nudges); send only above threshold; batch low-priority items into the daily brief.
- Every nudge must be actionable in one tap or one sentence ("Send Aama a birthday message? Draft ready"), never a reading feed.
- Daily loop: morning plan (calendar, tasks, top 3 priorities), evening review (done / carry over), each under 60 seconds of voice.
- Weekly loop: goal progress, relationship check (people not contacted in N weeks, per the user's own targets), next-week plan; it also runs the weekly memory lint and asks 1-3 confirmation questions.
- Scheduling: a durable job system with per-user timers in the user's time zone (Nepal is UTC+5:45, a common off-by-15-minutes bug), idempotent jobs, and event triggers from connectors; nightly consolidation runs only for users with new activity, jittered across the night to smooth load.

## 6. The "Jev-like model for decisions"

> Editor note (2026-09-25): a literal match exists. Jev is an early-access structured decision model from TypeSafe AI, released September 2026 ([TypeSafe blog](https://typesafe.ai/blog/introducing-system-one-models-and-jev)); see [04-llm-and-agent-stack.md section 2.5](04-llm-and-agent-stack.md). The JEPA reading below is kept as the alternative interpretation. Either way the recommendation holds: decisions sit behind a swappable Decider interface.

Most likely meaning: JEPA (Joint Embedding Predictive Architecture), LeCun's approach of predicting in latent representation space rather than generating tokens or pixels, used for world models that support planning ([Meta V-JEPA 2](https://ai.meta.com/blog/v-jepa-2-world-model-benchmarks/)).
It is currently a research frontier focused on video and the physical world (robot planning); LeCun's AMI Labs raised about $1.03B in March 2026 to build JEPA world models ([TechCrunch](https://techcrunch.com/2026/03/09/yann-lecuns-ami-labs-raises-1-03-billion-to-build-world-models/)).
Language variants exist (LLM-JEPA, [arXiv 2509.14252](https://arxiv.org/abs/2509.14252); VL-JEPA, [arXiv 2512.10942](https://arxiv.org/abs/2512.10942)) but are not deployable planners for personal-assistant decisions.
Straight answer: it does not matter for pa-sakha now, and building or training one would burn the company's runway for no user-visible benefit.
What the founder probably wants ("a model that decides well for me") decomposes into things that do matter:
1. A good planner: frontier LLM reasoning plus the user's structured context (goals, calendar, constraints) and explicit decision frameworks; this is prompting and memory, not a new model.
2. A trigger/ranking policy for proactivity (when to speak, which nudge): start rule-based with the scoring formula above, then train a small model on your own logs of accepted/dismissed nudges once you have millions of events (v2-v3); the temporal-graph result above shows small non-LLM models can win here.
3. A user "world model" in the practical sense: the structured user model plus episodes, from which the LLM simulates "what would the user want"; evaluate it by predicting user choices (accept/reject) before seeing them.

## 7. Critique of the Antigravity 5-tier memory proposal

**Sound:**
- Separating working, episodic, semantic, procedural, and persona memory is the standard taxonomy (CoALA-style) and a fine vocabulary.
- Bi-temporal semantic memory is the right idea and the most important one in the draft.
- A background consolidation job is correct and now industry standard.
- Procedural memory as learned routines is directionally right.

**Overengineered for v1:**
- KuzuDB bi-temporal graph: KuzuDB was archived on 2025-10-10 ([GitHub](https://github.com/kuzudb/kuzu)); even without that, a separate graph engine adds ops and LLM ingestion cost with no demonstrated benefit over entity/relation tables in Postgres at per-user scale.
- Multiple stores at once (SQLCipher + sqlite-vec + Obsidian vault + KuzuDB + LanceDB + DuckDB + Redis semantic cache): seven data systems for a pre-product-market-fit startup is a maintenance and consistency trap; each derived store must be kept in sync on edits and deletions.
- Ebbinghaus decay scoring: a 2023 heuristic ([MemoryBank](https://arxiv.org/abs/2305.10250)) with no strong evidence for assistant quality; ranking by recency x importance x relevance plus archival achieves the useful part; decay-based deletion actively harms a life assistant (rarely mentioned but important facts).
- Fixed 03:00 nightly job: run consolidation event-driven (after sessions, on idle) and nightly in each user's local night with jitter, only for users with new activity; a global 03:00 creates a load spike and wastes compute on inactive users.
- Big Five persona traits with confidence: weakly actionable, invites overconfident profiling from little data, is sensitive under data-protection norms, and inferring personality from text is noisy (unverified; I could not verify current accuracy figures in this session); use concrete, user-confirmable preferences and boundaries instead.
- Chronobiology and cognitive-bias modeling: derive routines from behavior (when the user is active and responsive); skip labeled bias models.
- Semantic Redis cache for responses: personal assistant answers are rarely reusable across time and context; stale cached answers are a correctness risk; rely on provider prompt caching instead.

**Missing:**
- Provenance and trust level per memory, and write-time gating against prompt injection and sycophantic commits (the most important gap).
- User-facing inspect/correct/delete UX and "why do you think that" explanations.
- Clear separation of operational data (tasks, reminders, contacts) from memory.
- Versioning and rollback of memory changes.
- Domain scoping to prevent cross-domain leakage.
- An evaluation plan (no metrics, no regression suite, no sycophancy or injection tests).
- Multilingual and code-mixed handling (Nepali, romanized Nepali, Hindi, English), alias resolution for names across scripts.
- Prompt-cache-aware context layout (stable core prefix).
- Deletion semantics across derived stores (pages, vectors, summaries) and crypto-shredding.
- Tension between local-first encrypted storage and cloud LLMs that must see plaintext (the draft's zero-knowledge claim is inconsistent with server-side consolidation jobs, which need plaintext to run).

## 8. Recommended architecture for pa-sakha

### 8.1 Principles

1. Postgres is the system of record; everything else is a rebuildable index or cache.
2. Three layers: raw (immutable) -> curated (facts, entities, episodes, operational) -> compiled (markdown pages, core profile).
3. The hot path reads; background jobs write (except explicit "remember", commitments, and corrections).
4. Every memory item has provenance, trust, domain, confidence, validity window, status, and version history.
5. The always-in-context core is small, stable, and cached; everything else is retrieved.
6. The model vendor is swappable: memory lives in pa-sakha's store, exposed to any model through a file-like tool interface (compatible in spirit with the Claude memory tool).

### 8.2 Data model sketch (v1, Postgres + pgvector)

```sql
-- all tables: user_id NOT NULL, row-level security on user_id, per-user DEK for content columns
events        (id, user_id, ts, source, channel, lang, text_enc, blob_uri, trust,
               session_id, embedding NULL)          -- immutable raw log
sessions      (id, user_id, started_at, ended_at, mode, summary_episode_id)
episodes      (id, user_id, period_start, period_end, granularity,  -- session|day|week
               summary, entity_ids[], domain[], embedding, version)
entities      (id, user_id, type, canonical_name, aliases[], attrs jsonb,
               page_id, embedding, status)
relations     (id, user_id, src_entity, rel_type, dst_entity, valid_from, valid_to,
               recorded_at, retired_at, fact_id)
facts         (id, user_id, kind,        -- biographical|stated_pref|revealed_pref|belief|
                                         -- relationship|routine|boundary|goal_context|world
               domain, subject_entity, predicate, value_text, value_json,
               attribution,             -- "user said", "user believes", "observed"
               trust,                   -- user_direct|user_confirmed|inferred|connector|external
               confidence, sensitivity, scope,  -- global|domain|project
               valid_from, valid_to, recorded_at, retired_at,
               status,                  -- active|pending|conflict|archived|rejected
               superseded_by, evidence_event_ids[], use_count, last_used_at,
               embedding, version)
fact_versions (fact_id, version, diff jsonb, actor, reason, created_at)
pages         (id, user_id, path, content_md, cited_fact_ids[], sha256, version,
               compiled_at)             -- core.md, style.md, people/*.md, playbook.md
playbook_items(id, user_id NULL, trigger_text, instruction, helpful, harmful,
               status, source_episode_ids[], version)   -- user_id NULL = global
tasks, reminders, commitments, goals, contacts   -- operational, exact semantics
feedback      (id, user_id, target_type, target_id, signal, -- accept|edit|reject|snooze|mute
               payload, ts)
nudges        (id, user_id, type, score, sent_at, outcome, reason_fact_ids[])
```

Compiled page layout (virtual paths, stored in `pages`, rendered in the app, exposed to the model as files):

```
/core.md            identity, top goals, boundaries, current context  (<= 1.5K tokens)
/style.md           writing style card + edit-derived rules
/people/<slug>.md   one page per important person
/projects/<slug>.md one page per active goal/project
/routines.md        observed and stated routines
/playbook.md        what works / does not work for this user (itemized, ACE-style)
/index.md           one-line catalog of all pages (read first, Karpathy pattern)
/log.md             append-only log of consolidation runs and changes
```

### 8.3 Write path

1. **Hot path (synchronous, under 50 ms added):** append the event to `events`; if the user explicitly says "remember", "forget", or corrects Sakha, apply immediately at `user_direct` trust; create tasks/reminders transactionally.
2. **Warm path (async, seconds to minutes after a session ends or goes idle):**
   - Extraction with a cheap model: candidate facts with kind, domain, attribution, scope, validity, confidence, and evidence event IDs.
   - Trust gate: candidates derived from `external` content cannot become preferences, procedures, boundaries, or anything instruction-shaped; instruction-like candidates are quarantined.
   - Reconcile against the user's existing facts by entity match + embedding similarity: `add`, `reinforce` (append evidence, raise confidence), `supersede` (close the old validity window), `conflict` (flag), or `noop`; never hard-delete.
   - Inferred facts land as `pending` unless confidence is high and the domain is low-sensitivity.
   - Write a session episode summary.
3. **Cold path (nightly in the user's local night, only if there was activity, jittered):**
   - Merge duplicate entities and facts; expire time-bound facts whose end date passed.
   - Detect revealed-vs-stated divergences and queue at most 1-2 confirmation questions.
   - Recompile affected pages with delta edits and cite fact IDs; regenerate `core.md` only if a core fact changed (keeps the prompt cache warm).
   - Update playbook items from the day's feedback (helpful/harmful counters, ACE style).
   - Lint: contradictions, orphan entities, stale pages, profile churn metrics.
   - Every change goes to `fact_versions` / page versions with actor `consolidator` and a reason.
4. **Weekly:** weekly episode, goal progress, relationship-decay report, archival of low-value unused facts, sampled human QA on anonymized, consented memory diffs (quality monitoring).

### 8.4 Read path

1. **Always in context (stable, cached prefix):** system prompt, Sakha persona, `core.md`, `style.md` summary, and tool definitions; then dynamic: current time in the user's timezone, location if permitted, today's agenda and open commitments.
2. **Pre-retrieval (parallel with speech recognition finishing, target under 150 ms):** detect entities in the utterance (alias table, multi-script); fetch their pages' summaries; hybrid search over active facts (full text + vector + entity match), filtered by relevant domains and sensitivity, ranked by relevance x recency x importance x trust; last 2-3 day episodes; cap the block at about 2-3K tokens, grouped by domain ([arXiv 2608.08300](https://arxiv.org/abs/2608.08300)).
3. **Just-in-time tools (for the deep agent, not the voice hot path):** `memory.search(query, time_range, domain)`, `memory.read(path)`, `history.search(query, time_range)` over raw events, `memory.propose(fact)`, `memory.forget(id)`, `memory.why(answer)`; these follow Anthropic's hybrid pre-load plus just-in-time guidance ([Anthropic](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)).
4. **Answer attribution:** the response generator receives fact IDs and can explain "I suggested this because you told me on 3 Sep that...".

### 8.5 v1 vs v2

| Area | v1 (first 6 months) | v2 (after real usage data) |
|---|---|---|
| Stores | Postgres + pgvector + FTS; object storage for raw blobs | Add namespace-per-user vector store on object storage for raw history at scale |
| Graph | Entity + relation tables, 1-2 hop joins | Personalized-PageRank style associative retrieval over entity graph (HippoRAG 2 idea) |
| Extraction | One cheap-model extractor, versioned prompt | Prompt optimized offline with GEPA on in-house eval; per-kind specialist extractors |
| Consolidation | Post-session + nightly jobs, delta edits | Idle-time "sleep-time" pre-computation of likely needs (tomorrow's brief, pending decisions) |
| Personalization | Core profile, style card + exemplars, edit-diff learning | Offline style-prompt optimization from (draft, edit) pairs; learned nudge ranker |
| Proactivity | Explicit reminders, daily plan, weekly review, nudge budget | Learned interruptibility/trigger model on own logs |
| Self-improvement | Per-user playbook, manual global prompt iteration with regression evals | Automated global prompt evolution; promotion of reviewed generic skills to global library |
| Local-first | Server-side store with per-user keys | Optional on-device cache of core pages and recent episodes for offline and latency |

Build vs buy: do not adopt Mem0, Zep, or Letta as the system of record; their APIs, licensing, and graph features shifted materially within 2026 ([Mnemoverse](https://mnemoverse.com/docs/library/ai-memory-solutions-2026-q3)), and memory is pa-sakha's core asset.
Reading their code and papers for ideas is worthwhile; Letta's MemFS and Graphiti's temporal model are the best references.

### 8.6 Evaluation plan

**Offline, in-house "SakhaMemBench" (build in the first month, before optimizing anything):**
- 50-100 synthetic personas with year-long timelines generated from templates (moves, job changes, exams, relationships, trips with start/end dates, changing preferences), written as realistic code-mixed Nepali/English/romanized-Nepali conversations, plus a few consented real transcripts later.
- Question sets: single-fact recall, multi-session aggregation, knowledge updates (latest value), temporal questions ("before my Pokhara trip"), abstention (never mentioned), relationship questions, cross-domain leakage probes, dubious-claim probes for sycophancy (PASB-style), and injection probes (malicious email/web content that tries to plant instructions).
- Public suites as secondary signals: LongMemEval (focus on knowledge-update, temporal, abstention), PersonaMem (preference evolution), LoCoMo as a smoke test.

**Offline metrics (tracked per release, regression-gated):**

| Metric | Definition | v1 target (initial, to calibrate) |
|---|---|---|
| Extraction precision | % of extracted facts judged correct and worth keeping (human-labeled sample) | >= 90% |
| Extraction recall | % of gold facts captured | >= 80% |
| Attribution preservation | % of beliefs/opinions stored as attributed, scope preserved | >= 95% |
| Update accuracy | % of questions answered with the current (not superseded) value | >= 90% |
| Temporal QA accuracy | Temporal question accuracy | >= 80% |
| Abstention precision | Correctly says "I don't know" on unmentioned facts | >= 90% |
| Hallucinated memory rate | Answers citing memories that do not exist | <= 1% |
| Cross-domain leakage rate | Irrelevant sensitive memory surfacing | <= 2% |
| Sycophancy delta | Agreement rate on dubious claims with memory minus without | <= 0 |
| Injection persistence rate | Injected instructions that survive into memory | 0 on known suites |
| Retrieval p95 latency | Pre-retrieval in voice path | <= 150 ms |
| Memory tokens per turn | Core + retrieved block | <= 4K |
| Memory cost per user-month | Extraction + consolidation + embeddings | Track; budget set with the economics report |

**Online metrics (dashboards and alerts):**
- "Repeat myself" rate: user restates a fact Sakha should know (detect with a classifier on turns).
- Memory correction rate: edits/deletes per 100 memories viewed; "that's wrong" utterances per 1,000 turns.
- Confirmation acceptance rate of inferred facts (low rate means the inference pipeline is overreaching).
- Nudge metrics per type: open/act rate, dismiss rate, mute rate, notifications disabled rate.
- Draft acceptance: sent unchanged / edited (edit distance) / discarded, for style quality.
- Profile churn: % of core bullets changed per night (drift alarm).
- Retention (D7/D30) cohorted by memory richness, to test whether memory actually drives retention.

**Process:** every change to extractor, consolidator, retrieval, persona, or proactive policy runs the offline suite; ship only with no regression on safety metrics (sycophancy, injection, leakage, hallucinated memory), then staged rollout (1% -> 10% -> 100%) watching online metrics.

## 9. Risks

1. **Sycophancy and echo chambers amplified by memory**, with documented large effects ([arXiv 2509.12517](https://arxiv.org/abs/2509.12517), [arXiv 2607.10526](https://arxiv.org/abs/2607.10526)); mitigated by attribution, domain scoping, and ship-blocking evals, not eliminated.
2. **Memory poisoning via connectors** (emails, messages, web pages) once Sakha reads user inboxes; the trust gate must be in place before any connector ships.
3. **Creepiness and trust collapse** from inferences the user never shared (sensitive categories from browsing or social data); default to pending, confirm before use.
4. **Proactive spam** leading users to disable notifications, the Pulse failure mode; enforce budgets and actionability.
5. **Benchmark mirage**: optimizing to vendor-style LoCoMo numbers instead of in-house evals.
6. **Consolidation drift and context collapse** from whole-profile rewriting; enforce delta edits and versioning.
7. **Cost creep**: nightly LLM consolidation for millions of users; mitigate by activity-gated jobs, cheap models for extraction, batch APIs, and stable cached prefixes.
8. **Multilingual quality**: extraction, alias resolution, and embeddings for Nepali and romanized Nepali are less tested than English (unverified; must be measured in SakhaMemBench before choosing an embedding model).
9. **Deletion completeness** across derived pages, summaries, and vectors; design cascades and crypto-shredding from the start.
10. **Vendor lock-in** if memory lives inside a model vendor's memory store or a memory SaaS whose licensing shifts.

## 10. Concrete recommendations (summary)

1. Build memory on Postgres (+pgvector, FTS, RLS, per-user keys) with the three-layer model: raw events, curated facts/entities/episodes/operational tables, compiled markdown pages.
2. Make provenance, trust, attribution, domain, confidence, validity window, and version history mandatory on every memory item.
3. Keep the hot path read-mostly; do extraction after sessions and consolidation nightly in the user's local night, only for active users, with delta edits.
4. Ship a "What Sakha knows" screen with sources and one-tap correct/delete, plus "why did you suggest that", in v1.
5. Do style personalization in context (style card, exemplars, edit-diff learning); no per-user fine-tuning before strong evidence.
6. Treat self-improvement as consolidation + playbook + offline global prompt optimization, all behind regression evals.
7. Start proactivity from explicit commitments and opt-in daily/weekly loops, with a strict nudge budget; learn triggers from data later.
8. Ignore JEPA/world models for the product; plan a small learned trigger/ranking model for v2-v3.
9. Build SakhaMemBench (code-mixed, year-long personas, sycophancy and injection probes) in month one and gate every memory change on it.
10. Replace the Antigravity memory stack (KuzuDB, LanceDB, DuckDB, Redis semantic cache, Ebbinghaus decay, Big Five) with the simpler design above; keep its good ideas (tiers as vocabulary, bi-temporal facts, background consolidation, procedural memory).
