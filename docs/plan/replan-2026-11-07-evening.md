# Replan of 2026-11-07, evening: never quiet, missing nothing, asking before acting

Started the evening of 2026-11-07 from the founder's words after their live test of Talk: Sakha "should not be passive", it should "continuously talk and interact though it is working in the background"; memory "should not miss any single thing"; one pipeline "interacting with the user to understand and discover requirements" and another "in the background" planning from the dump and past retrievals; Sakha "able to make tools, mcp and everything on its own, run code on its own in the server in sandbox"; and "until and unless we're in testing everything should be unlimited" (A-106, A-107).
Researched the same evening in six reports, each read against the repository at 4e275a5: [52](../research/52-non-passive-front.md) (the front), [53](../research/53-zero-miss-extraction.md) (extraction and cards), [54](../research/54-sandboxed-execution-and-dynamic-tools.md) (sandbox, tools, MCP), [55](../research/55-voice-dock-wave-and-audio.md) (the dock, the wave and the audio path), [56](../research/56-budgets-and-limits.md) (budgets) and [57](../research/57-discover-plan-act.md) (ask, plan, act).
This replan sits beside the [replan of 2026-11-07](replan-2026-11-07.md) (the closed beta, which stays first) and continues the [replan of 2026-11-04](replan-2026-11-04.md) Phases 2 and 3 in their new shape; every step names what proves it, and every step that changes what a model sees is a trial under [ADR 0027](../adr/0027-eval-program-as-release-gate.md) on a `try/` branch.

## What the live test showed, and what was fixed the same day

| Seen | Cause, in the code | Fixed on `main` | Still owed |
|---|---|---|---|
| "Voice is used up for today" after an hour | The free plan's 300,000-token day, with each Live turn's `prompt_token_count` counting the whole context again (report 56 section 1) | Caps bite only in staging and production (`settings.caps_on`); the beta meters everything and refuses nothing | Production's degrading limits, Phase 5 |
| Home chosen on a Nepali card, the reply in English and not spoken | The reply rule read the one-word answer, and a card's reply never reached the open Talk (report 57 section 3.4) | The rule reads the conversation's language for a card answer (`chat.conversation_language`); a card's reply is spoken to every open Talk (`talk.tell_talks`) | An eval case for the language after a card, Phase 0 |
| "Sakha is busy" for turn after turn | `sakha` is a blocking tool, a held reply is sent as `ok`, and no one tells the socket when the late answer lands (report 52 section 1) | A held reply is said as held in the eval's candidate, not yet in Talk | Phase 1 |
| No wave to see | A rest amplitude of about three pixels and metronome beats | Three sinusoid ribbons driven by the voice's loudness, sent as `level` events timed to playback | Report 55's measurements, Phase 6 |
| "User chose home as the topic" kept as a fact; the name corrected through two cards; "which topic" asked three times | Code gaps, not model gaps: no single replace operation, no chatter filter, no count of questions in prose (report 53 section 1) | - | Phase 0 and Phase 2 |

The pasted blueprint of the same evening was checked against the reports before anything was taken from it: its reading of the token cap and of the card's language is right; its native `AudioTrack` proposal is weighed in report 55; its `NON_BLOCKING` front and task coordinator are report 52's option B, which comes after the honest blocking front; its gVisor and bubblewrap pair is report 54's recommendation in the same order.

## What does not change

- The closed beta ([replan of 2026-11-07](replan-2026-11-07.md)) stays first: Funnel, the operator's name in the policy, the first five testers.
- Guard, taint, approvals, the masker, refs, sealed content, forced RLS, and the eval bar; a provider's data never on an endpoint that trains.
- The model picks the tool; code decides what waits, what asks, what is written, and what is spoken as done (reports 52 section 4, 53 section 3, 57 section 3).
- Nothing is promoted into memory until the source is confirmed where the fact is uncertain or reaches every prompt (report 53 section 4, report 57 section 3.3).
- Evals run on the free keys only when no tester is talking.

## Phase 0: the faults of 2026-11-07, model-free, on `main` first

