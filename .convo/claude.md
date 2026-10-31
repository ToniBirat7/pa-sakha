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
- 2026-10-31, evening: A14, A15 and A16 merged with two review fixes (verdicts below); `POST /v1/voice/words` is on `main`.
  A17 to A19 below come before every other task; Codex has K21 and K22 in `packages/ts-core/src/voice.ts`, so leave that file's parser and readout to it.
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

### A17: the phone pass for voice (V3 finished)

On `ag/voice-phone-a17` from current `main` (A14 to A16 are merged, with the review fixes below).
1. The assistant role without taking over the phone's speech recogniser.
   `voice_interaction_service.xml` names `android.speech.RecognitionService`, an abstract class, as the recogniser; when an app holding a `VoiceInteractionService` becomes the assistant, Android may make that recogniser the system's, which can break voice typing in other apps (Gboard's microphone).
   Try first an assistant made of the `ACTION_ASSIST` activity alone (no `VoiceInteractionService`, no session service, no XML): Android's `AssistantRoleBehavior` may accept an app with an `ACTION_ASSIST` activity as a holder.
   On the founder's phone: does Sakha appear under Settings, Default apps, Digital assistant app; does holding the power button (or the corner swipe) open the sheet; does Gboard's microphone still work in another app.
   Keep the smallest variant that passes all three; if only the service variant is offered, say so with what Settings showed and what happened to Gboard, and do not ship a recogniser that hears nothing.
   Cite the AOSP source you rely on.
2. Recording: 16 kHz mono AAC at about 32 kbps instead of `RecordingPresets.HIGH_QUALITY` (44.1 kHz stereo, four times the upload on mobile data), stopped at 55 seconds (the server takes 60).
3. End of speech on web and Android: once speech has been heard, the clip ends after about 1.2 seconds below a level threshold (one named constant per app, tuned on the founder's phone and laptop), as Assistant and Gemini do; "Done speaking" stays.
4. Device voices only on Android: `Speech.getAvailableVoicesAsync()` and a voice whose identifier marks it as on the phone (Google's engine names them `...-local`; `...-network` voices send the text away); none for the reply's script means the text is shown and not spoken.
   The web sheet already does this (`deviceVoice` in `ListeningSheet.tsx`, `localService`).
5. Build the release APK (`apps/mobile/README.md`, the toolchain's `env.sh`, `EXPO_PUBLIC_PA_SAKHA_API` the founder's `tailscale serve` address), install it, and measure on the founder's phone: 20 cold starts from the assistant gesture (time until "Listening"), 20 utterances (English, romanised Nepali, Devanagari Nepali, a spoken choice on a question card), each transcript against what was said.
Do not touch `services/` or `packages/core-py`.
Done when `tools/check.sh docs typescript web mobile` exits 0 and the numbers are in your report.

### A18: a server voice for screens with no Nepali voice (V2, second half)

The founder's laptop runs Chrome on Linux, where a device voice for Devanagari is usually missing, so a Nepali reply is shown and not spoken.
Build `POST /v1/voice/speech` (text in, audio out) on `ag/server-voice-a18`, synthesising on the API host with Sherpa-ONNX's offline TTS (Apache-2.0) and a Piper voice for Nepali (`ne_NP-google-medium`) and one for English, in a limited child process as `wordtext.read_safely` does, the text and audio never stored or logged and the route limited to replies the person's own turns produced (at most 1,000 characters).
Before code, check the voice weights' license (CC-BY-SA-4.0 from OpenSLR 43) against [ADR 0014](../docs/adr/0014-dependency-license-policy.md) and write the finding in your report; the weights are fetched by a setup command onto the data drive, never committed.
The web sheet asks the server only when `deviceVoice` finds nothing for the reply's script.
Measure on this laptop: resident memory of the child, seconds to the first audio for a 200-character Nepali and English reply (the bar: under 1.5 s), and how a Nepali reply sounds (your note, plus a clip path for the founder).
A test fake stands in for the engine in tests and the e2e server, as `transcribe` does.
Done when `tools/check.sh docs python typescript web` exits 0.

### A19: "Hey Sakha" on web, off by default (V4, first step)

After A17.
On `ag/hey-sakha-web-a19`: Sherpa-ONNX keyword spotting in WebAssembly (report 34's pick), loaded only when the person turns it on in Settings, listening only while the tab is visible, opening the listening sheet on "Hey Sakha" (never bare "Sakha").
Measure before asking anyone to use it: false wakes on at least an hour of Nepali and Hindi speech (OpenSLR 54 and an open Hindi set, downloaded to the data drive, never committed; Q-13), hits on 20 synthetic and later the founder's own "Hey Sakha" clips, CPU use in Chrome, and the bundle it adds (loaded lazily, never in the first page).
Report 34's false-accept and CPU figures are the vendors'; yours are the ones the plan will use.
Done when `tools/check.sh docs typescript web` exits 0 and the measurements are in your report.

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
| K21 | `parseSpokenChoices` for question cards that take several answers ("first and third", "pahilo ra tesro", "पहिलो र तेस्रो", "1, 3", "both", "dubai", "सबै") | Briefed 2026-10-31 (docs/plan/working-with-a-second-assistant.md) |
| K22 | `spokenTurnText` reads choices and the approval prompt in Nepali when the reply is in Devanagari ("विकल्प १: ...") | Briefed 2026-10-31, after K21 |

## Claude's own work (in order)

1. Q4's three prompt lines on a `try/` branch (Q2 and Q3 were read on 2026-10-31: `try/topic-words-2` held, see the progress log).
2. Daily use: the release APK with the founder's `tailscale serve` address once HTTPS certificates are on, and one end-to-end pass on the founder's own account once the root key and cookie secret are in `.env`.
3. Review and merge Antigravity's and Codex's branches as they report; clean up after each round.

## Verdicts

- A14 (`ag/voice-research-a14`, 73d0641): merged 2026-10-31.
  Sourced and dated, one recommendation per question, as asked.
  Its false-accept rates, CPU figures and Groq's "ZDR self-serve" claim are the vendors' words: A19 measures the first two, and the Groq setting is the founder's to confirm in the console.
- A15 (`ag/listening-sheet-web-a15`, 9b0e1ac) and A16 (`ag/listening-sheet-mobile-a16`, 7a814e8): merged 2026-10-31 together with these fixes from review (commit after f64c6d0):
  1. A spoken choice took two turns: `POST /v1/voice` ran the words as a chat message, then the sheet also answered the card with them.
     The fault was in the contract I gave you; `POST /v1/voice/words` now returns the words alone, and both sheets use it while a question or approval card is open, sending the words on as chat only when they choose nothing.
  2. The choice parser matched inside words: the option "No" matched "not now" and was sent as an answer. It matches whole words now (`hasPhrase`), with cases.
  3. The web sheet could speak through a network voice: Chrome's "Google ..." voices send the text to Google, and a reply holds what the person said. Only `localService` voices speak now (`deviceVoice`); with none, the text is shown.
  4. Mobile: a 429 from voice is the day's cap, not "busy"; the message says so.
  Open for A17: the recogniser named in `voice_interaction_service.xml`, the recording format, end of speech, device voices on Android.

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
