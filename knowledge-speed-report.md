# Knowledge speed report

Measured 2026-10-19 in the `codex/knowledge-speed` worktree without a database or model calls.
Postgres at `127.0.0.1:5434` did not respond, so SQL execution, ORM hydration, and the full database latency command could not be timed here.

## Twenty thousand fact profile

The offline fixture followed the latency eval's 300 people and fact vocabulary, with 20,000 sealed active facts and 33 distinct predicate-value pairs.
It used real AES-GCM blobs, `Sealer`, `FactContent`, and `FactView`, with an in-memory session standing in for query results.
The original path was replayed with its previous `Sealer.open` implementation, and each median below came from at least three runs.

| Work | Offline measurement |
|---|---:|
| Full `knowledge` call, original | 1,030.5 ms p50 |
| Full `knowledge` call, current | 588.8 ms p50 |
| Database query and ORM hydration | Not measured |
| 20,000 per-row `Sealer.open` calls, original | 858.0 ms p50 |
| 20,000 per-row `Sealer.open` calls, current, repeated content | 197.0 ms p50 |
| 20,000 AES-GCM decryptions including associated-data construction | 85.2 ms p50 |
| 20,000 Pydantic validations, uncached sensitivity decisions | 638.4 ms p50 |
| 20,000 Pydantic validations, one repeated decision cached per request | 43.0 ms p50 |
| 20,000 trivial awaits alone | 1.86 ms p50 |
| 20,000 `FactView` constructions | 177.6 ms p50 |
| `_names` opening 300 sealed entities | 29.9 ms p50 |
| Two stable sorts of 20,000 views | 2.8 ms p50 |
| `_held` for this all-active fixture | 0 ms, no conflicts |

The local test keyring fetched and unwrapped one data key per `Sealer` instance, with a 0.003 ms median for the local unwrap itself.
This does not estimate a remote KMS miss.
The remaining time inside `Sealer.open` includes blob parsing, Pydantic setup, object allocation, and the coroutine calls; the trivial-await result shows that suspension syntax alone is a small part.

For a separate mixed fixture with 2,000 conflicts and 18,000 active facts, `_held` took 226.9 ms p50 when it queried and reopened active facts after the new sensitivity cache was enabled.
Reusing active facts already opened by the full list took 83.7 ms p50 in that fixture.
A conflict-only list still queries active facts so its `replaces` values remain complete.

## Stale-value check

For 2,000 sealed facts about one subject with six predicates, distinct values, and 334 matching facts, the in-memory scan fell from 88.5 ms to 32.7 ms p50.
The new scan authenticates and decrypts every candidate row, reads its predicate, and fully validates only rows in the requested slot.
The earlier 134 ms figure for the database-backed 20,000 fact case includes work this sandbox could not measure again.

## Verification and handoff

The two offline sealing tests passed and compare cached output with ordinary validation, including a sensitivity upgrade and predicate-only selection.
The database output-equivalence test compares every `model_dump` and JSON rendering for active, pending, and conflict facts across domains, and checks conflict-only listing.
The existing stale-value tests remain in `test_memory.py`.
The requested pytest file run had 12 passes and 28 setup errors because Postgres did not respond.
Ruff check, Ruff format check, and strict Pyright passed on the touched Python files.
Pyright used a temporary config pointing at this worktree's source because the shared virtual environment resolves editable packages in the main worktree.
Postgres-dependent tests and the `pa_sakha_evals.latency` timings need to be rerun by the writer with a reachable database.
The writer should check the end-to-end 20,000 fact timings and the benefit when a person's predicate-value pairs are mostly unique.
