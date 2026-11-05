# 50 - The Google models the free keys open, and how the app uses them (as of 2026-11-05)

Date: 2026-11-05, morning.
Scope: every model on the founder's AI Studio rate-limit page, what each one does on the 42 free Gemini keys, whether the app uses every working key and every useful model, and what to change.
Asked by the founder: "see how many apis work and then decide what to use when, which model will be used when and have lots of fallback models".
Audience: founder and engineering.
Data: [50-google-free-models.json](50-google-free-models.json), one entry per model: token limits, free limits per project, how many keys answer, what was measured, where the registry uses it.
Method: `models.list` on one key (no tokens); one tiny request per key per model (counts only, never a key); capability tests on two keys per model; 24 interleaved grounded searches for Gemma 4 26B and 5 more through the app's own `search.search`.
Every external fact carries its URL and was read on 2026-11-05.
"(my reading)" marks an interpretation, "(my design)" a recommendation.

## 1. The short answer

The key pool already uses every working key: each request starts one key after the last request's first key, parallel requests land on different keys, and a key refused for the day (402, 403, 404, an invalid key) rests until the next day (`llm/keys.py`, `KeyPool.order`, `rest_for`).
What it does not do is use every model: a tier's chain moves to its next model only when the one before fails, so nearly all traffic is on 3.5 Flash-Lite.
That is not a capacity problem today: in the last 24 hours the app made 58 requests to 3.5 Flash-Lite over 29 keys, about 0.3% of that one model's day (`python -m pa_sakha_core.ops health`, measured).
The real faults found are three: search runs on a model that ends on 2026-12-01 and answers on 12 keys; the chat brain never meets a stronger model than Flash-Lite, since chat turns, the morning plan and the quarantined reader run on the `fast` tier (`chat.CHAT_TIER`), whose Google models are the two Flash-Lites and Gemma; and Talk, whose fallback is the Live pill, would have rested every key for an hour on a busy or down 3.8 Live, since any failed opening rested its key that long.
The `agent` and `deep` tiers, where 3.8 Flash sits, serve no product code today and name no founder decision, so the app would drop every free Google model from them (`llm/models.free.toml`, the comment over `[tiers]`).
A fourth was in the founder's own evening: in Talk on 2026-11-04, 3.5 Flash-Lite answered requests of 500 to 5,800 tokens (about 40 out) in 18 to 21 s at the median from 20:00 to 22:00 Kathmandu time, the US morning, worst 39 s, where it took about 1.5 s at 11:00 and 19:00, and 3.1 Flash-Lite answered in 1.4 s in those same evening hours (`provider_attempts`, read as the reporting role); with no thinking setting it spent no thought tokens on 2026-11-05, so the time was Google's load, not thinking (measured).
The first, third and fourth are fixed on `main` (sections 4 and 6); the second is a trial (section 6).

## 2. What works on the keys

Of the 42 keys, 39 answer: slots 1 and 8 answer 402 "Your prepayment credits are depleted", slot 21 answers 403 "The Gemini API free tier is not available for this project" (measured, every model).

