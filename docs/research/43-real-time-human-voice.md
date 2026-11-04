# 43. Real-time human voice: Gemini Live, streaming speech, and knowing when the person has finished

Written 2026-11-03 by Claude, the day of the founder's order [A-93](../plan/open-questions.md): Sakha uses Gemini models for voice, opens in voice, listens on a tap, and should sound like a real person in Nepali, English and the two mixed, in real time.
This is the sourced record of how to get there.
[Report 36](36-speech-that-feels-human.md) (hearing, voices, the three shapes of talking), [report 35](35-voice-home-design.md) (states, choices, devices' own voices) and [report 42](42-gemini-speech-on-the-free-keys.md) (the free keys' terms and the measured slowness) are not repeated; this report adds the live, streaming half.
Every external fact below was read on 2026-11-03 from the page linked beside it ("checked 2026-11-03" applies to every link in this report unless a line says otherwise).
Google's `ai.google.dev/gemini-api/docs/...` pages now answer 301 to `aistudio.google.com/docs/...` (as report 42 found); the links below are where the text lives now.
No model was called and no key was used for this report.

## 1. Where we start (read from the code on 2026-11-03)

- Hearing: the phone records 16 kHz mono AAC (`VOICE_RECORDING_OPTIONS` in `apps/mobile/src/voice/listen.ts`), the web records webm; at a 400 ms pause (`EARLY_MS`) what was said so far is sent early, and the clip ends after 1.2 s of quiet (`SILENCE_MS`), or after 600 ms when the words heard so far sound finished (`soundsFinished` and `SETTLED_MS` in `packages/ts-core/src/turn.ts`).
- The whole clip is then uploaded to `POST /v1/voice` and heard by `gemini-3.1-flash-lite`, then Groq Whisper ([speech.py](../../packages/core-py/src/pa_sakha_core/speech.py)).
- Thinking: the chat turn already streams its text as server-sent events (`POST /v1/chat/stream`, `services/api/src/pa_sakha_api/routes/chat.py`), and the voice home speaks each sentence as soon as it is written.
- Speaking: each sentence is one request to `POST /v1/voice/speech`, said by `gemini-3.8-flash-tts` in the voice Aoede and returned whole as MP3 ([speaking.py](../../packages/core-py/src/pa_sakha_core/speaking.py)); the device's own voice is the fallback.
- Measured on the free keys (report 42 section 4): 2 to 8 s to hear a clip, 3 to 5 s to say one sentence, frequent 429 and 503.
- So the first sound after the person stops comes 5 to 13 s later plus the turn's own time to its first sentence, against ADR 0007's target of p50 under 900 ms and p95 under 1.6 s ([ADR 0007](../adr/0007-voice-architecture.md)).
- No streaming audio exists anywhere: no WebSocket route, no PCM capture, no streamed playback, no barge-in.

Most of the delay is waiting for whole things: a whole clip before hearing starts, a whole sentence of audio before the first sound.
Streaming removes those waits; it does not need a new provider.

## 2. The Gemini Live API (checked 2026-11-03)

### 2.1 What it is and which models exist

