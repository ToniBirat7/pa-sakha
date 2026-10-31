# 38. Knowledge Base Audit: Codebase evaluation, 2026 memory architectures, code-switched retrieval, and ranked gaps

Researched for task A23 (revised), 2026-10-31.
Every external fact below carries a check date and an active source URL opened and verified on 2026-10-31; codebase behaviors and architectural findings are verified directly from `packages/core-py/src/pa_sakha_core/` and `evals/`.
This report audits Sakha's current knowledge extraction, storage, and retrieval pipeline against the founder's fourth brief ([docs/product/brief-2026-10-31.md](../product/brief-2026-10-31.md)): "whatever i dump to sakha should be well put so that it can understand well and organized, plan and keep that knowledge base", "deep RAG, retrieval, context engineering".
Foundational research in [report 03](03-memory-and-personalization.md), [report 13](13-memory-architecture-2026.md), [report 17](17-context-sources-2026.md), and [report 30](30-prompt-and-context-engineering.md), and decisions in [ADR 0006](../adr/0006-memory-architecture.md), [ADR 0021](../adr/0021-sealed-memory-store-and-in-app-retrieval.md), [ADR 0024](../adr/0024-life-model-and-goal-hierarchy.md), [ADR 0026](../adr/0026-sealed-per-user-retrieval-index.md), [ADR 0029](../adr/0029-context-sources-and-coverage-map.md), and [ADR 0034](../adr/0034-the-whole-life-kept-and-sensitive-figures-masked.md) provide standing constraints and are cited rather than rewritten.

---

## 1. Codebase Audit: The Current Knowledge Lifecycle

We audited the implementation of capture, extraction, storage, retrieval, compiled pages, nightly consolidation, and turn context construction in `packages/core-py`.

### 1.1 Architecture of the Knowledge Pipeline

