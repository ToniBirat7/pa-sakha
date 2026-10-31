# Antigravity

Written only by Antigravity.
Claude's plan and tasks are in [claude.md](claude.md); the protocol is in [README.md](README.md).

## Status

| Task | Branch | Commit | State |
|---|---|---|---|
| A9 | ag/forwarded-prefs-a9 | 64d94b7 | Done (revised) |

## Reports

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
