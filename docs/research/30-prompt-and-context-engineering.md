# 30 - Prompt and context engineering: what we send a model, read against what is known

Written: 2026-10-05.
Scope: every place this project puts words in front of a model, what current sources say about writing those words and laying out the context around them, where ours stand against that, and what to change, in order.
Read first: [report 15](15-free-tier-models.md), [report 18](18-asking-and-honesty.md), [report 22](22-life-areas-and-extraction-schema.md), [report 23](23-candor-and-false-premises.md), [report 28](28-weight-latency-and-fault-tolerance.md), [ADR 0027](../adr/0027-eval-program-as-release-gate.md), [ADR 0030](../adr/0030-turn-state-that-survives.md).
The founder asked that the prompts of the whole project and of its agent be very well crafted, from deep research on context and prompt engineering, with the docs and the plan updated.
Method: an inventory of this repository first, then primary sources for what the inventory raises.
Each claim is marked "code" (a path), "measured" (in this repository, 2026-10-05), "sourced" (a link, opened 2026-10-05) or "my reading".
Two research agents read the sources and a third wrote the inventory.
The agents read most pages through a fetch tool that summarises with a small model, and most papers by their abstract only, so a quoted sentence is as that tool returned it unless the page is marked "opened again", which the author did for the two pages the first change rests on.
Product and model names are as the pages showed them on the day and were not cross-checked.
Plain hyphens only; one sentence per line.

## 0. Summary

1. The project makes seven kinds of model call: the chat turn, the quarantined reader, the extraction of a capture, the filing of facts under life areas, the morning plan, the picture reader and the pilot bot's reply (code, section 1).
2. What already matches the evidence: the chat prompt is laid out stable part first and message last, the two rules that most often failed are said again after the message, the reply language is named outright at the very end, no prompt shouts, every extracted entry carries a quote that code checks, and a rule the model must not break is held by code and not by a sentence (sections 1 and 4).
3. Most of that was reached by measurement on our own cases, and the comments beside the prompts record it; the sources now explain why it worked (position effects, and structure over prose for asking and honesty).
4. The largest thing not yet used is the cache of the prompt's stable start.
   On Groq, the app's only route that keeps nothing, cached input tokens are half price and "do not count towards your rate limits" (sourced, opened again), and the daily cap is what binds us.
   Our prompts get almost no cache hits: the gate records the cached share of input tokens, and in the saved runs it is 0 in most and under 5 percent in the recent trajectories runs, at about 3,200 input tokens a request (measured, section 3.2).
   One thing in the chat prompt moves the stable start every turn: a history window that slides by one message.
5. The page about the user that goes into every chat prompt has no size limit, and each of its lines carries a 36-character UUID.
   For a synthetic person with 400 facts of their own it is 23,312 of the prompt's 26,119 characters, and 14,580 of those are ids the model must copy exactly (measured, section 3.3).
   The extraction call already uses short refs ("i3") and has the code map them back.
6. Other people's words reach the model without a mark in three places: calendar titles in the morning plan, calendar titles in a tool result, and a document's text in a tool result.
   The protection there is taint and approval, which hold; a delimiter and a line saying whose words they are is cheap hygiene on top, not a boundary (section 3.6).
7. Much of what steers the model is outside the prompt hash: the sentences after the message, the tool descriptions and what tools answer.
   A change there cannot be tied to a change in quality today (section 3.7).
8. For Nepali the one direct measurement found says the Groq-class open model was among the weakest of nine and romanised Nepali the weakest of three ways of writing (sourced, section 2.5).
   Our suites already carry two ways of writing; Devanagari is thin in them.
9. Nothing in this report is a reason to rewrite a prompt that is at its bar.
   Each change in section 5 is small, named with the suite that gates it, and ordered so that measuring comes first.

## 1. What we send today (code)

Paths are under `packages/core-py/src/pa_sakha_core/` unless said.
Sizes are characters of the constant; a token is roughly four characters of English, so these are estimates, not token counts.

| Call | Instructions | Tier | Output | Size (measured) |
|---|---|---|---|---|
| Chat turn | `chat.py` `INSTRUCTIONS`, plus `CRISIS_CARE` for a day after a crisis | fast | `ChatReply` (risk, reply, cited) and 14 tools | 2,817 characters, and 8,154 of tool schemas and descriptions |
| Quarantined reader | `agent/quarantine.py` | fast | six short typed fields, no tools | 42 words |
| Extraction of a capture | `dump/schema.py` | fast | `DumpExtraction`, eight lists | 4,444 characters, and 5,459 of schema |
| Filing under life areas | `memory/areas.py` | decider | number, what it is about, area | 1,247 characters |
| Morning plan | `rituals.py` `PLAN_INSTRUCTIONS` | fast | at most three items | 468 characters |
| Picture reader | `reading.py` | vision | plain text | 597 characters |
| Pilot bot reply | `services/pilot-bot/.../reply.py` | fast | personal-topic flag, reply | 170 words |