| # | Step | Proven by | Source |
|---|---|---|---|
| 0.1 | A correction in one call: `replaces` on `RememberFact`, `store.replace` from `correct`, a call that fills both `replaces` and `conflicts_with` denied in words | the supersede-in-chat suite: one active fact, the old one superseded, no card | 53 build 1 |
| 0.2 | Chatter never a fact: card answers handed to the stretch reader as context, meta talk marked, a drop rule in `sort_output` and in `remember_fact`'s check | the no-chatter suite at 1.0; chat_capture and the spoken track unchanged | 53 build 2 |
| 0.3 | Questions in prose counted per turn; a question answered, skipped or delegated in the last three days is refused again | the clarify case "do not re-ask" at 100% | 53 build 3, 57 step 3 |
| 0.4 | The person's own name aliases on a `SELF` fact, used by the resolver and retrieval | recall case: "Keshav" finds facts filed under the full name | 53 build 4 |
| 0.5 | The card's way of writing stored on the question row and returned by `settle`, read by the reply rule when the answer alone cannot be placed | the clarify case "language after a card" | 57 step 2 |
| 0.6 | "You choose" as a standing option on preference questions; the choice by rule and its one-sentence reply | the clarify case "you choose" | 57 step 3 |
| 0.7 | Talk hands `brain_answer(say, held=...)` to the front; `BUSY` and `SORRY` carry a status; the `working` and `held` sentences written in code in the person's language | a route test per status; `pa_sakha_evals.front`'s candidate beats `current` | 52 build 1 |

## Phase 1: a front that never goes quiet (report 52)

| # | Step | Proven by |
|---|---|---|
| 1.1 | A sealed `tasks` table (RLS, grants, `SEALED`, `turn_id`, an index on user and status), `chat:task` in `chat.REPLIES` and the lookups | `test_schema_isolation`, the sealed-columns test, `alembic check` |
| 1.2 | `TASK_QUEUE` with two at a time per person, `run_task` under `_theirs`, at most five queued, the sweep's requeue, `forget_workflows` | the stack smoke test; `crash_run.py --beside` |
| 1.3 | The 6 s cap in `_brain`: answer within it or move the turn to a task; the late result as a user-role turn plus `task_done`; the device reads it when the front stays mute | a route test with a slow fake turn; the founder's phone |
| 1.4 | Socket events and the phone: "queued" in the dock's status, a "done" beat, "needs your yes" opening the card; `GET /v1/tasks` and the chat screens' poll | jest on `TalkPill`; route tests; Playwright |
| 1.5 | `front.INSTRUCTIONS` status rules, four new front eval cases, the claim-rate count beside `said_share` | the front eval's candidate beats `current`, run when no tester talks |
| 1.6 | `google-genai` to 2.34.0 ([ADR 0038](../adr/0038-live-front-and-background-brain.md)), `api_version` as a setting | `uv lock`, the registry tests, Talk on the phone |
| 1.7 | Trial on `try/non-blocking-front`: `NON_BLOCKING` on both tools, `WHEN_IDLE` results, the 2.5 s window, a duplicate-call latch, the reconnect fallback, no brain turn on a transcript with no audio heard | claim rate, results spoken within 10 s, `said_share` and the silent-turn share against 1.3 on the same script |

## Phase 2: missing nothing (report 53)

| # | Step | Proven by |
|---|---|---|
| 2.1 | `said_on` and `replaces` on each extracted fact, mapped to `valid_from` and the slot's id; an extractor's `replaces` of a confirmed fact stays a conflict | the supersede eval from 7 of 12 toward the oracle; the dumps baseline rewritten |
| 2.2 | A verification card after any stretch that left pending, core or conflicting facts, under the three-a-day budget; copy in three scripts; expiry into "still unconfirmed"; health and money never by tap (A-61) | the card suite by tap and typed words |
| 2.3 | A spoken answer matched to an option on the server (exact, ordinal in three scripts, phonetic key), shown back before it is claimed | the card suite's spoken cases through `voice/words`; a jest test |
| 2.4 | Area pages and a `read_page` tool; core.md unchanged | the latency suite within budget; trajectories unchanged |
| 2.5 | `suggest_section`: a sealed layout row per user, sections and tables the person approves, a layout change refused without a confirmed fact behind it | a trajectories case; the schema and sealed-column tests |
| 2.6 | A nightly merge pass on an idler zero-retention tier, refs only | a merge suite on synthetic duplicates |

## Phase 3: ask, plan, then act (report 57)

