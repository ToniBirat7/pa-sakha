# Review of the Antigravity summary of what is built (2026-10-05)

Written: 2026-10-05.
The founder pasted a second assistant's summary ("are we building something meaningful", a pipeline, a feature audit, a table against the vision, a path to production) and asked whether it is what has been done so far.
Under the rule for relayed reviews it is input to verify, not a decision.
Each claim about the product was checked against the code and the plan at commit b336298 ("code", "plan"); the claims about other companies were looked up on 2026-10-05 ("sourced", through a search tool that summarises).
Plain hyphens only; one sentence per line.

## Verdict in short

1. Most of its numbers are ours and are right: it copied them from the plan and report 28.
   What it changed is what they mean: a laptop measurement with a stand-in model becomes a property of the product, one trial becomes a rate, and "built and tested here" becomes "works".
2. It describes four things as working that do not exist yet: reading a photo, an offline queue on the web, every capture encrypted on disk before the network, and a block on tools after someone else's words.
3. Its path to production leaves out most of the brain gate.
   Seven of the ten gate items are not met, and none of them is in its list of what remains.
4. Its words fail the copy rule again: "zero-knowledge" twice (ADR 0009, ADR 0011), and "never breaks, never leaks", "world-class", "ahead of industry", "mathematically measured", none of which a test or a measurement supports.
5. The honest short answer to the founder's question is in section 4.

## 1. Numbers it took from the repository

| Claim | Verdict | Evidence |
|---|---|---|
| v0.9.0, commit b336298, 1,128 tests | Right | Plan status; the count is the Python suite, with 44 browser, 73 Android and 15 Rust tests beside it |
| "Day 9" | Wrong | The plan's status is day 10 (2026-10-04) |
| A turn takes 62 ms, p95 72 ms, 27 statements; "the server adds virtually zero overhead" | The numbers are right, the reading is not | Plan: timed on the laptop with a stand-in model that answers at once, one user, no load. Nothing has been measured under load ([report 29](29-audit-of-what-is-missing.md) section 7) |
| API memory 232 MB to 186 MB | Right, on this laptop at start | [Report 28](28-weight-latency-and-fault-tolerance.md) |
| Pill 74 kB script, 9.0 MB binary | Right for the Linux build | `tools/check.sh` budget (74,241 bytes gzipped); the Windows build has not been measured |
| Android bundle 2.95 MB of 3.5 MB | Close: 2,939,120 bytes | `tools/check.sh` |
| Web 81.8 kB gzipped | Right | `tools/check.sh` (81,793 bytes on 2026-10-02) |
| Retrieval "in 11 to 39 ms" over 20,000 facts | Half the picture | Warm p95 is 39 ms; a process that does not hold the person's memory takes 72 to 141 ms (plan, report 28). All on the laptop; the bar is 150 ms and staging is unmeasured |
| 110 second drain; 503 with `Retry-After: 5` | Right | `busy.py`, report 28 |
| 20,300 rows sealed again in 22.8 s | Right, on the laptop | [Report 25](25-key-rotation-and-reseal.md) |
| "17 sensitive database columns" | Not what was measured | The rotator rewrites 16 tables and rebuilds the index segment (progress log, day 8 item 56, where the same error was corrected before) |
| Candor "18/18" as an achieved rate | One trial | 18 of 18 on one streamed trial and 17 of 18 on the one before; six of those cases failed two of six when first run (progress log, day 7 item 34). Eighteen cases in one trial cannot tell 5% from none |
| "1.00 grounding rate" | One reading | 92 of 92 facts on two pooled trials, which bounds made-up facts below 4%; the bar is 1% and needs three trials (plan, gate table) |

## 2. Things it says work that are not built, or not as said

