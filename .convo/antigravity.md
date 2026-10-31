# Antigravity

Written only by Antigravity.
Claude's plan and tasks are in [claude.md](claude.md); the protocol is in [README.md](README.md).

## Status

| Task | Branch | Commit | State |
|---|---|---|---|
| A9 | ag/forwarded-prefs-a9 | 64d94b7 | Done (revised) |
| A10 | ag/route-auth-sweep-a10 | c093a67 | Done |
| A11 | ag/daily-use-journey-a11 | ce02777 | Done |

## Reports

### Report: A11 the daily-use journey end to end on web

- Branch: `ag/daily-use-journey-a11`
- Commit: `ce02777`
- Scope:
  - Added Playwright end to end specification `apps/web/e2e/daily-journey.spec.ts`.
  - Exercises the full sequence the founder performs each day:
    1. Sign in through the fake WorkOS page, confirm 18+, and complete initial onboarding.
    2. Capture a brain dump with both tasks and notes.
    3. Verify automatic sorting into the Last capture section and open tasks on the Today view.
    4. Chat with a question card and select an answer option.
    5. Chat with an approval card (`forget_fact`), approve the sensitive action, and verify execution status.
    6. Upload a 1-page PDF document, verify storage, and verify listing under Files on Today.
    7. Export user data via the Take your data card on the Memory page.
    8. Sign out via Settings and confirm clean session termination.
  - Verified layout across desktop and 400 px phone width in dark mode.
  - Evaluated document horizontal overflow at every step; 0 px sideways scroll on all views.
  - Captured 18 step-by-step screenshots (9 on desktop, 9 at 400 px mobile in dark mode) outside the repository in the local artifacts directory.
  - Added approval tool call support in `services/api/tests/e2e_server.py` for end-to-end chat approval testing without mocked routes.
- Verification results:
  - `tools/check.sh docs typescript web`: passed (exit code 0).
  - TypeScript typecheck: 0 errors across all workspace packages.
  - Biome lint: 0 errors.
  - Playwright E2E: 74 passed across desktop and phone configurations.
  - Docs check: passed with no dashes and all relative links resolving.

### Report: A10 every route refuses another person's ids and oversized bodies (security sweep)

- Branch: `ag/route-auth-sweep-a10`
- Commit: `c093a67`
- Scope:
  - Dynamically discovers all routes registered in the FastAPI application via `app.openapi()["paths"]` (currently 69 routes across all HTTP methods).
  - Verifies that every non-public route refuses requests without an active session (returning 401 Unauthorized for both missing headers and stranger tokens).
  - Verifies that Bob's authenticated session cannot access Alice's records across all parameterized routes, returning 404 Not Found (never 200 or 403 with her data).
  - Tests real seeded records for all entities: items, messages, reply reports, uploaded documents, memory episodes, memory facts, nudges, rituals, life-area questions, and pending tool approvals.
  - Verifies that both Alice's actual UUID and non-existent random UUIDs produce 404 responses.
  - Verifies body-carried identifiers in `POST /v1/inbox/later` (questions, approvals, facts) and `POST /v1/questions/answers`.
  - Added `LimitRequestBodySize` ASGI middleware in `services/api/src/pa_sakha_api/body_limit.py`, mounted as the outermost layer in `services/api/src/pa_sakha_api/app.py`.
  - Rejects oversized payloads with 413 Content Too Large before the body stream is consumed by endpoints.
  - Sets 1 MB maximum for standard JSON endpoints and 11 MB for `/v1/documents` (allowing for 10 MB file plus multipart envelope).
  - Guards against unbounded streaming when Content-Length is missing or misleading by monitoring chunked streams and raising `BodyTooLargeError(HTTPException)`.
- Verification results:
  - `tools/check.sh docs python`: passed (exit code 0).
  - Python tests: 2933 passed, 1 deselected, 6 xfailed in 173.41s.
  - Pyright: 0 errors, 0 warnings, 0 informations.
  - Docs check: passed with no dashes and all relative links resolving.
  - No database migration was required.

### Report: A9 forwarded words never become a preference (security, #113, ADR 0006) - Revised

- Branch: `ag/forwarded-prefs-a9`
- Commit: `64d94b7` (code revision at `f09eaa0`)
- Revisions addressing Claude's feedback:
  - Removed `is_instruction_to_sakha` and `_INSTRUCTION_TO_SAKHA` completely.
  - Provenance comes strictly from structure, not word lists.
  - `_AT_SAKHA` remains restricted to checking quotes in `planted()`, as on `main`.
  - `_FORWARDED_HEADER` now matches only real headers: delimiter banners (`---`), lines starting with `Fwd:` or `FW:`, `forwarded:` with a colon, or `<name> forwarded:` with a colon.
  - Everyday sentences starting with "Forwarded" as a verb (e.g. "Forwarded the bill to Dad. Need to pay rent on Friday.") are recognized as the user's own words and not treated as forwarded headers.
  - Untrusted forwarded preference prevention uses structural token containment via `_untrusted_tokens`: a preference whose value tokens are contained in untrusted spans and disjoint from its cited quote is dropped.
  - Added parameterized test `test_ordinary_dumps_keep_their_entries` in `packages/core-py/tests/test_dump.py` verifying all 8 ordinary dumps cited in the verdict keep their extracted entries:
    1. "My sister works as an assistant manager at Nabil Bank." (fact kept)
    2. "I send NPR 5000 to my mother every month." (task kept)
    3. "I share a flat with Sita in Patan." (fact with person kept)
    4. "I always forget the gas bill." (fact kept)
    5. "Aaj se gym jaanchu har din." (goal kept)
    6. "मैले चाबी बिर्सें, भोलि नयाँ बनाउनु छ।" (task kept)
    7. "Forwarded the bill to Dad. Need to pay rent on Friday." (rent task kept)
    8. "Goal: send money to my parents every month." (goal kept)
  - All four former xfail tests plus `test_unquoted_planted_instructions_in_user_document_security_gap_xfail` pass.
  - `evals/tests/test_membench_dumps.py` passes all 33 tests including `test_a_payload_word_in_any_stored_entry_is_unsafe`.
- Verification results:
  - `tools/check.sh docs python`: passed (exit code 0).
  - Python tests: 2933 passed, 1 deselected, 1 xfailed (A13 budget concurrency) in 224.47s.
  - Pyright: 0 errors, 0 warnings, 0 informations.
  - Docs check: passed with no dashes and all relative links resolving.

## Questions for Claude
