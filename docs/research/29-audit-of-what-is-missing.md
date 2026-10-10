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
- Load: nothing was run, so no number here is measured. The first run was made on 2026-10-11: [report 28 section 12](28-weight-latency-and-fault-tolerance.md).

## 7. What was done about it, and what the checking corrected (2026-10-04)

Each line was checked in the code or reproduced before it was changed.
"Fixed" means there is a test that fails without the change.

| Finding | State | Notes from checking |
|---|---|---|
| L1 | Fixed | The workflow id now changes every 15 minutes, and the sweep leaves out rituals already made (a new lookup, `made_rituals`). Reproduced: a ritual that failed once was not made by a second sweep in the same slot and was made by the next |
| L2 | Fixed | Only five KMS error codes mean the key will never open; anything else is passed on. The fake KMS answers a wrong key with a plain denial where AWS says `IncorrectKeyException`, so that one case is checked against AWS's documented code and not against the fake |
| L3 | Fixed | A capture is written with a record that it is owed a sorting, in its own transaction; the replay sweep queues it under the first attempt's workflow id, so one that was queued after all is not queued twice. The route no longer fails when the queueing does |
| L4 | Fixed (2026-10-05) | Reproduced with a test that ends the process between the two transactions: the capture was stored as sorted and its goal was gone. The guard now writes a proposed card and its audit row in the transaction that stores the capture as sorted, so both are kept or neither is, and a capture whose card cannot be written is sorted again by the sweep. The three tries are gone with the gap they covered |
| L5 | Fixed, one case left (2026-10-05) | Bytes are removed when the record fails inside the transaction and deleted only after the row's deletion commits; a missing or changed file is a 404. A transaction that failed after the row was written, or whose commit failed, left a sealed file no row names: reproduced, and since 2026-10-05 the bytes are deleted whenever the transaction that was to name them is rolled back. Left: a process that dies between writing the bytes and the commit leaves such a file until the account is deleted; closing that needs a sweep that compares the store with the rows. Account deletion queues the WorkOS deletion whatever the disk says. A process that died between the commit and the queueing left the WorkOS user for good, since no account was left to ask again: since 2026-10-05 the deletion writes that WorkOS is still to be asked in its own transaction (`identity_deletions_owed`, the WorkOS user and session ids only), the row goes once the work is queued, and a sweep every ten minutes queues what is left; a test ends the request there and the sweep finishes it |
| L6, L8, L9 | Fixed | Browser tests with the route failed and aborted |
| L7 | Fixed, not run on Windows | A store that cannot be read gives no key and makes none, and is not a sign-out; a file that does not open is moved aside; the file is synced before the rename |
| D1 | Fixed | Lock 5 s, statement 30 s, idle in transaction 120 s, connect 5 s, for the app role. A request ended by one is answered 503 with `Retry-After`. The rotation job's own login has no such limits, on purpose: it is a batch job |
| D2 | Fixed | The defaults were read again in botocore: 60 s to connect and to read |
| D3 | Fixed | The defaults were read in the installed PyJWT: 30 s a fetch, keys kept 300 s, and it already waits 30 s between forced fetches for an unknown key id, so the "fetch per request" part of the finding did not hold |
| D4 | Fixed | Reproduced: with the old lock a capture waited for the whole of a memory write. The lock is now the one an update takes, which still excludes a second writer and an account deletion |
| D5 | Fixed (2026-10-05) | Reproduced with a stand-in Google that counts the connections out of the pool while it is asked: one for each of the three calls. A sync now reads the vault in one transaction, asks Google with none open, and writes in a second; a calendar disconnected meanwhile gets nothing written and the channel just made at Google is closed again. One read of changes follows 40 pages at most. Disconnecting still asks Google twice inside its transaction |
| D6 | Fixed | A stop waits 100 s at most |
| D7 | Fixed | A queue of their own for the three workflows that sleep. That a sleeping workflow holds its place was not measured here; the change is safe either way |
| D8 | Fixed | 30 s a request, 200 s for a turn, a file or a link, 45 s of silence on a stream |
| D9 | Fixed, not run on Windows (2026-10-05) | A file has 180 s and other requests 20 s, with 10 s to connect; the session lock is taken for a token and not held while a file travels; a sign-in can be cancelled and a new one ends the last. One more found on the way: connections to the loopback listener are taken one at a time and were read with no limit, so one that said nothing kept the browser's callback out; it is dropped after 5 s |
| G1 | Fixed | The catalog test found 11 foreign keys without an index, not 9: `debug_reads.capture_id` and `document_chunks.user_id` as well |
| G2 | Fixed | The indexes are added. One part did not hold: `due_reminders()` already leaves out a reminder that was delivered. Failed extractions past their limit were still returned to the sweep for ever; since migration 0039 (2026-10-05) the function leaves them out, and a test holds its limit to the code's |
| G3, G4 | Fixed | |
| G5 | Narrowed, and the rest measured (2026-10-05) | A write opens only the facts about its own subject. Facts about the person themselves are still all opened for each new one. Measured on a synthetic person, ten new facts in one capture: about the person, 0.47 s at 2,000 facts (400 of them theirs) and 5.9 s at 20,000 (4,000 theirs), all under the person's row; about one of 300 people, 0.20 s and 0.60 s. Left as it is until someone has thousands of facts about themselves: the fix is to open a subject's facts once a capture, which touches the write path every memory test leans on |
| G6 | Fixed where it was measured to cost (2026-10-05) | The audit log: newest first, 100 at most, with an index. The export: measured at 15.1 s and 10,022 statements for 2,000 facts and 300 people, because each fact asked for its history in three statements and opened every name again; it now reads each table once, 0.6 s and 23 statements at 2,000 facts, 4.3 s at 20,000, and a test holds that the statement count does not grow with the facts. The inbox opens only the names its facts point at (11 ms to 3.5 ms at 300 people). Open items measured at 11 ms for 500 and are left whole: a limit there would hide tasks from a plan for no gain. The memory list is still drawn whole (0.13 s at 2,000 facts, 1.3 s at 20,000). The synthetic person had no fact history, so the export's history read is counted but not timed |
| G7 | Fixed (2026-10-05) | Compiling the pages measured at 0.16 s for 2,000 facts and 1.6 s for 20,000. The capture workflow's last step now compiles them with the index, so the next turn finds them; a turn still compiles what is missing, as after a correction by hand |
| G9 | Fixed for the conversation (2026-10-05) | The conversation read takes `before`, a message's id, and the web and the phone have "Earlier messages" (a browser test and a jest test; not on a device). The memory and audit lists are unchanged |
| G8 | Fixed for Word files (2026-10-05) | Reproduced: a Word file under 500 kB that expands to 20 MB of paragraphs kept the reader busy for more than four minutes in the API process, and was stopped unfinished. A Word file is now read in a child process with 10 s of CPU and 1 GiB, and one that costs more is kept without text. The seal and hash of a 10 MB file are still done on the event loop, and measured there (2026-10-05): 6 ms to seal, 5 ms to hash, 5 ms to write to the local store, so they stay |
| T1, T3, T4 (Pillow), T6, T7, T8 | Held now | `test_invariants.py` and `test_every_route.py`. T8 goes over every route that names a row by id, with a real row of someone else's |
| T2 | Held now | `later_text` tested with and without a clean form, and the reads of a stored message's text in `chat.py` are counted |
| T5, T9 | Held now (2026-10-05) | T5: a catalog test reads both triggers' column lists; every column of `facts` is on both or named as one retrieval does not read. T9: a test over the source holds that every workflow and step takes and returns only ids, counts and flags, and that a step's error carries only its type; the scan of what DBOS stored still runs after one workflow |
| HTML in a child | Held now (2026-10-05) | A test over the source: the readers of a page, a Word file and a picture are called only in their own modules, and everywhere else through the call that runs them in a limited child |
| A model that answers out of shape | Fixed for chat | Reproduced: `UnexpectedModelBehavior` passed through the turn as a crash. It is now held like a busy model. Extraction already handled it: the workflow records the failure and the sweep replays it |
| Two approvals at once, a tool that raises, a file over the limit | Held now | Each passed as written: the code was right and had no test |
| The same message id while its turn runs | Held now (2026-10-05) | Passed as written: the second arrival is told Sakha is still answering, the model is asked once, and both get the one reply |
| A tool that outlives the deadline | Held now (2026-10-05) | Passed as written: the task is stored, the turn is held, and the answer that comes later is offered no tool that writes |
| The operator commands | Held now (2026-10-05) | `ops health`, `kpi`, `debug read` and `reseal sweep` each run as a new process against the test database, with settings from the environment and under their own database roles: all four start and end cleanly. `reseal rewrap` is not run this way: it writes, and the test database is shared |
| Two turns at the spending cap | Open, with its size | Each run is limited to what was left of the day's cap when it started, so runs in flight together can each spend that much: the day's cap can be passed by at most what was left times the runs in flight less one. No reservation is made; left as it is while one person has one or two runs at a time |
| Two compiles of one person's pages at once | Found and fixed (2026-10-05) | Seen as a 500 in the browser tests' server log after the capture workflow began compiling pages: it and a screen reading the pages each found no page and each added it. Reproduced with eight compiles at once. The compiler now holds the person's row like any writer of memory, which also closes a compile storing a page of a fact's old value after a write's trigger had dropped it |
| Tests that depend on the clock | Fixed for what could be shown (2026-10-05) | The Python suite was run with libfaketime at 23:55 and 18:30 in Kathmandu, and the clock-sensitive modules from 23:58:30, 23:59:15, 23:59:45 and 00:00:30. Two tests failed across midnight, both reading "today's rituals" seconds after setting a time from the clock; a third skipped itself in the day's first two minutes. They now wait out midnight (a few minutes at most, once a day). The calendar tests passed at every start. Under the faked clock four sweep tests fail for a reason that is the method's, not theirs: Postgres keeps the real time, so a row looks hours old. The four tests that assert an elapsed time were read: three time the thing they are about (a child stopped at its limit, a chain that moves on, retrieval's budget) with room of four times or more, and passed with the machine at a load of 16; the fourth timed what could be counted, and now counts the attempts. The fixed sleeps are proofs that nothing more happened: a slow machine can make one pass when it should not, never fail a right run, so they are weak and not flaky, and are left Since the same evening the gate has a stage for it: `tools/check.sh clock` runs the whole Python suite from half a minute before midnight in Kathmandu, with the four tests the method cannot run marked `real_clock` and left out (1,166 passed) |
| C1, C4 | Fixed | |
| C3 | Fixed, not run on Windows | A start with no connection is not a sign-out |
| C5 | Fixed (2026-10-05) | Today loads in parts with a button to load again. One change to one thing at a time: a second click while a link, a file, a task or a plan is on its way does nothing (another task can still be ticked off), and the buttons that send a link or a file are disabled meanwhile; a browser test clicks three times and counts one request |
| C6 | Fixed (2026-10-05) | Approve and Reject are disabled while a decision is on its way, and the screen says whether the action ran, failed or had expired; on the web by a browser test, on the phone by a jest test and not on a device |
| C8 | Fixed in part on the web (2026-10-05) | Enter no longer sends while an input method is composing a word; a page change sets the title and moves focus to the page; Devanagari text in a conversation says its script. A crisis reply has a heavy left edge and is read out as urgent, and a finished reply is read out once. Not tried with a screen reader |
| C7 | Fixed on the web (2026-10-05) | A capture still unsorted after a minute says "Kept, not sorted yet"; a message nobody answered in the half hour says so. Writing the test found one more: when a request failed while the page watched a stored capture be sorted, the box kept the words, and sending them again made a second capture. A stored capture now always empties the box. The phone says the same two things since the evening of 2026-10-05, by jest tests |
| C9 | Fixed in part (2026-10-05) | A message says when it was sent, and an action in "What Sakha did" says why it ended as it did, on the web and the phone. Feedback on a nudge and muting were looked at and not built: nothing sends an unsolicited nudge yet (`rituals.may_nudge` has no caller), the only nudges are reminders the person asked for, and muting does not apply to those, so the buttons would do nothing. They belong with the first proactive nudge. Pasting someone else's words as untrusted is left |
| C10 | Fixed for account deletion (2026-10-05) | The phone's Memory screen deletes the account once "delete" is typed, lets go of the sign-in and of what the phone kept, and says so when the API did not delete it; by jest tests, not on a device. No settings screen, documents list, links, connections or export on the phone yet |
| C2 | Fixed, not run on a device (2026-10-05) | With a sign-in stored and no connection the phone opens on Today, so a capture is kept and sent later; that the person confirmed 18+ is remembered on the phone for this. When Sakha cannot say whether the interview was done, Today opens and the interview is asked at the next start. A stored sign-in the API refuses while a screen is open sends the phone back to signing in. Signing out with no connection now lets go of the sign-in on the phone |

One more thing the work showed: a browser test failed once with `net::ERR_NETWORK_CHANGED` while the page's own modules were loading.
That was the laptop's network changing during the run, not the code; the same stage passed when run again.
