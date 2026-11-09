# Hardening backlog (2026-11-04)

The founder asked on 2026-11-04 for every part to be robust, scalable and built to current practice, after voice on the phone felt slow.
Three read-only reviews ran that day (the voice path, the backend for production, the brain against current agent and memory practice), beside the writer's own measurements.
This file ranks what they found; each item is checked against the code before it is fixed, and a fix lands behind `tools/check.sh` (and a trial under [ADR 0027](../adr/0027-eval-program-as-release-gate.md) when it changes what a model is asked).
State: open, checked (read in the code and confirmed), done (with its commit), or not taken (with why).

## Voice: latency and lost turns

The open items here and the faults of the founder's first end-to-end test (report 48 section 1, D1 to D18) are sequenced as Phase 0 of [the replan of 2026-11-04](replan-2026-11-04.md); this table keeps their state.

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
| V10 | Spend never metered: cancelled peeks, hedge losers and a stream cut off by the player | done: a stream is metered as it starts; a listener request given up (a hedge loser, a peek overtaken by more words, the socket gone) is metered by the clip's length, Gemini at 32 tokens a second and Whisper by the second with its minimum when the length is unknown; such a request is not yet counted against its key's daily cap in `ops health` |
| V11 | Barge-in loses the words said between detection and the listener's start, and listening reopens on `mic`, not the echo-cancelled source | done over the socket: the watcher's microphone, still open on the echo-cancelled source, is handed to the listen with every frame since speech was heard; on the clip routes the first word is still cut |
| V12 | The web's end-of-speech check runs on animation frames, which stop in a hidden tab while the microphone streams on | done: a 20 ms timer, which a hidden tab still runs at least once a second |
| V13 | Media3's start buffer may hold a short streamed sentence back near its length, and the 5 s guard then turns streaming off | part done (Phase 0.3): the guard counts a playing player as begun and waits 6 s; the measure on the device stays |
| V14 | Serial waits before the words and the first sound: a budget read and a commit between the provider's answer and the words; the stream starts only at its GET; a dump's pieces heard one after another | open |
| V15 | An old turn runs on after a barge-in and stores its whole reply as if said | part done: the phone tells the server how much of a reply stopped early was heard, kept sealed beside it (`messages.heard`); later turns reading only that much is on `try/heard-cut` for its trial; the old turn still runs to its end |

## Backend: production and scale

