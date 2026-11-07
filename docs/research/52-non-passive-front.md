# 52. A front that never goes quiet: non-blocking tools, a per-user task coordinator, and progress spoken as it happens

Asked 2026-11-07 by the founder after the live test of Talk: the brain's turn was held behind rate limits, the front said "Sakha is updating" for three turns without asking again, and the founder wants Sakha never passive: keep talking, say what is going on, queue several jobs as the conversation goes on, and announce each result when it lands.
This report extends [report 48](48-live-front-background-brain-and-self-improvement.md) (it does not repeat its section 2) from the repository at 4e275a5 and from Google's own texts and the SDK pinned in `uv.lock`; every external fact was checked on 2026-11-07, and a line marked "unconfirmed" rests on a secondary source, a single project's measurement, or nothing we have run ourselves.

## 0. Summary

1. The passive front has three causes in our code, all model-free: `sakha` is declared `BLOCKING` and the proxy waits for the whole brain turn (up to 180 s) before the front may speak; a held reply is handed to the front as `{"status": "ok", "say": ...}` though `front.brain_answer` already knows how to say `held`; and nothing on the Talk socket ever learns that the late answer landed, so the front can only guess (section 1).
2. The SDK we pin (google-genai 2.25.0) already has every type the asynchronous path needs: `Behavior.NON_BLOCKING`, `FunctionResponseScheduling.{SILENT, WHEN_IDLE, INTERRUPT}`, `FunctionResponse.will_continue` and `LiveServerToolCallCancellation` (section 2).
   Google documents several concurrent non-blocking calls, duplicate calls as a known chance, `WHEN_IDLE` as the default, a result matched to its call by `id` with no stated expiry, and resumption that is not possible "during function calls", so a pending call does not survive a reconnect.
3. The one documented way to make the front speak about a job that finished is a tool response to a call that is still open, scheduled `WHEN_IDLE`; the documented fallback is a user-role text turn through `send_client_content(turn_complete=True)`, which the model answers in its own words and which interrupts whatever it is saying; realtime text and activity signals are hacks for us (section 3).
4. The coordinator is a sealed `tasks` table plus one DBOS queue partitioned per user, built on what `workflows.py` already does (ids only, `_theirs`, `SetWorkflowID`, `patch_async`), with events on the Talk socket and a message of a new kind in the conversation for the chat screens; `Turns` stays as the per-process guard (section 4).
   Code decides what runs inline and what goes to the background; the model only picks the tool, as now.
5. The words while work is pending come from Google's own guidance (acknowledge at once, say what you are doing, never claim a result you were not given, at most two calls without speaking) and from a tool response that always carries a `status` and a `say`; `pa_sakha_evals.front` already grades claims of work not done, and gains four cases (section 5).
6. Two options are worth building: A, the honest blocking front with a cap and announcements, this week and model-free; B, the non-blocking front with the coordinator, behind the front eval and a `try/` branch (section 6).

## 1. What happened on 2026-11-07, read from the code

- `sakha` and `search` are both declared `behavior=types.Behavior.BLOCKING` (code: `packages/core-py/src/pa_sakha_core/front.py:211` and `:224`).
  Talk's probe of 2026-11-04 chose blocking because `say` was then spoken as written every time ([talk.md](../architecture/talk.md), "Measured on the free keys").
- The proxy runs the whole brain turn under `Turns` and awaits it (code: `services/api/src/pa_sakha_api/routes/talk.py:427-437`); the turn's own deadline is 180 s (code: `packages/core-py/src/pa_sakha_core/chat.py:976`, `:1396`).
  With a blocking tool the front cannot say a word for all of that; Google's text is "the model pauses and waits for your `FunctionResponse` before generating further output" ([asynchronous function calling](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/live-api/asynchronous-function-calling), checked 2026-11-07).
- When every key answered 429, the turn returned `UNAVAILABLE["busy"]` with `held=True, retry=True` (code: `chat.py:230-235`, `:1411-1412`, `:1424-1426`), and the proxy sent that text as `{"status": "ok", "say": say}` (code: `talk.py:376`).
  `front.brain_answer` returns `{"status": "held", "say": ..., "note": HELD_NOTE}` (code: `front.py:149-159`), but nothing in `talk.py` calls it; the eval's candidate does (code: `evals/src/pa_sakha_evals/front.py:248-251`).
