# 0011. User safety and compliance: 18+, companion-law baseline everywhere, never therapy

- Status: Accepted
- Date: 2026-09-25
- Deciders: founder

## Context

A memory-based assistant that asks unprompted emotional questions is an AI companion under New York law (in force 2025-11-05) and very likely a companion chatbot under California SB 243 (in force 2026-01-01, private right of action); more US states follow in 2026-2027 ([07 section 1.6](../research/07-privacy-legal-safety.md)).
Character.AI settled teen-suicide suits in January 2026; plaintiffs treat chatbots as defective products ([07 section 2.1](../research/07-privacy-legal-safety.md)).
India's DPDP treats everyone under 18 as a child and bans behavioural monitoring of children.
Illinois, Nevada and Utah restrict AI mental-health services.
The EU AI Act chatbot disclosure applies from 2026-08-02 and AI voice labelling from 2026-12-02.

## Decision

- 18+ only at launch, everywhere, with age gating and minor-signal detection.
- One global baseline instead of per-state logic: AI disclosure at session start and every 3 hours, a published crisis protocol, no professional impersonation, no sexual or romantic content.
- Crisis protocol: rules plus classifier in English, Nepali, Hindi and code-mixed text; freezes tool execution; shows local hotlines; never validates harmful ideation; tested in CI with zero tolerance for regressions.
- Copy says planner, coach, organizer; never therapy, counselling or treatment; health-adjacent segments use "executive-function support".
- A clinical advisory board (including one psychologist from Nepal or India) before emotional-support features ship.
- Market order: Nepal and India, then US excluding IL, NV, UT until reviewed, then UK and EU after a DPIA, an Art. 27 representative and SCCs.
- Safety evals, red-team results and protocol versions are retained as evidence.

## Consequences

- Teens are out of scope until counsel approves a separate product.
- Engagement is never optimized for time-in-app; the north star is completed rituals and user-reported control.
