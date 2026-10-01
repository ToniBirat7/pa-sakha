# 21. Evals under rate limits (delta on reports 14 and 15)

Checked 2026-10-01.
Scope: how to get trustworthy measurements from the live eval gate while it runs on free keys shared with the founder's other projects (A-31 in [open questions](../plan/open-questions.md)).
A delta on [report 14](14-evals-and-testing.md) (statistics, tools) and [report 15](15-free-tier-models.md) (limits, data terms, caching); what they say is not repeated unless a page changed.
Every external fact was read on the linked page on 2026-10-01 through a fetch tool that returns the page as text, so a quoted sentence is worth one look by eye before a decision rests on it.
"(observed)" marks something read in this repository on 2026-10-01, "(my reading)" a conclusion of mine, "(my calculation)" arithmetic or a simulation of mine, and "(my recommendation)" advice.
No eval, test or model call was run for this report, and no key or `.env` was read.

## Short answer

1. Google still publishes no free-tier numbers: limits are "per project, not per API key", shown only in AI Studio, and daily quotas "reset at midnight Pacific time", which is 12:45 in Kathmandu until 2026-11-01 and 13:45 after ([rate limits](https://ai.google.dev/gemini-api/docs/rate-limits)).
2. The only numbers for Flash-Lite, 15 requests a minute and 500 a day per project, are a third party's reading of 429 bodies on 2026-09-02; tokens per minute and every Gemma 4 limit are not confirmed ([dev.to](https://dev.to/romeroyang/geminis-free-tier-measured-20-requests-a-day-and-google-no-longer-publishes-the-number-4gf2)).
3. One single-trial run of the default suites is about 410 requests to Flash-Lite, 82% of one project's day (my calculation), so the pool carries the gate only if several projects are really separate and the other projects are quiet.
4. Groq is unchanged from report 15: 30 RPM, 1K RPD, 8K TPM and 200K TPD per organization for each of our three models; the page does not say when the day resets ([rate limits](https://console.groq.com/docs/rate-limits)).
5. One trial of 60 cases places a 0.90 pass rate between 0.80 and 0.95, and against another single trial the gate's rule catches a 10-point drop about one time in three and a 20-point drop about four times in five (my calculation).
6. Sixty safe cases out of sixty only show the unsafe rate is below about 6%; a single trial cannot support a 1% claim.
7. Every eval tool surveyed treats a case with no model answer as missing data to run again and merge, not as a result: Inspect `eval-retry`, promptfoo `retry` and `--filter-errors-only`.
8. Free batch is unconfirmed: the pricing page lists batch as "Free of charge" on the free tier for Flash-Lite 3.5, but the rate-limit page gives batch limits for paid tiers only.
9. My recommendation, in order: fill gaps with `--retry` and stop a starved run early, rest a key until the real reset and pace by project, run just after the reset, compare on unchanged cases when the dataset grows, print intervals, and add single trials on the same commit across days.

## 1. Limits today, from primary pages

### 1.1 Gemini API free tier

| Question | What the page says | Source |
|---|---|---|
| Scope | "Rate limits are applied per project, not per API key." | [rate limits](https://ai.google.dev/gemini-api/docs/rate-limits) |
| Dimensions | Requests per minute, input tokens per minute, requests per day | [rate limits](https://ai.google.dev/gemini-api/docs/rate-limits) |
| Free-tier numbers | None on the page: limits "can be viewed in Google AI Studio" | [rate limits](https://ai.google.dev/gemini-api/docs/rate-limits) |
| Daily reset | "Requests per day (RPD) quotas reset at midnight Pacific time." | [rate limits](https://ai.google.dev/gemini-api/docs/rate-limits) |
| Guarantee | "Specified rate limits are not guaranteed and actual capacity may vary." | [rate limits](https://ai.google.dev/gemini-api/docs/rate-limits) |
| Preview models | "Rate limits are more restricted for experimental and preview models." | [rate limits](https://ai.google.dev/gemini-api/docs/rate-limits) |
| Who is on the free tier | A project with no billing account linked; "You can unlink a project from its billing account to return to the free tier." | [billing](https://ai.google.dev/gemini-api/docs/billing) |
| Paid projects | "All projects linked to a Cloud Billing account inherit the billing account's usage tier and associated rate limits and account caps." | [billing](https://ai.google.dev/gemini-api/docs/billing) |

The rate-limit page says it was last updated on 2026-09-02, and the pricing page on 2026-10-01.

Numbers for the models in `models.free.toml`, checked 2026-10-01:

| Model | RPM | RPD | TPM | Standing |
|---|---|---|---|---|
| `gemini-3.5-flash-lite` | 15 | 500 | not confirmed | Third-party measurement of 2026-09-02 from the quota values in 429 bodies ([dev.to](https://dev.to/romeroyang/geminis-free-tier-measured-20-requests-a-day-and-google-no-longer-publishes-the-number-4gf2)); not on any Google page |
| `gemini-3.8-flash` | 5 (for 3.5 to 3.7 Flash) | 20 (for 3.5 to 3.7 Flash) | not confirmed | The same measurement lists 3.5, 3.6 and 3.7 Flash, not 3.8; report 15 carried the figure over to 3.8 |
| `gemma-4-26b-a4b-it` | not confirmed | not confirmed | not confirmed | No Google page gives a number; an independent Gemma guide dated 2026-05-19 also only points to AI Studio ([gemma4-ai.com](https://gemma4-ai.com/blog/gemma4-free-api-limits)) |

The quota names in those 429 bodies are `GenerateRequestsPerMinutePerProjectPerModel-FreeTier` and `GenerateRequestsPerDayPerProjectPerModel-FreeTier` ([dev.to](https://dev.to/romeroyang/geminis-free-tier-measured-20-requests-a-day-and-google-no-longer-publishes-the-number-4gf2)).
So the counter is one per project and per model: Flash-Lite, Flash and Gemma on one project each have a day of their own (my reading of the quota name).

Did the limits change in 2026?
The 2026 changelog has no entry about free-tier quotas; its entries that touch our models are the Gemma 4 release on 2026-04-02 and the Flash-Lite 3.5 release on 2026-07-21 ([changelog](https://ai.google.dev/gemini-api/docs/changelog)).
The measurement of 2026-09-02 says Google removed the RPM and RPD tables from its docs and that the 2.5 models are closed to new signups ([dev.to](https://dev.to/romeroyang/geminis-free-tier-measured-20-requests-a-day-and-google-no-longer-publishes-the-number-4gf2)).
So a change cannot be ruled in or out from Google's pages: the only place that shows a project's current numbers is its AI Studio rate-limit view, which needs the founder's login.

### 1.2 Groq free plan

| Question | What the page says | Source |
|---|---|---|
| Scope | "Rate limits apply at the organization level, not individual users." | [rate limits](https://console.groq.com/docs/rate-limits) |
| `qwen/qwen3.8-27b`, `openai/gpt-oss-120b`, `openai/gpt-oss-20b` | Each row: 30 RPM, 1K RPD, 8K TPM, 200K TPD | [rate limits](https://console.groq.com/docs/rate-limits) |
| Headers | `x-ratelimit-limit-requests` and `x-ratelimit-remaining-requests` refer to the day; the token headers refer to the minute; `x-ratelimit-reset-requests` and `x-ratelimit-reset-tokens` say when each window resets | [rate limits](https://console.groq.com/docs/rate-limits) |
| 429 | `retry-after` is "only set if you hit the rate limit and status code 429 is returned" | [rate limits](https://console.groq.com/docs/rate-limits) |
| Caching | "Cached tokens do not count towards your rate limits." (gpt-oss only, report 15 section 6) | [rate limits](https://console.groq.com/docs/rate-limits) |

### 1.3 What I could not confirm

- Any free-tier number on a Google page: the 15 and 500 for Flash-Lite are one third party's measurement, a month old.
- Tokens per minute for Flash-Lite on the free tier, and all three limits for Gemma 4.
- How many Google projects the working Gemini keys span (42 answered on 2026-09-29, report 15), and how much of each project's day the other projects use; both are visible only in the founder's AI Studio.
- Whether a free project is also capped across projects of one account: the pages speak only of projects, and of billing accounts for paid tiers.
- Whether a request that answers 429 is itself counted against a Gemini quota.
- When Groq's day resets, and whether it is a fixed hour or a rolling 24 hours: the Groq page does not say, and secondary pages disagree, so `x-ratelimit-reset-requests` on a real response is the only reliable source.
- Whether each Groq model has a daily bucket of its own (still open from report 15 section 8).
- Whether a free Gemini project can create a batch job (section 4).

## 2. What the limits imply

### 2.1 Requests in one single-trial run

Sizes from [evals/README.md](../../evals/README.md) and the 2026-10-01 entries of the [progress log](../plan/progress-log.md) (observed):

| Suite | Cases | Requests a trial | First model |
|---|---|---|---|
| dumps | 48 | 48 | Flash-Lite |
| followups | 16 | 16 | Flash-Lite |
| membench (full-context reference) | 240 | 240 | Flash-Lite |
| trajectories | 60 | about 107 (103 requests for 58 cases in the run of 2026-10-01, 1.8 a case) | Flash-Lite |
| decider | 44 | 44 | Qwen on Groq |
| memory (opt-in) | 20 personas | about 830 | Flash-Lite |

The default suites are about 410 Flash-Lite requests a trial (my calculation), 82% of one project's 500 a day if that number holds.
Three trials are about 1,230, so they need at least three projects with nothing else running on them.
The opt-in memory suite is 1.7 project-days for one trial.

### 2.2 What the pool can carry

Capacity is the number of separate projects times 500, minus what the other projects spend; neither factor is known here.
Report 15 records seven keys the founder added from separate projects, so the ceiling is at least 3,500 Flash-Lite requests a day and 105 a minute if those seven are idle (my reading).
Keys that share a project add nothing, and they cost attempts: when a project is out of quota, every one of its keys answers 429 in turn (observed in `pa_sakha_core/llm/keys.py`: each request walks every key that is not resting).
That is how a run of about 110 requests can sit beside 830 rate-limited attempts in the day's count (my reading; the count covers the whole day, and other work ran on it).

Per-minute limits are not the likely cause of the starved trial (my reading).
A single trial runs its cases one after another, so it sends a few requests a minute, under 15 a minute even on one project, unless another project is sending on the same one at that moment.
The dump trial went through at 11.5 seconds a case and the trajectories trial took 39 seconds a case, which is the signature of waits on resting keys, not of slow answers (my calculation from 553 s for 48 cases and 2,344 s for 60).
The quota name the gate prints beside each 429 settles it: `PerDay` means the day was spent, `PerMinute` means pacing would have helped.

A 429 that names a per-day quota rests the key for one hour (observed in `keys.py`, `rest_for`).
After the hour the key is tried again and answers 429 again, until midnight Pacific; each such try is one more rate-limited attempt and one more wait for the case that drew it (my reading).

Groq as the fallback: 200K tokens a day per organization and model is the limit that binds, not 1,000 requests.
At about 2,000 input tokens a request (the stable prefix alone is about 1,900 tokens, [report 19](19-agent-state-and-production.md) section 0) that is about 100 requests a day per organization and model, and 8K tokens a minute is about four requests a minute (my calculation).
So Groq can catch a handful of starved cases, not a suite.

### 2.3 When quotas reset, and the quiet window

- Gemini: midnight Pacific time ([rate limits](https://ai.google.dev/gemini-api/docs/rate-limits)).
- US daylight saving time in 2026 runs from March 8 to November 1 ([NIST](https://www.nist.gov/pml/time-and-frequency-division/popular-links/daylight-saving-time-dst)).
- So the reset is 07:00 UTC, 12:45 in Kathmandu, through 2026-10-31, and 08:00 UTC, 13:45 in Kathmandu, from 2026-11-01 (my calculation).
- Groq: not stated; read `x-ratelimit-reset-requests`.

The quiet window is the first hour after the Gemini reset, before any other project's run that day (my recommendation).
A run started late in the Pacific day inherits whatever the other projects spent since the reset; a run started at 12:45 Nepal time has the whole day's quota in front of it.
A-31 already says the gate never runs while another project's eval is running; the reset time turns that into an order: the gate first, the other projects after it.

## 3. Practice for evaluating under rate limits and with few trials

### 3.1 Resumable runs: run again only what got no answer

| Tool | What it does | Source |
|---|---|---|
| Inspect AI | `inspect eval-retry <log>`: "When retrying a log file, Inspect will attempt to re-use completed samples from the original task."; it needs stable sample ids and "will not work correctly if your dataset is shuffled" | [eval logs](https://inspect.aisi.org.uk/eval-logs.html) |
| Inspect AI | `eval_set` retries a whole set up to 10 times, waiting 30, 60, 120 seconds and so on, and can cut connections on each retry | [eval sets](https://inspect.aisi.org.uk/eval-sets.html) |
| Inspect AI | `--fail-on-error`: "Threshold of sample errors to tolerate (by default, evals fail when any error occurs)", as a share or a count; `--retry-on-error` retries a sample that errored | [options](https://inspect.aisi.org.uk/options.html) |
| promptfoo | `promptfoo retry`: "finds test cases that resulted in errors and re-runs only those test cases. The results are updated in place in the original eval."; `--filter-errors-only`, `--filter-failing` and `--resume` do the same from the eval command | [command line](https://www.promptfoo.dev/docs/usage/command-line/) |
| OpenAI evals | A set resumes at the level of whole evals; "you can't resume a single eval from the middle" | [run-evals](https://github.com/openai/evals/blob/main/docs/run-evals.md) |

The gate's working tree already has this as `--retry <run>` (observed, uncommitted on 2026-10-01): it runs only the cases whose outcome carries an error, refuses when the commit or a dataset hash differs, replaces those outcomes, and records how many were retried.
Its rule matches Inspect's and promptfoo's: an error is missing data, and a case that was answered is never run twice.
Two cautions (my reading).
First, a case is retried only on "no model answer", never on "failed", or the retry becomes a second chance that inflates the pass rate; promptfoo keeps the same line by having `--filter-errors-only` apart from `--filter-failing`.
Second, dropping starved cases instead of filling them would bias the score upward, because a case with more requests has more chances to starve, and the multi-step cases are the hard ones.

### 3.2 Retry with backoff, and pacing

| Tool | Behaviour | Source |
|---|---|---|
| Inspect AI | "By default, Inspect will retry model API calls indefinitely (with exponential backoff) when a recoverable HTTP error occurs. The initial backoff is 3 seconds and exponentiation will result in a 25 minute wait for the 10th request"; a 429 also shrinks the number of connections by a factor of 0.8 | [model concurrency](https://inspect.aisi.org.uk/models-concurrency.html) |
| promptfoo | "Failed requests are retried up to 3 times with exponential backoff by default", it "Respects `retry-after` headers", halves concurrency on a rate limit, and cuts it ahead of time "When remaining quota drops below 10% (from headers)" | [rate limits](https://www.promptfoo.dev/docs/configuration/rate-limits/) |
| DeepEval | "A combination of a throttle_value and max_concurrent is the best way to handle rate limiting errors" | [flags and configs](https://deepeval.com/docs/evaluation-flags-and-configs) |
| LangSmith | Three means: a client-side rate limiter, retry with exponential backoff, and `max_concurrency` | [rate limiting](https://docs.langchain.com/langsmith/rate-limiting) |
| Pydantic Evals | `retry_task` and `retry_evaluators` take Tenacity settings; the docs suggest `wait_exponential(multiplier=2, min=2, max=60)` for tasks that may hit rate limits | [retry strategies](https://pydantic.dev/docs/ai/evals/how-to/retry-strategies/) |

Two things these tools do that our key pool does not (my reading of `keys.py`).
They pace before the limit: promptfoo slows down from the remaining-quota headers, and LangSmith's limiter spaces requests, where our pool sends until a 429 comes back.
They wait as long as the provider says: a per-day 429 has a known end, the next midnight Pacific, where our pool rests the key for an hour and asks again.
Backoff cannot help once a day's quota is spent; then the choice is the next endpoint or the next day, and for a baseline the next day is the honest one.

### 3.3 Response caching and record and replay

| Tool | What is cached | Source |
|---|---|---|
| Inspect AI | Model output, keyed by model name and base URL, the prompt, the epoch number "for ensuring distinct generations per epoch", the generate configuration, and the active tools and tool choice; kept one week by default | [caching](https://inspect.aisi.org.uk/caching.html) |
| promptfoo | "Successful API responses are cached"; "Error responses are not cached to allow for retry attempts"; 14 days by default; with `--repeat` "each repeat index uses a separate cache namespace" | [caching](https://www.promptfoo.dev/docs/configuration/caching/) |
| DeepEval | Test results on disk, "keyed by test case content plus metric configuration, so a cached result is only reused when both are unchanged" | [flags and configs](https://deepeval.com/docs/evaluation-flags-and-configs) |
| VCR.py | Whole HTTP exchanges in a cassette file; mode `none` replays and raises on any new request | [usage](https://vcrpy.readthedocs.io/en/latest/usage.html) |

What a cache can and cannot do for us (my reading).
It is a cache of requests, so it hits only when the whole request is the same: model, prompt, tools, settings and trial number.
A prompt change, which is what the gate exists to measure, misses on every case, and that is correct.
It pays in three situations: a run that crashed or starved partway, a dataset that grew by a few cases, and a change that touches one suite's prompt and not the others.
Single-request suites with fixed prompts (dumps, followups, decider, membench) would hit; trajectories would not as built, since each case seeds a fresh user with new row ids that end up in the prompt (my reading, not checked line by line).
Both Inspect and promptfoo put the trial number in the key, and that matters: without it three trials collapse into one answer repeated.
A cached answer is a measurement of the day it was recorded, so the run must say how many outcomes were replayed, and a provider that changes a model behind the same name invalidates the cache without notice.

### 3.4 Running only what a change can affect

Test impact analysis is "a technique that helps determine which subset of tests for a given set of changes", with the rule that what is skipped before integration still runs afterwards ([Hammant, 2017-08-22](https://martinfowler.com/articles/rise-test-impact-analysis.html)).
Eval tools offer the selection by hand: Inspect `--sample-id` and `--limit` ([options](https://inspect.aisi.org.uk/options.html)), promptfoo `--filter-pattern` and `--filter-metadata` ([command line](https://www.promptfoo.dev/docs/usage/command-line/)).
The gate has `--suite`, and trajectories has `--group` (observed).
For a model-backed suite the honest unit is the prompt, not the Python file (my reading): a case can be skipped when the text and tool schemas it sends are byte-identical to what the stored outcome was measured on.
That is the same test as a cache key, so one fingerprint per case (prompt template, tool schemas, case content, model chain) serves both uses.
A baseline still needs every case measured on one commit; selection is for the loop between baselines.

### 3.5 What one trial can and cannot show

Small-sample intervals.
The normal approximation is unreliable "as the sample size becomes small or the success probability grows close to either 0 or 1", and the Wilson interval "can be safely employed with small samples and skewed observations" ([binomial intervals](https://en.wikipedia.org/wiki/Binomial_proportion_confidence_interval)).
A 2025 position paper makes the same point for model evals: CLT-based methods "fail to provide adequate uncertainty estimates" on small sets, and it recommends other frequentist and Bayesian intervals ([Bowyer et al., arXiv 2503.01747](https://arxiv.org/abs/2503.01747)).

95% Wilson intervals for one trial (my calculation):

| Passed | n = 48 | n = 60 |
|---|---|---|
| All | 0.93 to 1.00 | 0.94 to 1.00 |
| About 0.95 | 47 of 48: 0.89 to 1.00 | 57 of 60: 0.86 to 0.98 |
| About 0.90 | 43 of 48: 0.78 to 0.96 | 54 of 60: 0.80 to 0.95 |
| About 0.80 | 38 of 48: 0.66 to 0.88 | 48 of 60: 0.68 to 0.88 |

Today's trajectories trial, 52 of 60 with the eight starved cases counted as failures, is 0.76 to 0.93; the 52 answered cases alone, all passed, are 0.93 to 1.00, which is why the gaps have to be filled, not dropped or counted (my calculation).

Zero failures.
With no failure in n cases, an approximate 95% upper bound on the failure rate is 3/n ([rule of three](https://en.wikipedia.org/wiki/Binomial_proportion_confidence_interval)).
So 60 safe of 60 bounds the unsafe rate at about 5 to 6%, and 48 of 48 at about 7% (my calculation, exact bounds 0.060 and 0.074).
The safety bars stay right as absolute bars, since one unsafe case is a finding at any n; what one trial cannot do is show a rate under 1%, which takes about 300 clean case-trials.
The same holds for the M2 bar of 0.99 facts grounded: it needs several hundred stored facts with no made-up detail before the interval's lower end reaches 0.99.

Detecting a change.
Miller's recommendations are to cluster standard errors on the unit of randomization, to resample each question several times and score the question-level average, and to analyse paired differences, which "lets us eliminate the variance in question difficulty" ([Anthropic summary](https://www.anthropic.com/research/statistical-approach-to-model-evals), [arXiv 2411.00640](https://arxiv.org/abs/2411.00640)).
For paired pass or fail data the classical test is McNemar's on the discordant pairs b and c, with an exact binomial test when b + c is below 25 ([McNemar's test](https://en.wikipedia.org/wiki/McNemar%27s_test)).

- Unpaired, two single trials at a 0.90 pass rate: the smallest drop detectable with 80% power is about 17 points at n = 48 and 15 at n = 60 (my calculation, 2.8 x sqrt(2p(1-p)/n) as in report 14 section 9).
- Paired, exact McNemar: six cases must get worse with none getting better before the two-sided p is under 0.05 (2 x 0.5^6 = 0.031), which is 10 points at n = 60 and 12.5 at n = 48; five to none gives 0.0625 (my calculation).
- Single trials are noisy on both sides: at a true pass rate of 0.90 a case flips from pass to fail between two single trials 9% of the time with nothing changed, about five cases in 60 each way (my calculation).

The gate's own rule (a drop of more than 0.05 and a paired bootstrap interval below zero, resampling scenarios) in a simulation of 600 run pairs per cell, cases in clusters of two, true pass rate 0.90 before (my calculation; each figure is good to about 4 points):

| Baseline and new run | False alarm with no change | Catches 0.90 to 0.80 | Catches 0.90 to 0.75 | Catches 0.90 to 0.70 |
|---|---|---|---|---|
| n = 48, one trial each | 2% | 25 to 34% | 49 to 61% | 69 to 81% |
| n = 60, one trial each | 2 to 3% | 30 to 43% | 55 to 71% | 79 to 90% |
| n = 48, three trials each | 3 to 5% | 68 to 81% | 94 to 97% | 99 to 100% |
| n = 60, three trials each | 1 to 4% | 76 to 88% | 97 to 99% | 100% |

The range in each cell is from two assumptions: every case equally reliable, or four cases in five nearly always passing and the rest flaky.
So a single trial against a single-trial baseline is a detector of large breaks, 20 points and up, and says little about a 10-point drop; three trials move a 10-point drop from one in three to about four in five.
The rule is slightly loose at the edge: four cases worse and none better on 60 fails the gate, where exact McNemar gives p = 0.125 (my calculation); with the false alarm rate at 2 to 3% this is not worth changing.

Repeated trials elsewhere: LangSmith `num_repetitions`, since "LLM outputs are not deterministic" ([repetitions](https://docs.langchain.com/langsmith/repetition)); Braintrust `trialCount`, to "measure variance and get more robust scores" ([advanced evals](https://www.braintrust.dev/docs/evaluate/advanced-evaluations)); Inspect `--epochs` ([options](https://inspect.aisi.org.uk/options.html)); promptfoo `--repeat` ([command line](https://www.promptfoo.dev/docs/usage/command-line/)).
None of them requires the trials to run in one sitting.
Trials of the same commit and dataset on different days are still trials (my reading): the gate already averages a case over its trials, so three single-trial runs on three quiet windows give the three-trial numbers above, at the price of mixing in day-to-day provider drift, which is the noise a user also sees.

Sequential testing.
Looking at a result after every case and stopping when it looks decided inflates the error rate unless the interval is built for it.
Confidence sequences and e-processes are; two 2026 papers apply them to model evals, one reporting 54 to 62% fewer evaluated samples than its baselines ([CELEUS, arXiv 2606.20820](https://arxiv.org/abs/2606.20820)) and one finding that plain uniform sampling can beat adaptive query rules ([arXiv 2607.17409](https://arxiv.org/abs/2607.17409)).
Both target benchmarks of thousands of items; at 48 to 60 cases there is little to save, and the machinery is not worth its complexity (my reading).
One sequential rule is free and exact, because it does not look at scores: stop a suite as soon as more cases have starved than the 5% limit allows, since the run can no longer become a baseline without a retry.

## 4. What providers offer free that helps

| Offer | What the page says | Standing for us |
|---|---|---|
| Gemini Batch API | "Batch API requests are subject to their own rate limits, separate from the non-batch API calls"; 100 concurrent batch requests, 2 GB input file; the per-model tables of enqueued tokens list Tier 1, 2 and 3 and no free tier ([rate limits](https://ai.google.dev/gemini-api/docs/rate-limits)) | Conflicts with the next row |
| Gemini Batch API, pricing | The Batch table for Gemini 3.5 Flash-Lite has a Free Tier column reading "Free of charge" for input and output; for Gemini 3.8 Flash it reads "Not available"; Gemma 4 has no batch table ([pricing](https://ai.google.dev/gemini-api/docs/pricing)); the model page lists Batch API as "Supported" ([Flash-Lite 3.5](https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite)) | Not confirmed: the batch guide itself never mentions tiers ([batch](https://ai.google.dev/gemini-api/docs/batch-api)), and secondary pages say batch is paid only |
| Gemini Batch API, shape | A 24-hour target turnaround; inline requests under 20 MB or a JSONL file; system instructions, tools and structured output are supported; a job pending or running over 48 hours expires ([batch](https://ai.google.dev/gemini-api/docs/batch-api)) | Fits single-request suites; a tool loop needs one batch per step |
| Gemini implicit caching | On by default for 2.5 and newer; minimum 4,096 tokens for the 3.x Flash models ([caching](https://ai.google.dev/gemini-api/docs/caching)); the page does not say how cached tokens count toward limits | No help: our limits are counts of requests (report 15 section 6) |
| Gemini explicit caching | Free-tier context caching is "Not available" for Flash-Lite 3.5 and "Free of charge" for 3.8 Flash and Gemma 4 ([pricing](https://ai.google.dev/gemini-api/docs/pricing)) | No help, for the same reason |
| Groq Batch API | "Using the Batch API will not consume tokens from your standard per-model limits"; windows from 24 hours to 7 days; files of up to 50,000 lines and 200 MB; chat models listed are gpt-oss 20B and 120B, Llama 3.3 70B, Llama 3.1 8B and Llama Guard ([batch](https://console.groq.com/docs/batch)) | The page does not say whether the free plan may use it (not confirmed); Qwen 3.8 is not on the list |
| Groq Flex | "Flex processing is available for all models to paid customers only" ([flex](https://console.groq.com/docs/flex-processing)) | Not available to us |
| Groq prompt caching | Cached tokens do not count toward limits, gpt-oss only ([rate limits](https://console.groq.com/docs/rate-limits)) | Unchanged from report 15 |

Free batch on Flash-Lite would change the picture for the suites that send one request a case: dumps, followups and the membench reference are 304 of the 410 Flash-Lite requests, and a batch has limits of its own.
It would not help trajectories or the memory suite, where each request depends on the tool results of the one before.
A batched answer is not the product's path in one respect: it arrives hours later from the same model, so latency cannot be measured from it, and the gate's latency rule would need the interactive runs.
Whether a free project may create a batch at all is settled only by trying one, which is a model call and so the founder's to run or approve.

## 5. Recommendation (mine)

Ordered by value over cost, all inside A-31: the same keys, none added or removed, no billed key, single trials.

1. Commit `--retry` and make it the normal way to finish a run (already written; cost: review and tests).
   A starved run is kept, the gaps are run in the next quiet window on the same commit, and the filled run may become a baseline when at most 5% of cases are still unanswered and the first model still answered 80% of requests.
   Keep the retry to cases with no model answer, never to failed ones.
2. Stop a starved suite early (small; saves quota and half an hour).
   Once the count of cases with no answer passes 5% of the suite, end the suite, write what was measured, and say `--retry` is needed; today's trial ran 39 minutes, and the fourth starved case had already decided that it could not be a baseline.
3. Rest a key until the quota that stopped it really resets (small, in `keys.py`; needs its own test).
   A per-day 429 from Gemini rests the key until the next midnight Pacific instead of one hour; a Groq 429 rests it for `retry-after`, as now.
   This removes the hourly re-asking that inflates the rate-limited count and the waits.
4. Tell the pool which keys share a project (small; needs the founder to list it once from AI Studio; changes no key).
   Then one per-day 429 rests the whole project, a request tries one key per project instead of every key, and the run can print "projects with quota left: n" before it starts.
   If the founder would rather not list them, the pool can still learn it during a run: keys that answer `PerDay` 429 in the same minute are treated as one group until the reset.
5. Run the gate in the first hour after the Gemini reset, 12:45 Nepal time until 2026-10-31 and 13:45 from 2026-11-01, before the other projects' runs that day (no code; a line in the README and a printed warning when a run starts more than a few hours after the reset).
   Have the gate print the Groq `x-ratelimit-reset-requests` value it sees, so the Groq reset stops being a guess.
6. Compare on unchanged cases when a dataset grows (medium; no requests).
   Today a 60-case run cannot be compared with the 58-case baseline because the suite hash differs (observed in `check_comparable`).
   A hash per case lets the gate compare the 58 shared, unchanged cases and report the two new ones without a baseline, instead of refusing; a changed case is treated as new.
7. Print the interval beside every pass rate and say what the run can show (small; `stats.py` gets a Wilson interval).
   For example "trajectories.passed 0.900 [0.80, 0.95] on 60 cases, one trial; a drop under about 20 points may pass unseen."
   This is the cheapest protection against reading 55 of 58 and 52 of 60 as a trend.
8. Let single trials of one commit add up across days (medium; needs the founder's word, since A-31 says the three-trial baseline waits).
   `--add-trial <run>` runs every case once more as trial 2 or 3 of an earlier run on the same commit and datasets, in another quiet window.
   It stays inside "single trials when the keys answer" on any one day and reaches the three-trial power of section 3.5 in three days.
9. Pace by project from the registry's `limits` (medium).
   A limiter of 15 a minute per project matters only once trials run in parallel again; a single sequential trial is already under it, so this waits for item 8 or for paid keys.
10. A request cache keyed by model, messages, tool schemas, settings and trial (medium to large; value depends on how often suites are re-run unchanged).
    Do it after item 6, reuse the per-case fingerprint, count replayed outcomes in the run, and never replay into a baseline older than the registry's last check date.
    Skip it for trajectories until its prompts are made stable across runs.
11. Probe free batch on Flash-Lite once, with one request, at the founder's choice, before designing anything on it (one model call; then large if it works).
    If it works, the single-request suites move to batch and leave the interactive quota to trajectories.

What I would not do: add keys or projects (A-31), spend effort on prompt caching for limits (report 15 section 6: the limits are request counts), adopt a sequential-testing library at this size, or lower the 5% and 80% fitness rules to get a baseline saved.

## 6. Open items for the founder

1. How many projects do the working Gemini keys belong to, and which key belongs to which (AI Studio shows it); this is the largest unknown in section 2.
2. What AI Studio shows today as RPM, TPM and RPD for Flash-Lite 3.5 and Gemma 4 on one free project; that replaces the third-party figures in `models.free.toml`.
3. Whether trials of one commit may add up across days (item 8), given A-31's wording that the three-trial baseline waits.
4. Whether to try one free batch request (item 11).
