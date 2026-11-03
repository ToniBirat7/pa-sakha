# 42. Gemini speech on the free keys: what A-92 accepted, what the code assumes, and the way back

Written 2026-11-03 by Claude, the day the founder decided [A-92](../plan/open-questions.md): Gemini's free AI Studio keys hear every user's speech, speak every reply in the prebuilt voice Aoede, and read brain dumps and chat captures.
This is the sourced record of that decision.
[Report 36](36-speech-that-feels-human.md) is the earlier speech research and is not repeated here.
Every external fact below was read on 2026-11-03 from the page linked beside it.
Google's developer docs moved: `https://ai.google.dev/gemini-api/terms` answers 301 to `https://aistudio.google.com/docs/terms`, and the other `ai.google.dev/gemini-api/docs/...` pages answer from `aistudio.google.com/docs/...`; the links below are where the text now lives.

## 1. The terms: free tier against paid tier (checked 2026-11-03)

The Gemini API Additional Terms of Service shown on 2026-11-03 are "Effective March 23, 2026" ([terms](https://aistudio.google.com/docs/terms)).

### 1.1 What makes a request free or paid

- "Your access to Gemini API is a 'Paid Service' only when accessing the API through a Cloud Project associated with an active billing account" ([terms, Paid Services](https://aistudio.google.com/docs/terms#paid-services)).
  A key from a project with no billing account is on the Unpaid Services, whatever the request.

### 1.2 Use of content and human review

| | Unpaid Services (the free keys) | Paid Services |
|---|---|---|
| Used to improve Google's products | Yes: "Google uses the content you submit to the Services and any generated responses to provide, improve, and develop Google products and services and machine learning technologies" | No: "Google doesn't use your prompts (including associated system instructions, cached content, and files such as images, videos, or documents) or responses to improve our products" |
| Human review | "human reviewers may read, annotate, and process your API input and output", after Google disconnects the data "from your Google Account, API key, and Cloud project" | Only for abuse: authorized Google employees may assess prompts and outputs flagged by safety filters ([usage policies](https://aistudio.google.com/docs/usage-policies)) |
| Processing terms | Google's Privacy Policy | The Data Processing Addendum for Products Where Google is a Data Processor |
| Google's own advice | "**Do not submit sensitive, confidential, or personal information to the Unpaid Services.**" | None of that kind |

Sources: [terms, Unpaid Services](https://aistudio.google.com/docs/terms#data-use-unpaid) and [terms, Paid Services](https://aistudio.google.com/docs/terms#data-use-paid).
The pricing page says the same per model: "Used to improve our products: Yes" on the free tier and "No" on the paid tier for `gemini-3.1-flash-lite`, `gemini-3.5-flash-lite`, `gemini-3.8-flash-tts` and `gemini-3.8-flash-lite-tts` ([pricing](https://aistudio.google.com/docs/pricing)).

A-92 sends exactly what that bold line names: a person's voice, the text of replies about their life, and their dumps.
The founder accepted the training and the reviewers; the terms' instruction not to send personal information is not mentioned in the A-92 row or in the draft privacy policy, and counsel should see it (section 6).

### 1.3 Retention

- Abuse monitoring: "Google retains the following data for fifty-five (55) days": prompts, contextual information and output ([usage policies, How We Handle Data](https://aistudio.google.com/docs/usage-policies#how-we-handle-data)).
  The page does not divide this by tier; it is where the registry's `retention_days = 55` comes from.
- Paid Services: "Google logs prompts and responses for a limited period of time, solely for detecting and preventing violations of the Prohibited Use Policy", and the data "may be stored transiently or cached in any country in which Google or its agents maintain facilities" ([terms](https://aistudio.google.com/docs/terms#data-use-paid)).
- Unpaid Services: no page read on 2026-11-03 states how long content kept to improve Google's products, or shown to reviewers, is kept.
  Not verified; the 55 days are the abuse-monitoring copy only, so on the free keys 55 days is a floor we know of, not a limit.
- Developer logs are a separate store, "only available for projects on the Gemini API paid tier"; since 2026-10-26 a new paid project stores `generateContent` requests by default (`store=true`) for 55 days unless `store=false` is set on the request or logging is turned off in AI Studio ([logs and datasets](https://aistudio.google.com/docs/logs-datasets), [changelog, 2026-10-26](https://aistudio.google.com/docs/changelog)).

### 1.4 Where the free tier may be used

- "You may only access the Services (or make API Clients available to users) within an available region" ([terms, Use Restrictions](https://aistudio.google.com/docs/terms#use-restrictions)).
- The available-regions page lists 230 countries and territories, among them **Nepal** and **India** ([available regions](https://aistudio.google.com/docs/available-regions)).
  So the founder's laptop in Kathmandu, a user in Nepal, and the planned API host in AWS `ap-south-1` (Mumbai, `infra/tofu/variables.tf`) are all in available regions.
- "You may use only Paid Services when making API Clients available to users in the European Economic Area, Switzerland, or the United Kingdom", and for anyone there the paid data terms apply to all Services ([terms](https://aistudio.google.com/docs/terms#use-restrictions)).
  Sakha has no check on where a user is; a person in the UK (a large Nepali diaspora) would put the free keys outside the terms.
- "You must be 18 years of age or older to use the APIs", and an app "likely to be accessed by individuals under the age of 18" may not use them ([terms, Age Requirements](https://aistudio.google.com/docs/terms#age-requirements)); Sakha's 18+ rule (privacy policy section 3) fits.
- Free tier eligibility is decided per Google Cloud project; a project refused it returns `403 PERMISSION_DENIED`, and a new key in the same project does not help ([troubleshooting](https://aistudio.google.com/docs/troubleshooting#free-tier-unavailable)).

## 2. The models the code uses, and what Google says about each (checked 2026-11-03)

Ids read from `packages/core-py/src/pa_sakha_core/llm/models.toml` and `models.free.toml`.

| Role | Registry entry | Model id | Status ([deprecations](https://aistudio.google.com/docs/deprecations)) |
|---|---|---|---|
| Hearing, first | `listeners.gemini` | `gemini-3.1-flash-lite` | GA; released 2026-05-07; earliest shutdown 2027-05-07, replacement `gemini-3.5-flash-lite` |
| Speaking, first | `speakers.gemini` | `gemini-3.8-flash-tts` | Released 2026-09-22, no shutdown date announced |
| Speaking, when the first is busy | `speakers.gemini_lite` | `gemini-3.8-flash-lite-tts` | Released 2026-09-22, no shutdown date announced |
| Dumps and chat captures (`extract` tier, free registry) | `endpoints.flash_lite`, then `endpoints.flash_31_lite` | `gemini-3.5-flash-lite`, then `gemini-3.1-flash-lite` | 3.5: released 2026-07-21, no shutdown date announced |

All four ids exist on the model pages and the pricing page, each with a free tier ([3.1 Flash-Lite](https://aistudio.google.com/docs/models/gemini-3.1-flash-lite), [3.5 Flash-Lite](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite), [3.8 Flash TTS](https://aistudio.google.com/docs/models/gemini-3.8-flash-tts), [3.8 Flash-Lite TTS](https://aistudio.google.com/docs/models/gemini-3.8-flash-lite-tts), [pricing](https://aistudio.google.com/docs/pricing)).

### 2.1 Hearing (`speech.py`)

- Both Flash-Lite models take "Text, Image, Video, Audio, and PDF" in and give text out, with a 1,048,576-token input limit (model pages above).
- Formats Gemini accepts: `audio/wav`, `audio/mp3`, `audio/aiff`, `audio/aac`, `audio/ogg`, `audio/flac`, `audio/mpeg`, `audio/m4a`, `audio/l16`, `audio/opus`, `audio/alaw`, `audio/mulaw`, `audio/webm` ([audio understanding, supported formats](https://aistudio.google.com/docs/audio#supported-formats)).
  So webm, Ogg Opus, AAC, m4a, wav and mp3 are all on the list.
  The code passes the client's content type through unchanged (`inlineData.mimeType = kind`), and `speech.KINDS` also admits `audio/mp4`, `audio/x-m4a` and `audio/x-wav`, which are not on Google's list; whether Gemini takes them is not verified.
- Inline audio: "For small audio files under 20MB total request size" ([audio, inline](https://aistudio.google.com/docs/audio#inline-audio)); the route's own limit is 2 MB and 60 s (`speech.MAX_BYTES`, `MAX_SECONDS`), about 2.7 MB once base64-encoded.
- Cost of a clip in tokens: 32 tokens per second ("1 minute = 1,920 tokens"), audio downsampled to 16 Kbps and mixed to one channel ([audio, technical details](https://aistudio.google.com/docs/audio#technical-details)).
- Nepali: neither the audio understanding guide nor the Flash-Lite model pages publish a language list for audio input.
  That Flash-Lite hears Nepali, English and the two mixed is not verified by Google's docs; it rests on the founder's own clip (registry comment, 2026-11-03).
- Sampling: Google advises that "for earlier Gemini 3 models, keep these parameters at their default values to avoid degraded reasoning performance", and that Gemini 3.6 and later ignore `temperature` and will answer 400 to it "in a future release" ([troubleshooting](https://aistudio.google.com/docs/troubleshooting#check-api)).
  `speech._gemini` sends `temperature: 0` to `gemini-3.1-flash-lite`.
- A dedicated model now exists: `gemini-3.5-transcribe` lists Nepali (`ne-NP`) among 85+ locales, "handles intra-sentence and inter-sentential code-switching without manual configuration", takes up to 1,000 `custom_vocabulary` terms, and is free of charge on the free tier (also "Used to improve our products: Yes") ([transcribe guide](https://aistudio.google.com/docs/transcribe), [model page](https://aistudio.google.com/docs/models/gemini-3.5-transcribe), [pricing](https://aistudio.google.com/docs/pricing#gemini-3.5-transcribe)).
  Its examples use the Interactions API and the Files API; it belongs in the hearing bake-off of report 36 section 2.3, not in the code untested.

### 2.2 Speaking (`speaking.py`)

- Output format: "Unary requests (`stream=False`): Return complete **WAV (`audio/wav`)** audio with a RIFF header (24 kHz, mono, 16-bit signed little-endian PCM). You can write the decoded base64 bytes directly to a `.wav` file without manually adding a WAV container" ([speech generation, audio output formats](https://aistudio.google.com/docs/speech-generation#audio-output-formats)).
  Earlier TTS models returned "headerless raw PCM `audio/l16`"; the 3.8 migration guide says to remove a manual WAV wrapper ([3.8 Flash TTS, migration guide](https://aistudio.google.com/docs/models/gemini-3.8-flash-tts)).
  `speaking._gemini` still wraps whatever comes back in a new 24 kHz WAV header (`_wav`), so a 3.8 answer becomes a WAV inside a WAV whose first 44 bytes of "audio" are the inner header.
  The eval engine already tells the two apart (`evals/src/pa_sakha_evals/speech/engines.py`, "3.8 TTS returns a WAV file"); the app does not.
- `generateContent` can also ask for another encoding: `generationConfig.responseFormat.audio.mimeType` takes `AUDIO_MP3`, `AUDIO_OGG_OPUS`, `AUDIO_L16`, `AUDIO_WAV`, `AUDIO_ALAW` or `AUDIO_MULAW` ([API reference, generateContent](https://aistudio.google.com/api-reference/generate-content)); Ogg Opus or MP3 would be far smaller on a phone than WAV.
- Prebuilt voices: 30 featured voices, among them "Aoede (Breezy)", plus an Extended Voice Library (`GET /v1beta/voices`), Voice design and Voice replication ([speech generation, voices](https://aistudio.google.com/docs/speech-generation#prebuilt-voices)).
- Style: 3.8 TTS "treats the `text` field strictly as a verbatim transcript"; sustained delivery goes in `speech_metadata.style` on each part, and only point-in-time sounds (`<laugh>`, `<sigh>`, `<short pause>`) go inline ([speech generation, controllable](https://aistudio.google.com/docs/speech-generation#controllable)).
  The reference lists `speechMetadata` on a `Part` with `speaker` and `style` ([API reference](https://aistudio.google.com/api-reference/generate-content)).
  The code does this: the registry's `style` ("a warm, cheerful friend from Kathmandu, relaxed and natural") goes in `part.speechMetadata.style` and the sentence alone in `part.text`, the voice in `speechConfig.voiceConfig.prebuiltVoiceConfig.voiceName`.
- Limits per request: 8,192 input tokens and 16,384 output tokens (model pages); a sentence is at most 600 characters (`speaking.MAX_CHARS`).
- Nepali: "Nepali (individual language)" is supported by both `gemini-3.8-flash-tts` (130+ languages) and `gemini-3.8-flash-lite-tts` (100+), and both detect the language from the text with no language code ([speech generation, languages](https://aistudio.google.com/docs/speech-generation#languages)).
  How well Aoede says romanised Nepali is not published; it is the founder's ear.
- Price on the paid tier, for later: 3.8 Flash TTS output is "$0.00225 per 10s audio through December 31, 2026" and $0.0045 from 2027-01-01; 3.8 Flash-Lite TTS $0.0015 and $0.003 ([pricing](https://aistudio.google.com/docs/pricing#gemini-3.8-flash-tts)).
  Both are billed by audio tokens (25 a second), not by characters as the registry's `usd_per_million_chars` assumes.

## 3. Free-tier rate limits (checked 2026-11-03)

- Google's rate-limit page publishes no per-model figures: "Rate limits depend on a variety of factors (such as your usage tier) and can be viewed in Google AI Studio", and "Specified rate limits are not guaranteed and actual capacity may vary" ([rate limits](https://aistudio.google.com/docs/rate-limits#current-rate-limits)).
  The free requests per minute and per day of `gemini-3.1-flash-lite`, `gemini-3.8-flash-tts` and `gemini-3.8-flash-lite-tts` are **not verified**: they are on each project's AI Studio page, which needs the founder's sign-in.
- What the page does say: "Rate limits are applied per project, not per API key"; requests per day "reset at midnight Pacific time"; limits are "more restricted for experimental and preview models"; the free tier has no spend-based limit ([rate limits](https://aistudio.google.com/docs/rate-limits#how-rate-limits-work)).
- The registry's only Gemini figures are the 2026-09-29 reading for the free `flash_lite` (`gemini-3.5-flash-lite`: 15 RPM, 500 RPD) and `gemini_flash` (5 RPM, 20 RPD); the file itself says the page stopped listing them on 2026-10-02.
  The listener and the two speakers carry no `limits`.
- The key rotation in `speech.rotated` spreads load only across keys in different projects; keys in one project share its limits.
  The project measured on 2026-10-14 that the free keys also share one tokens-a-minute limit on large prompts (CLAUDE.md, the router gotcha).

## 4. What we measured, and how the code copes

From [the progress log, Day 25](../plan/progress-log.md) (2026-11-03) and the registry comments:
- Hearing a clip on the free keys took 2 to 8 s; saying one sentence took 3 to 5 s.
- Speech requests met frequent 503 and 429 answers; "high demand" answered half the tries of `gemini-3.8-flash-tts` that day, and one key answered 402 during a check.
- Google's guidance for 429 and 503 is exponential backoff with jitter, and not to retry 400, 402 or 403 ([troubleshooting, retry strategy](https://aistudio.google.com/docs/troubleshooting#retry-strategy)).

What the code does instead (read 2026-11-03):
1. Each listener and speaker starts at the next key in turn (`speech.rotated`), so turns are spread over the keys rather than spending the first one.
2. A Gemini request tries at most four keys (`GEMINI_TRIES`), at once and with no backoff, inside a budget: 12 s for hearing a clip (`HEAR_BUDGET_S`), 8 s for each Gemini voice saying a sentence (`SAY_BUDGET_S`); each try's timeout is the smaller of the endpoint's `timeout_s` (20 s to hear, 15 s to speak) and what is left of the budget.
3. Hearing then falls to Groq `whisper-large-v3`, then `whisper-large-v3-turbo` (zero retention, A-27), each key in turn.
4. Speaking falls from `gemini-3.8-flash-tts` to `gemini-3.8-flash-lite-tts`, then Azure when its key is set, and when no speaker answers the route returns 503 and the client says the sentence in a voice on the device (`cloudSpeech` in `packages/ts-core/src/voice.ts`); a 429 or "no voice is set up" stops it asking for the rest of the reply.
5. A 400, 413, 415 or 422 from Gemini is taken as the clip's or the text's fault and is not tried elsewhere: hearing answers 415 and speaking 422, without trying Whisper or the device voice through the server.
   Google also uses 400 for `failed_precondition` ("for example, disabled billing") and `parameter_unknown` ([API errors](https://aistudio.google.com/docs/api-errors)), so one such key, or a `temperature` refused in future, would end the request instead of passing it on.
6. The dumps' `extract` tier keeps its own rule: an intimate dump or capture goes only to endpoints that keep nothing.
   No such rule applies to speech: a clip is heard before anything knows what it is about, and every sentence of a reply, whatever its subject, is offered to Gemini first.

## 5. If A-92 is withdrawn: the paid tier or Vertex AI

### 5.1 Paid AI Studio key (does not train; still 55 days of abuse logs)

1. Point `listeners.gemini`, `speakers.gemini` and `speakers.gemini_lite` at the paid keys: `speech.py` and `speaking.py` take the Gemini path only for `provider == "google"`, and `Speaker.provider` allows only `azure` and `google`, so both modules and the registry type need `google_paid`.
2. Set `trains = false` and drop `allowed_by`; `may_hear` and `may_say` still refuse an endpoint that is not `zdr`, so the paid route needs its own recorded founder decision (as A-30 is for paid Gemini text).
3. Turn off Generate Content logging in AI Studio for the paid project, or send `store=false` on each request, since a project created on or after 2026-10-26 stores requests by default for 55 days (section 1.3).
4. Give the speakers a price per audio token (section 2.2) and the listener a price per audio token in, not per hour, so `spent_today` and the daily caps see real cost.
5. Move the free `extract` chain off `flash_lite` and `flash_31_lite` to `paid_flash_lite` and drop its `allowed_by`.
6. Rewrite the in-app notice (`ts-core/privacy.ts`) and the draft privacy policy back to "no provider trains on your content".
This is also the only lawful route for any user in the EEA, Switzerland or the UK (section 1.4).

### 5.2 Vertex AI (Gemini Enterprise Agent Platform), to keep nothing

1. A Google Cloud Master Agreement: Google models that are not "Frontier" or "Advanced AI" may have flagged prompts logged for up to 90 days and reviewed, and "customers with a Google Cloud Master Agreement are exempt from prompt logging for this abuse monitoring by default" ([abuse monitoring](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/abuse-monitoring)).
2. Turn off implicit caching for the project (`cacheConfig` with `disableCache: true`; in-memory and durable caches otherwise keep data up to 24 hours), leave request-response logging off, never use Grounding with Google Search or Maps, and send `store=false` to the Interactions API ([zero data retention](https://docs.cloud.google.com/gemini-enterprise-agent-platform/resources/zero-data-retention)).
3. A new provider in the router: Vertex authenticates with Google Cloud credentials, not an `x-goog-api-key`, on a regional or global endpoint; the key pool and `api_keys` do not cover it.
4. Region: `gemini-3.5-flash-lite` is served in `asia-south1` (Mumbai, beside the AWS host), `gemini-3.1-flash-lite` only `global`, `us` and `eu` ([3.5 Flash-Lite](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/gemini/3-5-flash-lite), [3.1 Flash-Lite](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/gemini/3-1-flash-lite)), so the listener would move to 3.5.
   The 3.8 TTS models are GA "through the Agent Platform API and Agent Studio" and not through the Cloud Text-to-Speech API ([Cloud TTS, Gemini-TTS](https://docs.cloud.google.com/text-to-speech/docs/gemini-tts)); their Vertex regions are not verified.
5. Once the agreement and settings are confirmed, mark the entries `zdr = true`, `trains = false`, `retention_days = 0`, drop `allowed_by`, and speech meets ADR 0035's original rule with no special decision.
6. Q-68 (which provider agreements to start) is where this begins.

## 6. What the code and docs say that the sources do not

1. `speaking._gemini` wraps the audio in a WAV header as if it were bare PCM; 3.8 TTS returns a whole WAV by default (section 2.2).
   The comment above `PCM_RATE` in `speaking.py` says the voice "comes back as 16-bit PCM at 24 kHz", which was true of the models before 3.8.
   Fix: read `inlineData.mimeType` and wrap only `audio/l16`, or ask for `AUDIO_OGG_OPUS` or `AUDIO_MP3`; a test with a RIFF answer would hold it.
   Not verified against a live answer when written (no model call was made for this report); verified the same day by the writer: a live `gemini-3.8-flash-tts` answer begins with `RIFF`, and the app's audio carried a second `RIFF` header at byte 44.
2. `speech._gemini` sends `temperature: 0`, against Google's advice for Gemini 3 models, and the 400 it may bring on later models is handled as a refused clip (sections 2.1 and 4).
3. `speech.KINDS` passes `audio/mp4`, `audio/x-m4a` and `audio/x-wav` to Gemini, which are not on its list of audio types; mapping them to `audio/m4a` and `audio/wav` before the request would remove the doubt (section 2.1).
4. The registry's `retention_days = 55` on the free listener and speakers, and the privacy policy's table ("Google (Gemini API) | 55 days") with "They keep them for a limited time to detect abuse and then delete them", describe the abuse-monitoring copy; for content Google keeps to improve its products on the free tier no period is published (section 1.3).
5. The terms say "Do not submit sensitive, confidential, or personal information to the Unpaid Services"; neither A-92's row nor the privacy policy says that Google's own terms advise against what A-92 does (section 1.2).
6. The privacy policy's provider row lists "Your voice recordings, the text of spoken replies, [your dumps] and your chat messages, except text Sakha recognises as about the most personal things"; the exception holds for dumps and chat captures, but voice clips and spoken replies go to Gemini whatever they are about (section 4, item 6).
7. The free tier may not serve users in the EEA, Switzerland or the UK; the app has no such check, and the policy does not say it (section 1.4).
8. Free-tier rate limits for the speech models are not published; nothing in the registry or the code assumes a figure for them, and the two Gemini text figures it has date from 2026-09-29 (section 3).
9. `gemini-3.1-flash-lite`, the listener, may shut down from 2027-05-07 (section 2).

On 2026-11-03, after this report, items 1 and 3 and the 400 of items 2 and 5 were fixed in `speaking.py` and `speech.py` with tests; `temperature: 0` stays until a hearing trial (ADR 0027), and items 4 to 7 went to the privacy policy's drafting notes for counsel.
The same evening both voices were asked for each format of section 2.2 on one 5-second sentence: WAV 244 KB, MP3 100 KB (128 kbps, 44.1 kHz, mono), and Ogg Opus refused with 400 ("Audio MIME type AUDIO_OGG_OPUS is not supported"), so the app now asks for MP3.
