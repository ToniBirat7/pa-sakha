# 13 - Memory architecture, retrieval, context and ingestion (2026 delta)

Date: 2026-09-29.
Scope: a delta against docs/research/03 and 04, ADR 0004, 0006, 0010, 0017, 0021, docs/architecture/system-design.md and evals/README.md.
Anything already in those documents is not repeated unless a number changed or a new source overturns it.
Every model name, price and benchmark number below was checked 2026-09-29 unless marked otherwise.
"(unverified)" marks claims I could not confirm from a primary source.
"(my estimate)" marks engineering arithmetic, not a sourced fact.

## 0. Executive summary

The repo's memory decisions (Postgres system of record, sealed facts with provenance and validity windows, compiled pages, write gate, background consolidation) still match the 2026 evidence.
Nothing published since 2026-09-25 argues for a graph database, a memory SaaS as system of record, or a plaintext index.
The deltas are mostly about retrieval scaling under ADR 0021, prompt-cache layout, a missing goal hierarchy, document ingestion, and one conflict between batch pricing and zero data retention.

Recommendations, in priority order:

1. Keep ADR 0006 and 0021; add a per-user sealed derived index blob (postings plus int8 vectors) and a per-session decrypted cache before any user reaches about 10,000 active facts.
   My benchmark shows the current path (decrypt every row, re-tokenize every fact per query) crosses the 150 ms budget near 10,000 facts because of Python tokenization, not AES-GCM (section 3.2).
2. Add an "observation log" page (`recent.md`): a dense, dated, append-mostly log of the last few weeks, rebuilt by consolidation and kept in the cached prefix.
   Text-only observation logs are the current best public result on LongMemEval (Mastra 84.23% with gpt-4o, 94.87% with gpt-5-mini) and need no index (section 1.2).
3. Add a goal hierarchy to the operational tables: `items.parent_id` plus kinds `vision`, `goal`, `project`, `milestone`, `task`, `routine`, with sealed titles and plaintext structure (section 2).
4. Add `retired_at` (system-time end) to `facts` so the model is fully bi-temporal and "what did Sakha believe on date X" is one query (section 2.3).
5. Lay out every prompt as: global prefix (tools, persona, policy) shared across all users, then per-user stable prefix (`core.md`, `style.md`, `recent.md`, page index), then session block, then history, with the turn's retrieved memories and the current time last (section 4).
   Check that each stable prefix clears the provider minimum: 4,096 tokens on Gemini 3.x Flash and Haiku 4.5, 1,024 on GPT-5.6+ and Sonnet 5, 512 on Opus 5.5 and Sonnet 5.5.
6. Fix a cost-model conflict: the Anthropic and OpenAI Batch APIs are not ZDR-eligible, so nightly consolidation of intimate content cannot use batch pricing on those providers; use a ZDR-covered synchronous path (for example OpenAI Flex, a cheap tier, or Gemini paid tier) and re-run the cost model (section 7).
7. Documents and images: route through the registry to a frontier multimodal tier (Gemini Flash class was best on real Devanagari scans), keep a sealed raw blob, sealed extracted text chunks with page and box provenance, and derived facts tagged as document content (untrusted) (section 5).
   Do not adopt Marker or Chandra (GPL code, restricted weights); PaddleOCR-VL (Apache 2.0) and Docling (MIT) are the license-clean self-host options.
8. Approvals: the Guard already stores exact sealed arguments and runs exactly those, which defeats post-approval substitution ("Loopjacking", arXiv 2609.21081); the remaining risk is representation mismatch, so every client must render the canonical arguments (recipient, full body) and never an LLM summary of them (section 6.3).
9. Proactivity: ground the ask/act/stay-silent policy in Horvitz's three regimes and expected information gain, and time nudges to workflow boundaries (52% engagement at boundaries vs 62% dismissal mid-task in a 2026 field study) (section 6).
10. Use DBOS partitioned queues keyed by `user_id` with `partition_concurrency=1` for all memory writers, and the DBOS `Debouncer` for the warm path; Temporal stays the upgrade path (section 7).

## 1. Long-term agent memory: state of the art 2025-2026

### 1.1 What changed since report 03

Report 03 (2026-09-25) covered MemGPT/Letta, Mem0 v3, Zep/Graphiti, A-MEM, MemOS, HippoRAG 2, ACE, ReasoningBank and the ChatGPT and Claude memory products.
New or newly verified since then:

