# 05 - Real-time voice pipeline and client platforms (as of 2026-09-25)

Scope: how Sakha hears and speaks in real time, and which client apps (desktop floating widget, mobile, web) are buildable under 2026 OS rules.
Audience: founder and engineering, for v1 architecture decisions.
Method: web research on 2025-2026 sources, official docs and pricing pages fetched on 2026-09-25 where possible.
Anything marked "(unverified)" comes from memory or a single secondary source and must be checked before building on it.
The shared web search budget ran out mid-research, so the later sections lean on directly fetched official docs, and a few items are flagged.
Personal-data connectors are covered in depth in [06-connectors-and-data.md](06-connectors-and-data.md); section 4 here only covers what the mobile OS itself allows.

## TL;DR

1. A third-party iOS app cannot do an always-on "Hello Sakha" wake word.
   Apple reserves the system wake word for Siri, and the only side-button hook for third-party voice assistants is Japan-only as of the current Apple docs ([Apple](https://developer.apple.com/documentation/appintents/launching-your-voice-based-conversational-app-from-the-side-button-of-iphone)).
   On iOS, Sakha is summoned by Siri App Shortcut phrase, Action Button, Control Center / Lock Screen control, widget, or Live Activity.
2. Android allows a wake word, but only through a microphone foreground service with a permanent notification, started while the app is visible, and at the mercy of OEM battery killers (Xiaomi, Samsung, OnePlus) that dominate South Asia ([Android](https://developer.android.com/develop/background-work/services/fgs/restrictions-bg-start), [dontkillmyapp](https://dontkillmyapp.com/)).
   Sakha can become the default digital assistant (long-press power/home) via `VoiceInteractionService`, but the low-power DSP hotword path is system-only.
3. Desktop is the only platform where the founder's full vision (always-listening floating widget, wake word, global hotkey, active-window context) is technically clean.
   Windows is 77% of desktops in Nepal ([StatCounter, Aug 2026](https://gs.statcounter.com/os-market-share/desktop/nepal)), so ship Windows and macOS first; Linux Wayland is hostile to overlays and global hotkeys.
4. Use a cascaded pipeline (VAD -> streaming STT -> LLM -> streaming TTS) for v1, not speech-to-speech.
   Reasons: Nepali support forces per-language vendor choice, transcripts are the memory substrate, the persona needs one consistent voice, and cascaded measured cheaper at scale ([DestiLabs, Jun 2026](https://www.destilabs.com/blog/ai-voice-agent-benchmark-2026)).
   Keep Gemini Live as a benchmarked alternative "voice front" because it is very cheap and lists Nepali ([Google](https://ai.google.dev/gemini-api/docs/live-guide)).
5. The Antigravity target of 410 ms glass-to-glass is not achievable for a user in Nepal with a cloud brain.
   Realistic target: p50 about 800-900 ms and p95 under 1.6 s from end of user speech to first Sakha audio, with the servers in Mumbai (35 ms ping from Kathmandu, versus 266-371 ms to US cities) ([WonderNetwork](https://wondernetwork.com/pings/Kathmandu)).
6. Nepali is the hard language: several top vendors do not support it (Soniox, Cartesia Sonic 3.6, Sarvam Bulbul TTS, Deepgram Flux, Picovoice languages).
   Nepali-capable options found: STT from Deepgram Nova-3, ElevenLabs Scribe, Sarvam Saaras v3, AssemblyAI, Gemini; TTS from ElevenLabs v3, Gemini TTS, Azure `ne-NP`.
7. Voice minutes are the dominant variable cost.
   A full-duplex conversation costs roughly USD 0.03-0.10 per minute; a "brain dump" (listen only) costs USD 0.002-0.007 per minute.
   Design two modes (Dump and Talk) and meter Talk minutes, or South Asian price points will not cover COGS.
8. Client stack recommendation: Expo (React Native New Architecture) for Android + iOS, Tauri v2 with React for Windows/macOS, a React web app, all sharing one TypeScript core, with LiveKit as the real-time transport and LiveKit Agents (Python) as the voice server in AWS Mumbai.
9. Windows code signing is a real blocker for a Nepal entity: Microsoft Artifact Signing (formerly Trusted Signing) public-trust certificates are only issued to organizations in a short list of countries and to individuals in the US/Canada ([Microsoft Learn](https://learn.microsoft.com/en-us/azure/artifact-signing/quickstart)).
   Plan the legal entity (for example a US or Singapore parent) or a CA-issued certificate early.

## 1. Voice architecture

### 1.1 Two families

Speech-to-speech (S2S) models take audio in and emit audio out from one model.
Current options: OpenAI `gpt-realtime-2.1` and `gpt-realtime-2.1-mini` (July 2026), and the Gemini Live native-audio models ([OpenAI pricing](https://developers.openai.com/api/docs/pricing), [MarkTechPost, 2026-07-06](https://www.marktechpost.com/2026/07/06/openai-gpt-realtime-2-1-mini-reasoning-realtime-api/), [Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing)).
`gpt-realtime-2` launched 2026-05-08 with a 128k context, parallel tool calls, spoken preambles before tool calls, and adjustable reasoning effort ([BuildFastWithAI](https://blog.buildfastwithai.com/openai-gpt-realtime-2-voice-ai-models)).
The 2.1 update cut p95 latency by at least 25% via caching and exposes five reasoning levels, with "low" as the production default ([MarkTechPost](https://www.marktechpost.com/2026/07/06/openai-gpt-realtime-2-1-mini-reasoning-realtime-api/)).
Gemini Live supports 99 languages including Hindi (`hi`) and Nepali (`ne`), switches language mid-conversation, has automatic, hybrid, or manual VAD, and caps audio-only sessions at 15 minutes unless you use session resumption ([Google Live guide](https://ai.google.dev/gemini-api/docs/live-guide)).

Cascaded pipelines chain VAD, streaming STT, a text LLM, and streaming TTS, usually orchestrated by Pipecat or LiveKit Agents.
Most 2026 production voice agents are still cascaded, with S2S growing for short conversational use cases with shallow tool surfaces ([Gradium](https://gradium.ai/content/cascaded-voice-agent-vs-speech-to-speech-2026), [FutureAGI](https://futureagi.com/blog/cascaded-voice-ai-vs-speech-to-speech-2026/)).

### 1.2 Measured latency and cost

DestiLabs measured 10+ production projects in 2026 ([DestiLabs, 2026-06-30](https://www.destilabs.com/blog/ai-voice-agent-benchmark-2026)):

| Architecture | p50 latency | p95 latency | Cost per minute |
|---|---|---|---|
| Speech-to-speech | 540-580 ms | 990-1,070 ms | USD 0.18-0.21 |
| Cascaded STT -> LLM -> TTS | 610-810 ms | 1,140-1,520 ms | USD 0.07-0.13 |
| Fleet median | 680 ms | 1,180 ms | USD 0.105 |

Those costs include telephony, which Sakha does not need, so app-only costs are lower.
OpenAI Realtime is billed per audio token: `gpt-realtime-2.1` is USD 32 per 1M input and USD 64 per 1M output audio tokens, `2.1-mini` is USD 10 and USD 20 ([OpenAI pricing](https://developers.openai.com/api/docs/pricing)).
That is about USD 0.019 per minute listening and USD 0.077 per minute speaking for the full model ([Layer3Labs](https://www.layer3labs.io/guides/openai-realtime-api-pricing)).
Across 4,000 measured sessions, `gpt-realtime-mini` cost USD 0.063-0.146 per minute in production, and audio output was about 80% of the bill ([HackerNoon, 2026-06-11](https://hackernoon.com/openai-realtime-api-pricing-in-2026-real-world-data-from-4000-measured-sessions)).
Gemini Live is far cheaper on paper: USD 3 per 1M audio input and USD 12 per 1M audio output tokens, listed as about USD 0.005 per minute in and USD 0.018 per minute out ([Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing)).
Context tokens (system prompt, memory, history) are billed on top in both cases and dominate long sessions.

Vendor model-latency claims are not user latency.
Cartesia advertises sub-90 ms, but measured streaming latency including network was 166 ms median (Vapi benchmark, June 2026) and about 190 ms per Cartesia's own changelog ([InVideo](https://invideo.io/blog/cartesia-sonic-ai-voice/)).
Gemini Live model processing is often quoted at 100-200 ms (vendor-adjacent, unverified) ([AutoInterviewAI](https://www.autointerviewai.com/blog/google-gemini-live-voice-to-voice-review-2026)).

### 1.3 Latency budget for a user in Kathmandu

Human conversational turn gaps average around 200 ms across languages ([Stivers et al., PNAS 2009](https://www.pnas.org/doi/10.1073/pnas.0903616106)), but users accept 500-1,000 ms from an assistant.
Geography matters more than model choice for Sakha.
Average ping from Kathmandu is 35 ms to Mumbai, 80 ms to Singapore, 210 ms to Frankfurt, and 266-371 ms to US cities ([WonderNetwork](https://wondernetwork.com/pings/Kathmandu)).
A realtime model served from the US adds a full RTT of roughly 300 ms before any model work.

Cascaded budget, voice server in AWS `ap-south-1` Mumbai, end of user speech to first audible Sakha audio:

| Stage | Typical | Notes |
|---|---|---|
| Capture, encode, jitter buffer (client) | 40-80 ms | Opus over WebRTC |
| Uplink Kathmandu -> Mumbai | 20-60 ms | 17 ms one-way backbone plus last mile (unverified for Nepali mobile networks) |
| End-of-turn decision | 150-700 ms | The biggest lever; semantic model vs silence timeout |
| STT finalization | 50-150 ms | Streaming STT already has partials |
| LLM time to first token | 250-600 ms | Fast-tier model; add 150-250 ms if the LLM endpoint is in the US (unverified) |
| TTS time to first audio | 170-280 ms | Cartesia 166-190 ms measured; ElevenLabs v3 Conversational about 280 ms ([ElevenLabs](https://elevenlabs.io/docs/overview/models)) |
| Downlink and playout | 40-80 ms | |
| Total | about 750-1,900 ms | p50 about 850 ms is achievable with tuning |

Rules that follow:
- Host the voice agent in Mumbai, and prefer LLM and TTS endpoints with Indian or Singapore regions.
- Spend engineering on end-of-turn detection, not on shaving 20 ms elsewhere.
- For tool-heavy turns, speak an immediate short acknowledgement ("Okay, checking your calendar") within about 1 s, then stream the result.
  `gpt-realtime-2` does this natively with spoken preambles ([BuildFastWithAI](https://blog.buildfastwithai.com/openai-gpt-realtime-2-voice-ai-models)); in a cascade, emit a templated filler from the orchestrator.

### 1.4 Turn detection, barge-in, echo cancellation

Silence-only VAD endpointing needs 500-800 ms of silence to avoid cutting people off; Google recommends `silenceDurationMs` of 500-800 ms for Gemini Live ([Google](https://ai.google.dev/gemini-api/docs/live-guide)).
Semantic turn detectors decide from content and prosody whether the user is done:
- LiveKit turn detector: a Qwen2.5-0.5B-based text model; multilingual variant supports 14 languages including Hindi but not Nepali, with 50-160 ms latency and about 400 MB RAM ([LiveKit docs](https://docs.livekit.io/agents/logic/turns/turn-detector/)).
  LiveKit reports a 39% relative reduction in false interruptions in v0.4.1-intl, and a 9.9% false-cutoff rate at a 300 ms budget versus 12.9% for Deepgram Flux in its own benchmark (vendor claim) ([LiveKit blog](https://livekit.com/blog/improved-end-of-turn-model-cuts-voice-ai-interruptions-39)).
- Pipecat Smart Turn v3/v3.1: an audio-native model (Whisper Tiny base, about 8M parameters), 23 languages including Hindi, Bengali, and Marathi but not Nepali, 12 ms CPU inference, BSD 2-clause with open weights, data, and training script ([Daily](https://www.daily.co/blog/announcing-smart-turn-v3-with-cpu-inference-in-just-12ms/), [Hugging Face](https://huggingface.co/pipecat-ai/smart-turn-v3)).
  Because training code and data are open, fine-tuning a Nepali variant is feasible once Sakha has consented Nepali audio.
- Deepgram Flux: STT with built-in end-of-turn detection; English at USD 0.0065 per minute, multilingual in 10 languages including Hindi (not Nepali) ([Deepgram pricing](https://deepgram.com/pricing), [Deepgram languages](https://developers.deepgram.com/docs/models-languages-overview)).
- Silero VAD: MIT, about 2 MB, under 1 ms per 30 ms chunk on one CPU thread; the standard on-device VAD ([GitHub](https://github.com/snakers4/silero-vad)).

Barge-in (user interrupts Sakha) needs two things.
First, acoustic echo cancellation so Sakha does not hear itself through the speaker: use the platform voice-processing path (iOS `VoiceProcessingIO`, Android WebRTC AEC, libwebrtc AEC3 on desktop), which the LiveKit client SDKs wire up.
Second, a local VAD on the client that ducks or stops playback immediately and tells the server to cancel generation, so interruption feels instant even with 100+ ms network latency.
The Antigravity draft's "Silero VAD + WebRTC AEC3 + local barge-in" is correct on this point.

### 1.5 STT options (streaming), with South Asian language support

Prices are pay-as-you-go list prices fetched 2026-09-25 unless noted.

| Provider / model | Streaming price | Nepali | Hindi / code-switch | Notes |
|---|---|---|---|---|
| Deepgram Nova-3 | USD 0.0048/min mono, 0.0058/min multilingual (promo) | Yes, Nova-3 only | Yes | ([pricing](https://deepgram.com/pricing), [languages](https://developers.deepgram.com/docs/models-languages-overview)) |
| Deepgram Flux | USD 0.0065/min English | No | Hindi in `flux-general-multi` | Built-in turn detection |
| ElevenLabs Scribe v2 Realtime | USD 0.39/hour (about 0.0065/min) (secondary source) | Marketed ([ElevenLabs](https://elevenlabs.io/speech-to-text/nepali)); docs say 90+ languages | Yes | About 150 ms latency ([ElevenLabs](https://elevenlabs.io/docs/overview/models), [TheRundown](https://www.therundown.ai/tools/scribe-v2-realtime)) |
| AssemblyAI Universal-Streaming | USD 0.15/hour; Universal-3.5 Pro Realtime USD 0.45/hour | Nepali page exists, streaming coverage unclear | Claims 7.69% WER on code-switching benchmark (vendor) | ([pricing](https://www.assemblyai.com/pricing), [Nepali](https://www.assemblyai.com/languages/nepali), [blog](https://www.assemblyai.com/blog/how-accurate-speech-to-text)) |
| Soniox | USD 0.12/hour real-time (about 0.002/min) | No | Hindi, Urdu, Bengali, mid-sentence switching | Cheapest ([pricing](https://soniox.com/pricing), [languages](https://soniox.com/docs/stt/concepts/supported-languages)) |
| Sarvam Saaras v3 | INR 1.25/min listed (about USD 0.014) | Yes, with Nepali-English code-mixing claimed | 22 Indian languages | Sub-250 ms first byte ([Sarvam](https://www.sarvam.ai/apis/speech-to-text/nepali)) |
| OpenAI `gpt-4o-transcribe` / `mini` | USD 0.006 / 0.003 per min | Not verified | Code-switching reported weak (44%+ WER on one vendor benchmark) | ([OpenAI pricing](https://developers.openai.com/api/docs/pricing), [AssemblyAI](https://www.assemblyai.com/blog/how-accurate-speech-to-text)) |
| OpenAI `gpt-realtime-whisper` | USD 0.017/min | Not verified | | Streaming |
| Gemini 3.5 Transcribe Live | about USD 0.005/min in | Live API lists `ne` | Yes | ([Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing)) |
| Whisper large-v3 self-hosted | GPU cost only | Yes, but weak on low-resource languages (unverified) | | Not streaming-native |

No independent, recent Nepali streaming WER comparison across these vendors was found.
The best academic Nepali ASR result found is NepConformer at 23.96% WER and 6.01% CER on its own test set ([Springer](https://link.springer.com/chapter/10.1007/978-981-95-2872-1_13)), which signals that Nepali ASR is still far from English quality.
Action: build a 5-10 hour in-house Nepali and Nepali-English test set (consented recordings from beta users, varied accents and noise) before choosing a vendor, and re-run it quarterly.

### 1.6 TTS options, with South Asian language support

About 900 characters equals one spoken minute ([Puter](https://developer.puter.com/tutorials/elevenlabs-api-pricing/)).

| Provider / model | Price | Approx. per spoken min | Nepali | Hindi | Latency |
|---|---|---|---|---|---|
| Cartesia Sonic 3.6 | Scale plan USD 299 for 8M credits (1 credit per char) | about USD 0.034 | No | Yes, incl. romanized Hindi | 166-190 ms measured ([docs](https://docs.cartesia.ai/build-with-cartesia/tts-models/latest), [pricing](https://www.cartesia.ai/pricing)) |
| ElevenLabs Flash v2.5 | USD 0.05 per 1K chars | about USD 0.045 | No | Yes | about 75 ms model ([docs](https://elevenlabs.io/docs/overview/models)) |
| ElevenLabs v3 / v3 Conversational | USD 0.10 per 1K chars | about USD 0.09 | Yes | Yes | v3 Conversational about 280 ms ([docs](https://elevenlabs.io/docs/overview/models), [AIPricing](https://www.aipricing.guru/ai-voice-tts-api-pricing/)) |
| Gemini 3.8 Flash TTS | USD 9 per 1M audio tokens (through 2026-12-31) | about USD 0.014 at 25 tokens/s | Yes (quality praised in a May 2026 Nepali product migration) | Yes | Not measured here ([Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing), [bishal.io](https://bishal.io/blog/how-i-picked-nepali-voice-for-k-cha-khabar/)) |
| Azure Neural `ne-NP-HemkalaNeural`, `ne-NP-SagarNeural` | about USD 0.04/min per one user | about USD 0.04 | Yes, 2 voices | Yes | Standard neural ([json2video](https://json2video.com/ai-voices/azure/languages/nepali/), [bishal.io](https://bishal.io/blog/how-i-picked-nepali-voice-for-k-cha-khabar/)) |
| Deepgram Aura-2 | USD 0.030 per 1K chars | about USD 0.027 | No | Not verified | ([Deepgram](https://deepgram.com/pricing)) |
| Inworld Realtime TTS-2 / TTS-2 Flash | USD 25 / 15 per 1M chars on demand | about USD 0.023 / 0.014 | "200+ languages" claimed, not verified for Nepali | Not verified | Vendor claims fastest in class ([Inworld](https://inworld.ai/pricing)) |
| OpenAI `gpt-4o-mini-tts` | USD 12 per 1M audio tokens | about USD 0.015 (unverified token rate) | Not verified | Yes | ([OpenAI pricing](https://developers.openai.com/api/docs/pricing)) |
| Sarvam Bulbul v3 | INR 30 per 10K chars | about USD 0.03 | No | Yes, 11 Indian languages | Sub-250 ms ([Sarvam](https://www.sarvam.ai/apis/text-to-speech)) |
| Kokoro-82M (self-host) | Apache 2.0, compute only | near zero | No | 4 Hindi voices, all grade C | Very fast on CPU/GPU ([VOICES.md](https://huggingface.co/hexgrad/Kokoro-82M/blob/main/VOICES.md)) |
| Rime, Hume Octave | Not verified in this session | | | | Check before use |

A May 2026 write-up from a Nepali news product compared ElevenLabs (USD 0.30-0.40/min at their tier), Azure (about USD 0.04/min), and Gemini 3.1 Flash TTS (about USD 0.03/min), and moved to Gemini for a 10x saving with quality it rated excellent ([bishal.io](https://bishal.io/blog/how-i-picked-nepali-voice-for-k-cha-khabar/)).
That is one practitioner's ear, not a benchmark, but it is the most relevant data point found.

Persona consistency matters more than 50 ms.
If Sakha speaks English through Cartesia and Nepali through Azure, the user hears two different people, which damages the "one trusted companion" illusion.
Only a few engines cover English, Hindi, and Nepali with one voice identity: ElevenLabs v3 family and Gemini TTS (and Gemini Live native audio).
Recommendation: choose the persona voice from one of those, benchmark streaming TTFB from Mumbai, and accept a small latency penalty for voice continuity.

### 1.7 Which architecture for Sakha

Arguments for cascaded in v1:
- Language routing: Nepali forces per-language STT/TTS choices that a single S2S vendor cannot guarantee.
- Memory: the knowledge base is built from text; a cascade gives clean transcripts for free, while S2S needs a parallel transcription stream anyway.
- Brain choice: the deep agent (see the LLM and orchestration reports) can be any model; S2S locks the conversational brain to the audio vendor.
- Cost: measured cheaper at scale ([DestiLabs](https://www.destilabs.com/blog/ai-voice-agent-benchmark-2026)), and each component is swappable when prices move.
- Debuggability: every stage is observable and testable.

Arguments for S2S:
- Lower latency floor, better prosody, emotion, and natural backchannels.
- Gemini Live in particular is cheap, lists Nepali, and switches languages mid-conversation ([Google](https://ai.google.dev/gemini-api/docs/live-guide)).

The pattern that reconciles both is OpenAI's "chat-supervisor": a realtime voice model handles the conversational surface while a text model handles complex tool calls and answers ([openai-realtime-agents](https://github.com/openai/openai-realtime-agents)).
For Sakha this means the voice layer is a thin, fast "front" and the deep agent is the "back", connected by a tool call such as `ask_sakha_brain(query)`.
Build the cascade first with that same front/back split, so that swapping the front to Gemini Live later is an adapter change, not a rewrite.

### 1.8 Two voice modes, because of cost

Most of the founder's jobs to be done ("dump thoughts, plans, context") are one-way: the user talks, Sakha listens, acknowledges briefly, and processes asynchronously.
That does not need full-duplex low-latency voice.

| Mode | Pipeline | Approx. COGS per user-minute |
|---|---|---|
| Dump (push-to-talk or wake word, long monologue) | On-device VAD -> streaming STT -> text to agent queue; short text or one-line TTS reply | USD 0.002-0.007 (STT only) |
| Talk (conversation) | Full cascade or S2S with barge-in | USD 0.03-0.10 (STT + LLM + TTS + transport) |

A user who talks 10 minutes a day in Talk mode at USD 0.05 per minute costs about USD 15 per month in voice alone, which breaks a South Asian price point and also contradicts the Antigravity COGS estimate of USD 2.50 for a prosumer.
Meter Talk minutes per plan, default to Dump, and stream silence-free audio only (client VAD gates the uplink).

## 2. Transport

### 2.1 WebRTC vs WebSocket

WebRTC (UDP, Opus, jitter buffer, packet-loss concealment, built-in AEC/AGC/NS in libwebrtc) is the right choice for mobile networks with loss and jitter, which describes most of Nepal.
Raw WebSocket (TCP) streaming of PCM is simpler but suffers head-of-line blocking on lossy links and leaves AEC to you.
Gemini Live's native interface is WebSocket with 16 kHz PCM in and 24 kHz out ([Google](https://ai.google.dev/gemini-api/docs/live-guide)); that is fine server-to-server, but the phone-to-server hop should be WebRTC.
Pattern: client <-WebRTC-> media server/agent in Mumbai <-WebSocket/HTTP-> model vendors.

### 2.2 Frameworks and hosting

| Option | What it is | Price |
|---|---|---|
| LiveKit (OSS SFU + Agents framework) | Apache 2.0 SFU, Python/Node agent framework, turn detector, client SDKs for JS/React, Swift, Android/Compose, Flutter, React Native, Expo, Unity, C++, Rust ([LiveKit SDKs](https://docs.livekit.io/transport/sdk-platforms/)) | Self-host: compute only |
| LiveKit Cloud | Managed SFU and agent hosting | Build free (1,000 agent minutes), Ship USD 50/mo, Scale USD 500/mo; agent session USD 0.01/min; WebRTC participant USD 0.0004-0.0005/min; egress USD 0.10-0.12/GB ([LiveKit pricing](https://livekit.com/pricing)) |
| Pipecat (OSS) | BSD 2-clause Python pipeline framework, 80+ provider integrations, Smart Turn | Self-host: compute only |
| Pipecat Cloud + Daily | Managed Pipecat agents on Daily WebRTC | Agent USD 0.01-0.03/min active; Daily WebRTC voice free for 1:1; Krisp noise cancellation free for first 10k min/month ([Daily](https://www.daily.co/pricing/pipecat-cloud/)) |
| Direct vendor WebRTC | Client connects straight to OpenAI Realtime with an ephemeral key | No media server, but agent logic and memory must live in the client or be relayed; not suitable for Sakha's deep backend |

Recommendation: LiveKit.
It is the only option that gives one vendor-neutral stack from mobile SDK (including Expo) and desktop (Rust SDK) through SFU to agent framework, with a clean path from LiveKit Cloud (fast start) to self-hosting in AWS Mumbai (cost and latency control).
Pipecat is equally good on the server side and more vendor-neutral in pipeline composition; a team that prefers it can run Pipecat agents over LiveKit transport.
Verify whether LiveKit Cloud has an India region before relying on it (unverified); if not, self-host the SFU and agents in `ap-south-1` from day one.

## 3. Wake word "Hello Sakha"

### 3.1 Engines

| Engine | License / price | Platforms | Notes |
|---|---|---|---|
| Picovoice Porcupine v4 (Dec 2025) | Apache 2.0 SDK but requires a Picovoice AccessKey; free tier exists; commercial pricing is not published (pricing page is a sales form as of 2026-09-25) | iOS 16+, Android, Web (WASM), macOS, Windows, Linux, RPi, MCU | Custom wake words via self-service Console; 9 languages, no Hindi/Nepali ([GitHub](https://github.com/Picovoice/porcupine), [pricing](https://picovoice.ai/pricing/)) |
| openWakeWord | Code Apache 2.0; bundled pre-trained models CC BY-NC-SA 4.0 (non-commercial) | Linux, Windows; no official mobile build, ONNX/TFLite models portable | Train custom words from synthetic TTS data plus about 30,000 hours of negative data; targets under 5% false reject and under 0.5 false accepts per hour; last release v0.6.0 Feb 2024 ([GitHub](https://github.com/dscripka/openWakeWord)) |
| microWakeWord | Open source, early release | ESP32-class microcontrollers (ESPHome) | Relevant only if Sakha ever ships hardware ([GitHub](https://github.com/kahrendt/microWakeWord)) |

"Hello Sakha" is an English carrier word plus a Sanskrit/Nepali/Hindi name, so it works in English-only engines, but three risks are specific to South Asia:
- Accent coverage: synthetic training voices (Piper and similar) under-represent Nepali and Indian English accents, so false rejects will be high until real consented samples are added.
- False accepts from everyday speech: "sakha" is close to very common Nepali forms such as "sakchha" (can do) and Hindi "shakha", and "hello" is frequent on phone calls; the two-word phrase helps but must be tested on real Nepali and Hindi conversational audio (reasoned risk, not measured).
- Licensing: do not ship openWakeWord's bundled models commercially; train your own and check the licenses of the synthetic voices and negative datasets used.

Recommendation: prototype with openWakeWord (own trained model, ONNX) on desktop and Android, keep Porcupine as a paid fallback if accuracy is not good enough, and collect a consented "Hello Sakha" dataset from beta users (target 1,000+ speakers).
Always run a second-stage verifier (a slightly larger model or a short STT check of the first 1.5 s) on the server or device before opening a full session, to cut false accepts.

### 3.2 iOS: always-on wake word is not possible

Apple reserves the system wake word layer for Siri; a third-party app can only listen while it has an active audio session ([Picovoice, 2026](https://picovoice.ai/blog/ios-speech-recognition/)).
Keeping an audio session alive in the background just to listen for a wake word relies on the `audio` background mode, and Apple rejects apps that declare it without a real persistent audio feature under Guideline 2.5.4 (a July 2026 rejection was reported; unverified).
Even when it technically runs, iOS shows the orange microphone indicator the whole time, and the session is killed when another app takes audio.
Background audio is legitimate for continuing an active conversation after the user locks the phone, the way voice-mode chat apps do.

What Sakha can use on iOS 26/27 instead:
- Siri App Shortcuts via App Intents ("Hey Siri, talk to Sakha" or "Hey Siri, Sakha brain dump"), which opens the app straight into a listening scene; WWDC26 added custom dialog responses, mid-intent clarification questions, and on-screen awareness for App Intents ([WWDC26 session 343](https://developer.apple.com/videos/play/wwdc2026/343/)).
- One App Intent surfaced as an Action Button action, a Control Center control, a Lock Screen control, and an interactive widget (iOS 18+) ([Blake Crosley](https://blakecrosley.com/blog/ios-26-widget-and-control-surface)).
- `AudioRecordingIntent` (iOS 18+): an intent that starts audio recording and shows the system recording indicator; you must start a Live Activity when recording begins and keep it while recording ([Apple](https://developer.apple.com/documentation/appintents/audiorecordingintent)).
  This is the closest thing to "tap the Action Button and Sakha is listening" without opening the full app (whether capture can begin fully from the Lock Screen needs a device test).
- Live Activity and Dynamic Island showing the waveform and state during a session.
- Side button replacement for voice assistants: Japan only, requires the `com.apple.developer.side-button-access.allow` entitlement and an Apple Account region of Japan plus physical presence in Japan ([Apple](https://developer.apple.com/documentation/appintents/launching-your-voice-based-conversational-app-from-the-side-button-of-iphone), [9to5Mac](https://9to5mac.com/2025/11/17/iphone-replace-siri-side-button-japan-ios-26-2/)).
- iOS 27 "Extensions" (iOS 27 shipped 2026-09-14): Bloomberg-sourced reporting says users can route Siri and Apple Intelligence requests to installed third-party AI apps such as Claude or Gemini ([MacRumors, 2026-05-05](https://www.macrumors.com/2026/05/05/ios-27-third-party-chatbots-apple-intelligence/), [Wikipedia](https://en.wikipedia.org/wiki/IOS_27)).
  Whether a small app like Sakha can register as an Extension provider, and in which countries, was not verified; Apple's new Siri AI is also unavailable in the EU and China at launch ([Wikipedia](https://en.wikipedia.org/wiki/IOS_27)).
  Track it: if open to all developers, "Hey Siri, ask Sakha" becomes much more natural.

### 3.3 Android: possible, with costs

- Microphone foreground service: needs `FOREGROUND_SERVICE_MICROPHONE` and granted `RECORD_AUDIO`, and a visible notification while recording ([Android](https://developer.android.com/develop/background-work/services/fgs/service-types)).
- It cannot be started from the background (including `BOOT_COMPLETED`), because `RECORD_AUDIO` is a while-in-use permission; exemptions include starts from an app widget or notification interaction and from the `VoiceInteractionService` provider app ([Android](https://developer.android.com/develop/background-work/services/fgs/restrictions-bg-start)).
  So after a reboot or an OEM kill, the user must reopen Sakha, tap its widget, or tap its notification before the wake word works again.
- Android 15 blocks microphone FGS from `BOOT_COMPLETED` and requires apps to be top app or run a foreground service to request audio focus ([Android 15](https://developer.android.com/about/versions/15/behavior-changes-15)).
- Android 16 applies job runtime quotas even to jobs running alongside a foreground service ([Android 16](https://developer.android.com/about/versions/16/behavior-changes-all)); do not put wake-word processing in jobs.
- Play Console requires declaring every FGS type with justification and often a demo video ([Android 14 FGS](https://developer.android.com/about/versions/14/changes/fgs-types-required)).
- OEM battery managers kill background services aggressively, with Huawei, Xiaomi, OnePlus, and Samsung ranked worst ([dontkillmyapp](https://dontkillmyapp.com/)); these are the phones South Asian users carry, so onboarding must walk users through battery-optimization exemptions per OEM.
- Battery: continuous CPU wake-word inference on the application processor costs a few percent of battery per day for small models (unverified; measure on a Redmi-class device before promising "always on").

Default digital assistant:
- A third-party app that implements `VoiceInteractionService` can be chosen by the user as the default digital assistant app, and then handles the long-press power/home assist gesture ([Android](https://developer.android.com/reference/android/service/voice/VoiceInteractionService)).
  Several AI apps ship this today (Perplexity, ChatGPT; unverified in this session).
- The always-on hardware hotword path (`AlwaysOnHotwordDetector`, `HotwordDetectionService`) needs `CAPTURE_AUDIO_HOTWORD` / `MANAGE_HOTWORD_DETECTION`, which are privileged permissions for system or OEM-preloaded apps only ([Android](https://developer.android.com/reference/android/service/voice/VoiceInteractionService)).
- Being the assistant also exempts Sakha from the microphone FGS background-start restriction, which is a strong reason to implement it.

Recommendation for Android: implement the assistant role (long-press power = Sakha), a home-screen widget and Quick Settings tile, and an opt-in "Hello Sakha" mode via microphone FGS with an honest battery warning.

### 3.4 Desktop

Wake word runs fine on desktop CPUs (openWakeWord runs 15-20 models on one Raspberry Pi 3 core ([GitHub](https://github.com/dscripka/openWakeWord))).
Make it opt-in, keep detection fully on-device, show a clear listening indicator in the widget, and never upload audio before the wake word plus verifier fires.
macOS and Windows both show system microphone-in-use indicators, which users will notice all day; offer the global hotkey as the default and the wake word as an option.

### 3.5 Privacy implications

An always-listening companion is the category most likely to trigger user distrust and regulator attention.
Principles: on-device detection only, a short rolling buffer in RAM only, a visible state indicator, a hardware-style mute (hotkey and tray toggle), and an audit view of every activation with the option to delete it.
Accidental activations must not be stored in long-term memory unless the user confirms.

## 4. What mobile apps can actually read (OS level)

Short version: neither mobile OS lets Sakha read Instagram follows, YouTube history, or Chrome history.
Detailed connector options are in [06-connectors-and-data.md](06-connectors-and-data.md).

### 4.1 iOS

- Screen Time (`FamilyControls`, `DeviceActivity`): the report extension "runs in a sandbox" that "prevents your extension from making network requests or moving sensitive content outside the extension's address space", and data is only provided after Family Controls authorization ([Apple](https://developer.apple.com/documentation/deviceactivity/deviceactivityreport)).
  Sakha can display usage to the user and set shields, but cannot learn from usage server-side; the distribution entitlement also requires Apple approval (unverified for 2026 process).
- No browsing history, no other apps' content, no notification content from other apps.
- Location: "When In Use" or "Always" with visits and significant-change monitoring is allowed, with blue-bar and periodic "keep allowing" prompts (standard behavior, unverified details for iOS 27).
- HealthKit: allowed with purpose strings; health data cannot be used for advertising or sold (App Review rules, unverified wording).
- Contacts (iOS 18 added limited contact access), Calendar and Reminders (EventKit full or write-only access), Photos (limited library picker): all user-granted and fine for relationship and planning features.

### 4.2 Android

- `UsageStatsManager`: per-app foreground time and lifecycle events after the user enables "Usage access" manually in Settings; no in-app content such as URLs or videos ([Android](https://developer.android.com/reference/android/app/usage/UsageStatsManager)).
- Accessibility Service: Google Play forbids non-accessibility apps from using it for autonomous behavior; the policy says "any use of the Accessibility API that enables an app to autonomously initiate, plan, and execute actions or decisions is strictly prohibited", and assistants are named as apps that may not pose as accessibility tools ([Play policy](https://support.google.com/googleplay/android-developer/answer/10964491)).
  Do not build Sakha's data collection or phone automation on it.
- Notification listener: can read notification text from other apps after the user grants special access; powerful for reminders and relationship signals, but a policy-sensitive permission that needs a prominent disclosure (policy details unverified).
- Chrome history: no API for third-party apps (the old bookmarks/history permission was removed in Android 6.0; from memory).
- Background location: separate permission, Play declaration, and review; use only if a concrete feature needs it (places visited for weekly review).
- Health Connect, contacts, calendar, media: user-granted, workable.

### 4.3 Platform-neutral paths to the founder's "gradual discovery" data

- Instagram: no consumer API since 2024-12-04; the replacements only serve professional accounts ([Meta](https://developers.facebook.com/blog/post/2024/09/04/update-on-instagram-basic-display-api/)).
  Path: user uploads their "Download your information" export.
- YouTube watch history and Chrome history: Google's Data Portability API is the only official server-side path and is limited to EEA/UK users per sibling research ([06](06-connectors-and-data.md), [Google policy](https://developers.google.com/data-portability/policy)).
  Path: Google Takeout upload, or a Sakha browser extension using the `chrome.history` permission on desktop.
- Desktop is the richer sensor: a browser extension plus the desktop app's active-window context gives far more signal than any phone API, with clear consent.

## 5. Desktop: the floating widget

### 5.1 Requirements that drive the choice

- Always-on-top, small, transparent or rounded widget that must not steal keyboard focus from the app the user is working in (the Grammarly feel).
  On macOS that means a non-activating `NSPanel`; on Windows `WS_EX_NOACTIVATE | WS_EX_TOPMOST | WS_EX_TOOLWINDOW`.
- Global hotkey, system tray/menu bar, autostart, single instance, auto-update.
- Low idle RAM and CPU, because it runs all day.
- Reliable microphone capture with echo cancellation, plus optional wake word.
- Read active app and window context (with permission) to make Sakha context-aware.

### 5.2 Tauri v2 vs Electron vs native

| | Tauri v2 | Electron | Native (Swift/AppKit + WinUI/Win32) |
|---|---|---|---|
| Rendering | System webview (WebView2 on Windows, WKWebView on macOS, WebKitGTK on Linux) ([Tauri](https://v2.tauri.app/start/)) | Bundled Chromium | Native |
| Size / idle RAM | Minimal app under 600 KB ([Tauri](https://v2.tauri.app/start/)); low RAM | Large installer and higher idle RAM (typically 100+ MB installer; unverified) | Smallest |
| Mic in webview | Historically buggy: open issues on iOS mic access and macOS permission prompts; a Linux WebKitGTK `getUserMedia` failure was fixed ([Tauri issues](https://github.com/tauri-apps/tauri/issues?q=getUserMedia+microphone)) | Consistent Chromium WebRTC and AEC | Best |
| Global hotkey | Plugin supports Windows, macOS, Linux, but Linux is X11 only ([global-hotkey](https://github.com/tauri-apps/global-hotkey)) | Uses the XDG GlobalShortcuts portal on Wayland with a user consent dialog ([Electron](https://www.electronjs.org/docs/latest/api/global-shortcut)) | Per-OS APIs |
| Transparency on macOS | Needs `macOSPrivateApi` for transparent background ([Tauri config](https://v2.tauri.app/reference/config/)); private API use blocks Mac App Store (unverified) | Works | Works |
| Non-activating panel | Via Rust access to native window handle or community plugins (for example tauri-nspanel; unverified maturity) | Possible with native addons | First-class |
| Code sharing | Any web framework; Rust core | JS/TS everywhere | None with mobile |

Recommendation: Tauri v2, with two amendments to the Antigravity plan.
First, do audio in Rust, not in the webview: use the LiveKit Rust SDK (libwebrtc with AEC3) for capture, AEC, and transport, so the webview only draws the UI and webview mic bugs do not matter.
Second, use React (not Svelte 5) for the UI so components, hooks, and state logic can be shared with the React web app and, at the logic level, with React Native.
Write a small native shim per OS (Swift for `NSPanel` and Accessibility, Win32 for window styles and UI Automation) behind Tauri commands.
Electron is the fallback if the team hits too many webview inconsistencies; it costs RAM but buys Chromium parity and Wayland hotkeys.

### 5.3 Reading context from the active window

- macOS: `NSWorkspace.frontmostApplication` for the app name without special permission; `AXUIElement` for focused window title, selected text, and UI tree after the user grants Accessibility permission (`AXIsProcessTrustedWithOptions`); reading other apps' window titles via `CGWindowListCopyWindowInfo` requires Screen Recording permission since macOS 10.15 (from memory, verify on macOS 26).
  Accessibility-based apps generally ship outside the Mac App Store because of sandbox limits (unverified for 2026).
- Windows: `GetForegroundWindow` and `GetWindowText` need no permission; UI Automation gives richer content.
- Linux Wayland: by design no global window introspection; GNOME's Mutter does not implement `wlr-layer-shell`, so overlay panels are compositor-specific ([wayland.app](https://wayland.app/protocols/wlr-layer-shell-unstable-v1)).
- Policy: context capture is opt-in per app, with a denylist default for password managers, banking, and private browsing windows.

### 5.4 Signing, notarization, distribution

- macOS: Apple Developer Program (USD 99 per year, from memory), Developer ID signing, hardened runtime with the audio-input entitlement, and notarization; distribute as a signed DMG outside the Mac App Store.
- Windows: Microsoft Artifact Signing (the renamed Trusted Signing) issues public-trust certificates only to organizations in the US, Canada, EU, UK, Australia, New Zealand, Japan, South Korea, Singapore, Switzerland, Norway, and Israel, and to individual developers in the US or Canada; it needs a paid Azure subscription and does not issue EV certificates ([Microsoft Learn quickstart](https://learn.microsoft.com/en-us/azure/artifact-signing/quickstart), [FAQ](https://learn.microsoft.com/en-us/azure/artifact-signing/faq)).
  A Nepal-registered company or individual is not eligible.
  Options: sign through a foreign parent entity (common anyway for fundraising), buy an OV certificate from a public CA with a cloud or hardware key (a few hundred USD per year; unverified), or ship through the Microsoft Store as MSIX, where the Store signs the package (unverified for current individual-account terms).
  SmartScreen warnings fade as the file builds download reputation ([FAQ](https://learn.microsoft.com/en-us/azure/artifact-signing/faq)).
- Auto-update: Tauri's updater plugin with signed update manifests; staged rollouts from your own CDN.
- Linux: AppImage or Flatpak later; low priority (2.6% of Nepali desktops) ([StatCounter](https://gs.statcounter.com/os-market-share/desktop/nepal)).

## 6. Mobile framework choice

Market reality: Android is 74.5% of mobile in Nepal and 92.8% in India (Aug 2026) ([StatCounter Nepal](https://gs.statcounter.com/os-market-share/mobile/nepal), [StatCounter India](https://gs.statcounter.com/os-market-share/mobile/india)).
iOS users are fewer but likely over-represent paying subscribers (unverified), so iOS cannot be skipped for long.

Audio-heavy features need native code no matter what: audio session and AEC config, wake-word FGS, App Intents (Swift in the app target), Live Activities, Android widgets and Quick Settings tile, `VoiceInteractionService`.
So the question is which framework makes the other 80% (UI, state, sync, API client, onboarding, chat) cheapest while keeping native escape hatches easy.

| Option | For | Against |
|---|---|---|
| Expo / React Native (New Architecture) | One TypeScript codebase shared with the web app and Tauri desktop UI logic; Expo Modules API makes Swift/Kotlin modules straightforward; `expo-widgets` builds iOS home widgets and Live Activities from TypeScript via Expo UI SwiftUI components in SDK 57 ([Expo](https://docs.expo.dev/versions/latest/sdk/widgets/)); LiveKit ships RN and Expo SDKs ([LiveKit](https://docs.livekit.io/transport/sdk-platforms/)); OTA updates | Android widgets still native (Glance) or community libs; performance ceiling below native (irrelevant for this UI) |
| Flutter | Excellent UI performance, strong LiveKit Flutter SDK, popular with developers in Nepal (unverified) | Dart shares nothing with the web and desktop TypeScript code; widgets, Live Activities, App Intents still native |
| Kotlin Multiplatform (+ Compose Multiplatform) | Best Android-native feel, shared Kotlin logic | Second language family vs a TypeScript web/desktop stack; iOS UI tooling less mature (unverified) |
| Fully native (Swift + Kotlin) | Best audio and OS integration | Two full teams for a UI that is mostly chat and lists |

Recommendation: Expo (React Native New Architecture), with a monorepo sharing TypeScript packages (API client, sync, state machines for voice sessions, design tokens, i18n incl. Nepali/Devanagari) across mobile, web, and desktop UI.
Write the audio engine, wake word service, assistant role, and App Intents as first-party native modules from the start rather than hunting community packages.
Nitro Modules (Margelo) are a fine way to write fast native bindings, but they are an implementation detail, not an architecture decision.

## 7. Critique of the Antigravity voice and client choices

| Antigravity choice | Verdict | Why |
|---|---|---|
| 410 ms glass-to-glass target | Unrealistic for Nepal | Measured production S2S p50 is 540-580 ms in markets near the servers ([DestiLabs](https://www.destilabs.com/blog/ai-voice-agent-benchmark-2026)); US-hosted models add about 300 ms RTT from Kathmandu ([WonderNetwork](https://wondernetwork.com/pings/Kathmandu)). Target p50 about 850 ms, p95 under 1.6 s, with instant local barge-in and filler acknowledgements. |
| Dual engine (Gemini Live / OpenAI Realtime for banter, Deepgram -> fast LLM -> Cartesia for tool mode) | Over-engineered for v1, and wrong vendors for Nepali | Two engines mean two prompt stacks, two context-sync paths, and two different voices for one persona. Deepgram Flux and Cartesia do not support Nepali. Build one cascade with a front/back split and treat an S2S front as a later swap. |
| Silero VAD + WebRTC AEC3 + local barge-in | Correct | Standard and necessary. |
| Tauri v2 desktop | Correct, with amendments | Keep audio in Rust (LiveKit Rust SDK), not the webview; use React instead of Svelte for sharing; add native shims for non-activating panels; plan Wayland as best-effort. |
| Svelte 5 UI | Change to React | Svelte is fine technically, but it blocks sharing with React Native and a React web app. |
| React Native (New Arch + Nitro) or KMP | Choose Expo RN | Expo SDK 57 covers iOS widgets and Live Activities; LiveKit supports Expo; TypeScript sharing across all clients. KMP only if the team is Kotlin-first. |
| Implicit assumption of a wake word everywhere | Wrong on iOS, conditional on Android | See section 3. |
| "Mobile" in the last 4-week phase of a 16-week plan | Wrong order for South Asia | Android is where the users are; ship Android no later than desktop. |

## 8. Recommended v1 architecture

### 8.1 Platforms and order

1. Android app (Expo) and Windows desktop widget (Tauri), in parallel, plus a web app for onboarding, settings, and memory review.
2. macOS widget (same Tauri codebase, native panel shim) shortly after.
3. iOS app from the same Expo codebase, with Siri App Shortcuts, Action Button / Control Center control, widgets, and Live Activity instead of a wake word.
4. Linux (X11 first) and a browser extension for history and context as opt-in power features.

### 8.2 Components

Client (all platforms):
- LiveKit client SDK (Expo on mobile, Rust on desktop, JS on web) over WebRTC with Opus.
- Platform voice processing for AEC/NS/AGC; Silero VAD on-device to gate uplink and to trigger instant barge-in.
- Modes: Dump (default, STT-only) and Talk (full duplex, metered).
- Invocation: desktop global hotkey (default) plus opt-in openWakeWord "Hello Sakha"; Android assistant role, widget, Quick Settings tile, opt-in wake-word FGS; iOS App Intents surfaces.
- UI: waveform, live transcript, and a visible listening indicator; text input always available.

Voice server (AWS `ap-south-1` Mumbai):
- LiveKit SFU (LiveKit Cloud to start if it has a nearby region, otherwise self-hosted) and LiveKit Agents in Python.
- Turn detection: Silero VAD plus LiveKit multilingual turn detector for English/Hindi; silence timeout about 600-700 ms for Nepali until a fine-tuned Smart Turn or LiveKit model exists.
- STT router by detected or preferred language: Deepgram Nova-3 multilingual for English/Hinglish; for Nepali and Nepali-English, pick between ElevenLabs Scribe v2 Realtime, Sarvam Saaras v3, Deepgram Nova-3, and Gemini Transcribe Live after the in-house benchmark.
- Voice front LLM: a fast, low-TTFT model with a short persona prompt and a single `ask_sakha_brain` tool into the deep agent (chat-supervisor pattern); model choice per the LLM research report.
- TTS: one persona voice across English, Hindi, and Nepali, chosen from ElevenLabs v3 Conversational and Gemini Flash TTS after a streaming TTFB test from Mumbai; Cartesia Sonic 3.6 only if Sakha drops Nepali voice output.
- Transcripts and audio-derived events go to the memory pipeline; raw audio is not retained by default.

Experiments behind flags:
- Gemini Live as the Talk-mode front (cost and naturalness A/B, including Nepali).
- `gpt-realtime-2.1-mini` as a front for English-heavy users.

### 8.3 Success criteria for v1 voice

- Talk mode: p50 under 900 ms and p95 under 1,600 ms end-of-speech to first audio, measured from real devices in Kathmandu on Ncell and NTC mobile data and on home fibre.
- False cutoffs under 5% of turns; barge-in stop latency under 200 ms.
- Nepali and Nepali-English WER on the in-house set tracked per vendor, with a target set after the first benchmark.
- Wake word (desktop and Android): under 0.5 false accepts per 24 h of household audio and under 10% false rejects on the beta speaker set.
- Voice COGS: Dump under USD 0.01 per minute, Talk under USD 0.06 per minute all-in.

## 9. Platform risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| iOS never allows third-party wake words | Core "Hello Sakha" promise fails on iPhone | Position invocation per platform; lean on App Intents, Action Button, controls, widgets; track iOS 27 Extensions and any expansion of side-button access beyond Japan |
| App Review rejects background audio or always-listening behavior | iOS launch delay | Only use background audio for an active user-started session; no idle listening |
| Android OEM battery killers stop the wake-word service | Wake word silently dies on Xiaomi/Samsung/OnePlus | Assistant role (long-press power) as primary; per-OEM onboarding for battery exemption; widget and notification restart paths; health check notification |
| Play policy on Accessibility, FGS types, notification access, background location | Store rejection or removal | Never use Accessibility for automation or harvesting; declare FGS microphone honestly with a demo video; request sensitive permissions only behind concrete features; prominent disclosures |
| New Play personal accounts need 12 testers for 14 days before production ([Google](https://support.google.com/googleplay/android-developer/answer/14151465)) | Launch delay | Register an organization account, or start closed testing early |
| Nepali STT/TTS quality is weak or vendor drops Nepali | Poor experience for the home market | Multi-vendor router, in-house benchmark, abstraction layer; long-term fine-tune an open model (Whisper-class) on consented data |
| Voice COGS exceed subscription revenue | Negative margins | Dump vs Talk modes, metered Talk minutes, client-side VAD gating, cheapest capable vendors, S2S only where cheaper |
| Latency from US-hosted models | Sluggish feel | Mumbai media and agent servers; prefer vendors with Asian regions; filler acknowledgements and streaming everything |
| Windows signing unavailable to a Nepal entity | SmartScreen scares users away | Foreign parent entity for Artifact Signing, or a CA-issued OV certificate, or Microsoft Store MSIX |
| Webview audio bugs in Tauri | Broken mic on some OS versions | Audio in Rust via LiveKit Rust SDK; Electron as fallback |
| Wayland blocks overlays and global hotkeys | Poor Linux experience | Treat Linux as best-effort; tray-first UI; XDG portal shortcuts later |
| Wake word false accepts from Nepali/Hindi speech ("sakchha", "shakha") | Accidental recordings, privacy incidents | Two-stage verification, real Nepali negative data, never persist un-confirmed activations |
| Privacy backlash from always-on mic and context capture | Trust and regulatory risk | Opt-in, on-device detection, visible indicators, per-app denylist, activation audit log |
| Vendor model churn (realtime and TTS models change every few months) | Rework | Keep every vendor behind an adapter; re-run benchmarks quarterly |

## Open questions to verify next

- LiveKit Cloud region availability in India and data transfer pricing from Mumbai.
- Whether iOS 27 Extensions are open to any developer, and whether `AudioRecordingIntent` can start capture from the Lock Screen without unlocking.
- Actual streaming TTFB from Mumbai for ElevenLabs v3 Conversational and Gemini Flash TTS in Nepali.
- Porcupine commercial pricing for a consumer app at scale.
- Current Microsoft Store individual developer terms for Nepal and MSIX signing behavior.
- Battery drain of openWakeWord on a mid-range Android phone over 24 h.
