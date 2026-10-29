# Review of 2ce7123..3d1a88e and staged Batch 2 worktrees (2026-10-29)

## Findings

### 1. `reply_report_owner` returns no rows when the migration owner does not bypass RLS

- Location: `packages/core-py/migrations/versions/0055_reply_reports.py:46-79` and `packages/core-py/src/pa_sakha_core/debug.py:291`.
- Defect: `0055_reply_reports.py` enables and forces row-level security on `reply_reports` (`lines 46-47`) and creates only `reply_reports_owner` (`user_id = current_setting('app.user_id')`) and `reply_reports_reporting` (`FOR SELECT TO pa_sakha_reporting`).
Unlike `0054_calendar_handoffs.py:36-45`, which adds `FOR SELECT TO <migration_owner> USING (true)` so its `SECURITY DEFINER` functions still work when `FORCE ROW LEVEL SECURITY` is set and the table owner is not a `BYPASSRLS` superuser (such as on AWS RDS, see `0051_set_role_for_the_login_that_migrates.py:4-7`), `reply_reports` has no `FOR SELECT` policy for the migration owner.
When `read_report` (`debug.py:291`) calls `SELECT reply_report_owner(:r)` outside `user_session` (`app.user_id` unset) under a non-`BYPASSRLS` table and function owner, `FORCE ROW LEVEL SECURITY` blocks the owner from reading `reply_reports` and returns `None` (`"no such report"`).
Note that `debug_captures` in `0015_debug_capture.py:79-103` has the same missing owner policy for `debug_capture_owner` and `purge_debug_captures`, and the staged `packages/core-py/tests/test_schema_isolation.py` in `codex/ops-audit` does not test `SECURITY DEFINER` lookups under a `NOBYPASSRLS` owner.
- Failing input: A valid `report_id` passed to `read_report(sessions, keyring, report_id, "asha-ops", "review")` when `reply_reports` and `reply_report_owner(uuid)` are owned by a `NOSUPERUSER NOBYPASSRLS` role.
- Reproduced: Yes, in `services/api/tests/test_review_2026_10_29.py::test_reply_report_owner_under_non_bypassrls_migration_owner` (`xfail`).

### 2. Android `signOut()`, `deleteAccount()`, and 401 refresh expiry leave downloaded exports and private documents on disk

- Location: `apps/mobile/src/session.ts:294-303` and `apps/mobile/src/session.ts:603-610`.
- Defect: `shareDownload()` (`session.ts:296-299`) keeps the downloaded file in `Paths.cache/downloads/<id>/<name>` after `shareFile()` resolves and only calls `this.platform.clearDownloads()` at the start of the next download or when `shareFile()` throws.
When the user signs out (`signOut()`, `session.ts:582-590`), deletes their account (`deleteAccount()`, `session.ts:595-600`), or loses their session on a `401` token refresh (`rotate()`, `session.ts:638-643`), `letGo()` (`session.ts:603-610`) removes `refresh`, `adult`, and `outbox` from `vault` but never calls `await this.platform.clearDownloads()`.
The last plaintext export (`sakha-export.json` or `sakha-export.md`) or downloaded document remains in the app cache directory after sign-out or account deletion.
- Failing input: Call `await session.shareDownload('/v1/export', 'sakha-export.json', 'application/json')` followed by `await session.signOut()` or `await session.deleteAccount()`; `platform.clearDownloads` is called once (before saving the export) instead of twice (on sign-out or account deletion).
- Reproduced: Verified by code inspection of `apps/mobile/src/session.ts:294-303,582-610` and `apps/mobile/src/session.test.ts:617-679` (which tests `clearDownloads` only on a second download or a throwing `shareFile`, never on `signOut` or `deleteAccount`).

### 3. `read_report` commits a `DebugRead` audit row in a first transaction and leaves it committed when the second transaction aborts

- Location: `packages/core-py/src/pa_sakha_core/debug.py:294-336`.
- Defect: `read_report` uses two separate `user_session(sessions, owner)` transactions (`lines 294-317` and `lines 320-336`).
The first transaction checks `_in_crisis_window` and commits a `DebugRead(kind="report", report_id=report_id, ...)` row (`lines 307-317`).
The second transaction re-queries `(ReplyReport, Message)` and re-checks `_in_crisis_window` (`lines 321-332`).
If a crisis turn is recorded for the user or the report is withdrawn between the two transactions, the second transaction raises `CrisisReportError` or returns `None` without opening any sealed bytes, but the `DebugRead` row from the first transaction remains committed in `debug_reads` and shows up in `/v1/me/debug` as if an operator read the reply.
- Failing input: A concurrent crisis message (or report withdrawal) arriving between the first and second `_in_crisis_window` checks during `read_report(sessions, keyring, report_id, "asha-ops", "investigate")`.
- Reproduced: Yes, in `services/api/tests/test_review_2026_10_29.py::test_read_report_leaves_committed_audit_row_when_second_step_aborts_on_crisis` (`xfail`).

### 4. `POST /v1/connectors/google/handoff` omits `GoogleDep` and issues handoff URLs when Google Calendar is not configured

