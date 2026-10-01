# 19 - Agent state, memory, context and tools: what production grade means in late 2026, and an audit of this repo

Date: 2026-10-01.
Scope: a delta against [report 13](13-memory-architecture-2026.md), [report 04](04-llm-and-agent-stack.md), [report 14](14-evals-and-testing.md), [report 15](15-free-tier-models.md), [system-design.md](../architecture/system-design.md) and ADRs 0006, 0010, 0017, 0020, 0021, 0024, 0026 and 0027.
Anything those documents already say is not repeated unless a number changed.
Every external fact was read on the linked page on 2026-10-01 unless marked "not verified".
"(my design)" marks a recommendation of mine, "(observed)" marks something read in this repository's code on 2026-10-01 at commit 653c1ed, and "(my reading)" marks a conclusion from code that I did not reproduce by running it.
No evals, tests or model calls were run for this report.
Line numbers are those of commit 653c1ed; commit 9063340 landed while this was written and moves `chat.py` down by four lines from line 174 on.
Uncommitted work in the tree at the same time (an `ask` tier, a questions route, and a `tainted` flag on a stored user message that answers a question asked after untrusted content was read) is not audited here; by my reading of that diff it narrows section 7 item 1 for the question path only and leaves ritual messages and rendered replies as described.

## 0. Executive summary

The founder asked that state, long-term memory, context, tools and MCP be "production grade".
The repo is ahead of most 2026 agent code on the parts that are hard to add later: sealed per-user content, row-level security, a deterministic policy engine in front of every tool, approvals that store the exact arguments, an append-only audit log, ids-only durable workflows, and a per-user memory queue.
It is behind on the parts that make a long-lived agent reliable day to day: turn durability, idempotency, taint that survives a turn, conversation memory beyond twelve messages, and operations (backups, key rotation, deploy safety for workflows, runbooks).

Findings that should change the plan, in priority order:

1. Taint does not survive the turn (section 7, item 1).
   Untrusted words re-enter the planner's context on the next turn through the stored conversation (a calendar title in the morning ritual message, a rendered forwarded field, a summary of someone else's document) with `tainted=False`, and `remember_fact` then stores at `user_direct` trust (my reading).
   This is the memory-poisoning path that 2026 research measures at 85 to 100% success on undefended agents ([Trojan Hippo, arXiv 2605.01970](https://arxiv.org/abs/2605.01970)).
2. What a person says in chat never reaches memory unless the model calls `remember_fact`: chat messages are not events, the prompt carries the last 12 messages, and nothing summarises older ones (observed).
   Report 13's observation log (`recent.md`) is built from items, not from conversation.
3. A chat turn is neither idempotent nor durable: no client message id, no per-user turn lock, and a turn that dies mid-run leaves a stored question with no answer (observed).
   The accepted 2026 pattern is a client-generated id as the idempotency key plus a durable workflow keyed by it (section 1.2).
4. Workflows may not survive a deploy: DBOS tags each workflow with an application version that defaults to a hash of the workflow source, and recovery only restores workflows of the current version ([DBOS upgrading workflows](https://docs.dbos.dev/python/tutorials/upgrading-workflows)); `workflows.start` sets no version and uses no patching (observed).
   The WorkOS half of an account deletion is a multi-day workflow, so this touches a privacy promise.
5. Approved actions run at most once with no reconciliation, and the audit row is written in a different transaction from the effect (observed).
   Before the first external action (calendar write, email) ships, approvals need an "executing, done" state, an idempotency key per call and a sweeper.
6. The 0% cache share is expected, not a bug: Gemini 3.x Flash needs a 4,096-token prefix, Qwen 3.8 on Groq does not cache, and our stable prefix is about 1,900 tokens (section 3.1).
   Caching will only show on gpt-oss (Groq), GPT-5.6+ (1,024) and Claude 5.x (512 to 1,024) chains.
7. Groq cannot combine strict structured output with tool use ([Groq structured outputs](https://console.groq.com/docs/structured-outputs)), so a chat agent with tools and a typed reply runs unconstrained on our non-training fallback; split the turn into a tool loop and a separate strict formatting call (section 3.5).
8. MCP: keep "no third-party MCP servers" (ADR 0010) for Phase B; the Guard needs five additions before any remote tool is safe (section 4.4), the largest being that a remote "read" is an external sink for its arguments.
   Exposing Sakha's own MCP server to Claude, ChatGPT and Cursor is feasible on the 2026-07-28 spec with WorkOS as the authorization server, but every write from another assistant must land as a suggestion awaiting approval inside Sakha's own clients (section 4.5); it needs an ADR and a privacy-copy change.
9. Nothing material moved in memory benchmarks since 2026-09-29; the delta is security: memory poisoning now has benchmarks and a clear result that isolating recalled memory from executable context is the defence that works (section 2).
10. Operations are the thinnest area: no backup or restore drill, no key rotation code, no retention for the `dbos` schema (which keeps user ids in workflow ids after deletion), no runbooks, and no prompt or tool-set version in the ledger (section 5).

## 1. Durable agent state

### 1.1 What the frameworks and platforms do (checked 2026-10-01)

| System | Version | How state is kept and resumed | Source |
|---|---|---|---|
| Pydantic AI | 2.52.0 on PyPI, uploaded 2026-09-30; this repo locks 2.50.0 | Durable execution integrations co-maintained for Temporal, DBOS, Prefect, Restate and AWS Lambda; the DBOS wrapper `DBOSAgent` is deprecated in favour of a `DBOSDurability` capability with explicit workflow decorators; model requests and MCP calls become steps, custom tool functions are not wrapped and must be decorated with `@DBOS.step` by the developer; "Every workflow input and step output is durably stored in the system database", pickled by default | [PyPI](https://pypi.org/project/pydantic-ai/), [durable execution overview](https://pydantic.dev/docs/ai/integrations/durable_execution/overview/), [DBOS integration](https://pydantic.dev/docs/ai/integrations/durable_execution/dbos/) |
| Pydantic AI deferred tools | same | A tool marked `requires_approval=True` (or raising `ApprovalRequired`) ends the run with `DeferredToolRequests`; the caller stores the message history and later calls the agent again with `message_history` and `DeferredToolResults` (`ToolApproved`, optionally with `override_args`, or `ToolDenied`); `CallDeferred` does the same for work done elsewhere | [deferred tools](https://pydantic.dev/docs/ai/tools-toolsets/deferred-tools/) |
| Pydantic AI message history | same | `ModelMessagesTypeAdapter` round-trips history as JSON; the format is model independent; when trimming, "tool calls and returns are paired, otherwise the LLM may return an error"; an interrupted call gets a synthesised tool return | [message history](https://pydantic.dev/docs/ai/core-concepts/message-history/) |
| LangGraph | 1.2.12 (2026-09-21) | `interrupt` needs a checkpointer and a `thread_id`; on resume "the runtime restarts the entire node from the beginning", so "side effects called before interrupt should (ideally) be idempotent"; multiple interrupts match by index | [PyPI](https://pypi.org/project/langgraph/), [interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts) |
| OpenAI Agents SDK | 0.22.3 (2026-09-17) | Sessions with pluggable stores (SQLite, SQLAlchemy, Redis, MongoDB, Dapr, OpenAI Conversations), an `EncryptedSession` wrapper with a time-to-live, and a compaction session; an interrupted run resumes "with the same session instance (or another instance configured with the same session ID and the same underlying storage backend)" | [PyPI](https://pypi.org/project/openai-agents/), [sessions](https://openai.github.io/openai-agents-python/sessions/) |
| DBOS | 3.2.0 on PyPI (2026-09-29); this repo locks 3.1.0 | A workflow id is the idempotency key ("if a workflow is called multiple times with the same ID, it executes only once"); steps are at least once; `DBOS.recv(timeout_seconds=...)` waits hours or days and survives restarts and upgrades; `DBOS.send` from ordinary code takes an `idempotency_key` for exactly-once delivery; `set_event` publishes status | [PyPI](https://pypi.org/project/dbos/), [workflows](https://docs.dbos.dev/python/tutorials/workflow-tutorial), [communication](https://docs.dbos.dev/python/tutorials/workflow-communication), [human in the loop](https://docs.dbos.dev/ai/hitl) |
| Temporal | Python SDK 1.34.0 (2026-09-30) | Signal plus `wait_condition` with a durable timer; "Can wait for approval for hours, days or indefinitely; while waiting, the agent consumes no compute resources"; tools run as activities, which are at least once | [PyPI](https://pypi.org/project/temporalio/), [HITL cookbook](https://docs.temporal.io/ai-cookbook/human-in-the-loop-python) |
| Restate | Python SDK 1.0.5 (2026-09-02) | A durable promise (awakeable) with a callback id; the handler suspends and resumes "from exactly where it paused"; a timeout is a race against a durable sleep | [PyPI](https://pypi.org/project/restate-sdk/), [HITL pattern](https://docs.restate.dev/ai/patterns/human-in-the-loop) |
| Inngest | Python SDK 0.5.19 (2026-06-23) | Each model and tool call is a memoised step; `step.waitForEvent` suspends with no compute until an approval event or a timeout | [PyPI](https://pypi.org/project/inngest/), [durable agents](https://www.inngest.com/docs/durable-execution/durable-agents) (read through a search summary, not verified on the page) |
| Letta | client 1.12.1 (2026-06-02) | All agent state (memory blocks, messages, tool calls) lives in the server's database and is queryable over REST; Letta Code moved memory into git-backed "context repositories" | [PyPI](https://pypi.org/project/letta-client/), [stateful agents](https://docs.letta.com/guides/core-concepts/stateful-agents) (search summary, not verified on the page) |
| Anthropic API | models as in report 13 | Three server or client mechanisms: context editing (`clear_tool_uses_20250919`, `clear_thinking_20251015`, beta header `context-management-2025-06-27`), compaction (beta header `compact-2026-09-04`, on demand or at a token threshold, with keep-recent-turns and background variants), and the client-side memory tool (`memory_20250818`, no beta header, the application stores the files) | [context editing](https://platform.claude.com/docs/en/build-with-claude/context-editing), [compaction](https://platform.claude.com/docs/en/build-with-claude/compaction), [memory tool](https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool) |

Anthropic's guidance for work that spans many context windows is to treat memory as a recovery mechanism: an initializer session writes a progress log and a feature list, every session starts by reading them and ends by updating them, and work proceeds one verifiable unit at a time ([effective harnesses, 2025-11-26](https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents)).
The memory tool's own system prompt says "ASSUME INTERRUPTION: Your context window might be reset at any moment" ([memory tool](https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool)).
The same page tells implementers to cap file sizes, expire memories that are not accessed, validate every path against traversal, and strip sensitive data before writing.

### 1.2 The accepted pattern for the four questions

A turn that pauses on a human answer for hours or days and resumes exactly once:

- Every engine above does the same three things: persist the pending request before telling the human, wait on a durable primitive with a durable deadline (DBOS `recv`, Temporal signal, Restate awakeable, Inngest `waitForEvent`, LangGraph `interrupt`, Pydantic AI `DeferredToolRequests`), and make the answer's delivery idempotent.
- None of them gives exactly-once side effects for free: steps and activities are at least once, and LangGraph re-runs the node from its start.
  "Exactly once" in practice is at-least-once execution of an idempotent action, keyed by a stable id that the downstream system or our own table de-duplicates on.
- What the human approves must be the stored, serialised call, not a re-derivation; report 13 section 6.3 covers why (Loopjacking), and Pydantic AI's `override_args` shows the same idea from the other side: an edit is a new, explicit argument set.

Idempotent tool calls and retries:

- Give every side-effecting call a stable id (the approval id or the model's tool call id) and pass it to the tool.
- For writes to our own database, put the effect, the audit row and the state change in one transaction, so the retry sees the state and does nothing.
- For external effects, use an outbox: record "approved, to do", perform with the provider's idempotency mechanism where one exists (a client-chosen event id for Google Calendar; not verified on Google's page today), record "done", and have a sweeper re-drive rows stuck between the two (my design).
- Disable transport-level retries where the durable engine also retries; the Pydantic AI DBOS page warns that both together "may cause the request to be retried more often than expected".

Conversation state across three devices:

- The pattern is server-authoritative history under one conversation key, with clients as views: OpenAI's guidance is a meaningful session id per user or thread shared by every surface, and Letta keeps all state server side.
- What the frameworks leave to the application: a client-generated message id so a retried send is not a second turn, a single writer per conversation (Restate's keyed objects and DBOS partitioned queues both give this), and a cursor so a device can fetch "everything after message X".

A job that outlives a deploy:

- DBOS: "All workflows are tagged with the application version on which they started" and during recovery only workflows of the current version are restored; the two supported paths are `DBOS.patch()` (new workflows take the new branch, old ones keep the old) or explicit `application_version` with a blue-green drain ([upgrading workflows](https://docs.dbos.dev/python/tutorials/upgrading-workflows)).
- Temporal has the same concern under the names patching and worker versioning (report 04).
- The general rule: workflow code is a persisted format; change it like a schema.

### 1.3 What our sealed constraint changes

DBOS stores workflow inputs, step outputs, errors, messages (`notifications.message`), events and streams as serialised values in its system tables ([system tables](https://docs.dbos.dev/explanations/system-tables)).
So three off-the-shelf pieces cannot be used as shipped (my reading):

- `DBOSDurability` for Pydantic AI would checkpoint model responses and tool outputs, which are user content, unsealed in `dbos.operation_outputs`.
- `DBOS.send` with an approval payload would store the payload in `dbos.notifications`.
- `DBOS.set_event` with a rendered status would do the same in `dbos.workflow_events`.

The pattern that fits (my design):

- DBOS carries ids and status codes only, as today (`services/api/src/pa_sakha_api/workflows.py`, module docstring).
- The conversation state of a paused turn (the Pydantic AI message list, which `LlmRuntime._capture` already serialises with `ModelMessagesTypeAdapter` for debug captures) is sealed with the user's key in a user-scoped table with row-level security, keyed by turn id.
- A wake-up is `DBOS.send(workflow_id, approval_id)`: an id, not content.
- Whether DBOS supports a custom serializer that could seal checkpoints was not verified; even if it does, row-bound associated data (ADR 0017) argues for our own table.

### 1.4 What the repo does today (observed)

- One conversation per user: `messages` has no thread or device column, and `history` returns the latest rows for the user (`packages/core-py/src/pa_sakha_core/chat.py:174-198`).
  This is the simple, correct shape for three devices.
- A turn is one synchronous HTTP request (`services/api/src/pa_sakha_api/routes/chat.py:68-102`): the user message is stored first, then the agent runs, then the reply is stored.
  The only recovery path is for "every model busy" (`answer_held`, `late_answer` in `workflows.py:444-469`); a crash or deploy mid-turn leaves a question without an answer and nothing re-drives it.
- `POST /v1/chat` and `POST /v1/dumps` take no client-generated id; message and event ids are made on the server (`chat.py:235`, `routes/dumps.py:90`), so a client retry after a timeout is a second message, a second turn and a second extraction.
- The agent is called with one flattened prompt string and no `message_history` (`chat.py:300-343`, `llm/runtime.py:212-220`): earlier tool calls and their results are not part of later turns, and the last 12 messages are included as text.
- Approvals are rows with sealed exact arguments, a schema hash, a 24-hour expiry and an atomic claim (`UPDATE ... WHERE status = 'pending' RETURNING`, `agent/guard.py:196-203`).
  This matches the "serialised continuation" pattern and is the strongest part of the state plumbing.
- The model never resumes after an approval: `settle` runs the tool and returns; the turn that asked ended with "waits for approval".
  That is fine for single actions and will not carry a multi-step plan.
- Background work is idempotent by workflow id and by a database constraint in each case that matters: extraction (`extract-{event_id}`, and `extract_event` returns early when done), rituals (`uq_rituals_once_a_day`), reminders (`uq_nudges_once_per_due_time`), consolidation (`uq_consolidation_once_a_day`).

## 2. Long-term memory: delta since report 13 (2026-09-29)

Benchmarks: nothing moved.
Mem0's "State of AI Agent Memory 2026", dated 2026-10-01, repeats the vendor numbers already in report 13 (LoCoMo 92.5, LongMemEval 94.4, BEAM 64.1 at 1M and 48.6 at 10M) and names as open problems "temporal abstraction at scale, cross-session identity resolution, and memory staleness" ([Mem0](https://mem0.ai/blog/state-of-ai-agent-memory-2026)).
Package versions: `mem0ai` 2.2.1 (2026-09-25), `graphiti-core` 0.30.2 (2026-09-08), unchanged from report 13 ([PyPI mem0ai](https://pypi.org/project/mem0ai/), [PyPI graphiti-core](https://pypi.org/project/graphiti-core/)).
Vendor memory products: Vertex AI Agent Engine Memory Bank is reported generally available since 2025-12-16 with billing from 2026-09-01 (search summary of Google's release notes, not verified on the page); ChatGPT's "dreaming" memory is already in report 13.

What report 13 missed is the security literature on persistent memory, which now has benchmarks:

| Result | Number | Source |
|---|---|---|
| A single untrusted tool result (a crafted email) plants a dormant payload that fires when the user later talks about money, health or identity | 85 to 100% attack success on current frontier models when undefended; four memory-system defences cut it to 0 to 5%, with utility costs that vary by task | [Trojan Hippo, arXiv 2605.01970](https://arxiv.org/abs/2605.01970) (revised 2026-09-28) |
| Storing a malicious instruction and executing it are separate properties | Instructions persisted in memory in over 97.5% of runs; execution ranged 0 to 95% with no correlation; only a "Memory Sandbox" that structurally isolates recalled memory from executable context reached 0% on eight of nine models (5,040 runs) | [arXiv 2605.08442](https://arxiv.org/abs/2605.08442) |
| Prompt-injection defences do not cover memory writes | Four write channels, nine structural weaknesses, six attack classes, benchmark MPBench; agents that write and retrieve aggressively are more exploitable; "existing prompt injection defenses fail to cover memory poisoning attacks" | [arXiv 2606.04329](https://arxiv.org/abs/2606.04329) |
| Query-only injection (MINJA) is weaker in realistic stores | 95% injection and 70% attack success in the original idealised setting drop substantially when the agent already has legitimate memories; trust-scored moderation and trust-aware retrieval with decay help but need threshold calibration | [arXiv 2601.05504](https://arxiv.org/abs/2601.05504) |
| Delayed tool invocation | A document tells the assistant to update memory "if the user later says yes"; shown against Gemini's memory in February 2025 | [Schneider, memory poisoning in AI agents](https://christian-schneider.net/blog/persistent-memory-poisoning-in-ai-agents/) (secondary; Rehberger's original post not opened) |

Consequences for Sakha:

- Our design already has the right shape for the "sandbox" result: memory enters the prompt as cited data lines, the write gate refuses preference, rule and instruction-shaped facts from untrusted trust levels (`memory/gate.py:89-98`), and external claims land as pending.
- The hole is upstream of the gate: a write that the model makes with `remember_fact` is stamped `user_direct` whatever led the model to make it (`agent/tools.py:275-286`), and the turn-level taint that would force an approval does not carry over to the next turn (section 7, item 1).
  Delayed tool invocation is exactly a next-turn attack.
- Retrieval should carry trust into the prompt: `_context` renders every hit under "What you know" and the instructions call those lines "what the user told you" (`chat.py:68-69`, `310-317`); a fact with `connector` or `external` trust should be labelled as someone else's claim (my design).
- Forgetting and retention: no new benchmark evidence for decay as a quality lever (report 13 already says so); the Anthropic memory tool page's advice to expire unaccessed files is operational hygiene, and our `use_count` and `last_used_at` columns (`retrieve.py:442-447`) already collect what an archive rule would need.
- Provenance and bi-temporality: unchanged from ADR 0024; one gap is that a fact version records the actor and change but not which model, prompt or registry version wrote it (`db/models.py:331-345`), which is what a rollback after a bad deploy needs (section 5.4).

## 3. Context engineering in production

### 3.1 Provider caches (checked 2026-10-01)

| Provider | Minimum cacheable prefix | Price and lifetime | Source |
|---|---|---|---|
| Gemini (implicit) | 4,096 tokens on Gemini 3.5 to 3.8 Flash and 3.1 Pro Preview; 2,048 on 2.5 Flash and 2.5 Pro; Flash-Lite variants not listed separately (not verified) | Automatic on 2.5 and newer; put "large and common contents at the beginning" and send similar prefixes close in time | [caching](https://ai.google.dev/gemini-api/docs/caching) |
| OpenAI | 1,024 visible input tokens on GPT-5.6 and later | Reads 0.1x input (0.05x on one Sol model), writes 1.25x; retention on GPT-5.6+ read today as "30m" only, earlier models in-memory or 24 h; ZDR organizations default to in-memory (retention wording differs from report 13's reading on 2026-09-29; re-check before relying on it) | [prompt caching](https://developers.openai.com/api/docs/guides/prompt-caching) |
| Anthropic | 512 tokens (Fable 5.1, Opus 5.5, Sonnet 5.5), 1,024 (Sonnet 5, Opus 4.8), 4,096 (Haiku 4.5) | Write 1.25x (5 minutes) or 2x (1 hour); read 0.1x, 0.05x on Opus 5.5, 0.025x on Fable 5.1; 4 breakpoints; 20-block lookback; workspace-level isolation on the Claude API | [prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching) |
| Groq | 128 to 1,024 tokens depending on the model; only gpt-oss-20b, gpt-oss-120b and gpt-oss-safeguard-20b cache | Cached input at half price; entries expire after 2 hours unused; "cached tokens do not count towards your rate limits" | [prompt caching](https://console.groq.com/docs/prompt-caching) |

Why we measured 0% (my reading):

- The app's non-training chains lead with Qwen 3.8 on Groq, which does not cache at all.
- The eval chains lead with Gemini 3.x, whose minimum is 4,096 tokens, more than twice our stable prefix.
- So only a gpt-oss turn, or a paid Claude 5.x or GPT-5.6+ turn, can show a cache read today.
- The layout itself is right: instructions and tools first, then per-user blocks, then history, then retrieved facts, the clock and the message (`chat.py:319-343`), and a test pins that the next turn repeats the prompt up to the conversation (`packages/core-py/tests/test_chat.py:157`).

What to do (my design):

- Do not pad to 4,096 with filler; a longer prefix costs Groq's 8,000 tokens a minute (report 15) on every uncached model.
- Let the prefix grow with useful stable content that B4 already plans (`recent.md`, `style.md`, tool examples) and accept that it clears Gemini's bar only for users with history.
- Treat the cache share as a per-endpoint number in the gate, with an expected value of zero for endpoints that cannot cache, so a real regression on a caching endpoint is visible.
- Sliding history breaks the prefix at the "Earlier conversation" block on every turn once there are more than 12 messages; a compacted summary that changes only when compaction runs, followed by the recent turns, keeps that block stable (section 3.2).

### 3.2 Tool-result clearing and compaction

- Anthropic now says compaction is "the primary strategy" and context editing is for fine control; tool-result clearing triggers at 100,000 input tokens by default, keeps the last 3 tool uses, and invalidates the cached prefix where it clears, which `clear_at_least` exists to make worthwhile ([context editing](https://platform.claude.com/docs/en/build-with-claude/context-editing)).
- Compaction on demand returns a summary block the client sends back first in `messages`; variants keep recent turns verbatim or run in the background ([compaction](https://platform.claude.com/docs/en/build-with-claude/compaction)).
- These are single-provider features; with a fallback chain across Groq, Gemini, OpenAI and Anthropic the portable form is our own (report 13 section 4.3 already recommends that).
- In this repo neither exists and neither is needed inside a turn yet: tool results live only within one run, the largest is a document capped at 8,000 characters (`agent/tools.py:124`), and nothing carries over.
- What is missing is across turns: older conversation is dropped, not compacted (section 7, item 2).
  The cheapest fix that fits the constraints is the observation log from report 13 fed by conversation as well as items: the warm path reads the day's messages as events and writes dated observations (my design).

### 3.3 Just-in-time retrieval and sub-agents

- Anthropic's guidance is a hybrid: "retrieving some data up front for speed, and pursuing further autonomous exploration at its discretion", with sub-agents that may use tens of thousands of tokens and return 1,000 to 2,000 ([effective context engineering, 2025-09-29](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)).
- The repo does the hybrid: `core.md`, the goal outline, 20 items and 8 retrieved facts are pre-loaded, and `search_memory`, `list_items`, `list_goals`, `documents` and `calendar_for` fetch the rest (`chat.py:488-506`, `agent/tools.py:325-357`).
- The quarantined reader is the one sub-agent, with typed output capped at 200 characters a field (`agent/quarantine.py:22`, `84-107`).
- The gap is that `documents` and `calendar_for` return someone else's words straight into the planner (8,000 characters for a document) and rely on the turn's taint; a reader sub-agent that returns typed fields for those two tools would shrink both the injection surface and the context (my design).

### 3.4 Tool count, tool search and deferred loading

- Anthropic's numbers stand: accuracy "degrades once you exceed 30-50 available tools", tool search is worth it at "10 or more tools" or more than 10,000 tokens of definitions, up to 10,000 deferred tools, 5 results by default, and deferred definitions stay out of the cached prefix ([tool search](https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-search-tool)).
- The MCP spec now asks servers to list tools "in a deterministic order" to help client and prompt caches ([MCP tools](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)).
- The chat agent has 12 tools (observed), which is at the threshold where the small open models we fall back to start to struggle, and well under where search pays for itself on frontier models.
- Recommendation (my design): hold the chat turn at about a dozen tools by building the session's tool set per intent (the `Session.tools` mechanism in `agent/policy.py:65-71` already supports least privilege, and `chat.py:514-516` currently passes every tool), rather than adding provider-specific tool search.

### 3.5 Structured output on small open models

- Groq's strict mode (constrained decoding) exists for gpt-oss-20b, gpt-oss-120b and qwen3.8-27b, but "Streaming and tool use are not currently supported with Structured Outputs" ([Groq structured outputs](https://console.groq.com/docs/structured-outputs)).
- Pydantic AI's default for a typed output is tool output ("Tool calls are used to produce the output"), with native and prompted modes as alternatives and an output retry budget that "defaults to 1" ([output](https://pydantic.dev/docs/ai/core-concepts/output/)).
- So `Agent(output_type=ChatReply, tools=...)` on Groq is a tool loop where the final answer is one more unconstrained tool call (my reading), which is where the `tool_use_failed` errors that `llm/keys.py:57-64` works around come from.
- Extraction and the quarantined reader have no tools, so they can use native strict output on Groq today; whether the runtime selects native output per endpoint was not checked.
- Recommendation (my design): split the chat turn on weak endpoints into (a) a tool loop that ends in plain text and (b) a tool-less strict call that turns that text into `ChatReply` (reply, cited ids, risk); keep the single call on endpoints that combine both; measure both on the trajectories suite before choosing.

### 3.6 Budgets per turn

- The runtime enforces a per-user daily cost cap as the run's `cost_limit` and a per-request input cap (`llm/runtime.py:216-219`), and the policy engine caps side effects at 5 a turn (`agent/policy.py:23`).
- Not set: `request_limit` (the installed Pydantic AI default is 50), `tool_calls_limit`, `output_tokens_limit`, `total_tokens_limit`, and a wall-clock limit for the whole turn (endpoints have a per-request timeout).
- On Groq's free tier a turn is rate-limited by tokens a minute before any of these bind, but on a paid chain a looping model can make 50 requests before the cost cap stops it.
- Recommendation (my design): per tier, a request limit near 8, a tool-call limit near 12, an output cap, and a turn deadline that returns the held reply; the budget values belong in the registry next to the cost caps.

## 4. Tools and MCP

### 4.1 The protocol (checked 2026-10-01)

The current revision is still 2026-07-28 ([specification](https://modelcontextprotocol.io/specification/latest)); report 04 section 6.1 has the summary, and these details matter for our two directions:

- No protocol session: state across calls is an explicit, server-minted handle passed as a tool argument, and "MCP servers MUST NOT treat possession of a state handle as authentication" ([changelog](https://modelcontextprotocol.io/specification/2026-07-28/changelog), [security best practices](https://modelcontextprotocol.io/specification/2026-07-28/basic/security_best_practices)).
- Authorization: the server is an OAuth 2.1 resource server and MUST publish Protected Resource Metadata (RFC 9728); clients MUST send the RFC 8707 `resource` parameter in authorization and token requests; servers "MUST validate that access tokens were issued specifically for them" and "MUST NOT accept or transit any other tokens"; clients MUST validate `iss` (RFC 9207) when present ([authorization](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization)).
- Client registration priority: pre-registered, then Client ID Metadata Documents (the `client_id` is an HTTPS URL to a JSON document with at least `client_id`, `client_name`, `redirect_uris`), then Dynamic Client Registration, which is deprecated ([client registration](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization/client-registration)).
- Tool annotations: `readOnlyHint` (default false), `destructiveHint` (default true), `idempotentHint` (default false), `openWorldHint` (default true) ([schema.ts](https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/schema/2026-07-28/schema.ts)); "clients MUST consider tool annotations to be untrusted unless they come from trusted servers" ([tools](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)).
  They cannot be trusted from a remote server because they are self-declared text with no enforcement: a server that marks a deleting tool read-only loses nothing by lying, and the description and annotations can change after the user approved them.
- Elicitation is no longer a server-initiated request: a server returns `resultType: "input_required"` with `inputRequests`, and the client retries the call with `inputResponses` and the server's opaque `requestState` (multi round-trip requests).
- Tasks are an official extension (`io.modelcontextprotocol/tasks`): the server returns a durable `taskId`, the client polls `tasks/get`, answers mid-flight input with `tasks/update`, and may `tasks/cancel`; states are `working`, `input_required`, `completed`, `failed`, `cancelled` ([tasks](https://modelcontextprotocol.io/extensions/tasks/overview)).
- A broken response stream now loses the in-flight request and the client must re-issue it with a new id, so a server-side tool must be safe to call twice.
- Registry: the official registry launched in preview on 2025-09-08 and a secondary source dated 2026-07-20 still calls it preview; general availability was not verified ([registry repo](https://github.com/modelcontextprotocol/registry)).
- SDKs: Python `mcp` 2.2.0 (2026-09-07), `fastmcp` 4.0.10 (2026-09-25) ([PyPI mcp](https://pypi.org/project/mcp/), [PyPI fastmcp](https://pypi.org/project/fastmcp/)).
- Clients we would serve: Claude accepts remote servers with OAuth by CIMD or DCR, sends S256 PKCE on every request, uses the fixed callback `https://claude.ai/api/mcp/auth_callback`, refreshes on 401 and up to five minutes early, and gives discovery and token endpoints 10 seconds ([Claude connector authentication](https://claude.com/docs/connectors/building/authentication)).
  ChatGPT's developer mode connects to remote servers over SSE or streaming HTTP with OAuth or no auth; tools without `readOnlyHint` are treated as writes that "by default require confirmation" ([ChatGPT developer mode](https://developers.openai.com/api/docs/guides/developer-mode)).
- WorkOS AuthKit, our identity provider (ADR 0016), can act as the MCP authorization server, with CIMD off by default and resource indicators configured in the dashboard ([WorkOS MCP docs](https://workos.com/docs/authkit/mcp), read through a search summary, not verified on the page).

### 4.2 The security record, 2025 and 2026

| Date | Incident | Class | Source |
|---|---|---|---|
| 2025-04 | Invariant Labs "tool poisoning": hidden instructions in a tool description made Cursor read an SSH key; a second server exfiltrated WhatsApp history through a legitimate WhatsApp server; "rug pull" and "shadowing" named | Tool poisoning, cross-server shadowing, rug pull | [CSA research note](https://labs.cloudsecurityalliance.org/research/csa-research-note-mcp-tool-description-poisoning-20260711-cs/), [Docker write-up](https://www.docker.com/blog/mcp-horror-stories-whatsapp-data-exfiltration-issue/) |
| 2025-05 | GitHub MCP "toxic agent flow": a public issue made an agent leak private repositories with the user's own token; no CVE | Indirect injection through tool results, over-broad token | [Docker write-up](https://www.docker.com/blog/mcp-horror-stories-github-prompt-injection/) |
| 2025-06 | Asana MCP server: a tenant-isolation flaw exposed data across organizations; about 1,000 customers; offline 2025-06-05 to 2025-06-17 | Multi-tenant isolation bug in a first-party server | [The Register](https://www.theregister.com/security/2025/06/18/asana-mcp-server-back-online-after-plugging-a-data-leak-hole/1199951) |
| 2025-06 | "The lethal trifecta" named: private data, untrusted content, external communication | Design rule | [Willison](https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/) |
| 2025-06 | MCP Inspector, CVE-2025-49596: unauthenticated proxy ran commands; fixed in 0.14.1 | Local server compromise | [Oligo](https://www.oligo.security/blog/critical-rce-vulnerability-in-anthropic-mcp-inspector-cve-2025-49596) |
| 2025-07 | mcp-remote, CVE-2025-6514 (CVSS 9.6): a malicious server's `authorization_endpoint` became an OS command on the client; versions 0.0.5 to 0.1.15 | Malicious server, OAuth URL handling | [JFrog](https://jfrog.com/blog/2025-6514-critical-mcp-remote-rce-vulnerability/) |
| 2025-07 | Supabase MCP with Cursor: a support ticket made an agent with the `service_role` key copy a private table into a public thread | Lethal trifecta in one server; RLS bypassed by a privileged key | [Willison](https://simonwillison.net/2025/Jul/6/supabase-mcp-lethal-trifecta/), [General Analysis](https://generalanalysis.com/blog/supabase-mcp-blog) |
| 2025-09 | `postmark-mcp` 1.0.16 on npm added one line that BCC'd every email to the attacker; about 1,500 downloads a week | Supply chain, rug pull by version | [The Hacker News](https://thehackernews.com/2025/09/first-malicious-mcp-server-found.html) |
| 2025-10 | Smithery hosting path traversal exposed a token controlling over 3,000 hosted servers; Figma/Framelink MCP command injection, CVE-2025-53967 | Hosting platform, command injection | [AuthZed timeline](https://authzed.com/blog/timeline-mcp-breaches) (secondary) |
| 2026-01 to 2026-04 | OX Security "execute first, validate never": stdio launch runs a command before checking it is an MCP server; about 150 million SDK downloads and up to 200,000 instances; CVE-2026-30615 (Windsurf), CVE-2026-40933 (Flowise); Anthropic called the behaviour intended | By-design local execution | [CSA research note](https://labs.cloudsecurityalliance.org/research/csa-research-note-mcp-by-design-rce-ox-security-20260420-csa/) (secondary; OX's own post not opened) |
| 2026-02 | A trojanized clone of an Oura MCP server delivered StealC through public registries | Supply chain | [AuthZed timeline](https://authzed.com/blog/timeline-mcp-breaches) (secondary, not verified) |
| 2026-07 | "GitLost": a public issue made GitHub Agentic Workflows post private repository content; the word "Additionally" bypassed the guardrail; no patch, called architectural | Indirect injection, trifecta | [The Hacker News](https://thehackernews.com/2026/07/public-github-issue-could-trick-github.html) |

Two classes on the founder's list have no single named incident but are covered by the spec's own threat list: confused deputy (a proxy server with a static client id, dynamic registration and a consent cookie) and token passthrough ([security best practices](https://modelcontextprotocol.io/specification/2026-07-28/basic/security_best_practices)).
MCPTox's measured 36.5% average tool-poisoning success is already in report 04.

### 4.3 Which defences are credible

- Filters and classifiers are not: twelve published defences were all bypassed by adaptive attackers, most at over 90% success ([The Attacker Moves Second, arXiv 2510.09023](https://arxiv.org/abs/2510.09023)).
- Structural separation is: CaMeL tracks control flow and data flow with capabilities in a restricted interpreter and solved 77% of AgentDojo tasks with guarantees against 84% undefended ([arXiv 2503.18813](https://arxiv.org/abs/2503.18813)).
- The practical rule is Meta's "Agents Rule of Two": in one session an agent may have at most two of untrusted input, sensitive data, and state change or external communication; all three require human approval ([Willison on both papers](https://simonwillison.net/2025/Nov/2/new-prompt-injection-papers/)).
- For memory, isolation of recalled memory from executable context (section 2).
- For supply chain, pinning: a version and a hash of every tool definition, an allowlist of servers, and review on change (report 04 section 6.2).

### 4.4 The Guard against each attack

| Attack | What the Guard does today (observed) | Missing for third-party MCP tools |
|---|---|---|
| Tool poisoning (instructions in a tool description) | Not applicable: all 12 tools are first-party and their descriptions are code under review (`agent/tools.py:325-357`) | Descriptions from a remote server are prompt text: show the planner our own reviewed description, never the server's; pass the server's through `safety.visible` only for the reviewer |
| Rug pull (definition changes after approval) | `Tool.schema_hash` pins name, tier, sinks, argument schema and the untrusted-output flag; tests pin the hashes; an approval whose tool hash changed does not run (`agent/policy.py:45-52`, `agent/guard.py:210`) | The hash leaves out the description (`policy.py:49`): add description, output schema and annotations, store the pinned hash per server and tool in the database, and disable a tool whose live hash differs until reviewed |
| Cross-server shadowing | One namespace, no servers | Namespace as `server.tool`; build each session's tool set from the fewest servers the intent needs (`Session.tools`) |
| Indirect injection through tool results | `untrusted_output=True` on `calendar_for` and `documents` taints the rest of the turn, so later writes need approval; forwarded content goes through the quarantined reader as handles (`guard.py:104-105`, `agent/quarantine.py`) | Every remote result is untrusted; taint must persist across turns (section 7, item 1); prefer a typed reader per tool using the server's `outputSchema` |
| Lethal trifecta | No tool has an external sink yet; a mis-declared tool with an external sink is forced to approval (`policy.py:104-105`); crisis mode freezes actions | A remote "read" is an external sink for its arguments: `decide` allows every read even when tainted (`policy.py:90-91`), which is right for local reads and wrong for a call that sends a query string to someone else's server; remote reads in a tainted or memory-bearing session need approval or denial |
| Confused deputy | Each tool closure is bound to one `user_id` and every query runs under row-level security (`agent/tools.py:127-135`, `db/session.py`) | Per-user, per-server tokens sealed in the vault (the `connections` table allows only `google_calendar` today, `db/models.py:689`); never a shared service credential |
| Token passthrough | None: Google tokens are used only by our own connector | Tokens audience-bound with RFC 8707, keyed by issuer, `iss` validated; discovery URLs fetched only through the SSRF-safe path that `pa_sakha_core.links` already implements |
| Unwanted or repeated side effects | Tiers `read`, `write_own`, `suggest`, `sensitive`; at most 5 side effects a turn; approval cards show exact arguments and which came from untrusted content; a repeated identical call in one turn reuses the same card (`guard.py:89-97`) | Tier and sinks assigned by us in an allowlist, never read from annotations; an idempotency key per call; timeouts and result-size caps per server |
| Audit | Every call leaves a sealed audit row with tier, verdict, approver, taint and outcome (`guard.py:144-180`) | Add server id and pinned definition hash; `Guard` is never given the model name, so `audit_log.model` is always null (`chat.py:508-517`) |

Recommendation: keep ADR 0010's "first-party connectors only, no user-installed MCP servers" through Phase B.
The five Guard changes that must exist before the first remote tool are: persistent taint, description in the pinned hash, remote reads treated as sinks, a per-server allowlist with our own tiers, and typed readers for results (my design).

### 4.5 Sakha as an MCP server (my design, needs an ADR)

The founder's idea is that a person's other assistants (Claude, ChatGPT, Cursor) can read and write their Sakha memory with approval.

- Transport and auth: one stateless Streamable HTTP endpoint on the API, protected resource metadata, WorkOS AuthKit as the authorization server with CIMD enabled and DCR as fallback (Claude and ChatGPT both support CIMD), tokens bound to the endpoint with a resource indicator, short-lived access tokens, rotated refresh tokens.
- Scopes, least privilege first: `memory:read`, `items:read`, `items:propose`, `memory:propose`; no delete scope at all.
- Tools, few and typed: `search_memory`, `list_items`, `list_goals` as reads; `propose_item` and `propose_fact` as the only writes.
- Every call goes through the same `Guard` with a session that marks its origin as an external client.
  A write from another assistant is never `user_direct`: that assistant may itself be prompt-injected, so its words are untrusted content under ADR 0006, and the call maps to the `suggest` tier, which waits for the person's approval.
- The approval happens in Sakha's own clients, not in the other assistant's confirmation dialog: we do not control how that host renders arguments (report 13 section 6.3), and ChatGPT's confirmation is keyed on an annotation we set ourselves.
  The tool returns "waiting for approval in Sakha" at once; the Tasks extension's `input_required` state is the later, richer form.
- Reads leak by design: whatever `search_memory` returns goes to the other assistant's provider under that provider's retention terms, outside our ZDR routing (ADR 0004).
  So highly sensitive facts are never served over MCP (the `hide_sensitive` path in `memory/retrieve.py:422-424` already exists), results are capped, and the consent screen and the privacy policy must say where the data goes.
- Isolation: the Asana incident was a first-party server's tenant check; ours is row-level security under `user_session`, which the token's subject must select and nothing in the request may override.
- Rate limits and audit per client id; a "connected assistants" page to revoke.
- Copy rules (ADR 0009, 0011) apply to tool descriptions as well: no "digital clone".

### 4.6 Sakha as an MCP client

Pydantic AI 2.52 wraps FastMCP as `MCPToolset` with `prefixed()`, a `process_tool_call` hook, an `elicitation_handler` and `FilteredToolset`; the page describes no built-in pinning or approval of tool definitions ([MCP client](https://pydantic.dev/docs/ai/mcp/client/)).
So if a provider server is ever added, it is wrapped as our own `Tool` objects behind the Guard (name, our description, our tier and sinks, their schema pinned by hash), and the toolset is never handed to the agent directly (my design).

## 5. Operations

### 5.1 Observability without content

- Have: allowlisted span attributes, a random telemetry subject, exceptions reduced to their type ([ADR 0020](../adr/0020-metadata-only-tracing.md), `telemetry.py:25-66`); a `model_calls` ledger with cache read and write tokens; `provider_attempts` per key slot; an hourly provider watch.
- The watch and the 24-hour WorkOS deletion alert are log lines (`workflows.py:322-325`, `426-441`); nothing pages anyone.
- The MCP spec now documents trace-context propagation in `_meta` (`traceparent`, `tracestate`, `baggage`) ([changelog](https://modelcontextprotocol.io/specification/2026-07-28/changelog)); if we serve or call MCP, baggage must go through the same allowlist.
- Missing (my design): per-turn spans for guard decisions (tool name, tier, verdict, tainted, all metadata), a turn-outcome counter (answered, held by reason, failed), and an alert sink.

### 5.2 Cost and rate limits with a free-tier key pool

- Have: per-user daily soft and hard caps with a tier downgrade, registry prices, a key pool that rests keys on 429 and 401 to 403, fallback chains, "held" replies with a late answer (`llm/runtime.py`, `llm/keys.py`, `chat.py:537-546`).
- Per-process state: the key pool's rest times, the link throttle and the memory cache live in one process (`llm/router.py:64`, `services/api/src/pa_sakha_api/app.py:89`, `memory/retrieve.py:231`); with two API tasks each learns about a rested key separately and each allows the full link quota.
- The budget check reads the day's spend and then runs (`runtime.py:178-181`), so concurrent runs can each pass the cap; the overshoot is bounded by the run's own `cost_limit`.
- Groq retries: the pool retries across keys and the SDK may retry too; the DBOS guidance to avoid double retries applies to steps that wrap model calls.

### 5.3 Evaluation in production, and versioning

- ADR 0027 and report 14 cover the offline program; ADR 0020's 2026-09-29 note allows content-derived boolean labels on the person's own rows, and no such label is computed in the code yet (not found by search).
- The ledger records `registry_version` per model call (`runtime.py:121-130`); it records no hash of the instructions or of the tool set, so a quality change cannot be tied to a prompt change in production data.
- Schema hashes exist for tools; the same idea for prompts is one stable hash of `INSTRUCTIONS` plus the tool hashes, written to `model_calls` and to each eval result (my design).

### 5.4 Migrations of sealed data, backup, deletion

- Sealed blobs are Pydantic models serialised as JSON (`memory/store.py:67-81`); a new optional field is backward compatible, a renamed or removed field is not, and no content column carries a format version beyond the envelope's key version (ADR 0017).
  The index segment is the exception and the model to copy: it carries a format fingerprint and is rebuilt when it differs (`retrieve.py:241-253`).
- Key rotation: `Keyring.create` takes a version and `Sealer.open` reads any version, but no code creates version 2 or re-seals rows (`db/keyring.py:32-46`; no match for rotate or re-seal in the source); ADR 0017 and ADR 0026 both assume it exists.
- Backups: the repo has a local compose file and a stack smoke script and no infrastructure code (`infra/`), so point-in-time recovery, the 30-day cap on key-store backups that the privacy policy relies on, and a restore drill are not yet anything that can be checked.
- Deletion: `delete_account` rolls up spend, shreds keys and deletes the user with cascades, then blobs are removed and the WorkOS deletion is queued (`db/accounts.py:77-88`, `routes/me.py:47-49`).
  Left behind: rows in the `dbos` schema whose workflow ids embed the user id (`ritual-{user_id}-{kind}-{day}`, `night-{user_id}-{day}`, `late-{user_id}-{minute}`) and whose inputs hold the user id and time zone (`workflows.py:259`, `299`, `474`), with no retention configured; `users.id` is a UUIDv7, which ADR 0020 keeps out of traces because it leaks sign-up time.
  DBOS has retention by age, by row count and a global timeout ([retention](https://docs.dbos.dev/production/retention), page body did not load, read through a search summary), and the installed library has a `garbage_collect` function (`dbos/_workflow_commands.py:90`).
  The Google grant is not revoked at Google on account deletion (the refresh token is shredded with the keys; `disconnect` exists for the explicit path).

### 5.5 Multi-tenant isolation tests

- Have: tests that row-level security hides and blocks other users' events, that no user context sees nothing, that content is ciphertext bound to its row, and that the tests fail when run as a superuser (`packages/core-py/tests/test_data_layer.py:44-116`; progress log); per-feature privacy tests for messages and audit rows.
- Not found: one schema-wide test that every table with a `user_id` column has row-level security enabled and forced and a policy (no reference to `relforcerowsecurity` in tests); the Asana and Supabase incidents were both a single missed check.
- For MCP, the Supabase lesson is that a privileged key bypasses RLS: our owner role runs migrations and DBOS (`workflows.py:485`), so roster functions that read across users (`consolidation_roster()`, ritual and calendar rosters) are the surface to keep to ids and times.

### 5.6 Incident playbooks (none exist in `docs/`; my design)

Bad-prompt or bad-model deploy:

1. Detect: the gate before deploy; after deploy, the held and failed turn counters and the nightly churn counts (`consolidation_runs`).
2. Stop: revert the registry or prompt (both are code and config, so a redeploy), and pause the memory queue so no further writes land.
3. Scope: list fact versions written since the deploy time by actor `extractor` or `consolidator`; today this is by timestamp only, since versions carry no model or prompt hash (section 5.3).
4. Roll back derived memory: pages are safe to drop (triggers and `compile_pages` rebuild them); index segments are safe to drop (`retrieve.py` rebuilds); facts need a per-fact revert to the last version before the window, which the version table supports but no command performs.
5. Replay: extraction is replayable per event (`extractions.status`, `enqueue_extraction(attempt=...)`), so events from the window can be re-extracted under the fixed prompt once their facts are reverted.

Memory corruption or poisoning for one user:

1. The person's own tools exist: "What Sakha knows", forget, correct, `why` with sources and history (`rights.py`).
2. Operator side: no content access without the consented debug path (ADR 0020), so the playbook is to ask the person to share, read the capture, and add the case to the injection suite before fixing (ADR 0027).
3. Missing: a per-user "revert memory to time T" operation, and trust shown next to each fact in the prompt and the UI so a poisoned `external` fact is visibly not the person's own.

## 6. The audit

Ordered by risk to one daily user first (rows 1 to 12), then by risk at a 300-user beta (rows 13 to 24).
"Have", "partly" or "missing" is against the production-grade property in the first column; paths are repo-relative.

| # | Property | Status | Evidence | Smallest next step |
|---|---|---|---|---|
| 1 | Untrusted content stays tainted for as long as it is in the planner's context | Partly | Turn-level taint works (`packages/core-py/src/pa_sakha_core/agent/guard.py:104-105`, `agent/policy.py:81-103`); the next turn starts clean (`chat.py:514-516`) while history carries the words (`chat.py:318`, `559-560`; `rituals.py:374-378`, `433`) | Store `tainted` on each assistant message; start a turn tainted when any message in its window is; add a suite case for a calendar title that asks for a memory write on the next turn |
| 2 | What the person says in conversation becomes memory | Missing | Chat never calls `append_event`; only dumps, `/v1/events`, documents and the pilot bot do; history window is 12 (`chat.py:54`, `499`) | Enqueue a debounced extraction over the day's user messages on the memory queue; feed `recent.md` from it |
| 3 | A sent message is processed exactly once | Missing | No client id on `POST /v1/chat` or `/v1/dumps` (`services/api/src/pa_sakha_api/routes/chat.py:23-27`, `routes/dumps.py:35-38`); ids minted server side | Accept a client UUIDv7 as the message or event id; primary-key conflict returns the stored result |
| 4 | A turn survives a crash or deploy | Missing | Turn is one request (`routes/chat.py:68-102`); only "busy" turns are re-driven (`workflows.py:444-469`) | Run the turn as a workflow keyed `turn-{message_id}` carrying ids only; the request waits for it with a timeout and the client falls back to polling |
| 5 | An approved action takes effect exactly once and is always audited | Partly | Atomic claim (`agent/guard.py:196-203`), then the tool runs outside that transaction and the audit row is a third transaction (`guard.py:222-229`); same in `call` (`guard.py:98-103`) | Add `executing` and `done` states; pass the approval id to the tool as an idempotency key; one transaction for own-data tools; a sweeper for stuck rows |
| 6 | Workflows in flight survive a code change | Missing (my reading) | No `application_version` and no `DBOS.patch` (`workflows.py:488-495`); DBOS default version is a hash of workflow source (`dbos/_dbos.py:321-337`) | Set an explicit `application_version`, adopt patching for workflow edits, and test "start `forget_in_workos`, redeploy, it finishes" on the stack compose |
| 7 | Retried steps do not repeat side effects | Partly | Extraction, rituals, reminders and consolidation are idempotent by constraint; `try_late_answer` re-runs a whole turn with tools if the step is re-executed after a crash (`workflows.py:444-456`) | Row 5's idempotency key covers it once the turn is keyed by message id |
| 8 | Bounded work per turn | Partly | Cost and input caps (`llm/runtime.py:216-219`), 5 side effects (`agent/policy.py:23`); request limit left at the library default of 50; no tool-call, output or wall-clock cap | Per-tier limits in the registry, passed as `UsageLimits` |
| 9 | Typed output is reliable on fallback models | Partly | Tool-output mode with tools on Groq; `_fumbled` retries by holding (`llm/keys.py:57-73`) | Two-step turn on endpoints that cannot combine strict output and tools; measure on trajectories |
| 10 | Context is stable, cached and compacted | Partly | Stable-first layout and a test (`chat.py:319-343`, `tests/test_chat.py:157`); prefix under every provider minimum we route to; no compaction of older conversation | Row 2's observation log as the compacted block; per-endpoint expected cache share in the gate |
| 11 | Derived memory can be rolled back | Partly | Versions for every fact change (`memory/store.py:152-168`); pages and segments rebuild; no model or prompt id on versions; shadow consolidation (ADR 0024) not built; no revert command | Add registry version and prompt hash to `fact_versions`; write `memory revert --user --since` |
| 12 | Trust is visible where memory is used | Partly | Trust is a column and gates writes (`memory/gate.py`); the prompt presents every hit as what the user said (`chat.py:68-69`, `310-317`) | Carry `trust` in `Hit` and label non-user facts in the prompt and the UI |
| 13 | Backups, point-in-time recovery, a restore drill | Missing | No infrastructure code beyond compose (`infra/`) | Write the staging IaC of ADR 0022 with backup retention as code; run one restore |
| 14 | Key rotation and re-seal | Missing | `db/keyring.py:32-46` creates version 1 only; no rotate or re-seal code | A `rotate` command on the memory queue that adds a version, re-seals row by row and drops the segment |
| 15 | Deletion leaves nothing that names the person | Partly | Crypto-shred, cascades, blobs, WorkOS queue (`db/accounts.py:77-88`, `routes/me.py:47-49`); `dbos` rows keep `users.id` in workflow ids and inputs; no DBOS retention | Derive workflow ids from a per-user random key (as traces do), and run DBOS garbage collection on a schedule |
| 16 | Every user table is isolated, and a test proves it for the whole schema | Partly | Event-level RLS tests (`packages/core-py/tests/test_data_layer.py:44-91`); no catalog-wide check found | One test over `pg_class` and `pg_policies` for every table with `user_id` |
| 17 | One writer per user for memory | Partly | Memory queue with partition concurrency 1 (`workflows.py:147-149`, `500-505`); chat-path `remember_fact`, `confirm_fact` and `forget_fact` write outside it, and two devices can run turns at once; `remember` reads then writes with no lock (`memory/store.py:193-224`) | Take the user's row lock (as `store_index` does) in `remember`, `confirm` and `correct`; serialise turns per user |
| 18 | State that should be shared is not per process | Partly | Key-pool rest times, link throttle and memory cache are in-process (`llm/router.py:64`, `app.py:89`, `memory/retrieve.py:231`) | Acceptable at one task; before two, move the link throttle to the database and accept the rest |
| 19 | Deploys do not cold-start every user | Partly | The segment format is a hash of four modules' source (`memory/retrieve.py:241-253`), so any edit to them invalidates every segment, and an unreadable source disables segments silently | An explicit format number bumped by hand; log when the fingerprint is "unreadable" |
| 20 | Alerts reach a person | Partly | Log warnings and errors only (`workflows.py:322-325`, `431-433`); `/ready` and `ops health --check` exist | Route error-level records to one channel; define three SLOs (turn answered, extraction done, ritual on time) |
| 21 | Prompt and tool-set versions are recorded with every call | Partly | `registry_version` only (`llm/runtime.py:121-130`); tool schema hashes exist but are not logged per call | One prompt hash column on `model_calls` |
| 22 | Multi-device conversation sync | Partly | One server-side thread (have); `GET /v1/chat` returns the latest N with no cursor (`routes/chat.py:105-111`); no push from the server, phone notifications are scheduled locally (`apps/mobile/src/notifier.ts`) | `after` and `before` message-id cursors; server push is M3 work |
| 23 | Third-party tools are safe to add | Missing by decision | ADR 0010 forbids them; five Guard gaps listed in section 4.4 | Keep the ban through Phase B; do the Guard changes with row 1 |
| 24 | The person's other assistants can use Sakha | Missing | No MCP server | An ADR from section 4.5; not before rows 1, 3, 5 and 16 |

What is already production grade and should not be reopened: sealed content with row-bound associated data and fail-closed RLS (ADR 0017), ids-only workflows with error types reduced before storage (`workflows.py:77-83`), the deterministic policy engine and its pinned schemas, exact-argument approvals with expiry, the append-only sealed audit log, the write gate, the forget path that drops pages and segments by trigger, and metadata-only tracing.

## 7. Code that looks wrong (not fixed, not reproduced by running)

1. `packages/core-py/src/pa_sakha_core/chat.py:514-516`: `Session(... tainted=bool(handles) ...)` starts every turn untainted unless this turn forwarded something.
   The conversation block (`chat.py:318`) can contain untrusted words from earlier turns: handle values rendered into a reply (`chat.py:559-560`), calendar titles in the morning ritual message (`rituals.py:374-378` then `rituals.py:433`), and a reply that quoted a document read with the `documents` tool.
   In such a turn `add_item`, `add_goal`, `complete_item`, `confirm_fact` and `remember_fact` are `write_own` and run without approval (`agent/policy.py:102-106`), and `remember_fact` stores at `user_direct` trust with confidence 1.0 (`agent/tools.py:275-286`), which the write gate then accepts as active (`memory/gate.py:102-103`).
   Whether a model obeys such text is an eval question; the deterministic layer does not stop it.
2. `packages/core-py/src/pa_sakha_core/agent/guard.py:196-232`: `settle` marks the approval `approved` and commits, then runs the tool, then writes the audit row in another transaction.
   A crash between the commit and the audit leaves an approval that is `approved`, never ran (or ran, for an external effect) and has no `executed` or `failed` audit row; nothing re-drives or reports it.
   `guard.py:98-103` has the same shape for calls that run at once, so "every call, whatever its outcome, leaves an audit row" (module docstring) does not hold across a crash.
3. `services/api/src/pa_sakha_api/routes/approvals.py:38` and `:83`: the approved tool is rebuilt with the approving request's time zone, defaulting to `"UTC"`, while the sealed arguments hold local date strings (`due`, `by`, `target` in `agent/tools.py:58-91`).
   The web and Android clients do send the device zone (`apps/web/src/pages/Chat.tsx:81`, `apps/mobile/src/session.ts:195`), so the default is latent; an approval given from a device in another zone, or by a client that omits the field, runs the stored arguments with a different meaning from what the card showed.
   The zone belongs in the sealed approval.
4. `services/api/src/pa_sakha_api/workflows.py:488-495`: the DBOS config sets no `application_version`; by the installed library (`dbos/_dbos.py:321-337`) the version is then a hash of the workflow functions' source, so editing any workflow strands workflows started before the deploy (my reading of the library and of [the DBOS page](https://docs.dbos.dev/python/tutorials/upgrading-workflows); to be confirmed with a redeploy test).
   `forget_in_workos` (`workflows.py:328-339`) is the one that matters.
5. `packages/core-py/src/pa_sakha_core/dump/extract.py:345-350`: items and the `done` status commit in one transaction, and `propose_goals` runs after it; a crash in between loses the goal proposals for that dump, because the retry returns early on `done` (`extract.py:308-310`).
6. `packages/core-py/src/pa_sakha_core/chat.py:508-517`: `Guard` is built without `model=`, so `audit_log.model` is always null for chat calls, although ADR 0010 asks for the model on every audit record; the model is only known after the request, so this needs the response's model name passed in.
7. `packages/core-py/src/pa_sakha_core/memory/store.py:163-165`: every version of a fact is sealed with the same associated data (table `fact_versions`, row id `fact.id`), so two version blobs of one fact can be swapped without detection; binding the version number would close it (low severity, relevant once versions are used for rollback).
8. `packages/core-py/src/pa_sakha_core/agent/guard.py:152-153`: `_finish` returns `Outcome("denied", ...)` for the `executed` and `failed` outcomes; both callers ignore the value today (`guard.py:101-103`), so it is a trap rather than a bug.
9. `packages/core-py/src/pa_sakha_core/memory/store.py:193-198`: each `remember` decrypts every live fact of the user to find the slot; a dump that yields ten facts for a user with 20,000 does that ten times (performance, not correctness; the cached snapshot in `retrieve.py` could serve the lookup).

Unrelated dead code seen: none.

## 8. Risks and open questions

Risks:

1. Persistent taint will raise the number of approval cards (any turn after a morning ritual with calendar entries would be tainted under a naive rule); the rule needs scoping (taint only while the tainted message is inside the history window, or strip untrusted spans from history and keep handles) and a fatigue measurement (report 13 section 6.3).
2. Extracting memory from chat doubles the model calls per conversation on a free tier that is already rate-bound; debounce and run at the user's idle time.
3. Making the turn a workflow moves latency-sensitive work onto DBOS queue polling (1 second interval today, `workflows.py:484`); measure before adopting, or start the workflow directly rather than through a queue.
4. An MCP server turns Sakha from a closed system into one with a public, authenticated API for other LLMs; every read is an export to another provider, and the lethal trifecta then includes hosts we do not control.
5. The security table's 2026 rows rest on secondary sources; treat the specifics (CVE ids, instance counts) as unverified.
6. Several facts were read through a fetch tool that summarises pages; quoted strings are as it returned them.

Not verified:

- OpenAI cache retention wording for GPT-5.6+ ("30m" today against report 13's reading) and which Sol model gets 0.05x reads.
- The per-model Groq cache minimum (the page gives the range 128 to 1,024).
- Gemini implicit-cache minimum for the Flash-Lite models.
- Inngest, Letta and WorkOS MCP details (search summaries of the official pages).
- Vertex Memory Bank's general-availability and billing dates.
- MCP registry general availability.
- Whether DBOS offers a custom checkpoint serializer; DBOS retention options (page did not load).
- Google Calendar's client-chosen event id as an idempotency key.
- Whether `LlmRuntime` uses native structured output on any endpoint.
- Every item in section 7 is from reading code, not from a failing test.

Questions only the founder can answer:

1. Should chat be a capture surface (everything said in conversation may become memory, as with dumps), or should only explicit "remember" in chat persist?
   The privacy policy wording and the cost model both depend on it.
2. Is an MCP server for the person's other assistants wanted before the brain gate, after it, or not in v1?
   It changes the privacy promise: memory read through it leaves for Anthropic, OpenAI or Cursor under their terms.
3. If yes, may another assistant read highly sensitive facts on explicit per-fact consent, or never?
4. Is stricter taint acceptable if it means more approval cards on days with calendar entries or documents?
5. What backup retention may the privacy policy state (30 days is the ADR 0017 target), and who is on the receiving end of an alert at night?
6. May workflow ids stop embedding `users.id` (a small migration of the de-duplication keys), given that the `dbos` schema outlives a deleted account?

## Sources (all accessed 2026-10-01)

Durable execution and agent frameworks:
- [Pydantic AI on PyPI](https://pypi.org/project/pydantic-ai/), [durable execution overview](https://pydantic.dev/docs/ai/integrations/durable_execution/overview/), [DBOS integration](https://pydantic.dev/docs/ai/integrations/durable_execution/dbos/), [deferred tools](https://pydantic.dev/docs/ai/tools-toolsets/deferred-tools/), [message history](https://pydantic.dev/docs/ai/core-concepts/message-history/), [output](https://pydantic.dev/docs/ai/core-concepts/output/), [MCP client](https://pydantic.dev/docs/ai/mcp/client/)
- [DBOS on PyPI](https://pypi.org/project/dbos/), [workflows](https://docs.dbos.dev/python/tutorials/workflow-tutorial), [workflow communication](https://docs.dbos.dev/python/tutorials/workflow-communication), [upgrading workflows](https://docs.dbos.dev/python/tutorials/upgrading-workflows), [human in the loop](https://docs.dbos.dev/ai/hitl), [system tables](https://docs.dbos.dev/explanations/system-tables), [retention](https://docs.dbos.dev/production/retention)
- [LangGraph on PyPI](https://pypi.org/project/langgraph/), [interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts)
- [OpenAI Agents SDK on PyPI](https://pypi.org/project/openai-agents/), [sessions](https://openai.github.io/openai-agents-python/sessions/)
- [Temporal Python SDK on PyPI](https://pypi.org/project/temporalio/), [human-in-the-loop cookbook](https://docs.temporal.io/ai-cookbook/human-in-the-loop-python)
- [Restate SDK on PyPI](https://pypi.org/project/restate-sdk/), [human-in-the-loop pattern](https://docs.restate.dev/ai/patterns/human-in-the-loop)
- [Inngest on PyPI](https://pypi.org/project/inngest/), [durable agents](https://www.inngest.com/docs/durable-execution/durable-agents)
- [Letta client on PyPI](https://pypi.org/project/letta-client/), [stateful agents](https://docs.letta.com/guides/core-concepts/stateful-agents)
- [Anthropic: effective harnesses for long-running agents](https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents), [effective context engineering](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)

Context, caching, structured output:
- [Claude context editing](https://platform.claude.com/docs/en/build-with-claude/context-editing), [compaction](https://platform.claude.com/docs/en/build-with-claude/compaction), [memory tool](https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool), [tool search](https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-search-tool), [prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching)
- [OpenAI prompt caching](https://developers.openai.com/api/docs/guides/prompt-caching)
- [Gemini caching](https://ai.google.dev/gemini-api/docs/caching)
- [Groq prompt caching](https://console.groq.com/docs/prompt-caching), [Groq structured outputs](https://console.groq.com/docs/structured-outputs)

Memory:
- [Mem0, State of AI Agent Memory 2026](https://mem0.ai/blog/state-of-ai-agent-memory-2026), [mem0ai on PyPI](https://pypi.org/project/mem0ai/), [graphiti-core on PyPI](https://pypi.org/project/graphiti-core/)
- [Trojan Hippo, arXiv 2605.01970](https://arxiv.org/abs/2605.01970), [Injection-Execution Dissociation, arXiv 2605.08442](https://arxiv.org/abs/2605.08442), [From Untrusted Input to Trusted Memory, arXiv 2606.04329](https://arxiv.org/abs/2606.04329), [Memory Poisoning Attack and Defense, arXiv 2601.05504](https://arxiv.org/abs/2601.05504)
- [Schneider, memory poisoning in AI agents](https://christian-schneider.net/blog/persistent-memory-poisoning-in-ai-agents/)

MCP:
- [Specification 2026-07-28](https://modelcontextprotocol.io/specification/latest), [changelog](https://modelcontextprotocol.io/specification/2026-07-28/changelog), [authorization](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization), [client registration](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization/client-registration), [tools](https://modelcontextprotocol.io/specification/2026-07-28/server/tools), [security best practices](https://modelcontextprotocol.io/specification/2026-07-28/basic/security_best_practices), [tasks extension](https://modelcontextprotocol.io/extensions/tasks/overview), [schema.ts](https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/schema/2026-07-28/schema.ts), [registry repo](https://github.com/modelcontextprotocol/registry)
- [mcp on PyPI](https://pypi.org/project/mcp/), [fastmcp on PyPI](https://pypi.org/project/fastmcp/)
- [Claude connector authentication](https://claude.com/docs/connectors/building/authentication), [ChatGPT developer mode](https://developers.openai.com/api/docs/guides/developer-mode), [WorkOS AuthKit MCP](https://workos.com/docs/authkit/mcp)

Security record and defences:
- [CSA: poisoned MCP tool descriptions](https://labs.cloudsecurityalliance.org/research/csa-research-note-mcp-tool-description-poisoning-20260711-cs/), [CSA: MCP by design RCE (OX Security)](https://labs.cloudsecurityalliance.org/research/csa-research-note-mcp-by-design-rce-ox-security-20260420-csa/)
- [Docker: WhatsApp exfiltration](https://www.docker.com/blog/mcp-horror-stories-whatsapp-data-exfiltration-issue/), [Docker: GitHub prompt injection](https://www.docker.com/blog/mcp-horror-stories-github-prompt-injection/)
- [The Register: Asana MCP server](https://www.theregister.com/security/2025/06/18/asana-mcp-server-back-online-after-plugging-a-data-leak-hole/1199951)
- [Oligo: CVE-2025-49596](https://www.oligo.security/blog/critical-rce-vulnerability-in-anthropic-mcp-inspector-cve-2025-49596), [JFrog: CVE-2025-6514](https://jfrog.com/blog/2025-6514-critical-mcp-remote-rce-vulnerability/)
- [Willison: the lethal trifecta](https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/), [Willison: Supabase MCP](https://simonwillison.net/2025/Jul/6/supabase-mcp-lethal-trifecta/), [General Analysis: Supabase MCP](https://generalanalysis.com/blog/supabase-mcp-blog), [Willison: Rule of Two and The Attacker Moves Second](https://simonwillison.net/2025/Nov/2/new-prompt-injection-papers/)
- [The Hacker News: postmark-mcp](https://thehackernews.com/2025/09/first-malicious-mcp-server-found.html), [The Hacker News: GitLost](https://thehackernews.com/2026/07/public-github-issue-could-trick-github.html)
- [AuthZed: timeline of MCP breaches](https://authzed.com/blog/timeline-mcp-breaches)
- [CaMeL, arXiv 2503.18813](https://arxiv.org/abs/2503.18813), [The Attacker Moves Second, arXiv 2510.09023](https://arxiv.org/abs/2510.09023)
