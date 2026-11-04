# Hardening backlog (2026-11-04)

The founder asked on 2026-11-04 for every part to be robust, scalable and built to current practice, after voice on the phone felt slow.
Three read-only reviews ran that day (the voice path, the backend for production, the brain against current agent and memory practice), beside the writer's own measurements.
This file ranks what they found; each item is checked against the code before it is fixed, and a fix lands behind `tools/check.sh` (and a trial under [ADR 0027](../adr/0027-eval-program-as-release-gate.md) when it changes what a model is asked).
State: open, checked (read in the code and confirmed), done (with its commit), or not taken (with why).

## Voice: latency and lost turns

| # | What | State |
|---|---|---|
| V1 | Chat replies on Gemini arrive whole: the reply is an output tool's arguments, which `gemini-3.5-flash-lite` sends in one piece (first text after 8.17 s, against 0.77 s for the same reply as JSON text with a schema, measured 2026-11-04), so nothing is shown or spoken until the reply is written | checked; native JSON output for Google endpoints on a `try/` branch, trial before merge |
| V2 | The socket heard every utterance twice: the end's frame count never matched the peek's, because the silence that ends an utterance is streamed after it | done (1027fc5): `end` carries `peeked` when nothing was said after the peek |
| V3 | Time to first sound can reach 21 s: the stream route waits on two Gemini voices of 8 s each, the phone gives up at 5 s and asks for the sentence whole, which waits on them again, and the stream given up keeps spending the shared keys | done: a stream's first sound is waited on 3 s over all voices (`speaking.STREAM_FIRST_S`), and one rest table serves both ways of saying a sentence |
| V4 | Talking over Sakha while its reply is still being written loses the new turn: the interrupt stops the voice, not the request in flight, and socket replies carry no id | done on the phone's chat: a spoken turn is sent over a send in flight, which then ends with no error and no words put back (`Chat.tsx`, `sends`); reply events carry their id (V6) |
| V5 | A voice queue's `close()` after `stop()` still ends the old turn and can cancel the recording the person is in | done: a stopped queue does not end again |
| V6 | After a reconnect, `say` for the old reply is resent after the new `end`, and the old turn's `done` answers the new one | done: the owed reply is asked for before the utterance, and each reply event names its turn's id |
| V7 | The Live pill gets new callbacks on each chat render, which restarts listening mid-utterance; a stale `muted` can reopen the microphone | done: the pill reads what the chat passes from a ref, `muted` likewise, and a listen counter keeps an older listen from acting |
| V8 | The socket has no heartbeat: a half-open socket leaves Live on "thinking" until the 30 s words timeout | done: `ping` every 4 s while something is owed, and a socket silent for 10 s is opened again |
| V9 | The server reads nothing on a socket while it hears an utterance, and a send that fails after a hearing escapes as an error log | done: the end is heard in its own task, a send to a device that left is dropped, and a new `start` gives up the hearing |
| V10 | Spend never metered: cancelled peeks, hedge losers and a stream cut off by the player | part done: a stream is metered as it starts; peeks and hedge losers open |
| V11 | Barge-in loses the words said between detection and the listener's start, and listening reopens on `mic`, not the echo-cancelled source | done over the socket: the watcher's microphone, still open on the echo-cancelled source, is handed to the listen with every frame since speech was heard; on the clip routes the first word is still cut |
| V12 | The web's end-of-speech check runs on animation frames, which stop in a hidden tab while the microphone streams on | done: a 20 ms timer, which a hidden tab still runs at least once a second |
| V13 | Media3's start buffer may hold a short streamed sentence back near its length, and the 5 s guard then turns streaming off | open, measure first |
| V14 | Serial waits before the words and the first sound: a budget read and a commit between the provider's answer and the words; the stream starts only at its GET; a dump's pieces heard one after another | open |
| V15 | An old turn runs on after a barge-in and stores its whole reply as if said | open |