- Location: `services/api/src/pa_sakha_api/routes/connectors.py:92-104`.
- Defect: `GET /v1/connectors/google/connect` (`connectors.py:125-131`) and `GET /v1/connectors/google/handoff` (`connectors.py:107-122`) both require `google: GoogleDep`, returning `503 Google Calendar is not set up` when Google OAuth credentials are absent.
`POST /v1/connectors/google/handoff` (`connectors.py:92-104`) omits `GoogleDep`, so when Google Calendar is unconfigured it inserts a row into `calendar_handoffs` and returns `200 OK` with a handoff URL.
On Android (`apps/mobile/src/session.ts:505-508`), tapping "Connect Google Calendar" opens the system browser to a raw `503` JSON response instead of showing the error inside the `CalendarCard` component (`apps/mobile/src/Settings.tsx:160-164`).
- Failing input: `POST /v1/connectors/google/handoff` on an API instance where `app.state.google is None`.
- Reproduced: Yes, in `services/api/tests/test_review_2026_10_29.py::test_google_handoff_post_returns_503_when_google_calendar_is_not_configured` (`xfail`).

### 5. Exiting a second `create_app` lifespan clears the `undone` blob store `ContextVar` for a still-running app

- Location: `services/api/src/pa_sakha_api/app.py:100,143`, `packages/core-py/src/pa_sakha_core/db/undone.py:29-39,85-95`, and `services/api/tests/test_calendar_api.py:427-450`.
- Defect: `app.py:100` calls `undone.keep_in(app.state.blobs)` on startup and `undone.keep_in(None)` on shutdown (`app.py:143`) instead of resetting a `ContextVar` token.
When `test_another_api_instance_consumes_the_same_handoff_once` (`test_calendar_api.py:427-450`) enters and exits a second `create_app` lifespan inside the same async context as a still-running outer `create_app`, `undone.keep_in(None)` sets `_blobs` to `None`.
Every subsequent deletion (`withdraw_report`, `revoke`, `delete_document`, `delete_fact`, `delete_event`, `delete_episode`) on the outer app sees `_blobs.get() is None` (`undone.py:93-95`) and silently skips writing its `undone/` record for backup-restore replay.
- Failing input: Enter and exit a nested `create_app` lifespan while an outer `create_app` is active, then call `DELETE /v1/chat/{message_id}/report` on the outer app and check `undone.notes(blobs)`.
- Reproduced: Yes, in `services/api/tests/test_review_2026_10_29.py::test_nested_app_lifespan_does_not_clear_undone_blobs_for_outer_app` (`xfail`).

### 6. `only_this_machine_or_tailnet` rejects Tailscale IPv6 addresses

- Location: `services/api/src/pa_sakha_api/__main__.py:10-20`.
- Defect: `TAILNET = ipaddress.ip_network("100.64.0.0/10")` checks only Tailscale's IPv4 CGNAT range and rejects Tailscale's stable IPv6 ULA prefix `fd7a:115c:a1e0::/48`.
Passing a node's Tailscale IPv6 address to `--host` when `PA_SAKHA_AUTH_MODE=dev` fails with `SystemExit(2)`.
- Failing input: `python -m pa_sakha_api --host fd7a:115c:a1e0::1` with `PA_SAKHA_AUTH_MODE=dev`.
- Reproduced: Yes, in `services/api/tests/test_review_2026_10_29.py::test_dev_sign_in_accepts_tailscale_ipv6_address` (`xfail`).

### 7. `sharing()` runs an N+1 query per reported reply to check the crisis window

- Location: `packages/core-py/src/pa_sakha_core/debug.py:259-274`.
- Defect: Inside the loop over `(ReplyReport, Message)` rows for `user_id`, `sharing()` awaits `_in_crisis_window(session, user_id, m.created_at, m.crisis)` on line 271, executing one `SELECT messages.id FROM messages` query per non-crisis reported reply instead of a single correlated `EXISTS` expression in the outer `select(ReplyReport, Message)` query.
- Failing input: Calling `GET /v1/me/debug` for a user with `N` reported non-crisis replies issues `N` separate SQL queries against `messages`.
- Reproduced: Verified by code inspection of `packages/core-py/src/pa_sakha_core/debug.py:93-111,259-274`.

## Checked and found sound

1. Account erasure (`erasures.erase`), backup-restore replay (`erasures.replay_items` for `"report"`), `SEALED` registry membership, rotator column grants (`SELECT (user_id, id, content), UPDATE (content)`), and `pa_sakha_reporting` metadata-only grants on `reply_reports` and `calendar_handoffs` are in place and verified by tests.
2. Crisis protection in `report_reply`, `read_report`, and `sharing` enforces the 24-hour `CRISIS_MODE` lookback window (`Message.created_at > at - CRISIS_MODE` through `at`) and refuses break-glass reads when either the reported reply or an earlier turn in that window was flagged `crisis=True`.
3. Neither `calendar-handoff` nor `report-reply` exposes raw UUIDs or unshortened strings to the chat model prompt or tool returns, and the masked-request clock pin (`795ecaf`) and `listening-unsure-v1.jsonl` invariants (`test_listening.py`) hold across all 234 rows.
