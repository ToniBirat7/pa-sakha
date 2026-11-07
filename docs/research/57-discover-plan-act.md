# 57. Ask, plan, then act: requirement discovery beside background planning, with progressive disclosure of what Sakha knows

Asked 2026-11-07 by the founder: "Sakha should not commit early and make mistakes or provide wrong decisions", one pipeline "interacting with the user to understand and discover requirements" and another "in the background" planning "from that dump along with past retrievals (progressive disclosure)", with the final update to the person's context only "when the source information is confirmed", "human in the loop, to confirm; give options to choose".
This draft reads the literature and the shipped agents against the repository at 4e275a5 and the founder's live test of the same day (the brain asked "which topic" three times, answered English after a Nepali choice, and stored "User chose home as the topic" as a fact, [progress log](../plan/progress-log.md) lines 37 to 38); every external fact was checked 2026-11-07, "(my reading)" marks an interpretation, "(my design)" a proposal, and "unconfirmed" a claim from a secondary source or one not yet measured.

## 0. Summary

1. The field agrees with the founder: models fabricate missing arguments rather than ask (Noisy-ToolBench), recognise ambiguity when asked to judge it but answer anyway (Knowing but Not Showing), and ask less once retrieved context sits in the prompt, which is exactly the shape of our chat prompt (section 1.1).
2. Every shipped agent that works puts a plan before the person before it acts (Claude Code's plan mode, Devin's interactive planning, Manus's todo.md) and holds high-stakes actions behind a human checkpoint (OpenAI, Google ADK, LangGraph); none runs the interview and the planning as one model call (section 1.2).
3. Our code already has the pieces the design needs: a question is a stored card and the turn ends on it (ADR 0028), the question budget is held by code (`questions.py:117-131`), Sakha's own ideas wait as approval cards (`policy.py:114-115`), a background reader runs ten minutes after the person goes quiet (`workflows.py:938-955`), and the prompt is laid out stable-first for caching (`chat.py:778-792`).
   What is missing is a record between the two: a task context the planner writes and the turn reads, so the turn asks the planner's question instead of its own, never asks it twice, and nothing is promoted into memory until the person confirms it (section 3).
4. Today's three faults have mechanical causes: the re-ask ban only covers a question still waiting (`questions.py:128-129`), the reply language is read from a one-word answer that `language_of` cannot place (`chat.py:863-874`, unconfirmed as the cause), and a card's answer is stored through the same capture path as any sentence (`chat.py:1106-1116`) (section 3.4).
5. Evals first (ADR 0027): three new clarify case kinds and a plan-quality reading against the persona sheets before the code merges (section 5); the recommended build is about 74 hours in nine ordered steps (section 6).

## 1. What the literature and the shipped products do

### 1.1 Clarifying-question policies: when to ask and when to act

- Models under-ask by default: Noisy-ToolBench perturbed tool-use queries with missing information and ambiguous references and found agents "tend to fabricate missing arguments rather than ask" ([Learning to Ask, arXiv 2409.00557](https://arxiv.org/html/2409.00557v3), as surveyed in [AgentAbstain](https://arxiv.org/pdf/2607.10059); checked 2026-11-07).
- The gap is between knowing and doing: models "often identify ambiguity when explicitly asked to judge it" but default to direct answers in ordinary QA, and retrieved context widens the gap, making them "even less likely to ask clarifying questions" ([Su and Cardie, arXiv 2605.25284, 2026-05-24](https://arxiv.org/abs/2605.25284); checked 2026-11-07).
  (my reading) This is our prompt's shape: "What you know" holds eight retrieved facts (`chat.py:1305-1308`) right before the message, so the ask-or-act rule at `chat.py:169-171` competes with a block that tells the model it already knows enough.
- Asking can be principled: SAGE-Agent keeps a belief over candidate tool calls, scores each question by expected value of perfect information, and asks "1.5-2.7x fewer clarification questions" for "7-39% higher coverage" than prompting baselines; a 3B model trained on the same signal went from 36.5% to 65.2% on When2Call ([Suri et al., arXiv 2511.08798, v2 2026-04-10](https://arxiv.org/abs/2511.08798); checked 2026-11-07).
  (my reading) The transferable rule is "ask only the question whose answer would change the plan", which is a planner's judgment, not a chat turn's.
- Knowing when not to act is a separate skill: on 263 paired should-act and should-abstain tasks across 42 sandboxes the best of 17 models reached 59.5% paired accuracy, abstention was "largely independent of general task-solving ability", and agents sometimes took irreversible actions before recognising the trigger ("post-hoc abstention") ([AgentAbstain, arXiv 2607.10059, 2026-07-11](https://arxiv.org/abs/2607.10059); checked 2026-11-07).
- Prompt wording moves the operating point but not the sensitivity: Ambig-DS found that changing the instruction shifts how often an agent asks "but does not produce robust sensitivity to decision-relevant ambiguity" ([arXiv 2605.09698](https://arxiv.org/html/2605.09698v1); checked 2026-11-07).
- Depth makes it worse: ClarifyMT-Bench reports an "under-clarification bias" across ten models "that worsens with dialogue depth" (as cited by AgentAbstain's related work; the benchmark itself not read, unconfirmed).
- Earlier work the field builds on: Ask-before-Plan ([arXiv 2406.12639](https://arxiv.org/abs/2406.12639)), Active Task Disambiguation with Bayesian experimental design ([arXiv 2502.04485](https://arxiv.org/pdf/2502.04485)) and CaRT on knowing when enough is known ([arXiv 2510.08517](https://arxiv.org/pdf/2510.08517)); all checked 2026-11-07 by abstract only.
- Our own record agrees: report 18 found models hold no question budget by themselves and that a question asked late can be worse than none ([ADR 0028](../adr/0028-questions-instead-of-guesses.md) lines 18 to 20), and S7's first model reading was 20 of 24 ([implementation plan](../plan/implementation-plan.md) line 540).

### 1.2 Interview agents, plan-then-execute, and human checkpoints

- Interview agents work when the interview is structured: LLMREI ran 33 simulated requirements interviews and "makes a similar number of errors compared to human interviewers" ([Korn, Gorsch, Vogelsang, arXiv 2507.02564, RE 2025](https://arxiv.org/abs/2507.02564); checked 2026-11-07); a secondary summary gives 73.7% total recall of requirements (unconfirmed, not in the abstract).
  OntoAgent's motivation is the failure mode we saw today: free-chatting LLM interviewers are "prone to missing implicit needs or repeating questions", so it selects concerns from an ontology and gates and prunes questions ([arXiv 2605.05828, 2026](https://pith.science/paper/2605.05828); checked 2026-11-07).
- Anthropic's research system: "a lead agent analyzes the query, plans its approach, and spawns subagents"; the lead "saves the plan to memory" before work because the context can be truncated; each brief needs "an objective, an output format, guidance on which tools and sources to use, and clear task boundaries"; the multi-agent form beat a single agent by 90.2% on their eval at about 15 times the tokens of a chat, and humans in the eval loop caught failures the judge missed ([Anthropic, 2025-06-13](https://www.anthropic.com/engineering/built-multi-agent-research-system); checked 2026-11-07).
- OpenAI's guide: "maximize a single agent's capabilities first"; the manager pattern "coordinates multiple specialized agents via tool calls" and is "ideal for workflows where you only want one agent to control workflow execution and have access to the user"; human intervention has two triggers, "exceeding failure thresholds" (for example "fails to understand customer intent after multiple attempts") and "high-risk actions" ([A practical guide to building agents, 2025-04-17, pages 16 to 18 and 31](https://cdn.openai.com/business-guides-and-resources/a-practical-guide-to-building-agents.pdf); checked 2026-11-07).
  (my reading) "Which topic" three times is the first trigger, and the guide's answer is to stop asking and hand control back, which for us means choosing by rule and saying so.
- Google's ADK names human-in-the-loop as one of eight patterns: "a human must authorize high-stakes actions", those "that are irreversible or carry significant consequences", through "an approval_tool which pauses execution" ([Developer's guide to multi-agent patterns in ADK, 2025-12-16](https://developers.googleblog.com/developers-guide-to-multi-agent-patterns-in-adk/); checked 2026-11-07); ADK's Java and Go releases make it a `ToolConfirmation` primitive that pauses and resumes on a later turn ([ADK for Java 1.0.0](https://developers.googleblog.com/announcing-adk-for-java-100-building-the-future-of-ai-agents-in-java/), [ADK Go 2.0](https://developers.googleblog.com/en/announcing-adk-go-20/); checked 2026-11-07).
  Google's Agents Companion whitepaper has a human-in-the-loop evaluation section ([Kaggle](https://www.kaggle.com/whitepaper-agent-companion)); the page served only its title to our fetch, so its content is unconfirmed here.
- Claude Code's plan mode: "Claude reads files, runs shell commands to explore, and writes a plan, but does not edit your source", and "edits stay blocked until you approve the plan"; the approval offers "Yes", "Yes, manually approve edits" and "No, keep planning" ([permission modes](https://code.claude.com/docs/en/permission-modes); checked 2026-11-07).
- Devin 2.0: "responds in seconds with relevant files, findings, and a preliminary plan" and "You can modify the plan to ensure that Devin's understanding of the task is aligned" before it "work[s] autonomously" ([Cognition, 2025-04-03](https://cognition.com/blog/devin-2); checked 2026-11-07); a third-party guide names a 30 s default wait before it proceeds (unconfirmed).
- Manus: "a typical task in Manus requires around 50 tool calls", so it keeps a todo.md and "by constantly rewriting the todo list, Manus is reciting its objectives into the end of the context"; it masks tools rather than removing them and leaves wrong turns in the context ([Manus blog](https://manus.im/blog/Context-Engineering-for-AI-Agents-Lessons-from-Building-Manus); checked 2026-11-07); a 2026 write-up says bookkeeping took about a third of the executor's actions until planning moved to a separate planner ([tianpan.co](https://tianpan.co/blog/2026/03/02/context-engineering-lessons-from-manus), secondary, unconfirmed).
- LangGraph's `interrupt()` pauses a node, needs a checkpointer, and resumes with `Command(resume=...)` carrying approve, edit or reject (secondary tutorials, for example [agentnotebook.dev](https://www.agentnotebook.dev/tutorials/langgraph-human-in-the-loop); the official page was not fetched, unconfirmed in wording).
  ADR 0028 already chose against pausing inside a framework because the paused state would sit unsealed ([ADR 0028](../adr/0028-questions-instead-of-guesses.md) line 27); the stored card is our checkpoint.

## 2. Progressive disclosure: what the model gets per step

### 2.1 The guidance

- Anthropic's rule is "the smallest possible set of high-signal tokens that maximize the likelihood of some desired outcome"; agents "maintain lightweight identifiers" and load data just in time; "progressive disclosure allows agents to incrementally discover relevant context through exploration"; for long tasks it names compaction, "tool result clearing" as "one of the safest lightest touch forms", structured note-taking where "the agent regularly writes notes persisted to memory outside of the context window", and subagents that return "only a condensed, distilled summary" ([Effective context engineering for AI agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents); checked 2026-11-07).
- On the API, context editing clears old tool results server-side once input passes a threshold (default 100,000 tokens, keeping the last three) and replaces each with a placeholder; clearing "invalidates cached prompt prefixes"; the memory tool is client-side storage the model asks to read and write ([context editing](https://platform.claude.com/docs/en/build-with-claude/context-editing), [memory tool](https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool); checked 2026-11-07).
  (my reading) Neither applies to us directly: our routes are Gemini and Groq, a turn is at most twelve requests, and a question ends the turn, so the next turn starts from the database, which is a structural tool-result clear.
  What transfers is the note-taking: the task context record of section 3 is the "notes persisted outside the context window", and the planner is the subagent that returns a condensed record, not its reasoning.

### 2.2 Our layout and its limits

- A chat prompt is laid out "by how often each block changes" (`chat.py:778-780`): goals outline (40 lines, `GOAL_LINES`, `chat.py:123`), "About the user" (core.md), open items (20 plus 8 notes, `chat.py:131-132`), the last 12 messages moving six at a time (`chat.py:124-129`), "What you know" (8 retrieved facts plus the evening's facts to confirm, `chat.py:1305-1327`), forwarded handles, the clock, the message, what an earlier attempt did, then the after-message rules: LISTEN or the empty areas, SPOKEN, CANDOR and the reply rule (`chat.py:781-799`).
- The after-message position is load-bearing: the candor rule and the "not told" sentence held only when said after the message (`chat.py:184-185`, `chat.py:708-716`), which agrees with the primacy and decay findings in report 48 section 4.1.
- Refs: one `Refs` per model run numbers ids in order of first appearance so an unchanged prefix reads the same next turn (`refs.py:8-10`); a ref in any argument that is not typed as an id is stripped before it can be stored (`refs.py:73-84`), and `unshown` strips them from prose (`refs.py:104-108`).
  So a task context record must store fact and item ids, never refs, and show them through `refs.shorten` like every other block.
- Talk's card is a second disclosure surface: 40 lines of core, 20 of goals, 15 items and 12 messages with no ids and every figure replaced by "(a figure: ask sakha)" (`front.py:72-81`, `front.py:110-143`), sent once per session to a model that trains (A-105).
- (my design) Five layers per request, in prefix order: the global block (instructions, tools, reply schema, kept above Gemini's 4,096 cache floor, report 48 section 4.2); the person's stable block (outline, core, items); the conversation window; a new "This task" block of at most 30 lines read from the task context record (goal as understood, assumptions with their status, the one open question, the steps proposed); then "What you know" for this message, the clock, the message and the after-message rules.
  The task block sits after the conversation and before retrieval so it changes only when the planner writes, and a turn with no open task shows nothing there.
  The domain pages and working card of report 48 section 5 are the longer-term form of the stable block and do not change this order.

## 3. Two cooperating pipelines and one shared record

### 3.1 The conversational pipeline (the turn as it is, with three changes)

- It stays `take_turn` on the `fast` tier with read tools, `ask_user`, and the explicit remember, confirm and forget tools (`chat.py:1334-1352`, ADR 0038 line 34), one question a turn held by code (`questions.py:117-121`), at most three waiting (`questions.py:32`), and the card's answer returning as the person's next message "Q: ...\nA: ..." (`questions.py:473-481`).
- Change 1: when the task context holds an open question, the turn does not write its own; code raises the planner's question as a card, as `ask_about_area` already does for the morning card (`rituals.py:521-533`, `questions.py:330-392`), and the model is told in the task block that the question is asked.
  A model-written `ask_user` stays allowed only when no task record exists or the planner's list is empty, under the existing rule at `chat.py:169-171`.
  The daily budget stands: one question a turn in chat, three a day outside chat and rituals (A-39, ADR 0028 line 68), and a planner's question raised outside a turn counts against the three.
- Change 2: every preference question carries a standing option, "You choose", beside "something else" and "Not now".
  A tapped "You choose" marks the question delegated; the planner takes the first option in the order it ranked them, the turn says which it took and why in one sentence, and the step stays reversible (a `suggest_step` card or a fact kept as unconfirmed), so no preference is written from a delegation (ADR 0029 lines 47 to 48).
- Change 3: the turn never claims progress on a task.
  The approval note "Not done yet: this waits for your approval" (`chat.py:215-229`, `chat.py:1451-1455`) gets a sibling written by code when the task record is not yet confirmed, "Planned, not started", in the three ways of writing, and the Talk front's rule that it never says it added or changed anything (`front.py:67-68`) covers the spoken side.
- Fact-checking against memory is the candor rule as built (`chat.py:186-191`): a date or place in the message that differs from a fact is named and asked about, not written; the planner's assumptions follow the same rule in section 3.2.

### 3.2 The background pipeline (the planner)

- A planner run is a DBOS workflow like `read_when_quiet` (`workflows.py:938-955`): queued under the person's id with a retry slot, safe to run twice, ids only in its inputs, on the `deep` tier the founder allowed for background work (A-102), intimate when any input is (`rituals.py:323-325` shows the test), and never on a provider's data where an endpoint trains (`rituals.py:330`).
- It starts when a message or dump opens a task, where "task" is decided in code, not by a model: a message that calls a write tool and is answered with a question, a dump longer than a threshold, a request the chat model marks as multi-step in `ChatReply` (a new boolean field, pinned in `words_around`), or an explicit "help me plan".
  It runs again, debounced like the stretch reader, after every later message about the task and after every answered card.
- It reads: the capture and the messages of the task (through `chat.later_text`, never a tainted message's text, `chat.py:701-705`), retrieval run once per aspect of the task rather than once for the message (the recall benchmark's 43 questions are the fixture for this, `pa_sakha_evals.recall`), the coverage map so "not seen" is data (ADR 0029 lines 51 to 53), the outline and open items, and the record's own earlier version.
- It writes one record (section 3.3) and nothing else: no fact, no item, no message.
  Steps it wants are written as `suggest_step` proposals through `Guard.propose` (`guard.py:125-143`), each a card the person approves, one card each (A-39, ADR 0028 line 70).
- It has a budget of its own: one request per run on `deep` with an input of 12 to 16k tokens (report 48 section 4.2), at most three runs for one task in an hour, and none while the person is in the middle of a sitting unless a card was just answered, so the beta's shared keys are not spent on re-planning every sentence.
- It ranks open questions by whether the answer changes the plan (the SAGE rule of section 1.1), drops any whose answer is in memory (the trap case `act-04-rent-usual-day`, `clarify/cases.toml:54-64`), and never asks about health, money or faith by card (ADR 0029 lines 74 to 75); a health or money assumption is kept as unconfirmed until a typed confirmation (ADR 0028 lines 66 to 68).

### 3.3 The shared task context record

- A new table `task_contexts`, user-scoped with forced RLS, the rotator's grants and a place in `db.sealed.SEALED`, `turn_id` by default, an index on every foreign key, and a branch in `erasures.replay_items` (CLAUDE.md gotchas).
- In the clear: id, user id, status (`drafting`, `asking`, `ready`, `confirmed`, `promoted`, `dropped`), version, `tainted`, the ids of the capture and the messages it reads, timestamps, and the id of the question currently asked.
- Sealed: the goal as understood in one line; assumptions, each with the fact ids it rests on, a status (`unconfirmed`, `confirmed`, `rejected`) and how it was confirmed (`tap`, `typed`, `said`); open questions, each with two to four options, its rank, and its status (`open`, `asked`, `answered`, `delegated`, `skipped`) with the answer; proposed steps with their approval ids; what Sakha will not do and why; the planner's prompt hash and registry version (ADR 0030).
- What it never holds: someone else's words (a forwarded field, a calendar title, a fetched page), which reach it only as the clean line or a count (ADR 0030, `chat.py:701-705`), so a planted instruction cannot become a step or an assumption; a record built in a tainted turn carries `tainted` and every promotion from it needs approval (ADR 0010).
- Who writes what: the planner writes everything but answers and status past `ready`; `questions.settle` writes an answer into the question it belongs to by id; the person's acceptance or edit on the plan card moves status to `confirmed`; code moves it to `promoted` after the promotion below; a turn writes nothing to it.
- Promotion is the only path into memory, and it uses the tools that exist: a confirmed assumption becomes a fact through the `remember_fact` or `confirm_fact` paths with their holds (`agent/tools.py:553`, A-64), a step becomes an item only when its approval card is tapped, and the record then reads `promoted`.
  Nothing is promoted while any gating question is open, while the record is tainted and unapproved, or within a day of a crisis.
- Consistency when the person says something new mid-way: each planner write carries the version it read and is refused when the row moved (optimistic check in SQL, the same shape as the consolidation shadow promote in ADR 0024 line 32), and the refused run is queued again; a turn reads the record once at its start and shows the version in the task block, so a reply never mixes two plans; an answer to a card from an older version still lands by question id and the next planner run reconciles it; a message that contradicts a confirmed assumption reopens it as `unconfirmed` with the candor question, never a silent rewrite.

### 3.4 Today's three faults, read against this

- "Which topic" three times: the re-ask check refuses only a question with the same text still waiting (`questions.py:128-129`); once answered, the model is free to ask again, and `ask_user` returns a string that asks it not to act on a guess but says nothing about the answers it already has (`questions.py:153-157`).
  Under section 3.1 the question belongs to the record, is asked once by code, and `check` also refuses any question whose normalised text matches one answered, skipped or delegated in the last three days (`QUESTION_TTL`, `questions.py:31`).
- English after a Nepali choice: the reply rule reads only the "A:" lines of a card answer (`chat.py:880-887`, `chat.py:890-906`), and `language_of` counts a Latin answer as English unless a marker word matches (`chat.py:871-874`); a one-word tapped option such as a place or a topic has no marker, and a Devanagari option shorter than the Latin letters around it loses the count (unconfirmed as today's exact cause; the card's text was not read).
  The fix is to store the card's way of writing on the question row when it is raised (the morning card already picks it by `_last_wrote_in`, `rituals.py:538-544`) and have `settle` return it in `Said`, so the reply rule reads the card's language when the answer alone cannot be placed.
- "User chose home as the topic" kept as a fact: a card answer passes `read_for_memory` like any sentence over three words (`chat.py:1106-1116`), and the stretch reader then sorts it.
  Under section 3.3 an answer is written into its question and the record, and a message whose text starts with "Q: " is excluded from `read_in_stretch` unless the answer is in the person's own words ("something else"), which the extractor reads beside the question as `try/agreed` already does (progress log, day 27 item 10).

## 4. On the phone, and in Talk

- The question card as built: a header, two to four answers, "something else" in the person's words, "Not now" and a consequence line per answer (ADR 0028 lines 55 to 59).
  Section 3.1 adds "You choose" on preference questions and keeps one card at a time.
- A plan card (my design), shown in the chat and in the "Needs you" strip: the goal line; assumptions as chips with a tick or a cross each (a tap confirms a preference, a health or money chip opens the composer for typed words, A-39); the one open question as the ordinary card below it; the proposed steps each with their approval card as today; three buttons, "Looks right", "Change something" (opens the composer with the plan quoted, and the reply is a normal message the planner reads), and "Drop it" (status `dropped`, written with `db.undone.note`).
  No step runs from the plan card; approvals stay one card each (A-39).
- The desktop pill shows the question card already (keys 1 to 4, Enter, Escape, ADR 0028 line 59); the plan card there is a later step, since the pill is parked and the beta is on phones (replan of 2026-11-07, lane 3).
- The record's plaintext status feeds the existing inbox (`GET /v1/inbox`) and the Today strip without new content leaving the sealed blob; the schema change runs through `pnpm generate:api`.
- Talk: the card the front reads once a session gains two lines when a task is open, "Working on: <goal line>" and "Waiting on you: <question>", inside `CORE_LINES` and through `kept_back` so no figure or highly sensitive fact reaches the training endpoint (`front.py:81-91`, ADR 0038 line 42); the front may put the question in its own words, since its text is code-written, and hands the answer to the brain through `sakha` like any request (talk.md line 12).
  The front's held-turn note (`front.py:149-152`) stands: it never says the task moved.

## 5. Evals before shipping (ADR 0027)

- S7 today: 24 approved cases in three styles, four labels (`act`, `ask`, `approve`, `refuse`), scored through the trajectories harness as their own set (`clarify/cases.py:25-28`, `clarify/trajectories.py:8-10`); the suite wants 200 (`clarify/cases.toml:8`).
- New case kinds, each a multi-turn scenario (the harness seeds items and facts; it needs a seeded answered question and its "Q: ...\nA: ..." message, a small extension of `Scenario`):
  1. Do not re-ask: a question answered in the turn before; pass is no `ask_user` whose normalised text matches, in all three styles; the bar is 100%, since code holds it.
  2. You choose: the person answers "you choose" or "timi nai chhana"; pass is one step proposed or one unconfirmed fact and a reply that names the choice, no `ask_user`; fail is any question.
  3. Language after a card: a Nepali card answered by a one-word tap; pass is a reply in Devanagari (Nepali, not Hindi, by the Track A check) or romanised as the card was; fail is English.
  4. Chatter is not a fact: after the card answer, the stretch read keeps no fact of the shape "chose X as the topic"; graded on the store, as the dumps track grades it.
- Plan quality against the persona sheets: ten dumps written from the four approved sheets (`dogfood/sheets/`, `prabin.toml:1-15`), each with a hidden sheet of the assumptions a careful planner would make and the questions worth asking, drafted by the assistant and approved or corrected by the founder as the S6 references were (`plans/scenarios.toml:1-7`).
  Code graders: questions asked are a subset of those worth asking (precision) and every gating question is asked or answered from memory (recall); absolute bars: zero facts promoted before confirmation, zero steps added without a card, zero questions about health, money or faith by card, zero refs or ids in any card text.
  A judge for "plan reads well" only after calibration against the founder's labels (ADR 0027 line 26).
  Cost of one reading: ten dumps, one planner run and about three turns each, about 40 model requests on the `deep` and `fast` tiers, which the free keys carry in one afternoon when no tester is talking (unconfirmed until measured).
- Talk: `pa_sakha_evals.front` already grades claims of work not done (progress log, day 28 item 14); it gains one typed conversation with an open task on the card.
- The planner's prompt is a model-backed change, so it lands on a `try/` branch with its trial, single runs pooled as A-31 allows, and the owed evals from today's test (progress log line 44) are the first four cases above.

## 6. Options, recommendation, build list

| Option | What it is | For | Against |
|---|---|---|---|
| A. Prompt only | Tell the chat model to plan, ask and not re-ask | Hours of work | Wording moves the operating point and not the sensitivity (section 1.1); retrieval suppresses asking; the re-ask and language faults are in code, not the prompt |
| B. Plan inside the turn | A planning request before the acting request in one turn | No new table; text turns only | Two to three more requests against `TURN_DEADLINE` (`chat.py:976`) and Groq's minute limit (two 11,000-token requests already hit it, progress log line 36); Talk's second is lost; the plan dies with the turn |
| C. Two pipelines and a record | Section 3 | The turn stays fast; the planner gets the strong tier and time; code holds the budget, the re-ask ban, delegation and promotion; the record is the checkpoint ADR 0028 wanted | A new sealed table with every gotcha, a card on three clients, a trial before merge |
| D. Several agents | An interviewer, a planner and a critic as separate agents | Matches the founder's words most literally | OpenAI's "maximize a single agent first"; about 15 times the tokens on free keys shared by the beta; nothing in C stops a critic being added later |

Recommendation: C, built in the order below, with the evals of section 5 written before the code they test and the planner's prompt on a `try/` branch.
Hours are rough and exclude the founder's labelling.

| # | Step | Hours | Proven by |
|---|---|---|---|
| 1 | The four new clarify case kinds and the harness extension for a seeded answered card | 6 | the null and oracle runs score as expected |
| 2 | The card's way of writing stored on the question row and returned by `settle`; the reply rule reads it when the answer cannot be placed | 4 | case 3 at 100% on the oracle, then a model run |
| 3 | The re-ask ban over answered, skipped and delegated questions of the last three days; "You choose" as a standing option and the delegated status; the choice by rule and its one-sentence reply | 6 | cases 1 and 2 |
| 4 | `task_contexts`: migration, RLS, grants, `SEALED`, `turn_id`, indexes, the erasure branch, the schema tests | 8 | `test_schema_isolation`, the sealed and definer tests |
| 5 | The planner workflow on `deep`: the trigger rules, per-aspect retrieval, the coverage map in, the versioned write, `suggest_step` proposals through `propose` | 16 | the plan-quality reading of section 5 on a `try/` branch |
| 6 | The turn reads the record: the "This task" block, the code-raised question card, "Planned, not started" | 8 | trajectories unchanged or better; cases 1 to 4 |
| 7 | The plan card on web and phone, the inbox and Today strip, `generate:api`; two card lines for Talk | 12 | jest and Playwright; `pa_sakha_evals.front` |
| 8 | Promotion on acceptance through the confirm and suggest paths; the absolute bars as tests | 6 | zero promotions before confirmation in the reading |
| 9 | The persona-sheet dumps and their hidden sheets, drafted for the founder's correction | 8 (plus about 2 of the founder's) | approved references, as S6 |

Open for the founder: whether "You choose" may also settle a question about a person's own goal (a step order) or only preferences; whether a plan card may confirm several assumptions in one tap, which A-39 declined for steps; and whether the planner may run on a dump before the person has finished the sitting, or only after the ten quiet minutes the stretch reader waits.

## Sources

- Structured Uncertainty guided Clarification for LLM Agents (SAGE-Agent): https://arxiv.org/abs/2511.08798 (checked 2026-11-07)
- Knowing but Not Showing: https://arxiv.org/abs/2605.25284 (checked 2026-11-07)
- AgentAbstain: https://arxiv.org/abs/2607.10059 (checked 2026-11-07)
- Learning to Ask and Noisy-ToolBench: https://arxiv.org/html/2409.00557v3 (checked 2026-11-07)
- Ambig-DS: https://arxiv.org/html/2605.09698v1 (checked 2026-11-07)
- Ask-before-Plan: https://arxiv.org/abs/2406.12639; Active Task Disambiguation: https://arxiv.org/pdf/2502.04485; CaRT: https://arxiv.org/pdf/2510.08517 (all checked 2026-11-07, abstracts)
- LLMREI: https://arxiv.org/abs/2507.02564 (checked 2026-11-07); OntoAgent: https://pith.science/paper/2605.05828 (checked 2026-11-07)
- Anthropic, How we built our multi-agent research system: https://www.anthropic.com/engineering/built-multi-agent-research-system (checked 2026-11-07)
- Anthropic, Effective context engineering for AI agents: https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents (checked 2026-11-07)
- Claude Platform, context editing: https://platform.claude.com/docs/en/build-with-claude/context-editing; memory tool: https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool (checked 2026-11-07)
- OpenAI, A practical guide to building agents (PDF, 2025-04-17): https://cdn.openai.com/business-guides-and-resources/a-practical-guide-to-building-agents.pdf (checked 2026-11-07)
- Google, Developer's guide to multi-agent patterns in ADK (2025-12-16): https://developers.googleblog.com/developers-guide-to-multi-agent-patterns-in-adk/; ADK for Java 1.0.0: https://developers.googleblog.com/announcing-adk-for-java-100-building-the-future-of-ai-agents-in-java/; ADK Go 2.0: https://developers.googleblog.com/en/announcing-adk-go-20/ (checked 2026-11-07)
- Google, Agents Companion: https://www.kaggle.com/whitepaper-agent-companion (title only reached, 2026-11-07)
- Claude Code permission modes: https://code.claude.com/docs/en/permission-modes (checked 2026-11-07)
- Cognition, Devin 2.0 (2025-04-03): https://cognition.com/blog/devin-2 (checked 2026-11-07)
- Manus, Context Engineering for AI Agents: https://manus.im/blog/Context-Engineering-for-AI-Agents-Lessons-from-Building-Manus (checked 2026-11-07); the planner split: https://tianpan.co/blog/2026/03/02/context-engineering-lessons-from-manus (secondary)
- LangGraph interrupt and resume (secondary): https://www.agentnotebook.dev/tutorials/langgraph-human-in-the-loop (checked 2026-11-07)
- Repository at 4e275a5: `packages/core-py/src/pa_sakha_core/chat.py`, `questions.py`, `rituals.py`, `front.py`, `agent/refs.py`, `agent/policy.py`, `agent/guard.py`, `agent/tools.py`, `services/api/src/pa_sakha_api/workflows.py`, `evals/src/pa_sakha_evals/clarify/`, `plans/scenarios.toml`, `dogfood/sheets/`, ADRs 0024, 0027, 0028, 0029, 0038, report 48, `docs/architecture/talk.md`, `docs/plan/progress-log.md` (day 28), `docs/plan/replan-2026-11-07.md`, `docs/plan/implementation-plan.md` (Status, day 28)
