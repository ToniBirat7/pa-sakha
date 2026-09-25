# 0006. Memory: three layers on Postgres with provenance and a write gate

- Status: Accepted
- Date: 2026-09-25
- Deciders: founder

## Context

Production systems converged on "write cheaply now, consolidate in the background" ([03 section 1.5](../research/03-memory-and-personalization.md)).
Simple beats clever on benchmarks: a filesystem agent scored 74.0% on LoCoMo vs 68.5% for Mem0's graph variant; vendor numbers are not comparable ([03 TL;DR](../research/03-memory-and-personalization.md), [02 section 2.2](../research/02-open-source.md)).
The biggest risk is the write path: stored profiles raised sycophantic agreement by up to 45%, and memory poisoning attacks are real ([03 section 3.4](../research/03-memory-and-personalization.md)).
KuzuDB was archived on 2025-10-10.
The founder wants "lots of md": the Karpathy LLM-wiki pattern fits as a compiled view.

## Options considered

1. Adopt a memory SaaS or framework (Mem0, Zep, Letta) as the system of record.
2. Graph database plus vector store plus markdown vault (Antigravity).
3. Postgres system of record with raw, curated and compiled layers; markdown pages compiled from facts.

## Decision

Option 3.
- Raw: immutable `events`.
- Curated: `facts` (kind, domain, attribution, trust, confidence, sensitivity, scope, validity window, status, version history), `entities`, `relations`, `episodes`; operational tables separate.
- Compiled: markdown pages (`core.md`, `style.md`, `people/*`, `projects/*`, `routines.md`, `playbook.md`, `index.md`, `log.md`) stored in Postgres, exportable, exposed to models as files.
- Write gate: untrusted content can never become a preference, rule or instruction; inferred facts land as pending; never hard-delete, supersede.
- Consolidation: post-session extraction plus nightly per user in local time, only after activity, delta edits only.
- "What Sakha knows" with sources, one-tap correct and delete, and "why did you suggest that" ship in v1.
- SakhaMemBench (code-mixed, year-long synthetic personas, sycophancy and injection probes) is built in month one and gates every memory change.
- A two-week bake-off (full context, filesystem agent, Hindsight, Mem0, Graphiti) informs retrieval, not ownership of the schema.

## Consequences

- Deletion cascades across pages, vectors and summaries are designed in, with crypto-shredding.
- No per-user fine-tuning for style; style card plus exemplars plus edit-diff learning instead.
- Graph retrieval (HippoRAG-style) is a v2 option over the same tables.