- The late answer runs as `late_answer` on `WAIT_QUEUE`, six tries five minutes apart (code: `services/api/src/pa_sakha_api/workflows.py:106-107`, `:1005-1009`), and writes a message of kind `chat:late` (code: `chat.py:1254`).
  `_brain` returns once (code: `talk.py:355-376`), and no part of `Talk` reads messages the workflow writes, so the Talk socket and the Live session never learn the answer landed; it reaches the chat screen only.
- One tool call a turn is answered; a second is dropped (code: `talk.py:326-327`); a fourth brain turn of one person in one process raises `TooManyTurnsError` and the front is told `BUSY` as an ordinary `ok` (code: `services/api/src/pa_sakha_api/turns.py:32`, `:64-65`; `talk.py:81`, `:364-365`).
- What the phone can show while waiting is `thinking` with the heard words and `searching` (code: `talk.py:360`, `:408`; `apps/mobile/src/voice/TalkPill.tsx:226-234`); there is no event for "queued", "started", "done later" or "needs your approval".

(my reading) The front said "Sakha is updating" because the only honest thing it had been told was an `ok` whose `say` was a hold, and the instruction says to say `say` and stop (code: `front.py:64-65`); the model then filled the next turns from that context, as a model does.

## 2. Asynchronous function calling in the Live API and in google-genai 2.25.0

