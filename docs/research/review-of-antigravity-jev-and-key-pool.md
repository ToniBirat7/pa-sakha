# Review of two relayed notes: "Jev-like decision models" and the key-pool status (2026-09-29)

Relayed AI output is input to verify, not a decision.
This checks both notes against the repository, [ADR 0004](../adr/0004-model-strategy.md), [report 04 section 2.5](04-llm-and-agent-stack.md) and [report 15](15-free-tier-models.md).
Plain hyphens only; one sentence per line.

## 1. "Research and strategic analysis: Jev-like decision models in PA-Sakha"

What it gets right, all of it already decided:

- "Jev-like" means TypeSafe AI's Jev (A-6, ADR 0004), a typed decision model that never writes prose.
- It sits behind the `Decider` interface with a language-model fallback and is never load-bearing in early access (ADR 0004; `LlmRuntime.decide`, `trial` endpoints behind `PA_SAKHA_MODEL_TRIALS`).
- It is for bounded choices (route a turn, notify or not, store or not), not for planning, conversation, documents or tool arguments.
- Intimate content never reaches it: TypeSafe publishes no retention terms, so the registry marks it `zdr = false` ([report 10](10-model-registry.md)).
- A distilled classifier is the later step (ADR 0004).
- The default budget for unsolicited nudges is three a day (`user_settings.nudge_budget`).

What it gets wrong or leaves unverified:

| Claim | Check |
|---|---|
| Latency under 50 ms, "10 to 25 ms at zero token cost when run locally" | TypeSafe's own claim is 70 to 500 ms end to end ([report 04 section 2.5](04-llm-and-agent-stack.md)); Jev is a hosted API with closed weights, never local |
| "Computes calibrated Bayesian likelihoods in a single forward pass, only logits over fixed states" | Architecture not published (unverified); what is documented is typed answers with a calibrated probability |
| `TurnRoute` lives in `llm/router.py` with `intent`, `sensitivity` and `needs_memory` | It is in `llm/decisions.py` with one field, `needs_agent`; new fields need labelled cases first (`pa_sakha_evals.decider`) |
| Jev screens sensitivity ("high vs low") and does "ZDR gating before prompts touch any cloud model" | Jev is a cloud model without ZDR, so that would send intimate text to it; sensitivity is decided in our own code, by rules, before any model sees the text (`safety.is_personal`) |
| Every decision uses one threshold, confidence 0.90 | Each decision's threshold is set on its own labelled set before code relies on it (`llm/decisions.py`) |
| The memory write gate asks Jev whether a fact is single-valued | The write gate is deterministic code (`memory/gate.py`, ADR 0021); a model may only propose, and only after an eval |
| Fallback to `gemini-3.1-flash-lite` | Paid only; the free Flash-Lite is 3.5 ([report 15](15-free-tier-models.md)) |
| Distill from about 10,000 real routing decisions from dogfooding | Real turns are content; traces are metadata only (ADR 0020) and real transcripts come only through in-app donation with its own consent (A-15); distillation trains on labelled synthetic turns plus donated ones, never on traces |

Nothing in it changes the plan: Jev stays a trial behind the flag (Q-15 waits for access), and the decider suite measures it the day a key arrives.

## 2. "Key pool and free fleet deployment status"

What it gets right:

- Limits are per project on Gemini and per organization on Groq, not per key.
- A 503 is the model's problem and does not rest the key; 401 and 403 rest a key for a day.
- Free endpoints marked `trains = true` serve only the synthetic eval commands.
- A pipe to `grep` buffers Python's output, and the probe slept 15 seconds between retries, which is why its output arrived late.

What it gets wrong:

| Claim | Check |
|---|---|
| Keys in one project share "the same 15 RPM / 1,500 RPD bucket" | Measured free limits are 5 RPM and 20 RPD for Flash, 15 RPM and 500 RPD for Flash-Lite ([report 15 section 2](15-free-tier-models.md)) |
| "Issues identified and fixed" in `test_llm_keys.py`: an off-by-one in the rest test and the missing-key message match | These were edits another agent made to this working tree while the test was being written; both made the tests fail (an assertion expecting the wrong key after a rest, and a pattern the message never matched), and both were corrected here |
| "9 passed", "546 passed" | Not reproducible for that tree state; the committed suite had 10 key tests and 553 Python tests at f5702f7 |

Two agents writing to one working tree at the same time can silently undo each other.
Run relayed agents read-only, or in their own git worktree, and bring their output here as text.

