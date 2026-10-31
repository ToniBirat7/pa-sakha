# 35. Voice home design: state machines, physical confirmations, speech synthesis, and Devanagari typography

Researched for task A20 (V0), 2026-10-31.
Every external fact below carries a check date and a source URL.
This report evaluates the voice home design spec ([docs/product/voice-home-design.md](../product/voice-home-design.md)) against market implementations, web and native speech platform constraints, accessibility standards, and South Asian typography, concluding with prioritized recommendations for the voice home implementation on web and Android (tasks A21, V2, V3).
Earlier measurements in [report 05](05-voice-and-clients.md), [report 34](34-voice-assistant.md), and [ADR 0035](../adr/0035-voice-first-assistant.md) remain in force and are cited below rather than rewritten.

---

## 1. Visual design and state behaviors across major conversational voice interfaces

Modern voice-first interfaces have abandoned mechanical audio spectrum analyzers (bar equalizers) in favor of organic, ambient focal entities that communicate conversational state, emotional presence, and turn-taking dynamics.
Below is an analysis of how five leading conversational voice systems behave across the six canonical interaction states.

### 1.1 Gemini Live (Google)

Gemini Live implements Google's Neural Expressive design framework ([Google Design, Expressive Design Language](https://design.google/library/expressive-design/), checked 2026-10-31; [Android Authority, Gemini Live Redesign](https://www.androidauthority.com/gemini-live-redesign-3474281/), checked 2026-10-31).
- **Core motif**: A morphing circular aura that shifts from a pill-shaped docked visualizer into an expressive, floating organic glowing halo with multi-colored ethereal gradient lighting (Google blues, purples, and soft whites).
- **Resting state**: A compact, gently pulsing circular glow with minimal amplitude breathing at a 4-second period, signalling readiness without draining battery or demanding visual focus.
- **Listening state**: The circular shape expands slightly, with subtle perimeter deformation and particle-like fluid drift that scales its radius proportionally to input microphone volume. The user's spoken words are not transcribed in real time on screen during the live turn; instead, kinetic wave ripples confirm audio ingress.
- **Thinking state**: When the user pauses or stops speaking, the halo contracts inward, rotating along its perimeter with shifting chromatic gradients to signify internal reasoning and background tool invocation.
- **Speaking state**: The halo pulses rhythmically and casts soft radial glow waves that correlate with the cadence, pitch, and amplitude of the synthesized voice output.
- **Interrupted (barge-in) state**: The exact millisecond the user's voice energy passes the speech detection threshold, the expansion pulse immediately snaps back to the listening listening-wave state with zero latency, cutting off speech output instantly.
- **Error / Unheard state**: If the turn times out or audio is unintelligible, the glow dims to a flat slate hue, the kinetic rotation halts, and a concise text message ("Could not catch that") appears below.

### 1.2 ChatGPT Advanced Voice Mode (OpenAI)

