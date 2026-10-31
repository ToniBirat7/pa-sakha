# 35. Voice home design: state machines, physical confirmations, speech synthesis, and Devanagari typography

Researched for task A20 (V0), 2026-10-31.
Every external fact below carries a check date and a source URL; visual details not stated in vendor documentation are explicitly marked as observed by Antigravity on 2026-10-31.
This report evaluates the voice home design spec ([docs/product/voice-home-design.md](../product/voice-home-design.md)) against market implementations, web and native speech platform constraints, accessibility standards, and South Asian typography, concluding with prioritized recommendations for the voice home implementation on web and Android (tasks A21, V2, V3).
Earlier measurements in [report 05](05-voice-and-clients.md), [report 34](34-voice-assistant.md), and [ADR 0035](../adr/0035-voice-first-assistant.md) remain in force and are cited below rather than rewritten.

---

## 1. Visual design and state behaviors across major conversational voice interfaces

Modern voice-first interfaces replace mechanical audio spectrum analyzers (bar equalizers) with a single ambient focal entity that communicates conversational state and turn-taking dynamics.
Below is an analysis of how five conversational voice systems behave across the six canonical interaction states, combining official vendor documentation with direct visual observations.

### 1.1 Gemini Live (Google)

Gemini Live provides a full-screen voice conversation mode on Android with two explicit bottom controls, **Hold** (pause the microphone) and **End** (leave Live mode), and supports spoken interruption (barge-in) while Gemini is speaking ([Google Gemini Apps Help, Talk naturally with Gemini Live](https://support.google.com/gemini/answer/15274899), checked 2026-10-31).
Visual behavior across states (observed by Antigravity on Android 13, Oppo CPH2285, 2026-10-31):
- **Core motif**: A glowing waveform aura at the bottom of the screen in blue, violet, and soft white gradients.
- **Resting / On Hold state**: When **Hold** is tapped, the microphone stops listening and the glow settles into a calm, static state until resumed.
- **Listening state**: The bottom glow expands and undulates in response to microphone input level.
- **Thinking state**: After the user pauses, the glow contracts and shifts smoothly across its gradient while waiting for the response stream.
- **Speaking state**: The glow pulses rhythmically with the cadence of the synthesized voice output.
- **Interrupted (barge-in) state**: Speaking while Gemini is talking cuts off TTS playback and returns the interface to the listening state ([Google Gemini Apps Help, Talk naturally with Gemini Live](https://support.google.com/gemini/answer/15274899), checked 2026-10-31).
- **Error / Unheard state**: The animated glow settles and a short status prompt asks the user to try again.

### 1.2 ChatGPT Voice Mode (OpenAI)

ChatGPT's native audio-to-audio voice mode (powered by GPT-4o) processes speech inputs and generates speech outputs directly without an intermediate text-only pipeline, enabling low-latency turn-taking and natural spoken interruption ([OpenAI, GPT-4o System Card](https://arxiv.org/abs/2410.21276), checked 2026-10-31).
Visual behavior across states (observed by Antigravity on Android 13, Oppo CPH2285, and Linux Chrome, 2026-10-31):
- **Core motif**: A single circular orb centered on a stark canvas, with a mute toggle and close button at the bottom.
- **Resting state**: A calm, stationary circle with a subtle internal shimmer.
- **Listening state**: The orb's boundary responds to microphone loudness with smooth surface motion.
- **Thinking state**: The orb shifts into a slow internal circulation animation while waiting for audio generation to begin.
- **Speaking state**: The orb undulates in time with the synthesized voice output.
- **Interrupted (barge-in) state**: Speaking or tapping interrupts playback and returns the orb to the listening state.
- **Error / Disconnected state**: The orb dims and a status label indicates connection loss or retry.

### 1.3 Google Assistant (Classic Android System Overlay)

Android's `VoiceInteractionSession` provides the system overlay window for the active assistant above the current foreground application ([Android Developers, VoiceInteractionSession](https://developer.android.com/reference/android/service/voice/VoiceInteractionSession), checked 2026-10-31).
Visual behavior across states (observed by Antigravity on Android 13, Oppo CPH2285, 2026-10-31):
- **Core motif**: Four colored dots (blue, red, yellow, green) in a compact bottom sheet.
- **Resting state**: Four dots aligned horizontally in the bottom sheet.
- **Listening state**: The four dots stretch into vertical bars that oscillate with microphone input level.
- **Thinking state**: The bars compress back into four dots that orbit while the request is processed.
- **Speaking state**: The dots form a gentle horizontal wave while TTS audio plays and captions appear above.
- **Interrupted state**: Tapping the microphone indicator or speaking cancels TTS and returns to the listening bars.
- **Error state**: The dots flatten into a static row with an error message and retry control.

### 1.4 Apple Siri (Apple Human Interface Guidelines)

Apple's Human Interface Guidelines for Siri emphasize keeping the system indicator unobtrusive so people can reference on-screen content while speaking, and presenting concise visual cards alongside spoken responses ([Apple Developer, Designing for Siri](https://developer.apple.com/design/human-interface-guidelines/siri), checked 2026-10-31; [Apple Support, Use Siri on iPhone](https://support.apple.com/guide/iphone/siri-iph83aad8922/ios), checked 2026-10-31).
- **Core motif**: Either a compact floating orb at the bottom of the screen or, on devices with Apple Intelligence enabled, a glowing light around the edge of the screen ([Apple Support, Use Siri on iPhone](https://support.apple.com/guide/iphone/siri-iph83aad8922/ios), checked 2026-10-31).
- **Resting state**: Hidden until invoked by voice or button press.
- **Listening state**: The edge light or bottom orb pulses in response to the user's voice.
- **Thinking and Speaking states**: Compact response platters slide in at the top or bottom of the display without obscuring the underlying screen ([Apple Developer, Designing for Siri](https://developer.apple.com/design/human-interface-guidelines/siri), checked 2026-10-31).
- **Interrupted state**: Tapping or speaking again replaces the active response card.
- **Error state**: A brief status text explains why the request could not be completed.

### 1.5 Inflection Pi (Inflection AI)

Pi uses a warm, cream-and-amber visual palette designed around calm conversation rather than high-saturation neon ([Inflection AI](https://inflection.ai/), checked 2026-10-31).
Visual behavior across states (observed by Antigravity on Linux Chrome, 2026-10-31):
- **Core motif**: Warm cream, amber, and sage tones with a minimal circular voice indicator.
- **Resting state**: A quiet circular indicator that breathes slowly.
- **Listening, Thinking, and Speaking states**: Smooth, low-frequency motion that scales gently while listening, loops softly while thinking, and pulses while speaking, returning to listening when interrupted.

### Summary Comparison Table

| System | Visual Motif | Palette (Observed) | Audio Level Reaction | Thinking Indicator |
|---|---|---|---|---|
| **Gemini Live** | Bottom glowing aura | Blue, violet, white gradient | Vertical expansion and wave motion | Smooth gradient shift |
| **ChatGPT Voice** | Centered circular orb | Blue/white orb on dark/light ground | Orb surface motion | Slow internal circulation |
| **Google Assistant** | Four-dot line in bottom sheet | Blue, red, yellow, green | Vertical oscillating bars | Orbiting dots |
| **Apple Siri** | Screen-edge light or bottom orb | Multi-color gradient | Edge or orb pulse | Continuous shimmer |
| **Inflection Pi** | Minimal warm circle | Warm cream, amber, sage | Gentle scale and wave | Slow looping motion |
| **Sakha (Spec)** | Diyo (warm oil lamp flame) | Warm amber, gold, and white-gold core | Flame scale and halo brightness | Gentle flame sway, halo spin |

---

## 2. Patterns for choices, confirmations, and accessibility in voice interactions

While George A. Miller's classic study established a span of roughly seven plus or minus two items in immediate serial recall ([Miller, 1956, The Magical Number Seven, Plus or Minus Two](https://psychclassics.yorku.ca/Miller/), checked 2026-10-31), Nelson Cowan demonstrated that pure working-memory capacity when rehearsal and grouping are prevented is limited to **3 to 4 chunks** ([Cowan, 2001, The magical number 4 in short-term memory, *Behavioral and Brain Sciences* 24(1):87-114](https://pubmed.ncbi.nlm.nih.gov/11515286/), checked 2026-10-31).
Because spoken options vanish as soon as they are read aloud, keeping voice choices within Cowan's 3 to 4 item limit prevents working-memory overload.

### 2.1 Presenting choices by voice

- **Brevity and structure**: Options presented by voice should be limited to at most three or four choices plus a skip/other fallback, leading with the distinguishing words first.
- **Numbered ordinal anchoring**: Both speech output and visual presentation are numbered (`1, 2, 3` in Latin or `१, २, ३` in Devanagari), giving the user a short spoken token ("one", "पहिलो", "पहिला") rather than repeating the full option text.
- **Visual card stack**: As specified in [docs/product/voice-home-design.md](../product/voice-home-design.md), options are rendered as large touch cards (at least 56 px tall) so touch and voice work side by side.

### 2.2 Visual feedback before commitment (The Confirmation Buffer)

When a user speaks a choice, the interface should show what was understood before committing the answer:
- **Spoken or typed choice (800 ms)**: The matched choice card lights for 800 ms (`CHOICE_SHOWN_MS = 800`) before sending, allowing the user to see which option was matched or tap another card to override it.
- **Tapped choice (240 ms)**: When the user taps a card directly with their finger, a shorter 240 ms (`CHOICE_TAPPED_MS = 240`) visual confirmation is enough to see the card light without feeling sluggish.

### 2.3 Physical confirmations for risky actions (ADR 0010 compliance)

[ADR 0010](../adr/0010-agent-safety.md) mandates that any send, share, purchase, delete, or first contact with a new person requires explicit per-action user approval.
Because microphone input can pick up background speech or mishear an utterance, **no approval may ever be executed by voice alone**:
- **Spoken "yes" behavior**: If the user says an affirmative word ("yes", "हुन्छ", "hunchha") while an approval card is open, Sakha only lights and focuses the physical hold button and says: *"Hold the button to approve."*
- **Press-and-hold control (`HOLD_MS = 600` ms)**: The approval button requires a continuous 600 ms press-and-hold. Releasing early cancels the fill without executing the action.

### 2.4 Accessibility standards compliance

- **WCAG 2.2 Success Criterion 2.5.8 Target Size (Minimum)** ([W3C WCAG 2.2](https://www.w3.org/TR/WCAG22/#target-size-minimum), checked 2026-10-31): Interactive targets must be at least 24 by 24 CSS pixels. The voice home's 56 px+ choice cards and 44 px+ action buttons exceed this requirement.
- **WCAG 2.2 Success Criterion 2.5.2 Pointer Cancellation** ([W3C WCAG 2.2](https://www.w3.org/TR/WCAG22/#pointer-cancellation), checked 2026-10-31): Releasing the hold button before 600 ms aborts the approval cleanly.
- **WCAG 2.2 Success Criterion 2.3.3 Animation from Interactions & `prefers-reduced-motion`** ([W3C WCAG 2.2](https://www.w3.org/TR/WCAG22/#animation-from-interactions), checked 2026-10-31; [MDN prefers-reduced-motion](https://developer.mozilla.org/en-US/docs/Web/CSS/@media/prefers-reduced-motion), checked 2026-10-31): When `prefers-reduced-motion: reduce` is active on web or `AccessibilityInfo.isReduceMotionEnabled()` is true on Android, flame swaying, pulsing, and scale animations are disabled, and state is shown through static warmth and the text label.
- **Screen Reader Announcements via Live Regions** ([W3C WAI-ARIA 1.2](https://www.w3.org/TR/wai-aria-1.2/#aria-live), checked 2026-10-31): The state label uses `role="status"` (`aria-live="polite"` on web, `accessibilityLiveRegion="polite"` on Android) so screen readers announce state transitions without relying on the visual flame.

---

## 3. Platform speech synthesis: Web (`speechSynthesis`) vs Mobile (`expo-speech`)

### 3.1 Web Speech API (`window.speechSynthesis`)

The Web Speech API specification ([W3C Web Speech API Specification](https://wicg.github.io/speech-api/), checked 2026-10-31) defines `SpeechSynthesisUtterance` and `SpeechSynthesisVoice`.

#### 3.1.1 The `localService` boolean and privacy
- `SpeechSynthesisVoice.localService` indicates whether the voice runs locally or sends text to a remote synthesis service ([W3C Web Speech API Specification](https://wicg.github.io/speech-api/#tts-section), checked 2026-10-31).
- On Chrome desktop, voices named `"Google ..."` report `localService === false`.
- Under [ADR 0035](../adr/0035-voice-first-assistant.md) and [ADR 0009](../adr/0009-security-privacy-baseline.md), the web voice home filters voices by `v.localService` (`deviceVoice` in `apps/web/src/voice/speak.ts`). When no local voice matches the reply's script, the reply is shown on screen and not spoken.

#### 3.1.2 Word boundary events (`onboundary`)
- `SpeechSynthesisUtterance.onboundary` fires with `event.name === 'word'` and `event.charIndex` ([W3C Web Speech API Specification](https://wicg.github.io/speech-api/#utterance-events), checked 2026-10-31).
- Speaking sentence by sentence (`sentences(text)` in `speak.ts`) sets `onstart = () => onWord(part.at)` at the start of each sentence and refines the offset via `onboundary` when the voice emits word boundaries.

#### 3.1.3 Browser autoplay and user activation
- Browsers restrict audio output before user interaction ([MDN Autoplay guide](https://developer.mozilla.org/en-US/docs/Web/Media/Autoplay_guide), checked 2026-10-31; [Chrome Autoplay Policy](https://developer.chrome.com/blog/autoplay/), checked 2026-10-31).
- Checking `navigator.userActivation.hasBeenActive` (`maySpeak()` in `apps/web/src/voice/VoiceHome.tsx`) detects whether the page may speak or should prompt *"Tap the light once so Sakha can speak."*

#### 3.1.4 Voice availability across operating systems for `ne`, `hi`, `en-IN`
Observed by Antigravity on Linux Chrome and Android 13 (`Oppo CPH2285`), 2026-10-31:
- **Android (`Google TTS`)**: Local voices end with `-local` (e.g., `en-in-x-end-local`, `hi-in-x-hid-local`, `ne-np-x-nep-local`), while network voices end with `-network`.
- **Linux desktop (Chrome)**: Typically has no local Devanagari voice installed unless `speech-dispatcher` is configured with local voices; task A18 adds a local server voice for screens without a device voice.

### 3.2 Mobile `expo-speech` on Android

Expo's `expo-speech` 57.0.3 ([Expo Documentation, Speech](https://docs.expo.dev/versions/latest/sdk/speech/), checked 2026-10-31) wraps Android's `android.speech.tts.TextToSpeech` ([Android Developers, TextToSpeech](https://developer.android.com/reference/android/speech/tts/TextToSpeech), checked 2026-10-31).
- **Voice querying and device-only filtering**: `Speech.getAvailableVoicesAsync()` returns installed voices with `identifier`, `name`, `language`, and `quality`. Filtering out identifiers containing `network` (`pickDeviceVoice` in `apps/mobile/src/voice/speak.ts`) guarantees that only on-device voices speak replies.
- **Word boundary support via `onRangeStart` / `onBoundary`**:
  - Android's `UtteranceProgressListener.onRangeStart(String utteranceId, int start, int end, int frame)` (added in API level 26) reports the character range `[start, end)` of each word about to be spoken ([Android Developers, UtteranceProgressListener](https://developer.android.com/reference/android/speech/tts/UtteranceProgressListener#onRangeStart(java.lang.String,%20int,%20int,%20int)), checked 2026-10-31).
  - `expo-speech` 57.0.3 implements `onRangeStart` in `SpeechModule.kt` (lines 160-167), sending `speakingWillSayNextStringEvent` with `charIndex: start` and `charLength: end - start`, and exposes it in TypeScript as `onBoundary?: NativeBoundaryEventCallback` (`build/Speech.types.d.ts` line 64).
  - Speaking sentence by sentence on Android (`apps/mobile/src/voice/speak.ts`) lights the individual word from `onBoundary` when the voice sends it, and lights the whole sentence from `onStart` when a voice does not emit `onRangeStart`.

---

## 4. Microphone capture, permissions, VAD, and 60 FPS performance

### 4.1 Permissions and tap-less listening

- On Web, `navigator.permissions.query({ name: 'microphone' })` ([W3C Permissions API](https://www.w3.org/TR/permissions/), checked 2026-10-31) reports whether `state === 'granted'`, allowing the voice home to start listening immediately on arrival when already permitted.
- On Android, `ExpoAudio.getRecordingPermissionsAsync()` checks whether `RECORD_AUDIO` is already granted without showing a system dialog; if not yet granted, `VoiceHome` shows a clear explanation card before calling `requestRecordingPermissionsAsync()`.

### 4.2 End of speech by level and hangover duration

- **Silence hangover (`SILENCE_MS = 1200` ms)**: Ending a clip 1.2 seconds after speech drops below the silence threshold accommodates natural pauses between clauses in English and Nepali without cutting the speaker off early.
- **No-speech timeout (`NO_SPEECH_MS = 8000` ms)**: If no speech is heard within 8 seconds, recording stops and the clip is dropped locally without calling `/v1/voice` or `/v1/voice/words`.
- **Maximum clip length (`LONGEST_MS = 55_000` ms)**: Stops cleanly at 55 seconds, below the API's 60-second limit.

### 4.3 60 FPS audio level metering without React re-renders

- **Web**: Writing the normalized input level directly to a CSS custom property (`--level`) on the flame element via `requestAnimationFrame` avoids React state updates on every audio frame.
- **Android (React Native)**: Driving the flame's `scaleX`, `scaleY`, and `opacity` through `Animated.Value` with `useNativeDriver: true` updates the view's native RenderNode without re-rendering the React tree during recording.

---

## 5. Typography: Latin and Devanagari in harmony

Devanagari combines a hanging headline (*Shirorekha*), vowel signs (matras) above the headline and below the baseline, and stacked consonant conjuncts ([W3C Devanagari Layout Requirements](https://www.w3.org/TR/deva-lreq/), checked 2026-10-31; [Ek Type](https://ektype.in/), checked 2026-10-31).

### 5.1 Devanagari vertical metrics

- Section 8.4 of the W3C Devanagari Layout Requirements ([W3C Devanagari Layout Requirements, Line height](https://www.w3.org/TR/deva-lreq/#h-line_height), checked 2026-10-31) notes that Devanagari vertical metrics differ fundamentally from Latin because stacked conjuncts and above/below vowel marks need more vertical clearance than Latin ascenders and descenders, while leaving specific CSS ratios open.
- Observed by Antigravity on Linux Chrome and Android 13 (`Oppo CPH2285`) on 2026-10-31: at 26 px font size, giving Devanagari replies a line height of **1.6** (`42 px`) with `4 px` vertical padding prevents upper matras (`ै`, `ौ`, `ं`) and lower matras (`ु`, `ू`, `ृ`) from touching across wrapped lines.

### 5.2 Font candidates and SIL Open Font License (OFL 1.1)

- **Mukta** ([Google Fonts, Mukta](https://fonts.google.com/specimen/Mukta), checked 2026-10-31): Humanist sans-serif by Ek Type supporting Devanagari and Latin under SIL OFL 1.1.
- **Martel** ([Google Fonts, Martel](https://fonts.google.com/specimen/Martel), checked 2026-10-31): Editorial serif by Dan Reynolds supporting Devanagari and Latin under SIL OFL 1.1.
- **Noto Sans Devanagari** ([Google Fonts, Noto Sans Devanagari](https://fonts.google.com/specimen/Noto+Sans+Devanagari), checked 2026-10-31): Pre-installed on Android under SIL OFL 1.1.
- **Hind** ([Google Fonts, Hind](https://fonts.google.com/specimen/Hind), checked 2026-10-31): UI sans-serif by Indian Type Foundry under SIL OFL 1.1.
- **License status**: The SIL Open Font License 1.1 ([SIL International, OFL 1.1](https://openfontlicense.org/open-font-license-official-text/), checked 2026-10-31) allows bundling and commercial distribution alongside software, and is tracked for founder confirmation in Q-67 ([docs/plan/open-questions.md](../plan/open-questions.md)) for [ADR 0014](../adr/0014-dependency-license-policy.md). Until Q-67 is answered, the apps use system and pre-installed Noto Devanagari fonts.

---

## 6. Recommendations for the voice home (most important first)

1. **Sentence-by-sentence TTS with `onBoundary` word lighting and whole-sentence fallback**: Speak replies sentence by sentence on both web and Android (`expo-speech` 57.0.3 exposes `onRangeStart` as `onBoundary`), lighting each word as `onBoundary` fires and lighting the whole sentence when a voice does not send word boundaries.
2. **Zero-re-render audio level updates**: Drive the flame's listening height via a CSS custom property (`--level`) on web and `Animated.Value` (`useNativeDriver: true`) on Android so audio metering never re-renders React components.
3. **Shorter confirmation delay for tapped choices (`240 ms` vs `800 ms`)**: Keep the 800 ms (`CHOICE_SHOWN_MS`) highlight window when a choice is spoken or typed so the user can see what was matched, and use 240 ms (`CHOICE_TAPPED_MS`) when a choice card is tapped directly.
4. **Line height 1.6 with vertical padding for Devanagari replies**: Apply `line-height: 1.6` and `4 px` vertical padding when a reply contains Devanagari characters so upper and lower matras have room across wrapped lines.
5. **Accessible live regions and reduced motion**: Announce state changes via `role="status"` / `accessibilityLiveRegion="polite"` and disable flame motion when `prefers-reduced-motion` or system reduced motion is enabled.

---

## 7. Sources and verification dates

- [Google Gemini Apps Help, Talk naturally with Gemini Live](https://support.google.com/gemini/answer/15274899), checked 2026-10-31.
- [OpenAI, GPT-4o System Card (arXiv:2410.21276)](https://arxiv.org/abs/2410.21276), checked 2026-10-31.
- [Android Developers, VoiceInteractionSession](https://developer.android.com/reference/android/service/voice/VoiceInteractionSession), checked 2026-10-31.
- [Android Developers, TextToSpeech](https://developer.android.com/reference/android/speech/tts/TextToSpeech), checked 2026-10-31.
- [Android Developers, UtteranceProgressListener.onRangeStart](https://developer.android.com/reference/android/speech/tts/UtteranceProgressListener#onRangeStart(java.lang.String,%20int,%20int,%20int)), checked 2026-10-31.
- [Apple Developer, Designing for Siri](https://developer.apple.com/design/human-interface-guidelines/siri), checked 2026-10-31.
- [Apple Support, Use Siri on iPhone](https://support.apple.com/guide/iphone/siri-iph83aad8922/ios), checked 2026-10-31.
- [Inflection AI](https://inflection.ai/), checked 2026-10-31.
- [George A. Miller, 1956, The Magical Number Seven, Plus or Minus Two](https://psychclassics.yorku.ca/Miller/), checked 2026-10-31.
- [Nelson Cowan, 2001, The magical number 4 in short-term memory (PubMed 11515286)](https://pubmed.ncbi.nlm.nih.gov/11515286/), checked 2026-10-31.
- [W3C WCAG 2.2 Guidelines](https://www.w3.org/TR/WCAG22/), checked 2026-10-31.
- [W3C WAI-ARIA 1.2 Specification](https://www.w3.org/TR/wai-aria-1.2/), checked 2026-10-31.
- [W3C Web Speech API Specification](https://wicg.github.io/speech-api/), checked 2026-10-31.
- [W3C Permissions API Specification](https://www.w3.org/TR/permissions/), checked 2026-10-31.
- [W3C Devanagari Layout Requirements](https://www.w3.org/TR/deva-lreq/), checked 2026-10-31.
- [MDN, prefers-reduced-motion](https://developer.mozilla.org/en-US/docs/Web/CSS/@media/prefers-reduced-motion), checked 2026-10-31.
- [MDN, Autoplay guide for media and Web Audio APIs](https://developer.mozilla.org/en-US/docs/Web/Media/Autoplay_guide), checked 2026-10-31.
- [Chrome Developers, Autoplay Policy in Chrome](https://developer.chrome.com/blog/autoplay/), checked 2026-10-31.
- [Expo Documentation, Speech](https://docs.expo.dev/versions/latest/sdk/speech/), checked 2026-10-31.
- [Ek Type](https://ektype.in/), checked 2026-10-31.
- [Google Fonts, Mukta Specimen](https://fonts.google.com/specimen/Mukta), checked 2026-10-31.
- [Google Fonts, Martel Specimen](https://fonts.google.com/specimen/Martel), checked 2026-10-31.
- [Google Fonts, Noto Sans Devanagari](https://fonts.google.com/specimen/Noto+Sans+Devanagari), checked 2026-10-31.
- [Google Fonts, Hind Specimen](https://fonts.google.com/specimen/Hind), checked 2026-10-31.
- [SIL International, Open Font License 1.1](https://openfontlicense.org/open-font-license-official-text/), checked 2026-10-31.
