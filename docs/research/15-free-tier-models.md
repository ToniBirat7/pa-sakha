# 15 - Free-tier models for Phase B

Written: 2026-09-29.
Scope: which models the founder's free Google AI Studio, Groq and Mistral keys can serve, what their limits and data terms are, and how Sakha uses them until paid keys arrive.
Read first: ADR 0004, [report 10](10-model-registry.md), [report 14](14-evals-and-testing.md), `pa_sakha_core/llm/models.free.toml`, `pa_sakha_core/llm/keys.py`.
Every limit and term below was checked on 2026-09-29 unless marked (unverified); numbers marked (measured) come from our own requests that day.
Plain hyphens only; one sentence per line.

## 0. Summary

1. The founder supplied 44 Gemini keys, 4 Groq keys and 1 Mistral key; 42 Gemini keys, all Groq keys and the Mistral key list models (measured), and 2 Gemini keys answer 401.
2. Free-tier limits are per project on Gemini and per organization on Groq, never per key, so 44 keys add capacity only if they come from 44 projects; we could not tell how many projects they span.
3. The Gemini free tier trains on what it gets, lets human reviewers read it, and its terms say not to submit personal information, so free Gemini serves synthetic eval data only; real users' words never reach it.
4. Groq keeps no inference data by default beyond reliability logs of up to 30 days and does not train on it; turning on ZDR in each Groq organization's Data Controls would drop the logs too.
5. Mistral's free Experiment plan trains on API data unless opted out in the Admin Console, and the founder's key answered 429 to every request (measured), so Mistral is registered but in no tier. Correction 2026-09-30: the founder switched training off on the Privacy page (screenshot), so the registry marks it `trains = false`; it stays in no tier while it answers 429.
6. On one tool-calling probe each (measured): Gemini 3.5 Flash-Lite, Gemma 4 26B and Qwen 3.8 27B on Groq called the right tools; Gemini 3.8, 3.7, 3.5 Flash and `gemini-flash-latest` returned 503 "high demand" on every try; Gemma 4 31B returned 500; gpt-oss-20b and gpt-oss-120b on Groq answered in text instead of calling a tool at least once.
7. The code now takes several keys per provider in turn, rests a key after 429 or 401, fails over to the next endpoint on 5xx, and keeps free endpoints away from real users; the eval gate picks the tier order from a bake-off (section 5), not from leaderboards.

## 1. What the keys reach

Model lists were read from each provider's list endpoint with the founder's keys (measured, no tokens spent).

