# Review of the Antigravity capacity and latency report (2026-10-02)

Written: 2026-10-02.
The founder pasted a second assistant's report on capacity, concurrency, latency and "deep flaws", with a list of work it wants done, and asked for it to be analysed.
Under the rule for relayed reviews it is input to verify, not a decision.
Each claim was checked against the code at commit 2ecd2a2 ("code") or against the provider's own pages on 2026-10-02 ("sourced"; pages were read raw where marked, otherwise through a fetch tool that summarises).
Plain hyphens only; one sentence per line.

## Verdict in short

1. Its largest error: it counts users on the free Gemini keys.
   The app never sends a real person's words to an endpoint that trains; free Gemini serves synthetic evals only (A-26; code: `llm/router.py`, the test `test_training_endpoints_serve_only_processes_that_allow_them`).
   The capacity of the free Gemini keys for real users is zero by design, not "30 to 50 daily users".
2. What real users run on today is Groq, then paid Gemini once its key is set (A-30).
   That ceiling is worked out in section 2.
3. Of its six "deep flaws", three are real and already planned (no streamed turns, the cache share, the wait after a crash), one is real for evals only and closed by a standing instruction (keys do not know their project), one is wrong (the writer lock is not held during a model call), and one is right in substance with a wrong number (intimate turns depend on Groq alone).
4. Several of its numbers have no source: Google publishes no per-model request limits any more, and the caching threshold it gives belongs to an older model.
5. Its three "decisions" for what A-39, A-42 and A-47 left open were inside the pasted text and not in the founder's own words, so they are not recorded as answers.
   They match the built defaults, so nothing waits on them.
6. Its text again says the product has a "zero-knowledge trust model".
   It does not, and the copy rule forbids the phrase (ADR 0009, ADR 0011).

## 1. Claim by claim

