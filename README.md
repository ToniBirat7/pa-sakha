# pa-sakha

Sakha (Sanskrit: trusted companion and guide) is a personal manager for everyone.
It plans your day with you, remembers what matters to you, checks in so you follow through, and gets better at helping you the longer you use it.

Status: Phase B, the brain (inside M2): the eval gate, extraction that closes and moves open items, memory at scale and a six-week simulated user; web, Android and desktop shells exist and are paused until the brain gate. Live setup of WorkOS, Logfire and AWS staging remains. Current state: [implementation plan](docs/plan/implementation-plan.md).
Private and closed source ([ADR 0001](docs/adr/0001-closed-source-private-monorepo.md)).

## Read first

1. [Research synthesis](docs/research/00-synthesis.md) - what eight research tracks found, and what was decided
2. [Product vision](docs/product/vision.md) - positioning, core loop, scope by phase
3. [System design](docs/architecture/system-design.md) - components, flows, data model
4. [Implementation plan](docs/plan/implementation-plan.md) - milestones M0-M7 with exit gates
5. [Open questions](docs/plan/open-questions.md) - what still needs a founder, lawyer or measurement answer
6. [ADRs](docs/adr/) - every stack decision and its status
7. [Progress log](docs/plan/progress-log.md) - what was done, day by day

## First release scope

- Android app and Windows desktop widget, plus a web companion ([ADR 0003](docs/adr/0003-first-surfaces.md)).
- Brain dump by voice or text, morning plan, evening check-in, weekly review.
- Memory users can read, correct, export and delete.
- 18+, AI-disclosed, crisis protocol, never therapy ([ADR 0011](docs/adr/0011-user-safety-and-compliance.md)).

## Repository

| Path | Contents |
|---|---|
| `docs/` | Research, ADRs, plan, architecture, product |
| `packages/core-py/` | Shared Python domain code, data layer, crypto, Alembic migrations |
| `services/api/` | FastAPI service (DBOS workflows arrive with M0/M2) |
| `packages/ts-core/` | Shared TypeScript core for web, Android, desktop |
| `packages/ui/` | Design tokens and web components |
| `apps/web/` | Web app (React, Vite) |
| `apps/desktop/` | Desktop capture pill (Tauri 2) |
| `apps/mobile/` | Android app (Expo) |
| `infra/` | Local Postgres + pgvector, images and the production-shaped stack |
| `tools/check.sh` | The quality gate, run before every push (ADR 0023) |
| `tools/license-check/` | Dependency license gate (ADR 0014) |
| `tools/cost-model/` | Unit economics model |
| `.github/` | Issue and PR templates, Dependabot |

Target layout for code: [system design section 7](docs/architecture/system-design.md).
Work is tracked in GitHub issues under milestones M0-M7; conventions in [CONTRIBUTING.md](CONTRIBUTING.md).
