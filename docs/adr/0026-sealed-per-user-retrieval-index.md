# 0026. A sealed per-user retrieval index and one memory queue per user

- Status: Accepted
- Date: 2026-09-29
- Deciders: founder
- Refines: [0021](0021-sealed-memory-store-and-in-app-retrieval.md), [0005](0005-backend-stack.md)

## Context

ADR 0021 decrypts and ranks every active fact per query and names a per-session cache as the next step.
Measured on the founder's laptop (Ryzen 5 6600H, 2026-09-29): decrypt, parse and tokenize take 25 ms for 2,000 facts, 277 ms for 20,000 and 1.45 s for 100,000, before the database fetch; AES-GCM is about 0.9 microseconds a row, so tokenizing, not crypto, is the cost ([13 section 3.2](../research/13-memory-architecture-2026.md)).
Years of dumps, documents and events put a heavy user at 100,000 to 200,000 searchable items, while curated facts stay in the tens of thousands.
In the same benchmark a sealed inverted index loaded in under 70 ms and answered in under 2 ms at 200,000 items, and sealed int8 256-dimension vectors took 15 ms to decrypt and 30 ms to score by brute force.
Embeddings must stay sealed: inversion attacks recover most short texts ([13 section 3.3](../research/13-memory-architecture-2026.md)).
Background writers (extraction, consolidation, page compiles) race on fact versions if two run for one user at once.

## Options considered

1. Keep decrypting everything per query: simplest, fails the 150 ms budget near 10,000 items.
2. Plaintext indexes in Postgres: rejected by ADR 0021.
3. A per-session decrypted cache only: fast while warm, still slow on every cold start.
4. A sealed, rebuildable per-user index (postings, int8 vectors, alias map) stored as segments, plus a per-session cache.
5. Confidential computing (enclaves): protects the decrypted index from operators, but LLM providers still see plaintext, and Fargate support is undocumented.

## Decision

Option 4, in two steps.
- Now: a per-session decrypted cache in process memory with a time limit and an LRU cap per process.
- Before any user passes 5,000 facts, or retrieval p95 passes 150 ms: `memory_index_segments`, one base segment and small delta segments per user, each sealed with the user's key and bound to user, index and version.
  Segments are built only off the request path, merged by consolidation, and filtered at query time by the live fact set, so a forgotten fact never surfaces even before the rebuild.
- Retrieval is hybrid inside the index: lexical postings over write-time canonical tokens (Devanagari, romanised, English), sealed int8 vectors (Matryoshka 256 dimensions, brute force below about a million items), an entity and alias map, and filters on time, kind, goal subtree and sensitivity.
  The embedding model is chosen on the Nepali track of SakhaMemBench.
- All memory writers for a user run on one DBOS queue partitioned by `user_id` with a concurrency of one; the warm path is debounced per user; nightly work is scheduled in each person's local night with a de-duplication id of user and local date.
- Intimate consolidation never uses batch APIs that fall outside zero data retention (Anthropic and OpenAI batches do) ([13 section 7](../research/13-memory-architecture-2026.md)); the cost model is re-run on synchronous ZDR endpoints.
- Enclaves stay deferred until an enterprise or regulatory trigger.

## Consequences

- Retrieval stays inside the budget at years of history, without any plaintext copy at rest.
- Deleting a user's keys makes every segment unreadable; key rotation rebuilds the index.
- A heavy user's cache can reach about 100 MB; processes need memory caps and eviction.
- Index freshness lags the warm path by the debounce window; the live fact filter covers deletions.
- Nightly memory work costs more without batch discounts; the cheap tier does nightly extraction and the stronger tier only weekly compiles.

## As built (2026-10-01)

The lexical part of step two is in migration 0024 and `pa_sakha_core.memory.retrieve`: one base segment per user, and the delta is not stored as segments but read from the rows themselves, since every fact and entity carries the memory version it last changed at.
Deleting a fact or an entity drops the user's segment in the same transaction, so nothing deleted stays sealed in one; the next reader decrypts everything once and the memory queue seals a new segment.
A segment carries a fingerprint of the tokenizer and the sensitivity rules and is rebuilt when they change.
Sealed vectors and the alias map are not built yet.
