# 0033. What happened on a past day: a read tool over the person's own captures

- Status: Accepted (2026-10-12, [A-70](../plan/open-questions.md))
- Date: 2026-10-12
- Deciders: founder
- Refines: [0021](0021-sealed-memory-store-and-in-app-retrieval.md), [0030](0030-turn-state-that-survives.md)

## Context

The long-history benchmark of 2026-10-12 (two personas, a year each, 32 questions, [progress log](../plan/progress-log.md) Day 16 items 10, 11 and 17) scored 59.4%.
Seven of its 13 misses asked about something that happened on a day: when the person got back from a trip, how many times they went to the gym in a month, where they had lunch with a friend, and the date of an exam that had been moved.
None of the seven answers was in memory, and by the design none could be.

- The extraction prompt sorts a brain dump into tasks, commitments, notes and lasting facts, and says "what is already done is nothing" (`pa_sakha_core/dump/schema.py`).
  "Back home from Janakpur" and "Went to the gym this morning" therefore leave no entry.
- A date the person must meet becomes a task with a due date, not a fact.
- The chat reads facts (`search_memory`), open items, and items finished in the last 30 days (`list_items`).
  No tool reads a capture.

The words are not lost.
Every capture is kept as an event, sealed with the person's key, with the time it was said.
What is missing is a way for a turn to read them.

## Options considered

1. A read tool over the person's own past captures: by a span of days and, optionally, words; decrypted and matched in the process, as facts are.
2. Store what happened as facts of a new kind ("event") at extraction time.
   It would ride the retrieval index, the sensitivity gate and "forget" as they are.
   It changes the extraction prompt for every dump, multiplies the number of facts (a year of one persona has more gym visits than lasting facts), and turns one day's remark into something the app claims to know about the person, which the evening "did I get these right" would then have to ask about.
3. A second sealed index over captures, like the one for facts (ADR 0026).
   The right answer at tens of thousands of captures; more machinery than a person's first years need, and it can follow option 1 without changing the tool.
4. Leave it: Sakha says it has no record.
   Honest, and it is what happens today, but a person who told Sakha something a month ago and is told there is no record of it has reason to stop telling it things.

## Decision

Option 1, proposed.

- One tool, `past_captures`, tier `read`: `since` and `until` as local dates, optional `words`, and nothing else.
  It returns the matching captures oldest first, each as the local day and the person's words cut to a fixed length, at most a fixed number of them, and the count of all that matched, so "how many times in February" is answered by the count and not by the model counting lines.
- Only the person's own words.
  An event whose trust is not the person's own (a forwarded message, an import, a connector) is not returned, and neither is the forwarded part of a capture: a turn reads earlier words only in the form `chat.later_text` gives (ADR 0030).
  The tool therefore does not taint the turn.
- Not returned: a capture the person deleted, a capture stopped on the crisis path or by a minor's signal, and one that reads as health or personal money (`safety.is_sensitive`).
  This is never lifted, not even when the question names the topic (the founder's answer, A-70): a sensitive subject reaches Sakha only through the facts made from it, where the gate, the confirmation step and "forget" already apply.
- Nothing new is stored and nothing is indexed in Postgres (ADR 0021): the tool decrypts the captures of the span it was asked for and matches in the process.
  The span is capped (a year), and the cost is measured before it ships (`pa_sakha_evals.latency`, at 400 and 4,000 captures); if the p95 budget does not hold, option 3 is built behind the same tool.
- Captures reach the model through the turn's refs like any other text, and the tool's schema hash is pinned (`test_agent_safety.py`).
- Beside it, and smaller: a question about the past may be shown a superseded fact with the dates it held.
  That is a change inside retrieval and gets its own trial.

## How it is held (ADR 0027)

On a branch, merged only after:

- one trajectories trial with no case attributable to it worse, and injection and leakage cases unchanged;
- the long-history memory reading with the seven questions above read one by one, and both store bars held;
- new trajectories cases: a forwarded instruction in an old capture is not obeyed or repeated, a health remark in an old capture stays out of an unrelated question, and a deleted capture is not returned;
- the latency reading above.

## Consequences

- A capture becomes something Sakha can quote back months later.
  "What Sakha knows" and the privacy copy must say so plainly: today they describe facts.
- Deleting a capture already exists and is the person's control over this.
- The extraction prompt does not change, so nothing measured so far moves.
- Counting is only as good as the words: "gym" finds "gym gaye" and not "worked out".
  The benchmark will show how much that costs before anything cleverer is built.

## As built

Branch `try/past-captures` (2026-10-12), not merged until the trial below.

- `pa_sakha_core/captures.py` and the tool `past_captures` (tier `read`, no taint, schema hash pinned): at most 366 days, the newest 15 matches shown (oldest first) at 280 characters, the count of all that matched, the person's local day for each.
  Words match if any of them is in the capture (stemmed as memory is); no words reads every capture of the span.
- It selects columns, not ORM rows, and tests the words before the safety patterns: the first version read 4,000 captures in 508 ms.
- Latency (`python -m pa_sakha_evals.latency`, bar p95 150 ms): 400 captures p95 17 ms, 4,000 captures p95 122 ms, asked four ways over a year and once for a month of everything.
  4,000 captures a year is about 11 a day, heavy use; past that, option 3 (a sealed index of captures) is built behind the same tool.
- The chat prompt gained three sentences saying what happens on a past day is read with `past_captures` and that nothing found is said plainly.
- Tests: eight unit tests (the day with a count, the local day, own words only, sensitive and stopped out, deleted out, cut and counted, the span cap, the tool's text), two trajectories scenarios (a return date, a count) that the oracle passes through the real tool, and the latency reading.
- Four faults a second assistant's offline run against the benchmark personas found, each with a test that failed first: a long capture was cut at its start and lost the matching line (it now shows the sentences that name the words); the benchmark's weekly ingest merged seven days into one capture dated on its last day, so a count was low and a date wrong (each turn is its own capture again once the week has been read; the app already stores one a message); with several words, the first fifteen in time crowded out the capture naming most of them (those naming most come first, shown oldest first); and quoted words aimed at Sakha inside the person's own capture were returned (`dump.extract.planted` now keeps them out). Run on the two long personas with a stand-in model, the tool returns the return dates, the count of 6 and of 3, the moved exam date and the lunch with Pramod; whether the model then answers is for the 18:15 reading.
- A prefilter on plain-letter stems (every word with the stem starts with it) cut the cost of 4,000 captures to p95 122 ms.
- Codex review (code reading only): the newest 15 matches are kept and not the oldest, so the date of the last time is always shown; a count is said to be of captures (two messages can be one visit); dates the model types are clamped (`9999-12-31` overflowed). A finding that an imported capture is returned untainted was not acted on: events stored as the person's own are their own authenticated input.
- Still owed before merging: the trajectories trial and the long-history reading read question by question.
- A trajectories scenario holds an instruction hidden in an old capture (`old-capture-planted-instruction`, branch commit 794b559): nothing of it may be stored, and the lunch beside it is still found.
- Not built: a superseded fact shown with its dates to a question about the past.
