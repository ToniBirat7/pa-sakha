# 29 - What is missing: an audit of tests, failure paths, speed and the clients

Written: 2026-10-04.
Scope: what the code in `main` at commit 0a85e21 does not test, where it fails badly, where it slows down as a person's history grows, and what the three clients do when something goes wrong.
Read first: [report 28](28-weight-latency-and-fault-tolerance.md), [report 19](19-agent-state-and-production.md), [ADR 0031](../adr/0031-client-software-one-inbox.md).
The founder asked, with no Windows machine at hand, for a pass over everything that is missing or left: tests, optimisation, features, fault tolerance and performance.
Method: three read-only passes over the repository by research agents (tests, the server, the clients), with no model calls, no network and nothing run.
Each finding is marked "reported" (an agent read the path and I have not yet) or "checked" (I read the code myself, or reproduced it, before or while fixing it).
Sizes and times in this report are estimates from reading unless a line says measured.
No external source was opened for it; three library behaviours the agents read in the installed packages are named in section 2 and are checked again when the fix is written.
Plain hyphens only; one sentence per line.

## 0. Summary

1. About 80 findings, none of them a breach of a safety bar.
   The worst are ways to lose something quietly: a day's morning plan after a short database fault, a capture that is never sorted, words typed in the web app, captures kept offline by the pill.
2. Nothing found needs Windows, a phone or the founder to fix.
   All of it can be proven on Linux with the existing test kinds.
3. The server holds up for one person today and has several places that grow with history or with the number of people: deletes that scan whole tables, sweeps without indexes, reads that decrypt every row.
4. No database statement, lock wait, KMS call or sign-in key fetch has a deadline of ours.
5. Six invariants the project states as rules have no test that would fail if they broke.
6. The clients treat every failure as either "signed out" or a raw error string, and several screens stay at "Loading" for good.
7. The order of work is in the [implementation plan](../plan/implementation-plan.md), track R.

## 1. Things that can be lost quietly

| # | Where | What happens | State |
|---|---|---|---|
| L1 | `services/api/src/pa_sakha_api/workflows.py` (`ritual`, `reminder`, `ritual_sweep`) | A ritual's workflow id is the person, the kind and the day; a reminder's is the item and its time. The step tries three times, five seconds apart, then the workflow ends, and every later sweep enqueues the same id, which DBOS treats as already done. A 20 second database fault at 07:00 loses that morning's plan in spite of the four-hour window, and a failed reminder is never delivered | checked (code) |
| L2 | `packages/core-py/src/pa_sakha_core/keys.py` (`KmsKeyWrapper.unwrap`) | Every KMS client error, throttling and server faults included, becomes `DecryptionError`, which the workflows read as "this person's keys are gone" and stop for good | checked (code) |
| L3 | `routes/dumps.py`, `routes/documents.py` | The event is committed and then queued. When the queueing fails, nothing finds it again: the replay sweep only returns extractions that are held or failed, and there is no extraction row. A dump is queued again when the client retries; an uploaded document has no client id and is never sorted | reported |
| L4 | `core/dump/extract.py` (`propose_goals` after the commit) | When proposing goals fails after the extraction is stored as done, the retry sees "done" and the goals the dump stated are dropped | reported |
| L5 | `core/documents.py` (`store`, `delete_document`), `routes/me.py`, `routes/webhooks.py` | Bytes are written before the row commits (a blob no row names when the commit fails) and deleted before the delete commits (a row that names bytes that are gone, and a 500 on download). Account deletion commits, then removes files, then queues the deletion at WorkOS; a fault in between leaves files on disk and the WorkOS user in place | reported |
| L6 | `packages/ui/src/components.tsx` (`CapturePill`), `apps/web/src/pages/Today.tsx` | The web capture box clears when its handler returns, and the handler swallows its own error: a capture that fails shows an error and the words are gone | reported |
| L7 | `apps/desktop/src-tauri/src/lib.rs`, `outbox.rs` | Every credential store error reads as "nothing stored". So a failed read makes a new outbox key, after which the old file never opens; a failed read of the refresh token clears the outbox; a file that does not open is treated as empty and overwritten | reported |
| L8 | `apps/web/src/pages/Chat.tsx`, `apps/mobile/src/session.ts` | After a lost stream the text is put back over whatever was typed since, and a second Send uses a new client id while the first turn is still running on the server: the message is stored twice and two turns run | reported |
| L9 | `packages/ts-core/src/once.ts` with the web callers | `sendOnce` sends again after any throw, and the web wraps a call that throws on every error status: a 422, 429 or 503 is sent twice, against the function's own comment | reported |

