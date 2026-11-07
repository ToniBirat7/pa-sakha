# 56. Spending without a wall: budgets for the beta, limits for production, and what a Live session really costs

Asked 2026-11-07 by the founder after about an hour of voice testing ended in "Voice is used up for today. Type instead.": while testing, everything is unlimited; for production, a robust mechanism.
This report reads the budget code as it stands at 4e275a5, the providers' own pages (every external fact checked 2026-11-07, with its URL in the Sources), and says what the smallest beta change is and what production needs; a line marked unconfirmed rests on a forum answer or a third-party table, not on Google's documentation.

## 1. The short answer

- The wall the founder hit is the free plan's hard token cap of 300,000 tokens per user per UTC day (`models.free.toml:16-17`), checked when Talk opens (`talk.py:653-657`) and after every turn it meters (`talk.py:535`, `talk.py:629-630`), and the socket is closed with code 4402 (`talk.py:58`, `talk.py:671`), which the phone shows as that sentence (`apps/mobile/src/voice/TalkPill.tsx:259-260`).
- An hour of Talk counts far more than the words said in it: the meter adds `usage_metadata.prompt_token_count` of every usage message (`talk.py:320-322`), and in a Live session that count is the whole context, history and system instruction included (Google's SDK maintainer: "prompt_token_count includes the tokens of the conversation history", python-genai issue 1917), so a session's sum grows with the square of its turns until compression trims it.
- Google bills Live the same way, the entire accumulated context at the audio input rate on every turn (forum thread 173248, where summing every per-turn snapshot came within 3% of the bill; unconfirmed in Google's own documentation), so the meter is right for money and wrong as a measure of how much a person used Sakha.
- The smallest beta change is a plan with no token caps chosen by a setting, with the meter unchanged: `PA_SAKHA_PLAN=beta` and `beta = { soft_usd = "100", hard_usd = "200" }` in the registry, read through one place instead of the three hard-coded `budgets["free"]` lookups (section 4).
  Built the same evening in a smaller form (see section 4): the caps are on only in staging and production (`settings.caps_on`, `PA_SAKHA_BUDGET_CAPS` to override), and elsewhere the API loads the registry with every budget replaced by `Registry.uncapped()`, so the beta meters every token and refuses nothing; a plan per person is still the shape for production.
- Production needs limits per person that degrade (a warning spoken at a turn boundary, Talk falling to the Live pill, then to typing, never a silent close), one ledger across people against each provider's day, and `ops health` reading quota names, each person's share and the front's context size, so the caps are set from data (sections 5 and 6).

## 2. What Google and Groq say the limits and prices are

### 2.1 The Live API: tokens, billing, compression

- Audio is "32 tokens per second" in Gemini's tokenizer ("A 60-second audio clip is approximately 32 * 60 = 1,920 tokens"), Google AI Studio tokens page, checked 2026-11-07; output audio is 25 tokens a second by report 48 section 2.1 (a forum figure, not verified).
- The Live API reference describes `promptTokenCount` as "Number of tokens in the prompt" and `totalTokenCount` as "prompt + response candidates" per generation request; it does not say the count spans the session (Live API reference, checked 2026-11-07).
- The capabilities page says "The server will periodically send messages that include UsageMetadata" and gives a per-modality breakdown only for response tokens (Live API capabilities, checked 2026-11-07); whether a turn can carry more than one usage message is not stated, and our meter would add each (`talk.py:320-322`), which the test fake does not exercise (`services/api/tests/test_talk.py:129-130` sends one of 900 and 60).
- Google's SDK maintainer answered on python-genai issue 1917 (2026-01-09) that "prompt_token_count includes the tokens of the conversation history"; a first "Hello" counted 334 prompt tokens and the next turn 432 (checked 2026-11-07).
- Forum thread 173248 (2026-07-02, reply 2026-07-07): "Gemini Live re-bills the entire cumulative context on every single turn", the accumulated history "is re-processed and charged at the standard audio input rate on every turn"; only summing each turn's `promptTokenCount` matched the bill, within 3% (checked 2026-11-07; the reply is not marked as Google staff: unconfirmed).
- Context window: `gemini-3.8-live` takes 131,072 input tokens and gives 65,536 (model page, checked 2026-11-07); the capabilities page names a session limit of 128k for native audio models.
- Compression: `triggerTokens` "If not set, the default is 80% of the model's context window limit" and `targetTokens` "The default value is trigger_tokens/2" (Live API reference, checked 2026-11-07); we set `SlidingWindow()` with defaults (`front.py:253-255`), so a session's context is cut from about 104,858 tokens to about 52,429 and the per-turn count is bounded there, not the sum.
- Without compression "audio-only sessions are limited to 15 minutes", a connection lasts "around 10 minutes", resumption handles "are valid for 2 hr after the last sessions termination", and `GoAway` carries `timeLeft` (session management page, checked 2026-11-07).
- Paid prices for `gemini-3.8-live`: text in USD 0.75, audio in USD 3.00 per million tokens "or $0.005/min", text out USD 4.50, audio out USD 12.00 "or $0.018/min"; free tier "Free of charge" and "Used to improve our products: Yes" (pricing page, checked 2026-11-07); which of the two figures a session is charged when the context is re-billed is not stated (unconfirmed).
- Free limits for 3.8 Live: the public rate-limit page lists no Live figures and says current limits "can be viewed in Google AI Studio" and "Specified rate limits are not guaranteed" (checked 2026-11-07); the founder's AI Studio page read 2026-11-05 showed unlimited RPM, 65,000 TPM and unlimited RPD per project (report 50 section 2, `docs/architecture/talk.md:39`); the old "3 concurrent sessions" line is gone from the page (report 48 section 2.4); a third-party table repeats 65K TPM (ScriptByAI, not verified).
- Everything on the Gemini free tier is per project, not per key: "Rate limits are applied per project, not per API key", and "Requests per day (RPD) quotas reset at midnight Pacific time" (rate limits page, checked 2026-11-07), which `keys.py:64-73` already follows.

### 2.2 The other free models in our chains

| Endpoint | Where | Free limits per project (RPM / TPM / RPD) | Source |
|---|---|---|---|
| `gemini-3.5-flash-lite` (chat, dumps, decisions) | every tier chain, `models.free.toml:404-416` | 15 / 250K / 500, 39 keys answer | report 50 section 2, AI Studio page read 2026-11-05 |
| `gemini-3.1-flash-lite` (second in the chains, the listener) | `models.free.toml:75-86`, `429-439` | 15 / 250K / 500 | report 50 section 2 |
| `gemma-4-26b-a4b-it` (fast chain's tail, a searcher) | `models.free.toml:88-98`, `550-562` | 30 / 16K / 14,400 | report 50 section 2 |
| `gemini-3.6-flash`, `gemini-3-flash-preview`, `gemini-3.8-flash` (deep tier) | `models.free.toml:415` | 5 / 250K / 20 each | report 50 section 2 |
| `gemini-3.8-flash-tts`, `gemini-3.8-flash-lite-tts` (speakers) | `models.free.toml:466-494` | not on the founder's page (`50-google-free-models.json:741-778`, `free_limits_per_project: null`); a third-party table says 3 RPM and 10K TPM (report 48 section 2.4, not verified) | unconfirmed |
| `gemini-3.5-transcribe` (not in the registry) | none | 3 / 10K / 25 | report 50 section 2 |
| Groq `qwen/qwen3.8-27b`, `openai/gpt-oss-120b`, `openai/gpt-oss-20b` (the ZDR routes) | `models.free.toml:103-145` | 30 RPM, 1K RPD, 8K TPM, 200K TPD per organization | Groq rate limits page, checked 2026-11-07 |
| Groq `whisper-large-v3`, `whisper-large-v3-turbo` (listeners) | `models.free.toml:441-461` | 20 RPM, 2K RPD, 7,200 audio seconds an hour, 28,800 a day | Groq rate limits page, checked 2026-11-07 |

- Groq: "Rate limits apply at the organization level, not individual users", `retry-after` comes only with a 429, and `x-ratelimit-remaining-tokens` and `x-ratelimit-reset-tokens` come on every answer (rate limits page, checked 2026-11-07); the page calls its one table "the base limits for the Developer plan" under a tab labelled free, and that the free plan has the same figures is a third-party reading (benchlm.ai, unconfirmed), measured as about 8,000 TPM on each of our two keys on 2026-11-05 (report 50 section 7).
- Gemini's minute is shared: on 2026-10-14 the 42 keys behaved as one bucket of about 60,000 input tokens a minute for large prompts, across models too (report 50 section 2, `keys.py:47-52`), so many projects multiply the day's requests and not the minute's tokens; the founder's hard cap was never what protected that bucket.
- The paid tiers: Tier 1 needs only "an active billing account", free to Tier 1 "will typically take effect instantly", and the free tier has no spend-based limit while Tier 1 has USD 10 per rolling ten minutes (rate limits page, checked 2026-11-07).

## 3. Our budget code: where the caps bite and what is counted twice

### 3.1 The ledger

- `user_daily_spend` holds one row per user per UTC day with `cost_usd` and `tokens`, input plus output (`db/models.py:241-249`); `record_calls` adds every `MeteredCall` to `model_calls` and the day's row in the caller's transaction (`runtime.py:138-162`); `spent_today` reads the UTC day (`runtime.py:123-131`), which turns at 05:45 in Kathmandu, while Google's day turns at 13:45 (`keys.py:64-66`).
- `budget_state` is "hard" at the hard USD or the hard token cap, "soft" at either soft cap, else "ok" (`runtime.py:103-109`); `Budget` takes the token caps as a pair or not at all (`registry.py:134-150`), and with free prices at 0 only the token caps ever bite.
- The free registry's `free` plan is 150,000 soft and 300,000 hard tokens, `paid` 600,000 and 1,200,000 (`models.free.toml:16-18`); the paid registry has USD caps only, 0.10 and 0.20 for free (`models.toml:9-11`).
- No user carries a plan: `plan` is a parameter defaulting to `"free"` on `LlmRuntime.run` (`runtime.py:192`), `decide` (`runtime.py:354`), `speaking.say` (`speaking.py:193`) and `speech.listen` (`speech.py:424`), and Talk and the speech stream read `budgets["free"]` by name (`talk.py:629`, `talk.py:655`, `voice.py:176`).

### 3.2 Where the caps bite

| Place | Check | What the person gets |
|---|---|---|
| Every agent run (chat, plans, dumps, decisions) | at the start (`runtime.py:211-215`, `effective_tier` raises at "hard", `runtime.py:112-116`) and before each later request (`runtime.py:274-286`), with `cost_limit` as the library's own stop (`runtime.py:301-305`) | a chat turn answers "You've reached today's limit for Sakha. Your message is saved." and is held for a late answer (`chat.py:231`, `chat.py:1419-1422`); a decision falls back to its default (`runtime.py:374-375`) |
| At the soft cap | `agent` and `deep` drop to `fast` (`runtime.py:116`) | a cheaper turn, nothing said |
| A clip heard (`POST /v1/voice`, `/v1/voice/words`, the Live pill) | before the listener is asked (`speech.py:426-430`) | 429 "today's limit is reached" (`voice.py:254-255`, `live.py:306`) |
| A sentence spoken (`POST /v1/voice/speech`, `/speech/stream`) | before the speaker is asked (`speaking.py:195-202`, `voice.py:174-177`) | 429, and the device's own voice reads it |
| Talk | at open (`talk.py:653-657`) and after each turn's meter (`talk.py:604-630`, called at `talk.py:535` and `talk.py:268`) | the socket closes with 4402 with nothing said first; the loop ends on `capped` (`talk.py:212`, `talk.py:334-335`) |

### 3.3 What the Talk meter counts

- Each usage message's `prompt_token_count` and `response_token_count` are added to the session's running totals (`talk.py:320-322`), turned into one `MeteredCall` of tier `front` per turn (`talk.py:607-617`), priced by the front's per-million rates, which are 0 on the free registry (`registry.py:171-173`, `models.free.toml:519-520`).
- So a Talk of n turns with a card of c tokens and a turns' worth of audio each is metered at about n times c plus the triangular sum of the audio, not c plus the audio once: thirty turns on a 5,000-token card with 1,500 tokens of audio a turn is about 150,000 prompt tokens before compression, nearly all of them tokens Google read again rather than new ones (my arithmetic on the rule in section 2.1; the card's size is not measured and should be, section 6).
- Three things are counted beside it in the same session: the brain's chat turn behind the front's tool, about 4,800 tokens on the `fast` tier (progress log 2026-11-07 item 10), the searcher's `prompt_token_count` as its own call (`search.py:175-176`, `talk.py:421`), and the search's words again inside every later prompt count once they are in the Live context.
- A listener that was cut off is metered by the clip's length at 32 tokens a second (`speech.py:181`, `speech.py:305-320`), which is the right floor and never double, since the answered request replaces it.
- Nothing is counted twice in the strict sense; the over-count is that the front's figure is the provider's bill, not the person's use, and a per-person cap meant to keep one person from spending everyone's day then shuts Talk after an hour while the free keys are nowhere near their day.
- The founder's two days on record were 156,393 and 231,207 tokens with little Talk (progress log 2026-11-07 item 10); an hour of Talk on 2026-11-07 reached 300,000 (the founder, the same day; the session's own figure is not in the log).

## 4. The smallest change that makes the beta unlimited and keeps metering everything

- Option A, one line: drop `soft_tokens` and `hard_tokens` from the `free` budget in `models.free.toml:17`, so `budget_state` sees only USD and free prices never reach it; every call is still metered and recorded, but the cap is gone for every deployment that reads that file and comes back only by a deploy.
- Option B, recommended: a plan named `beta` in `[budgets]` with USD caps only (the model requires them above zero, `registry.py:135-136`), a `plan` field on `Settings` (`settings.py:10`) validated at startup against the loaded registry's `budgets`, held on `LlmRuntime` as the default for `run`, `decide`, `say` and `listen`, and the three `budgets["free"]` lookups (`talk.py:629`, `talk.py:655`, `voice.py:176`) changed to `runtime.budget`; the beta's `.env` sets `PA_SAKHA_PLAN=beta` and the file keeps `free` with its caps for the day a plan per person exists.
- Option B is about 25 lines and keeps the three truths the founder wants: metering unchanged (`record_calls` runs as before), the wall gone for testers, and a cap one setting away.
- What was built on 2026-11-07, after this draft: a third shape, smaller than B. `settings.caps_on` is true only in staging and production (or as `PA_SAKHA_BUDGET_CAPS` says), and when it is false the API loads the registry through `Registry.uncapped()`, every budget replaced by one with USD caps of a million, so `budget_state` never reaches a cap and the three `budgets["free"]` lookups stay as they are. Every call is still metered and recorded. Option B's `plan` field stays the shape for the day a plan per person exists (section 5).
- The test it needs: in `services/api/tests/test_talk.py`, with the app built under `plan=beta`, a user whose day already holds 400,000 tokens (recorded as `test_voice_api.py:118-123` does with `record_calls`) opens `/v1/voice/talk`, gets `ready`, completes a turn, and the socket is not closed with 4402, while `model_calls` gains a `front` row for the turn; and in `packages/core-py/tests`, that `Settings(plan="nowhere")` refuses to start against a registry without that plan.
- Keep `test_free_models_are_capped_by_tokens_when_spend_stays_zero` (`test_llm_router_runtime.py:438-451`) and the three voice cap tests (`test_voice_api.py:115`, `209`, `308`) as they are: they build their own budgets and still describe the free plan.
- Not a change for the beta: the `soft` downgrade of `agent` and `deep` to `fast` (`runtime.py:116`) disappears with the token caps, which is what unlimited means; the per-process limits of three turns and two Talks a person stay (`turns.py:32`, `talk.py:60`).

## 5. Production: limits that degrade, shared protection, and what the person sees

### 5.1 Per person

- Count voice in minutes, not in the front's tokens: the person's share is audio seconds heard and said (the device's frames are 16 kHz 16-bit mono, `talk.py:61`, so seconds are bytes over 32,000), kept beside the token figure that stays the bill; a first production figure is 60 minutes a day on the free plan, set from the beta's measured distribution (section 6), and ChatGPT's published scale is 3 hours a day on its paid plans with "Limited access" on free (ChatGPT Voice help page, checked 2026-11-07).
- Three steps down, none silent: at 80% the front is told at a turn boundary to say one sentence that voice is nearly used up today (the same path as `read` messages at `talk.py:533`, or a `say` in the tool answer at `talk.py:376`); at 100% Talk closes with 4402 but the pill drops to the Live pill, whose STT is cheaper and metered in clips, and the device's own voice reads replies (`localService`, already the fallback when no speaker answers); at the chat cap the message is saved and answered late, as today (`chat.py:1419-1422`).
- The most personal words: an intimate turn goes only to Groq, whose organization has 200,000 tokens a day, about 30 chat requests (report 51 section 3.3); a paid Gemini project does not train but is not ZDR (`models.free.toml:345-347`), so the paid route for intimate turns is a paid Groq plan (Developer: 250K TPM, 500K RPD on gpt-oss-120b, benchlm.ai, unconfirmed) or a ZDR agreement, which is Q-80's neighbour and the founder's call.
- The person's day should be their own: `spent_today` reads UTC (`runtime.py:123-131`), so a Kathmandu tester's limit resets at 05:45; the Talk hello carries the timezone (`talk.py:94-96`) and `TurnOut` routes take one, so the day can be the person's.

### 5.2 Across people

- One ledger per endpoint per provider day: `provider_attempts` already holds tokens per key slot and `ops health` sums the last 24 hours against the registry's `rpd` and `tpd` (`ops.py:80-85`, `ops.py:184-197`); production needs the same sum inside the router, aligned to midnight Pacific for Gemini and the organization's day for Groq, with a reserve: when a pool is at 80% of its day, `deep` and `batch` stop and chat, dumps and speech keep the rest.
- No one person over a share: a dynamic per-person cap of the larger of a fixed floor and a third of the previous day's total across everyone, read from `model_calls` by the reporting role (`ops.py:32`), so one heavy tester cannot spend ten people's day and a quiet day costs nobody a wall.
- The minute, which is where the free keys really bind (section 2.2): a per-process token-per-minute pacer on the Gemini pools, `KeyPool.paced` exists for evals only (`keys.py:228-242`), and the app fails over to Groq instead; keep that, and count a `SHARED_REST` (`keys.py:51-52`) as a health event (section 6).

### 5.3 Strangers with an invite

- An invite is one code, used once, seven days (`beta invite`); after it the limits are the person's: a first-day cap lower than the floor (half), uploads and links counted a day as "Tell the team" notes are (ten a day), the three concurrent turns and two Talks a person (`turns.py:32`, `talk.py:60`), a frame cap on the socket (`talk.py:61`), and `beta revoke` as the last word.
- Nothing here needs a new table: `user_daily_spend` and `model_calls` carry the counts, and the first-day rule is the account's age from `users`.

### 5.4 What the person sees, and how the three apps do it

- Claude: "Approaching session limit" or "You've used X% of your weekly limit" before the wall, then "5-hour limit reached - resets [time]", and with usage credits on the work continues with "Now using credits" (Claude help, checked 2026-11-07).
- Gemini: "Your limit refreshes every 5 hours until you reach your weekly limit", "Gemini Apps will notify you when you're close to your limit", and at the limit "another notification that tells you when your limit will refresh" (Gemini Apps help, checked 2026-11-07).
- ChatGPT: Live "is measured over a rolling 24-hour period", "ChatGPT will notify you when you reach a limit", a conversation "may end when you reach a usage limit" with a notice "when possible", and Plus and Pro "no longer switch to GPT-Live mini after reaching a Voice limit" (ChatGPT Voice help and release notes, checked 2026-11-07).
- The pattern to copy: a warning before the wall that names the share used, a message at the wall that names the reset time and what still works, usage visible in Settings, and a paid continuation where one exists; Sakha has only the wall today, in two sentences (`chat.py:231`, `TalkPill.tsx:260`), with no time and no share.

### 5.5 What a heavy user costs on paid routes

- Chat, memory and plans: USD 0.062 a day, USD 1.87 a month on paid 3.1 Flash-Lite for a heavy person (report 51 section 3.4, 213,000 tokens in and 6,100 out a day).
- Talk on paid `gemini-3.8-live`: at the per-minute figures, an hour of Talk with twenty minutes of Sakha speaking is about USD 0.30 in and USD 0.36 out; at the token figures with the whole context re-billed each turn, the same hour on section 3.3's arithmetic is about 150,000 to 600,000 prompt tokens, USD 0.45 to 1.80 in, plus output, so an hour of Talk a day costs between a quarter and a whole month of chat, and the re-billing rule decides which (unconfirmed, section 2.1).
- The cost model's voice line (`tools/cost-model/cost_model.py:59-68`) prices voice at USD 0.009 to 0.016 a minute of cascaded speech, before Live existed; it needs a Live line at both readings, and the beta's measured minutes to pick the profile.

## 6. Observability: what `ops health` should add so a cap comes from data

- Quota names: the 429's `quotaId` is logged since 886b30d (`keys.py:100-104`, `keys.py:451-457`) but reaches no table; add a `quota` text column to `provider_attempts` (names only, never content, a migration with the rotator's grants untouched since the row is unsealed) and a line per name per endpoint in `health`, so a busy minute (`PerMinute`) and a spent day (`PerDay`) are told apart in the report, with `SHARED_REST` counted as its own event.
- The day's boundary: `_SLOTS` sums the last 24 hours (`ops.py:80-85`); sum the Pacific day for Gemini and the organization's day for Groq, or the 80% warning (`ops.py:36`) fires late or early by up to ten hours.
- Each person's share: from `model_calls`, tokens per user per day as a share of everyone's, top three by `telemetry_subject`, never `users.id` in a span (ADR 0020), printed by `health` and alerted above a third.
- The front's context: the last and the largest `prompt_token_count` of each Talk session, and the number of usage messages per turn, as metadata on the `front` call (two integer columns on `model_calls`, or a `talk_sessions` metrics row with no user content), so section 3.3's arithmetic becomes a measurement and the compression trigger is seen when it fires.
- Audio seconds heard and said per Talk, beside the tokens, so the production minute cap of section 5.1 has a distribution to be set from.
- Groq's headers: `x-ratelimit-remaining-tokens` on every answer (section 2.2) is the only live view of the ZDR route's minute; record the minimum seen per hour.

## 7. Recommendation and build list

The beta runs with no token caps, chosen by a setting, with every call still metered; production gets per-person minutes and a cross-person reserve, both set from what `ops health` shows in the beta's first two weeks.

| # | Step | Proven by | Hours |
|---|---|---|---|
| 1 | `PA_SAKHA_PLAN`, a `beta` plan with USD caps only, one `runtime.budget` for the three hard-coded lookups (section 4, option B) | the Talk test and the settings test of section 4; `tools/check.sh python` | 3 |
| 2 | Quota names in `provider_attempts` and in `health`; the Pacific day for the slot sums | a migration, a test that a 429 naming `PerDay` is counted apart from `PerMinute` | 4 |
| 3 | The front's last and largest prompt count and usage messages per turn on the `front` call; audio seconds per Talk | a Talk test with a fake that sends two usage messages a turn | 4 |
| 4 | Per-person share and top three in `health`, alert above a third | a reporting-role test with three users' rows | 3 |
| 5 | The 80% sentence at a turn boundary and the fall to the Live pill at 100%, with the reset time in both apps' trouble lines | Talk tests for the sentence and the close; a phone test of the pill's fall | 8 |
| 6 | The person's day in their timezone for `spent_today` | a `clock` run of the suite (`tools/check.sh clock`) | 4 |
| 7 | A cross-person reserve per endpoint day in the router, 80% stops `deep` and `batch` | a router test with a filled day | 6 |
| 8 | Minutes a day for Talk on the free plan, set from step 3's data; the first-day cap for new accounts | a Talk test at the minute cap; a router test for a day-old account | 5 |
| 9 | A Live line in the cost model at both billing readings, and the re-billing rule settled with one measured paid session once Q-80 is answered | the model's output in the report | 2 |

Steps 1 to 4 are the beta's; 5 to 9 are production's and wait for two weeks of the beta's numbers.

## Sources

- Gemini API rate limits: <https://aistudio.google.com/docs/rate-limits> (redirect target of ai.google.dev/gemini-api/docs/rate-limits), checked 2026-11-07
- Gemini API pricing: <https://aistudio.google.com/docs/pricing> (redirect target of ai.google.dev/gemini-api/docs/pricing), checked 2026-11-07
- Live API session management: <https://aistudio.google.com/docs/live-api/session-management>, checked 2026-11-07
- Live API capabilities: <https://aistudio.google.com/docs/live-api/capabilities>, checked 2026-11-07
- Live API reference (ContextWindowCompressionConfig, SlidingWindow, UsageMetadata): <https://aistudio.google.com/api-reference/live>, checked 2026-11-07
- Gemini 3.8 Live model page: <https://aistudio.google.com/docs/models/gemini-3.8-live>, checked 2026-11-07
- Gemini tokens page (32 tokens a second of audio): <https://aistudio.google.com/docs/tokens>, checked 2026-11-07
- python-genai issue 1917, "prompt_token_count includes the tokens of the conversation history": <https://github.com/googleapis/python-genai/issues/1917>, checked 2026-11-07
- Forum thread 173248 on cumulative Live billing (unconfirmed): <https://discuss.ai.google.dev/t/does-gemini-live-native-audio-bill-cumulative-prompt-tokens-on-every-turn-cost-seems-to-scale-with-turn-count-not-call-duration/173248>, checked 2026-11-07
- Groq rate limits: <https://console.groq.com/docs/rate-limits>, checked 2026-11-07
- Groq free and Developer plan figures (third party, unconfirmed): <https://benchlm.ai/free-tier/groq>, checked 2026-11-07
- Third-party Gemini limits table (not verified): <https://www.scriptbyai.com/gemini-api-rate-limits/>, checked 2026-11-07
- Claude error messages and usage limit warnings: <https://support.claude.com/en/articles/12466728-troubleshoot-claude-error-messages>, checked 2026-11-07
- Gemini Apps limits: <https://support.google.com/gemini/answer/16275805?hl=en>, checked 2026-11-07
- ChatGPT Voice limits: <https://help.openai.com/en/articles/20001274-chatgpt-voice> and release notes <https://help.openai.com/en/articles/6825453-chatgpt-usage-limits>, checked 2026-11-07 (read through search results; the pages answered 403 to a direct fetch)
- In the repository: `packages/core-py/src/pa_sakha_core/llm/models.free.toml`, `models.toml`, `runtime.py`, `keys.py`, `registry.py`, `pa_sakha_core/speech.py`, `speaking.py`, `front.py`, `search.py`, `ops.py`, `settings.py`, `db/models.py`; `services/api/src/pa_sakha_api/routes/talk.py`, `voice.py`, `live.py`, `turns.py`; `apps/mobile/src/voice/TalkPill.tsx`; `docs/adr/0039-a-closed-beta-on-one-host-and-paid-routes.md`; `docs/research/48-live-front-background-brain-and-self-improvement.md`, `50-google-free-models-and-keys.md`, `51-the-way-to-real-users.md`; `docs/plan/progress-log.md` (2026-11-07 items 10 and 13); `tools/cost-model/cost_model.py`