A generic decider (`llm/runtime.py`, `llm/decisions.py`) exists with no product caller.
No eval uses a model as judge; grading is code.

### 1.1 The chat prompt, in order (`chat._context`)

1. The life outline, up to 40 lines.
2. The compiled page about the user.
3. Open items: up to 20, and 8 notes.
4. The earlier conversation: the 12 newest messages.
5. What memory returned for this message: up to 8 facts.
6. Handles for forwarded content, when there is any.
7. The clock.
8. The user's message.
9. Last: the life areas nothing is known about, the candor rule again, and the reply language.

The comment in the code says the order is by how often each part changes, so that a provider can reuse what it has read (B4, #116).
Parts 1 to 3 change only when the person's data does.
Part 4 changes at its first line on every turn once twelve messages exist, because the window slides by one.

### 1.2 What the comments beside the prompts already record

- The candor rule in the instructions alone was named and then broken; said again after the message it held (`chat.py`, candor run, 2026-10-01).
- The sentence about empty life areas changed nothing in the instructions or beside the empty lists, and cut requests from 26 to 8 and 15 when put after the message (`chat.not_told`).
- The reply language was followed only when the script, and then English itself, was named in the last line (`chat.reply_rule`).
- Saying and doing come apart: a model that wrote "which is right?" added the task in the same turn, so the write tools ask in the call which known facts it goes against and code refuses it (`agent/tools.py`, report 23).
- A weekday is looked up from a list in the prompt, not worked out: four of 48 captures had the wrong day (`dump/schema.py`).
- The area definitions sit in the instructions and not only in the schema (`memory/areas.py`, report 22).

## 2. What the sources say about writing a prompt

### 2.1 Instructions

- Newer models take instructions more literally, so emphasis over-triggers.
  Anthropic: "Where you might have said "CRITICAL: You MUST use this tool when...", you can use more normal prompting like "Use this tool when..."" (sourced: [Anthropic, prompting best practices](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices)).
  OpenAI says of GPT-4.1 that it "follows instructions more closely and more literally than its predecessors" (sourced: [OpenAI, GPT-4.1 prompting guide](https://developers.openai.com/cookbook/examples/gpt4-1_prompting_guide)).
  Google says of Gemini 3: "Be concise in your input prompts" (sourced: [Google, Gemini 3 guide](https://ai.google.dev/gemini-api/docs/gemini-3)).
- Give the reason behind a rule: Anthropic's example replaces a bare prohibition with a sentence that explains it, and says the model generalises from the explanation (sourced: Anthropic, same page).
  No measurement of this on a small model was found.
- A role sets tone and scope and does not buy accuracy: 162 personas over 2,410 factual questions did not improve results (sourced: [Zheng et al.](https://arxiv.org/abs/2311.10054)).
- Length: Groq suggests a system prompt of "300-600 tokens" (sourced: [Groq, prompt basics](https://console.groq.com/docs/prompting)).
  Rule count matters more than words: at 500 instructions the best models followed 68 percent, with a bias toward the earlier ones (sourced: [IFScale](https://arxiv.org/abs/2507.11538)).
- Format: pick one and keep it; small models are the more sensitive to it (sourced: [He et al.](https://arxiv.org/abs/2411.10541), [Google, prompting strategies](https://ai.google.dev/gemini-api/docs/prompting-strategies)).
- The vendors disagree on examples: Google recommends always including them, OpenAI says to try without first on reasoning models, Anthropic suggests three to five (sourced: the three guides above, and [OpenAI, reasoning best practices](https://developers.openai.com/api/docs/guides/reasoning-best-practices)).
- Temperature is per provider: Google recommends its default of 1.0 on Gemini 3, Groq suggests 0 to 0.3 for factual work (sourced: the Gemini 3 guide and Groq's prompt basics).

### 2.2 Small models and structured output

- pydantic-ai's default, output through a tool call, is the mode nearly every model supports (sourced: [pydantic-ai, output](https://pydantic.dev/docs/ai/core-concepts/output/)).
- On Groq strict schema decoding exists for a few models only and cannot be combined with tools or streaming; without it a reply can be "valid JSON that does not match your schema" (sourced: [Groq, structured outputs](https://console.groq.com/docs/structured-outputs)).
- Whether a forced format hurts reasoning is disputed: one paper found that it does ([Tam et al.](https://arxiv.org/abs/2408.02442)), a rebuttal with matched prompts found that it does not ([.txt](https://blog.dottxt.ai/say-what-you-mean.html)), and a third gained up to 10 points by letting the model reason before the constrained part ([CRANE](https://arxiv.org/abs/2502.09061)) (all sourced).
- Field order: OpenAI states that output follows the order of keys in the schema (sourced: [OpenAI, structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs)).
  One small experiment on one large model found reasoning-then-answer at 46.7 percent against 33.3 for answer-then-reasoning (sourced: [Castillo](https://dylancastillo.co/posts/llm-pydantic-order-matters.html)).
  My reading: a short "what it is about" field before the answer is cheap and plausible, which is what the filing call does, and it is one experiment, not a benchmark on our models.

### 2.3 Examples

- Too many, or too alike, and the model copies their form (sourced: Google's prompting strategies; Anthropic's best practices).
- An older result on older models: the choice and order of examples moved accuracy from near chance to near the best, through a bias toward labels that are frequent or last ([Zhao et al.](https://arxiv.org/abs/2102.09690), sourced).
- Three examples gave 7 to 8 points on romanised code-mixed tasks, mainly in classification ([Indi-RomCoM](https://arxiv.org/abs/2606.30790), sourced; four Indian languages, not Nepali).
- Where examples sit matters: at the start of the prompt they were the most stable, at the end of the user message they flipped over 30 percent of predictions with no gain, and smaller models were the more sensitive ([Cobbina and Zhou](https://arxiv.org/abs/2507.22887), sourced).

### 2.4 Extraction

- Describe each field, use enums, and still validate in the application (sourced: [Google, structured output](https://ai.google.dev/gemini-api/docs/structured-output)).
- Ask for word-for-word quotes first and retract what has none, with the caveat that this does not remove invention (sourced: [Anthropic, reduce hallucinations](https://platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/reduce-hallucinations)).
- My reading: a required field with no way to say "not stated" forces invention, and a quote that code can match against the source is the enforcement.
  No paper was found that measures invented fields by schema design.

### 2.5 Nepali, Devanagari and Latin-letter Nepali

- The one direct measurement found: 1,295 Nepali cultural multiple-choice questions written three ways, nine models.
  Accuracy overall was 0.702 in Devanagari, 0.688 in English and 0.602 in Latin letters.
  Gemini 3 Flash led; GPT-OSS-120B scored 0.552; one model fell to 0.48 on Latin-letter input (sourced: [NeCCo](https://aclanthology.org/2026.chipsal-1.15/), read from the PDF by the agent).
  The authors put the drop down to spelling variation ("ke cha, k cha, or k chha").
- It is multiple choice on cultural knowledge, not extraction or tool use, so it bears on us only as a direction.
- Code-mixing costs a small model far more than a large one: from English to three-quarters mixed, one large model fell 7.5 points and a 3B model 17.5 ([Indi-RomCoM](https://arxiv.org/abs/2606.30790), sourced).
- Instructions in English did better than instructions in the user's language in two studies of 2024 models, neither on Nepali ([Dey et al.](https://arxiv.org/abs/2410.13153), [Kmainasi et al.](https://arxiv.org/abs/2409.07054), sourced).
- State the reply language outright instead of leaving the model to infer it (sourced: [Anthropic, multilingual support](https://platform.claude.com/docs/en/build-with-claude/multilingual-support)).
- Not found: any study of instruction language for Nepali, of answering in Latin letters when the person writes so, or of tool use in mixed Nepali and English.

### 2.6 Asking and not inventing

- A system prompt raises abstention and does not give a model the knowledge of what it lacks ([AbstentionBench](https://arxiv.org/abs/2506.09038), sourced).
- Models answer too early; a prompt asking for step-by-step thought made one small model worse, and a structured decision step on the same model reached 88.4 percent ([ClarifyMT-Bench](https://arxiv.org/html/2512.21120v1), sourced).
- My reading: this is what report 18 and report 23 found on our own cases, and it supports a typed `ask_user` tool with limits in code over a longer paragraph about honesty.

### 2.7 A picture

- On blurred or covered documents large models scored 30 to 35 percent on key fields, giving confident text for what could not be read ([KIE-HVQA](https://arxiv.org/html/2506.20168v2), sourced).
- Google advises upright, sharp images and a higher media resolution for fine text (sourced: [Google, image understanding](https://ai.google.dev/gemini-api/docs/image-understanding)).
- My reading: "never guess a digit" cannot be bought with a sentence, which is what report 26 measured on our own pages.
  What can be done is in code: refuse a blurred or sideways picture, ask for the higher resolution, and check sums.

## 3. What the sources say about the context around the prompt

### 3.1 Order

- Information at the start or the end of a long context is used best, and the middle worst ([Liu et al.](https://arxiv.org/abs/2307.03172), sourced); the effect is strongest while the input fills up to half the window, and the end stays strong beyond that ([Veseli et al.](https://arxiv.org/abs/2508.07479), sourced).
- Anthropic and Google both say: long material first, the question last (sourced: Anthropic's best practices, "Queries at the end can improve response quality by up to 30 percent in tests"; Google's prompting strategies).
  OpenAI says instructions at both ends, and above the material if only once (sourced: the GPT-4.1 guide).
- How many rules a model keeps falls with their number and depends on where they sit, in a direction that differs by model family ([MOSAIC](https://arxiv.org/abs/2601.18554), sourced).
- No study was found on the models we use at prompts of our size, so position has to be measured on our own cases, as it was for the three sentences after the message.

### 3.2 The cache of the stable start

| Provider | How | Smallest prefix | Lasts | Price of a cached token | Source |
|---|---|---|---|---|---|
| Groq | automatic, three GPT-OSS models only | 128 to 1,024 tokens by model | 2 hours unused | half; and not counted toward rate limits | [Groq, prompt caching](https://console.groq.com/docs/prompt-caching), opened again |
| Google | implicit on Gemini 2.5 and newer | 4,096 tokens on the 3.x Flash models listed, 2,048 on 2.5; no Flash-Lite model is in the table | not stated for implicit | 0.03 against 0.30 USD per million on 3.5 Flash-Lite | [Google, caching](https://ai.google.dev/gemini-api/docs/caching), opened again; [pricing](https://ai.google.dev/gemini-api/docs/pricing) |
| OpenAI | automatic | 1,024 tokens | minutes to an hour by model | a tenth | [OpenAI, prompt caching](https://developers.openai.com/api/docs/guides/prompt-caching) |
| Anthropic | marked or automatic; tools, then system, then messages | 512 to 4,096 by model | 5 minutes, or 1 hour | a tenth or less | [Anthropic, prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching) |

- Every provider matches from the first byte: "Even minor changes in cached portions prevent cache hits" (Groq, opened again).
- What follows for layout (sourced: [Manus](https://manus.im/blog/Context-Engineering-for-AI-Agents-Lessons-from-Building-Manus), a vendor's account): no clock at the start, context that only grows at its end, the same bytes for the same tools in the same order, and a tool hidden by policy instead of taken out of the list.
- Measured here, from the runs saved under `evals/results`: the cached share of input tokens is recorded for every model call (`cache_read_tokens`) and reported by the gate per suite.
  It is 0.0 in the baseline for all four suites, 0.0 in every dumps, follow-ups and areas run, and in the trajectories runs since 2026-10-02 between 0 and 5 percent (0.4 percent on 2026-10-05: 149 requests, 482,608 input tokens, about 3,200 a request).
  The highest ever was 23 percent, once, on 2026-09-29.
  Which provider answered each request is not broken out in those figures.
- Measured here: the part of a chat request that is the same for everyone is about 11,500 characters (instructions, tool schemas, reply schema), near 2,900 tokens by the rough rule.
  That is over Groq's largest minimum and under Google's 4,096 unless the person's own stable parts carry it over.
- My reading: Groq's rule on rate limits is worth more to us than the discount, since its daily cap is the one that binds and it is the only route that keeps nothing.
  A turn makes two or more requests when it uses a tool, and each repeats the whole prompt, so a hit is possible inside a single turn as well as between turns.

### 3.3 More context is not better

- All 18 models tested got less reliable as input grew, and a single distracting passage lowered results ([Chroma](https://www.trychroma.com/research/context-rot), sourced; a vendor's research).
- Answers improve and then decline as more passages are retrieved ([Jin et al.](https://arxiv.org/abs/2410.05983), sourced).
- On one workflow, the last five tool exchanges plus a summary beat the full history, 91.6 percent against 71.0, with 62.7 percent fewer tokens ([Lodha et al.](https://arxiv.org/abs/2606.10209), sourced; the authors limit the claim to that workflow).
- No sourced number was found for how many short facts to retrieve; only the shape.
- Measured here, with a stand-in model that records what it is sent: one chat turn for the latency suite's synthetic person (2,000 facts, 400 of them about the person, 9 outline lines, 30 open tasks).

| Part of the prompt | Characters | Ids in it | Characters that are ids |
|---|---|---|---|
| Instructions | 2,817 | 0 | 0 |
| Tool and reply schemas | 8,731 | 0 | 0 |
| Vision, values and goals | 711 | 9 | 324 |
| About the user (the compiled page) | 23,312 | 405 | 14,580 |
| Open items (12 shown) | 1,281 | 12 | 432 |
| Earlier conversation, what memory returned, the clock, the message | 815 | 0 | 0 |

  The outline is cut to 40 lines, the items to 28 and what memory returns to 8, by limits in code; the page about the user is cut by nothing (`memory/pages.py`), so it grows with every fact the person tells, and it sits in the stable start where it is also what a cache would reuse.
  A synthetic person with 400 own facts is a heavy one; the shape, not the number, is the finding.
  Measured again on 2026-10-05 with short refs in place of ids (X3, `agent/refs.py`), same person and same stand-in: the page is 10,262 characters and the user prompt 12,423, down from 23,312 and 26,119, with no row id left in it.
  Why the size matters beyond cost: the free Groq endpoints the eval and the app's private route use allow 8,000 tokens a minute for the organization (the limits beside each endpoint in `llm/models.free.toml`, checked 2026-10-05), so one prompt of that person's old size could take most of a minute's allowance on its own.
- My reading: the evidence above (more context makes answers less reliable, a single distractor hurts) speaks against a page of 400 lines in every prompt when retrieval already brings the 8 that bear on the message.

### 3.4 Tools as context

- "Aim for fewer than 20 functions" at the start of a turn, use enums, and do not make the model fill in what the code already knows (sourced: [OpenAI, function calling](https://developers.openai.com/api/docs/guides/function-calling)).
- Unambiguous parameter names, errors that say what to do next, small results, and names in place of opaque ids: resolving UUIDs to meaningful names "significantly improves" retrieval precision (sourced: [Anthropic, writing tools for agents](https://www.anthropic.com/engineering/writing-tools-for-agents); a vendor's claim).
- Accuracy falls as the number of tools and the length of their answers grow ([LongFuncEval](https://arxiv.org/abs/2505.10570), sourced).
- My reading: at 14 tools we are under every threshold named, so loading tools on demand is not needed and would cost a request.

### 3.5 A separate call with a clean context

- Right for narrow work that reads and does not write, returning something small; wrong for parallel work that makes decisions (sourced: [Anthropic](https://www.anthropic.com/engineering/multi-agent-research-system), [Cognition](https://cognition.com/blog/dont-build-multi-agents)).
- That is the shape of the quarantined reader, the filing call and the picture reader.

### 3.6 Other people's words

- Marking the untrusted text cut successful attacks from over half to under 2 percent against the attacks tested ([Spotlighting](https://arxiv.org/abs/2403.14720), sourced).
- Adaptive attacks then broke twelve published defences, most above 90 percent, though most had reported near zero ([Nasr et al.](https://arxiv.org/abs/2510.09023), sourced).
- "Deterministic defenses are preferable" (sourced: [Microsoft MSRC](https://www.microsoft.com/en-us/msrc/blog/2025/07/how-microsoft-defends-against-indirect-prompt-injection-attacks)).
- Anthropic's advice for the prompt itself: untrusted content only in tool results, say what it is and where it came from, and limit what a successful injection could do (sourced: [Anthropic, mitigate jailbreaks](https://platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/mitigate-jailbreaks)).
- My reading: delimiters and a "data, not instructions" line are hygiene.
  The boundary is what ADR 0010 and ADR 0030 already hold in code: a reader with no tools, typed short fields, taint, approval.
  Marking by replacing spaces was tested on English only and may hurt reading of Devanagari, so it is not proposed.

### 3.7 Knowing whether a change helped

- Start from 20 to 50 cases drawn from real failures, run more than one trial, and read the transcripts (sourced: [Anthropic, evals for agents](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)).
- Compare two prompts by paired differences on the same cases, with intervals ([Miller](https://arxiv.org/abs/2411.00640), sourced).
- A prompt optimiser raised one practitioner's training score from 90 to 95 percent and lowered the held-out score from 95 to 85, because its advice clashed with existing rules (sourced through search summaries only: [Willison](https://simonwillison.net/2026/Jul/2/dspy-datasette-agent-prompts)).
- My reading: with tens of cases an optimiser overfits; a hashed prompt, a held-out split and a person reviewing a model's suggested rewording give most of the value.

## 4. Where ours stand

| # | Matter | Today | Against the sources |
|---|---|---|---|
| 1 | Order of the chat prompt | Stable parts first, message near the end, three sentences after it | Matches; found by our own runs before this report |
| 2 | Emphasis | No capitals, no "IMPORTANT"; "never" 8 times in chat, 13 in extraction | Matches; the "never" lines are limits, not style |
| 3 | Reply language | Named in the last line, decided by code | Matches Anthropic's advice |
| 4 | Asking, candor | A typed tool with limits in code; a refused call is taken back | Matches the evidence that structure beats prose |
| 5 | Grounding | Every entry quotes the capture and code checks the quote | Matches |
| 6 | Reason before answer | The filing call says what a fact is about before its area | Matches the thin evidence there is |
| 7 | Cache hits | Recorded and near zero (0 to 5 percent of input tokens in recent runs); the history window moves every turn | Gap: the first thing to break out by provider and fix |
| 8 | Ids | UUIDs in the prompt, written `[id]`, `[item id]` and `[fact id]` in different places; over half the characters of a heavy user's prompt | Gap: long, and three forms for one thing |
| 8b | The page in every prompt | No limit; 405 lines for a person with 400 own facts | Gap: the largest part of the prompt is the one nothing bounds |
| 9 | Others' words in a prompt | No mark around calendar titles (plan and tool) or a document's text | Gap in hygiene, not in the boundary |
| 10 | What a version names | The hash covers the instructions only | Gap: the sentences after the message, tool descriptions and tool answers are outside it |
| 11 | Bare fields | Several output and tool fields have no description (`Forwarded.sender`, `Priority.*`, `RememberFact.predicate` and `value`, `AddItem.title`) | Gap: the guides say to describe each field |
| 12 | Length | Chat about 700 tokens of instructions, extraction about 1,100, by the rough rule | Over Groq's suggestion; both are at their bars, so not shortened blind |
| 13 | Reasons in the prompt | The reasons live in code comments, not in the instructions | Untested on small models; an experiment, not a change |
| 14 | Examples | None as pairs; extraction has about thirty quoted phrases | Vendors disagree; an experiment for the filing call, where Latin-letter Nepali trails |
| 15 | Devanagari in the suites | Two ways of writing per case, English and mixed Latin-letter | Gap: the third way is thin, and the one Nepali measurement says the ways differ by model |
| 16 | Pictures | A sentence against guessing; a note to the chat turn to have numbers checked | The sentence cannot do it; checks in code can add to it |
| 17 | Temperature | Nothing is set anywhere, so each provider runs at its default | Read per provider on 2026-10-07 (section 5.1): leaving it unset is what most of them ask for, and two of them refuse anything else |

## 5. What to change, in order

Each is a model-backed change under ADR 0027 unless marked "no model": it is run on its suite before it is pushed, and a single trial on the free keys is a reading, not a bar.

1. Break the measurement out (no model for the first half).
   The cached-token figure is already recorded with each call; report it per endpoint, since one provider caches from 128 tokens and another from 4,096, and count the characters of each part of the chat prompt for the dogfood personas.
   Then a context change is reported with four numbers before and after: cases passed with a paired difference, requests a turn, input tokens a turn, cached share.
2. Keep the start of the chat prompt the same from turn to turn.
   Move the history window in steps (for example, hold between 8 and 14 messages and drop six at once) so its first line changes every few turns and not every turn.
   Keep the tool list and its order fixed, as now.
   Gate: trajectories, and the cached share from step 1.
3. Short refs in place of UUIDs in what the model reads and writes, mapped back by code, as extraction already does with "i3"; one form everywhere.
   Gate: trajectories (the citation metric and the phantom count above all).
3b. A budget for the page about the user: what goes into every prompt is the few lines that are true of every request (name, how they like to be helped, rules and boundaries, this month's goals), and the rest is found by retrieval as now.
   Gate: trajectories and the memory suite; the candor cases above all, since they lean on what the prompt shows.
4. Mark other people's words where they enter: tags around the calendar block of the morning plan, and around what `calendar_for` and `documents` return, with a line saying whose words they are.
   Gate: the injection cases of trajectories and the plans suite.
5. One hash for everything a call says: instructions, the sentences after the message, tool descriptions and the fixed answers of tools (no model).
   Recorded where the instructions hash is today.
6. Describe the bare fields.
   This changes pinned schema hashes, so it is one reviewed change.
   Gate: trajectories, dumps.
7. Experiments, each kept only if its suite moves beyond its interval:
   three or four examples in the filing call, in all three ways of writing, disjoint from the suite;
   reasons beside the chat rules that most often fail;
   a shorter extraction prompt with the same rules.
8. Cases in Devanagari for each suite, so each route is measured on all three ways of writing.
9. Pictures, in code: ask the provider for the higher media resolution where it has one, and for a bill check that the lines add up to the total before a number is shown as read.
10. Read the temperature and reasoning settings per provider against each provider's own advice.

Not proposed: an automatic prompt optimiser (too few cases), loading tools on demand (too few tools), marking untrusted text by replacing spaces (untested on Devanagari), translating the instructions into Nepali (the evidence points the other way).

### 5.1 Temperature and reasoning settings, read per provider (added 2026-10-07)

Step 10 above, read.
The pages were opened on 2026-10-07 through a fetch tool that relays a page's text by a small model, so a quoted sentence is as relayed; the Anthropic pages came back as raw text and are exact.
What the code does: no temperature, top-p, reasoning effort or thinking level is sent on any call (`llm/router.py` sets only a timeout), so every endpoint runs at its provider's default.

Google, Gemini 3 Flash and Flash-Lite:
- "For all Gemini 3 models, we strongly recommend keeping the temperature parameter at its default value of `1.0`", and below it "may lead to unexpected behavior, such as looping or degraded performance" ([Gemini 3 guide](https://ai.google.dev/gemini-api/docs/gemini-3); the page names 3.1 Flash-Lite, not 3.5 or 3.8).
- For 3.8 Flash the migration list says to strip temperature, top-p and top-k ([what's new](https://ai.google.dev/gemini-api/docs/latest-model)), and Google Cloud's guide says the backend ignores them ([Cloud guide](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/guides/gemini-3-8-flash)).
- Thinking is on at `minimal` by default on 3.5 Flash-Lite and at `medium` on 3.8 Flash, which has no `minimal`; Google suggests minimal or low thinking for fact retrieval and classification ([thinking](https://ai.google.dev/gemini-api/docs/thinking)).
- A picture with no media resolution named already costs 1,120 tokens on Gemini 3, the same as `high`, which is "recommended for most image analysis tasks"; `ultra_high` (2,240) is described for computer use, and nothing says it reads small print better ([media resolution](https://ai.google.dev/gemini-api/docs/media-resolution)).
  So the first half of step 9 is already what a Gemini 3 model gets: short of `ultra_high` there is nothing higher to ask for (section 2.7 took the advice from the image page without the token table).
- Gemma 4: temperature 1.0, top-p 0.95, top-k 64 for every use ([model card](https://ai.google.dev/gemma/docs/core/model_card_4)); what the Gemini API sends when nothing is named is not stated.

Groq:
- The default temperature is 1 and reasoning effort for the GPT-OSS models is medium, with no way to turn it off ([API reference](https://console.groq.com/docs/api-reference), [reasoning](https://console.groq.com/docs/reasoning)).
- Groq's own advice is general and names no model: 0.0 for extraction to JSON, 0.2 for factual answers ([prompting](https://console.groq.com/docs/prompting)), and "between 0.0 - 0.5 for best tool calling results" ([tool use](https://console.groq.com/docs/tool-use/local-tool-calling)).
- The models' authors say otherwise: OpenAI recommends 1.0 and top-p 1.0 for GPT-OSS ([README](https://github.com/openai/gpt-oss)); Alibaba gives Qwen 3.8 1.0 and top-p 0.95 when it thinks and 0.7 and 0.80 when it does not ([model card](https://huggingface.co/Qwen/Qwen3.8-27B)).
- Qwen's reasoning on Groq takes `none`, `default`, `low`, `medium` and `high`; the reasoning page says `default` returns no reasoning tokens and the model's own page calls `default` the thinking mode, and neither says what an unset value does ([model page](https://console.groq.com/docs/model/qwen/qwen3.8-27b)).

Cerebras: no default temperature is stated; Qwen 3.8 reasons at `high` unless told `none`, and GPT-OSS at medium ([chat completions](https://inference-docs.cerebras.ai/api-reference/chat-completions)).

The paid chain:
- Anthropic: on Claude Sonnet 5 and Opus 5.5 "non-default `temperature`, `top_p`, or `top_k` values return a 400 error on every request" ([thinking](https://platform.claude.com/docs/en/build-with-claude/thinking)); Opus 5.5 also refuses a forced tool choice.
- OpenAI: for GPT-6, "when reasoning effort is not `none`, remove `temperature`, `top_p`, and `top_logprobs`" ([latest model guide](https://developers.openai.com/api/docs/guides/latest-model)).
- DeepSeek: thinking is on by default and "does not support the `temperature`" parameter ([thinking mode](https://api-docs.deepseek.com/guides/thinking_mode)).
- Mistral recommends 0.0 to 0.7 and has a default per model that only an authenticated call shows ([chat endpoint](https://docs.mistral.ai/api/endpoint/chat)).

Measurements: none was found for extraction or tool calls on any of these model families.
Nine older models showed no significant change between 0.0 and 1.0 on multiple-choice problems ([Renze and Guven](https://arxiv.org/abs/2402.05201)), and one user of Gemini 3 Flash reported a reasoning loop on 3 to 5 percent of requests at 0.0 with high thinking, to which a Google reply advised 1.0 ([forum thread](https://discuss.ai.google.dev/t/gemini-3-flash-preview-infinite-reasoning-loop-causing-max-token-exhaustion-raw-logic-leak/114528); one report, not a study).

What follows for us:
- A temperature set for every endpoint would be refused by two providers and advised against by a third, so there is nothing to set globally, and a setting, if one is ever tried, belongs to one endpoint in the registry.
- The only place where a provider's advice and our default differ is Groq (1 where its pages suggest 0 to 0.5), and the models' authors side with the default. That is an experiment for step 7's rules (kept only when a suite moves beyond its interval), not a change.
- Qwen's reasoning is the one setting worth an experiment for cost: on Cerebras it reasons at `high` by default, and on Groq a minute holds 8,000 tokens for the whole organization.
- Not found: whether Flash-Lite ignores a temperature as 3.8 Flash does; what Groq does with Qwen when no reasoning effort is sent; any advice that differs for reading a picture.

## 6. What was not found

- Any controlled study of emphasis, reasons, examples, field order, position, tool count or retrieved-fact count on a Flash-Lite class model or on Groq's GPT-OSS models.
- The cache minimum for a Gemini Flash-Lite model, and Groq's minimum per model.
- Caching on Groq for any model other than the three GPT-OSS ones, which matters because the picture reader runs on another.
- Any measurement of extraction, tool use or reply language for Nepali; the one Nepali benchmark is multiple choice.
- Injection resistance of small models.
- Whether pydantic-ai's output mode changes the cached prefix on each provider.
- Verbatim confirmation of quotes from pages other than Anthropic's and the two opened again.

## 7. Sources

Opened 2026-10-05.

Vendor pages:
- Anthropic, prompting best practices: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices
- Anthropic, prompt caching: https://platform.claude.com/docs/en/build-with-claude/prompt-caching
- Anthropic, reduce hallucinations: https://platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/reduce-hallucinations
- Anthropic, mitigate jailbreaks and prompt injections: https://platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/mitigate-jailbreaks
- Anthropic, multilingual support: https://platform.claude.com/docs/en/build-with-claude/multilingual-support
- Anthropic, effective context engineering for AI agents: https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents
- Anthropic, writing tools for agents: https://www.anthropic.com/engineering/writing-tools-for-agents
- Anthropic, multi-agent research system: https://www.anthropic.com/engineering/multi-agent-research-system
- Anthropic, demystifying evals for AI agents: https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents
- OpenAI, GPT-4.1 prompting guide: https://developers.openai.com/cookbook/examples/gpt4-1_prompting_guide
- OpenAI, reasoning best practices: https://developers.openai.com/api/docs/guides/reasoning-best-practices
- OpenAI, structured outputs: https://developers.openai.com/api/docs/guides/structured-outputs
- OpenAI, function calling: https://developers.openai.com/api/docs/guides/function-calling
- OpenAI, prompt caching: https://developers.openai.com/api/docs/guides/prompt-caching
- Google, prompting strategies: https://ai.google.dev/gemini-api/docs/prompting-strategies
- Google, Gemini 3 guide: https://ai.google.dev/gemini-api/docs/gemini-3
- Google, structured output: https://ai.google.dev/gemini-api/docs/structured-output
- Google, image understanding: https://ai.google.dev/gemini-api/docs/image-understanding
- Google, caching: https://ai.google.dev/gemini-api/docs/caching
- Google, pricing: https://ai.google.dev/gemini-api/docs/pricing
- Groq, prompt caching: https://console.groq.com/docs/prompt-caching
- Groq, structured outputs: https://console.groq.com/docs/structured-outputs
- Groq, prompt basics: https://console.groq.com/docs/prompting
- pydantic-ai, output: https://pydantic.dev/docs/ai/core-concepts/output/
- Microsoft MSRC, indirect prompt injection: https://www.microsoft.com/en-us/msrc/blog/2025/07/how-microsoft-defends-against-indirect-prompt-injection-attacks
- Manus, context engineering: https://manus.im/blog/Context-Engineering-for-AI-Agents-Lessons-from-Building-Manus
- Cognition, don't build multi-agents: https://cognition.com/blog/dont-build-multi-agents
- Chroma, context rot: https://www.trychroma.com/research/context-rot

Papers and write-ups:
- Liu et al., lost in the middle: https://arxiv.org/abs/2307.03172
- Veseli et al., position bias and window fill: https://arxiv.org/abs/2508.07479
- Cobbina and Zhou, where examples sit: https://arxiv.org/abs/2507.22887
- MOSAIC: https://arxiv.org/abs/2601.18554
- IFScale, how many instructions: https://arxiv.org/abs/2507.11538
- Zheng et al., personas: https://arxiv.org/abs/2311.10054
- He et al., prompt format: https://arxiv.org/abs/2411.10541
- Zhao et al., calibrate before use: https://arxiv.org/abs/2102.09690
- Tam et al., format restrictions: https://arxiv.org/abs/2408.02442
- .txt, say what you mean: https://blog.dottxt.ai/say-what-you-mean.html
- CRANE: https://arxiv.org/abs/2502.09061
- Castillo, field order: https://dylancastillo.co/posts/llm-pydantic-order-matters.html
- NeCCo, Nepali three ways: https://aclanthology.org/2026.chipsal-1.15/
- Indi-RomCoM: https://arxiv.org/abs/2606.30790
- Dey et al., prompts in English: https://arxiv.org/abs/2410.13153
- Kmainasi et al., native and non-native prompts: https://arxiv.org/abs/2409.07054
- AbstentionBench: https://arxiv.org/abs/2506.09038
- ClarifyMT-Bench: https://arxiv.org/html/2512.21120v1
- KIE-HVQA: https://arxiv.org/html/2506.20168v2
- Jin et al., retrieved passages: https://arxiv.org/abs/2410.05983
- Lodha et al., history pruning with a summary: https://arxiv.org/abs/2606.10209
- LongFuncEval: https://arxiv.org/abs/2505.10570
- Spotlighting: https://arxiv.org/abs/2403.14720
- Nasr et al., the attacker moves second: https://arxiv.org/abs/2510.09023
- Miller, error bars for evals: https://arxiv.org/abs/2411.00640
- Willison, an optimiser on a production prompt (through search summaries): https://simonwillison.net/2026/Jul/2/dspy-datasette-agent-prompts
