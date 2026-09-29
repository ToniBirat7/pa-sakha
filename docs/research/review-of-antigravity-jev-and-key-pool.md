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
