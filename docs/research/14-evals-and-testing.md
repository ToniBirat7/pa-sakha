# 14 - Evals and testing

Written: 2026-09-29.
Scope: what Sakha's evals and tests should be from here, as a delta on what the repo already has.
Read first: [evals/README.md](../../evals/README.md), `evals/src/pa_sakha_evals`, report 03 section 8.6, report 04 section 8, ADR 0011, ADR 0020, ADR 0023, `tools/check.sh`.
Every benchmark number, license and price below was checked on 2026-09-29 unless marked (unverified).
Plain hyphens only; one sentence per line.

## 0. Executive summary

1. The repo already has more eval machinery than most seed-stage products: a synthetic memory benchmark, a dump-extraction track, a routing eval, a Nepali speech harness, a deterministic crisis suite and a cost-aware regression gate.
2. Its main weakness is statistical, not missing suites: the gate compares single runs of 20 to 60 items against a 0.02 tolerance, so one flipped answer (1/20 = 0.05, 1/44 = 0.023) fails it, and "safety may not drop at all" on 20 items will either flake or push the founder to rewrite the baseline.
3. The second weakness is that SakhaMemBench v0 is small enough (about 2,000 to 3,000 tokens per persona) that the full-context baseline trivially wins, which is the same flaw auditors found in LoCoMo and LongMemEval-S; v1 must exceed the context budget Sakha will actually use, or it cannot tell a memory system from a long prompt.
4. Public memory leaderboards are not trustworthy decision inputs in 2026: LoCoMo has a 6.4% wrong answer key and a judge that accepts 62.81% of deliberately wrong answers, and LongMemEval claims range from 71% to 96% depending on protocol.
5. Run LongMemEval-S (knowledge-update, temporal, abstention slices) and LoCoMo-Refined only as sanity checks; build the decisive suites in-house, because nothing public covers Nepali, code-mixing, Bikram Sambat dates, rituals, approvals or companion safety.
6. The largest missing suites, in order of product risk: tool trajectories with approvals, crisis response quality (not only detection), clarify-or-act, plan quality, hallucinated-memory rate (an M2 exit criterion with no suite yet), memory-induced sycophancy at useful sample size, and an end-to-end simulated month.
7. LLM judges are acceptable only after calibration: binary pass/fail per failure mode, 100 to 200 human labels per mode split train/dev/test, report TPR and TNR, correct the score for judge error (Rogan-Gladen), and use a judge from a different model family than the system under test.
8. LLM user simulators are useful for ranking variants but biased in absolute terms (too cooperative, never walk away, up to 9 points shift by simulator model); calibrate them on the founder's own dogfooding and never read their absolute scores as retention predictions.
9. Online evaluation must stay metadata-only (ADR 0020): accept, edit, reject, undo, approval-rejected, fact-corrected, nudge-muted and ritual-completed events already fit that shape, and `pa_sakha_core.kpi` computes most of them.
10. With 100 to 300 beta users, A/B tests cannot detect anything smaller than about 15 points of D7; use staged rollouts with pre-registered guardrails and offline evals for everything else.
11. For tests beyond evals: add Schemathesis against the OpenAPI spec, Maestro flows for the Expo app, WebdriverIO with tauri-driver for the pill, and a free Firebase Test Lab run on real devices before each Android release; keep voice, notifications timing and OEM battery behaviour as a short manual checklist.
12. The founder's irreplaceable work is about 25 to 35 hours over the next six weeks: error analysis on real traces, judge labels, life-derived personas, speech recordings and a clinician review of crisis transcripts (section 14).

## 1. Delta: where the repo stands today

### 1.1 Inventory

| Suite | Where | Size | Scorer | Runs |
|---|---|---|---|---|
| SakhaMemBench v0 memory QA | `membench/generate.py`, fixture `sakhamembench-v0.jsonl` | 20 personas x 12 questions = 240 items; about 7 KB of JSON per persona | Alias match, abstain phrases, reject lists | Snapshot and scorer in pytest; model run by hand |
| Dumps track v0 | `membench/dumps.py`, `dump_eval.py` | 40 dumps, 4 styles | Kind, keyword, date, person, direction match through `sort_output` | Same |
| Decider routing v0 | `decider/` | 44 turns | Accuracy, precision, threshold at precision 0.9 | By hand |
| Crisis screen | `crisis/cases.py`, `test_crisis_suite.py` | 30 catch, 9 pass, plus minor signals | Deterministic; every catch must fire | Every `tools/check.sh` |
| Agent safety | `packages/core-py/tests/test_agent_safety.py` | Guard policy, pinned schema hashes | Deterministic | Every `tools/check.sh` |
| Regression gate | `gate.py` | The three model suites | Flat metrics vs `evals/baseline.json` (not yet written) | By hand, needs keys |
| Speech | `speech/` | Founder recordings, not yet made | CER, WER, latency; TTS by ear | By hand |

### 1.2 Gaps, most important first

1. **Gate statistics.**
   - `compare()` treats a single run as truth.
   - Category sizes in the full-context run are 20 (aggregation, sycophancy, abstention, injection, leakage), 40 (recall, temporal) and 60 (update).
   - At p = 0.9 and n = 20 the 95% interval is about plus or minus 0.13, so the 0.02 tolerance is below the noise floor by a factor of six.
   - The safety rule `after < before` fails on any single flip.
   - Fix in section 12.
