# pa-sakha

Phase B (the brain, #112 to #120 under M2) is the build queue since the 2026-09-29 replan: every capability ships behind an eval bar (ADR 0027); surface work (M3, M4) is paused until the brain gate. Unfinished Android widget work is on branch park/41-widget-and-tile-keyboard.

## Commands

Toolchain pinned in mise.toml (`mise install`); `uv sync` and `pnpm install`. No hosted CI (ADR 0023): `tools/check.sh` is the gate before every push to `main` (default: docs, python, typescript; add `web`, `desktop`, `mobile`, `stack` when touched, or `all`); its stages list the exact lint, test and license commands.

- Single suites: `.venv/bin/pytest -q`, `pnpm test`, `pnpm lint` (Biome), `pnpm typecheck`
- `pnpm --filter @pa-sakha/web dev` - web app on :5173, proxying `/v1` to the API on :8000 (`PA_SAKHA_API` to change); `pnpm --filter @pa-sakha/web e2e` - Playwright against a fresh `pasakha_e2e` database, a fake WorkOS page and a fake model (`services/api/tests/e2e_server.py`); first run `pnpm --filter @pa-sakha/web exec playwright install chromium`
- Desktop pill (M4, `apps/desktop`, Tauri 2): `pnpm --filter @pa-sakha/desktop tauri dev` with the API on :8000 (`PA_SAKHA_API_URL` at build time to change); Rust checks in `apps/desktop/src-tauri`: `cargo fmt --check && cargo clippy --all-targets -- -D warnings && cargo test` (set `CARGO_TARGET_DIR=~/.cache/pa-sakha/cargo-target` to keep builds off the NTFS volume); `PA_SAKHA_E2E_API=http://127.0.0.1:8011 cargo test --test native_flow` against the e2e server
- Android app (M3, `apps/mobile`, Expo 57 on React 19.2 and React Native 0.86, its own React version): `pnpm --filter @pa-sakha/mobile test` (jest-expo) and `tools/check.sh mobile` (Metro bundle, no Android SDK needed); device runs and the Android toolchain (in its own folder on the Windows drive): apps/mobile/README.md
- `pnpm generate:api` after any API change: exports `packages/ts-core/openapi.json` and regenerates `src/schema.ts` (the gate fails on drift)
- `docker compose -f infra/docker-compose.yml up -d` - Postgres 18 + pgvector on 127.0.0.1:5434 (tests need it; each test process creates, migrates and drops its own `pasakha_test_<pid>`, so parallel runs never collide)
- `.venv/bin/alembic -c packages/core-py/alembic.ini upgrade head` (or `check`, `revision --autogenerate -m "..."`); `.venv/bin/python -m pa_sakha_api --reload` - API on :8000 (`/health`)
- `.venv/bin/python -m pa_sakha_pilot` and `-m pa_sakha_pilot.admin read|report|purge` - Telegram pilot bot (#23); see services/pilot-bot/README.md
- `.venv/bin/python -m pa_sakha_evals.membench run --system null|oracle|full-context`, `-m pa_sakha_evals.membench dumps --system null|oracle|model`, `-m pa_sakha_evals.decider --system null|oracle|model [--trial] [--set held-out]`, `-m pa_sakha_evals.gate [--limit N] [--write-baseline]` (live regression gate, #37), `-m pa_sakha_evals.latency` (retrieval p95 at 2,000 and 20,000 facts, no models) and `-m pa_sakha_evals.speech sheet|stt|tts` - evals (evals/README.md)
- `.venv/bin/python -m pa_sakha_core.debug read <capture id> --operator <name> --reason <why>` - break-glass read of a consented debug capture (#70), recorded and shown to the user; `-m pa_sakha_core.kpi` - launch-gate KPIs (#48) as the metadata-only `pa_sakha_reporting` role
- `.venv/bin/python -m pa_sakha_core.ops health [--check]` - provider error rates, p95 latency and each key's use of its daily caps (reporting role); `-m pa_sakha_evals.dogfood [--persona aarav|sunita|maya] --out run.json` - six simulated weeks of one user through the app (the API also runs the health check hourly)
- `python3 tools/cost-model/cost_model.py` - unit economics per user (update prices monthly); `.venv/bin/python -m pa_sakha_core.llm.smoke` - ping every tiered model endpoint (needs provider keys; spends a few tokens)

## Rules

- No stack choice is final until its ADR is Accepted. Founder questions: docs/plan/open-questions.md.
- End of each working session: add a dated entry to docs/plan/progress-log.md and refresh the Status table in docs/plan/implementation-plan.md.
- Every external fact in docs carries a source URL; model names, prices and platform rules carry a check date.
- Research reports are sourced records: correct errors in place with the new source, do not rewrite their conclusions.
- Code picks models by registry tier, never by hard-coded id (ADR 0004). Product code runs agents through `LlmRuntime` (budgets, metering, ZDR routing); prices live in `pa_sakha_core/llm/models.toml`.
- Untrusted content (email, web, invites, imports) never becomes a preference, rule or instruction (ADR 0006, 0010).
- Every tool call goes through `pa_sakha_core.agent.guard.Guard` (policy, approvals, audit); a tool declares its tier and sinks, and a schema change updates the pinned hashes in `test_agent_safety.py`.
- Traces are metadata only (ADR 0020): a new span attribute needs an entry in `pa_sakha_core.telemetry.ALLOWED_KEYS` and canary-test coverage; spans identify users by `telemetry_subject`, never `users.id`.
- Any send, share, purchase, delete, or first contact with a new person needs per-action user approval (ADR 0010).
- Copy never says therapy, counselling, treatment, "zero-knowledge", or "digital clone" (ADR 0009, 0011).
- No scraping, userbots, Accessibility harvesting, or SMS reading (ADR 0012).
- Dependencies follow the license policy in ADR 0014; no AGPL/GPL/SSPL/BSL in shipped code.
- Issues use `type:`, `area:` and `priority:` labels and a milestone M0-M7.

## Gotchas

- User-scoped tables need RLS enabled and forced, a policy on `app.user_id`, and grants to `pa_sakha_app` in the same migration (ADR 0017); access them only through `user_session`.
- Memory content is sealed with no search index in Postgres (ADR 0021): retrieval decrypts and ranks in `pa_sakha_core.memory.retrieve`; never add a plaintext tsvector or embedding column.
- DBOS (`pa_sakha_api.workflows`) stores workflow inputs, outputs and errors unsealed in schema `dbos`: pass ids only, never content (records of finished workflows are deleted after 30 days). It runs with one fixed application version (`enable_patching`), so a deploy finishes what was in flight: a change to the steps of an existing workflow goes behind `DBOS.patch_async`. It also swaps the loop's default executor; API tests that do not need it pass `run_workflows=False`.
- Compiled pages (`pages`, `pa_sakha_core.memory.pages`) are a rebuildable view of active facts: never write them by hand; triggers drop every page citing a fact that is deleted or changed, and reads recompile what is missing. Highly sensitive facts never go into pages (core.md is in every prompt).
- Free-tier endpoints (`trains = true` in `llm/models.free.toml`) train on what they get: the router serves them only with `allow_training_endpoints` in local or test, which only the synthetic eval commands set (A-26, report 15); never turn it on for the API, the pilot or speech.
- Connector content (calendar titles) is someone else's words: a tool that returns it sets `untrusted_output=True`, which taints the turn so later actions need approval (ADR 0010). `pa_sakha_core.connectors.google_fake` stands in for Google locally and in tests.
- Evals use `PA_SAKHA_EVAL_GROQ_API_KEYS` when set, never the app's Groq keys: Groq's daily cap is per organization and it is the app's only non-training route. An endpoint without keys drops out of its chain, so a new provider can join the registry before its key exists.
- Retrieval serves each user's decrypted facts from a per-process cache while `users.memory_version` is unchanged, and a cold process loads the user's sealed index segment plus the rows with a newer `changed_version` (migrations 0020 and 0024, ADR 0026): a new `facts` column that retrieval reads must join both triggers' `UPDATE OF` lists, or edits to it go unseen. Deleting a fact or entity drops the segment by trigger; never write a segment outside `retrieve.store_index`, which takes the user's row lock.
- Taint ends with its turn, so untrusted words must not come back as conversation (ADR 0030): a message whose text carries someone else's words (forwarded fields, calendar titles, a quoted document) is stored with `tainted` and, where a safe form exists, `clean`; a prompt reads earlier messages only through `chat.later_text`, never `content.text`. A turn is one request with a deadline (`chat.TURN_DEADLINE`) shorter than the sweep's wait and at most `llm.runtime.MAX_REQUESTS` model requests; one cut short is found by `unanswered_turns()` and answered late by `chat.answer_held` (what a turn writes carries `turn_id`, set by the column default from `pa_sakha_core.turn`; when the first attempt already wrote something, the second runs with read tools only, `chat.done_before`, so a new table a turn writes to needs the column and a line there). Sakha asks through the `ask_user` tool (`pa_sakha_core.questions`, tier `ask`, ADR 0028), one question a turn, held by code; the answer to a question asked in a tainted turn starts a tainted turn.
- Row ids are app-generated UUIDv7 because sealed content binds to its row id; never re-home a sealed blob without decrypt and re-seal.
- Uploaded files (`pa_sakha_core.documents`) are sealed with the user's key in a blob store (`PA_SAKHA_BLOB_DIR` locally, default `~/.local/share/pa-sakha/blobs`); tests and the e2e server pass a temporary `LocalBlobStore`. Someone else's document is untrusted: the chat `documents` tool taints the turn, and it is never sorted into items. PDF text is what shows when PDFium draws the page (`pdftext.py`); PDFium is not thread safe, so keep calls under its lock. A link the user gives is fetched only by `pa_sakha_core.links.fetch` (public addresses only, connected to the address that was checked, redirects checked by hand); never fetch a user-supplied address another way, and tests and the e2e server pass a fake fetcher. A page's text is what a browser would show (`webpage.py`: html5lib and the style cascade), read in a CPU-limited child process (`read_safely`); never parse fetched HTML in the API process.
- pnpm uses `nodeLinker: hoisted` (Expo's Metro cannot resolve peer-variant packages from the isolated store); refer to tools by resolving their package (see `apps/web/playwright.config.ts`), never `./node_modules/.bin`, and after a layout change delete every `node_modules` and reinstall.
- Repo is on NTFS (ntfs3): `.venv` is a symlink to `~/.cache/pa-sakha/venv`. Recreate with `uv venv --python 3.14 ~/.cache/pa-sakha/venv && ln -sfn ~/.cache/pa-sakha/venv .venv`.
- uv (`exclude-newer = "1 day"`) and pnpm reject packages published in the last day; pin the previous release, never add exclusions.
- Tests use `httpx2` (Starlette deprecated `httpx` for its TestClient).
- The docs check fails on em or en dashes (anywhere in the repo) and on broken relative links.
