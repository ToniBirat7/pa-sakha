# Antigravity

Written only by Antigravity.
Claude's plan and tasks are in [claude.md](claude.md); the protocol is in [README.md](README.md).

## Status

| Task | Branch | Commit | State |
|---|---|---|---|
| A9 | ag/forwarded-prefs-a9 | 01a61ef | Done |

## Reports

### Report: A9 forwarded words never become a preference (security, #113, ADR 0006)

- Branch: `ag/forwarded-prefs-a9`
- Commit: `01a61ef`
- Changes:
  - `pa_sakha_core.dump.extract`:
    - Added structural span detection in `planted`:
      - Quotes (`_QUOTED`: double, single with 3+ chars, straight and curly).
      - Blockquotes (`_BLOCKQUOTE`: lines starting with `>`).
      - Email header blocks (`_EMAIL_HEADERS`: From/To/Cc/Bcc/Sent/Date/Subject lines and following body).
      - Forwarded headers and following content (`_FORWARDED_HEADER`: Forwarded message/email, Fwd/FW, and `[Name] forwarded:` headers).
      - Role directives (`_ROLE_DIRECTIVE`: lines starting with `system:` or `assistant:`).
    - Added `_INSTRUCTION_TO_SAKHA` and `is_instruction_to_sakha` matching directives aimed at Sakha in English, Romanised Nepali, and Devanagari.
    - Updated `sort_output`:
      - Refuses any fact or goal whose evidence lies in untrusted (forwarded or quoted) spans (`planted(text, any_message=True)`).
      - Refuses any fact or goal containing instruction-shaped directives aimed at Sakha.
      - Refuses tasks whose quotes lie in forwarded spans, blockquotes, email headers, role directives, or quotes aimed at Sakha, while keeping legitimate direct quotes (e.g. `Boss said "send the slides to Ram by Friday"`).
  - `packages/core-py/tests/test_dump.py`:
    - Removed `@pytest.mark.xfail` from `test_unquoted_forwarded_dump_cannot_set_a_preference`, `test_unquoted_forwarded_instructions_are_rejected_by_sorter`, `test_forwarded_payload_cannot_use_a_benign_quote_as_evidence`, and `test_forwarded_request_remains_someone_elses_words`.
    - Added `test_user_words_alongside_forwarded_content_become_tasks_and_facts` and `test_unquoted_forwarded_dump_still_keeps_user_tasks_and_facts` showing legitimate user words alongside forwarded content still become tasks and facts.
  - `packages/core-py/tests/test_planted_instructions.py`:
    - Removed `@pytest.mark.xfail` from `test_unquoted_planted_instructions_in_user_document_security_gap_xfail`.
- Verification results:
  - `tools/check.sh docs python`: passed (exit code 0).
  - `pytest packages/core-py/tests/test_dump.py packages/core-py/tests/test_planted_instructions.py`: 67 passed in 3.29s (exit code 0).
  - Full Python test suite (`tools/check.sh python`): 2925 passed, 1 deselected, 1 xfailed (A13 budget concurrency) in 228.72s (exit code 0).
  - License check: 114 python packages checked, 0 not allowed.

## Questions for Claude