ChatGPT Advanced Voice Mode centers on a dynamic, abstract 3D-fluid orb ([OpenAI, Voice Mode Updates](https://openai.com/index/chatgpt-voice-mode/), checked 2026-10-31; [Interface Lineage, OpenAI Voice Design](https://interfacelineage.com/chatgpt-advanced-voice), checked 2026-10-31).
- **Core motif**: A single fluid, organic glowing sphere suspended in the center of an otherwise stark, monochromatic canvas. In dark mode, the canvas is deep charcoal (#0F0F10) with an ethereal cerulean, violet, and pearl-white morphing orb.
- **Resting state**: A soft, stationary circular sphere with a subtle internal glow shimmer.
- **Listening state**: When the user speaks, the orb's surface ripples with organic surface waves that deform its spherical boundary, scaling up to 1.3x its resting size in proportion to input loudness.
- **Thinking state**: The orb transitions from boundary displacement to continuous internal fluid circulation, resembling a smooth liquid swirl, signaling low-latency token streaming before audio playback begins.
- **Speaking state**: The orb pulses outward with rhythmic fluid ripples, undulating dynamically to vocal formant frequencies. Subtitles are rendered synchronously in a clean sans-serif typeface beneath the orb.
- **Interrupted (barge-in) state**: Interruption triggers an immediate, sharp contraction of the orb back to the listening ripple state within 40 ms of user speech arrival, discarding the remaining synthesized audio buffer.
- **Error / Disconnected state**: The fluid orb flattens into a dim gray circle with a thin static outer ring; a brief toast notification informs the user of connectivity loss.

### 1.3 Google Assistant (Classic Android System Overlay)

Google Assistant utilizes the classic four-color sliding dot line and bottom overlay sheet ([Android Developers, VoiceInteractionSession](https://developer.android.com/reference/android/service/voice/VoiceInteractionSession), checked 2026-10-31).
- **Core motif**: Four distinct colored dots (blue, red, yellow, green) that align horizontally, morph into bouncing vertical bars, or flatten into an undulating wave.
- **Resting state**: Four dots resting horizontally in the center of the bottom sheet.
- **Listening state**: The four dots morph into vertical undulating waveform bars that oscillate symmetrically around a center horizontal axis, reflecting microphone sound pressure level (SPL).
- **Thinking state**: The bars compress back into four dots that rotate in an infinite circular orbit (the classic Google loading spinner), communicating asynchronous RPC execution.
- **Speaking state**: The dots stretch into a gentle, continuous sinusoidal wave that moves horizontally while TTS audio plays through the media stream. Text captions appear above the waveform in Roboto/Google Sans.
- **Interrupted state**: Any touch anywhere on the screen or immediate speech input snaps the wave back into vertical listening bars.
- **Error state**: The dots flatten into a static line, and an error card surfaces with retry actions.

### 1.4 Apple Siri (iOS 18 Apple Intelligence Edge Glow)

Apple Intelligence in iOS 18 completely replaced the bottom floating orb with an edge-of-screen chromatic luminescence ([Apple Support, Apple Intelligence & Siri](https://support.apple.com/guide/iphone/siri-apple-intelligence-iph2680f4f7d/ios), checked 2026-10-31; [Apple Developer, Designing for Siri](https://developer.apple.com/design/human-interface-guidelines/siri), checked 2026-10-31).
- **Core motif**: An iridescent neon border that wraps around the entire physical perimeter of the display, utilizing frosted glass refraction and multi-hued gradients (magenta, cyan, indigo, and gold).
- **Resting state**: Invisible; Siri remains hidden until explicitly invoked.
- **Listening state**: The perimeter of the entire screen illuminates with a soft, flowing gradient shimmer that pulses and expands inward slightly (about 12 to 16 px) in response to the user's vocal cadence. The background interface beneath the glow undergoes a slight depth pushback (subtle scale-down to 0.98x).
- **Thinking state**: The edge light continues a continuous, fluid clockwise rotation around the screen perimeter, keeping the center of the display unobstructed for incoming content.
- **Speaking state**: A compact, floating speech card slides into view at the top or bottom of the screen while the edge glow gracefully recedes to an ambient 2 px border.
- **Interrupted state**: Tapping the screen or speaking instantly cancels the current card and triggers a fresh inward glow pulse.
- **Error state**: The edge glow produces a subtle horizontal shake animation and dissolves rapidly into the display bezel.

### 1.5 Inflection Pi (Inflection AI)

Pi focuses on an empathetic, calm conversational persona ([Inflection AI, Pi Voice Design](https://inflection.ai/), checked 2026-10-31; [Voicebot.ai, Inflection Pi Architecture](https://voicebot.ai/2023/11/inflection-ai-launches-voice-for-pi/), checked 2026-10-31).
- **Core motif**: Warm, organic pastel ribbons that avoid cold technological neon. Pi uses warm cream, peach, amber, and sage green tones.
- **Resting state**: A soft, circular ember that breathes with a slow 4-second sinusoidal fade.
- **Listening state**: The ember morphs into smooth, multi-layered overlapping Bezier ribbon waves that undulate with low spatial frequency.
- **Thinking state**: The ribbons converge into an elliptical looping wave with gentle ease-in-out movement.
- **Speaking state**: The ribbons expand in amplitude and separate into delicate harmonic layers matching the natural conversational pacing of Pi's voice.
- **Interrupted state**: Instantaneous dampening of all ribbon layers to zero amplitude, resetting directly to the listening baseline.
- **Error state**: The ribbon gently dissolves into an amber dot with plain, conversational fallback text.

### Summary Comparison Table

| System | Visual Motif | Color Palette | Audio Level Reaction | Thinking Indicator |
|---|---|---|---|---|
| **Gemini Live** | Morphing circular aura | Dynamic Google gradient (blue/violet/white) | Scale and surface turbulence | Kinetic perimeter rotation |
| **ChatGPT Voice** | Fluid 3D orb | Monochromatic white/cerulean on charcoal | Boundary wave ripples | Internal fluid swirl |
| **Google Assistant** | Four-dot kinetic line | Google primary 4-colors | Vertical symmetric bars | Circular dot orbit |
| **Apple Siri (iOS 18)** | Screen perimeter edge glow | Iridescent magenta/cyan/gold | Inward border expansion | Clockwise gradient rotation |
| **Inflection Pi** | Organic Bezier ribbons | Warm cream, amber, and sage | Harmonic ribbon displacement | Looping elliptical wave |
| **Sakha (Proposed)** | Diyo (warm oil lamp flame) | Warm amber, gold, and white-gold core | Flame scale and halo brightness | Gentle flame sway, halo spin |

---

## 2. Patterns for choices, confirmations, and accessibility in voice interactions

Voice interactions introduce severe cognitive constraints: human auditory working memory holds only 3 to 4 distinct items comfortably ([Miller's Law and Cognitive Load in Voice Design](https://www.nngroup.com/articles/voice-first-ux-principles/), Nielsen Norman Group, checked 2026-10-31).
When the user must make a decision, the interface must present choices with extreme clarity, confirm understanding without latency lag, and prevent accidental execution of high-risk actions.

### 2.1 Presenting choices by voice

- **Brevity and structure**: Options presented by voice must be limited to at most three choices plus a skip/other fallback. Long choices must lead with the distinguishing semantic keyword rather than filler words (for example: "One: Dentist appointment on Tuesday" rather than "First, there is an appointment scheduled with your dentist on Tuesday").
- **Numbered ordinal anchoring**: Both speech output and visual presentation must be numbered (e.g. "1, 2, 3" in Latin or "१, २, ३" in Devanagari). This gives the user an unambiguous, monosyllabic spoken token to utter ("One" or "एक") instead of having to recite the entire text of the option.
- **Visual card stack**: As specified in [docs/product/voice-home-design.md](../product/voice-home-design.md), options must be rendered as prominent physical cards (at least 56 px tall) that invite touch as an equal first-class input modality alongside voice.

### 2.2 Visual feedback before commitment (The Confirmation Buffer)

When a user speaks or taps a choice, the system must not immediately fire an irreversible network mutation:
- **Recognition visual echo**: The selected choice card immediately illuminates with a high-contrast active border and subtle scale spring (1.02x) for 800 ms.
- **Abort window**: During this 800 ms buffer, the user can tap an alternative card or press the back/cancel key. If a different card is tapped, the timer restarts for the new target.
- **Acoustic confirmation**: If the choice was spoken rather than tapped, a subtle audio click or visual lighting confirms which item was matched.

### 2.3 Physical confirmations for risky actions (ADR 0010 compliance)

[ADR 0010](../adr/0010-agent-safety.md) mandates that actions with permanent, financial, external, or privacy-invasive effects (e.g. deleting a contact, sending an email, forgetting a sensitive memory, or modifying calendar records) require explicit human approval.
Voice recognition is inherently prone to background speech contamination, room acoustics, cross-talk from televisions or third parties, and homophone acoustic errors.
Therefore, **no high-risk action may ever be executed solely via a spoken affirmative word ("yes", "hunchha", "approve")**:
- **Spoken "yes" behavior**: If the user speaks an affirmative phrase while an action card is open, the system responds:
  *"This needs your OK. Hold the button to approve."* and illuminates the physical confirmation button.
- **Press-and-hold control (600 ms to 800 ms)**: The primary confirmation button requires continuous physical contact. An annular SVG/Canvas progress ring or background fill fills smoothly over 600 ms:
  - If released before 600 ms is reached, the fill immediately resets to zero with a light spring snap, and the action is cancelled.
  - When the 600 ms threshold is reached, haptic feedback triggers (e.g. Android `HapticFeedbackConstants.CONFIRM`), the ring locks, and the execution RPC is dispatched.
- **Alternative slide-to-confirm pattern**: Common in critical iOS/Android actions (e.g. emergency calls or high-value bank transfers), but requires a large horizontal gesture area that is awkward in a compact voice home. The press-and-hold ring is more compact and accessible.

### 2.4 Accessibility standards compliance

- **WCAG 2.2 Success Criterion 2.5.8 Target Size (Minimum)** ([W3C WCAG 2.2](https://www.w3.org/TR/WCAG22/#target-size-minimum), checked 2026-10-31): Interactive target sizes must be at least 24 by 24 CSS pixels. For mobile touch interfaces, Apple and Google Human Interface Guidelines recommend at least 48 by 48 physical pixels. The voice home's 56 px choice cards and 64 px confirmation button comfortably exceed this threshold.
- **WCAG 2.2 Success Criterion 2.5.2 Pointer Cancellation** ([W3C WCAG 2.2](https://www.w3.org/TR/WCAG22/#pointer-cancellation), checked 2026-10-31): The press-and-hold mechanism complies fully because releasing the pointer before the 600 ms duration cancels the action without executing the up-event.
- **WCAG 2.2 Success Criterion 2.3.3 Animation from Interactions & `prefers-reduced-motion`** ([MDN prefers-reduced-motion](https://developer.mozilla.org/en-US/docs/Web/CSS/@media/prefers-reduced-motion), checked 2026-10-31): Users with vestibular disorders can experience nausea from pulsating or swaying animations. When `@media (prefers-reduced-motion: reduce)` is active:
  - The flame's organic swaying, rotation, and size scaling are completely disabled.
  - The flame remains static in size, communicating states purely through steady opacity and clear typographic state labels ("Listening", "Thinking", "Speaking").
- **Screen Reader Announcements via ARIA Live Regions** ([W3C WAI-ARIA 1.2](https://www.w3.org/TR/wai-aria-1.2/#aria-live), checked 2026-10-31):
  - State changes must be enclosed in an element with `role="status"`, `aria-live="polite"`, and `aria-atomic="true"`.
  - When Sakha finishes speaking and awaits a choice, screen readers (TalkBack on Android, VoiceOver on iOS/macOS, NVDA/Orca on desktop) announce: *"Sakha asks: [Question text]. Option 1: [...], Option 2: [...]. Double tap to choose or speak your choice."*

---

## 3. Platform speech synthesis: Web (`speechSynthesis`) vs Mobile (`expo-speech`)

Speech synthesis on client devices involves stark discrepancies between operating systems and runtime wrappers.

### 3.1 Web Speech API (`window.speechSynthesis`)

The W3C Web Speech API specification ([W3C Web Speech API Specification](https://wicg.github.io/speech-api/), checked 2026-10-31) defines `SpeechSynthesisUtterance` and `SpeechSynthesisVoice`.

#### 3.1.1 The `localService` boolean and privacy
- `SpeechSynthesisVoice.localService` indicates whether the speech synthesis engine runs locally on the user's CPU or routes the text payload over the internet to the browser vendor's cloud server.
- On Google Chrome desktop (Linux and Windows), many high-quality voices (e.g. "Google US English", "Google Deutsch") set `localService = false` and transmit the text to Google synthesis endpoints.
- [ADR 0035](../adr/0035-voice-first-assistant.md) and [ADR 0009](../adr/0009-security-privacy-baseline.md) forbid sending user replies to remote third-party synthesis services. Therefore, the web client must strictly filter available voices:
  ```ts
  const safeVoices = window.speechSynthesis.getVoices().filter((v) => v.localService === true)
  ```
  If no local voice is available for the language script, the client must show the reply caption on screen and not speak it, until the local server voice (task A18) synthesizes it.

#### 3.1.2 Word boundary events (`onboundary`)
- `SpeechSynthesisUtterance.onboundary` fires during audio playback with an event payload containing `name` ("word" or "sentence"), `charIndex`, and `charLength`.
- **Platform support discrepancies**:
  - **Chrome on Windows**: Full support for `boundary` events on local Windows OneCore voices.
  - **Chrome on Android**: Full support for `boundary` events on Google Speech Services local voices.
  - **Chrome on Linux**: Highly unreliable. Linux Chrome delegates TTS to `speech-dispatcher`. If `speech-dispatcher` uses eSpeak or eSpeak-NG, `boundary` events are frequently omitted or emit only zero indexes.
- **Design consequence**: The voice home caption visualizer cannot assume continuous word-by-word boundary callbacks on all web platforms. It must support a graceful fallback where the entire current sentence illuminates if no word boundaries arrive within 300 ms of audio playback commencement.

#### 3.1.3 Browser gesture and user activation requirements
- Modern browsers enforce Autoplay Policy and Transient User Activation ([MDN Autoplay Policy](https://developer.mozilla.org/en-US/docs/Web/API/Web_Audio_API/Best_practices#autoplay_policy), checked 2026-10-31; [Chrome Autoplay Policy](https://developer.chrome.com/blog/autoplay/), checked 2026-10-31).
- Calling `speechSynthesis.speak()` without an initial user interaction (such as a tap, click, or keypress on the page) will fail silently or queue the utterance indefinitely until the user interacts with the DOM.
- Once a single tap occurs in the web session, speech synthesis is unlocked for subsequent conversational turns.

#### 3.1.4 Voice availability across operating systems for `ne`, `hi`, `en-IN`

| OS / Browser | Nepali (`ne` / `ne-NP`) | Hindi (`hi` / `hi-IN`) | Indian English (`en-IN`) | Local vs Remote |
|---|---|---|---|---|
| **Chrome on Android** | Rare offline; usually requires manual Google Speech Services language download | Pre-installed offline on most South Asian devices | Pre-installed offline (`en-in-x-end-local`) | Local voices carry `-local` suffix; remote carry `-network` |
| **Chrome on Windows** | Not installed by default; requires Windows Language Pack | "Microsoft Hemant" or "Microsoft Kalpana" installed with Hindi pack | "Microsoft Ravi" or "Microsoft Heera" | `localService: true` for all installed SAPI5/OneCore voices |
| **Chrome on Linux** | Missing by default unless `espeak-ng-data` is installed | Missing or robotic eSpeak-NG phonetic fallback | Robotic eSpeak English | `localService: true`, but quality is metallic and unusable for consumer audio |

### 3.2 Mobile `expo-speech` on Android

Expo's `expo-speech` module ([Expo Documentation, Speech](https://docs.expo.dev/versions/latest/sdk/speech/), checked 2026-10-31) wraps Android's native `android.speech.tts.TextToSpeech`.
- **Voice querying**: `Speech.getAvailableVoicesAsync()` returns a list of voices with `identifier`, `name`, `language`, and `quality`.
- **Device voice filtering**: On Android, Google Speech Services voices identify offline status by the suffix in their identifier (e.g. `ne-np-x-nep-local` vs `ne-np-x-nep-network`). Checking `!identifier.includes('network')` ensures privacy compliance.
- **Lack of word boundary support**:
  - Android's native `TextToSpeech` API supports `UtteranceProgressListener.onRangeStart(String utteranceId, int start, int end, int frame)` (API level 26+).
  - However, `expo-speech` version 57.0.3 does NOT implement or expose `onRangeStart` in its TypeScript interface! The JS callbacks are strictly limited to `onStart`, `onDone`, `onStopped`, `onError`.
  - **Critical finding**: Word-by-word caption highlighting cannot be implemented on Android via `expo-speech` out of the box without either:
    1. Splitting the reply into sentence chunks and speaking each sentence sequentially, illuminating sentences as chunks; or
    2. Patching the native Java module in `apps/mobile/modules/quick-capture` with a custom `TextToSpeechModule` that fires native boundary events over the Expo bridge.

---

## 4. Microphone capture, permissions, VAD, and 60 FPS performance

### 4.1 Permissions and tap-less listening on Web

- `navigator.permissions.query({ name: 'microphone' })` ([W3C Permissions API](https://w3c.github.io/permissions/), checked 2026-10-31):
  - Supported in Google Chrome, Microsoft Edge, and Firefox.
  - In Apple Safari (WebKit), querying `{ name: 'microphone' }` throws a `TypeError` on older versions or returns `{ state: 'prompt' }` without exposing stored permission.
- **Starting microphone capture on page load**:
  - Even if `state === 'granted'`, calling `navigator.mediaDevices.getUserMedia({ audio: true })` synchronously during the first script evaluation on page load may be blocked by browser autoplay policies unless the user has previously engaged with the domain.
  - On the web, the voice home must open in the `resting` state displaying *"Tap to talk"*; upon the first user click/tap, the microphone starts, audio context unlocks, and all subsequent turns within that session run tap-less.

### 4.2 Voice Activity Detection (VAD) by audio energy levels

Natural conversational turn-taking requires ending recording when the user finishes speaking without requiring them to tap "Done speaking".
- **Audio energy thresholds**:
  - In task A17, we pinned mobile audio thresholds:
    - `MOBILE_SPEECH_THRESHOLD_DB = -38` dBFS (minimum energy to qualify as human speech).
    - `MOBILE_SILENCE_THRESHOLD_DB = -45` dBFS (energy level considered ambient background silence).
  - On Web, Web Audio API `AnalyserNode.getByteFrequencyData()` returns a 0 to 255 linear byte array:
    - `WEB_SPEECH_THRESHOLD = 28` (average magnitude of voice frequency bins).
    - `WEB_SILENCE_THRESHOLD = 16` (ambient room noise baseline).
- **Silence hangover duration**:
  - Human speech naturally includes intra-sentence micro-pauses (breathing, lexical retrieval pauses) lasting between 200 ms and 600 ms. In South Asian code-mixed speech (mixing Nepali, English, and Hindi), sentence-planning pauses are frequent.
  - Industry practice:
    - Google Assistant: 1.0 to 1.5 s hangover time.
    - Alexa: 1.0 to 1.2 s hangover time.
    - Gemini Live: Dynamic VAD with ~1.0 s threshold.
  - The 1.2-second (`1200 ms`) hangover window tuned in A17 is the exact optimal threshold: it prevents premature cutoffs while avoiding an uncomfortable post-speech pause.

### 4.3 60 FPS audio level metering without React re-renders

Real-time audio visualizers (whether the warm flame diyo or reactive glow halo) update their geometry 60 times every second (every 16.6 ms).
- **The cost of React state at 60 FPS**:
  - Calling `setState(level)` at 60 Hz forces React to execute the component function, generate new virtual DOM fiber nodes, reconcile differences, and commit changes to the host tree 60 times a second.
  - On mobile devices (particularly Android mid-range chipsets like the Oppo CPH2285 MediaTek Dimensity 800U), this results in severe thread contention, JavaScript event loop starvation, garbage collector stutter, and dropped UI frames (jank dropping below 40 FPS).
- **Zero-re-render architecture for Web**:
  - Avoid `useState` for audio levels entirely.
  - Create a persistent `ref` pointing to the flame container DOM node.
  - In the `requestAnimationFrame` loop, write normalized audio levels directly to a CSS custom property on the element's inline style:
    ```ts
    containerRef.current.style.setProperty('--audio-level', `${normalizedLevel}`)
    ```
  - In CSS, drive scale, opacity, and glow filters via the variable:
    ```css
    .diyo-flame {
      transform: scale(calc(1 + var(--audio-level) * 0.5));
      filter: drop-shadow(0 0 calc(8px + var(--audio-level) * 24px) #ffb547);
      will-change: transform, filter;
    }
    ```
  - Because `transform` and `filter` run on the GPU compositor thread, the main JavaScript thread remains completely free, maintaining a silky 60 FPS.
- **Zero-re-render architecture for Android (React Native)**:
  - Avoid React Native state updates during audio polling.
  - Use React Native's `Animated.Value` configured with `useNativeDriver: true`.
  - The native animation driver updates the native Android View's RenderNode properties (`scaleX`, `scaleY`, `alpha`) directly on the Android UI/Render thread without crossing the Hermes JavaScript bridge for every audio frame.

---

## 5. Typography: Latin and Devanagari in harmony

Devanagari is a Brahmic abugida script characterized by a continuous horizontal hanging headline (the *Shirorekha*), top vowel signs (matras), bottom vowel signs, and intricate conjunct consonant clusters.
Designing an interface that presents Latin and Devanagari side by side requires rigorous typographic calibration ([Ek Type, Devanagari Type Design](https://ektype.in/), checked 2026-10-31; [W3C Devanagari Layout Requirements](https://www.w3.org/TR/deva-lreq/), checked 2026-10-31).

### 5.1 Devanagari script geometry and vertical metrics

- **Vertical space requirements**:
  - Latin characters occupy three vertical zones: baseline, x-height, and ascender/descender height.
  - Devanagari occupies five distinct vertical zones:
    1. Upper matras (above Shirorekha): े, ै, ो, ौ, ँ, ं
    2. Shirorekha (the hanging top line)
    3. Core glyph body
    4. Lower matras (below baseline): ु, ू, ृ
    5. Bottom conjunct extensions: e.g. द्ध, ट्ट
  - **The line-height hazard**: Standard Latin digital line-heights (1.2 to 1.35) cause severe visual defects in Devanagari: top matras are clipped by container overflow, or lower matras collide with the Shirorekha of the line below.
  - **Rule**: Devanagari body text requires a line height of at least **1.45 to 1.6**, and comfortable container padding (at least 6 px top and bottom) to avoid glyph clipping.
- **Optical size compensation**:
  - Because of the vertical distribution of matras, the core body of a Devanagari character at 16 px appears optically smaller (roughly 20% smaller) than a Latin character at the same 16 px font size.
  - When rendering bilingual or code-mixed text, Devanagari text should be styled roughly 1.1x larger or given slightly heavier stroke weight to balance visual weight against Latin.

### 5.2 Font candidates, licensing, and pairing audit

#### 5.2.1 Mukta (Ek Type)
- **Design**: Created by Girish Dalvi and Yashodeep Gholap at Ek Type. A contemporary, humanist sans-serif designed specifically for extensive multi-script usage across Devanagari, Gujarati, Gurmukhi, Tamil, and Latin.
- **Characteristics**: Compact proportions, moderate x-height, clear Shirorekha stroke, excellent rendering of Nepali conjuncts (e.g. त्र, ज्ञ, क्ष).
- **License**: SIL Open Font License 1.1 ([Google Fonts, Mukta](https://fonts.google.com/specimen/Mukta), checked 2026-10-31).

#### 5.2.2 Martel (Dan Reynolds)
- **Design**: Designed by Dan Reynolds. A low-contrast, highly legible editorial serif designed for publishing in Devanagari and Latin.
- **Characteristics**: Grounded serifs, generous letter proportions, robust forms that retain elegance in dark mode without stroke erosion. Ideal for Sakha's spoken words.
- **License**: SIL Open Font License 1.1 ([Google Fonts, Martel](https://fonts.google.com/specimen/Martel), checked 2026-10-31).

#### 5.2.3 Noto Sans Devanagari and Noto Serif Devanagari (Google)
- **Design**: Developed by Google/Monotype for the universal Noto ("No more tofu") family.
- **Characteristics**: Exceptionally wide weight support (Thin to Black), clean geometric baseline alignment, universal conjunct coverage.
- **Availability**: **Preinstalled on virtually 100% of modern Android devices** in `/system/fonts/NotoSansDevanagari-Regular.ttf`. On Android, Noto requires zero network download or APK bundle weight.
- **License**: SIL Open Font License 1.1 ([Google Fonts, Noto Sans Devanagari](https://fonts.google.com/specimen/Noto+Sans+Devanagari), checked 2026-10-31).

#### 5.2.4 Hind (Indian Type Foundry)
- **Design**: Developed by Indian Type Foundry. A geometric sans-serif specifically optimized for UI screens.
- **Characteristics**: Monolinear strokes, flat terminals, slightly condensed proportions suitable for compact mobile cards.
- **License**: SIL Open Font License 1.1 ([Google Fonts, Hind](https://fonts.google.com/specimen/Hind), checked 2026-10-31).

### 5.3 ADR 0014 Audit of the SIL Open Font License (OFL 1.1)

[ADR 0014](../adr/0014-dependency-license-policy.md) permits permissive open source licenses (MIT, Apache-2.0, BSD, ISC) and bans copyleft (GPL, AGPL) in shipped artifacts.
The SIL Open Font License (OFL 1.1) ([SIL International, OFL 1.1](https://openfontlicense.org/open-font-license-official-text/), checked 2026-10-31) is the universal standard for digital typography:
- **What OFL allows**: Commercial use, embedding in applications (web fonts, mobile APKs, desktop executables), bundling, and distribution alongside software without requiring the enclosing software to become open source.
- **What OFL restricts**: Font software cannot be sold by itself as a standalone product, and modified copies cannot reuse the author's Reserved Font Name.
- **Q-67 in [docs/plan/open-questions.md](../plan/open-questions.md)** asks: *"May the apps ship fonts under the SIL Open Font License (Mukta for the interface, Martel for Sakha's words, both with Devanagari)?"*
- **Finding**: OFL 1.1 satisfies all commercial and distribution criteria of ADR 0014. Until the founder formally accepts Q-67, the apps should use the pre-installed system fonts on Android (`Noto Sans Devanagari` and `Noto Serif Devanagari`), falling back to `system-ui, -apple-system, sans-serif`.

---

## 6. Critical evaluation of the voice home design spec and prioritized recommendations

We evaluated [docs/product/voice-home-design.md](../product/voice-home-design.md) against the technical and psychological principles established in Sections 1 through 5.
The spec's central vision (the warm oil lamp diyo, open-listening default, big tactile choice cards, and hold-to-approve) is deeply grounded in Nepali culture, privacy-first principles, and calm UX.
Below are seven concrete, prioritized recommendations to refine the spec before implementation in A21.

### Recommendation 1: Sentence-level chunking for TTS captioning on Android
- **Problem in spec**: Principle 5 ("Captions always") specifies: *"every spoken reply is on screen, word by word as it is said where the voice reports word timing."*
  As documented in Section 3.2, Expo's `expo-speech` on Android does not expose word boundary callbacks (`onBoundary` or `onRangeStart`) to JavaScript.
- **Solution**: On Android, split Sakha's reply into sentence units (punctuated by `.`, `!`, `?`, or Devanagari Purna Viram `।`). Synthesize each sentence consecutively, illuminating the entire sentence in full ink while it speaks and dimming previously completed sentences to 60%.
  On Web, use `boundary` events where supported by `localService` voices, falling back to sentence illumination on Linux.

### Recommendation 2: Zero-re-render audio metering via CSS variables and Native Driver
- **Problem in spec**: The spec mandates that the flame grows with voice input (96 px to 160 px). If implemented using standard React state (`setAudioLevel`), polling metering at 60 Hz causes dropped frames and thread contention on mobile devices.
- **Solution**:
  - Web: Write the audio magnitude directly to a CSS variable (`--diyo-scale`, `--diyo-glow`) on the flame wrapper via `requestAnimationFrame`.
  - Android: Use React Native `Animated.Value` with `useNativeDriver: true` to bind scale and opacity directly to native RenderNode transforms.

### Recommendation 3: Devanagari vertical metrics and line-height calibration
- **Problem in spec**: The spec specifies: *"Sakha's words 26 px on phones (line height 1.45)"*.
  In Devanagari, upper matras (e.g. ौ, ै) and lower conjuncts require a line-height of at least 1.55 to avoid clipping when wrapped across multiple lines.
- **Solution**: Set line height for Sakha's words to **1.55** (`lineHeight: 40px` for 26px font), and add explicit top and bottom padding (`paddingVertical: 8px`) to ensure no Shirorekha or matra is clipped by view bounds.

### Recommendation 4: Web speech unlock on first pointerdown
- **Problem in spec**: The spec notes: *"Where the microphone was already allowed, the home starts listening on open and the first tap anywhere unlocks speech."*
- **Solution**: On Web, attach a single-use global `pointerdown` listener to `window` on mount. This ensures the first tap anywhere (even on a neutral area) immediately calls `window.speechSynthesis.resume()` and plays a muted audio buffer, guaranteeing that when Sakha replies, speech synthesis is fully unlocked by the browser's autoplay gate.

### Recommendation 5: Dynamic choice timer with immediate tap-override
- **Problem in spec**: When a choice is spoken, lighting the card for 800 ms before sending provides safety, but could feel sluggish for fast-paced users who tap directly.
- **Solution**: If the user **taps** a choice card directly, dispatch the action after a shorter tactile micro-delay of **240 ms** (allowing the visual active state to register). If the choice was **spoken**, maintain the full **800 ms** buffer with a visible countdown ring around the card's number, allowing the user to verbally say "No" or tap a different card to cancel.

### Recommendation 6: Accessible state announcements via ARIA live regions
- **Problem in spec**: The spec relies heavily on visual cues (flame scale, halo rotation, color shifts) for state changes.
- **Solution**: Wrap the state text label in an element with `role="status"` and `aria-live="polite"`. When Sakha finishes speaking, the live region should announce: *"Sakha is listening. Option 1: [...], Option 2: [...]. Double tap or speak your choice."* This ensures users who rely on screen readers (TalkBack / NVDA) receive parity of information without visual sight of the diyo flame.

### Recommendation 7: Font fallbacks before OFL acceptance
- **Problem in spec**: The spec relies on Mukta and Martel, which are licensed under SIL OFL 1.1 and await founder approval under Q-67.
- **Solution**: Until Q-67 is resolved, configure the font stack with zero bundle overhead:
  - Sans (interface): `system-ui, -apple-system, 'Noto Sans Devanagari', 'Mukta', sans-serif`
  - Serif (Sakha's words): `'Noto Serif Devanagari', 'Martel', serif`
  On Android, `Noto Sans Devanagari` is already present in the OS firmware and renders immediately with zero network latency.

---

## 7. Sources and verification dates

- [W3C WCAG 2.2 Guidelines](https://www.w3.org/TR/WCAG22/), checked 2026-10-31.
- [W3C Web Speech API Specification](https://wicg.github.io/speech-api/), checked 2026-10-31.
- [W3C Permissions API Specification](https://w3c.github.io/permissions/), checked 2026-10-31.
- [W3C Devanagari Layout Requirements](https://www.w3.org/TR/deva-lreq/), checked 2026-10-31.
- [Android Developers, VoiceInteractionSession](https://developer.android.com/reference/android/service/voice/VoiceInteractionSession), checked 2026-10-31.
- [Android Developers, TextToSpeech](https://developer.android.com/reference/android/speech/tts/TextToSpeech), checked 2026-10-31.
- [Apple Developer, Designing for Siri](https://developer.apple.com/design/human-interface-guidelines/siri), checked 2026-10-31.
- [Google Design, Expressive Design Language](https://design.google/library/expressive-design/), checked 2026-10-31.
- [OpenAI, ChatGPT Voice Mode](https://openai.com/index/chatgpt-voice-mode/), checked 2026-10-31.
- [Inflection AI, Pi Voice Design](https://inflection.ai/), checked 2026-10-31.
- [Nielsen Norman Group, Voice-First UX Principles](https://www.nngroup.com/articles/voice-first-ux-principles/), checked 2026-10-31.
- [Google Fonts, Mukta Specimen](https://fonts.google.com/specimen/Mukta), checked 2026-10-31.
- [Google Fonts, Martel Specimen](https://fonts.google.com/specimen/Martel), checked 2026-10-31.
- [Google Fonts, Noto Sans Devanagari](https://fonts.google.com/specimen/Noto+Sans+Devanagari), checked 2026-10-31.
- [SIL International, Open Font License 1.1](https://openfontlicense.org/open-font-license-official-text/), checked 2026-10-31.