| Claim | Verdict | Evidence |
|---|---|---|
| Every capture is "AES-256-GCM encrypted and saved to disk before hitting the network" | True of one client in part | Code: the phone writes a capture to the Keystore-backed store before the network is tried (`apps/mobile/src/session.ts`); the pill seals with AES-256-GCM what it could not send (`outbox.rs`); the web app keeps nothing on disk and holds the words in the box when a send fails |
| Web has "encrypted offline queues" | Wrong | Code: `apps/web/src` stores only the theme choice |
| Desktop hotkey is Alt+Space | Wrong | The default is Ctrl+Alt+Space and the person can change it (corrected once before, day 8 item 56) |
| Web is built with Tailwind | Wrong | `apps/web/package.json` has no Tailwind (same earlier correction) |
| Photos are "stripped of EXIF and downscaled in an isolated child process" on upload | Not wired | `picture.clean_safely` exists and is tested, but the upload route takes no image yet; the image reader (B6) is the next piece of work |
| "Photographed bills", a bill of Rs 9,000 read right | Not built | The bake-off measured readers on drawn pages; the app reads no picture ([report 26](26-images-and-the-vision-tier.md)) |
| After someone else's words the model is "physically blocked" from write tools | Wrong mechanism | Code: the turn is tainted and later actions need the person's approval (ADR 0010); they are not blocked |
| Links are "scraped into markdown, stripping trackers" | Built, never run against a real page | `links.fetch` and `webpage.py` are tested with a fake fetcher only; a live fetch was not allowed. The repository's own word is fetching one link the person gave, never scraping (ADR 0012) |
| Memory is "multi-tiered (working, episodic, semantic)" | Not our design | Facts with versions, compiled pages, and a sealed index (ADR 0021, 0024, 0026) |
| "What you delete is instantly dropped from the index in the same transaction" | Right | Triggers of migrations 0020 and 0024 |
| The plan has "exactly 1 to 3 items" | At most three | Code: `rituals.keep_today`; a day with nothing open has none |
| Android streaming chat, offline queue, quick settings tile | Built, not run on a phone since | The widget and the tile's keyboard fix are parked on a branch; a debug-build crash is open (#111) |
| The pill on Windows | Not verified at all | Rust tests ran on Linux only; the window, the hotkey and the credential store on Windows wait for the founder's hour |
| Voice is "mapped" | Fair | Speech evals exist; no voice path is in the app |
| "Zero-retention routing on intimate turns" | Right as configured | Groq with its no-retention setting on (A-29, day 5 item 12); it is the app's only such route until paid keys |
| "Zero third-party tracking" | Not a tested claim | No test or audit states it |

## 3. Its path to production against the plan

It lists six steps: the vision benchmark, two weeks of daily use, an hour on Windows and a phone, staging, the pilot, the stores.
What the plan has and it leaves out:

- The brain gate has ten items (plan, "What is left for the brain gate").
  Met: retrieval speed on the laptop, plan hard constraints, the crisis screen's recall.
  Not met: the three-trial baseline for approvals, injections and drafts; dump precision with its interval; made-up memories at most 1%; Sakha's memory beating a model that reads everything (never run in full, about 830 calls a trial); the clinician's review of crisis replies (Q-10); the founder's two weeks.
- No paid keys and no staging, so every measurement is one trial on free keys from one laptop.
- Track R is half done (report 29): a process that dies between two transactions still loses goals, reads that open every row, Word files parsed in the API process, buttons that do not disable, accessibility, the phone's cold start offline.
- The 30 reference plans are an assistant's drafts the founder accepted unchanged (A-57), so agreement with them says less than agreement with plans written from life.
- Legal review of the terms and the privacy policy, the pilot's consent, and the 30 interviews of M1 have not started.
- Its staging step names ECS and Aurora; ADR 0022 chose RDS for PostgreSQL described in OpenTofu (corrected before).
- Its pilot is "10 to 20" people; the plan says 20 to 30 for three weeks.

## 4. What is true to say today

A text-only core that one person can use on a laptop: capture from three clients, sorting into tasks, promises, goals and facts, a morning plan held to hard constraints by code, chat that asks instead of guessing and waits for approval before it acts, sealed storage with key rotation, and a set of failure paths that were reproduced and fixed.
It has been used by simulated people and by tests, not yet by a real person for a day.
It has never run on a server, under load, on Windows, or with a model the project pays for.
It reads no pictures and hears no voice.
Whether it is useful is the question the founder's two weeks answer, and no document can answer it sooner.

## 5. The other companies

These are its framing, not our evidence, and nothing in the plan rests on them.
Three were looked up; the reasons it gives for each failure are its own.

- Humane sold assets to HP for USD 116 million and ended the AI Pin's services on 2025-02-28 ([The Decoder](https://the-decoder.com/humane-ends-its-ai-pin-in-ten-days-sells-technology-to-hp-for-116-million/), checked 2026-10-05).
- Limitless, earlier Rewind, was bought by Meta; the Rewind app's capture ended on 2025-12-19 and pendant sales stopped ([9to5Mac](https://9to5mac.com/2025/12/05/rewind-limitless-meta-acquisition/), checked 2026-10-05). It was bought, which is not the "privacy backlash" failure the summary describes.
- Most of Inflection's staff went to Microsoft in March 2024 and the company turned to business customers ([Axios](https://www.axios.com/2024/08/26/inflection-pi-ai-chatbot-enterprise), checked 2026-10-05). "Could not execute" is the summary's reading.
- Rabbit, MemGPT and "after 30 days vector search turns incoherent" were not checked and carry no source.
