# 0030. State that survives: taint, exactly-once messages and actions, durable turns

- Status: Accepted (2026-10-02, [A-41](../plan/open-questions.md))
- Date: 2026-10-01
- Deciders: founder
- Refines: [0005](0005-backend-stack.md), [0010](0010-agent-safety.md), [0021](0021-sealed-memory-store-and-in-app-retrieval.md)

## Context

The founder asked that state, long-term memory, context and tools be "production grade, engineered well" (2026-10-01).
An audit of the code against that bar found 24 properties, of which the store, the policy engine, approvals, the audit log and tracing already hold, and these do not ([report 19 section 6](../research/19-agent-state-and-production.md), read from the code, not from failing tests):

1. Taint ends with the turn, while the conversation the next turn reads can carry someone else's words: a forwarded message's fields written into a reply, calendar titles in the morning plan, a quoted document.
   The next turn then writes without approval, and `remember_fact` stores at the trust of the person's own words.
2. Nothing said in chat becomes memory unless the model calls a tool; the prompt keeps the last 12 messages.
3. A retried `POST /v1/chat` or `/v1/dumps` is a second message: no client id.
4. A turn is one HTTP request; a crash mid-turn leaves a message with no answer.
5. An approved action is claimed, run and audited in three transactions; a crash between them leaves "approved" with no effect and no audit row.
6. Workflows carry no explicit version, so a deploy can strand one that was in flight; account deletion at the sign-in provider is the one that matters.
7. Approved actions run in the time zone of the device that approved, not the one the card was made in.
8. No backups or restore drill, no key rotation, and workflow ids that still name a deleted person.

The frameworks agree on the pattern for a turn that waits on a person: persist the pause, resume from stored state, make every effect idempotent by a key ([report 19 section 1.2](../research/19-agent-state-and-production.md)).
Our constraint is that the workflow engine stores inputs and outputs unsealed, so workflows carry ids only and anything paused is sealed in our own tables.
Memory poisoning works 85 to 100% of the time undefended, and keeping recalled or replayed untrusted text away from the planner is the defence that holds (report 19 section 2).

## Options considered

For taint across turns:

1. Carry taint forward: a turn is tainted while any message in its window is.
   Safe, but with a calendar connected the morning plan would taint every turn after it, and each small change would need an approval card.
2. Keep untrusted words out of later prompts: a message that carried them is marked, and later turns see a placeholder instead of its text.
   Safe with no extra cards; the cost is that a follow-up about that content needs the content given again.
3. Leave it to the model and the evals: not acceptable against an absolute bar (A-20).

For the rest: adopt a framework's durable agent (stores model output unsealed), or extend what exists (ids-only workflows, sealed rows, idempotency keys).

## Decision

- Taint: option 2.
  A stored message records whether its text carries words the person did not write; the conversation block of a later prompt replaces such a message with a line saying so.
  A turn is tainted only by what it reads itself, as today, or by the answer to a question asked in a tainted turn ([ADR 0028](0028-questions-instead-of-guesses.md)).
- Messages and captures carry a client-made id; sending the same id twice returns the first result.
- An approval records the time zone it was made in and runs in it; its states gain "executing" and "done", the tool gets the approval id as its idempotency key, and a sweeper reports any that stall.
- A turn runs as a workflow keyed by its message id, carrying ids only; the request waits for it and the client falls back to reading the conversation.
- Workflows carry an explicit application version, and "start, redeploy, it finishes" is tested on the stack.
- What the person says in chat is read into memory by the same extraction as dumps, debounced, on the per-user memory queue (ADR 0026).
- Every fact version records the registry version and prompt hash that wrote it, so a bad prompt or model can be reverted for one person or all.
- Extend, do not adopt: no framework holds paused agent state for us.

Order: taint first (a safety bar), then idempotent messages, approvals, durable turns, chat into memory, versions and rollback.
Backups, key rotation and deletion from workflow rows belong to staging ([ADR 0022](0022-staging-on-ecs-fargate-with-opentofu.md)).

## As built (2026-10-01)

- Taint: `MessageContent.tainted` and `clean`, read through `chat.later_text`; the morning plan's clean form drops event titles and model-written reasons.
- Client ids: migration 0026 (`client_id` on events and messages, unique per person); a second arrival returns the first result; the web, Android and desktop clients send ids and try once more when a connection drops.
- Approvals: the card's time zone is sealed with its arguments and the action runs in it; migration 0027 adds "done" and "failed", written with the audit row.
- A catalog-wide row security test.

