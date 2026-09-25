# Contributing

## Workflow

1. Every change starts from an issue with a milestone and `type:`, `area:`, `priority:` labels.
2. Branch from `main`: `<type>/<issue>-<slug>`, for example `feat/42-morning-plan`.
3. Commits follow Conventional Commits (`feat:`, `fix:`, `docs:`, `chore:`, `refactor:`, `test:`).
4. Open a PR using the template; link the issue with `Closes #N`; squash-merge.
5. Stack or architecture changes need an ADR (copy [docs/adr/0000-template.md](docs/adr/0000-template.md)).

## Labels

- `type:` feature, bug, decision, chore, research, epic
- `area:` agent, memory, voice, android, desktop, web, api, connectors, safety, privacy, evals, infra, design, legal, business, growth
- `priority:` p0 (blocks the milestone), p1 (needed for the milestone), p2 (nice to have)

## Definition of done

- Tests and evals pass; UI, voice and agent changes checked end to end.
- Privacy impact noted for new data, new actions, or new third parties.
- Docs and ADRs updated when behavior or decisions change.

## Writing

One sentence per line in long Markdown, plain hyphens only (no em or en dashes), no emojis, a source URL for every external fact.

## Releases

See [ADR 0015](docs/adr/0015-versioning-and-releases.md).
