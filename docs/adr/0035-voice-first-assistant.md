# 0035. Voice first: Sakha is an assistant you call and talk to

- Status: Proposed
- Date: 2026-10-31
- Deciders: founder (direction given 2026-10-31), writer (this record)

## Context

On the first day of daily use the founder found a text app: a capture box, Today, chat.
The founder's direction (2026-10-31): Sakha is an assistant in the manner of Google Assistant, Gemini and ChatGPT's voice mode.
You call it ("Hey Sakha") and it wakes and listens, shows that it is listening, takes speech or typing, and answers aloud; when it needs a decision it asks aloud and the person answers by voice, by tapping a choice or by typing.
Every utterance is understood and then runs the same pipeline a typed message runs today (chat turn, dump, questions, approvals).

[ADR 0007](0007-voice-architecture.md) already chose the voice architecture (a cascade: voice activity detection, speech to text, the model, text to speech) and put voice after the brain gate (M3, M4).
This record changes the order and the shape of the first surface, not the cascade.

What the keys allow today (setting names and counts, 2026-10-31):
- Groq (2 app keys, Zero Data Retention): `whisper-large-v3` ($0.111 an hour) and `whisper-large-v3-turbo` ($0.04 an hour), multilingual, files up to 25 MB, no streaming named ([Groq speech to text](https://console.groq.com/docs/speech-to-text), checked 2026-10-31).
  Groq's text to speech is English and Saudi Arabic only ([Groq text to speech](https://console.groq.com/docs/text-to-speech), checked 2026-10-31).
- The free Gemini keys train on what they get, so they never hear the founder (A-26); the billed Gemini key is still refused (A-76).
- No Azure, ElevenLabs, Deepgram or Sarvam key is set; the speech benchmark (#25, Q-14) has adapters for them but no recordings yet.

## Decision (proposed)

1. Voice becomes the main way in, built now beside the brain gate rather than after it.
2. One voice surface on web and Android: a listening sheet that opens over any screen, a live level meter while the person speaks, the words appearing as they are recognised, a typing field in the same sheet, and the reply spoken and shown.
   A question card or an approval card is read aloud with its choices numbered; "the first one", a number, a choice's words, a tap or typing all answer it, and an approval is never given by voice alone (ADR 0010: the spoken "yes" shows the card and a tap confirms).
3. Speech to text runs on the server through a registry tier (`stt`, ADR 0004), first served by Groq's Whisper; the audio is held in memory for the request and never stored (ADR 0007's consequence), the transcript enters the pipeline as the person's own words, and the call is metered and budgeted like any model call.
4. Text to speech starts on the device (Android's system voices through `expo-speech`, the browser's speech synthesis on web): no cost, nothing leaves the device, Nepali where the device has a Nepali voice.
   A server voice joins through a `tts` tier once a vendor passes the benchmark (Q-14) and Q-9 names the voice.
5. Calling Sakha by name comes in steps, each measured: first a button and Android's assistant gesture (Sakha as the phone's default assistant app), then an on-device wake word "Hey Sakha" if the research (report 34) finds one that meets the license policy (ADR 0014), the battery bar and Q-13's false-trigger test on Nepali and Hindi speech.
   An accidental wake is never stored (ADR 0007).
6. Talk mode (streaming, barge-in, ADR 0007's LiveKit or Pipecat bake-off) follows once the listening sheet works with whole utterances.

## Consequences

- The M3 and M4 voice items (#40, #42, #45, #46) move ahead of the gate's remaining surface work; the brain gate itself (B1 to B8) is unchanged and still decides launch.
- Every voice step is a capability behind an eval bar (ADR 0027): speech to text against the founder's recordings (#25), the spoken choice parser against written cases in English, romanised Nepali and Devanagari, the wake word against Q-13's negatives.
- On-device voices differ by phone, so the first replies may not sound the same everywhere; Q-9 (persona voice) is decided before a server voice is bought.
- The microphone is a new sink of intimate content: no recording is written to disk or logs, and traces carry durations and sizes only (ADR 0020).
