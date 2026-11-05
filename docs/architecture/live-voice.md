# Live voice: one socket for a spoken conversation

Report 43's step 2 ([section 9](../research/43-real-time-human-voice.md#9-recommended-architecture-in-steps)): the device streams the microphone to the API while the person speaks, so nothing is uploaded after they stop.
This first version keeps everything a model does as it is today: the same listeners hear the whole utterance once it ends, the same chat turn answers, and the device still asks `POST /v1/voice/speech` for each sentence.
Later steps change one side each: interim words from a live transcriber (step 3) and streamed speech down the same socket (step 4), each a trial under ADR 0027.

## Where it is used

On the phone, Live is Talk first since A-99 (2026-11-04): the conversation through the Live front, hands-free, over its own socket ([talk.md](talk.md)); this socket carries Live's turns when the server has no front or the phone has "Talk hands-free" off.
- The web voice home sends a spoken turn over the socket when the browser has `pa-sakha-live` set to `on` in its local storage, and otherwise as a clip; it records the clip beside the frames, so a socket that cannot be had again falls back to it.
- On the phone it is on by default since 2026-11-04 (report 48 D15: the founder's first end-to-end test ran the clip path because the switch was off), with "Send voice as you speak" in Settings to turn it off; on the web it stays behind `pa-sakha-live` in local storage until its stages are read beside the clip's in `python -m pa_sakha_core.ops voice`: each timed turn says which way it went (`transport`, migration 0059).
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
- A fourth socket of one person in one process is closed with 4429 (`MOST_SOCKETS`), and the device sends its turns as clips.

## Messages

Text frames are JSON objects with a `type`; binary frames carry audio.

From the device:

| `type` | Fields | Meaning |
|---|---|---|
| `hello` | `timezone` | First message: the IANA zone the turn runs in |
| `start` | `id` | A new utterance under the message id the client made (UUID); drops any utterance not yet ended |
| (binary) | | 4 bytes of big-endian frame number from 0, then 16 kHz mono 16-bit little-endian PCM, about 100 ms |
| `peek` | `frames` | At a pause: hear the frames since the last stretch up to `frames` now, while the rest of the silence is waited out; the utterance stays open. A peek 200 frames (20 s) or more past the last stretch ends a stretch |
| `end` | `frames`, `turn` | The utterance is over after `frames` frames; with `turn` true its words take a chat turn at once, else only the words come back (an open card) |
| `say` | `id`, `text` | A chat turn on these words: typed, or heard words that chose nothing on a card |
| `ping` | | Is the socket there? Sent every 4 s while words or a reply are owed |

From the server:

| `type` | Fields | Meaning |
|---|---|---|
| `ready` | | `hello` was accepted |
| `missing` | `frames` | Frame numbers not received; the device sends them and `end` again |
| `early` | `id`, `text` | What a `peek` heard, so the device can end the wait sooner when it sounds finished |
| `words` | `id`, `text`, `language` | What was heard |
| `unheard` | `id` | Nothing was heard |
| `text` | `add`, `id` | More of the reply, as `/v1/chat/stream`'s `text`; `id` (on this and the three below) is the turn's message id, so after a reconnect an older turn still sending answers only its own reply |
| `restart` | `id` | What was shown is withdrawn, as the stream's `restart` |
| `done` | `turn`, `id` | The turn's `TurnOut`; its reply replaces what was shown |
| `failed` | `id` | The turn broke; the message is stored and answered later |
| `error` | `status`, `detail`, `id` | A refusal with the HTTP status the clip routes give (413, 415, 422, 429, 503); with `id`, the turn of that message was refused (429: the person has three turns running, `turns.MOST_TURNS`), and nothing of it was stored |
| `pong` | | The answer to `ping` |

## Speech streamed down (report 43 step 4)

The sentence a person waits on (nothing said or queued before it) is streamed as the voice makes it, with the socket's switch on or off (since 2026-11-04, after the founder found speech slow to start), and the later ones are asked for whole while it plays, as before.
- After a stream that did not play (the server's voice could not start it, or the player gave no sound in time), the device asks for each sentence whole for two minutes, as the server rests a voice that said nothing, so it waits on a stream once and not once a sentence.
- `POST /v1/voice/speech/stream` takes one sentence, within the day's budget, and gives `{url}`; the sentence waits sealed with the person's key in `speech_tickets` (`pa_sakha_api.tickets`, under its ticket's hash) until that address is opened once or five minutes pass, so the address carries no words and any API task can stream it.
- `GET` on it, with the person's sign-in (the phone's player sends the bearer token as a header; the browser its cookie), answers `audio/wav` whose sizes are the largest a WAV holds, read by Media3 and Chrome as "until the stream ends", then 24 kHz PCM as Gemini's `streamGenerateContent` sends it (`speaking.create_streamer`); a voice that never starts answers 503, and the call is metered when the stream ends.
- Measured on the free keys (report 43 section 11): the first 40 ms of sound after 1.11 s, against 3.33 s for the whole sentence as MP3.
- A stream the player cannot open is asked for once more, whole, then the device says it, as for a sentence the server did not say; on the phone a stream with no sound after 5 s counts as one that could not be opened.
- Tickets were one process's memory until 2026-11-04 (hardening backlog B3); a daily step deletes the ones no stream was opened for.

## Talking over Sakha (A-96, phone)

While Sakha speaks on the phone, on the voice home or in the chat's Live pill, starting to talk stops it and listens, as a tap on the light or the wave does.
- It has its own switch in Settings, "Interrupt by talking", off until it is proven on the founder's phone: A-96 keeps it off on the loudspeaker until the echo canceller is shown to hold Sakha's own voice back.
- The microphone is watched through Android's `voice_communication` source, the one the founder's phone runs its echo canceller and noise suppressor on (AOSP and MediaTek effects, read from its `/vendor/etc/audio_effects.xml`, 2026-11-04); `expo-audio` 57.0.5 always opened `MIC`, so `patches/expo-audio@57.0.5.patch` adds an `audioSource` option to its stream (an upgrade of `expo-audio` needs the patch made again or dropped).
- Sound at least 14 dB over the room's level and over -15 dB for 250 ms (`listen.watchForSpeech`, `BARGE_MS`) counts as talking; the watcher keeps only its last 600 ms in memory (`LEAD_FRAMES`) until it hears that, and every frame from then on.
- With the socket on, the watcher's microphone, still open, becomes the listen's (`Watcher.handOver`): those 600 ms are the utterance's first frames and nothing said while listening starts is lost, since Android gives an app one capture at a time and a microphone closed and opened again missed what was said meanwhile (until 2026-11-04).
  On the clip routes the watcher lets the microphone go first, a recording cannot start before itself, and the first word is cut.
- A reply stopped before its end (talked over, tapped, or Live closed) is told to the server as heard up to the word being said (`heardUpTo` in ts-core, from the voice's word offsets), by `POST /v1/chat/{said_id}/heard` under the person's message id, once the turn has its reply; the server takes only words of that reply, in its order, and keeps them sealed in `messages.heard` beside the reply, which stays as written (migration 0062); OpenAI's Realtime API does the same on an interruption, cutting the reply's audio to what was played and dropping its text so the context holds nothing the person did not hear ([`conversation.item.truncate`](https://developers.openai.com/api/reference/resources/realtime/client-events), checked 2026-11-04).

## Waiting on a voice or a listener that is down

- A clip the first listener has not heard in 2.5 s goes to the rest of the chain as well, and the first words back are taken (`speech.HEDGE_S`); a first listener overtaken or wordless twice in a row rests two minutes (`speech.Rests`), and Whisper leads meanwhile.
- A voice that said nothing for a sentence rests two minutes as well, so the sentences after it do not each wait out its 8 s share (`speaking.create_speaker`, `create_streamer`).
- Each request to a listener or a voice is kept in `provider_attempts` like a chat model's (endpoint, key slot, status, latency; no user, no content), so `python -m pa_sakha_core.ops health` shows hearing and speaking as well; before 2026-11-04 it showed only the chat models, which is why a day of Gemini's listener refusing every clip did not show there.
- A key Google refuses for itself (401, 402, 403) is not asked again for a day, by the listeners or the voices (`speech.refused`), as the chat key pool rests one.
- Measured 2026-11-04, when every free Gemini key answered 429, 503 or nothing: 22 one-sentence clips waited 8.6 s at p50 and 12.8 s at most for Whisper's words before, 2.8 s and 3.1 s with the hedge, with the same words.

## Rules it keeps

- A `peek` keeps today's head start of the clip routes' early words (A28): when `end` names the same number of frames, its words are used and nothing is heard twice; when more was said, the whole utterance is heard.
  Without it the socket would hear only after the silence and be slower than the clip it replaces.
- Audio stays in memory for one utterance and is dropped once it is heard; it is never written, logged or traced (ADR 0035).
- Nothing of a listen leaves the device before speech is heard there: the socket opens when listening starts, but `start` and the frames kept so far go only when the device's level first passes its speech threshold (or the person ends the utterance), so a listen that hears nobody sends no audio, as the clip routes send no clip of silence.
- A dump is heard a stretch at a time (`STRETCH_FRAMES` in the route and in `LiveVoice`): at a pause 20 s or more after the last stretch the device sends a `peek`, and the server hears that stretch at once while the person goes on; the end hears only what came after the last stretch, and the words of all are joined in order (language of the longest).
  So an utterance over the socket may run to five minutes (`LIVE_LONGEST_MS`), where a clip stops at 55 s, and its end waits on one short hearing.
  A stretch whose hearing failed is heard again at the end, where its error is the one given; after a reconnect the device sends its stretch peeks again in order, and the server cuts the same stretches.
  In a dump the device asks for no early words at its pauses (they are not the end), so a dump costs one hearing a stretch.
- An utterance holds at most 10 MB (`MOST_BYTES`, five and a half minutes of this PCM); a longer one is refused with 413.
  The phone's way back when the socket cannot be had again is the kept frames as WAV clips of at most 50 s (under the clip routes' 2 MB), each but the last cut at its quietest 100 ms in its last 10 s, heard one after another by `POST /v1/voice/words` and joined (`pieces`, `wordsOf` in `apps/mobile/src/voice/live.ts`); a drop the socket can come back from loses nothing.
- A listener request given up (a hedge loser, a peek overtaken by more words, the socket gone) had sent the clip, so it is metered too, by the clip's length (`speech.CUT_OFF`): Gemini at 32 tokens a second ([Gemini audio](https://aistudio.google.com/docs/audio), checked 2026-11-04), Whisper by the second, with its minimum when the length is not known.
- Hearing is metered as tier `stt` inside the person's daily budget (`speech.listen`), and a turn is one `run_turn` with `spoken=True`, so Guard, the masker, taint and the turn deadline are unchanged.
- A turn runs as its own task (`turns.Turns`): a socket that drops leaves it running, and its stored reply is what the device reads when it sends the same message id again.
- A socket gone half open (a change of network) closes nothing, so the device asks with `ping` every 4 s while words or a reply are owed, and a socket that has said nothing for 10 s is let go and another opened, which is sent what is owed; before 2026-11-04 such a socket held Live on "thinking" for the words' 30 s.
  The server reads the socket while it hears an utterance (the end is its own task), so a slow hearing still answers a ping, and a `start` meanwhile gives up the one being heard.
- Nothing in the socket is lost across a reconnect: the device keeps an utterance's frames until its words come back, and after reconnecting sends `start` with the same id and every frame again (after the `say` of a reply still owed, so the newer utterance's turn is the one started last); hearing twice costs one more `stt` call, and the turn under a known id is answered once.