- A "Stateful WebSocket connection (WSS)"; input audio is "raw 16-bit PCM audio, 16kHz, little-endian", output "raw 16-bit PCM audio, 24kHz, little-endian" ([Live API overview](https://aistudio.google.com/docs/live-api)).
- The endpoint is `wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent` with an API key, or `...BidiGenerateContentConstrained` with an ephemeral token as `access_token`; the first message must be the setup (model, `responseModalities`, `systemInstruction`) ([WebSocket tutorial](https://aistudio.google.com/docs/live-api/get-started-websocket)).
- Two architectures are described: server-to-server ("Your backend connects to the Live API over WebSockets and forwards client stream data") and client-to-server, which "generally offers better performance for streaming audio and video" and should use ephemeral tokens in production ([Live API overview](https://aistudio.google.com/docs/live-api)).

| Model id | Status ([deprecations](https://aistudio.google.com/docs/deprecations), [models](https://aistudio.google.com/docs/models)) | Notes |
|---|---|---|
| `gemini-3.8-live` | GA, released 2026-09-15, no shutdown date | Native audio in and out; 131,072 tokens in, 65,536 out; function calling, Search grounding, thinking ("interleaved reasoning") ([model page](https://aistudio.google.com/docs/models/gemini-3.8-live)) |
| `gemini-3.8-live-extended-thinking` | GA, released 2026-09-15 | Background reasoning at `low`, `medium` or `high`; function calls only non-blocking ([capabilities](https://aistudio.google.com/docs/live-api/capabilities)) |
| `gemini-3.5-transcribe-live` | GA, August 2026 | Speech to text only, over the same Live connection ([Live Transcribe](https://aistudio.google.com/docs/live-api/live-transcribe)) |
| `gemini-3.5-live-translate-preview` | Preview, June 2026 | Speech-to-speech translation; not for us |
| `gemini-3.1-flash-live-preview` | Preview, shutdown 2026-11-17, replacement `gemini-3.8-live` | "Legacy Live API preview model" |
| `gemini-2.5-flash-native-audio-preview-12-2025` | Preview, shutdown 2026-11-17 | The only Live model with affective dialog; 2.5 access "limited to existing users" ([models](https://aistudio.google.com/docs/models)) |
| `gemini-live-2.5-flash-preview`, `gemini-2.0-flash-live-001` | Shut down 2025-12-09 | Replaced by `gemini-3.8-live` |

- Half-cascade against native audio: no page read on 2026-11-03 uses the word "half-cascade" ([capabilities](https://aistudio.google.com/docs/live-api/capabilities), [models](https://aistudio.google.com/docs/models), [deprecations](https://aistudio.google.com/docs/deprecations)).
  Every Live model still served speaks with native audio: "Native audio output models support only the AUDIO response modality", and text comes back only as a transcription of what was said ([capabilities](https://aistudio.google.com/docs/live-api/capabilities)).
  So a Live model cannot give us text first and voice second; whoever wants the words reads `outputAudioTranscription`.
  Which of the shut-down models were the half-cascade ones is not stated on the pages read (section 11).
- In two weeks only the 3.8 Live family will remain for speech in and out; anything built on `gemini-3.1-flash-live-preview` now would have to move by 2026-11-17.

### 2.2 The free tier

- Price ([pricing](https://aistudio.google.com/docs/pricing)): the 3.8 Live models are "Free of charge" on the free tier for input and output; on the paid tier audio in is $3.00 per 1M tokens ($0.005 a minute) and audio out $12.00 per 1M ($0.018 a minute), text out $4.50 per 1M.
  `gemini-3.5-transcribe-live` is also free on the free tier; paid, $3.50 per 1M audio tokens in ($0.005 a minute).
- Use of content: "Used to improve our products: Yes" on the free tier and "No" on the paid tier for all of these (same page); A-93 accepted that, as report 42 records.
- Rate limits: Google's rate-limit page names no Live figures and sends the reader to each project's AI Studio page ([rate limits](https://aistudio.google.com/docs/rate-limits)).
  A person answering on Google's forum on 2026-07-13 wrote "We currently do not guarantee support for concurrent sessions" and "any limitations we have are on the Tokens per minute basis" ([forum](https://discuss.ai.google.dev/t/official-concurrent-session-rps-limits-for-gemini-live-api-where-are-they-documented/174664)); the page does not show whether she works for Google.
  A third-party table lists, for the free tier, `gemini-3.8-live` at unlimited requests a minute and 65K input tokens a minute, `gemini-3.5-transcribe-live` at 20K, and `gemini-3.8-flash-tts` and `gemini-3.8-flash-lite-tts` at 3 requests a minute and 10K tokens ([ScriptByAI](https://www.scriptbyai.com/gemini-api-rate-limits/), no update date shown).
  None of these figures is verified against the founder's AI Studio page (section 11).
  If 3 requests a minute per project holds for the TTS models, it explains report 42's 429s: today's sentence-by-sentence speaking spends one request per sentence, so one long reply can use a minute's allowance.

### 2.3 Sessions

- "audio-only sessions are limited to 15 minutes, and audio plus video sessions to 2 minutes" without compression; a connection lasts "about 10 minutes", and before it closes the server sends `GoAway` with `timeLeft` ([session management](https://aistudio.google.com/docs/live-api/session-management)).
- Session resumption hands out handles that stay valid "for 2 hours after the last session terminates"; the page does not say what is kept to make that possible (same page).
  On Vertex AI, resumption is off by default, stores "text, video, and audio prompt data and model outputs, for up to 24 hours", and "To achieve zero data retention, do not enable this feature" ([Vertex zero data retention](https://docs.cloud.google.com/gemini-enterprise-agent-platform/resources/zero-data-retention)).
- Context window compression (`contextWindowCompression` with `slidingWindow` and `triggerTokens`) can extend a session "to an unlimited amount of time" ([session management](https://aistudio.google.com/docs/live-api/session-management)); native audio models have a 128k context ([capabilities](https://aistudio.google.com/docs/live-api/capabilities)).
- History can be seeded before streaming: `initial_history_in_client_content` in `history_config` for the 3.8 and 3.1 models (same page), so a new session can start with our own short history instead of a resumption handle.

### 2.4 Languages and voices

- The Gemini API's Live page lists 99 languages, Nepali among them as `ne`; native audio models choose the language themselves and "don't support explicitly setting the language code" ([capabilities](https://aistudio.google.com/docs/live-api/capabilities)).
- Google Cloud's page for the same models lists 24 languages, without Nepali (Hindi, Bengali, Marathi, Tamil and Telugu are there), and says "Live audio models like `gemini-3.8-live` can switch between languages naturally during conversation" ([Vertex, configure language and voice](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/live-api/configure-language-voice)).
  The two Google pages disagree; Nepali is listed by the Gemini API (AI Studio keys, our route) and not by Vertex.
- Voices: native audio models "support any voice available for the TTS models", set with `speechConfig.voiceConfig.prebuiltVoiceConfig.voiceName` ([capabilities](https://aistudio.google.com/docs/live-api/capabilities)), so Aoede, today's voice, is available in a Live session too; the page also says the voice set for `generateContent` audio is "slightly different".

### 2.5 Affective dialog, proactive audio, thinking

- Affective dialog is "Removed" on 3.8 Live and 3.8 Live Extended Thinking ("omit `enable_affective_dialog`"), unsupported on 3.1 Flash Live, and supported only on 2.5 Flash Live, which shuts down on 2026-11-17 ([capabilities](https://aistudio.google.com/docs/live-api/capabilities), [model page](https://aistudio.google.com/docs/models/gemini-3.8-live)).
  Whether 3.8 Live adapts its tone to the speaker without the switch is not stated (section 11).
- Proactive audio is "permanently enabled" on the 3.8 Live models, and `proactive_audio: false` returns an error; with it, "the model can decide not to respond if content isn't relevant" (same pages).
  For Sakha this means a 3.8 Live session may stay silent on purpose, and the app must show that state rather than wait for a reply that is not coming.
- Thinking: on 3.8 Live "`thinkingLevel` is not supported; omit from setup"; the model page describes it as suited to dialogue "without reasoning-induced delays" ([model page](https://aistudio.google.com/docs/models/gemini-3.8-live)).

### 2.6 Deciding when the person has finished, and interruption

- Automatic activity detection is on by default, configured in `realtimeInputConfig.automaticActivityDetection` ([capabilities](https://aistudio.google.com/docs/live-api/capabilities)).
  Its fields ([API reference, Live](https://aistudio.google.com/api-reference/live)): `disabled`; `startOfSpeechSensitivity` and `endOfSpeechSensitivity` (`HIGH` or `LOW`, both default `HIGH`, where `END_SENSITIVITY_HIGH` "ends speech more often"); `prefixPaddingMs`; `silenceDurationMs` ("Larger values tolerate longer gaps but add latency").
  Google recommends 500 to 800 ms of silence, and "The server's internal default is approximately 800ms" ([capabilities](https://aistudio.google.com/docs/live-api/capabilities)).
- It is silence detection, not a semantic end-of-turn model: no page read describes a model that judges whether the words are finished, as OpenAI's `semantic_vad` does (section 5.2).
  A forum answer about `gemini-3.1-flash-live-preview` explains why long dumps lose their start: when the server's detection "detects silence for more than a few hundred ms, it commits the turn and starts generating a response. Subsequent speech is treated as a new turn" ([forum, Live API realtime audio](https://discuss.ai.google.dev/t/live-api-realtime-audio/172306)).
- Manual turns: set `disabled: true` and send `activityStart` and `activityEnd`, as push-to-talk does; there is then "no pre-speech buffer and no silence tolerance" ([capabilities](https://aistudio.google.com/docs/live-api/capabilities)).
- Hybrid: keep the server's detection on, and when the client's own detection hears the end, send `audioStreamEnd: true`; the server's detection stays as the fallback (same page).
  This is the shape that lets our own rule (section 5.3) decide, with Google's as a net.
- Interruption: `activityHandling` defaults to `START_OF_ACTIVITY_INTERRUPTS` ("start of activity will interrupt the model's response"); `NO_INTERRUPTION` turns barge-in off ([API reference, Live](https://aistudio.google.com/api-reference/live)).
  On an interruption "generation is canceled and discarded. Only information already sent to the client stays in session history"; the server sends `serverContent.interrupted`, the client must stop and clear its playback, and pending function calls are discarded with their ids reported ([capabilities](https://aistudio.google.com/docs/live-api/capabilities)) in a `toolCallCancellation` ([API reference, Live](https://aistudio.google.com/api-reference/live)).
- Other server signals: `turnComplete`, `generationComplete`, `waitingForInput` ("the model isn't generating because it's waiting for more user input") ([API reference, Live](https://aistudio.google.com/api-reference/live)).
- If the audio pauses for more than a second, send `audioStreamEnd` ([capabilities](https://aistudio.google.com/docs/live-api/capabilities)); a muted microphone must say so rather than go quiet.

### 2.7 Transcripts during a Live session

- `inputAudioTranscription` and `outputAudioTranscription` in the setup turn on transcripts of both sides; `custom_vocabulary` under input transcription takes up to 1,000 terms, "best results are typically achieved with up to 100 terms" ([capabilities](https://aistudio.google.com/docs/live-api/capabilities)).
- `inputTranscription` "arrives independently, with no guaranteed ordering relative to other messages"; the final `outputTranscription` arrives before `generationComplete` or `interrupted`; `interimTranscriptTimestampEnabled` adds timestamps to interim transcripts ([API reference, Live](https://aistudio.google.com/api-reference/live)).

### 2.8 Function calling in a Live session

- "Unlike the `generateContent` API, the Live API doesn't support automatic tool response handling": the side that holds the connection receives each call and sends back a `FunctionResponse` ([Live tools](https://aistudio.google.com/docs/live-api/tools)).
- `gemini-3.8-live` defaults to `NON_BLOCKING` calls (the model goes on talking while the function runs) and also allows `BLOCKING`; a non-blocking result carries `scheduling`: `INTERRUPT` (say it now), `WHEN_IDLE` or `SILENT` ([model page](https://aistudio.google.com/docs/models/gemini-3.8-live), [Live tools](https://aistudio.google.com/docs/live-api/tools)).
- Google Search grounding is available to every Live model; Maps, code execution and URL context are not ([Live tools](https://aistudio.google.com/docs/live-api/tools)).

### 2.9 Ephemeral tokens

- Created by `POST https://generativelanguage.googleapis.com/v1beta/auth_tokens` with the API key; `expireTime` defaults to 30 minutes, `newSessionExpireTime` to 1 minute, `uses: 1` limits a token to one session (resumption reconnects reuse it) ([ephemeral tokens](https://aistudio.google.com/docs/live-api/ephemeral-tokens)).
- `liveConnectConstraints` can lock the model and the config to the token, "which lets you keep system instructions on the server"; tokens work only with the Live API and `v1beta`, and the feature "is in preview" (same page).
- Google's own advice: "Avoid ephemeral tokens for backend-to-Gemini connections" (same page).

### 2.10 How fast it is, by evidence

- Google publishes no latency figure for 3.8 Live; the model page says "ultra-low latency audio-to-audio interactions" ([model page](https://aistudio.google.com/docs/models/gemini-3.8-live)).
- A developer measured `gemini-3.1-flash-live-preview` at about 1.0 s to first audio until 2026-09-05, then 9 to 15 s with a third of sessions silent for 15 s, from two projects and two networks; `gemini-2.5-flash-native-audio-latest` took 1.9 to 2.4 s in the same minute; `setupComplete` came in about 300 ms; no Google reply appears ([forum, 2026-09-05](https://discuss.ai.google.dev/t/gemini-3-1-flash-live-preview-9-15-s-time-to-first-audio-since-2026-09-05-09-00-utc-was-1-s-some-turns-never-answer-reproduced-from-two-projects-two-networks/180918)).
- A paper timed the consumer apps on 2026-03-13 from the end of the person's speech to the first sound, one sample per input length: ChatGPT Voice 1,056 to 2,240 ms (average 1,370), Gemini Live 3,392 to 4,800 ms (average 4,032), Grok 1,952 to 3,424 ms ([TASTE2, arXiv 2609.08956, Table 4](https://arxiv.org/html/2609.08956)).
  The Gemini Live app is not the Live API, and the authors call their numbers rough.

## 3. Using Live with our own brain

### 3.1 Three shapes

| Shape | Who thinks | What the Live model sees | Guard, masker, turn state |
|---|---|---|---|
| A. Streaming cascade | Sakha's chat turn, as today | Nothing: no Live speech model; `gemini-3.5-transcribe-live` hears, a TTS model speaks | Unchanged |
| B. Live front, one tool (ADR 0007's "front", report 36 section 4.3) | Sakha's chat turn, called by the Live model through one tool | The person's audio, the short persona prompt, and each reply the turn returns | Unchanged inside the turn; the front holds no other tool |
| C. Live as the brain | `gemini-3.8-live` with Sakha's tools declared | Audio, memory fetched by tools, tool results | Rebuilt around a live session; the masker cannot work |

[ADR 0007](../adr/0007-voice-architecture.md) (Accepted) already chose shape B's structure: "The front is a fast model with a short persona prompt and one tool, `ask_sakha_brain`, into the deep agent", and "Gemini Live stays behind a flag as an alternative front".
Shape C would undo ADR 0034's masker (figures said aloud reach the provider as speech, report 36 section 4.2), ADR 0030's turn state and the refs, so it is not recommended.

### 3.2 What shape B needs to keep our rules

1. The tool takes no words from the model.
   If `ask_sakha` took the model's paraphrase as the turn's input, words the model has seen (a calendar title read out in an earlier reply, someone else's words from a document) could come back as "the person's own words", untainted, which ADR 0006, 0010 and 0030 forbid.
   Instead the server runs the turn on the person's own words from `inputTranscription` (or from shape A's transcriber running beside it), and the model's call is only the signal to run it.
2. The reply is spoken as written, and checked.
   The front is told to say the tool's result exactly; the server compares `outputTranscription` with the reply text, and the trial (section 9, step 6) measures how often it drifts.
   The shown text is always the turn's reply, never the transcription of what the model said.
3. The front has no other tool, no memory and no connector, so `Guard` (CLAUDE.md, ADR 0010) sees every real action inside the turn as today.
   Approvals stay cards with the hold button (report 35 section 2.3); a spoken "yes" to the front only reaches the turn as words.
4. Figures: the turn's reply reaches the person unmasked, so the front sees real figures in the replies it speaks.
   Today's speaker sees the same text (report 42), so this is no new exposure; the masker still covers everything the brain's model is sent.
5. While the turn runs, a non-blocking call lets the front say something short; what it may say ("ek chin", "one moment") is the founder's to decide (section 10), since those are words Sakha did not think.
6. Proactive audio cannot be turned off on 3.8 Live (section 2.5): the front may answer by itself without calling the tool.
   The server ends that speech (an interruption of its own, by `turn_complete`, which "unconditionally interrupts generation" on 3.8 models, [capabilities](https://aistudio.google.com/docs/live-api/capabilities)) whenever audio arrives with no tool call behind it; the trial counts how often.

### 3.3 Proxy through our server, or the phone straight to Google

- Proxy (server-to-server): phone to our API over our own WebSocket, the API to Gemini.
  Tool calls arrive at the server, the system instruction and the key pool stay on the server, transcripts reach the turn without a round trip through the phone, the audio is never written (ADR 0035), and the trace gets durations only (ADR 0020).
  The cost is one more hop; Kathmandu to Mumbai, where the API will run, is about 35 ms ([ADR 0007](../adr/0007-voice-architecture.md)).
- Direct (client-to-server with an ephemeral token): lower latency by that hop, but tool calls arrive at the phone, which would have to forward them to the server, and the transcript too; the phone would hold a token for a provider session; ephemeral tokens are a preview feature (section 2.9).
- Recommendation: proxy, for both shapes.
  The free keys rotate on the server (`speech.rotated`), Guard and the turn live there, and one hop of about 35 ms is small against the seconds being removed.

## 4. Streaming speech outside Live (checked 2026-11-03)

- Google's TTS guide streams with `stream: true` on the Interactions API; "streaming requests return headerless raw 16-bit signed little-endian linear PCM" (`audio/l16`, 24 kHz, mono) that can be "played or concatenated continuously without container headers" ([speech generation](https://aistudio.google.com/docs/speech-generation)).
  The guide names no chunk size and no time to first audio.
- The Interactions API stores requests by default (`store=true`): 55 days on the paid tier and 1 day on the free tier, unless `store=false` ([Interactions](https://aistudio.google.com/docs/interactions)).
  Any use of it for speech must send `store=false`, or each sentence of a reply is kept a day more than today.
- `streamGenerateContent` is a documented method (`POST /v1beta/models/{model}:streamGenerateContent`), but the reference says nothing of audio output on it ([API reference, generateContent](https://aistudio.google.com/api-reference/generate-content)), and the TTS guide does not mention it ([speech generation](https://aistudio.google.com/docs/speech-generation)).
  A developer moved `gemini-3.1-flash-tts-preview` to `streamGenerateContent?alt=sse`, each event carrying base64 PCM, and measured first audio 0.9 to 3.3 s after the request on 2026-09-18 (6.5 s before, 0.96 s after on one 2,045-character test), with time to first byte from 0.9 to 39 s across runs on that preview model ([whisper-shortcut PR #73](https://github.com/mgsgde/whisper-shortcut/pull/73)).
  Whether 3.8 TTS streams the same way on `streamGenerateContent`, and whether `speechMetadata.style` is honoured there, is not verified (section 11).
- TTS takes text only, whole: "accept text-only inputs and produce audio-only outputs", with no streaming text input ([speech generation](https://aistudio.google.com/docs/speech-generation)).
  So to speak before the reply is complete, a cascade must cut the reply into pieces as it is written, as the voice home already does by sentence.
- Google's advice for voice agents: "Make one TTS call per turn as LLM text chunks arrive", keep a constant short `style` (or none), and "Split long agent responses into shorter turns rather than reaching for stronger style prompts" ([speech generation, multi-turn dialogue and voice agents](https://aistudio.google.com/docs/speech-generation)).
- `gemini-3.8-flash-lite-tts` is described as built for "conversational voice agent cascades" and "combines low latency with expressive, natural speech", 101 languages against 130 for 3.8 Flash TTS ([3.8 Flash-Lite TTS](https://aistudio.google.com/docs/models/gemini-3.8-flash-lite-tts)); no figure is given.

How to start speaking before the text is complete, in a cascade:
1. The first piece is short: the first sentence, or the first clause of 40 to 80 characters when the sentence runs long, so its audio starts early.
2. Later pieces are longer (two or three sentences), which spends fewer requests against a per-minute limit and gives the voice more context for its tone.
3. Each piece streams as PCM and is played as it arrives; the next piece is requested while the current one plays.
4. A stop (barge-in, a tap) cancels the open request and drops every piece not yet played; the shown text keeps the whole reply.

## 5. Hearing as it is said, and knowing when the person is done

### 5.1 Streaming speech to text with Gemini

- `gemini-3.5-transcribe-live`: `interim_input_transcription` gives "speculative partial hypotheses" while the person talks, `input_transcription` the final text "when the speaker pauses, the turn completes, or speech is finalized" ([Live Transcribe](https://aistudio.google.com/docs/live-api/live-transcribe)).
- Nepali is listed as `ne-NP`; with an empty `language_codes` list the model detects the language, "including multilingual conversations and code-switching" (same page).
- Audio: 16-bit PCM, 16 kHz, mono, little-endian, sent in chunks of 100 ms; `custom_vocabulary` up to 1,000 terms (about 100 work best); "Continuous streaming sessions last up to 10 minutes" (same page).
- Turn ends: server detection by default, hybrid with the client's `audio_stream_end`, or manual `activity_start` and `activity_end` "as in push-to-talk" (same page).
- The page gives no measured latency, only "minimal delay" (same page).
- Not to be confused with `gemini-3.5-transcribe` (whole files, report 42 section 2.1); Google Cloud lists a `gemini-3.5-transcribe-live-preview` ([Vertex Live API](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/live-api)), the AI Studio pricing page `gemini-3.5-transcribe-live` ([pricing](https://aistudio.google.com/docs/pricing)).

### 5.2 How the leading products decide the end of a turn

| Product | End of turn | Interrupting it | Long speech | Source (checked 2026-11-03) |
|---|---|---|---|---|
| Gemini Live (app) | Hands-free | "While Gemini is talking, you can interrupt it by talking"; a setting, Interrupt Live responses, turns that off, and a tap still interrupts | Hold (microphone off), Mute (microphone off while Gemini speaks); no setting for how long it waits | [Gemini Apps Help](https://support.google.com/gemini/answer/15274899) |
| Gemini Live API | Silence, about 800 ms by default, sensitivity `HIGH` or `LOW`; manual and hybrid modes | `START_OF_ACTIVITY_INTERRUPTS` or `NO_INTERRUPTION` | Raise `silenceDurationMs`, or manual turns | section 2.6 |
| ChatGPT Voice | Hands-free; it "can listen and speak at the same time", now on GPT-Live; it still cuts people off "especially with background noise, long pauses" | Talking over it | Mute; no hold-to-talk found | [Voice FAQ](https://help.openai.com/en/articles/8400625-voice-mode-faq) (refused a direct read with 403; read through a search engine's summary, so treat as unverified wording) |
| OpenAI Realtime API | `server_vad` (threshold, `prefix_padding_ms`, `silence_duration_ms`) or `semantic_vad`: "a semantic classifier to detect when the user has finished speaking", which "scores the input audio based on the probability that the user is done speaking"; "user audio that trails off would result in a longer timeout than a definitive statement"; `eagerness` `low`, `medium` (= `auto`), `high` | `interrupt_response` | `eagerness: low` "will let the user take their time to speak" | [Realtime VAD](https://developers.openai.com/api/docs/guides/realtime-vad) |
| OpenAI GPT-Live 1 | Full duplex: "can listen while speaking"; GA since 2026-09-10, $0.05 a minute | Backend work can go on when the caller interrupts; the app decides | Delegates thinking to "any model, agent harness, or service your application runs" (client delegation): ADR 0007's front, sold as a product | [GPT-Live guide](https://developers.openai.com/api/docs/guides/live), [changelog](https://developers.openai.com/api/docs/changelog) |
| Siri | Hands-free by default; holding the side button keeps it listening until release | Tap or speak again (report 35) | Siri Pause Time: "Choose Default, Longer, or Longest" (Settings, Accessibility, Siri) | [Apple Support 105092](https://support.apple.com/en-us/105092), [MacRumors](https://www.macrumors.com/how-to/make-siri-listen-for-longer/) |
| LiveKit Agents 1.8.10 (Apache-2.0) | Default: a turn detector model on top of VAD; an audio detector "encodes user audio directly" with intonation, pitch and rhythm; endpointing delay 0.5 to 3.0 s (0.3 to 2.5 s with the audio detector) | Adaptive interruption tells true interruptions from backchannel; false interruptions resume the speech | `turn_detection="manual"` for push-to-talk | [turns](https://docs.livekit.io/agents/logic/turns/), [turn detector](https://docs.livekit.io/agents/logic/turns/turn-detector/) |
| Pipecat 1.15.0 (BSD-2-Clause) | Silero VAD, then Smart Turn v3.2: about 8M parameters, 8 MB int8 ONNX, as low as 10 ms on some CPUs and about 65 ms on a cloud instance, up to 8 s of 16 kHz audio, 23 languages | Framework-level | Not stated | [smart-turn](https://github.com/pipecat-ai/smart-turn), [Hugging Face](https://huggingface.co/pipecat-ai/smart-turn-v3) |

Releases and licences of LiveKit Agents (`livekit-agents@1.8.10`, 2026-10-29) and Pipecat (`v1.15.0`, 2026-10-29) were read from GitHub's API ([livekit/agents](https://github.com/livekit/agents), [pipecat-ai/pipecat](https://github.com/pipecat-ai/pipecat)).

What the field agrees on:
1. Silence alone is the floor, not the answer; the better products add a judgment of whether the words (or the voice) sound finished, and wait longer when they do not.
2. Every one of them keeps a manual way: Siri's held button, Gemini's Hold and Mute, LiveKit's manual turns, Gemini Live API's `activityStart` and `activityEnd`.
3. Waiting longer is a per-person setting where it exists (Siri Pause Time, OpenAI's `eagerness`), because people speak at different speeds.
4. Barge-in is the default in the conversational products, and switchable (Gemini's Interrupt Live responses, `NO_INTERRUPTION`).

Licences for us ([ADR 0014](../adr/0014-dependency-license-policy.md)): LiveKit's turn detector models are under the LiveKit Model License, whose conditions include "not to use any LiveKit Models on a standalone basis or with any frameworks other than LiveKit Agents" ([LiveKit MODEL_LICENSE](https://github.com/livekit/agents/blob/main/MODEL_LICENSE), [Hugging Face licence](https://huggingface.co/livekit/turn-detector/blob/main/LICENSE)); a model licence with use restrictions needs an ADR under ADR 0014, so it is out unless we adopt LiveKit Agents.
Smart Turn's code and weights are BSD-2-Clause (licence file read 2026-11-03), within ADR 0014.
TEN VAD stays out: ADR 0014 records that TEN forbids running on end-user devices.
Neither Smart Turn's 23 languages nor LiveKit's detectors list Nepali (Hindi is in both) ([smart-turn](https://github.com/pipecat-ai/smart-turn), [turn detector](https://docs.livekit.io/agents/logic/turns/turn-detector/)).

### 5.3 What Sakha should do (the rule, model-free first)

1. A tap starts listening (A-93); the light shows it; nothing is heard before the tap.
2. Hands-free end of turn by default, decided on the device, sent to the server as Gemini's hybrid `audioStreamEnd` (section 2.6):
   - quiet of `SETTLED_MS` (600 ms) when the latest interim words sound finished (`soundsFinished`, which already knows English, romanised Nepali and Nepali words that lead on);
   - otherwise quiet of `SILENCE_MS` (1.2 s);
   - the server's own detection set to `END_SENSITIVITY_LOW` and a long `silenceDurationMs`, so it is the net and never the first to cut.
3. A long brain dump changes the rule by itself: once the person has spoken for 20 s, or the interim words say it is a dump ("let me tell you everything", "sabai bhanchhu"), the silence wait grows to 3 s and a large "Done" button appears.
   A tap on the light or on Done always ends the turn at once, at any point.
   The 20 s and the 3 s are starting values for the founder's ear (section 10), not measured ones.
4. Hold to talk stays available for noisy places: while the light is held, the turn is manual (`activityStart` on press, `activityEnd` on release), as Siri's held button.
5. Barge-in on by default with a switch, as Gemini Live has: while Sakha speaks, the microphone stays open with echo cancellation; speech of 300 ms or more, or two interim words, stops the playback, cancels the rest of the reply's audio, and keeps the reply text on screen.
   On a phone's loudspeaker without working echo cancellation the switch starts off (section 8).
6. A learned end-of-turn model (Smart Turn v3, on the server or on the phone in ONNX) is a later trial, because it was not trained on Nepali (section 9, step 7).

## 6. Nepali and code-switched speech: what each option claims

| Option | Nepali listed | Code-switching claimed | Published quality for Nepali | Source (checked 2026-11-03) |
|---|---|---|---|---|
| `gemini-3.8-live` (speech in and out) | Yes as `ne` in the Gemini API; no in Google Cloud's 24 | "switch between languages naturally during conversation" | None | [capabilities](https://aistudio.google.com/docs/live-api/capabilities), [Vertex](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/live-api/configure-language-voice) |
| `gemini-3.5-transcribe-live` | Yes, `ne-NP` | Yes, "code-switching" | None | [Live Transcribe](https://aistudio.google.com/docs/live-api/live-transcribe) |
| `gemini-3.5-transcribe` (files) | Yes, `ne-NP` | "intra-sentence and inter-sentential" | None | report 42 section 2.1 |
| `gemini-3.1-flash-lite` (today's hearing) | No language list for audio | Not stated | None; the founder's own clip only | report 42 section 2.1 |
| `gemini-3.8-flash-tts`, `-lite-tts` (today's voice) | Yes, "Nepali (individual language)" | Detects the language from the text | None | report 42 section 2.2 |
| Silero VAD (MIT) | Trained on "over 6000 languages" (its own claim) | Not applicable | None | [silero-vad](https://github.com/snakers4/silero-vad) |
| Smart Turn v3.2, LiveKit turn detectors | No | Not stated | None | section 5.2 |

Not one of these publishes a word error rate, a script accuracy or a naturalness score for Nepali or for Nepali mixed with English.
What matters is measured on the founder's own clips: report 36 section 2.3's bake-off, with `gemini-3.5-transcribe-live` added beside `gemini-3.5-transcribe`, and the script rule (Devanagari stays Devanagari, romanised stays romanised) at 95%.
A Nepali reply in a 3.8 Live voice and the same reply from 3.8 Flash TTS in Aoede go to the founder's blind listening test (report 36 section 3), since "sounds like a real person" is the founder's ear.

## 7. What the turn itself must do faster

- Shape A's latency after the person stops is the end-of-turn wait, plus the final transcript, plus the turn's time to its first sentence, plus the speaker's first audio.
- Shape B's is the end-of-turn wait plus the front's first sound (its filler), then the turn's full reply.
- The turn's time to its first sentence has not been measured on the voice path; `chat.TURN_DEADLINE` is 180 s and a turn may make up to `MAX_REQUESTS` (12) model requests (`pa_sakha_core.chat`, `pa_sakha_core.llm.runtime`).
  Step 1 of section 9 measures it before anything else is changed.
- A chat turn may start on the interim words before the end of turn is certain (LiveKit calls this preemptive generation, [turns](https://docs.livekit.io/agents/logic/turns/)) and be dropped if the person goes on; that saves the end-of-turn wait but spends model requests, so it comes after the measurements.

## 8. On the phone and on the web: streaming audio in and out

### 8.1 Android (Expo 57, React Native 0.86)

- Capture: `expo-audio` 57 already ships `useAudioStream` and `AudioStream`, "a native audio stream for real-time PCM microphone capture", with `sampleRate`, `channels`, `encoding` (`float32` or `int16`) and an `onBuffer` callback ([Expo SDK 57, Audio](https://docs.expo.dev/versions/v57.0.0/sdk/audio/), recommended `~57.0.5`, the version in `apps/mobile/package.json`).
  Its Android source on the `sdk-57` branch reads 100 ms buffers (`DEFAULT_BUFFER_DURATION_MS = 100`) from an `AudioRecord` on `MediaRecorder.AudioSource.MIC` ([AudioStream.kt](https://github.com/expo/expo/blob/sdk-57/packages/expo-audio/android/src/main/java/expo/modules/audio/AudioStream.kt)).
  100 ms chunks at 16 kHz int16 are what `gemini-3.5-transcribe-live` asks for (section 5.1); no new dependency is needed to capture.
- Echo: `MIC` is the plain microphone; `VOICE_COMMUNICATION` is "tuned for voice communications such as VoIP. It will for instance take advantage of echo cancellation or automatic gain control if available" ([MediaRecorder.AudioSource](https://developer.android.com/reference/android/media/MediaRecorder.AudioSource)), and `AcousticEchoCanceler.create(audioSession)` attaches echo cancellation to an `AudioRecord` where the device has it, `isAvailable()` says whether it does ([AcousticEchoCanceler](https://developer.android.com/reference/android/media/audiofx/AcousticEchoCanceler)).
  `expo-audio`'s stream offers neither, so barge-in on the loudspeaker needs a capture path with `VOICE_COMMUNICATION`: a small addition to the project's own Kotlin module (`apps/mobile/modules/quick-capture`), which already records with `MediaRecorder`.
- Playback: `react-native-audio-api` (Software Mansion, MIT, 0.13.6 published 2026-09-23 on npm, peer `react-native-worklets >= 0.7.0`) has `AudioBufferQueueSourceNode`, "player that consists of many short buffers", with `enqueueBuffer(buffer)` and `onBufferEnded` ([docs](https://docs.swmansion.com/react-native-audio-api/docs/sources/audio-buffer-queue-source-node/), [repository](https://github.com/software-mansion/react-native-audio-api)).
  It links FFmpeg (LGPL 2.1 or later) only when `enableFFmpeg: true` is set, "off by default" ([THIRD_PARTY.md](https://github.com/software-mansion/react-native-audio-api/blob/main/THIRD_PARTY.md)); we keep it off, since LGPL needs an ADR under ADR 0014 and PCM needs no decoder.
  The project has no `react-native-worklets` yet; adding both is a native build change and a `tools/check.sh mobile` run.
  Compatibility with React Native 0.86 is not verified beyond the `*` peer range (section 11).
- Transport: React Native "also supports WebSockets", full duplex over one TCP connection ([React Native, networking](https://reactnative.dev/docs/network)).
- On-device VAD, if the level meter is not enough: Silero VAD (MIT; about 2 MB; a 30 ms chunk in under 1 ms on one CPU thread; 8 and 16 kHz; ONNX) ([silero-vad](https://github.com/snakers4/silero-vad)) through `onnxruntime-react-native` (MIT, 1.24.3 on npm).
  The Silero page shows a "CC BY-NC 4.0" badge text while its licence file is MIT (read 2026-11-03); the weights file is reviewed per file under ADR 0014 before it ships.

### 8.2 Web

- Capture: `getUserMedia` with `echoCancellation` (a constraint "Widely available" since September 2017, [MDN](https://developer.mozilla.org/en-US/docs/Web/API/MediaTrackSupportedConstraints/echoCancellation)), then an `AudioWorklet` ("custom audio processing scripts that execute in a separate thread to provide very low latency audio processing", Baseline since April 2021, [MDN](https://developer.mozilla.org/en-US/docs/Web/API/AudioWorklet)) that turns the input into 16 kHz int16 chunks of 100 ms.
- Playback: the same worklet, or a queue of `AudioBufferSourceNode`s scheduled back to back, plays 24 kHz PCM as it arrives; both are the standard Web Audio API, no library.
- VAD in the browser: `@ricky0123/vad-web` (ISC, 0.0.31 on npm; Silero models on ONNX Runtime Web, MIT, 1.31.1) ([ricky0123/vad](https://github.com/ricky0123/vad)).
- The autoplay rule of report 35 section 3.1.3 still holds: the first tap both starts listening and unlocks audio output.

### 8.3 Libraries at a glance

| Need | Phone | Web | Licence |
|---|---|---|---|
| PCM capture | `expo-audio` `useAudioStream` (have it); our Kotlin module for `VOICE_COMMUNICATION` | `AudioWorklet` | MIT (`expo-audio` 57.0.5 on npm), none |
| PCM playback | `react-native-audio-api` `AudioBufferQueueSourceNode`, FFmpeg off | Web Audio | MIT |
| VAD | Level meter today; Silero via `onnxruntime-react-native` | Level meter today; `@ricky0123/vad-web` | MIT, ISC |
| End-of-turn model (trial) | Smart Turn v3 ONNX | Smart Turn v3 on ONNX Runtime Web | BSD-2-Clause |
| Server WebSocket | Starlette on uvicorn with `websockets` (16.1.1 in `uv.lock`, BSD-3-Clause) | same | BSD-3-Clause |
| Gemini Live from the server | `google-genai` (2.25.0 in `uv.lock`; 2.34.0 current, Apache-2.0) or the raw WebSocket | same | Apache-2.0 |

Versions and licences in this table were read from npm, PyPI, GitHub or `uv.lock` on 2026-11-03.
LiveKit's server and WebRTC (ADR 0007's transport) are not needed for one person talking to one server: our own WebSocket through the existing API is simpler and has no new service to run (no unit at boot, CLAUDE.md); ADR 0007's transport line would be amended (section 10).

## 9. Recommended architecture, in steps

One WebSocket route, `/v1/voice/live`, carries 16 kHz PCM up and 24 kHz PCM down with small JSON events (`words`, `final`, `reply`, `speaking`, `stop`).
Behind it the server runs shape A first and shape B as a trial, as an adapter swap (ADR 0007).
Each step is small, lands behind `tools/check.sh`, and the ones that call a model are trials under [ADR 0027](../adr/0027-eval-program-as-release-gate.md).

| Step | What | Model-free or trial | Done when |
|---|---|---|---|
| 1 | Time every stage of today's voice path (end of speech, words back, first sentence written, first sound) on the founder's phone and laptop; durations only in traces (ADR 0020: new keys in `telemetry.ALLOWED_KEYS` with canary coverage) | Model-free code; the founder's own use gives the numbers | A table of p50 and p95 per stage, written in the progress log |
| 2 | `/v1/voice/live` with a fake hearer and a fake speaker in the e2e server (as `SAID:` clips today); phone capture through `useAudioStream`, web through `AudioWorklet`; playback through `react-native-audio-api` and Web Audio; tap, Done, hold and barge-in in the voice home | Model-free; Playwright and jest-expo | The e2e suite talks to a fake voice end to end, stops on barge-in, and loses no audio across a reconnect |
| 3 | Live hearing: the server opens `gemini-3.5-transcribe-live` per conversation, relays interim words to the screen, sends `audioStreamEnd` on our end-of-turn rule (section 5.3), seeds `custom_vocabulary` with the person's own names (report 36 section 2.2); the current clip upload stays as the fallback | Trial: the hearing bake-off of report 36 section 2.3 on the founder's clips, `gemini-3.5-transcribe-live` against today's `gemini-3.1-flash-lite` | Lower WER on the founder's clips, script right in 95%, words on screen within 500 ms of being said (step 1's clock) |
| 4 | Streaming speech: replies cut as in section 4 (short first piece, longer later ones), each streamed as PCM on `streamGenerateContent` (or the Interactions API with `store=false`), relayed as it comes; the device voice stays the fallback | Trial: time to first audio and the 429 rate over a day of the founder's use, with the per-minute limits read from AI Studio first | First sound p50 under 1.5 s after the reply's first piece is written (report 36's target), fewer 429s than sentence by sentence |
| 5 | End-of-turn tuning: the 600 ms, 1.2 s, 20 s and 3 s of section 5.3 against the founder's recorded sessions | Model-free replay of recorded timings and interim words | No cut-off dumps in the founder's week, and their ear approves the waiting |
| 6 | Shape B on a `try/` branch: `gemini-3.8-live` in Aoede as the front, one non-blocking tool that runs the turn on the person's own words, `outputAudioTranscription` checked against the reply, our end-of-turn rule through hybrid detection, no session resumption (history seeded from our own conversation) | Trial against step 4 on one script of the founder's turns in English, romanised Nepali and Devanagari | Tool called on every turn that needs Sakha, spoken reply within a small character error of the written one, first sound p50 under 900 ms and p95 under 1.6 s (ADR 0007), and the founder prefers it blind |
| 7 | Smart Turn v3 as the end-of-turn judge in place of `soundsFinished` | Trial on the founder's sessions; Nepali is not in its training languages | Fewer cut-offs and no slower turns than step 5's rule |

Steps 1, 2 and 5 need no model and can start at once; 3, 4, 6 and 7 each need a trial and the free keys' limits read from AI Studio.
Step 6 can run beside 4 once 2 exists, because the transport is shared; the numbers decide which shape stays, not this report.

## 10. What the founder must decide

1. Shape: the streaming cascade (A) as the default and the Live front (B) as a trial, or the reverse; report 36 and ADR 0007 point to A first with B behind a flag.
2. Whether the Live front may speak words Sakha's brain did not write: fillers while the turn runs ("ek chin", "one moment"), short acknowledgements, and its own tone; or only the turn's replies.
3. A-93's reach: it names hearing and speaking; a Live front also converses, on the free keys that "Used to improve our products"; confirm it covers that.
4. Default end of turn: hands-free with tap to stop (section 5.3), the starting values (600 ms, 1.2 s, 20 s, 3 s), and whether a person can choose "wait longer" as Siri's Pause Time.
5. Barge-in by voice: on by default with a switch, or tap only; and off on the loudspeaker until echo cancellation is proven on the founder's phone.
6. The voice: Aoede in both shapes, or another of the 30 prebuilt voices after the blind test.
7. Transport: amend ADR 0007's "Transport is LiveKit (WebRTC, Opus)" to our own WebSocket through the API (section 8.3).
8. When the free keys' per-minute limits are the bottleneck (step 4's numbers), whether to move speech to the paid tier, as report 42 section 5.1 describes.

## 11. Not verified

1. Free-tier limits of `gemini-3.8-live`, `gemini-3.5-transcribe-live`, `gemini-3.8-flash-tts` and `gemini-3.8-flash-lite-tts`: the 65K, 20K, 3 a minute and 10K figures come from a third-party page, and no Google page states them; they are on the founder's AI Studio page.
2. How many Live sessions a free project may hold at once; Google's forum reply says limits are per tokens a minute only.
3. Time to first audio of `gemini-3.8-live` on any tier: no Google figure, no third-party measurement found; the 1 s and 9 to 15 s figures are for the 3.1 preview.
4. Whether 3.8 TTS streams on `streamGenerateContent` as 3.1 did, its chunk size and time to first audio, and whether `speechMetadata.style` is honoured when streaming.
   Measured 2026-11-04 on the free keys (`gemini-3.8-flash-tts`, Aoede, the app's style, one two-sentence reply in romanised Nepali and English, one call each way): it streams.
   Unformatted, `streamGenerateContent?alt=sse` sends `audio/l16; rate=24000; channels=1` in pieces of 1,920 bytes (40 ms), the first after 1.11 s and the whole reply by 2.64 s, faster than it is spoken; `generateContent` with MP3, as the app asks today, answered after 3.33 s.
   Asked for MP3 while streaming, the first piece came after 1.24 s but the rest arrived at less than speaking speed (22.7 s in all, much larger), so a stream is taken as PCM.
   Whether the style is honoured when streaming was not judged by ear.
5. Whether `gemini-3.8-live` speaks Nepali well, or at all on Vertex, where Google's page omits it; whether it keeps romanised Nepali and English mixed in one sentence natural.
6. Whether 3.8 Live adapts its tone to the speaker now that affective dialog is removed as a setting.
7. How often a 3.8 Live front with proactive audio answers on its own instead of calling the tool, and how closely it says a given reply word for word.
8. Accuracy and latency of `gemini-3.5-transcribe-live` on Nepali, English and the mix; Google gives none.
9. What the AI Studio Live API keeps for session resumption, and for how long beyond the 2-hour handle; Vertex's 24 hours is a different product.
10. Which of the shut-down Live models were "half-cascade"; the current pages do not use the term.
11. ChatGPT Voice FAQ wording: the page refused a direct read (403) and was read through a search summary.
12. `react-native-audio-api` 0.13.6 with React Native 0.86.3, Expo 57 and the New Architecture; and `react-native-worklets`' fit with the app.
13. Android echo cancellation on the founder's phone (`AcousticEchoCanceler.isAvailable()` and its quality on the loudspeaker).
    Read 2026-11-04 from the phone itself (Oppo CPH2285, Android 13, `adb shell cat /vendor/etc/audio_effects.xml`): AOSP and MediaTek echo cancellers and noise suppressors are applied to the `voice_communication` capture source only, not to `mic`, which `expo-audio`'s stream opened; the app now opens the former for barge-in ([live voice](../architecture/live-voice.md)).
    Its quality on the loudspeaker, with Sakha's voice played as media and not as a call, is still to be heard.
14. Smart Turn v3 on Nepali speech, and its run time on the founder's phone.
15. Where Google serves `generativelanguage.googleapis.com` from for a client in Kathmandu or Mumbai, and so the network share of each request.
