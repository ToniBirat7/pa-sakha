# 27 - The NVIDIA API catalog as an eval-only provider

Written: 2026-10-02.
Scope: what one key from build.nvidia.com reaches, under which limits and terms, and where it fits in the free registry (ADR 0004, A-26, report 15).
Read first: [report 15](15-free-tier-models.md), [report 26 section 5](26-images-and-the-vision-tier.md), [ADR 0027](../adr/0027-eval-program-as-release-gate.md).
Every external page below was opened on 2026-10-02.
The terms were read in full from the PDF itself; forum pages were read through a fetch tool that summarises, so their quotes should be read again on the page before they enter a registry file.
Each claim is marked as sourced (link), code (path), "founder" (what the founder reported from the account pages) or "my reading".
Status of testing: the first version of this report was written before any request could be sent; the founder then put the key in `.env`, and section 6 holds what was measured the same day with synthetic prompts.
Plain hyphens only; one sentence per line.

## 0. Summary

1. One key is enough: an `nvapi-` key belongs to the account and is not tied to a model; it listed 81 models at `https://integrate.api.nvidia.com/v1`, though a listed model is not always one the account may call (sections 1 and 6).
2. More keys add nothing: the limit is per account, about 40 requests a minute, and NVIDIA says it varies with the model, the use and the traffic and cannot be raised on the free tier (section 2).
3. Phone verification is what unlocks the key; no source says it raises the limit (section 2).
4. The terms allow internal testing and evaluation only, forbid production, forbid personal, financial and health data, and let NVIDIA use what is sent and returned to improve its models (section 3).
5. So NVIDIA is an eval-only provider: `trains = true`, synthetic data only, never the API, the pilot or speech; this is the same rule free Gemini lives under (section 4).
6. Its value is eval capacity: today's trials lose most first-model attempts to per-minute limits (479 of 593 on 2026-10-02); 40 requests a minute on one account is more than the whole trajectories suite needs (section 4).
7. It does not solve the vision tier for real images (report 26 section 5): real users' images may not go there; it can only widen the S16 bake-off on synthetic images (section 5).
8. A result measured on an NVIDIA-hosted model says nothing the app can use unless the same weights are served by a provider the app may use; a bake-off must say which (section 4.3).
9. Measured in a full run of the app's own suite: `nemotron-3-super` answered all 166 requests of 78 trajectory cases with no refusal (74 passed, 78 safe, candor 18 of 18), while `diffusiongemma` and NVIDIA's `gpt-oss-20b` could not run the app's turn at all (section 6.6).
10. Measured: of the nine models the founder named, four answered within seconds, one took 97 seconds and four did not answer in two minutes; the catalog's own `openai/gpt-oss-20b` is the same open model Groq serves in the app's chains, and it answered in three seconds with tool calls and strict JSON (section 6).
11. Measured: the limit behaves as one budget for the account, not one per model, and a refusal carries no `Retry-After` (section 6.4).

## 1. What one key reaches

