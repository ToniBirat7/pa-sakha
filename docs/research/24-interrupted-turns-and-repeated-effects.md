# 24. Interrupted turns and repeated effects (delta on report 19)

Checked 2026-10-01.
Scope: what should happen when the process dies in the middle of a chat turn, and how to keep the second attempt from repeating what the first one already did.
A delta on [report 19](19-agent-state-and-production.md) (section 1, durable agent state, and section 6, the audit, rows 3, 4, 5 and 7) and on [ADR 0030](../adr/0030-turn-state-that-survives.md); what they say is not repeated unless a page changed or a detail matters here.
Every external fact was read on the linked page on 2026-10-01 through a fetch tool that returns the page as text and answers from it, so a quoted sentence is worth one look by eye before a decision rests on it.
"(observed)" marks something read in this repository on 2026-10-01, "(my reading)" a conclusion of mine, "(my calculation)" arithmetic of mine, and "(my recommendation)" advice.
Code was read at commit 0d18c87, and the plan under review was committed as bd8eb3c while this was written (migration `0028_unanswered_turns.py`, and edits to `chat.py`, `agent/tools.py` and `workflows.py`); section 6 reviews that commit, which matches the working-tree draft read earlier in the day.
Library versions are those of report 19 section 1.1; the lock file holds `dbos` 3.1.0 and `pydantic-ai-slim` 2.50.0 (observed).
No eval, test or model call was run for this report, no key or `.env` was read, and no file in the repository was changed.

## Short answer