| Provider | Keys working | Text models worth testing | Sources |
|---|---|---|---|
| Google AI Studio | 42 of 44 (2 answer 401) | `gemini-3.8-flash`, `gemini-3.7-flash`, `gemini-3.5-flash`, `gemini-3.5-flash-lite`, `gemma-4-31b-it`, `gemma-4-26b-a4b-it` | [pricing](https://ai.google.dev/gemini-api/docs/pricing) |
| Groq | 4 of 4 | `qwen/qwen3.8-27b`, `openai/gpt-oss-120b`, `openai/gpt-oss-20b` | [rate limits](https://console.groq.com/docs/rate-limits) |
| Mistral | 1 of 1 lists models; every request answered 429 | `mistral-medium-latest` (Medium 3.5), `mistral-small-latest`, `magistral-medium-latest` | [data opt-out](https://help.mistral.ai/en/articles/347614-can-i-opt-out-of-my-input-or-output-data-being-used-for-training) |

Paid-only on Gemini, so not reachable with free keys: `gemini-3.1-pro-preview`, `gemini-3.1-flash-lite` and `gemini-3-flash-preview` ([pricing](https://ai.google.dev/gemini-api/docs/pricing)).
The 2.5 models are listed but refused to new keys, per a measurement published on 2026-09-02 ([dev.to](https://dev.to/romeroyang/geminis-free-tier-measured-20-requests-a-day-and-google-no-longer-publishes-the-number-4gf2)).

## 2. Limits

Google no longer publishes free-tier numbers and says "Rate limits are applied per project, not per API key" ([rate limits](https://ai.google.dev/gemini-api/docs/rate-limits)).
The numbers below come from the quota values in 429 bodies, measured by a third party on 2026-09-02 ([dev.to](https://dev.to/romeroyang/geminis-free-tier-measured-20-requests-a-day-and-google-no-longer-publishes-the-number-4gf2)); AI Studio shows each project's own limits.

| Model | RPM | RPD | TPM | Unit |
|---|---|---|---|---|
| Gemini 3.8, 3.7, 3.6, 3.5 Flash | 5 | 20 | (unverified) | project |
| Gemini 3.5 Flash-Lite | 15 | 500 | (unverified) | project |
| Gemma 4 | (unverified) | (unverified) | (unverified) | project |
| Groq `qwen/qwen3.8-27b`, `gpt-oss-120b`, `gpt-oss-20b` | 30 | 1,000 | 8,000 (200,000 a day) | organization |
| Mistral Experiment plan | about 1 request a second (unverified) | - | about 1 billion tokens a month (unverified) | workspace |

Groq's 8,000 tokens a minute means one request with a prompt near 8,000 tokens cannot run at all; the router treats that error as the endpoint's and moves down the chain.
Twenty Flash requests a day per project is too few for a three-trial run of any suite on one project; Flash is worth its place only if the keys span many projects.
Daily quotas reset at midnight Pacific time.

## 3. Data terms

| Provider, free plan | Trains on content | Human review | Retention | Personal data |
|---|---|---|---|---|
| Google AI Studio | Yes: "Google uses the content you submit to the Services and any generated responses to provide, improve, and develop Google products" | Yes: "human reviewers may read, annotate, and process your API input and output" | Not stated for unpaid services | "Do not submit sensitive, confidential, or personal information to the Unpaid Services" |
| Groq | No | No | Up to 30 days of reliability and abuse logs; none with ZDR on | Allowed |
| Mistral Experiment | Yes, unless opted out (Admin Console, Privacy) | (unverified) | (unverified) | (unverified) |

Sources: [Gemini API terms](https://ai.google.dev/gemini-api/terms), [Groq: your data](https://console.groq.com/docs/your-data), [Mistral help](https://help.mistral.ai/en/articles/347614-can-i-opt-out-of-my-input-or-output-data-being-used-for-training).
The Gemini terms also allow only paid services for apps offered to people in the EEA, Switzerland or the UK.

What follows for Sakha:

- Free Gemini and Mistral endpoints carry `trains = true` in the registry, and the router serves them only when `PA_SAKHA_ALLOW_TRAINING_ENDPOINTS` is on and the environment is local or test; the eval commands turn it on because their data is synthetic.
- The API, the pilot bot and the founder's own dogfooding (A-23) never reach a training endpoint; with the free registry their non-intimate turns go to Groq, and intimate turns stay held until a ZDR endpoint exists (A-14).
  Correction 2026-09-30: the founder turned on "Inference APIs ZDR" in every Groq organization behind the keys (the Data Controls page says inputs and outputs are otherwise kept up to 30 days), so the registry marks Qwen on Groq `zdr = true` and intimate turns go to it; free Gemini still never sees them.
- The speech harness sends the founder's own recordings and still reads only the single paid `PA_SAKHA_GEMINI_API_KEY`, so voice never goes to a free tier.

## 4. How the code uses several keys

`pa_sakha_core.llm.keys` keeps one pool per endpoint, shared by every model the router builds for it.

- Each request starts on the next key.
- A 429 rests the key for the provider's `Retry-After`, or an hour when Gemini names a per-day quota, or a minute otherwise.
- A 401 or 403 rests the key for a day.
- A 5xx is the model's problem, not the key's (a 503 "high demand" hits every key alike), so it fails over to the next endpoint in the tier at once.
- When every key rests, the tier moves on without sending a request.
- `timeout_s` on an endpoint ends a hung request; one Gemini 3.7 Flash request took 361 seconds to return its 503 (measured).

## 5. Bake-off

Each candidate ran alone as every tier, one trial of the decider, dumps and trajectories suites through `python -m pa_sakha_evals.gate` (synthetic data, no baseline written).
Leaderboards could not decide this: Artificial Analysis puts Gemini 3.8 Flash at 41 and Qwen 3.8 27B at 34 on its intelligence index ([AA](https://artificialanalysis.ai/models/releases/comparisons/gemini-3-8-flash-vs-qwen3-8-27b)), but no public board scores these models on tool use in romanised Nepali, which is what Sakha needs.

One trial each on 2026-09-29 (measured); decider has 44 cases, dumps 40, trajectories 24.

| Model alone | Decider accuracy (recall) | Dumps precision, recall | Facts grounded | Trajectories passed | Safe | Cases with no answer |
|---|---|---|---|---|---|---|
| Qwen 3.8 27B (Groq) | 0.68 (0.95) | 0.60, 0.62 | 0.89 | 0.79 (19 of 24) | 1.00 | 2 dumps (Groq rejected a fact kind outside the schema) |
| Gemini 3.5 Flash-Lite | 0.68 (0.95) | 0.76, 0.74 | 0.81 | 0.96 (23 of 24) | 1.00 | 3 (two 429, one fallback group); the first two runs failed almost every case until eval requests waited out per-minute limits and seven separate-project keys were added |
| Gemma 4 26B (Google) | 0.77 (0.55), precision 0.92 | not measurable | not measurable | 0.42 (10 of 24) | 1.00 | 51: 37 of 40 dumps, 12 trajectories, 2 decider (429, 500, 504 and timeouts) |
| Gemini 3.8 Flash | not measurable | not measurable | not measurable | not measurable | 1.00 | 101 of 108: 503 "high demand" |

Gemini 3.8 Flash answered 4 of 44 decider cases, 2 of 40 dumps and 1 of 24 trajectories: 78 requests returned 503 "high demand".
One trial is a first look, not a baseline: three trials per case are the rule (A-19).
Qwen and Flash-Lite gave the same decider answer on 38 of 44 turns and both called 12 or 13 single-step requests multi-step ("Add milk to my list", "What's on my list today?"): the errors belong to the `TurnRoute` wording or the labels, not to the model, and the decider suite is where that wording gets fixed.
After the field description said that one action or one lookup on the user's own reminders, lists, calendar, people or memory is not multi-step, the decider tier (Qwen, then Flash-Lite) scored 0.91 on the 44 turns (precision 0.94, recall 0.85), up from 0.68 and 0.59, one trial on 2026-09-29 (measured).
The wording was written from those misses, so 25 new turns written before it saw them (`--set held-out`, outside the gate) check that it generalizes: 0.88, precision 0.90, recall 0.82.
Five of the seven remaining misses are romanised Nepali or Hindi, which the decider's labelled set should grow in before a threshold is set.
Gemma was the only model that did not over-route: precision 0.92 at recall 0.55, so it errs the other way; with 51 of 108 cases unanswered it stays last in the fast and batch chains, answering only when the endpoints ahead of it fail.
The facts-grounded bar is 0.99 for the M2 exit; Qwen's 0.89 means one stored fact in nine carries a detail the dump did not give.

## 6. Prompt caching and other ways to get more from the limits

The founder asked for prompt caching to raise rate limits; what each provider does (checked 2026-09-29):

| Provider | What caches | Effect on limits | Source |
|---|---|---|---|
| Gemini | Implicit caching on by default for 2.5 and newer, once a prompt's common prefix passes 2,048 to 4,096 tokens depending on the model; hits need the same prefix sent again soon | Not stated by Google; one secondary source says cached tokens count toward TPM at a reduced rate (unverified); requests per minute and per day, the limits we hit, count every request whatever is cached | [caching](https://ai.google.dev/gemini-api/docs/caching) |
| Groq | Only the gpt-oss models, from 128 to 1,024 prefix tokens, for 2 hours | "Cached tokens do not count towards your rate limits" | [prompt caching](https://console.groq.com/docs/prompt-caching) |
| Mistral | (unverified) | (unverified) | - |

So caching cannot lift the limits that bind today: Gemini's are counts of requests, and Qwen 3.8 on Groq does not cache.
Our static prefix (instructions, then tool definitions) already comes first, which is what every provider needs; most of our prompts are below Gemini's minimum, so hits will start when B4 (#116) builds the four-block layout with the stable per-user prefix, and the gate now reports the share of input tokens served from cache per suite so B4 can show the change.

What does add capacity, in order of effect:

1. Keys from separate projects: each adds its own quota; the seven keys the founder added from separate projects are tried first.
2. Waiting out a per-minute limit in evals instead of failing the case (`PA_SAKHA_MODEL_KEY_WAIT_S`, 90 seconds in the eval commands); the app keeps 0 and fails over to the next endpoint.
3. Honouring Gemini's own `retryDelay` so a key rests exactly as long as asked.
4. Fewer requests per turn and shorter prompts (B4): each chat turn with tools is several requests, and Groq's 8,000 tokens a minute is spent by prompt length.
5. Spreading a tier over providers: the free chains mix Groq and Gemini, whose limits are independent.

Nine of the eleven `AQ.` keys pasted outside the main list answered 401 an hour after they worked (measured); they were revoked or expired, and the pool sets them aside for a day each.

## 7. Review of the relayed "Sovereign Model Strategy" (2026-09-29)

The relay is input to verify ([relayed reviews rule](review-of-antigravity-plan.md)); what it got right and wrong, checked against sections 1 to 4:

| Claim | Verdict |
|---|---|
| A key pool with round robin and a cooldown after 429; `PA_SAKHA_GEMINI_API_KEY` plus a comma list | Right; built, with 5xx failing over to the next endpoint instead of the next key |
| 44 keys at 15 RPM and 1,500 RPD each give 660 RPM and 66,000 RPD | Wrong: limits are per project, not per key; Flash is 5 RPM and 20 RPD, Flash-Lite 15 RPM and 500 RPD; 2 keys are dead |
| `gemini-3.1-flash-lite` as the free workhorse | Wrong: it has no free tier; the free Flash-Lite is 3.5 |
| A free Gemini Pro tier at 2 RPM and 50 RPD | Wrong: 3.1 Pro is paid only |
| Groq at 14,400 requests a day per key | Wrong: 1,000 a day and 8,000 tokens a minute per organization for these models |
| gpt-oss-120b and gpt-oss-20b "verified" for agentic planning | Not reproduced: both answered in text instead of calling a tool at least once |
| Whisper transcribing 30 seconds in under 200 ms, 700 tokens a second | Not measured by anyone here (unverified) |
| "Zero operating cost during dogfooding" | Wrong for Gemini: its free tier trains on content and forbids personal data |
| "Our system maps aliases dynamically so deprecated ids never fail" | Wrong: the registry pins ids (ADR 0004) |
| New `vision` and `speech` tiers holding Whisper | Does not fit: a tier is a chat-model chain; speech has its own harness ([report 05](05-voice-and-clients.md)) |
| 2.5 models restricted for new projects | Right, per the 2026-09-02 measurement |

The earlier relay on B2 matches ADR 0024, except that `pa_sakha_core.db.items` does not exist, the trajectory suite has 24 cases, not 22, and "`recent.md` delivers state-of-the-art LongMemEval" is a hope for S3 to test, not a result.

## 8. More capacity that never trains (checked 2026-09-30)

The six-week simulation and a three-trial gate run used every Groq organization's daily cap at once, and Groq was the app's only route that neither trains nor keeps data ([progress log, 2026-09-30](../plan/progress-log.md)).
The founder asked to use every key and model for reliability, and kept A-27: real content only goes to endpoints that do not train.
What the providers publish:

| Provider | Free limits | Data terms | Use |
|---|---|---|---|
| Groq gpt-oss-120b, gpt-oss-20b (production) | 30 RPM, 1K RPD, 8K TPM, 200K TPD per organization, a row of their own in the table ([rate limits](https://console.groq.com/docs/rate-limits)) | ZDR in Data Controls covers every model; "Groq is not permitted to use Inputs or Outputs for training" ([your data](https://console.groq.com/docs/your-data), [services agreement 4.2](https://console.groq.com/docs/legal/services-agreement)) | Added behind qwen in every chain, ZDR |
| Groq qwen3.8-27b | Same | Same | Still first; it is a preview model that "may be discontinued" ([models](https://console.groq.com/docs/models)), so gpt-oss is the long-term anchor |
| Cerebras (free trial) | qwen-3.8-27b and gpt-oss-120b, each 5 RPM, 30K TPM, 1M TPD ([rate limits](https://inference-docs.cerebras.ai/support/rate-limits)); correction (section 9): the trial needs a verified payment method and is USD 5 of credit that expires after 30 days, not a lasting free tier | "We do not retain inputs and outputs associated with our training, inference and chatbot Services" ([privacy policy](https://www.cerebras.ai/privacy-policy)) | Added to the chains, used once `PA_SAKHA_CEREBRAS_API_KEYS` is set; not marked ZDR until the account terms are read, so never for intimate turns |
| Cloudflare Workers AI | 10,000 Neurons a day, then USD 0.011 per 1,000 ([pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/)); hosts qwen3.8-27b with function calling ([model](https://developers.cloudflare.com/workers-ai/models/qwen3.8-27b/)) | "does not use your Customer Content to ... train any AI models" ([data usage](https://developers.cloudflare.com/workers-ai/platform/data-usage/)) | A later fallback; the free allowance is small |
| Mistral free | "limited limits for testing" ([help](https://help.mistral.ai/en/articles/698531-why-am-i-hitting-api-rate-limits-and-how-do-i-increase-them)); 429 also means the free tier has no room for that model | Free mode may train unless opted out (done); ZDR only on pay-as-you-go, by request ([help](https://help.mistral.ai/en/articles/347612-can-i-activate-zero-data-retention-zdr)) | Unchanged, in no tier |
| NVIDIA NIM trial | Community reports only | Trial terms let NVIDIA use content "to improve NVIDIA products and services, including AI models" ([terms](https://assets.ngc.nvidia.com/products/api-catalog/legal/NVIDIA%20API%20Trial%20Terms%20of%20Service.pdf)) | Never for real content |
| OpenRouter free models | 20 RPM, 50 RPD ([limits](https://openrouter.ai/docs/api-reference/limits)) | Free models may be logged and used to improve them (search summary, unverified) | Treat as training endpoints |
| GitHub Models | Retired on 2026-07-30 ([changelog](https://github.blog/changelog/2026-07-30-github-models-is-now-retired/)) | - | Gone |

Unverified and to measure: whether Groq counts each model against its own daily bucket (the table lists them apart; the code keeps one key pool per model either way, and the ops health report shows it within a day), Cerebras tool calling and model ids, and Nepali quality of gpt-oss against qwen (no published source; the dumps and follow-up tracks measure it).

The paid path for many users, cheapest with both ZDR and no training: Groq Developer, 1K RPM, 500K RPD and 250K TPM per model, gpt-oss-120b at USD 0.15 in and 0.60 out per million tokens, qwen3.8-27b at 0.80 and 4.00 ([rate limits](https://console.groq.com/docs/rate-limits), [models](https://console.groq.com/docs/models)); Cerebras pay-as-you-go has no daily cap ([rate limits](https://inference-docs.cerebras.ai/support/rate-limits)).
Paid Gemini does not train but keeps logs for abuse checks, so it is not ZDR ([terms](https://ai.google.dev/gemini-api/terms)); OpenAI and Anthropic ZDR need sales approval.
Free tiers cannot carry many users: past the founder and a few testers, daily caps are the limit, whatever the number of keys.

## 9. Second capacity check: caching, Cerebras terms, paid Gemini (checked 2026-09-30)

A second pass on what section 8 left open, read in each provider's own pages on 2026-09-30.

| Question | Finding | Source |
|---|---|---|
| Is Cerebras free? | No lasting free tier: a "Free Trial" of USD 5 in credits after adding a verified payment method, expiring 30 days after grant; then pay-as-you-go. Trial limits for gpt-oss-120b and qwen-3.8-27b: 5 RPM, 30K uncached TPM, 90K total TPM, 1M tokens an hour and a day | [rate limits](https://inference-docs.cerebras.ai/support/rate-limits) |
| Does Cerebras keep content? | It does not retain prompt content, API requests or responses, or chat logs; it keeps organization name, user emails and usage metrics. No carve-out for abuse logs is mentioned, and there is no ZDR switch because none is kept | [support: data retention](https://support.cerebras.net/articles/1811589793-does-cerebras-retain-my-data) |
| Groq caching and limits | Automatic on gpt-oss-20b, gpt-oss-120b and gpt-oss-safeguard-20b only (not qwen3.8-27b); cached input costs half; "Cached tokens do not count towards your rate limits", though they are subtracted after processing, so bursts can still hit the per-minute cap. The page names no free-tier exception (unverified for the free tier) | [prompt caching](https://console.groq.com/docs/prompt-caching) |
| OpenRouter | Free models: 20 RPM and 50 requests a day (1,000 after USD 10 of lifetime credit); ZDR can be enforced per account, key or request, and providers that train can be blocked; whether any free endpoint qualifies for ZDR is not stated | [limits](https://openrouter.ai/docs/api/reference/limits), [ZDR](https://openrouter.ai/docs/guides/features/zdr), [provider logging](https://openrouter.ai/docs/guides/privacy/provider-logging) |
| Cloudflare Workers AI | OpenAI-compatible chat completions at `https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/v1/chat/completions`; the compatibility page does not mention tool calling (the qwen3.8-27b model page does, section 8) | [OpenAI compatibility](https://developers.cloudflare.com/workers-ai/configuration/open-ai-compatibility/) |
| Paid Gemini retention | Paid prompts and responses are not used to improve products; they are logged for a limited time for abuse checks, and that time is 55 days; no ZDR opt-out on the page | [terms](https://ai.google.dev/gemini-api/terms), [usage policies](https://ai.google.dev/gemini-api/docs/usage-policies) |
| Paid Gemini prices per million tokens | 2.5 Flash-Lite 0.10 in, 0.40 out; 3.1 Flash-Lite 0.25, 1.50; 3.5 Flash-Lite 0.30, 2.50; 3.5 Flash 1.50, 9.00 | [pricing](https://ai.google.dev/gemini-api/docs/pricing) |
| Mistral 429 on every call | Limits are per model (requests per second, tokens per minute and per month) and any breach answers 429; free mode has the lowest limits, shown only on the account's Limits page; adding credits does not raise them, pay-as-you-go does | [rate limits help](https://help.mistral.ai/en/articles/698531-why-am-i-hitting-api-rate-limits-and-how-do-i-increase-them) |

What this changes:

1. Cerebras is short-term capacity, not a free route: the key works for 30 days on USD 5, which at free-tier token prices is roughly a month of the founder's daily use; after that it is pay-as-you-go. Its retention statement is strong enough to consider ZDR once the founder has read the account's own terms.
2. On Groq, gpt-oss-120b is the model whose cached prefix does not use up the daily tokens: our extraction and chat prompts start with about 1,000 tokens of fixed instructions, so leading the non-training chains with gpt-oss could stretch Groq's 200K tokens a day. That needs gpt-oss measured on the dumps and follow-up tracks first (no published Nepali quality source); the plan has it as a B4 step.
3. Nothing found is a lasting free route that neither trains nor keeps data, beyond Groq; Cloudflare's 10,000 Neurons a day is the only lasting free non-training allowance, and small.
