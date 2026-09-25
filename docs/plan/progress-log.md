# Progress log

What happened, in order, with links to the evidence.
Newest day first; one entry per working day.
Plan and targets: [implementation-plan.md](implementation-plan.md); open decisions: [open-questions.md](open-questions.md).

## 2026-09-25 - Day 1: research, plan, repository, M0 data layer

### Research and planning

1. Founder brief received and kept verbatim ([brief-original.md](../product/brief-original.md)), together with a prior plan from another tool ([Antigravity digest](../research/inputs/antigravity-plan-digest.md)).
2. Eight research tracks ran in parallel and produced sourced reports ([01](../research/01-competitors.md) to [08](../research/08-business-and-gtm.md), about 3,800 lines).
3. Founder answered the first questions: private repository, closed source, all four platforms in daily use, beachhead decided by research.
4. Two conflicting agent claims were checked against primary pages and corrected: Composio pricing (official page won over a competitor blog) and the existence of TypeSafe AI's Jev.
5. Founder decided the shape of the product: hybrid beachhead ([ADR 0002](../adr/0002-beachhead-and-positioning.md)), Android and Windows first ([ADR 0003](../adr/0003-first-surfaces.md)), "Jev" means TypeSafe AI's decision model ([ADR 0004](../adr/0004-model-strategy.md)).
6. Written: [synthesis](../research/00-synthesis.md), [review of the Antigravity plan](../research/review-of-antigravity-plan.md), [vision](../product/vision.md), [system design](../architecture/system-design.md), ADRs 0001-0015, [implementation plan](implementation-plan.md), [open questions](open-questions.md), [cost model](../../tools/cost-model/README.md).

### Repository and tracking

7. Private repository [ToniBirat7/pa-sakha](https://github.com/ToniBirat7/pa-sakha) created with issue and PR templates, docs CI (dash and link checks), Dependabot for Actions, squash-only merges.
8. 25 labels (`type:`, `area:`, `priority:`), 8 dated milestones (M0-M7), 51 issues plus 8 milestone epics with sub-issues.
9. Release [v0.1.0](https://github.com/ToniBirat7/pa-sakha/releases/tag/v0.1.0): research and plan baseline.

### Decisions (PR #60)

10. A second Antigravity review was checked before acting: it cited a Neon India region that does not exist, repeated our own latency numbers as measurements, and pinned toolchain versions older than IdeaBin's.
11. Founder accepted ADRs 0004-0015; the hosting region became LiveKit Cloud `india` plus AWS ap-south-1 with RDS or Aurora ([ADR 0013](../adr/0013-hosting-region.md)); login became WorkOS AuthKit ([ADR 0016](../adr/0016-auth-workos-authkit.md)).
12. Issue #5 became a measurement task: real latency from Kathmandu (Ncell, NTC, fibre) before staging goes live.

### M0 scaffold (PR #61, closes #11 and #12)

13. uv and pnpm workspaces with toolchain pinned in `mise.toml` (Python 3.14, Node 26.10.0, pnpm 12.6.0), FastAPI `/health`, `@pa-sakha/ts-core` health client, Postgres 18 + pgvector 0.8.1 on port 5434.
14. CI for Python (ruff, pyright strict, pytest) and TypeScript (Biome, tsc, vitest), plus a dependency license gate enforcing [ADR 0014](../adr/0014-dependency-license-policy.md).
15. Tests moved to `httpx2` after Starlette deprecated `httpx` for its test client.

### M0 data layer (PR #62, closes #13 and #14)

16. Tables `users`, `user_keys` (versioned wrapped data keys), `events` (insert-only raw log) with row-level security enabled and forced on each, scoped by a transaction-local `app.user_id`, used through the restricted `pa_sakha_app` role.
17. Event content sealed with AES-256-GCM under the user's data key and bound to user, table, column and row id; deleting a user's keys makes stored ciphertext unreadable.
18. A pasted design for this work was corrected before coding: backups keep wrapped keys, superusers bypass row security, and ciphertext needed row binding.
19. [ADR 0017](../adr/0017-envelope-encryption-and-crypto-shred-scope.md) records the envelope format and the real crypto-shred scope (immediate in the live system, complete when backups age out, target 30 days); founder accepted it.
20. The license gate flagged psycopg (LGPL-3.0); founder allowed it server-side only ([ADR 0018](../adr/0018-allow-psycopg-lgpl-server-side.md)).
21. Verified: 33 tests against real Postgres; the isolation tests fail when run as a superuser, so they detect a bypass; migrations round-trip and match the models.

### End of day

- M0: 6 of 16 issues closed (#4, #6, #11, #12, #13, #14); target date 2026-10-22 unchanged.
- M1 to M7: not started.
- All 18 ADRs Accepted.
- Release [v0.2.0](https://github.com/ToniBirat7/pa-sakha/releases/tag/v0.2.0): M0 checkpoint (scaffold and encrypted data layer).
- Next session: WorkOS login (#15) and model registry and router (#16), then tracing (#17) to close the M0 exit gate.
- Waiting on counsel: company structure (#1).
