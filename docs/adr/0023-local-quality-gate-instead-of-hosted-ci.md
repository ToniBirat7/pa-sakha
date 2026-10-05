# 0023. A local quality gate instead of hosted CI, for now

- Status: Accepted
- Date: 2026-09-28
- Deciders: founder

## Context

Until 2026-09-28, three GitHub Actions workflows ran on every pull request and push to `main`: `ci.yml` (Python, TypeScript, the web end-to-end run, the stack smoke test, and the desktop app on Linux and Windows), `docs.yml` (dashes and relative links) and `evals.yml` (the weekly model-backed gate).
Every change waited on a pull request and the slowest job, the Windows desktop build, before it could merge.
The founder decided that this wait costs more than it saves while one builder works on the repo, and asked to remove hosted CI and to build, test locally and push.
The checks themselves stay: ADR 0014 (license scan), ADR 0010 (safety suites) and the docs rules still apply, and they now run on the builder's machine.

## Options considered

1. Keep hosted CI and trim it to the fast jobs: keeps an independent record of every change, but every change still goes through a pull request and waits on runners.
2. A local gate script, run before every push to `main`: no waiting on runners and no pull request per change; nothing enforces it except discipline, and nothing covers Windows.
3. A git pre-push hook that runs the gate: enforced, but it runs even for docs-only pushes and is easy to skip with `--no-verify` anyway.

## Decision

Option 2.
Remove `.github/workflows/`; keep `dependabot.yml`, issue templates and CODEOWNERS.
`tools/check.sh` is the gate:
- By default it runs the docs, Python and TypeScript stages, the same steps the `style`, `links`, `python` and `typescript` jobs ran (about 90 seconds on the dev machine).
- `web`, `desktop` and `stack` run the slow suites; run them when a change touches those areas, and `all` before a release.
- `clock` (since 2026-10-05) runs the Python suite from half a minute before midnight in Kathmandu under libfaketime; run it when a test or the code under it reads "today".
- The docs stage is `tools/docs-check/check_docs.py`, which replaces the lychee action with a standard-library checker for relative links and dashes.

Changes go straight to `main` after the gate passes. Commit messages reference their issues with `Closes #N` or `Part of #N`.
The model-backed eval gate (`python -m pa_sakha_evals.gate`) runs by hand after changes to prompts, models or the registry, once provider keys exist.

## Consequences

- Faster: a change is pushed minutes after it is written.
- Weaker: no second machine confirms a change, and nothing tests Windows. Desktop changes that could behave differently on Windows are recorded as unverified until a Windows machine or hosted runner checks them.
- The ADR 0014 license scan and the ADR 0010 safety suites now run in the local gate rather than in CI; that satisfies those ADRs' intent.
- Revisit before any of these: a second contributor, the first staging deploy (#18), or a paid launch. Restoring the workflows from git history (`git show 70a3b2c:.github/workflows/ci.yml`) is the starting point.
