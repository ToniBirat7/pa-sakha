# Working with a second assistant

Written 2026-10-12, when the founder set up Codex beside the assistant that writes to `main`.
It applies to any second assistant (Codex, Antigravity).
The rule it rests on is A-50 in [open questions](open-questions.md): one assistant writes to `main`, the second reviews, or writes in a git worktree of its own.

## The rules

1. One writer to `main` at a time.
   While the first assistant is working it is the writer; the second does not commit to `main`, push, or touch the first assistant's worktrees under `/tmp/claude-1000/`.
2. One spender of the free provider quota at a time.
   The free keys carry about one eval run an hour and reset at about 12:45 Nepal time, so a second assistant calling a model voids the first one's reading.
   The second assistant runs nothing that calls a provider: no eval with `--system model` or `--run model`, no `gate`, no `llm.smoke`.
   Tests are fine: `tools/check.sh` and `pytest` call no provider.
3. The second assistant never opens `.env` and works from a worktree that has none.
   Whatever it reads is sent to its own provider.
4. What the second assistant says is input.
   Each finding is checked against the code before anything changes, and a finding that cannot be reproduced is not acted on.
5. When the first assistant is unavailable and the founder hands over, the second may take the writer's place (approved 2026-10-12, A-68).
   It then reads `CLAUDE.md` and the newest "Where to resume" in the [progress log](progress-log.md), runs `tools/check.sh` and reads its exit code before each push, and ends with a dated progress-log entry that says who wrote it.
   Without that hand-over it writes on its own branches only.

## What the second assistant is best used for

| Work | How | Why it is worth it |
|---|---|---|
| Review of a branch before it is merged | Read `git diff main...<branch>`; report at most ten findings as `path:line`, the defect, and the input that makes it fail; say which were reproduced by a test | A second model misses different things; most of the Day 16 relay's findings were real ([review](../research/review-of-the-day-16-relay.md)) |
| A bug hunt in one named module | In its own worktree on a branch `codex/<topic>`: write a test that fails, commit it, and stop there or add the fix | A failing test is a finding that needs no argument |
| Reading eval logs | Map each miss to what memory held and to the code path, citing lines | It costs no quota and the first assistant then starts from a checked list |
| Research with sources | A question with a named output: URLs, check dates, what was not found | Runs beside the build without touching it |
| Offline features that call no model | On `codex/<topic>`, with tests, one topic a branch | Reviewed and cherry-picked by the writer after the gate |

Not for the second assistant: anything that changes a prompt, a model registry file or what a prompt holds (ADR 0027 wants a trial, and trials spend the quota), migrations (two branches adding the same migration number collide), and `docs/plan/` (the writer keeps those).

## How work passes between them

- From the second assistant to the writer: a branch.
  It makes its worktree outside `/tmp` (for example `git worktree add ~/.cache/pa-sakha/codex-wt/<topic> -b codex/<topic> main`), commits there, and puts its findings in the commit message or in `REVIEW.md` at the top of that branch.
  The writer reads `git log main..codex/<topic>`, reproduces, runs the gate, and cherry-picks or declines with the reason in the progress log.
  This replaces pasting through the founder, which loses line numbers and makes the founder the courier.
- From the writer to the second assistant: the newest "Where to resume" block, and the step table of the newest replan in the [implementation plan](implementation-plan.md).
  A task for the second assistant names one module or one branch and what the answer must contain.
- Branch names: `try/` is the writer's (waiting on a trial), `codex/` is the second assistant's.
  Neither rebases the other's.

## Keeping the second assistant's context small

- One task a session, and a new session for the next one; a long session re-reads its own history at every step.
- It reads `CLAUDE.md` (which `AGENTS.md` links to), the one "Where to resume" block, and the files of its task.
  The progress log is over 360 KB: never read it whole.
- Medium reasoning effort for reviews and bug hunts; low is enough for reading logs.
- Ask for findings as a short list with line numbers, not prose.

## Calling Codex from the writer's session

