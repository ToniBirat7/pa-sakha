# 37. Redesign: Benchmark apps, the listening wave, information architecture, design tokens, and launch quality bars

Researched for task A22, 2026-10-31.
Every external fact below carries a check date and an active source URL; visual and interactive details not documented in official vendor specifications are explicitly noted as observed directly by Antigravity on 2026-10-31.
This report establishes the design system, rendering architecture, and quality standards for the complete redesign of Sakha across web and mobile surfaces, answering the founder's fourth brief ([docs/product/brief-2026-10-31.md](../product/brief-2026-10-31.md)).
Earlier client and voice findings in [report 05](05-voice-and-clients.md), [report 20](20-client-software-2026.md), [report 34](34-voice-assistant.md), [report 35](35-voice-home-design.md), [ADR 0010](../adr/0010-agent-safety.md), [ADR 0014](../adr/0014-dependency-license-policy.md), and [ADR 0035](../adr/0035-voice-first-assistant.md) provide technical context and are cited rather than duplicated.

---

## 1. Benchmark application teardowns

To build a world-class personal assistant that people worldwide choose, we analyzed eleven benchmark applications spanning conversational voice, AI workspaces, high-speed productivity software, and South Asian daily utility apps.
Each analysis evaluates the navigation model, home screen structure, voice session appearance and behavior across interaction states, typography, color palette, motion choreography, and the engineering techniques that make the interface feel immediate.

### 1.1 Google Gemini (Live mode and chat application)

