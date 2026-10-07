# Review of the outside audit of Day 12 (2026-10-07)

Written: 2026-10-07.
The founder pasted a second assistant's "deep technical and strategic audit" (counts by milestone, the ten brain-gate items, about forty flaws, nine bottlenecks, missing features) and asked that it be analysed, fact checked and the plan revised.
Under the rule for relayed reviews it is input to verify, not a decision.
Each claim about the code was checked against the code at commit c00e091 and later, by reading it and, where a claim was about behaviour, by calling the function on the case it names; nothing was run against a model.
Plain hyphens only; one sentence per line.

## Verdict in short

1. It is the most useful outside review so far: about half of its code claims hold, and eight of them were real defects that no test had caught.
   Those eight are fixed, each reproduced by a test first: three in the sum check, the stale-value check in Nepali, the grader's language check, and three in the clients (1360b60, 0fde396).
2. About a third of its claims are wrong or describe a choice the code makes on purpose and says so.
   The largest of these: "every intimate turn fails in production" (it fails closed by design until a no-retention agreement exists, A-14), "only two keys are tried" (every resting key is tried), "the dump grader counts invented facts as grounded" (grounded means the quote is in the dump, as the grader says), and "the goal precision and update recall metrics are missing" (both are in the gate since 2026-09-29 and 2026-09-30).
