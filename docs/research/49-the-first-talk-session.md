# 49 - The first Talk session: what it did, what was fixed, what is still wrong (as of 2026-11-04)

Date: 2026-11-04, night.
Scope: the founder's first twenty minutes on Talk (A-99, [talk.md](../architecture/talk.md)), 21:57 to 22:17 Kathmandu time, and what followed: their account read at their request, the API's log, probes of the real model with spoken clips, and the fixes that landed the same night.
A delta on [report 48](48-live-front-background-brain-and-self-improvement.md); the plan it feeds is [the replan of 2026-11-04](../plan/replan-2026-11-04.md).
Audience: founder and engineering.
Method: the founder's messages, facts and episodes read through the app's own code on their account (nothing written), the API's journal (which holds no content), and probes of `gemini-3.8-live` and the other free Live models with clips spoken by Gemini's voice and streamed in real time.
Every external fact carries its URL and was read on 2026-11-04.
Repo facts name the commit they landed in.
"(my reading)" marks an interpretation, "(my design)" a recommendation.
Plain hyphens only; one sentence per line.

## 0. Summary

1. Talk worked as a conversation: the front answered almost every turn itself in about a second and called the brain twice, once to store a birthday.
2. Two faults in our code made it worse than the model: the chat restarted Talk at every stored turn, so each turn ran on a new Live session that remembered only the last twelve messages, and a turn's audio could be read once, so a player that opened it again got a 404 (fixed in 23da827).
3. The founder asked for the day's news and the front said it could not; the front now searches (A-100), through the one free model that answered with Google Search.
4. Nepali was written as Hindi in a few turns and answered in Hindi; the transcript is now asked for in Nepali and English, and the instruction keeps to the person's language.
5. Memory kept four facts from twenty minutes, one wrong, and both sides of a contradiction; read as one stretch, the same words give six facts, a note and three episodes, and Talk now reads them that way.
6. What is still wrong, ranked in section 5: the front sometimes says its own answer instead of the brain's, news takes about twelve seconds, the extractor still misreads a wish as a profession, the card goes to the front with its figures unmasked, and the brain's typed turns cannot search.

## 1. What happened

The founder opened Live, tapped the wave and talked for twenty minutes, in English first and then in Nepali.

| What | Count |
|---|---|
| Talk sockets opened | 18 |
| Turns the front answered itself | 27 |
| Turns the brain answered (`sakha`) | 2 |
| Turn audio opened by the phone | 21, three of them asked for again and refused |

