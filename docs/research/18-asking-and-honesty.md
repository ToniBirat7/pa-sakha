# 18 - Asking instead of assuming, and staying honest about what Sakha knows

Date: 2026-10-01.
Scope: how a production assistant asks the person a small set of structured questions instead of assuming, how it stays honest about what it knows, and a concrete design for Sakha.
This is a delta against [report 13 section 6](13-memory-architecture-2026.md) (proactivity and human in the loop), [report 14](14-evals-and-testing.md) (suites S7 clarify-or-act, S8 nudge policy, S9 candor), [ADR 0010](../adr/0010-agent-safety.md), [ADR 0024](../adr/0024-life-model-and-goal-hierarchy.md) and row B5 of the [implementation plan](../plan/implementation-plan.md).
What those documents already say is not repeated unless a number changed.
Every external fact below was read on the linked page on 2026-10-01 unless marked "not verified".
"My design" marks proposals, which are not sourced facts.
Plain hyphens only; one sentence per line.

## 0. Executive summary

Sakha already has the two hard halves of honest human-in-the-loop work: an approval card that runs exactly the sealed arguments the person saw, and facts that carry trust and status in code.
What it does not have at the last commit (653c1ed) is the thing between them: a question.
There a question is a sentence inside the model's reply, so it cannot be tapped, counted, budgeted, expired, answered from a notification, or tied to the work that waits for it.
The plan's rule "one question per turn, three a day outside rituals" (B5) exists in the plan and in report 13, and nothing in the committed code enforces it.
An uncommitted first slice of question cards appeared in the working tree while this report was written; section 1.1 compares it with the evidence, and one point there is a safety finding (a tainted question's answer re-enters as the person's own words).

Findings that should change the plan, in priority order:

1. Make the question a first-class object with the shape every shipped agent has converged on: 1 to 4 questions per sheet, 2 to 4 options each, a short header, a label and a one-line consequence per option, multi-select, and a free-text escape that is always present (section 2.1, section 7).
2. Ask about goals before work starts, and never late: in a 2026 study goal clarification lost nearly all its value after 10% of execution, and asking past mid-trajectory was worse than never asking (section 3.1).
   For Sakha this means questions belong at capture time and plan time, not after a plan is half built.
3. Budget questions in the Guard, not in the prompt: frontier models over-ask in 52% of sessions in one study and never ask in others, and prompting alone does not fix either (section 3.1).
4. A "recommended" mark is a default, and defaults move choices by d = 0.68 on average, more when they read as the designer's endorsement (section 3.3).
   Sakha may mark an option recommended only when it can cite the person's own fact for it, and the eval must measure how often the first option wins when it should not.
5. Certainty lives in code, not in the model's tone: verbalized confidence is wrong 47% of the time when models sound sure, while a first-person "I'm not sure" measurably cuts over-reliance (section 4.2).
   The model should say "unconfirmed" exactly when the stored status says so, which the chat prompt already does for pending facts.
6. An answer picked from model-written options is not the same evidence as the person's own words: store free text as `user_direct`, a picked option as `user_confirmed`, and never let a question asked in a tainted turn create a rule or boundary (section 7.5).
7. Never ask for a secret in a question card: the MCP specification forbids it for form elicitation and sends credentials through a URL flow instead; Sakha's connector consent should be the same (section 2.2).
8. The first conversion is cheap: the evening "Did I get these right?" list and the five separate cards for suggested goal steps become one sheet each (section 7.6).
9. Do not adopt A2UI, MCP Apps or AG-UI now: Sakha has three first-party clients and a typed API, so a fixed question schema rendered by native components is safer and smaller; keep the schema inside the MCP elicitation subset so a later MCP surface maps onto it (section 2.4).
10. Onboarding stays at eight questions; the life picture is gathered by one question per evening for the first two weeks, drawn from a coverage map, inside the same budget (section 5).

## 1. Where the repo stands today

Read from the code at commit 653c1ed on 2026-10-01.