3. Its counts are ours, copied from the plan, with three slips: the brain gate is 3 of 10 met in its own table and 2 of 10 in the plan's dated count; Track X has X4 Built, not Done; and the plan's table is headed "counted (2026-10-01)", so its issue counts are a week old.
4. Its list of what is missing (voice, staging, imports, the founder's two weeks) is the plan's own list, correctly copied.

## 1. Server and agent

| Claim | Verdict | Evidence |
|---|---|---|
| The stale-value check misses "हरिलाई बुटवलमा" because it compares words normalized, not folded | Right | `agent/tools.py` `replaced()`; reproduced, fixed in 0fde396 |
| The stemmer folds काका, मामा and बाले to two letters | Right, and wider | काकी and काले also fold to "का"; query and names fold alike, so recall holds and precision suffers (uncle and aunt meet). No measurement yet |
| Chat's add_item and remember_fact give a name no other spellings | Right | `agent/tools.py`; the dump path takes the model's spellings for names the dump says (ADR 0024). Fixing it changes a tool's arguments, so it needs a trial (ADR 0027) |
| Hindi users get Nepali fixed sentences; "didi sanga khana khane" reads as English | Right | `chat.language_of` puts romanised Hindi with romanised Nepali on purpose (a test holds it), and the fixed sentences for that group are Nepali. The word list has 91 words, not 77 |
| The Devanagari reply rule does not name Nepali | Wrong as a bug | The rule says "the language of that message", which is right for a Hindi message too |
| Three prompt builders do not stop a closing tag inside the words they wrap | Right, low | `quarantine.py`, `dump/schema.py`, `memory/areas.py`; the quarantined reader has no tools and its fields are capped at 200 characters |
| The planted-instruction filter reads only quoted spans | Right | `dump/extract.py` `planted()`; the dumps suite's 8 pasted instructions pass by the prompt, not this filter |
| The sum check: a "Taxable Total" under a discount, a heading between items, a VAT line with no subtotal | Right on all three | Reproduced: a false alarm, a false alarm, a missed one. Fixed in 0fde396 |
| The sum check rejects "₹" and "(50.00)" | In part, and worse | "₹ 1250" is read; "Rs 1,250.00 NPR", a discount in brackets and "-50" were not, and "-50.00" was read as 0, so a misread page under it passed. Fixed the same evening |
| A reseal leaves a stray file when its transaction rolls back, and nothing sweeps | In part | The stray is ciphertext under the person's key, and the step that destroys old key versions deletes it at the next rotation |
| `purge_workflows` should be a DBOS step | Wrong | Its two DBOS calls are recorded as steps by DBOS itself; the time it reads only feeds them |

## 2. Models and keys

| Claim | Verdict | Evidence |
|---|---|---|
| The fallback chain does not move on when a model's output fails validation | In part | True of pydantic_ai 2.50's `FallbackModel`, but that error is raised outside the model request, so no setting would catch it there; the turn catches it and is held for a later answer |
| Only two keys are tried when the wait is zero | Wrong | `llm/keys.py` tries every key that is not resting; there is no `_TRIES` |
| Every endpoint in `models.toml` has `zdr = false`, so intimate turns fail in production | Wrong as a bug | On purpose until a no-retention agreement is signed (A-14, A-27); the turn fails closed with a held answer, not an error |
| `claude-haiku-4-5-20251001` retires on 2026-10-15 | Wrong | The registry says "not sooner than 2026-10-15" |
| Cooldowns are kept per endpoint name, so models sharing keys do not share them | Wrong | Pools are keyed by provider and model; Groq's limits are per model. Its daily token cap is per organisation and no pool tracks it, which is true and known |
| No total token limit, and concurrent turns of one person can overshoot the daily cap | Right, minor | The dollar limit is the real cap; concurrent turns of one person each read the same remainder |

## 3. Clients

| Claim | Verdict | Evidence |
|---|---|---|
| The desktop forgets a confirmed age when the first start after sign-in is offline | Right | Fixed in 1360b60; a new sign-in by someone not yet confirmed also clears the earlier mark |
| The pill hides itself mid-typing after a capture | Right | Fixed in 1360b60 |
| A mobile retry sends a new id | Right | Fixed in 1360b60, as the web already did |
| Citations and the disclosure line go on reload | Right, and larger | The list route returns bare fact ids and a flag, not the citation text, so the fix is in the API too |
| Mobile has no double-tap guard on Today | In part, harmless | Accept is idempotent on the server and a done or dropped row leaves the screen at once |
| An image with no type is refused | Wrong | The file goes as it is and the server reads its bytes |
| Onboarding and Settings disagree on the weekly day | Wrong | Two endpoints, each consistent: names in onboarding, numbers in settings |
| `/health` hits the web page | Wrong as a bug | Nothing calls `fetchHealth` but its own test |
| The 35-minute look for a reply ignores the message's age and restarts on every return to the app | Right | `ts-core/src/chat.ts` |
| A slow-route limit of 200 s applies to reading the chat | Right | `ts-core/src/api.ts` matches the address only |

## 4. Evals, speed and features

| Claim | Verdict | Evidence |
|---|---|---|
| "Grounded" counts an unmatched fact as grounded | Wrong as a bug, with a real gap under it | Grounded means the quote is in the dump; what is unchecked is a value against its own quote, and amounts of 1,000 or more are never checked |
| The Devanagari reply check passes Hindi | Right | Seen once live (progress log, Day 1). Fixed in the grader in 0fde396 |
| The picture cases fake the reader and never grade the warning | In part | The reader is faked on purpose; the sum warning is graded through an answer only a warned reply gives |
| Plans and documents are not in the gate; the decider grades a decision production does not make | Right | `TurnRoute` is used only by its eval; the decider tier is used by the areas filing |
| The memory list and a single correction decrypt every fact, 1.3 s at 20,000 | Right | Measured in report 29 |
| A dump's facts reopen every fact about their subject, 5.9 s | Right, accepted | Report 29 left it until someone has thousands of facts about themselves |
| The stale-value check opens every replaced fact on every add | Right, worse | All of the person's replaced facts, about anyone; not measured |
| PDF reading blocks the event loop | Wrong | It runs on a thread; true that it runs in the API process, unlike Word, web pages and pictures |
| `may_nudge` has no caller; a scanned PDF is never read | Right, both known | Report 29 C9; report 26 |

## 5. What it leaves out

It does not say which of its findings are known, measured and accepted in report 29 or the progress log, so a reader cannot tell the new from the old.
It gives no way to reproduce a claim, and several of its file and line numbers were off.
The plan's own next steps (the three-trial baseline, the memory suite, the founder's two weeks) are listed as missing features rather than as what everything else waits on.
