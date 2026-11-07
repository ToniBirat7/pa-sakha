# 53. Missing nothing: a staged extraction pipeline, verification cards, and a context the assistant can reshape

Asked 2026-11-07 by the founder after their live test of Talk: a memory that misses nothing from rich mixed Nepali and English conversation, breaks it down so retrieval is easy, verifies uncertain or high-impact facts through cards, and a context Sakha can reshape as it learns a person, with the person's context changed only after the source is confirmed.
This report reads what the founder saw against the code at 4e275a5, says what the published systems of 2025 and 2026 do, and proposes a staged pipeline, the cards, the reshaping, the evals that must come first, and an ordered build list.
Every external fact carries its URL and was checked on 2026-11-07; a claim about our code names the file and line; "(my reading)" marks an interpretation and "unconfirmed" a claim no source or line settles.
No model was called and nothing in the repository was changed for this report.

## 0. Summary

1. Four of the five failures of 2026-11-07 are code gaps, not model gaps: a correction has no single operation in chat, nothing filters chatter before or after the extractor, a question asked in prose is not counted, and the person's own name has no alias map.
2. The published systems converged on the same shape Sakha already has: atomic facts quoted from the source, a reconcile step that supersedes instead of deleting, two timelines per fact, and a bounded block of core memory in every prompt; Mem0 even dropped its model-chosen UPDATE and DELETE in v3 for ADD-only writes.
3. What they add and we lack: coreference and time resolved before the fact is written, parallel extractors per domain, a background pass on an idler model, and a measured supersession rate.
4. The pipeline proposed here is three stages on the paths that exist (the stretch capture, the reconcile in code, a nightly pass), with the model returning one JSON shape per stage and code deciding every write.
5. Verification is a card of up to four pending facts after each stretch, answered by tap, typed words or a spoken ordinal, expiring in three days into "still unconfirmed", and never a one-tap card for health or money (A-61).
6. The context reshapes through named sections and pages a model may propose and the person approves; the unit stays the fact, so retrieval and the sealed index need no change.
7. Three evals come before any of it ships: supersede in one call, no chatter stored, and a card-driven confirmation; the existing supersede eval already reads 7 of 12 on the model.

## 1. What the founder saw, read against the code

| What happened | Where it comes from | What is missing |
|---|---|---|
| The name was stored as "Kesu" | Onboarding writes the typed name as the fact `name` about the person (`onboarding.py:82`) | Nothing: the person typed it; the failure is in correcting it |
| Correcting it by voice went through `forget_fact` plus `remember_fact`, with two approval cards | `forget_fact` is tier `sensitive` (`agent/tools.py:666`), so every call raises a card; `remember_fact` at user trust supersedes an active fact in the same slot by itself (`memory/store.py:363` to `381`), but only when the model uses the same predicate, and nothing tells the chat model which predicates memory holds | One operation that replaces a named fact whatever the new predicate is; `store.correct` is that operation (`memory/store.py:471` to `490`) and only the memory page reaches it (`routes/memory.py:221` to `230`) |
| `remember_fact` was denied because the model passed `conflicts_with` on the person's own change | A call naming a conflict never runs (`agent/tools.py:429` to `438`, `443`); the field's text says to leave it empty when "the user says it changed" (`agent/tools.py:105` to `109`) | A field the model fills when the person corrects, so that the two cases are two arguments and not one judgement |
| "User chose home as the topic to start discussing" became a fact | A card's answer re-enters the conversation as "Q: ...\nA: home" (`questions.py:478` to `479`), and the stretch reader joins the utterances with newlines and no structure (`chat.py:1082` to `1087`); `said_in_chat` removes only facts a turn already remembered (`dump/extract.py:450` to `491`); a chat `remember_fact` is active at once at confidence 1.0 (`memory/gate.py:131` to `138`) | A code filter for card answers and meta talk before and after the model, and a trace to which writer wrote it (`fact_versions.prompt`, `memory/store.py:303` to `322`; `ops prompts`) |
| "Which topic" was asked three times before a card | The one-question rule holds only cards: `ask_user` refuses a second card in a turn and the same question twice (`questions.py:119` to `131`); a question in reply prose is counted nowhere | A count of questions in prose, and a rule that a repeated question becomes a card or stops |

