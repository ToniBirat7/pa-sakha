# 0007. Voice: cascaded pipeline, front/back split, Dump and Talk modes

- Status: Accepted
- Date: 2026-09-25
- Deciders: founder
- Amended by: [0037](0037-voice-over-our-own-websocket.md) (the transport, 2026-11-04) and [0038](0038-live-front-and-background-brain.md) (the speech-to-speech front is the default conversation, with the cascade as the per-turn fallback, 2026-11-04)

## Context

Nepali is unsupported by several leading vendors (Soniox, Cartesia Sonic 3.6, Deepgram Flux, Sarvam TTS) ([05 section 1.5](../research/05-voice-and-clients.md)).
Transcripts are the memory substrate; the persona needs one voice across English, Hindi and Nepali.
Talk costs $0.03-0.10 per minute; listen-only Dump costs $0.002-0.007 ([05 section 1.8](../research/05-voice-and-clients.md)).
From Kathmandu, Mumbai is 35 ms away and US regions 266-371 ms; a realistic target is p50 about 850 ms, p95 under 1.6 s.
Pipecat (report 02) and LiveKit Agents (report 05) are both credible voice frameworks.

## Options considered

1. Speech-to-speech model (Gemini Live, OpenAI Realtime) as the whole voice.
2. Dual engine (Antigravity): S2S for banter, cascade for tools.
3. One cascade (VAD, streaming STT, fast LLM, streaming TTS) with a thin front and a deep back.

## Decision

Option 3.
- The front is a fast model with a short persona prompt and one tool, `ask_sakha_brain`, into the deep agent.
- Dump is the default mode; Talk (full duplex, barge-in) is metered and Pro.
- Transport is LiveKit (WebRTC, Opus); client-side Silero VAD gates the uplink and triggers instant barge-in.
- STT and TTS are routed per language after an in-house Nepali and code-mixed benchmark.
- Framework is chosen by a bake-off (Pipecat vs LiveKit Agents) in the voice milestone.
- Gemini Live stays behind a flag as an alternative front.

## Consequences

- Swapping the front to S2S later is an adapter change.
- Raw audio is not retained by default; accidental wake-word activations are never stored without confirmation.
- Targets: Talk p50 under 900 ms and p95 under 1,600 ms measured on Ncell, NTC and home fibre; Dump under $0.01 per minute.
