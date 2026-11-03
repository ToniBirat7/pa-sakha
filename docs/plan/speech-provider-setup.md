# Speech providers: what the founder sets up

The founder said yes to starting Azure Speech and Google Cloud (Vertex AI) for speech, and to sending their recorded sheet clips to each once for the comparison (A-89 in [open questions](open-questions.md)).
Accounts, billing and keys are the founder's; this page is the steps, in order, and what the writer does once a key is there.
Background: [report 36](../research/36-speech-that-feels-human.md).

Changed on 2026-11-03: the founder chose Gemini's free AI Studio keys for hearing and speaking, for everyone, in the Aoede voice (A-92), and that is what the app runs now, with Groq Whisper and the device voice as the fallbacks.
Nothing on this page is needed for that.
Azure stays an option for a voice that keeps nothing, and Vertex AI for Gemini that keeps nothing, if A-92 is ever withdrawn or its disclosure is not accepted; the steps below are kept for that case.

## What each provider is for

| Provider | Bake-off (the founder's clips, once) | Real use (people's replies and words) |
|---|---|---|
| Azure Speech | Hearing (`ne-NP`, `en-US`, `hi-IN`) and the voices `ne-NP-HemkalaNeural` and `ne-NP-SagarNeural` | Speaking replies: real-time synthesis keeps neither text nor audio ([Azure TTS data and privacy](https://learn.microsoft.com/en-us/azure/ai-foundry/responsible-ai/speech-service/text-to-speech/data-privacy-security), checked 2026-10-31); hearing only after its own retention terms are checked |
| Google Cloud, Vertex AI | Gemini 3.8 Flash TTS and Gemini transcription | Only once Google keeps nothing for us (below) |

The bake-off may use a route that keeps data for a while, because the clips are the founder's own and they agreed; real use may not.

## Azure Speech (about 15 minutes)

1. Sign in at [portal.azure.com](https://portal.azure.com) with a Microsoft account and create a subscription; Azure asks for a card even for the free tier.
2. Create a Speech resource ("Create an AI Services resource for Speech", [Azure quickstart](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/get-started-text-to-speech), checked 2026-11-01).
   Region: **Central India** (`centralindia`), the nearest to Kathmandu with neural voices and real-time hearing ([Azure Speech regions](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/regions), checked 2026-11-01).
   Pricing tier: **Free F0**, which gives 0.5 million characters of neural voice and 5 hours of real-time hearing a month ([Azure Speech pricing](https://azure.microsoft.com/en-us/pricing/details/cognitive-services/speech-services/), checked 2026-11-01); the bake-off needs a small part of that.
3. Open the resource ("Go to resource"), then "Keys and Endpoint": copy Key 1 and note the region.
4. Put the key in `.env` on the line the writer gives in chat, and tell the writer the region.
   Never paste a key into a chat, an issue or a document.

## Google Cloud, Vertex AI (about 20 minutes, plus sales for real use)

1. At [console.cloud.google.com](https://console.cloud.google.com) create a project for pa-sakha alone and attach a billing account.
2. In that project enable the Vertex AI API.
3. Create a service account for pa-sakha with the role "Vertex AI User" only, and create a JSON key for it.
   Keep the JSON file outside the repository (the writer gives the path to name in `.env`).
4. That is enough for the bake-off.
   Until step 5 is done, Google keeps what it is sent for up to 90 days for abuse monitoring ([Vertex abuse monitoring](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/learn/abuse-monitoring), checked 2026-11-01), so only the founder's clips go there.
5. For real use, ask Google Cloud sales for a Google Cloud Master Agreement: with it, Google models other than its "Frontier" ones are exempt from that logging by default (same page).
   Google's pages no longer mention the invoiced-billing route report 36 named; the report is corrected.
   The writer then turns caching off for the project, as the [zero data retention page](https://docs.cloud.google.com/gemini-enterprise-agent-platform/resources/zero-data-retention) (checked 2026-11-01) asks, and never turns on request logging, grounding with Google Search or Live session resumption.

## What the writer does once a key is in `.env`

1. Checks that the setting loads, by name and count only.
2. Runs the hearing and voice bake-off on the founder's sheet clips (`pa_sakha_evals.speech stt` and `tts`), once per provider, on a `try/` branch, and puts the results in front of the founder as a listening page.
3. Puts the winning voice behind `POST /v1/voice/speech` on a route that keeps nothing, with the device voice as the fallback (report 36, step 3).

What waits on the founder besides the keys: the recorded sheet clips (`pa_sakha_evals.speech sheet` prints the sheet).
