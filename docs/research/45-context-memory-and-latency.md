# 45. Context, memory and latency: why chat turns overflow the free tier, and what to change

Written 2026-11-03 by Claude, the day Maya's simulated six weeks ran on the app's route ([progress log, Day 25, item 19](../plan/progress-log.md)).
The founder asked for the state of the art in context engineering, low latency, background work over each person's whole memory, deep retrieval, and a list of what is wrong here with how to fix it.
This report is that research and that list; it changes no code.
Read first: [report 30](30-prompt-and-context-engineering.md) (prompt and context engineering, 2026-10-05), [report 38](38-knowledge-base-audit.md) (the knowledge base audit), [report 13](13-memory-architecture-2026.md) (memory architecture and the sealed index benchmark), [report 28](28-weight-latency-and-fault-tolerance.md) (latency and fault tolerance), [report 33](33-tailscale-and-groq-limits.md) (Groq's limits are per organization and per model).
What those reports established is not repeated; this one starts from the run's failures.

Method.
Each claim is marked "code" (a path under `packages/core-py/src/pa_sakha_core/` unless said), "measured" (in this repository on 2026-11-03), "sourced" (a link) or "my reading".
The run's own record is `pa-sakha-queue/results/maya-20261103.json` and its log beside it, on the data drive next to the repository (not in it).
The token counts in section 2 come from a script that rebuilds a chat request from that record with the app's own `chat._context`, tool definitions and reply schema, and counts it with `tiktoken`'s `o200k_base` encoding (the one gpt-oss uses); no model and no database were called.
Three research agents read the external sources through a fetch tool that summarises pages with a small model, so a quote is as that tool relayed it, and the author re-read Groq's rate-limit page directly.
Every external fact below was read on 2026-11-03 (checked 2026-11-03); model names, limits and prices are as the pages showed them that day.

## 0. Summary

1. Of the 11 questions Maya's run asked in chat, 5 got a model's answer, 3 got "Sakha is busy" and 3 ended in an exception (measured, section 1).
   The three questions the report lists as memory failures (a deadline moved, a move that supersedes, progress on a goal) are the three held as busy: memory was never asked.
   The progress log's "5 of 8 questions answered" counts only the questions that left a log line.
2. Of the 31 morning plans a model wrote, 16 gave their reasons in a language Maya never used: Spanish 6, German 3, Swedish 3, Chinese 2, Dutch 1 and Polish 1 (measured).
   The progress log counts the 3 in German only.
   The plan prompt asks for reasons "in the user's language" and holds none of the user's words (code, `rituals.PLAN_INSTRUCTIONS`).
3. A chat request is about 6,300 tokens before retrieval adds facts, and 72 percent of it is the same on every turn: 816 tokens of instructions, 3,550 of the 17 tools' definitions and 176 of the reply's schema (measured, section 2).
   The tool definitions alone are 56 percent of the request.
   Memory is not what makes the prompt large: the page about Maya was 190 tokens and the earlier conversation about 1,000, most of it morning plans and evening check-ins.
4. On the app's route a chat turn has two working endpoints, Groq's Qwen and Groq's gpt-oss-120b, each 8,000 tokens a minute and 200,000 a day for an organization (sourced, [Groq rate limits](https://console.groq.com/docs/rate-limits)).
   One request takes most of a minute's allowance and a second request in the same turn (after a tool call) cannot fit in that minute, so a turn that uses a tool almost always reaches gpt-oss for its second request (my reading, from the numbers).
   The third route, paid Gemini, answered 403: Google blocks the billed key, which then rests a day and answers "every key is resting" (measured).
5. Nothing checks a request's size against an endpoint's limit before sending it: `limits.tpm` is in the registry and read only by the ops report (code, `llm/registry.py`, `ops.py`).
   A 413 is sent, refused, and then not counted as a capacity failure, so the turn raises instead of being held and answered later (code, `llm/keys.out_of_capacity`).
6. In each of the three turns that raised, gpt-oss-120b failed with "Tool choice is required, but model did not call a tool" (it answered 4 other requests in the run): pydantic-ai asks for the typed reply as a forced tool call, and when the model answers in text Groq returns 400 (sourced, [Groq local tool calling](https://console.groq.com/docs/tool-use/local-tool-calling), [pydantic-ai issue 4350](https://github.com/pydantic/pydantic-ai/issues/4350); and 4 of 4 with tools present on 2026-10-03, [progress log, Day 8, item 52](../plan/progress-log.md)).
7. Background work spends the same minute as the person's turn: the filing call after every capture runs on the decider tier, whose first endpoint is the same Groq Qwen (code, `memory/areas.label_areas`, `llm/models.free.toml`).
8. What the sources agree on, and what fits Sakha's sealed design: a small stable prefix laid out for the cache, tools and memory loaded just in time rather than all at once, no summary of old turns in place of the recent ones, memory written at capture and refined in the background, and retrieval that fuses a lexical rank, an entity rank and later a sealed vector rank (sections 4 to 6).
9. The server is not where a turn's time goes: outside the model a turn takes 63 ms at the median and 72 ms at p95, and warm retrieval 2 to 9 ms (measured 2026-10-05, [progress log, Day 11, item 34](../plan/progress-log.md)).
   The time goes to the model and to the routes that fail before one answers.
10. The issue list (section 8) has 20 items: model-free fixes (I1, I2, I6, I8, I10) deal with the exceptions, the dead route, the run's miscounts and the shared minute; the prompt's size, the plan's language and gpt-oss's tool call need trials.

## 1. What the run shows (measured)

Maya's six weeks ran with `pa_sakha_evals.dogfood --persona maya` on the app's route: the router drops every endpoint that trains unless its tier names a founder's decision, so the `fast` tier that chat and the morning plan use is Groq's `qwen` (qwen/qwen3.8-27b), then Groq's `gpt_oss_120b`, then `paid_flash_lite` (code, `llm/router.Router.chain`, `llm/models.free.toml`).
The `extract` tier (dumps and chat captures) keeps Gemini's free keys first under A-92.

### 1.1 The questions

| Day | Question | What came back |
|---|---|---|
| 2 | (step failed) | Exception: Qwen 400 "Failed to call a function", gpt-oss 400 "Tool choice is required, but model did not call a tool", paid Gemini 403 |
| 5 | When is Tom's menu due? | Answered (Qwen), passed |
| 8 | What should I do about the Brightleaf email? | Answered (gpt-oss), passed |
| 10 | (step failed) | Exception: Qwen 413 "Request too large ... in organization", gpt-oss 400 tool choice, paid Gemini 429 "every key is resting" |
| 14 | (step failed) | The same three errors as day 10 |
| 16 | Which software do I still need to renew? | Answered (Qwen), passed |
| 20 | Did I finish Sneha's flyer? | Answered (Qwen), passed |
| 26 | When is Aarohi's brochure due now? | "Sakha is busy right now", scored as a memory failure |
| 30 | Where does Sneha live now? | "Sakha is busy right now", scored as a memory failure |
| 33 | How many steady monthly clients do I have? | "Sakha is busy right now", scored as a memory failure |
| 40 | When is Hajuraama's birthday? | Answered (Qwen), passed |

The script also has a question on day 41, which never ran: the run's last day is the day after the last dump (`dogfood/run.py`, `_run`).
So 5 of 11 questions were answered, every answer that came was right, and the six that did not come were lost to the route, not to memory.
The three held turns would have been answered late by `answer_held` in the app; the dogfood harness reads the reply at once.
The three exceptions would have reached the person as a failed request, because `out_of_capacity` (section 3.1) does not count them as capacity.

### 1.2 The morning plans

Of 40 mornings, 31 plans came from Qwen and 9 fell back to the plan by dates (the log records only `FallbackExceptionGroup` for these, so which errors caused each is not in the saved record).
The languages of the 31 models' reasons, read by marker words and script in this report's own count:

| Language of the reasons | Plans | Days |
|---|---|---|
| English | 10 | 2, 12, 13, 15, 21, 25, 29, 33, 35, 40 |
| Nepali in Devanagari | 5 | 3, 7, 8, 10, 11 |
| Spanish | 6 | 22, 23, 24, 30, 32, 39 |
| German | 3 | 1, 19, 26 |
| Swedish | 3 | 27, 28, 34 |
| Chinese | 2 | 14, 36 |
| Dutch | 1 | 16 |
| Polish | 1 | 18 |

Maya writes in English with a few Nepali words, and one item title of hers is in Devanagari ("Hajuraama को औषधि किन्नु").
The five Nepali plans followed that title; the 16 others are in languages no word of hers is in.
One reason on day 8 also carries a ref ("the r2 ले ..."), which `refs.unshown` should have taken out of the prose (code, `rituals._morning` applies `unshown` to `why`; whether this one escaped because of the script around it is not verified).

### 1.3 What answered

The ledger's count by model for the whole run: Qwen 42 requests, Gemini 3.5 Flash-Lite 16 (all of them dumps on the `extract` tier), gpt-oss-120b 4.
Paid Gemini answered nothing: its 403 rests the key for a day (`keys.rest_for`), and every later request found it resting.

## 2. How large a chat turn is (code and measured)

A turn's request is built in `chat._turn`: the instructions (`INSTRUCTIONS`), the tools (`agent/tools.user_tools` plus `questions.ask_tool`), the typed reply (`ChatReply`, sent as an output tool), and one user message from `chat._context`.
`_context` lays the user message out stable part first: the life outline (at most `GOAL_LINES` = 40 lines), the page about the user (at most `pages.CORE_LINES` = 60 of its lines), open items (at most `CHAT_ITEMS` = 20 and `CHAT_NOTES` = 8), the earlier conversation (12 to 17 messages, `HISTORY` and `HISTORY_STEP`), what retrieval found for the message (8 facts), the clock, the message, and the three sentences said after it.

Rebuilt for Maya on day 10 from the run's record (her facts, items, goals, every morning plan, an evening check-in after each, and each question with its answer), with retrieval's facts left out:

| Part | Characters | Tokens (o200k) | Share |
|---|---|---|---|
| Instructions | 3,627 | 816 | 13% |
| 17 tool definitions, as sent | 12,964 | 3,550 | 56% |
| Reply schema (output tool) | 645 | 176 | 3% |
| Outline of goals | 141 | 41 | 1% |
| About the user (core.md) | 685 | 190 | 3% |
| Open items | 1,117 | 367 | 6% |
| Earlier conversation (16 of 22 messages; 12 of the 16 are plans and check-ins) | 3,827 | 1,052 | 17% |
| The clock, the message, the sentences after it | about 500 | about 130 | 2% |
| Total | 23,541 | 6,326 | |

Read with care:
- The same rebuild for days 14 and 30 gives 6,291 and 6,158 tokens: the window keeps the conversation near 1,000 tokens whatever the day.
- Retrieval's 8 facts add about 25 tokens each, so about 200.
- Each reminder that fires is a message in the conversation too ("Reminder: ...", `rituals.deliver_reminder`); Maya's extractions stored no reminders, so the rebuild has none.
- Qwen's tokenizer counted more than Gemini's for the same suite: about 4,950 tokens a request on Qwen and 4,225 on Flash-Lite in the trajectories runs of 2026-10-19 and 2026-10-20 (measured, `pa-sakha-queue/results/days-*.json` and `shapes-*.json`); o200k against Qwen's count is not measured.
- A turn that calls a tool sends the whole request again with the call and its result added, so a two-request turn sends about 13,000 tokens.
- Which of these crossed 8,000 on days 10 and 14 is not in the saved record: the 413 body was cut at 120 characters by the harness before its "Requested" figure.

What follows, by arithmetic on the limits (my reading):
- 8,000 tokens a minute holds one such request and not two, so the second request of a tool-using turn on Qwen meets a 429 or 413 unless a minute has passed, and the chain moves to gpt-oss.
- 200,000 tokens a day on one organization's Qwen holds about 30 one-request turns or 15 two-request turns, before the filing and decider calls that share it (section 3.5).
- The free registry's budget per person is 150,000 tokens soft and 300,000 hard a day (`models.free.toml`, `[budgets]`), written as "about 40 dumps and chat turns before the soft cap"; at today's sizes the hard cap stops chat after about 23 two-request turns, and the soft cap changes nothing for chat, which is already on `fast` (`runtime.effective_tier`).

The shape matches report 30's finding that the stable part dominates: its measured 2,817 characters of instructions and 8,731 of schemas for 14 tools on 2026-10-05 are now 3,627 and 13,609 for 17 tools.

## 3. Why each failure happened (code)

### 3.1 The 413, and a turn that raises instead of waiting

- `llm/keys.rest_for` returns None for a 413, so `RotatingModel._refused` raises it at once without trying other keys; that is right, since every organization has the same per-model limit and the request alone is too large.
- `FallbackModel` then moves to the next endpoint, as it should.
- When every endpoint has failed, `chat._turn` asks `out_of_capacity(exc)` whether to hold the message and answer it later.
  That test is true only when at least one leaf is 429, 503, 504 or 529 and every other leaf is one of those, a fumbled tool call or a refused key.
  A 413 is none of these, so a group with a 413 in it returns False and `_turn` re-raises: the API answers with an error, the message waits for the unanswered sweep five minutes later, and `enqueue_late_answer` is never called.
  Day 2's group (two fumbled tool calls and a 403, no busy leaf) fails the same test the other way.
- `LlmRuntime.run` passes `per_request_input_tokens_limit` only from `max_input_tokens`, which no free endpoint names, so nothing stops a request before it is sent.
- The registry's `limits` (`rpm`, `rpd`, `tpm`, `tpd`) are read only by `ops.health` to report use against daily caps.

### 3.2 gpt-oss and the forced tool call

- With `output_type=ChatReply`, pydantic-ai sends the reply as an output tool and, since text is not an allowed output, `tool_choice` "required" (sourced, [pydantic-ai output](https://pydantic.dev/docs/ai/core-concepts/output/), [issue 2783](https://github.com/pydantic/pydantic-ai/issues/2783)).
- Groq: with "required", "if no tool is called the API returns a 400 error" (sourced, [local tool calling](https://console.groq.com/docs/tool-use/local-tool-calling)); its advice is to retry, keep temperature between 0.0 and 0.5, and offer 3 to 5 tools at best and 10 to 15 at most to capable models.
- `keys._fumbled` recognises the error and `out_of_capacity` forgives it, but nothing retries it: the chain simply moves on.
- On 2026-10-11 gpt-oss was tried with strict JSON instead and Groq refused 15 of 15 plans with `json_validate_failed` ([progress log, Day 15, item 5](../plan/progress-log.md)), so the other output mode is not a ready answer.
- Chat sends 17 tools, above the most Groq suggests.

### 3.3 Paid Gemini

`paid_flash_lite` is third in every app chain once `PA_SAKHA_GEMINI_PAID_API_KEYS` is set (`models.free.toml`), and the key Google blocks (`keys.out_of_capacity` docstring, 2026-10-20) answered 403.
The key rests a day (`rest_for`, 403 is `DAY`), and every request after that finds "every key is resting", a 429 the code itself makes.
So the third route of the chat chain was dead for the whole run; whether to fix the key's project or unset it is the founder's (section 10).

### 3.4 The plan's language

- `PLAN_INSTRUCTIONS` asks for a reason "in the user's language" and `_morning`'s prompt holds the date, the items and the calendar: no word the person wrote except item titles.
- With no language named, Qwen chose one, and chose differently on different days (section 1.2).
- The held branch `try/plan-language` names the language when the person's own messages show it (1b60e65, Q14 in the [plan](../plan/implementation-plan.md)); Maya's messages are English, so on that branch her plans would be told English.
- The chat turn learned the same lesson earlier: the reply's language held only once the last line named it (`chat.reply_rule`).

### 3.5 Background work on the person's minute

- After every capture is sorted, `extract_dump` runs `file_facts`, which calls `memory/areas.label_areas` on the `decider` tier: in the app its chain is `qwen` first, then `gpt_oss_20b` (`models.free.toml`).
- An intimate dump stays on endpoints that keep nothing, which on the free registry is Groq's Qwen and gpt-oss (`extract` tier, `zdr` filter).
- So a chat message that is read into memory (A-41) starts, a few seconds after its reply, a filing request on the very bucket the person's next message needs.
- The memory queue runs eight users at once and one workflow per user (`MEMORY_QUEUE`, `partition_concurrency=1`), which is right for writes; nothing gives a person's chat turn the first claim on a minute's tokens.

## 4. Context engineering: what the sources say (checked 2026-11-03)

### 4.1 The smallest prompt that works, loaded when needed

- Anthropic: the aim is "the smallest set of high-signal tokens that maximize the likelihood of your desired outcome"; agents should "maintain lightweight references" and load data just in time, with a hybrid that retrieves "some data up front for speed" ([Anthropic, effective context engineering](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)).
  The same post names "bloated tool sets" as a common failure.
- OpenAI: "Aim for fewer than 20 functions available at the start of a turn" ([function calling](https://developers.openai.com/api/docs/guides/function-calling)); Groq's number is lower, 3 to 5 at best ([local tool calling](https://console.groq.com/docs/tool-use/local-tool-calling)).
- LangChain sorts the work into writing context out of the window, selecting it back in, compressing it and isolating it, and reports that retrieval over tool descriptions improved tool selection "by 3-fold" ([LangChain, context engineering for agents](https://www.langchain.com/blog/context-engineering-for-agents)).
- Chroma: across 18 models, focused prompts of about 300 tokens beat full prompts of about 113,000 on LongMemEval, and "even a single distractor reduces performance" ([Chroma, context rot](https://www.trychroma.com/research/context-rot)).
- My reading for Sakha: memory is already loaded just in time (8 facts and a `search_memory` tool); the part loaded all at once is the tool set, and it is the largest part.

### 4.2 Stable blocks first, for the cache

| Provider | Smallest cached prefix | How long | Counted toward rate limits | Source |
|---|---|---|---|---|
| Groq | 128 to 1,024 tokens by model; only gpt-oss-20b, gpt-oss-120b and gpt-oss-safeguard-20b, not Qwen | 2 hours unused | "Cached tokens do not count towards your rate limits" | [prompt caching](https://console.groq.com/docs/prompt-caching), [rate limits](https://console.groq.com/docs/rate-limits) |
| Google | Implicit by default on Gemini 2.5 and newer; 4,096 on 3.8 Flash and 3.6 Flash, no Flash-Lite row | not stated for implicit | not stated | [caching](https://aistudio.google.com/docs/caching) |
| OpenAI | 1,024 visible input tokens on GPT-5.6 and later | in memory 5 to 10 minutes idle, up to an hour; 24 h retention optional | not stated | [prompt caching](https://developers.openai.com/api/docs/guides/prompt-caching) |
| Anthropic | 512 tokens on the Claude 5.x family; order tools, then system, then messages | 5 minutes, refreshed on use; 1 h optional | not stated | [prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching) |

- Google's pricing page says context caching is "Not available" on the free tier for 3.5 and 3.1 Flash-Lite ([pricing](https://aistudio.google.com/docs/pricing)), yet the trajectories runs of 2026-10-19 and 2026-10-20 on the free 3.5 Flash-Lite keys read 32 to 39 percent of input tokens from cache (measured, `cache_read_share` in `pa-sakha-queue/results/days-20261019T061820Z.json` and `shapes-20261020T122942Z.json`).
  So implicit caching does reach the free keys in practice; why the page says otherwise is not verified.
- Manus calls "the KV-cache hit rate ... the single most important metric for a production-stage AI agent", keeps the context append-only with no timestamp at the top, and masks tools rather than removing them so the prefix stays the same ([Manus](https://manus.im/blog/Context-Engineering-for-AI-Agents-Lessons-from-Building-Manus)); a vendor's account.
- Google: "put your query / question at the end of the prompt (after all the other context)" ([long context](https://aistudio.google.com/docs/long-context)).
- My reading: on the app's route the first endpoint, Qwen on Groq, caches nothing, and the second, gpt-oss, caches and does not count what it caches against the 8,000 a minute.
  With a fixed prefix of about 4,500 tokens, gpt-oss would count about 1,800 of a turn's 6,300 once its prefix is cached; that is the largest capacity gain on offer and it depends on section 3.2.

### 4.3 Compaction and long conversations

- Anthropic offers server-side compaction, which "replaces the older turns of a conversation with a summary that Claude writes on the server", and context editing that clears old tool results, which "invalidates cached prompt prefixes" ([compaction](https://platform.claude.com/docs/en/build-with-claude/compaction), [context editing](https://platform.claude.com/docs/en/build-with-claude/context-editing)); "one of the safest lightest touch forms of compaction is tool result clearing" ([Anthropic, effective context engineering](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)).
- OpenAI's Responses API compacts server-side past a threshold, and its standalone `/responses/compact` endpoint is "fully stateless and ZDR-friendly"; the compacted item is encrypted and "not intended to be human-interpretable" ([OpenAI compaction](https://developers.openai.com/api/docs/guides/compaction)).
- Against summaries: in a 2026 streaming-dialogue study, incremental and hierarchical summaries that saw the whole history scored below a window of recent turns (recall 0.358 and 0.321 against 0.413), and "indiscriminate compression actively discards task-relevant evidence" ([Min and Song, arXiv 2608.09043](https://arxiv.org/html/2608.09043)).
- Report 30 already cites one workflow where the last five tool exchanges plus a summary beat the full history ([report 30 section 3.3](30-prompt-and-context-engineering.md)).
- My reading for Sakha: none of these providers is on the free route, and Sakha already compacts in its own way: each message the person writes is read into memory (A-41), so what falls out of the window survives as facts and episodes, and `past_captures` reads the words back.
  What the window lacks is a budget in tokens and a choice of what goes in (section 8, I4), not a summary.

### 4.4 Memory blocks

- Letta: memory blocks are "structured sections of the agent's context window that persist across all interactions", each with a label, a description, a value and a `limit` "size limit (in characters)" ([Letta memory blocks](https://docs.letta.com/guides/agents/memory-blocks)); archival memory is searched and never pinned ([archival memory](https://docs.letta.com/guides/agents/archival-memory)).
- Sakha's core.md is the same idea, compiled from facts instead of written by the model, and bounded in lines (`CORE_LINES` = 60), not in characters or tokens.

### 4.5 Typed output on small models

- pydantic-ai's default (ToolOutput) forces structured data through an output tool; NativeOutput forces JSON text matching the schema and "earlier Gemini models cannot combine Native Output with function tools"; PromptedOutput is "often the least reliable approach" but works with all models; a union with `str` lets plain text through as the output ([pydantic-ai output](https://pydantic.dev/docs/ai/core-concepts/output/)).
- pydantic-ai can rewrite the history it sends on each request with a `ProcessHistory` capability, a callable from messages to messages ([message history](https://pydantic.dev/docs/ai/core-concepts/message-history/)); the second request of a turn could carry a tool result cut short that way.

## 5. Long-term memory for assistants (checked 2026-11-03)

### 5.1 What others do

| System | What it keeps | When it consolidates | Facts that change | Published result |
|---|---|---|---|---|
| ChatGPT | Saved memories and "reference chat history"; a Sources view shows which memory shaped a reply | Manages saved memories automatically since about 2025-10-15 | Delete the memory and the chat it came from | None; the help pages answered 403 and are from search snippets ([help](https://help.openai.com/en/articles/11146739-how-does-reference-saved-memories-work)) |
| Gemini app | Past chats on by default; Personal Intelligence connects Gmail, Photos, YouTube and Search, off by default | Not published | Not published | None ([Google, controls](https://blog.google/products-and-platforms/products/gemini/temporary-chats-privacy-controls/), [Personal Intelligence](https://blog.google/innovation-and-ai/products/gemini-app/personal-intelligence/)) |
| Mem0 | Facts extracted from each new message pair with a summary and recent messages | On each write: the model picks ADD, UPDATE, DELETE or NOOP against similar memories | UPDATE or DELETE | LoCoMo judge score 66.88 (graph variant 68.44) against 72.90 for the full context; p95 1.44 s against 17.1 s; about 7,000 tokens of memory against 26,000 ([arXiv 2504.19413](https://arxiv.org/html/2504.19413)) |
| Zep and Graphiti | A temporal knowledge graph of entities and facts with two timelines, when it was true and when it was learned | On ingestion | A contradicting edge sets the old edge's end; "old facts are invalidated - not deleted" | LongMemEval_S 71.2 against 60.2 for the full context on gpt-4o, 2.58 s against 28.9 s, 1,600 tokens against 115,000 ([arXiv 2501.13956](https://arxiv.org/html/2501.13956), [Graphiti](https://github.com/getzep/graphiti)) |
| Letta | Core blocks always in context, archival memory searched | A sleep-time agent manages the primary agent's memory in the background; "it is useful to make the sleep-time agents stronger models since they are less latency constrained" | The background agent edits the blocks | Sleep-time compute cut test-time compute about 5 times for the same accuracy on its tasks ([Letta, sleep-time](https://www.letta.com/blog/sleep-time-compute), [arXiv 2504.13171](https://arxiv.org/abs/2504.13171)) |
| LangMem | Semantic, episodic and procedural memory, as collections or one profile document | In the hot path ("adds perceptible latency") or in the background after a conversation goes idle | Profiles are updated in place | None ([LangMem concepts](https://langchain-ai.github.io/langmem/concepts/conceptual_guide/)) |
| A-MEM | Notes with attributes and links, Zettelkasten style | On each new note; new memories "can trigger updates" to old ones | Memory evolution | Abstract gives no single number ([arXiv 2502.12110](https://arxiv.org/abs/2502.12110)) |
| Mastra observational memory | Dated observations written past a token threshold, condensed by a reflector; append-only and cacheable | In the background as the conversation grows | Newer observations | LongMemEval 94.87 with gpt-5-mini, the vendor's own table, which also notes that judge prompts moved scores about 10 percent ([Mastra](https://mastra.ai/research/observational-memory)) |

### 5.2 The benchmarks

- LongMemEval tests five abilities: "information extraction, multi-session reasoning, temporal reasoning, knowledge updates, and abstention", over 500 questions; commercial assistants and long-context models showed "a 30% accuracy drop" ([arXiv 2410.10813](https://arxiv.org/abs/2410.10813)).
- Its fixes measured: keys expanded with facts taken from each session raised recall by 9.4 percent and accuracy by 5.4 percent on average; time-aware query expansion raised temporal recall by 11.3 percent, and needs a strong model ([LongMemEval, full text](https://arxiv.org/html/2410.10813)).
- LoCoMo: conversations of about 300 turns and 9,000 tokens over up to 35 sessions ([arXiv 2402.17753](https://arxiv.org/abs/2402.17753)).
- Two readings of the same benchmark disagree on the full-context baseline (60.2 in Zep's paper, 63.8 in Emergence's), and vendors' tables mix accuracy with recall ([Emergence](https://www.emergence.ai/blog/sota-on-longmemeval-with-rag), [Supermemory](https://supermemory.ai/research/)); only a reading on our own SakhaMemBench decides anything for Sakha.

### 5.3 What this suggests for Sakha, inside the sealed design

What Sakha already has, in the terms above (code):
- Extraction at write with a quote checked by code, and a write gate that adds, reinforces or supersedes (Mem0's update step without its DELETE, as ADR 0006 asks).
- Two times per fact: `recorded_at` (when learned) and `valid_from` and `valid_to` (when true), and superseded facts kept as versions (Zep's two timelines in relational form).
- Compiled pages as memory blocks, bounded, rebuilt by triggers, never written by a model.
- Episodes for what happened on a day (ADR 0034), read by `past_days`.
- A nightly pass that lints and recompiles, with no model (`consolidate.consolidate`).

What is missing, by the evidence:
1. Background refinement on a stronger or idler model (Letta's sleep-time agent, LongMemEval's expanded keys): Sakha's night pass writes nothing new.
   The model-backed consolidation (Q11, #101) is the step; section 8, I16, adds the expanded keys.
2. Temporal questions: the year's memory reading missed 3 of 8 questions on time ([plan, Q2](../plan/implementation-plan.md)), and retrieval reads no time from the question (section 6).
3. A measured supersession rate: report 38's gap 4 now has `known_slots` in the extraction prompt; Maya's day 30 question ("Where does Sneha live now?") would have tested it and was held busy.

## 6. Deep retrieval without a plaintext index (code and sourced)

### 6.1 What retrieval does today (code, `memory/retrieve.retrieve`)

- The user's active and pending facts live decrypted in a per-process cache, rebuilt from a sealed segment plus the rows changed since (ADR 0026); warm p95 is 2.2 ms at 2,000 facts and 8.7 ms at 20,000 (measured 2026-10-05).
- The score is a sum of IDF weights of the query's tokens that a fact holds (exact token, then phonetic key), plus 2.0 when a named entity links the fact, plus half the confidence and half an exponential recency over 180 days.
- One hop through the person's relations ("my brother" finds the brother's facts); high-sensitivity facts need their own words in the question.
- The query is the current message alone.
- Episodes are not retrieved here; the model reaches them through `past_days` and `past_captures`.

### 6.2 What the sources add

- BM25 adds to an IDF sum a saturation of repeated terms (`k1`, default 1.2) and a normalisation by the document's length (`b`, default 0.75) ([Elastic, BM25 variables](https://www.elastic.co/blog/practical-bm25-part-2-the-bm25-algorithm-and-its-variables)); with short facts the length term matters more than the saturation (my reading).
- Reciprocal rank fusion scores a document by the sum of 1 / (k + rank) over each ranking, with k = 60 by default ([Elastic, RRF](https://www.elastic.co/docs/reference/elasticsearch/rest-apis/reciprocal-rank-fusion)); it fuses lists whose scores are not comparable, such as lexical, entity and vector ranks.
- Anthropic's contextual retrieval cut its top-20 failure rate from 5.7 to 3.7 percent with context added to each chunk before embedding, 2.9 with BM25 as well, and 1.9 with re-ranking ([Anthropic](https://www.anthropic.com/news/contextual-retrieval)).
- HyDE: a model writes a hypothetical answer and its embedding finds the real documents ([arXiv 2212.10496](https://arxiv.org/abs/2212.10496)); it costs a model request before retrieval.
- Small multilingual embedding models that run on the server:
  - multilingual-e5-small: 12 layers, 384 dimensions, 512 tokens, MIT, Nepali in its language list ([model card](https://huggingface.co/intfloat/multilingual-e5-small)).
  - BGE-M3: 1,024 dimensions, dense, sparse and multi-vector, MIT ([model card](https://huggingface.co/BAAI/bge-m3)).
  - EmbeddingGemma: 308 million parameters, under 200 MB of memory quantised, Matryoshka 768 to 128 dimensions, under the Gemma terms ([Google](https://developers.googleblog.com/en/introducing-embeddinggemma/)); Nepali is not named.
  - One small Nepali retrieval benchmark: recall at 1 of 84.0 percent for BGE-M3 and 77.5 for multilingual-e5-small, and 1.0 for an English-only model ([nepali-llm-benchmark](https://github.com/RameshKadariya/nepali-llm-benchmark)); one author's benchmark, not a published paper.
- Embeddings must stay sealed: vec2text recovers "92% of 32-token text inputs exactly" ([arXiv 2310.06816](https://arxiv.org/abs/2310.06816)), as ADR 0026 already requires.
- int8 keeps about 99.3 percent of retrieval quality at a quarter of the size ([Hugging Face, embedding quantization](https://huggingface.co/blog/embedding-quantization)); report 13 measured a brute-force int8 search over 200,000 vectors of 256 dimensions in 30 ms on the founder's laptop.

### 6.3 What fits the sealed design (my reading)

- Every step below runs in the API process over decrypted columns, and anything it stores goes into the user's sealed segment (`retrieve.Columns`), so nothing new is plaintext at rest and a forget still drops the segment by trigger.
- A local embedding model keeps the person's words off any provider for this purpose; a hosted embedding endpoint on the free keys would send them to a provider that trains, which needs a founder's decision like A-92.
- The budget: retrieval is 150 ms at p95 at 20,000 facts (ADR 0026); today's 9 ms leaves room for a query embedding if one costs tens of milliseconds on the laptop's CPU, which is not measured.
- The founder's standing bar for low memory weighs against BGE-M3 (no parameter count on its card; about 568 million is commonly cited and not verified) and for e5-small, whose memory in the API process has to be measured before it is chosen.
- Multi-hop beyond relations is what the chat model already does with `search_memory`; a second search costs a request and, on Groq, a minute's allowance, so it should stay the model's choice, not a fixed step.

## 7. Low latency (checked 2026-11-03)

### 7.1 Where a turn's time goes here (measured)

- Outside the model: p50 63 ms and p95 72 ms a turn, 26.8 database statements on 6 connections ([progress log, Day 11, item 34](../plan/progress-log.md)).
- Warm retrieval: 2 to 9 ms.
- Hearing a clip on Gemini's free keys: 2 to 8 s; saying a sentence: 3 to 5 s ([report 42 section 4](42-gemini-speech-on-the-free-keys.md)).
- The streamed turn shows text as it is written, and speech is asked for each sentence as soon as it is queued (`apps/web/src/voice/speak.ts`).
- A failed route costs its own round trip, and a model that fails after writing (gpt-oss's tool call reported at the end of its stream) costs its whole generation before the next route starts (`router.Steady` then retries without streaming).

### 7.2 What the sources say

- OpenAI's seven principles: process tokens faster, generate fewer, use fewer input tokens, make fewer requests, parallelize, make users wait less, and do not default to a model; "cutting 50% of your output tokens may cut ~50% of your latency" while "cutting 50% of your prompt may only result in a 1-5% latency improvement", and streaming "cuts the waiting time to a second or less" ([OpenAI, latency optimization](https://developers.openai.com/api/docs/guides/latency-optimization)).
- Anthropic: choose a smaller model, shorten prompt and output, stream; it calls `max_tokens` "a blunt technique" ([Anthropic, reduce latency](https://platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/reduce-latency)).
- Voice: "aiming for 800ms median voice-to-voice latency (eventually)" and "1,500ms in initial proof of concept", with a budget of 400 ms for turn detection and transcription, 500 ms for the model and 200 ms for speech, and "any conversation turn with a tool call doubles the LLM latency" ([Kwindla Hultman Kramer, Pipecat](https://gist.github.com/kwindla/f755284ef2b14730e1075c2ac803edcf)); LiveKit says under one second end to end feels natural and starts the model speculatively before the end of the turn is confirmed ([LiveKit pipelines](https://docs.livekit.io/agents/models/pipelines/), [LiveKit audio](https://docs.livekit.io/agents/multimodality/audio/)).
- Speeds: Groq lists 450 tokens a second for qwen3.8-27b and 500 for gpt-oss-120b ([Groq models](https://console.groq.com/docs/models)); Artificial Analysis measured 3.5 Flash-Lite's reasoning variant at 441.5 tokens a second with 6.40 s to the first token, thinking included ([Artificial Analysis](https://artificialanalysis.ai/models/gemini-3-5-flash-lite)).
- Parallel and speculative work: parallel function calls gave "latency speedup of up to 3.7x" over ReAct ([LLMCompiler, arXiv 2312.04511](https://arxiv.org/abs/2312.04511)); predicting the next action gave "up to 20% latency reductions" ([Speculative Actions, arXiv 2510.04371](https://arxiv.org/abs/2510.04371)).
- Routing by difficulty: FrugalGPT matched the best single model "with up to 98% cost reduction" ([arXiv 2305.05176](https://arxiv.org/abs/2305.05176)); RouteLLM cut costs "by over 2 times in certain cases" ([arXiv 2406.18665](https://arxiv.org/abs/2406.18665)).
- Limits before sending: OpenAI's cookbook says a high `max_tokens` can make "your usage ... overestimated" and that "unsuccessful requests contribute to your per-minute limit, so continuously resending a request won't work" ([OpenAI cookbook, rate limits](https://developers.openai.com/cookbook/examples/how_to_handle_rate_limits)); Groq sends `x-ratelimit-remaining-tokens` and `x-ratelimit-reset-tokens` (tokens a minute) on every answer and `retry-after` with a 429 ([Groq rate limits](https://console.groq.com/docs/rate-limits)).
  Whether Groq counts `max_completion_tokens` against the minute is not on its pages; one developer's report says lowering it from 8,000 to 3,000 ended the same 413 ([GitHub PR](https://github.com/mayankdusad87-ai/realestate-agent/pull/11)), not verified by Groq.
- Per-user background work on DBOS: a partitioned queue with `partition_concurrency`, a `Debouncer` that "delays workflow execution until some time has passed since the workflow has last been called" and uses the last inputs, and priorities from 1 (highest) up; `deduplication_id` "is not supported on partitioned queues" ([DBOS queues](https://docs.dbos.dev/python/tutorials/queue-tutorial), [DBOS contexts](https://docs.dbos.dev/python/reference/contexts)).

### 7.3 What follows here (my reading)

- On the free route, latency and capacity are the same problem: a turn is slow when its first routes fail, and they fail because the request does not fit the minute.
  So the first latency work is to stop sending requests that cannot fit (I2) and to make the request smaller (I3, I4).
- Output length is the next lever: no call names a maximum (I7), and gpt-oss reasons at medium by default on Groq ([report 30 section 5.1](30-prompt-and-context-engineering.md)).
- Voice-to-voice on the free keys is several seconds, far from the 800 ms the voice sources aim for; the parts Sakha controls are hearing (a hedged second listener, I19) and starting the turn's reads while the person is still speaking (I20).

## 8. Issue list

"Model-free" means the change alters no prompt and no route a model sees, and its tests can be written without a model; "trial" means ADR 0027 requires the suite named before it is pushed ([ADR 0027](../adr/0027-eval-program-as-release-gate.md)).

| # | Where | What goes wrong | Evidence | Fix | Gate |
|---|---|---|---|---|---|
| I1 | `llm/keys.out_of_capacity`, `chat._turn` | A group of failures with a 413 in it, or with only fumbled calls and refused keys, is not "capacity", so the turn raises instead of holding the message and answering it late | Days 2, 10 and 14 of Maya's run ended in exceptions | Count 413 (the request too large for that endpoint now) and "every leaf fumbled or refused" as capacity, so the turn is held with `retry`; a test per case | Model-free |
| I2 | `llm/router.Router.model`, `llm/keys.RotatingModel`, registry `Limits` | Nothing compares a request with an endpoint's tokens a minute before sending; a request that cannot fit is sent, refused, and costs a round trip | 413 and 429 on Qwen on days 10 and 14; `limits` read only by `ops.py` | A per-endpoint window of tokens sent in the last 60 s (one process serves the founder now), fed by the ledger's counts and Groq's `x-ratelimit-remaining-tokens`; an endpoint whose remaining allowance is below the request's estimate (characters over 3.5, or `tiktoken`) is passed over at once | Model-free in code; a dogfood reading on the app route to confirm |
| I3 | `chat._turn` (tools), `agent/tools.user_tools` | 17 tool definitions are 3,550 tokens, 56 percent of every request, and above Groq's 10 to 15 | Section 2 | First shorten the longest descriptions (`add_item`, `remember_fact`, `add_goal`, `suggest_step`, `ask_user` are 7,609 of the 12,964 characters); then offer the write tools only when the message is not a plain question, keeping the order and bytes of the tools that stay | Trial: trajectories, candor cases first; pinned schema hashes in `test_agent_safety.py` |
| I4 | `chat.history`, `chat._context` | The earlier conversation is counted in messages, not tokens, and is mostly morning plans, evening check-ins and reminders | On day 10, 12 of the 16 messages in the window were plans and check-ins; the block is about 1,000 tokens | A token budget for the block (for example 600), and only the latest plan among ritual and reminder messages; keep the window's step so the start stays stable | Trial: trajectories and the memory reading |
| I5 | `rituals.PLAN_INSTRUCTIONS`, `rituals._morning` | The plan asks for the user's language and holds none of their words | 16 of 31 model plans in a language Maya never used | Merge `try/plan-language` once read on the app route (Q14); and a code check after the model: a reason whose script differs from the named language, or that has none of the named language's marker words, is dropped and the plan line keeps its title | Trial for the prompt; the check is model-free, with this run's 31 reasons as its test cases |
| I6 | `evals/.../dogfood/run.py`, the Day 25 progress-log line | The run's report counts only logged questions and only German reasons, and scores held turns as memory failures | "5 of 8" and "3 of the 31 ... in German" against 5 of 11 and 16 of 31 (section 1) | Report every probe with its outcome (answered, held, raised), the language of every plan reason by marker, and the full error body with the 413's "Requested" figure; correct the log line | Model-free |
| I7 | `llm/runtime.LlmRuntime.run`, `router.provider_builder` | No call names a maximum output, so a reply has no ceiling and Groq may count a large default against the minute (not verified) | No `max_tokens` anywhere in `pa_sakha_core` | A per-tier output cap in the registry (`max_output_tokens`), sent as `max_tokens`; chat's sized from the longest reply in the suites | Trial: trajectories (a cut reply fails validation) |
| I8 | `models.free.toml` `paid_flash_lite`, settings | A blocked paid key stays in every chain: one 403, then a day of "every key is resting" | Day 2's 403, days 10 and 14's 429 | The founder fixes the key's Google project or unsets it; the hourly health check already sees 403s and can alert on a key at 100 percent refusals | Founder; model-free |
| I9 | `chat._turn` output mode on Groq gpt-oss | The forced tool call fails whenever gpt-oss answers in text | 4 of 4 with tools present on 2026-10-03; each of the three turns that raised in Maya's run | Try, on a branch: one retry on the same endpoint for `tool_use_failed`, as Groq advises; or `output_type=[ChatReply, str]` for this endpoint with the text taken as the reply and the crisis flag set by the rules alone; the second weakens the model's crisis layer and needs the crisis suite | Trial: trajectories and crisis |
| I10 | `memory/areas.label_areas` (decider tier), `api/workflows.extract_dump` | Background filing after every capture spends the same Groq Qwen minute as the person's next turn | Decider chain is `qwen` first in the app | Background calls wait while the person had a turn in the last minute (the window of I2 knows), or the decider's background calls start on `gpt_oss_20b`, which has its own bucket | Model-free for the wait; a trial on the areas suite for a change of route |
| I11 | `models.free.toml` `[budgets]` | The daily token caps were set for turns of about 3,750 tokens; a two-request turn is about 13,000 | Section 2 | Count cached tokens apart (they cost Groq nothing against its limits), and set the caps from the dogfood's measured tokens per turn and per capture; a founder's number | Founder; model-free |
| I12 | `memory/retrieve.retrieve` (called from `chat._turn`) | The query is the current message alone, so a follow-up ("and when is it due?") names nothing | Code | Add the person's previous message's tokens at half weight, and the entities the last reply cited | Model-free code; the cross-script retrieval benchmark and trajectories |
| I13 | `memory/retrieve.retrieve` scoring | A plain IDF sum: no length normalisation, no saturation, and the entity and lexical scores are added on different scales | Code | BM25 over the same postings (the segment carries token counts and lengths), and fuse lexical, entity and later vector ranks by RRF | Model-free; membench retrieval recall, then a memory reading |
| I14 | ADR 0026 step two, not built | No semantic match: a question worded differently from the fact finds nothing unless the model searches again | "Where do I work now?" missed on both branches ([progress log, Day 24, item 2](../plan/progress-log.md)) | A local multilingual-e5-small (or a measured alternative) in the API process; sealed int8 vectors in the segment, built on the memory queue; query embedding inside the 150 ms budget; memory measured first | Model-free inference; membench Nepali track and the latency suite, against the light-weight bar |
| I15 | `memory/retrieve.retrieve`, `chat._turn` | Retrieval reads no time from the question ("now", "before", "last month", Bikram Sambat dates) | 3 of 8 misses in the year's reading were temporal | A code parser for time words in the three ways of writing that sets valid-at and day filters on facts and points to `past_days` for episodes | Trial: the memory reading (membench) |
| I16 | `consolidate.consolidate` | The night pass writes nothing: no duplicates merged, no stale value retired, no expanded keys | Code; Q11 waits | A sleep-time pass per person on the memory queue at night, paced to Groq's idle minutes: duplicates and divergences proposed for the person's yes (Q11), and a few search words per fact sealed into the segment, which only widens what retrieval can match | A suite of duplicates and divergences first, then a trial |
| I17 | Route order of `fast` in `models.free.toml` | Qwen, first for chat, caches nothing on Groq; gpt-oss caches and its cached tokens do not count against the minute | Section 4.2 | Once I9 holds, read gpt-oss first for chat on the app route, with the cached share reported (Q9) | Trial: trajectories, dogfood |
| I18 | Eval routes against the app route | The suites gate on the eval route (Gemini first), which never meets the app route's limits: the plans trial found no other language there | Q14's reading | Run each gating suite's smallest slice on the app route as well, nightly, so a route-only fault is seen before daily use finds it | Model-backed eval, no product change |
| I19 | `speech.py` hearing | A clip waits on Gemini for up to its 12 s budget before Whisper is asked | 2 to 8 s measured (report 42) | Ask Whisper as well when Gemini has not answered in about 2.5 s, and take the first answer that comes; Gemini's answer wins when both come | Speech sheet and the hearing trial |
| I20 | `chat._turn` order of reads | The turn's reads start only when the words arrive; on voice they could start while the person speaks | Code | When the voice route opens a clip, load core.md, items, outline and history into the user's cache, so the turn after hearing reads them warm | Model-free; latency suite |

## 9. Recommended order of work

Small steps; each ends with its gate passing.

1. I1: hold a turn whose routes failed with a 413 or with fumbles and refusals only (model-free, one test per case).
2. I6: make the dogfood report whole and correct the Day 25 log line (model-free).
3. A context budget test, model-free: the fixed part of a chat request (instructions, tools, reply schema) counted with `tiktoken` and held under a number, so a new tool or rule shows its cost in review.
4. I2: the pre-send token window and Groq's remaining-tokens header (model-free), then one dogfood reading on the app route.
5. I8 and I11: the founder's two settings (the blocked key, the daily caps).
6. I5: the plan reasons' language check in code (model-free), then the held branch read on the app route.
7. I10: background filing waits for a quiet minute (model-free).
8. I4: the earlier conversation by tokens and without old ritual messages (trial).
9. I3: shorter tool descriptions, then fewer tools on question turns (trial).
10. I7: output caps per tier (trial).
11. I9, then I17: gpt-oss's output, then whether it leads the chat chain (trials).
12. I12 and I13: query from the last two messages, BM25 and fusion (model-free, benchmark first).
13. I15: time words in questions (trial on the memory reading).
14. I14: a local embedding model, measured for memory and latency before it is chosen (benchmark first).
15. I16: the night pass, with its suite written before its trial.
16. I18 to I20 alongside, when a night or a branch is free.

## 10. For the founder

- The paid Gemini key in `PA_SAKHA_GEMINI_PAID_API_KEYS` is blocked by Google and costs every chat turn a dead route; fix its project or remove it (I8).
- The daily token caps for the free plan stop chat after about 23 tool-using turns at today's sizes (I11).
- On the app route chat has only Groq's two models; Gemini's free keys serve chat only in evals, because A-92 names hearing, speaking, dumps and chat captures, not chat turns.
  Adding chat turns to A-92 would multiply chat's capacity, and would send every prompt (the page about the person, their items, the conversation) to a provider that trains on it; that is a decision, not a fix, and this report does not recommend it either way.

## 11. Not verified

- Whether Groq counts `max_completion_tokens`, or a default when none is sent, against the tokens a minute; its pages do not say.
- Which part of the day 10 and day 14 requests crossed 8,000 tokens on Qwen's count: the saved error bodies are cut before the "Requested" figure.
- The causes of the 9 plan fallbacks: the log keeps only the exception's type.
- o200k against Qwen's tokenizer on the same text.
- Whether Groq's rate-limit table is the free plan's or the Developer plan's: the page calls it the Developer plan's base limits, while the models page gives the Developer plan 250,000 tokens a minute.
- Why the free 3.5 Flash-Lite keys read from cache while the pricing page says caching is not available on the free tier.
- Whether the day 8 plan's ref in its reason escaped `refs.unshown` or was written in a form it does not catch.
- The memory and query latency of multilingual-e5-small in the API process; BGE-M3's parameter count.
- OpenAI's memory help pages (403 to the fetch tool); what is said of them comes from search snippets.
- Every vendor's own benchmark table in section 5 (Mastra, Emergence, Supermemory), which the vendors ran themselves.