Works since 2026-10-12 with the model the founder's account serves: `codex exec -s read-only -m gpt-6-sol -c 'model_reasoning_effort="medium"' --ephemeral -o <findings file> "<task>" < /dev/null` (Codex CLI 0.156.1).
The first try named `gpt-6.1-sol` and was refused: "The 'gpt-6.1-sol' model is not supported when using Codex with a ChatGPT account."
Without `< /dev/null` it waits on standard input and never starts.
It is run with `-C` pointing at a worktree that has no `.env`.
The writer uses it for a read-only review of each `try/` branch before merging; its findings are checked like any other.
To stop a stuck run, stop that one process by its id: stopping every process named `codex` ends the founder's own sessions too.

## Working in parallel (from 2026-10-13)

The founder wants Codex to carry a real share of the building, on tasks the writer writes ([third brief](../product/brief-2026-10-13.md)).
The rules above do not change: the founder chose branches that the writer merges (A-75).
What changes is the habit: every step of the plan is cut into a part that needs no model, which goes to Codex with a written task, and a part that needs a model, a migration or a prompt, which stays with the writer.
The founder pastes a task into a new Codex session; Codex leaves a branch; the writer reproduces, gates and cherry-picks.

A task says: the branch and worktree, the files it may create or change, the interface, the cases its tests must hold, what it must not do, the commands that prove it, and what to hand back.

Setting up a worktree, the same for every task (the repository is on NTFS, so the virtual environment is a link):

```sh
cd "/run/media/tonibirat/New Volume/pa-sakha"
git worktree add ~/.cache/pa-sakha/codex-wt/<topic> -b codex/<topic> main
cd ~/.cache/pa-sakha/codex-wt/<topic>
ln -sfn ~/.cache/pa-sakha/venv .venv
export PYTHONPATH=$PWD/packages/core-py/src:$PWD/evals/src:$PWD/services/api/src
```

### Task C1: the masker (step U2)

