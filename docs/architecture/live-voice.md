# Live voice: one socket for a spoken conversation

Report 43's step 2 ([section 9](../research/43-real-time-human-voice.md#9-recommended-architecture-in-steps)): the device streams the microphone to the API while the person speaks, so nothing is uploaded after they stop.
This first version keeps everything a model does as it is today: the same listeners hear the whole utterance once it ends, the same chat turn answers, and the device still asks `POST /v1/voice/speech` for each sentence.
Later steps change one side each: interim words from a live transcriber (step 3) and streamed speech down the same socket (step 4), each a trial under ADR 0027.

## Where it is used

- The web voice home sends a spoken turn over the socket when the browser has `pa-sakha-live` set to `on` in its local storage, and otherwise as a clip; it records the clip beside the frames, so a socket that cannot be had again falls back to it.
- It stays off by default until `python -m pa_sakha_core.ops voice` shows its stages beside the clip's: each timed turn says which way it went (`transport`, migration 0059).
- The phone sends Live's spoken turns (and the voice home's) over the socket when Settings, Voice, "Send voice as you speak" is on (`pa-sakha-live` set to `on` in its secure store), and otherwise as a clip.
  It streams the microphone through `expo-audio`'s `AudioStream` (report 43 section 8.1), asks for 16 kHz mono 16-bit and resamples whatever rate each buffer says it has (`apps/mobile/src/voice/pcm.ts`).
  Android gives an app one microphone capture at a time, so no clip is recorded beside the stream: the utterance's frames are kept in memory until its words come back, and a socket that cannot be had again sends them as a WAV clip to the clip routes.
  It has not yet been tried on a device.
  Read from `expo-audio` 57.0.5's Android source (`AudioStream.kt`, 2026-11-04): it records from `AudioSource.MIC` with no echo cancellation (barge-in on the loudspeaker needs `VOICE_COMMUNICATION`, report 43 section 8.1), keeps the 16 kHz asked for whenever `AudioRecord` gives that rate a buffer size, and emits 100 ms buffers in the device's byte order, so on most phones each buffer is one frame and nothing is resampled.
- `LiveVoice` in `ts-core` is the client both apps share.

## The route

`GET /v1/voice/live`, upgraded to a WebSocket.

- The phone sends its bearer token in the `Authorization` header of the upgrade.
- The browser sends its session cookie, and the upgrade is refused unless `Origin` is the web app's own (`web_origin`): a page on another site can open a WebSocket with the person's cookie, and a socket has no CSRF header to check.
- An expired cookie session closes the socket with code 4401; the web app reads `GET /v1/me`, which refreshes the cookie, and opens the socket again.
- A missing 18+ confirmation closes it with 4403, as the HTTP routes answer 403.

## Messages

Text frames are JSON objects with a `type`; binary frames carry audio.

From the device:

| `type` | Fields | Meaning |
|---|---|---|
| `hello` | `timezone` | First message: the IANA zone the turn runs in |
| `start` | `id` | A new utterance under the message id the client made (UUID); drops any utterance not yet ended |
| (binary) | | 4 bytes of big-endian frame number from 0, then 16 kHz mono 16-bit little-endian PCM, about 100 ms |
| `peek` | `frames` | At a pause: hear the first `frames` frames now, while the rest of the silence is waited out; the utterance stays open |
| `end` | `frames`, `turn` | The utterance is over after `frames` frames; with `turn` true its words take a chat turn at once, else only the words come back (an open card) |
| `say` | `id`, `text` | A chat turn on these words: typed, or heard words that chose nothing on a card |

From the server:

| `type` | Fields | Meaning |
|---|---|---|
| `ready` | | `hello` was accepted |
| `missing` | `frames` | Frame numbers not received; the device sends them and `end` again |
| `early` | `id`, `text` | What a `peek` heard, so the device can end the wait sooner when it sounds finished |
| `words` | `id`, `text`, `language` | What was heard |
| `unheard` | `id` | Nothing was heard |
| `text` | `add` | More of the reply, as `/v1/chat/stream`'s `text` |
| `restart` | | What was shown is withdrawn, as the stream's `restart` |
| `done` | `turn` | The turn's `TurnOut`; its reply replaces what was shown |
| `failed` | | The turn broke; the message is stored and answered later |
| `error` | `status`, `detail` | A refusal with the HTTP status the clip routes give (413, 415, 422, 429, 503) |

## Rules it keeps

- A `peek` keeps today's head start of the clip routes' early words (A28): when `end` names the same number of frames, its words are used and nothing is heard twice; when more was said, the whole utterance is heard.
  Without it the socket would hear only after the silence and be slower than the clip it replaces.
- Audio stays in memory for one utterance and is dropped once it is heard; it is never written, logged or traced (ADR 0035).
- Nothing of a listen leaves the device before speech is heard there: the socket opens when listening starts, but `start` and the frames kept so far go only when the device's level first passes its speech threshold (or the person ends the utterance), so a listen that hears nobody sends no audio, as the clip routes send no clip of silence.
- An utterance holds at most `speech.MAX_BYTES` (2 MB, about 65 s of this PCM); a longer one is refused with 413, as a clip is.
- Hearing is metered as tier `stt` inside the person's daily budget (`speech.listen`), and a turn is one `run_turn` with `spoken=True`, so Guard, the masker, taint and the turn deadline are unchanged.
- A turn runs as its own task (`turns.Turns`): a socket that drops leaves it running, and its stored reply is what the device reads when it sends the same message id again.
- Nothing in the socket is lost across a reconnect: the device keeps an utterance's frames until its words come back, and after reconnecting sends `start` with the same id and every frame again; hearing twice costs one more `stt` call, and the turn under a known id is answered once.