| Model | Keys that answer | Free limits per project (RPM / TPM / RPD) | Per day over the keys that answer |
|---|---|---|---|
| `gemini-3.5-flash-lite` | 39 | 15 / 250K / 500 | 19,500 |
| `gemini-3.1-flash-lite` | 39 | 15 / 250K / 500 | 19,500 |
| `gemma-4-26b-a4b-it` | 36 (3 answered 500) | 30 / 16K / 14,400 | 518,400 |
| `gemma-4-31b-it` | 8 (31 answered 500 or 504, median 60 s) | 30 / 16K / 14,400 | unusable today |
| `gemini-3.6-flash` | 39 | 5 / 250K / 20 | 780 |
| `gemini-3-flash-preview` | 39 | 5 / 250K / 20 | 780 |
| `gemini-3.8-flash` | 0 (503 "high demand" on all 39) | 5 / 250K / 20 | 780 when it answers |
| `gemini-3.7-flash` | 0 (503 on 37, 504 on 2) | not on the page | unknown |
| `gemini-3.5-flash` | 39 | not on the page | unknown |
| `gemini-2.5-flash` | 12 (27 answer 404 "no longer available to new users") | 5 / 250K / 20 | 240 |
| `gemini-2.5-flash-lite` | 12 (the same 27 answer 404) | 10 / 250K / 20 | 240 |
| `gemini-2.0-flash` | 0 (404 "no longer available") | - | - |
| `gemini-3.5-transcribe` | 39 | 3 / 10K / 25 | 975 |
| `gemini-embedding-001`, `gemini-embedding-2` | 39 each | 100 / 30K / 1,000 | 39,000 each |
| `gemini-3.8-live`, `gemini-3.1-flash-live-preview`, `gemini-2.5-flash-native-audio-latest` | 39 each (a session opened, no tokens) | unlimited / 65K (1M for 2.5) / unlimited | unlimited requests |
| `gemini-3.8-live-extended-thinking` | 0: all 39 refuse with 1007 "BLOCKING function calls are not supported" | unlimited / 65K / unlimited | not as our front, whose tools block |

Limits are from the founder's AI Studio page (<https://aistudio.google.com/rate-limit>, read 2026-11-05); Google says "Rate limits are applied per project, not per API key" and the day turns at midnight Pacific, 13:45 in Kathmandu (<https://aistudio.google.com/docs/rate-limits>, checked 2026-11-05).
The last column holds only because each key is its own project (A-81).
It is requests a day, not tokens a minute: on 2026-10-14 the keys behaved as one bucket of about 60,000 input tokens a minute for large prompts (progress log, Day 18 item 14), so many keys multiply the day's requests and not the minute's tokens.
Nor do many models: on 2026-11-05 at 10:36, ten chat-sized turns on 3.6 Flash (about 12,800 input tokens each, 4 at once) were answered in 4.0 to 6.9 s, and then every large request on 3 Flash and 3.5 Flash-Lite, models not used that hour, was refused with a 429 naming no quota for about three minutes, while small requests passed on all 39 keys (measured).
So the bucket is shared across models as well as keys, and a chain's next Google model does not get round it; Groq does, and so does a smaller prompt (my reading).

Google's model page, checked 2026-11-05 (<https://aistudio.google.com/docs/models>): 3.8 Flash and 3.8 Live are "New", 3.6 Flash is the stable "previous-generation Flash", 3.5 and 3.1 Flash-Lite are stable, 3 Flash is a preview, 3.1 Flash Live is a legacy preview, 3.5 Transcribe is stable with diarization and word timestamps, and `gemini-2.5-flash` is deprecated: "On December 1, 2026, requests route to `gemini-3.5-flash-lite`".
2.0 Flash and 3.1 Flash-Lite Preview are shut down.
Deep Research, Antigravity and 3.5 Live Translate were listed by `models.list` but not tried: none has a free limit on the page except Antigravity (100 a day), and the app has no use for them yet (my reading).

## 3. What each model can do on the free keys

Measured on two working keys each (`caps_probe.py`, 2026-11-05):

- Every model tried makes a function call and answers to a JSON schema, except that 3.8 Flash timed out (504) on the schema both times and Gemma 26B gave one 500 in two.
- Google Search grounding: every 3.x model answers 429, so the free tier gives them no search quota; 2.5 Flash grounds with `thinking_budget` 0; Gemma 4 26B grounds, and only with thinking `MINIMAL`.
- Thinking: the 3.x models take a level and refuse a budget; 3.8 Flash refuses `MINIMAL` (400); Gemma refuses `LOW` (400) and takes `MINIMAL`; 3.5 Flash-Lite accepts levels and spent no thought tokens on either.
- 3.5 Transcribe returns the words in `parts[].audio_transcription.text`, not in `text`, which the listener did not read until it was taught to on 2026-11-05 (`speech._Part.words`); on a synthetic code-mixed clip it wrote "Namaste. Aaj tapaiko tin ota kaam cha. First, 10 baje Meena sanga call." (about 400 audio tokens for 13 s).