The conversation as stored (their own account, read with the app's `chat.history`):
- They talked about their projects (Job Pilot and its scraper bottleneck, a PS project, content creation) and how they came to computer science; the front answered warmly and asked one question back each time.
- Asked to talk "in proper Nepali", the front switched at once; a short "Okay, so if" in English then went to the brain, which answered in English and asked which language they wanted.
- Asked twice for the day's news in Nepali, the front said it could not tell the latest news.
- They gave a birth year of 2070 BS and an age of 20, which disagree by seven years; the front computed 13, was told off, apologised and agreed with both.
- Three turns came back in Hindi after the transcript wrote Nepali as Hindi ("2070 साल में जन्मे थे"); the founder asked where the Hindi came from.

## 2. Faults in our code, fixed that night

### 2.1 Talk restarted at every stored turn

The chat passed the Talk pill a new session object on each render (`Chat.tsx`, an object literal in the props).
The pill's start depended on it, so each stored turn reloaded the chat, made a new object, and closed and opened Talk: a new socket and a new Live session about ten seconds after each turn's audio, eighteen in twenty minutes in the journal.
Each new session was seeded from the card, whose history is the last twelve messages, so the front kept the gist and lost the rest, including which language the person had moved to (my reading of the Nepali struggle).
Fixed: one object for the chat's life (`useMemo`), with a test that fails on the old code (23da827).

### 2.2 A turn's audio was read once

The audio route deleted a turn's pipe when it was first opened.
Android's player opened three turns again partway through (13 s after the first opening), and got a 404.
Fixed: a turn's voice is kept while it plays and 30 s after, and each opening reads it from the start (23da827).

## 3. The news, and the free models

The front had no way to the world.
Google's pricing page lists Google Search as "Supported" on the free tier of `gemini-3.8-live` ([pricing](https://aistudio.google.com/docs/pricing), read 2026-11-04), but a Live session with search as its only tool was closed with "You exceeded your current quota" on eleven of the founder's keys, and with both tools the front never searched.
The same page lists search as "Not available" on the free tier of 3.8 Flash and 3.5 Flash-Lite, which answered 429; `gemini-2.5-flash` answered with six sources in 5.9 s.
So the front has a second blocking tool, `search`, served by 2.5 Flash with Google Search (A-100, `pa_sakha_core.search`); on a spoken Nepali question it read the day's headlines in Nepali from four Nepali sites dated that day, with the first sound 12 s after the question.
What the search finds is someone else's words: the exchange is stored tainted with a clean line, so later prompts read only that a search was made (ADR 0030).

The other Live models the free keys open, on the same three spoken clips:

| Model | First audio of talk | Devanagari heard | Says `say` as written |
|---|---|---|---|
| `gemini-3.8-live` | 1.02 s | right | yes on the probe's clips (but see 5.1) |
| `gemini-3.8-live-extended-thinking` | refused: no blocking tools | | |
| `gemini-3.1-flash-live-preview` | 0.87 s | wrong ("बोलिभियामा" for "भोलि बिहान") | left one turn silent |
| `gemini-2.5-flash-native-audio-latest` | 5.97 s | right | translated it |

Of 42 free keys, 39 open a Live session; one project has no free tier for Live and two have no prepaid credit left.
A key refused at opening now rests an hour.

## 4. What memory made of it

Facts stored from the session (with what the founder said):

| Fact | Right? |
|---|---|
| working on: job pilot platform | yes |
| profession: software engineer | no: "I used to tell my friends that I want to become software engineer" |
| language preference: Nepali | yes |
| birthday 2070 वैशाख ४, birth year 2070 BS, age 20 years old | the year and the age disagree, and both are stored |

Missed: the PS project, content creation, the scraper bottleneck, two months on Job Pilot, the curiosity that led to computer science.
The per-message reader sees one utterance with no context, and skips short ones and questions by rule (A-41) (my reading of why so little came through).

The same thirty-one utterances read as one capture by the dump extractor (a dry run, nothing applied):
- facts: working on the PS project and content creation; working on Job Pilot; profession "software engineer / computer science student" (still wrong in its first half); language preference Nepali; birth year 2070 BS; birthday 4 Baisakh (the age of 20 was left out);
- a note: the scraper engine bottleneck;
- episodes: a hectic time, the curiosity about how things work, and the confusion about the age;
- a person "सरिता", which is Sakha's name as the transcript heard it.

Talk now reads a stretch this way (`chat.keep_spoken`): every twelve utterances, ten minutes after the first of a stretch, and when Talk ends; turns the brain answered keep their own capture.
The transcript is now biased to "Sakha" and "सखा".

## 5. Still wrong, ranked (my design for each)

### 5.1 The front sometimes says its own words instead of the brain's

On a spoken "born 2070, now 20" the front called `sakha` with its own answer as the argument and then said that answer, not the tool's `say` (probe, 2026-11-04).
The brain runs on the transcript, so it is not misled, but the reply stored is not what was said.
Plan: keep what the front said beside the brain's reply (the output transcript), measure the drift over a week of the founder's use (the replan's step 1.6; the API logs the share of each brain reply the front said, `chat.said_share`, since the same night), and when it is above the bar, have the device read the brain's replies itself while the front keeps the talk; a `NON_BLOCKING` tool with `say` sent as the front's next turn is the other route, and its faults on 3.8 are open on Google's forum (report 48 section 2.4).
Probed again 2026-11-05 on `gemini-3.8-live` (16 sessions, four clips, the tool answered with a fixed `say` after 1.5 s): every `say` in the clip's language was said word for word (11 of 11, one of them four sentences long), and the "born 2070, now 20" clip was answered by the front itself once of two, rightly, since the instruction has it point out a sum that does not add up.
An English `say` to a person who spoke Nepali was said in Nepali once of three, faithfully, which a share of words in order scores 0; the API now logs such a turn as said in another script instead of a share, so the week's number counts drift, not translation.

### 5.2 News takes about twelve seconds

Search on 2.5 Flash took about 9 s, and the front is silent meanwhile (the phone says "Looking it up on the web").
Plan: a morning search of the day's headlines, kept for three hours as tainted context and given to the front as a line of its card, so "today's news" is answered at once and a search runs only for a narrower question; it needs care, since the card would then hold someone else's words in every session that morning.
Measured 2026-11-05: most of the wait was 2.5 Flash thinking before it searched, and most keys could not search at all.
Of the 42 free keys, 12 answered 2.5 Flash; 27 answered 404 "This model models/gemini-2.5-flash is no longer available to new users" (2.5 Flash-Lite the same, on the same keys), two 402 and one 403, so a search that drew three keys at random failed about a third of the time.
On the 12 keys, ten grounded searches each way (five questions, twice): thinking as the model chose, 9.0 s at the median and 27.0 s at the worst; with `thinking_budget = 0`, 3.5 s and 4.2 s, with as many sources (one 504 among them); 2.5 Flash-Lite, which does not think by default ([thinking](https://aistudio.google.com/docs/thinking), read 2026-11-05), 3.3 s, but grounded nothing in 6 of 10 answers, so it would answer the news from what it was trained on.
So the searcher runs with no thinking (a registry field), and its keys share a pool in the process: a key Google refuses rests for the day and is not counted among the three tries, in an order drawn once per process, since the refused keys ran together and every process's first search had started on them.
Through `search.search` on the real keys afterwards, ten searches in two new processes took 2.7 to 5.4 s, and one failed on five refused keys in a row; with the cap on refusals raised to ten, ten more took 2.7 to 5.7 s and none failed.
Of 16 more searches one came back with no grounding chunks and its markers in the text ("[cite: २, ४]"), which the front would have read aloud; they are taken out.
It also gave the day as Wednesday 4 November at 04:30 on Thursday in Kathmandu: Talk told the search the date in UTC, which is the day before until 05:45 there, so before then "today's news" asked for yesterday's; it now gives the person's own day.
The morning headlines stay for the founder.

### 5.3 The extractor misreads

A wish ("I want to become a software engineer") became a profession, and the assistant's own name a person.
Plan: a trial (ADR 0027) of two prompt lines: what someone wanted or used to want is not what they are, and "Sakha" (and how it is misheard) is the assistant; the dumps suite gets cases from this session's shapes in three scripts.
Done 2026-11-05: the spoken track (`membench dumps --spoken`) and the lines merged at a91a29a, which took it from 13 to 19 of 19 facts and 9 to 12 of 12 stretches, and dumps v2 recall from 86.1% to 91.8% (one run each; [evals/README.md](../../evals/README.md)).

### 5.4 The card goes to the front unmasked

Figures in core.md and the last messages reach the front as written, where the brain's prompts carry handles (A-99's known gap).
Plan: mask figures in the card as the brain's prompts do, and let the front ask the brain for any figure (done the same night: `front.kept_back`).

### 5.5 Typed chat cannot search

Only the front searches; a typed "what is the news" goes to the brain, which has no tool for it.
Plan: a read tool `search_web` for the brain, tier and sinks declared, `untrusted_output=True` so the turn is tainted, through Guard with its schema hash pinned.
Built 2026-11-05 on `try/typed-search`, waiting on its trajectories trial; the policy now refuses a read whose words leave the account in a tainted turn, and both searches refuse a query with a figure or the person's intimate life (`search.withheld`).

### 5.6 The process holds what it should not lose

A turn's audio and a stretch of words waiting to be read live in the API process; a restart mid-session loses up to twelve utterances for memory (the messages are stored), and a second API task behind the balancer would need the socket and the audio on one task.
Plan: a row per stretch, appended as the words come, read when the stretch closes or by the sweep after a restart.
Done the same night in a simpler form: the messages carry `to_read` until their stretch is read, and the next Talk reads what a dead process left (migration 0063); a person who never opens Talk again kept their messages but not that memory, until each stretch queued a durable wait with its first exchange (`workflows.read_talk_when_quiet`, 2026-11-05) that reads it as Talk's once the person has been quiet ten minutes, unless the session already has.

### 5.7 The language

Hindi came back where Nepali was said; the transcript's language codes and the instruction should end it, and the trial counts the turns written in Hindi.
The API logs each Devanagari reply of the front as Hindi or Nepali by the words only one of them writes (`front.devanagari_as`, no word of the reply), so the count needs no transcript.

### 5.8 What a search found stays in the session (found 2026-11-05)

A search's answer goes into the Live session as the tool's response, and stays there until the session's window drops it.
Two ways it could come back as the person's or Sakha's own words: the front calls the brain with its own copy of what the person said when no transcript came, and the front's later replies repeat what it read.
The first is closed (314ca30): such a turn runs tainted after a search that found something, so whatever it would change waits for the person.
The second is open (my design): keep the front's later exchanges in that session tainted with a clean line of their own, which costs the brain the rest of the talk, or end the Live session after a search and open a new one from the card, which costs a second of silence and the session's memory of the talk; a page that tries to steer the front is the case the injection suite would need for either.

