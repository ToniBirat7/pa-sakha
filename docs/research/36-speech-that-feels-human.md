# 36. Speech that feels human: hearing mixed Nepali and English, a voice that sounds alive, and talking in real time

Researched by the writer for the [replan of 2026-10-31](../plan/replan-2026-10-31.md), after the founder's fourth brief ([brief-2026-10-31.md](../product/brief-2026-10-31.md)): "The TTS is not alive", "the Speech to Text is not accurate", "find the best of the models to be picked for the Speech part so that we have real human to human like interaction".
[Report 34](34-voice-assistant.md) compared speech providers for the first voice build; this report does not repeat its tables, and adds what changed or was missing: voices that sound human in Nepali, real-time speech to speech, the evidence on code-switched recognition, and what each route keeps.
Every external fact carries a source opened on 2026-10-31.

## 1. What is wrong today, measured from the code

- Hearing: one clip is recorded, sent whole when the person stops, and transcribed by Groq's `whisper-large-v3` with a fixed bilingual primer (`pa_sakha_core.speech.PRIMER`); nothing is shown until the whole clip is back.
- Speaking: only a voice on the device speaks (ADR 0035), because network voices in Chrome send the text to their maker.
  Device voices are the old concatenative or small neural voices; on the founder's Linux laptop there is no Devanagari voice at all, so a Nepali reply is not spoken.
- Talking: each exchange is record, upload, transcribe, a full chat turn, then speak; there is no overlap between the steps and no way to interrupt except a tap.

The founder's verdict fits all three: the words come back late, the voice sounds like a machine, and it does not feel like a conversation.

## 2. Hearing Nepali, English and both mixed

### 2.1 What the evidence says