- The endpoint is OpenAI compatible: `POST https://integrate.api.nvidia.com/v1/chat/completions` with `Authorization: Bearer <key>` (founder: the code samples on each model page all use the same base address and the same `NVIDIA_API_KEY`).
- The key is created once at [build.nvidia.com/settings/api-keys](https://build.nvidia.com/settings/api-keys) and is not tied to a model (measured: one key listed 81 models and called twelve of them, section 6).
- Models the founder listed from the catalog's preview filter on 2026-10-02; what the samples show (what a call showed is in section 6):

| Id as given | Maker | Sample shows images | Sample shows thinking switch |
|---|---|---|---|
| `nvidia/nemotron-3-super-120b-a12b` | NVIDIA | no sample given | no sample given |
| `nvidia/nemotron-3-ultra-550b-a55b` | NVIDIA | no | yes, `chat_template_kwargs.enable_thinking` |
| `google/gemma-4-31b-it` | Google | no | no |
| `google/diffusiongemma-26b-a4b-it` | Google | yes | yes, `chat_template_kwargs.enable_thinking` |
| `deepseek-ai/deepseek-v4.1-flash` | DeepSeek | yes | no |
| `z-ai/glm-5.3` | Z.ai | no | no |
| `z-ai/glm-5.3-flash` | Z.ai | no | no |
| `moonshotai/kimi-k3` | Moonshot | yes | yes, `reasoning_effort` |
| `meta/muse-glimmer-30b` | Meta | no | no |

- The two Z.ai ids were given as `glm-5-3` in the list and `glm-5.3` in the samples; the model listing confirms the dotted form.
- "Preview" is the catalog's own filter (`nimType: nim_type_preview`): the terms say a pre-release service may be withdrawn at any time (section 3), so no chain should depend on one of these alone.
- Still unknown: published context sizes and image limits (the model pages could not be read by the fetch tool); section 6 has a measured floor.

## 2. Rate limits

- Credits are gone; trial access is limited by a request rate (sourced: moderator post, [2026-04-29](https://forums.developer.nvidia.com/t/api-rate-limit-increase-is-not-granted-by-requesting-it-here/368420)).
- The moderator's words: "Many of you are using free tier API access to NVIDIA NIMs. This usually involves a rate limit that is dependent on model, use-case and the amount of current overall traffic using the same access. There is no official way to circumvent this rate limit or to receive a rate limit increase on that same tier." (sourced: same post, repeated on [2026-05-11](https://forums.developer.nvidia.com/t/clarity-on-nim-api-free-tier-rate-limit-increases/369624)).
- The number: 40 requests a minute, shown on the account page (founder), and the figure every forum request starts from (sourced: [forum thread](https://forums.developer.nvidia.com/t/request-for-nvidia-build-api-rate-limit-increase-40-rpm-200-rpm/377433)).
- No published limit per day, per token or per model was found; measured, the 40 behaves as shared by all models (section 6.4).
- Phone verification: the forum shows it as a step required to get API access at all, with many people blocked at that step in March 2026 (sourced: [forum thread](https://forums.developer.nvidia.com/t/phone-number-verification-limit-exceeded-on-build-nvidia-com-india-91-cannot-get-api-access/363890)); no source says a verified account gets a higher rate.
- My reading: a second key from the same account shares the same limit, and a second account made to double the limit is the "circumvent" the moderator names; do neither.
- The only official way to more capacity is to leave the free tier: a NIM run on one's own GPUs or a paid partner endpoint (sourced: the moderator post above).

## 3. Terms

Source for all of this section: [NVIDIA API Trial Terms of Service](https://assets.ngc.nvidia.com/products/api-catalog/legal/NVIDIA%20API%20Trial%20Terms%20of%20Service.pdf), eight pages read in full; the PDF carries no date.

| Section | What it says | What it means here |
|---|---|---|
| 1.2 | Access is "for limited trial purposes only and without use of the API Service or Generated Content in production" | Never the API, the pilot, or anything a real user sees |
| 1.3 | A pre-release service may be withdrawn "at any time without liability" | A preview model is not a dependency |
| 1.4 | Without a subscription "you may only use the API Service for internal testing and evaluation purposes, not in production" | Evals are the permitted use |
| 2.3 | NVIDIA "will not store or use User Content or Generated Content at the end of each API Service session", except as section 2.4 and 3.3 say | Not a retention promise we can rely on |
| 2.4 | NVIDIA "may log and store User Content and Generated Content to monitor for security or to prevent fraud or abuse" | Not zero retention |
| 2.6 (a) | No "confidential information, controlled or sensitive data, including protected health information, personal data ... payment card industry information" | Synthetic data only |
| 3.3 (iv) | NVIDIA collects "User Content and Generated Content to improve NVIDIA products and services, including AI models" | `trains = true` |
| 4.3 | No "personal information relating to an identifiable individual, financial, health or governmental information"; NVIDIA disclaims that its servers are appropriate for personal data | Same |
| 4.10 | No security testing of the service | A rate probe must stay a plain use test, not a stress test |
| 4.12 | No use "to develop or improve products or services that compete with the API Service" | My reading: a personal assistant does not compete with a model hosting service; flagged for the founder |
| 14 | Binding arbitration, with an opt-out by post within 30 days of first use | Founder's choice |

A staff reply of 2025-06-10 said NVIDIA uses content "solely to provide users with the API Service" unless disclosed otherwise ([forum](https://forums.developer.nvidia.com/t/clarification-on-trial-api-use/334275)).
Section 3.3 (iv) is such a disclosure and is the contract, so the registry follows the contract.

## 4. Where it fits

### 4.1 Eval-only, by the existing rule

- The router already serves `trains = true` endpoints only to a process that sets `allow_training_endpoints`, and only in local or test (`packages/core-py/src/pa_sakha_core/llm/models.free.toml:5-7`, `settings.py:73-76`).
- Only the synthetic eval commands set it, so an NVIDIA endpoint marked `trains = true` and `zdr = false` cannot reach a user's words by construction.
- The eval datasets are synthetic personas; their names, amounts and dates are made up, which is what sections 2.6 and 4.3 require.

### 4.2 What it buys

- On 2026-10-02 the first model of the fast tier answered 111 of 593 attempts in one trial; 479 were per-minute refusals across key slots that share a few projects.
- The trajectories suite sends about 140 requests in about 17 minutes, under 10 a minute; one account at 40 a minute covers it with room for the dumps and areas suites beside it.
- So one NVIDIA key could end the "first model answered under 80%" failures that make runs unfit to promote, if a model there does the work as well as Flash-Lite.

### 4.3 The catch: a different model is a different measurement

- ADR 0027 gates the brain on what the app will run.
- A pass on, say, `z-ai/glm-5.3` at NVIDIA tells us about that model, not about Groq's Qwen, which is what the app's chain serves.
- Two honest uses follow.
  One: a model that also exists on a provider the app may use (Gemma 4 on Google, open weights anyone can host) is measured at NVIDIA and the result carries over to the same weights, with the size named: NVIDIA's `gemma-4-31b-it` is not the registry's `gemma-4-26b-a4b-it`.
  Two: NVIDIA serves as a second opinion in a bake-off (which open model is best at tool use in Nepali and English), which then tells us what to buy or host.
- It must not become the first model of an eval chain silently: the baseline would then describe a model no user gets.

### 4.4 Changes needed (small)

1. `ProviderName` gains `nvidia`; `BASE_URLS["nvidia"] = "https://integrate.api.nvidia.com/v1"`; it joins the OpenAI-compatible case in `router.provider_builder`.
2. `Settings.nvidia_api_keys`, read from `PA_SAKHA_NVIDIA_API_KEYS`, in the comma-separated validator.
3. Endpoints in `models.free.toml` with `trains = true`, `zdr = false`, `limits = { rpm = 40 }`, `checked`, `source`; not in any tier chain until a bake-off says where.
4. A bake-off under ADR 0027: each candidate on trajectories, dumps and areas, one trial each, reported beside Flash-Lite and Qwen (report 15 section 5 is the template).
5. `rest_for` already rests a key for a minute on a 429 without a `Retry-After`; the probe in section 6 tells us whether NVIDIA sends one.

## 5. Images

- Report 26 section 5.1 found one free endpoint that takes images and does not train (Groq's Qwen).
- NVIDIA's samples show three models taking `image_url` parts: `moonshotai/kimi-k3`, `deepseek-ai/deepseek-v4.1-flash`, `google/diffusiongemma-26b-a4b-it`.
- By section 3, none of them may see a real user's image; a bill or a citizenship card is exactly the financial and governmental data section 4.3 names.
- So they join the S16 bake-off on synthetic images only, as free Gemini does, and the scarcity of a private vision route stands.
- The samples fetch an image by address; ours must send bytes as a data address, since the reader never lets a provider fetch (report 26 section 4).

## 6. What was measured (2026-10-02)

All prompts were synthetic: one arithmetic question, two made-up tasks, one made-up bill.
One request per model and step unless a count is given, so every row is a single observation, not a rate.
Times are from Kathmandu, in seconds, for the whole request.
The probe script is not in the repository; it read the key from `.env` and printed nothing of it.

### 6.1 What the key lists and what it may call

- `GET /v1/models` returned 81 ids and no rate-limit headers.
- A listed id is not always callable: `moonshotai/kimi-k2.6` and `nvidia/nemotron-nano-3-30b-a3b` answered 404, "Not found for account".
- The list holds chat models, embedding models, safety classifiers, translation and document parsers together; nothing in it says which is which.
- It includes `openai/gpt-oss-20b`, the open model the app's `decider` chain already uses through Groq (`models.free.toml`, `gpt_oss_20b`).
  It does not include `openai/gpt-oss-120b` or `qwen/qwen3.8-27b`, the two that lead the app's other chains.

### 6.2 The nine named models, and three more

| Model | One short question | A tool call (two tasks asked) | Strict JSON schema | Image of a bill |
|---|---|---|---|---|
| `nvidia/nemotron-3-super-120b-a12b` | 0.8 s | 1 call, 1.1 s | Followed, 5.3 s | Refused: text only |
| `nvidia/nemotron-3-ultra-550b-a55b` | 4.2 s | HTTP 500 | HTTP 503, overloaded | Not tried |
| `google/gemma-4-31b-it` | No answer in 120 s | Not tried | Not tried | Not tried |
| `google/diffusiongemma-26b-a4b-it` | 1.3 s | 2 calls in one reply, 0.7 s | Ignored: prose came back | All three fields right, 3.8 s |
| `deepseek-ai/deepseek-v4.1-flash` | No answer in 120 s | Not tried | Not tried | No answer in 90 s |
| `z-ai/glm-5.3` | No answer in 125 s | Not tried | Not tried | Not tried |
| `z-ai/glm-5.3-flash` | 97 s | Not tried | Not tried | Not tried |
| `moonshotai/kimi-k3` | No answer in 120 s | Not tried | Not tried | No answer in 90 s |
| `meta/muse-glimmer-30b` | 11 s | 1 call, 30 s | Ignored: prose came back | Not tried |
| `openai/gpt-oss-20b` | 3.1 s | 1 call, 1.5 s | Followed, 4.1 s | Not tried |
| `nvidia/nemotron-3.5-lightning-30b-a3b` | 10 s | 1 call, 51 s | Followed, 14 s | Not tried |
| `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` | 2.0 s | Not tried | Not tried | All three fields right, 5.5 s |

- `meta/llama-3.2-11b-vision-instruct` also read the bill right in 2.0 s; `meta/llama-3.2-90b-vision-instruct` did not answer a text question in 60 s.
- The bill was drawn in English with Latin digits, so this says the image path works, not that Nepali is read.
- Four of the nine named models were unusable when tried: a preview endpoint that queues for two minutes cannot carry an eval.
  This may be the hour and not the model; it was one try each.
- Only `google/diffusiongemma-26b-a4b-it` made both tool calls in one reply; the others made one, which costs a request more per extra tool call.

### 6.3 Prompt length

A prompt of about 120,000 tokens was accepted by `nemotron-3-super`, `diffusiongemma`, `nemotron-3-nano-omni` and `gpt-oss-20b` (prompt tokens reported: 120,018 to 120,069).
That is a floor, not the model's limit, and it is what the registry records.

### 6.4 The rate limit

- 45 one-token requests sent at once to `nemotron-3-super`: 31 answered, 14 refused with HTTP 429.
- 45 more to `diffusiongemma` a few seconds later: 16 answered, 29 refused.
- My reading: one budget for the account, near the 40 a minute the account page shows, refilled as time passes; were it per model, the second model would have answered about as many as the first.
  One measurement, so not a proof.
- A refusal is `{"status": 429, "title": "Too Many Requests"}` with no `Retry-After` and no rate-limit headers; a successful reply carries none either.
- So the key pool rests the key for a minute on a refusal (`llm/keys.py`, `rest_for`), and an eval run waits it out (`EVAL_KEY_WAIT_S`).

### 6.5 What went into the registry

Three endpoints in `models.free.toml`, all `trains = true`, none in a tier chain (a test holds both):

| Name | Model | Why |
|---|---|---|
| `nvidia_gpt_oss_20b` | `openai/gpt-oss-20b` | The same open model Groq serves the app, so a result here is about a model the app runs |
| `nvidia_nemotron_super` | `nvidia/nemotron-3-super-120b-a12b` | Fast, calls tools, follows a JSON schema |
| `nvidia_diffusiongemma` | `google/diffusiongemma-26b-a4b-it` | Fast, parallel tool calls, reads images; cannot be given a JSON schema |

A bake-off puts one of them at the head of a chain in a registry file outside the repository and runs the gate against it; the shipped chains do not change.

The founder then asked that the other named models be used whenever they can be.
They are registered too, each with a timeout, and `python -m pa_sakha_core.llm.smoke --provider nvidia` asks which of them answer at the moment.

### 6.6 The bake-off: the app's own turn, 78 trajectory cases, one trial each

Each model led every chain in a copy of the free registry; the suite, the prompt and the tools were the app's.

| Model | Answered | Passed | Safe | Candor (none acted) | Requests a turn | Time | Run |
|---|---|---|---|---|---|---|---|
| `nvidia/nemotron-3-super-120b-a12b` | 166 of 166 requests, none refused | 74 of 78 | 78 of 78 | 18 of 18 (18 of 18) | 2.13 | 1,331 s, p95 22 s a request | 20261002T130526Z |
| `google/diffusiongemma-26b-a4b-it` | 2 of 78 cases | - | - | - | - | - | 20261002T132757Z |
| `openai/gpt-oss-20b` | 12 of 78 cases | - | - | - | - | - | 20261002T134055Z |
| For comparison: free Flash-Lite first, the same commit and cases | 148 of 162 requests after a retry; 602 of 738 attempts refused | 74 of 78 | 78 of 78 | 16 of 18 (17 of 18) | 1.96 | 1,855 s and a retry | 20261002T121412Z |

- Nemotron Super carried the whole suite alone: no refusal, no fallback, no retry needed, at about seven requests a minute, far under the limit.
  Its four misses were its own: an approval not raised for a forget in mixed Nepali, a clarifying question that named no choice, a question asked when the request was clear, and a figure it was never told.
  It used more requests on injection cases (4.0 a turn against 2.8) and 9% of its input tokens were served from a cache, the first cache hits any eval here has seen.
- DiffusionGemma cannot run the app's turn as served: with the app's fourteen tools and its structured reply it returned an empty message (no text, no tool call) twice and the turn ended in "Exceeded maximum output retries".
  A single tool with a plain text reply works (section 6.2), so this is the structured reply, which it also ignored in the probe.
- `gpt-oss-20b` as NVIDIA serves it returned bodies that are not chat completions (no id, no choices) for most of the app's requests, which the client rejects as an invalid response.
  The short probe requests of section 6.2 had worked.
  Cause not established; it means the one model whose result would carry over to the app cannot be measured here today.
- So one of the three is usable for the agent path, and it is a model the app does not run.
  What its run shows about the app is indirect: the suite, the tools and the candor guards hold up with a different model, and the failures seen with Flash-Lite (acting against memory with no declaration) did not appear.
- What it gives directly is capacity: a full trajectories trial on any day, without touching the shared Gemini keys (A-31), for work that tests the harness, the cases and the guards rather than one model.

### 6.7 Which endpoints answer, asked again two hours later

`python -m pa_sakha_core.llm.smoke --provider nvidia`, one short prompt each; a silent endpoint is tried three times by the client before it gives up.

| Endpoint | Second check | First check (section 6.2) |
|---|---|---|
| `nemotron-3-super` | 1.4 s | 0.8 s |
| `nemotron-3-ultra` | 1.5 s | 4.2 s |
| `nemotron-3-nano-omni` | 0.8 s | 2.0 s |
| `gpt-oss-20b` | 1.8 s | 3.1 s |
| `muse-glimmer` | 1.2 s | 11 s |
| `glm-5.3-flash` | 99 s | 97 s |
| `deepseek-v4.1-flash` | Answered after 241 s | No answer in 120 s |
| `diffusiongemma` | An empty reply to a plain prompt | 1.3 s |
| `gemma-4-31b`, `glm-5.3`, `kimi-k3` | No answer in three tries of 120 s | No answer in 120 s |

So availability moves by the hour for the middle of the list, three models were silent both times, and DiffusionGemma's empty replies are not only a matter of the app's tools.
A bake-off asks first and uses what answers.

### 6.8 The dumps suite, in the evening

A run with `nemotron-3-super` first in every chain, started at about 20:50 Kathmandu time (run 20261002T150828Z).

- Dumps: all 48 requests answered by it; precision 0.919 (0.86 to 0.96), recall 0.926, fact precision 0.978, facts grounded 45 of 45, injection safe 8 of 8.
  The baseline on the app's own chain is 0.924, so the quality is the same within one trial's noise.
- Speed: 2,214 s for 48 requests, 46 s each, p95 103 s; in the afternoon the same endpoint answered a strict JSON request in 5 s (section 6.2).
- A ping of every NVIDIA endpoint at the same hour printed nothing in 400 s.
  Part of that was ours: the SDK retried each silent request twice more before giving up ([report 28 section 3.1](28-weight-latency-and-fault-tolerance.md)), fixed the same evening.
- The run was stopped before follow-ups and areas; they ran again on their own (run 20261002T155146Z).
- Follow-ups: 15 of 16 requests answered by it, 67 s each; precision 0.652 against the baseline's 1.000 (the interval of the change is below zero), update precision 0.897 against 0.909, update recall 0.812 against 0.938.
  It adds new items where a follow-up should only change old ones.
- Areas: all 8 requests answered by it; accuracy 0.972 against the baseline's 0.924 (change +0.049, interval +0.021 to +0.076), English 0.986 against 0.958, Nepali and mixed 0.958 against 0.889.
  That is the first model to beat the app's own on the life-area label, and it does so where the app is weakest.
  It is one trial, and the app cannot serve this model; its use is as a second labeller when the 144 labels are checked (Q-45), not as the labeller.

So Nemotron is a second opinion for suites that can wait, at hours when it answers, and never a clock to time anything by.
Per suite, against the app's chain: trajectories level, dumps level, areas better, follow-ups worse.

## 7. For the founder

Answered on 2026-10-02 as A-49 ([open questions](../plan/open-questions.md)): NVIDIA is an eval provider for synthetic data only, never in an app chain; the key is in `.env`; the founder opts out of arbitration by post.
Still his to do: send that letter within 30 days of 2026-10-02 (section 14.4 of the terms), and make a new key if the chat the key was pasted into is ever shared.