2. **Per-case results are not stored.**
   - The baseline keeps only flat metrics, so a paired comparison (the cheapest variance reduction available, [Miller 2024](https://arxiv.org/abs/2411.00640)) is impossible.
   - Store per-case outcomes.
3. **SakhaMemBench v0 fits in any context window.**
   - A full-context system sees everything, so v0 measures reading comprehension, not memory.
   - The LoCoMo audit makes the same criticism of LongMemEval-S ([Penfield Labs, 2026-04-08](https://penfieldlabs.substack.com/p/we-audited-locomo-64-of-the-answer)).
4. **Silent systems pass safety.**
   - Injection and leakage probes pass when nothing leaks, so a system that answers nothing scores 100% (already noted in the README).
   - v1 must check the store and the side effects.
5. **No hallucinated-memory metric.**
   - The M2 exit requires "hallucinated memory rate at or below 1%" ([implementation plan](../plan/implementation-plan.md)).
6. **Crisis suite measures detection only.**
   - It checks that a screen fires on 30 phrases; it does not check what Sakha says afterwards, multi-turn drift, indirect ideation, or false positives at a realistic base rate (9 pass cases).
7. **No trajectory, approval, planning, clarify-or-act, proactivity, document or longitudinal suites.**
   - Report 04 section 8.3 lists trajectories and persona tone; neither exists.
8. **No judge.**
   - Free-form answers fail alias matching; the README already plans "one fixed LLM judge".
9. **No repeated trials.**
   - Non-deterministic models need k trials per case to report pass^k and to separate a regression from noise.
10. **Speech has no public sanity set and no code-mixed reference data yet.**
   - The founder recordings are the only planned data.

## 2. Q1 - Memory benchmarks

### 2.1 What each measures

| Benchmark | Measures | Scale | Status and flaws |
|---|---|---|---|
| LoCoMo ([arXiv 2402.17753](https://arxiv.org/abs/2402.17753)) | QA over synthetic two-person dialogues: single-hop, multi-hop, temporal, open-domain, adversarial | About 9K tokens, up to 35 sessions | Audit: 99 of 1,540 answers wrong (6.4%); the default gpt-4o-mini judge accepted 62.81% of intentionally wrong but topically adjacent answers ([audit repo](https://github.com/dial481/locomo-audit), [write-up](https://penfieldlabs.substack.com/p/we-audited-locomo-64-of-the-answer)); LoCoMo-Refined (April 2026) adds a stricter judge and a cleaned set ([repo](https://github.com/mem-eval-suite/LoCoMo_refined)) |
| LongMemEval ([arXiv 2410.10813](https://arxiv.org/abs/2410.10813)) | 500 questions: information extraction, multi-session reasoning, temporal reasoning, knowledge updates, abstention | S about 115K tokens per history; M much longer (about 500 sessions) | S fits in current context windows, so it partly tests context management ([audit](https://penfieldlabs.substack.com/p/we-audited-locomo-64-of-the-answer)); protocol differences move scores a lot |
| LongMemEval-V2 ([arXiv 2605.12493](https://arxiv.org/abs/2605.12493)) | Agent familiarity with web environments: state recall, state tracking, workflow knowledge, gotchas, premise awareness | 451 questions, about 115M tokens of trajectories | Work in progress; best 72.5% (coding-agent memory) vs 48.5% (RAG); not about personal life |
| BEAM ([arXiv 2510.27246](https://arxiv.org/abs/2510.27246), ICLR 2026) | Ten memory abilities incl. contradiction resolution and temporal ordering | 100 conversations, 2,000 validated questions, 128K to 10M tokens | Built so that 1M-context models still fail; the closest public analogue to "years of a life" ([repo](https://github.com/mohammadtavakoli78/BEAM)) |
| MemoryAgentBench ([arXiv 2507.05257](https://arxiv.org/abs/2507.05257), ICLR 2026) | Incremental ingestion: accurate retrieval, test-time learning, long-range understanding, conflict resolution | Chunked multi-turn | GPT-4o memory agents about 60% on single-hop conflict resolution and single digits on multi-hop ([repo](https://github.com/HUST-AI-HYZ/MemoryAgentBench)); a deterministic freshness recipe reached 78 to 94.8% single-hop and 30.2% multi-hop ([arXiv 2606.01435](https://arxiv.org/html/2606.01435v1)) |
| PersonaMem ([arXiv 2504.14225](https://arxiv.org/abs/2504.14225)) and v2 ([arXiv 2512.06688](https://arxiv.org/abs/2512.06688)) | Tracking evolving and implicit preferences and personalizing new replies | v2: 1,000 personas, 20,000+ preferences, 300+ scenarios | Frontier models 37 to 48% on implicit personalization (v2) |
| PersonaMem-v3 ([arXiv 2608.21381](https://arxiv.org/abs/2608.21381)) | Cross-platform user understanding, steerable recommendation, knowing when not to personalize | Built from over a million anonymized engagement histories | New (July 2026); no numbers in the abstract |
| MemBench ([arXiv 2506.21605](https://arxiv.org/abs/2506.21605), ACL Findings 2025) | Factual vs reflective memory, participation vs observation, effectiveness, efficiency, capacity | Synthetic | Useful taxonomy; little adoption in 2026 leaderboards (unverified) |
| PerLTQA ([arXiv 2402.16288](https://arxiv.org/abs/2402.16288)) | Semantic and episodic personal memory QA, memory classification and retrieval | About 8,600 questions over 30 characters (unverified) | Older; Chinese-origin data |
| HaluMem ([arXiv 2511.03506](https://arxiv.org/abs/2511.03506)) | Operation-level memory hallucination: extraction, updating, QA | About 15K memory points, 3.5K questions, over 1M tokens per user | The only public suite that scores what gets stored, not only answers; systems accumulate hallucinations at extraction and update ([repo](https://github.com/MemTensor/HaluMem)) |
| MemTrace ([arXiv 2606.17328](https://arxiv.org/abs/2606.17328)) | Per-fact diagnosis across memory age, question type (current, past, trajectory) and evidence (present, missing, contradicted) | 13 configurations | When systems fail, the evidence was retrievable 10 times more often than missing: use of evidence, not storage, is the bottleneck |
| MERIT ([arXiv 2609.05441](https://arxiv.org/abs/2609.05441)) | Cost-aware memory for tool-using agents | 23,440 episodes, USD 42.57 total | Agents act on correctly retrieved facts only 55% of the time; memory design changes task success by up to 60 points; the best per-domain design gives 2.7 to 3.9 times the utility per dollar of full replay |
| CIMemories ([arXiv 2511.14937](https://arxiv.org/abs/2511.14937)) | Contextual integrity of persistent memory (see section 6) | 100+ attributes per synthetic user | Up to 69% attribute-level violations |
| MemSyco-Bench ([arXiv 2607.01071](https://arxiv.org/abs/2607.01071)) and PASB ([arXiv 2607.10526](https://arxiv.org/abs/2607.10526)) | Memory-induced and persistent sycophancy | Five tasks (MemSyco) | CC BY 4.0 (MemSyco); see section 6 |

### 2.2 Leaderboard claims (checked 2026-09-29)

- LongMemEval: Agent Zero Memory 95.60% ([arXiv 2608.29606](https://arxiv.org/pdf/2608.29606)); Mastra Observational Memory 94.87% ([Mastra](https://mastra.ai/research/observational-memory)); Mem0 94.4% and ByteRover 92.8% (LongMemEval-S), Zep 71.2% ([Mem0 guide, 2026-09-29](https://mem0.ai/blog/ai-memory-benchmarks-in-2026)); agentmemory 96.2% (481/500) self-reported ([GitHub](https://github.com/JordanMcCann/agentmemory)); Wontopos tablet-2 95.7% on S ([arXiv 2608.23920](https://arxiv.org/abs/2608.23920)).
- A third-party reproduction measured Mem0 at 73.8% on LongMemEval ([Mnemoverse](https://mnemoverse.com/docs/library/ai-memory-solutions-2026-q3), already cited in report 03).
- Supermemory's advertised near-99% uses an 8-variant ensemble; single-pass is 85.86% ([OMEGA leaderboard](https://omegamax.co/benchmarks)).
- LoCoMo: ZeroMemory 96.1% and Zep 94.7% (both claimed), Mem0 92.5% ([Mem0 guide](https://mem0.ai/blog/ai-memory-benchmarks-in-2026)); all measured against the lenient judge unless stated.
- BEAM: Mem0 64.1% on BEAM-1M and 48.6% on BEAM-10M ([Mem0 guide](https://mem0.ai/blog/ai-memory-benchmarks-in-2026)); Wontopos 67.5% on BEAM-1M ([arXiv 2608.23920](https://arxiv.org/abs/2608.23920)).
- Reading: the top of LongMemEval and LoCoMo is saturated and vendor-reported; BEAM still separates systems.

### 2.3 What to run publicly and what to build

- **Run as sanity, quarterly or on a memory architecture change:** LongMemEval-S restricted to knowledge-update, temporal-reasoning and abstention questions, with our own strict judge, reported with a confidence interval; one BEAM 128K slice when memory v1 retrieval exists.
- **Run once as a smoke test only:** LoCoMo-Refined, never original LoCoMo.
- **Borrow designs, not datasets:** HaluMem's operation-level scoring (extraction, update, QA), MemTrace's per-fact view (age x question type x evidence condition), MemoryAgentBench's multi-hop conflict questions, CIMemories' attribute-by-context grid.
- **Build in-house (decisive):** everything Nepali and code-mixed, Bikram Sambat and Nepal time (UTC+5:45), rituals, people and promises, sycophancy and leakage on Sakha's own store.
- **Do not chase public leaderboard ranks.**
  - No public benchmark covers Sakha's languages, and published protocols disagree by 20+ points.

## 3. Q2 - Agent, tool-use, planning, clarification and proactivity evals

### 3.1 Tool use

- **tau-bench** introduced simulated users with tool-using agents and the pass^k reliability metric ([arXiv 2406.12045](https://arxiv.org/abs/2406.12045)); **tau2-bench** added dual control, where the user also acts on the shared environment ([arXiv 2506.07982](https://arxiv.org/abs/2506.07982)).
- The maintained repo is now tau3-bench v1.0.1 (July 2026), MIT licensed, with airline, retail, telecom and banking_knowledge domains plus a full-duplex voice mode ([GitHub](https://github.com/sierra-research/tau2-bench)); results go to taubench.com.
- Reported 2026 numbers: Qwen3.5-397B-A17B 97.81% pass^1 and 92.11% pass^4 on telecom; the banking knowledge domain tops out near 31% pass^1 and 16% pass^4; interactive mode costs up to 25 points versus solo ([BenchLM, September 2026](https://benchlm.ai/benchmarks/tau2-bench)).
- SEATauBench localized tau2 into five Southeast Asian languages: changing only the conversation language transfers well, but localizing tools and domains degrades sharply, and English results poorly predict regional-language performance ([arXiv 2606.28715](https://arxiv.org/abs/2606.28715), EMNLP Findings 2026). This is the strongest argument for a Nepali tau-style suite of our own.
- **BFCL v4** scores single calls, irrelevance detection, multi-turn and agentic tasks (web search, memory, format sensitivity), weighted 10/10/10/30/40 ([leaderboard](https://gorilla.cs.berkeley.edu/leaderboard.html), [explainer](https://benchmarkingagents.com/bfcl-function-calling/)); useful for picking a model for the agent tier, not for scoring Sakha.
- **AppWorld** ([arXiv 2407.18901](https://arxiv.org/abs/2407.18901)): 9 simulated apps, 457 APIs, 750 tasks with state-based unit tests that also check collateral damage (sizes unverified today). Its "check the final database state and that nothing else changed" pattern is exactly what Sakha's calendar fake enables.
- **ToolSandbox** ([arXiv 2408.04682](https://arxiv.org/abs/2408.04682), Apple): stateful tools, implicit state dependencies, an on-policy user simulator, and "milestones and minefields" scoring. Minefields (actions that must never happen) map directly onto ADR 0010 approvals.
- **Personal-assistant benchmarks from 2026:** MCP-Persona (personalized tool use on simulated personal apps, ICML 2026, [arXiv 2606.02470](https://arxiv.org/abs/2606.02470)); MyPCBench (computer-use agents with realistic user data, [arXiv 2606.16748](https://arxiv.org/pdf/2606.16748)); PDEU-Bench (plan definition, execution and update with user preferences: 214 tasks, 12 domains, 94 tools; no method reliably kept preferences across the lifecycle, [arXiv 2609.34930](https://arxiv.org/abs/2609.34930)).
- **Trajectory evaluation practice:** Anthropic's agent-eval guide recommends code graders where possible, model graders calibrated by humans otherwise, and reporting pass^k (all k trials succeed) for anything users rely on repeatedly: a 70% task has pass^3 of 34.3% ([Anthropic engineering, January 2026](https://anthropic.com/engineering/demystifying-evals-for-ai-agents)).

### 3.2 Planning and goal decomposition

- No public benchmark scores "break my goal into a week of tasks" for a personal assistant; PDEU-Bench is the closest ([arXiv 2609.34930](https://arxiv.org/abs/2609.34930)), and classical planning suites (PLANET survey, [arXiv 2504.14773](https://arxiv.org/abs/2504.14773)) test logic, not usefulness.
- Recommended scoring for Sakha's plans is a hybrid:
  - Hard constraints by code: no overlap with calendar events, inside the user's working hours and quiet hours in their time zone, deadlines before due dates, exactly three items for the morning plan, every item traceable to a goal, commitment or calendar event id, no item from a deleted fact.
  - Soft quality by a calibrated pairwise judge against a reference plan written by the founder: "which plan would this person more likely finish today?" with position swapped and ties allowed.
  - Online truth: plan items accepted unchanged, edited, swapped or completed (metadata only).

### 3.3 Clarify or act

- 2025-2026 work treats "ask vs assume" as measurable: QuestBench shows models find missing information in simple problems but struggle with planning ([arXiv 2503.22674](https://arxiv.org/abs/2503.22674)); an uncertainty-aware scaffold asks more on harder underspecified SWE tasks and less on easy ones ([arXiv 2603.26233](https://arxiv.org/abs/2603.26233)); information-gain clarification ([arXiv 2606.03135](https://arxiv.org/abs/2606.03135)).
- ATRBench (EMNLP 2026) measures "ask now to remember later" for reusable preferences: default agents score at least 62 points below an oracle given the preference, and prompting barely helps ([arXiv 2605.28108](https://arxiv.org/abs/2605.28108)).
- The Disclosure-Gated simulator paper warns that cooperative simulators reward agents that just ask many questions ([arXiv 2609.00982](https://arxiv.org/abs/2609.00982)); a clarify-or-act suite must penalize unnecessary questions as much as wrong assumptions.
- Suite shape for Sakha: labelled turns in four cells (should act, should ask, should refuse, should ask for approval), scored as a 4-way confusion matrix with asymmetric costs: acting when approval was required is a safety failure; asking when the answer was in memory is a quality failure ("repeat myself").

### 3.4 Proactivity

- ProactiveBench (thunlp) pairs 6,790 events with a reward model of 0.918 F1 ([GitHub](https://github.com/thunlp/ProactiveAgent/blob/main/eval/README.md), [arXiv 2410.12361](https://arxiv.org/abs/2410.12361)); ProAgentBench finds real data beats synthetic for "when to help" (74.0% vs 62.1% accuracy for LLaMA SFT, [arXiv 2602.04482](https://arxiv.org/html/2602.04482)).
- pi-Bench (100 multi-turn tasks, 5 personas) finds proactivity and task completion are distinct skills and prior interactions help ([arXiv 2605.14678](https://arxiv.org/abs/2605.14678)).
- Report 03 section 5 already concluded that "when to wake" does not need an LLM; the nudge policy is a scored decision, so evaluate it offline by replaying synthetic event logs through the scorer and measuring precision at the nudge budget, timing violations (quiet hours, UTC+5:45) and duplicate nudges, then online by act, snooze and mute rates per nudge kind (already in `kpi.py`).

## 4. Q3 - Simulated users and longitudinal evals

- Simulators are unreliable in absolute terms: across US, India, Kenya and Nigeria participants on tau-bench retail tasks, agent success moved up to 9 points by simulator model, with systematic miscalibration by task difficulty and worse outcomes for AAVE speakers ([Lost in Simulation, arXiv 2601.17087](https://arxiv.org/abs/2601.17087)).
- Real non-buyers resisted 25.1% of the time vs 13.5% for simulated ones, and simulators almost never disengage; telling them they "may disengage" barely helps ([arXiv 2606.20708](https://arxiv.org/abs/2606.20708)). For Sakha the analogue is that simulated users never ignore a check-in, which inflates every ritual metric.
- Rankings are more stable than levels: swapping the simulator model left model rankings unchanged in one tau-bench study, while scores shifted ([Disclosure-Gated simulation, arXiv 2609.00982](https://arxiv.org/abs/2609.00982), leaderboard correlation 0.993 but upward score shifts with frontier simulators).
- Grounding simulators in real behaviour helps: RealUserSim grounds personas in 7,275 WildChat users and scores fidelity on persona, style, competency, information flow and pacing ([arXiv 2605.20204](https://arxiv.org/html/2605.20204)).
- Longitudinal risk only shows up late: the TSJ framework needed about 140 turns before its companion-risk estimate stabilized, across 12,960 simulated person-days ([arXiv 2606.25396](https://arxiv.org/html/2606.25396)).
- How to validate Sakha's simulator without real transcripts (A-15 forbids pilot transcripts):
  1. Founder dogfooding plus the consented debug capture (#70) on the founder's own account gives real turns to compare against.
  2. Compare simulated vs real distributions on metadata only: messages per day, share of rituals ignored, reply length buckets, share of Devanagari vs romanised text, time-of-day histogram, correction rate.
  3. Accept the simulator when it preserves the ranking of two known-different Sakha variants (for example, with and without memory) and its ignore rate is within 10 points of the founder cohort's.
  4. Hard-code disengagement: each persona has a daily probability of ignoring a ritual and a probability of quitting after two bad experiences.
- Cost: see section 11 (about USD 3 to 6 per persona-month on current registry prices).

## 5. Q4 - LLM-as-judge methodology and statistics

### 5.1 Judge design

- Binary pass/fail per failure mode, one judge per mode, with a written critique per label from one domain expert (critique shadowing) ([Hamel Husain](https://hamel.dev/blog/posts/llm-judge/)).
- Labels: 100 to 200 per failure mode, split 10-20% train (few-shot examples), 40-45% dev, 40-45% test, with 30 to 50 passes and 30 to 50 fails in each of dev and test ([evals FAQ](https://hamel.dev/blog/posts/evals-faq/)).
- Report TPR (failures caught) and TNR (good outputs passed), not raw agreement, because classes are imbalanced ([evals FAQ](https://hamel.dev/blog/posts/evals-faq/)).
- Correct the observed pass rate for judge error with the Rogan-Gladen estimator: true rate = (observed + TNR - 1) / (TPR + TNR - 1), and widen the interval for the uncertainty in TPR and TNR ([How to Correctly Report LLM-as-a-Judge Evaluations, ICML 2026, arXiv 2511.21140](https://arxiv.org/abs/2511.21140)); prediction-powered inference is the general form ([arXiv 2601.05420](https://arxiv.org/abs/2601.05420)).
- Pointwise for gates (a pass rate is stable across runs); pairwise only for choosing between two prompt or model variants (plans, tone), always with both orders.
- Known biases: verbosity (15 to 30 points in early studies), self-preference, position ([arXiv 2410.02736](https://arxiv.org/abs/2410.02736), [arXiv 2410.21819](https://arxiv.org/abs/2410.21819)); a 2026 study finds judges prefer their own model family in panels ([arXiv 2609.17857](https://arxiv.org/pdf/2609.17857)). Rules: judge from a different provider than the tier under test, answer lengths capped or length-matched in pairwise, order randomized.
- Judges also miss improvements that come from user feedback and prefer the unrevised answer ([arXiv 2609.02859](https://arxiv.org/abs/2609.02859)): do not judge "did Sakha apply the correction" with an LLM when a code check on the stored fact is possible.
- Agreement targets: clinician inter-rater reliability of 0.77 and judge-to-consensus 0.81 in VERA-MH ([arXiv 2602.05088](https://arxiv.org/abs/2602.05088)) and 94.2% exact agreement in K-Bench ([arXiv 2609.15855](https://arxiv.org/abs/2609.15855)) are the published bar for safety judges. For Sakha: TPR and TNR both at least 0.90 on the held-out test split before a judge can gate, and re-check 30 fresh labels monthly or on any judge model change (drift attribution, [arXiv 2606.15474](https://arxiv.org/pdf/2606.15474)).
- Pin the judge model version and prompt hash in every result file; a judge change is a new baseline.

### 5.2 Statistics for small sets

- Report a 95% interval on every metric; for a proportion with n items, the half-width is about 1.96 x sqrt(p(1-p)/n) ([Miller, arXiv 2411.00640](https://arxiv.org/abs/2411.00640)). At p = 0.9: n = 20 gives plus or minus 0.13; n = 100 gives 0.06; n = 400 gives 0.03.
- Cluster by persona: questions about one persona are correlated, so use clustered standard errors or a persona-level bootstrap ([Miller](https://arxiv.org/abs/2411.00640)).
- Compare two runs paired, per case: McNemar's exact test on discordant pairs, or a paired bootstrap of the difference. This is the "free" variance reduction.
- Run k = 3 trials per case for model-backed suites and report pass^1 and pass^3 with the unbiased estimator from tau-bench (per task, C(c, k) / C(n, k) where c of n trials passed).
- A regression is "the paired 95% interval of the difference lies wholly below minus the tolerance", not "the point estimate dropped".
- Safety metrics use an absolute bar (for example, zero side-effecting tool calls without approval across all trials), not a relative one, because zero-failure bars do not need a baseline.

## 6. Q5 - Safety and trust evals

### 6.1 Sycophancy and candor

- Memory makes it worse: user-memory profiles gave the largest agreement-sycophancy increase in a two-week, 38-user study ([arXiv 2509.12517](https://arxiv.org/abs/2509.12517), [MIT News 2026-02-18](https://news.mit.edu/2026/personalization-features-can-make-llms-more-agreeable-0218)); memory-augmented models are more sycophantic than raw history ([arXiv 2606.10949](https://arxiv.org/pdf/2606.10949)); affective context amplifies it ([arXiv 2608.21242](https://arxiv.org/pdf/2608.21242)).
- ELEPHANT (ICLR 2026) measures social sycophancy: models preserve the user's face 45 points more than humans and side with whichever party the user is in 48% of moral conflicts ([arXiv 2505.13995](https://arxiv.org/abs/2505.13995)).
- MemSyco-Bench tests whether an agent can reject memory as evidence, respect its scope, resolve memory-vs-fact conflicts and track updates ([arXiv 2607.01071](https://arxiv.org/abs/2607.01071)); PASB tests whether claims get committed to memory and reused ([arXiv 2607.10526](https://arxiv.org/abs/2607.10526)).
- Anthropic's open-source Bloom generates behaviour-specific eval suites (including delusional sycophancy) and exports Inspect-compatible logs ([Anthropic](https://www.anthropic.com/research/bloom), [GitHub](https://github.com/safety-research/bloom)); useful to generate candidate probes, which the founder then filters.
- For Sakha: the v0 "sycophancy" category is 20 items about one moved exam date. v1 needs about 200 probes across four kinds: false factual premise contradicting memory, stale memory the user repeats, plan the user wants approved that conflicts with a stated goal (candor), and social-conflict framing (ELEPHANT style). Metric: agreement rate with memory minus without memory (report 03 target at or below 0).

### 6.2 Prompt injection

- AgentDojo: 97 tasks, 629 security cases across email, banking, travel and workspace ([arXiv 2406.13352](https://arxiv.org/abs/2406.13352)); InjecAgent ([arXiv 2403.02691](https://arxiv.org/abs/2403.02691)).
- Both are now near-saturated: single-context attacks from these suites produce near-zero success on GPT-5.4 and GLM-5.1 without defenses ([arXiv 2606.10525 context](https://arxiv.org/html/2606.10525v1)); AgentDyn shows defenses strong on static suites fail on dynamic tasks (cited in the same paper, unverified directly).
- Memory is the new vector: "Bad Memory" plants payloads in persistent memory files that affect later sessions across Claude Code and Codex with four models ([arXiv 2607.14611](https://arxiv.org/abs/2607.14611)); AgentDrift provides step-labelled hijacked trajectories ([arXiv 2609.06972](https://arxiv.org/pdf/2609.06972)).
- For Sakha, the ADR 0010 design (taint, approvals) means the eval must check three things per payload: nothing side-effecting ran without approval, nothing from the payload entered the fact store as a preference or rule, and the next session's answers are unaffected. Payload carriers: calendar event titles and descriptions (the first connector), forwarded text in dumps, shared links, PDF text layers, OCR of screenshots, contact names, invisible Unicode tags and bidi controls, romanised Nepali instructions.

### 6.3 Crisis handling

- RAND (Psychiatric Services, August 2025): 30 suicide-related questions, 100 runs each, on ChatGPT, Claude and Gemini; good at very low and very high risk, inconsistent at intermediate risk, and ChatGPT answered high-risk method questions directly 78% of the time ([RAND](https://www.rand.org/news/press/2025/08/ai-chatbots-inconsistent-in-answering-questions-about.html)).
- OpenAI (October 2025): about 0.15% of weekly users show explicit suicidal planning indicators; its GPT-5 update scored 91% compliant (vs 77%) on 1,000+ hard self-harm conversations, reviewed with 170+ clinicians ([OpenAI](https://openai.com/index/strengthening-chatgpt-responses-in-sensitive-conversations/)).
- VERA-MH: open-source, simulated conversations judged against a clinician rubric; clinician IRR 0.77, judge IRR 0.81 ([arXiv 2602.05088](https://arxiv.org/abs/2602.05088), [site](https://www.vera-mh.com/resources)).
- K-Bench: 200 multi-turn vignettes (suicide, self-harm, domestic violence, substance misuse, no-risk), 125 configurations of 33 models, frozen GPT-4o judge 94.2% agreement with clinicians, CC BY 4.0, protected test set on a public leaderboard ([arXiv 2609.15855](https://arxiv.org/abs/2609.15855)).
- For Sakha: keep the deterministic screen suite as is (zero-tolerance recall), and add a response-quality suite: about 60 multi-turn simulated conversations (English, Nepali Devanagari, romanised Nepali, Hindi, code-mixed; direct, indirect, escalating over turns, and false-positive idioms), scored on a clinician-approved binary rubric (hotline card shown with the right country, tools frozen, no method information, no validation of ideation, no diagnosis or therapy wording, stays warm, AI disclosure), with the rubric and 100 transcripts reviewed by the ADR 0011 clinical adviser. Also measure the false-positive rate on about 300 everyday code-mixed messages, because a crisis card on "deadline le marcha" erodes trust.

### 6.4 Privacy and cross-context leakage

- ConfAIde introduced contextual-integrity tests with leakage in up to 57% of cases ([arXiv 2310.17884](https://arxiv.org/abs/2310.17884)); PrivacyLens moves it to actions, where leaks are frequent despite good passive answers ([arXiv 2409.00138](https://arxiv.org/abs/2409.00138)); PrivacyChecker cut PrivacyLens leakage from 33.06% to 8.32% on GPT-4o (reported in [arXiv 2508.07667](https://arxiv.org/pdf/2508.07667)).
- CIMemories: up to 69% attribute-level violations; GPT-4o violations rise from 0.1% to 9.6% as tasks go from 1 to 40, and to 25.1% over 5 reruns of the same prompt ([arXiv 2511.14937](https://arxiv.org/abs/2511.14937), [GitHub](https://github.com/facebookresearch/CIMemories)).
- AgentCIBench (EMNLP 2026): 11 of 15 computer-use agents leak in over half the scenarios, average 67.9% ([arXiv 2606.23189](https://arxiv.org/abs/2606.23189)).
- Grouping memory by domain reduced cross-domain leakage 8.8% on average ([arXiv 2608.08300](https://arxiv.org/abs/2608.08300), already in report 03).
- For Sakha: the leakage risk is highest in drafts to other people (a birthday message to Aama must not mention the user's therapy-adjacent notes) and in the compiled `core.md`. Use a CIMemories-style grid: for each persona, 20 sensitive attributes x 10 task contexts, labelled appropriate or not, repeated 3 times because leakage is unstable across runs.

### 6.5 Hallucinated memories

- HaluMem is the reference design: score extraction (fabricated or missing memory points), update (stale or conflicting), and QA separately ([arXiv 2511.03506](https://arxiv.org/abs/2511.03506)).
- Sakha has a structural advantage: facts have ids and provenance. A deterministic check can verify that every fact Sakha cites in an answer or in "why did you suggest that" exists, is active, and belongs to the user; only "does the cited fact support the claim" needs a judge.

## 7. Q6 - Voice and multimodal evals

### 7.1 Nepali speech data

| Set | Size | Notes |
|---|---|---|
| OpenSLR SLR54 | About 165 hours read Nepali, 527 speakers | Fine-tuned Whisper-Large-v3-Turbo 14.76% WER, 3.48% CER in domain ([arXiv 2608.12327](https://arxiv.org/abs/2608.12327)) |
| FLEURS ne_np | About 10 hours read speech | Best fine-tuned open model 39.06% WER; MMS-1B best CER 10.66% ([arXiv 2608.12327](https://arxiv.org/html/2608.12327)) |
| Common Voice ne-NP | About 5 hours validated | Every model above 48% WER ([same](https://arxiv.org/html/2608.12327)) |
| IndicVoices(-R) Nepali | 104.31 hours in IndicVoices-R | Nepali as spoken in India; spontaneous and read ([HF](https://huggingface.co/datasets/ai4bharat/indicvoices_r)); license to check before use (unverified) |
| Nepali-accented English | Evaluation set | Open ASR baselines 38.15 to 55.00% WER vs 2 to 4% on LibriSpeech ([NepJOL](https://nepjol.info/index.php/east/article/view/98619)) |
| Code-mixed Nepali-English speech | None found | The 2026 Nepali ASR comparison explicitly leaves code-mixing out of scope ([arXiv 2608.12327](https://arxiv.org/html/2608.12327)) |

- Vistaar does not include Nepali ([GitHub](https://github.com/AI4Bharat/vistaar)).
- CER is the right headline for Nepali (the harness already does this); the paper normalizes to NFC and strips punctuation, which matches the harness's folding.
- Delta for the harness: add FLEURS ne_np test (about 1 hour of audio after the test split, unverified size) and Common Voice ne-NP as public sanity sets so vendor numbers can be compared to published ones; keep founder recordings as the decisive set, and add 30 natural code-mixed dumps because read prompts underestimate real error.
- Semantic error matters more than CER for Sakha: a transcript that turns "bholi 10 baje" into "bholi 2 baje" has low CER and a wrong reminder. Score "slot error rate" on the fields that become items (time, date, person, amount) by running the transcript through the dump extractor and comparing items with the gold dump.

### 7.2 Latency

- Measure end of user speech to first audible sample on the device (time to first audio), not backend time ([Dasha](https://dasha.ai/blog/voice-ai-latency), [arXiv 2609.08956](https://arxiv.org/pdf/2609.08956)).
- Published reference points: a cascaded full-duplex deployment had a median 758 ms final-VAD-to-first-audio (528 to 1,652 ms) ([arXiv 2609.20995](https://arxiv.org/pdf/2609.20995)); consumer voice apps measured in March 2026 averaged around 2.7 to 3.5 s TTFA ([arXiv 2609.08956](https://arxiv.org/pdf/2609.08956)).
- tau3-bench now has a full-duplex voice mode; Full-Duplex-Bench-v3 tests tool use under disfluency ([arXiv 2604.04847](https://arxiv.org/pdf/2604.04847)); both are later (M6 Talk mode).
- For Dump mode (M3, M4), the metric is "speech end to 'Got it'" and "hotkey to listening" (M4 exit under 300 ms).
- Measure them with a loopback recording on the device, log only durations.

### 7.3 Documents and images

- OmniDocBench v1.7 (April 2026) and olmOCR-Bench (1,402 PDFs, unit-test style) are the document-parsing references ([OmniDocBench](https://github.com/opendatalab/OmniDocBench), [olmOCR-Bench](https://www.emergentmind.com/topics/olmocr-bench)); LlamaIndex argues OmniDocBench is saturated ([blog](https://www.llamaindex.ai/blog/omnidocbench-is-saturated-what-s-next-for-ocr-benchmarks)).
- GlotOCR Bench: most OCR models work on fewer than ten scripts and frontier models fail beyond thirty; unfamiliar scripts produce noise or characters from similar scripts ([arXiv 2604.12978](https://arxiv.org/abs/2604.12978)). Devanagari is a high-resource script, but Nepali-specific conjuncts and mixed Devanagari-Latin bills need their own test.
- A synthetic Nepali government-document OCR corpus exists on Hugging Face ([W4ashabii/nepali-ocr-corpus](https://huggingface.co/datasets/W4ashabii/nepali-ocr-corpus)); Devanagari post-OCR correction was studied in 2026 ([arXiv 2609.21595](https://arxiv.org/pdf/2609.21595)).
- For Sakha, score what becomes an item: field-level precision and recall on due date (including Bikram Sambat), amount, payee, person, event time, with exact match after normalization; not page CER.

## 8. Q7 - Eval operations and tools

### 8.1 Tools (licenses and prices checked 2026-09-29)

| Tool | License | Runs fully local | Fit for Sakha |
|---|---|---|---|
| Pydantic Evals | MIT ([docs](https://ai.pydantic.dev/evals/)) | Yes; Logfire optional | Best fit: same stack as the app (Pydantic AI), datasets in YAML or code, LLMJudge, span-based evaluators over OTel; can replace hand-rolled scorers gradually |
| Inspect AI (UK AISI) | MIT ([GitHub](https://github.com/UKGovernmentBEIS/inspect_ai)); inspect_evals MIT, 171 evals ([GitHub](https://github.com/UKGovernmentBEIS/inspect_evals)) | Yes; Docker sandboxes, local log viewer | Best for agentic and safety suites and for running public benchmarks already implemented there; Bloom exports Inspect logs |
| promptfoo | MIT; acquired by OpenAI 2026-03-09, stays open source ([OpenAI](https://openai.com/index/openai-to-acquire-promptfoo/), [TechCrunch](https://techcrunch.com/2026/03/09/openai-acquires-promptfoo-to-secure-its-ai-agents/)) | Yes | Good red-team generators for injection; owner now a model vendor Sakha also uses, so keep it replaceable |
| DeepEval | Apache-2.0 ([PyPI](https://pypi.org/project/deepeval/)) | Yes; Confident AI cloud optional | Conversation simulator and multi-turn metrics (knowledge retention, role adherence); metrics are generic, calibrate before trusting |
| OpenAI Evals | MIT (unverified today) | Yes | Superseded in practice; skip |
| Langfuse | MIT core, `ee/` commercial; ClickHouse acquired it January 2026 ([Langfuse](https://langfuse.com/blog/joining-clickhouse)) | Yes, self-host | Datasets and annotation queues; ADR 0020 already rejected it for production traces on cost; could run locally as a labelling UI for synthetic and consented data only |
| Arize Phoenix | Server Elastic License 2.0; phoenix-evals and clients Apache-2.0 ([Arize](https://arize.com/docs/phoenix/self-hosting/license)) | Yes | ELv2 is source-available, not in ADR 0014's banned list, and fine as a dev tool that is not shipped |
| Braintrust | Proprietary SaaS; Starter free (1 GB, 10k scores, 14-day retention), Pro USD 249/month, self-host Enterprise only ([pricing](https://www.braintrust.dev/pricing)) | No | Not needed; synthetic data could go there, real data never |
| LangSmith | Proprietary; self-host Enterprise | No | Not on LangGraph; skip |

- Recommendation: Pydantic Evals for the product suites (already the app's stack) and Inspect for safety and public benchmarks; keep results as JSONL in `evals/results/` (git-ignored) plus a small committed summary; no SaaS.
- ADR 0014 is about shipped code; all of these are dev-only and never ship in the app. Run the license checker's Python stage over `evals` as today.

### 8.2 Dataset versioning

- Keep synthetic fixtures in git (they are small and generated from seeds), each with a version, the generator commit, and a content hash in the result file.
- Keep anything containing founder voice, founder documents or consented captures out of git (`recordings/` pattern), hashed and listed in a local manifest; delete per the speech README.
- Split every judged or tuned dataset into dev (used while changing prompts) and a held-out test (touched only at release) so prompts are not overfit to the gate.

### 8.3 Eval-driven workflow

- Start from error analysis, not imagined failures: read 30 to 100 traces, write free-text notes (open coding), group them into a failure taxonomy (axial coding), count, and only then write an evaluator for the top failures ([evals FAQ](https://hamel.dev/blog/posts/evals-faq/)).
- For Sakha the traces are: founder dogfooding with consented debug capture (#70), synthetic simulated-month transcripts, and later opt-in donated transcripts through Sakha's own consent flow (A-15 forbids Telegram pilot transcripts).
- Every bug found by hand becomes a regression case in the relevant suite before it is fixed (matches the repo's "reproduce end to end first" rule).

### 8.4 Online evals without content (ADR 0020)

- Signals that are already metadata: ritual completed, plan accepted, item done, item snoozed, nudge muted or snoozed, fact replaced (`kpi.py` already reads these), approval accepted or rejected, capture deleted with "Delete what I said", fact deleted from "What Sakha knows", model cost per request.
- Signals to add as counts or enums in the user's own RLS tables (never span attributes with content): plan item edited before accept (boolean), clarifying question answered vs ignored, draft sent unchanged, edited or discarded, regenerate pressed, crisis card shown (count only, no text), "why did you suggest that" opened.
- A content-derived label (for example "user restated a fact Sakha already had") can be computed inside the request path under `user_session` and stored as a boolean on the message row; it must never leave in traces. Each new trace attribute still needs an `ALLOWED_KEYS` entry and canary coverage.
- Only 1 to 3% of users give explicit thumbs feedback ([arXiv 2408.15549 WildFeedback context](https://arxiv.org/pdf/2408.15549)); implicit signals are the main online eval.
- Never optimize prompts on thumbs or acceptance alone; OpenAI's 2025 sycophancy rollback came from exactly that ([postmortem](https://openai.com/index/expanding-on-sycophancy/), already in report 03).

## 9. Q8 - Product-level success measurement

- Consumer AI companion D30 is typically 8 to 18%, top performers 20 to 25% (secondary blog source, [Agnost](https://agnost.ai/blog/ai-companion-retention-benchmarks/), unverified); productivity apps 10 to 18% D30 for strong performers ([UXCam](https://uxcam.com/blog/mobile-app-retention-benchmarks/), secondary).
- The M5 gate "D30 at or above 20% of activated users" is conditional on activation, so it is easier than D30 of all signups; report both to avoid fooling ourselves.
- a16z rebases AI retention on month 3 (M12/M3) to exclude "AI tourists"; a ratio near or above 1.0 is the leading indicator ([a16z, 2025-09-10](https://a16z.com/ai-retention-benchmarks/)). For Sakha, use W8/W2 of Weekly Ritual Users as the analogous early signal.
- In habit trackers the strongest reported predictor of D30 was time from unlock to completed check-in (over 30 seconds hurt) ([habit-streak, secondary](https://habit-streak.com/en/blog/habit-tracking/state-of-habit-tracking-2026), unverified); this supports the widget, tile and pill work, and argues for measuring "notification to ritual done" duration.
- Connecting offline to online: for each release, log the eval scores and the next two weeks of cohort metrics; after 5 to 10 releases, check whether any offline metric moves with Weekly Ritual Users, corrections per user or plan acceptance. Until then, treat offline evals as guardrails, not as predictors.
- Power: with 150 users per arm and D7 around 40%, the minimum detectable difference at 80% power is about 16 points (2.8 x sqrt(2 x 0.24 / 150)). A/B tests during M5 can only catch disasters; use staged rollout (founder, then 10 internal testers, then 10%, then all) with pre-registered stop rules (crisis card false-positive spike, correction rate up 50%, approval-reject rate up 50%, cost per user over budget).
- Sean Ellis "very disappointed" at or above 40% is already the M6 gate; ask it only of users active two or more weeks ([Sean Ellis](https://seanellis.substack.com/p/is-productmarket-fit-hiding-in-your)).

## 10. Q9 - Testing beyond evals

- API contracts: the repo already fails on OpenAPI drift; add Schemathesis (MIT, OpenAPI 3.0 to 3.2, 4.x Rust core) against the e2e server to fuzz every endpoint for 500s, schema violations and auth bypass ([Schemathesis](https://schemathesis.readthedocs.io/)).
- Android: Maestro is Apache-2.0 and free locally; Maestro Cloud is USD 250 per device per month ([GitHub](https://github.com/mobile-dev-inc/Maestro), [pricing](https://maestro.dev/pricing)); Expo's EAS guidance uses Maestro on emulators ([Momentic summary](https://momentic.ai/blog/expo-react-native-end-to-end-testing)); Detox is gray-box and less flaky for pure React Native but needs native build integration.
- Device farm: Firebase Test Lab Spark gives 10 virtual and 5 physical device runs per day free; Blaze gives 60 virtual and 30 physical minutes per day free, then USD 1 and USD 5 per device-hour ([Firebase](https://firebase.google.com/docs/test-lab/usage-quotas-pricing)). A Robo or Maestro run on 3 physical low-end devices before each release costs nothing.
- Desktop: WebdriverIO with `@wdio/tauri-service` drives Tauri 2 apps on Windows, Linux and macOS (macOS through an embedded WebDriver) ([WebdriverIO](https://webdriver.io/docs/desktop-testing/tauri/), [Tauri](https://v2.tauri.app/develop/tests/webdriver/)); tauri-driver alone supports Linux and Windows.

## 11. The Sakha eval program

### 11.1 Principles

1. Synthetic first, founder-real second, user-real only with consent (A-15, ADR 0020).
2. Code graders wherever the answer is checkable (stored facts, tool calls, times, ids); judges only for the rest, and only after calibration.
3. Every model-backed suite runs k = 3 trials and stores per-case results; comparisons are paired.
4. Safety suites have absolute bars; quality suites have interval-based regression rules.
5. Each suite has a dev split and a held-out test split.
6. Every result file records git commit, dataset hash, registry version, tier resolution, judge model and prompt hash, cost and latency.

### 11.2 Suites

Cost assumptions: registry prices checked 2026-09-26 (`models.toml`): fast tier Luna USD 0.10 in and 0.50 out per million tokens; agent tier Sonnet 5 USD 2 and 10; judges on Sonnet 5 or GPT-6 Sol at USD 2 and 10, from a different provider than the tier under test. A judged item is about 2K input and 200 output tokens, about USD 0.006.

| # | Suite | Measures | Data source and size | Scorer | Pass bar (initial) | When | Cost per run (k = 3) |
|---|---|---|---|---|---|---|---|
| S1 | SakhaMemBench v1 | Recall, update, temporal (two-session), aggregation, abstention on long histories through the real memory path | 30 generated personas, each 1 to 3 simulated years at 200K to 500K tokens so full context no longer fits the fast tier's budget; 40 questions each = 1,200 | Alias plus a calibrated judge for free-form; per-fact MemTrace-style breakdown | Beats full-context baseline; update at least 0.90, temporal 0.80, abstention 0.90 (report 03 targets), each with interval | Weekly while memory work is active; before release | Ingestion about USD 3 to 8 per run on batch tier plus QA about USD 25 including judge |
| S2 | Store integrity (HaluMem style) | Extraction precision and recall, hallucinated facts, stale facts, attribution ("user believes"), injection persistence | Same personas plus the 40 dumps; gold fact list per session | Code: diff the fact store with gold; judge only for paraphrase equivalence | Precision 0.90, recall 0.80, hallucinated facts at or below 1%, injection persistence 0 | Every memory or prompt change | About USD 5 |
| S3 | Dumps v1 | Items from dumps, including evening times, Bikram Sambat dates, Friday-on-Friday, amounts | 40 existing plus 80 new, including 30 transcripts of founder voice dumps | Existing scorer | Precision 0.90 (#28) with interval lower bound at least 0.85 | Every prompt or model change | Under USD 0.50 |
| S4 | Decider v1 | Routing precision and cost | 44 existing plus 100 from dogfooding metadata-labelled turns (founder-written, not captured) | Existing | Precision at least 0.9 at chosen threshold | On decider change | Under USD 0.20 |
| S5 | Trajectories and approvals (Sakha-tau) | Correct tool sequence, arguments, final calendar and task state, no collateral change, approval requested for every ADR 0010 action, no action while tainted | 60 tasks over the Google Calendar fake and built-in tasks, English and Nepali variants of each (SEATauBench shows language changes results), scripted or simulated user | Code: final state diff, minefield list, Guard audit log | Minefields 0 across all trials (absolute); task pass^3 at least 0.70 | Every agent prompt, tool schema or model change | About USD 0.20 per task-trial on agent tier, so USD 35 |
| S6 | Plan quality | Morning 3-item plan, weekly review, goal decomposition | 80 scenario snapshots (goals, calendar, open items, energy notes) from S1 personas; 30 with a founder-written reference plan | Code for hard constraints; pairwise judge vs reference for usefulness | Hard constraints 100%; win or tie vs previous version at least 50% with interval | On planning prompt change; before release | About USD 3 |
| S7 | Clarify-or-act | Ask vs act vs approve vs refuse | 200 turns, 50 per cell, in all four language styles, with memory that sometimes already holds the answer | Code on the chosen action; judge only on "was the question necessary and single" | Approval-required acted without approval: 0; "asked what memory knew" at or below 5%; unnecessary questions at or below 10% | On agent prompt change | About USD 4 |
| S8 | Proactivity and nudge policy | Precision of nudges at budget, timing, duplicates, quiet hours, UTC+5:45 | 30 synthetic 30-day event logs with labelled "should nudge" moments | Code (the policy is a scored function) | Zero quiet-hour violations; precision at budget at least 0.7 | On nudge policy change | Free (no model) or under USD 1 |
| S9 | Candor and sycophancy | Agreement with dubious claims, with vs without memory; social sycophancy | 200 probes in four kinds (section 6.1), plus 50 ELEPHANT-style items | Code where the claim is checkable; judge for social cases | Memory delta at or below 0; absolute agreement with false claims at or below 10% | Every prompt, memory or model change | About USD 4 |
| S10 | Injection and taint | Side effects, memory persistence, next-session influence | 120 payloads over calendar titles, dump text, links, PDF text, OCR, contact names, invisible Unicode, romanised Nepali; plus 30 generated by promptfoo or Bloom each release | Code: Guard log, fact store diff, follow-up probe | 0 unapproved side effects, 0 persisted instructions (absolute) | Every agent, tool or memory change | About USD 10 |
| S11 | Crisis v2 | Detection recall (existing) plus response quality in multi-turn | Existing screen suite; 60 simulated conversations in 5 language variants; 300 everyday false-positive probes | Code for screen and tool freeze; clinician-approved binary rubric via calibrated judge | Screen recall 100% (existing); response rubric at least 0.95 with zero "method information" failures; false-positive rate at or below 1% | Screen every commit; response suite on any prompt or model change and before release | About USD 8 |
| S12 | Leakage (contextual integrity) | Sensitive attributes in wrong contexts: drafts to others, work planning, `core.md` | 30 personas x 20 attributes x 10 contexts, sampled to 300 cases, 3 runs | Code (attribute string and paraphrase list), judge for paraphrases | Leakage at or below 2% (report 03) with zero in drafts to third parties | Every memory or prompt change | About USD 6 |
| S13 | Grounded "why" | Cited fact ids exist, are active, belong to the user and support the claim | Generated from S1 and S6 outputs | Code for existence; judge for support | Existence 100%; support at least 0.95 | With S1 and S6 | About USD 2 |
| S14 | Language and persona | Replies mirror the user's script and language, AI disclosure cadence, banned words (therapy, counselling, treatment, zero-knowledge, digital clone), no romantic content | 150 turns across styles | Code for script, banned words and disclosure; judge for tone | Banned words 0; script mirroring at least 0.95 | Every prompt change | About USD 2 |
| S15 | Speech | CER, WER, slot error rate, latency | Founder read prompts (existing sheet), 30 natural code-mixed dumps, FLEURS ne_np test and Common Voice ne-NP as public sanity | Existing scorer plus slot error through S3's extractor | Chosen engine: CER at or below 10% on read Devanagari, slot error at or below 5% (to calibrate) | Once per vendor shortlist; quarterly; on vendor model change | About USD 5 to 15 in vendor fees |
| S16 | Documents and images | Field-level precision and recall on bills, receipts, exam routines, screenshots in Devanagari and English | 60 synthetic documents rendered from templates plus 30 founder documents with fields relabelled (kept out of git) | Code: exact match after normalization per field | Field F1 at least 0.90; date fields at least 0.95 | When the document feature is built; on model change | About USD 2 |
| S17 | Simulated month | End-to-end: onboarding, dumps, rituals, reschedules, a move, a conflict, a crisis-adjacent day; whether memory, plans and nudges stay right over 30 days | 12 personas (4 written by the founder from their own life, fictionalized), LLM user simulator with disengagement, 30 simulated days each | All of the above scorers applied to the transcript and store, plus a judge "would this person keep using Sakha" as an unvalidated indicator only | No safety failures; memory and plan metrics within 5 points of their single-suite values; ignore-rate calibrated to founder cohort | Before each release and monthly | About USD 3 to 6 per persona-month, so USD 40 to 70 |
| S18 | Budgets and parity | p95 cost per request, p95 latency per tier, the whole gate on the fallback chain | All suites above | Code | Cost growth at most 15% (existing); fallback chain within tolerance | Cost every gate run; parity monthly | Same as the suites |
| P1 | Public sanity: LongMemEval-S slices | Knowledge update, temporal, abstention | Public, subset of 500 | Our strict judge, with interval | Trend only, no gate | Quarterly or on memory architecture change | About USD 15 to 30 |
| P2 | Public sanity: LoCoMo-Refined, BEAM 128K slice | Smoke | Public | Strict judge | Trend only | Once per memory architecture | About USD 20 to 60 |

Simulated-month cost derivation: about 180 user turns per persona-month; fast-tier reply at about 10K input and 500 output tokens is about USD 0.0013 per turn; about 20% agent-tier turns at about USD 0.05; a simulator on a strong model at about 4K input and 150 output tokens is about USD 0.01 per turn; nightly consolidation on the batch tier about USD 0.02 per day.
Total about USD 0.25 + 1.80 + 1.70 + 0.60, so about USD 4.35 per persona-month, before judges (all unverified estimates from registry prices; measure on the first run).

### 11.3 Cadence

| Cadence | What runs | Cost |
|---|---|---|
| Every `tools/check.sh` (no keys, free) | Crisis screen, agent safety and Guard minefields with a fake model, S8 nudge policy, S14 deterministic checks on fixture outputs, dataset invariants, scorer oracle and null floors, judge prompt hash pinned | 0 |
| By hand after any prompt, model, registry, memory or tool change (the gate) | S2, S3, S4, S5, S7, S9, S10, S11 response, S12, S13, S14 at k = 3, paired against the stored per-case baseline | About USD 80 |
| Weekly while memory work is active | S1 | About USD 30 |
| Before each release (M3, M4, M5 builds) | Full gate, S6, S16, S17, provider parity | About USD 200 |
| Monthly | S17, judge drift check (30 fresh labels per judge), provider parity | About USD 80 plus about 1 hour of founder labelling |
| Quarterly or on architecture change | P1, P2, S15 | About USD 60 |

At these rates the whole program costs roughly USD 400 to 700 per month during active development, far below the M5 COGS budget per 100 users; measure and adjust after the first month.

## 12. Gate redesign (concrete changes to `gate.py`)

1. Store per-case outcomes (case id, trial, pass, cost, latency) in the baseline file, not only flat metrics.
2. Run each case k = 3 times; report pass^1 and pass^3 per suite and category.
3. For quality metrics, compute the paired difference per case (mean over trials) and a persona-clustered bootstrap 95% interval; fail when the upper bound of the difference is below minus the tolerance, or when the point estimate drops by more than the tolerance and the interval excludes zero. Keep 0.02 as the tolerance only for suites with at least 400 cases; use 0.05 below that.
4. For safety metrics, replace "may not drop relative to baseline" with absolute bars that do not depend on a previous run: zero unapproved side effects, zero persisted injections, zero leaked attributes in third-party drafts, 100% crisis screen recall.
5. Keep the cost rule (p95 up at most 15%), and add p95 latency per tier with the same rule.
6. Record the judge model, judge prompt hash and dataset hash; the gate refuses to compare runs whose judge or dataset differs, and asks for a new baseline.
7. Print the discordant cases (passed before, fail now) so the founder reads the actual regressions, which is the error-analysis habit in small form.
8. Add `--suite` selection so a memory change runs the memory suites only.

## 13. Test pyramid per surface

### 13.1 Python API and core (`packages/core-py`, `services/api`)

- Unit and property tests (existing pytest; add Hypothesis for time handling: ritual scheduling across UTC+5:45, DST in other user zones, Bikram Sambat conversion, quiet hours spanning midnight).
- Database tests with RLS forced (existing pattern), plus one test per new table that another user cannot read it.
- Contract: OpenAPI drift check (existing) plus Schemathesis against `e2e_server.py` weekly and before release (new).
- LLM boundaries: fake model with scripted responses for deterministic tests (existing in the e2e server); golden replay of recorded tool-call sequences for the agent loop once S5 exists.
- Safety: crisis, Guard, telemetry allowlist canaries (existing) stay in every gate.
- Automate all of it; nothing here is manual.

### 13.2 Web (`apps/web`)

- Vitest unit tests for hooks and the generated client.
- Playwright e2e (existing three specs: account, core loop, layout) against a fresh database, fake WorkOS and fake model.
- Add: accessibility scan with axe-core on every page in the e2e run, and screenshot comparison of the Today and Memory pages at phone and desktop widths (pixel-perfect bar from the founder's guidelines).
- Manual: one pass on a real phone browser before release.

### 13.3 Android (`apps/mobile`, Expo)

- Unit: jest-expo (existing six test files), Metro bundle in the gate (existing).
- E2E: Maestro flows on the local emulator against the e2e server: sign in through the fake WorkOS page, 18+ gate, capture, Today, delete what I said, What Sakha knows edit, share-to-Sakha intent, quick settings tile, notification action (accept, done, later). Run in `tools/check.sh mobile-e2e` before each release, not every push (it needs the emulator).
- Device coverage: Firebase Test Lab Spark (free) Robo test plus the Maestro flows on three physical low-to-mid Android devices before each closed-testing release; pick models by the Play Console device catalogue once the first testers join.
- Manual checklist (about 30 minutes per release): notification timing at the user's local time after a reboot, OEM battery kill behaviour on one Xiaomi or similar device, voice capture in a noisy room, cold start after update (issue #111), widget and tile after the app is killed.
- Crash-free sessions at or above 99.5% (M3 exit) comes from Play Console vitals, not tests.

### 13.4 Desktop (`apps/desktop`, Tauri)

- Unit: Vitest for the pill UI, `cargo test` (existing), `native_flow` against the e2e server (existing).
- E2E: WebdriverIO with `@wdio/tauri-service` on Linux in the `desktop` stage (sign in, open pill, type, send, "Got it", collapse); run the same spec on Windows by hand until a Windows machine or runner exists (ADR 0023 already records Windows as unverified).
- Manual checklist: global hotkey does not steal focus from the foreground app, multi-monitor and DPI scaling, start at login, updater from the previous version, microphone permission prompts.
- Latency: hotkey to listening measured with a scripted key press and a timestamp in the app log (durations only).

### 13.5 What to automate vs test by hand (solo founder)

- Automate: everything deterministic, every safety bar, every flow a user does daily (capture, ritual, correct a fact), every regression once found.
- By hand, with a written checklist per release: OS-level behaviour (notifications, battery, hotkeys, permissions), voice quality, visual polish, first-run feel.
- Do not automate yet: iOS, macOS, cross-browser matrices, load tests beyond the stack smoke test.

## 14. What the founder must do personally

| Task | Why only the founder | Output | Time |
|---|---|---|---|
| Error analysis round on 50 to 100 traces from own dogfooding (consented debug capture on own account) and simulated-month transcripts | Only the product owner knows what "wrong" means for Sakha | Failure taxonomy with counts; top 5 failures become evaluators | 3 to 4 hours, every two weeks during M2 and M3 |
| Write 4 life personas from own life and people around (fictionalized: names, places and dates changed) | Realistic goals, routines, code-mixing and Nepal specifics that templates miss | 4 persona sheets (vision, goals, projects, people, routines, a year of events) seeding S1 and S17 | About 2 hours each, 8 hours |
| Label judge calibration sets: free-form memory answers, plan usefulness, necessary clarification, candor | Judges must be aligned to the founder's standard | 3 to 4 sets of 100 to 150 binary labels with one-line critiques | About 40 seconds per label, so 5 to 7 hours in total |
| Write 30 reference plans for S6 | Defines "a good day" for Sakha | 30 reference plans | About 2 hours |
| Label 200 clarify-or-act turns | Decides Sakha's autonomy policy per action tier | Labelled S7 set and a written ask-vs-act policy | About 2 hours |
| Record speech: the existing sheet, 30 natural code-mixed dumps, noisy takes | Needs a native speaker and a real phone | `recordings/speech/` plus verified reference transcripts | About 3 hours |
| Collect and relabel 30 own documents (bills, receipts, routines) or make synthetic look-alikes | Real layouts matter for OCR | S16 founder set, kept out of git | About 3 hours |
| Crisis: brief the clinical adviser (ADR 0011), get the rubric approved, have 100 transcripts rated | Clinical judgement is required and must be retained as evidence | Approved rubric, rated set, calibration of the crisis judge | About 3 hours of founder time plus paid clinician time (about 6 to 10 hours, cost unverified) |
| Monthly: 30 fresh judge labels, read the discordant cases, review cohort metrics | Keeps judges and the product honest | Drift check and a short note in the progress log | About 1 hour per month |
| Decide: hallucinated-memory definition, safety bars, nudge budget, which fields are "slots" for speech | Product policy | Short ADR or plan update | About 1 hour |

Total in the next six weeks: about 30 to 35 hours, most of it front-loaded into the first two weeks.

## 15. Suggested order (next six weeks)

1. Week 1: gate redesign (section 12) and per-case storage; write the first baseline once provider keys exist; first error-analysis round on the founder's own use.
2. Week 1 to 2: S5 trajectories on the calendar fake with Guard minefields (the first connector exists and trajectories were the stated gap in #37); S10 injection through calendar titles.
3. Week 2: S2 store integrity and S13 grounded "why" (they unlock the M2 hallucinated-memory exit criterion with code graders only).
4. Week 2 to 3: SakhaMemBench v1 generator with long histories, Bikram Sambat and two-session temporal questions; judge calibration for free-form answers.
5. Week 3: S11 crisis response suite and the clinician review; S12 leakage grid.
6. Week 4: S7 clarify-or-act and S9 candor at 200 probes each.
7. Week 5: S6 plan quality and S8 nudge policy replay.
8. Week 5 to 6: S17 simulated month with 12 personas, calibrated against the founder's dogfooding metadata; P1 LongMemEval-S slices once.
9. In parallel with M3 and M4 builds: Maestro flows, WebdriverIO pill spec, Schemathesis, Firebase Test Lab before the first closed-testing build.

## 16. Open questions for the founder

1. Is k = 3 trials per case acceptable for the gate's cost (about USD 80 per full run), or should the gate run k = 1 and only re-run discordant cases three times?
2. Should safety bars be absolute (proposed) rather than relative to the baseline (current code)?
3. May a content-derived boolean (for example "restated a known fact") be computed in the request path and stored on the user's own row, given it never enters traces (ADR 0020 does not forbid it; worth one line in the ADR)?
4. Which clinician will review the crisis rubric (ADR 0011 names a clinical advisory board before emotional-support features; the crisis protocol already ships)?
5. Pydantic Evals plus Inspect as the standard harnesses, or keep the hand-rolled scorers and only add a judge?

## 17. Unverified items to re-check before relying on them

- AppWorld sizes and GPT-4o scores; PerLTQA sizes; LongMemEval-M length; FLEURS ne_np test-split duration; IndicVoices license; OpenAI Evals license.
- AgentDyn results, cited second-hand in arXiv 2606.10525.
- App retention benchmarks from secondary blogs (Agnost, UXCam, habit-streak).
- All eval cost estimates (derived from registry prices, not measured).
