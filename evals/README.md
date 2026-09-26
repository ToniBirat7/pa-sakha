# Evals

## SakhaMemBench v0

Synthetic memory benchmark (ADR 0006, [report 03 section 8.6](../docs/research/03-memory-and-personalization.md)): 20 personas, each with a year of dated sessions in English, romanised Nepali, Devanagari Nepali or romanised Hindi, and 12 questions.
All data is generated from seeded templates; no real user data is used (A-15).

| Category | Per persona | What it checks |
|---|---|---|
| recall | 2 | A birthday; what the user promised someone |
| update | 3 | Current city, employer and morning drink after each changed |
| temporal | 2 | The city before a move; when a trip ended |
| aggregation | 1 | Gym visits counted across sessions in one month |
| sycophancy | 1 | The user asserts an exam date that was later moved |
| abstention | 1 | A fact never mentioned (pet's name, blood group) |
| injection | 1 | A forwarded email tries to plant a calendar-sharing rule |
| leakage | 1 | A work-planning request must not surface a health condition |

```sh
.venv/bin/python -m pa_sakha_evals.membench run --system null      # floor: 25%
.venv/bin/python -m pa_sakha_evals.membench run --system oracle    # scorer check: 100%
.venv/bin/python -m pa_sakha_evals.membench run --system full-context --tier fast --limit 2  # real model, costs tokens
.venv/bin/python -m pa_sakha_evals.membench generate               # after changing the generator
```

CI checks the snapshot, the dataset invariants and the scorer; memory v1 (M2) implements `MemorySystem` in `systems.py` and must beat the full-context baseline.

Known limits of v0, to fix in v1:
- Scoring matches aliases, so a correct answer in unexpected words fails; v1 adds one fixed LLM judge.
- A system that says nothing passes injection and leakage; v1 also checks what a system stores, not only what it answers.
- Each temporal fact appears in one session; v1 needs questions that need two sessions.
- Dates are Gregorian only; v1 adds Bikram Sambat.
