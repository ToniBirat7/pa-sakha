# Talk: the conversation through the Live front

Decided by A-99 ([open questions](../plan/open-questions.md)), amending [ADR 0038](../adr/0038-live-front-and-background-brain.md); measured in [report 48](../research/48-live-front-background-brain-and-self-improvement.md) section 2.4.
The code is `pa_sakha_core.front` (the card, the instruction, the session) and `pa_sakha_api.routes.talk` (the socket and the audio route).

## Shape

The device opens `/v1/voice/talk` and streams its microphone the whole time Talk is open.
The API opens one Gemini Live session for it (`gemini-3.8-live`, voice Aoede, the registry's `fronts`), with a system instruction made of the persona and the card: core.md and the outline of goals without row ids, open items, the last 12 messages read through `chat.later_text`, and the time.
Google's voice activity detection ends the person's turn (low end sensitivity, 900 ms of quiet), so there is no button to send.
The front answers talk and what the card answers itself, in about a second.
For anything that adds, changes, reminds, plans, remembers, forgets, looks into the past or asks for care, it calls the blocking tool `sakha`; the API runs the chat turn on the input transcript (the tool's argument only when the transcript is empty), spoken, under `Turns`, and returns `{"status": "ok", "say": reply}` for the front to say word for word.
The brain's turn keeps every rule it keeps on a typed message: Guard and approvals, taint, the masker, refs, the deadline.
For the news and anything else about the world now, the front calls its second blocking tool, `search` (A-100): `pa_sakha_core.search` asks the registry's `searchers` (`gemini-2.5-flash` with Google Search and no thinking, then Gemma 4 26B thinking at `MINIMAL`, [report 50](../research/50-google-free-models-and-keys.md); three keys at most each, besides keys Google refuses the model, which then rest for the day) for four spoken sentences naming their sources, in Nepali when the words were in Devanagari, and the front says what came back.
That exchange is kept tainted, with the clean line "(Sakha read out what a web search found.)" for later prompts.
On the founder's spoken Nepali question the search took about 9 s and the first sound came 12 s after the question; with thinking off a search takes about 3.5 s (report 49 section 5.2), and the phone shows "Looking it up on the web" meanwhile.
The front's instruction names a contradiction instead of agreeing with both sides (a birth year and an age that disagree), and the transcript is asked for in Nepali and English (`language_codes`), since Nepali heard with no hint was written as Hindi and answered in Hindi.

Measured on the free keys on 2026-11-04 (google-genai 2.25.0, a blocking tool):

| What | Time |
|---|---|
| Typed turns (four runs): the tool call after the turn | 0.34 to 0.53 s |
| Typed turns: the first audio after the tool's answer | 0.4 to 0.55 s |
| Spoken, 16 kHz, Google's detection: the first audio of an answer from the card, after the person stopped | 1.10 s |
| Spoken: the tool call after the person stopped | 0.93 s |
| Spoken: the first audio after the tool's answer | 0.37 s |

`say` was spoken as written each time, in English, romanised Nepali and Devanagari, and a turn that called the tool ended once, after its answer was said.
The other Live models the free keys open were put to the same three spoken clips (English talk, an English reminder, the reminder in Devanagari) on 2026-11-04, and 3.8 stays:

| Model | First audio of talk | Tool call | Devanagari heard | `say` as written |
|---|---|---|---|---|
| `gemini-3.8-live` | 1.02 s | 0.89 to 1.25 s | right | every time |
| `gemini-3.8-live-extended-thinking` | refused: no blocking tools | | | |
| `gemini-3.1-flash-live-preview` | 0.87 s | 0.98 s | wrong ("बोलिभियामा" for "भोलि बिहान") | one turn left silent; its own answer passed as the person's words |
| `gemini-2.5-flash-native-audio-latest` | 5.97 s | 2.7 to 3.0 s | right | translated, not said as written |

The console lists 65,000 tokens a minute for 3.8 and a million for 2.5 on each free key; with 39 keys that open a session, 3.8's limit is not what binds the founder's use.
`gemini-3.5-transcribe-live` hears without answering; Talk does not need it, since 3.8's own transcript is right in Devanagari, and it may give the Live pill words as they are said later.

The SDK's `receive` ends at each turn's end, so the route asks again for the next turn on the same session.
Of the 42 free Google keys, 39 opened a session; one project has no free tier for Live and two have no prepaid credit left.
A key refused at opening for its own project's reasons (no free tier, no credit, an invalid key) rests for an hour and the next is tried at once; a session that would not open for any other reason, as when the model is busy, rests its key half a minute, and after three in a row Talk hands over to the Live pill (`talk.OPEN_MISSES`), so an outage of the model never rests every key for the hour after it ends.

## Protocol

The device sends `{"type": "hello", "timezone": ...}`, then binary frames of 16 kHz 16-bit mono PCM (at most 64 KiB each), `{"type": "stop"}` when the person taps while Sakha speaks, and `{"type": "ping"}`.

The server sends:

| Message | Meaning |
|---|---|
| `ready` | a Live session is open (again after `reconnecting`) |
| `hearing` `text` | the person's words so far, for the caption |
| `thinking` `heard` | the brain is working on what was heard |
| `working` `heard` [`queued`] | the brain is still at it past the 6 s cap, or (`queued` true) the turn waits in the person's task queue: the front says so and the talk goes on; the result comes as a `turn` with `late` |
| `searching` `query` | the front is searching the web for this turn |
| `audio` `url` | one turn's voice, a WAV streamed at `GET /v1/voice/talk/audio/{token}`, opened once by its owner within 30 s |
| `turn` `said` `turn` [`late`] | the brain's stored turn (as `POST /v1/chat` answers); `late` true when it is the result of a `working` one; with `approvals` in it the turn ended on an action waiting for the person's yes (ADR 0010): the phone's dock says the card is on the screen and the chat brings it into view |
| `kept` `said` `reply` `disclosure` | the front's own exchange, stored as two messages |
| `read` `text` `cloud` | words the device says itself: a turn the front left silent, a crisis answer, or a reply holding a provider's data (`cloud` false: the device's own voice only) |
| `level` `v` `at` | how loud the voice is (0 to 1) at `at` ms into the turn's audio, one per 80 ms, so the wave follows the voice at the player's position |
| `interrupted` | the person spoke over Sakha: the player stops |
| `done` | the turn is over |
| `reconnecting` | Google ended the session; another opens with a fresh card |

Close codes: 4401 and 4403 as the Live socket, 1008 for a bad hello, 4503 when no front has a key (the device talks through the Live pill instead), 4402 when today's budget is spent, 4429 past two Talk sessions a person.

## Rules it keeps

- A search's query goes to a searcher that trains (A-100), so one holding a figure the masker knows or the person's intimate life is never sent (`search.withheld`): the front is told so and says it; only a search that found something taints the exchange.
- The brain's turn takes the person's transcript; when none came and the front's own copy of their words is all there is, a turn after a search that found something runs tainted, since what the search found is in the session and may have steered the copy, so whatever it would change waits for the person (ADR 0010).
- Audio and transcripts stay in memory for the turn; nothing of either is written, logged or traced (ADR 0035).
- The front's own exchanges are stored by `chat.keep_exchange` (kind `chat:live`) as they are said, and the person's words in them are read into memory a stretch at a time, as a dump is (`chat.keep_spoken`, source `talk`): every twelve utterances, ten minutes after the first of a stretch, and when Talk ends. Until then the person's messages carry `to_read` (migration 0063): the words wait in the database, not the process, so a stretch an API left when it stopped is read when the person's next Talk opens or ten minutes after its last exchange, by a durable wait each exchange queues (`workflows.read_talk_when_quiet`, on a queue of its own), whichever comes first; a reading locks and clears its rows with the capture, so two never read a message twice. Turns the brain answered wait with them, as every chat message does (`workflows.read_when_quiet`), and whichever reading comes first takes them all.
  On the founder's first session the stretch read gave six facts, a note on the scraper bottleneck and three episodes where a message at a time had given four facts, one wrong, and both sides of a contradiction (dry run, 2026-11-04).
  A stretch keeps the facts, people, episodes, notes and goals said in passing, and never makes, closes or moves a task: the front hands every request to act to the brain, whose tools did it, and kept whole a stretch closed an open bill on "remind me to pay it on Thursday" (`dump.extract.said_in_chat`, probe of 2026-11-05).
- A session Google ends is taken up again with its resumption handle on the same key, so the conversation carries over a reconnect; a handle that fails opens a fresh session with the card.
- The card holds no figure the masker knows (phone and account numbers, readings, amounts): each is "(a figure: ask sakha)", and the front calls the brain when asked for one (`front.kept_back`).
- The transcript is biased to "Sakha" and "सखा" (`front.VOCABULARY`): it was heard as "सरिता" and read into memory as a person.
- Crisis words in the transcript stop the front's audio for that turn; the brain answers and the device reads it (ADR 0011).
- A reply that called a provider's tool (`TurnResult.provider_data`) is never said by the front, which trains: it says "It is on your screen." and the device's own voice reads the reply (report 47).
- The `sakha` tool's answer carries a status the front is told how to read (`front.brain_answer`, `front.INSTRUCTIONS`): `done` with the reply; `working` when the brain has not answered within `BRAIN_WITHIN_S` (6 s), with a sentence code wrote in the person's language (`chat.SAID_BY_TALK`), after which the turn runs on behind the talk and its result, once stored, is handed to the front at the next quiet moment as a message from sakha it says word for word (`front.landed`), or read by the device when the front leaves it unsaid; `held` when every model was busy or the person already has three turns running; `needs_yes` when the turn ended on an action that waits for approval on the screen, in time or landed later (`front.LANDED_YES`), so the front never calls it done; `failed`. Only `done` means it was done, and asked whether something was done the front calls `sakha` again: after one held turn told as an ordinary answer, the front said "Sakha is updating" turn after turn (the founder's live test of 2026-11-07, report 52). The front eval holds the cases (`pa_sakha_evals.front`: candidate 18 of 18 turns, current 16 of 17, 2026-11-07). A result that lands with a provider's data in it is read by the device, never said by the front. After each turn the brain had not said was done, the front's words are checked against `front.CLAIMS` (the forms of "updating", "saving", "remembering" in Nepali and English) and a claim is logged as a count with no word of it, beside `said_share`, so a week of the beta gives the claim rate.
- Every turn the front is told is under way is a `tasks` row ([report 52](../research/52-non-passive-front.md) section 4, `pa_sakha_core.tasks`): one past `BRAIN_WITHIN_S` is listed `running` while it goes on in this process and finished with its reply; one the process cannot start (past `turns.MOST_TURNS`, three a person) has the person's words stored (`chat.keep_said`) and a `queued` task run by `workflows.run_task` on `TASK_QUEUE`, two at a time for a person and at most five waiting (a sixth is told `held`), under the workflow id `turn-<message id>` that the unanswered sweep uses too, so one message is never answered twice. The task's turn runs late on that message (`take_turn(task=True)`): its reply is a `chat:task` message naming the message in `turn_id`, lands whatever the person said since, and reaches their open Talk sessions through `Talk.land` (`workflows.Deps.land`); the chat screens read `GET /v1/tasks` with the conversation and say Sakha is on it under the message a task answers (`waitingLine`), and the phone's dock says a request is in line. What the task is about and what it said are sealed; the sweeps count a task's reply only for the message it names (migration 0071). The work Sakha does on its own is a task row too (`tasks.work`, migration 0072): a dump's sorting (`sort`, titled by the person's words), a picture's reading (`read`) and the morning plan (`plan`, source `sakha`), `running` while it runs and finished as it ends, and the chat screens say so in a line of their own (`workLine`: reading what you said into memory, the plan ready in Today) for two minutes after; nothing is spoken into an open Talk for them, since a read that ends mid-talk would interrupt it (the stretch's card is its announcement). Such rows do not count against the five turns that may wait.
- A turn with transcribed words and under 9,600 bytes of audio, or a brain answer not begun within 4 s, is read by the device. A front that begins to say it after that is dropped until the person speaks again, and no second `done` is sent: the phone had cut the device's voice and heard the reply twice (report 55 section 5.1).
- A reply to a question card answered on the screen while Talk is open is spoken by the device (`talk.tell_talks`, a `read`), since the Live session knows nothing of the card.
- The front's tokens are metered per turn as tier `front`; a spent budget closes the socket.

## Not done yet

What the founder's first session showed, and the plan for each, is [report 49](../research/49-the-first-talk-session.md) section 5.

- The front does not always say `say` as written: on a spoken "born 2070, now 20" it called `sakha` with its own answer as the argument and then said that answer (2026-11-04). The brain runs on the transcript, so it is not misled, but what was said can differ from the stored reply; the API logs the share of the reply's words the front said in order (`chat.said_share`, a number with no content) after each turn the brain answered, so a week of `journalctl` gives the drift. Each Devanagari reply the front gave itself is logged as Hindi or Nepali the same way (`front.devanagari_as`).

- After a search that found something, what it found stays in the Live session, and the front's later replies may repeat it; those are stored as the front's own words, which later prompts read as conversation (ADR 0030). Keeping every later exchange tainted would hide the rest of the talk from the brain; report 49 section 5.8 weighs the two.
- The audio pipes live in the process that holds the socket, so a second API task behind the balancer must route both to the same task.
