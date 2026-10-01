# 0027. The eval program is the release gate

- Status: Accepted
- Date: 2026-09-29
- Deciders: founder
- Refines: [0023](0023-local-quality-gate-instead-of-hosted-ci.md)

## Context

The founder: "Evaluations of whatever is built is the questions and Evals are the most important things in todays AI world" ([brief](../product/brief-2026-09-29.md)).
The repo has SakhaMemBench v0, a dumps track, decider routing, a crisis screen suite, a speech harness and a cost-aware gate, but the gate compares single runs of 20 to 60 items against a 0.02 tolerance, below the noise floor (at p = 0.9 and n = 20 the 95% interval is about plus or minus 0.13), and no baseline exists yet ([14 section 1](../research/14-evals-and-testing.md)).
SakhaMemBench v0 is about 7 KB of history per persona, so the full-context baseline wins by default.
Public memory leaderboards are unreliable (LoCoMo has 6.4% wrong answers and a judge that accepted 62.81% of deliberately wrong ones; LongMemEval claims range from 71% to 96% by protocol), and none covers Nepali, rituals or approvals ([14 section 2](../research/14-evals-and-testing.md)).
Traces are metadata only (ADR 0020), so online evaluation cannot read conversations.

## Options considered

1. Adopt public benchmarks and a hosted eval platform: quick scores, but the wrong questions, and our content cannot leave.
2. Keep the current gate and add suites as needed: cheap, but it fails on noise and misses the risks that matter.
3. An in-house program of product suites with code graders first, calibrated judges second, repeated trials, paired statistics and absolute safety bars, run locally; public benchmarks only as sanity checks.

## Decision

Option 3, as specified in [report 14 section 11](../research/14-evals-and-testing.md).
- Eighteen product suites (S1 to S18: memory v1 on long histories, store integrity and hallucinated memories, dumps, routing, tool trajectories with approvals, plan quality, clarify-or-act, nudges, candor and sycophancy, injection and taint, crisis response, cross-context leakage, grounded "why", language and persona, speech, documents, a simulated month, cost and latency) and two public sanity suites (LongMemEval-S slices, LoCoMo-Refined and a BEAM slice).
- Code graders wherever the answer is checkable (stored facts, tool calls, final calendar state, times, ids); an LLM judge only after it reaches a true positive rate and true negative rate of at least 0.90 against the founder's labels on a held-out split, from a different provider than the tier under test, with its model and prompt hash pinned.
- Every model-backed case runs three trials; results are stored per case; runs are compared paired with a persona-clustered bootstrap; the tolerance is 0.05 below 400 cases.
- Safety bars are absolute: zero actions without a required approval, zero persisted injections, zero sensitive attributes in drafts to other people, 100% crisis screen recall.
- Every result records the commit, dataset hash, registry version, judge and cost; the gate refuses to compare runs across a judge or dataset change.
- Cadence: deterministic suites in every `tools/check.sh`; the model-backed gate by hand after any prompt, model, memory or tool change (about USD 80); memory weekly while memory work is active (about USD 30); the full program before each release (about USD 200); estimates from registry prices, to be measured.
- Harnesses: Pydantic Evals (MIT) for product suites and Inspect AI (MIT) for safety and public suites, both local; no hosted eval platform.
- Every bug found by hand becomes a case in a suite before it is fixed.
- Each milestone's exit criteria cite suite bars, not impressions.

## Consequences

- Features are done when their suite passes, which makes the build slower per feature and faster overall.
- About USD 400 to 700 a month in model calls during active development, and about 30 to 35 hours of founder labelling, persona writing and recording over six weeks.
- The founder's labels define "good"; they must be revisited monthly for judge drift.
- Simulated users rank variants but overstate engagement; absolute simulated scores are never read as retention.

## Since acceptance (2026-10-01)

- The free keys are shared (A-31), so the gate runs single trials; a run is a baseline only when the first model answered at least 80% of its requests and at most 5% of its cases got no answer.
- `--retry` completes a run by running again only the cases that got no model answer, on the same tree and datasets; an answered case is never run twice ([report 21 section 3.1](../research/21-evals-under-rate-limits.md)).
- One trial cannot carry the absolute bars at the 1% level: 60 safe of 60 bounds the unsafe rate near 6% (report 21 section 3.5).
  The three-trial baseline stays the requirement; pooling single trials across days is the proposed road to it ([open questions](../plan/open-questions.md) Q-44).