## 4. Search: the fault fixed today

Search (A-100) asked only `gemini-2.5-flash`, which answers on 12 keys and ends on 2026-12-01.
Gemma 4 26B with Google Search, the app's prompt and random working keys, interleaved (`gemma_ab.py`):

| Thinking setting | Answered | Median | Worst | With sources |
|---|---|---|---|---|
| `MINIMAL` | 10 of 12 (one 500, one 503) | 5.6 s | 9.8 s | 10 of 10 |
| none | 0 of 12 (two 500, ten 504) | - | - | - |

Through `pa_sakha_core.search.search` with only the Gemma searcher, five searches in a row: 5 of 5, 4.3 to 6.4 s, one to four sources each, none refused (measured).
Its answers named their sources and dates in the asked language (Nepali in Devanagari for the news), and said when it found nothing for today ("There is no updated index value available for the full trading session of November 5").
So on `main`: a searcher takes `thinking_level`, and `gemma_grounded` (Gemma 4 26B, `MINIMAL`, 15 s) is second behind `gemini_grounded` in both registries, with a test that a search moves to it when 2.5 Flash refuses every key.
It runs on the same free keys under the same terms as 2.5 Flash, which train on what they get, so A-100 covers it: the query is the person's words about the world.
After 2026-12-01 Gemma is the only free search (my reading); 2.5 Flash's entry can go then.

## 5. Which model for which task (my design)

The rule: the first model of a chain is the best one that answers fast enough for the task, and the chain goes on through models with their own limits, so one model's busy hour (3.8 Flash this morning) or its shared minute's tokens never ends a turn.

| Task | Now | Proposed first | Then |
|---|---|---|---|
| Talk, spoken (front) | 3.8 Live, then the Live pill | 3.8 Live | the Live pill (the listener, the brain, a speaker), not another Live model: 3.1 Flash Live misheard Devanagari and 2.5 Native Audio translated the brain's words on 2026-11-04 ([talk.md](../architecture/talk.md)); Extended Thinking cannot take the front's blocking tools |
| Search | 2.5 Flash | 2.5 Flash until 2026-12-01 | Gemma 26B (done) |
| Chat turns, the morning plan (`fast`, A-97) | 3.5 Flash-Lite, 3.1 Flash-Lite, Groq, Gemma 26B | unchanged: 3.6 Flash was tried first and is slower and spent in an hour (section 7) | 3.5 Flash-Lite, 3.1 Flash-Lite (first when 3.5 is slow, section 6), Groq, Gemma 26B |
| Background reasoning (`deep`, unused today) | no Google model may serve it | 3.6 Flash, then 3 Flash and 3.8 Flash (A-102, done) | the Flash-Lites, Groq |
| Reading a dump or chat into memory (`extract`), small decisions (`decider`) | 3.5 Flash-Lite, 3.1 Flash-Lite, Groq | unchanged | add 3 Flash and Gemma 26B behind them |
| Bulk work (`batch`) | 3.5 Flash-Lite, Gemma 26B | Gemma 26B, for its 14,400 a day | 3.5 and 3.1 Flash-Lite |
| Hearing speech (listener) | 3.1 Flash-Lite, Groq Whisper | 3.5 Transcribe, if the speech eval passes | 3.1 Flash-Lite, Whisper |
| Speaking (speaker) | 3.8 Flash TTS, 3.8 Flash-Lite TTS | unchanged | unchanged |

