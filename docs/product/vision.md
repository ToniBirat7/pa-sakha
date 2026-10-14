# Product vision

Founder intent: [brief-original.md](brief-original.md) and the second brief, [brief-2026-09-29.md](brief-2026-09-29.md).
A third brief, [brief-2026-10-13.md](brief-2026-10-13.md), asks for the whole of a life kept and for listening as well as planning; what it would change here is proposed in [ADR 0034](../adr/0034-the-whole-life-kept-and-sensitive-figures-masked.md) and nothing below moves until that is accepted.
Evidence: [../research/00-synthesis.md](../research/00-synthesis.md).
Decisions: [ADR 0002](../adr/0002-beachhead-and-positioning.md), [ADR 0003](../adr/0003-first-surfaces.md).

## Why

CEOs have a chief of staff; everyone else juggles goals, deadlines, people and plans alone.
"Sakha" is the Sanskrit word for a trusted companion and guide.
Sakha is a personal manager for everyone: it knows your goals, plans your day with you, keeps you accountable, and gets better at helping you the longer you use it.

## Positioning

Everyone deserves a personal manager.
Sakha plans your day with you, remembers what matters to you, and checks in so you actually follow through.
Your memory stays yours: readable, editable, exportable, never sold, never used for ads.

Not: a chatbot, a friend replacement, a therapist, a "digital clone" in marketing copy, a surveillance recorder.

## Who first

Adults 18-32, students and early-career professionals, who struggle to turn intentions into action.
Nepal is the lab (concierge, private beta, Nepali-English); the paid launch is global English.

## The idea in one paragraph (second brief, 2026-09-29)

A person dumps anything, any time: plans, the day's events, rants, what they learned, a PDF, a screenshot, a link, a voice note.
Sakha keeps one growing model of that person's life (values and vision, goals, projects, people, routines, and the dated stream of days), relates what arrives to what it already knows, asks only the question that blocks progress, proposes a plan, waits for approval before anything that matters, acts, and reviews with the person.
Past, future and present in one loop: remember what happened, plan toward what they want, act on today.
The founder is user zero and the reference persona: a final-year computer science student who works as an AI engineer, is applying for fully funded master's programmes, and plans a Nepali-language AI lab.

## Sakha's model of your life

| Layer | What it holds | Where it lives |
|---|---|---|
| Vision and values | What the person wants their life to be about | `vision.md`, items of kind vision and value ([ADR 0024](../adr/0024-life-model-and-goal-hierarchy.md)) |
| Goals, projects, milestones | Yearly and quarterly aims and the work under them | Item hierarchy with parents; `goals/*.md` |
| Tasks, commitments, reminders, routines | What happens this week and today | Items with dates and recurrence |
| People and places | Who matters, promises, birthdays, follow-ups | Entities, facts, `people/*.md` |
| The stream of days | What happened, what was learned, how it went | Events, episodes, `recent.md` |
| Documents and media | PDFs, images, links the person shared | Sealed attachments and chunks ([ADR 0025](../adr/0025-universal-capture-and-document-ingestion.md)) |

The person can read and correct every layer; nothing from someone else's words becomes a rule or preference.

## The core loop

1. Dump: talk or type anything, or share an image, a document or a link, any time, from the widget, the app, or a hotkey.
2. Plan: every morning, 3 priorities that fit your calendar, one tap to accept.
3. Check in: every evening, under 2 minutes: done, moved, one reflection.
4. Review: every Sunday, what you did versus what you said, and one goal question.
5. Know: a page shows everything Sakha knows about you, where it learned it, and lets you fix it.

Each turn of the loop adds to memory, which makes the next plan better.
That is the only honest version of "Sakha gets closer to you over time".

## Surfaces

One brain, three thin shells ([ADR 0003](../adr/0003-first-surfaces.md), [ADR 0008](../adr/0008-client-stack.md)).
The API holds all product logic, memory and safety; each client is a display and capture shell on the shared TypeScript core (`packages/ts-core`) and design system (`packages/ui`).

| Surface | Job | Time in it | How it is reached | Milestone |
|---|---|---|---|---|
| Desktop pill (Windows first, then macOS) | Capture without leaving the window you are in | About 5 seconds | Global hotkey from any app; tray icon; opt-in wake word | M4 |
| Android app (iOS later) | Capture on the move, and receive the rituals | Seconds to a minute | Home-screen widget, Quick Settings tile, long-press power as the default assistant, ritual notifications | M3 |
| Web app | Review and manage: plans, conversation, what Sakha knows, settings, export, account deletion | About 5 minutes | Any browser | M2 (built, [#87](https://github.com/ToniBirat7/pa-sakha/issues/87)) |

The desktop pill is the "Grammarly-like" moment: press the hotkey, the pill expands with a waveform, you speak or type, press Enter, Sakha says "Got it" and the pill collapses; focus never leaves your app.
The hotkey is user-changeable; its default is picked in M4 by testing against common app and system shortcuts.
Ritual times are the user's own (the onboarding interview asks; the web app changes them); notifications arrive at those times, inside the quiet hours and nudge budget.
iOS follows in M7 from the same Expo code, without a default-assistant role or an always-on wake word (Apple does not allow them).

## Scope by phase

| Job | v1 (beta and launch) | Later | Never |
|---|---|---|---|
| Brain dump to tasks, commitments, people, notes | Yes | | |
| Goals broken down into projects and tasks, with approval | Yes | | |
| Images, PDFs, documents and links as input | Yes (extraction with provenance; untrusted unless the person wrote it) | Audio and video files | Reading other apps' screens in the background |
| Daily plan, evening check-in, weekly review | Yes | | |
| Reminders and deadlines | Yes | | |
| Memory page, export, delete | Yes | | |
| Calendar read | Yes (Google) | Microsoft | |
| Birthdays and relationship follow-ups | Basic (user-entered, Google Contacts) | Suggestions with approval | Contacting people without approval |
| Career guidance, course and job search | Light (conversation) | Career module, Nepal job-board partnership | Scraping job boards |
| Study progress | Via goals and rituals | Exam and admissions knowledge (Nepal, India) | |
| Fitness and sleep | | Health Connect, HealthKit | Medical advice |
| Mental wellbeing | Listening, reflection, crisis protocol | Clinical advisory board reviewed features | Therapy, diagnosis, treatment claims |
| Content suggestions | | Browser extension, uploaded exports | Scraping Instagram or YouTube |
| Acting on your behalf (email, bookings) | Drafts only | Sends with per-action approval | Silent sends |
| Real-time voice conversation | | Pro tier, metered | |
| Wake word | Opt-in on desktop and Android | | iOS (not allowed by Apple) |

## How Sakha behaves

- Warm, direct and honest; agrees only when it agrees; says "I don't know".
- Refers to what you said, with dates, so you can check it.
- Asks before it infers anything sensitive, and asks before it acts for you.
- Nudges rarely, at times you chose, and always about your own commitments.
- Encourages real relationships and professional help when needed; never positions itself as a replacement.
- Tells you it is an AI.

## Success

North star: Weekly Ritual Users (users who complete 3+ rituals in a week).
Quality gate: every capability ships only when its eval suite passes ([ADR 0027](../adr/0027-eval-program-as-release-gate.md)).
Launch gate: D30 at or above 20-25% of activated users, 40%+ "very disappointed", COGS under $2 per active user per month ([implementation plan](../plan/implementation-plan.md)).