| # | Step | Proven by |
|---|---|---|
| 3.1 | The four new clarify case kinds (do not re-ask, you choose, language after a card, chatter is not a fact) and the harness's seeded answered card | null and oracle runs score as expected |
| 3.2 | `task_contexts`: a sealed, user-scoped record of the goal as understood, assumptions with status, ranked questions, proposed steps, each write carrying the version it read | the schema, sealed and definer tests |
| 3.3 | The planner workflow on the `deep` tier: opened in code (a write answered with a question, a long dump, a request marked multi-step, "help me plan"), debounced, retrieval per aspect, the coverage map in, `suggest_step` proposals through `propose`, at most three runs an hour on one task | the plan-quality reading on a `try/` branch: questions asked a subset of those worth asking, every gating one asked or answered from memory, zero promotions before confirmation |
| 3.4 | The turn reads the record: a "This task" block of at most 30 lines, the planner's question raised as a card by code, "Planned, not started" written by code | trajectories unchanged or better; the four cases |
| 3.5 | The plan card on web and phone (goal, assumptions as chips, the one question, the steps with their approval cards; Looks right, Change something, Drop it), the inbox and Today strip, two card lines for Talk | jest and Playwright; the front eval |
| 3.6 | Promotion only on acceptance, through the confirm and suggest paths, never while a gating question is open or the record is tainted and unapproved | zero promotions before confirmation in the reading |
| 3.7 | Ten dumps from the persona sheets with hidden sheets of assumptions and questions, drafted for the founder's correction | approved references, as S6 |

## Phase 4: generally capable under the Guard (report 54)

| # | Step | Proven by |
|---|---|---|
| 4.0 | The brain's `research` tool, before the sandbox: the founder's test of 2026-11-07 hit "find out, then do" first ([research-and-act](research-and-act.md): 4.0a the tool and its eval group, 4.0b the front rule, 4.0c `read_link`, 4.0d research in the background) | the `research` trajectories group; the front eval's candidate |
| 4.1 | `pa_sakha_core.sandbox`: bubblewrap with every namespace unshared, no environment, a read-only separate small Python, a tmpfs work directory, the readers' rlimits plus a process limit, 20 s of wall clock; an ADR for bubblewrap as an exec-only LGPL binary | a test that the child cannot read `.env`, reach Postgres, see a key, or outlive 20 s. Built 2026-11-09 (`test_sandbox.py`: no host file, no environment or key, no network, no namespace of its own, stopped at its wall clock, CPU, memory, processes and output, nothing left running; about 20 ms a run); nothing calls it until ADR 0040 (Q-84) is accepted and 4.2 wires `run_code` |
| 4.2 | The `run_code` tool: tier `read` in effect, sinks none, output untrusted when any input was, three runs a turn, CPU seconds in the ledger, output through `refs.shorten` | the pinned hashes; ten injection cases in the eval suite |
| 4.3 | Files in and out: a document by ref copied in, an output file kept sealed and marked as someone else's words when any input was | a documents test |
| 4.4 | Monty behind the same tool for code with no imports and no files, chosen by code | its own eval of the Python subset |
| 4.5 | The per-user sealed tool library: validation in the sandbox against test and hostile inputs, an approval card before a tool is registered, `call_tool`, versions, revoke, the revert by writer | trajectories cases; the schema tests |
| 4.6 | `delegate`: a read-only child under the parent's `ctx.usage`, `tool_calls_limit` set, depth one | trajectories cases that show a child cannot write |
| 4.7 | Production: `runsc` on the box, the API container under it | the stack smoke test with one sandbox run |
| 4.8 | Our own MCP server after Phase B (A-40); no client to a third party's server for now | the Guard session per client; the spec's server-side rules |

## Phase 5: budgets for production (report 56)

| # | Step | Proven by |
|---|---|---|
| 5.1 | Quota names in `provider_attempts` and `ops health`; the Pacific day for the free keys' sums | a 429 naming `PerDay` counted apart from `PerMinute` |
| 5.2 | The front's last and largest prompt count and usage messages per turn; audio seconds per Talk | a Talk test with two usage messages a turn |
| 5.3 | Per-person share and the top three in `health`, an alert above a third | a reporting-role test |
| 5.4 | Limits that degrade: the 80% sentence at a turn boundary, Talk falling to the Live pill at 100%, then typing, never a silent close, the reset time shown | Talk tests; a phone test of the fall |
| 5.5 | The person's day in their timezone; a cross-person reserve per endpoint day; minutes a day for Talk and a first-day cap, set from two weeks of the beta's numbers | `tools/check.sh clock`; router tests |

