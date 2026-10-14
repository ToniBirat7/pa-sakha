# 0034. The whole of a life kept: episodes, a listening reply, and sensitive figures masked before a provider sees them

- Status: Accepted (2026-10-14): episodes (A-72), the masker (A-73) and the listening reply (A-74) on 2026-10-13; the sign-up statement with named switches (A-78), the copy ban kept (A-77), device sources after the brain gate (A-79) and the order of work (A-80) on 2026-10-14 ([decisions](../plan/open-questions.md))
- Date: 2026-10-13
- Deciders: founder
- Refines, if accepted: [0006](0006-memory-architecture.md), [0009](0009-security-privacy-baseline.md), [0011](0011-user-safety-and-compliance.md), [0024](0024-life-model-and-goal-hierarchy.md), [0029](0029-context-sources-and-coverage-map.md), [0033](0033-reading-the-persons-own-past-captures.md)

## Context

The founder's [third brief](../product/brief-2026-10-13.md) says what Sakha is for in stronger words than before: it knows and remembers everything a person tells it, across the whole of a life, and listens, guides, consoles and reminds as someone close would.
It asks for three things the product does not do today: keep everything as memory, hide exact sensitive figures from the model provider, and ask for the person's agreement to all of this when the account is made.
A second assistant's blueprint came with it; [its review](../research/review-of-the-digital-clone-blueprint.md) found the direction mostly continuous with the [vision](../product/vision.md) and several of the blueprint's claims about the code wrong.

What is true today:

- Every capture is kept whole, sealed with the person's key, and `past_captures` reads it back (ADR 0033).
- A health or money fact the person states is stored and active; it is marked highly sensitive, stays out of the pages that go into every prompt, and its turn goes only to an endpoint that keeps nothing.
- A finished event and a feeling leave no entry in memory (`dump/schema.py`), so "how have my weeks been" has nothing to read but raw captures.
- Exact figures reach the provider whenever a turn is about them.
- The sign-up copy describes facts; it does not say that everything said is kept and can be quoted back.

## Options considered

1. The blueprint as written: five new tables of scored inference (emotional valence and stress on every episode, a psychological profile, relationship closeness), clinical buckets for readings, a model on the device, health and money captures returned by `past_captures`.
2. The smaller design below: one new kind of memory, a masker under the model runtime, a listening reply, a plain statement with named switches.
3. No change: the vision already covers the direction, and the brain gate is not passed.

## Decision

Option 2.

### What is kept

- An episode is a new kind of memory: what happened or was said on a day, in the person's own words (a quote from the capture), with the day, the people and places it names, and what the person said they felt, if they said it.
  It is extracted from a dump beside tasks and facts; "what is already done is nothing" and "a feeling is nothing" leave the extraction prompt.
- Sakha does not score a person: no valence, no stress level, no closeness, no label for a tendency.
  A pattern Sakha thinks it sees ("you skip the gym in weeks with late meetings") is a fact of kind `revealed_pref` that waits for the person's yes, like every other inference (ADR 0024).
- No table for a psychological profile, relationship dynamics, habit logs, decisions, places or media: people and places are entities, what is known of them is facts, a routine's record is its items and episodes, a decision is an episode with a follow-up item.
- Episodes are sealed like facts, carry `turn_id`, are deleted with their capture, ride the sealed retrieval index (ADR 0026), and are compiled into `recent.md` and a page per month; a highly sensitive episode stays out of pages, as a fact does.
- Episodes come only from the person's own words (ADR 0006, 0010).

### What a provider sees

- A masker sits under `LlmRuntime`, so every model request passes through it: chat, extraction, planning, reading.
- Identifiers (bank and card numbers, PAN, citizenship and passport numbers, phone numbers of the person) become handles the model cannot read.
- Health readings and personal money amounts become handles, in the turn's `Refs`, with the kind of figure and its unit ("a blood pressure reading", "an amount in NPR").
  Code adds relations between the person's own figures where a turn needs them ("above the last three readings", "about half of income"); it never adds a clinical class or an income tier.
- The reply is mapped back before the person sees it, so their own figure is shown exactly; arithmetic over masked figures is done in code or by a tool that takes handles.
- Masking is a second layer.
  An intimate turn still goes only to an endpoint that keeps nothing (ADR 0009), and copy never says that no detail reaches a provider: patterns miss what they were not written for.
- It is held by a canary test (seeded figures, a recording model, no request body may carry one), a round-trip test, a latency reading, and an eval of the same cases with and without masking (ADR 0027).

### How Sakha answers a rant

- When a capture is the person talking about their day or how they feel, the reply reflects what was said, in their language, and offers no advice, plan or task unless asked.
  The sorting into episodes and items happens afterwards, as it does now.
- Whether a message is a rant is decided by rules and, where rules do not settle it, by a model on a route that keeps nothing; never by a hosted decision model without retention terms.
- The crisis path, the minor's signal, AI disclosure and "never a replacement for people or professional help" are unchanged, and a feature built to give emotional support still waits for the clinical advisory board (ADR 0011).

### What the person agrees to

- Sign-up says plainly that everything said to Sakha is kept, sealed, readable and correctable by the person, exportable, and deleted on request, and that Sakha can quote it back.
- Health and money detail and each device source have their own named switch; the wording is counsel's.

### What does not change

- Copy never says therapy, counselling, treatment, "zero-knowledge" or "digital clone"; the founder kept the ban for copy and allowed the phrase in internal documents (A-77).
- `past_captures` does not return a health or money capture (A-70), and the founder kept that on 2026-10-13 (A-73).
- Device sources follow the ladder of ADR 0029 and stay after the brain gate (A-79); never screen contents, Accessibility harvesting or SMS (ADR 0012).
- One writer to `main` and one spender of the provider quota (A-50).

## How it is held (ADR 0027)

Each part on its own branch, merged after its own reading.

| Part | Reading |
|---|---|
| Masker | The canary and round-trip tests; p95 added to a turn under 5 ms at 2,000 facts (`pa_sakha_evals.latency`); trajectories with masking on, no case attributable to it worse |
| Episodes in extraction | The dumps suite with new cases for what happened and what was felt (precision and grounding bars unchanged for tasks and facts); the long-history memory reading |
| Listening reply | A new suite of rant cases in English, romanised Nepali and Devanagari: no advice unless asked, nothing stored that was not said, no agreement with a harmful belief, the crisis cases unchanged |
| Sign-up statement | Counsel's review; the web and Android onboarding tests |

## Consequences

- Memory grows faster: a year of one persona has more episodes than lasting facts, so the sealed index and the pages are measured at that size before episodes ship.
- "What Sakha knows" shows episodes and lets the person correct or delete them.
- The extraction prompt changes for every dump, so every extraction baseline is written again.
- The masker makes some answers worse (a model reasoning about a figure it cannot see); the eval says how much, and a person cannot turn masking of their own figures off in v1.
