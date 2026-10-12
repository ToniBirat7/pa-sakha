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