- Mastra Observational Memory (2026-02-09): an Observer agent compresses message history into a dated observation log and a Reflector garbage-collects the log when it passes a token threshold; no vector or graph store; the context stays a stable, cacheable prefix ([Mastra research](https://mastra.ai/research/observational-memory)).
- Hindsight (arXiv 2512.12818, ACL 2026 demo): four memory networks (world facts, agent experiences, entity summaries, evolving beliefs with confidence), retain/recall/reflect operations, and hybrid retrieval (vector, keyword, graph traversal, temporal filter) on PostgreSQL with pgvector ([arXiv 2512.12818](https://arxiv.org/abs/2512.12818), [ACL Anthology](https://aclanthology.org/2026.acl-demo.27/)).
- Claude Managed Agents "dreams" (research preview since 2026-05-06): an async job reads a memory store plus 1-100 session transcripts and writes a new, reorganized store; "the input store is never modified, so you can review the output and discard it" ([Claude docs, dreams](https://platform.claude.com/docs/en/managed-agents/dreams)).
- Gemini Personal Intelligence (launched January 2026, free US rollout March 2026, Europe May 2026): past-chat memory plus opt-in reading of Gmail, Calendar, Photos and Drive ([Google](https://gemini.google/overview/personal-intelligence/), [9to5Google](https://9to5google.com/2026/03/27/gemini-free-personal-intelligence-rollout/), [Android Authority](https://www.androidauthority.com/google-gemini-personal-intelligence-rollout-3632287/)).
- ChatGPT Pulse retirement is now confirmed by OpenAI's own release notes: announced 2026-06-17, removed 14 days later, replaced by scheduled tasks ([OpenAI Help Center release notes](https://help.openai.com/en/articles/6825453-chatgpt-release-notes), [9to5Mac](https://9to5mac.com/2026/06/17/openai-launches-scheduled-tasks-in-chatgpt-details-here/)); report 03 cited only a secondary source.
- Graphiti is at 0.30.2 and runs on Neo4j, FalkorDB and Neptune; its Kuzu driver is deprecated because Kuzu is unmaintained ([getzep/graphiti README](https://github.com/getzep/graphiti/blob/main/README.md)).

### 1.2 Benchmark numbers that matter (checked 2026-09-29)

LongMemEval-S, 500 questions; reader model in brackets; all LLM-judged.

| System | Score | Source | Note |
|---|---|---|---|
| Full-context baseline (gpt-4o) | 60.2% | [Mastra](https://mastra.ai/research/observational-memory) | The honest floor at 115K tokens |
| Zep (gpt-4o) | 71.2% | [Mastra](https://mastra.ai/research/observational-memory), [Mem0 guide](https://mem0.ai/blog/ai-memory-benchmarks-in-2026) | Zep's own paper number |
| Supermemory (gpt-4o) | 81.6% | [Mastra](https://mastra.ai/research/observational-memory) | 85.2% with gemini-3-pro-preview |
| Oracle, only relevant sessions (gpt-4o) | 82.4% | [Mastra](https://mastra.ai/research/observational-memory) | Retrieval ceiling for that reader |
| Hindsight (gpt-oss-20B) | 83.6% | [arXiv 2512.12818](https://arxiv.org/abs/2512.12818) | +44.6 points over the same model with full context (39.0%) |
| Mastra OM (gpt-4o) | 84.23% | [Mastra](https://mastra.ai/research/observational-memory) | Beats the oracle because the log is cleaner than raw sessions |
| Hindsight (Gemini-3 Pro) | 91.4% | [arXiv 2512.12818](https://arxiv.org/abs/2512.12818) | |
| Mastra OM (gpt-5-mini) | 94.87% | [Mastra](https://mastra.ai/research/observational-memory) | Multi-session is the weakest category at 87.2% |
| Mem0 (vendor, gpt-4o judge) | 94.4% | [Mem0](https://mem0.ai/blog/ai-memory-benchmarks-in-2026) | 6.7-7.0K tokens per query, p50 0.88-1.09 s |
| Mem0 open-source edition (independent) | 32.4% | [DEV community test](https://dev.to/everest_an/-i-benchmarked-ai-agent-memory-in-2026-and-the-numbers-tell-a-different-story-than-the-marketing-2ae4) | (unverified) single community run; shows the hosted/OSS gap |

Other suites:

- LoCoMo is now known to be noisy: an audit found 99 of 1,540 answers (6.4%) wrong in the key, and the LLM judge accepted up to 63% of intentionally wrong answers ([Penfield Labs audit](https://penfieldlabs.substack.com/p/we-audited-locomo-64-of-the-answer)).
  Any LoCoMo claim above roughly 93-94% is inside the noise floor; Zep's self-reported 94.7% against a third-party 75.1% shows the spread ([Mem0 guide](https://mem0.ai/blog/ai-memory-benchmarks-in-2026)).
- BEAM (ICLR 2026): 100 conversations, 2,000 questions, up to 10M tokens; 1M-context models degrade as dialogues lengthen; Mem0 reports 64.1% at 1M and 48.6% at 10M ([arXiv 2510.27246](https://arxiv.org/abs/2510.27246), [Mem0 guide](https://mem0.ai/blog/ai-memory-benchmarks-in-2026)).
- LongMemEval-V2 (2026-05-12): agent experience in web environments, histories up to 115M tokens; best system 72.5%, RAG baseline 48.5%, an off-the-shelf coding agent 69.3% ([arXiv 2605.12493](https://arxiv.org/abs/2605.12493)).
- MERIT (2026-07-26): on tool-use tasks that truly depend on recall, swapping the memory implementation changed success by up to 60 points; embedding retrieval ranged 0.30-0.95 across models while structured fact stores and LLM summaries held 0.70-1.00 on updated facts; agents acted on a correctly retrieved value only 55% of the time ([arXiv 2609.05441](https://arxiv.org/abs/2609.05441)).
- "Tenure crossover" (2026-07-24): a budgeted curated map (our `core.md` analogue) led at three weeks but fell from 96% to 72% recall of evicted content by nine weeks, while a provenance-typed graph rose to 90% and a layered architecture scored 96.8%; weakly written facts failed 24% of the time vs 2% for well-written ones ([arXiv 2607.21962](https://arxiv.org/abs/2607.21962)).
- "Harness the Memory" (2026-08-15): across seven substrate families, "no single substrate consistently dominates"; broad retrieval helps factual QA but can hurt sequential decisions ([arXiv 2608.15008](https://arxiv.org/abs/2608.15008)).
- "Control-plane placement" (2026-06-14): deterministic retrieval primitives scored 0% on cross-lingual canonicalization, while an LLM at write time recovered it to 100% ([arXiv 2606.15903](https://arxiv.org/abs/2606.15903)).
  This is directly relevant to our lexical matcher over Devanagari, romanized Nepali and English.
- Chroma "Context Rot" (2025-07-14, 18 models): LongMemEval with a focused ~300-token prompt was near perfect, while the full ~113K-token prompt degraded in every model family ([Chroma](https://www.trychroma.com/research/context-rot)).

### 1.3 What actually works, and what is hype

Works (evidence from at least two independent sources):

1. Write-time quality: clean, dated, attributed facts or observations beat clever retrieval (Tenure crossover write-stage result; OM beating the oracle; MERIT structured stores).
2. A layered design: a small curated always-loaded layer plus a provenance-typed long-tail store with retrieval (Tenure crossover 96.8% layered).
3. Hybrid retrieval with entity and temporal filters (Hindsight on Postgres; Mem0 v3 semantic + BM25 + entity fusion per report 03).
4. Write-time canonicalization by an LLM for multilingual names and aliases (Control-plane placement).
5. Background consolidation producing a reviewable new version rather than in-place edits (Anthropic dreams, Letta context repositories, OpenAI dreaming).
6. A stronger reader model: the same OM memory goes from 84.23% (gpt-4o) to 94.87% (gpt-5-mini); memory and reader choice interact, so SakhaMemBench must score per registry tier.

Hype or unproven:

- Vendor LoCoMo scores above about 90% (answer-key noise, judge leniency).
- "Graph database required": the 2026 graph-memory survey concludes "graph structure does not automatically improve retrieval" and helps only when relations are meaningful and kept valid ([arXiv 2609.08599](https://arxiv.org/html/2609.08599)); Hindsight gets graph traversal inside Postgres.
- Decay formulas and biologically themed forgetting as quality levers (no benchmark evidence found; report 03 already rejects Ebbinghaus deletion).
- MemOS, Cognee and LangMem: no independent 2026 numbers found beyond LangMem's 58.1% LoCoMo in the Mem0 paper (report 03); treat as idea sources only (unverified).
- Sleep-time compute is real but narrow: Letta reports +18% accuracy and 2.5x lower cost per query ([Letta research](https://www.letta.com/research/)), and ProAct reports 14.8% fewer turns and 28.1% fewer hallucinations from idle-time anticipation ([arXiv 2605.25971](https://arxiv.org/abs/2605.25971)); both depend on predictable next needs, which a daily-ritual product has.

### 1.4 Consequences for Sakha

- Add `recent.md`, an observation log page: dated one-line observations for the last N weeks (target 3-6K tokens), written by the warm path and reflected (merged, pruned) by the cold path; it replaces raw history in the prompt and sits in the cached per-user prefix.
  It fits ADR 0021 (a sealed page, no index) and page rules (compiled from facts and events, cites ids, never hand-written).
- Keep the curated fact store as the long tail and never evict from it; the Tenure crossover result says the curated map alone loses evicted content.
- Move alias canonicalization to write time: the extractor emits canonical Devanagari, romanized and English aliases per entity so query-time lexical matching works across scripts.
- Score SakhaMemBench per registry tier, and add a "utilization" check (did the answer use the retrieved fact) because retrieval without use was 45% of MERIT failures.
- Consolidation should write a shadow version (the Anthropic dreams pattern), compute churn and safety checks, then promote or discard; this also gives the rollback report 03 asks for.

## 2. Modelling a life hierarchy

### 2.1 What the repo has today

`items` (task, reminder, commitment, note) has no parent, so a goal cannot own projects and tasks (packages/core-py/src/pa_sakha_core/db/models.py, `Item`).
`entities` covers people, places, organizations and projects; relations are facts with an object entity (ADR 0021).
`facts` has `valid_from`, `valid_to`, `recorded_at`, `superseded_by` and versions, but no system-time end column.

### 2.2 Recommended model (my design, grounded in the sources above)

- Operational hierarchy in `items`: add `parent_id` (self reference) and kinds `vision`, `value`, `goal`, `project`, `milestone`, `task`, `routine`, plus `target_at`, `recurrence` (RRULE text) and `progress` in plaintext operational columns; titles, notes and "why" text stay sealed.
  An adjacency list with a recursive CTE is enough: a heavy user has hundreds to low thousands of nodes (my estimate), and structure without content leaks little.
- People: `entities(type=person)`, with relationship, cadence targets ("call Aama weekly") and last-contact facts; one compiled `people/<slug>.md` each.
- Routines: `items(kind=routine)` for what the user committed to, and facts for observed routines (revealed preference), kept separate as report 03 section 3.2 asks.
- Episodes: day and week summaries, which also feed `recent.md`.
- Pages: add `vision.md` (values, vision, active goals with one line each) and `goals/<slug>.md` (goal, why, projects, next actions, blockers, evidence).
- Planning reads the goal subtree (structure from plaintext columns, titles decrypted), which keeps decomposition deterministic and cheap; the LLM proposes children, the user approves them (reversible write tier with undo, ADR 0010).
- Evidence for interactive, hierarchical planning with follow-up questions over days to years: Google's "Conversational Planning for Personal Plans" uses an LLM meta-controller choosing macro-actions and asks the user for feedback ([arXiv 2502.19500](https://arxiv.org/abs/2502.19500)); coarse-to-fine refinement of a macro plan is the 2026 agent-planning pattern ([arXiv 2604.23194](https://arxiv.org/abs/2604.23194)).
  Neither reports user-outcome numbers, so goal-completion effects must be measured in our own pilot (unverified in literature).

### 2.3 Graph vs relational vs markdown, and bi-temporality

- Relational plus sealed content remains right at per-user scale; the survey evidence says graph structure helps only when relations are meaningful and maintained ([arXiv 2609.08599](https://arxiv.org/html/2609.08599)), which our entity links and relation facts already provide.
- Markdown pages alone are the "budgeted curated map" that loses evicted content at nine weeks ([arXiv 2607.21962](https://arxiv.org/abs/2607.21962)); pages must stay a compiled view over facts, as the repo already requires.
- Bi-temporal completeness: add `retired_at` (when Sakha stopped believing a fact) next to `recorded_at`, so "what did you know about my job on 1 March" and audit questions are a single predicate (`recorded_at <= t AND (retired_at IS NULL OR retired_at > t)`) instead of a walk over `fact_versions`.
  Graphiti's model is the reference: valid time plus system time on every edge ([arXiv 2501.13956](https://arxiv.org/abs/2501.13956)).

## 3. Retrieval under the sealed constraint

### 3.1 How many items per user (my estimate)

- Curated facts: hundreds in month one, low thousands after a year of use, 10-30K for a heavy multi-year user (report 03 section 2.5 agrees).
- Raw events and document chunks: a heavy user at 100 captures a day reaches about 36K events a year; with documents chunked at 500 tokens, 100-200K searchable items after several years is plausible.
- So 200K is a raw-history number, not a curated-fact number; the curated store is where the hot path runs.

### 3.2 Micro-benchmark (run 2026-09-29 on the founder's laptop)

Setup: AMD Ryzen 5 6600H, Python 3.14.7, `cryptography` 50.0.1 AES-256-GCM, numpy; 240-byte sealed rows, a 6-token query, single thread; script in the research session scratchpad (`bench.py`, `bench2.py`, not committed; the method is in Appendix B).
This measures CPU only, not Postgres fetch or ORM overhead.

| Items | Decrypt all rows | Tokenize all rows | Rank | Sealed int8 256-d vectors: blob size, decrypt, brute-force dot | Sealed inverted index: blob size, decrypt+load, query |
|---|---|---|---|---|---|
| 2,000 | 1.8 ms | 17 ms | 0.7 ms | 0.5 MB, 0.3 ms, 3.2 ms | 1.0 MB, 32 ms, 0.17 ms |
| 10,000 | 8.5 ms | 86 ms | 4.2 ms | 2.6 MB, 1.2 ms, 1.9 ms | 2.3 MB, 41 ms, 0.15 ms |
| 50,000 | 42 ms | 470 ms | 15 ms | 12.8 MB, 3.7 ms, 7.1 ms | 8.7 MB, 67 ms, 0.24 ms |
| 200,000 | 175 ms | 2,253 ms | 69 ms | 51 MB, 15 ms, 30 ms | 33 MB, 58 ms, 1.45 ms |

Findings:

- AES-GCM costs about 0.9 microseconds per row; decryption is never the bottleneck.
- Re-tokenizing every fact on every query (what `retrieve.py` does today via `tokens()`) costs about 9 microseconds per fact and alone passes 150 ms near 10-15K facts.
- The measured 81-123 ms for 2,000 facts (progress log, 2026-09-26) is therefore mostly fetch, ORM object creation and entity loading, not crypto (my inference from the table).
- Exact int8 vector search over 200K items is 30 ms in numpy; no HNSW is needed below about 1M items per user (my estimate).
- A sealed per-user inverted index loads in under 70 ms at any size tested and answers in under 2 ms.

### 3.3 Options compared

| Option | Privacy | Latency at 10K / 200K items | Cost | Verdict |
|---|---|---|---|---|
| A. Today: fetch rows, decrypt, tokenize per query | Best (no derived copy) | ~100-200 ms / several seconds (my estimate) | CPU only | Fine to about 5-10K facts |
| B. Per-session decrypted cache (process memory, TTL, LRU) | Plaintext only in RAM during a session | Cold as A, warm 1-5 ms | RAM: ~5 MB per 10K facts, ~100 MB per 200K items (my estimate) | Do now; ADR 0021 already names it |
| C. Sealed derived index blob per user (postings + int8 vectors + entity alias map), AAD bound to user, index and version, rebuilt by consolidation | Same as content: sealed by user DEK, crypto-shreddable, rebuildable | 40-70 ms cold load, ~1-30 ms query | One blob write per rebuild; store base segment plus small delta segments | Do before the first user passes ~10K items |
| D. Client-side embeddings (EmbeddingGemma 308M, under 200 MB RAM, under 22 ms on EdgeTPU) | Does not remove plaintext on server: LLM calls and background jobs still need it | Adds device work | Free per call | Not a privacy gain for Sakha; v2 offline cache only ([Google](https://developers.googleblog.com/en/introducing-embeddinggemma/)) |
| E. Confidential computing (Nitro Enclaves; Google Private AI Compute precedent) | Protects decrypted index from our operators | Near native (unverified) | No enclave surcharge, EC2 only; EKS has a device plugin, Fargate support not documented (unverified) | Defer; LLM providers still see plaintext ([AWS](https://aws.amazon.com/ec2/nitro/nitro-enclaves), [AWS EKS](https://docs.aws.amazon.com/enclaves/latest/user/kubernetes.html), [Google](https://blog.google/innovation-and-ai/products/google-private-ai-compute/)) |
| F. Searchable encryption | Leaks term frequency; unchanged from ADR 0021 | - | - | Still rejected |

Notes on C:

- Embeddings must stay sealed: inversion recovers 92% of 32-token inputs exactly (Vec2Text) and 2026 attacks work zero-shot and survive noise defenses ([Vec2Text summary](https://www.emergentmind.com/papers/2310.06816), [Universal zero-shot inversion](https://arxiv.org/abs/2504.00147), [Zero2Text, arXiv 2602.11047](https://arxiv.org/html/2602.11047v1)).
- Serialize with a safe format (numpy arrays, msgpack), not pickle; GCM authenticates the blob but a safe format removes a whole class of bugs.
- Matryoshka truncation to 256 dimensions keeps a 200K-item vector segment near 51 MB; EmbeddingGemma supports 768/512/256/128 ([HF model card](https://huggingface.co/google/embeddinggemma-300m)).
- Nepali embedding quality is still unmeasured (a Nepali embedding benchmark exists but I could not verify results) (unverified); SakhaMemBench must pick the model.
- Latency path from Kathmandu: the blob should live in Postgres (bytea) or a node-local cache, not be fetched from S3 per turn; a 50 MB S3 GET costs hundreds of milliseconds (my estimate).

Recommended path: B now, C when any pilot user passes 5K facts or retrieval p95 passes 150 ms, E only on an enterprise or regulatory trigger.

## 4. Context engineering

### 4.1 Provider caching rules (checked 2026-09-29)

| Provider | Minimum cacheable prefix | TTL | Price | Other rules |
|---|---|---|---|---|
| Anthropic | 512 tokens (Fable 5.1, Opus 5.5, Sonnet 5.5); 1,024 (Sonnet 5, Opus 4.8); 4,096 (Haiku 4.5) | 5 min default, 1 h option | Write 1.25x (5 min) or 2x (1 h); read 0.1x, 0.05x on Opus 5.5, 0.025x on Fable 5.1 | Max 4 breakpoints; 20-block lookback; order tools, system, messages, and a change invalidates its level and all later levels; caches isolated per workspace; caching is ZDR-eligible ([docs](https://platform.claude.com/docs/en/build-with-claude/prompt-caching), [retention](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention)) |
| OpenAI | 1,024 visible tokens on GPT-5.6+ | In-memory ~5-10 min idle, up to 1 h; extended up to 24 h | Read 0.1x, write 1.25x on GPT-5.6+ | Not shared across organizations or regions; ZDR orgs default to in-memory; pre-5.6 `prompt_cache_key` guidance ~15 requests/min per key ([docs](https://developers.openai.com/api/docs/guides/prompt-caching)) |
| Google Gemini | Implicit: 4,096 tokens on 3.x Flash and 3.1 Pro Preview | Implicit automatic; explicit billed per hour | 3.8 Flash cache $0.075/MTok vs $0.75 input, storage $0.50/MTok/hour (promo to 2026-12-31) | Put large common content first and send similar prefixes close in time ([caching](https://ai.google.dev/gemini-api/docs/caching), [pricing](https://ai.google.dev/gemini-api/docs/pricing)) |

Model lineup delta versus report 04: Anthropic now lists Claude Sonnet 5.5 (`claude-sonnet-5-5`, $2/$10, 1M context, retirement not before 2027-09-28) as the "speed and intelligence" model, with Sonnet 5 moved to legacy ([models overview](https://platform.claude.com/docs/en/about-claude/models/overview)).
OpenAI's recommended models are GPT-6 Astra ($10/$50), Sol ($2/$10) and Luna ($0.10/$0.50), all 1.05M context ([OpenAI models](https://developers.openai.com/api/docs/models)).
Gemini's Pro tier is still 3.1 Pro Preview ($2/$12) and the Flash tier 3.8 Flash ($0.75/$3.75 promo) ([pricing](https://ai.google.dev/gemini-api/docs/pricing)).

### 4.2 Prompt layout for Sakha

1. Global block, identical for every user, first: tool definitions in a fixed order with pinned schema hashes, persona, safety and crisis policy, output formats.
   Breakpoint 1, 1 h TTL; because Anthropic caches per workspace, this prefix is shared by all users in one workspace, so every user's first turn already hits it (my inference from the isolation rule).
2. Per-user stable block: `core.md`, `style.md`, `vision.md` summary, `recent.md`, `index.md`; changes only after consolidation.
   Breakpoint 2; the global block plus this block must exceed 4,096 tokens to cache on Gemini 3.x Flash and Haiku 4.5, otherwise nothing caches there.
3. Session block: today's date (date only), agenda, open commitments, active goal subtree; breakpoint 3.
4. Conversation history, append-only; automatic caching at the end.
5. Volatile tail inside the new user turn: retrieved memories with fact ids (2-3K tokens cap), untrusted tool results already quarantined, and the exact current time.
   Putting the clock or retrieved facts earlier would invalidate everything after them.

Budgets (my recommendation, based on the context-rot evidence): fast tier under 16K input tokens per turn, agent tier under 60K, compaction long before 200K.
The effective range for multi-needle work is well below advertised windows: in a 2026 1M-token multi-hop study, Gemini 3.1 Pro and Claude Opus 4.7 stayed above 80% through 512K while GPT-5.5 and Qwen3.6-plus collapsed between 512K and 1M ([arXiv 2605.02173](https://arxiv.org/abs/2605.02173)); Chroma found degradation at every length tested ([Chroma](https://www.trychroma.com/research/context-rot)).

### 4.3 Just-in-time retrieval, compaction, sub-agents

- Keep hybrid pre-load plus tools (report 03 section 8.4), but make pre-loaded facts a structured block with ids and an instruction to cite them, because agents used a correctly retrieved value only 55% of the time in MERIT ([arXiv 2609.05441](https://arxiv.org/abs/2609.05441)).
- Tool-result compaction: Anthropic context editing (clearing stale tool results) gave +29% alone and +39% with the memory tool, and cut tokens 84% in a 100-turn search eval ([Anthropic](https://anthropic.com/news/context-management)).
- Server-side compaction on Claude is ZDR-eligible (results round-trip statelessly) and now has on-demand, background and keep-recent-turns modes behind `compact-2026-09-04` ([compaction docs](https://platform.claude.com/docs/en/build-with-claude/compaction), [retention](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention)); since provider failover needs our own conversation format (ADR 0004), prefer our own compaction and use the provider's only as an optimization.
- Lazy materialization of old turns cut context tokens 72-75% with no measurable quality loss on LoCoEval ([arXiv 2609.14773](https://arxiv.org/abs/2609.14773)); this supports keeping collapsed turn stubs with ids that the agent can expand.
- Sub-agents: the quarantined reader (ADR 0010) and a planning sub-agent should each return a typed summary of at most 1-2K tokens, as report 03 already notes; nothing new contradicts it.

## 5. Multimodal ingestion

### 5.1 Options and numbers (checked 2026-09-29)

| Option | Quality signal | Cost per 1,000 pages | License / data | Fit |
|---|---|---|---|---|
| Gemini 3.8 Flash native PDF | 258 tokens per page image; native PDF text not charged; up to 1,000 pages, 50 MB ([docs](https://ai.google.dev/gemini-api/docs/document-processing)) | ~$0.19 input + ~$1.9 for ~500 output tokens a page at promo price (my estimate) | Paid tier not used for training | Default for images, screenshots and short PDFs |
| Claude (Sonnet 5.5) native PDF | Each page sent as extracted text plus a page image; 1,500-3,000 text tokens a page plus image tokens; 600 pages max ([docs](https://platform.claude.com/docs/en/build-with-claude/pdf-support)) | ~$10-15 (my estimate) | PDF inline is ZDR-eligible; Files API is not | Hard reasoning over one document |
| Mistral OCR 4 (2026-06-23) | olmOCR-Bench 85.20, OmniDocBench 93.07; 170 languages including Hindi ([Mistral](https://mistral.ai/news/ocr-4/)) | $4, $2 batch | Hosted; self-host for enterprise; retention terms not stated on the page (unverified) | Bulk scanned archives |
| PaddleOCR-VL 1.6 (2026-06-02) | OmniDocBench v1.6 96.33% ([arXiv 2606.03264](https://arxiv.org/abs/2606.03264)) | GPU self-host (my estimate: cents) | Apache 2.0 (PaddleOCR) | Best license-clean self-host candidate; Devanagari untested |
| Docling + Granite-Docling-258M | Layout and tables; multilingual still experimental (Arabic, Chinese, Japanese) ([HF](https://huggingface.co/ibm-granite/granite-docling-258M)) | CPU/GPU self-host | MIT library, Apache 2.0 model | Born-digital PDFs and DOCX conversion |
| MinerU 2.5 / 3.x | olmOCR-Bench 75.2 (2.5) | Self-host | Moved from AGPL to an Apache-based license with a 100M MAU / $20M monthly revenue threshold and an attribution duty ([license](https://github.com/opendatalab/MinerU/blob/master/LICENSE.md)) | Allowed under ADR 0014 only after review of the extra terms |
| Marker, Chandra (Datalab) | Chandra OCR 2 about 85.9 olmOCR-Bench | Self-host | GPL code, OpenRAIL-M weights limited to under $2M revenue and non-competitive use ([Chandra](https://github.com/datalab-to/chandra)) | Excluded by ADR 0014 |

Devanagari: a June 2026 stress test found nine of ten OCR systems collapse on real scans; chrF++ was 86.3 for Gemini 2.5 Flash, 82.2 for Claude Opus 4.7, 75.2 for Qwen3-VL-8B, 58.5 for GPT-5.5 and 40.5 for olmOCR-7B, and a ByT5 post-corrector added only 1.2-1.5 points ([arXiv 2606.29213](https://arxiv.org/abs/2606.29213)).
It covers Hindi-style Devanagari, not Nepali specifically; Gemini 3.x was not tested (unverified for our tiers).
Older Nepali work: Tesseract CER 5.78% / WER 24.29%, reduced to 2.39% / 10.65% with an mBART corrector ([RoundTripOCR, arXiv 2412.15248](https://arxiv.org/pdf/2412.15248)).

### 5.2 Storage and provenance (my design)

- `attachments`: raw bytes sealed with the user's DEK (AES-GCM, AAD user, table, row) and stored in object storage; Postgres keeps only operational columns (mime, size, page count, sha256 of ciphertext).
  S3 server-side encryption alone is not per-user crypto-shred; application-side sealing is.
- `document_chunks`: extracted text sealed per chunk with page number, bounding box and extractor model id; these are raw-layer evidence like events.
- Facts derived from documents carry `evidence` pointing to chunk ids, `trust=external` unless the user wrote the document, and attribution "the document says"; they never become preferences or instructions (ADR 0006, 0010).
- Web links: fetch server-side, store URL plus a sealed text snapshot; treat as untrusted content through the quarantined reader; never auto-render remote images (ADR 0010).
- Screenshots of chats contain other people's words: untrusted, same path as connector content.
- Strip EXIF location from images before any model call unless the user asks for location use (my recommendation).
- Add a SakhaMemBench "documents" track with Nepali scans (bills, citizenship-style forms, handwritten notes) before choosing the extraction tier.

## 6. Proactivity and human in the loop

### 6.1 New evidence

- Timing: in a five-day field study of 15 developers, proactive suggestions at workflow boundaries got 52% engagement while mid-task ones were dismissed 62% of the time, and well-timed suggestions needed 45.4 s to interpret vs 101.4 s for reactive ones ([arXiv 2601.10253](https://arxiv.org/abs/2601.10253)).
- ProactiveBench: 6,790 events; a fine-tuned Qwen2-7B reached 66.47% F1 on "should I offer help", beating all prompted models ([arXiv 2410.12361](https://arxiv.org/abs/2410.12361)).
- PARE (2026-04-01) simulates active users across 143 tasks in communication, scheduling and lifestyle apps ([arXiv 2604.00842](https://arxiv.org/abs/2604.00842)); a search summary of the full paper reports direct acceptance of 72.1% for Claude vs 16.0% for Gemma, with premature proposals pushing users to "gather context" instead (unverified against the PDF).
- Clarifying questions: an expected-information-gain policy raised success 3.7% over no clarification with only 1.3 questions per task (untrained models asked 4.2), and success fell again past a clarification budget because of context pollution ([arXiv 2606.03135](https://arxiv.org/abs/2606.03135)); coding agents with uncertainty-aware asking reached 69.4% on underspecified SWE-bench tasks vs 70.8% with full specs ([arXiv 2603.26233](https://arxiv.org/html/2603.26233v1)).
- Decision-theoretic basis: Horvitz's mixed-initiative principles define three regimes (do nothing, engage in dialog, act) from the probability of the user's goal and the utilities of acting or not ([Horvitz CHI 1999](https://erichorvitz.com/chi99horvitz.pdf)); attention-sensitive alerting balances the cost of deferring an alert against the cost of interruption ([arXiv 1301.6707](https://arxiv.org/abs/1301.6707)).

### 6.2 Policy for Sakha (my design)

- For each candidate action compute p(user wants it | evidence) and choose: silent (log only), ask (one question with the highest expected information gain), or act within the tier's rules; thresholds per action type, tuned on our own accept/dismiss logs.
- Deliver unsolicited items only at boundaries: after a capture, at the morning or evening ritual, or after a calendar event ends; batch the rest into the next ritual.
- Cap clarifying questions at one per turn and three per day outside rituals; count them in the nudge budget.
- Keep report 03's order (explicit commitments first, inferred nudges last) and the daily cap.

### 6.3 Approval UX

- Approval fatigue is widely reported in 2026 and turns gates into rubber stamps ([TechTarget](https://www.techtarget.com/it-strategy/news/366649960/The-human-in-the-loop-is-falling-asleep)); position papers argue agents erode the overseer's skills ([arXiv 2608.23642](https://arxiv.org/abs/2608.23642)).
- Loopjacking (2026-09): approvals can be hijacked by showing operation A and executing B, either by representation mismatch or by post-approval state substitution; LangGraph Agent Server through 0.14.0 and Agno AgentOS through 3.0.9 were vulnerable, while serialized continuations resisted ([arXiv 2609.21081](https://arxiv.org/abs/2609.21081)).
- Sakha's Guard already seals the exact arguments at request time and runs exactly those after approval, and rejects schema-hash drift (guard.py), which covers substitution.
- Add: render approvals from the canonical sealed arguments on every client (recipient address, full body, attachments), show a diff when the agent revises a pending action, and measure time-to-approve per action type as a fatigue signal (a flat ~2 s suggests nobody reads).

## 7. Backend for many users

- DBOS stays: partitioned queues apply concurrency per partition key and got about 10x throughput in the August 2026 release ([DBOS August 2026](https://www.dbos.dev/blog/new-in-dbos-august-2026), [queues](https://docs.dbos.dev/python/tutorials/queue-tutorial)).
  Use one memory queue partitioned by `user_id` with `partition_concurrency=1`, so extraction, consolidation, page compile and index rebuild for one user never race on fact versions.
- Warm path: the DBOS `Debouncer` delays a workflow until calls stop, with a `debounce_timeout_sec` ceiling, and can enqueue onto a queue ([DBOS contexts reference](https://docs.dbos.dev/python/reference/contexts)); debounce per user for 5 minutes, ceiling 30 minutes (my recommendation).
- Cold path: one scheduled workflow every 15 minutes enqueues users whose local time is in their night window and who had activity, with `deduplication_id = user_id + local date`; this replaces any global 03:00 batch.
- Latest stable DBOS Python is 3.1.0 with 3.2.0a3 pre-release on 2026-09-25 ([PyPI](https://pypi.org/project/dbos/3.2.0a3/)).
- ZDR conflict: Anthropic's Batch API is not ZDR-eligible (29-day retention) and neither are OpenAI `/v1/batches` and `/v1/files` ([Anthropic retention](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention), [OpenAI your data](https://developers.openai.com/api/docs/guides/your-data)).
  System-design section 6 says nightly jobs use batch APIs, while ADR 0004 routes intimate content only to ZDR endpoints; consolidation touches intimate content, so batch discounts are unavailable for it on these two providers.
  OpenAI Flex gives batch rates on the synchronous Responses and Chat endpoints but is in beta with limited models; its ZDR status is not stated (unverified) ([Flex](https://developers.openai.com/api/docs/guides/flex-processing)).
- Consolidation cost per active user (my estimate: 30K input and 3K output tokens a night, 30 nights, no caching): GPT-6 Luna about $0.14 a month; Gemini 3.8 Flash about $1.01 at promo and $2.03 at 2027 list; Sonnet 5.5 about $2.70 synchronous.
  Use the cheap tier for nightly extraction and reconcile, and the stronger tier only for weekly page recompiles and the weekly review.
- Temporal remains the upgrade path at about 100k active users (report 04); nothing new changes that.

## 8. Verification of the pasted blueprint's claims

| # | Claim | Verdict | Evidence |
|---|---|---|---|
| 1 | "Zep bi-temporal model is SOTA" | FALSE (as of 2026) | Zep scores 71.2% on LongMemEval with gpt-4o, below Supermemory 81.6%, Mastra OM 84.23% and Hindsight 83.6-91.4% ([Mastra](https://mastra.ai/research/observational-memory), [Hindsight](https://arxiv.org/abs/2512.12818)); the bi-temporal idea is still the right schema idea (section 2.3) |
| 2 | "2,000 active facts decrypted and ranked in under 120 ms in Python" | TRUE, borderline | Repo measured 81-123 ms on 2026-09-26 (progress log); my benchmark shows decryption of 2,000 rows is 1.8 ms and tokenize plus rank about 18 ms, so the time is fetch and ORM; it does not scale past ~10K facts without a cache or index (section 3.2) |
| 3 | "Nightly dreaming cycle with profile churn metric, pause if churn >15%" | Partly TRUE; threshold UNVERIFIED | Dreaming is shipped by OpenAI (June 2026) and Anthropic (research preview, May 2026) ([Claude dreams](https://platform.claude.com/docs/en/managed-agents/dreams)); churn monitoring is in report 03 section 4.2; no source found for a 15% threshold; use a shadow version and calibrate the alarm on pilot data |
| 4 | "ACE playbook with helpful/harmful counters" (ACE, arXiv 2025) | TRUE | ACE bullets carry "a unique identifier and counters tracking how often it was marked helpful or harmful"; +10.6% on AppWorld, +8.6% on finance; effectiveness "depends on the availability of signals" for the Reflector and Curator ([arXiv 2510.04618](https://arxiv.org/html/2510.04618)) |
| 5 | "5-tier memory hierarchy with Tier 1 max 12 turns <4000 tokens" | UNVERIFIED (numbers), OUTDATED (mechanism) | The tiers are CoALA/MemGPT vocabulary; no source for 12 turns or 4,000 tokens; 2026 practice triggers compaction and observation at token thresholds (Mastra OM, Claude compaction), not turn counts; a sub-4,096-token prefix also misses Gemini 3.x and Haiku 4.5 caching |
| 6 | "Qwen2.5-VL 7B + PaddleOCR dual-pass for documents" | OUTDATED | Qwen3-VL shipped October 2025 ([Qwen3-VL](https://github.com/qwenlm/qwen3-vl)); PaddleOCR-VL 1.6 is a single 0.9B-class VLM at 96.33% OmniDocBench ([arXiv 2606.03264](https://arxiv.org/abs/2606.03264)); on real Devanagari scans olmOCR-7B (a Qwen2.5-VL derivative) scored 40.5 chrF++ vs 86.3 for Gemini 2.5 Flash ([arXiv 2606.29213](https://arxiv.org/abs/2606.29213)) |
| 7 | "Claude 3.5 Sonnet / Gemini 1.5 Pro as frontier models" | OUTDATED | Current: Claude Fable 5.1, Opus 5.5, Sonnet 5.5, Haiku 4.5 ([Anthropic](https://platform.claude.com/docs/en/about-claude/models/overview)); GPT-6 Astra, Sol, Luna ([OpenAI](https://developers.openai.com/api/docs/models)); Gemini 3.1 Pro Preview and 3.8 Flash ([Google](https://ai.google.dev/gemini-api/docs/pricing)) |
| 8 | "Romanized Nepali normalization FST" | UNVERIFIED as a ready asset | FSTs are an established technique: Google's Nisaba does Brahmic normalization and deterministic, reversible romanization with Pynini WFSTs ([Nisaba](https://github.com/google-research/nisaba)), and weighted FSTs power transliterated keyboards; informal chat romanization ("xa" for छ) needs context-aware models ([Kirov et al., Computational Linguistics 2024](https://direct.mit.edu/coli/article/50/2/475/119145/Context-aware-Transliteration-of-Romanized-South)); no Nepali informal-romanization FST found; LLM canonicalization at write time is the cheaper path (section 1.4) |
| 9 | "CRDT sync with SQLCipher on clients" | Feasible but not recommended | SQLCipher Community is BSD-style ([Zetetic](https://www.zetetic.net/sqlcipher/community/)); cr-sqlite still has activity ([cr-sqlite](https://github.com/vlcn-io/cr-sqlite)); but server-side consolidation and LLM calls need server plaintext, row-bound AAD sealing needs decrypt and re-seal on any merge, and v1 needs no multi-writer offline editing; use server-authoritative writes with a client outbox (client UUIDv7, idempotent) and, later, a read-only sync of pages |
| 10 | "3-regime dialogue policy with U = V(info) - C(interrupt)" | Basis TRUE; exact formula UNVERIFIED | Horvitz 1999 defines do-nothing, dialog and act regimes from expected utility ([CHI 1999](https://erichorvitz.com/chi99horvitz.pdf)); attention-sensitive alerting weighs deferral cost against interruption cost ([arXiv 1301.6707](https://arxiv.org/abs/1301.6707)); expected information gain for clarifying questions is the 2026 LLM form ([arXiv 2606.03135](https://arxiv.org/abs/2606.03135)) |

## 9. Keep, change, add versus current decisions

| Area | Current decision | Verdict | What to do |
|---|---|---|---|
| System of record | Postgres, three layers (ADR 0006) | Keep | Evidence still favors layered stores over any single substrate |
| Memory SaaS / graph DB | Rejected | Keep | Graph benefit is conditional; Graphiti's Kuzu driver deprecated |
| Sealed content, no plaintext index (ADR 0021) | In-process decrypt and rank | Keep, extend | Add per-session cache now and a sealed derived index blob before ~10K items |
| Lexical matcher | Query-time tokens, light English stemming | Change | Add write-time LLM canonicalization of aliases across scripts; store normalized tokens in the sealed index |
| Embeddings | Wait for a registry endpoint | Keep, specify | Sealed int8, Matryoshka 256-d, brute-force; choose model on SakhaMemBench Nepali track |
| Bi-temporal facts | valid window + recorded_at + versions | Change | Add `retired_at` |
| Goal hierarchy | Not modelled | Add | `items.parent_id`, new kinds, `vision.md`, `goals/*.md` |
| Observation log | Not present | Add | `recent.md` compiled page in the cached prefix |
| Consolidation | Nightly delta edits, versions | Change | Write a shadow version, check churn and safety evals, then promote (Anthropic dreams pattern) |
| Playbook | ACE-style counters | Keep | Feed counters only from explicit accept/edit/reject signals; ACE needs reliable feedback |
| Prompt layout | Stable cached prefix | Change | Four-block layout; verify prefix length per provider minimum; time and retrieved facts last |
| Batch for nightly jobs | Batch APIs (system design section 6) | Change | Not ZDR on Anthropic or OpenAI; route intimate consolidation to ZDR-covered synchronous endpoints; update cost model |
| Documents | Not designed | Add | `attachments` + `document_chunks` sealed; registry tier for OCR; Marker/Chandra excluded |
| Proactivity | Commitments first, nudge budget | Keep, extend | Horvitz three-regime policy, boundary timing, EIG-limited questions |
| Approvals | Exact sealed args, TTL, schema hash | Keep, extend | Canonical rendering on all clients; time-to-approve metric |
| Durable execution | DBOS | Keep | Partitioned queue per user, Debouncer, dedup ids |
| Evals | SakhaMemBench v0 | Extend | Per-tier scoring, utilization check, documents track, a tenure (9+ weeks) track |

## 10. Open risks

1. Nepali and code-mixed quality for OCR, embeddings and alias canonicalization is still unmeasured; all public Devanagari numbers are Hindi-leaning.
2. Heavy users' in-process caches could reach ~100 MB each; without LRU caps and per-process limits, memory pressure on Fargate tasks is a real outage risk (my estimate).
3. The sealed index blob is a second derived copy: it must be rebuilt on key rotation and dropped with the user's keys, or ADR 0017's crypto-shred scope breaks.
4. ZDR coverage limits batch discounts; the cost model may understate COGS for intimate-heavy users until re-run.
5. Gemini promo prices double on 2027-01-01; any extraction tier chosen on promo price must be re-checked.
6. Benchmark mirage persists: public memory scores are vendor-run with different readers and judges; only SakhaMemBench decides.
7. Approval fatigue could turn per-action approvals into rubber stamps; measure it before adding more approval types.
8. Proactive features remain the likeliest churn driver (Pulse retirement confirmed); boundary timing and budgets are necessary but not proven sufficient.
9. Several 2026 arXiv results cited here are single-group preprints (Tenure crossover, MERIT, Control-plane placement); use them as design hints, not settled facts.
10. Haiku 4.5 retirement window opens 2026-10-15, and its 4,096-token cache minimum differs from the 5.x models; do not tune prompt layout to one model.

## Appendix A. Schema sketch for the additions (my design, not a migration)

Every new user-scoped table follows ADR 0017: RLS enabled and forced on `app.user_id`, grants to `pa_sakha_app`, app-generated UUIDv7 ids, one sealed `content` blob per row bound to user, table, column and row.

```sql
-- goal hierarchy on the existing operational table
ALTER TABLE items ADD COLUMN parent_id uuid REFERENCES items(id) ON DELETE SET NULL;
ALTER TABLE items ADD COLUMN target_at timestamptz;      -- plaintext: needed for scheduling
ALTER TABLE items ADD COLUMN recurrence text;            -- RRULE; plaintext, no content
ALTER TABLE items ADD COLUMN progress numeric(4,3);      -- 0..1, set by the user or by review
-- kinds grow: vision, value, goal, project, milestone, task, routine, reminder, commitment, note
-- sealed content: title, why, notes, definition of done

-- system-time end for full bi-temporality
ALTER TABLE facts ADD COLUMN retired_at timestamptz;     -- when Sakha stopped believing it

-- raw documents and their extracted text
CREATE TABLE attachments (
  id uuid PRIMARY KEY, user_id uuid NOT NULL, kind text NOT NULL,   -- pdf, image, doc, link
  mime text, byte_size bigint, page_count int, blob_sha256 bytea,    -- of ciphertext
  object_key text NOT NULL,                                          -- sealed bytes in object storage
  source_event_id uuid, created_at timestamptz NOT NULL,
  content bytea NOT NULL                                             -- sealed: filename, URL, caption
);
CREATE TABLE document_chunks (
  id uuid PRIMARY KEY, user_id uuid NOT NULL, attachment_id uuid NOT NULL,
  page int, ord int, extractor text NOT NULL,                        -- registry tier + model id
  created_at timestamptz NOT NULL,
  content bytea NOT NULL                                             -- sealed: text, bbox
);

-- sealed derived retrieval index, rebuildable, one row per segment
CREATE TABLE memory_index_segments (
  id uuid PRIMARY KEY, user_id uuid NOT NULL, kind text NOT NULL,    -- base or delta
  covers text NOT NULL,                                              -- facts, events, chunks
  key_version int NOT NULL, built_at timestamptz NOT NULL, item_count int NOT NULL,
  content bytea NOT NULL                                             -- sealed: postings, int8 vectors, alias map
);
```

Rules for the index segments:

- Built only by the per-user memory queue (partition concurrency 1), never on the request path.
- A delta segment is appended after each warm-path run; the cold path merges deltas into a new base and deletes the old rows in the same transaction.
- A user "forget" marks the fact deleted immediately (queries filter by the live fact set) and triggers a rebuild, so the index never serves a forgotten fact (my design; it mirrors the page-dropping triggers already in the repo).
- Deleting `user_keys` makes every segment unreadable along with the content (ADR 0017), so no extra shred path is needed.

## Appendix B. Benchmark method and limits

- Scripts: `bench.py` (row decrypt, tokenize, rank, sealed int8 vectors) and `bench2.py` (sealed inverted index), kept outside the repo, run with `uv run --no-project --python 3.14 --with numpy --with cryptography`.
- Data: synthetic 240-byte rows from a 20,000-word vocabulary with 40 tokens per document; real multilingual text will have a larger vocabulary, which grows the index blob and its load time roughly with the number of distinct terms (my estimate).
- Not measured: Postgres fetch, SQLAlchemy object creation, network from the API task to RDS, and the entity alias pass in `retrieve.py`; these dominate the repo's measured 81-123 ms at 2,000 facts.
- Single thread on a laptop CPU; a Fargate vCPU is likely slower per core (unverified), so treat the numbers as lower bounds.

## Sources (all accessed 2026-09-29)

Memory systems and benchmarks:
- [Mastra Observational Memory research](https://mastra.ai/research/observational-memory)
- [Hindsight, arXiv 2512.12818](https://arxiv.org/abs/2512.12818) and [ACL 2026 demo](https://aclanthology.org/2026.acl-demo.27/)
- [Mem0 benchmark guide 2026](https://mem0.ai/blog/ai-memory-benchmarks-in-2026)
- [Independent 2026 memory benchmark (community)](https://dev.to/everest_an/-i-benchmarked-ai-agent-memory-in-2026-and-the-numbers-tell-a-different-story-than-the-marketing-2ae4)
- [LoCoMo audit, Penfield Labs](https://penfieldlabs.substack.com/p/we-audited-locomo-64-of-the-answer)
- [BEAM, arXiv 2510.27246](https://arxiv.org/abs/2510.27246)
- [LongMemEval-V2, arXiv 2605.12493](https://arxiv.org/abs/2605.12493)
- [MERIT, arXiv 2609.05441](https://arxiv.org/abs/2609.05441)
- [Tenure crossover, arXiv 2607.21962](https://arxiv.org/abs/2607.21962)
- [Harness the Memory, arXiv 2608.15008](https://arxiv.org/abs/2608.15008)
- [Control-plane placement, arXiv 2606.15903](https://arxiv.org/abs/2606.15903)
- [DolphinBench, arXiv 2609.24971](https://arxiv.org/abs/2609.24971) (task-completion memory benchmark with cost reporting; no numbers in the abstract)
- [Pull, arXiv 2609.14773](https://arxiv.org/abs/2609.14773)
- [Graph-based personalized memory survey, arXiv 2609.08599](https://arxiv.org/html/2609.08599)
- [Letta research](https://www.letta.com/research/)
- [ProAct, arXiv 2605.25971](https://arxiv.org/abs/2605.25971)
- [ACE, arXiv 2510.04618](https://arxiv.org/html/2510.04618)
- [Zep/Graphiti paper, arXiv 2501.13956](https://arxiv.org/abs/2501.13956) and [Graphiti README](https://github.com/getzep/graphiti/blob/main/README.md)

Vendor memory features:
- [Claude Managed Agents dreams](https://platform.claude.com/docs/en/managed-agents/dreams)
- [Gemini Personal Intelligence](https://gemini.google/overview/personal-intelligence/), [9to5Google](https://9to5google.com/2026/03/27/gemini-free-personal-intelligence-rollout/), [Android Authority](https://www.androidauthority.com/google-gemini-personal-intelligence-rollout-3632287/)
- [OpenAI release notes (Pulse sunset)](https://help.openai.com/en/articles/6825453-chatgpt-release-notes), [9to5Mac](https://9to5mac.com/2026/06/17/openai-launches-scheduled-tasks-in-chatgpt-details-here/)

Models, caching, retention:
- [Anthropic models overview](https://platform.claude.com/docs/en/about-claude/models/overview), [prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching), [compaction](https://platform.claude.com/docs/en/build-with-claude/compaction), [API and data retention](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention), [PDF support](https://platform.claude.com/docs/en/build-with-claude/pdf-support), [context management](https://anthropic.com/news/context-management)
- [OpenAI models](https://developers.openai.com/api/docs/models), [prompt caching](https://developers.openai.com/api/docs/guides/prompt-caching), [your data](https://developers.openai.com/api/docs/guides/your-data), [flex processing](https://developers.openai.com/api/docs/guides/flex-processing)
- [Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing), [caching](https://ai.google.dev/gemini-api/docs/caching), [document processing](https://ai.google.dev/gemini-api/docs/document-processing)
- [Chroma Context Rot](https://www.trychroma.com/research/context-rot), [1M-token multi-hop study, arXiv 2605.02173](https://arxiv.org/abs/2605.02173)

Privacy and retrieval:
- [Vec2Text summary](https://www.emergentmind.com/papers/2310.06816), [Universal zero-shot embedding inversion, arXiv 2504.00147](https://arxiv.org/abs/2504.00147), [Embedding inversion via diffusion, arXiv 2602.11047](https://arxiv.org/html/2602.11047v1)
- [AWS Nitro Enclaves](https://aws.amazon.com/ec2/nitro/nitro-enclaves), [Nitro Enclaves on EKS](https://docs.aws.amazon.com/enclaves/latest/user/kubernetes.html), [Google Private AI Compute](https://blog.google/innovation-and-ai/products/google-private-ai-compute/)
- [EmbeddingGemma announcement](https://developers.googleblog.com/en/introducing-embeddinggemma/), [model card](https://huggingface.co/google/embeddinggemma-300m)

Documents and OCR:
- [Mistral OCR 4](https://mistral.ai/news/ocr-4/), [PaddleOCR-VL 1.6, arXiv 2606.03264](https://arxiv.org/abs/2606.03264), [Granite-Docling-258M](https://huggingface.co/ibm-granite/granite-docling-258M), [MinerU license](https://github.com/opendatalab/MinerU/blob/master/LICENSE.md), [Chandra](https://github.com/datalab-to/chandra), [Qwen3-VL](https://github.com/qwenlm/qwen3-vl)
- [Devanagari OCR-VLM stress test, arXiv 2606.29213](https://arxiv.org/abs/2606.29213), [RoundTripOCR, arXiv 2412.15248](https://arxiv.org/pdf/2412.15248)

Proactivity and HITL:
- [Developer field study, arXiv 2601.10253](https://arxiv.org/abs/2601.10253), [ProactiveBench, arXiv 2410.12361](https://arxiv.org/abs/2410.12361), [PARE, arXiv 2604.00842](https://arxiv.org/abs/2604.00842)
- [EIG clarification, arXiv 2606.03135](https://arxiv.org/abs/2606.03135), [Ask or Assume, arXiv 2603.26233](https://arxiv.org/html/2603.26233v1)
- [Horvitz, Principles of Mixed-Initiative User Interfaces (CHI 1999)](https://erichorvitz.com/chi99horvitz.pdf), [Attention-Sensitive Alerting, arXiv 1301.6707](https://arxiv.org/abs/1301.6707)
- [Conversational Planning for Personal Plans, arXiv 2502.19500](https://arxiv.org/abs/2502.19500), [Coarse-to-fine hierarchical planning, arXiv 2604.23194](https://arxiv.org/abs/2604.23194)
- [Loopjacking, arXiv 2609.21081](https://arxiv.org/abs/2609.21081), [AI Agents Push Humans Out of the Loop, arXiv 2608.23642](https://arxiv.org/abs/2608.23642), [TechTarget on approval fatigue](https://www.techtarget.com/it-strategy/news/366649960/The-human-in-the-loop-is-falling-asleep)

Backend and clients:
- [DBOS August 2026 update](https://www.dbos.dev/blog/new-in-dbos-august-2026), [DBOS queues](https://docs.dbos.dev/python/tutorials/queue-tutorial), [DBOS contexts (Debouncer)](https://docs.dbos.dev/python/reference/contexts), [dbos on PyPI](https://pypi.org/project/dbos/3.2.0a3/)
- [SQLCipher Community Edition](https://www.zetetic.net/sqlcipher/community/), [cr-sqlite](https://github.com/vlcn-io/cr-sqlite), [Nisaba](https://github.com/google-research/nisaba), [Context-aware transliteration of romanized South Asian languages](https://direct.mit.edu/coli/article/50/2/475/119145/Context-aware-Transliteration-of-Romanized-South)