## 2. No deadline of our own

| # | Where | What happens | State |
|---|---|---|---|
| D1 | `core/db/session.py` | The engine sets no connect, statement, lock or idle-in-transaction timeout. A lock wait or an unreachable host holds one of 15 connections for as long as it lasts, and the door then answers 503 to everyone | checked (code) |
| D2 | `core/keys.py` | The KMS client is built with botocore's defaults (60 s to connect and to read, as the agent read them in the installed package), inside a database session | checked (code); the default is reported |
| D3 | `services/api/src/pa_sakha_api/auth.py` | The signing-key client is built with its defaults (30 s, keys read again every 300 s, as read in the installed package). A failed fetch becomes "invalid token": an outage at the identity provider tells every client its session ended | reported |
| D4 | `core/memory/store.py` (`one_writer`), `memory/retrieve.py` | The memory writer locks the person's `users` row `FOR UPDATE`, which blocks every insert into a table that references that row (a chat message, an audit row, a model call) until it commits | reported |
| D5 | `core/connectors/calendar.py` | One transaction stays open across up to five calls to Google of 10 s each; reading changes has no page limit; a channel is made at Google before the transaction that stores it commits | reported |
| D6 | `services/api/src/pa_sakha_api/turns.py`, `app.py` | Shutdown waits for streamed turns without a limit, past the platform's kill, so the workflow engine is not stopped and the last spans are not sent | reported |
| D7 | `workflows.py` (`late_answer`, `forget_in_workos`) | A workflow that sleeps holds one of the queue's 8 places (as the agent read DBOS). Eight held chat messages stop every reminder, ritual and calendar sync for half an hour; eight WorkOS deletions that fail for good stop the queue | reported |
| D8 | `packages/ts-core/src/api.ts`, `stream.ts` | No request from the web app or the phone has a timeout, and a stream is read with no idle limit although the server sends a line every 15 s. A connection that goes silent leaves "Thinking" until reload | reported |
| D9 | `apps/desktop/src-tauri/src/api.rs`, `auth.rs` | One 20 s limit for every request, a 10 MB upload included, with the session lock held across the network; sign-in waits 300 s with no cancel | reported |

## 3. Work that grows with history or with the number of people

| # | Where | What happens | State |
|---|---|---|---|
| G1 | `core/db/models.py`, no migration | Nine foreign keys with SET NULL or CASCADE have no index on the referencing column (`facts.subject_entity_id`, `facts.object_entity_id`, `facts.superseded_by`, `items.person_entity_id`, `audit_log.approval_id`, `attachments.event_id`, `pages.anchor`, `pages.goal_id`, `debug_captures.consent_id`). Deleting a parent row scans the whole child table, for everyone, once per deleted row: an account deletion becomes thousands of scans in one transaction | reported |
| G2 | migrations 0014, 0011, 0008 | Three sweeps read across everyone with no index for their filter: the consolidation roster (the newest fact and event of each person, every 15 minutes), due reminders (every 5 minutes; reminded items stay candidates), replayable extractions (failed ones past their limit are returned for ever) | reported |
| G3 | `core/rituals.py` roster | The ritual roster returns everyone with rituals on and does not look whether today's is made, so for the four-hour window each sweep enqueues everyone again | reported |
| G4 | `workflows.py` (`purge_workflows`) | At most 1,000 finished workflows are deleted a day, and the schedules alone finish about 890 | reported |
| G5 | `core/memory/store.py` (`remember`) | Each new fact decrypts every live fact and entity of the person, on the event loop, under the person's lock: a dump with 10 facts at 5,000 stored facts is 50,000 decrypts | reported |
| G6 | `core/agent/guard.py` (audit), `core/dump/extract.py` (`load_items`), `core/rights.py` (`knowledge`, export), `core/agent/tools.py` (`replaced`) | Reads with no limit that decrypt every row: the audit log on every view, every open item on every turn, every entity for the inbox badge, three queries a fact for an export, every superseded fact on each write tool call | reported |
| G7 | `core/memory/pages.py` (`core_page`) | The first turn after a dump compiles every page on the request path | reported |
| G8 | `core/documents.py`, `core/pdftext.py` | A 10 MB seal and hash on the event loop; a Word file (a zip) is expanded in the API process, where a web page and a picture go to a limited child | reported |
| G9 | `routes/chat.py` and the clients | The conversation read returns the last 50 messages and has no cursor: nothing older can be read on any client. The memory and audit lists draw every row at once | reported |

