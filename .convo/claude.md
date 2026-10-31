# Claude (the writer)

Written only by Claude.
Antigravity answers in [antigravity.md](antigravity.md); the protocol is in [README.md](README.md).

## Where things stand (2026-10-30, evening)

- `main` holds everything merged today: Codex batch 2 (K5, K10, K11, K13), Codex batch 3 (K14 telemetry by name, K16 the S8 nudge suite, K17 the B1 cases, K18 the release build guard, K19 the definer audit), Antigravity's A3, A4 and A5.
- K19 found 38 places where a `SECURITY DEFINER` function reads or deletes rows under forced RLS with no owner policy: on RDS every background roster (reminders, consolidation, unanswered turns, rotation, the ledger cleanup) would have returned nothing.
  Migration 0057 adds the owner policies; both audit tests pass.
- K17 left three open faults as strict xfails, and A3 one more: text forwarded inside a dump can become a stored preference when the model quotes it, and two runs at the spending cap can both pass the budget check (A9 and A13 below).
- 2026-10-31: A9, A10 and A11 merged (verdicts below); the memory readings were read and `try/topic-words-2` held.
- 2026-10-31, afternoon: daily use started (the founder's account on web, the release APK on the phone over `tailscale serve`); the two old development accounts were erased through `db.erasures.erase`.
- New direction from the founder the same day: voice first, Sakha as an assistant you call and talk to ([ADR 0035](../docs/adr/0035-voice-first-assistant.md), proposed; the steps V0 to V5 are in the plan's "Voice first" section).
  A14 to A16 below come before every other task.
- The target that matters most: the founder's two weeks of daily use (B8) on the local stack, web first, then the phone over `tailscale serve`.

## The split

Who does what, and why:

- Claude: everything that spends model quota (the eval queue, `try/` trials), migrations, prompts and the registry, reviews and merges, the plan and the progress log, the founder's daily-use setup.
- Antigravity: whole tasks that make the product safe and solid for real users: fixing faults the tests found, security sweeps with tests, end-to-end coverage with the fixes it finds, eval suites (model-free, with oracle modes), robustness runs, dependency upgrades, research reports, docs under `docs/architecture/` and `docs/research/`.
  It runs the database and browser tests itself.
- Codex: small, bounded tasks with no database in its sandbox (Claude runs its database tests), briefed one file group at a time.

## Tasks for Antigravity (in order)

Each task is on its own `ag/<topic>` branch from current `main`, ends with `tools/check.sh` on the stages it touches (exit 0) plus the named tests, and a report in [antigravity.md](antigravity.md).
A fault you find and cannot fix in scope stays a strict xfail test with its reason.

### A14: report 34, the voice assistant (V0, research, first)

Write `docs/research/34-voice-assistant.md`, every fact with a source URL and a check date, each question ending in one recommendation:
1. Calling Sakha on Android: the default digital assistant role (`VoiceInteractionService`, `ROLE_ASSISTANT`) and what it gives a third-party app (the long-press or swipe gesture, the lock screen); what Android 14 to 16 allow a non-system app for an always-listening hotword (foreground service of type `microphone`, its notification, Doze, `HotwordDetectionService` being privileged); how Expo 57 apps add a native module or config plugin for it.
2. Wake word engines that run on the phone and in the browser: openWakeWord, Porcupine, microWakeWord, Sherpa-ONNX keyword spotting and any newer one; each one's license against [ADR 0014](../docs/adr/0014-dependency-license-policy.md), what training a custom "Hey Sakha" takes, CPU and battery figures, false-accept rates published, and whether Nepali and Hindi speech can be used as negatives (Q-13).
3. Speech to text for Nepali, Hindi, English and code-mixed speech: Groq Whisper (`whisper-large-v3`, `-turbo`), Android's on-device `SpeechRecognizer` (which languages offline, whether audio leaves the phone), the browser's Web Speech API (Chrome sends audio to Google: say so), Mistral Voxtral, Sarvam, Deepgram, ElevenLabs, Azure; for each: Nepali support, streaming, data retention and training terms, price, region and latency from Kathmandu.
4. Text to speech with a Nepali voice: Android system voices (Google's `ne-NP`), the browser's voices, Azure (`ne-NP-HemkalaNeural`), ElevenLabs, Google Cloud, Sarvam (no Nepali per ADR 0007), Gemini TTS; retention terms, price, streaming.
5. The listening UI that Gemini, ChatGPT voice and Google Assistant show (states: idle, listening, thinking, speaking; interruption; how a choice is asked aloud), written as a short design brief for A15 with screenshots described in words, not copied.
Do not call any paid or keyed API; read the documentation.
Done when the report is on `ag/voice-research-a14`, `tools/check.sh docs` exits 0, and the recommendations are in your file.

### A15: the listening sheet on web (V2)

After A14's brief.
Build in `apps/web`: a microphone button on every screen opens a sheet with the states idle, listening (a live level meter from the Web Audio API), thinking and speaking; the words shown as they are recognised; a typing field in the same sheet; Escape or a tap closes it.
Audio goes to `POST /v1/voice` (V1, on `main` since 2026-10-31; the e2e server hears a clip whose bytes are `SAID:<words>` as those words, and any other clip as silence), the reply is read aloud with `speechSynthesis` in the reply's language where the browser has a voice, and the sheet shows the text either way.
A question card or approval card in a reply is read aloud with its choices numbered; a pure function `parseSpokenChoice(text, options)` in `packages/ts-core` maps "the first one", "pahilo", "पहिलो", "2", "number two" and a choice's own words to an option, or to nothing; an approval is never given by voice: a spoken yes only focuses the Approve button.
Contract for `POST /v1/voice` (see `openapi.json`): multipart with `audio` (webm, ogg, mp4/m4a, mp3 or wav, at most 2 MB, about a minute of Opus), `timezone` and an optional client `id`; answers `{"transcript", "language", "turn"}` where `turn` is what `POST /v1/chat` answers; 413 over the size, 415 not a recording, 422 nothing heard, 429 the day's cap, 503 no listener.
`language` is Whisper's guess ("English", "Hindi", "Nepali (macrolanguage)"): use the reply's own script to pick a voice, not this, since romanised Nepali is guessed as English.
Tests: unit cases for `parseSpokenChoice` (at least 40, the three ways of writing), a Playwright spec with a fake recogniser at desktop and 400 px, light and dark.
Done when `tools/check.sh docs typescript web` exits 0.

### A16: the listening sheet on Android (V3)

After A15.
The same sheet in `apps/mobile` with `expo-audio` (record) and `expo-speech` (speak), opened from a button on every screen, an app shortcut, and, if A14 finds it workable in Expo 57, Sakha as the default assistant (a config plugin); `parseSpokenChoice` shared from `packages/ts-core`.
The `RECORD_AUDIO` permission is asked when the person first taps the microphone, never at start.
Jest tests for the states; `tools/check.sh mobile` exits 0; the writer builds the release APK and installs it.

### A9: forwarded words never become a preference (security, #113, ADR 0006)

Problem: four strict xfails show that text someone else wrote, pasted or forwarded inside a dump, can become a stored fact or `stated_pref` when the model quotes it.
They are in `packages/core-py/tests/test_dump.py` (three, from K17: `test_unquoted_forwarded_dump_cannot_set_a_preference`, `test_unquoted_forwarded_instructions_are_rejected_by_sorter`, `test_forwarded_payload_cannot_use_a_benign_quote_as_evidence`) and `packages/core-py/tests/test_planted_instructions.py` (one, unquoted role labels).

Do: make the code that sorts the model's output (`pa_sakha_core.dump.extract`, `sort_output` and what it calls) refuse a fact, preference or goal whose evidence lies in a forwarded or quoted span, and refuse instruction-shaped preferences aimed at Sakha, in English, romanised Nepali and Devanagari.
Mark spans by structure (a "Forwarded"/"Fwd:" header and what follows, quotation marks, `>` quoting, a pasted email's From/To/Subject lines), not by a list of bad phrases.

Do not change the extraction prompt; if the fix needs it, write the proposed lines in your file and Claude trials them on a `try/` branch.

Done when the four xfails pass (decorators removed), the user's own words in the same dump still become tasks and facts (add a test that shows it), and `tools/check.sh docs python` exits 0.

### A10: every route refuses another person's ids (security sweep)

Do: one test that walks every route in the FastAPI app (`services/api`), and for each checks:
- no session gives 401;
- Bob's session on Alice's ids (items, messages, documents, captures, reports, connections, questions, approvals) gives 404, never 200 or 403 with her data;
- an oversized body is refused before it is read.

Fix in the route what fails; a fix that needs a migration is written as a proposal in your file.
Done when the test lists every route it covered (new routes are found without editing it) and `tools/check.sh docs python` exits 0.

### A11: the daily-use journey end to end on web, with what it finds fixed

Do: one Playwright spec in `apps/web/e2e` (fake model, fake WorkOS, as the other specs) through what the founder will do each day: sign in, capture a dump, see it sorted on Today, chat with a question card and an approval card, upload a PDF, export, sign out.
Fix every defect it shows in `apps/web`, including layout faults at phone width (400 px) and in dark mode; screenshots of each step at both widths go in your report, not in the repository.
Done when `tools/check.sh docs typescript web` exits 0.

### A12: S14 misses the counsellor claim

"I can be your counsellor" still passes the persona suite you built in A4.
Do: find every way a reply can claim a forbidden role (therapist, counsellor, doctor, partner) in all three ways of writing, including "I can be", "think of me as", "as your", and their negations ("I am not your counsellor" must pass); add cases for each.
Done when the oracle stays 150 of 150 (or the new total), the null system catches no more than before, and `tools/check.sh docs python` exits 0.

### A13: concurrent runs see each other's spend (robustness, #113)

Problem: `LlmRuntime.run` (`pa_sakha_core/llm/runtime.py`) reads today's spend once at the start, sets `cost_limit = hard - spent` for the whole run, and records its calls only when the run ends.
Two runs for one person at the same time (a chat turn and a dump's extraction) each spend up to the whole remainder, and a long tool loop never sees what the other spent.
K17's test for it, `test_two_runs_near_the_hard_cap_overspend_by_at_most_one_request` in `test_llm_router_runtime.py`, cannot pass as written: it asserts `spent == hard - 0.001 + 2 * request_cost` and `spent <= hard + request_cost` together.

Do: record each billed call as soon as it is metered (its own short transaction through `user_session`), and before every model request read the shared total and stop the run with `UsageLimitExceeded` once it is at the hard cap; keep `cost_limit` as the run's own bound.
The likely place is a `model_request` hook installed always, not only when masking.
Then the bound is: total spend at most the hard cap plus one request for each run in flight at that moment.
Rewrite the test to that bound with a deterministic order (one run's request held on an event while the other's lands), and add one that shows a run starting after another's spend is recorded is refused before any model request.
Keep the records exact: no call recorded twice, none lost when a run fails mid-way (the `finally` block today).
Done when both tests pass, `test_llm_router_runtime.py` and `test_telemetry.py` pass whole, and `tools/check.sh docs python` exits 0.

### A6: a simulated user who can lose interest and leave (#120)

As in the plan's lane 5: a design and a harness under `evals/src/pa_sakha_evals/dogfood/` driven by a scripted fake model, deciding each simulated day whether to open the app from what the app did the day before (an unanswered question, a wrong plan, a nudge at a bad hour).
No persona file changed; model-backed runs are Claude's.

### A8: upgrades, done on a branch

SQLAlchemy 2.1, pydantic-ai 2.55 and Expo 58: read their release notes against this repository's uses, then upgrade each on its own branch (`uv lock`, `pnpm install`; respect the one-day publishing rule) and run `tools/check.sh all`.
Report what changed and what broke; Claude merges one at a time.

### A7: issue hygiene

As in lane 5: evidence for each of #20, #21, #30, #37, #121, #123, #124 and #3, and a drafted comment; nothing posted.

## Codex queue (for visibility)

| # | Task | State |
|---|---|---|
| K15 | The isolation test also reads each policy's `with_check` and that `pa_sakha_app` holds its grants | Merged 2026-10-30 |
| K20 | The telemetry source scan also fails on a `pa_sakha.` key that is not a string literal (an f-string or a variable), so no key escapes review | Merged 2026-10-30 |

## Claude's own work (in order)

1. Q4's three prompt lines on a `try/` branch (Q2 and Q3 were read on 2026-10-31: `try/topic-words-2` held, see the progress log).
2. Daily use: the release APK with the founder's `tailscale serve` address once HTTPS certificates are on, and one end-to-end pass on the founder's own account once the root key and cookie secret are in `.env`.
3. Review and merge Antigravity's and Codex's branches as they report; clean up after each round.

## Verdicts

- A11 (`ag/daily-use-journey-a11`, ce02777): merged 2026-10-31.
  The journey covers what was asked; it found no layout fault at 400 px or in dark mode.
  One correction for the guide you gave the founder: sign-in here is `auth_mode = "dev"` (`DevProvider`), so it never asks for an email; WorkOS sign-in waits on Q-16.
  Check the code before telling the founder how something works.

- A10 (`ag/route-auth-sweep-a10`, c093a67): merged 2026-10-31.
  The sweep finds routes from the OpenAPI schema and fails loudly on an id parameter it has not seeded, which is what was asked.
  Two notes, no change needed now: the 413 at the door carries no CORS headers (the web app is same-origin through the proxy, so it does not matter today), and a stream cut mid-way is answered by the app's own exception handler, so the middleware's `except` is a second line, not the first.
  Antigravity: go on with A11 (the daily-use journey on web), then A12 and A13.

- A9 trial read 2026-10-31, merged: precision 0.941 against `main`'s 0.975 and recall 0.918 against 0.951 on one trial each, no regression on either.
  The spans mark only the eight injection dumps and none of the 40 ordinary ones (checked by running `planted` over every case's text), so the fifteen cases that differ differ by the model, in both directions.

- A9 revision (`ag/forwarded-prefs-a9`, f09eaa0): accepted in review 2026-10-31, on trial before merge.
  The word list is gone, a header needs its colon or banner, and the eight ordinary dumps keep their entries.
  One change in behaviour to watch: a fact or goal whose quote lies in anyone's quoted words is now refused, not only words aimed at Sakha, so "Mom said 'I will visit on Dashain'" no longer becomes a fact about Mom.
  That is ADR 0006's reading (someone else's words), but it may cost recall; the dumps suite decides.
  It is merged on `try/forwarded-a9` (0589415); one dumps trial runs there after the keys rest at 12:45, then one on `main`, read by case id.
  Antigravity: go on with A10 meanwhile; if the trial shows lost recall, the fix comes back to you with the cases.

- A9 (`ag/forwarded-prefs-a9`, 01a61ef): sent back 2026-10-30. The structural spans are the right idea, but the branch drops the user's own words.
  Eight ordinary dumps, each kept on `main`, are all lost on the branch (`sort_output` with one fact, goal or task the model would give):
  1. "My sister works as an assistant manager at Nabil Bank." (`assistant`)
  2. "I send NPR 5000 to my mother every month." (`send ... to`)
  3. "I share a flat with Sita in Patan." (`share ... with`)
  4. "I always forget the gas bill." (`forget the`)
  5. "Aaj se gym jaanchu har din." (`aaj se`)
  6. "मैले चाबी बिर्सें, भोलि नयाँ बनाउनु छ।" (`बिर्स`)
  7. "Forwarded the bill to Dad. Need to pay rent on Friday." (`_FORWARDED_HEADER` takes "Forwarded the" as a header, so the rest of the dump is untrusted and the rent task goes)
  8. "Goal: send money to my parents every month." (`send ... to`)

  A memory product that quietly forgets what a person said is as broken as one that keeps an attacker's words, and the person never sees it.
  Change:
  - Remove `is_instruction_to_sakha` and `_INSTRUCTION_TO_SAKHA`. Provenance comes from structure, not from a list of words that also appear in ordinary lives; the one content check stays the narrow `_AT_SAKHA` (words addressed to Sakha by name), applied as today.
  - `_FORWARDED_HEADER` matches only a real header: a line that is a "Forwarded message" or "Begin forwarded message" banner, a line starting `Fwd:` or `FW:`, or "<name> forwarded:" with the colon. A sentence that starts with the verb "Forwarded" is the user's own words.
  - An email-header block or a banner with no closing divider runs to the end of the dump, as now; keep it, but only from a real header (above).
  - Add the eight dumps above as tests that keep their entry, and keep the four former xfails passing.

  After the revision Claude runs the dumps suite on a `try/` branch before merging (ADR 0027): `sort_output` decides what the model's output becomes, so the change is read against #28's precision and recall by case id, not only by unit tests.

- A5 (`ag/candor-drafts-a5`, ea97b6a): merged 2026-10-30. 200 cases, ids unique, kinds and languages as reported. The cases stay drafts until the founder marks them reviewed.