## Backend: production and scale

| # | What | State |
|---|---|---|
| B1 | `/ready` is held by the busy check and shares the pool with workflows, so a burst marks a healthy task unhealthy; it stays green when DBOS or the lock has died | done: `/ready` is never turned away and answers ready while every connection is busy, waits 2 s at most on the database, and is not ready once the lock watcher has not looked for 90 s (`alive.LATE`); DBOS's own health is not read |
| B2 | Blocking S3 calls (get, a 10 MB put, deletes, keys) run on the event loop, up to 30 s with retries | done for requests (store, read, delete); the key rotator and the restore replay are commands and stay as they are, and the undo of an upload rolled back is still on the loop |
| B3 | Per-process state breaks with more than one task: voice tickets, the link throttle, key and voice rests | open; tickets first |
| B4 | No process-wide cap on file-reading child processes (1 to 2 GiB each) in a 1 GiB task | done: two at once a process (`documents.READERS`); others wait 30 s, then 503 with Retry-After, and nothing is stored |
| B5 | The load balancer's idle timeout (120 s) is shorter than a turn's deadline (180 s) for routes that send nothing while a turn runs | done: 240 s (`infra/tofu/alb.tf`) |
| B6 | Every deletion lists the whole `undone/` prefix inside its transaction, which grows with users | done: a deletion writes its record or note and nothing else, and the daily blob sweep prunes both prefixes (S3's lifecycle rule as well); `undone.drop` at an account deletion still lists every note, after its commit |
| B7 | No per-user cap on requests in flight or on live sockets | done for turns and sockets, per process: three turns at once (429 and Retry-After, nothing stored; `POST /v1/chat` now runs as its own task too) and three live sockets (4429); other routes are bounded by the pool's busy check |
| B8 | Migrations set no `lock_timeout` and build no index `CONCURRENTLY` | done: 5 s `lock_timeout` for every migration (a test holds a lock and sees it give up); `CONCURRENTLY` is a rule for new indexes on tables with rows (CLAUDE.md), since the existing ones were built on empty tables |
| B9 | The retrieval segment's format is a hash of source, so an edit to four modules cold-starts every user | open |
| B10 | The retrieval cache is capped by users, not bytes | open |
| B11 | Shutdown can run past the container's stop timeout when sockets or streams are open | done: an 80 s drain and 25 s on turns (it was 110 and 100, so up to 210 s against ECS's 120); the API's keep-alive is 250 s, above the balancer's 240 s idle timeout that B5 raised (it was 75, which would have answered 502s); a test reads both from the tofu files |
| B12 | The database connection budget per task is not written down or limited | done: 37 a task (`connections_per_task`, DBOS's pool now a setting), written against RDS's `max_connections` in infra/tofu/README.md, and a test holds the two to each other |

## Brain: closer to what Sakha is for

Items already on `try/` branches (semantic recall, follow-up queries, earlier values, shorter tool schemas) are left out.

| # | What | State |
|---|---|---|
| M1 | Tools chosen per turn by code, with a read tool that asks for more, so a turn fits Groq's minute on intimate turns | open, trial |
| M2 | The dated recent log (`recent.md`) in the chat and morning prompts' stable part | open, trial |
| M3 | Contradictions caught beyond an exact predicate: canonical single-valued predicates per life area, and a check that can only flag or supersede | open, trial |
| M4 | The morning plan grounded in free time, rules and routines, and checked in code (LLM-Modulo) | open, trial |
| M5 | Each memory stage scored on its own: stored, retrieved, cited, correct | open; model-free parts first |
| M6 | Time read from the question in code (English, romanised, Devanagari, Bikram Sambat) to filter retrieval | open; model-free recall suite first |
| M7 | Nightly consolidation that writes a shadow set, promoted by code checks or confirm cards | open, later |
| M8 | A weekly review that reads what happened to plans, cards and approvals | open, trial |