## Phase 6: the voice on the phone (report 55)

| # | Step | Proven by |
|---|---|---|
| 6.1 | The wave's numbers against siriwave's: idle 0.18 to 0.30 with a breath, active floors at 0.30, sine lobes with their own lives, a halo fill below API 33; Battery Saver checked on the founder's phone (`areAnimatorsEnabled` is false under it) | a screenshot of each state in the progress log |
| 6.2 | A late front dropped: `_answer` marks a read turn so a chunk arriving after `SAID_WITHIN_S` is discarded and `done` comes once; a front under `SILENT_BYTES` never both plays and reads | `test_talk.py`: a front that starts after the device read |
| 6.3 | The voice as binary frames down the Talk socket (`hello.audio = "frames"`, a turn number, `audio_end`), the HTTP pipe kept for the web | `test_talk.py`: frames and `audio_end`, no `audio` URL |
| 6.4 | A Kotlin `TalkSpeaker`: one `AudioTrack` a session (`USAGE_ASSISTANT`, `CONTENT_TYPE_SPEECH`), the RMS at the playback head into the wave with no JS, the end by marker, stop by pause and flush | manual on the phone; `tools/check.sh mobile` |
| 6.5 | `TalkPill` on the speaker where the module exists; the watchdog, `BEAT_MS` and the `level` events go; the HTTP player kept for Expo Go and the web | jest: frames reach `write`, `ended` returns to listening with no timer |
| 6.6 | `saying` events from the front's `output_transcription`, the status line as a transcript; Mute and Unmute in place of Pause and Resume; End's contrast checked | `test_talk.py`; jest |
| 6.7 | Glow as a `RuntimeShader` on API 33 and later; the design system's wave section rewritten to the ribbons; `talk.md` on the frames path | a screenshot; `tools/check.sh docs` |

## Evals before the code they test

| Suite | Exists | New |
|---|---|---|
| `pa_sakha_evals.front` | seven conversations | a `working` then `done` on one call, a result landing mid-sentence, "did you add it?" while queued, two tasks named |
| clarify (S7) | 24 cases | do not re-ask, you choose, language after a card, chatter is not a fact |
| supersede | 12 cases, model 7 of 12 | through chat and through a card |
| chat_capture and the spoken track | 10 and 12 | card answers and meta talk in the stretches |
| new | - | supersede in chat, no chatter, card-driven confirmation, plan quality, sandbox injection, the merge pass |

## Order of work, and what runs where

1. The beta's open steps first (Funnel, the operator's name, the first five), then Phase 0 whole on `main`, each step behind `tools/check.sh`.
2. Phase 1 steps 1.1 to 1.6 (about 29 hours, model-free but for the front eval), then 1.7 as a trial.
3. Phase 2 steps 2.1 to 2.3 and Phase 3 steps 3.1 to 3.4 side by side, since both rest on the question row and the stretch reader; 2.4 to 2.6 and 3.5 to 3.7 after.
4. Phase 4 steps 4.1 to 4.3 (about 38 hours) give a Sakha that runs code safely on the laptop; the rest after the beta's first two weeks.
5. Phase 5 steps 5.1 to 5.3 during the beta, 5.4 and 5.5 from its numbers.
6. Phase 6 as report 55 orders it.
7. Every trial runs on the free keys only when no tester is talking; a reading that needs a day of keys waits for a day the founder names.

In all about 330 hours of work beyond the beta, which is why the order above puts the measured faults first and the open-ended powers last.

## What the founder decides (open)

- Whether "You choose" may settle a question about the person's own goal (a step order) or only preferences (Q-81).
- Whether a plan card may confirm several assumptions in one tap, which A-39 declined for steps (Q-82).
- Whether the planner may run on a dump before the person has finished the sitting, or only after the ten quiet minutes the stretch reader waits (Q-83).
- bubblewrap as an exec-only LGPL binary under ADR 0014, by an ADR line like ADR 0018's (Q-84).