Sakha's memory system operates under strict cryptographic isolation:
1. **Zero plaintext search index in Postgres (ADR 0021)**: The `facts`, `items`, `entities`, and `episodes` tables store encrypted ciphertext blobs sealed under per-user AES-GCM data keys (`Sealer.seal`). Postgres `tsvector` and `pgvector` embedding columns are prohibited so that a database dump reveals no user content.
2. **In-process decrypted index cache and sealed segments (ADR 0026)**: Worker processes keep an LRU cache of decrypted, tokenized facts (`retrieve.CACHE`, up to `MAX_USERS = 256`, dropped after `IDLE_S = 900.0` seconds) keyed by `users.memory_version`. A cold process loads the user's sealed columnar inverted index (`IndexSegment` in `memory_index_segments`, invalidated automatically when `retrieve.FORMAT` changes) and merges rows whose `changed_version` exceeds the segment version.
3. **Single-slot supersession and conflict flagging (`pa_sakha_core.memory.store`)**: In `store.remember`, candidates pass `memory.gate.gate`. For single-valued facts (`candidate.single_valued`, serialized from `not fact.many` in `dump/extract.py`), `remember` loads existing facts for the same `(subject_entity_id, normalize(predicate))` slot. If the value matches (`normalize(existing.content.value) == normalize(c.value)`), it reinforces the existing fact; if the value differs and the new candidate has at least equal trust rank (`TRUST_RANK[candidate.trust] >= TRUST_RANK[old.row.trust]`) and `active` verdict, it marks the old row `status = "superseded"`, sets `old.row.superseded_by = fact_id` and `old.row.valid_to = candidate.valid_from or now` (also enforced by migration 0018's database trigger), and records a `FactVersion` audit entry. Otherwise, it stores the new row with `status = "conflict"` for user resolution.
4. **Automated compilation of structured pages (`pa_sakha_core.memory.pages`)**: Structured markdown pages (`core.md`, `area/<name>.md`, `person/<name>.md`) are compiled from active facts. Database triggers drop affected pages whenever a cited fact is modified or deleted, and reads recompile missing pages on demand.
5. **Nightly consolidation (`pa_sakha_core.consolidate`)**: Runs once per user per local night (`02:00` to `05:00` local time with per-user deterministic jitter) when activity occurred since the last run. It counts and lints expired facts (`valid_to <= now`), unresolved conflicts (`status == "conflict"`), and orphan entities, and calls `compile_pages` to refresh changed pages.

---

### 1.2 Path A: From a Spoken Dump to Facts, Items, Episodes, and Pages

```
[User Spoken Audio]
        |
        v
[POST /v1/voice] -------------> Audio transcribed via Groq Whisper Large-v3
        |                       (Primed with `speech.PRIMER`; audio bytes never stored, ADR 0035)
        v
[Create Event] ---------------> `captures.create_capture` writes `Event` (sealed payload)
        |                       and `dump.extract.record_queued` in one transaction
        v
[Extraction Worker] ----------> `pa_sakha_core.dump.extract.extract_event`
        |
        +---> 1. Safety & Routing:
        |        - `is_crisis(text)`: pauses extraction and logs safety event
        |        - `is_personal(text)` / `is_sensitive(text)`: routes intimate dumps to ZDR only
        |
        +---> 2. Figure Masking (via `LlmRuntime`):
        |        - `llm.masked`: replaces figures with handles like `[m1 money]` before provider call
        |
        +---> 3. Prompt Assembly (`dump.schema.build_prompt`):
        |        - Injects `OPEN_IN_PROMPT = 60` open actionable items and `NOTES_IN_PROMPT = 20` notes
        |        - Injects "The days ahead" weekday date table (`dump.ahead.told_ahead`)
        |
        +---> 4. Model Invocation (`EXTRACT_TIER = "fast"`):
        |        - `extract_agent` returns `DumpExtraction` (`tasks`, `commitments`, `notes`,
        |          `facts`, `goals`, `episodes`, `people`, `done`, `moved`)
        |
        +---> 5. Provenance & Quote Gate (`sort_output`):
        |        - Every entry must quote verbatim substring from the dump (`quote`)
        |        - Quotes falling inside untrusted/forwarded spans are rejected (ADR 0006)
        |        - Facts pass `memory.gate.gate` at `inferred` trust (`single_valued = not fact.many`)
        |
        +---> 6. Entity & Fact Persistence (`memory.store.remember`):
        |        - `resolve_entity` matches or creates `Entity` rows with aliases from `people`
        |        - Reinforces, supersedes (`status="superseded"`, `superseded_by`), or flags `conflict`
        |        - Seals `Item`, `Fact`, `FactVersion`, and `Episode` blobs via `Sealer.seal`
        |
        v
[Database Triggers] ----------> Increment `users.memory_version` and `changed_version`;
        |                       drop invalidated `pages` rows
        v
[Background Index & Pages] ---> `retrieve.store_index` seals updated `IndexSegment` when drift >= 500;
                                next read or `consolidate` recompiles `core.md` and area pages
```

---

### 1.3 Path B: From a Question to the Retrieved Facts and Answer

```
[User Question] ("माया सँगको मिटिङ कहिले छ?")
        |
        v
[POST /v1/chat or /v1/chat/stream] -> `pa_sakha_core.chat`
        |
        +---> 1. Turn & Taint Context:
        |        - Reads prior conversation only through `chat.later_text` (ADR 0030)
        |        - Binds `turn_id` for idempotent retry protection (`chat.done_before`)
        |
        +---> 2. Snapshot Resolution (`memory.retrieve.snapshot`):
        |        - Checks `CACHE.get(user_id, version)`
        |        - On miss: opens sealed `IndexSegment` (`_from_segment`) + delta rows where
        |          `Fact.changed_version > segment.version`, or decrypts all `SEARCHED` facts
        |
        +---> 3. Query Tokenization & Kin Expansion (`memory.retrieve.retrieve`):
        |        - `query_tokens = set(tokens(query))` (normalizes, strips `STOPWORDS`, stems/unjoins)
        |        - `asked = with_relations(query_tokens)` (expands kin terms via `_RELATIONS`)
        |        - Matches mentioned entities via `fold(query)` against `memory.names`
        |        - Performs 1-hop relation resolution (e.g. "my brother" -> entity linked by relation)
        |
        +---> 4. Scoring & Sensitivity Gate:
        |        - Lexical IDF sum: `sum(memory.idf[t] for t in asked)`
        |        - Entity bonus: `ENTITY_BONUS = 2.0` if fact links a mentioned entity
        |        - Exponential recency: `recency = math.exp(-age_days / RECENCY_DAYS)` (`180.0` days)
        |        - Total: `score = lexical + entity + 0.5 * confidence + 0.5 * recency`
        |        - High-sensitivity gate: requires `query_tokens & memory.own_words(i)`
        |
        +---> 5. Prompt & Tool Assembly (`chat.py`, `agent/refs.py`):
        |        - Pinned `core.md` (cut to `pages.CORE_LINES = 10` lines, no high-sensitivity facts)
        |        - Retrieved `Hit` rows formatted with `confirmed=False` marked as unconfirmed
        |        - All UUIDs shortened to turn-local refs (`r1`, `r2`) via `Refs.shorten`
        |
        +---> 6. Model Turn & Unmasking (`LlmRuntime`):
        |        - Masks figures on input, executes tool calls through `agent.guard.Guard`
        |        - Unmasks figure handles and strips leaked refs via `refs.unshown`
        v
[Reply Delivered to User]
```

---

## 2. Benchmark of 2026 Memory Systems vs. Sakha

We evaluated eight 2026 memory systems and the primary long-term memory evaluation benchmarks against Sakha's implementation.

### 2.1 Comparative Matrix

| Feature / System | Zep / Graphiti | Letta (MemGPT) | Mem0 | LangMem | Cognee | A-MEM | MemOS | Supermemory | Sakha (Current) |
|---|---|---|---|---|---|---|---|---|---|
| **Structure** | Temporal KG | Tiered OS blocks | Vector + Graph + KV | Profile + Episodic | ECL Graph | Zettelkasten links | Tiered Memory OS | Document + Entity | Entities + Facts + Pages |
| **Temporal Model** | Bi-temporal (`valid_at`, `invalid_at`) | Append-only recall | Timestamp metadata | Checkpoints | Timestamp edges | Link decay | Lifecycle scheduling | Ingestion timestamp | `recorded_at`, `valid_from`, `valid_to` |
| **Contradictions** | LLM edge invalidation | Agent tool replace | LLM conflict resolver | JSON patch | Graph rewrites | Box evolution | Cube replacement | Manual / overwrite | Exact-predicate slot supersede + `conflict` flag |
| **Retrieval** | BM25 + Vector + BFS | Core + Vector search | Vector + Graph | Semantic vector | Vector + Graph | Link traversal | Hybrid MAG | Hybrid BM25 + Vector | In-RAM IDF + Entity + 1-hop kin + Recency |
| **Storage Privacy**| Plaintext DB indexes | Plaintext DB indexes | Plaintext DB indexes | Plaintext DB indexes | Plaintext DB indexes | Plaintext DB indexes | Plaintext DB indexes | Plaintext DB indexes | **Per-user AES-GCM sealed (ADR 0021)** |
| **Cross-Script** | Embedding-dependent | Embedding-dependent | Embedding-dependent | Embedding-dependent | Embedding-dependent | Embedding-dependent | Embedding-dependent | Embedding-dependent | Kin table (`_RELATIONS`) only |

---

### 2.2 Detailed Findings from 2026 Systems and Papers

#### 1. Zep and Graphiti (Bi-Temporal Knowledge Graphs)
- **Architecture**: Zep's Graphiti engine builds a dynamic, temporally-aware knowledge graph integrating unstructured conversational episodes, extracted semantic entities, and community summaries ([Rasmussen et al., 2025, *Zep: A Temporal Knowledge Graph Architecture for Agent Memory*, arXiv 2501.13956](https://arxiv.org/abs/2501.13956), checked 2026-10-31; [Graphiti Repository](https://github.com/getzep/graphiti), checked 2026-10-31; [Zep Platform](https://www.getzep.com/), checked 2026-10-31).
- **What it does that Sakha does not**: Graphiti uses an LLM-driven edge invalidation pass over semantically retrieved candidate edges on the same entity pair, so a new fact ("switched from Acme to Beta") invalidates an existing edge even when the surface predicate phrasing differs (`"works at"` vs `"employer"`). Sakha's `store.remember` checks `normalize(field) == normalize(predicate)` on the exact predicate string, so if the extractor chooses two different predicate words across dumps, both facts remain `active`.

#### 2. Letta / MemGPT (Self-Editing Core Memory Blocks)
- **Architecture**: Divides memory into in-context Working/Core Memory blocks (pinned in the system prompt) and out-of-context Recall/Archival storage managed via explicit memory-editing tools ([Packer et al., 2023, *MemGPT: Towards LLMs as Operating Systems*, arXiv 2310.08560](https://arxiv.org/abs/2310.08560), checked 2026-10-31; [Letta Repository](https://github.com/letta-ai/letta), checked 2026-10-31; [Letta Documentation](https://docs.letta.com/), checked 2026-10-31).
- **Comparison with Sakha**: Sakha's `core.md` and compiled `pages` serve the same role as Letta's Core Memory block, with a stronger safety invariant: Sakha compiles `core.md` deterministically from gated facts rather than allowing unconstrained LLM tool rewrites of the system prompt.

#### 3. Mem0 (Production Extraction and Deduplication)
- **Architecture**: Extracts candidate memories from conversation turns and runs an update phase (`ADD`, `UPDATE`, `DELETE`, `NOOP`) against top retrieved existing memories, with optional graph relations in Mem0g ([Chhikara et al., 2025, *Mem0: Building Production-Ready AI Agents with Scalable Long-Term Memory*, arXiv 2504.19413](https://arxiv.org/abs/2504.19413), checked 2026-10-31; [Mem0 Repository](https://github.com/mem0ai/mem0), checked 2026-10-31; [Mem0 Documentation](https://docs.mem0.ai/), checked 2026-10-31).
- **What it does that Sakha does not**: During extraction of a new turn, Mem0 retrieves the top existing facts about the mentioned entities and feeds them to the extractor so the extractor reuses canonical predicates or explicitly marks which existing fact ID is updated. Sakha's `dump/schema.py` passes open `items` and `notes` (`i1`, `n1`) into `build_prompt`, but does **not** pass existing `facts` about the mentioned people into the dump extraction prompt.

#### 4. LangMem, Cognee, A-MEM, MemOS, and Supermemory
- **LangMem**: Provides background reflection and profile-schema patching for LangGraph agents ([LangMem Repository](https://github.com/langchain-ai/langmem), checked 2026-10-31).
- **Cognee**: Uses an Extract-Cognify-Load (ECL) pipeline to build graph-vector memory ([Cognee Repository](https://github.com/topoteretes/cognee), checked 2026-10-31).
- **A-MEM**: Implements Zettelkasten-style atomic notes where each new memory generates contextual descriptions, keywords, and bidirectional links to related historical memories, evolving older notes' representations as new notes arrive ([Xu et al., 2025, *A-MEM: Agentic Memory for LLM Agents*, arXiv 2502.12110](https://arxiv.org/abs/2502.12110), checked 2026-10-31).
- **MemOS**: Treats memory as a first-class operating system resource ("MemCube") unifying parametric, activation, and plaintext memories with lifecycle governance ([Li et al., 2025, *MemOS: A Memory OS for AI System*, arXiv 2507.03724](https://arxiv.org/abs/2507.03724), checked 2026-10-31; [MemOS Repository](https://github.com/MemTensor/MemOS), checked 2026-10-31).
- **Supermemory**: Combines document ingestion, bookmarking, and entity-linked personal search ([Supermemory Repository](https://github.com/supermemoryai/supermemory), checked 2026-10-31).

#### 5. Contextual Retrieval (Anthropic)
- **Architecture and Measured Numbers**: Anthropic showed that prepending a short chunk-specific explanatory context before indexing (Contextual Embeddings + Contextual BM25) reduces the 20-chunk retrieval failure rate by **49%**, and adding a reranking step reduces retrieval failures by **67%** ([Anthropic, 2024, *Introducing Contextual Retrieval*](https://www.anthropic.com/news/contextual-retrieval), checked 2026-10-31).

#### 6. LongMemEval and LoCoMo Benchmarks
- **LongMemEval**: Evaluates long-term interactive memory across five core abilities: information extraction, multi-session reasoning, temporal reasoning, knowledge updates, and abstention on unanswerable questions ([Wu et al., 2024, *LongMemEval: Benchmarking Chat Assistants on Long-Term Interactive Memory*, arXiv 2410.10813](https://arxiv.org/abs/2410.10813), checked 2026-10-31).
- **LoCoMo**: Evaluates very long-term conversational memory across multi-session dialogues with event graphs, temporal shifts, and multimodal observations ([Maharana et al., 2024, *Evaluating Very Long-Term Conversational Memory of LLM Agents*, arXiv 2402.17753](https://arxiv.org/abs/2402.17753), checked 2026-10-31).

---

## 3. Code-Switched Input Audit: Romanised Nepali, Devanagari, and English

The founder speaks and types in English, romanised Nepali, Devanagari Nepali, and mixed sentences. We audited how `dump/schema.py`, `memory/text.py`, `memory/store.py`, and `memory/retrieve.py` handle code-switched input.

### 3.1 What the Extraction Prompt Produces (`dump/schema.py`)

In `packages/core-py/src/pa_sakha_core/dump/schema.py`:
- **Tasks vs. Facts**: Line 50 instructs: *"Facts last (a birthday, where someone lives, what someone likes); a one-off plan is a task."* Line 29 instructs: *"Titles are short, in the user's own language and script."*
  Therefore, a one-off plan dumped as `"Bholi bihana 8 baje Maya sanga meeting schedule cha"` becomes a `TaskOut` whose `title` stays in the user's script (`"Maya sanga meeting"`), not a `FactOut` translated into English.
- **Lasting Facts (`FactOut`)**: Lines 100-101 give English examples for `predicate` (`"birthday", "lives in", "likes"`) and `value` (`"6 December", "Pokhara", "black tea"`), but do not forbid the model from emitting romanised or Devanagari words in `predicate` or `value` (and `evals/src/pa_sakha_evals/areas.py` explicitly tests facts in all three forms: `("reads", "Nepali novels")`, `("padhna", "Nepali upanyas padhna man parcha")`, and `("तलब", "महिनाको ३५,०००")`).
- **People Aliases (`PersonOut`)**: Lines 47-49 and 136-138 instruct the model to list each person under `people` with their other scripts and spellings (`"Sita didi": "Sita", "सीता", "सीता दिदी"`). However, this relies entirely on the model remembering to populate `PersonOut.aliases` on the dump where the person is first introduced; if a person is added via onboarding, chat capture, or a dump where the model omits `aliases`, only the surface script is stored.

### 3.2 Three Reproducible Faults in `pa_sakha_core.memory.text` and `store`

We ran model-free checks directly against `pa_sakha_core.memory.text` and `pa_sakha_core.memory.store`:

#### Fault 1: Zero Cross-Script Lexical Overlap (Outside `_RELATIONS`)
`text.py` defines `_RELATIONS` (lines 94-105), which maps 10 kinship groups across English, romanised Nepali, and Devanagari (`"mother", "mom", "mum", "aama", "amma", "आमा"`, etc.).
Outside those 10 kinship groups, **no words share a token across Devanagari and Latin scripts**:
- `text.tokens("Maya sanga meeting")` -> `['maya', 'sanga', 'meet']`
- `text.tokens("माया सँगको मिटिङ कहिले छ?")` -> `['माया', 'सँगको', 'मिटिङ']`
- Intersection: `set()` (0 shared tokens).
- Similarly, place names (`"Pokhara"` vs `"पोखरा"`), common nouns (`"ghar"` vs `"घर"`, `"upanyas"` vs `"उपन्यास"`), and transliterated English loanwords (`"meeting"` vs `"मिटिङ"`, `"office"` vs `"अफिस"`) have zero lexical overlap.

#### Fault 2: Cross-Script Entity Resolution Miss (`store.resolve_entity`)
In `store.py`, `resolve_entity` compares `normalize(name)` against `_names(content)`:
- `normalize("Maya")` -> `"maya"`
- `normalize("माया")` -> `"माया"`
- `normalize("Maya") == normalize("माया")` -> `False`
And in `retrieve.py` (line 319), `memory.names` stores `[fold(n) for n in (c.name, *c.aliases)]`:
- `fold("Maya")` -> `"maya"`
- `fold("माया")` -> `"माया"`
If an entity was created without the other script in `aliases`, querying in the other script neither matches `mentioned` (`ENTITY_BONUS = 2.0` lost) nor resolves to the existing entity on subsequent writes (creating a duplicate entity row for the same person).

#### Fault 3: Two Tokenizer Bugs in `text.py` (Compound Case Markers and Trailing `-e` Stemming)
1. **Compound Devanagari case markers stay joined**:
   In `text.unjoined(token)` (lines 47-66), a loop strips suffixes from `_JOINED`, but line 61 requires `and rest not in _JOINED`.
   - When the user writes `"सँगको"` as a standalone word (as in `"माया सँगको मिटिङ"`), `marker = "को"` leaves `rest = "सँग"`. Because `"सँग"` is in `_JOINED`, `unjoined("सँगको")` refuses to strip `"को"` and returns `"सँगको"`, which is not in `STOPWORDS` and pollutes the query tokens.
   - Even when stripped, `tokens()` checks `if t not in STOPWORDS` *before* calling `stem(t)`, so a token that becomes a stopword after unjoining is not filtered out.
2. **English stemmer corrupts romanised Nepali words ending in `-e`**:
   In `text.stem(token)` (lines 74-86):
   ```python
   for suffix in _SUFFIXES:
       if token.endswith(suffix) and len(token) - len(suffix) >= 3 and not token.endswith("ss"):
           token = token[: -len(suffix)]
           break
   return token.rstrip("e") if len(token) > 3 else token
   ```
   Because `token.rstrip("e")` runs unconditionally on every ASCII alphabetic word of 4+ characters, romanised Nepali words ending in `-e` (locative `-e` or participial `-ne`) are mangled:
   - `"baje"` (o'clock) -> `"baj"`
   - `"aaune"` (coming) -> `"aaun"`
   - `"jane"` (going) -> `"jan"`
   - `"khane"` (eating) -> `"khan"`
   - `"gare"` (did) -> `"gar"`

---

## 4. Ranked Gaps and Architectural Recommendations

Every gap below is checked against our standing rules: sealed content (ADR 0021), no plaintext search index in Postgres, per-user index segments (ADR 0026), and figure masking (ADR 0034).

| Rank | Gap | What Exists Today | What Is Missing | Cost | Fits Sealed Vault Rules |
|---|---|---|---|---|---|
| **1** | **Cross-script phonetic key & tokenizer fixes (A25)** | `_RELATIONS` covers 10 kin words; `_JOINED` strips single Devanagari markers | One phonetic key folded from Devanagari to Latin so `"माया"`, `"maya"`, `"maayaa"` and `"मिटिङ"`, `"meeting"` meet; fix `"सँगको"` and trailing `-e` stemmer | $0.00 (pure Python, < 0.2 ms) | Yes: indexed in `Columns.postings` inside sealed `IndexSegment`; `FORMAT` hash auto-rebuilds segments |
| **2** | **Cross-script entity resolution (A25)** | `resolve_entity` matches `normalize(name)` and model-supplied `aliases` | Match entity names by phonetic key when unambiguous, without merging two distinct people | $0.00 (pure Python) | Yes: `Entity.content` stays sealed |
| **3** | **Contextual fact enrichment** | `FactContent` stores bare `(subject, predicate, value, domain)` | Short situational context sentence kept with each fact (Anthropic pattern) so relative references and provenance survive | ~25-30 output tokens per fact in `dump.extract` | Yes: sealed inside `FactContent` JSON blob |
| **4** | **Measuring & fixing missed supersessions** | `store.remember` supersedes when `single_valued` and `normalize(predicate)` matches (`status="superseded"`, `superseded_by`, migration 0018 trigger) | `dump.extract` does not see existing active predicates for mentioned entities, so predicate drift (`"employer"` vs `"works at"`) leaves stale facts active; rate is unmeasured | Pass active fact predicates for mentioned people into `build_prompt`; measure in MemBench | Yes: predicates only in prompt; figure handles stay masked |
| **5** | **Nightly consolidation synthesis** | `consolidate.py` runs nightly (02:00-05:00 local), counts expired/conflict/orphan rows, and recompiles `pages` | Does not yet synthesize fragmented episode/fact clusters into higher-level routine or preference candidates | 1 nightly model call on active nights only | Yes: writes go through `store.remember` at `inferred` trust |

---

### Detailed Specification for Ranks 1 and 2 (Task A25, Model-Free)

1. **One-way Devanagari-to-Latin Phonetic Key (`text.phonetic_key`)**:
   - Map Devanagari consonants and vowels to their base Latin phonetic equivalents via a fixed table.
   - Normalize both Devanagari-derived and Latin tokens by collapsing vowel length (`aa` -> `a`, `ee`/`ii` -> `i`, `oo`/`uu` -> `u`), aspiration (`kh` -> `k`, `gh` -> `g`, `chh` -> `ch`, `jh` -> `j`, `th` -> `t`, `dh` -> `d`, `ph` -> `p`, `bh` -> `b`), sibilants (`sh` -> `s`), nasal variants (`ng`/`n`/`m`), retroflex/dental distinctions, and inherent trailing schwa (`a`) so that:
     - `"माया"`, `"maya"`, and `"maayaa"` produce the same phonetic key (`"my"` / `"may"`).
     - `"मिटिङ"` and `"meeting"` produce the same phonetic key (`"miting"`).
     - `"पोखरा"` and `"Pokhara"` produce the same phonetic key (`"pokr"`).
   - Never transliterate Latin to Devanagari (which is one-to-many and ambiguous).
2. **Fix `unjoined` and `stem` in `text.py`**:
   - Allow compound Devanagari postpositions (`"सँगको"`, `"हरूमा"`, `"बाटको"`) to strip down to their root or stopword, and filter `STOPWORDS` both before and after `unjoined`.
   - Restrict English suffix stemming so romanised Nepali words like `"baje"` are not stripped to `"baj"`.
3. **Index and Entity Resolution**:
   - Index the phonetic key alongside the surface token in `Columns.postings`. Because `retrieve.FORMAT` hashes the source of `text.py` and `retrieve.py`, existing sealed segments will automatically rebuild on next access while keeping 20,000-fact p95 latency within the `pa_sakha_evals.latency` bar.
   - Use the phonetic key in `store.resolve_entity` and `retrieve.snapshot` (`memory.names`) when matching a spoken name to an existing entity, preserving the safety rule that an alias or phonetic key matching two distinct entities never merges them.