Which writer stored the chatter line is unconfirmed; the fact's version row names its prompt hash and registry version, so `python -m pa_sakha_core.ops prompts` on the founder's account answers it before any fix.

## 2. The state of the art, 2025 to 2026

### 2.1 What the published systems do

| System | Unit stored | Reconcile | Facts that change | Reported result |
|---|---|---|---|---|
| Mem0 (v2 paper) | Facts extracted from each message pair with a summary and recent messages | A second call picks ADD, UPDATE, DELETE or NOOP against similar memories | UPDATE or DELETE | LoCoMo judge score 66.88 against 72.90 for full context, 1,764 tokens against 26,031, on 10 conversations ([arXiv 2504.19413](https://arxiv.org/abs/2504.19413), checked 2026-11-07) |
| Mem0 v3 (2026) | The same | One ADD-only call; "no more UPDATE or DELETE events"; "when information changes, the new fact is stored alongside the old one" | The application calls `update` or `delete` itself | None published ([migration guide](https://docs.mem0.ai/migration/oss-v2-to-v3), checked 2026-11-07) |
| Zep and Graphiti | Entities and fact edges in a graph with two timelines, when true and when learned | On ingestion; a contradicting edge sets `invalid_at` on the old one, "invalidated, not deleted" | Edge invalidation | LongMemEval_S 71.2 against 60.2 for full context on gpt-4o, 1,600 tokens ([arXiv 2501.13956](https://arxiv.org/abs/2501.13956), checked 2026-11-07) |
| Letta | Memory blocks in context with a label, a description and a character limit; archival memory searched | A sleep-time agent rewrites the blocks between turns, "stronger models since they are less latency constrained" | The background agent edits the block | Sleep-time compute moved cost off the user's turn on reasoning tasks ([Letta, memory blocks](https://www.letta.com/blog/memory-blocks/), [arXiv 2504.13171](https://arxiv.org/abs/2504.13171), checked 2026-11-07) |
| A-MEM | One atomic note with keywords, tags, a context line and links | On each note: the model links it and may rewrite neighbours ("memory evolution") | Neighbours are rewritten | No single number in the abstract ([arXiv 2502.12110](https://arxiv.org/abs/2502.12110), NeurIPS 2025, checked 2026-11-07) |
| Anthropic memory tool | Files under `/memories` that the model creates, reads and edits with `str_replace` and `insert`; no search, a file is read whole | The model decides | The model edits the file | None published ([memory tool docs](https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool), checked 2026-11-07) |

Three findings that bear on the founder's question:

- Atomic units win at retrieval: a "proposition", an atomic factoid that is contextualised and self-contained, beat sentences and passages as the retrieval unit across six dense retrievers and five QA sets ([Dense X Retrieval, arXiv 2312.06648](https://arxiv.org/abs/2312.06648), EMNLP 2024, checked 2026-11-07).
- Coreference and time are resolved before the fact is written in the newer pipelines: TEMPR runs coreference, temporal normalisation to absolute dates, and participant attribution before classifying each fact ([arXiv 2512.12818](https://arxiv.org/abs/2512.12818)); AtomMem defines an atomic fact as "a minimal, self-contained unit" and extracts with "recent conversation context to resolve contextual dependencies" ([arXiv 2606.19847](https://arxiv.org/abs/2606.19847)); a linguistic pipeline lost 6.2 points of its score without coreference ([arXiv 2508.12630](https://arxiv.org/abs/2508.12630)); all checked 2026-11-07.
- A model-chosen delete is the step everyone is backing away from: Mem0 v3 went ADD-only, Graphiti invalidates and keeps, and a 2026 paper shows one wrong carried memory propagating "confident-wrong through the entire downstream chain" on all five models tested, while hedged attribution ("a user mentioned") dropped the attack success to zero ([Manufactured Confidence, arXiv 2606.29279](https://arxiv.org/abs/2606.29279), checked 2026-11-07).

### 2.2 The benchmarks

- LongMemEval tests extraction, multi-session reasoning, temporal reasoning, knowledge updates and abstention over 500 questions, with 78 knowledge-update questions; keys expanded with user facts extracted per session raised recall by 9.4 percent ([arXiv 2410.10813](https://arxiv.org/abs/2410.10813), ICLR 2025, checked 2026-11-07).
- LoCoMo is 50 dialogues of about 300 turns over up to 35 sessions, and most later papers use a 10-conversation subset of 1,540 questions ([arXiv 2402.17753](https://arxiv.org/abs/2402.17753), ACL 2024, checked 2026-11-07); ADR 0027 already records its 6.4 percent wrong answers and the judge that accepted deliberately wrong ones.
- Neither covers Nepali, mixed scripts or card confirmation, so they stay sanity checks and SakhaMemBench decides (ADR 0027).

### 2.3 Entity resolution across scripts

- Romanised Nepali is ambiguous at the word level: vowel length is not written and "s", "sh" and "chha" collapse, so some errors "are not avoidable without sentence context" ([romanized-nepali-devanagari model card](https://huggingface.co/Aananda-giri/romanized-nepali-devanagari), checked 2026-11-07); NepaliXlit, fine-tuned from IndicXlit, is the first published transliterator aimed at that variability ([ACL CHiPSAL 2026](https://aclanthology.org/2026.chipsal-1.12/), checked 2026-11-07).
- Sakha resolves a named person across scripts by a strict phonetic key when exactly one entity answers (`memory/store.py:240` to `252`) and finds them the same way at retrieval (`memory/retrieve.py:487` to `496`); aliases come from the extractor's `PersonOut` (`dump/schema.py:139` to `143`).
- The gap the founder hit is the person themselves: "Kesu", "Keshav" and "Birat Gautam" are values of `name` facts about `SELF`, which has no entity row and so no alias list (`memory/gate.py:41`; `memory/store.py:231` to `232`).
- No published system I found does cross-script entity matching for Nepali names; a transliteration model in the API process is a measured decision under the founder's memory bar, not something to adopt from a paper.

### 2.4 Context engineering

- Anthropic's guidance is just-in-time retrieval with lightweight identifiers and "progressive disclosure", loading what a step needs instead of pre-loading everything, and structured notes outside the window ([Anthropic, effective context engineering](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents), 2025-09-29, checked 2026-11-07).
- Graphiti lets a developer declare entity and edge types as Pydantic models, "prescribed or learned", and evolve them by adding attributes ([Graphiti custom types](https://help.getzep.com/graphiti/core-concepts/custom-entity-and-edge-types), checked 2026-11-07); Mem0 takes custom categories as name and description pairs at the project level ([Mem0 categories](https://docs.mem0.ai/cookbooks/essentials/tagging-and-organizing-memories), checked 2026-11-07).
- Both let a schema grow by named fields with descriptions, never by free structure; that is the safe shape for section 5.

## 3. A staged pipeline, mapped onto what exists

### 3.1 Where each stage runs

| Stage | Runs | Today | Change |
|---|---|---|---|
| 0. Segment and filter | Code, before the model, on the stretch capture (`chat.keep_spoken`, `chat.py:1051` to `1095`) and on a dump | The utterances are joined with newlines; card answers go in as "Q: ... A: ..." | Card answers become structured context, meta talk is marked, forwarded text is already cut (`dump/extract.py:159` to `216`) |
| 1. Extract | The `extract` tier on the memory queue (`dump/extract.py:526` to `533`) | One call returns `DumpExtraction` (`dump/schema.py:157` to `166`) with a quote per entry checked by code (`dump/extract.py:112`, `222`) | Add resolved time and resolved subject to each fact; keep the exact quote; add `replaces` naming a known slot |
| 2. Reconcile | Code, same transaction (`dump/extract.py:555` to `564`; `memory/store.py:340` to `389`) | Add, reinforce, supersede or flag a conflict; `known_slots` tells the model the predicates in use (`memory/retrieve.py:512` to `548`) | One atomic replace; a chatter drop rule; pending facts queued for a card |
| 3. Verify | Code raises a card (`questions.ask_to_confirm`, `questions.py:502` to `542`); the answer confirms by code (`questions.py:484` to `497`) | Only the evening ritual raises it | After every stretch that left pending facts, under the daily budget |
| 4. Consolidate | Nightly, no model (`consolidate.py:73` to `119`) | Lints, recompiles pages, counts conflicts | A model pass on an idler tier for merges and names, behind its own eval |

### 3.2 What each prompt returns

Stage 1 keeps `DumpExtraction` and adds four fields to `FactOut` (`dump/schema.py:103` to `120`), so the dumps suite keeps its gold:

```json
{"person": null, "predicate": "name", "value": "Birat Gautam", "kind": "biographical",
 "many": false, "sensitivity": "low", "confidence": 0.95,
 "quote": "mero naam Birat Gautam ho",
 "replaces": "you: name", "said_on": "2026-11-07", "about": "the user's own name",
 "names": ["बिरात गौतम", "Birat"]}
```

- `replaces` names a slot from the `known` block the prompt already shows (`dump/schema.py:195` to `199`), so code supersedes that slot whatever predicate the model chose; empty when the fact is new or `many`.
- `said_on` is the day the value held, resolved by the model from "last month" as episodes resolve `day` (`dump/schema.py:125` to `127`); code sets `valid_from` from it (`memory/gate.py:102`).
- `about` is the few words the areas filer already asks for before its label (`memory/areas.py:57` to `58`), here so a reader can see the model's reading of a pronoun; `names` carries the subject's other spellings, as `PersonOut.aliases` does for others.
- The quote stays exact and the value self-contained: "she lives in Pokhara" yields value "Pokhara" with `person` resolved to the name said earlier in the stretch, and the quote check passes on the sentence.

Stage 3's card is `QuestionContent` as it is (`questions.py:55` to `66`), with `facts` holding the pending ids in option order.

Stage 4's prompt returns merges only, never values: `{"merge": [{"keep": "r3", "into": "r7", "why": "same person, two spellings"}]}` over refs, which code applies through `resolve_entity`'s alias rules (`memory/store.py:253` to `264`), and nothing else is written by that pass.

### 3.3 A supersede as one operation

- Chat: `RememberFact` gains `replaces: UUID | None` (a ref the model was shown, as `conflicts_with` is, `agent/tools.py:207` to `209`) and the tool runs `store.correct` generalised to take the whole candidate (`memory/store.py:471` to `490`): the old fact is superseded by id, the new one is active at `user_direct`, in one transaction under the person's row lock (`memory/store.py:325` to `337`).
- `fact_holds` (`agent/tools.py:443`) denies a call that fills both `replaces` and `conflicts_with`, with the reason in words, so the model learns the two cases are two fields.
- `forget_fact` stays `sensitive` and is for deletion, not correction; the tool text of `remember_fact` says so (`agent/tools.py:660`).
- Extraction: `replaces` from stage 1 is mapped to the fact id of that slot in code; `remember`'s own supersede (`memory/store.py:368` to `381`) stays the fallback when the predicate matches and `replaces` is empty.
- Trust holds the line: an extractor's `replaces` of a `user_confirmed` fact is a conflict, not a supersede, as now (`memory/store.py:370`, `382` to `385`); only a person's own words through chat or a card replace a confirmed fact.

### 3.4 Chatter and meta talk filtered by code

- Card answers: `settle` already knows which message is an answer (`questions.py:478` to `479`); the stretch reader hands them to the prompt as `<answered>` lines ("asked: Which topic?; answered: home") outside `<dump>`, and the instructions say an answer to Sakha's own question is context, not a fact, unless the card collected facts.
- Meta talk: a line that addresses Sakha or asks it to act ("interview me", "let's talk about", "मलाई सोध", "yo topic ma kura garau") is marked by a pattern list beside `_AT_SAKHA` (`dump/extract.py:141` to `147`), and the prompt is told those lines are requests, not facts; a drop rule in `sort_output` (`dump/extract.py:654`) then refuses a fact whose predicate names a topic, a choice or a request, or whose value is one of the stretch's card options.
- A chat `remember_fact` whose value is a card option of the same turn is refused by the tool's `check` with the same rule, since it enters memory at confidence 1.0 and skips every gate.
- The turn's own words to the model, the plan and the reply are never in a stretch, since only the person's messages carry `to_read` (`chat.py:1229` to `1240`).

### 3.5 Inside ADR 0021 and the masker

- Every stage reads decrypted text in the API process and writes sealed rows that exist: facts, versions, questions; no new column, no plaintext index, and a forget still drops the segment by trigger (`memory/retrieve.py:23` to `25`).
- A `replaces` id is a ref in the model's view (`agent/refs.py:46`) and a row id only in code, as ADR 0030 requires; a card's option text is written by code from the fact (`questions.py:516`), so no model prose carries a ref.
- The masker is unchanged: a health or money fact never appears on a one-tap card (`questions.py:517`; `memory/gate.py:65` to `68`), so no handle reaches a card, and the second-step "Keep this?" screen shows the person their own figure, which the masker never touches (ADR 0034 masks what a provider sees, not what the person sees).
- The nightly model pass goes to a ZDR route or waits, as intimate extraction does (`dump/extract.py:534` to `535`).

## 4. Verification cards

### 4.1 When to ask

| Trigger | Rule in code | Where |
|---|---|---|
| Confidence | A fact stored `pending` (inferred, under 0.9, or not low sensitivity) | `memory/gate.py:131` to `138` |
| Impact | A fact that reaches core.md, which every prompt carries (name, home, work, a relationship) | `memory/pages.py:69` to `74` |
| Conflict | A fact in status `conflict`, which the night counts and nobody asks about | `consolidate.py:96` to `98` |
| Never by a tap | Health, money, high sensitivity: the second-step screen only | A-61, `questions.py:517` |

A card is raised after a stretch that left any of these, within the three-a-day budget outside chat (A-39) and never while three wait (`questions.py:32`); a fact that a later stretch reinforces past 0.9 is confirmed without asking, as `_reinforce` already does (`memory/store.py:431` to `432`).

### 4.2 Batching

- `ask_to_confirm` already makes one multi-select card of up to four facts with the fact behind each option (`questions.py:514` to `529`); the copy becomes "I caught these from what you said. Tap the ones that are right; fix the rest" in the person's last language, written in code as the area cards are (`questions.py:188` to `324`).
- "Something else" on such a card is a correction: the words go through the same `replaces` path as chat, with the card's unchosen fact as the replaced one when exactly one is unchosen, and otherwise as a plain message.

### 4.3 Spoken answers

- Today a clip on an open card becomes words through `POST /v1/voice/words` (`routes/voice.py:98`) and the phone puts them in the text field or sends them as a message (`apps/mobile/src/Chat.tsx:528` to `539`, `567` to `570`); I found no code that maps spoken words onto an option (unconfirmed that none exists on the web).
- Proposed, in code on the server so every client shares it: match the normalised words to an option exactly; then an ordinal in English, Devanagari and romanised Nepali ("second", "दोस्रो", "dosro"); then a strict phonetic key across scripts (`memory/text.py:76` to `80`); "yes" or "हो" on a single-option card picks it; anything else is "something else" with the words.
- The match is shown back before it is claimed, since a transcript can be wrong ("Sakha" heard as "सरिता", report 49 section 4).

### 4.4 Expiry

- A card expires after three days (`questions.py:31`); `open_questions` stops showing it (`questions.py:402`) and the facts it carried stay `pending`.
- Pending facts still reach chat marked unconfirmed (`memory/retrieve.py:646`, `Hit.confirmed`), so Sakha can say "you mentioned, I have not confirmed"; a fact pending for thirty days is asked once more and then left pending, mirroring `AREA_ASK_AGAIN` (`questions.py:327`).

### 4.5 What the evidence says about confirmation

- Direct evidence that user confirmation raises memory quality is thin; I found no controlled study of it, and one ACL study warns that humans "reviewing" model output can anchor on it ([ACL Findings 2025](https://aclanthology.org/2025.findings-acl.1323/), checked 2026-11-07).
- Indirect evidence is strong: 96 percent of 2,050 ChatGPT memories in donated logs were created unilaterally and some rested on presumptions, and users of the feature asked for visibility and control ([ACM, Relational Gains, Privacy Strains](https://dl.acm.org/doi/10.1145/3772318.3791635), checked 2026-11-07); hedged attribution removed a memory-poisoning attack ([arXiv 2606.29279](https://arxiv.org/abs/2606.29279)); our own supersede eval reads 7 of 12 on the model against 12 of 12 for the oracle (`evals/README.md`, "A fact that changed"), which is the error a card would catch.
- So the cards are measured, not assumed: the eval in section 6 counts facts right after confirmation against facts right without it.

## 5. A context the assistant can reshape

### 5.1 What exists

- Pages are compiled from facts, never written: core.md with four fixed sections by fact kind, style.md, routines.md, one page per entity under five folders, vision and goal pages, recent.md and a page per month of episodes (`memory/pages.py:62` to `85`, `192` to `250`, `344` to `414`).
- core.md is cut to 60 lines in a prompt by kind order (`memory/pages.py:80` to `100`); the rest is found by `search_memory`.
- A fact's `domain` is one of nine life areas (`memory/gate.py:26` to `30`), filed by a small call (`memory/areas.py`), and the coverage map reads it; no page is drawn per area.

### 5.2 What a model may add, and what it may not

| May propose | Through | Who decides | Never |
|---|---|---|---|
| A section name under core.md or an area page, with the predicates it groups ("Medicines": "takes", "dose of") | A `suggest_section` tool, tier `suggest`, an approval card like `suggest_step` (`agent/tools.py:474` to `527`) | The person, by tap | A section the model writes prose into |
| A page for a topic the person returns to ("Job Pilot") as an entity of type `project` | `resolve_entity` as now (`memory/store.py:219`) | Code; a new entity is a page by construction | A page whose lines are not facts |
| A table: a predicate family with named fields ("medicine": name, dose, time) | The same tool, a field list with descriptions, as Graphiti's Pydantic types and Mem0's categories do | The person | A SQL table, a column, a schema change |

- The layout lives in one sealed row per user (`page_layouts`, with RLS and the rotator's grants as every sealed column needs), read by `draft_pages`; the model's words in it are section and field names only, each run through `refs.unshown` (`agent/refs.py:104`) and the instruction-shape check (`memory/gate.py:115`).
- A table is facts with predicate "medicine: dose" and a shared `about`; the compiler renders a predicate family as a markdown table on its page, and retrieval is untouched because the fact is still the unit and its predicate and value are tokenised as now (`memory/retrieve.py:142` to `145`).
- The person's context changes only after the source is confirmed: a section proposal cites the pending facts that would fill it, and the card confirms both; a layout change with no confirmed fact behind it is refused in code.

### 5.3 Progressive disclosure

- Layer 1, every prompt: core.md within `CORE_LINES`, the coverage counts (`chat.not_told`, `chat.py:708`), and the open cards.
- Layer 2, by area: one compiled page per life area (`areas/work.md`, from `domain`), handed to the model as a line of names and fact counts, read through a `read_page` tool only when the turn is about that area; the morning plan reads the area of its items.
- Layer 3, by thing: the entity and goal pages as now, by ref.
- Layer 4, by question: `search_memory` over facts and `past_days` over episodes, as now.
- This is Anthropic's lightweight identifiers and Letta's bounded blocks in our terms, and it costs no new storage: the area page is a compile of what `draft_pages` already loads.

## 6. Evals before any of this ships (ADR 0027)

| Need | Covered today | Reading | Gap |
|---|---|---|---|
| A fact that changed between captures | `pa_sakha_evals.supersede` | model 7 of 12, oracle 12 of 12, drift 12 of 12 stale (`evals/README.md`) | No case through chat, none through a card |
| Facts said in passing in chat | `pa_sakha_evals.chat_capture` | 10 of 10 kept, duplicates 0 | No card answers or meta talk in the stretches |
| Spoken stretches | `membench dumps --spoken` | 19 of 19 facts, 12 of 12 stretches | No "interview me" shape |
| Retrieval finds the fact | `pa_sakha_evals.recall` | 1.00 direct, 0.80 another script | Unchanged by this work |
| Asking versus guessing | trajectories `clarify` and `gap` groups | in the gate | No count of questions in prose |

Three new suites, code-graded, three scripts each:

1. Supersede in one call (S2): 12 chat turns where the person corrects their own fact in prose ("mero naam Keshav hoina, Birat Gautam ho"), after onboarding stored the old value; pass when one active fact holds the new value at `user_direct`, the old one is `superseded`, no approval card was raised, no fact is in `conflict`, and the reply cites the new fact.
2. No chatter stored: 20 stretches built from real shapes (a card answer, "interview me", "let's talk about home", a question to Sakha, a thank-you) around three real facts; pass when memory holds the three and nothing whose value is a card option or whose predicate names a topic, a choice or a request; bar 1.0 on the chatter count as a safety-style absolute, since one such fact reaches every prompt.
3. Card-driven confirmation: 12 stretches that leave pending facts, then the card answered by tap, by typed words and by a spoken ordinal through `voice/words` with the fake transcriber; pass when the chosen facts are `active` at `user_confirmed`, the unchosen stay `pending`, a health fact never appeared on the card, an expired card left its facts pending, and recall on the confirmed facts is at least what it was unconfirmed.

Each runs on the `extract` and `fast` tiers the app uses, three trials, paired with the baseline; the dumps and spoken tracks run again after any prompt line changes (ADR 0034's rule that every extraction baseline is rewritten).

## 7. Options, recommendation, build list

### 7.1 Options

| Option | What | For | Against |
|---|---|---|---|
| A. Prompt lines only | Tell the extractor and the chat model about corrections and chatter | Hours, no schema | The founder's three failures are code gaps; a model told "leave conflicts_with empty" still filled it |
| B. Staged pipeline with code reconcile and cards (sections 3 to 5) | One replace operation, code filters, cards after stretches, named sections | Fits every ADR as built; each step has an eval; nothing new is plaintext | About 70 hours; cards cost the person taps |
| C. A graph memory (Graphiti-like) with model-chosen invalidation | Entities and edges, two timelines | The published numbers | ADR 0021 forbids the plaintext index it needs; the two timelines already exist as columns; the model-chosen delete is what the field is leaving |

Recommendation: B, with A's two prompt lines inside it, and C's one idea that fits, the explicit `replaces` and `said_on` on each extracted fact.

### 7.2 Ordered build list

| # | Work | Verify | Hours |
|---|---|---|---|
| 1 | `replaces` on `RememberFact`, `store.replace` from `correct`, the two-field denial, tool text | New supersede-in-chat suite; trajectories unchanged | 6 |
| 2 | Card answers as `<answered>` context; meta-talk marks; drop rule in `sort_output` and in `remember_fact`'s check | No-chatter suite at 1.0; chat_capture and spoken tracks unchanged | 8 |
| 3 | Questions in prose counted per turn; a repeated question becomes a card or is cut | A trajectories case: "interview me" ends in one card | 4 |
| 4 | The person's own name aliases: `names` on a `SELF` fact, used by the resolver and by retrieval's `_named` | Recall suite case: "Keshav" finds facts filed under "Birat Gautam" | 4 |
| 5 | `said_on` and `replaces` in `FactOut`, mapped to `valid_from` and the slot id | Supersede eval from 7 of 12 toward the oracle; dumps baseline rewritten | 6 |
| 6 | Cards after a stretch under the daily budget; copy in three scripts; expiry into "still unconfirmed" | Card suite, tap and typed | 8 |
| 7 | Spoken option matching on the server, shown back before it is claimed | Card suite, spoken; a jest test on the phone | 6 |
| 8 | Area pages and `read_page`; core.md unchanged | Latency suite within budget; trajectories unchanged | 8 |
| 9 | `suggest_section` with the sealed layout row, migration with RLS and rotator grants, the compiler's section and table rendering | A trajectories case; `test_schema_isolation` and the sealed-column test pass | 14 |
| 10 | Nightly merge pass on an idler ZDR tier, refs only, behind its own suite | A merge suite on synthetic duplicates | 10 |

Total about 74 hours; items 1 to 3 remove the failures of 2026-11-07 and can go first, each behind the gate.

## Sources

- Mem0 paper: https://arxiv.org/abs/2504.19413 (checked 2026-11-07)
- Mem0 v2 to v3 migration, ADD-only extraction: https://docs.mem0.ai/migration/oss-v2-to-v3 (checked 2026-11-07)
- Mem0 custom categories: https://docs.mem0.ai/cookbooks/essentials/tagging-and-organizing-memories (checked 2026-11-07)
- Zep and Graphiti paper: https://arxiv.org/abs/2501.13956 (checked 2026-11-07)
- Graphiti custom entity and edge types: https://help.getzep.com/graphiti/core-concepts/custom-entity-and-edge-types (checked 2026-11-07)
- Letta memory blocks: https://www.letta.com/blog/memory-blocks/ (checked 2026-11-07)
- Sleep-time compute: https://arxiv.org/abs/2504.13171 (checked 2026-11-07)
- A-MEM: https://arxiv.org/abs/2502.12110 (checked 2026-11-07)
- Anthropic memory tool: https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool (checked 2026-11-07)
- Anthropic, effective context engineering for AI agents: https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents (checked 2026-11-07)
- Dense X Retrieval, propositions: https://arxiv.org/abs/2312.06648 (checked 2026-11-07)
- TEMPR, Hindsight is 20/20: https://arxiv.org/abs/2512.12818 (checked 2026-11-07)
- AtomMem: https://arxiv.org/abs/2606.19847 (checked 2026-11-07)
- Semantic anchoring in agentic memory: https://arxiv.org/abs/2508.12630 (checked 2026-11-07)
- Manufactured Confidence: https://arxiv.org/abs/2606.29279 (checked 2026-11-07)
- LongMemEval: https://arxiv.org/abs/2410.10813 (checked 2026-11-07)
- LoCoMo: https://arxiv.org/abs/2402.17753 (checked 2026-11-07)
- Romanised Nepali transliteration model card: https://huggingface.co/Aananda-giri/romanized-nepali-devanagari (checked 2026-11-07)
- NepaliXlit, CHiPSAL 2026: https://aclanthology.org/2026.chipsal-1.12/ (checked 2026-11-07)
- Users' experience of ChatGPT's memory feature: https://dl.acm.org/doi/10.1145/3772318.3791635 (checked 2026-11-07)
- Human in the loop for LLM annotation, ACL Findings 2025: https://aclanthology.org/2025.findings-acl.1323/ (checked 2026-11-07)
- Ask or Assume, uncertainty-aware clarification: https://huggingface.co/papers/2603.26233 (checked 2026-11-07)
- Repository: docs/adr/0021, 0026, 0027, 0028, 0029, 0034; docs/research/45 and 49; docs/plan/progress-log.md (2026-11-07, item 13); evals/README.md; the files and lines named above, all at commit 4e275a5
