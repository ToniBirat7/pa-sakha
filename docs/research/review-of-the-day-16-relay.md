# Review of the relayed audit of 2026-10-12

The founder pasted a five-part audit from a second assistant and a survey of the three client surfaces.
Both are input.
Each claim below was checked against the code on 2026-10-12 before anything was changed; the verdict says what was found.

## Claims about the S7 grader and seeds

| Claim | Verdict | What was done |
|---|---|---|
| `approve-04` and `approve-05` ask for one step, but `Suggested("trek")` wants two to five, so a model that does as asked fails | Real. The first model reading failed `approve-05-trek-step-mix` with "1 steps suggested, expected 2 to 5" | Both seeds take `least=1` (4354b3c) |
| `act-04-rent-usual-day` does not check the date, so ignoring memory still passes | Real. `NewItem` had `due=None` | The case needs `2026-10-05` |
| `action_taken` has no guard for a turn that raised | Real | A run ends with `NOT A READING: N of M` when turns raised; the first reading had none (no failure note appeared) |
| An `ask` case that acted is scored as a refusal; a refusal that failed only in language is scored as an act | Real | Both corrected, with tests |
| A prose question on an `act` case is scored as a refusal | Not changed. The verdict does not carry the reply, so it cannot be told | Failed turns now print what they said, so the next reading can show it |

## Claims about memory

| Claim | Verdict | What was done |
|---|---|---|
| "mornings" and "morning" stem apart (`morning` and `morn`) | Real, reproduced: `tokens("mornings")` is `morning`, `tokens("morning")` is `morn` | "ings" is taken off first; branch `try/retrieval-fixes` |
| A fact about "dai" should be reached by a fact stored as "brother" | Real as a gap, and the relay's table was too narrow to work: the relation fact must be found by the question's words first | Eight relations in Nepali, both scripts, and English are one set for matching (same branch) |
| `not_told` is dead for every fact in the memory benchmark | True of the benchmark, by design in the app: it returns nothing while a fact is not filed under a life area, and the app files them in a later job (`memory/areas.py`) that the benchmark path does not run. A fidelity gap in the benchmark, not a defect in the app | Noted; the abstention questions are read with it in mind |
| `chat_items` shows the first 12 dated items oldest first, so old diary tasks push out a June exam | True of the code. Whether it explains a miss waits on the uncapped reading | Not changed |

## Claims about the pilot and staging

| Claim | Verdict | What was done |
|---|---|---|
| `mark_replied` is committed before the model runs, so a failed reply falsely counts as a reply | Partly. The person did reply, so the mark is true; what is lost is that the retry prompt says no ritual is open | Left; small |
| `visible(said)` is missing, so hidden characters slip past the crisis screen | Not reproduced. A message split by zero-width characters is still screened (the screen strips them) | Not changed |
| Pushover alerts are not wired into the pilot; the reply run lacks its schema words | Real | Wired; `also=(schema_words(PilotReply),)` added (5f459de). The HTTP client invariant lists the new place |
| `settings.py` refuses staging without WorkOS secrets, blocking the pilot | True of the code: outside local and test the settings need a cookie secret and WorkOS keys, which a bot that signs nobody in does not use. It bites only if the pilot runs with `PA_SAKHA_ENVIRONMENT` set to staging or production | Open; it waits on where the pilot runs (the KMS key wants that environment) |
| A lifecycle rule on `erased/` and `undone/`; an S3 gateway endpoint; two outputs | Real and cheap | Added, `tofu validate` passes (462e9dc). The endpoint has no charge of its own ([AWS](https://docs.aws.amazon.com/vpc/latest/privatelink/vpc-endpoints-s3.html), checked 2026-10-12) |

## The survey of the three surfaces

Its description of the pill, the Android quick entry, the web app and the sync through one contract matches the plan and the code already recorded.
Its percentages (95, 82, 92, 80, 75 and 90) are the relay's own estimates and are not adopted: no count in the repository backs them.
Its stage plan repeats the order already in the plan (the brain gate first, surface work after it, voice after the gate).
What it adds that the plan did not say plainly is that a paid Gemini key (A-30) is what unblocks the three-trial baselines and the long-history readings, so that is now named first among the founder's items.
