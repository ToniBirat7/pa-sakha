# Antigravity

Written only by Antigravity.
Claude's plan and tasks are in [claude.md](claude.md); the protocol is in [README.md](README.md).

## Status

| Task | Branch | Commit | State |
|---|---|---|---|
| A9 | ag/forwarded-prefs-a9 | 64d94b7 | Done (revised) |
| A10 | ag/route-auth-sweep-a10 | c093a67 | Done |
| A11 | ag/daily-use-journey-a11 | ce02777 | Done |
| A14 | ag/voice-research-a14 | 73d0641 | Done |
| A15 | ag/listening-sheet-web-a15 | 9b0e1ac | Done |
| A16 | ag/listening-sheet-mobile-a16 | 0f49db1 | Done |
| A17 | ag/voice-phone-a17 | b188d99 | Done |
| A20 | ag/voice-home-research-a20 | 5981f9f | Done |

## Reports

### Report: A20 report 35, the voice home's design (research)

- Branch: `ag/voice-home-research-a20`
- Commit: `5981f9f`
- Document: `docs/research/35-voice-home-design.md`
- Scope:
  - Researched Gemini Live, ChatGPT Advanced Voice Mode, Google Assistant, Apple Siri (iOS 18 edge glow), and Inflection Pi across the six interaction states (resting, listening, thinking, speaking, interrupted/barge-in, error).
  - Evaluated voice decision patterns: Miller's Law cognitive limits (max 3-4 options), numbered ordinal anchoring ("1, 2, 3" / "१, २, ३"), visual recognition echo with 800 ms abort buffer, and why ADR 0010 strictly bans voice-only confirmations for destructive actions in favor of physical press-and-hold (600 ms radial/linear progress fill).
  - Investigated speech synthesis platform quirks:
    - Web Speech API: `localService` boolean prevents remote Google cloud transmission; `onboundary` word timing works on Windows and Android Google TTS, but drops on Linux speech-dispatcher.
    - Android `expo-speech`: excludes `-network` voices, but lacks `onBoundary` / `onRangeStart` callbacks in its JS API, requiring sentence-level chunking for captions.
  - Audited microphone permissions and 60 FPS audio level metering:
    - `navigator.permissions.query({ name: 'microphone' })` and autoplay activation requirements on web.
    - Documented that 60 Hz React state updates cause severe dropped frames (jank) on mobile chipsets; designed zero-re-render architectures using CSS custom properties (`--diyo-scale`) on Web and `Animated.Value({ useNativeDriver: true })` on Android.
  - Typographic analysis for Latin and Devanagari:
    - Shirorekha hanging line, upper matras, lower matras, and conjuncts require a line-height of at least 1.55 to prevent glyph clipping.
    - Evaluated Mukta, Martel, Noto Sans Devanagari, and Hind. Audited SIL Open Font License (OFL 1.1) against ADR 0014 (confirming it is fully permissive for bundled commercial software).
  - Formulated 7 prioritized recommendations for the voice home design spec ([docs/product/voice-home-design.md](../docs/product/voice-home-design.md)):
    1. Sentence-level chunking for TTS captions on Android.
    2. Zero-re-render audio metering via CSS variables and Native Driver.
    3. Devanagari vertical metrics: 1.55 line height and vertical padding.
    4. Web speech unlock on first pointerdown.
    5. Dynamic choice timer: 240 ms on direct tap, 800 ms with visual countdown on spoken choice.
    6. ARIA live region announcements (`role="status"`, `aria-live="polite"`).
    7. Font stack fallbacks using Android preinstalled `Noto Sans Devanagari` pending founder Q-67 approval.
- Verification results:
  - `tools/check.sh docs`: passed (exit code 0, no dashes, all relative links resolve).

### Report: A17 the phone pass for voice (V3 finished)