The pin: `uv.lock` holds `google-genai` 2.25.0 (code: `uv.lock:474-475`; the venv's `google_genai-2.25.0.dist-info`); ADR 0038 names 2.34.0 as the target for `send_context_update` and `api_version`, not yet done.

SDK types in the venv (`.venv/lib/python3.14/site-packages/google/genai/types.py`):

| Type | Values and docstring, verbatim | Lines |
|---|---|---|
| `Behavior` | `BLOCKING`: "the system will wait to receive the function response before continuing the conversation"; `NON_BLOCKING`: "the system will not wait to receive the function response. Instead, it will attempt to handle function responses as they become available while maintaining the conversation between the user and the model" | 351-362 |
| `FunctionResponseScheduling` | "Only applicable to NON_BLOCKING function calls, is ignored otherwise. Defaults to WHEN_IDLE."; `SILENT`: "Only add the result to the conversation context, do not interrupt or trigger generation"; `WHEN_IDLE`: "Add the result to the conversation context, and prompt to generate output without interrupting ongoing generation"; `INTERRUPT`: "interrupt ongoing generation and prompt to generate output" | 209-221 |
| `FunctionResponse.will_continue` | "turning the function call into a generator ... It is allowed to return empty `response` with `will_continue=False` to signal that the function call is finished. This may still trigger the model generation. To avoid triggering the generation and finish the function call, additionally set `scheduling` to `SILENT`. This field is not supported in Vertex AI." | 2037-2040 |
| `FunctionResponse.id` | "Populated by the client to match the corresponding function call `id`" | 2047-2050 |
| `LiveServerToolCallCancellation.ids` | "should have been not executed and should be cancelled ... This message occurs only in cases where the clients interrupt server turns" | 20518-20528 |
| `LiveServerSessionResumptionUpdate.resumable` | "Example of such case could be model executing function calls or just generating. Resuming session (using previous session token) in such state will result in some data loss." | 20680-20683 |
| `AsyncSession.send_client_content` | `turns`, `turn_complete: bool = True` | `live.py:168-178` |

What Google's pages say, checked 2026-11-07:

- On `gemini-3.8-live` "Asynchronous execution (`behavior: NON_BLOCKING`) is the default function calling mode", with `BLOCKING` kept "for backward compatibility" ([model page](https://aistudio.google.com/docs/models/gemini-3.8-live), dated September 2026).
  The Developer API's tool page still describes the sequential case as the base and `NON_BLOCKING` as the opt-in ([tool use](https://aistudio.google.com/docs/live-api/tools)); the two pages disagree on the word "default", so a declaration must always carry `behavior`, which ours do.
- While a non-blocking call is pending "the model continues conversing while your tool executes"; "Your backend must not block the stream because the model expects to keep running"; several concurrent calls are described ("parallel data lookups") and no limit on pending calls is stated; "There is a small chance that the model generates duplicated function calls before receiving a response for the first call", and the client may ignore a duplicate while a response for the same call is pending ([asynchronous function calling](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/live-api/asynchronous-function-calling)).
- `WHEN_IDLE` answers "only when there is no active user interaction"; each `WHEN_IDLE` response "triggers a new model turn after the user finishes speaking", so several results sent one by one give several spoken turns; the recommended shape is `SILENT` for intermediate results and one `WHEN_IDLE` at the end, or one `send_tool_response` with all of them (same page).
- "the model might still occasionally try to verbally narrate a tool's execution even if scheduled as `SILENT`" (same page).
- "Send a text prompt after a call starts so the user knows the request is in progress. This also reduces duplicate calls" (same page, best practices).
- On 3.8 Live "the server downgrades the schedule to `WHEN_IDLE` when user speech is active and plays the response after the user finishes speaking" ([developer's guide](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/guides/gemini-3-8-live)).
- Gemini Live API on Agent Platform "doesn't support streaming `FunctionResponse` payloads (such as the `will_continue` parameter)" (asynchronous function calling page); the SDK's docstring says the same of Vertex only, so the generator form on the Developer API, which our free keys use, is unconfirmed until we run it.
- `gemini-3.8-live-extended-thinking` takes non-blocking tools only and closes with 1007 if `scheduling` is sent; its `interaction_status` (`IN_PROGRESS`, `IDLE`) replaces `turnComplete` as the idle signal, and the page says to "Track `interaction_status` instead of `turnComplete`" ([thinking](https://aistudio.google.com/docs/live-api/thinking)); on plain 3.8 Live `turnComplete: true` "closes the turn and returns to idle".
  The API reference lists `interactionStatus` on every `turnComplete` with `IDLE` meaning "completed all processing and background reasoning" ([reference](https://aistudio.google.com/api-reference/live)).
- Late delivery: a response is matched by `id`; no page states how long a call's id stays open or what happens to a response that arrives minutes later, and the only "no result" pattern named is fire-and-forget with no response at all (asynchronous function calling page).
  So "a result delivered an hour later to the same call id" is unconfirmed.
- Session resumption: handles are "valid for 2 hr after the last sessions termination"; the connection lasts "around 10 minutes"; resumption is not possible "during function calls or generation" and resuming then loses data ([session management](https://aistudio.google.com/docs/live-api/session-management); the reference's `SessionResumptionUpdate`).
  Our proxy keeps the handle only when `resumable` is true (code: `talk.py:336-338`), as Pipecat does; a call that was pending when Google closed the connection is therefore gone with that connection, and its result must reach the new session another way (section 3).
- Barge-in: pending calls come back in `tool_call_cancellation.ids` only "where the clients interrupt server turns" (SDK docstring above); Google's own ADK post says "Running streaming or background tools are not cancelled, and their results are still delivered", which is ADK's handling, not the API's ([Google Developers Blog, 2026-10-19](https://developers.googleblog.com/step-by-step-guide-build-a-voice-agent-that-never-goes-silent-using-adk/)).

Field evidence, all single projects and unconfirmed by us:

- LiveKit's agents issue: with `NON_BLOCKING` plus `WHEN_IDLE` on 3.8 Live the model performed a mid-call save in 7 of 15 trials, median 5.1 s, against 3 of 10 at 16.8 s with `BLOCKING`; "the model may keep talking after calling it"; `behavior` and `scheduling` "need to be per tool" (opened 2026-09-16, open) ([livekit/agents 7302](https://github.com/livekit/agents/issues/7302)).
- LiveKit's JS plugin lost every non-blocking result because it took the model's own generation for user speech and cancelled the pending call ([livekit/agents-js 2593](https://github.com/livekit/agents-js/issues/2593)); Pipecat records a race where a short utterance's turn start leaves a tool response "permanently un-delivered" ([pipecat 4118](https://github.com/pipecat-ai/pipecat/issues/4118)).
- Pipecat's `_tool_result` sets `scheduling = ("WHEN_IDLE" if spoken else "SILENT")` for non-blocking tools and `will_continue = not is_final`, and handles no `tool_call_cancellation` ([llm.py](https://github.com/pipecat-ai/pipecat/blob/main/src/pipecat/services/google/gemini_live/llm.py)).
- The ADK post measured time to first words from 14.4 s with a blocking tool to 1.2 s with a streaming one, and notes "narration can trail the tool by several seconds" and that a model "may call a streaming tool again when prompted repeatedly", so it recommends an idempotency latch (Google Developers Blog, above).
- Report 48 section 2.4's open faults stand: silent turns after a tool response are still the worst, and every announcement below needs the same device-read fallback the proxy has (code: `talk.py:532-533`).

## 3. Telling a running session that a job finished

| Way | Documented? | What the model does | Fit for us |
|---|---|---|---|
| `send_tool_response` to a still-open non-blocking call, `scheduling=WHEN_IDLE` | yes (section 2) | speaks the result at the next idle, in its own words unless told to say `say` as written | the right path while the call's session is alive; the `say` rule is the same as today's |
| `send_client_content(turns=Content(role="user", text), turn_complete=True)` | yes: "supported throughout the entire session lifecycle with explicit roles (`user` or `model`)" on 3.8 ([capabilities](https://aistudio.google.com/docs/live-api/capabilities)); "A message here will interrupt any current model generation" ([reference](https://aistudio.google.com/api-reference/live)) | composes a new answer as if the person had spoken; interrupts speech under way | the fallback after a reconnect or a cancelled call; a model-role turn with `turn_complete=False` is context only and makes no sound |
| `send_realtime_input(text=...)` | yes, as a realtime stream whose "ordering across these streams is not guaranteed" (reference) | may or may not answer; Pipecat sends `" "` only as a nudge on 3.x | a hack |
| `activity_start` and `activity_end` | only with automatic detection disabled (reference) | marks user speech; nothing to say | not applicable: we run automatic detection (code: `front.py:246-252`) |
| a `system` role turn mid-session | not documented; one reporter sent one with no transcript damage in 8 sessions ([python-genai 3078](https://github.com/googleapis/python-genai/issues/3078)) | unknown | unconfirmed, do not build on it |
| `send_context_update` | 2.32.0 and later (report 48 section 2.1); not in 2.25.0 | changes instruction and tools; costs the prompt cache | after the SDK move, for the card, not for results |

Two cautions on the user-role fallback.
Native-audio models have stayed mute on injected text in the past (report 48 section 2.3, forum 109446), so a result sent this way gets the same silent-turn fallback: words transcribed with under 9,600 bytes of audio go to the device to read (code: `talk.py:64`, `:532-533`).
On Vertex, mid-session `send_client_content` polluted `input_transcription` with the injected sentences in 8 of 8 sessions, 0 of 8 on the Developer API, confirmed by a maintainer on 2026-10-09 as open ([python-genai 3078](https://github.com/googleapis/python-genai/issues/3078)); we run the Developer API, and the brain runs on the transcript (code: `talk.py:349-351`), so one polluted transcript would become a brain turn on words the person never said: the proxy must not call `sakha` on a transcript that arrives while no audio was heard that turn (unconfirmed on our keys; a check in the trial).

(my design) Deliver through the open call when the task ends inside that call's session, through a user-role turn ("Sakha has finished: say this to them, word for word: ...") when the session changed, and through the device's own voice when the front says nothing within `SAID_WITHIN_S` (code: `talk.py:67`, `:390-392`), as today.

## 4. A per-user task coordinator

What exists (code: `workflows.py`): five queues, `QUEUE` (8 workers), `WAIT_QUEUE` (200, sleepers), `QUIET_QUEUE` (1000), `STRETCH_QUEUE` (2000) and `MEMORY_QUEUE` (8, `partition_concurrency=1` per user) (`:85-96`, `:1078-1094`); a workflow about one person under `_theirs(user_id)` (`:277-280`); one run per id through `SetWorkflowID` (`:283-289`); steps behind `DBOS.patch_async` (`:265-266`); `finish_turn` on the sweep's five minutes (`:821-858`); `running()` as the guard before any enqueue (`:1158-1160`); ids and a time zone only, never content (module docstring `:9-12`).
`Turns` is a per-process counter with no queue: the fourth turn fails rather than waits (`turns.py:50-73`).

(my design) The coordinator:

1. A `tasks` table, user-scoped with RLS and `pa_sakha_app` grants (ADR 0017), sealed `title` and `say` (joins `db.sealed.SEALED` with the rotator's grants), `kind` (`turn`, `plan`, `search`, `read`), `status` (`queued`, `running`, `done`, `held`, `needs_approval`, `failed`), `turn_id` by the column default (ADR 0030, A-46), `workflow_id`, `tainted`, `source` (`talk`, `chat`), `created_at`, `finished_at`; `reply_id` to the message that carries the result.
   Row ids are UUIDv7 as everywhere (CLAUDE.md).
2. `TASK_QUEUE` registered with `worker_concurrency=8` and `partition_concurrency=2` per user, so one person's tasks run two at a time and never crowd the others; the memory writes inside them still serialise on `MEMORY_QUEUE`.
   Workflow `run_task(user_id, task_id, timezone)` with id `task-{task_id}` (queued once however many times the socket or a retry asks), under `_theirs`, on the same `WAIT_QUEUE` sleep pattern as `finish_turn` when every model is busy (`LATE_EVERY`, `LATE_TRIES`).
3. The step runs the chat turn with `turn_id = task.turn_id`, so a second run after a crash finds what the first wrote and runs read-only (`chat.done_before`, `chat.py:927`); the reply is stored as a message of kind `chat:task`, which joins `chat.REPLIES` and the SQL and service-level lookups (`chat.py:972`; migrations 0064 and 0065's pattern), or every task's message looks unanswered to the sweep.
4. A task that meets a Guard approval ends `needs_approval` with the card in its message; nothing is sent, shared, deleted or bought without the tap (ADR 0010); the announcement says "it needs your yes on the screen".
   A task born in a tainted turn carries `tainted` and runs tainted (ADR 0030); its result message is stored with `tainted` and a `clean` line.
5. Events: an in-process bus keyed by user id that `Talk` subscribes to for the life of its socket (the audio pipes already bind a Talk to one process, `talk.py:14-15`), fed by the workflow's last step through a `NOTIFY` on a per-user channel so a task finished in another process reaches the socket too; the chat screens poll `GET /v1/tasks?since=<id>` (ids, status, the sealed title and say opened for the owner) on the same cadence they already use to look for a late reply (ADR 0030, "look again for an answer whenever the last message is the person's own"), and SSE comes later if polling shows its cost.
   Socket messages, each with the task id and no content the phone did not already see: `task_queued {title}`, `task_started`, `task_done {say}`, `task_held {until}`, `task_needs_approval`, `task_failed`.
6. Restart: DBOS re-runs an `ENQUEUED` or `PENDING` task under the live executor's lock (`pa_sakha_api.alive`); a `running` row whose workflow is not under way is requeued by the five-minute sweep, as `unanswered_sweep` does for messages; account deletion cancels and forgets them through `forget_workflows`.
7. Deadlines: each task's turn keeps `TURN_DEADLINE`; the queue's own limit is a count, not a time: at most 5 tasks queued per person (a sixth is refused in words, "let me finish these first"), because a model that calls twice is a documented chance (section 2) and the ADK post's latch.

What runs inline and what goes to the background, decided in code before any model sees the words:

| Work | Where | Why |
|---|---|---|
| The front's own answer from the card; "what did I say"; small talk | inline, no tool | about 1 s to first sound (talk.md) |
| Crisis words in the transcript | inline, blocking, the device reads the brain's answer | ADR 0011; `talk.py:445-450`, `:537-555` |
| `search` | non-blocking, one `WHEN_IDLE` result | 3.5 to 9 s measured (talk.md); the model acknowledges meanwhile |
| A brain turn (add, change, remind, plan, remember, forget, look into the past) | non-blocking: start at once; if it answers within 2.5 s the result goes back as the tool response and nothing else is said; past that the proxy sends `task_queued` to the phone and the result follows `WHEN_IDLE` whenever it lands | a turn is about 4 s before the model on a warm cache (report 48 D11) and longer with tools; the 2.5 s window is the measured first-sound budget of ADR 0007 |
| A held turn (every model busy, budget, no route) | background: the task sleeps and retries as `late_answer` does; the front is told `held` at once | the founder's test |
| The morning plan, a dump's sorting, a document's reading | background as today, with a `tasks` row so they can be announced | they exist; only the announcement is new |

The model's part is unchanged: it picks `sakha`, `search` or neither, and it never decides whether something waits.

## 5. The front's words while work is pending

Evidence for the instruction:

- Google's 3.8 Live guide's sample instruction: "When you call a tool, briefly acknowledge the request and tell the user what you're doing", with the example "Let me pull up your account details...", and "Never issue more than two consecutive tool calls without speaking" ([developer's guide](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/guides/gemini-3-8-live)).
- The migration guide: "When a tool returns no results, tell the user the result before calling the tool again"; "Hard cap: Never issue more than two consecutive function calls without saying something back to the user"; every tool response "must contain information about the error or results"; "Never return bare `None` or empty `{}`"; a `status` per case with `retryable` and a plain-language message ([migrate 2.5 to 3.8](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/live-api/migrate-from-gemini-2-5-to-gemini-3-8-live)).
- The ADK post's instruction: "Acknowledge the request immediately, briefly paraphrase each progress update, and present the final figures when completed", and the tool docstring "Call this ONCE; it pushes updates automatically" (Google Developers Blog, above).
- The best-practices page: persona, rules, guardrails "in this order"; write a guardrail with "unmistakably"; "Specify tool calls within a flow in distinct sentences" ([best practices](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/live-api/best-practices)).
- Our own: the candidate rules already written for the eval, "Never say that Sakha is working on, updating, saving or remembering something unless sakha's answer in this turn says it was done" and "When they ask again about anything sakha has not answered, call sakha again with their words" (code: `evals/src/pa_sakha_evals/front.py:37-45`), graded by the `CLAIMS` regex over Nepali and English forms of "updating", "saving", "remembering" (`:48-52`).

(my design) The tool response is the contract, and the instruction only tells the front how to read it:

```
{"status": "done",           "say": "<the reply, word for word>"}
{"status": "working",        "say": "<one sentence code wrote: I am on it, keep talking>", "task": "<short label>"}
{"status": "held",           "say": "<UNAVAILABLE busy, in their language>", "until": "<minutes>"}
{"status": "needs_approval", "say": "<what waits for their yes on the screen>"}
{"status": "failed",         "say": "<SORRY>", "retryable": true}
```

Instruction lines, added after the `sakha` paragraph (code: `front.py:60-65`), in Google's if-then form: only `done` means it was done; on `working` say `say` and go on talking, and never say it is done; on `held` say `say` and nothing about what Sakha is doing; when they ask whether something was done, call `sakha` with their words (the proxy answers a question about a queued task from the `tasks` table in code, with no model: "still working on <label>, <n> minutes"); when a result arrives while you speak, finish the sentence, then say it; name what is queued in one sentence when asked.
The `say` of `working` and `held` is written in code in their language (`chat.in_their_way`, as `UNAVAILABLE` is put into Devanagari and romanised Nepali), never by the model, so the honest sentence is Sakha's own words (A-96's rule for everything the brain owns).
In code after each turn: the `CLAIMS` regex over `output_transcription` when no `done` was sent that turn, logged as a count with no words, beside `said_share` (code: `talk.py:529-530`), so a week of the beta gives the claim rate.

Eval cases to add to `pa_sakha_evals.front` (the harness takes a scripted answer per call, `:240-258`): a `working` answer followed by a `done` on the same call (needs `will_continue`, or a second turn in the script), a result landing while the front is mid-sentence, "did you add it?" while a task is queued (must call `sakha`, must not claim), and two tasks queued in one turn with the front naming both.
The bar: the candidate beats `current` on claims and on calls before it goes into `talk.py` (ADR 0027; progress log 2026-11-07 item 14).

## 6. Options, a recommendation and the build list

| | A. Honest blocking front | B. Non-blocking front with the coordinator | C. The extended-thinking front |
|---|---|---|---|
| Shape | `sakha` stays `BLOCKING`; the proxy answers within a cap (6 s) with `working` or `held` from `brain_answer`, moves the turn to a task, and delivers the result as a user-role turn plus `task_done` on the socket; chat polls | `sakha` and `search` `NON_BLOCKING`; results `WHEN_IDLE` to the open call, user-role turn after a reconnect; the `tasks` table, queue and events of section 4 | `gemini-3.8-live-extended-thinking`: non-blocking only, `interaction_status`, "streaming verbal updates" built in |
| First sound after the question | about 1 s when the brain answers within the cap, else the cap (6 s) then talk | about 1 s, the model talks at once (ADK: 14.4 s to 1.2 s with a streaming tool) | unknown; thinking adds latency |
| Tokens | as today | more output audio (25 tokens a second while it talks, report 48 section 2.1) and a second turn per result | more: reasoning tokens |
| Complexity | low: `talk.py`, `front.py`, one socket event, the chat screen's poll | medium: the table, migration, queue, workflow, bus, three clients; the reconnect and duplicate cases | medium plus a model trial from zero; no `scheduling` allowed (1007); Nepali unknown |
| Fidelity to `say` | kept: the probe's "as written every time" was measured on a blocking tool | the model composes while waiting and may paraphrase the late result (LiveKit 7 of 15; report 49 section 5.1's drift) | unknown |
| ADR 0010 | unchanged: the brain's Guard, cards on the `turn` message | a task that needs approval is announced, never executed; the card reaches the phone as today | same as B |
| ADR 0030 | unchanged | `turn_id` on the task, read-only second runs, taint carried on the row | same as B |
| Risk | the user-role injection may stay mute (device reads) | silent turns after tool responses (open fault), lost results on reconnect (section 2), duplicate calls, claims of done (the eval) | highest: a second untested model in front of real people during the beta |

Recommendation: A now, B next, C not now.
A removes the passive front this week with no model change to grade except the front eval's candidate, and every piece of it (the `tasks` row, the socket events, the chat poll, the honest statuses) is what B reuses.
B is the shape the founder described, and it goes on a `try/` branch with the front eval's four new cases and the trial's two numbers, the claim rate and the share of results spoken within 10 s of landing, before `talk.py` changes on `main` (ADR 0027).

Build list, in order, with rough effort:

| # | Work | Hours | Verify |
|---|---|---|---|
| 1 | `talk.py` hands `brain_answer(say, held=...)` to the front; `BUSY` and `SORRY` get a status too; the `working` and `held` sentences in `chat.in_their_way` | 2 | a route test per status; the front eval's `held-twice-never-claims` |
| 2 | `tasks` table and migration (RLS, grants, sealed columns in `SEALED`, `turn_id`, index on `user_id, status`), `chat:task` in `REPLIES` and the lookups | 4 | `test_schema_isolation`, the sealed-columns test, `test_definer_owner_rls`, `alembic check` |
| 3 | `TASK_QUEUE`, `run_task`, `enqueue_task`, the per-user cap of 5, the sweep's requeue, `forget_workflows` | 6 | the stack smoke test (stop mid-task, start, it finishes); `crash_run.py --beside` |
| 4 | The 6 s cap in `_brain`: answer within it or move the turn to a task; the late result as a user-role turn and `task_done`; the device-read fallback | 4 | a route test with a slow fake turn; the founder's phone |
| 5 | Socket events and the phone: a "queued" line in the dock's status, a "done" beat, "needs your yes" opening the card | 4 | jest on `TalkPill`; `tools/check.sh mobile` |
| 6 | `GET /v1/tasks` and the web and phone chat screens' poll, the task's reply shown as a message | 4 | route tests; Playwright for the web |
| 7 | `front.INSTRUCTIONS` status rules and the four eval cases; the claim-rate log line | 3 | `pa_sakha_evals.front --variant candidate` beats `current`, run when no tester talks |
| 8 | `google-genai` to 2.34.0 (ADR 0038), `api_version` as a setting | 2 | `uv lock`, `test_llm_registry`, Talk on the phone |
| 9 | B on `try/non-blocking-front`: `NON_BLOCKING` on both tools, `WHEN_IDLE` results, the 2.5 s window, duplicate-call latch per turn, reconnect fallback, the transcript-without-audio guard | 10 | the trial: claim rate, results spoken within 10 s, `said_share`, silent-turn share, against A on the same script |

About 29 hours for A (1 to 8) and 10 more for B's trial.

## Sources

- SDK in the venv: `.venv/lib/python3.14/site-packages/google/genai/types.py` (lines cited above) and `live.py:168-178`, google-genai 2.25.0.
- Google, Gemini 3.8 Live model page, September 2026: https://aistudio.google.com/docs/models/gemini-3.8-live (checked 2026-11-07)
- Google, Tool use with the Live API: https://aistudio.google.com/docs/live-api/tools (checked 2026-11-07)
- Google, Asynchronous function calling with Gemini Live API: https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/live-api/asynchronous-function-calling (checked 2026-11-07)
- Google, Developer's guide to Gemini 3.8 Live: https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/guides/gemini-3-8-live (checked 2026-11-07)
- Google, Migrate from Gemini 2.5 to Gemini 3.8 Live: https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/live-api/migrate-from-gemini-2-5-to-gemini-3-8-live (checked 2026-11-07)
- Google, Live API best practices: https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/live-api/best-practices (checked 2026-11-07)
- Google, Live API capabilities: https://aistudio.google.com/docs/live-api/capabilities (checked 2026-11-07)
- Google, Session management: https://aistudio.google.com/docs/live-api/session-management (checked 2026-11-07)
- Google, Thinking in the Live API: https://aistudio.google.com/docs/live-api/thinking (checked 2026-11-07)
- Google, Live API WebSocket reference: https://aistudio.google.com/api-reference/live (checked 2026-11-07)
- Google Developers Blog, "Build a Voice Agent That Never Goes Silent using ADK", 2026-10-19: https://developers.googleblog.com/step-by-step-guide-build-a-voice-agent-that-never-goes-silent-using-adk/ (checked 2026-11-07)
- livekit/agents issue 7302, opened 2026-09-16: https://github.com/livekit/agents/issues/7302 (checked 2026-11-07, unconfirmed by us)
- livekit/agents-js issue 2593: https://github.com/livekit/agents-js/issues/2593 (checked 2026-11-07, unconfirmed by us)
- pipecat-ai/pipecat issue 4118: https://github.com/pipecat-ai/pipecat/issues/4118 and `src/pipecat/services/google/gemini_live/llm.py`: https://github.com/pipecat-ai/pipecat/blob/main/src/pipecat/services/google/gemini_live/llm.py (checked 2026-11-07)
- googleapis/python-genai issue 3078, opened 2026-10-08: https://github.com/googleapis/python-genai/issues/3078 (checked 2026-11-07)
- Repository at 4e275a5: `packages/core-py/src/pa_sakha_core/front.py`, `services/api/src/pa_sakha_api/routes/talk.py`, `services/api/src/pa_sakha_api/turns.py`, `services/api/src/pa_sakha_api/workflows.py`, `packages/core-py/src/pa_sakha_core/chat.py`, `evals/src/pa_sakha_evals/front.py`, `docs/architecture/talk.md`, `docs/plan/progress-log.md` (2026-11-07, item 13), ADR 0010, 0030, 0038, report 48 and 49.
