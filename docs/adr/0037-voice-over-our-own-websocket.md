# 0037. Voice over our own WebSocket through the API, not LiveKit

- Status: Accepted (A-96, 2026-11-04)
- Date: 2026-11-04
- Deciders: founder
- Amends: [0007](0007-voice-architecture.md) (its transport line only)
- Amended by: [0038](0038-live-front-and-background-brain.md) (the Live front is the default conversation, not a flag, 2026-11-04)

## Context

ADR 0007 chose LiveKit (WebRTC, Opus) as the voice transport, for full-duplex Talk with barge-in, before any voice was built.
What was built since speaks to one server from one person's device: a clip upload (`POST /v1/voice`, ADR 0035) and, since 2026-11-03, a live socket (`/v1/voice/live`, [live-voice.md](../architecture/live-voice.md)) that streams 16 kHz PCM up in 100 ms frames, hears it as it is said and streams the reply back, on the web and on the phone, through the API that already holds sign-in, budgets, Guard and the turn.
Report 43 section 8.3 found that LiveKit's server and WebRTC are not needed for that: React Native and browsers speak WebSockets full duplex, `expo-audio` and an `AudioWorklet` give the PCM, and Starlette serves the socket with the `websockets` library already in the lockfile ([report 43](../research/43-real-time-human-voice.md)).
LiveKit would add a service to run, which nothing for this project may start at boot (founder, 2026-10-29), and a second place where audio and identity are handled.
Q-74 item 7 asks the founder to amend ADR 0007's transport line ([open questions](../plan/open-questions.md)).

## Options considered

1. LiveKit as ADR 0007 says: WebRTC and Opus, jitter buffers and congestion control built in, a server to run beside the API, and its SDKs on both clients.
2. Our own WebSocket through the API, as built: PCM frames numbered so a dropped connection resends them under the same message id, one route, no new service; no jitter buffer, so a poor mobile link is met by a turn that waits, not by a call that adapts.
3. Both: the socket now, LiveKit for Talk later if measured links need it.

## Decision

Option 2, and option 3's door left open.
- Voice goes over `/v1/voice/live` through the API, with the clip routes as the fallback; ADR 0007's "Transport is LiveKit (WebRTC, Opus)" no longer holds.
- The rest of ADR 0007 stands: one cascade with a thin front and a deep back, Dump by default, the latency targets, and a speech-to-speech front only behind a flag (report 43's shape B).
- LiveKit comes back only if `ops voice` on the founder's phone shows the socket missing ADR 0007's targets on Ncell or NTC for reasons a jitter buffer or Opus would fix, and then by a new ADR.

## Consequences

- No voice service to deploy or keep running; the socket is covered by the API's tests, and its tests serve the app with uvicorn because the ASGI transport has no WebSocket (CLAUDE.md).
- PCM costs about 32 KB a second up, against a few KB for Opus; on a weak link that is the first thing to look at in `ops voice`.
- Barge-in by voice still needs echo cancellation on the phone (report 43 section 8.1), which neither transport gives by itself.
- The pilot bot and the desktop pill keep their own paths.