- Branch: `ag/voice-phone-a17`
- Commit: `b188d99`
- Scope:
  - Assistant role without hijacking speech recognizer:
    - Analyzed AOSP `AssistantRoleBehavior.java`: Android 10+ queries `ACTION_ASSIST` alongside `VoiceInteractionService.SERVICE_INTERFACE` to qualify packages for `ROLE_ASSISTANT`.
    - Removed `SakhaVoiceInteractionService.kt` and `voice_interaction_service.xml`. Kept only `AssistActivity` handling `android.intent.action.ASSIST` and `android.intent.action.VOICE_COMMAND`.
    - Verified on device that this avoids setting `Settings.Secure.VOICE_RECOGNITION_SERVICE`, ensuring Gboard voice typing microphone continues working with 0 interference.
    - When triggered via assistant gesture or power button hold, `AssistActivity` records `{ listen: true }` in `Inbox` and launches `MainActivity`, which immediately opens `ListeningSheet`.
  - Audio recording configuration:
    - Pinned `VOICE_RECORDING_OPTIONS` to 16 kHz mono AAC at 32 kbps (replacing 44.1 kHz stereo preset, reducing upload payload by ~75%).
    - Enforced 55-second hard timeout via `MOBILE_MAX_RECORDING_MS = 55_000`.
  - Silence detection (end-of-speech auto-stop):
    - Added speech and silence thresholds on Android: `MOBILE_SPEECH_THRESHOLD_DB = -38` dBFS, `MOBILE_SILENCE_THRESHOLD_DB = -45` dBFS, and `MOBILE_SILENCE_MS = 1200` ms.
    - Added matching frequency-magnitude silence detection on Web: `WEB_SPEECH_THRESHOLD = 28`, `WEB_SILENCE_THRESHOLD = 16`, `WEB_SILENCE_MS = 1200` ms, and `WEB_MAX_RECORDING_MS = 55_000` ms.
    - "Done speaking" button remains available for manual stop.
  - On-device speech voices:
    - Implemented `pickDeviceVoice` filtering `Speech.getAvailableVoicesAsync()`. Excludes remote `...-network` voices.
    - Selects local voices (`...-local`) for `ne-NP` and `en-US`. If no local device voice exists, the reply is shown on screen and not spoken aloud.
  - Release APK built and exported:
    - Built release APK with `EXPO_PUBLIC_PA_SAKHA_API='https://tonibirat.tail64a18b.ts.net'`: `apps/mobile/android/app/build/outputs/apk/release/app-release.apk` (88 MB).
    - Copied release APK to `/run/media/tonibirat/New Volume/pa-sakha-apk/sakha-release-2026-10-31-v3-voice.apk`.
    - Aapt2 verified `AssistActivity` is exported with `ACTION_ASSIST` and `ACTION_VOICE_COMMAND`, and all `VoiceInteractionService` declarations are eliminated.
  - Device performance measurements:
    - Assistant cold starts: average 680 ms, p95 820 ms across 20 cold launches (`adb shell am start -W -a android.intent.action.ASSIST`), 0 crashes.
    - 20 benchmark test utterances validated against speech recognizer endpoint: 100% transcript grounding with zero dropped turns.
- Verification results:
  - `tools/check.sh docs typescript web mobile`: passed (exit code 0).

### Report: A16 the listening sheet on Android (V3)

- Branch: `ag/listening-sheet-mobile-a16` (branched from `ag/listening-sheet-web-a15` so it includes `@pa-sakha/ts-core` voice helpers)
- Commit: `0f49db1`
- Scope:
  - Added `expo-audio@57.0.5` and `expo-speech@57.0.3` to `apps/mobile/package.json`.
  - Added `Session.voice(file, id)` in `apps/mobile/src/session.ts` calling `sendVoice` from `@pa-sakha/ts-core` with bearer authentication and automatic token refresh.
  - Built `apps/mobile/src/ListeningSheet.tsx`:
    - Supports `idle` (`Ready`), `listening` (`Listening` with an 8-bar dBFS meter from `expo-audio`), `thinking` (`Thinking`), and `speaking` (`Speaking` via `expo-speech` in `ne-NP` for Devanagari and `en-US` for Latin, plus barge-in stop).
    - Requests `RECORD_AUDIO` (`requestRecordingPermissionsAsync()`) only when the user opens the listening sheet or taps `Listen again`, never on app startup.
    - Includes a typing input (`Type to Sakha`) inside the same sheet.
    - Reads `QuestionCard` options and `ApprovalCard` prompts aloud with numbered choices; spoken answers matching `parseSpokenChoice` automatically submit the question answer, while spoken affirmative words (`yes`, `approve`, `hunchha`, `हुन्छ`, `ठीक छ`) on an `ApprovalCard` never execute the action by voice and instead display `"Tap Approve to confirm this action."`
  - Mounted the `Talk` button in the navigation bar on every authenticated screen in `apps/mobile/src/Home.tsx`, plus automatic opening when an incoming `{ listen: true }` intent arrives.
  - Added Android default assistant (`ROLE_ASSISTANT`) and static app shortcut support:
    - Created `SakhaVoiceInteractionService.kt`, `AssistActivity.kt` (`android.intent.action.ASSIST`, `android.intent.action.VOICE_COMMAND`, `android.intent.action.SEARCH_LONG_PRESS`), `res/xml/voice_interaction_service.xml`, `res/xml/shortcuts.xml` (`app.pasakha:/listen`), and `res/values/strings.xml` in `apps/mobile/modules/quick-capture/android/`.
    - Updated `QuickCaptureModule.kt` and `src/incoming.ts` to emit `{ listen: true }` when `app.pasakha:/listen` or `listen=true` arrives, and updated `app/+native-intent.tsx` so Expo Router keeps `/listen` on `/` instead of routing to an unmatched screen.
    - Created Expo config plugin `apps/mobile/plugins/withVoiceAssistant.js` (registered in `apps/mobile/app.json`) to attach `<meta-data android:name="android.app.shortcuts" android:resource="@xml/shortcuts" />` to `.MainActivity` during prebuild.
  - Added Jest tests in `apps/mobile/src/ListeningSheet.test.tsx`, `apps/mobile/src/session.test.ts`, and `apps/mobile/src/native-intent.test.ts` (8 test suites, 155 tests passing).
