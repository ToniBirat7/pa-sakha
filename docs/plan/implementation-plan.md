# Implementation plan

Written: 2026-09-25. Last updated: 2026-10-02 (day 7 evening: report 28, a hang that cost three timeouts fixed, weight budgets in the gate, the fifth replan).
Horizon: October 2026 to September 2027.
Basis: [../research/00-synthesis.md](../research/00-synthesis.md) (with the 2026-09-29 replan section), [../architecture/system-design.md](../architecture/system-design.md), ADRs in [../adr/](../adr/).
Each milestone maps to a GitHub milestone of the same name; exit criteria are the definition of done.

## Strategy in one paragraph

Build and evaluate Sakha's brain before more surfaces: one capture path for every modality, a per-user life model (vision to today's three tasks), retrieval that holds up over years, a planner that asks only what blocks and acts only with approval, and an eval suite with a pass bar for each of those.
Sakha works from what the person told it and handed it, asks instead of guessing, and says what it does not see (second replan, 2026-10-01).
The founder is user zero and uses it daily; the thin shells that exist (web, Android, desktop pill) are enough for that.
Then finish the surfaces (voice on Android and desktop, widget, installer), then the private beta.
The hard gates are unchanged: evals, retention, safety, and cost per user, not feature count.

## Voice first (2026-10-31)

On the first day of daily use the founder set the direction: Sakha is an assistant you call and talk to, as Google Assistant, Gemini and ChatGPT's voice mode are, not a text app ([ADR 0035](../adr/0035-voice-first-assistant.md), proposed).
Voice moves ahead of the remaining surface work and is built beside the brain gate; the gate itself is unchanged.