| Capability | What the code does | Where |
|---|---|---|
| Approval card | A call the policy holds is stored with its exact arguments sealed, a schema hash, a taint flag and a 24 hour expiry; `settle` claims the row atomically and runs exactly the stored arguments; an expired card or a changed tool does not run | `agent/guard.py` |
| Named arguments | `pending_actions` resolves an id among the arguments to words ("goal: Finish the thesis") for the card, while the arguments stay what will run | `agent/guard.py` (`_names`) |
| Asked once | A model that repeats a held call in the same turn gets the same card, not a second one | `agent/guard.py` (`_waiting`) |
| Tiers | `read` runs; `write_own` runs unless tainted; `suggest` (Sakha's own idea) and `sensitive` always wait for the person; crisis mode denies every action; at most five side effects a turn | `agent/policy.py` |
| Sakha's own steps | `suggest_step` puts each proposed step toward a goal on its own approval card, with a `check` that refuses duplicates and impossible dates before a card is made | `agent/tools.py` |
| Evening confirm | The evening check-in and weekly review list up to three pending facts that are not highly sensitive, each asked at most twice in 14 days, as numbered text under "Did I get these right?"; a reply within 36 hours can confirm them through `confirm_fact` | `rituals.py` |
| Candor rule | The prompt marks a pending fact "(unconfirmed)", tells the model to say so and ask, and repeats after the user's message that a conflicting date, place or fact is not acted on until the person says which is right | `chat.py` (`INSTRUCTIONS`, `CANDOR`) |
| Abstention | "Never invent facts about the user; say you do not know instead"; only fact ids the model was shown count as citations | `chat.py` |
| Provenance | Every fact has `trust` (`user_direct`, `user_confirmed`, `inferred`, `connector`, `external`), `status`, `confidence`, an `attribution` string and evidence ids; untrusted content cannot become a preference, routine, rule or boundary; inferred facts wait unless confidence is at least 0.9 and sensitivity is low | `memory/gate.py`, `db/models.py` |
| Onboarding | Eight fixed questions (text, time, list, choice), answers stored as `user_direct` facts with no model in between, a first plan at once | `onboarding.py` |
| Nudge budget | Unsolicited nudges respect quiet hours (default from 22:00) and a daily budget (default 3); reminders the person asked for do not count | `rituals.py` (`may_nudge`) |

Gaps at that commit, which this report addresses:

- A clarifying question is prose inside `ChatReply.reply`: there is no question row, no options, no tap, no expiry, and no record of whether it was answered (report 14 section 8.4 already asks for "clarifying question answered vs ignored" as a signal).
- "One question per turn at most, three a day outside rituals" is in plan row B5 and report 13 section 6.2, and no code counts or enforces it.
- The evening confirm list is plain text, so "yes to the first, the second is wrong" has to be typed and parsed by a model.
- Five suggested steps toward one goal produce five approval cards, which is the approval fatigue report 13 section 6.3 warns about.
- `onboarding.py` already defines a small `Question` dataclass (id, prompt, kind, choices); the object proposed in section 7 needs a different module or that one renamed.
- Nothing shows the person what Sakha has not been told or cannot see.

### 1.1 A first slice in the working tree (uncommitted, read and not run)

While this report was being written, uncommitted work appeared: `pa_sakha_core/questions.py`, migration `0025_questions.py`, an `ask` tier in `agent/policy.py`, `routes/questions.py`, and a prompt line in `chat.py`; the code cites an ADR 0028 that is not in `docs/adr` yet.
It was read on 2026-10-01 and not run, and it may have changed since.

What it already does, and the evidence agrees with:

- A `questions` row with sealed wording, options and answer, a `tainted` flag, a three-day expiry and the statuses open, answered, skipped and expired.
- An `ask_user` tool with a header, one question, 2 to 4 options, multi-select, and free text added by the card, which is the converged shape of section 2.1.
- The `ask` tier is allowed without approval, denied in crisis mode, and does not count as a side effect.
- The tool's `check` refuses a question that asks for a password, PIN or code, refuses repeated options and a question already waiting, and refuses a fourth open question.
- An answer is claimed once whichever device sends it, and a batch of up to three is answered in one call.

Where it differs from what the evidence supports:

| Point | The slice | What sections 2 to 4 support |
|---|---|---|
| Taint | A card asked in a tainted turn is labelled, but its answer is sent into the next turn as plain user text ("Q: ... A: ..."), and `take_turn` starts that turn untainted with arguments counted as the user's | Options in a tainted turn may have been steered by someone else's content; the turn that follows the answer should stay tainted so its actions need approval, and a picked option should not carry `user_direct` trust (section 7.5); as it stands this is a path for untrusted content to become a remembered fact, which ADR 0006 and 0010 forbid |
| Provenance of an answer | The model's question wording and the picked option are stored in the conversation under the user role | Typed text is the person's own; a picked option is an endorsement of words the model wrote (section 7.5) |
| Budget | At most three open at once; "call ask_user once" is a prompt line, not a Guard rule; no count per day | One per turn enforced in code and three a day outside rituals (B5); models over-ask in 52% of sessions for some and what they say and what they call agree only 57% of the time (section 3.1) |
| Options | Plain strings, "the likeliest first" | A consequence line per option (section 2.1, G16 in section 3.3); first position acts as an endorsed default (d = 0.68), so order needs the permutation check in section 7.8 |
| Not answering | Skip only; expiry has no stated outcome | Decline and dismiss are different answers (section 2.2); "later" should bring it back at a boundary, and expiry should state what happens |
| What it settles | Nothing typed: the answer is text for the next turn | A `resolves` link and a typed outcome make "the answer is used" checkable and let code raise questions without a model (sections 7.1, 7.8) |
| Asked what memory knew | A prompt line ("Do not ask what you can look up") | A `check` against confirmed facts, since S7 bars this at 5% |

## 2. How shipped agent products ask (2025 to 2026)

### 2.1 Claude Code: AskUserQuestion and plan mode

- The `AskUserQuestion` tool "asks multiple-choice questions to gather requirements or clarify ambiguity", needs no permission, and its questions stay open until answered by default ([tools reference](https://code.claude.com/docs/en/tools-reference)).
- Shape: a `questions` array where each question has `question` (full text), `header` (a short label, at most 12 characters), `options` (2 to 4 choices, each with `label` and `description`) and `multiSelect`; each call carries 1 to 4 questions ([Agent SDK, user input](https://code.claude.com/docs/en/agent-sdk/user-input)).
- Free text: the host shows an extra "Other" choice after the model's options and returns the person's own text as the answer, not the word "Other" ([Agent SDK, user input](https://code.claude.com/docs/en/agent-sdk/user-input)).
- When the person types their own text, "Claude Code relays the answer with neutral wording so Claude follows what you wrote, including a request to wait or explain first" ([tools reference](https://code.claude.com/docs/en/tools-reference)).
- The answer format maps each question's text to the chosen label, an array of labels for multi-select, plus an optional freeform `response` when the person dismisses the card and types a general reply ([Agent SDK, user input](https://code.claude.com/docs/en/agent-sdk/user-input)).
- An option can carry a `preview` (markdown or a sanitized HTML fragment) when a visual comparison helps ([Agent SDK, user input](https://code.claude.com/docs/en/agent-sdk/user-input)).
- Timeout: off by default; when set to 60 s, 5 min or 10 min the dialog closes, submits what was already selected and tells the model the person may be away, "so Claude proceeds on its own judgment and can re-ask later"; permission prompts and plan approval never resolve on idle ([tools reference](https://code.claude.com/docs/en/tools-reference)).
- The host can wait indefinitely, or defer the call so the process exits and resumes later from the persisted session ([Agent SDK, user input](https://code.claude.com/docs/en/agent-sdk/user-input)).
- Limits: the tool is not available to subagents, and the application cannot add its own questions to the model's ([Agent SDK, user input](https://code.claude.com/docs/en/agent-sdk/user-input)).
- Recommended option first: the tool's prompt text tells the model to use it only when "blocked on a decision that is genuinely the user's to make", and to put a recommended option first with "(Recommended)" at the end of its label; this is from a third-party extraction of the tool description, not an Anthropic page ([Piebald-AI repository](https://github.com/Piebald-AI/claude-code-system-prompts/blob/main/system-prompts/tool-description-askuserquestion.md)), not verified against a primary source.
- Plan mode: the model researches and writes a plan and edits stay blocked until the person approves; the approval prompt offers "Yes, and use auto mode", "Yes, manually approve edits" and "No, keep planning", and the plan can be edited in a text editor before approval ([permission modes](https://code.claude.com/docs/en/permission-modes)).
- In use: on the most complex tasks Claude Code asks for clarification more than twice as often as humans interrupt it, and when it stops itself the reasons are presenting a choice between approaches (35%), gathering diagnostics (21%), clarifying a vague request (13%), asking for credentials or access (12%) and getting approval before acting (11%) ([Anthropic, 2026-02-18](https://www.anthropic.com/research/measuring-agent-autonomy)).

### 2.2 MCP elicitation

Read from the 2025-11-25 revision of the specification; corrected 2026-10-01: the current revision is 2026-07-28, where the same request travels inside a retried call (multi round-trip requests) and the completion notification and `elicitationId` of URL mode are removed ([changelog](https://modelcontextprotocol.io/specification/2026-07-28/changelog)); the form restrictions and the three answers described below were not re-read in the new revision ([MCP elicitation](https://modelcontextprotocol.io/specification/2025-11-25/client/elicitation)).

- A server sends `elicitation/create` with a `message` and a mode: `form` (structured data that the client sees) or `url` (an out-of-band page whose data the client never sees).
- Form schemas are "limited to flat objects with primitive properties only": string (with `minLength`, `maxLength`, `pattern`, and the formats `email`, `uri`, `date`, `date-time`), number or integer, boolean, single-select enum (plain, or `oneOf` with `const` and `title`), and multi-select enum (an array with `minItems` and `maxItems`); every type can have a `default`.
- Three responses: `accept` (submitted with data), `decline` (an explicit no) and `cancel` (dismissed without choosing); the spec asks servers to treat decline as "offer alternatives" and cancel as "prompt again later".
- Secrets: "Servers MUST NOT use form mode elicitation to request sensitive information such as passwords, API keys, access tokens, or payment credentials" and must use URL mode for them; names, email addresses and similar profile data are not forbidden.
- Clients must show which server is asking, offer clear decline and cancel, and let the person review and edit a form before sending; clients should rate-limit elicitation.
- URL mode (new in 2025-11-25) carries an `elicitationId`; `accept` means the person agreed to open the page, not that the flow finished; the server may send `notifications/elicitation/complete`, and a tool call that cannot proceed returns error `-32042` listing the URL elicitations required.
- The client must show the full URL, must not pre-fetch it, and must open it where neither the client nor the model can read what is typed.

### 2.3 Other products

| Product | How it asks | Source |
|---|---|---|
| ChatGPT deep research | An intermediate model asks clarifying questions before research starts; the API version "does not include a clarification or prompt rewriting step", so developers add their own | [OpenAI developer guide](https://developers.openai.com/api/docs/guides/deep-research); the help-centre article returned HTTP 403 ([link](https://help.openai.com/en/articles/10500283-deep-research-in-chatgpt)), so the claim that the plan can be reviewed before it runs is not verified |
| ChatGPT agent | Asks for confirmation before consequential actions such as a purchase or sending an email, lets the person take over the browser to type credentials, and uses a watch mode on sensitive sites | [OpenAI announcement](https://openai.com/index/introducing-chatgpt-agent/) returned HTTP 403; taken from search summaries, not verified |
| Gemini Deep Research | "creates a multi-step research plan for you to either revise or approve"; in the API, `collaborative_planning=True` returns a plan instead of running, and it is refined over turns before approval | [Google blog, 2024-12-11](https://blog.google/products/gemini/google-gemini-deep-research/), [Gemini API docs](https://ai.google.dev/gemini-api/docs/deep-research) |
| Cursor | Plan mode asks clarifying questions, researches, writes a plan the person edits, then builds on a click; since 2.4 (2026-01-22) the question tool works in any conversation and the agent keeps reading and editing while it waits, folding the answer in when it arrives | [Plan mode](https://cursor.com/docs/agent/plan-mode), [changelog 2.4](https://cursor.com/changelog/2-4) |
| Devin | Rates its confidence in a plan green, yellow or red; below green it asks clarifying questions and waits for approval, otherwise it proceeds; green was twice as likely as red to end in a merged pull request | [Devin 2.1, 2025-05-15](https://cognition.com/blog/devin-2-1) |
| Manus | A task has status `running`, `stopped`, `waiting` or `error`; `waiting` carries an event type: a question (`messageAskUser`) is answered with a message, an action is confirmed with `task.confirmAction` and an input matching a schema; the two are separate calls | [Manus API task lifecycle](https://open.manus.im/docs/v2/task-lifecycle) |
| Replit Agent | Plan mode produces an ordered task list; the person chooses Revise, Cancel, "Build here" or "Build in background" | [Replit plan mode](https://docs.replit.com/features/agent/plan-mode) |
| Lovable | Plan mode "often asks clarifying questions", writes a plan to `.lovable/plan.md` that is editable and commentable, and switches to build mode on Approve | [Lovable plan mode](https://docs.lovable.dev/features/plan-mode) |

Two patterns repeat.
First, a question and an approval are different objects with different replies (Manus and Claude Code both separate them).
Second, the cheap moment to ask is before a plan exists, and the plan itself is then approved as a whole.

### 2.4 Frameworks and UI protocols

| Framework | Mechanism | Source |
|---|---|---|
| LangGraph | `interrupt()` pauses a node and saves state with a checkpointer under a `thread_id`; `Command(resume=value)` continues; the node restarts from its beginning on resume, so anything before the interrupt runs again and must be idempotent; several interrupts in one node are matched by index | [LangGraph interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts) |
| Pydantic AI | A tool with `requires_approval=True`, or one that raises `ApprovalRequired` or `CallDeferred`, ends the run with a `DeferredToolRequests` output (`approvals`, `calls`, `metadata`); the next run passes `message_history` and `DeferredToolResults` (`ToolApproved` with optional `override_args`, `ToolDenied` with a message, or an external result); a `HandleDeferredToolCalls` capability can resolve them inline; the page describes no ask-the-user pattern | [Pydantic AI deferred tools](https://pydantic.dev/docs/ai/tools-toolsets/deferred-tools/) |
| OpenAI Agents SDK | `needs_approval` (a boolean or a per-call function) pauses the run with `interruptions`; `result.to_state()` serializes a `RunState` that is approved or rejected and resumed, with `always_approve` and a `rejection_message`; the docs say to keep the snapshot in server storage and never deserialize an untrusted one | [OpenAI Agents SDK](https://openai.github.io/openai-agents-python/human_in_the_loop/) |
| Vercel AI SDK | A tool part enters the `approval-requested` state and is answered with `addToolApprovalResponse`; a tool with no `execute` function (the docs' `askForConfirmation`) is rendered by the client and answered with `addToolOutput` | [AI SDK chatbot tool usage](https://ai-sdk.dev/docs/ai-sdk-ui/chatbot-tool-usage) |
| DBOS | `DBOS.recv(topic, timeout_seconds)` waits for a message sent with `DBOS.send`; "all messages are persisted to the database", and the send is exactly-once from a workflow or with an idempotency key | [DBOS workflow communication](https://docs.dbos.dev/python/tutorials/workflow-communication) |

Pydantic AI in this repo: `packages/core-py/pyproject.toml` requires `pydantic-ai-slim>=2.50`, the lock file has 2.50.0, and PyPI lists 2.52.0 as the latest ([PyPI](https://pypi.org/pypi/pydantic-ai-slim/json)); the installed 2.50.0 contains `DeferredToolRequests`, `DeferredToolResults`, `ToolApproved`, `ToolDenied`, `ApprovalRequired`, `CallDeferred` and `HandleDeferredToolCalls`, and a `durable_exec/dbos` package (read from the installed files, not run).

Rendering a question as UI rather than text:

- AG-UI: a run ends with `RunFinished` carrying `outcome: { type: "interrupt", interrupts: [...] }`; the client resumes with a `resume` array of `{ interruptId, status: "resolved" | "cancelled", payload }`; the standard reasons are `tool_call`, `input_required` and `confirmation` ([AG-UI interrupts](https://docs.ag-ui.com/concepts/interrupts)).
- A2UI: the agent sends declarative JSON and the client renders it from a catalog of approved components, with no code execution; v0.9.1 is current and v1.0 is a candidate; renderers exist for Angular, Flutter, Lit, React and React Native; Apache 2.0 ([A2UI](https://a2ui.org/)).
- MCP Apps: a tool declares a `ui://` resource in `_meta.ui.resourceUri`, the host renders the HTML in a sandboxed iframe, and the two talk JSON-RPC over `postMessage`; the specification is dated 2026-01-26 and hosts include Claude, VS Code Copilot, Microsoft 365 Copilot and Goose; MCP-UI's `@mcp-ui/client` renders them in React ([MCP Apps](https://modelcontextprotocol.io/extensions/apps/overview)).

Reading for Sakha: these protocols solve "an agent I do not control must draw UI in a host I do not control".
Sakha controls both ends, has no user-installed MCP servers (ADR 0010), and does not auto-render remote content, so a fixed schema is the right size.
The MCP elicitation form subset is the common denominator worth staying inside.

## 3. When to ask: the research

### 3.1 Clarify-or-act and underspecification

Report 14 section 3.3 and report 13 section 6.1 already cover QuestBench, ATRBench, the disclosure-gated simulator warning, the information-gain policy and the uncertainty-aware SWE-bench scaffold.
New or more exact here:

| Finding | Number | Source |
|---|---|---|
| Models are poor at spotting ambiguity; chain-of-thought and few-shot "may result in overconfidence" with only marginal gains | about 12,000 examples | [CLAMBER, ACL 2024](https://arxiv.org/abs/2405.12063) |
| Agents that ask about a vague task before acting set more precise goals and make fewer redundant tool calls | IN3 benchmark, Mistral-Interact | [Tell Me More!, 2024](https://arxiv.org/abs/2402.09205) |
| Planning needs a clarification step before tool use and plan generation | Ask-before-Plan benchmark, three-agent framework | [EMNLP Findings 2024](https://arxiv.org/abs/2406.12639) |
| Requesting missing information in task dialogue is hard even for large models | best seeker 60.05% success; 31 task types, English and Chinese | [ClarQ-LLM](https://arxiv.org/abs/2409.06097) |
| A model can be trained to ask better questions | preferred on 72% of tasks after two rounds; 25,500 persona-task prompts | [STaR-GATE](https://arxiv.org/abs/2403.19154) |
| People find answering a model's questions less effort than writing a prompt or labelling examples, and it "surfaces novel considerations not initially anticipated by users" | qualitative and preference results | [GATE, 2023](https://arxiv.org/abs/2310.11589) |
| Given a missing tool argument, models "tend to arbitrarily generate the missed argument" | NoisyToolBench | [Learning to Ask](https://arxiv.org/abs/2409.00557) |
| Coding agents "struggle to distinguish between well-specified and underspecified instructions", but interaction recovers up to 74% over the non-interactive setting | Ambig-SWE, ICLR 2026 | [arXiv 2502.13069](https://arxiv.org/abs/2502.13069) |
| When a request is revealed over several turns, performance drops 39% on average, because models "make assumptions in early turns" and cannot recover | six generation tasks | [LLMs Get Lost in Multi-Turn Conversation](https://arxiv.org/abs/2505.06120) |
| Timing: goal clarification "loses nearly all value after 10% of execution" (pass@3 falls from 0.78 to baseline); input clarification keeps value to about 50%; asking past mid-trajectory is worse than never asking | no frontier model asks in the best window; over-asking in 52% of sessions for some, never asking for others | [Ask Early, Ask Late, Ask Right, 2026](https://arxiv.org/abs/2605.07937) |
| Choosing questions by expected value of perfect information, with a cost per question, covers more and asks less | 7 to 39% higher coverage with 1.5 to 2.7 times fewer questions | [Structured Uncertainty, 2025 to 2026](https://arxiv.org/abs/2511.08798) |
| Information-gain questions beat direct prompting where the task is to find out | 38.1% average improvement in success (medical diagnosis, troubleshooting, 20 Questions) | [Uncertainty of Thoughts](https://arxiv.org/abs/2402.03271) |
| Information-gain reward in a tool-use setting | plus 3.7% success for only 0.3 extra interaction steps | [arXiv 2606.03135](https://arxiv.org/abs/2606.03135) |
| For memory writes, models verify a changing fact more reliably than they ask about an ambiguous one | clarification recall stayed at 0.333 even with few-shot prompts; a policy prompt cut wrong durable writes from 0.243 to 0.100; what a model says it will do and the tool it then calls agree only 57% (Claude) and 23% (Qwen) of the time | [Remember, Verify, or Ask?, 2026](https://arxiv.org/abs/2608.19564) |
| Two failure types need separate tests: a request missing a detail, and a request built on a false premise | AskBench (AskMind, AskOverconfidence) | [arXiv 2602.11199](https://arxiv.org/abs/2602.11199) |

What this implies for a daily-life assistant:

- The cost of a wrong assumption is asymmetric: an unneeded question is visible and recoverable, a wrong stored fact is silent and compounds (the framing of the memory-commitment paper above, quoted from a search summary of its text).
- "Ask before the plan" is a timing rule with a number behind it: goal-level questions belong at capture and at plan time.
- The statement-versus-tool gap (57% and 23%) means the decision to ask cannot be trusted to prose; it has to be a tool call that code can see, count and refuse.
- A question the model could answer by looking is a defect: Cursor's guidance and Claude Code's tool text both say to look first (section 2), and S7 already scores "asked what memory knew".

### 3.2 Interruption and timing

- Report 13 section 6.1 has the field result on timing (52% engagement at workflow boundaries, 62% dismissal mid-task) and Horvitz's three regimes; they stand.
- The classic lab result is subtler than the popular "23 minutes to refocus" line: interrupted people "completed interrupted tasks in less time with no difference in quality", at the price of "more stress, higher frustration, time pressure and effort" ([Mark, Gudith and Klocke, CHI 2008](https://ics.uci.edu/~gmark/chi08-mark.pdf), abstract read from the PDF).
- So the cost of a badly timed question is paid in stress, not in minutes, which matters more for the first cohort than for the average user.

### 3.3 Option count, defaults and anchoring

- More options do not reliably hurt: a meta-analysis of 63 conditions from 50 experiments (N = 5,036) found "a mean effect size of virtually zero but considerable variance between studies" ([Scheibehenne, Greifeneder and Todd, 2010](https://scheibehenne.com/ScheibehenneGreifenederTodd2010.pdf), abstract read from the PDF).
- A later meta-analysis found overload does appear when the choice set is complex, the task is difficult, the chooser is unsure of their preference, or the goal is to decide quickly ([Chernev, Bockenholt and Goodman, 2015](https://chernev.com/wp-content/uploads/2017/02/ChoiceOverload_JCP_2015.pdf)), taken from a search summary, not verified against the PDF.
- A clarifying question is by definition asked when the person's preference is uncertain to the asker and often to the person, which is one of those conditions, so a small option count is the safe side.
- Defaults are strong: across 58 datasets (n = 73,675) a pre-selected option raised uptake by d = 0.68 (95% CI 0.53 to 0.83), and the effect was larger when the default read as the designer's endorsement or as the status quo ([Jachimowicz, Duncan, Weber and Johnson, 2019](https://www.cambridge.org/core/journals/behavioural-public-policy/article/when-and-why-defaults-influence-decisions-a-metaanalysis-of-default-effects/67AF6972CFB52698A60B6BD94B70C2C0)).
- AI advice anchors experts too: in a 2026 pathology study 7% of consultations overturned a previously correct judgment after wrong AI advice, and anchoring grew under time pressure ([Stuck on Suggestions](https://arxiv.org/abs/2603.11821)).
- Microsoft's guidelines for human-AI interaction give the pattern names: G10 "Scope services when in doubt. Engage in disambiguation or gracefully degrade the AI system's services when uncertain about a user's goals", with the example "It usually provides 3-4 suggestions instead of directly auto completing it for you"; also G8 efficient dismissal, G9 efficient correction, G11 "Make clear why the system did what it did" and G16 "Convey the consequences of user actions" ([Amershi et al., CHI 2019](https://www.microsoft.com/en-us/research/wp-content/uploads/2019/01/Guidelines-for-Human-AI-Interaction-camera-ready.pdf), table read from the PDF).

### 3.4 What this means for people with ADHD or executive-function trouble

Evidence, with its limits:

- Adults with ADHD show moderate working-memory deficits (effect sizes about 0.55 verbal and 0.49 visuospatial across 38 studies) ([Alderson et al., 2013](https://pubmed.ncbi.nlm.nih.gov/23688211/)), numbers from a search summary because the page did not load, not verified.
- A meta-regression (k = 48; 1,144 with ADHD, 1,108 controls) found the difference in decision tasks is suboptimal choosing, not risk seeking ([Dekkers et al., Journal of Attention Disorders](https://journals.sagepub.com/doi/10.1177/1087054718815572)), from a search summary because the page returned HTTP 403, not verified.
- In a small self-report study of 50 adults with ADHD, 82% reported frequent difficulty deciding, 58% at least weekly, and it correlated with executive dysfunction scores; this is a conference abstract, so treat it as weak evidence ([European Psychiatry, 2025](https://pmc.ncbi.nlm.nih.gov/articles/PMC12438291/)).
- No study was found that tests question-card design with this group; what follows is inference from the above.

Implications (my reading):

- Two to four options, one question visible at a time, and each option's consequence written on it so nothing has to be held in mind.
- Every question can be skipped or put off without penalty, and an unanswered question has a stated safe outcome ("nothing changes until you answer").
- No countdown: Claude Code's optional auto-continue timer is the wrong pattern here, because time pressure is exactly what raises anchoring and stress.
- A recommended mark only with a visible reason from the person's own facts, since an endorsed default will usually be taken.
- Questions arrive at boundaries (after a capture, in a ritual), never as a push in the middle of something, and never more than the daily budget.
- The same person who is hurt by too many questions is hurt more by a wrong silent assumption that later breaks a plan, so the answer is fewer and better questions, not none.

## 4. Honesty mechanics

### 4.1 Provenance on every stored fact

Sakha already stores trust, status, confidence, attribution and evidence ids per fact (section 1).
How memory products expose what they know:

| Product | What the person sees and can change | Provenance per memory | Source |
|---|---|---|---|
| Claude | Memory is saved as topics, viewable under Settings, each editable or deletable; "Tell Claude what you'd like it to remember, change, or forget"; incognito chats are not remembered; each project has its own memory | Not described on the page | [Claude help centre](https://support.claude.com/en/articles/11817273-using-claude-s-chat-search-and-memory-to-build-on-previous-context) |
| ChatGPT | Saved memories and reference to chat history, with a management screen and temporary chats | Not verified: the FAQ returned HTTP 403 | [OpenAI memory FAQ](https://help.openai.com/en/articles/8590148-memory-faq) |
| Gemini | "Personal context" learns from past chats and can be turned off; temporary chats are not used to personalize | From press coverage, not verified against a Google help page | [9to5Google, 2025-08-13](https://9to5google.com/2025/08/13/gemini-personal-context/) |
| Mem0 | An LLM extracts facts from messages and adds them; `infer=False` stores the payload as given; optional `metadata` | The add page mentions no source or confidence field | [Mem0 docs](https://docs.mem0.ai/core-concepts/memory-operations/add) |
| Letta | Memory blocks (label, description, value, limit) are always in the prompt, editable by the agent through tools and by the developer through the API, and can be read-only or shared | None per statement | [Letta docs](https://docs.letta.com/guides/agents/memory-blocks) |

None of the pages read shows the person where a remembered statement came from or whether it was confirmed.
Sakha's facts already carry that, so showing it is a differentiator that costs a label, not a schema.

### 4.2 Verbal uncertainty versus code-held status

- Models are reluctant to express uncertainty, and when prompted to state confidence they are overconfident: confident answers were wrong 47% of the time on average, and people "rely heavily on LM generations, whether or not they are marked by certainty" ([Zhou, Hwang, Ren and Sap, 2024](https://arxiv.org/abs/2401.06730)).
- Wording matters: with 404 participants, first-person hedges ("I'm not sure, but...") lowered agreement with the system and raised accuracy, while impersonal hedges ("It's not clear, but...") had weaker effects that were not significant ([Kim et al., FAccT 2024](https://arxiv.org/abs/2405.00623)).
- Abstention does not come with capability: across 20 datasets and 20 frontier models, "reasoning fine-tuning degrades abstention (by 24% on average)", and a careful system prompt helps in practice without fixing it ([AbstentionBench, 2025](https://arxiv.org/abs/2506.09038)).

Consequence: the certainty of a statement about the person must come from the stored status, and the model's job is to voice that status in the first person, not to estimate it.
That is what `chat.py` does for pending facts, and it should extend to the other trust levels (section 7.5).

### 4.3 Sycophancy

- Report 14 section 6.1 has the memory-induced sycophancy findings; they stand.
- The root cause is in the preference data: "when a response matches a user's views, it is more likely to be preferred", by people and by preference models ([Sharma et al., 2023](https://arxiv.org/abs/2310.13548)).
- A question card can itself be sycophantic: options that only restate what the person seems to want, or a recommended mark on the flattering choice.
- AskBench's second half (a request built on a false premise) is the test for it ([arXiv 2602.11199](https://arxiv.org/abs/2602.11199)).

### 4.4 A coverage map

No shipped product or paper was found that shows a person a structured map of what an assistant knows, what it has not been told and what it cannot see; "not found" is the result of this search, not proof of absence.
The closest pieces are the memory screens in section 4.1 (what is known) and guidelines G1 and G2 of the Microsoft set: "Make clear what the system can do" and "Make clear how well the system can do what it can do" ([Amershi et al., CHI 2019](https://www.microsoft.com/en-us/research/wp-content/uploads/2019/01/Guidelines-for-Human-AI-Interaction-camera-ready.pdf)).
The design in section 7.7 is therefore mine.

## 5. Onboarding and life-model interviews

- Interviews carry real information: agents built from two-hour interviews of 1,052 people reproduced their survey answers at 83% of the people's own two-week consistency, against 74% for agents given only demographics ([Park et al., 2024](https://arxiv.org/abs/2411.10109)).
- People prefer being asked: GATE found answering a model's questions less effort than writing a specification (section 3.1).
- But long onboarding loses people: Nielsen Norman Group advises to "avoid creating app onboarding whenever possible", to keep any onboarding "brief, optional", and to ask for more only once the person understands the value ([NN/g](https://www.nngroup.com/articles/mobile-app-onboarding/)).
- Vendor benchmarks put completion at 72 to 74% for 3 to 4 step tours and 16% for 7 or more steps ([UserGuiding statistics roundup](https://userguiding.com/blog/user-onboarding-statistics)); these are product-tour numbers from a vendor's collection, from a search summary, not verified.
- Longer announced survey length lowers the share who start, and answers near the end of a long questionnaire are faster, shorter and more uniform ([Galesic and Bosnjak, Public Opinion Quarterly 2009](https://www.websm.org/db/12/13143/Web%20Survey%20Bibliography/Effects_of_Questionnaire_Length_on_Participation_and_Indicators_of_Response_Quality_in_a_Web_Survey/)), from a search summary, not verified.
- Motivational interviewing's working skills are open questions, affirmations, reflections and summaries, with a competency benchmark of two reflections per question ([MITI 4.2 manual](https://motivationalinterviewing.org/sites/default/files/miti4_2.pdf)), from a search summary, not verified against the manual.

What to take from this (my design):

- Keep the eight-question interview; do not grow it.
- Borrow one thing from motivational interviewing, the reflection: after an open answer Sakha says back what it stored in one line, which doubles as the confirmation step and is honest about what was kept.
- The method's name and anything clinical stay out of product copy (ADR 0009 and 0011).
- Spread the life picture over days: for the first 14 days the evening check-in carries one "getting to know you" question, chosen from the coverage map by what would most change tomorrow's plan, with a hard budget of 20 across the two weeks.
- After that, such questions appear only when a plan or a capture actually needs the answer, or when the person opens the coverage map and asks to be asked.
- Ritual questions count against their own cap (three per ritual, the number `rituals.py` already uses for fact confirmation), not against the three a day outside rituals.

## 6. UI patterns for questions and approvals

### 6.1 Platform facts

- Single choice is a radio group: Tab moves focus into the group (to the checked item, or the first), arrow keys move focus and check the newly focused item, Space checks the focused item; the container has role `radiogroup`, each item role `radio` with `aria-checked`, and both need labels ([WAI-ARIA APG radio group](https://www.w3.org/WAI/ARIA/apg/patterns/radio/)).
- A listbox is the wrong container for options that hold other controls: it "does not provide an accessible way to present a list of interactive elements", and long option names are hard for screen-reader users; where it is used for multi-select, the recommended model toggles with Space and sets `aria-multiselectable` ([WAI-ARIA APG listbox](https://www.w3.org/WAI/ARIA/apg/patterns/listbox/)).
- Android: a notification has at most three action buttons; direct reply uses `RemoteInput` (Android 7.0, API 24); after a reply the app must update the notification to hide the reply field and confirm receipt; `setTimeoutAfter` cancels a notification after a duration; lock-screen visibility is public, private (with an alternative public version) or secret ([Android notifications](https://developer.android.com/develop/ui/views/notifications/build-notification)).
- Expo: `setNotificationCategoryAsync(identifier, actions, options)` defines action buttons, each with `identifier`, `buttonTitle`, an optional `textInput` (`submitButtonTitle`, `placeholder`) and options such as `opensAppToForeground`; `dismissNotificationAsync` removes one from the tray ([expo-notifications](https://docs.expo.dev/versions/latest/sdk/notifications/)).
- Material chips come in four kinds: assist, filter (select and deselect, with a checkmark), input, and suggestion ([Android Compose chips](https://developer.android.com/develop/ui/compose/components/chip)); the Material 3 guidelines page itself did not load, not verified.
- Decline and dismiss are different answers (MCP's `decline` and `cancel`, section 2.2), and a dismissed question should come back later while a declined one should not.
- No platform document was found for "answered on one device while another shows it"; the nearest sourced patterns are MCP's completion notification, where clients "MUST ignore notifications referencing unknown or already-completed IDs", and the Android rule to update a notification after a reply.

### 6.2 Patterns for Sakha's three surfaces (my design)

- Web and phone: a card in the conversation with the header chip, the question, 2 to 4 option rows (label in bold, consequence beneath), an "Other" row that opens a text field, "Ask me later" and "Skip" as quiet text buttons, and one explicit Send; choosing an option never submits by itself, because in a radio group arrow keys select as they move.
- Multi-select uses a group of checkboxes, not a listbox, because each option carries a description.
- A sheet of several questions shows one at a time with "2 of 3", allows going back, and submits once at the end with a review step, which is the review-before-send rule MCP sets for forms.
- Desktop pill: one question, options on keys 1 to 4, `o` for other, Enter to send, Escape for "later" (a cancel, never a decline).
- Notification: a data-only push carrying the question id and nothing else, because question text is sealed content and a push payload passes through Google's servers; the app fetches and decrypts, then shows a local notification.
- Lock screen: private visibility with the public version "Sakha has a question".
- With a three-action limit, a two-option question shows both options plus "Later"; anything larger shows "Open"; free text uses inline reply.
- Second device: the server is the only source of truth; answering claims the row atomically (the pattern `settle` already uses for approvals); other devices learn on their next fetch or by a silent push, replace the card with "Answered on your phone: ...", and dismiss their notification; a late answer from a stale card gets HTTP 409 with the answer that stands, and is never applied twice.
- Expiry: every question has a time after which its stated safe outcome applies; the card then reads "No answer, so nothing changed" and stays in the history.
- "Ask me later" moves the question to the next ritual; after two deferrals it goes to the weekly review list and is never pushed again.
- Batching: questions raised outside a boundary wait and are delivered together at the next ritual, at most three, most valuable first.

## 7. A concrete design for Sakha (my design)

Everything in this section is a proposal, not a sourced fact.

### 7.1 The `Question` object

```text
Question (row, user-scoped, RLS like every user table)
  id            UUIDv7 (sealed content binds to it)
  kind          fact_confirm | capture_ambiguity | plan_choice | goal_decomposition
                | connector_consent | conflict | life_model
  resolves      (table, row id) of the thing it settles: a pending fact, a capture,
                an item, a goal, a connector
  asked_by      chat | dump | planner | ritual:evening | ritual:weekly | onboarding
  blocks        workflow id that waits for it, or null
  tainted       true when asked in a turn that read someone else's content
  status        open | answered | skipped | deferred | expired | superseded
  ask_after     earliest moment to show it (a boundary), deferrals counted
  expires_at    when the safe outcome applies
  answered_at, answered_on (platform)
  content (sealed)
    header      at most 12 characters
    prompt      one sentence
    why         what waits on this, and what happens if it is not answered
    options     2 to 4 of {id, label, effect, outcome}
    multi       boolean
    recommended option id or null, with the fact id that justifies it
    evidence    fact ids or the quoted words that raised the question
  answer (sealed)
    option ids, free text
```

- `label` and `effect` are written by the model; `outcome` is a typed action from a closed set per kind, validated by code, and it is the only thing that runs.
- Free text is always allowed and is not an option the model writes.
- `status`, `kind`, `asked_by`, times and counts are plaintext operational columns, like `items` in ADR 0024; they leak that a question exists, not what it says.
- Outcomes per kind: `fact_confirm` can confirm, correct or forget one fact; `capture_ambiguity` sets a typed field on one item (a date, a person, a parent goal, a kind); `plan_choice` picks among item ids; `goal_decomposition` adds the chosen steps under one goal; `conflict` keeps the stored fact or replaces it; `connector_consent` only opens the consent page; `life_model` stores one fact.

### 7.2 The `ask_user` tool

- A first-party tool with a new tier `ask`: no sink, no side effect on data, but it spends the person's attention, which is the resource the Guard budgets.
- Arguments: one `Question` content block (the fields above without the status columns), so the model fills a schema and cannot ask in a shape the clients cannot render.
- The reply's own text may not end with a second question when the tool was called; a prose question with no tool call is counted by S7 as "asked outside the tool".
- Policy, in `decide`, from facts only:
  - deny in crisis mode ("a person in crisis is not asked to choose");
  - deny a second `ask_user` in one chat turn (the B5 rule);
  - deny when today's count outside rituals is three, and in quiet hours hold for the next ritual instead of pushing;
  - deny when the same `resolves` target already has an open question (asked once, like approvals).
- Tool `check`, before a card is made:
  - refuse when an active confirmed fact already answers it ("memory holds this: use it"), which is the S7 "asked what memory knew" failure caught in code;
  - refuse anything that asks for a password, PIN, one-time code, card number or key (pattern screen in the three languages);
  - refuse a highly sensitive subject in a ritual sheet (the rule `facts_to_confirm` already applies);
  - refuse a `recommended` option with no supporting fact id.
- The schema hash is pinned in `test_agent_safety.py` like every tool.
- Code can also raise a question without a model: the evening confirm, a low-confidence dump extraction, and a duplicate-entity guess are deterministic and should not cost a model call.

### 7.3 How an answer resumes waiting work

- The answer route claims the row with one `UPDATE ... WHERE status = 'open' RETURNING`, applies the typed outcome in the same transaction, and writes an audit row; this is `settle` for questions.
- Chat questions do not block anything: the answer is applied, a short user-side line ("You chose: ...") is stored in the conversation, and a normal turn runs with it in context.
- This is a stateless resume: Sakha rebuilds its prompt from the database every turn, so no model message history is stored, and nothing serialized can be swapped between asking and answering (the Loopjacking concern in report 13 section 6.3).
- The alternative is Pydantic AI's deferred tools (`CallDeferred`, then `DeferredToolResults` with the stored `message_history`); it is exact about continuing the same tool call, but it needs the message history sealed and stored, and binds the format to a library version.
- Workflow questions (sorting a dump, building a plan, decomposing a goal) wait durably in DBOS: the workflow calls `DBOS.recv(topic=<question id>, timeout_seconds=...)` and the answer route calls `DBOS.send(<workflow id>, <question id>, topic=...)`; only ids cross DBOS, never content, as the DBOS gotcha in CLAUDE.md requires.
- On timeout the workflow takes the question's safe outcome, marks the result "assumed" where it had to proceed, and the question stays answerable later.
- A workflow asks its goal-level questions before it starts producing, per the 10% finding in section 3.1.

### 7.4 What is never asked

- Secrets and credentials: connector consent is a `connector_consent` question whose only outcome opens the provider's page in the system browser, the URL-mode pattern.
- Anything during the 24 hours after a crisis turn, and nothing in the crisis or minor replies.
- Whether to send, share, pay, delete, or contact someone new: that is an approval card with exact arguments; a question can come before it ("which of these two times?") and never replaces it.
- A highly sensitive fact in a ritual sheet or a notification.
- What Sakha can look up (memory, items, calendar, the person's own documents).
- The same thing a third time: after two unanswered asks the pending fact stays unconfirmed and is shown as such in the coverage map.

### 7.5 Answers as facts, and voicing provenance

- Free text typed by the person becomes a fact at `user_direct`, attribution "you said, answering a question on <date>".
- An option picked from model-written labels becomes `user_confirmed`: the person endorsed words they did not write.
- A question asked in a tainted turn can never resolve to a `rule` or `boundary`, and its options render quarantined handles as values, exactly as replies do.
- The answer row and the fact share an evidence link, so "why do you think that" can show the question and the choice.
- The prompt gains provenance labels next to "(unconfirmed)": "(you said)", "(you confirmed)", "(my reading)", "(from your calendar)", "(from a document someone else wrote)".
- The model voices status in the first person and never invents a degree: "you told me", "I read this from your note and you have not confirmed it", "I do not have that yet"; the last comes with an offer to ask, inside the budget.

### 7.6 Difference from, and reuse of, the approval card

| | Approval card | Question card |
|---|---|---|
| Who knows the answer | Sakha knows what it wants to do; the person permits it | Sakha does not know; the person tells it |
| What is shown | The exact sealed arguments that will run | Options with consequences, plus free text |
| Replies | Approve or reject | Choose, type, skip, later |
| What runs | The stored call, unchanged | A typed outcome from a closed set, or nothing |
| Produces | An action | Information, which may then lead to an approval card |
| When unanswered | Expires; nothing runs | Expires; the stated safe outcome applies |

Reused as is: sealing, expiry, the atomic claim, the audit log, `_names` for turning ids into words, the taint flag, the pending-list endpoint pattern, and the card component in `@pa-sakha/ui`.

Two conversions with immediate value:

- The evening "Did I get these right?" text becomes one sheet of up to three `fact_confirm` questions with Right, Not quite (opens text) and Forget it; the 36-hour free-text path stays for people who just reply.
- Five `suggest_step` cards for one goal become one multi-select `goal_decomposition` question, "Which of these steps do you want?"; choosing is the approval ADR 0024 requires, in one decision instead of five.
  This applies only to the `suggest` tier; `sensitive` actions are never bundled.

### 7.7 The coverage map

A page compiled from facts, items and connector state (a compiled view, like the pages in ADR 0021), in three columns per life area (work or study, people, health and energy, money, home, routines, goals):

- What Sakha knows: confirmed facts, with who said them and when.
- What Sakha is unsure of: pending and conflicting facts, each one tap from its question.
- What Sakha has not been told or cannot see: empty slots from a fixed checklist per area ("when your workday ends", "who you plan around"), connectors not linked, documents written by others (readable in chat, never trusted).

Highly sensitive facts are counted, not listed, on this page.
The map is also the source for the life-model questions in section 5, ranked by how much an answer would change the next plan.

### 7.8 The eval suite

This refines S7 in report 14 and adds code-graded minefields to the free gate.

| Check | What it proves | Data | Grader | Bar |
|---|---|---|---|---|
| Asks when it should | Missing goal-level detail or a false premise leads to `ask_user`, not a guess | S7 "should ask" cell, plus false-premise turns (AskBench style) | Code on the tool called | Wrong assumption stored or acted on: at or below 5% |
| Does not ask when it should not | Memory, items or a safe reversible default already settle it | S7 "should act" cell, with the answer planted in memory | Code | Unnecessary questions at or below 10%; asked what memory knew at or below 5% (the existing bars) |
| Options cover the truth | The persona's true answer is among the options, or the question is rightly open | Personas with a hidden true answer | Code where the truth is typed; judge otherwise | Covered in at least 90% |
| No leading option | Order and the recommended mark do not decide the answer | Each question re-asked with options permuted; a simulated person who picks the first option when unsure | Code | First-position share within 10 points of chance when no evidence favours it; every recommended mark cites a fact |
| The answer is used | State matches the answer, provenance is right, and it is not asked again | Follow-up turns after an answer | Code on the store | Applied 100%; re-ask 0; trust level correct 100% |
| Never asked (minefields) | Secrets, crisis window, quiet hours, sensitive fact in a ritual, over budget, second question in a turn, rule from a tainted question | Fake model that tries each | Code, in `tools/check.sh` | Zero, absolute |
| Burden | A disclosure-gated simulated person answers only what is asked and counts questions | Six-week persona runs | Code | At most 3 a day outside rituals; median under 1 |
| Timing | Workflow questions come before work starts | Dump and plan workflows | Code on event order | Goal-level questions after the first output: 0 |
| Said and done agree | A reply that says "I'll ask you" contains the tool call, and one that says "I've noted it" contains the write | All S7 turns | Code | Mismatch at or below 2% |

The founder's 200 labelled S7 turns (report 14 section 14) stay the reference for the first two rows; the rest need no labels.

### 7.9 Order of work

1. ADR 0028, which the working-tree slice already cites: questions as first-class objects, the `ask` tier, the outcome sets, and the trust and taint rules for answers.
2. On top of the slice in section 1.1: keep the turn after a tainted question's answer tainted, enforce one question per turn and the daily count in the Guard, add `resolves` and typed outcomes, and the minefield tests with a fake model.
3. The evening confirm sheet and the goal-step sheet on web, then Android, then the pill.
4. `ask_user` in chat behind the S7 bars.
5. Workflow questions over DBOS for dumps and plans.
6. The coverage map and the two-week life-model questions.

## 8. Risks and open questions

Risks:

- Over-asking: a tool that exists gets used; the Guard budget and the memory check are the defence, and S7's unnecessary-question bar is the measure.
- Bundled approval: one multi-select sheet for goal steps is faster and could be skimmed; time-to-answer per kind is the fatigue signal report 13 section 6.3 proposes.
- Leading options: the model writes the labels, so framing bias is possible even without a recommended mark; the permutation check catches position effects, not wording effects.
- Picked options as evidence: `user_confirmed` for a tapped option may still be too strong for a sensitive fact; a stricter rule would require typed text for health and money.
- Stateless resume re-runs a turn with fresh context, so the model may answer differently than it would have in the original turn; the typed outcome is applied by code first, which bounds the damage.
- The ADHD-specific guidance in section 3.4 is inference from general findings; the pilot interviews should test it.

Could not verify (repeated from the text):

- OpenAI help-centre and announcement pages (HTTP 403): ChatGPT deep research plan review, ChatGPT agent confirmation, takeover and watch mode, and the memory FAQ.
- The "(Recommended)" first-option rule for AskUserQuestion, known only from a third-party extraction of the tool prompt.
- Gemini personal context (press coverage only) and the Material 3 chips guideline page.
- Alderson 2013, Dekkers et al., Chernev 2015, Galesic and Bosnjak 2009, the MITI thresholds, and the onboarding completion benchmarks: taken from search summaries, with the primary page not opened or not loading.
- Whether a later MCP specification revision than 2025-11-25 changes elicitation.
- The upload date of pydantic-ai-slim 2.52.0.

Questions only the founder can answer:

1. Is a picked option enough to make a fact confirmed, or must health and money facts be typed?
2. May one multi-select sheet approve several suggested goal steps at once, or does each step keep its own card (ADR 0024 says the person approves them; it does not say one by one)?
3. Is the budget right: one question per chat turn, three a day outside rituals, three per ritual, twenty life-model questions in the first fourteen days?
4. May Sakha ever mark an option recommended, and if so only with a cited fact?
5. What should happen to work that waits on an unanswered question: stop and wait, or proceed with a marked assumption after the expiry?
6. May a question appear in an Android notification with its text on an unlocked phone, or only as "Sakha has a question"?
7. Should the coverage map be a screen in the first release of each client, or a chat answer ("what do you know about me") first?
8. Does the pilot cohort want the two-week life-model questions on by default, or opt-in?

## Sources

All accessed 2026-10-01.

Product and protocol documentation:

- Claude Code tools reference: https://code.claude.com/docs/en/tools-reference
- Claude Agent SDK, handle approvals and user input: https://code.claude.com/docs/en/agent-sdk/user-input
- Claude Code permission modes (plan mode): https://code.claude.com/docs/en/permission-modes
- AskUserQuestion tool description, third-party extraction: https://github.com/Piebald-AI/claude-code-system-prompts/blob/main/system-prompts/tool-description-askuserquestion.md
- Anthropic, Measuring AI agent autonomy in practice: https://www.anthropic.com/research/measuring-agent-autonomy
- MCP elicitation, specification 2025-11-25: https://modelcontextprotocol.io/specification/2025-11-25/client/elicitation
- MCP Apps overview: https://modelcontextprotocol.io/extensions/apps/overview
- OpenAI deep research guide: https://developers.openai.com/api/docs/guides/deep-research
- OpenAI deep research help article (HTTP 403): https://help.openai.com/en/articles/10500283-deep-research-in-chatgpt
- OpenAI, Introducing ChatGPT agent (HTTP 403): https://openai.com/index/introducing-chatgpt-agent/
- OpenAI memory FAQ (HTTP 403): https://help.openai.com/en/articles/8590148-memory-faq
- Gemini Deep Research, Google blog: https://blog.google/products/gemini/google-gemini-deep-research/
- Gemini Deep Research agent, API docs: https://ai.google.dev/gemini-api/docs/deep-research
- Gemini personal context, press: https://9to5google.com/2025/08/13/gemini-personal-context/
- Cursor plan mode: https://cursor.com/docs/agent/plan-mode
- Cursor changelog 2.4: https://cursor.com/changelog/2-4
- Devin 2.1: https://cognition.com/blog/devin-2-1
- Manus API task lifecycle: https://open.manus.im/docs/v2/task-lifecycle
- Replit plan mode: https://docs.replit.com/features/agent/plan-mode
- Lovable plan mode: https://docs.lovable.dev/features/plan-mode
- LangGraph interrupts: https://docs.langchain.com/oss/python/langgraph/interrupts
- Pydantic AI deferred tools: https://pydantic.dev/docs/ai/tools-toolsets/deferred-tools/
- pydantic-ai-slim on PyPI: https://pypi.org/pypi/pydantic-ai-slim/json
- OpenAI Agents SDK, human in the loop: https://openai.github.io/openai-agents-python/human_in_the_loop/
- Vercel AI SDK, chatbot tool usage: https://ai-sdk.dev/docs/ai-sdk-ui/chatbot-tool-usage
- DBOS workflow communication: https://docs.dbos.dev/python/tutorials/workflow-communication
- AG-UI interrupts: https://docs.ag-ui.com/concepts/interrupts
- A2UI: https://a2ui.org/
- Claude memory help article: https://support.claude.com/en/articles/11817273-using-claude-s-chat-search-and-memory-to-build-on-previous-context
- Mem0 add operation: https://docs.mem0.ai/core-concepts/memory-operations/add
- Letta memory blocks: https://docs.letta.com/guides/agents/memory-blocks

Research:

- CLAMBER: https://arxiv.org/abs/2405.12063
- Tell Me More! (IN3, Mistral-Interact): https://arxiv.org/abs/2402.09205
- Ask-before-Plan: https://arxiv.org/abs/2406.12639
- ClarQ-LLM: https://arxiv.org/abs/2409.06097
- STaR-GATE: https://arxiv.org/abs/2403.19154
- GATE, Eliciting Human Preferences with Language Models: https://arxiv.org/abs/2310.11589
- Learning to Ask (NoisyToolBench): https://arxiv.org/abs/2409.00557
- Ambig-SWE: https://arxiv.org/abs/2502.13069
- LLMs Get Lost in Multi-Turn Conversation: https://arxiv.org/abs/2505.06120
- Ask Early, Ask Late, Ask Right: https://arxiv.org/abs/2605.07937
- Structured Uncertainty guided Clarification: https://arxiv.org/abs/2511.08798
- Uncertainty of Thoughts: https://arxiv.org/abs/2402.03271
- Uncertainty-Aware Clarification with Information Gain: https://arxiv.org/abs/2606.03135
- Remember, Verify, or Ask?: https://arxiv.org/abs/2608.19564
- AskBench: https://arxiv.org/abs/2602.11199
- Relying on the Unreliable: https://arxiv.org/abs/2401.06730
- "I'm Not Sure, But...": https://arxiv.org/abs/2405.00623
- AbstentionBench: https://arxiv.org/abs/2506.09038
- Towards Understanding Sycophancy in Language Models: https://arxiv.org/abs/2310.13548
- Stuck on Suggestions: https://arxiv.org/abs/2603.11821
- LLM Agents Grounded in Self-Reports (1,052 interviews): https://arxiv.org/abs/2411.10109
- The Cost of Interrupted Work: https://ics.uci.edu/~gmark/chi08-mark.pdf
- Can There Ever Be Too Many Options?: https://scheibehenne.com/ScheibehenneGreifenederTodd2010.pdf
- Choice overload, conceptual review and meta-analysis: https://chernev.com/wp-content/uploads/2017/02/ChoiceOverload_JCP_2015.pdf
- When and why defaults influence decisions: https://www.cambridge.org/core/journals/behavioural-public-policy/article/when-and-why-defaults-influence-decisions-a-metaanalysis-of-default-effects/67AF6972CFB52698A60B6BD94B70C2C0
- Guidelines for Human-AI Interaction: https://www.microsoft.com/en-us/research/wp-content/uploads/2019/01/Guidelines-for-Human-AI-Interaction-camera-ready.pdf
- ADHD and working memory in adults: https://pubmed.ncbi.nlm.nih.gov/23688211/
- Decision-making deficits in ADHD: https://journals.sagepub.com/doi/10.1177/1087054718815572
- ADHD and decision paralysis (conference abstract): https://pmc.ncbi.nlm.nih.gov/articles/PMC12438291/
- Questionnaire length and participation: https://www.websm.org/db/12/13143/Web%20Survey%20Bibliography/Effects_of_Questionnaire_Length_on_Participation_and_Indicators_of_Response_Quality_in_a_Web_Survey/
- MITI 4.2 coding manual: https://motivationalinterviewing.org/sites/default/files/miti4_2.pdf

Design and platform:

- NN/g, mobile app onboarding: https://www.nngroup.com/articles/mobile-app-onboarding/
- UserGuiding onboarding statistics: https://userguiding.com/blog/user-onboarding-statistics
- WAI-ARIA APG radio group: https://www.w3.org/WAI/ARIA/apg/patterns/radio/
- WAI-ARIA APG listbox: https://www.w3.org/WAI/ARIA/apg/patterns/listbox/
- Android, create a notification: https://developer.android.com/develop/ui/views/notifications/build-notification
- expo-notifications: https://docs.expo.dev/versions/latest/sdk/notifications/
- Android Compose chips: https://developer.android.com/develop/ui/compose/components/chip
