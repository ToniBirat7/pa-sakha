# 0024. The life model: a goal hierarchy, full bi-temporal facts, and an observation log

- Status: Accepted
- Date: 2026-09-29
- Deciders: founder
- Refines: [0006](0006-memory-architecture.md), [0021](0021-sealed-memory-store-and-in-app-retrieval.md)

## Context

The founder's second brief asks for "their own big hierarchy" per user: life vision and values, goals, projects, people, routines and the stream of days, so Sakha can relate the past, plan the future and act now ([brief](../product/brief-2026-09-29.md)).
Today `items` holds tasks, reminders, commitments and notes with no parent, so a goal cannot own projects and tasks, and planning cannot decompose anything ([13 section 2.1](../research/13-memory-architecture-2026.md)).
`facts` has a validity window, `recorded_at` and versions, but no system-time end, so "what did Sakha believe on 1 March" walks the version table.
2026 evidence favours layers: a curated always-loaded page alone fell from 96% to 72% recall of evicted content by week nine, while a layered design held 96.8%, and a dated observation log is the best public LongMemEval result (84.23% with gpt-4o, above the 82.4% oracle) ([13 sections 1.2 and 1.4](../research/13-memory-architecture-2026.md)).
Nothing new argues for a graph database: graph structure helps only when relations are meaningful and kept valid, which entity links and relation facts already give us ([13 section 2.3](../research/13-memory-architecture-2026.md)).

## Options considered

1. A graph store (Neo4j, FalkorDB via Graphiti) for the hierarchy: expressive, but a second store outside sealing and crypto-shred, and no evidence of better recall at per-user scale.
2. Markdown pages as the source of truth for goals: readable, but loses evicted content and cannot be queried for scheduling.
3. The hierarchy as rows in `items` with a parent link, plaintext structure and sealed content, plus compiled pages over it.

## Decision

Option 3.
- `items` gains `parent_id` (self reference), `target_at`, `recurrence` (RRULE text) and `progress`, and the kinds `vision`, `value`, `goal`, `project`, `milestone` and `routine` next to today's `task`, `reminder`, `commitment` and `note`.
  Titles, reasons, notes and definitions of done stay in the sealed `content` blob; kind, parent, dates and progress are plaintext operational columns, which leak structure but not meaning.
- Sakha proposes children for a goal; the person approves them (a reversible write with undo, ADR 0010); nothing enters the hierarchy from untrusted content.
- `facts` gains `retired_at` (when Sakha stopped believing it), completing world time (`valid_from`, `valid_to`) and system time (`recorded_at`, `retired_at`).
- Pages gain `vision.md` (values, vision, active goals in one line each), `goals/<slug>.md` (why, projects, next actions, blockers, evidence) and `recent.md`, a dated observation log of the last weeks (3,000 to 6,000 tokens) written by the warm path and pruned by consolidation.
  Pages stay compiled views that cite fact and item ids (ADR 0021); `recent.md` sits in the cached per-user prompt prefix.
- Entity aliases are canonicalized at write time across Devanagari, romanised Nepali and English by the extracting model, because deterministic matching failed cross-lingual canonicalization in a 2026 study ([13 section 1.2](../research/13-memory-architecture-2026.md)).
- Consolidation writes a shadow version of pages and facts, runs checks (churn, the store-integrity suite on a sample), then promotes or discards it.

## Consequences

- Planning reads a goal subtree with one recursive query and decrypts only the titles it needs.
- The morning plan, weekly review and "why did you suggest that" can cite the goal behind every item.
- Every new kind needs extraction rules, UI in three clients and eval cases (plan quality S6, store integrity S2 in [report 14](../research/14-evals-and-testing.md)).
- Plaintext structure (how many goals, how deep, target dates) is visible to operators; content is not.
- Migration: existing items get `parent_id` null; no data rewrite.

Note (2026-09-29, migration 0018): a reminder is not a kind; it is a task with `remind_at`, so the stored kinds are `task`, `commitment` and `note` plus the six above.
The parent rules (same user, no cycles) and `retired_at` are enforced by triggers, so every write path keeps them.
