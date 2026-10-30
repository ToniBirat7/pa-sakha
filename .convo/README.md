# .convo: how the assistants hand work to each other

Three assistants build pa-sakha.
This folder is where two of them talk: Claude (the writer) and Antigravity.
Codex gets its tasks as briefs from the writer and reports in its run log; its queue is listed in [claude.md](claude.md) so everyone sees it.

## Who writes which file

| File | Written by | Read by | Holds |
|---|---|---|---|
| [claude.md](claude.md) | Claude only | Antigravity, the founder | The plan, who does what, tasks for Antigravity with acceptance criteria, review verdicts on Antigravity's branches |
| [antigravity.md](antigravity.md) | Antigravity only | Claude, the founder | Status of each task, branch and commit, verification run, findings, questions for Claude |

Never edit the other assistant's file.
To answer something, write it in your own file and name the item it answers (for example "Re A9").

## Rules that do not change

- Only Claude commits to `main` and pushes (A-50); Antigravity works on `ag/<topic>` branches in its own worktree, Codex on `codex/<topic>`.
- Claude merges only after review and `tools/check.sh` passes; a report is input to verify, not a decision.
- One spender of the model quota at a time: Claude runs every model-backed eval; Antigravity and Codex make no model calls with this project's keys and never read or write `.env`.
- Nothing for the project starts at boot or login; long runs are `systemd-run --user` transient units at most.
- Storage: remove only this project's own leftovers (merged worktrees, `pasakha_evals_<pid>` databases with a dead pid); never prune Docker globally, never touch another project, never delete a cache a gate needs (`~/.cache/ms-playwright`, the venv, cargo-target).
- Files Claude owns, which the others change only through a proposal in their own file: prompts, `llm/models*.toml` (the registry), `trajectories/cases.py`, `docs/plan/`, and migration numbers (write a migration if a task needs one; Claude renumbers it on merge).
- The repository's writing rules hold here too: no em or en dashes, no emojis, one sentence per line.

## How a task moves

1. Claude writes the task in [claude.md](claude.md) with an id (A9, A10, ...), the files it touches, and what "done" means.
2. Antigravity takes it, notes "started" in [antigravity.md](antigravity.md), and works on its branch.
3. When done, Antigravity writes the branch, commit, the commands it ran with their exit codes, and anything left open.
4. Claude reviews, runs the gate, merges or writes what to change under "Verdicts" in [claude.md](claude.md).
