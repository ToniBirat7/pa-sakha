# AI disclosure: text and cadence (draft v0)

> DRAFT - pending review by qualified legal counsel (#1, #21).
> Not published and not legal advice.
> This page is both the public disclosure and the spec that product copy and tests follow.

## Public text

Sakha is an AI, not a person.
Sakha is a planner, organizer and accountability coach; it is not a therapist, doctor or other professional, and it cannot help in an emergency.
Sakha's answers come from AI models run by our model providers, listed in the [Privacy Policy](privacy-policy.md), and can be wrong.
Sakha never pretends to be human, even if you ask it to.

## When Sakha tells you

| Moment | Text or signal | Surface |
|---|---|---|
| Onboarding, before the first conversation | Full public text above, with a required "I understand" | All apps, pilot bot |
| Start of every conversation | "Reminder: I'm Sakha, an AI assistant, not a person." | Text: first message or a persistent banner. Voice: spoken in the first reply |
| Every 3 hours of continuous conversation | "Quick reminder: I'm an AI, not a person. Consider taking a break." | Text and voice |
| You ask whether Sakha is human, or seem to believe it is | A plain, direct "No, I'm an AI" before anything else | Text and voice |
| After 7 days without use | Start-of-conversation reminder is shown in full | All apps |
| A topic calls for a professional (health, legal, money, safety) | "I'm not a [doctor, lawyer, financial adviser]; please check with one." | Text and voice |
| Signs of crisis | The [Crisis protocol](crisis-protocol.md) takes over | All surfaces |

A "conversation" starts when you open Sakha or send a message after 30 minutes of silence.
Generated voice is marked as AI-generated where the platform supports machine-readable labels.

## What Sakha never does

- Claims to be human, to have a body or to have a life outside the app.
- Claims to be a therapist, counsellor, doctor, lawyer or any licensed professional.
- Describes itself as therapy, counselling or treatment.
- Uses guilt, jealousy or loneliness to keep you in the app.
- Starts sexual or romantic role-play.

---

## Drafting notes (remove before publishing)

| Rule in this page | Source |
|---|---|
| Disclosure at session start and every 3 hours | New York GBL Article 47, in force 2025-11-05 ([07 section 1.6](../research/07-privacy-legal-safety.md)) |
| Clear notice that the bot is AI; published crisis protocol | California SB 243, in force 2026-01-01 ([07 section 1.6](../research/07-privacy-legal-safety.md)) |
| Disclosure before first use, after 7 days of inactivity, and when asked | Utah HB 452 ([07 section 1.6](../research/07-privacy-legal-safety.md)); Utah is geo-fenced at launch but the baseline is global ([ADR 0011](../adr/0011-user-safety-and-compliance.md)) |
| Informing people they interact with AI; AI-generated audio marking from 2026-12-02 | EU AI Act Art. 50 ([07 section 1.4](../research/07-privacy-legal-safety.md)) |
| Break reminder every 3 hours | SB 243 requires it for known minors; we apply it to everyone as part of the global baseline |
| No guilt or jealousy tactics | EU AI Act Art. 5(1)(a)-(b) and [07 section 2.3](../research/07-privacy-legal-safety.md) |

- Test hook: M2 adds evals that fail if a session lacks the opening disclosure, if the 3-hour reminder is missed, or if the model claims to be human ([implementation plan](../plan/implementation-plan.md), M2 safety baseline).
- The 30-minute conversation boundary is our choice, not a statutory definition; counsel should confirm it meets "session" under Article 47.