```text
You are the second assistant on pa-sakha. Read AGENTS.md first, then
docs/plan/working-with-a-second-assistant.md and docs/adr/0034-the-whole-life-kept-and-sensitive-figures-masked.md
(section "What a provider sees"). Do not read docs/plan/progress-log.md.

Work only in a worktree at ~/.cache/pa-sakha/codex-wt/masker on branch codex/masker (set it up
with the commands in "Working in parallel"). Never commit to main, never push, never open .env,
never call a model or a provider, never run an eval that does. No new dependency. No migration.

Build one module and its tests, and wire it into nothing:
  packages/core-py/src/pa_sakha_core/masking.py
  packages/core-py/tests/test_masking.py

Purpose: before text goes to a model provider, exact sensitive figures and identifiers are
replaced by handles; when the model's reply comes back, the handles are replaced by the exact
original text. Pure functions over strings, standard library only, compiled patterns.

Interface:
  Kind = Literal["phone", "account", "card", "tax_id", "citizenship", "passport",
                 "blood_pressure", "glucose", "weight", "heart_rate", "temperature", "money"]
  IDENTIFIERS and HEALTH and MONEY: frozensets of Kind, and ALL their union.
  class Vault:  # one per model run, like pa_sakha_core.agent.refs.Refs (read that file first)
      def __init__(self, kinds: frozenset[Kind] = ALL) -> None
      def mask(self, text: str) -> str
      def unmask(self, text: str) -> str
      def held(self) -> list[tuple[str, Kind, str]]   # handle, kind, the exact original text
A masked figure reads "[m1 blood pressure]": "m" and a number in order of first appearance, then
the kind in plain words. The same original text gets the same handle every time in one Vault, so
a prompt whose start has not changed reads the same on the next call. Masking text that is
already masked changes nothing. unmask accepts the forms a model copies: "[m1 blood pressure]",
"[m1]", "(m1)", "m1" as a whole lower-case word; a handle the Vault never gave is left as it is.
unmask(mask(t)) == t for every t.

What to find (English, romanised Nepali, Devanagari and Hindi; Devanagari digits ०-९ count as
digits; the original characters come back exactly on unmask):
  - phone: Nepal (+977, 98xxxxxxxx, 97xxxxxxxx, landlines with an area code) and India (+91).
  - card: 13 to 19 digits with spaces or hyphens that pass the Luhn check.
  - account: 9 to 18 digits next to a word for a bank account (account, a/c, khata, खाता).
  - tax_id: India's PAN (AAAAA9999A); a 9-digit number next to "PAN" or "VAT" for Nepal.
  - citizenship, passport: the number next to those words (nagarikta, नागरिकता, passport, राहदानी).
  - blood_pressure: "145/95", with or without mmHg, next to bp, pressure, प्रेसर, or when both
    numbers are in a plausible range (70 to 260 over 40 to 160).
  - glucose: a number with mg/dL or mmol/L, or next to sugar, glucose, सुगर.
  - weight, heart_rate, temperature: a number with kg, bpm, °F or °C next to a word for it.
  - money: an amount with a currency before or after it (Rs, Rs., NPR, रु, रू, INR, ₹, $, USD),
    with commas, decimals, and the words k, lakh, lac, crore, हजार, लाख, करोड.
What must never be masked: dates in any form (2026-10-13, 13/10, 12 October, Asoj 27), times
(10:30, 7 pm), years, plain counts ("3 times", "2 weeks"), ages, row refs like "r12", UUIDs,
version numbers, and percentages.

Tests (pytest, one table of cases, at least 80 rows across the four ways of writing, each row:
the text, the kinds expected, the exact substrings that must be gone after mask): the round
trip; that no masked substring survives; that nothing in the never list changes; stable handles;
idempotence; unmask of each copied form; `kinds` limiting what is masked; a 20,000-character
text of mixed lines masked without error. Write the tests first and see them fail.

Style: match pa_sakha_core/agent/refs.py (docstring that says why, short functions, no classes
beyond Vault). Lines at most 100 characters. No em or en dashes anywhere, no emojis. Type hints
that pass pyright strict.

Prove it, from the worktree:
  .venv/bin/python -m pytest -q packages/core-py/tests/test_masking.py
  .venv/bin/python -m ruff check packages/core-py/src/pa_sakha_core/masking.py packages/core-py/tests/test_masking.py
  .venv/bin/python -m ruff format --check packages/core-py/src/pa_sakha_core/masking.py packages/core-py/tests/test_masking.py
  .venv/bin/python -m pyright packages/core-py/src/pa_sakha_core/masking.py

Hand back: commits on codex/masker, and REVIEW.md at the top of the branch with (1) the output
of the four commands, (2) the median time to mask a 4,000-character prompt, measured with
time.perf_counter over 200 runs, (3) an honest list of what the patterns miss (figures written
as words, amounts with no currency, anything else you found), each with an example. Do not
paper over a miss by widening a pattern until the never list breaks.
```

### Task C2: where extraction assumes its kinds (step U3, read-only)

```text
You are the second assistant on pa-sakha. Read AGENTS.md first. Read-only: edit nothing, call no
model, open no .env. Low reasoning effort is enough.

ADR 0034 (docs/adr/0034-the-whole-life-kept-and-sensitive-figures-masked.md, "What is kept")
proposes a new kind of memory, the episode, extracted from a brain dump beside tasks,
commitments, notes and facts. Before it is built, list every place that would have to change.

Read packages/core-py/src/pa_sakha_core/dump/ (schema.py, extract.py and the rest),
packages/core-py/src/pa_sakha_core/memory/pages.py, memory/retrieve.py, memory/store.py,
db/models.py, db/sealed.py, chat.py (only where it reads items, facts or pages),
services/api/src/pa_sakha_api/routes/dumps.py, evals/src/pa_sakha_evals/dumps/ and
evals/src/pa_sakha_evals/membench/.

Report as a table, one row a place: path:line, what it assumes today (for example "an entry is
one of four kinds", "what is done is dropped", "a page cites facts only"), and what an episode
would need there. Then three short lists: tests that pin the current kinds, eval suites whose
baselines would have to be written again, and anything that would make an episode leak where a
highly sensitive fact is kept out today. At most 40 rows; no prose beyond that; no praise.
```