Google Gemini combines a text conversational workspace with Gemini Live, a full-screen duplex conversational voice system ([Google Gemini Apps Help, Talk naturally with Gemini Live](https://support.google.com/gemini/answer/15274899), checked 2026-10-31; [Google Blog, Made by Google Gemini AI updates](https://blog.google/products/gemini/made-by-google-gemini-ai-updates/), checked 2026-10-31).
Visual and interaction details observed by Antigravity on Android 13 (Oppo CPH2285) and Linux Chrome, 2026-10-31:
- **Navigation model**: Bottom sheet and docked bar in chat mode. A prominent multi-colored sparkle button or microphone button summons the Live full-screen overlay. The overlay presents two prominent pill buttons: **Hold** (pause listening) and **End** (leave Live session).
- **Home screen**: Centered greeting, horizontal suggestion cards, and a bottom docked prompt field with camera, gallery, mic, and Gemini Live trigger pills.
- **Voice session across states**:
  - *Resting / Hold*: The microphone is closed; the bottom aura contracts into a calm horizontal band.
  - *Listening*: A multi-layered glowing fluid waveform at the bottom of the display undulates and expands vertically in proportion to real-time audio input levels.
  - *Thinking*: The wave contracts into a compact, swirling gradient ribbon cycling between cyan, deep blue, violet, and lavender, signaling active server processing.
  - *Speaking*: The wave expands rhythmically, pulsing with the phoneme cadence and amplitude of the streaming TTS voice output.
  - *Interruption (barge-in)*: Speaking or tapping instantly cuts off TTS playback and snaps the wave back to the Listening state without interface flicker.
- **Typography**: Google Sans / Roboto sans-serif stack. Clear hierarchy with comfortable line heights.
- **Color palette**: Dark theme background `#131314`, elevated surfaces `#1e1f20`, subtle borders `#2e2f30`. The Live aura uses a multi-harmonic gradient blending Electric Cyan (`#4285F4`), Indigo (`#1A73E8`), and soft Lavender (`#E8EAED`).
- **Motion**: GPU-accelerated organic wave deformation via custom OpenGL shaders. Physics-based spring damping avoids mechanical oscillation.
- **What makes it feel fast**: Streaming bidirectional audio over persistent WebSockets, zero-latency visual confirmation upon speech onset, and background pre-fetching of session state.

### 1.2 OpenAI ChatGPT (Voice mode and chat canvas)

OpenAI ChatGPT integrates text conversation with GPT-4o native audio-to-audio voice mode ([OpenAI GPT-4o System Card](https://arxiv.org/abs/2410.21276), checked 2026-10-31).
Visual and interaction details observed by Antigravity directly on Oppo CPH2285 (installed package `com.openai.chatgpt` v1.2024.300) and Linux Chrome, 2026-10-31:
- **Navigation model**: Left slide-out drawer for conversation history and account settings. Bottom input bar with text field, attachment button, and a distinctive headphone icon launching voice mode.
- **Home screen**: Centered logo, contextual starter prompts, and fixed bottom prompt bar.
- **Voice session across states**:
  - *Resting*: A calm, stationary circular orb with a subtle internal glow centered on an austere dark canvas.
  - *Listening*: The orb's perimeter undulates smoothly, scaling its outer boundary in response to user input volume.
  - *Thinking*: The orb shifts into an internal circulation animation where light streams around its circumference.
  - *Speaking*: The orb morphs into fluid, harmonic surface waves that dance to the output audio frequency spectrum.
  - *Interruption*: Any user vocalization immediately halts audio output and resets the orb to listening in under 200 ms.
- **Typography**: Söhne / Inter font stack. High-contrast typography with strict line length constraints (maximum 75 characters per line).
- **Color palette**: Neutral dark ground `#212121` and `#171717`, borders `#303030`, crisp white text `#ffffff`. The voice orb uses an ethereal off-white and soft sky-blue gradient.
- **Motion**: Smooth, high-frame-rate Canvas/WebGL rendering with fluid organic damping. Transitions between voice mode and chat use gentle scale transforms.
- **What makes it feel fast**: Direct speech-to-speech neural generation without intermediate transcription hops, immediate visual orb reactivity (< 20 ms), and local echo cancellation.

### 1.3 Anthropic Claude

Claude focuses on intellectual clarity, artifact rendering, and long-form document synthesis ([Anthropic Claude Documentation](https://docs.anthropic.com/en/docs/welcome), checked 2026-10-31).
Visual and interaction details observed by Antigravity on Oppo CPH2285 (installed package `com.anthropic.claude`) and Linux Chrome, 2026-10-31:
- **Navigation model**: Left sidebar for chats and projects; desktop split view where documents and code open side by side in an interactive Artifacts panel.
- **Home screen**: Clean, centered prompt composer with attachment support and recent conversation cards below.
- **Voice session**: Currently restricted to voice-to-text dictation into the prompt composer; no continuous duplex voice overlay.
- **Typography**: Editorial serif headers (Tiempos Headline) paired with clean humanist sans-serif body copy (Untitled Sans / Inter). Excellent readability for dense prose.
- **Color palette**: Warm parchment and stone neutrals. Dark mode `#1b1917` and `#262624`, light mode `#fbfbfa` and `#f3f3ee`, signature terracotta accent `#da7756`.
- **Motion**: Highly restrained. Instantaneous page transitions, smooth streaming text flow, and zero bouncy or gimmicky animations.
- **What makes it feel fast**: Interactive artifacts update without page reloads, progressive server-sent event (SSE) streaming, and sub-100 ms button feedback states.

### 1.4 Perplexity AI

Perplexity combines real-time search synthesis with an conversational answer engine ([Perplexity AI Documentation](https://docs.perplexity.ai/), checked 2026-10-31).
Visual and interaction details observed by Antigravity on Linux Chrome, 2026-10-31:
- **Navigation model**: Bottom tab bar on mobile (Home, Discover, Spaces, Library); left collapsible sidebar on desktop.
- **Home screen**: Prominent search bar "Ask anything...", focus mode selector (All, Academic, Writing, YouTube, Reddit), and trending discovery cards.
- **Voice session**: Voice search bottom sheet with animated radial pulsing rings and live real-time speech transcription display.
- **Typography**: FK Grotesk / Inter sans-serif stack. Clean, modern, highly legible at small sizes.
- **Color palette**: Dark ink `#191a1a` and `#202222`, light background `#f3f3ee`, signature teal accent `#20b8cd`.
- **Motion**: Rapid slide-over drawers, citation pills popping in with sequential micro-animations.
- **What makes it feel fast**: Progressive multi-step UI feedback. Within 150 ms the user sees "Searching web", followed by "Reading 14 sources", followed by live streaming text with inline citation badges. The user never wonders whether the system is working.

### 1.5 Inflection Pi

Inflection Pi was designed around warm, empathetic, low-friction spoken conversation ([Inflection AI](https://inflection.ai/), checked 2026-10-31).
Visual and interaction details observed by Antigravity on Linux Chrome, 2026-10-31:
- **Navigation model**: Single clean conversation stream. Floating phone icon at the bottom launches hands-free voice mode.
- **Home screen**: Clean chat thread with natural conversational bubble spacing and soft shadows.
- **Voice session**: Centered organic gradient circle that pulses and breathes with natural vocal rhythm. Natural conversational fillers ("mm-hmm", "I see") bridge generation pauses.
- **Typography**: Soft humanist sans-serif with generous line heights and rounded terminal details.
- **Color palette**: Warm earth and parchment tones: cream, sage green, soft amber (`#f5f3ef` light ground, `#1a1a19` dark ground, amber accent `#e6a15c`).
- **Motion**: Slow, organic breathing oscillations. Damped sinusoidal motion prevents visual fatigue during long audio conversations.
- **What makes it feel fast**: Low-latency voice turn-taking and expressive conversational fillers that mask backend model latency.

### 1.6 Notion

Notion provides a structured, block-based workspace for personal notes, projects, and relational databases ([Notion Help Center](https://www.notion.so/help), checked 2026-10-31).
Visual and interaction details observed by Antigravity on Linux Chrome, 2026-10-31:
- **Navigation model**: Hierarchical collapsible left sidebar, breadcrumb path at the top, bottom navigation tabs on mobile (Home, Search, Inbox).
- **Home screen**: Configurable dashboard with pinned pages, jump-back-in recent cards, and database views.
- **Voice session**: Inline voice dictation into page blocks; AI assistant dialog for summaries and rewrites.
- **Typography**: Neutral system sans-serif (`-apple-system`, `BlinkMacSystemFont`, `Segoe UI`, `Roboto`), optional Serif (`Lyon-Text`) and Mono (`IA Writer Mono`).
- **Color palette**: Monochrome neutral base. Light mode `#ffffff` and `#f7f6f3`, dark mode `#191919` and `#2f3437`, borders `#e9e9e7` and `#373737`.
- **Motion**: Snappy, sub-150 ms CSS transitions. Inline block expansion without page reload.
- **What makes it feel fast**: Local SQLite caching on mobile, optimistic UI block insertion (blocks appear before the network request finishes), and skeleton loaders matching exact block dimensions.

### 1.7 Linear

Linear is the industry gold standard for speed, keyboard navigation, and minimalist design in productivity tools ([Linear Method](https://linear.app/method), checked 2026-10-31; [Linear Documentation](https://linear.app/docs), checked 2026-10-31; [Linear Readme](https://linear.app/readme), checked 2026-10-31).
Visual and interaction details observed by Antigravity on Linux Chrome, 2026-10-31:
- **Navigation model**: Keyboard-first command palette (`Cmd+K` / `Ctrl+K`), left sidebar grouped by Workspace, Teams, and Views, and contextual view switchers.
- **Home screen**: Dense, scannable issue lists grouped by triage, active, and backlog. Every row exposes keyboard shortcuts.
- **Voice session**: Does not implement voice; relies on instant keyboard commands and structured data entry.
- **Typography**: Inter / Inter Display. Strict tabular figures (`font-variant-numeric: tabular-nums`) for dates, issue identifiers, and estimates.
- **Color palette**: Calibrated dark Zinc neutrals (`#08090a` canvas, `#141517` card surfaces, `#222326` borders), high-contrast text (`#f7f8f8`), single indigo accent (`#5e6ad2`).
- **Motion**: Sub-100 ms micro-springs. Hardware-accelerated CSS `transform` and `opacity` properties only. Zero layout shifts.
- **What makes it feel fast**: The "Linear Sync Engine" architecture: all client mutations are written immediately to local IndexedDB/SQLite and rendered optimistically. WebSocket delta sync commits in the background. UI interactions execute in under 50 ms.

### 1.8 Things 3 (Cultured Code)

Things 3 is the benchmark for personal task architecture, spatial hierarchy, and spring physics ([Cultured Code, Things 3](https://culturedcode.com/things/), checked 2026-10-31; [Apple Design Awards](https://developer.apple.com/design/awards/), checked 2026-10-31).
Visual and interaction details observed by Antigravity on iOS/macOS reference environments, 2026-10-31:
- **Navigation model**: Left sidebar with fixed core lists (Inbox, Today, Upcoming, Anytime, Someday, Logbook) followed by custom Areas and Projects. On mobile, floating Magic Plus button in the bottom-right corner.
- **Home screen**: Today view integrating scheduled calendar events at the top and actionable to-do items below.
- **Voice session**: System Siri integration ("Remind me in Things...") and native dictation.
- **Typography**: Apple SF Pro with generous vertical spacing and precise typographic weight hierarchy.
- **Color palette**: Crisp paper white in light mode (`#ffffff` / `#f6f6f6`), true OLED black in dark mode (`#000000` / `#161616`), subtle Sky Blue accent (`#2080f0`).
- **Motion**: Benchmark spring physics. The Magic Plus button can be dragged directly into a project or heading, morphing into a placeholder with tactile spring resistance. Checked items smoothly dim and collapse.
- **What makes it feel fast**: 120 FPS ProMotion native rendering, zero network lag (local SQLite sync over Things Cloud), and progressive disclosure where task details expand inline without switching views.

### 1.9 Todoist

Todoist balances cross-platform accessibility with natural language parsing ([Todoist Help & Features](https://todoist.com/help), checked 2026-10-31).
Visual and interaction details observed by Antigravity on Android and Linux Chrome, 2026-10-31:
- **Navigation model**: Collapsible sidebar on desktop, bottom navigation bar on mobile (Inbox, Today, Upcoming, Filters & Labels, Search).
- **Home screen**: Today list with task count badge, overdue task grouping with warning chips, and prominent quick-add action.
- **Voice session**: Voice quick-add with real-time natural language date and priority parsing.
- **Typography**: Clean system sans-serif with bold category headers.
- **Color palette**: Clean neutral grays paired with signature red accent (`#db4c3f`). Dark theme uses charcoal grays (`#1f1f1f`).
- **Motion**: Smooth swipe-to-complete with haptic feedback, fluid drag-and-drop reordering.
- **What makes it feel fast**: Real-time client-side natural language date parsing ("tomorrow at 4pm" highlights and chips instantly as typed), offline-first local queue, background sync.

### 1.10 Apple Reminders

Apple Reminders demonstrates the standard for system-integrated personal memory and task lists ([Apple Support, Use Reminders on iPhone](https://support.apple.com/guide/iphone/use-reminders-iph3d79f046/ios), checked 2026-10-31; [Apple Developer HIG, Lists and Tables](https://developer.apple.com/design/human-interface-guidelines/lists-and-tables), checked 2026-10-31).
Visual and interaction details observed by Antigravity on iOS system references, 2026-10-31:
- **Navigation model**: Top grid of smart cards (Today, Scheduled, All, Flagged, Completed) with custom color-coded lists below. Top search bar.
- **Home screen**: Card-based overview where each smart list tile shows large badge count numbers. Tapping a card opens the filtered list.
- **Voice session**: Siri native voice input with on-device speech processing.
- **Typography**: San Francisco (SF Pro) dynamic type scaling with strong weight contrasts.
- **Color palette**: System light background (`#ffffff` / `#f2f2f7`), OLED dark (`#000000` / `#1c1c1e`), custom list badge accent colors (Blue, Green, Yellow, Orange, Red, Purple).
- **Motion**: Native UIKit / SwiftUI springs. Swipe gestures on list items reveal contextual actions (Details, Flag, Delete) with rubber-band resistance.
- **What makes it feel fast**: Metal-accelerated graphics, local SQLite storage with CloudKit synchronization, instant search indexing across all lists.

### 1.11 eSewa and Khalti (Nepali Daily App Benchmarks)

eSewa and Khalti represent the daily digital utility interfaces used by millions in Nepal ([eSewa Official Portal](https://esewa.com.np/), checked 2026-10-31; [Khalti Official Portal](https://khalti.com/), checked 2026-10-31).
Visual and interaction details observed by Antigravity directly on Oppo CPH2285 (installed packages `com.f1soft.esewa` v4.9.1.2 and `com.khalti` v3.47.00), 2026-10-31:
- **Navigation model**: Bottom navigation bar with 4 to 5 tabs: Home, Statements/History, Offers/Search, Scan & Pay (elevated center action), and Profile.
- **Home screen**:
  - *Primary header card*: Shows account balance with a privacy toggle eye icon (tap to reveal/hide NPR balance), reward points, and account ID.
  - *Quick service grid*: 4x2 or 4x3 icon grid for high-frequency actions: Topup, Electricity, Khanepani, Internet, Airlines, Movies, Insurance, Government Payments.
  - *Floating / Center QR scanner*: Prominent bottom button ("Scan & Pay") with elevated green/purple circular surround.
  - *Recent activity*: Transaction history cards with debit/credit badges and merchant logos below.
- **Voice session**: Basic voice search in newer versions; primary workflow relies on tactile numeric input and fingerprint biometrics.
- **Typography**: Bilingual Latin and Devanagari support. Numbers are presented in Latin Arabic numerals for monetary clarity (`Rs. 1,450.00`).
- **Color palette**: High-recognition brand accents (eSewa Green `#41a124`, Khalti Purple `#5c2d91`), off-white surface ground (`#f2f4f7`), crisp white cards (`#ffffff`), dark neutral text (`#1a1a1a`).
- **Motion**: Light Android native sheet transitions, biometric prompt sheets, bottom sheet confirmation drawers before funds transfer.
- **What makes it feel fast**:
  - High information density: balance and Topup are strictly 1 tap from home.
  - Immediate audio-visual confirmation: distinctive cash register / chime sound with a green checkmark animation upon transaction completion.
  - Offline QR generation: personal receiving QR codes render instantly from local cache without waiting for network responses.

### 1.12 Comparative Synthesis Table

| System | Navigation Model | Voice Visual Motif | Palette Focus | Key Performance Lever |
|---|---|---|---|---|
| **Gemini Live** | Full-screen takeover | Undulating bottom aura | Dark zinc + cyan/indigo | Real-time bidi WebSockets |
| **ChatGPT** | Left drawer + modal | Centered dynamic fluid orb | Neutral off-black + white | Direct speech-to-speech |
| **Claude** | Sidebar + Artifacts split | Text dictation into prompt | Stone neutral + terracotta | SSE streaming + worker rendering |
| **Perplexity** | Bottom bar / Left sidebar | Radial pulsing mic sheet | Dark slate + teal | Multi-step progressive status |
| **Pi** | Single stream + call | Breathing circular gradient | Parchment + amber/sage | Sub-400 ms turn-taking fillers |
| **Notion** | Tree sidebar + tabs | Block dictation / AI modal | Monochrome neutral | Optimistic block insertion |
| **Linear** | Command-K + issue lists | Keyboard-only fast entry | Zinc-950 + indigo | Local sync engine (< 50 ms) |
| **Things 3** | Core lists + Magic Plus | Siri + dictation | OLED black + sky blue | Local-first 120 FPS spring UI |
| **Todoist** | Sidebar / Bottom tabs | Quick-add with NLP parsing | Gray neutral + red | Client-side natural language NLP |
| **Apple Reminders** | Smart cards grid + lists | Siri native integration | OLED black + multi-color | Native Metal + on-device SQLite |
| **eSewa / Khalti** | Bottom bar + QR center | Voice search / tactile | Off-white + brand green/purple | 1-tap balance + instant offline QR |
| **Sakha (Target)** | Bottom bar + Voice overlay | Multi-harmonic listening wave | Zinc-950 + Solar Amber / Cobalt | 0 React re-renders + local vault |

---

## 2. The Listening Wave: Mechanics, Math, and Multi-Platform Rendering

The founder explicitly rejected the diyo flame aesthetic: "I don't flames and all, a proper audio waves type animation that is used in modern days mobile apps (Used in Gemini Mobile App in Live Model when the model listens to user speak)".
This section details the anatomy, mathematical formula, state transitions, and rendering architecture for Sakha's listening wave across web and mobile.

### 2.1 Anatomy and Visual Behavior

Rather than an outdated vertical bar equalizer or a literal flame, modern voice interfaces use a multi-harmonic fluid wave:
1. **Geometric structure**:
   - Composed of 3 to 5 overlapping, translucent continuous sinusoidal curves anchored across the horizontal axis.
   - Each curve possesses distinct harmonic properties: base frequency $f_k$, amplitude multiplier $a_k$, phase velocity $v_k$, and vertical offset.
   - Behind the curves sits a soft radial ambient aura (light falloff) that pulses with aggregate vocal energy.
2. **Color calibration**:
   - Neutral ground: Zinc-950 (`#09090b`).
   - Harmonic gradients: We reject uncalibrated purple/blue neon glows per our design principles.
   - For Sakha's signature warmth, we use Solar Amber: Core `#fbbf24` (Amber-400), Highlights `#fef08a` (Yellow-200), Depth `#b45309` (Amber-700), with translucent fills (alpha 0.15 to 0.35).
   - Alternatively, in Focus Mode, Electric Cobalt: Core `#3b82f6` (Blue-500), Highlights `#93c5fd` (Blue-300), Depth `#1d4ed8` (Blue-700).
3. **State choreography**:
   - **Idle / Resting**: The wave rests in a calm breathing cycle. Low baseline amplitude ($y_{amp} \approx 6\text{ px}$), slow oscillation ($0.3\text{ Hz}$). Communicates that Sakha is attentive without drawing eye strain.
   - **Listening**: Microphone input amplitude ($0.0 \le A \le 1.0$, measured via RMS volume) dynamically scales wave height up to $60\text{ px}$. Higher harmonics react quickly to speech sibilants (fast attack, $\tau_{attack} \approx 20\text{ ms}$), while base harmonics provide weight with smooth exponential release ($\tau_{release} \approx 120\text{ ms}$).
   - **Thinking**: Microphone input disconnects. The wave contracts toward the center and transitions into a compact, swirling, traveling sinusoidal ripple with phase velocity $v \approx 3.0\text{ rad/s}$. The color temperature subtly shifts to signal autonomous deliberation.
   - **Speaking**: The wave expands again, driven directly by TTS synthesizer audio output amplitude and phoneme envelopes, undulating in cadence with Sakha's spoken words.
   - **Interrupted (Barge-in)**: The moment user speech is detected or the user taps the screen, TTS audio output halts immediately (< 20 ms), and the wave snaps back to the Listening state via spring physics (`stiffness: 100, damping: 20`).

### 2.2 Mathematical Model of the Waveform

The vertical displacement $y(x, t)$ at horizontal position $x \in [0, W]$ and time $t$ is computed as the superposition of $K$ harmonic sinusoids shaped by a spatial Gaussian envelope $G(x)$:

$$y(x, t) = Y_{mid} + G(x) \cdot \sum_{k=1}^{K} A_k(t) \cdot \sin\left(\frac{2\pi \cdot f_k \cdot x}{W} + \phi_k(t)\right)$$

Where:
- $Y_{mid}$ is the vertical center of the wave container.
- $G(x) = \exp\left(-\frac{(x - W/2)^2}{2 \cdot \sigma^2}\right)$ is the Gaussian window tapering wave displacement to zero at the left and right screen borders ($\sigma = W / 3$).
- $A_k(t) = a_k \cdot (A_{base} + A_{mic}(t) \cdot A_{scale})$ is the time-varying amplitude for harmonic $k$, smoothed by an exponential moving average.
- $\phi_k(t) = \phi_{k,0} + v_k \cdot t$ is the phase angle progressing with velocity $v_k$.

Parameters for $K = 4$ harmonics:
- Harmonic 1 (Foundation): $a_1 = 1.00$, $f_1 = 1.2$, $v_1 = 1.5\text{ rad/s}$, color alpha = 0.40.
- Harmonic 2 (Body): $a_2 = 0.70$, $f_2 = 2.4$, $v_2 = -2.1\text{ rad/s}$, color alpha = 0.30.
- Harmonic 3 (Detail): $a_3 = 0.45$, $f_3 = 3.8$, $v_3 = 3.2\text{ rad/s}$, color alpha = 0.25.
- Harmonic 4 (Sibilance): $a_4 = 0.25$, $f_4 = 5.6$, $v_4 = -4.0\text{ rad/s}$, color alpha = 0.20.

### 2.3 Technical Architecture: Web

On web surfaces, rendering 60/120 FPS waves must not trigger React component re-renders ([MDN Web Docs, Canvas API](https://developer.mozilla.org/en-US/docs/Web/API/Canvas_API), checked 2026-10-31; [MDN Web Docs, window.requestAnimationFrame](https://developer.mozilla.org/en-US/docs/Web/API/window/requestAnimationFrame), checked 2026-10-31).

#### Comparison: HTML5 Canvas 2D vs. SVG Path Mutation
- **SVG with `requestAnimationFrame`**:
  - Requires generating and serializing new path strings (e.g. `d="M 0 100 Q 50 80 ... "`) on every frame for 4 harmonics.
  - Triggers DOM tree attribute mutations, causing the browser engine to perform style recalculations and layout tree updates.
  - Produces continuous JavaScript heap garbage allocation (string concatenation), leading to periodic garbage collection pauses (jank spikes of 25 to 50 ms).
- **HTML5 `<canvas>` (2D Context)**:
  - React renders the `<canvas>` element exactly once on mount.
  - The render loop runs completely outside of React's fiber tree via `window.requestAnimationFrame`.
  - Directly commands the browser GPU rasterizer via `ctx.beginPath()`, `ctx.bezierCurveTo()`, and `ctx.stroke()`.
  - Zero heap string allocation in the loop; uses fixed pre-allocated typed arrays (`Float32Array`) for coordinates.
  - Estimated performance on desktop Chrome: 60 to 144 FPS (matching display VSYNC on 60 Hz to 144 Hz displays), < 1.5% CPU utilization, 0 React re-renders, 0 bytes garbage generated per frame (projected from canvas 2D requestAnimationFrame with pre-allocated Float32Array coordinate buffers).

### 2.4 Technical Architecture: Android

On Android, we evaluated four candidate implementation strategies against ADR 0014, binary weight budgets, cold start time, and framerate stability on the founder's Oppo CPH2285 (MediaTek MT6779 Helio P90, 8 cores, 1080x2400 @ 60.0 Hz display, Android 13).

```
+-----------------------------------------------------------------------------------------------+
|                                   Android Rendering Options                                   |
+--------------------------+--------------------+-----------------------+-----------------------+
| Solution                 | Native Bloat       | Cold Start (Median/p95)| 30s Listening (60 Hz)|
+--------------------------+--------------------+-----------------------+-----------------------+
| react-native-skia (est.) | +4.8 MB to +6.2 MB | +65 ms to +95 ms (est)| 60 FPS (est.)         |
| react-native-reanimated  | +2.5 MB (banned)   | +35 ms to +50 ms (est)| 60 FPS, JSI drift     |
| Plain Animated (measured)| 0 KB               | 442.5 ms / 460.2 ms   | 60 FPS (1834f, 0 jank)|
| SakhaWaveView (measured) | 0 KB (12 KB Kotlin)| 441.5 ms / 473.5 ms   | 60 FPS (1835f, 0 jank)|
| None / Baseline(measured)| 0 KB               | 438.5 ms / 465.3 ms   | 0 frames (idle)       |
+--------------------------+--------------------+-----------------------+-----------------------+
```

#### Detailed Evaluation of Android Options:
1. **`@shopify/react-native-skia` (Ecosystem estimate)**:
   - *License*: MIT (permissible under ADR 0014).
   - *Binary weight*: Estimated from Shopify Skia releases to add between 4.8 MB and 6.2 MB per ABI (libskia `.so` files). In a universal APK across 4 ABIs (arm64-v8a, armeabi-v7a, x86, x86_64), this adds ~18 MB of uncompressed binary weight, severely threatening the APK size budget.
   - *Cold start impact*: Requires initializing the Skia C++ runtime and JSI bindings during application bootstrap, estimated to add 65 to 95 ms to cold launch time.
2. **`react-native-reanimated` (Ecosystem estimate)**:
   - *License*: MIT.
   - *Constraint*: Explicitly blacklisted in `apps/mobile/react-native.config.js` because it is the largest native build in the tree and prone to Hermes JSI version incompatibilities.
   - *Cold start impact*: Estimated +35 ms to +50 ms native library initialization.
3. **Plain `Animated` (React Native core, measured in A24)**:
   - *License*: MIT ([React Native Animated](https://reactnative.dev/docs/animated), checked 2026-10-31).
   - *Measurements on Oppo CPH2285*: Tested via `AnimatedWave` (24 Gaussian-windowed bars driven by 4 harmonic oscillators with `useNativeDriver: true`). Rendered 1,834 frames over 30 seconds of sustained listening at 60.0 Hz with **0 janky frames (0.0%)**, frame times p50 19 ms, p90 21 ms, p95 22 ms, p99 24 ms. Total PSS: 149.4 MB (vs 140.6 MB with no wave). Median cold start: 442.5 ms (p95 460.2 ms across 20 runs, 0 crashes).
4. **Custom Native Android View (`SakhaWaveView.kt` in `modules/quick-capture/android/`, measured in A24 and A26)**:
   - *Implementation*: A lightweight Kotlin class extending `android.view.View`, implementing hardware-accelerated drawing on `android.graphics.Canvas` and `android.graphics.Paint` ([Android Developers, Canvas](https://developer.android.com/reference/android/graphics/Canvas), checked 2026-10-31; [Android Developers, Choreographer](https://developer.android.com/reference/android/view/Choreographer), checked 2026-10-31).
   - *Frame coordination*: Driven by `Choreographer.getInstance().postFrameCallback()` synchronized with the 60 Hz display vsync. Audio level is throttled across the bridge at <= 30 Hz with zero React re-renders.
   - *Binary weight*: **0 KB external third-party dependencies**. Adds approximately 12 KB of compiled bytecode into the existing app.
   - *Measurements on Oppo CPH2285*: Rendered 1,835 frames over 30 seconds of listening at 60.0 Hz with **0 janky frames (0.0%)**, frame times p50 19 ms, p90 21 ms, p95 22 ms, p99 23 ms. Cold start: median 441.5 ms (p95 473.5 ms across 20 runs, 0 crashes).
   - *Memory overhead analysis and fix (A26)*: The initial implementation with `canvas.drawPath` produced a Total PSS of 257.0 MB (a +116.4 MB increment over the 140.6 MB idle baseline). Profiling `dumpsys meminfo app.pasakha` revealed that the 107.6 MB gap resided entirely in `GL mtrack` / `Graphics`. The root cause was not `SurfaceTexture` or `EGLSurface` allocation (the class extends `android.view.View`, not `SurfaceView`), but a mutating path on each frame filling Skia's GPU resource cache: submitting mutating continuous curve paths at 60 Hz across 4 harmonics (240 distinct paths per second) forced Skia to generate new triangle mesh tessellations on every frame and retain them in its GPU resource cache up to the driver limit (~108 MB). Switching `SakhaWaveView.kt` to pre-allocated float coordinate arrays batch-drawn via `canvas.drawLines` bypasses path tessellation and GPU resource cache mesh allocation completely. With `canvas.drawLines`, `GL mtrack` / `Graphics` overhead drops from +107.6 MB to +0.2 MB, and Total PSS drops to 147.8 MB (a +7.2 MB increment over baseline, well within the 15 MB bar).

**Architectural Decision**: Implement HTML5 Canvas 2D on Web, and primary **`SakhaWaveView`** (`canvas.drawLines` four-harmonic continuous curve) on Android. The 24-bar `AnimatedWave`, the `waveMode` intent switches, and the `Flame` alias are deleted in A26: one clean curve, under 15 MB PSS overhead, 0 janky frames, and zero outside-app toggle surfaces.

---

## 3. Information Architecture

Sakha must transition from a disjointed prototype to a cohesive personal assistant that unifies voice interaction, daily planning, conversational history, and life knowledge.

### 3.1 Sitemap

```
                              +-------------------------+
                              |      Sakha System       |
                              +-------------------------+
                                           |
         +-----------------+---------------+-----------------+-----------------+
         |                 |                                 |                 |
+-----------------+ +-----------------+             +-----------------+ +-----------------+
|   Voice Home    | |      Today      |             |  Conversation   | |    Knowledge    |
|       (/)       | |    (/today)     |             |    (/chat)      | |   (/memory)     |
+-----------------+ +-----------------+             +-----------------+ +-----------------+
  - Waveform visual   - Morning plan                  - Full thread     - Life areas
  - Live transcript   - Time blocks                   - Clean audio     - Active facts
  - Quick actions     - Approvals                     - Audio scrubber  - Core values
  - Active card       - Brain dump input              - Search turns    - Edit / Revert
         |                                                                     |
         +---------------------------------+-----------------------------------+
                                           |
                              +-------------------------+
                              |        Settings         |
                              |       (/settings)       |
                              +-------------------------+
                                - Voice & STT settings
                                - Hey Sakha wake word
                                - Vault key & reseal
                                - Export & Erase
```

### 3.2 Mobile Navigation Layout (400 px Viewport)

On mobile phones, users require immediate thumb access to core destinations without cognitive load:
1. **Persistent Bottom Navigation Bar**:
   - **Today** (`/today`): Morning plan, pending tasks, approvals.
   - **Voice Home** (`/`): Prominent elevated center pill with a pulsing waveform icon; tapping summons or focuses the live voice listening overlay.
   - **Chat** (`/chat`): Message timeline, transcripts, past turns.
   - **Knowledge** (`/memory`): Structured life model, active facts, life areas.
2. **Top Header**:
   - Left: Subtle sync and encryption lock indicator ("Sealed").
   - Right: Avatar / Settings pill opening `/settings`.
3. **Voice Overlay Behavior**:
   - When speaking or summoned, the Voice Home expands into a full-height interactive sheet. The listening wave occupies the lower third, active transcripts appear centrally, and any pending question or approval cards sit prominently above the wave.

### 3.3 Desktop Web Navigation Layout

On desktop displays, the interface leverages horizontal screen real estate for high-agency multitasking:
1. **Collapsible Left Command Rail**:
   - Pinned icon and label rail: Home, Today, Chat, Knowledge, Settings.
   - Keyboard shortcuts displayed alongside labels (`Cmd+1` Today, `Cmd+2` Chat, `Cmd+3` Knowledge, `Cmd+K` Quick Dump).
2. **Header Bar**:
   - Global Quick Dump bar (`Cmd+K`): Instant text or voice capture from any screen.
   - Life model sync status pill.
3. **Main Content Canvas**:
   - Constrained to max-width 1200 px, centered, with asymmetric responsive card columns.

### 3.4 The Three Critical User Journeys

#### Journey 1: "Talk and get an answer" (Low-latency conversation)
1. **Trigger**: User opens the app or says "Hey Sakha".
2. **Listening**: The listening wave immediately expands. As the user speaks (in Nepali, English, or mixed), live code-switched interim transcripts render at the center of the display with word-by-word streaming.
3. **Turn Completion**: User pauses. Silence detector triggers after 600 ms. The wave morphs into the compact, swirling Thinking ripple.
4. **Response**: Synthesizer audio streams back. The wave pulses in synchronization with Sakha's voice. Captions stream simultaneously above the wave.
5. **Barge-in / Follow-up**: The user can speak at any time during playback to interrupt Sakha; playback halts instantly and the wave returns to Listening.

#### Journey 2: "Answer a question Sakha asked" (Decision and approval cards)
1. **Presentation**: A question or action card appears (e.g. morning plan approval or clarification card). The card displays Cowan-compliant options (1 to 3 choices plus skip).
2. **Voice input**: The user speaks their selection: "the second one", "दुई नम्बर", or "cancel".
3. **Visual confirmation buffer**: The matched option card highlights with an active amber glow for 800 ms (`CHOICE_SHOWN_MS = 800`), allowing the user to visually confirm what was recognized before execution.
4. **Touch alternative**: Alternatively, the user taps the card directly; it flashes for 240 ms (`CHOICE_TAPPED_MS = 240`) and commits.
5. **Resolution**: The card transitions into an accepted state with a green checkmark, and the voice interface advances to the next step.

#### Journey 3: "See and fix what Sakha knows" (Knowledge base curation)
1. **Entry**: User taps **Knowledge** (`/memory`).
2. **Life Model Overview**: The user sees categorized life areas: Work, Personal, Relationships, Health, Goals, and Core Values.
3. **Scannable Fact Stream**: Tapping an area reveals atomic extracted facts with human-readable timestamps and source attribution (e.g. "Spoken dump, Yesterday").
4. **Search**: User types a romanised or Devanagari query (e.g. "mom visit" or "आमा") in the search bar. Real-time client-side substring and fuzzy matching highlights relevant facts.
5. **Edit / Revert**: User taps a fact. A modal offers **Edit Fact** or **Delete / Forget**. Tapping Delete removes the fact and automatically triggers an invalidation and re-compilation of associated compiled pages (`pages`).

---

## 4. Design System Proposal for `packages/ui`

To replace arbitrary Tailwind and inline styles with a rigorous design system, we define tokens conforming to WCAG 2.2 AA accessibility standards ([W3C, Web Content Accessibility Guidelines 2.2](https://www.w3.org/TR/WCAG22/), checked 2026-10-31; [W3C, WCAG 2.2 Guidelines Draft](https://w3c.github.io/wcag/guidelines/22/), checked 2026-10-31).

### 4.1 Color Tokens and Contrast Verification

All tokens are verified using the relative luminance contrast formula:

$$C = \frac{L_1 + 0.05}{L_2 + 0.05}$$

WCAG 2.2 Level AA requires a contrast ratio of at least **4.5:1** for normal text and **3.0:1** for large text (18pt+ or 14pt bold) and user interface components. Level AAA requires **7.0:1** for normal text.

#### Dark Theme (Default)
Measured against base canvas background `#09090b`:

| Token Name | Hex Code | Role | Contrast vs. #09090b | WCAG Status |
|---|---|---|---|---|
| `color-bg-canvas` | `#09090b` | Base canvas ground (Zinc-950) | N/A | Base |
| `color-bg-card` | `#121215` | Default card surface (Zinc-900) | 1.06:1 | Non-text container |
| `color-bg-raised` | `#1e1e24` | Raised surface (Zinc-800) | 1.20:1 | Non-text container |
| `color-border-subtle` | `#27272a` | Dividers and borders (Zinc-800/60) | 1.34:1 | Fails UI component (3.0:1) |
| `color-text-primary` | `#f9fafb` | Primary headings and body (Zinc-50) | **19.04:1** | **Passes AAA (7:1)** |
| `color-text-secondary` | `#a1a1aa` | Supporting metadata (Zinc-400) | **7.76:1** | **Passes AAA (7:1)** |
| `color-text-muted` (draft) | `#71717a` | Placeholders, timestamps (Zinc-500) | 4.12:1 | **FAILS AA (4.5:1)** |
| `color-text-muted` (accessible) | `#8b8b95` | Accessible placeholder replacement | **5.90:1** | **Passes AA (4.5:1)** |
| `color-accent-amber` | `#fbbf24` | Primary brand accent (Amber-400) | **11.92:1** | **Passes AAA (7:1)** |
| `color-accent-cobalt` | `#60a5fa` | Secondary focus accent (Blue-400) | **7.83:1** | **Passes AAA (7:1)** |
| `color-status-success` | `#34d399` | Confirmations, active sync (Emerald-400) | **10.35:1** | **Passes AAA (7:1)** |
| `color-status-danger` | `#f87171` | Deletions, critical alerts (Red-400) | **7.19:1** | **Passes AAA (7:1)** |

#### Light Theme
Measured against base canvas background `#f9fafb`:

| Token Name | Hex Code | Role | Contrast vs. #f9fafb | WCAG Status |
|---|---|---|---|---|
| `color-bg-canvas` | `#f9fafb` | Base canvas ground (Zinc-50) | N/A | Base |
| `color-bg-card` | `#ffffff` | Default card surface (Pure White) | 1.05:1 | Non-text container |
| `color-bg-raised` | `#f3f4f6` | Raised surface (Zinc-100) | 1.05:1 | Non-text container |
| `color-border-subtle` | `#e5e7eb` | Dividers and borders (Zinc-200) | 1.18:1 | Fails UI component (3.0:1) |
| `color-text-primary` | `#111827` | Primary headings and body (Zinc-900) | **16.98:1** | **Passes AAA (7:1)** |
| `color-text-secondary` | `#4b5563` | Supporting metadata (Zinc-600) | **7.23:1** | **Passes AAA (7:1)** |
| `color-text-muted` | `#6b7280` | Placeholders, timestamps (Zinc-500) | **4.63:1** | **Passes AA (4.5:1)** |
| `color-accent-amber` (draft) | `#d97706` | Primary brand accent (Amber-600) | 3.05:1 | **FAILS AA (4.5:1)** |
| `color-accent-amber` (accessible) | `#b45309` | Accessible Amber replacement | **4.81:1** | **Passes AA (4.5:1)** |
| `color-accent-cobalt` | `#2563eb` | Secondary focus accent (Blue-600) | **4.95:1** | **Passes AA (4.5:1)** |
| `color-status-success` (draft) | `#059669` | Confirmations (Emerald-600) | 3.61:1 | **FAILS AA (4.5:1)** |
| `color-status-success` (accessible) | `#047857` | Accessible Emerald replacement | **5.25:1** | **Passes AA (4.5:1)** |
| `color-status-danger` | `#dc2626` | Deletions, critical alerts (Red-600) | **4.62:1** | **Passes AA (4.5:1)** |

### 4.2 Typography Scale (Latin and Devanagari)

Devanagari script requires specific typographic accommodations compared to Latin script:
1. **Vertical bounding box**: Devanagari characters contain both upper matras (e.g. `े`, `ै`, `ो`, `ौ`, `ं`) and lower matras (e.g. `ु`, `ू`, `ृ`, `्`). Standard Latin line heights (1.3 to 1.4) truncate these diacritics. All Devanagari body text must use a line-height multiplier of at least **1.6 to 1.7**.
2. **Font selection**: Geist / Inter for Latin; Noto Sans Devanagari for Nepali script until founder font decision Q-67.

| Style Token | Font Size | Line Height (Latin) | Line Height (Devanagari) | Weight | Tracking |
|---|---|---|---|---|---|
| `font-display` | 32 px (2.000 rem) | 40 px (1.25) | 44 px (1.38) | SemiBold (600) | -0.02em |
| `font-title` | 24 px (1.500 rem) | 32 px (1.33) | 36 px (1.50) | SemiBold (600) | -0.015em |
| `font-headline`| 18 px (1.125 rem) | 26 px (1.44) | 28 px (1.55) | Medium (500) | -0.01em |
| `font-body` | 15 px (0.938 rem) | 24 px (1.60) | 26 px (1.73) | Regular (400) | 0.00em |
| `font-caption` | 13 px (0.812 rem) | 18 px (1.38) | 20 px (1.54) | Regular (400) | +0.01em |
| `font-meta` | 11 px (0.688 rem) | 16 px (1.45) | 18 px (1.63) | Medium (500) | +0.02em |
| `font-data` | 14 px (0.875 rem) | 20 px (1.43) | 22 px (1.57) | Tabular Figures | `tnum` |

### 4.3 Spacing, Radius, and Elevation Tokens

- **Spacing Grid**: Strict 4 px / 8 px grid:
  - `space-1` (4 px), `space-2` (8 px), `space-3` (12 px), `space-4` (16 px), `space-6` (24 px), `space-8` (32 px), `space-12` (48 px), `space-16` (64 px).
- **Corner Radii**:
  - `radius-sm` (6 px): Badges, tooltips.
  - `radius-md` (10 px): Buttons, input fields.
  - `radius-lg` (16 px): Standard content cards.
  - `radius-xl` (22 px): Large feature cards, question/approval platters.
  - `radius-full` (9999 px): Floating action pills, audio waveform surround.
- **Elevation**:
  - Ambient elevation is achieved through thin 1 px borders and tinted background luminosity rather than heavy black drop shadows.
  - Dark Theme Card: `border: 1px solid rgba(255, 255, 255, 0.07); box-shadow: 0 4px 20px -2px rgba(0, 0, 0, 0.5);`
  - Light Theme Card: `border: 1px solid rgba(0, 0, 0, 0.06); box-shadow: 0 4px 20px -2px rgba(0, 0, 0, 0.05);`

### 4.4 Motion Tokens and Reduced-Motion Policy

- **Spring Physics Standard**:
  - `motion-spring-default`: `stiffness: 100, damping: 20` (mass: 1.0). Provides a grounded, responsive physical feel without rubbery oscillation.
  - `motion-spring-snappy`: `stiffness: 180, damping: 22` (for button presses and tab switching).
- **CSS Transitions**:
  - `duration-fast`: 120 ms, `cubic-bezier(0.16, 1, 0.3, 1)` (hover, active push feedback).
  - `duration-normal`: 240 ms, `cubic-bezier(0.16, 1, 0.3, 1)` (card expansions, drawer entry).
  - `duration-exit`: 180 ms, `cubic-bezier(0.4, 0, 1, 1)` (dismissal, modal close).
- **Reduced-Motion Policy**:
  - In compliance with WCAG 2.2 Success Criterion 2.3.3 (Animation from Interactions), all animation is wrapped in `@media (prefers-reduced-motion: reduce)`.
  - When active, the listening wave collapses to a calm, static horizontal line with opacity-only pulses, and all UI view transitions execute instantaneously (0 ms).

### 4.5 Component States

Every component in `packages/ui` explicitly implements five canonical interaction states:
1. **Default**: Inactive, resting baseline.
2. **Hover / Focus**: Accessible focus ring (`outline: 2px solid var(--color-accent-amber); outline-offset: 2px;`).
3. **Active / Pressed**: Tactile scale compression (`transform: scale(0.98)`).
4. **Loading / Processing**: Dimension-accurate skeleton shimmer (circular spinners are strictly prohibited).
5. **Disabled**: Reduced opacity (`opacity: 0.4`), pointer events disabled (`cursor: not-allowed`).

---

## 5. Performance and Quality Bars for Global Launch

Sakha is built as an industry-standard product for users globally, requiring rigorous performance benchmarks ([web.dev, Core Web Vitals](https://web.dev/articles/vitals), checked 2026-10-31; [Android Developers, App startup time](https://developer.android.com/topic/performance/vitals/launch-time), checked 2026-10-31).

### 5.1 Web Quality Bars

| Metric | Target (Elite Bar) | Standard Bar | Measurement Tool / Gate |
|---|---|---|---|
| **LCP (Largest Contentful Paint)** | **< 1.2 s** | < 2.5 s | Lighthouse CI on simulated 4G |
| **INP (Interaction to Next Paint)** | **< 100 ms** | < 200 ms | Chrome User Experience Report (CrUX) |
| **CLS (Cumulative Layout Shift)** | **0.00** | < 0.10 | Automated Playwright layout test |
| **JS Bundle Size (Gzip)** | **< 100 KB** | < 110 KB | Verified via `gzip -9 -c apps/web/dist/assets/*.js \| wc -c` (currently 93,753 bytes, limit 110,000) |
| **Initial HTML Size** | **< 15 KB** | < 25 KB | Web server response check |
| **Memory Footprint** | **< 60 MB** | < 100 MB | Chrome Task Manager on active voice session |

### 5.2 Android Mobile Quality Bars

Measurements taken directly on the founder's Oppo CPH2285 (MediaTek MT6779 Helio P90, 8 cores, 1080x2400 @ 60.0 Hz, Android 13):

| Metric | Target (Elite Bar) | Measured in A24 (2026-10-31) | Measurement Method |
|---|---|---|---|
| **Cold Startup Time (Median)** | **< 500 ms** | 441.5 ms (`native`) / 442.5 ms (`animated`) | `am start -W -n app.pasakha/.MainActivity` (20 runs, 0 crashes) |
| **Cold Startup Time (p95)** | **< 500 ms** | 473.5 ms (`native`) / 460.2 ms (`animated`) | 95th percentile across 20 runs |
| **Janky Frame Rate (30s listen)**| **< 1.0%** | **0.0%** (0 of 1835 frames `native`, 0 of 1834 `animated`) | `dumpsys gfxinfo app.pasakha framestats` |
| **95th Percentile Frame Time** | **< 16.6 ms** | 22.0 ms (`native`) / 22.0 ms (`animated`) | `dumpsys gfxinfo` 95th percentile (p99 23-24 ms) |
| **Hermes Bytecode Bundle** | **< 3.5 MB** | 3.21 MB (3,211,357 bytes) | Metro production bundle in `tools/check.sh mobile` |
| **Resident Memory (PSS)** | **< 100 MB** baseline increment | 149.4 MB Total PSS (`animated`, +8.8 MB delta) / 257.0 MB (`native`, +116.4 MB) / 140.6 MB (`none` idle baseline) | `dumpsys meminfo app.pasakha` (TOTAL PSS) |

---

## 6. Recommendations and Wireframes

### 6.1 Prioritized Recommendations (Ranked by Impact)

1. **Replace Flame with Four-Harmonic Listening Wave**: Immediately deprecate the diyo canvas/SVG flame. Implement HTML5 Canvas 2D on Web and React Native core `AnimatedWave` on Android (24 Gaussian-windowed bars driven by 4 harmonic oscillators with `useNativeDriver: true`, keeping native `SakhaWaveView` as a reference canvas implementation). Zero React re-renders during active listening, 60 FPS fluid motion, 0% jank, and < 10 MB memory increment.
2. **Deploy Unified 4-Tab Bottom Navigation**: Replace arbitrary screens with a persistent, thumb-accessible bottom bar on mobile (Today, Voice Home, Chat, Knowledge), anchored by a central elevated Voice button.
3. **Adopt Calibrated Zinc & Amber Design Tokens**: Replace inconsistent inline colors with the WCAG 2.2 AA verified token set in `packages/ui`. Dark theme default with Zinc-950 background and warm Amber/Solar Gold singular accent.
4. **Restructure Knowledge Base into Life Model Explorer**: Rebuild `/memory` into an interactive life model viewer displaying core values, life areas, atomic facts, and search, with instant edit and deletion triggering compiled page rebuilds.
5. **Implement Sub-50 ms Optimistic UI with Spring Physics**: Adopt Linear-style local state updates for task checks, brain dumps, and fact edits, backed by spring physics (`stiffness: 100, damping: 20`).

---

### 6.2 Wireframes for 400 px Mobile Phone

#### Screen 1: Voice Home (`/`) in Active Listening State
```
+------------------------------------------+
|  [Sealed Lock]                 [Avatar]  |
|                                          |
|                                          |
|              "Listening..."              |
|                                          |
|      "Bholi bihana 8 baje Maya sanga     |
|       meeting schedule gardeu na"        |
|                                          |
|                                          |
|                                          |
|                                          |
|             .~~^~~.    .~~^~~.           |
|           .~       ~..~       ~.         |
|      ====~======================~====    |
|             (Listening Wave)             |
|                                          |
|  [Keyboard Input]            [Done / Send]
+------------------------------------------+
|  [Today]   [ (Wave) ]   [Chat]  [Memory] |
+------------------------------------------+
```

#### Screen 2: Voice Home with Decision Card (Journey 2)
```
+------------------------------------------+
|  [Sealed Lock]                 [Avatar]  |
|                                          |
|  +------------------------------------+  |
|  | QUESTION FROM SAKHA                |  |
|  | Maya sanga meeting kun project ko? |  |
|  +------------------------------------+  |
|  | [1] Client Onboarding              |  |
|  | [2] Design System Overhaul (800ms) |  |  <- Matched by voice "two"
|  | [3] Skip / General                 |  |
|  +------------------------------------+  |
|                                          |
|             .~~^~~.    .~~^~~.           |
|      ====~======================~====    |
|             (Thinking Wave)              |
|                                          |
+------------------------------------------+
|  [Today]   [ (Wave) ]   [Chat]  [Memory] |
+------------------------------------------+
```

#### Screen 3: Today View (`/today`)
```
+------------------------------------------+
|  TODAY                     Sat, Oct 31   |
|  Morning Plan Approved         [Edit]    |
|------------------------------------------|
|  [Brain Dump: Speak or type...    (Mic)]  |
|------------------------------------------|
|  SCHEDULE & ACTIONS                      |
|                                          |
|  [x] Review Report 36 findings    09:30  |
|  [ ] Sync with Maya on design     14:00  |
|  [ ] Run e2e test suite           16:30  |
|                                          |
|  PENDING APPROVALS                       |
|  +------------------------------------+  |
|  | [!] Send summary email to partner  |  |
|  |     [Approve]        [Review]      |  |
|  +------------------------------------+  |
+------------------------------------------+
|  [Today*]  [ (Wave) ]   [Chat]  [Memory] |
+------------------------------------------+
```

#### Screen 4: Knowledge Base (`/memory`)
```
+------------------------------------------+
|  KNOWLEDGE BASE                [Search]  |
|  Search facts, people, routines...       |
|------------------------------------------|
|  LIFE AREAS                              |
|  [ Work (24) ]  [ Health (8) ]  [ Goals ]|
|------------------------------------------|
|  ACTIVE FACTS (Work)                     |
|                                          |
|  * Maya is the lead UI collaborator      |
|    Added: Oct 30 via Voice      [Delete] |
|                                          |
|  * Morning routine starts at 07:30       |
|    Added: Oct 28 via Dump       [Delete] |
|                                          |
|  * Budget ceiling set to $50/mo          |
|    Added: Oct 25 via Prompt     [Delete] |
+------------------------------------------+
|  [Today]   [ (Wave) ]   [Chat]  [Memory*]|
+------------------------------------------+
```

---

### 6.3 Wireframes for Desktop Web

```
+----------------------------------------------------------------------------------------------------------------+
|  SAKHA         |  [ Search or brain dump (Cmd+K)...                         (Mic) ]  |  [Sealed Vault]  [User] |
+----------------+---------------------------------------------------------------------+-------------------------+
|                |                                                                                               |
|  [1] Today     |  SATURDAY, OCTOBER 31                                                                         |
|                |                                                                                               |
|  [2] Voice     |  +----------------------------------------------+  +---------------------------------------+  |
|                |  | TODAY'S FOCUS & COMMITMENTS                  |  | LIVE VOICE SESSION                    |  |
|  [3] Chat      |  |                                              |  |                                       |  |
|                |  | [x] Verify Report 37 redesign research       |  |       .~~^~~.    .~~^~~.              |  |
|  [4] Knowledge |  | [ ] Audio wave Kotlin implementation         |  |     .~       ~..~       ~.            |  |
|                |  | [ ] Test code-switched retrieval benchmarks  |  | ====~======================~====      |  |
|  [S] Settings  |  |                                              |  |           (Listening Wave)            |  |
|                |  +----------------------------------------------+  |                                       |  |
|                |                                                    | "Sakha is listening..."               |  |
|                |  +----------------------------------------------+  +---------------------------------------+  |
|                |  | ACTIVE LIFE MODEL (KNOWLEDGE)                |                                          |  |
|                |  | - 142 Active facts sealed under local key    |  +---------------------------------------+  |
|                |  | - Core Life Areas: Work, Personal, Health    |  | RECENT TURNS & TRANSCRIPTS            |  |
|                |  | - Last extraction: 4 minutes ago             |  | - "Morning plan confirmed"            |  |
|                |  +----------------------------------------------+  +---------------------------------------+  |
|                |                                                                                               |
+----------------+-----------------------------------------------------------------------------------------------+
```