- An approval with no record of having run after five minutes is listed in the person's trail as "unknown".
- Workflows run under one fixed application version (the workflow engine's patching mode), so a deploy that changes workflow code still finishes what was in flight; a test starts an account deletion, stops, starts again as changed code, and sees it finish.
  A change to the steps of an existing workflow must go behind a named patch.
- Workflow records no longer outlive the person by 30 days (problem 8): a workflow about one person is recorded as theirs (the engine's `authenticated_user`, a user id only), and deleting the account cancels what is still to run and deletes the records of all that stopped (2026-10-08).
  One running at that very moment is cancelled at its next step and its record goes with the 30-day purge.
  So do the sweeps' own records, whose step outputs list the user ids they queued: the person's id is gone from them only after 30 days, as from backups.
- A turn cut short is finished (migration 0028): every five minutes a sweep finds the messages that got no reply after five minutes, through a lookup that returns ids and a time zone and no content, and a workflow keyed by the message id answers each as a late reply, the way a message held for a busy model is answered.
  A message older than an hour, or one that came with forwarded content (never stored), gets a plain "I did not get to answer this message. Please send it again."
  This is not the decision's "a turn runs as a workflow": the normal path is unchanged, and only the turn that died is run again.
  A workflow per turn would also run the whole model step again on recovery, since the engine may not keep model output, so the outcome is the same for less change; the decision above stands until the founder accepts this reading (Q-41).
- The add-item tool refuses the same open item (title, date, parent) added again within ten minutes, so a turn run again, or a model that calls twice, adds one.
  Other tools are not guarded this way: a fact stored twice is merged by the memory gate, and approval cards and questions already refuse repeats.
- After a review of that first build ([report 24 section 6](../research/24-interrupted-turns-and-repeated-effects.md)): a live turn has a deadline of three minutes, shorter than the sweep's five, so the sweep never answers a turn that is still running, and no lease is needed; the workflow for a message always ends with something said, the answer or "I did not get to answer this message"; a reminder or a plan that lands after a lost message no longer hides it (migration 0029); the turn run again reads the conversation before the lost message in full; a lost message in crisis words gets the crisis lines.

- Since 2026-10-02: the stack smoke test stops the API with a dump just taken and checks that the next start finishes it; and a fact version written while a model was working (extraction, the filing of life areas, a chat tool) records the registry version and a hash of the instructions in force (migration 0030, `memory.store.written_by`), empty for a change made by hand.
  That is the half of rollback that cannot be added later: which versions a bad prompt or model wrote.

- Also since 2026-10-02: a goal said twice within ten minutes is one goal, as a task was; and the chat screens on web and Android look again for an answer whenever the last message is the person's own, not only after a hold.

Built since: the message id carried on what a turn writes, and with it a read-only second run when the first attempt already wrote (migration 0032, A-46); chat read into memory (2026-10-08, A-41); the revert command that uses the recorded writer (2026-10-08, `pa_sakha_core.memory.revert`, migration 0043).
The revert sends back what a named registry version or prompt hash added: a live fact it added waits to be confirmed again, and when it had replaced an older value, that value is active again and the new one waits beside it as a conflict.
Nothing is deleted, each change goes into the fact's history, and a fact the person confirmed or corrected after it was written is left alone; without `--apply` it only counts.

## Consequences

- A follow-up about a forwarded message or a document works only within the turn that read it, until a typed, quarantined summary can stand in for the text.
- Clients must mint ids and retry with them; this is also what an offline capture queue needs ([report 20 section 5.1](../research/20-client-software-2026.md)).
- Chat becoming memory raises what is stored about a person; whether that is wanted is the founder's call ([open questions](../plan/open-questions.md) Q-41).
- Third-party tools ([ADR 0029](0029-context-sources-and-coverage-map.md)) wait on the taint and approval changes here.

## As built (2026-10-02): a second run that cannot repeat a write

A-46 is built.
Items, approvals, questions and audit rows carry `turn_id`, the id of the message the turn answers, filled in by the column's default from a context variable (`pa_sakha_core.turn`), in the same transaction as the row (migration 0032).
When the sweep runs a turn again, `chat.done_before` looks for rows with that id.
None: the turn runs in full.
Some: the turn runs with read tools only and no question tool, and the prompt lists what was done, so the reply says so and asks what is missing.
A turn that read someone else's words gets a count and no titles.
Not built from report 24 item 5: `messages.reply_to` with a unique index, since the turn deadline (180 seconds) is already shorter than the sweep's wait (five minutes), so a live turn and a second run cannot both reply.

## As built (2026-10-11): more than one process, and a message whose process died

Found by running the API as two processes and killing it mid-work ([report 28 sections 12.5 and 12.6](../research/28-weight-latency-and-fault-tolerance.md)).

- Each API process runs its workflows under an executor id of its own and holds a Postgres advisory lock named after it for as long as it lives (`pa_sakha_api.alive`).
  With the id DBOS gives every process by default, a process that started took the running workflows of the others as left behind and ran each again.
  A process puts back on the queue only the work of ids whose lock is free.
- A message is stored with the id of the process that took it (`messages.taken_by`, migration 0048; an id, no content).
  A client that sends the same id again while the message has no reply is still told Sakha is answering when that process holds its lock, and is answered then and there when the lock is free, the way the sweep would answer it minutes later.
  Measured: turns cut off by a kill were answered 4 to 8 seconds after it once their clients sent again, where the sweep took about six minutes.
  For the person whose client does not send again (the web app reads the conversation until the reply is there), a process that looks for a dead process's workflows also looks for the recent messages it took and never answered (`cut_off_turns()`, migration 0049) and queues each for its answer once: 4 to 14 seconds after the kill.
  A process also knows which client ids it is answering at the moment, so a turn that failed in a process that lives on is answered when its message is sent again to that process.
  Such a process also marks the message as left (`taken_by`, migration 0050), so another process answers it when it is sent again there, or finds it at its next look.
  The five-minute sweep stays for the rest.
- A workflow can still be run twice at once, when a live process loses its lock for a moment.
  Sorting a capture and the late answer each write once then; two late turns at the same moment can still each call a tool that writes, which is not closed.

## Founder decisions (2026-10-02)

A-41: accepted.
Chat is a capture surface: what is said there becomes a fact only through the same confirmation as a dump.
A-46: a turn run again after its first run wrote something runs read-only, says what was done and asks for what is missing; what a turn writes carries its message id (built the same day, above).
Source: [open questions](../plan/open-questions.md), Answered.