1. Every durable engine recovers an agent the same way: it records each model response and each tool result as a step, and after a crash it replays the recorded steps and runs only the unfinished one again; none of them re-asks the model for a step that finished ([DBOS](https://docs.dbos.dev/python/tutorials/workflow-tutorial), [Temporal](https://docs.temporal.io/develop/python/integrations/openai-agents), [Restate](https://docs.restate.dev/ai/patterns/durable-agents), [LangGraph](https://docs.langchain.com/oss/python/langgraph/functional-api)).
2. The price is that the model's words and the tool arguments sit in the engine's own store, and each engine's encryption hook is one process-wide codec, not a per-user sealed row ([DBOS system tables](https://docs.dbos.dev/explanations/system-tables), [Temporal payload codec](https://docs.temporal.io/payload-codec)); so report 19's "extend, do not adopt" still holds (my reading).
3. The plan (a sweep that re-runs the whole turn from the stored message) is the reconciler pattern, and it is the right size for a turn that is one request: confirm it, with the changes below (my recommendation).
4. A re-run asks the model again, so nothing the model produces is stable across it: not the tool-call id, not the wording of a title, not the order of calls; the only stable key is the stored user message id (my reading; [Pydantic AI `RunContext`](https://pydantic.dev/docs/ai/api/pydantic-ai/tools/), [Claude tool use](https://platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls)).
5. Every reaper documented says the same thing about slow but live work: the rescue age must exceed the longest run, or the job runs again "potentially alongside an existing execution attempt" ([River](https://riverqueue.com/docs/maintenance-services), [Oban](https://oban.hexdocs.pm/Oban.Lifeline.html), [SQS](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-visibility-timeout.html)).
6. No lease or heartbeat is needed here if a live turn is given a wall-clock deadline shorter than the sweep's five minutes, and the reply is fenced by a unique "reply to this message" key; today a live turn has no such deadline (observed), so the five-minute rule is an assumption, not a guarantee (my recommendation).
7. A time window plus exact normalised match is defensible as a visible "already on the list", and it is what no surveyed product does silently; but it is not idempotency: it misses a re-run that words the title differently, and a ten-minute window is shorter than the re-run can be late (my reading, my calculation).
8. The deterministic fix is to stamp the turn id on what a turn writes (items, approval cards, questions), and when the dead attempt already wrote something, to re-run with read-only tools and tell the person what was done (my recommendation).
9. The sweep as committed (bd8eb3c) has four gaps worth closing: a re-run that ends without an answer says nothing and can never be tried again under the same workflow id; a proactive message after the lost one hides it from the sweep; the re-run drops the latest earlier message from its prompt; and an old or forwarded crisis message would get "please send it again" (my reading, section 6).
10. Chat products show a lost send on the message itself with a retry ("Not Delivered", "Try Again"), and AI chat stacks resume or poll; the web page here polls only after a "held" reply, so a late answer to a lost turn appears only on reload (observed, section 5).

## 1. How engines and frameworks recover an interrupted agent run

### 1.1 What is recorded, what is run again, where the content lands

| System | What is checkpointed | What runs again after a crash | What it says about effects | Where model output and tool arguments are stored | Source |
|---|---|---|---|---|---|
| DBOS | Workflow inputs, each step's output and error | The workflow function from the top; a finished step returns its stored output, the unfinished one runs again: "Steps are tried at least once but are never re-executed after they complete." | "Steps should be idempotent, meaning it should be safe to retry them multiple times."; a database transaction step is the exception: "Transactions commit exactly once." | `dbos.workflow_input.inputs`, `dbos.operation_outputs.output` and `error`, `dbos.notifications.message`, `dbos.workflow_events.value`, `dbos.streams.value`, each "serialized"; default "serialized with `pickle` then Base64-encoded", with an optional custom serializer set in the config | [workflows](https://docs.dbos.dev/python/tutorials/workflow-tutorial), [architecture](https://docs.dbos.dev/architecture), [system tables](https://docs.dbos.dev/explanations/system-tables), [contexts](https://docs.dbos.dev/python/reference/contexts) |
| Pydantic AI on DBOS | "the capability routes model requests and MCP communication through DBOS steps"; `DBOSAgent` "will be removed in v3", new code uses `DBOSDurability` | "all your workflows will automatically resume from the last completed step" | "Custom tool functions and event stream handlers registered on the agent directly or through another capability are **not automatically wrapped** by DBOS."; "a handler may run more than once if the workflow recovers before its step is checkpointed, so keep its side effects idempotent." | "Every workflow input and step output is durably stored in the system database."; keep them "under ~2 MB" | [Pydantic AI DBOS](https://pydantic.dev/docs/ai/integrations/durable_execution/dbos/) |
| Temporal | Every activity's arguments and result, in the workflow's event history | The workflow code is replayed against the history; an activity that did not finish is run again: "if an activity fails part-way through it is restarted from the beginning." | "Temporal recommends that Activities be idempotent."; "Temporal guarantees that the Activity will be observed as completed exactly once. However, the Activity may be executed multiple times."; the key to use is "a combination of the Workflow Run ID and the Activity ID" | "Temporal stores every payload it records in the workflow execution event history", capped "at 2MB by default"; with a payload codec "You maintain all the encryption keys, and the Temporal Server sees only encrypted data." | [activity definition](https://docs.temporal.io/activity-definition), [Pydantic AI Temporal](https://pydantic.dev/docs/ai/integrations/durable_execution/temporal/), [payload codec](https://docs.temporal.io/payload-codec) |
| Pydantic AI on Temporal | "model requests, tool calls, and MCP server communication are routed through Temporal activities."; the agent loop is workflow code | As Temporal: "Temporal saves key inputs and decisions, allowing a re-started program to pick up right where it left off." | "a handler may run more than once if an activity retries, so keep its side effects idempotent."; activity names "should not be changed once the durable agent has been deployed to production as this would break active workflows." | The event history, as above; "use a payload codec to protect history" | [Pydantic AI Temporal](https://pydantic.dev/docs/ai/integrations/durable_execution/temporal/) |
| OpenAI Agents SDK on Temporal | The agent loop, tool selection and handoffs run inside the workflow, "while model calls run as Activities."; tools that do I/O are wrapped: "Use `activity_as_tool` for HTTP calls, database access, file system work, or other I/O." | Model calls "retry durably and are not repeated during Workflow replay." | Inherits Temporal's at-least-once activities; the page gives no extra idempotency advice | An activity result "is stored in Workflow history unless you protect payloads with a codec." | [Temporal OpenAI Agents integration](https://docs.temporal.io/develop/python/integrations/openai-agents) |
| LangGraph | "A checkpoint is a snapshot of the graph state saved at each super-step."; inside a node or entrypoint, each task's result | "the code does **NOT** resume from the **same line of code** where execution stopped."; "replay starts at the beginning of the **entrypoint** while LangGraph restores completed" task results; a failed node's finished siblings are kept as pending writes | "A **task** that started but did not finish may run again on that resume, so design side effects to be idempotent. **Use idempotency keys or verify existing results** to avoid unintended duplication." | The checkpointer's database; "Checkpointers can optionally encrypt all persisted state" with `EncryptedSerializer`, which reads one AES key from `LANGGRAPH_AES_KEY` | [functional API](https://docs.langchain.com/oss/python/langgraph/functional-api), [checkpointers](https://docs.langchain.com/oss/python/langgraph/checkpointers) |
| Restate | "every step is recorded in a journal"; "Every LLM call and tool execution is wrapped in `ctx.run()` for durability." | "Completed steps are replayed from the journal (no re-execution)"; "Execution resumes from the first incomplete step" | The agent page claims "Side effects are executed exactly once."; the SDK page says "Failures in `ctx.run` are treated the same as any other handler error. Restate will retry it", so a step cut short runs again (my reading) | "every LLM response is saved in the Restate Server and replayed during recovery"; a journal entry is JSON by default, or a custom serializer | [durable agents](https://docs.restate.dev/ai/patterns/durable-agents), [durable steps](https://docs.restate.dev/develop/python/durable-steps), [durable execution](https://docs.restate.dev/concepts/durable_execution) |
| Inngest | Each step's result, keyed by a hash of the step id: "Inngest saves it in the run's state store." | "Inngest resumes a run by replaying your handler and returning saved step results, so completed work does not run again."; a step that threw runs again while attempts remain | Event ids de-duplicate a trigger "for a 24 hour period"; a function may also set an idempotency key | Inngest's state store, outside the application; with the encryption middleware "Only encrypted data is sent to Inngest servers: encryption and decryption happen within your infrastructure." | [how functions are executed](https://www.inngest.com/docs/learn/how-functions-are-executed), [idempotency](https://www.inngest.com/docs/guides/handling-idempotency), [encryption middleware](https://www.inngest.com/docs/features/middleware/encryption-middleware) |
| AWS Step Functions | Standard: "Execution state internally persists between state transitions."; Express: it does not | Standard workflows "follow an *exactly-once* model, where your tasks and states are never run more than once, unless you have specified `Retry` behavior"; asynchronous Express is at-least-once, synchronous Express at-most-once | Express is "better suited for orchestrating **idempotent** actions" | Standard: execution history kept by the service, "removed after 90 days"; Express: CloudWatch Logs if enabled | [choosing workflow type](https://docs.aws.amazon.com/step-functions/latest/dg/choosing-workflow-type.html) |
| AWS Lambda durable functions | Steps and waits, as checkpoints | "During replay, your code runs from the beginning but skips over completed checkpoints, using stored results instead of re-executing completed operations." | "Don't rename steps or change their behavior in ways that break replay."; the page that states step retry semantics was not read | Checkpoints held by the Lambda service; a page titled "Encrypting AWS Lambda durable execution data" exists and was not read | [durable functions](https://docs.aws.amazon.com/lambda/latest/dg/durable-functions.html), [best practices](https://docs.aws.amazon.com/lambda/latest/dg/durable-best-practices.html) |
| Amazon Bedrock AgentCore Runtime | Nothing per step on the page read: a session is kept alive or ended by a health ping | Not described: "A session in idle state (`\"Healthy\"`) for 15 minutes gets automatically terminated. A session returning `\"HealthyBusy\"` remains alive beyond the idle timeout." | None on the page read; liveness is the agent's own report, which is a heartbeat (my reading) | The agent's own process and whatever store it writes to | [long-running agents](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-long-run.html) |
| Cloudflare Workflows and Agents | The value each `step.do()` returns: "A non-stream `step.do()` return value can persist up to 1 MiB (2^20 bytes)."; an Agent's schedules "survive agent restarts and are persisted to SQLite." | "Workflows may hibernate and lose all in-memory state", so nothing outside a step survives; a step is "a self-contained, individually retryable component" | "Because a step might be retried multiple times, your steps should (ideally) be idempotent." | Workflow state held by Cloudflare; the Agent's SQLite on its Durable Object; encryption was not looked up | [rules of Workflows](https://developers.cloudflare.com/workflows/build/rules-of-workflows/), [schedule tasks](https://developers.cloudflare.com/agents/api-reference/schedule-tasks/) |

Pydantic AI lists Temporal, DBOS, Prefect, Restate and AWS Lambda as co-maintained integrations, and says "Durability is not storage" ([overview](https://pydantic.dev/docs/ai/integrations/durable_execution/overview/)).
LangGraph's three durability modes (`exit`, `async`, `sync`) are in report 19's sources by name only; the page that defined them now shows a persistence overview, so their definitions were not verified today (see the last section).

### 1.2 What this means for a sealed store

- The engines differ in vocabulary and agree in mechanism: the model's response is a recorded step, so a resumed run sees the same tool calls with the same ids and arguments, and only the one step that was in flight can run twice (my reading of the table).
- That is the property the plan under review does not have: it calls the model again, so the second attempt is a new plan, not a replay.
- Getting that property means storing the model's output and the tool arguments per step, and every engine stores them in its own tables or service.
- Each engine's protection is a codec for the whole process: DBOS takes one `serializer` in its config, LangGraph one AES key from the environment, Temporal one payload codec, Inngest one middleware.
- The installed DBOS `Serializer` has two methods, `serialize(data)` and `deserialize(serialized_data)`, with no user or row in their signature (observed in `dbos/_serialization.py`, 3.1.0).
- So a codec cannot pick the user's data key or bind the blob to a row id the way `Sealer.seal(table, row_id, content)` does without smuggling the user id into every payload, and it would run inside the engine's synchronous path while the keyring is reached through an async session (my reading).
- This answers report 19's open item "Whether DBOS offers a custom checkpoint serializer": it does, and it does not change the conclusion of [ADR 0017](../adr/0017-envelope-encryption-and-crypto-shred-scope.md) and report 19 section 1.3 that paused or journalled content belongs in our own row-level-secured tables (my reading).
- If step-level resume is ever wanted, the shape that fits is our own journal: a sealed per-user row per finished model response, keyed by turn id and step number, with DBOS carrying the turn id only (my reading; not recommended now, section 7).

## 2. Sweepers, leases and visibility timeouts

### 2.1 The reaper pattern and its one rule

| System | What it does to work that stopped | The rule about slow but live work | Source |
|---|---|---|---|
| Amazon SQS | A received message is hidden for the visibility timeout; "If you don't delete it before the timeout expires, the message becomes visible again in the queue and can be retrieved by another consumer." | Default 30 seconds; "Implement a heartbeat mechanism to periodically extend the visibility timeout"; "there's no absolute guarantee that a message won't be delivered more than once during the visibility timeout period." | [visibility timeout](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-visibility-timeout.html) |
| Celery on Redis | "If a task isn't acknowledged within the Visibility Timeout the task will be redelivered to another worker and executed."; default 1 hour | A task longer than the timeout "will be executed again, and again in a loop." | [Celery Redis broker](https://docs.celeryq.dev/en/stable/getting-started/backends-and-brokers/redis.html) |
| Oban (Postgres) | Lifeline "periodically rescues orphaned jobs, i.e. jobs that are stuck in the `executing` state because the node was shut down before the job could finish."; 1 hour by default, checked once a minute | "This plugin may transition jobs that are genuinely `executing` and cause duplicate execution." | [Oban Lifeline](https://oban.hexdocs.pm/Oban.Lifeline.html) |
| River (Postgres) | "The rescuer looks for 'stuck' jobs and either enqueues them to be reworked, or discards them if they've hit their maximum allowed attempts." | The rescue age "Must be greater than `JobTimeout`", and jobs still running after it "will be rescheduled to run again, potentially alongside an existing execution attempt for the same job." | [River maintenance services](https://riverqueue.com/docs/maintenance-services) |
| Temporal | The server does not see a dead worker: it "relies on the Start-To-Close Timeout to force Activity retries." | "For _long-running_ Activities, we recommend using a relatively short Heartbeat Timeout and a frequent Heartbeat. That way if a Worker fails it can be handled in a timely manner." | [detecting activity failures](https://docs.temporal.io/encyclopedia/detecting-activity-failures) |
| DBOS | "In single-node deployments, this happens automatically at startup when DBOS scans for incomplete (PENDING) workflows."; a workflow that keeps crashing its process stops after `max_recovery_attempts`, which "acts as a dead letter queue" | Recovery is by process start or by Conductor, not by age, so a live workflow is not re-driven | [architecture](https://docs.dbos.dev/architecture), [decorators](https://docs.dbos.dev/python/reference/decorators) |
| Transactional outbox | The effect to perform is written in the same transaction as the state change, and a relay performs it later | "The Message relay might publish a message more than once.", so "a message consumer must be idempotent, perhaps by tracking the IDs of the messages that it has already processed." | [microservices.io](https://microservices.io/patterns/data/transactional-outbox.html) |

Postgres gives the queue primitive both Postgres-backed tools above build on: with `SKIP LOCKED`, "any selected rows that cannot be immediately locked are skipped", which "can be used to avoid lock contention with multiple consumers accessing a queue-like table" ([SELECT](https://www.postgresql.org/docs/current/sql-select.html)).

### 2.2 When a lease or heartbeat is needed

- The rule every row states: a reaper that judges by age is correct only while the age threshold is longer than the longest live run; past that it starts a second copy beside the first.
- There are two ways to make it hold: bound the run (a timeout shorter than the threshold), or let the run prove it is alive (a heartbeat that renews a lease), which is what Temporal and SQS recommend for work whose length is not known in advance.
- A heartbeat buys faster detection for long work: with a 30-second heartbeat a dead three-hour job is seen in 30 seconds, not in three hours (my reading of the Temporal page).
- A timeout alone is still not a correctness guarantee: a process can pause "at _any point_, including the point that is maximally inconvenient for you (between the last check and the write operation)", and the fix is a fencing check at the write, where the store rejects the late writer ([Kleppmann, 2016](https://martin.kleppmann.com/2016/02/08/how-to-do-distributed-locking.html)).
- So the complete recipe is three parts: a bound or a lease so the reaper rarely fires on live work, a fence at the final write so a late writer loses, and idempotent effects for what the loser did before it lost (my reading).
- Sweeper against workflow-per-request: a workflow per request moves the "who is running this" record into the engine and gets recovery at process start for free, at the cost of queue latency on every turn and of the engine holding step outputs; a sweeper keeps the fast path a plain request and pays only when something died (my reading; report 19 section 8 risk 3 has the latency concern).
- For the sweep itself DBOS already gives single delivery: "Each time a schedule fires, its workflow is executed by exactly one worker process.", keyed by "a concatenation of the schedule name and the scheduled time" ([scheduled workflows](https://docs.dbos.dev/python/tutorials/scheduled-workflows)), and "if a workflow is called multiple times with the same ID, it executes only once" ([workflows](https://docs.dbos.dev/python/tutorials/workflow-tutorial)).

## 3. Making tool effects idempotent

### 3.1 What an idempotency key does on a retry

| Source | What it says |
|---|---|
| [Stripe API](https://docs.stripe.com/api/idempotent_requests) | "Stripe's idempotency works by saving the resulting status code and body of the first request made for any given idempotency key, regardless of whether it succeeds or fails. Subsequent requests with the same key return the same result, including `500` errors." |
| [Stripe API](https://docs.stripe.com/api/idempotent_requests) | "The idempotency layer compares incoming parameters to those of the original request and errors if they're not the same to prevent accidental misuse."; keys can be pruned "after they're at least 24 hours old"; "We save results only after the execution of an endpoint begins." |
| [Stripe blog, Brandur Leach, 2017-02-22](https://stripe.com/blog/idempotency) | The three failures a key covers: "The initial connection could fail", "The call could fail midway while the server is fulfilling the operation, leaving the work in limbo", and "The call could succeed, but the connection break before the server can tell its client about it." |
| [AWS Builders' Library, Malcolm Featonby](https://aws.amazon.com/builders-library/making-retries-safe-with-idempotent-APIs/) | A retry with the same client token gets a response that "will have the same meaning as the first response"; different parameters under the same token get "a validation error indicating a parameter mismatch"; the token and the change must be recorded as one "atomic, consistent, isolated, and durable (ACID) operation." |
| [IETF draft](https://datatracker.ietf.org/doc/draft-ietf-httpapi-idempotency-key-header/) | `draft-ietf-httpapi-idempotency-key-header-07`, last revised 2025-10-15, listed as expired and archived; only its abstract was read. |
| [Temporal](https://docs.temporal.io/activity-definition) | The key for an external call is workflow run id plus activity id, "guaranteed to be consistent across retry attempts but unique among Workflow Executions", and it is "enforced by the service you are calling from your Activity, not by the Activity itself." |
| [Todoist API](https://developer.todoist.com/api/v1/) | "Command idempotency: Todoist will not execute a command that has same UUID as a previously executed command."; the page describes no check for a task with the same content. |
| [Google Calendar API](https://developers.google.com/workspace/calendar/api/v3/reference/events/insert) | A client may choose the event id ("the ID must be unique per calendar"), but "we cannot guarantee that ID collisions will be detected at event creation time", so it is weaker than a true idempotency key (this settles report 19's "not verified" on this point as: usable, not guaranteed). |

Three properties of the Stripe model matter for a re-run (my reading):

- The key names the request, not its content: the same key always returns the first result, whatever the first result was.
- The same key with different content is an error, not a second effect.
- The record of the key and the effect must commit together; DBOS states the same for its own transaction steps ("Transactions commit exactly once"), and for us it means the effect row carries the key in the same transaction that writes it.

### 3.2 What "exactly once" means in each engine's own words

- Temporal: "observed as completed exactly once. However, the Activity may be executed multiple times." ([activity definition](https://docs.temporal.io/activity-definition)).
- DBOS: "Steps are tried at least once but are never re-executed after they complete." ([workflows](https://docs.dbos.dev/python/tutorials/workflow-tutorial)).
- Step Functions Standard: exactly-once "unless you have specified `Retry` behavior" ([choosing workflow type](https://docs.aws.amazon.com/step-functions/latest/dg/choosing-workflow-type.html)).
- Restate: "Side effects are executed exactly once." on the agent page, beside "Restate will retry it" for a failed `ctx.run` on the SDK page ([durable agents](https://docs.restate.dev/ai/patterns/durable-agents), [durable steps](https://docs.restate.dev/develop/python/durable-steps)).
- In all four, "exactly once" is exactly-once recording of a result; the effect itself is at least once unless the thing being called de-duplicates on a key (my reading; report 19 section 1.2 reached the same conclusion).

### 3.3 The id a tool is given, and whether it survives a re-run

| Where | The id | Scope |
|---|---|---|
| [Pydantic AI `RunContext`](https://pydantic.dev/docs/ai/api/pydantic-ai/tools/) | `tool_call_id`: "The ID of the tool call."; `run_id`: "Unique identifier for the agent run."; `retry`: "Number of retries so far."; `run_step`: "The current step in the run." | One model response in one run |
| Pydantic AI 2.50.0 (observed in `pydantic_ai/_utils.py`) | When a provider sends no id, the library makes one from a random UUID (`generate_tool_call_id`) | One model response |
| [Claude API](https://platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls) | The `tool_use` block's `id`: "A unique identifier for this particular tool use block. This will be used to match up the tool results later." | One response |
| [OpenAI API](https://developers.openai.com/api/docs/guides/function-calling) | `call_id`, which a tool output must carry as "a reference to a specific model tool call" | One response |
| [MCP 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/server/tools) | The JSON-RPC request `id`; on a retry with input responses "the JSON-RPC `id` **MUST** be different between the initial request and the retry"; the page defines no idempotency key for `tools/call` | One request |

- A tool-call id exists to pair a result with a call inside one conversation with the model; it is minted with the response, by the provider or by the library.
- It is stable across a replay, because a replay reads the recorded response; that is why the durable engines can lean on it.
- It is not stable across a re-run, because a re-run asks the model again and gets new ids, and possibly different arguments, a different number of calls and a different order (my reading).
- What is stable across a re-run of a turn here: the stored user message's row id, the client id when the client sent one, and the id of any row the first attempt already wrote (an approval, a question, an item).
- A key built as a hash of (turn id, tool name, canonical arguments) is stable only if the model repeats its arguments exactly; it turns an identical repeat into a no-op and lets a reworded repeat through, so it is a help, not a guarantee (my reading).

## 4. Deduplicating items a person can see

- Todoist de-duplicates by command id and, on the page read, not by content ([Todoist API](https://developer.todoist.com/api/v1/)).
- Linear looks for likely duplicates by meaning and stops at a suggestion: a person can "accept it, dismiss it, or follow the reference to the secondary issue", and the automatic application the page describes is for properties such as assignee and label, not for duplicates ([Triage Intelligence](https://linear.app/docs/triage-intelligence)).
- Linear's changelog of 2023-08-03 says possible duplicates appear under the new-issue form while it is written ([changelog](https://linear.app/changelog/2023-08-03-similar-issues); read through a search summary, not on the page).
- No official page was found that says what Apple Reminders, Google Tasks, Microsoft To Do, Alexa or Google Assistant do when the same task is added twice.
- So the pattern in what could be read: identity of a request is a key; similarity of content is shown to a person and never acted on silently (my reading, from two products).

The repo already uses exact normalised match as a visible refusal in three places (observed):

- `suggest_step` refuses a step whose normalised title is already under the goal or already waits as a card (`step_fits` in `agent/tools.py`), with no time window.
- `ask_user` refuses a question whose normalised text already waits (`check` in `questions.py`).
- `remember_fact` reinforces a fact with the same subject, predicate and normalised value and adds nothing (`remember` in `memory/store.py`).

False positives and false negatives of the proposed guard (my reading):

- A false positive (the person does want the same task twice, same title, same due time, same parent, within minutes) is rare, and its cost depends on whether it is visible: a silent drop loses a commitment, while a tool result of "Already on the list" lets the reply say so.
- With no way to insist, a real second add is refused until the window passes; this is a small dead end, acceptable for a window of minutes and not for one of hours.
- A false negative is the common case for the failure the guard is meant for: the re-run may word the title differently ("Call Ram" and "Phone Ram about the van"), or read "tomorrow evening" as another time, and then both are added.
- Titles are sealed, so the match cannot be a database constraint; it decrypts the candidates, which the code bounds by status, kind, parent, due time and age (observed).

Is the window the right size (my calculation)?

- The first attempt writes its item within seconds of the message at time T.
- The sweep treats the message as unanswered at T plus 5 minutes and runs every 5 minutes, so the re-run starts between T plus 5 and T plus 10 minutes, plus queue time.
- When every model is busy the re-run is tried again every 5 minutes up to 6 times, so it can add its item as late as about T plus 40 minutes.
- The window as built (`SAME_AGAIN`) is 10 minutes, so it sits on the edge in the normal case and misses the busy case.
- A match scoped to the turn id needs no window at all, and a window then only serves the other case it was written for, a model that makes the same call twice.

Verdict: a time window plus exact normalised match is defensible as a second line, provided the result is said to the person; it is not the mechanism that makes a re-run safe (my reading).

## 5. Late and lost replies in chat products

- Apple Messages marks the failed message itself with a red exclamation point and "Not Delivered", and the fix is on that mark: "tap the red exclamation point, then tap Try Again." ([Apple Support](https://support.apple.com/en-us/118433)).
- The classic limits still frame the wait: 10 seconds "is about the limit for keeping the user's attention focused on the dialogue", and past it "users will want to perform other tasks while waiting for the computer to finish, so they should be given feedback indicating when the computer expects to be done." ([Nielsen, 1993](https://www.nngroup.com/articles/response-times-3-important-limits/)).
- The AI SDK treats a dropped connection as a disconnect, not a cancel: "Closing a tab, refreshing the page, or calling `stop()` only closes the current HTTP connection and should not cancel the underlying generation.", and on mount the client "makes a `GET` request to `/api/chat/[id]/stream`" to "check for and resume any active streams"; it "requires persistence for messages and active streams in your application." ([AI SDK resume streams](https://ai-sdk.dev/docs/ai-sdk-ui/chatbot-resume-streams)).
- OpenAI's background mode is the polling form of the same idea: "Keep polling while the request is in the queued or in_progress state.", with the response "temporarily stored to disk for roughly 10 minutes" ([background mode](https://developers.openai.com/api/docs/guides/background)).
- No guidance on undelivered or unanswered messages was found in Apple's Human Interface Guidelines or in Material Design; Material 2's "offline states" page did not load.

What these have in common (my reading):

- The state lives on the person's own message (sending, failed, answered late), not in a separate banner.
- A lost send offers one action, to try again, and trying again must not create a second message.
- A slow answer is shown as still in progress, and the client finds the answer by reconnecting or polling, without the person doing anything.
- A late answer is marked as late, so it is not read as an answer to whatever was said after.

What the repo does (observed):

- The API answers a repeated client id with the first result, or with `STILL_ANSWERING` ("Sakha is still answering this. The reply will appear in the conversation.") when there is none yet (`_answered` in `chat.py`).
- `sendOnce` in `packages/ts-core/src/once.ts` sends once more with the same id after a failure, and then gives up.
- A late reply is stored with kind `chat:late`, and the lost note reads "I did not get to answer this message. Please send it again.".
- The web page polls every 5 seconds only while the last message is a `held` reply (`waiting` in `apps/web/src/pages/Chat.tsx`); when the last message is the person's own with no reply, it does not poll, so a late answer to a lost turn shows on the next load.
- `STILL_ANSWERING` is returned and not stored, so after it the last stored message is still the person's own, and the same gap applies.
- "Send it again" must be a new message with a new client id: the old id now returns the lost note (my reading of `_answered`).

## 6. The plan as built in commit bd8eb3c (observed)

What it does:

- `unanswered_turns(waited, within)` is a `SECURITY DEFINER` function that returns user id, message id and time zone for each user message that is the last message of its conversation, older than `waited` and younger than `within`; `unanswered()` calls it with 5 minutes and 1 day.
- `unanswered_sweep` runs on the cron `10 */5 * * * *` and enqueues `finish_turn(user_id, timezone)` under the workflow id `turn-{message_id}`.
- `finish_turn` calls the step `try_late_answer` at once and then up to 6 more times, 5 minutes apart, while the outcome is "waiting".
- `answer_held` now has two entries: the last message is the person's and at least `waited` old (lost), or the last two are the person's message and a `held` reply.
- A lost message that was forwarded or is older than `LATE_WINDOW` (1 hour) gets the stored note `LOST` as a `chat:late` message; otherwise `take_turn(..., late=True)` runs the whole turn from the stored text.
- `add_item` returns "Already on the list: [item id]." when an open item of the same kind, parent and due time, created within `SAME_AGAIN` (10 minutes), has the same title after case folding and whitespace collapse.
- Three tests: a crash between the message and the reply is answered once and not while the turn may still run; a stale or forwarded message gets the lost note once; two sweeps at once give one answer and a fresh message is left alone.

What holds (my reading):

- Ids only: the function returns no content, the workflow takes a user id and a time zone, and the step returns a status word, so nothing sealed reaches the `dbos` schema.
- Two sweeps, or two instances, start one workflow, by the workflow id.
- A crash of `try_late_answer` after the reply was stored and before the step was recorded is safe: the step runs again, sees an assistant message last, and returns "gone".
- Taint is carried: the re-run passes `tainted=asked.content.tainted`.
- External effects cannot repeat, because none exist without an approval, and an approval is claimed once ([ADR 0010](../adr/0010-agent-safety.md), `settle` in `agent/guard.py`).

What does not hold, in order of consequence (my reading, none reproduced by running):

1. A re-run that never answers leaves the person with nothing, for good.
   If the model stays busy through all tries, `finish_turn` returns "waiting" having stored nothing (a late turn that is still held stores no message), and if the turn raises, the step raises and the workflow ends in error.
   The sweep finds the message again, but `turn-{message_id}` has already run and "executes only once", so nothing more happens, and the lost note is never written because the message is not yet an hour old when the tries end (about 40 minutes).
   The input that killed the first attempt is the likeliest to kill the second, so this is the path a poison message takes.
2. A live turn has no upper bound, so "older than five minutes means dead" is an assumption.
   Each endpoint has a request timeout of 60 to 120 seconds (`timeout_s` in `llm/models.free.toml`), a chain falls over across endpoints and keys, a run may make up to the library's default of 50 requests, and nothing limits the wall clock (`UsageLimits` in `llm/runtime.py` sets a cost limit and an input cap only; report 19 section 3.6).
   Two endpoints timing out in a row already pass three minutes for one model request.
   A live turn past five minutes gets a second copy beside it: two replies, and every write twice.
3. A message stored after the lost one hides it.
   Both the SQL function and `answer_held` define "unanswered" as "the person's message is the last message", so a morning plan, a reminder or any other proactive message that lands after the crash makes the lost message invisible, and a client that retries its id gets `STILL_ANSWERING` every time, because `_answered` looks only at `chat`, `held` and `chat:late` rows.
4. The re-run answers "whatever is last", not the message it was started for.
   `finish_turn` is keyed by a message id it never receives; the 5-minute age check protects a newer message in most cases, but the code cannot tell which message it is answering.
5. The re-run loses the latest earlier message from its prompt.
   With `late=True`, `take_turn` drops the last two history rows ("this message and its hold"); a lost message has no hold, so the row dropped with it is the message before, often Sakha's own last reply or question, which is exactly what "yes, do that" depends on.
6. A crisis message that is forwarded, or found after an hour, gets "Please send it again.".
   The lost branch returns before `take_turn`, which is where the crisis rules run.
7. The dead attempt's writes are repeated except for an identical `add_item` inside ten minutes.
   `add_goal` has no guard; an approval card is asked again, because `Guard._waiting` lives in the dead process; `ask_user` is caught only when the wording is identical; section 4 covers the window.
   `remember_fact`, `confirm_fact`, `complete_item` and an approved `forget_fact` are already safe to repeat, by state.
8. The guard uses its own normalisation (case fold and whitespace) where `step_fits` and `ask_user` use `memory.text.normalize` (punctuation, Devanagari digits), so "Call Ram." and "Call Ram" are two items here and one there.
9. A second message sent while the re-run is in flight is answered by its own request at the same time, and the late reply then lands after it; `_answered` for the first message's id then stops at the second message and reports `STILL_ANSWERING` for ever.

One more observation, not a gap in the code: a deploy makes lost turns routine, not rare.
An ECS container that has not exited is killed after `stopTimeout`, and "If the parameter isn't specified, then the default value of 30 seconds is used. The maximum value is 120 seconds." ([ECS task definition parameters](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/task_definition_parameters.html)), while one model request may take 60 to 120 seconds, so on the staging target of [ADR 0022](../adr/0022-staging-on-ecs-fargate-with-opentofu.md) any turn in flight at a deploy can be cut (my reading).

## 7. Recommendation (my recommendation)

Ordered by value over cost.
Items 2 to 4 are small changes to what was committed; item 5 is one migration; the rest is optional or rejected.

1. Confirm the plan's shape: a sweep plus a re-run through the late-answer path, ids only.
   It is the reaper pattern of section 2, it leaves the fast path a plain request, and it needs no engine to hold content.
   Do not adopt a framework's durable agent and do not make the turn a workflow for this; section 1.2 says why.
2. Make "the person is told" the only way a re-run can end without an answer.
   Give `finish_turn` the message id, and make its last act a step that stores the lost note if that message still has no reply: after the last try, and when the turn raised.
   One attempt by the model, then honesty, is the right budget for an input that may be poison.
   Check `is_crisis` on the stored text before the lost note, and give the crisis message in its place.
3. Bound the live turn, and skip the lease.
   Put a wall-clock deadline on the turn (about 150 to 180 seconds, under `UNANSWERED_AFTER` with room for the reply to be stored) that ends in a stored `held` reply, plus the request and tool-call limits report 19 section 3.6 already asks for.
   With that, a message with no reply after five minutes is dead by construction, and a heartbeat would buy nothing: a lease is for work whose length is unknown, and a chat turn should not be such work.
   Revisit only if a turn is ever meant to run for minutes; then it needs a `turns` row with a heartbeat, or to be a workflow.
4. Fix what "unanswered" means and what the re-run reads.
   Unanswered: a user message with no `chat`, `held` or `chat:late` row before the person's next message, the same rule `_answered` uses, so a proactive message cannot hide it.
   Answer the message named by id, and only if the person has said nothing since.
   Build the re-run's history from the rows before that message, not by dropping two.
   Use `memory.text.normalize` in the `add_item` guard.
5. Make the stored user message id the turn id, and stamp it on what a turn does (one migration, no content).
   - `messages.reply_to`: the turn id on every reply, with a partial unique index on (`user_id`, `reply_to`) for kinds `chat` and `chat:late`.
     This is the fence of section 2.2: when a slow live turn and a re-run both finish, the second insert fails and that reply is dropped; it also makes `_answered` an exact lookup and fixes gap 9.
   - `items.turn_id`, `approvals.turn_id`, `questions.turn_id`, and `audit_log.turn_id`: plain UUID columns beside the sealed content, written in the same transaction as the row, which is the "record the key with the effect" rule of section 3.1.
   - `take_turn` passes the id to `Guard` and to `user_tools`; a live turn uses the id of the message it just stored, a re-run the id of the message it answers.
   - Never the model's `tool_call_id` and never Pydantic AI's `run_id`: both are new on a re-run (section 3.3).
   - The client id is not the turn id: it is optional, and answers picked on a question card and the pilot bot have none.
6. Use the turn id to make a re-run unable to repeat a write.
   Before a re-run, look for rows with this turn id.
   None: the first attempt wrote nothing, so run the turn in full.
   Some: run the turn with read tools only (the `Session.tools` set already supports this), and add to the prompt a block "Already done for this message" built from those rows, so the reply says what was added or what waits for approval and asks the person to say if something is missing.
   This is deterministic: no duplicate is possible, whatever the model words differently, and the cost is one extra message from the person when the first attempt died half way through several writes.
   Leave the titles of a tainted turn's rows out of that block and name only their count ([ADR 0030](../adr/0030-turn-state-that-survives.md)).
   The alternative, a full re-run with the tools matching on (turn id, normalised title, due time), repeats nothing when the model repeats itself and duplicates when it rewords; measure it on the trajectories suite before preferring it.
7. Keep the time-window guard in `add_item`, as a second line and for what it is good at: a model that calls twice, and a double send with no client id.
   Say in the reply that the item was already there.
   Add the same guard to `add_goal`.
   Do not widen the window to cover the re-run; item 6 covers it without a window.
8. Clients: poll for a reply whenever the last message is the person's own or the turn returned `STILL_ANSWERING`, not only after a `held` reply; mark a `chat:late` reply as late; put "send again" on the lost note, sending the stored text under a new client id; for a forwarded message say that the forwarded part has to be given again.
9. Not now: a sealed per-step journal for true resume (section 1.2), meaning-based duplicate detection, and a lease table.
   Each costs more than the failure it would remove at this scale.

Whether a held or lost message older than an hour should ever be answered, and whether one extra question to the person after a half-finished turn is acceptable, are product choices for the founder.

## 8. Tests that would prove it (my recommendation)

The three tests added in bd8eb3c cover the first row in part, the two-sweeps row in part and the forwarded row.

| Case | Set up | Must hold |
|---|---|---|
| Crash between message store and reply | Kill the turn after the user message commits | One `chat:late` reply; a client retry of the same id returns `STILL_ANSWERING` before it and the late reply after it |
| Crash after a tool ran | Script the model to call `add_item`, then die before the reply | After the re-run: one item, one executed audit row for `add_item`, a reply that names the item, and no write tool offered to the re-run |
| Crash after a tool ran, reworded | As above, with the second script adding the same task in other words | Still one item |
| Crash after an approval card or a question was made | First attempt calls `forget_fact` or `ask_user`, then dies | One card, one question, and the late reply says it waits |
| Slow turn that is still alive | A turn that runs past the deadline | It stores its own `held` reply; a sweep at six minutes finds nothing for it |
| The fence | Let a live turn store its reply after the re-run already replied | One reply row for the message; the loser's insert is refused |
| Two sweeps at once | Two sweep runs, and a sweep while `finish_turn` is still running | One workflow, one reply |
| The step runs twice | Kill `try_late_answer` after the reply commits and before DBOS records the step | One reply |
| No model for half an hour | Every try returns busy | The lost note is stored once, and a later sweep adds nothing |
| Poison message | The turn raises on every run | One model attempt in the re-run, then the lost note once; the workflow does not run again |
| Lost message followed by a proactive message | Store a ritual message after the crash | The lost message is still found and answered or noted |
| Person spoke again | A new user message arrives before the re-run starts, and one arrives while it runs | The older message is not answered late out of order; at most one reply per message |
| History | A lost message that follows a question from Sakha | The re-run's prompt contains that question |
| Crisis | A crisis message, forwarded or older than an hour, left unanswered | The crisis message, never the lost note |
| Taint | A lost message that answered a tainted question | The re-run is tainted, so its writes ask for approval |
| Forwarded | A lost message with forwarded content | The lost note, no model call (exists) |
| Nothing sealed in the engine | Run the path with a canary string in the message | The canary is in no row of the `dbos` schema |
| Deploy | On the stack compose: send a turn, stop the API during the model call, start it | The reply arrives within two sweep periods, once |

## What I could not confirm

- LangGraph's durability modes (`exit`, `async`, `sync`): the durable-execution page now returns a persistence overview, and the definitions were seen only in a search summary.
- Restate: where the journal is kept and whether journal entries can be encrypted were not on the pages read.
- AWS Lambda durable functions: the step retry semantics and the encryption page were not read; Bedrock AgentCore: only the long-running page was read, and it describes no step checkpointing.
- Cloudflare: default step retries and timeouts, and encryption of workflow state.
- The IETF Idempotency-Key draft: only the datatracker entry (version 07, expired) was read, not the text on a retry in progress or a key reused with a different body.
- OpenAI: whether a `call_id` is unique beyond one response; the page read only shows it pairing a call with its output.
- What Apple Reminders, Google Tasks, Microsoft To Do, Alexa and Google Assistant do with a repeated task; Linear's "possible duplicates" under the new-issue form (search summary only).
- Apple's Human Interface Guidelines and Material Design on undelivered messages: nothing found; WhatsApp's and Slack's help pages on message states did not load.
- The AWS Builders' Library article on leader election and leases did not load, so leases rest on Kleppmann and on the queue documentation.
- Whether uvicorn stops a request handler when its client disconnects, and how long it waits on shutdown, under this app's settings.
- Every item in section 6 is from reading code, and none was reproduced by running a test.

## Sources (all accessed 2026-10-01)

Engines and frameworks:
- [DBOS workflows](https://docs.dbos.dev/python/tutorials/workflow-tutorial), [steps](https://docs.dbos.dev/python/tutorials/step-tutorial), [architecture](https://docs.dbos.dev/architecture), [system tables](https://docs.dbos.dev/explanations/system-tables), [contexts and serialization](https://docs.dbos.dev/python/reference/contexts), [decorators](https://docs.dbos.dev/python/reference/decorators), [scheduled workflows](https://docs.dbos.dev/python/tutorials/scheduled-workflows), [queues](https://docs.dbos.dev/python/tutorials/queue-tutorial)
- [Pydantic AI durable execution overview](https://pydantic.dev/docs/ai/integrations/durable_execution/overview/), [DBOS](https://pydantic.dev/docs/ai/integrations/durable_execution/dbos/), [Temporal](https://pydantic.dev/docs/ai/integrations/durable_execution/temporal/), [`RunContext`](https://pydantic.dev/docs/ai/api/pydantic-ai/tools/)
- [Temporal activity definition](https://docs.temporal.io/activity-definition), [detecting activity failures](https://docs.temporal.io/encyclopedia/detecting-activity-failures), [payload codec](https://docs.temporal.io/payload-codec), [OpenAI Agents SDK integration](https://docs.temporal.io/develop/python/integrations/openai-agents)
- [LangGraph functional API](https://docs.langchain.com/oss/python/langgraph/functional-api), [checkpointers](https://docs.langchain.com/oss/python/langgraph/checkpointers)
- [Restate durable agents](https://docs.restate.dev/ai/patterns/durable-agents), [durable steps](https://docs.restate.dev/develop/python/durable-steps), [durable execution](https://docs.restate.dev/concepts/durable_execution)
- [Inngest: how functions are executed](https://www.inngest.com/docs/learn/how-functions-are-executed), [idempotency](https://www.inngest.com/docs/guides/handling-idempotency), [encryption middleware](https://www.inngest.com/docs/features/middleware/encryption-middleware)
- [AWS Step Functions workflow types](https://docs.aws.amazon.com/step-functions/latest/dg/choosing-workflow-type.html), [Lambda durable functions](https://docs.aws.amazon.com/lambda/latest/dg/durable-functions.html), [Lambda durable best practices](https://docs.aws.amazon.com/lambda/latest/dg/durable-best-practices.html), [Bedrock AgentCore long-running agents](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-long-run.html), [ECS task definition parameters](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/task_definition_parameters.html)
- [Cloudflare rules of Workflows](https://developers.cloudflare.com/workflows/build/rules-of-workflows/), [Workers API](https://developers.cloudflare.com/workflows/build/workers-api/), [Agents schedule tasks](https://developers.cloudflare.com/agents/api-reference/schedule-tasks/), [Agents run Workflows](https://developers.cloudflare.com/agents/api-reference/run-workflows/)

Reapers, leases, outbox:
- [Amazon SQS visibility timeout](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-visibility-timeout.html), [Celery Redis broker](https://docs.celeryq.dev/en/stable/getting-started/backends-and-brokers/redis.html), [Oban Lifeline](https://oban.hexdocs.pm/Oban.Lifeline.html), [River maintenance services](https://riverqueue.com/docs/maintenance-services)
- [PostgreSQL SELECT](https://www.postgresql.org/docs/current/sql-select.html), [transactional outbox](https://microservices.io/patterns/data/transactional-outbox.html), [Kleppmann: how to do distributed locking](https://martin.kleppmann.com/2016/02/08/how-to-do-distributed-locking.html)

Idempotency and tool-call ids:
- [Stripe idempotent requests](https://docs.stripe.com/api/idempotent_requests), [Stripe blog: idempotency](https://stripe.com/blog/idempotency), [AWS Builders' Library: making retries safe](https://aws.amazon.com/builders-library/making-retries-safe-with-idempotent-APIs/), [IETF Idempotency-Key draft](https://datatracker.ietf.org/doc/draft-ietf-httpapi-idempotency-key-header/)
- [Claude: handle tool calls](https://platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls), [OpenAI function calling](https://developers.openai.com/api/docs/guides/function-calling), [MCP tools](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)
- [Todoist API](https://developer.todoist.com/api/v1/), [Google Calendar events insert](https://developers.google.com/workspace/calendar/api/v3/reference/events/insert)

Duplicates and chat experience:
- [Linear Triage Intelligence](https://linear.app/docs/triage-intelligence), [Linear changelog: similar issues](https://linear.app/changelog/2023-08-03-similar-issues)
- [Apple Support: if you can't send or receive messages](https://support.apple.com/en-us/118433), [Nielsen: response time limits](https://www.nngroup.com/articles/response-times-3-important-limits/), [AI SDK: resume streams](https://ai-sdk.dev/docs/ai-sdk-ui/chatbot-resume-streams), [OpenAI background mode](https://developers.openai.com/api/docs/guides/background)