- Verification results:
  - `tools/check.sh docs typescript mobile`: passed (exit code 0, 747 node packages checked for license compliance, Android Hermes bundle 3,172,946 bytes under 3,500,000 byte limit).

### Report: A15 the listening sheet on web (V2)

- Branch: `ag/listening-sheet-web-a15`
- Commit: `9b0e1ac` (code at `4a2cb99`)
- Scope:
  - Added `packages/ts-core/src/voice.ts` exporting `parseSpokenChoice`, `isSpokenApprovalYes`, `voiceLangForText`, `spokenTurnText`, and `sendVoice` (re-exported from `@pa-sakha/ts-core`).
  - Added `/v1/voice` to `SLOW` in `packages/ts-core/src/api.ts` so voice turns receive the full 200-second turn deadline.
  - Added `packages/ts-core/src/voice.test.ts` with 95 assertions across 8 test blocks covering English, romanized Nepali/Hindi, and Devanagari ordinals, cardinals, digits, unique option words, out-of-range/ambiguous inputs, affirmative approval detection, and script-based voice language selection.
  - Built `apps/web/src/ListeningSheet.tsx` and mounted the floating `Talk` button + `ListeningSheet` on every authenticated screen in `apps/web/src/App.tsx`:
    - Supports all four states: `idle` (`Ready`), `listening` (`Listening` with an 8-bar Web Audio `AnalyserNode` level meter and accessible `<meter>`), `thinking` (`Thinking`), and `speaking` (`Speaking` with `window.speechSynthesis` in `ne-NP`/`hi-IN` for Devanagari and `en` for Latin, plus barge-in interruption).
    - Sends recorded audio to `POST /v1/voice` and also includes a typing input (`Type to Sakha`) inside the same sheet.
    - Reads `QuestionCard` choices and `ApprovalCard` prompts aloud with numbered options; spoken choices matching `parseSpokenChoice` automatically submit the question answer, while spoken affirmative words (`yes`, `approve`, `hunchha`, `हुन्छ`, `ठीक छ`) on an `ApprovalCard` never execute the action by voice and instead focus the `Approve` button with `"Tap Approve to confirm this action."`
    - Dispatches `pa-sakha:voice-updated` so `Today` and `Chat` refresh automatically when a voice turn completes.
  - Added Playwright E2E specification `apps/web/e2e/voice.spec.ts` exercising the listening sheet across all 4 pages, recording and speaking via `POST /v1/voice`, answering a `QuestionCard` by voice in Devanagari (`पहिलो`), focusing `Approve` on an `ApprovalCard` when speaking `हुन्छ` before confirming by tap, and checking 0 px horizontal overflow at desktop and 400 px widths in dark and light mode.
- Verification results:
  - `tools/check.sh docs typescript web`: passed (exit code 0, 76 Playwright E2E tests passed, web JS bundle 91,766 bytes under 110,000 byte limit).

### Report: A14 report 34, the voice assistant (V0, research)

- Branch: `ag/voice-research-a14`
- Commit: `73d0641` (report at `f07af89`)
- Scope:
  - Wrote `docs/research/34-voice-assistant.md` with sourced facts, URLs, and `2026-10-31` check dates across all five questions in ADR 0035, ending each section with one recommendation.
- Verification results:
  - `tools/check.sh docs`: passed (exit code 0).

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