- Whisper without adaptation is poor on code-switched Nepali and English: a 2026 model card reports `whisper-large-v3-turbo` at 121.5 WER and 81.6 CER on Nepali-English code-switched speech before fine-tuning, 16.4 and 7.5 after ([Hugging Face, Rupeshdahal07/whisper-large-v3-turbo-ne-en-codeswitch-asr](https://huggingface.co/Rupeshdahal07/whisper-large-v3-turbo-ne-en-codeswitch-asr), checked 2026-10-31).
  A WER above 100 means more errors than words, mostly the model writing a whole sentence in the wrong script or language.
- A 2026 comparison of models on monolingual Nepali found that Whisper models without fine-tuning "mostly hallucinated Hindi or English" ([arXiv 2608.12327](https://arxiv.org/html/2608.12327), checked 2026-10-31).
- The first benchmark of spontaneous Nepali-English podcast speech names script confusion (Devanagari and Latin mixed where they should not be) as the main failure ([arXiv 2610.30860](https://arxiv.org/html/2610.30860), checked 2026-10-31); its test set is public ([Hugging Face, SamaFiroz/nepali-english-codeswitch-podcasts](https://huggingface.co/datasets/SamaFiroz/nepali-english-codeswitch-podcasts), 15.45 hours of real speech, checked 2026-10-31) but its card states no licence, so we use it only after the authors confirm one.
- ElevenLabs publishes 9.4% WER on FLEURS Nepali for Scribe v1 ([ElevenLabs, Nepali speech to text](https://elevenlabs.io/speech-to-text/nepali), checked 2026-10-31); FLEURS is read speech, not code-switched.
- Google's Live API has a speech-to-text model with "automatic language detection with code-switching" and custom vocabulary (`gemini-3.5-transcribe-live-preview`, preview), and the Live API's input transcription accepts a `custom_vocabulary` list of up to 1,000 terms ([Google Cloud, Live API](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/live-api), [Gemini API, Live API capabilities](https://ai.google.dev/gemini-api/docs/live-api/capabilities), both checked 2026-10-31).
- Soniox claims recognition of speech that switches language mid-sentence with per-token language identification ([Soniox, speech to text](https://soniox.com/speech-to-text), checked 2026-10-31); whether Nepali is among its languages was not found on that page.

No published number answers our question: which recogniser writes what the founder says, in the script they mean, with the names of their people spelt right.
That is measured, not read.

### 2.2 Two things that help whatever the recogniser

1. The person's own words as hints.
   Names of people, places, projects and the person's usual English terms are in their memory already; a recogniser that takes a vocabulary (Gemini's `custom_vocabulary`, Whisper's prompt, which our primer already fills) can be biased toward them for that person.
   These are the person's words sent to a route that keeps nothing, the same rule as the audio.
2. One cleaning pass in text after recognition.
   The chat model already reads the transcript; a short instruction to read it as possibly mixed Nepali and English, possibly misrecognised, and to ask when a name is unclear (ADR 0028) costs nothing extra.
   Script normalisation (romanised Nepali kept as written, never "translated" into Hindi) is a line in the prompt and a case in the evals, not a new model.

### 2.3 The bake-off

`pa_sakha_evals.speech stt` already runs several recognisers over a folder of clips and scores WER and CER per engine.
Run it on:
- the founder's own clips from `speech sheet` (the sheet already mixes English, romanised Nepali and Devanagari Nepali), the set that matters most;
- FLEURS Nepali test ([Hugging Face, google/fleurs](https://huggingface.co/datasets/google/fleurs), CC-BY-4.0 on the card, checked 2026-10-31) for read Nepali;
- the podcast set above once its licence is known.
Engines: Groq `whisper-large-v3` (today), Gemini transcription through the paid key (which does not train), and, once keys exist, ElevenLabs Scribe v2, Azure `ne-NP`, OpenAI `gpt-4o-transcribe` and Soniox.
Public and the founder's own clips may go to any route for the bake-off with the founder's consent; only the winner's route must keep nothing for real use.
The bar for a switch: lower WER on the founder's clips with no regression on FLEURS, and the script right (Devanagari stays Devanagari, romanised stays romanised) in at least 95% of clips.

## 3. A voice that sounds alive

| Voice | Nepali | What keeps it | Word timing for captions | Price | Source (checked 2026-10-31) |
|---|---|---|---|---|---|
| Gemini 3.8 Flash TTS (`gemini-3.8-flash-tts`) | Yes, among 130+ languages, detected from the text | Gemini API paid tier logs for abuse detection; Vertex AI keeps nothing once the abuse-monitoring exception is granted | No alignment returned | $0.50 per 1M text tokens in, $9.00 per 1M audio tokens out until 2026-12-31, then $1.00 and $18.00 | [model page](https://ai.google.dev/gemini-api/docs/models/gemini-3.8-flash-tts), [pricing](https://ai.google.dev/gemini-api/docs/pricing), [Vertex ZDR](https://docs.cloud.google.com/gemini-enterprise-agent-platform/resources/zero-data-retention) |
| Gemini-TTS on Cloud Text-to-Speech (`gemini-2.5-flash-tts`, `gemini-3.1-flash-tts-preview` and others) | `ne-NP`, Preview | Google Cloud terms | No | Cloud TTS pricing | [Cloud TTS, Gemini-TTS](https://docs.cloud.google.com/text-to-speech/docs/gemini-tts) |
| Azure neural voices (`ne-NP-HemkalaNeural`, `ne-NP-SagarNeural`) | Yes, dedicated | Real-time synthesis: "Microsoft doesn't retain or store the text" and "doesn't store audio" | Word boundary events | Report 34: $16 per 1M characters | [Azure TTS data and privacy](https://learn.microsoft.com/en-us/azure/ai-foundry/responsible-ai/speech-service/text-to-speech/data-privacy-security) |
| ElevenLabs Eleven v3 | Yes | Zero Retention Mode only on enterprise terms (report 34) | Word timestamps | Report 34: $80 to $100 per 1M characters | report 34 |
| Device voices (today) | Android often; Linux none | Never leaves the device | Android `onRangeStart`, Chrome `boundary` | Free | report 35 |

A Nepali developer who narrates news compared four of these by ear in May 2026: ElevenLabs v3 "excellent", Azure "good" but "not exactly on the same level", Deepgram Aura-2 unusable for Nepali, and Gemini 3.1 Flash TTS "comparable to ElevenLabs to my ear, with a few quirks" at about a tenth of the cost, which became their production choice ([bishal.io](https://bishal.io/blog/how-i-picked-nepali-voice-for-k-cha-khabar/), checked 2026-10-31).
One listener's ear is a lead, not a verdict: `pa_sakha_evals.speech tts` renders the same lines through each engine for the founder to rate blind.

Gemini 3.8 TTS also takes a delivery style per turn and inline sounds such as `<laugh>`, `<sigh>` and `<short pause>` ([model page](https://ai.google.dev/gemini-api/docs/models/gemini-3.8-flash-tts), checked 2026-10-31): that, more than the timbre, is what makes a voice sound present.
Its missing word timing is solved as the web already does it: speak sentence by sentence and light the sentence being said.

What a reply holds is the person's own life, so a voice in the cloud must keep nothing, the same rule as the chat model.
Today that is true without a contract only for Azure's real-time synthesis.
Gemini on Vertex AI keeps nothing once Google grants the abuse-monitoring exception, which is asked for through Google Cloud sales on invoiced billing ([Vertex ZDR](https://docs.cloud.google.com/gemini-enterprise-agent-platform/resources/zero-data-retention), checked 2026-10-31).
Corrected 2026-11-01: Google's pages no longer name invoiced billing or a request form; Google models other than its "Frontier" ones are exempt from prompt logging for abuse monitoring by default for customers with a Google Cloud Master Agreement, and are otherwise logged for up to 90 days ([Vertex abuse monitoring](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/learn/abuse-monitoring), checked 2026-11-01), so keeping nothing on Vertex means that agreement, asked for through Google Cloud sales, with caching turned off as the ZDR page says.

## 4. Talking in real time

### 4.1 Two shapes

1. A pipeline, as now, made to overlap: words stream in while the person speaks, the chat turn starts the moment they stop, and the first sentence of the reply is spoken while the rest is still being written.
2. One model that hears and speaks: Google's `gemini-3.8-live` (generally available on Vertex AI, "dynamic multilingual switching", affective dialogue; Nepali `ne` in the Gemini API's Live language table, with native audio models that "can switch between languages naturally during conversation") or OpenAI's realtime models ([Google Cloud, Live API](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/live-api), [Gemini API, Live API capabilities](https://ai.google.dev/gemini-api/docs/live-api/capabilities), both checked 2026-10-31).
   The Live API interrupts itself when the person speaks ("the ongoing generation is canceled and discarded") and transcribes both sides on request (same sources).
   Price: $3.00 per 1M audio tokens in and $12.00 out, about $0.005 and $0.018 a minute ([pricing](https://ai.google.dev/gemini-api/docs/pricing), checked 2026-10-31).

### 4.2 What the second shape costs us

A speech-to-speech model is the brain for that conversation, so everything our brain promises has to hold inside it:
- The masker cannot work on audio: figures said aloud reach the provider as speech, not as "[m1 money]" (CLAUDE.md, ADR 0034).
- Every tool call must still pass `Guard` and its approvals; the Live API supports function calling, so the brain's tools can be offered, but our turn state (ADR 0030), refs, budgets and taint (ADR 0010) were built around a text turn.
- Memory retrieval happens before a turn in our design; a live session would fetch it by tool, mid-conversation.
- Retention: OpenAI lists `/v1/realtime` as eligible for zero data retention, with 30 days of abuse-monitoring retention otherwise ([OpenAI, data controls](https://developers.openai.com/api/docs/guides/your-data), checked 2026-10-31); Google's Live API keeps nothing on Vertex with the exception granted and session resumption left off ([Vertex ZDR](https://docs.cloud.google.com/gemini-enterprise-agent-platform/resources/zero-data-retention), checked 2026-10-31).
  Neither is in place for this organisation today.

### 4.3 The middle shape

A live model can do the talking while our brain does the thinking: the live session handles turn taking, short acknowledgements and reading out, and calls one tool, Sakha's chat turn, with the words it heard; what it says back is what the turn returned.
That keeps the masker, Guard, memory and turn state as they are, and gains interruption and a human voice, at the price of the turn's own latency inside the conversation (a spoken "one moment" covers it).
It is a trial for later (ADR 0027), not the first step.

## 5. Recommendation

In order, each behind an eval and the founder's ear:
1. Now, no new provider: overlap the pipeline.
   Start speaking the first sentence of the reply as soon as it exists (stream the chat turn's text, speak by sentence), and show the words heard the moment they are back.
   Measure the time from the end of speech to the first sound on the founder's phone and laptop; target under 1.5 s on the local stack.
2. Run the hearing bake-off (section 2.3) on the founder's clips and FLEURS, and the listening test for voices (section 3) with Gemini 3.8 Flash TTS, Gemini-TTS `ne-NP`, Azure Hemkala and Sagar, and the device voice.
3. Put the winning voice behind `POST /v1/voice/speech` (the route A18 planned for Piper), on a route that keeps nothing: Azure real-time synthesis qualifies today; Gemini only on Vertex with the exception granted.
   The device voice stays the fallback and the choice for anyone who prefers it.
4. Bias recognition with the person's own names (section 2.2) once the bake-off picks a recogniser that takes a vocabulary.
5. Later, as a `try/` trial: the middle shape (section 4.3) on `gemini-3.8-live` or OpenAI's realtime model, once one of them keeps nothing for us.

Piper (A18's plan) is dropped as the main voice: it is the robotic sound the founder rejected.

## 6. Founder decisions this needs

Q-68 in [open questions](../plan/open-questions.md): which provider agreements to start (Google Cloud with invoiced billing and the abuse-monitoring exception, OpenAI zero data retention, Azure Speech), and consent to send the founder's own recorded clips to providers for the bake-off.