| # | What | State |
|---|---|---|
| B1 | `/ready` is held by the busy check and shares the pool with workflows, so a burst marks a healthy task unhealthy; it stays green when DBOS or the lock has died | done: `/ready` is never turned away and answers ready while every connection is busy, waits 2 s at most on the database, and is not ready once the lock watcher has not looked for 90 s (`alive.LATE`); DBOS's own health is not read |
| B2 | Blocking S3 calls (get, a 10 MB put, deletes, keys) run on the event loop, up to 30 s with retries | done for requests (store, read, delete); the key rotator and the restore replay are commands and stay as they are, and the undo of an upload rolled back is still on the loop |
| B3 | Per-process state breaks with more than one task: voice tickets, the link throttle, key and voice rests | done: tickets are sealed rows in `speech_tickets` (migration 0060), written in the budget check's own transaction, taken once under row security, purged daily, and a second app instance streams a sentence the first took (test); link tries are rows in `link_tries` (0061), counted under a per-person advisory lock. Not taken: provider rests stay each task's, since a task finds a resting key in one refused request and sharing would write to the database on every provider error; the caps on turns and sockets hold per task; DBOS runs a scheduled check once whatever the task count |
| B4 | No process-wide cap on file-reading child processes (1 to 2 GiB each) in a 1 GiB task | done: two at once a process (`documents.READERS`); others wait 30 s, then 503 with Retry-After, and nothing is stored |
| B5 | The load balancer's idle timeout (120 s) is shorter than a turn's deadline (180 s) for routes that send nothing while a turn runs | done: 240 s (`infra/tofu/alb.tf`) |
| B6 | Every deletion lists the whole `undone/` prefix inside its transaction, which grows with users | done: a deletion writes its record or note and nothing else, and the daily blob sweep prunes both prefixes (S3's lifecycle rule as well); `undone.drop` at an account deletion still lists every note, after its commit |
| B7 | No per-user cap on requests in flight or on live sockets | done for turns and sockets, per process: three turns at once (429 and Retry-After, nothing stored; `POST /v1/chat` now runs as its own task too) and three live sockets (4429); other routes are bounded by the pool's busy check |
| B8 | Migrations set no `lock_timeout` and build no index `CONCURRENTLY` | done: 5 s `lock_timeout` for every migration (a test holds a lock and sees it give up); `CONCURRENTLY` is a rule for new indexes on tables with rows (CLAUDE.md), since the existing ones were built on empty tables |
| B9 | The retrieval segment's format is a hash of source, so an edit to four modules cold-starts every user | done: a fingerprint of what the code builds from probe facts in English, romanised Nepali and Devanagari (the columns' schema, the content fields and the built columns), with a `LAYOUT` number for what the probe cannot see; the same in every process whatever its hash seed; the change itself starts every user cold once |
| B10 | The retrieval cache is capped by users, not bytes | done: also 256 MiB a process by each snapshot's estimated size (about 800 bytes a fact, measured with tracemalloc at 2,000 and 20,000 facts); 256 users of 20,000 facts were about 3.9 GiB in a 1 GiB task |
| B11 | Shutdown can run past the container's stop timeout when sockets or streams are open | done: an 80 s drain and 25 s on turns (it was 110 and 100, so up to 210 s against ECS's 120); the API's keep-alive is 250 s, above the balancer's 240 s idle timeout that B5 raised (it was 75, which would have answered 502s); a test reads both from the tofu files |
| B12 | The database connection budget per task is not written down or limited | done: 37 a task (`connections_per_task`, DBOS's pool now a setting), written against RDS's `max_connections` in infra/tofu/README.md, and a test holds the two to each other |

## Interfaces: lag and access

Two read-only reviews on 2026-11-04 against the skills the founder added that day: the web app against Vercel's [web interface guidelines](https://github.com/vercel-labs/web-interface-guidelines) (checked 2026-11-04), and the phone app against the React Native skill.

| # | What | State |
|---|---|---|
| U1 | Phone chat: the end of every turn waited on the Today line (three more requests) before the reply being written gave way to its stored copy, so the reply showed twice and Send stayed off | done: the Today line is asked for beside the chat and never waited on, and the written reply goes in the same render as the stored one |
| U2 | Phone chat: every keystroke and streamed chunk drew every message again, reading each reply's markdown and building date formatters per row | done: rows are memoised (`MessageRow`, one read of a reply), the latest reply and the day lines are worked out once a render, formatters are made once, and a look that finds nothing new changes nothing; a FlatList and the React Compiler are not taken yet |
| U3 | Phone: animations re-attached native nodes on each render, and each message asked for the reduce-motion setting itself | done: interpolations made once, one setting for the app |
| U4 | Phone: targets under 44 dp (composer, header, reply actions with overlapping slop, Live pill, drawer, code copy), the first tap with the keyboard up only hid it, the chat jumped to the foot while someone read higher up, Back did nothing on "Keep this file?", sheets ran under the navigation bar, the link sheet's scrim held its buttons, "Photo" opened the same picker as "Document", and the drawer's fade out never played | done |
| U5 | Phone: the drawer's knowledge search only opens Knowledge; nothing searches, and there is no search route (facts load per group, so a filter on the phone would miss most) | done: `GET /v1/memory/search` ranks every fact the way a chat turn finds it (sensitive and unconfirmed ones too, nothing marked used), and Knowledge shows the matches first until cleared |
| U6 | Phone: the keyboard may cover the composer under edge-to-edge with `adjustResize`, and a long press on a reply may start text selection instead of its actions | open: to see on the device |
| U7 | Web: deletes happened at the first click; the drawer kept focus behind it and ignored Escape; a screen reader could not approve (hold only); sheets dropped focus on close | done: a delete asks once (`DeleteButton`), the drawer is a modal (focus in, Escape, the page inert), a click with no pointer or key asks for a second press, and sheets give focus back |
| U8 | Web: the voice wave painted at 60 fps for as long as the page was open and breathed under reduced motion; the browser bar kept its colour on the night voice home; number keys picked chat choices on Live; the streamed voice reply was announced whole at every chunk | done |
| U9 | Web: loading words without an ellipsis, a reply's headings a level too low, no h1 on sign in, Settings and the age check with no busy state, "Copied" that stayed, buttons with no hover, report links under 44 px for a finger, the sticky bars over a focused control, inputs with no name | done |

## Brain: closer to what Sakha is for

Items already on `try/` branches (semantic recall, follow-up queries, earlier values, shorter tool schemas) are left out.

| # | What | State |
|---|---|---|
| M1 | Tools chosen per turn by code, with a read tool that asks for more, so a turn fits Groq's minute on intimate turns | built on `try/light-tools` (eight tools and `more_tools` on a hard turn, 12,253 characters of fixed prompt against 18,377); its trial waits for a day the evals' Groq organization has its tokens (progress log item 78) |
| M2 | The dated recent log (`recent.md`) in the chat and morning prompts' stable part | open, trial |
| M3 | Contradictions caught beyond an exact predicate: canonical single-valued predicates per life area, and a check that can only flag or supersede | open, trial |
| M4 | The morning plan grounded in free time, rules and routines, and checked in code (LLM-Modulo) | open, trial |
| M5 | Each memory stage scored on its own: stored, retrieved, cited, correct | part done: the memory run scores each question with an answer to keep by stage and says where each wrong one was lost, with no model call; the numbers come with the next memory reading |
| M6 | Time read from the question in code (English, romanised, Devanagari, Bikram Sambat) to filter retrieval | suite first, done: the recall suite's when group (n1 to n10, a day, a few days ago, this and last week, a weekday, in three scripts) finds none of ten today; the reader and the retrieval change are on `try/time-words` for its reading (in the suite: ten of ten, MRR 0.93) |
| M7 | Nightly consolidation that writes a shadow set, promoted by code checks or confirm cards | open, later |
| M8 | A weekly review that reads what happened to plans, cards and approvals | open, trial |

## Review of 2026-11-09: workflows, context, retrieval, parallel work

The founder asked on 2026-11-09 for the architecture to be read for pitfalls: the agentic turn and its durable workflows, context engineering, retrieval, and work that runs side by side.
Four read-only reviews ran that day; each finding below was read in the code (and in DBOS's own source where it turned on DBOS) before it was fixed or left open.

| # | What | State |
|---|---|---|
| R1 | A task and the sweep's answer share the id `turn-<message>`, and DBOS refuses an id that names another workflow, so one task's message stopped the sweep for everyone after it | done: the refusal is the task's claim, and one message's trouble never skips the rest |
| R2 | Replies were stored with no `turn_id` (0 of 70 on the daily database), so a task could not see that its message was answered and could answer it twice | done: every reply names its message; a hold is no answer to `reply_to` |
| R3 | "I did not get to answer this message" was said under the person's newer message | done: `say_lost(only=)` from the workflow's own message |
| R4 | A late answer that broke ended in silence, and a late answer that could not be queued answered 500 | done: said as lost, behind the patch `held-last-word`; the enqueue's failure is logged |
| R5 | Two late turns could run on one message at once (cut-off answer, sweep, task, a resend) and add its items twice | done: `chat.answering_alone`, a per-message advisory lock, at most four late turns a process |
| R6 | Tool calls of one response run at once and all passed the turn's cap and the one-card check | done: the Guard decides each call alone and runs them side by side |
| R7 | A late turn never stored a fixed reply (a minor's, a personal hold), so it was tried six times and called lost | done |
| R8 | An endpoint passed over unsent (too large for its minute, or training on a calendar run) did not count as busy, so such a turn raised instead of waiting | done: `keys.PassedOver` |
| R9 | Talk's task rows could stay running or queued for good and hold the queue's five places | done: closed on every path, and rows older than six hours retired before a new one is counted |
| R10 | A landed result held Talk's front loop for four seconds, so the front's own voice was dropped | done |
| R11 | A request cut by the turn's deadline was never counted, so a hanging endpoint was tried first again | done: one cut after 60 s counts as no answer |
| R12 | Crisis words past the cap on turns at once were refused or told "busy" | done: answered past the cap, by the crisis lines |
| R13 | A reply that read the calendar was streamed sentence by sentence to Gemini's voice, which trains (report 47) | done: such a run streams nothing, and web and phone say a `provider_data` reply on the device |
| R14 | Health and money facts not worded as such reached core.md, every prompt and Talk's front card; a stay that ended stayed in core.md until the next compile | done: `FactContent.off_the_pages` (ADR 0034), checked again when core.md is read |
| R15 | A handle whose label a model translated or capitalised ("[m1 पैसा]") was shown to the person | done |
| R16 | Planner cards kept refs; a card's answer took English from a withheld message | done |
| R17 | Confirming one value of a slot of many (allergies) superseded all the others | done: `FactContent.many`; facts kept before keep the old rule |
| R18 | `add_item` wrote entities before the person's row lock; the cache kept a deleted account's facts in a process that served others; "गाउँ" and "gaun" did not meet; "Harilai" did not find Hari | done |
| R19 | A late turn while a live turn still runs: two model calls of a turn sit outside its deadline, and the sweep tells a live turn from a dead one by age alone | open: a lock on every live turn would hold a connection each, past the pool |
| R20 | A hard turn is told by the message's words alone, so a health question that names no diagnosis goes to Gemini first with health facts in its prompt | open: the founder's, beside A-97 and A-108 |
| R21 | Earlier messages (up to 8,000 characters each), `list_items` and `read_page` go into prompts uncut; facts in core.md are shown again among the hits; tools that cannot work this turn are listed | open, trial: they change what the model is asked |
| R22 | Item titles carry no taint, so a title taken from someone else's words reads as the person's own in later prompts | open, design |
| R23 | Facts that start later are served as current; Bikram Sambat month spellings and ordinals do not meet; the cache counts about two thirds of what a segment holds; `forget` leaves the value the forgotten one replaced | months and ordinals done (one name per month in `text.stem`, "15th" is 15); a later start not taken: the extractor is asked only for the day a fact holds from, so a future one is its mistake, a prompt matter for a trial; `forget` not taken: whether the older value goes too or comes back is the founder's; the cache's count open |
| R24 | The Nepali rewrite of a reply runs after the checks on it; a brain answer is lost when Google ends the session while it waits; a task's words wait to be read until the person talks again | done: the rewrite is checked as the first reply was, and none runs on someone else's words (a Devanagari reply naming a provider in Latin letters, "म Gemini हुँ", was not caught at all); the answer goes to the session open now; a task's words wait to be read as any said in Talk |

## Review of 2026-11-09, night: sign-in, rights, captures and rituals, clients

Four more read-only reviews ran that night, on sign-in and the API's surface, the person's rights (export, deletion, key rotation, restore), captures and the daily rituals, and the web and phone apps: 41 findings, each read in the code before it was fixed.
A crash run of 30 people (`crash_run.py --people 30`) found nothing lost and nothing done twice before the fixes began.

| # | What | State |
|---|---|---|
| N1 | A refresh token worked once: the web app's parallel requests after the hour each refreshed with it and the losers cleared the cookie, and a phone whose refresh answer was lost held a spent token; both signed the person out | done: a spent token gets the same pair again until that pair has been in use for a minute (migration 0075) |
| N2 | A socket was signed in once: a sign-out, a revoked device, a deleted account or a minor signal set by a turn left an open Talk or Live socket taking turns | done: `deps.socket_still_allowed` before each turn, and every 30 s while the person talks to the front alone |
| N3 | Uvicorn's access and WebSocket lines carried the query string (a memory search's words, a speech ticket) into the journal | done: `NoQuery` on uvicorn's handlers |
| N4 | `stack.sh start --public` put Funnel on whatever held :8000, perhaps a hand-started API with dev sign-in | done: the tailnet or Funnel is started only when the unit's own process holds the port |
| N5 | The session cookie went without `Secure` behind Funnel, and a public API without a cookie key signed every web session out at each restart | done |
| N6 | Every `/v1/voice/*` route took 11 MB bodies, JSON included | done: only the routes that take a file |
| N7 | A socket opened while the sign-in provider's keys could not be read raised instead of closing | done: closed with 1013 |
| N8 | Key rotation never finished for anyone with a message, since most messages have no `heard` and `_opens` tried to open the empty column | done |
| N9 | A calendar disconnected was not noted for a restore, and revoking at Google is best effort, so a restored token could open it again | done: noted as `connection` and deleted again by `replay_items` |
| N10 | Deleting an account left the Google grant and its push channel alive | done: `calendar.let_go` before `erase`, best effort within ten seconds |
| N11 | Forgetting a fact keeps the values it replaced, sealed, in the export and "why", and no screen lists them | open: the founder's (Q-85) |
| N12 | The export left out documents, rituals, tasks, plans, questions, approvals and actions, the calendar's copy, notes to the team, reports and settings | done: every sealed place a person's content lives (`db.sealed.SEALED`) is exported, under its table when no section holds it, and the settings with it |
| N13 | A capture was given up after busy, busy, failed: `attempts` counts holds too | done: `failures` (migration 0076) through `extractions_to_replay()`; `replayable_extractions()` stays for the code before it until a later migration drops it |
| N14 | The restore drill replayed against the blob store in service and could delete what the service still holds | done: `drill.ReadOnly` |
| N15 | All-day reminders rang at local midnight | done: 08:00 on the day (`extract.remind_for`); migration 0077 moves the ones still to come |
| N16 | Backups were pruned only by `backup`, a backup 30 days old was kept, and daily-use.md restored over the database in service and unpacked old blobs over the records of later deletions | done: pruned on `start` and `drill` too, the thirtieth day goes, and the doc follows after-a-restore.md |
| N17 | Two deletions of one account wrote one record, and the one that failed could delete the other's | done: a record per attempt (`erased/<id>.<attempt>`) |
| N18 | Dropping a deleted account's notes lists everyone's, and a failure there answered 500 for a deletion that happened | done: the failure is logged and the rest runs; the listing itself is open, as a per-person key for notes |
| N19 | A night's consolidation that failed was not tried again that night (one id for the night) | done: the retry slot, as rituals have |
| N20 | Area filing could stall for good on an oldest batch the model kept leaving empty | done: what a failed answer placed is filed, its empty ones wait |
| N21 | Connecting the calendar again kept the old push channel, whose token went with the old vault | done: cleared, and the next sync opens a new one |
| N22 | Two syncs at once could put back an older state of an event | done: an answer whose sync token moved meanwhile is dropped |
| N23 | A stretch was read into memory before the turn that answers it (a held message, a queued task), so its facts came twice | done: only answered messages, or ones older than two hours, are read; the front's own answers name their message |
| N24 | Chat's and Talk's stretch waits read each other's words under their own source | open: needs a per-message source and changes how the two waits meet |
| N25 | A fact a turn stored about "I" or "user" was stored again from the stretch | done |
| N26 | A reply holding a mail link with a broken escape threw on every drawing of the conversation, in both apps | done: decoded safely, and a reply that cannot be read shows its words as one paragraph; each app also has a boundary that shows what broke, with a way back, instead of a blank screen |
| N27 | The phone's Read aloud of a stored reply that read the calendar went to the cloud voice, which trains | done: `MessageOut.provider_data` (old replies fall back on their taint) and the device's voice |
| N28 | The phone sent what it kept offline only from Today, and gave up after 35 minutes | done: from Home on launch and on coming back, one sending at a time, no giving up while open |
| N29 | A refresh answered 502 or 429 sent the phone to the sign-in screen | done: only a 401 signs out |
| N30 | Signing out after the access token expired never reached the API | done: through `authed` |
| N31 | Ending Talk or leaving the chat while the microphone opened left it open | done: each opening has its number (phone and web) |
| N32 | The chat's day line gave an all-day event's midnight as the first time | done |
| N33 | `withinLimit` replaced the caller's abort signal, so a stopped voice still ran and metered | done |
| N34 | One failed look left "Sakha is unreachable" under a working conversation | done: the next look that works takes it back (only its own) |
| N35 | A refused file or link was said behind the open sheet, and a second tap on Keep kept it twice | done |
| N36 | A second tap during dictation, or leaving the chat, left the microphone recording | done |
| N37 | The Report and Withdraw labels read the reply's markdown marks | done; the outbox's size in SecureStore not taken: expo-secure-store 57 sets no limit |
| N38 | The extraction prompt dates "now" in the Gregorian calendar alone, so a Bikram Sambat date is converted from the model's memory | open, trial: a prompt change |
| N39 | A plan queued twice left a "held" task row the person sees | done |
| N40 | An answer after midnight to the evening's check-in did not count as answering it | done: yesterday's, made within twelve hours |
| N41 | Speech and voice timings had no per-person rate limit while the beta's caps are off | done for speech: 300 clips heard and 1,200 sentences said an hour (`voice_tries`, migration 0079), in `speech.listen` and `speaking.say`, which every route and socket goes through; timings cost no model and keep no user, so they are left |

## Review of 2026-11-09, before dawn: uploads and links, the agent's guard, the desktop pill and operations

Three more read-only reviews: uploaded files, links and pictures; the guard, approvals, refs and provider data in a turn; the desktop pill, alerting and the hourly watch.
24 findings, each read in the code before it was fixed or put here.

| # | What | State |
|---|---|---|
| P1 | A file named in Devanagari, or a link whose page has a Nepali title, could never be downloaded: the header is Latin-1, and the route answered 500 | done: an ASCII `filename` and RFC 6266's `filename*` |
| P2 | Uploads had no daily limit: one account could fill the disk the database shares | done: 100 files and 200 MB a day |
| P3 | A web page's title reached the model whole, invisible characters and all | done: cleaned by `visible` and cut to 200 characters in `read_file` |
| P4 | `read_link` took an address from Talk's front's copy of what was said, which a search can steer | done: a tainted turn's text gives no address (`chat.address_source`) |
| P5 | A message sent again with its id got its first reply back without `provider_data`, so the phone's Read aloud could hand the calendar to the cloud voice | done |
| P6 | A refused call the model was told to answer again showed it a row's id, which it was asked to cite | done: the retry passes through the turn's refs |
| P7 | An action's card approved in the day after a crisis ran, though actions stop then | done: the card waits, and saying no is always taken |
| P8 | One alert from the hourly watch kept a new, worse finding quiet for six hours | done: a key for each kind of finding |
| P9 | A watch that failed every hour told nobody: DBOS logged it under its own name | done: logged where alerts are read |
| P10 | The desktop pill showed the last person's question card, and their refused words, to whoever signed in next | done |
| P11 | Signing out of the desktop pill after an idle hour left the sign-in alive at the server for 90 days | done: a refused token is refreshed and the sign-out sent again |
| P12 | A `/v1/me` that failed after the pill woke asked for the 18+ and notice again | done: what was known stands |
| P13 | Calendar data outlived its run through a question card and reached the routes that train in the answer's turn, and the research tool with it | done: a card asked after the calendar was read keeps the mark (sealed with it), and the answer's turn, held or queued, is served as one that read the calendar; an approved card's item is the founder's (Q-86) |
| P14 | PDFs were read and drawn in the API process, under a lock with no wait limit, holding a thread of the shared pool each | done: in a child process with CPU and memory limits, in the readers' pool (`pdftext.read_safely`) |
| P15 | The turn service level counted a message as missed when the person wrote again before its reply | done: a reply that names its message counts (migration 0078, with an index on `messages.turn_id`) |
| P16 | Each try at reading a picture opened a task row, and a try on a picture read meanwhile opened a "held" one | done: the upload's try shows, the sweep's do not, and a picture read already opens nothing; two tries at once on one picture stay possible, and rare |
| P17 | The reader child processes inherited the API's environment, keys and database address among it | done: they get the few variables Python needs (`child_env`); a grandchild a hostile file starts is not killed with its parent (the process limit counts threads too, so it is not set) |
| P18 | One slow or dense page loses a whole PDF's text | done: that page alone is left out, its characters counted as left out, and each page gets its share of the document's seconds, never under 2 |
| P19 | An audit row is written after the action commits, so a cut-off turn can leave an action with none | open: wants the audit in the action's own transaction |
| P20 | Deleting your own document keeps what was learned from it, and its text in the event | open: the founder's (it is what the docstring promises) |
| P21 | A rolled-back upload deletes its S3 bytes on the event loop's thread | done: the delete goes to a worker thread, and one that fails is logged and left to the blob sweep |
| P22 | A picture not read within a day was never read, and the documents tool still said it would be | done: past the day the turn is told it could not be read, and that sending it again tries again |
| P23 | The desktop pill held its session lock while it sent what it kept, so a hung API kept a new capture busy for a minute | done: a capture is written down before anything is waited on, the outbox has its own lock, and the session is held only to get a token |
| P24 | The desktop capability grants all of `core:default`, more than the pill uses | open: wants a run of the pill to check what it needs |

## Review of 2026-11-09, at dawn: memory's writes, onboarding and settings

Two more read-only reviews: how a fact is written, settled, corrected and filed; onboarding, settings, reminders and Tell the team.
17 findings, each reproduced in a test on the code before the fix where it was fixed, an 18th the gate found at 04:00, and three from a read of what else the hour can break.

| # | What | State |
|---|---|---|
| W1 | The person saying the value a card waited on held it on as pending, beside the value it was to replace | done: their own word settles it, as a tap on the card does |
| W2 | A new allergy said in chat replaced the others: the chat tool writes single values, so the slot's other values were superseded | done: a slot that holds several values takes one more the person says and replaces none; a value read from a dump still waits beside the one it would replace (A-62), as the web's end-to-end test holds |
| W3 | A dump's new rent came unfiled and went onto core.md, in every prompt, where the money value it replaced never was (ADR 0034) | done: a value that replaces a filed one keeps its area; its own sensitivity stands |
| W4 | Confirm, correct, replace and forget read the fact from the session's copy, read before memory's lock, and correct took no lock at all | done: each takes the lock first and reads the row again |
| W5 | Forgetting a fact leaves its value in the words of a confirm card that named it | open: the card's text is sealed history; removing it needs a branch in `erasures.replay_items` |
| W6 | A life area's page can serve a line whose fact ended until the page is next compiled | open: the triggers drop pages on a change to the fact, not on a fact that ends by time; low |
| W7 | A dump's sorting took memory's lock only when it first wrote a fact, so a chat turn beside it made the same new person twice | done: the sorting takes the lock before its first item |
| W8 | A correction the gate refused answered 404, as if the fact were gone | done: 422 with the reason, the fact as it was |
| W9 | Some reads open every sealed message of a person's history (the export, the dogfood count) | open: correct and bounded by one person; to measure at 20,000 messages |
| W10 | A fact the chat model files under "other" counts as filed, so W3 keeps it off its area | open: a change to the tool's schema, which the pinned hashes hold; with the next tool change |
| W11 | Onboarding posted twice (a retry after a lost answer, a second tap) put every goal into the life model twice, and moved `onboarded_at` | done: one at a time under a lock; redone, it updates the facts and settings and adds no goal twice |
| W12 | Phone notifications are timed in the device's zone, not the one in Settings | open: Hermes' `Intl` zones need a device run to check |
| W13 | A reminder whose time passed while the API was down (the laptop asleep) came as if due now | done: read again, the sweep does catch it up (`due_reminders()` has no lower bound); one found more than 15 minutes late now says the time it was for |
| W14 | A goal or a person in onboarding had no length limit, and a goal's title is in every chat prompt | done: 200 characters each |
| W15 | The inbox list has no page size | open: one person's own cards; with the inbox's next change |
| W16 | `may_nudge` is written but nothing reads it | open: the nudges it was for are not built; left for them |
| W17 | `beta feedback` lost every note it had already marked read when one note could not be opened, and a burst of notes all counted the same nine | done: each note opens on its own and one that fails stays unread, logged by its error's type alone; a lock before the day's count |
| W18 | A night whose data cannot be opened (keys gone) was tried twice more, 30 s apart, each holding one of memory's eight slots, so eight such nights stopped every capture's sorting behind them | done: given up at once, as rituals, reminders and the calendar already were |
| W19 | A capture that cannot be opened (keys gone, a damaged row) was tried three times, each holding a memory slot, and replayed every ten minutes | done: held as unreadable at once, which the replay never takes up again |
| W20 | The test of a plan queued twice failed between 07:30 and 11:30 in Kathmandu, when the ritual sweep made the plan first | done: the test's rituals are set hours away from now |
| W21 | The test API runs the real schedules, so a sweep at some hour can work on other tests' users and fill a queue | open: W18 and W19 make those failures fast; pausing the schedules in the harness wants DBOS's re-apply checked first |

## Review of 2026-11-09, at first light: keys, the model runtime and the masker, the calendar

Three more read-only reviews: sealing and keys; `LlmRuntime`, the router and the masker; the calendar, reminders and question cards.
15 findings, each read in the code and, where fixed, reproduced in a test that fails before the fix.
The gates on training endpoints, intimate turns and provider data held under the review, as did reminders and the one question a turn.

| # | What | State |
|---|---|---|
| K1 | A sealed row that no longer fits its model raised pydantic's error, which quotes its input: the person's words reached the journal through a traceback and DBOS's unsealed error column | done: `memory.store.UnfitContent` names the table and model only |
| K2 | The daily rotation sweep called a live account "deleted" when one row named a key version the account does not hold, so its rotation never finished and nobody heard | done: "deleted" only when the account has no key; otherwise an error-level line |
| K3 | A file deleted while it was being sealed again kept a new copy under the live key, named by no row, until the blob sweep a day later | done: the new copy is removed when no row takes it |
| L1 | Paid Gemini answers are metered at the free price: both endpoints report one model name and the ledger takes the first in the chain | done: metered by the endpoint whose key pool answered (its `provider:model` label); pydantic-ai 2.50 closes a stream before `after_model_request`, so streamed turns are metered the same way |
| L2 | A handle the masker gave out, written into someone else's words (a calendar title, a page), passed through and came back from the model as the person's real figure | done: a request's parts are masked with `theirs`, so such a handle is held as words; only a model's own parts keep one |
| L3 | The ledger write after a run had no guard: a database still slow then raised in place of an answer already given | done: logged at error level, the answer kept |
| L4 | A stream that breaks while read is sent again whole, and the first request's tokens are never metered | open: low; the free routes are not billed, and the token budget counts the second request |
| L5 | A handle cut differently (`[M1 Money`, a `$m1` that becomes `$m12`) can show for a moment while a reply streams | done: the text shown while writing waits on every form `Vault.unmask` reads; a handle the model invents is still kept as written |
| C1 | Every push in a minute shared one workflow id, so a change made seconds after a sync was never read until the next push or the three-hour reconcile | done: pushes coalesce only while their sync waits in the queue |
| C2 | A push channel Google refused failed the whole sync, so the calendar stood still while it showed "connected" | done: the changes are written and the sweep keeps asking |
| C3 | A full sync expands never-ending series with no end time and can pass the 40-page cap, failing every sweep | done: a full sync reads 400 days from a day back, in pages of 2,500 (Google's largest); an incremental sync sends no window, which Google refuses beside a sync token ([events.list](https://developers.google.com/workspace/calendar/api/v3/reference/events/list), [sync guide](https://developers.google.com/workspace/calendar/api/guides/sync), checked 2026-11-09) |
| C4 | A card's answer was settled before its turn, outside the cap on turns and the shield, so a client that left lost it with its card closed | done: settled and answered in one task under the cap; past it the card stays open and the answer gets 429 |
| C5 | A token answer from Google that was not JSON raised past the OAuth callback as a 500 | done: it is Google's error, and the callback says the connection failed |
| C6 | Reconnecting while the first sync still runs lets the old grant's events land on the new connection | done: the write-back also needs the grant the sync started with, since a reconnect keeps the row's id |
| C7 | Disconnecting calls Google up to three times with a transaction open | done: the deletion commits first, then Google is asked to stop the channel and revoke, best effort as before |
