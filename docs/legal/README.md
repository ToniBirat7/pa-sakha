# Legal and policy drafts

> Everything here is a DRAFT pending review by qualified legal counsel.
> Nothing is published, and nothing here is legal advice.

| Draft | For | Blocks | Issue |
|---|---|---|---|
| [privacy-policy.md](privacy-policy.md) | Users of the app | M5 private beta, Google verification (#19) | #21 |
| [terms-of-service.md](terms-of-service.md) | Users of the app | M5 private beta | #21 |
| [ai-disclosure.md](ai-disclosure.md) | Users; spec for product copy and evals | M2 safety baseline | #21 |
| [crisis-protocol.md](crisis-protocol.md) | Users (public part); engineering (spec) | Pilot, M2 | #21 |
| [pilot-consent.md](pilot-consent.md) | Telegram pilot participants; also the bot's privacy policy | Pilot (#23) | #21, #74, #75 |
| [counsel-brief-nepal.md](counsel-brief-nepal.md) | A Kathmandu corporate and foreign-exchange lawyer | Entity decision | #1 |

Every external fact these drafts rely on is sourced in [research report 12](../research/12-legal-drafting-facts.md), with its check date and confidence.

## Rules for these drafts

- Each claim about how Sakha handles data must be true in production when published; each policy draft ends with drafting notes mapping claims to code, ADRs and status.
- Never say "zero-knowledge", "end-to-end encrypted", therapy, counselling or treatment ([ADR 0009](../adr/0009-security-privacy-baseline.md), [ADR 0011](../adr/0011-user-safety-and-compliance.md)).
- Square-bracket placeholders ([OPERATOR LEGAL NAME], [DOMAIN], [30]) are filled only from decisions: the entity (#1), the domain (#66) and vendor contracts (#17, #18, #20).
- Drafting notes are removed before publishing; the English text is the master, and Nepali and Hindi versions are translations of the reviewed English.
- A change in a vendor's retention terms or a crisis line updates report 12 first, then these drafts.

## Before anything is published

1. Nepal counsel answers the [counsel brief](counsel-brief-nepal.md), especially Privacy Act s.23(1) (whether a private company needs authorization to process personal data).
2. The founder decides Q-18 (#74) and Q-19 (#75), and the pilot consent is updated to match.
3. Every crisis line is called from its country and the date recorded in [crisis-protocol.md](crisis-protocol.md).
4. An Indian data protection lawyer reviews the privacy policy against the DPDP Rules (in force 2027-05-13) before India users join the paid beta, and a US AI-product lawyer reviews the terms and crisis protocol before US launch ([07 section 11](../research/07-privacy-legal-safety.md)).
5. A clinical advisor reviews the crisis protocol (#9).
