# 0038. A Live front that speaks only what the brain wrote, and a brain that reads the conversation in the background

- Status: Accepted (A-98, 2026-11-04)
- Date: 2026-11-04
- Deciders: founder
- Amends: [0007](0007-voice-architecture.md) (its "speech-to-speech only behind a flag" line), [0037](0037-voice-over-our-own-websocket.md) (its restatement of that line); refines [0035](0035-voice-first-assistant.md), [0030](0030-turn-state-that-survives.md), [0027](0027-eval-program-as-release-gate.md)

## Context

After the first evening of real use on the phone (2026-11-04) the founder found the voice a series of waits: no visible wave to tap, no cue for when to start, pause or send, speech that arrived late or not at all, and a reply that began 5 s after the words and ended 21 s later (p50, `ops voice`).
[Report 48](../research/48-live-front-background-brain-and-self-improvement.md) section 1 traces most of that to model-free faults in the pill and the speech queue, and section 2 to the shape: a clip, a turn, and one TTS request per sentence against a voice limited to a few requests a minute.
The founder's order that evening: Gemini Live in front, so the conversation feels live, and an agentic pipeline behind it that works out what was said and manages memory, plans and context in the background; prompts that know they are Sakha; and agents that improve over time.
That reverses A-96's "the streaming cascade (A) is the default and the Live front (B) a trial" and keeps everything else A-96 decided: no words the brain did not write, barge-in off on the loudspeaker until echo cancellation is proven, Aoede, our own WebSocket.
Report 43 section 3 already specified shape B (the Live model in front, one tool into the brain, proxied through our socket); report 48 section 2 adds what is known on 2026-11-04: non-blocking tools are the default on `gemini-3.8-live`, `turn_complete=True` stops its speech, it ignores `audio_stream_end`, nothing documented makes it recite a text, and four faults are open on Google's forum, the worst of them silent turns after a tool response.

## Options considered

1. Keep A-96: the cascade as default, the Live front a trial.
   Known latency floor of about 1.5 s to first sound when every stage works, and the founder's evening shows the stages often do not; turn-taking stays ours to build.
2. The Live front as the only conversation: Google's VAD, its voice, its turn-taking; the brain called as a tool.
   Live's open faults become whole lost turns with no way back; its words are its own unless the tool result is read verbatim, which no page promises.
3. The Live front as the default conversation and the cascade as the per-turn fallback, behind the same socket: the front hears, takes turns and speaks `say` from the brain's tool result; a turn the front leaves silent, drifts on, or may not speak (Google's API data in it) is spoken by the cascade's streaming voice or the device and shown on screen.
4. Text out of Live (`response_modalities=["TEXT"]`) and our own voice: undocumented on native-audio models and the cascade's latency again.

## Decision

Option 3.
- The front: `gemini-3.8-live` in Aoede behind `/v1/voice/live`, opened by the API with the person's spoken system instruction (persona, three spoken rules, the working card), `input_audio_transcription` and `output_audio_transcription` on, session resumption and context window compression from the first session, the client's silence frames kept flowing until Google closes the turn.
- One tool, `ask_sakha`, declared `NON_BLOCKING`: the proxy runs the chat turn on the `input_transcription` words, never on the model's arguments, and returns `{"status": "ok", "say": "<reply>"}` with `scheduling=WHEN_IDLE`; the instruction to say `say` as written and then stop is in the system instruction and the tool description.
  Proactive speech with no tool call behind it is cut with `send_client_content(turn_complete=True)`.
- The fallback per turn: a turn whose `output_transcription` has text and whose audio is under about 200 bytes, or whose transcription drifts from `say` past the trial's bar, is treated as unspoken; the reply is spoken by the cascade's path and shown.
  A brain turn that held a provider's API data (`llm.provenance.held()`) is never handed to the front: the front says the reply is on the screen, and a non-training voice or the device speaks it.
- The cascade and the clip routes stay as built and as the whole path when Live has no key, is resting, or the person turns the front off.
- The brain behind the voice is one request a turn with read tools and the explicit remember, forget and confirm tools, and three background loops with their own writers and budgets: after idle, the session read into memory, both roles, as delta facts and one episode; nightly after activity, consolidation on a model with a shadow set promoted by code checks or confirm cards (M7); weekly, a review the person approves (M8).
  Proactive messages stay scheduled or event-driven; whether to speak up is decided in code at boundaries, never by a model call.
- Identity: every prompt's first line names Sakha; one sentence says Sakha runs on AI models from several providers and does not know which one answers this turn, and never names a model or company it was not told; a reply naming a provider is caught in code; ten identity turns join the trajectories suite.
- Everything that calls a model lands on a `try/` branch with its trial (ADR 0027); the model-free fixes in report 48 section 1 land on `main` behind `tools/check.sh`.

## Consequences

- The conversation's turn-taking, voice and barge-in become Google's, on free keys that train on what they get; A-93 and A-97 cover hearing, speaking and chat turns, and whether a conversing front is inside them is Q-76 for the founder, with A-92's condition for anyone but the founder.
- The brain keeps every rule: Guard, taint, approvals, the masker, refs, the turn's deadline and `heard`; the front sees the working card and the reply text only.
- Two voices can speak in one session (the front and the fallback); the client keeps one playback queue cleared on `stop`, and `heardUpTo` stays the record of what was said.
- Live's session life (about 10 minutes a connection, a close near 58 minutes) is handled by the proxy with resumption handles and a fresh session seeded from our own history; the person sees at most a pause at a turn boundary.
- `google-genai` moves to 2.34.0 (`send_context_update`, `api_version` as a setting), because 2.25.0 lacks the fields the proxy uses.
- The trial measures what the cascade never had to: the share of turns the front leaves silent, the share whose spoken words drift from `say`, time to first sound, and barge-in; the numbers in report 48 section 2.4 say the first share may be large on 3.8 today, and the fallback is what makes the default survivable.
- The plan that sequences this is [replan-2026-11-04.md](../plan/replan-2026-11-04.md).

## Amended by A-99 (2026-11-04)

After the Phase 0 APK the founder asked again for Gemini Live, now ("I told you to use Gemini Live").
The front talks itself: it answers talk and what its card answers in its own words, and calls the brain through one blocking tool, `sakha`, for everything else, saying its `say` as written.
That gives up "no words the brain did not write" for the front's own exchanges, which are stored as turns and read into memory.
It runs behind its own route, `/v1/voice/talk`, on `main` for the founder's phone, with the device's voices as the fallback; the probe that chose a blocking tool over `NON_BLOCKING` and the shape as built are in [docs/architecture/talk.md](../architecture/talk.md).
