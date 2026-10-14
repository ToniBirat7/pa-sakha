# Review of the relayed blueprint "The Digital Clone and Lifelong Companion Engine" (2026-10-13)

Relayed AI output is input to verify, not a decision ([relayed reviews rule](review-of-antigravity-plan.md)).
The founder's own words with it are kept in the [third brief](../product/brief-2026-10-13.md).
This checks the blueprint against the repository at 3e37216, the accepted ADRs and the earlier reports, and says what the direction really changes.
Plain hyphens only; one sentence per line.

## 1. The short reading

The direction is less of a turn than the blueprint says.
Most of what the founder asks for is already the product: the [original brief](../product/brief-original.md) calls Sakha "a digital clone of the person who uses it", and the [vision](../product/vision.md) keeps "one growing model of that person's life" including "the stream of days".
What is new, and real, comes to five things.

1. What happened and how it felt is kept as memory, not only as a raw capture: today a finished event and a feeling are sorted into nothing.
2. Sensitive figures are hidden from the model provider before a request leaves the server, on top of the routes that keep nothing.
3. One plain consent when the account is made, for keeping the whole of a life.
4. Sakha listens and consoles as well as plans, which moves it further inside the companion laws that [ADR 0011](../adr/0011-user-safety-and-compliance.md) was written around.
5. What the devices saw (apps used, places, sleep) is collected earlier and more widely than "later, opt-in".

Two more are about how the work is done: where a decision model fits, and two assistants working at once.

## 2. What the blueprint says the code does today, checked