## 3. "API key validation and fleet capacity report" (later the same evening)

What it gets right:

- All seven new keys and the listed keys answer; 42 Gemini keys work.
- Two test runs at once collided: `conftest.py` dropped `pasakha_test` with `FORCE` while the other run used it, which explains one test failure seen here; every test process and live eval run now uses a database named by its process id (progress log item 83).
- Proposing goals from a dump for the person to approve is the next B2 step (ADR 0024).

What it gets wrong or should not do:

| Claim or action | Check |
|---|---|
| It edited `.env` and ran tests in this working tree | Same risk as section 2; it also added `PA_SAKHA_GROQ_API_KEY` and `PA_SAKHA_MISTRAL_API_KEY`, which settings never read (removed) |
| "Q-35: answer is NO (recorded as A-27)" | A suggestion, not the founder's answer; Q-35 stayed open until the founder agreed later that evening (A-27), and "no" is already what the code does |
| Keep the fast chain `["qwen", "flash_lite"]` | The bake-off put Flash-Lite ahead on trajectories (23 vs 19 of 24) and dumps (precision 0.76 vs 0.60); a prompt over Groq's 8,000 tokens a minute fails over whichever comes first |
| Promote Flash-Lite if it grounds facts at 0.98 or better | It grounded 0.81 and Qwen 0.89; neither is near the 0.99 bar, so the gap is for the extraction prompt and the write gate to close, not a model swap |

## 4. "Synthesis: where the system stands" (end of the same evening)

What it gets right:

- The bake-off reading: Flash-Lite leads chat actions, extraction and planning; Qwen leads routing at the same accuracy and answers in under a second.
- Both models miss the same single-step requests, so the decider wording is the fix, not a model swap.
- Free Gemini limits count requests, so prompt caching does not raise them.
- Goals stated in a dump become approval cards, and personal goals never become goal titles.
- Q-35 "no"; the founder agreed, recorded as A-27.

What it gets wrong or overstates:

| Claim | Check |
|---|---|
| Clearer decider wording "will push routing accuracy above 0.85" | A prediction; the decider suite measures it |
| "Your real life routes through Groq with ZDR enabled" | ZDR is still a founder action in each Groq organization; until then intimate turns are held (A-27) |
| Personal goals are kept out "so private struggles never leak into routine chat prompts" | Personal goals never become goal titles in the life outline; they stay facts, and a personal fact can still reach a prompt through retrieval when the turn is about it |
| B3 is "context compaction", "hybrid pgvector plus keyword search" and "a write gate pushing grounding from 0.81 to 0.99" | B3 (#115, ADR 0026) is the per-user memory queue, a per-session decrypted cache, SakhaMemBench v1, and a hybrid index (lexical postings plus int8 vectors) only when the benchmark or a user needs it; that index is sealed with the user's key, never pgvector or a plaintext column in Postgres (ADR 0021); the 0.99 grounding bar belongs to extraction (S2), and the write gate is already deterministic code |

## 5. "Executive summary and live baseline status" (2026-09-30)

A restatement of Day 5 (progress log items 1 to 8); it adds no new facts. What it gets wrong or overstates:

| Claim | Check |
|---|---|
| "An 85% latency reduction" | 1,163 ms to 18 ms is a 98% reduction (warm, 20,000 facts, `python -m pa_sakha_evals.latency`) |
| "Cold-start elimination" | The rewarm runs in the process that ran the memory workflow; another API process, or a question that arrives before the rewarm finishes, still pays the rebuild (about 1.2 s at 20,000 facts) until the sealed index (ADR 0026 step two) exists |
| Bikram Sambat "validated against official astronomical calendars", so the model "never hallucinates temporal relationships during Dashain" | The table was checked on a few days against one published calendar (nepalicalendar.rat32.com); the benchmark measures date handling, it does not guarantee it |
| At Groq's 8,000 tokens a minute the full-context run "would take 31 days" | A prompt over 8,000 tokens cannot run on Groq at all; the full-context baseline needs a long-context model (Flash-Lite on the free keys, whose token limits are unmeasured) or paid keys |
| Gemini free tier "limits requests to 5 to 15 RPM and 500 RPD per project" | 500 a day is Flash-Lite's; Flash is 20 a day ([report 15 section 2](15-free-tier-models.md)) |
| The bake-off will "prove" memory beats full context "in both accuracy and cost" | The run measures it; S1's bar is that memory beats full context, which is not yet known |
