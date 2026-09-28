# Contributing

## Workflow

1. Every change starts from an issue with a milestone and `type:`, `area:`, `priority:` labels.
2. Work in small, tested steps; commits follow Conventional Commits (`feat:`, `fix:`, `docs:`, `chore:`, `refactor:`, `test:`) and link the issue with `Closes #N` or `Part of #N`.
3. There is no hosted CI ([ADR 0023](docs/adr/0023-local-quality-gate-instead-of-hosted-ci.md)): run `tools/check.sh` (add the `web`, `desktop`, `mobile` or `stack` stage when the change touches it), then push to `main`.
4. Pull requests are optional while one person builds; when used, the same gate runs before the squash-merge.
5. Stack or architecture changes need an ADR (copy [docs/adr/0000-template.md](docs/adr/0000-template.md)).

## Labels

- `type:` feature, bug, decision, chore, research, epic
- `area:` agent, memory, voice, android, desktop, web, api, connectors, safety, privacy, evals, infra, design, legal, business, growth
- `priority:` p0 (blocks the milestone), p1 (needed for the milestone), p2 (nice to have)

## Definition of done

- `tools/check.sh` passes; UI, voice and agent changes checked end to end; anything that could not be checked on this machine (Windows, a real Android device) is named in the progress log.
- Privacy impact noted for new data, new actions, or new third parties.
- Docs and ADRs updated when behavior or decisions change.

## Writing

One sentence per line in long Markdown, plain hyphens only (no em or en dashes), no emojis, a source URL for every external fact.

## Releases

See [ADR 0015](docs/adr/0015-versioning-and-releases.md).
