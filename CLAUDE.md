# pa-sakha

Pre-code: research, ADRs and plan only. Start at docs/research/00-synthesis.md; plan in docs/plan/, decisions in docs/adr/, evidence in docs/research/.

## Commands

- `python3 tools/cost-model/cost_model.py` - unit economics per user; update prices monthly
- Build, test and run commands arrive with M0 scaffolding (uv + pnpm + mise, per ADR 0005 and 0008)

## Rules

- No stack choice is final until its ADR is Accepted. Founder questions: docs/plan/open-questions.md.
- Every external fact in docs carries a source URL; model names, prices and platform rules carry a check date.
- Research reports are sourced records: correct errors in place with the new source, do not rewrite their conclusions.
- Code picks models by registry tier, never by hard-coded id (ADR 0004).
- Untrusted content (email, web, invites, imports) never becomes a preference, rule or instruction (ADR 0006, 0010).
- Any send, share, purchase, delete, or first contact with a new person needs per-action user approval (ADR 0010).
- Copy never says therapy, counselling, treatment, "zero-knowledge", or "digital clone" (ADR 0009, 0011).
- No scraping, userbots, Accessibility harvesting, or SMS reading (ADR 0012).
- Dependencies follow the license policy in ADR 0014; no AGPL/GPL/SSPL/BSL in shipped code.
- Issues use `type:`, `area:` and `priority:` labels and a milestone M0-M7.

## Gotchas

- Repo is on NTFS (ntfs3): installs are slow and symlinks can fail; keep `.venv` and `node_modules` caches on the Linux filesystem (IdeaBin uses `.venv -> ~/.cache/<project>/venv`).
- Docs CI fails on em or en dashes and on broken relative links.
