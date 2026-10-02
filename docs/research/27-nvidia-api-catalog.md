# 27 - The NVIDIA API catalog as an eval-only provider

Written: 2026-10-02.
Scope: what one key from build.nvidia.com reaches, under which limits and terms, and where it fits in the free registry (ADR 0004, A-26, report 15).
Read first: [report 15](15-free-tier-models.md), [report 26 section 5](26-images-and-the-vision-tier.md), [ADR 0027](../adr/0027-eval-program-as-release-gate.md).
Every external page below was opened on 2026-10-02.
The terms were read in full from the PDF itself; forum pages were read through a fetch tool that summarises, so their quotes should be read again on the page before they enter a registry file.
Each claim is marked as sourced (link), code (path), "founder" (what the founder reported from the account pages) or "my reading".
Status of testing: no request was sent to NVIDIA for this report (section 6 says why and holds the test plan).
Plain hyphens only; one sentence per line.

## 0. Summary

1. One key is enough: an `nvapi-` key belongs to the account and reaches every hosted model of the catalog at `https://integrate.api.nvidia.com/v1`; there is no key per model (section 1).
2. More keys add nothing: the limit is per account, about 40 requests a minute, and NVIDIA says it varies with the model, the use and the traffic and cannot be raised on the free tier (section 2).
3. Phone verification is what unlocks the key; no source says it raises the limit (section 2).
4. The terms allow internal testing and evaluation only, forbid production, forbid personal, financial and health data, and let NVIDIA use what is sent and returned to improve its models (section 3).
5. So NVIDIA is an eval-only provider: `trains = true`, synthetic data only, never the API, the pilot or speech; this is the same rule free Gemini lives under (section 4).
6. Its value is eval capacity: today's trials lose most first-model attempts to per-minute limits (479 of 593 on 2026-10-02); 40 requests a minute on one account is more than the whole trajectories suite needs (section 4).
7. It does not solve the vision tier for real images (report 26 section 5): real users' images may not go there; it can only widen the S16 bake-off on synthetic images (section 5).
8. A result measured on an NVIDIA-hosted model says nothing the app can use unless the same weights are served by a provider the app may use; a bake-off must say which (section 4.3).

## 1. What one key reaches

- The endpoint is OpenAI compatible: `POST https://integrate.api.nvidia.com/v1/chat/completions` with `Authorization: Bearer <key>` (founder: the code samples on each model page all use the same base address and the same `NVIDIA_API_KEY`).
- The key is created once at [build.nvidia.com/settings/api-keys](https://build.nvidia.com/settings/api-keys) and is not tied to a model (my reading of the samples above; to be confirmed by `GET /v1/models` with the key, section 6).
- Models the founder listed from the catalog's preview filter on 2026-10-02, not yet confirmed by a call:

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

- The two Z.ai ids were given as `glm-5-3` in the list and `glm-5.3` in the samples; the samples are what the API is called with, so the dotted form is used here until a call confirms it.
- "Preview" is the catalog's own filter (`nimType: nim_type_preview`): the terms say a pre-release service may be withdrawn at any time (section 3), so no chain should depend on one of these alone.
- Unknown until tested: tool calling, strict JSON schema output, context sizes, image limits, and which ids `GET /v1/models` returns beyond these nine.

## 2. Rate limits

- Credits are gone; trial access is limited by a request rate (sourced: moderator post, [2026-04-29](https://forums.developer.nvidia.com/t/api-rate-limit-increase-is-not-granted-by-requesting-it-here/368420)).
- The moderator's words: "Many of you are using free tier API access to NVIDIA NIMs. This usually involves a rate limit that is dependent on model, use-case and the amount of current overall traffic using the same access. There is no official way to circumvent this rate limit or to receive a rate limit increase on that same tier." (sourced: same post, repeated on [2026-05-11](https://forums.developer.nvidia.com/t/clarity-on-nim-api-free-tier-rate-limit-increases/369624)).
- The number: 40 requests a minute, shown on the account page (founder), and the figure every forum request starts from (sourced: [forum thread](https://forums.developer.nvidia.com/t/request-for-nvidia-build-api-rate-limit-increase-40-rpm-200-rpm/377433)).
- No published limit per day, per token or per model was found; whether the 40 is shared by all models or counted per model is unknown until measured.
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

## 6. Test plan, not yet run

The session that wrote this report could not send a request: its permission layer refused every command that carried the key, and refused writing the key into `.env`.
The probe is written and waits for the founder to put the key in `.env` as `PA_SAKHA_NVIDIA_API_KEYS` and allow the run.
All prompts are synthetic.

| Step | What it sends | What it answers |
|---|---|---|
| list | `GET /v1/models` | Every id the key reaches; rate-limit headers, if any |
| chat | One short question to each of the nine models | Which ids answer, latency, token use, whether reasoning text is returned apart from the reply |
| tools | One request with an `add_item` function and two tasks | Tool calling, and parallel calls, per model |
| json | One request with a strict JSON schema | Structured output per model |
| vision | One generated picture of a made-up bill, sent as bytes | Which models read images, and whether they read the amount and date right |
| burst | 45 one-token requests at once on one model, then on two models together | Where 429 starts, what the refusal says, whether the limit is per model or per account |

Results go into this section as a table, with the date, and the registry entries are written from them.

## 7. For the founder

1. Put the key in `.env` yourself as `PA_SAKHA_NVIDIA_API_KEYS=<key>` (one line), or allow the session to write it.
2. The key was pasted into a chat; if that transcript is ever shared, make a new key and delete this one on the keys page.
3. Decide whether NVIDIA may be an eval provider at all under these terms (the recommendation here: yes, evals only).
4. Decide whether to opt out of arbitration (section 14.4 of the terms: by post, within 30 days of first use).