| Blueprint claim | Check against the code |
|---|---|
| The baseline "discards rants, feelings, and finished events" | Half right. The extraction prompt makes no entry of them ("what is already done is nothing", "a feeling ... is nothing", `dump/schema.py`), but every capture is kept whole as a sealed event, and [ADR 0033](../adr/0033-reading-the-persons-own-past-captures.md) reads those back. Nothing the person said is discarded |
| It "strictly locks out health and personal money" | Wrong. A health or money fact the person states is stored and active at once (`memory/gate.py`, `status_for`: the person's own words are `active`). It is marked highly sensitive, which keeps it out of the pages that go into every prompt, shows it only to a question that names it (`memory/retrieve.py`), and sends its turn to an endpoint that keeps nothing (`chat.py`, `intimate`) |
| `memory/gate.py` "forces health and money facts into pending status with high friction" | Wrong for the person's own words (see above). Pending is for a claim from someone else's content and for a model's low-confidence inference. The second confirmation step (A-39, A-61) is for a question card about a health or money fact Sakha inferred, not for what the person typed |
| `memory/retrieve.py` "suppresses sensitive facts unless the query has literal matches" | Right, and deliberate: a question about a person does not pull that person's diagnosis into the prompt |
| `memory/pages.py` excludes highly sensitive facts from `core.md` and `recent.md` | Right, and the reason stands: `core.md` is in every prompt, so what is in it goes to a provider on every turn |
| ADR 0033 "permanently blacklists health and money captures (A-70)" | Right: the founder's answer of 2026-10-12. Lifting it is a founder decision (Q-60), not a code change |
| `test_invariants.py` bans "digital clone" | Right, and so do `CLAUDE.md`, [ADR 0009](../adr/0009-security-privacy-baseline.md) and [ADR 0011](../adr/0011-user-safety-and-compliance.md). The ban is on what the product says to people, because report 08 found the phrase reads as creepy to mainstream users ([report 08 section 4](08-business-and-gtm.md)); it was never a ban on building it. Whether copy may say it is Q-58 |
| The chat prompt "restricts persona to task planning" | Overstated. The prompt answers from memory, asks, and cites; it does not refuse to listen. It has no instructions for a rant, which is the real gap |
| "Sequential baton rule; second assistant cannot write code" | Wrong. [The rules](../plan/working-with-a-second-assistant.md) already let the second assistant write offline features with tests on `codex/<topic>` branches; what it may not do is commit to `main`, call a model, or open `.env` |
| A "single-assistant lock" in `CLAUDE.md` | It is one writer to `main` and one spender of the provider quota (A-50), not one assistant |

## 3. The proposals, one by one

### 3.1 Keep what happened and how it felt

Right in aim.
The long-history benchmark already showed the cost of not doing it: 7 of 13 misses were things that happened on a day ([progress log](../plan/progress-log.md) Day 16 items 11 and 17).
`past_captures` reads the raw words back; it cannot answer "how have my weeks been since I changed jobs" without reading a year of captures in one prompt.
`episodes` was in the first memory design ([ADR 0006](../adr/0006-memory-architecture.md)) and in the vision's table ("the stream of days ... events, episodes, `recent.md`") and was never built.

What the blueprint adds that should not be built as written:

- A numeric "emotional valence (-1.00 to +1.00)" and "stress level (1 to 5)" on every episode.
  That is the app scoring a person's emotional state from their words, on every dump.
  Nothing in the product needs a number: "the person said they were exhausted" in their own words is enough to recall and to reason with, and it stays their statement and not our measurement.
  A score invites a trend line, and a trend line of someone's mood is a health inference (New York's companion law and Illinois, Nevada and Utah's limits on AI mental-health services are why ADR 0011 says "never therapy").
- `psychological_profiles` with "cognitive tendencies", "decision biases" and "stress triggers".
  An inferred psychological profile is the most sensitive thing the product could hold, and the vision says Sakha "asks before it infers anything sensitive".
  What Sakha learns about how a person works already has a home: facts of kind `stated_pref`, `revealed_pref` and `belief`, with a source, a confidence and the evening "did I get these right" (ADR 0024).
  A tendency Sakha thinks it sees is a `revealed_pref` that waits for the person's yes, like any other inference; it is not a new table and never a diagnosis-shaped label ("perfectionist anxiety").
- `relationship_dynamics` with "closeness" and "sentiment tone" per person.
  People are entities, what is known of them is facts, and `people/*.md` is compiled from those.
  A score of how close the person is to their mother is again our measurement of something they did not say.
- `habit_logs`.
  A routine is an item; whether it was done on a day is already what a completed item and a capture say.
  A count of days is a query, not a table, until a reading shows the query is too slow or too wrong.
- `decisions`, `places_visited`, `media_consumed` as tables.
  A decision is an episode with a follow-up date (an item); a place is an entity; what was watched is an episode or a note.

So: one new kind of memory (the episode: what happened, on which day, in the person's words, with the people and places it names, and what they said they felt), not five new subsystems.

### 3.2 Hide sensitive figures from the provider

Right in aim, and it fits what is there: the turn's `Refs` already swap row ids for short handles and map them back in tool arguments, and `refs.unshown` already cleans a reply.
A handle for a figure is the same mechanism.

Checked against what is known:

| Blueprint claim | Check |
|---|---|
| "Zero raw metrics leave the trust perimeter" | Cannot be promised. A masker built from patterns finds "145/95" and "Rs. 45,000"; it does not find "my sugar was one eighty", "डेढ लाख", or a figure in a photo. It lowers what a provider sees; it is not a guarantee, and copy must never say it is one (the same lesson as "zero-knowledge", ADR 0009) |
| Runs "in under 2 ms" | Not measured. It is plausible for compiled patterns over a prompt; `pa_sakha_evals.latency` measures it before anything depends on it |
| The model gets a "clinical bucket": "stage_1_hypertension", "diabetic_high" | Do not build this. It is the app's code making a clinical classification of a person's reading and handing it to a model as fact. A threshold table in our code is medical advice by another name, it is wrong for many people (pregnancy, age, a doctor's own target), and "never diagnosis" is the line ADR 0011 holds. What the model may be told is what the person said about it ("higher than usual", "the doctor wants it under 130") and how it compares with their own earlier readings, computed in code ("above the last three") |
| Money as tiers: "mid_local", "53% outlay" | The ratio is useful and safe: code computes it and passes "rent is about half of income". An income tier is a label we invent about a person; pass relations between their own figures, not a class |
| The model writes `$m1` and the server puts the figure back | Works for a figure repeated in a reply, and `refs.unshown` shows the way. It does not work for arithmetic: a model that cannot see the numbers cannot add them. Sums, differences and averages over masked figures are done in code and passed as results, or by a tool the model calls with handles |
| Identifiers (bank account, PAN, citizenship, phone) become references | Right, and the least arguable part: the model never needs them, and a reference loses nothing |
| No published study was found that measures how much answer quality is lost when figures are generalized before a model reads them | Searched 2026-10-13; what exists is vendor guides and tools that say utility is preserved ([guide](https://letsdatascience.com/news/guide-explains-five-pii-anonymization-techniques-for-llm-pip-6474ab68), [article](https://pctechmag.com/2026/06/pii-redaction-for-llms-in-2026-how-to-strip-sensitive-data-before-it-leaves-your-perimeter/)). So the cost is ours to measure: the same cases with and without masking (ADR 0027) |
| Masking replaces the need for routes that keep nothing | No. A sentence about a diagnosis with its figures masked is still a sentence about a diagnosis. Intimate turns keep going only to endpoints that keep nothing (ADR 0009, A-27, A-58); masking is a second layer |

Three things the blueprint leaves out and the design needs:

- Extraction is a model call too, so masking has to sit under `LlmRuntime`, not in `chat.py` alone; and extraction's quote check (`dump.extract.supported`) compares the model's quote with the dump, so it must compare against the masked text and then store the original span.
- A figure the person asks to see ("what was my BP on Monday") must come back exactly; that is the handle round trip, and it needs a test that the reply shows the stored figure and that no request body carried it.
- The proof is a canary test like the one that holds traces to metadata (ADR 0020): seed figures, run turns against a recording fake model, and fail if any recorded request contains one.

### 3.3 One consent when the account is made

Right, and needed whatever else is decided: the privacy copy today describes facts, and ADR 0033 already noted it must say captures can be quoted back.
It is a legal text, so its wording is counsel's (Q-1's counsel review, [report 07](07-privacy-legal-safety.md)): health data is a special category under GDPR and "sensitive personal data" under several laws, where consent must be specific and withdrawable, and a single screen at sign-up that covers everything is exactly what regulators call bundled consent.
The safer shape is the one the app half has: a plain statement at sign-up of what is kept and that the person can read, correct, export and delete all of it, plus a separate, named switch for health and money detail and for each device source, each off until turned on.
Whether the founder wants the single screen anyway is Q-61.

### 3.4 Listening and consoling

This is the part with the most legal weight and the blueprint gives it one line.

- New York's law has been in force since 2025-11-05 and California's SB 243 since 2026-01-01, the second with a private right of action and damages of at least USD 1,000 a violation; both require a published protocol for suicidal ideation and self-harm, and California's definition covers a system that gives "adaptive, human-like responses", can meet "a user's social needs" and can "sustain a relationship across multiple interactions" ([Morrison Foerster](https://www.mofo.com/resources/insights/251120-new-york-and-california-enact-landmark-ai), [Future of Privacy Forum](https://fpf.org/?p=247288); checked 2026-10-13, law-firm summaries and not the statute text).
- ADR 0011 already assumes Sakha is inside those laws and holds the baseline everywhere: 18+, AI disclosure, the crisis protocol, no romantic content, and "a clinical advisory board (including one psychologist from Nepal or India) before emotional-support features ship".
- The vision already says "Listening, reflection, crisis protocol" for v1 and "never positions itself as a replacement" for people or professional help.

So "listens and consoles" is not new scope, but two lines hold and the blueprint blurs both: Sakha is not a replacement for family, friends or a professional ("just like a family" is how it should feel, not what the copy claims), and a feature built to give emotional support waits for the advisory board.
What can be built now without crossing either: when a capture is a rant, Sakha listens first (reflects what was said, in the person's language, without advice, a plan or a task unless asked), remembers it as an episode, and keeps the crisis path exactly as it is.
That is a prompt change behind an eval with its own bars (no advice unless asked, no agreement with a harmful belief, nothing stored that was not said), and the measured candor work (report 23) already covers not flattering.

### 3.5 What the devices saw

Already researched, sourced and ordered: [report 17](17-context-sources-2026.md) section on sources, [report 20](20-client-software-2026.md) and [ADR 0029](../adr/0029-context-sources-and-coverage-map.md)'s source ladder.

| Blueprint proposal | What the reports found |
|---|---|
| Android "Digital Wellbeing (coarse screen-time categories)" | There is no Digital Wellbeing API. The route is `UsageStatsManager`, a special access the person grants in system settings: time per app, no content; Play treats the list of other apps as sensitive data and wants a prominent disclosure (report 20) |
| Health Connect: sleep, steps, resting heart rate | Workable: a permission per data type, a rationale screen showing the privacy policy, a Play declaration per type, 30 days of history unless a further permission is granted (reports 06, 17, 20) |
| Desktop "active application class monitoring" | Windows gives the foreground window with no permission; macOS needs Accessibility or Screen Recording; Wayland does not allow it by design (report 20). [ADR 0012](../adr/0012-data-sources-and-connectors.md) says never "Accessibility-API harvesting", so macOS is out unless that ADR changes |
| "Lockscreen tile" capture | The Quick Settings tile exists on the parked Android branch |
| "Places visited (coarse geofences)" | Opt-in location is in report 06's later list; background location is a restricted Play permission with its own review |
| A "local edge gate" model on the device for blurring | See 3.6 |

The vision's "never" column says "reading other apps' screens in the background" and "a surveillance recorder".
App names and time per app are not screen contents, so the proposals stay on the right side of that line, but only as sources the person turns on one by one, each summarized on the device where possible.
The order of work is the real question: surfaces are paused until the brain gate (replan of 2026-09-29), and these are surface work. Q-62.

### 3.6 The decision model

Nothing here moves what [the earlier Jev review](review-of-antigravity-jev-and-key-pool.md) and A-6 settled; the same errors come back.

| Blueprint claim | Check |
|---|---|
| Jev costs USD 0.042 per million input tokens with free output | Vendor-stated, unchanged ([report 10](10-model-registry.md); [aggregator](https://innfactory.ai/en/ai-models/typesafe-jev/), checked 2026-10-13) |
| "About 70 ms latency" | TypeSafe says 70 to 500 ms end to end; 70 is the best case. No independent evaluation was found ([FourWeekMBA](https://fourweekmba.com/ai-typesafe-jev-444x-cheaper-193x-faster-claim/), checked 2026-10-13) |
| Tier 1, hosted Jev, decides "vent or task" on "non-intimate inputs" | A rant is the intimate input. Jev publishes no retention terms (none found again on 2026-10-13), so it is `zdr = false` and never sees one. Whether a capture is a rant has to be decided by rules in our code or by a model on a route that keeps nothing |
| Tier 0, a model on the device (ModernBERT, mDeBERTa-v3 or a 0.5B Qwen through ONNX) blurs figures "before any data leaves the device" | The server already holds the plaintext (it must: memory, rituals and background work run there, ADR 0009), so blurring on the phone protects nothing the server does not already see. What matters is the hop from our server to a provider, and that is where the masker runs. An on-device model also costs what the founder's standing bar forbids: hundreds of megabytes in the app and battery on every capture (report 28) |
| Tier 2 is "Groq Qwen or GPT-OSS" for intimate turns | That is today's routing, not a new tier |
| A "proactive nudge gate, Jev calibrated P >= 0.85" | One threshold for every decision was wrong last time too: each decision gets its threshold from its own labelled cases (`llm/decisions.py`). Whether to nudge is already a decision behind the `Decider` interface with a budget of three a day |

Where a decision model can honestly help, when a key arrives (Q-15): the turn route (`needs_agent`), notify or not, and which of the non-sensitive context to load, all on text that code has already found to be non-intimate.
Where it cannot: anything about a rant, health or money, and anything that authorizes an action (that is `Guard`, deterministic, ADR 0010; the blueprint says this correctly).

### 3.7 Two assistants at once

The blueprint's role table is close to what the rules already allow, with three errors.

- It has Codex writing Alembic migrations and SQLAlchemy models. Two branches that each add the next migration number collide, and a model is where sealed columns, RLS and the rotator's grants are decided; the writer keeps migrations (rule of 2026-10-12).
- It has Claude "merge codex branch into main". The rule is cherry-pick after reproducing and running the gate, so one branch's bad commit cannot ride in.
- "Split the work equally" cannot mean equal access to the provider quota: one spender at a time, or both readings are void (Day 16 showed it).

What changes: the founder wants Codex used for a real share of the building, with task prompts written by the writer.
That needs no new rule, only a habit: every piece of work is cut into a part that needs no model (Codex, on `codex/<topic>`) and a part that needs a model or a migration (the writer).
Whether Codex may also commit to `main` on its own is Q-64; today it may only when the founder hands over (A-68).

## 4. What it gets right and is worth keeping

- The storage boundary and the inference boundary as two separate promises.
- Handles for figures that the server maps back (with the limits in 3.2).
- Devanagari digits normalized before matching (`०-९`); `memory.text.normalize` already does it for retrieval.
- Tool authorization stays deterministic code; a decision model classifies, it never authorizes.
- A rant gets a listening reply first and the sorting happens afterwards in the background: this is how capture already works (the reply does not wait for extraction).
- The roadmap's order (rules and the ADR first, then the masker, then the episode, then the decider, then the devices) is the right order.

## 5. What it would cost if built as written

- Five new tables of scored inference about a person's mind and relationships, in a product whose two accepted safety ADRs say it is never therapy and asks before it infers anything sensitive.
- A promise ("zero raw metrics leave") that one unusual sentence breaks.
- Clinical labels made by our code.
- A model on every phone.
- Surface work restarted before the brain gate, on the free keys that carry one eval run an hour.

## 6. Recommendation

Accept the direction; build the smaller design.
[ADR 0034](../adr/0034-the-whole-life-kept-and-sensitive-figures-masked.md) proposes it: episodes as the one new kind of memory, a masker under `LlmRuntime` that hides figures and identifiers and passes relations computed in code, a listening reply for a rant, a plain statement at sign-up with named switches, device sources by the existing ladder, and no change to the copy rules or to the routes that keep nothing.
The founder's decisions are Q-58 to Q-65; the order of work is the eleventh replan in the [implementation plan](../plan/implementation-plan.md).
