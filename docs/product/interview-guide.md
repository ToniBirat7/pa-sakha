# Discovery interview guide (#22)

Thirty 45-minute interviews to learn what people actually need from a personal manager, before M2 scope is frozen.
Output: ranked jobs-to-be-done per cohort, ritual timing, language and input habits, current tools, willingness to pay, and privacy comfort, written up in an insight doc in `docs/research/`.

## Cohorts

| Cohort | Who | Count | Where to find them |
|---|---|---|---|
| A | Final-year students and early-career people in Nepal, 18 or older | 15 | College clubs, Kathmandu campus Facebook groups, friends of friends ([08 section 6.2](../research/08-business-and-gtm.md)) |
| B | Adults who describe themselves as struggling with focus, planning or follow-through (ADHD or executive-function communities), English-speaking, any country | 15 | Subreddits and Discords where the rules allow research posts, ADHD coaches |

Mix within each cohort: at least 5 women, at least 3 people who mostly write in Nepali or Hindi (cohort A), at least 3 outside South Asia (cohort B).
Nobody under 18, nobody recruited through a clinic, therapist or support group for people in crisis, and no current or former romantic partners or close family of the founder.

## Screener (5 questions, before booking)

1. How old are you? (18 or older only.)
2. What do you do most days: study, work, both, or something else?
3. How do you keep track of what you need to do today? (Any answer; we want variety.)
4. In the last month, how often did you miss something you meant to do? (Never, a few times, often.)
5. Which languages do you type in with friends?

Cohort B also self-selects with: "Do planning and follow-through feel harder for you than for most people?"
Never ask about a diagnosis, medication or treatment.

## Consent (read aloud or send before the call)

The Nepal Privacy Act allows collecting information for research with consent after telling the person the time, content, nature and objective of the collection (s.23(2)-(4), [12 section 2](../research/12-legal-drafting-facts.md)); this script covers those points.

> Thanks for talking to me. I'm [NAME], building a planning assistant called Sakha.
> This is a 45-minute conversation today about how you plan your days; there are no right answers and I'm not selling anything.
> I'll take notes. With your permission I'll also record the audio, only so I can check my notes; the recording is deleted within 30 days and never shared or used to train any AI.
> My notes won't have your name, and anything I quote later will be changed so no one can recognise you.
> You don't need to share anything about your health or private life, you can skip any question, and you can stop at any time.
> If you want your notes deleted later, message me and I will delete them.
> Are you 18 or older, and is it okay to take notes? Is it okay to record?

Record the answers (yes or no to notes, yes or no to recording) in the note template; if either is no, respect it.

## The conversation (45 minutes)

Rules: ask about what people did, not what they would do; ask for the last specific time; don't pitch Sakha until the last five minutes; don't name features; silence is fine ([The Mom Test](https://www.momtestbook.com/)).

**1. Warm-up (3 min)**
- What are you working on or studying these days?

**2. Yesterday, hour by hour (10 min)**
- Walk me through yesterday from when you woke up. When did you first think about what you had to do?
- What did you plan to do that didn't happen? What got in the way?
- Where did the plan live: your head, paper, phone notes, an app, a message to yourself?

**3. Current tools and what failed (8 min)**
- What tools have you tried for planning or reminders in the last year? Which one did you stop using, and when?
- What made you stop? What would have made you keep going?
- Has anyone (a friend, parent, coach, colleague) helped you stay on track? What did they actually do?

**4. Rituals and timing (7 min)**
- Is there a time of day when you think about your plans? Morning, night, on the bus?
- The last time you reviewed your week, what happened? If never, why not?
- If a message arrived at that time asking "what matters today?", where would you be and what would you do with it?

**5. Language and input (5 min)**
- When you write a quick note to yourself, which language and script do you use?
- Do you ever send voice notes? To whom, and when do you avoid them?

**6. Trust and privacy (5 min)**
- What kind of thing would you never write in a planning app? Why?
- Have you ever stopped using an app because of what it did with your data? What happened?
- If an assistant remembered your plans for a year, what would you want to be able to see or delete?

**7. Money (4 min)**
- What apps or subscriptions do you pay for now? How do you pay (card, eSewa, Khalti, app store)?
- The last time you paid for something to help you get organised or learn (a course, app, coach), what was it, and how much?
- Only now: show a one-line description of Sakha and ask what would make it worth paying for, and what would make it not worth it.

**8. Close (3 min)**
- Anything I should have asked? Who else should I talk to?
- Would you like to try an early version? (Pilot sign-ups go through [the pilot consent](../legal/pilot-consent.md), never through this call.)

## If someone is in distress

If a participant says something that suggests they may harm themselves or are in danger, stop the interview, say you're glad they told you, share the lines for their country from the [crisis protocol](../legal/crisis-protocol.md), and ask whether they are safe right now.
Do not probe, do not continue the interview, and do not record anything about it in the notes beyond "interview stopped early".

## Notes and data handling

- Raw notes and recordings live in the founder's encrypted drive, never in this repository, Telegram or an AI tool; recordings are deleted within 30 days.
- Notes use a participant code (A01 to A15, B01 to B15), never a name, phone number or handle; the code-to-contact list is kept separately and deleted when the insight doc is done.
- Only anonymised synthesis goes into `docs/research/`.
- Interview notes are not eval data: SakhaMemBench stays synthetic (A-15).

Note template (one per interview):

```
Code: A07        Date:        Consent: notes yes/no, recording yes/no
Context: (student/work, city, languages)
Yesterday: (plan vs what happened, where the plan lived)
Tools tried and dropped: (tool, when, why)
Rituals and timing: (when they think about plans)
Language and input: (script, voice or text)
Trust: (what they would never write, what they want to see or delete)
Money: (what they pay for, how, amounts)
Strongest quote (paraphrased):
Jobs (one line each, "When ..., I want to ..., so I can ..."):
```

## Synthesis

1. After every 5 interviews, list each job statement and count how many people in each cohort had it.
2. Rate each job by frequency (how many people) and intensity (did they spend money, time or workarounds on it: 0, 1 or 2).
3. Rank jobs per cohort by frequency times intensity; the top 5 per cohort go into the insight doc with anonymised supporting quotes.
4. Also record: the most common planning time, the share typing in Nepali or Hindi script, the tools people dropped and why, and payment rails used.
5. The insight doc answers one question for M2: which rituals and which inputs does the core loop start with?