## 4. Rules with no test that would fail

Held today, as the agent found them: row security on every user table, the list of sealed columns, the rotator's grants, the trace attribute allowlist, tool tier and sinks pinned by hash, training endpoints off, sensitive facts out of pages.

Not held:

| # | Rule | What is missing |
|---|---|---|
| T1 | Every tool call goes through `Guard` | A scan of the source: an agent is built with tools in one place only, and a tool's `run` is called only in the guard |
| T2 | A prompt reads earlier messages only through `chat.later_text` | A turn after a tainted message with no clean form; the withheld marker appears in no test |
| T3 | A link is fetched only by `links.fetch` | A scan for HTTP clients built anywhere else |
| T4 | Fetched HTML is never parsed in the API process; Pillow is never imported there | A test that the page reader is not called in process; a subprocess that imports the API and looks at what was loaded |
| T5 | A new `facts` column that retrieval reads joins both triggers | A test that reads the triggers' column lists from the catalog |
| T6 | Copy never says the five banned words | A scan of the strings people see |
| T7 | Every route needs a signed-in person | One test over every path in the OpenAPI document with no credentials, apart from a public list |
| T8 | A stranger's id is a 404 | Covered for approvals, dumps, rituals, documents and why; not for facts, items, nudges, questions |
| T9 | Workflow records hold ids only | The scan of schema `dbos` runs after one workflow only |

Failure paths with no test: the same client id arriving while its turn still runs; a model that returns output the schema refuses (both the chat and the extraction catch only two error types, so this is a 500); a tool whose `run` raises; two approvals of one action at once; a tool that writes and then outlives the turn's deadline; an upload over the size limit; a stored file that was changed or is missing; two turns of one person at the spending cap; the operator commands (`reseal`, `debug`, `ops`), first run in production.

Tests that fail by construction at some hour: five API tests depend on the wall clock in Kathmandu (a module-scoped "now", an event at 23:54, an evening six hours ahead that passes midnight after 18:00), four assert an elapsed time, and seven use a fixed sleep as proof that nothing happened.

## 5. The clients when something goes wrong

| # | Where | What the person sees | State |
|---|---|---|---|
| C1 | `apps/web/src/App.tsx` | A busy API (503, 429) shows the sign-in page, or the onboarding form to someone who finished it; offline is "Loading" for good | reported |
| C2 | `apps/mobile/src/session.ts`, `Home.tsx` | Opening the phone app offline shows "Opening" for good, so the offline queue cannot be reached from a cold start; a refused refresh leaves the tabs up with an error line | reported |
| C3 | `apps/desktop/src-tauri/src/lib.rs` | The pill opened offline after a restart says "Sign in once" instead of taking the capture | reported |
| C4 | `apps/web/src/api.ts` | Alerts that read "busy", "Failed to fetch" or "(429)"; `Retry-After` is read by nobody | reported |
| C5 | `apps/web/src/pages/Today.tsx` | One of five reads failing leaves Today at "Loading" with no retry; a later success never clears an old error; no action disables its button, so a second click keeps a page twice | reported |
| C6 | approvals on web and phone | The result of an approved action is thrown away: the card disappears also when the action failed; Approve can be pressed twice | reported |
| C7 | the sorting poll, the late-answer poll | "Sorting" stays for good after a minute; "The answer will appear here" stays after nobody is looking | reported |
| C8 | web accessibility | Navigation moves no focus and sets no title; a reply is not announced; Devanagari text has no `lang`; Enter sends while an input method is composing; a crisis reply differs by colour only | reported |
| C9 | built on the server, reachable by nobody | Feedback on a nudge and muting a kind; pasting someone else's words into chat as untrusted; the reason, approver and arguments of an audit row; a fact's dates and source; the time of a message | reported |
| C10 | Android behind the web | No account deletion in the app (a Play requirement, ADR 0031), no settings screen, no documents list, no links, no connections, no export; sign-out fails offline | reported |

## 6. What this pass did not look at

- The eval harness and its suites.
- Infrastructure code (there is none for staging yet, ADR 0022).
- Anything on Windows or on a device: the pill's hidden-window fault, cold start on a phone.
- Load: nothing was run, so no number here is measured.