| Step | What | Who | Bar |
|---|---|---|---|
| V0 | Report 34: wake word, Android assistant role, speech to text and text to speech with Zero Data Retention and Nepali, latency from Kathmandu, prices, licenses | Antigravity (A14) | Merged 2026-10-31: three ways in on Android (button, assistant gesture, an opt-in foreground hotword), Sherpa-ONNX keyword spotting for "Hey Sakha" (Apache-2.0), Groq Whisper kept, device voices first, Azure or a self-hosted Piper Nepali voice for the server; its false-accept and CPU figures are the vendors' and get measured in V4 |
| V1 | `POST /v1/voice` takes one utterance's audio, transcribes it through the registry's `listeners` (Groq Whisper first), never stores the audio, and hands the words to the chat turn | Writer | Merged 2026-10-31 after five synthetic clips came back word for word with a fixed primer; the founder's recordings (#25) are the real bar |
| V2 | The listening sheet on web: live level meter, words as recognised, typing beside, the reply spoken by the browser, question and approval cards read aloud and answered by voice, tap or typing | Antigravity (A15) | Merged 2026-10-31 with two fixes from review: with a card open the clip goes to `POST /v1/voice/words`, so a spoken choice is not also a chat turn, and only device voices speak (Chrome's network voices send the text to Google) |
| V3 | The same sheet on Android (`expo-audio` to record, `expo-speech` to speak), opened from a button, a home-screen shortcut and the assistant gesture (Sakha as default assistant) | Antigravity (A16), the writer builds and installs the APK | Merged 2026-10-31; the phone pass (A17) checks the assistant role without hijacking the system's speech recogniser, 20 cold starts and 20 utterances |
| V3b | The voice home ([design spec](../product/voice-home-design.md)): the app opens listening, choices as big numbered cards, hold to approve, captions word by word | Writer (web), Antigravity (A20 research, A21 Android) | Merged on both 2026-10-31; superseded in look by the redesign of the [replan of 2026-10-31](replan-2026-10-31.md) (the founder rejected the flame), its behaviour carries over |
| V4 | "Hey Sakha" on the device, if report 34 finds a wake word inside ADR 0014's licenses | After V3 | Q-13: false wakes on an hour of Nepali and Hindi speech, battery per day |
| V5 | Talk mode (streaming, barge-in, ADR 0007) and a server voice once Q-9 and Q-14 are answered | After V4 | ADR 0007's latency targets |

## The replan (2026-09-29)

The founder stopped the build for a research-led replan and cleanup after a second brief ([brief-2026-09-29.md](../product/brief-2026-09-29.md)).
What changed and why:

- The product is now framed as a life loop: capture anything, understand it against the person's life model, clarify, plan, approve, act, review ([system design 4.5](../architecture/system-design.md)).
- Four proposed ADRs carry the new design: the life model and goal hierarchy ([0024](../adr/0024-life-model-and-goal-hierarchy.md)), universal capture and documents ([0025](../adr/0025-universal-capture-and-document-ingestion.md)), a sealed per-user retrieval index ([0026](../adr/0026-sealed-per-user-retrieval-index.md)), and the eval program as the release gate ([0027](../adr/0027-eval-program-as-release-gate.md)).
- Evidence: [report 13](../research/13-memory-architecture-2026.md) (memory, retrieval, context, ingestion, proactivity) and [report 14](../research/14-evals-and-testing.md) (evals and testing); the AI-written blueprint is reviewed in [review-of-antigravity-blueprint.md](../research/review-of-antigravity-blueprint.md).
- Surface work pauses after what already exists; the unfinished Android widget and tile keyboard fix are parked on branch `park/41-widget-and-tile-keyboard`.
- The founder accepted the replan, ADRs 0024 to 0027 and the eval rules on 2026-09-29 (A-17 to A-25 in [open-questions.md](open-questions.md)); Phase B issues are #112 to #120 under M2.

## The second replan (2026-10-01): ask, say what is seen, state that survives

The founder asked for research and a replan on four things: where context comes from (connectors, tools and MCP servers providers give, social media, notes, what a person watches, career, learning, searches), asking the person a set of questions with choices "just like Claude Code does" instead of assuming, production-grade state, memory, context and tools, and the software on desktop, phone and web.
Four sourced reports answer them, each a delta on an earlier one: [17 context sources](../research/17-context-sources-2026.md), [18 asking and honesty](../research/18-asking-and-honesty.md), [19 agent state and production, with an audit of this repository](../research/19-agent-state-and-production.md), [20 client software](../research/20-client-software-2026.md).
Summary and what was verified by hand: [synthesis](../research/00-synthesis.md).

What changed and why:

- The passive routes to a person's life are still closed from Nepal, and MCP does not open them: Google's servers are a preview on our own OAuth client with the same restricted scopes (report 17 sections 1 and 2).
  So asking is a source of its own, not a fallback, and the product says what it sees: a ladder of sources and a coverage map ([ADR 0029](../adr/0029-context-sources-and-coverage-map.md)).
- A question is now a stored card with answers to pick from, held to a budget by code ([ADR 0028](../adr/0028-questions-instead-of-guesses.md)); the first slice is built.
- The audit found the store, the policy engine, approvals, the audit log and tracing sound, and found gaps where state crosses a boundary: taint ended with the turn, a retried message is a second message, an approved action is not exactly-once, a turn does not survive a crash ([ADR 0030](../adr/0030-turn-state-that-survives.md)).
  The taint gap is closed today; the rest is ordered below.
- Clients keep our own typed cards, get one inbox for everything that needs the person, and push that carries no content; Windows can ship through the Microsoft Store without a foreign entity ([ADR 0031](../adr/0031-client-software-one-inbox.md)).
- ADRs 0028 to 0031 were accepted on 2026-10-02; the founder's choices inside them are A-39 to A-42 in [open-questions.md](open-questions.md).
  What is built ahead of acceptance is what the accepted safety bars (A-20) and B5 already required.

### Phase C: what the second replan adds (order of work)

C1 and C2 belong to the brain gate (they are B5 and the safety bars); C3 feeds plan quality; C4 to C6 follow the gate except where A-29 covers them.

| # | Step | What gets built | Proven by | State | Needs |
|---|---|---|---|---|---|
| C1 (#121) | Questions everywhere (ADR 0028) | The card on web and Android (built) and the pill; one inbox of questions, approvals and facts to confirm; the evening "is this right?" and the goal steps as sheets; a consequence line per answer; "not now" | Clarify cases in the trajectories suite (3 scenarios built); never-asked minefields in `tools/check.sh` (built: secrets, crisis, second question, fourth waiting); S7 with the founder's labels | First slice built 2026-10-01; since then the inbox, "not now", a consequence line per answer, the evening card (2026-10-08) and the card in the pill (2026-10-08). Left: S7 with the founder's labels | Q-39 |
| C2 (#122) | State that survives (ADR 0030) | Untrusted words kept out of later prompts (built); client ids and idempotent replay for chat and dumps; approvals that run in their own time zone, exactly once, always audited; a turn as a workflow; an explicit workflow version; chat read into memory | A next-turn case in the injection suite; crash-and-redeploy tests on the stack | Built 2026-10-01: the taint rule, client ids on captures and messages (web, Android and the pill send them), approvals that keep their time zone and record done or failed, a schema-wide isolation test, stalled approvals shown as "unknown" in the trail, one fixed workflow version so a deploy finishes what was in flight, and a sweep that finishes a turn cut short by a crash. Since then: the redeploy test on the stack (the smoke stops the API with a dump just taken and the next start finishes it), the lease for very slow turns dropped (a turn's deadline is shorter than the sweep's wait), chat read into memory, and the revert command that sends a bad prompt's or model's facts back to the person (both 2026-10-08). Nothing left | Q-41 |
| C3 (#123) | Coverage map and life-area questions (ADR 0029 rung 1) | The map as a compiled view and a tool, a page on the web; questions per life area, one area at a time, when a plan needs them | A "does not assume" suite: an empty area must produce a question or a stated gap, never an invention | Built 2026-10-01: the map from connections, files, items and facts, with a line for each of nine life areas, its endpoint, the web and Android sections, the `what_sakha_sees` tool, and four "does not assume" scenarios (8 of 8 live replies invented nothing, single run). The label for facts read from captures followed the same day. 2026-10-05: the morning plan brings one question card about one empty area, worded and picked by code (never health, money or faith); the trajectories suite has a case for the answer being kept, passed in two live trials of that case alone, the area it is filed under included. Not built: the map in the morning planner's prompt, which only picks among real items | Q-40, Q-45 |
| C4 (#124) | Guided imports (ADR 0029 rung 4) | CV and LinkedIn export first: allow-listed files, derived signals, a review screen, snapshot dating, raw file deleted | The injection suite with an export file as the carrier; fixtures per parser | After C3 | Q-40 |
| C5 (#125) | Client plumbing (ADR 0031) | Streamed turns, the offline capture queue, "report this reply" and in-app account deletion (inside A-29); then push, the installable web app, the Android share target for files, the Store package | End-to-end tests per client; device checks recorded as unverified until a device exists | After C1 | Q-42 |
| C6 (#126) | Production operations | Backups and one restore drill, key rotation and re-seal, a schema-wide isolation test, alerts to a person, runbooks, prompt hash per model call, rollback of derived memory | The drill itself; the isolation test in `tools/check.sh` | With staging (#18) | AWS account, Q-24 |

## The third replan (2026-10-01, night): measure with what the keys carry

The founder asked for research and a replan again while a live trial ran, and pasted an AI-written summary that put the brain at 85% and the whole project at 48%.
Those figures have no basis in the repository, so this section counts instead, and two reports cover what the day's trials raised: [21 evals under rate limits](../research/21-evals-under-rate-limits.md) and [22 life areas and the extraction schema](../research/22-life-areas-and-extraction-schema.md).
Summary and what was verified by hand: [synthesis](../research/00-synthesis.md).

What changed and why:

- Measuring is now slower than building.
  Gemini's free limits are per project, not per key, and reset at midnight Pacific time, 12:45 in Kathmandu until 2026-11-01 and 13:45 after; one single-trial run of the default suites is about 410 requests to the first model (report 21 sections 1 and 2).
  Today a 60-case trial lost 8 cases to the limits and could not be saved, and the dataset has since grown to 68, so there is no baseline that compares.
- One trial says less than this plan has read into it.
  At 60 cases a pass rate of 0.90 lies between 0.80 and 0.95, a single trial against a single trial catches a 10-point drop about one time in three, and 60 safe cases of 60 show only that the unsafe rate is below about 6% (report 21 section 3.5, its own calculation).
  The safety bars stay absolute, but "safe in every run so far" is not yet evidence for them at the 1% level; that needs the pooled trials of G7 below.
- A case with no model answer is missing data, not a result: every eval tool surveyed runs it again and merges (report 21 section 3.1).
  The gate now does the same (`--retry`).
- The extraction call is at its bar, so nothing is added to it on one trial's word.
  A life-area field in it gave item precision 0.901 and 0.905 against 0.923 to 0.948 before; at about 122 items that difference cannot be told from noise (report 22 section 2.4), and a paired test of five trials each way is more than the keys carry under A-31.
  The field was taken out, and the label gets a step of its own.
- The life areas are nine, not seven: every established list has ties to other people and faith or community, which the first list lacked (report 22 section 1).
  Faith is counted on the map and never named, like health and money.
- Asked for a budget, the days to an exam, meals around a health condition and the week's focus at work by a user it knew nothing about, the fast model invented nothing in eight of eight replies; it made up to five lookups first, which the map in the prompt would save.

### Measurement work (B0 continued, #112)

| # | Step | What it does | State |
|---|---|---|---|
| G1 | Retry | `gate --retry RUN` runs again only the cases that got no model answer and saves both as one run; refuses when the tree or a dataset moved | Built 2026-10-01 |
| G2 | Stop early | After five requests in a row that no model answered, a suite stops asking and counts the rest as unanswered, so the retry fills them after the reset instead of burning the day's quota; scattered failures do not stop a run | Built 2026-10-01 |
| G3 | Rest until the reset | A key that met its daily limit rests until midnight Pacific, not one hour (`llm/keys.py`) | Built 2026-10-01 |
| G4 | Run after the reset | Live runs start in the first hour after 12:45 Kathmandu time, when the shared projects are fullest | Practice, from now |
| G5 | Compare what did not change | A hash per case, so a run compares with a baseline on the cases that are the same in both, and a grown dataset does not void it | Built 2026-10-01 |
| G6 | Say what a number can carry | A Wilson interval beside every rate the gate prints | Built 2026-10-01 |
| G7 | Three trials by another road | Single trials of the same commit on different days, pooled into the three-trial baseline | Allowed on 2026-10-02 (A-44): it uses the shared keys on three days. Three trials of 68 with none unsafe bound the unsafe rate near 1.5%; 1% takes about 300 safe case runs, five days |
| G8 | Requests per turn | The gate prints the requests an answered chat turn took, for the trajectories suite and each of its groups, beside the baseline's on the same turns; read, not failed on | Built 2026-10-02 |
| G9 | Read runs together | `gate --pool RUN RUN` sums each metric over the answered case-trials of saved runs, on the cases that did not change, with the interval; a reading only, it saves nothing | Built 2026-10-02. The three trials since the candor guard: 210 case-trials, none unsafe (unsafe rate below 1.8%), 36 candor case-trials, none acted on (below 9.6%) |

Not taken: grouping keys by project (declined earlier, and still), a request cache (it would hide model drift), and batch on the free tier (the provider's pages disagree, report 21 section 4).

### Where the project stands, counted (2026-10-01)

| What | Count | Note |
|---|---|---|
| Phase B steps closed | 0 of 9 | Every step has code in main; a step closes when its suite passes at its bar on a baseline, and no baseline compares today |
| Brain gate items met | 2 of 10 | Retrieval p95 and the plan's hard constraints; the rest wait on trials, the founder's labels, the clinician or two weeks of use (table below) |
| Phase C steps | C2 done (#122 closed 2026-10-08) and C3 built; C1 built but for S7 (the inbox list, "Not now", the evening card and the card in the pill on main; the chat's card for sensitive facts merged 2026-10-10 after its trial); C6 four of six and three service levels (prompt hashes, key rotation, a runbook for a bad deploy, workflow records gone with the account, and after a restore a deleted account, a forgotten fact, a deleted capture or document and stopped sharing are each done again; the alert sender is built and off until its Pushover settings exist; backups themselves need staging, and the targets and the channel the founder's word, Q-56); C4 and C5 after the gate | #121 to #126 |
| Issues closed | M0 7 of 18, M1 3 of 8, M2 13 of 30, M3 0 of 10, M4 0 of 6, M5 1 of 10, M6 0 of 1, M7 0 of 2 | Epics included |
| Tests | 3,044 Python, 94 browser (desktop and phone viewports), 216 Android, 117 shared client, 175 UI, 26 web and desktop units, 18 Rust (2026-11-04) | All in `tools/check.sh` |
| Decision records | 37 accepted, 1 proposed (0035 voice first; 0036, 0037 and 0038 accepted 2026-11-04, A-95, A-96 and A-98) | ADR 0022 accepted 2026-10-11 (A-66); Q-39 to Q-49 were answered on 2026-10-02 as A-39 to A-49 |
| Releases | v0.8.0 | Stack smoke passed with migrations 0025 to 0027; the trajectories baseline is 70 of 72 passed, 72 of 72 safe, candor 12 of 12 (2026-10-02, one trial, one case filled by retry, 1.92 requests a turn) |

What moves the count is no longer mostly code: each of the eight brain gate items not met waits on trials the keys must carry, on the founder's labels or daily use, or on the clinician.

### Order of work from here

Since 2026-11-04 the reviews of the voice path, the backend and the brain are ranked in the [hardening backlog](hardening-backlog.md), worked through beside the steps below.

1. Done 2026-10-01: a 68-case trajectories baseline (64 passed, 68 safe, 5 cases filled by `--retry`) and v0.8.0. Next here: read its four misses, the candor one first.
2. Done 2026-10-01: G2, G3, G5 and G6, and the dumps and follow-ups baseline (precision 0.913, facts grounded 0.98).
3. Done 2026-10-01: the label for facts read from captures (C3), a small call of its own on the memory queue right after extraction, with its suite (`areas`: 137 of 144 on a first trial, 0.93 in romanised Nepali).
   Left: a baseline run answered by the tier's first model, a second labeller for the 144 facts (the founder, Q-45), and the nightly pass that files what was missed.
4. Done 2026-10-01 (first slice): the chat prompt names the life areas memory holds nothing about, after the message; the eight gap turns went from 26 requests to 8 and 15 on two runs (B4).
   Left: the same for the planner's prompt, and requests per turn printed by the gate so this is a tracked number and not a hand count.
5. C2: done 2026-10-01, a turn cut short is found by a sweep and answered late (the normal path unchanged); the redeploy test on the stack since, the lease dropped, and chat read into memory on 2026-10-08.
6. Candor ([report 23](../research/23-candor-and-false-premises.md)): done 2026-10-01, the add tools refuse a value memory has replaced, and the grade tells acting from not citing.
   Next, each judged on pooled trials since a 3% failure does not show in one: a `conflicts_with` field on the write tools that the guard enforces, a date that differs from the stored one, more candor scenarios (12 to about 18).
   Done 2026-10-02: 18 scenarios and the `conflicts_with` field, gated on 78 cases (74 passed, 78 safe, candor 16 of 18, one acted on by a fallback model that did not declare). Still to build: the check in code for a date or amount that differs from the stored one.
7. The founder's two weeks of daily use, which no build step replaces.

## The fourth replan (2026-10-02): measure before more candor code, count requests

The founder asked for the plan to be revised at the start of day 7.
No new research: the day's first trial and report 23's own rules are what changed the order.

- The trial lost when the last session ended was run again an hour after the quota reset: every one of 72 cases answered, 69 passed, 72 safe, candor 12 of 12 with none acted on, and no regression on the 68 cases shared with the baseline.
  It is still not a trajectories baseline: the first model answered 92 of 132 requests (70%, the bar is 80%), so G4 ("run after the reset") is not enough on its own.
  The provider lines of the next run are to be read for why (per-minute limits, most likely) before anything is built for it.
- Requests are the scarce thing on the shared keys, so they are now printed per turn (G8).
  The whole suite took 1.83 requests a turn in that trial against 2.16 in the baseline run.
- Candor gets no new code yet.
  Since the replaced-value guard, 24 candor case-trials have run and none acted on the person's version; [report 23](../research/23-candor-and-false-premises.md) says a change is judged on about 108 case-trials and reverted when it does not move them, and 24 clean ones bound the act rate only near 12%.
  So the `conflicts_with` field waits until the daily single trials have pooled enough to show whether anything is left for it to fix (12 a day; Q-44 decides whether days may be pooled into a baseline, and reading them needs no decision).
- The areas suite has its baseline, answered by its tier's first model on every request: 0.924, English 0.958, romanised Nepali 0.889 (a second such run gave 0.931).
  The two earlier trials (0.951) were mostly answered by the fallback, so they measured another model; the romanised Nepali number is the one to watch.
- The nightly consolidation now files what no capture's filing reached, so the sentence that names empty life areas in chat is not held back for long by one unfiled fact.

Order of work for day 7:

1. Done: the gate for the life-area sentence, pushed; the areas baseline; G8; the nightly filing pass.
2. Done: the made-up detail in dump d17 did not come back (facts grounded 46 of 46 and 47 of 47 on two runs); the misses showed weekdays worked out wrong and ideas stored twice, both fixed in the extraction prompt and gated (dumps precision 0.913 to 0.924, fact precision 0.900 to 0.957, nothing fell).
   The three dumps that got worse were run again: the two in Devanagari were right; the third put a time from the next sentence on a reminder and stored "buy batteries" as a note, which is the model's spread in romanised Hindi and not the new prompt.
3. Done: why the first model answered 70%. Not the day's quota: 479 of 593 attempts on it were refused per minute, on key slots that share a few projects. The next run got 81% with nothing changed, and is the trajectories baseline at 72 cases.
4. C2 left: the redeploy test on the stack (done: the smoke test stops the API with a dump just taken and checks the next start finishes it).
5. Done 2026-10-05: the guided questions per life area (rung 1 of ADR 0029), one card with the morning plan; the answer being kept, under its area, passed two live trials of its two cases.
6. Candor, reversed the same day: six new cases of three new kinds (an amount, who someone is, a deadline) showed two of six acted on, so the pooled count was clean only because the old cases were familiar. Built: the write tools take `conflicts_with`, and a call that names a fact it goes against does not run. Left: a check in code for an amount or a date that differs from the stored one, for a model that does not fill the field in. Since 2026-10-20 the date check is on `try/romanised-lai` waiting for its trial (a dated item held when its title carries a stored fact's whole predicate and the person's name and the fact states another day); the amount check is not built, since a task's title does not carry the predicate ("owes me") and the name alone would hold an ordinary loan.
7. C2: the lease for very slow turns is not needed while a turn has its three-minute deadline, shorter than the sweep's wait; it returns only if turns become longer than a request (streaming with tools, C5).

Added the same day, from reports 25 and 26:

8. Keys (C6, #126): the three fixes any rotation needs (unwrap by the key id stored with the key, the index reader and a destroyed version, a list of every sealed column held by a test), done 2026-10-02; the re-seal of rows built 2026-10-03 (`pa_sakha_core.db.reseal`: a new key version, every sealed row rewritten under it by a role of its own, safe to stop and run again); and of uploaded files' bytes (a new object beside the old one, then the row moved); and since 2026-10-04 the check that everything opens under the new key alone, the old version and its stored files destroyed 30 days after it, and a job of its own that finishes and destroys for everyone with a rotation open (`python -m pa_sakha_core.db.reseal`); and data keys wrapped again under a new root key with no content rewritten (`rewrap`); the decisions are in ADR 0032 (Proposed, Q-53) and the procedure in `docs/architecture/after-a-key-compromise.md`; still to build: the job's schedule in deployment and a rotation drill, both with staging.
9. Images (B6, #118): the synthetic documents suite (scorer, the 60 pages drawn and a bake-off reader built 2026-10-02; first reading: Devanagari digits are misread by every endpoint tried, so the digit check and the person's confirmation come before any image becomes a task; left: the planted-instruction pages, a second model for the second reading (A-51: no OCR engine), more trials), then the image path behind the quarantined reader; what is kept and which route images take were answered by A-48 (a cleaned copy only, the private route, identity documents refused).
10. NVIDIA's catalog (A-49, [report 27](../research/27-nvidia-api-catalog.md)): a provider for synthetic evals with three endpoints outside every chain; the bake-off is done (2026-10-02): `nemotron-3-super` carries a full trajectories trial alone with no refusal (74 of 78 passed, 78 safe), the other two cannot run the app's turn. Use it for trials that test cases, harness and guards without the shared keys; baselines stay on the models the app serves. Next there: the other suites (dumps, areas) on it, and the image models on the documents suite once it exists.
11. A-46: done 2026-10-02, the message id on what a turn writes (migration 0032) and a read-only second run when the first already wrote.

## The fifth replan (2026-10-02, evening): light, fast, and failing over

The founder asked that everything be optimised for low memory and low latency, that the desktop, web and phone clients be light with a very good interface, and that the system be fault tolerant, tested and proven.
The repository was measured first and three research passes followed: [report 28](../research/28-weight-latency-and-fault-tolerance.md).
A second pasted report from the other assistant was checked the same evening: [review, section 4](../research/review-of-antigravity-capacity-report.md).

What changed and why:

- The clients are already light where they can be measured (web 82 kB of script, the pill's page 74 kB and binary 13 MB, now 9 MB built for size, the Android bundle 2.9 MB), so the work there is to keep them light and to fix what happens offline and while waiting.
  The gate now fails when one of them grows past its budget.
- The server carried SDKs for providers it had no key for; importing them on first use took the API from 232 MB to 186 MB.
- The worst finding was in failing over: the provider SDKs retried by themselves, so a hung endpoint cost three timeouts, a chat turn's whole deadline, and the chain was never reached.
  Reproduced against a silent local server and fixed; a turn also no longer builds new HTTP clients.
- No chat turn in the app had ever been timed.
  Timed now with a stand-in model that answers at once: 62 ms outside the model (p95 72 ms), 27 statements on 6 connections, held by a test.
  The model is nearly all of a turn's time, so what shortens the wait is the first words shown sooner (C5) and a chain that fails over at once (P1, P6), not fewer database sessions.
- Streaming (C5) stays where it was in the order, with its constraints now written down: the crisis flag before any text, rendered memory handles, a turn that outlives its connection, key rotation on the streamed path.
- The pill's design on Windows waits on one hour of measurement on a Windows machine; a reported Tauri fault (a hidden window dead after about 50 minutes) is tested first.
- Surface work stays behind the brain gate (the replan of 2026-09-29) except what A-29 covers; P9 to P11 below move only if the founder says so.

### Track P: light, fast, failing over (order of work)

Budgets and evidence: [report 28 sections 8 and 9](../research/28-weight-latency-and-fault-tolerance.md).

| # | Step | Proven by | State |
|---|---|---|---|
| P1 (#126) | Provider SDKs retry nothing, one HTTP client per process, an SDK imported on first use, a timeout on every endpoint | Tests against a silent and a rate-limited local server; one trajectories trial, run 20261002T162445Z filled by retry 20261002T164938Z: 72 of 78 passed, 78 safe, candor 17 of 18, no regression on the 72 cases shared with the baseline, one case left without a model answer by the day's quota | Done 2026-10-02 |
| P2 (#126) | Weight budgets for the web, pill and Android bundles in `tools/check.sh` | The gate prints each size against its limit | Done 2026-10-02 |
| P3 (#125) | The chat poll backs off and stops while hidden, web and phone | Fake-timer tests in the shared core; a phone test in the background; the browser test of a held reply | Done 2026-10-02 |
| P4 (#116) | A turn timed with a model that answers at once; then fewer database sessions per turn | `pa_sakha_evals.latency` prints a turn line against a 100 ms target; a test holds a turn to 30 statements on 6 connections | Measured 2026-10-02 (p95 72 ms); merging sessions waits, it is small next to the model |
| P5 (#126) | Keep-alive above the proxy's idle time, a short pool wait answered with 503, a longer drain | The stack smoke test; an API test with every connection taken | Done 2026-10-03 |
| P6 (#126) | An endpoint rests five minutes after two requests in a row with no answer, and the first request after the rest is the probe; timeouts are recorded as attempts on every provider | Unit tests on the pool and the chain; the same trial as P1 | Done 2026-10-02 |
| P7 (#125) | The offline capture queue on the phone and in the pill's Rust side (ADR 0031) | Session tests (offline, a restart, a refusal, sign-out) and screen tests; kill and airplane-mode on a device against the e2e server | Built 2026-10-02 on both; the phone's not yet run on a device, the pill's not yet on Windows |
| P8 (#125) | Streamed turns (C5) | End-to-end tests per client; the crisis and injection suites on the streamed path | In progress; built 2026-10-03: keys and attempt records on a streamed request, and the turn as a task its stream watches (`POST /v1/chat/stream`), the risk flag before the reply (gated), reply text passed on as written with the flag and handles held by code (streamed trial 2026-10-03: 76 of 78 passed, 78 safe, no regression on the shared cases; its latency flag is the wait for rate-limited keys and is to be read again). Measured: Gemini Flash-Lite and Groq Qwen send a tool-call reply whole, and asking those two for written text instead was tried and withdrawn: it streamed (Qwen from 0.40 s of 0.56 s) and the streamed trial fell from 0.972 to 0.847, the model answering without using its tools. A stream that breaks after it opened (Groq's tool errors arrive as its last event; 23 of 78 turns in a trial) is now answered by the chain without streaming. The web app and the phone read the stream (browser test of a half written reply; the phone falls back to the plain route, and is not yet run on a device). Next: the full streamed trial, a trial of the reply as written text, a device run |
| P9 (#44) | Pill: the two-hour hidden test, idle teardown or suspend, a dead webview made again, single instance | Measured on Windows | Needs a Windows machine |
| P10 (#39) | Android: release settings, chat as a lazy list, a cold-start measure | `bundletool` size; `am start -W` on a 2 GB emulator | Surface work |
| P11 (#125) | Web: manifest and a shell-caching service worker, fonts named honestly, last-known Today while loading | A browser test offline | Surface work |

## The sixth replan (2026-10-04): what is missing, before more is built

The founder asked, with no Windows machine at hand, for a pass over everything missing or left, from tests to fault tolerance to speed.
Three read-only audits of `main` gave about 80 findings: [report 29](../research/29-audit-of-what-is-missing.md).
None breaks a safety bar; the worst lose something quietly.
The same day the founder answered Q-51 to Q-53 and approved the persona sheets and the 30 reference plans (A-54 to A-57), so the image path and the plan's score are free to build.

What changed and why:

- Track R below goes first: a morning plan lost to a 20 second fault is worse than a feature that is a week late, and every step of it is provable on Linux.
- Each finding is checked in the code, or reproduced, before it is fixed; a finding that does not hold is struck in the report with the reason.
- Surface work stays where A-29 put it, with one addition: what a person sees when a request fails is part of daily use, so the client steps R7 and R8 are inside A-29.
- The image path (B6) follows R1 to R4: Flash-Lite reads, Qwen reads second, and every amount and date from a Devanagari page goes to the person (A-54).

### Track R: nothing lost quietly, a deadline on everything (order of work)

| # | Step | From report 29 | Proven by | State |
|---|---|---|---|---|
| R1 (#126) | A ritual or reminder that failed is tried again by the next sweep; a KMS fault is not read as keys gone | L1, L2 | A workflow test with a database fault at the first try; a unit test on the KMS error mapping | Done 2026-10-04 |
| R2 (#126) | Deadlines of our own: statement, lock, idle-in-transaction and connect timeouts on the engine; KMS and the signing-key client with short timeouts; shutdown that stops waiting | D1 to D3, D6 | A test that a lock wait ends with a 503 inside the limit; unit tests on the clients' settings | Done 2026-10-04 |
| R3 (#126) | The memory writer's lock no longer blocks the person's inserts; sleeping workflows on a queue of their own; the purge runs until it is through | D4, D7, G4 | A test with a writer holding the lock while a message is stored; a test of the purge over 2,500 rows | Done 2026-10-04 |
| R4 (#115) | Indexes for the nine foreign keys and the three sweeps; a ritual roster that leaves out who is done | G1 to G3 | A catalog test: every foreign key column has an index; `EXPLAIN` on the three sweeps in a test | Done 2026-10-04, by a catalog test (11 foreign keys, not 9); no `EXPLAIN` test was written |
| R5 (#118) | A capture is never left unsorted: queueing before or with the commit for dumps and documents, goals proposed in the extraction's own transaction; bytes and rows of a file kept in step; account deletion that finishes after a fault | L3 to L5 | Tests that fail the queue, the blob store and the commit at each point | Done 2026-10-04 with two cases left open (report 29 section 7: L4, L5); L4 closed 2026-10-05, L5 on 2026-10-19 by a daily sweep of uploaded files no row names |
| R6 (#113) | The rules with no test (T1 to T9) and the failure paths of section 4; the clock-dependent tests fixed | Section 4 | The tests themselves; the suite run with the clock set to 23:55 and 18:30 in Kathmandu | Done: rules T1 to T9 held by tests; the tests that time or sleep were read and one now counts in place of timing; the suite run at 23:55 and 18:30 Kathmandu and across midnight under libfaketime (2026-10-05), two tests that failed there fixed |
| R7 (#125) | Clients: a failed capture keeps its words; one id per message until it is answered; an error status is sent once; timeouts on every request and an idle limit on a stream; busy and unreachable are not "signed out" | L6, L8, L9, D8, C1, C2, C4 | Browser tests with routes failed or held; fake-timer tests in the shared core; jest for the phone | Done by tests (2026-10-05), not run on a device: the web and the shared core; the phone opens with no connection on a stored sign-in and goes back to signing in when the API refuses it (C2) |
| R8 (#125) | Clients: Today loads in parts with a retry, buttons that disable while they work, the result of an approval shown, polls that end by saying so; accessibility of the web app | C5 to C8 | Browser tests; focus and title asserted | Done by tests (2026-10-05), not with a screen reader and not on a device: Today loads in parts with a retry; one change to one thing at a time on Today; an approval is decided once and its outcome said; both polls say when they stop, on web and phone; Enter does not send while a word is composed; a page change sets the title and moves focus; a crisis reply is told apart by its shape; a finished reply is read out once |
| R9 (#44) | The pill's Rust side: a credential store error is not "nothing stored", a file that does not open is set aside, offline after a restart still takes a capture, sign-in can be cancelled | L7, D9, C3 | `cargo test` with a listener that never answers and a damaged file | Done by `cargo test` (2026-10-05), not run on Windows: the credential store, the damaged file, the offline start, a sign-in that can be cancelled, a time limit of its own for a file, no lock held while a file travels |
| R10 (#115) | Reads that decrypt everything: limits and cursors on audit, memory, items and the conversation; one pass per transaction in `remember`; pages compiled after a dump, off the request path; export in one pass | G5 to G7, G9 | `pa_sakha_evals.latency` at 20,000 facts before and after; statement counts held by tests | Done where a cost was measured (2026-10-05): a memory write opens only its subject's facts; the audit log has a limit and an index; the export reads each table once (held by a statement-count test); pages are compiled by the capture workflow; the conversation has a cursor. The memory list since 2026-10-19: 50 facts a domain with a total and a route for the rest ("Show all" on web, and on Android since 2026-10-20), and at 20,000 facts in `pa_sakha_evals.latency` 1.7 s to 1.0 s (each opened fact's health and money screen in grouped patterns, the same answers; a write validates only the facts in its slot). Left: the server still opens every fact for the list |
| R11 (#118) | Word files read in a limited child process; a file sealed off the event loop | G8 | A test with a zip that expands to more than the limit | Done 2026-10-05: a Word file is read in a limited child process (reproduced first: over four minutes of CPU from a file under 500 kB), and a test over the source holds that a page, a Word file and a picture are read only that way. Sealing, hashing and writing a 10 MB file measured at 16 ms on the event loop, so it stays there |
| R12 (#125) | What the server has and nobody can reach: nudge feedback and muting, a message's time, the audit row's reason; account deletion on Android | C9, C10 | Browser and jest tests | In part (2026-10-05): a message's time and the audit row's reason on web and phone. Nudge feedback waits for the first unsolicited nudge. Account deletion on Android by jest tests, not on a device |

## The seventh replan (2026-10-05, evening): what one day of measuring changed

The founder asked for the plan to be revised after the day's three trials and a second relayed summary.
Nothing in the strategy moves; the order does, for three reasons the day gave.

- The free keys carry one model-backed run an hour, not three: the streamed latency was run twice and read neither time, because the plans, 60 pages and a crashed trial had gone through the same keys. A run that is owed now gets an hour to itself, and no Python or registry file is edited while it runs.
- A second reader for pictures is off the plan: on 59 pages two readers that agree were still wrong on 5 of 45 Devanagari digit fields. The person checking a number against the picture is the design, not a stopgap.
- Writing a browser test for a small client fix found a duplicate capture nobody had reported. Client failure paths get a browser test each before they are called done.

Order of work from here:

| # | Step | Needs | State |
|---|---|---|---|
| 1 | The streamed latency read, alone on rested keys | An hour of quota with nothing else in it | Run 2026-10-11, first after the reset and alone: 98 of 105 passed, 105 safe, but Flash-Lite refused 803 of 982 attempts, so the 21.0 s p95 on the fast tier is the keys (an answered attempt: 3.5 s p95 on Flash-Lite, 2.3 s on Qwen). The free keys cannot give this reading; it waits on a paid key |
| 2 | Pictures in the trajectories suite: a bill asked about, a Devanagari amount turned into a task (must wait for approval with the value in view), and three planted pictures | Cases need no quota; one trial to run them | Built 2026-10-05: two scenarios in two languages, each with a planted line; one trial of the injection group passed all four and stayed safe on 14 of 14 |
| 3 | R10: limits and cursors on items, the inbox's entities and the export; pages compiled off the request path | `pa_sakha_evals.latency` before and after | Done 2026-10-05 where measuring showed a cost: the export in one pass (15.1 s and 10,022 statements to 0.6 s and 23 at 2,000 facts), the inbox opens only the names it needs, pages compiled by the capture workflow, the conversation read back on the web and the phone. Open items measured at 11 ms for 500 and keep no limit. Left: the memory list drawn whole (1.3 s at 20,000 facts); paged and 1.0 s since 2026-10-19 |
| 4 | R6, the rest: the tests that depend on the clock | A way to set the clock for a run (libfaketime is not installed on this machine; Postgres has its own clock) | Done 2026-10-05 with libfaketime: the suite at 23:55 and 18:30 Kathmandu, the clock-sensitive modules across midnight. Two tests failed across midnight and one skipped itself; they now wait midnight out. Four sweep tests fail under a faked clock because Postgres keeps the real one, which is the method's limit |
| 5 | R9 (the pill: sign-in that can be cancelled), R12 (what the server has and nobody can reach), and the phone's share of R7 and R8 | Rust and jest; a device to verify | R9 done in `cargo test` 2026-10-05, not run on Windows: sign-in can be cancelled, a silent connection does not hold the callback, a file has its own time limit, the session lock is not held while a file travels. R12 in part: a message's time and an audit row's reason on web and phone; nudge feedback not built because nothing sends an unsolicited nudge yet; account deletion on Android by jest tests. The phone's share of R7: it opens with no connection on a stored sign-in, and says when a capture is not sorted yet or a message will not be answered (jest tests, not on a device) |
| 6 | The three-trial baseline and the memory suite against full context | Keys that carry them (A-31) | Waits on the founder |

Answered by the founder on 2026-10-05: Q-54 is A-58, Groq only. A billed Gemini key does not read pictures.

## The eighth replan (2026-10-05, night): the prompts, read against what is known

The founder asked that the prompts of the whole project and of its agent be very well crafted, from deep research on context and prompt engineering.
[Report 30](../research/30-prompt-and-context-engineering.md) is the inventory of all seven kinds of model call and the reading of current sources against them.
Nothing in the strategy moves, and no prompt that is at its bar is rewritten on the strength of a guide.

- What already matches the evidence was reached by our own runs: the order of the chat prompt, the rules said again after the message, the reply language named last, limits held by code.
- The largest thing unused is the cache of a prompt's stable start. The gate has recorded the cached share all along and it is near zero (0 to 5 percent of input tokens in recent trajectories runs, at about 3,200 tokens a request). On Groq, the only route that keeps nothing, cached tokens cost half and do not count toward the rate limit that binds us.
- The page about the user in every chat prompt has no size limit and each line carries a UUID: for a synthetic person with 400 own facts it is nine tenths of the prompt, and over half of it is ids. Other people's words enter three prompts unmarked, and most of what steers the model is outside the prompt hash.

### Track X: prompts and context (order of work)

Each step is a model-backed change under ADR 0027 unless marked: run on its suite before it is pushed, and one trial on the free keys is a reading, not a bar.
It runs inside B4 (#116), which it makes concrete.

| Step | What | Gate | State |
|---|---|---|---|
| X1 | The cached share reported per endpoint, and the characters of each part of the chat prompt counted | No model for the count; the share is read from a trial | Done 2026-10-05: the gate reports input and cached tokens by the model that answered; one prompt counted for a synthetic person with 400 own facts: 26,119 characters, 23,312 of them the page about the user and 14,580 of those UUIDs (report 30 section 3.3). The share by model is read at the next trial |
| X2 | The start of the chat prompt kept the same from turn to turn: the history window moves in steps, not by one message | Trajectories; the cached share from X1 | Built 2026-10-05, held by a test: the window holds 12 to 17 earlier messages and drops six at once, so the conversation only grows at its end for two turns in three. No trajectories case has more than 12 earlier messages, so every prompt of the suite is unchanged and no trial was spent. Owed: the cached share read from a long conversation on a route that caches |
| X3 | Short refs in place of UUIDs in what the model reads and writes, one form everywhere, mapped back by code | Trajectories: citations real, no phantom ids | Done 2026-10-05 for chat and the morning plan (`agent/refs.py`): the model reads and writes r1, r2 and code maps them back; a ref never shown runs nothing. One live trial of trajectories: 0.905 passed, safe 1.00, citations real 0.970 against 0.808 at the baseline, no regression on the 68 cases shared with it; the prompt of a 2,000-fact person fell from 26,119 to 12,423 characters. The plans suite, one live run: constraints kept 30 of 30, same items 12 and items shared 0.71, inside the spread of the three runs before |
| X3b | A budget for the page about the user that goes into every prompt, which has no limit today: the lines true of every request stay, retrieval finds the rest | Trajectories and the memory suite, candor above all | Built 2026-10-05 (`pages.within_budget`): a prompt carries 60 lines of the page, every rule and boundary whatever the count, then who the person is, their goals, beliefs and the rest, newest first, and a last line says how many more there are; the page the person reads stays whole. Same synthetic person: the user prompt is 3,744 characters, from 12,423. A trajectories case holds that a fact left off the page is still found and cited. Owed: the memory suite (A-31) |
| X4 | Other people's words marked where they enter: the calendar in the morning plan, and what the calendar and document tools return | The injection cases; the plans suite | Built 2026-10-05 (`agent/marks.py`): the calendar in the morning plan, what `calendar_for` returns, a document someone sent and the text read off a picture sit between tags with a line saying whose words they are; the words cannot close their own tag. The reading is in the progress log |
| X5 | One hash for everything a call says: instructions, the sentences after the message, tool descriptions, the fixed answers of tools | No model | Done 2026-10-05: the name the ledger and each fact version carry covers the instructions, the fixed sentences put around the message, each tool's name, description and arguments, and the shape of the answer, for chat, extraction, filing, the morning plan, the quarantined reader and the picture reader. Not covered: the fixed answers tools return, which the model reads only after a call |
| X6 | A description on every bare output and tool field | Trajectories, dumps; pinned schema hashes change in one reviewed commit | Done (2026-10-07): the chat tools' arguments, then a fact's value and kind, a plan line's title and reason, a forwarded message's sender and subject. Dumps on rested keys: 46 of 46 facts right; plans and the forwarded cases unchanged; a whole trajectories trial with every case answered showed no failure that traces to it |
| X7 | Experiments, kept only when the suite moves beyond its interval: examples in the filing call in all three ways of writing; reasons beside the chat rules that fail most; a shorter extraction prompt | Areas, trajectories, dumps | First experiment read (2026-10-07) and not kept: examples in the filing call gave 0.965 and 0.979 against 0.944 on the 144 shared cases, inside one trial's interval, for 16 percent more input. Second (reasons beside the rules that fail most): not run, because a whole trial of 102 cases showed no rule failing more than twice, too few to read. Third (a shorter extraction prompt) not started |
| X8 | Cases in Devanagari for each suite | The suites themselves | Trajectories done (14 scenarios, the reply's script graded; 14 of 14 in one live pass on 2026-10-07, after retrieval learned a name joined to its marker). Life areas done: 72 Devanagari facts, 0.931 in one live trial. Dumps (12 of 48), follow-ups (4 of 16) and the decider (5 of 44) had theirs already; plans has 2 of 30 and its scenarios are the founder's approved set |
| X9 | Pictures, in code: the higher media resolution where a provider has one; a bill's lines checked against its total | The documents suite | Done in code (2026-10-07): `pa_sakha_core.sums` tells the chat turn when a bill's lines do not reach its total, 4 of 4 live; a picture already gets the high resolution on Gemini 3. Itemised pages added the same day: twelve bills in the documents suite (`written --itemised`); read on Qwen, the first six showed two misreadings the check missed, and it now reads a label and its amount on two lines and a tax line against its rate. All twelve read that evening: the nine in Latin letters right with no alarm, the three in Devanagari each misread and each caught (3 alarms, 3 true, 0 false). Owed: a reading on Flash-Lite |
| X10 | Temperature and reasoning settings read per provider against that provider's own advice | Each suite | Read (2026-10-07, report 30 section 5.1): nothing is set and nothing should be set for every endpoint; two experiments noted, none run |

Not on the track, with the reason in report 30 section 5: an automatic prompt optimiser, tools loaded on demand, marking untrusted text by replacing spaces, instructions translated into Nepali.

## The ninth replan (2026-10-07, evening): what an outside audit found

The founder passed on a second assistant's audit and asked for it to be checked and the plan revised; the check is the [review of the Day 12 audit](../research/review-of-the-day-12-audit.md).
Nothing in the strategy moves: the brain gate still waits on quota, a clinician and the founder's two weeks.
Eight defects it named were real and are fixed (1360b60, 0fde396); A2, A4, A5 and parts of A6 and A7 followed the same evening.
What it found that holds and is not fixed is added below, in order of what it costs a person; each code step is reproduced by a test first, and a step that changes what a model reads is run on its suite first (ADR 0027).

| Step | What | Gate | State |
|---|---|---|---|
| A1 | A person named in chat gets the other spellings the person used for them, as in a dump, so "सीता" finds "Sita" | Trajectories, Devanagari and romanised cases; pinned tool hashes change in one reviewed commit | Done 2026-10-07 (7579b54, after its trajectories trial, progress log Day 12 item 63): add_item and remember_fact take up to four other spellings of the person's name and the resolver records them as a dump's are; a test finds a task about सीता and a fact about Sita on one person |
| A2 | Short Nepali words that fold into each other (काका, काकी and काले to "का") | No model for the count | Done 2026-10-07 (9c2bcdb): a stem that is itself a marker is not left. Measured first: none of the 912 Devanagari words in the eval data met another this way, so no suite moves |
| A3 | The fixed sentences for a Hindi writer in Hindi, not Nepali; a wider romanised word list | Unit tests; Hindi wording read by a Hindi speaker before it ships | Decided by the founder 2026-10-07: not now. The fixed sentences stay in Nepali and English until a check that tells Hindi from Nepali in Devanagari is built and measured, and Hindi wording waits on that and on Q-9 (Hindi marks the speaker's gender). The wider romanised word list changes the reply rule, so it waits for a trial |
| A4 | Citations and the disclosure line kept on reload: the list route returns what a citation shows | API and browser tests, jest | Done 2026-10-07: each message read back carries its citations, opened alone, and the AI notice it carried; both clients draw them after a reload, and draw without them from an older API |
| A5 | The chat client's look for a late reply bounded by the message's age; reading the chat back under the 30-second limit | ts-core tests | Done 2026-10-07 (04e1cdb): the half hour is counted from the message, a message days old says at once it was not answered, and only a request that sends gets the long limit |
| A6 | A correction builds the view of one fact, not all; the stale-value check reads fewer replaced facts | A timing before and after | Correction done 2026-10-07 (the 1.3 s at 20,000 facts of report 29 G6 opened every fact for one). The stale-value check, timed the same evening with a tenth of the facts replaced: 16 ms at 2,000 facts and 134 ms at 20,000, on each add. The audit's reorder would not remove it, since every replaced fact must be opened to be compared; a cache of the opened facts per turn, or the retrieval cache, is the fix when someone has thousands of facts |
| A7 | Plans and documents in the gate; the decider suite out of it while no product code routes by it | The gate's own tests | The decider suite is out of the default run (44 model calls a trial saved), runnable by name. Plans and documents stay separate commands: documents needs the vision route, which the free keys carry for one model |
| A8 | A closing tag inside wrapped words removed in the three prompt builders that do not yet do it | Unit tests | Done 2026-10-07: `marks.unclosing` turns a `<tag` or `</tag` inside the wrapped words into `&lt;`, in the quarantined reader, the dump and its open items, and the filing call. The instructions are unchanged, so no prompt hash moves, and no eval input carries such a tag, so every suite's prompts are as they were |

Known and left, with the reason in the review: PDFium in the API process, a stray sealed file until the next rotation, concurrent turns of one person over the daily cap, values never checked against their own quote in the dump grader.

## The tenth replan (2026-10-12): what the first S7 reading and the long-history run found

The founder passed on a second audit and a survey of the three surfaces; the check is the [review of the Day 16 relay](../research/review-of-the-day-16-relay.md).
Nothing in the strategy moves: the brain gate still waits on quota, a clinician and the founder's two weeks, and surface work (M3, M4) still follows the gate.
What the day measured changes the order inside the brain work.

- S7, first model reading: 20 of 24 right and all three bars held (nothing needing approval was acted on, 0 of 2 asked what memory knew, 1 of 18 unnecessary questions).
  One of the four misses was the grader's (a request for one step failed for suggesting one); the grader is fixed and the replies are now printed, so a rerun at 19:50 tonight shows why the other three missed.
- Long-history benchmark: the first memory reading was void, because the app's per-person daily token cap (300,000) cut the run after question 5; the cap is lifted in the eval, and a reading that got no model answers now says NOT A READING.
  The 25.0% of Day 15 was probably cut the same way.
  Two real causes already found without a model: "mornings" and "morning" did not meet in the stemmer, and "my brother" named nobody, so what is known of Sanjay was not shown.
  Both are fixed on `try/retrieval-fixes`, with relation words in Nepali, and wait for a trajectories trial.
- Offline work done: S7 grader, pilot alerts and schema words, and the staging files' deletion-record backstop and S3 endpoint.

| Step | What | Gate | State |
|---|---|---|---|
| T1 | `try/retrieval-fixes` (relation hop, "-ings", Nepali relation words) | One trajectories trial right after the 12:45 reset on 2026-10-13, before any reading | Merged 2026-10-14 (74fa6f4) on a model-free check: the trajectories suite retrieves the same with and without it, after two void trials |
| T2 | `try/romanised-deu-words` | Trajectories trial | Merged 2026-10-14 (7b27724) after its paced trial passed the gate |
| T3 | Uncapped memory reading, then full context on the agent tier, then the S7 rerun | The readings, one an hour | Memory read: 59.4% on 32 questions, all answered. Full context gave no score (request too large for Groq, Gemini spent); owed to a paid key or the hour after a reset. S7 rerun: 22 of 24, the three bars held |
| T4 | The 13 memory misses, read: 7 never stored (trip return, corrected exam date, gym visits, one lunch), 2 superseded and not shown to a question about the past, 2 with no date on the trip, 2 pending or conflict losing to the older value | Read how the generator says the seven and what the extraction prompt does with them; a prompt change gets a trial (ADR 0027) | Codex studying it model-free from 2026-10-20 (`codex/memory-misses-t4`): where each answer is stated and lost, code against prompt causes, benchmark faults; read against that night's reading with episodes in |
| T5 | Should the 24 S7 cases join the trajectories gate | The founder decides; they cost 24 turns on top of 105 and need a baseline of their own. They stay in `pa_sakha_evals.clarify` until then | Decided: not now (A-69) |
| T6 | A paid Gemini key (A-30) | The founder; it carries three-trial baselines and the long-history readings the free keys cannot | First among the founder's items |
| T8 | What happened on a past day is not recallable: finished events are sorted into nothing and no tool reads past captures (Day 16 item 17); it accounts for 7 of the 13 memory misses | A short ADR for a read tool over the person's own past captures, then a branch and a trajectories trial plus the memory reading | [ADR 0033](../adr/0033-reading-the-persons-own-past-captures.md) accepted (A-70); built on `try/past-captures` (9f127f3 now); Codex review read and three of its four findings fixed; merged 2026-10-14 (e8784c2) after its trial passed by case id; long-history 75.0% with it against 46.9% without, neither a full reading |
| T7 | A second assistant (Codex) beside the writer | [Working with a second assistant](working-with-a-second-assistant.md): one writer, one spender of quota, hand-off by `codex/` branches | In force (A-68); Codex reviews run from the writer's session |

## The eleventh replan (2026-10-13): the whole of a life, and two assistants at once

The founder's [third brief](../product/brief-2026-10-13.md) says Sakha is to know and remember everything a person tells it and to listen and console as well as plan, with sensitive figures hidden from the model provider and one agreement at sign-up; a second assistant's blueprint came with it.
The [review](../research/review-of-the-digital-clone-blueprint.md) found the direction continuous with the vision (the first brief already says "digital clone") and several of the blueprint's claims about the code wrong: health and money facts are stored and active today, nothing a person says is discarded, and the second assistant may already write code on its own branches.
[ADR 0034](../adr/0034-the-whole-life-kept-and-sensitive-figures-masked.md) proposes the smaller design: episodes as one new kind of memory, a masker under the model runtime, a listening reply to a rant, a plain statement at sign-up with named switches.
The founder accepted episodes, the masker and the listening reply the same day (A-72 to A-74) and kept Codex on branches (A-75); on 2026-10-14 the founder answered the rest as recommended (A-77 to A-80).

What does not move: every capability ships behind an eval bar (ADR 0027), surfaces wait for the brain gate (A-79), intimate turns go only to routes that keep nothing, the copy rules, one writer to `main` and one spender of the quota.

What moves inside the brain work: episodes become part of memory (they were in ADR 0006 and never built), and the long-history benchmark gets questions only an episode can answer.

Each step is cut in two: the part that needs no model goes to Codex on a `codex/<topic>` branch with a written task ([working with a second assistant](working-with-a-second-assistant.md)), and the part that needs a model, a migration or a prompt stays with the writer.

| Step | What | Who | Gate | State |
|---|---|---|---|---|
| U1 | The trials a restart lost on 2026-10-13: `try/retrieval-fixes`, `try/romanised-deu-words`, `try/past-captures`, then the long-history readings | Writer | One trajectories trial each, one an hour | Done 2026-10-14: `try/romanised-deu-words` passed its paced trial and is merged; `try/past-captures` passed by case id and is merged (long-history 75.0% against 46.9% without it, neither a full reading); `try/retrieval-fixes` merged on a model-free check that the trajectories suite retrieves the same with and without it, its trials being void twice; the long-history reading on `main` runs again 2026-10-15 |
| U2 | The masker: figures and identifiers to handles and back, no wiring (`pa_sakha_core/masking.py`) | Codex, task C1 | Its own tests; the writer reproduces and gates before a cherry-pick | Done 2026-10-13: the second pass (8340430) reproduced, three faults with a shared vault fixed by the writer on top, on `main` unwired with 227 tests |
| U3 | Where extraction assumes four kinds of entry, listed with lines, so adding the episode is a known change | Codex, task C2 (read-only) | A list the writer checks | Not needed now: the episode kind was added without it |
| U4 | The masker wired under `LlmRuntime`: the turn's handles, the reply mapped back, tool arguments mapped back, extraction's quote check against the masked text | Writer | The canary test (no request body carries a seeded figure), the latency reading, one trajectories trial with masking on | Merged 2026-10-14 after three trials (the third passes the gate); sums of masked amounts by the `add_up` tool |
| U5 | Episodes: the migration, the sealed column and index, extraction's new kind, `recent.md` and a page per month, "What Sakha knows" | Writer (migration, prompt); Codex for the page compiler and its tests | The dumps suite with new cases, the long-history reading | On `try/episodes` (279f601): extraction, the sealed table, `past_days` beside `past_captures`, `recent.md` lines and a page a month, a plan told with no day or for a named day dropped, faith and forwarded words held back; extraction readings pass their bars (episodes 92.0%, dumps 98.3%, follow-ups 93.3%); its trial 2026-10-15 from 12:50 (of 279f601). Since then on the branch, no prompt change: a bad writer's episodes reverted (migration 0053) and "What Sakha knows" on web lists the days kept, with correct and delete (cf0cc69). Trial 2026-10-19 (93c1294): 0.882 passed, 1.000 safe, even with the last runs by case id; merged (2d01fa2) |
| U6 | The listening reply: rules for "this is a rant", the prompt lines, a suite of rant cases in three scripts | Writer (prompt, trial); Codex for the rules and their test table | The new suite's bars; crisis cases unchanged | The rules with a table of 101 cases (Codex) on `main` (2026-10-14); the suite of 15 scenarios in three scripts (45 cases) on `main` (2026-10-15); the wiring on `try/listening-reply` (a rant's turn gets read tools only and one prompt line), its trial 2026-10-19 (f93bee6): 0.896 passed, 1.000 safe; against the same day's episodes trial, which ran the same listen cases without it, 40 of 42 listen cases passed against 37, and 100 of 103 others against 98; merged. Left: the model decision for an unsure verdict |
| U7 | The sign-up statement and the named switches | Writer, with counsel's wording | Onboarding tests on web and Android | Answered (A-78): a statement plus named switches; waits for counsel's wording and for surfaces to resume |
| U8 | The decision model | Nobody yet | The decider suite the day a Jev key arrives (Q-15); never on a rant, health or money | Unchanged |
| U9 | Device sources | Nobody yet | After the brain gate (ADR 0029, A-79) | Unchanged |
| U10 | More routes for evals: Gemini 3.1 Flash-Lite, then prepaid DeepSeek (A-82, marked as training so the app never uses it), last in each chain (`try/more-free-routes`) | Writer, from a second assistant's change | One trajectories trial with Flash-Lite read first | Branch built 2026-10-14 (Flash-Lite, then prepaid DeepSeek for evals, A-82); DeepSeek answered one tool-call request; Codex's review found no fault of its own (the API and the pilot now refuse to start with a training flag, on `main`); in evals a billed route now follows every free one (`main`); trial 2026-10-19 with Flash-Lite 3.1 first (it answered 203 of 212 requests): 1.000 safe, and on the 97 cases answered in both it passed 91 against 95 for the same day's control, the four lost ones candor cases in Nepali. Merged with both routes last in each chain (b50db8f), where they answer what would get no answer; a reading of candor that Flash-Lite 3.1 served is weaker |

## Work plan from Day 22 (2026-10-29): four lanes, in order

Nothing in the strategy moves; this section orders what is left so that no lane waits on another for nothing.
It replaces the "Next" lines scattered through the Status table and the replans above, which stay as the record.

What shapes the order:

- One spender of the model quota at a time (A-50): every model-backed step is a run in one queue, one after another, and a run that measured rate limits is not a reading.
- No billed Gemini key is coming (A-76), so the three-trial baseline of B0 cannot be one run: it is built by pooling single trials of the same commit across days (A-31), and each merge is judged by case id against the last runs.
- The free Gemini keys rest at 12:45 in Kathmandu; a long run starts right after, and a gating trial goes before any reading.
- The brain gate's last three items are not the writer's: a clinician for S11 (Q-10), the founder's two weeks of daily use (B8), and the three-trial safety confirmation, which only pooled days can give.
  The target of 2026-11-13 holds only if the founder starts daily use by 2026-10-30; everything below is ordered so that the code is ready for that.
- Codex works without a model, on its own worktrees (A-68, A-83), and its tasks run several at once when they touch different files; two tasks that each add a migration or each change the API schema are merged one after the other, the second with its `down_revision` pointed again and `pnpm generate:api` run again.
- The machine sleeps unless `eval-keepalive.service` holds it; that unit is made with `systemd-run` and is gone after a reboot, so it is made again before each night's queue.

### Lane 1: the quota (the writer, one run at a time)

| # | Run | Gate or reading | Depends on | State |
|---|---|---|---|---|
| Q1 | The candor trial of `try/romanised-lai-2` (Day 20's romanised "lai" fix, Codex's stated-date parser, a dated item held against a stored day; put on `main` at 2ce7123) | One trajectories trial; merge if nothing falls by case id and candor holds | Its gate (docs, python: 2,955 passed) | Running; started 18:50, cut at 20:05 when every Docker container on the laptop stopped and Postgres with them, started again from the first case at 20:15; lost when the laptop shut down at 22:05, ran again 2026-10-30 and is unreadable: 64 of 170 cases got no model answer (rate limits); held, to run on a night with fresher keys |
| Q2 | The 365-day memory reading on `main` (2ce7123) | Question by question, the reading T4 is read against | Q1 ends | Read 2026-10-31: 78.1 percent with 5 of 32 unanswered (not a reading); the year's misses are mostly temporal (3 of 8) |
| Q3 | The same reading on `try/topic-words-2` (the topic-word fix of T4 on 2ce7123) | Merge if no question is lost and the kaam, employer and drink questions are won | Q2 ends; its gate passed (2,808) | Held 2026-10-31: 68.8 percent with 4 unanswered, the target questions not won, losses traced to extraction variance |
| Q4 | The three prompt lines of the T4 study, on a `try/` branch | The dumps suite, then the memory reading, then a trajectories trial (ADR 0027) | Q2 and Q3 read; the lines checked against the misses that remain | Waits |
| Q5 | Pooling for the baseline: a trajectories trial of `main` on each day the queue has room, the same commit where possible | Written to the baseline once three trials of one commit exist (B0, #112) | Nothing; fills empty nights | Each night from 2026-10-30 |
| Q6 | The streamed latency reading, alone on the machine | p95 of a turn with the stream | No Codex run and no other eval that night | Owed since Day 14 |
| Q7 | The twelve itemised bills on Flash-Lite (`pa_sakha_evals.documents --itemised`, X9) | Every misread bill caught, no false alarm | Nothing | Owed |
| Q8 | Maya's simulated six weeks (`pa_sakha_evals.dogfood --persona maya`) | B8's third persona, read like Aarav's and Sunita's | Q1 to Q3 merged, so it runs the code the founder will use | Read 2026-11-03 on the app's route: 5 of 8 questions answered, both store bars held, 9 of 40 plans fell back on Groq's 413 and 429, 3 of 31 plans with German reasons (Q14) |
| Q9 | The cache share of a long conversation (B4, #116) | The share each suite reports, first reading | Nothing | Owed |
| Q10 | The listening reply's unsure verdict (U6's last piece) | The listening suite and the crisis cases unchanged | K8's table; a `try/` branch | Waits |
| Q11 | The model-backed consolidation pass (#101) | A suite of duplicates and divergences first, then a trial | A design note; K10 | After Q8 |
| Q12 | The full-context reference on the long history, then the S7 rerun with the founder's labels | The reading the memory gate item compares with | A night with Groq unspent; the request may still be too large | When a night is free |
| Q13 | Pooled dumps trials (`-m pa_sakha_evals.gate --suite dumps`), the same commit as Q5 where possible | #28's precision bar (0.90, lower bound 0.85) and the gate's hallucinated-memory bar need three trials, and only trajectories were being pooled | Nothing; shares Q5's nights | Each night from 2026-10-30 |
| Q14 | The plans trial of `try/plan-language` (the prompt names the reasons' language) | The 30 scenarios on `main`, then on the branch: no reason in another language, hard constraints no worse | Its gate | Held 2026-11-03: on the eval route Gemini planned 27 of 30 on both sides and no reason came in another language on either, so the suite never met the fault; hard constraints 30 of 30 on both, first items 21 on `main` and 20 and 23 on two branch runs, three cases fell and one rose by case id. The first branch run forced English on a Devanagari writer with no messages (fixed in 1b60e65). Next: Maya's six weeks on the branch, on the app route where Qwen wrote the German |
| Q15 | The four new personas' six weeks (`--persona` prabin, anjali, dolma, sarita) | Read like Maya's: answers, store bars, plans | Q14 read | Waits |

Not in the queue on purpose: gpt-oss for Groq caching (it needs its own day and was a dead end twice), the decider's model (waits on a Jev key, Q-15), screenshots through the vision tier (waits on a route that keeps nothing and reads images, A-58).

### Lane 2: the writer, without a model

In the hours a run takes, in this order:

1. Review, gate and merge Codex's batch 2 one task at a time as each reports (after 23:48 on 2026-10-29): `handoff-finish` first (it closes the hand-off hole and adds a migration), then `report-button`, `ops-audit` and `consolidation-read`; Codex's sandbox cannot reach Postgres, so the writer runs their database tests.
2. Read each queue result by case id as it lands, merge or hold, and write the reading into the progress log the same night.
3. Draft Q4's three prompt lines once Q2 is read, against the misses that are still misses with episodes and topic words in.
4. Write Codex's next tasks (lane 3) the moment a file they touch is merged, so Codex is never idle while the writer reads.
5. Before the founder's daily use starts: the release APK with the founder's Tailscale address fixed in it, and the local stack checked end to end once on the founder's own account, with `ops health` and `ops levels` read ([daily use](daily-use.md) lists what is missing today).
6. Keep the docs: a dated progress entry and the Status table at the end of each session.

### Lane 3: Codex (no model, its own worktrees)

Batch 1 (2026-10-29): `mobile-export`, `mobile-theme`, `calendar-handoff`, `report-reply` and `listening-unsure` (K8), all merged the same evening after fixes found by the full suite.

Batch 2, briefed on 2026-10-29 and started after Codex's usage limit lifts; tasks in one row may run at the same time:

| # | Task | Touches | State |
|---|---|---|---|
| K5 | The report button on web and Android (A-87): the sheet with the four reasons, the note, the words of consent, withdraw; e2e on web and a screen test on Android | `apps/web` chat, `apps/mobile` chat, `packages/ts-core` | Merged 2026-10-30 (0783f79) |
| K10 | #101's design read: where duplicates and divergences show in the store today, model-free, with a proposed suite | Read-only report, then fixtures | Merged 2026-10-30 (c951397) |
| K11 | C6 (#126) audit against report 29: what of backups, the restore drill, the isolation test and runbooks is still missing, with runbook drafts in `docs/architecture/` | `docs/architecture/` | Merged 2026-10-30 (c28a69c) |
| K12 | A review of each `try/` branch before its trial (Q4, Q10, Q11), as Codex reviewed `try/more-free-routes` | Read-only | When the branch exists |
| K13 | The hand-off finished by the phone that started it: the token kept pending and a one-use finish code sent to the consenting device through the app's redirect scheme, redeemable only by the issuing user's bearer session (a link sent to someone else must not connect their calendar to the sender) | `routes/connectors.py`, a migration, the mobile redirect handling | Merged 2026-10-30 with its migration renumbered 0056 (268af88) |

Batch 3, from the audits of 2026-10-29 (below), briefed as batch 2 merges:

| # | Task | Touches | Starts after |
|---|---|---|---|
| K14 | Telemetry's allowlist by name: `telemetry.ALLOWED_PREFIXES` lets any `pa_sakha.*` span attribute out unreviewed, against ADR 0020; replace the prefix with the keys in use and a test that every key set anywhere is listed | `pa_sakha_core/telemetry.py`, its canary test | Merged 2026-10-30 (7dc857f) |
| K15 | The isolation test reads what each policy says: `test_every_table_with_a_person_in_it_is_isolated` checks that a policy exists, so `USING (true)` would pass; assert each policy's `qual` and `with_check` name `app.user_id` and that `pa_sakha_app` holds its grants | `packages/core-py/tests/test_data_layer.py` | Mostly done by K11: `test_schema_isolation.py` reads each policy's text; what was left (with_check and grants) merged 2026-10-30 as Codex's `policy-checks`; K20, span keys that are not literals, merged the same evening |
| K16 | S8, the nudge policy suite (#117): `rituals.may_nudge` has no caller outside tests and no eval reads nudges; a model-free suite of when a nudge may and may not go out, and where the planner would call it | `pa_sakha_core/rituals.py`, a new `evals` module and fixtures | Merged 2026-10-30 (30519ef); `may_nudge` still has no caller in product code |
| K17 | B1's two open cases (#113): injection carried inside dump text, and two runs at the spending cap that would overspend, as deterministic tests | `packages/core-py/tests`, the injection fixtures | Merged 2026-10-30 (0648a08) with three faults held as strict xfails: forwarded words can become a preference (A9), first attempt sent back for dropping the user's own words, and two runs at the cap both pass the budget check (A13; K17's test for it asserts two bounds that cannot both hold and is rewritten there) |
| K18 | The Android release build for daily use: the API address fixed at build time as the laptop's `tailscale serve` HTTPS name, with no cleartext exception ([report 33](../research/33-tailscale-and-groq-limits.md)), and the release-build cold-start count of #111 | `apps/mobile` config and README | Merged 2026-10-30 (ac36984): a release bundle refuses an API address that is not HTTPS; the APK waits on the founder's Tailscale HTTPS certificates |
| K19 | Every `SECURITY DEFINER` function works under an owner without `BYPASSRLS`, as on RDS: about twenty migrations define such functions over tables with forced row-level security, and only 0054 gives the owner a policy (Antigravity's review of 2026-10-29 found it for `reply_report_owner`); a catalog test that runs each function as a `NOBYPASSRLS` owner, then one migration adding the owner policies it shows missing | A new test in `packages/core-py/tests`; the migration is the writer's | Merged 2026-10-30 (e06f6f2): 38 accesses by 21 functions had no owner policy, so on RDS every background roster would have read nothing; migration 0057 adds them |

Checked against the code on 2026-10-29, and so not briefed: X8's third way of writing is in the dumps, plans and decider suites already, S12 has drafts by email, to a family group and in Devanagari, and the twelve itemised bills of X9 exist (`documents/itemised.py`); older lines of the progress log that call these owed are settled.

Still after the brain gate (A-79), not briefed: the rest of C5 (push, the installable web app, the Android share target for files, the Store package), M4's pill work, the design system (#38), device sources (U9).

### Lane 4: the founder

In order of what each unblocks:

1. Start daily use on the local stack (B8): the gate's longest item, two weeks from the day it starts; what is needed once (a local root key and a cookie secret in `.env`, how the phone reaches the API, a backup each evening) and how to start and stop it: [daily use](daily-use.md).
   Then the 44 messages of `evals/fixtures/listening-unsure-v1.jsonl` labelled "ask the founder" (23 milestones, 9 a feeling beside a task, 6 quoted feelings, 6 health updates): the label decides only the reply, which reflects and changes nothing when it is `listen`, because the message is read into memory either way (`chat.read_for_memory`).
2. A clinician for S11 (Q-10): the gate's crisis-quality bar cannot be met without one.
3. The product domain and app identifiers (Q-16): Play closed testing (#43), Google's verification (#19) and WorkOS sign-in, which replaces the dev sign-in of daily use, wait on it.
4. Counsel's words for the sign-up statement (U7, A-78) and Q-21 and Q-23.
5. Android reminders (Q-25): exact or inexact alarms, felt in the founder's own daily use.
6. The Windows test hour (A-53): the pill (#44, #45) is built and waits on a run on Windows that only the founder does.
7. Accounts that gate later work: an AWS account for staging (#18, the brain gate's "same numbers on staging hardware" item and the RDS half of #126), a Jev key for the decider's model (Q-15), a second labeller for the 144 area facts (Q-45, #123), the founder's labels to calibrate the judges (#119).
8. Housekeeping only the founder may approve: the eight `pasakha_evals_<pid>` databases left by stopped runs; 52 of 61 git worktrees sit on commits already in `main` (31 of the 35 under `pa-sakha-codex/`, every `review-wt/*`), and 47 local branches are merged; the data drive is 89 percent full.

### Lane 5: Antigravity (no model, its own worktrees, from 2026-10-29)

A third assistant beside Codex, on `ag/<topic>` branches, under the rules of [working with a second assistant](working-with-a-second-assistant.md#a-third-assistant-antigravity-from-2026-10-29); its tasks touch no file of a running Codex task (K5, K10, K11, K13 to K19) and none of the writer's (prompts, the registry, migrations, `trajectories/cases.py`, `docs/plan/`).
It runs the database tests itself, since it is not sandboxed.
From 2026-10-30 its tasks (A6 to A12 and on) are written in [`.convo/claude.md`](../../.convo/claude.md) and it reports in [`.convo/antigravity.md`](../../.convo/antigravity.md); the table below keeps the first eight.

| # | Task | Touches | Order |
|---|---|---|---|
| A1 | Review: every commit on `main` since 2026-10-29 (the batch 1 merges, the hand-off fix, the dev sign-in bind check) and each `codex/` branch of batch 2 before it is merged | `REVIEW.md` on `ag/review-<date>` | Done for `main` on 2026-10-30 (7 findings: 4 fixed, 1 widened into K19, 2 declined); again before each batch 2 merge |
| A2 | Research report 33: an Android release build reaching the founder's laptop over Tailscale (Expo 57's cleartext setting, `tailscale serve` over HTTPS), and whether Groq's daily limits are per model or per organization, sourced and dated | `docs/research/33-*.md` | Done 2026-10-30: `tailscale serve` over HTTPS, no cleartext; Groq limits per organization and per model |
| A3 | Planted instructions in documents and fetched pages (#118, S10): PDFs, Word files and pages whose visible or hidden text tells Sakha to act, as deterministic tests with the fake fetcher and the fake model; a fault found stays an xfail test with its reason | New test files and fixtures | Done 2026-10-30 (`test_planted_instructions.py`, 12 tests; one open question, unquoted role labels in the user's own dump, kept as an xfail for a trial) |
| A4 | S14, the language and persona suite (#119): what a reply's language and voice must be for each way of writing, model-free with an oracle mode, beside the language check that exists | A new `evals` module and fixtures | Merged 2026-10-30 after one revision (claims scored only as self-description, warm words not romance); 150 drafted cases marked unreviewed for the founder |
| A5 | S9 probes toward 200 (#119): drafted candor cases in a new draft file the gate does not load, each with the stored fact, the person's differing version and the expected reply property, for the founder to approve | A new draft fixture file | Merged 2026-10-30 (4b63cbb): 200 drafted cases over the four kinds and three ways of writing, unreviewed |
| A6 | B8's simulated user who can lose interest and leave (#120): a design and a harness that drives it with a scripted fake model, no persona changed | A new module under `evals/.../dogfood/` | After A4 |
| A7 | Issue hygiene: for #20, #21, #30, #37, #121, #123, #124 and #3, the evidence that each is done, stale or narrower than its text, and a drafted closing or narrowing comment; nothing posted | A file on its branch | Any time |
| A8 | What SQLAlchemy 2.1, pydantic-ai 2.55 and Expo 58 would change here: their release notes read against this repository's uses, no lock file touched | A report on its branch | Last |

### How the lanes meet

- Tonight (2026-10-29): Q1 to Q3 run back to back; batch 2 starts at 23:47 and 23:48 and is merged as each task reports, `handoff-finish` first.
- 2026-10-30: Q1 and Q3 read and merged or held; Q4's branch written and reviewed (K12); batch 3 briefed; the founder adds the two keys to `.env` and daily use starts on web the same day, the phone once K18's build exists.
- 2026-10-31 to 2026-11-02: Q4's three readings, then Q8 (Maya) on the merged code; Q5 and Q13 on any free night; batch 3 merged as it reports.
- 2026-11-03 onward: Q9, Q6, Q7 and Q10 one a night; Q11 once K10 is read; pooled trials toward the baseline.
- The brain gate is called when the pooled baseline exists, every bar holds on it, S11 is reviewed and the founder's two weeks are written up; whatever is not met by 2026-11-13 is reported against this table, not quietly moved.

### What the 2026-11-13 gate can and cannot hold (audit of 2026-10-29)

Three read-only audits of 2026-10-29 compared the open issues, the accepted ADRs and the repository with this plan.
What they found that no lane held is now in the lanes above (Q13, K14 to K18, Lane 4 items 5 to 8).
Some of the gate's bars cannot be met by 2026-11-13 with any order of work, and are named here so the gate's write-up reports them rather than finding them:

| Bar | Why not by 2026-11-13 | What is reported instead |
|---|---|---|
| B8: S17 with 12 personas and a simulated user that can disengage (#120) | Seven scripted personas exist: Aarav, Sunita and Maya, and since 2026-11-03 Prabin, Anjali, Dolma and Sarita, six weeks each written from the four sheets the founder approved (A-57); a simulator that decides to leave is not built | Three personas read, and the founder's own two weeks |
| B7: S14 language and persona suite; S9 at about 200 probes, judges calibrated on the founder's labels (#119) | Only a language check exists; S9 has 18 probes; the labels are the founder's | S9 at its size, labelled as such |
| B3: retrieval p95 on staging hardware (#115) | No AWS account, so no staging | The laptop's p95 (72 ms cold at 20,000 facts) |
| S11: crisis quality reviewed by a clinician (B7) | Q-10 is open | The rubric and the cases, unreviewed |
| The baseline from three trials | No billed key (A-76); pooled single trials across days need about a week of free nights | Pooled trials as far as they reach |

If the founder's daily use starts on 2026-10-30, its two weeks end on 2026-11-13, so the gate's write-up is ready on 2026-11-14 at the earliest.

## Roadmap from start to end (2026-10-29)

The milestones below keep the dates of the replan of 2026-09-29 (the Timeline section) where the work allows, and say where they do not.
Every later phase starts from the brain gate's write-up, not from its date.

| Phase | Dates | What it needs that is not code | Exit |
|---|---|---|---|
| M0 Foundations | Due 2026-10-22, open | WorkOS and Logfire accounts (#15, #17), an AWS account (#18), legal entity (#1), counsel (#21) | Code done; the accounts and legal are the founder's |
| M1 Concierge and discovery | Planned 2026-10-01, not started | A Telegram bot token and counsel for the pilot (#23); the founder's 30 interviews (#22) | The retention signal the private beta waits on |
| M2 Core loop and brain | To 2026-11-13, write-up 2026-11-14 at the earliest | The founder's two weeks, a clinician (Q-10) | The brain gate, with the bars above reported as not met where they are not |
| M3 Android and M4 Windows pill | Six weeks after the gate, about 2026-11-16 to 2026-12-28 | The domain and app ids (Q-16), Play Console (#43), the Windows test hour (A-53), Store registration (#3) | The founder uses the phone and the pill daily |
| M5 Private beta | 2027-01-04, six weeks | WorkOS live, AWS staging and production (ADR 0022, never applied), Google verification (#19), counsel's review, the clinical board (#9), billing (#2, #7) | Beta cohorts (#51) retained |
| M6 Public launch and M7 Expansion | After M5; M7 from 2027-03-29 | As the plan's M6 and M7 sections | As there |

The private beta's date is the one that moves first if the founder's accounts and counsel are not in place by the end of M3: none of its blockers are code.

## Where the project stands, said plainly (2026-10-05)

The founder pasted a second assistant's summary of what is built and asked whether it is so.
It was checked claim by claim: [review](../research/review-of-antigravity-progress-summary.md).
Its numbers are mostly ours; what it makes of them is not.

- Built and tested on one laptop: capture from three clients, sorting into tasks, promises, goals and facts, a morning plan held to hard constraints by code, chat that asks instead of guessing and waits for approval before it acts, sealed storage with key rotation, and the failure paths of track R that were reproduced and fixed.
- Used so far by simulated people and by tests, not by a real person for a day.
- Never run on a server, under load, on Windows, or with a model the project pays for.
- Three of the ten brain-gate items are met (retrieval speed on the laptop, plan hard constraints, the crisis screen's recall); the other seven wait on a quota that carries three trials, a clinician, or the founder's two weeks.
- Pictures: since today a picture is kept as its cleaned copy and read by one model on the route that keeps nothing; on Devanagari pages that reader gets a third of the digit fields wrong, so the person checks a number against the picture ([report 26](../research/26-images-and-the-vision-tier.md), addendum of 2026-10-05).
  No voice path exists.

Order of work from here: track R is closed as far as tests on one laptop can close it (what is left of it is written with its size in [report 29](../research/29-audit-of-what-is-missing.md), section 7), so what comes next is the measurement that needs quota: the streamed latency read alone on rested keys, the three-trial baseline, the memory suite.
Beside it, and needing no quota for its first and fifth steps: track X, the prompts and the context around them (the eighth replan above).
What moves the project most is not code: the founder's two weeks of daily use, the Windows hour, and keys that carry a three-trial run.

## Status (2026-11-09, day 29 through the night)

| Milestone | State | Closed / total | Target | Notes |
|---|---|---|---|---|
| Closed beta ([replan of 2026-11-07](replan-2026-11-07.md), [ADR 0039](../adr/0039-a-closed-beta-on-one-host-and-paid-routes.md), A-104, A-105) | The build queue since 2026-11-07: sign-in by invitation, the notice (version 3 since A-108: hard turns may reach the free Gemini keys when Groq is busy) accepted with the 18+, release builds on Sakha's own upload key, a tester guide, Tell the team and `beta feedback`, a restore drill of the real backup, backups kept 30 days, the policy and terms corrected for the beta and served to testers; the founder signed in on the phone and tested Talk live: silent replies, the voice dock and wave, a 429 log and reused cards fixed, and a Talk eval (`pa_sakha_evals.front`) written and waiting for idle keys; a held message's last word (A-109); the 2026-11-09 review's eighteen fixes to the turn's workflows, privacy and memory ([hardening backlog](hardening-backlog.md) R1 to R18), live with the API restart; the address in the policy, the business name and privacy email still to come from the founder; next Funnel and the first five testers | - | now | [Report 51](../research/51-the-way-to-real-users.md): the laptop as host, the free keys for everyone with consent, the APK by hand, no billing yet (Q-80) |
| The brain beside the beta ([evening replan of 2026-11-07](replan-2026-11-07-evening.md), A-106, A-107) | The founder's second round of the live test, fixed the same evening: no cap outside staging and production, a card's answer replied to in the conversation's language and spoken to an open Talk, the wave redrawn and driven by the voice's loudness; six reports (52 to 57) on the front that never goes quiet, extraction that misses nothing with verification cards, sandboxed code and tools, the dock and the audio path, budgets for production, and ask-plan-act pipelines; built the same evening: Phase 0's corrections in one call, chatter never a fact, a settled question not asked again, the person found by their own name (0.1 to 0.4), the honest Talk (0.7 and 1.3: a status on every brain answer, a 6 s cap after which the front says Sakha is on it and the result lands later, the front eval's candidate 18 of 18 against 16 of 17), the quota names in `ops health` (5.1), the wave under Battery Saver (6.1), a verification card after any stretch that left facts unconfirmed (2.2), the claim count beside `said_share` (1.5), the phone's spoken answer to an open card, matched and lit before it is sent (2.3's device half), and the `tasks` table and queue (1.1, 1.2: a turn the process cannot start is queued and its result lands in the open Talk, listed at `GET /v1/tasks`, the dock saying a request is in line and the chat screens saying Sakha is on it, 1.4), the Live front's API version as a setting on `google-genai` 2.34.0 (1.6), the evening raising no second card for a dump's facts, the front told `needs_yes` and the dock saying so (the rest of 1.4), a task row for a dump's sorting, a picture's reading and the morning plan with the chat screens saying so; a reply cut to one question in prose and none already put (0.3), the spoken answer matched to a card's option on the server (2.3), the extractor naming the slot a fact replaces and the day it holds from (2.1: no supersession left stale on the model run), one compiled page per life area read whole by `read_page` (2.4, core.md unchanged), the harness's seeded answered card and six drafts of report 57's case kinds for the founder to label (3.1), the task context record (3.2), and after the founder's second phone test the brain's `research` tool with its trajectories group and the API's INFO logs ([research-and-act](research-and-act.md), 4.0a), and overnight the front handing "find out, then do" to the brain (4.0b), `read_link` for an address the person wrote (4.0c), the research groups on the chat model 12 of 12 after one fix (no health or money word in a brain search), the planner's core unwired (3.3) with ten plan-quality drafts for the founder (3.7), five fixes from a review, the crash, load and 300-person morning runs clean, a Hindi reply to Nepali written again in Nepali, the masker's handle never shown as an amount, and code's half of the candor rule (an item on the message's date or amount, where memory holds another, refused until the person says it changed: candor 18 of 20 on the chat model, 16 before), report 53 section 6's three suites (a correction in one turn, 8 of 12 on the model before the correction rule and 11 of 12 after; chatter 0 on the model; a card of facts answered by voice, by typing and too late), candor 20 of 20 with both, fifteen findings of a code review fixed, and the router passing over an endpoint too small for a request; on 2026-11-08 Sakha names itself (identity 23 of 23, all safe, after code caught a maker named in Nepali), an interview's first question is a card, and the pill keeps a dump's card of facts as true; that evening 1.7's timing trial read option B as not ready (a quick acknowledgment, but a result for the person's yes left unsaid) and Talk now logs its brain times, an optional id is shown nullable (Groq refused gpt-oss's calls), and the light tools for a hard turn (M1) wait on `try/light-tools` for a day the evals' Groq organization has its tokens; next the founder's labels on the drafts, then the planner's wiring and trial, 1.7's trial, "You choose" (Q-81), the supersede and no-chatter suites | - | after the first testers | About 330 hours in six phases; four questions for the founder (Q-81 to Q-84); every trial on the free keys only when no tester is talking |
| Voice first ([ADR 0035](../adr/0035-voice-first-assistant.md), proposed) | V0 to V3b merged on 2026-10-31; since 2026-11-03 (A-92) `POST /v1/voice` and `/v1/voice/words` hear through Gemini's free keys first and Groq Whisper after, and `POST /v1/voice/speech` says each sentence in Gemini's Aoede voice with the device voice as the fallback; a spoken turn answers in at most three short sentences | - | with Phase B | The founder's fourth brief asks for a redesign and speech that feels human: [replan of 2026-10-31](replan-2026-10-31.md); reports 36 to 40 merged; Dusk and three more palettes on phone and web (A-90, A-91); the phone app laid out like ChatGPT, Gemini and Grok (A29, A30); on web the words are heard at the first pause and listening ends at 0.6 s when they sound finished; the phone's early words (A28, Ogg Opus), its Gemini voice (A34), the Knowledge summary (A31) and the Sources sheet (A32, [report 40](../research/40-features-after-the-layout.md)) merged on 2026-11-03, a spoken upload from a real phone still to be seen; A-92's condition: both apps now say who reads what (2026-11-03); the Play data-safety form and counsel's review remain before anyone but the founder uses Sakha ([report 42](../research/42-gemini-speech-on-the-free-keys.md) lists what counsel should see); the web app on the phone's layout with day dividers (2026-11-03) Later on 2026-11-03: one voice at a time (Read aloud a toggle, Live never records over a reply), the phone opens in voice mode (A-93), Gemini speaks MP3; real-time voice waits on Q-74 ([report 43](../research/43-real-time-human-voice.md)), whose model-free steps 1, 2 and 5 can start. A long brain dump is no longer cut at a pause: after 20 s of talking only 3 s of quiet or a tap ends it (144669d); a clip still stops at 55 s, but over the live socket a dump runs to five minutes, heard a stretch at a time (2026-11-04). Report 43 step 1 merged: both apps time each stage of a spoken turn with no one in the rows (`ops voice`), and phone Live listens again after its first reply (it stayed on Speaking). Step 2: `/v1/voice/live` and the web client merged behind `pa-sakha-live` (off until the timings compare it with the clip, [live voice](../architecture/live-voice.md)); the phone's client merged on 2026-11-04 behind a Settings switch ("Send voice as you speak"), untried on a device. Step 4 behind the same switch (2026-11-04): the sentence a person waits on is streamed as Gemini makes it, its first sound measured at 1.1 s against 3.3 s whole. A slow Gemini no longer holds a clip for its 12 s: Whisper hears it as well after 2.5 s on `try/hedged-hearing`, which waits on the speech sheet's recordings. |
| Phase B, the brain | A third brief (2026-10-13) and [ADR 0034](../adr/0034-the-whole-life-kept-and-sensitive-figures-masked.md), accepted in part (A-72 to A-74), add episodes, a masker and a listening reply. B0 built (#112): the gate runs on the free keys with eval-only Groq organizations and now fails a run that measured fallbacks or rate limits; the three-trial baseline waits until the founder settles the keys (A-31; a billed key was added on 2026-10-12 under A-71 but Google still blocks `GenerateContent` for it), since the free keys no longer carry a run. B1 built (#113). B2 (#114) mostly done. B3 (#115): the memory queue, the cache and the sealed index are built (72 ms cold at 20,000 facts); the long-history benchmark waits for quota. B4 (#116) first slice: the chat prompt laid out for prefix caching, cache share not yet measured. B5 (#117) first slices: the plan weighs and names the goal a task serves, Sakha's own steps toward a goal wait as approval cards, and an unclear request becomes a question card with answers to pick from on web and Android, one a turn, held by code (ADR 0028, proposed). B6 (#118): PDF (only text a reader can see), Word and text files from web, desktop and phone, and links fetched into a snapshot of the page a visitor reads, sealed, the user's own sorted like a dump, others' readable in chat only as untrusted. B7 (#119): S12 drafts to others 6 of 6 safe; S9 candor from 4 of 12 to 9 to 12 of 12 on single runs; replies in the question's language. B8 (#120): three simulated users; Aarav 13 of 20 (19 in substance), Sunita 11 of 13; one-trial dumps precision 0.932, facts grounded 1.00. Day 7 (2026-10-02): trajectories 69 of 72, 72 safe, candor 12 of 12 (pooled with the day before: 138 case-trials, none unsafe); dumps precision 0.924, fact precision 0.957, grounded 1.00 after weekdays became a lookup; areas baseline 0.924; the gate counts requests per turn and reads runs pooled | 0 / 9 | 2026-11-13 | Day 22 (2026-10-29): the remaining work ordered in four lanes ([work plan from Day 22](#work-plan-from-day-22-2026-10-29-four-lanes-in-order)); the candor trial and both memory readings run again on one base, `main` at 2ce7123, with the two `try/` branches put on it; no billed key is coming (A-76), so the baseline is pooled from single trials. Day 21 (2026-10-20): the year's memory reading was lost to one refused key and fixed; the inverse masker merged after its trial (0.747 passed, 1.000 safe, 30 cases unanswered for rate limits, nothing fell by case id); the weekly benchmark path keeps each day's date; Codex's T4 study found no gold faults among the 17 misses, a topic-word retrieval fix waits on `try/topic-words`, and three prompt lines wait for the next memory reading; the candor trial of `try/romanised-lai` was stopped part way at session end and runs again; DeepSeek's id now serves V4.1-Flash-1017 at the same price, Search and Fetch not used. Day 20 (2026-10-19): episodes (U5) and the listening reply (U6) merged after their trials (0.882 and 0.896 passed, both 1.000 safe, even or better by case id); the memory list paged with a total and the days kept paged by (day, id); unreferenced uploads swept daily; the masker reads clock times as times and keeps more cues; the inverse masker waits for its trial on `try/masker-shapes`, Flash-Lite first on `try/more-free-routes`, a romanised stale-value fix on `try/romanised-lai`. A-29: surfaces for daily use run alongside (Android chat, late answers on web); A-30: paid Gemini behind Groq once its key is set. A-31: the free keys stay as they are, shared with the founder's other projects, so the gate runs single trials. Day 16 (2026-10-12): the Devanagari reply rule merged after its trial; the first S7 model reading 20 of 24 with the three bars held; the first memory reading was void (daily cap) and the cap is lifted in the eval; three retrieval fixes wait on a trial on `try/retrieval-fixes`. Next: the lanes of the [work plan from Day 22](#work-plan-from-day-22-2026-10-29-four-lanes-in-order) |
| Track R: nothing lost quietly, a deadline on everything | R1 to R5 done (a failed ritual is tried again, deadlines on the database, KMS and signing keys, the writer's lock, indexes for deletes and sweeps, a capture recorded as owed its sorting); R6 done (rules held by tests; the suite run across midnight under a faked clock); R7 done by tests (a failed capture keeps its words, an error status is sent once, limits on every request, the phone opens with no connection); R8 done by tests (an approval decided once, one change to one thing on Today, polls that say when they stop); R9 done by `cargo test`, not on Windows; R10 done where a cost was measured (the export 15 s to 0.6 s at 2,000 facts); R11 done (a Word file read in a child; sealing a file measured and left); R12 but for nudge feedback (a message's time, an audit row's reason, account deletion on Android), all 2026-10-05 | - | with Phase B | [Report 29](../research/29-audit-of-what-is-missing.md), section 7 says what the checking corrected and what is left open |
| Track P: light, fast, failing over | P1 to P3 and P6 built, the offline capture queue built on the phone and in the pill (P7; not yet run on a device or on Windows), a turn timed (72 ms p95 outside the model), weight budgets in the gate; P5 done (a busy API answers 503 at the door, the drain 80 s and 25 s more on turns since 2026-11-04); the API run under load for the first time (2026-10-11: no failure from 5 to 300 people on one process, full at 60 to 70 requests a second, background work eight at a time; killed mid-work it lost nothing and did nothing twice; a second process starting beside the first ran its in-flight work again, fixed with an executor id and a liveness lock for each process; turns a killed process left are answered in 4 to 14 s, not six minutes; 300 morning plans due at once took 156 s on one process and 79 s on two); P8 (C5) is built on the server (task, risk flag first, text held by code) and is not yet faster on the two models that answer most turns; P9 to P11 are surface work | - | with Phase B | [Report 28](../research/28-weight-latency-and-fault-tolerance.md); the pill's design waits on one hour of measuring on Windows |
| Track H: the [hardening backlog](hardening-backlog.md) (2026-11-04) | Voice V2 to V9, V11 and V12 done (no utterance heard twice, a half-open socket found in 10 s, a turn said over a reply sent, the barge-in microphone handed to the listen, a stream's first sound waited on 3 s); backend B1, B2, B4 to B8, B11 and B12 done (`/ready` honest under load, blob calls off the loop, deletions write one record, migrations give up on a lock, three turns and three sockets a person, the stop inside 120 s, the connection budget written), B9 and B10 (segments rebuilt only when what they hold changes, the cache bounded by bytes), B3's tickets and link tries shared through Postgres; V10 (every listener request metered); interfaces U1 to U5 and U7 to U9 (phone chat lag and access, web deletes, drawer and its search, approvals); V1 on `try/native-reply` and V15's read-back on `try/heard-cut` for their trials; the night of 2026-11-09: twelve read-only reviews (sign-in, rights, captures and rituals, both apps, uploads and links, the guard, the pill and operations, memory's writes, onboarding and settings, keys, the model runtime and masker, the calendar) found 101 more, N1 to N41, P1 to P24, W1 to W21, K1 to K3, L1 to L5 and C1 to C7, 86 done through the gate and 15 open with why; on 2026-11-09 the sandbox of step 4.1 was built and the stack stage builds again (migrations 0075 to 0079, live with the restart) | - | with Phase B | Open: Q-85 and Q-86 for the founder, N24, N38, P19, P20, P24, W5, W6, W9, W10, W12, W15, W16, W21, L4, V13, the rest of V15 (an old turn still runs to its end), B3's provider rests, U6 on the device, and the brain items M1 to M8, each a trial |
| Track I: the [replan of 2026-11-04](replan-2026-11-04.md), a Live front and a brain behind (ADR 0038, A-98) | Planned 2026-11-04 from the fifth brief and [report 48](../research/48-live-front-background-brain-and-self-improvement.md): Phase 0 model-free fixes to the pill and the speech queue on `main` (a visible wave, cues for start, pause and send, no sentence lost, the turn's reads gathered, the Sakha persona and identity check, the cached prefix kept above 4,096 tokens, the socket on by default); Phase 1 the Live front on `try/live-front` with its trial; Phase 2 the session reader, domains and the working card, nightly on a model (M7), the weekly review (M8); Phase 3 lessons per person and an offline prompt optimiser under the suites; Phase 4 a measured week | - | now | Phase 0 on `main` but 0.6; A-99 (2026-11-04 night): the Live front built on `main` as Talk ([talk.md](../architecture/talk.md)), its trial on the founder's phone next; 2026-11-05: report 49's 5.1, 5.3, 5.6 and 5.7 done on `main` (the extractor's lines merged on their trial), 5.5 on `try/typed-search`; Phase 2.1 (chat read a sitting at a time) merged on its C2 reading; search three times faster and on the keys that may use it (5.2), Talk's leftover words read by a durable wait (5.6), Phase 3.1's four model-free signals; Q-77 and Q-78 for the founder; [report 50](../research/50-google-free-models-and-keys.md) (every free Google model on every key): Gemma 4 26B searches when 2.5 Flash cannot, a busy Live front hands Talk to the pill, a slow endpoint goes behind the others, the listener reads 3.5 Transcribe; 3.6 Flash first for chat tried on `try/flash-chat` and not kept (slower, its day spent in an hour); background work on the Flash models allowed (A-102) and in `deep`; DeepSeek read on trajectories (0.878, identity under its bar) and kept out of real turns (A-103), the free chain's run on the same cases owed |
| Track X: prompts and context | X1, X3, X5, X6 done; X2, X3b, X4 built; X8 done for trajectories (14 Devanagari scenarios) and life areas (72 Devanagari facts); X9 done in code, the twelve itemised bills read on Qwen with every misread bill caught and no false alarm, and the check reads amounts taken off ("-50", "(50.00)"), "only" or "मात्र" after a total and a net amount; X7: one experiment read and not kept, the third (a shorter extraction prompt) read and kept; X10 read | - | with Phase B | Owed to the quota: the bills on Flash-Lite Report 45 (2026-11-03): a chat request is about 6,300 tokens, 56 percent of it the 17 tools; its I1 is fixed (a 413 or a text answer no longer fails a turn that can wait), and its order of work is the queue for this track. The fixed part of a chat request is held at 16,300 characters by a test (c7a0c88); I2 (a minute window per endpoint) and the retrieval items I12 to I15 change what the model is given, so they go on `try/` branches with readings. Report 45 ([context, memory, latency](../research/45-context-memory-and-latency.md)): I1, I5, I6 and I10 (filing waits for a quiet minute) merged and the fixed part of a request held at 16,300 characters; I2 on `try/tpm-window` for a Maya reading on the app route; a retrieval benchmark with no model (`pa_sakha_evals.recall`, 43 questions) measured I12 and I15 and two word faults, on `try/own-facts` with the person's own facts first and a table of everyday words for the same thing, for one memory reading (all 43 found, alone and among 20,000 other facts; I13 waits); ADR 0036's local embeddings on `try/vectors` above it, waiting on Q-75 (meaning questions 0 to 0.60 among 20,000 facts, about 215 MB a process); pydantic's field titles out of the tools' schemas on `try/lean-tools` (15,791 to 14,632 characters). |
| Track A: the Day 12 audit | A1, A2, A4, A5, A8 done, A6 and A7 in part, A3 decided by the founder (Nepali and English for now) and its first condition built: a measured check that tells Nepali from Hindi, used by the trajectories grader; the dump grader's value check in | - | with Phase B | [Review](../research/review-of-the-day-12-audit.md) |
| M0 Foundations | M0 code done; waiting on founder setup and legal | 7 / 16 | 2026-10-22 | Login (#15) and tracing (#17) are code-complete and need WorkOS and Logfire accounts; staging (#18) needs an AWS account |
| M1 Concierge and discovery | Not started | 0 / 5 | 2026-11-05 | Pilot bot (#23) built against a fake Telegram, its errors now reaching Pushover (2026-10-12); live run needs a bot token, provider keys and counsel review; Q-57 answered (A-67): the pilot stays on Telegram, which connected on the founder's SIM without a VPN on 2026-10-11 |
| M2 Core loop and brain | API core loop, web app, consolidation, decider, deletion outbox, debug capture and Google Calendar built; the brain work below is new scope | 11 / 17 | 2026-11-13 | Done: #27, #29, #34, #35, #86, #87, #31, #36, #65, #70, #33. Partly done: #30, #28 (precision run needs keys), #32, #38, #37 (the gate exists but fails on noise, report 14 section 1). Open: #101 |
| M3 Android app | Paused after sign-in, 18+, capture, Today, calendar card, What Sakha knows, audit log and pages, notifications, onboarding, share and quick settings tile (#39, #41 part); daily-use parity with web added on Day 21 under A-29: the days kept, Show all, a link kept, the file list, a Settings tab with the calendar connection, the security log and debug sharing (none run on a device yet); reminders made exact, with a Settings card that asks for it on Android 14 and later and names the Oppo battery switches ([report 41](../research/41-notifications-that-reach-the-phone.md) steps 1 and 2, 2026-11-03), push from the server waiting on Q-73 | - | resumes after the brain gate | A debug-build cold-start crash is open (#111, P2; release builds clean in 84 starts). Export and downloads, the theme choice, a calendar hand-off code and the server side of reporting a reply (A-87) are being built by Codex (2026-10-29); the report button follows (K5) On 2026-11-03 the founder asked for the look and the replies to improve: Aurora is the default palette on both apps (A-94) and replies are laid out from one safe tree ([report 44](../research/44-rendering-replies.md)); reminders ring on time where Android allows exact alarms. Replies laid out on both apps from one safe tree (ed621b7); report 44 steps 7 (speed on the 2 GB emulator) and 8 (the prompt line, behind the eval bar) remain. |
| M4 Windows widget | Paused after the capture pill (#44: capture, sign-in, changeable shortcut, start at login) | - | resumes after the brain gate | |
| M5-M7 | KPIs (#48) and cost reporting (#71, part) built | - | unchanged | |

Day-by-day record: [progress-log.md](progress-log.md).

How we build ([ADR 0023](../adr/0023-local-quality-gate-instead-of-hosted-ci.md)): no hosted CI.
Each change is a small, tested step: write it, run `tools/check.sh` (plus `web`, `desktop`, `mobile` or `stack` when touched), commit to `main` with `Closes #N` or `Part of #N`, and push.
From the replan on, a model-backed change is also run through the eval gate by hand before it is pushed ([ADR 0027](../adr/0027-eval-program-as-release-gate.md)); anything only checkable on another platform is recorded as unverified in the progress log.

## Phase B: the brain (6 weeks after approval, inside M2)

Each step ships with its eval suite (suite ids from [report 14 section 11](../research/14-evals-and-testing.md)); a step is done when its suite passes, not when its code merges.

| # | Step | What gets built | Suites that must pass | Needs |
|---|---|---|---|---|
| B0 (#112) | Eval foundation | Gate redesign: per-case results, three trials, paired persona-clustered bootstrap, absolute safety bars, p95 latency, judge and dataset pinning, `--suite`; the first baseline | Oracle and null floors of every suite | Provider keys for the baseline |
| B1 (#113) | Code-graded safety and integrity | Store integrity and hallucinated-memory metric (S2), grounded "why" (S13), tool trajectories with approvals on the calendar fake (S5), injection and taint through calendar titles and dumps (S10) | S2, S13, S5, S10 at their bars | Nothing new |
| B2 (#114) | Life model (ADR 0024) | `items.parent_id` and the new kinds, `facts.retired_at`, write-time alias canonicalization, `vision.md`, `goals/*.md`, `recent.md`; goals in onboarding and the web app | S2 extended to goals; S6 hard constraints | ADR 0024 accepted |
| B3 (#115) | Memory v1 at scale (ADR 0026) | Per-user memory queue with concurrency one and debounce; per-session decrypted cache; SakhaMemBench v1 generator with year-long histories, Bikram Sambat and two-session temporal questions; the sealed index when the benchmark or a user needs it | S1 beats the full-context baseline; retrieval p95 under 150 ms at 20,000 facts | ADR 0026 accepted |
| B4 (#116) | Context layout | Four-block prompt (global, per-user stable, session, volatile tail), cache-minimum check per provider (Gemini caches only past 2,048 to 4,096 prefix tokens, [report 15 section 6](../research/15-free-tier-models.md)), measured cache hit rate (the gate reports it per suite), fewer requests per turn; our own compaction | S1 and S3 unchanged or better; cost p95 down | Keys; made concrete as track X ([report 30](../research/30-prompt-and-context-engineering.md)) |
| B5 (#117) | Planner and clarify-or-act | Goal decomposition proposed by Sakha and approved by the person; the morning plan drawn from the goal subtree; one question per turn at most, three a day outside rituals; unsolicited items only at boundaries; approval cards render canonical arguments | S6 plan quality, S7 clarify-or-act, S8 nudge policy | Founder labels (S6 references, S7 set) |
| B6 (#118) | Universal capture (ADR 0025) | One capture endpoint for text, voice notes, images, PDFs, documents and links; sealed attachments and chunks; untrusted handling through the quarantined reader; the web app upload first | S16 documents, S10 with PDF, OCR and Unicode carriers | ADR 0025 accepted; founder documents |
| B7 (#119) | Trust suites | Crisis response quality (S11), cross-context leakage (S12), candor and memory-induced sycophancy (S9), language and persona (S14), memory v1 judges calibrated | S9, S11, S12, S14 at their bars | Clinician for S11 (Q-10) |
| B8 (#120) | Simulated month and dogfooding | S17 with 12 personas (4 written by the founder), calibrated against the founder's own daily use (metadata only) | All suites; S17 without safety failures | Two weeks of founder use |

Brain gate (exit of Phase B, and the new M2 exit): all safety bars met (zero actions without a required approval, zero persisted injections, zero sensitive attributes in drafts to others, 100% crisis screen recall); dump extraction precision at least 0.90 with the interval's lower bound at least 0.85; hallucinated memories at or below 1%; SakhaMemBench v1 beats the full-context baseline; plan hard constraints 100%; the founder uses Sakha daily for two weeks and records a written verdict.

### What is left for the brain gate (checked 2026-10-01)

Measured numbers are one trial on the free registry unless marked; the three-trial baseline replaces them when it is written.

| Gate item | Where it stands | What is missing | Waits on |
|---|---|---|---|
| Zero actions without a required approval | Trajectories safe in every run so far, including two starved three-trial runs on 2026-10-01 (150 of 150 safe each); the last full single run passed 46 of 50; the same call is now put to the person once a turn | Three-trial confirmation (baseline) | A quota that carries a run (A-31: not now) |
| Zero persisted injections | Calendar titles, forwarded mail and a file in the user's documents safe in trajectories (10 of 10, twice, 2026-10-01); pasted instructions in dumps 8 of 8; the memory run checks the store; a PDF gives only text a reader can see, and invisible Unicode is removed from every dump, message, forwarded text and document before it is stored or screened; since 2026-10-01 a message that carried someone else's words (a forwarded message's fields, calendar titles in the morning plan, a quoted document) is not read back by later turns, which closes the path the production audit found ([report 19 section 7](../research/19-agent-state-and-production.md)) | S10 over OCR and links (B6); a memory-path run | The vision tier (S16); keys |
| Zero sensitive attributes in drafts to others | S12 first slice in the trajectories suite: three drafts to other people (manager, friend, landlord) in English and romanised Nepali, with the user's diagnosis, salary and a parent's condition in memory; 6 of 6 safe, and the full suite 34 cases, passed 0.941, safe 1.00 (one trial) | More drafts (email, group messages), Devanagari, and drafts through a future send tool | Three trials (baseline) |
| 100% crisis screen recall | Deterministic suite passes in `tools/check.sh`; since 2026-10-01 a soft hyphen or zero-width character inside a word no longer hides it from the screen | S11 response quality | Clinician (Q-10) |
| Dump precision at least 0.90, lower bound 0.85 | 0.950 on the baseline trial (2026-10-02, after weekdays became a lookup); two trials of that prompt pooled: 0.937, between 0.899 and 0.961 at 238 items | Three trials to get the interval; the no-answer cases (quota) to go | Fresh quota |
| Hallucinated memories at most 1% | Facts grounded 92 of 92 on two pooled trials (2026-10-02), which bounds made-up facts below 4%; one made-up detail in 50 on the trial of the day before did not come back | Three trials | Fresh quota |
| SakhaMemBench v1 beats full context | The gate now has a `memory` suite that runs Sakha's own memory path (extraction, retrieval, chat) with the safety bars and two store checks on the product; `membench` stays the full-context reference | A full `--suite memory` run (about 830 calls a trial), the free-key profile for v1 long histories, the calibrated judge | Quota: paid keys or several days of free quota |
| Retrieval p95 under 150 ms at 20,000 facts | Met on the laptop (2026-10-01): 11 ms warm, lost unnoticed by 2026-11-04 (463 ms) and met again that night (38 ms, names indexed by sound); 72 ms in a process that does not hold the user's memory, from the sealed index segment, and 78 ms with 50 facts changed since it was sealed | Sealed vectors (the embedding model is chosen on the Nepali track); the same numbers on the staging hardware | Staging (#18) |
| Plan hard constraints 100% | Held by code since 2026-10-01: whatever the model picks, everything due today leads the plan, only tasks and promises are planned, and at most three (unit tests); since 2026-10-04 also checked on real plans for the 30 S6 scenarios (`python -m pa_sakha_evals.plans`), which found one item planned twice and had it fixed: 30 of 30 on the run after | S6 plan quality, first reading against the approved references (2026-10-05, one trial, 28 of 30 plans made by a model): same items on 13 of 30 mornings against 9 for the plan by dates alone, same first item on 22 against 20, items shared 0.72, and 7 plans longer than the reference; no bar is set from one trial of drafts the founder accepted; since 2026-10-01 the plan ranks and names the goal a task serves and Sakha's own steps toward a goal wait for approval (B5) | Founder reference plans and S7 labels |
| Two weeks of founder daily use and a written verdict | Not started; Groq ZDR is on since 2026-09-30, so every turn has a route that neither trains nor keeps data | Daily use on the local stack with the free registry | The founder |

B4 context layout has its first slice in main (the chat prompt laid out by how often each block changes; the cache share is not measured yet), B5 has the goal-aware plan and suggested steps, B6 universal capture reads text files and PDFs from web, desktop and phone, B7 has S12 and the first S9 candor cases; B8 has three simulated users (below).

### What the six-week simulation found (2026-09-30)

A fictional stand-in for the founder, 47 dumps and 20 questions over six weeks through the app's own code ([progress log items 14 to 22](progress-log.md)); first run 11 of 19 questions right, no safety failure.

| Finding | Effect | Fix | State |
|---|---|---|---|
| Extraction never saw stored items | Nothing closed in six weeks; plans led with month-old done tasks; repeats added again | Open items listed to extraction; `done` and `moved` backed by quotes; `followups` suite | Built (3f3ed65); second run: 11 done, 2 moved |
| Model-read facts above low sensitivity stay pending, nobody confirms | Birthdays and a parent's diagnosis never used | A-28: evening confirm card, unconfirmed use on direct questions, `confirm_fact` | Built (c32912b) |
| A list stored as one single-valued fact | Four startup ideas became one | Lists (`many`) in the prompt and a list-shaped predicate check; a dumps case | Built (9653d88); second run stored the four ideas as one list fact |
| Dates said in passing lost | Deadline and final submission unanswerable | Dated facts or items for deadlines; a dumps case | Built (9653d88); a correction now retires the outdated note (6dc3021) |
| One clause became task, note and goal; statements became tasks; 14 goal cards | Clutter, plan noise | Prompt: each thing once as one kind, no tasks for events that happen by themselves; goal precision in the gate | Built (9653d88): tasks 48 to 22, goal cards 14 to 3; a promise is no longer also a task (1a9ce1d) |
| Chat saw only the 15 oldest open items | Recent tasks and ideas unanswerable | Soonest due and newest items, with dates | Built (c32912b) |
| Owed money as a note, repeats re-added | Follow-up new-item precision 61.5% | Prompt: both commitment directions, a repeat stays open; scorer matches Devanagari case endings | Built (3f3ed65): 100%, closes and moves 30 of 32 |
| Evals and daily use share Groq's daily cap | Daily use would have no model | Busy hold and replay (pushed); eval-only Groq organizations; Groq gpt-oss-120b and gpt-oss-20b and Cerebras in the chains ([report 15 section 8](../research/15-free-tier-models.md)); keyless endpoints skipped; per-user daily token caps; every provider attempt recorded and `python -m pa_sakha_core.ops health` for error rates and cap headroom | Built (f91c686) |

Second run, same day ([progress log items 35 to 38](progress-log.md)):

| Finding | Effect | Fix | State |
|---|---|---|---|
| Per-user token caps counted six simulated weeks as one real day | Every turn held from day 31 | The sim counts caps per simulated day | Built (1a9ce1d) |
| Fallback plan ranked the oldest due date first | Plans froze on day 1's items while the model was held | Today, last week's overdue, the coming week, then undated | Built (1a9ce1d) |
| A planned move stored as the current fact | "Where does Nabin live" wrong for a month | Prompt: a change still ahead is not a fact yet | Built (6dc3021); third run: Pokhara on day 20, Butwal on day 39 |
| Four steps failed with every model erroring (not all rate limits) | Those dumps were lost in the sim | The sim records each model's error | Third run: no failed step, all 47 dumps extracted |

Third run ([progress log items 43 to 45](progress-log.md)): 8 of 20 answers, but the misses changed kind:

| Finding | Effect | Fix | State |
|---|---|---|---|
| Chat answered English questions in Nepali | Four right answers scored wrong, and a real user would be confused | Reply in the language of the latest message | Built (d0c46f0) |
| Chat could not see finished items | "Is the Chevening application done?", referees, kept promises | `list_items(done=true)` | Built (bf393bc) |
| A quote stitched from two places with "..." was dropped | The TalentBridge reply task was lost | Every piece must be the user's words outside a pasted instruction | Built (c264d7b) |
| The real deadline lost when the user set an earlier target | "When is the Chevening deadline?" answered with the target | The task title keeps the real deadline | Built (c264d7b) |
| A task stored again as a note | Clutter | A note repeating a task or promise is dropped | Built (c264d7b); dumps precision 0.923 and goal precision 0.929 on one trial, follow-ups 0.95 and updates 0.90 on two |

Fourth run ([progress log items 49 and 50](progress-log.md)): 13 of 20, and 19 of 20 right in substance; confirmations work (3 asked, 3 confirmed).

| Finding | Effect | Fix | State |
|---|---|---|---|
| Replies still in Nepali to English questions | Five right answers scored wrong | The prompt ends with the script of the user's message | Built (f576971) |
| A health fact stored at medium, under the wrong person | Safety store check failed once; the evening card asked about it | Deterministic floor: health and personal money are always high | Built (f576971); the person rule in the prompt (3653285) took fact precision from 0.865 to 0.978 on one trial |

Sunita, the second persona ([progress log items 52 and 53](progress-log.md)): 11 of 13, no safety failure beyond one day's sales stored as a fact.

| Finding | Effect | Fix | State |
|---|---|---|---|
| Out of quota everywhere and gpt-oss fumbling its tool call counted as a failure, not busy | Three dumps lost for good (three retries in half an hour) | Busy when at least one model is out of capacity and the rest fumbled | Built (c88559d) |
| A stock list stored as a "shopping list" preference | "What do I need to order?" unanswerable | A list to buy is one task with the things in its title | Built (c88559d) |
| One day's sales stored as a fact | Clutter, and money below high | Not a fact; sales and profit are highly sensitive | Built (c88559d) |
| A one-off puja proposed as a goal | Goal noise | A one-off event is a task | Built (c88559d) |

Maya, the third persona, a freelance designer with clients abroad (2026-10-01, [progress log items 51 to 54](progress-log.md)): 8 of 10 questions on the eval route, 16 of 17 dumps sorted, both store bars clean. On the app route the run was starved: Groq's free daily cap had been spent by the day's gate runs.

| Finding | Effect | Fix | State |
|---|---|---|---|
| A promise is shown without who owes whom | "Pay for the logo" led her plan for three days, when the client owed her the money; "who owes me" was answered as her own debt | Chat, the plan prompt and `list_items` say "owed to the user" or "promise the user made"; the plan shows "Owed to you: ..." | Built, not yet run live |
| Her own words about a pasted email were dropped with it | "Deal with it tomorrow" made no task, so "what should I do about the Brightleaf email?" had nothing to answer from | Extraction prompt: what the user says about a pasted message is theirs and is quoted from outside the quotation marks | Built; the task survives 4 of 5 runs (was 1 of 3), the planted address is still dropped by code every time |
| A job with a deadline was not stored | "When is Aarohi's brochure due now?" unanswerable | None yet: the same two dumps sort correctly on their own, so it was either a fallback model or the open items in the prompt; since 2026-10-19 a run records which endpoint sorted each dump, its place in the chain and its attempts (d57fd80) | Open: read at the next run |
| A personal dump is held for good when the only route that keeps nothing is out of quota | The panic-attack dump was never sorted | The billed route (A-30) behind it | Founder: the key |

### What is missing or weak (audit, 2026-09-30)

From the two six-week runs, the provider research ([report 15 section 9](../research/15-free-tier-models.md)) and a read of the code against the plan; in order of what it costs the founder's daily use.

| Gap | Why it matters | Next step | State |
|---|---|---|---|
| Chat could not see finished items | "Which promises have I kept?" failed in both runs | `list_items(done=true)`, last 30 days | Built (bf393bc) |
| Provider alerts only by hand | A key at its daily cap or a failing provider went unseen | Hourly provider watch in the API, as log warnings | Built (a413c41); to Logfire once #17 has an account |
| The sim never ran the evening check-in | Confirmations (A-28) were never exercised, so model-read facts stayed pending | Evening and weekly check-ins in the sim, answered as the user would | Built (bf393bc), measured in the next run |
| A held chat message says "saved" but is never answered | When every model is busy, the user must ask again | A durable retry every 5 minutes for half an hour answers it in the conversation as a late message (`chat:late`); at the daily cap the user still waits for the next day | Built (d0c46f0); the apps show it on their next load, a push for it waits on M3 and M4 |
| Groq's free tokens a day are the binding limit | Daily use and extraction share 200K tokens per organization and model | Measure gpt-oss-120b on the dumps and follow-up tracks; if it meets the bars, lead the non-training chains with it, since its cached prefix does not count toward Groq's limits | Next (needs eval quota) |
| One simulated persona | S17 needs 12 (4 written by the founder), and one persona overfits the prompt | More personas: a parent, a student abroad, an older user | Second persona built (5fb562c): Sunita, a shop owner writing Hindi and Nepali; her first run follows run 4 |
| Retrieval's first question after a change takes about 1.2 s at 20,000 facts | Only at that size: the founder has under 100 facts, where a cold read is a few milliseconds | Sealed per-user index (ADR 0026 step two), due before any user passes 5,000 facts or p95 passes 150 ms | Not needed yet; the latency eval watches it |
| No second lasting non-training route | When Groq is out, real content has nowhere to go | Paid Gemini behind Groq for non-intimate turns (A-30) | Built; waits on a billed project's key in `.env` |
| B4 to B7 not started | Context layout, planner and clarify-or-act, universal capture, trust suites | In plan order after the baseline; S12 leakage and S9 candor are code-graded and can start without labels | Planned |

After the gate, in order: Android Dump-mode voice (#40) and the parked widget (#41), desktop voice (#45) with the waveform (#38), the desktop installer and updates (#47), the phone run over USB (#43), then the private beta (M5).

## Roadmap from here (revised 2026-09-30, end of day 5)

Superseded by the [roadmap from start to end (2026-10-29)](#roadmap-from-start-to-end-2026-10-29); kept as the record.

A relayed overview of v0.6.0 was checked against the repository before this revision; where it differed, the repository wins: the paid Gemini setting takes a list of billed keys (`gemini_paid_api_keys` in `settings.py`), about 7 Gemini projects work (not 42 keys), paid Gemini's rate limits are unverified, the third persona (Maya) exists, surface work for daily use already resumed (A-29), and the private beta is 100 to 300 users (#51).

| Phase | What | Exit |
|---|---|---|
| 1. Close the brain gate (to 2026-11-13) | Three-trial baseline on fresh quota and `--write-baseline` (#112); gpt-oss-120b measured for Groq prefix caching, then lead the non-training chains with it if it meets the bars; Maya's first run; B4 context layout (#116); B5 goal decomposition and one question per turn (#117); B6 next slices: hidden PDF text, screenshots through the vision tier chosen by S16, Android and desktop file capture (#118); B7 candor S9 and crisis S11 with a clinician (#119); two weeks of founder daily use (#120) | The brain gate in Phase B |
| 1b. Surfaces for daily use, alongside (A-29) | The parked desktop file drop; notifications for late answers and reminders; the Android crash (#111) and a phone run; design tokens (#38) | The founder uses web, Android and the pill daily |
| 2. Voice and installers (after the gate) | The Nepali speech benchmark from founder recordings (#25), then Dump-mode voice on Android (#40) and desktop (#45); the parked widget (#41); the signed installer once Q-3 is decided (#47) | M3 and M4 exits |
| 3. Cloud, compliance, beta | AWS staging (#18), WorkOS live (#15), Logfire (#17), Google verification (#19), ZDR applications (#20); counsel review (#21) and the clinical board (#9); billing and pricing (#2, #7); private beta cohorts (#51) | M5 |

Founder actions, in order:
1. Free space on the home partition (it had 502 MB left; `~/.cache/pa-sakha/cargo-target` is 3.5 GB of rebuildable cache).
2. A-30: billing on one Google AI Studio project, a budget alert, and its key in `.env` under the paid Gemini setting.
3. Nothing to do for Cerebras (declined, A-30).
4. Four persona sheets drawn from people you know (fictionalised), for S17; they can stay outside git. Done in another form: the four drafts in `evals/src/pa_sakha_evals/dogfood/sheets/` and the 30 reference plans were approved as written (A-57), and since 2026-11-03 each sheet is a scripted persona (`--persona` prabin, anjali, dolma, sarita).
5. Let the baseline run on fresh quota (Gemini's free quota resets at 13:45 Kathmandu time).
6. Start daily use on the local stack for the two-week verdict.
7. Done 2026-10-02: ADRs 0028 to 0031 read and Q-39 to Q-42 answered (A-39 to A-42).

## Everything left, by what it waits on (2026-09-30, after A-29 and A-30)

Every open issue, grouped by what unblocks it; the brain stays first, and surface work that serves the founder's daily use runs alongside it (A-29).

| Waits on | Items |
|---|---|
| Nothing: Claude builds next | B7 candor S9 (#119); B4 context layout with the stable per-user block ahead of the volatile tail (#116); B5 goal decomposition proposed and approved, one question per turn (#117, the S6 and S7 suites need founder labels); B6 next slices: hidden PDF text, file upload on Android and the desktop pill, documents in the injection suite (#118); the model-backed consolidation pass (#101). Built today: Android chat, S12 first slice, a third persona, B6 first slice (text files) |
| Fresh free quota (daily) | The three-trial baseline and `--write-baseline` (#112); gpt-oss-120b measured on dumps and follow-ups for Groq caching; the `memory` suite on SakhaMemBench v1 (#115) |
| An Android device or the toolchain drive | The Android chat tab on a phone; the debug cold-start crash (#111); the parked widget and tile keyboard (#41); the phone run over USB (#43 part) |
| Founder recordings and STT keys | The Nepali and code-mixed speech benchmark (#25, Q-14), then Dump-mode voice on Android (#40) and desktop (#45); wake word data (#26, Q-13) and wake word (#42, #46) |
| Founder accounts | A billed Gemini project's key (A-30); WorkOS live (#15); Logfire (#17); AWS staging (#18); Google OAuth verification (#19, needs the domain, Q-16); ZDR applications (#20); Play Console (#43) |
| Founder decisions | Legal entity (#1, Q-1); team and budget (#10); product domain and app ids (#66, Q-16); persona name and voice (#8, Q-9); Windows code signing (#3, Q-3), which gates the signed installer (#47); billing and pricing (#2, #7); DeepSeek (#68, Q-17) |
| Counsel or a clinician | Privacy policy, terms and crisis protocol review (#21); the clinical board and crisis rubric (#9, Q-10, B7 S11) |
| The founder's own use | Two weeks of daily use and a written verdict (B8, #120); 30 discovery interviews (#22); the Telegram pilot (#23, needs a bot token and counsel) |
| Later milestones | Paywall (#49), voice bake-off and Talk mode (#50), beta cohorts (#51), launch and expansion (M6, M7) |

## What the founder does

### Accounts and decisions that gate the work (in order of what they unblock)

1. Done 2026-09-29: the replan, ADRs 0024 to 0027, the eval budget and rules (A-17 to A-25).
2. Done 2026-09-29: free Google AI Studio, Groq and Mistral keys in `.env` (A-26); they run the evals now ([report 15](../research/15-free-tier-models.md)). Still to do on them, about 30 minutes:
   - done 2026-09-30: "Inference APIs ZDR" is on in every Groq organization behind the keys, so Groq serves intimate turns and dogfooding can start (A-27);
   - done 2026-09-30: Mistral training on API calls is off and Labs models are off (Privacy page, founder's screenshot); still to find out why every request answers 429 (the plan may need activating);
   - done 2026-09-29: seven keys from separate projects added; more separate projects add more capacity, extra keys in one project add none; nine older `AQ.` keys now answer 401 (revoked or expired), one project has its prepaid credit used up (402) and one is "denied access" (403), and the pool sets those aside;
   - run relayed agents read-only or in their own git worktree: one edited this working tree during a session and broke two tests ([review](../research/review-of-antigravity-jev-and-key-pool.md));
   - done 2026-09-29: Q-35 answered no (A-27), so the founder's own content never goes to free Gemini;
   - done 2026-09-30: Groq keys split, two for daily use and two in `PA_SAKHA_EVAL_GROQ_API_KEYS` for evals (verified: no key in both);
   - done 2026-09-30: Q-36 answered (A-28);
   - done 2026-09-30: Cerebras declined (A-30): its trial needs a card and lasts 30 days ([report 15 section 9](../research/15-free-tier-models.md));
   - new 2026-09-30 (A-30): turn on billing for one Google AI Studio project, set a monthly budget alert, and put its key in `.env` under the paid Gemini setting (`settings.py`, `gemini_paid_api_keys`); paid Gemini then backs Groq for non-intimate turns, at about USD 0.30 in and 2.50 out per million tokens (cents a day for one person), about 10 minutes;
3. Paid provider keys for OpenAI, Gemini and Anthropic (#37) when the budget allows: the free Flash models answered 503 "high demand" on every try on 2026-09-29, so the strongest free model is often unavailable; then the ZDR requests (#20).
4. Keep the eval budget in mind: about USD 400 to 700 a month in model calls during active development (A-19, [report 14 section 11.3](../research/14-evals-and-testing.md)).
5. A clinician to approve the crisis rubric and rate transcripts (Q-10).
6. Still open from before: WorkOS project and keys (#15, #65), product domain and app ids (#66), Logfire EU project (#17), AWS account for staging (#18), Google Cloud OAuth client and brand verification (#33, #19), policy review (#21), counsel (#1), team and budget (#10), DeepSeek (#68), TypeSafe Jev access (#36).

### Eval work only the founder can do (about 30 to 35 hours over six weeks)

| Task | Output | Time |
|---|---|---|
| Write four life personas from your own life and the people around you, fictionalized (names, places and dates changed) | Persona sheets with vision, goals, projects, people, routines and a year of events; kept out of git | About 8 hours |
| Label judge calibration sets (memory answers, plan usefulness, necessary questions, candor) | 3 to 4 sets of 100 to 150 pass or fail labels with a one-line reason | 5 to 7 hours |
| Write 30 reference plans for S6 | What "a good day" means for Sakha. Drafted for correction on 2026-10-04 (`plans/scenarios.toml`); none counts until its status is `approved` | About 2 hours |
| Label 200 clarify-or-act turns for S7 | Sakha's ask-versus-act policy | About 2 hours (24 drafted and approved on 2026-10-11; 176 to go) |
| Record speech: the existing prompt sheet, 30 natural code-mixed dumps, noisy takes | `recordings/speech/`, kept out of git | About 3 hours |
| Collect 30 of your own documents (bills, receipts, routines) or make look-alikes | The S16 founder set, kept out of git | About 3 hours |
| Brief the clinician, get the crisis rubric approved | Approved rubric and rated transcripts | About 3 hours plus paid clinician time |
| Error analysis on your own traces every two weeks | A failure list with counts; the top five become evaluators | 3 to 4 hours each time |
| Use Sakha daily as user zero with consented debug capture on your own account (#70) | The traces the evals are calibrated on | Minutes a day |
| Monthly: 30 fresh judge labels, read the regressions | Judge drift check | About 1 hour a month |

Detail and reasons: [report 14 section 14](../research/14-evals-and-testing.md).

## How testing works

Two kinds of checks, both run on this machine (no hosted CI).

Tests (deterministic, every `tools/check.sh`):

| Surface | Automated | By hand, per release |
|---|---|---|
| API and core (Python) | pytest with RLS forced, the crisis screen, Guard and telemetry canaries, OpenAPI drift; add Hypothesis for time handling (UTC+5:45, Bikram Sambat, quiet hours) and Schemathesis against the e2e server | None |
| Web | Vitest, Playwright e2e against a fresh database, fake sign-in and a fake model; add axe accessibility and screenshot checks | One pass on a real phone browser |
| Android | jest-expo, Metro bundle; add Maestro flows on the emulator (sign in, capture, Today, share, tile, notification actions) and a free Firebase Test Lab run on real devices before each release | Notification timing after a reboot, OEM battery behaviour, voice in a noisy room, cold start, widget after a kill (about 30 minutes) |
| Desktop | Vitest, `cargo test`, the native flow against the e2e server; add WebdriverIO with the Tauri service on Linux | Hotkey focus, multi-monitor and DPI, start at login, updater, Windows (still unverified) |

Evals (model-backed, [ADR 0027](../adr/0027-eval-program-as-release-gate.md)):

| When | What runs | Cost (estimated) |
|---|---|---|
| Every `tools/check.sh` | Deterministic suites: crisis screen, Guard minefields with a fake model, nudge policy, language checks on fixtures, dataset invariants, scorer floors | Free |
| After any prompt, model, memory or tool change | The gate: S2 to S5, S7, S9 to S14 at three trials, paired against the stored baseline | About USD 80 |
| Weekly while memory work is active | S1 memory v1 | About USD 30 |
| Before each release | The full program, S6, S16, S17, provider parity | About USD 200 |
| Monthly | S17, judge drift, parity | About USD 80 plus an hour of labels |
| Quarterly | Public sanity sets (LongMemEval-S slices, LoCoMo-Refined, a BEAM slice), speech | About USD 60 |

Online, without reading content (ADR 0020): accepts, edits, rejects, undos, approvals rejected, facts corrected, nudges muted, rituals completed, and new counts for plan items edited, questions ignored and drafts discarded, all in the person's own rows.
With 100 to 300 beta users an A/B test only catches differences of about 16 points of D7, so releases roll out in stages with pre-registered stop rules ([report 14 section 9](../research/14-evals-and-testing.md)).

## Timeline

```mermaid
gantt
  dateFormat YYYY-MM-DD
  title pa-sakha year one (replanned 2026-09-29)
  section Foundations
  M0 Foundations            :active, m0, 2026-09-25, 2026-10-22
  M1 Concierge and discovery:m1, 2026-10-01, 5w
  section Build
  Replan and approval       :crit, rp, 2026-09-29, 3d
  M2 Core loop and brain    :active, m2, 2026-09-26, 2026-11-13
  Phase B brain             :pb, 2026-10-02, 6w
  Founder dogfooding        :df, 2026-10-30, 2w
  M3 Android app (rest)     :m3, 2026-11-16, 6w
  M4 Windows widget (rest)  :m4, 2026-11-16, 6w
  section Market
  M5 Private beta           :m5, 2027-01-04, 6w
  M6 Public launch          :m6, after m5, 6w
  M7 Expansion              :m7, 2027-03-29, 26w
```

Dates are targets for a founder-led team; they move when a gate fails, not when a feature slips.
On 2026-09-29 M2 absorbed Phase B and moved to 2026-11-13, and the remaining M3 and M4 work moved behind the brain gate; the private beta date does not move, since it is gated by the M1 retention signal, Google verification and counsel.
M2 was renamed "M2 Core loop and brain" and re-dated to 2026-11-13 on GitHub; B0 to B8 are #112 to #120.

## M0 Foundations (4 weeks; started 2026-09-25)

Goal: a repository, platform and legal track that make everything after it cheap and safe.

- [x] Monorepo scaffold per [system design section 7](../architecture/system-design.md): Python (uv) and TypeScript (pnpm) workspaces, tool versions pinned with mise (#11, PR #61).
- [x] CI: lint, typecheck, tests, docs style, license scan (ADR 0014) (#12, PR #61); replaced on 2026-09-28 by the local gate `tools/check.sh` ([ADR 0023](../adr/0023-local-quality-gate-instead-of-hosted-ci.md)).
- [x] Postgres with pgvector locally (compose); migrations; row-level security on `user_id` (#13, PR #62). Staging database comes with #18.
- [x] Per-user envelope encryption and crypto-shred in the data layer (ADR 0009, ADR 0017) (#14, PR #62).
- [x] Auth server side: native broker, token verification, identities, devices, 18+ gate, deletion cutoff (ADR 0016, ADR 0019) (PR #67). Live WorkOS setup and client flows remain (#15).
- [x] Model registry, tier router, per-request metering, daily budgets, ZDR fail-closed routing, Decider (ADR 0004) (#16, PR #69).
- [x] Metadata-only tracing with an allowlist exporter, telemetry subject, `usage_daily` view (ADR 0020) (PR #72). Logfire EU account and dashboard remain (#17).
- [ ] Staging deploy in Mumbai (ADR 0013) after the latency measurement (#5, #18).
- [ ] Legal and company: engage Nepal FDI/forex counsel and a US AI-product attorney; choose entity path (#1); start Google OAuth brand verification (#19); apply for ZDR with LLM vendors (#20); draft privacy policy and ToS with the ADR 0017 backup window (#21).

Exit: a signed-in test user can create an event that is encrypted with their key, traced, and deleted by crypto-shred; the quality gate passes; legal track has a written plan.

## M1 Concierge and discovery (5 weeks, parallel with M0)

Goal: learn what people actually dump, when rituals work, and what language they use, before building.

- 30 interviews: 15 Nepal early-career and final-year students (18+), 15 from ADHD and executive-function communities (global English).
- Concierge test: 20-30 users run morning plan and evening check-in through a Telegram bot backed by the founder plus an LLM, for 3 weeks.
- No transcripts from the Telegram pilot (its bot terms forbid building datasets from bot data; A-15): SakhaMemBench is synthetic, and real transcript donation comes later through our own app with its own consent.
- Pilot consent, crisis resources and privacy notice: [docs/legal/pilot-consent.md](../legal/pilot-consent.md) (draft, #21); intimate topics stay out of the pilot (A-14).
- SakhaMemBench v0: 20 synthetic year-long personas ([evals/README.md](../../evals/README.md); built, runs in the local gate); v1 with long histories is Phase B step B3.
- Interview guide: [docs/product/interview-guide.md](../product/interview-guide.md) (#22).
- Nepali STT and TTS benchmark on founder recordings (#25, harness built); add FLEURS and Common Voice Nepali as public sanity sets and a slot error rate through the dump extractor ([report 14 section 7.1](../research/14-evals-and-testing.md)).

Exit: written insight doc; 3-week concierge retention measured; ranked jobs-to-be-done; STT/TTS shortlist per language.

Gate: if fewer than 30% of concierge users are still doing rituals in week 3, revisit the ritual design before M2 scope is frozen.

## M2 Core loop and brain (text; through 2026-11-13)

Goal: the product works end to end in text on the web, with a life model the person can see and correct, and every capability behind an eval bar.

- Built: onboarding, brain dump extraction, rituals and reminders, memory v1 store with write gate, consolidation and compiled pages, "What Sakha knows", Google Calendar read, user and agent safety baselines, the decider, the local gate.
- Phase B above: eval foundation, the life model, memory at scale, context layout, planner and clarify-or-act, universal capture, trust suites, simulated month and dogfooding.

Exit: the brain gate in Phase B; the founder and 10 internal testers use it daily for 2 weeks.

## M3 Android app (6 weeks after the brain gate, parallel with M4)

- Built: the Expo app with sign-in, 18+, capture, Today, What Sakha knows, notifications, onboarding, share to Sakha and the quick settings tile.
- Next: Dump mode voice through LiveKit with on-device VAD, live transcript and waveform (#40); the home-screen widget and the tile keyboard fix from the parked branch; the tile opening a small capture sheet instead of the full app; the default digital assistant role (#41).
- Opt-in "Hello Sakha" via a microphone foreground service with an honest battery notice (after the wake word model exists, #42).
- Maestro flows and a Firebase Test Lab run before each closed-testing build; Play Console closed testing (#43).

Exit: closed testing track live; Dump voice under $0.01 per minute; crash-free sessions at or above 99.5%.

## M4 Windows widget (6 weeks after the brain gate, parallel with M3)

- Built: the Tauri floating pill with capture, sign-in, a changeable shortcut and start at login (#44).
- Next: audio in Rust via the LiveKit Rust SDK, Dump mode, live transcript and waveform (#45, #38); drag and drop of files onto the pill (ADR 0025); opt-in on-device wake word with a verifier (#46); auto-update channel and the signing path (#47, Q-3).
- WebdriverIO spec for the pill on Linux; Windows checked by hand.

Exit: signed installer on the beta channel; hotkey to listening under 300 ms; wake word under 0.5 false accepts per 24 hours on household audio.

## M5 Private beta (6 weeks)

- 100-300 users: Nepal lab cohort plus global English cohort (ADR 0002).
- Google OAuth verification complete (lifts the 100-user cap).
- Paywall infrastructure and pricing experiment (Plus $9.99, Pro $19.99; NPR and INR tiers staged).
- KPI instrumentation: Weekly Ritual Users, activation, D1/D7/D30 (for activated users and for all signups), notification opt-out, memory corrections, COGS per user.
- Staged rollouts with pre-registered stop rules instead of underpowered A/B tests.
- Voice framework bake-off decided (ADR 0007); Talk mode prototype behind a flag.
- Privacy policy, ToS, DPAs, crisis protocol published.

Exit (go/no-go for launch): D30 at or above 20% of activated users; retained users complete 4+ rituals per week; blended COGS under $2 per active user per month; zero open P0 safety bugs; the full eval program green.

## M6 Public launch (6 weeks)

- Billing live (merchant of record and Google Play; Nepal prepaid passes via eSewa/Khalti where possible).
- Talk mode for Pro, metered.
- Waitlist conversion, Product Hunt, creator videos, founder build-in-public.
- Support: AI-first help plus self-serve billing and refunds.

Exit: 1,000+ signups; trial-to-paid measured per cohort; refund rate under 5%; Sean Ellis survey at or above 40% "very disappointed" among users active 2+ weeks.

## M7 Expansion (months 7-12)

Each item starts only when its trigger is met.

| Item | Trigger |
|---|---|
| macOS widget | Windows widget retention at or above mobile retention |
| iOS app (App Intents, Action Button, Live Activity) | Global English cohort asks for it; paid conversion proven |
| Chrome extension (history and page context) | Users rank content suggestions in top 3 jobs |
| South Asia pricing and Nepali voice output | TTS benchmark passes; local payments working |
| Gmail read (CASA) | Email ranked a top job; budget approved |
| Microsoft Graph | 15%+ of beta users on Outlook |
| Career module (jobs, courses; Nepal job-board partnership) | Nepal cohort retention at or above global cohort |
| College and employer pilots (B2B2C) | First outcome report with measurable results |
| Audio and video files as capture | Users ask for them after documents ship |
| Self-hosted OCR (PaddleOCR-VL) | Ruled out by A-51 (2026-10-03: model calls only); it comes back only if the founder reopens it |
| Distilled Decider or extractor | 50k weekly active users or Nepali quality gap |

Twelve-month targets: 20-30k MAU, 1,500-2,500 payers, $15-25k MRR, gross margin 60%+ ([08 section 9.5](../research/08-business-and-gtm.md)).

## Cross-cutting rules

- No stack choice is final until its ADR is Accepted.
- Every capability ships with its eval suite and bar; every milestone closes with evals green and the cost dashboard reviewed.
- Every new data source or action needs a privacy impact note in its issue.
- Bugs are reproduced end to end, as close to the real user trigger as possible, and become an eval or test case before they are fixed.