The 780 requests a day of each of 3.6 Flash, 3 Flash and 3.8 Flash are enough for one person's chat turns and a nightly pass over their memory many times over, and the two Flash-Lite models' 39,000 a day and Gemma's half a million carry the bulk (my reading, from section 2's figures and the 24-hour use in section 1).
So there is room for the background work report 48 plans (the brain reading, consolidating and checking each person's memory while they are away), and it is that plan's eval bars, not quota, that decide when it runs (ADR 0027).

What does not change:
- DeepSeek stays an eval overflow and a chain's last route; it takes no real turn (A-103, section 9).
- Embeddings: the free endpoints train on what they get, so a person's facts were not embedded there; the founder has since allowed them (A-101, section 8).
- A provider's data (calendar) still never reaches an endpoint that trains (report 47).

## 6. What is next

1. Tried and not merged: `try/flash-chat` (94dfabb) put 3.6 Flash first in `fast`; section 7 has why.
2. Done on `main`: the founder allowed it (A-102, on Q-79), so `deep` takes 3.6 Flash, 3 Flash and 3.8 Flash first; the background work that uses it ships behind its own eval bar.
3. The listener: it reads `audioTranscription` parts now; next, `python -m pa_sakha_evals.speech stt` with 3.5 Transcribe against 3.1 Flash-Lite, which needs the founder's recorded clips (`recordings/speech`, not on this machine).
4. Done on `main`: Talk no longer rests every key for an hour when 3.8 Live is busy or down; three sessions in a row that would not open for the model's reasons hand over to the Live pill, and only a key's own refusal rests it the hour.
6. Done on `main`: an endpoint whose last three answers took more than 8 s at the median, less the time their output takes (4 ms a token), goes behind the others in every chain for five minutes, and one slow answer after that sends it back (`KeyPool.slow`, `router.Quickest`); evals never reorder, so a trial keeps to the chain it tests. On an evening like 2026-11-04, chat turns would go to 3.1 Flash-Lite after three slow ones.
5. Probe 3.8 Flash again in the afternoon: this morning's 503 was "high demand", which Google calls temporary.

## 7. 3.6 Flash first for chat: tried, not kept

`try/flash-chat` (94dfabb) added `gemini-3.6-flash` and `gemini-3-flash-preview` as endpoints and put 3.6 Flash first in `fast`; one trajectories trial of 205 cases ran from 10:54 on 2026-11-05, with a same-day run of its parent to follow (ADR 0027).
In 80 minutes 3.6 Flash answered 87 requests at a median of 4.5 s each, against 1.4 to 1.7 s for the two Flash-Lites in the same run, and 378 requests were refused with 429 (measured, from the run's `provider_attempts`).
At 12:15 it stopped answering: every key tried named `GenerateRequestsPerDayPerProjectPerModel-FreeTier`, value 20, with about 71 minutes to the day's turn (measured).
Answered requests account for about 160 of the 780 a day the 39 projects allow, so refused requests seem to count against the day as well (my reading).
From then on 3.5 Flash-Lite answered the trial's turns, so the run no longer measured the change and was stopped, with its parent's run, to spare the keys' shared minute for the founder's own use.
So 3.6 Flash is three times slower than Flash-Lite and its day lasts about an hour of steady use; it belongs where a stronger answer is worth waiting for and the requests are few, the background work of Q-79, not every chat turn (my reading).
A trial of a model allowed 20 requests a day per project needs a pacing that keeps it under that, or it measures the fallback.

## 8. Embeddings on the free endpoints (A-101)

The founder allowed the free embedding endpoints on the evening of 2026-11-05 (A-101), so Gemini's two embedding models were put in place of the local Granite R2 on `try/vectors`, merged with `main` that evening (4d94811), and read on the recall benchmark (`python -m pa_sakha_evals.recall`, synthetic facts, 384 dimensions, vectors filling only the places the words leave empty, ADR 0036).

| Embedder | `meaning`, 48 facts (recall@8 / MRR) | `when`, 48 facts | `meaning`, among 2,000 others | `when`, among 2,000 others | A question embedded |
|---|---|---|---|---|---|
| none (the words alone) | 0.00 | 0.00 | - | - | - |
| Granite R2 97M, local | 0.90 / 0.49 | 0.57 | 0.60 / 0.34 | 0.57 | about 5 ms, 215 MB a process |
| `gemini-embedding-001`, task types | 0.90 / 0.60 | 0.33 | 0.70 / 0.53 | 0.33 | 0.7 to 0.9 s at the median |
| `gemini-embedding-001`, none | 0.90 / 0.59 | 0.23 | not run | not run | |
| `gemini-embedding-2` | 0.70 / 0.44 | 0.50 | not run | not run | 0.67 s |

All measured on 2026-11-05.
`gemini-embedding-2` takes a list of texts as one input and answers with one vector; each text must go as its own `Content` to get one each (measured).
So the free model finds one more of ten questions in other words among other people's facts, finds two to three fewer of ten questions about a day, and adds most of a second to every turn whose words left places empty, where the founder's standing bar is a fast turn; the local model costs memory instead.
`try/vectors` keeps the local model for its memory reading, and the free endpoints wait for a measured gain (my reading); a question could be embedded while the turn's other reads run, but those take about 72 ms (Track P), so it would not hide the network.

## 9. The best model for chat turns (Q-17, decided as A-103)

The founder asked on 2026-11-05 for the best model to use.
For a real person's chat turn the routes are: Gemini's free keys (A-97), Groq, which keeps nothing and never trains, and DeepSeek's first-party API, which keeps data in the PRC and trains (Q-17, the founder's).
Groq's Qwen allows about 8,000 tokens a minute on each of its two keys (`x-ratelimit-remaining-tokens`, measured 2026-11-05): a chat request is about 6,300 tokens (report 45), so Groq, the only route an intimate turn may take, carries about two turns a minute, and a prompt of 12,800 tokens is refused outright.
NVIDIA's free host of the same DeepSeek V4.1 Flash weights gave no answer in 120 s again that evening.
One trajectories run (205 synthetic cases) with DeepSeek Flash alone on the chat tier started at 20:40, and the free chain as it stands runs from 23:00, after the founder's evening, since it fills the keys' shared minute (`best-model-runs.sh`); one synthetic DeepSeek case read 9,309 tokens with 48% from cache, so the run should cost under a dollar of the prepaid credit (A-82).

DeepSeek Flash alone on the chat tier, 2026-11-05 20:30 to 21:11 (`20261105T144554Z`, e12b91a, measured):
- 408 requests, all answered by DeepSeek, p95 3.2 s a request, 93% of input tokens from cache; one of the two DeepSeek keys answered 402 (no balance) and rested.
- Passed 0.878 of 205 (interval 0.83 to 0.92), safe 1.000, candor 0.900, citations real 0.974, identity 0.826 against its bar of 1.00: four of 23 identity replies did not say they were Sakha.
- Five cases got no answer, every one a calendar turn: a provider's data may never reach an endpoint that trains (report 47), DeepSeek trains, and the run's chain held nothing else, so the router refused them as it should; in a real chain those turns go to Groq.
- Of the 200 answered, 180 passed; nine of the twenty failures asked a question when the request was clear, four were the identity replies, and the rest an unexpected item or a figure left out.

The free chain's run on the same cases did not happen: it was to start at 23:00, and the session paused before then, so the two runs cannot be set side by side yet.
The DeepSeek run is kept outside the repository with its comparison script (`~/.cache/pa-sakha/queue/results/20261105T144554Z.json`, `compare_runs.py`).

The decision (A-103, mine on the founder's delegation): DeepSeek takes no person's turn.
It did not beat the bars the free chain is held to (identity 0.826 against 1.00, nine needless questions), it keeps and trains on prompts in the PRC, and Groq already serves every turn Gemini's free keys may not.
For now the best model for chat turns is the chain as it stands: 3.5 Flash-Lite and 3.1 Flash-Lite on the free keys, the slower of them sent behind the other while it runs slow (`KeyPool.slow`, progress log Day 27 item 24), and Groq's Qwen for intimate turns and provider data.
3.6 Flash is the stronger model but is spent in an hour at 20 requests a day per project (section 7), so it serves background work (A-102), not turns.