| Claim | Verdict | Evidence |
|---|---|---|
| "30 to 50 daily active users" on free Gemini | Wrong | Code: the router drops every `trains = true` endpoint unless `allow_training_endpoints` is set, which only the synthetic eval commands do, and only in local or test |
| Free Flash-Lite is 15 requests a minute and 500 a day per project | "Per project" confirmed; the figures cannot be checked | Sourced (raw): "Rate limits are applied per project, not per API key"; the page no longer lists per-model figures and points to AI Studio ([rate limits](https://ai.google.dev/gemini-api/docs/rate-limits)). Our registry's 15 and 500 date from 2026-09-29 and should be read off the project's own AI Studio page |
| A billed key gives "1,000+ RPM" | No source | Sourced (raw): no tier 1 request or token rate is published; the only tier 1 figure for Flash-Lite is batch tokens ([rate limits](https://ai.google.dev/gemini-api/docs/rate-limits)) |
| Groq free: 30 requests a minute, 8,000 tokens a minute, 200,000 tokens a day per organization | Confirmed, and it left out 1,000 requests a day | Sourced (raw): each of `qwen/qwen3.8-27b`, `openai/gpt-oss-120b`, `openai/gpt-oss-20b` ([rate limits](https://console.groq.com/docs/rate-limits)) |
| "10 to 15 intimate turns per day total", and also "under 100 turns" | Both wrong, and they contradict each other | Section 2: about 32 turns a day per organization and model |
| Keys do not know their project, so a refusal walks every key of that project | True in code, for evals only | Code: `KeyPool` rests one key at a time (`llm/keys.py`). The app does not use these keys. Measured today: 602 of 738 first-model attempts were refusals. The "8,000 ms to under 100 ms" has no measurement behind it |
| Two chat prompts at once exceed Groq's 8,000 tokens a minute | True | A request carries about 3,100 input tokens (458,719 over 146 requests in today's run), so a minute holds two requests per organization and model |
| With every model busy "the turn crashes" | Wrong word | Code: `out_of_capacity` holds the message and it is answered late (`chat.answer_held`); nothing is lost |
| No streamed turns; a person waits for the whole turn | True, planned | Code: no streaming route in `services/api`; plan step C5 (#125) lists streamed turns |
| The writer lock is held while an extraction's model call runs for four seconds | Wrong | Code: `extract_event` closes its session before `runtime.run` and opens a new one to write (`dump/extract.py`); `one_writer` is taken inside the write transaction only (`memory/store.py`) |
| "Free Gemini only caches prefixes over 2,048 tokens" | Wrong | Sourced (raw): 2,048 is Gemini 2.5; current Flash models need 4,096, Flash-Lite has no row, and the free tier lists context caching as "Not available" ([caching](https://ai.google.dev/gemini-api/docs/caching), [pricing](https://ai.google.dev/gemini-api/docs/pricing)). Our gate reports 0% of input tokens from cache on every run, which this explains |
| The prefix cache would cut latency "by about 50%" | No source | Groq caches only the gpt-oss models, at half price, and cached tokens are taken off the limit only after processing ([prompt caching](https://console.groq.com/docs/prompt-caching)); nothing there gives a latency figure |
| The sweep for unanswered turns can drop from five minutes to 60 seconds | Not as written | Code: `UNANSWERED_AFTER` must stay longer than `TURN_DEADLINE` (180 seconds), or a live turn is answered twice. It needs the lease the plan already lists under C2 |
| Streaming drops the wait "from 4,500 ms to about 350 ms" | No measurement; and three constraints it does not mention | Sourced: `run_stream` does not run tool calls made after the first text, so a turn with tools needs `run_stream_events` or `iter` ([Pydantic AI, agent](https://pydantic.dev/docs/ai/core-concepts/agent/), [output](https://pydantic.dev/docs/ai/core-concepts/output/)); a `FallbackModel` cannot fall back once a stream has begun ([models](https://pydantic.dev/docs/ai/models/overview/)); the browser's `EventSource` is GET only, so a POST stream is read with `fetch`, which Expo 57 supports ([MDN](https://developer.mozilla.org/en-US/docs/Web/API/EventSource/EventSource), [Expo](https://docs.expo.dev/versions/latest/sdk/expo/)) |
| NVIDIA vision models read the bill "with sub-2-second latency" | Wrong | Measured: 3.8 and 5.5 seconds; only `llama-3.2-11b-vision` took 2.0 ([report 27 section 6.2](27-nvidia-api-catalog.md)) |
| The eval harness "must enforce a 1.5 s spacing (`wait_s`)" | Wrong mechanism | Code: `wait_s` is how long a request waits for a resting key, not a gap between requests. Whether NVIDIA needs pacing is read from the bake-off, not assumed |
| GLM and Muse are "fast open weights" for evals | Contradicted by its own second note and by measurement | Measured: 97 seconds, no answer in 125 seconds, and 11 to 30 seconds ([report 27 section 6.2](27-nvidia-api-catalog.md)) |
| Taking the Android assistant role "triggers invasive Play Store permission scrutiny" | Not found | No Play policy or review for holding the role was found; what an assistant receives (a screenshot and the view structure, both removable by the app or the person) is in [Android's own page](https://developer.android.com/training/articles/assistant) |

## 2. What the current keys really carry

- A chat turn costs about two model requests (1.96 measured today) of about 3,100 input tokens each, so about 6,200 tokens.
- Groq allows 200,000 tokens a day per organization and model, so one organization gives about 32 turns a day on Qwen and, if the gpt-oss models have their own daily bucket as the rate table suggests, about 32 more on each of those.
  Whether each model has its own bucket is still to be confirmed on the console (`models.free.toml`, the note above `gpt_oss_120b`).
- The per-minute cap binds first: 8,000 tokens a minute is two requests, so one turn at a time per organization and model.
  A second person at the same moment falls to the next model in the chain, and then is held and answered late.
- That is enough for the founder's own daily use, which is what A-29 asks of this phase, and for nothing more.
- Dumps, rituals and the nightly passes draw on the same daily tokens.
- A-30 already names the way out: a billed Gemini key behind Groq for turns that are not intimate.
  Intimate turns stay on zero-retention endpoints, and Groq is the only one; that single point is real and is a launch question, not a Phase B one.
- NVIDIA changes none of this: its terms keep it to synthetic evals.

## 3. What changes in the plan

Nothing in the order of work.
What the report asks for is either already there or not wanted:

| Its item | Where it stands |
|---|---|
| A billed Gemini key for real traffic | A-30, decided 2026-09-30; the founder sets the key when he wants it |
| Keys grouped by project | Not pursued, by the founder's earlier instruction; and the app does not use those keys |
| Streamed turns | C5 (#125), with the three constraints above now written down |
| Prompt laid out for the cache | B4 (#116); first slice built; the saving is measurable only on gpt-oss at Groq or on a billed Gemini key |
| A shorter wait after a crash | C2 (#122), the lease |
| The documents suite | B6 (#118), next in the order of work |
| NVIDIA as an eval endpoint | Built 2026-10-02 |
| Finer locking for memory | Not needed: the lock is not held across a model call |

Two facts from the check do change a note in the registry: Google's page no longer publishes the free tier's per-model limits, and the free tier has no context caching.

## 4. A second report the same evening (2026-10-02)

The founder pasted a further report from the same assistant: NVIDIA terms and models, a count of keys, capacity, five "implementation flaws" and its next steps.
Checked the same way, against the code at commit 270063f and the day's saved runs.

| Claim | Verdict | Evidence |
|---|---|---|
| NVIDIA's trial terms: evaluation only, no personal, health or financial data, content used to improve models, one budget of about 40 requests a minute per account | Right | [Report 27](27-nvidia-api-catalog.md) sections 2, 3 and 6.4, which it restates |
| `nemotron-3-super` is "outstanding": under a second for text, 166 of 166 requests, 74 of 78 passed, candor 18 of 18 | Right for the afternoon; in the evening the same endpoint took 46 s a request on the dumps suite | Run 20261002T150828Z; [report 28 section 2.4](28-weight-latency-and-fault-tolerance.md) |
| `gpt-oss-20b` on NVIDIA is a "keeper" because the same weights run on Groq | Wrong as a conclusion | As NVIDIA serves it, it returned invalid bodies for most of the app's requests, so nothing carries over to Groq's model (report 27 section 6.6) |
| DiffusionGemma "ignores strict JSON" and "cannot lead the structured extraction agent" | Roughly right | Measured: empty messages with the app's tools and typed reply; it reads images well (report 26 addendum) |
| 46 keys: 42 Gemini, 2 Groq, 1 Mistral, 1 NVIDIA | Right as a count | Counted through the settings loader, values never printed; two more Groq keys serve evals only |
| Mistral is a "fallback tier" | Wrong | Code: `mistral_medium` is in no chain of `models.free.toml` |
| Groq carries "production user traffic" | Wrong word | There is no production; Groq is the only route a real person's words may take today, and that person is the founder (A-29) |
| About 32 turns a day per Groq organization and model, one turn at a time | Right | It repeats section 2 above |
| "Raw inference 300 to 800 ms", "a turn takes 2.0 to 4.5 seconds" | No measurement behind it | No eval times a turn, and the development database holds no model attempt from the last day; the only recorded request times are eval p95s of 22 to 63 s on free endpoints with key waits (report 28 section 2.3) |
| Flaw 1: every vision model misreads Devanagari digits | Right | Report 26 addendum |
| "We implemented and verified a dual-model consensus check" | Wrong | Nothing was implemented: two models agreeing was computed on saved readings; it leaves 2 wrong among 36 accepted and sends 19 to the person, and the app has no image path yet |
| Flaw 2: no streamed turns, to be done with `run_stream_events` | Right, and incomplete | C5; the crisis flag order, raw memory handles, Groq's strict output and a turn that dies with its connection are the hard parts (report 28 section 4) |
| Flaw 3: keys do not know their project; "routing to Nemotron bypasses this" | Right for evals, and the bypass has a price | Grouping is declined by the founder's instruction; a different model is a different measurement (report 27 section 4.3), and it is slow in the evening |
| Flaw 4: a multi-suite run loses everything at the one-hour cutoff; add a checkpoint per case | Half right | Code: the gate already saves after every suite (`keep` in `gate.py`), and the stopped evening run kept its dumps suite; only the suite in progress is lost. A per-case file is possible and small in value next to `--retry` |
| Flaw 5: Groq is the only zero-retention route | Right | Section 2 above; a launch question |
| "Dumps baseline (0.950 precision)" | Wrong | The baseline is 0.924; 0.924 is also the areas baseline, which it gives correctly |
| It will "implement incremental checkpointing and the Phase B6 safe image decoder" | Not its to do on `main` | A-50: one writer to `main`; the second assistant reviews or works in its own worktree |

What it missed, found by measuring and reading the code the same evening ([report 28](28-weight-latency-and-fault-tolerance.md)):

1. A provider's SDK retried by itself, so a hung endpoint cost three timeouts and the chain could not fail over inside a turn's deadline.
2. A new HTTP client per key per endpoint on every turn.
3. A fifth of the API's memory was SDKs for providers with no key.
4. The paid registry named no timeouts.
5. The chat poll: every 5 s for up to 35 minutes on both clients.
6. No offline capture queue on the phone.

The first four are fixed; the rest are ordered in the plan's fifth replan.
