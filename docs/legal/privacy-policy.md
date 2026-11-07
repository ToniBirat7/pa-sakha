# Privacy Policy (draft v0)

> DRAFT - pending review by qualified legal counsel (#1, #21).
> Not published and not legal advice.
> Placeholders in square brackets are filled when the entity (#1), domain (#66) and vendor contracts (#17, #18, #20) are in place.
> Drafting notes for reviewers are at the end and are removed before publishing.

Last updated: [DATE].

## 1. The short version

- Sakha keeps what you tell it so it can plan with you and remember what matters to you.
- Your content is encrypted with a key unique to you before we store it.
- Our staff do not browse your content.
- We never sell your data, never use it for advertising, and never train AI models on it ourselves.
- Your voice, Sakha's spoken replies, [the brain dumps you give it], your chat messages and what Sakha needs to answer them (the parts of what it knows about you that the answer draws on) go to Google's Gemini API on its free tier, where Google may use them to improve its products and its reviewers may read them, and Google publishes no limit on how long it keeps them (section 6).
- To answer you, Sakha sends the relevant parts of your content to an AI model provider, which processes it outside your country and may keep it for a limited time to detect abuse (30 to 55 days today, section 6).
- You can see, correct, export and delete your data at any time.
  When you delete your account, your content becomes unreadable in our live systems at once, and the last copies in our backups are gone within [30] days.

## 2. Who is responsible

[OPERATOR LEGAL NAME], [REGISTERED ADDRESS], is responsible for your personal data in Sakha ("we", "us").
Grievance and privacy contact: [NAME], [PRIVACY EMAIL].
We answer requests and complaints within [30] days, and never later than the law allows (90 days in India).

## 3. What we collect

| What | Examples | Why |
|---|---|---|
| Account | Your sign-in identity from our login provider (email address, and name if you give one), the date you confirmed you are 18 or older | To create your account, keep it secure, and meet our 18+ rule |
| Devices | Device type (Android, iPhone, Windows, Mac, Linux, web) and when each device last used Sakha | To show your signed-in devices and let you sign them out |
| Your content | Messages, voice recordings and transcripts, brain dumps, plans, tasks, and the memories Sakha builds from them, including notes about people you mention | To provide Sakha to you |
| Notes and reports you send us | A note from Tell the team in settings, or a reply you report with your note; the time each was sent and read | To fix what you tell us about; a note is written for our staff, so they read it, and no AI model ever sees it |
| Usage and cost | For each AI request: time, which model tier, number of words processed (tokens) and the cost; never the words themselves | To enforce fair-use limits and keep Sakha affordable |
| Technical records | Request timings, errors and response codes, tied to a random identifier rather than your account | To keep Sakha working and find bugs |

We do not read your SMS, scrape your social media, or collect data from other apps on your device.
If Sakha later offers connections such as your calendar, each one is off until you turn it on, and we will explain what it reads before you do.

## 4. Sensitive information

What you tell Sakha may include sensitive information, such as your physical or mental health, mood, relationships, religion, or finances.
We process it only to help you, and only with your explicit consent, which you give separately during onboarding and can withdraw at any time in settings.
Sakha does not diagnose conditions, and it does not infer sensitive traits about other people you mention.

## 5. How we protect it

- Your content is encrypted with a data key unique to you, and that key is itself encrypted by a master key held in a key management service.
- Each encrypted item is bound to your account and to its place in our database, so it cannot be moved to another account and still be read.
- Our database lets each request see only the signed-in user's rows.
- Our staff have no standing access to your content.
  In an emergency (for example, investigating a security incident), access is approved, time-limited, logged, and shown to you.
- Our monitoring records only technical details (timings, error codes, costs); it never records what you say or what Sakha answers, and it identifies you only by a random identifier that is deleted with your account.

What encryption does not mean: Sakha's servers can decrypt your content, because Sakha must read it to help you, including when you are not using the app (for example, to send a reminder).
This means Sakha is not "end-to-end encrypted" or "zero-knowledge", and we could be legally compelled to hand over data we hold.
We will tell you about such a request unless the law forbids it.

## 6. Who else processes your data

We use a small number of service providers, under contracts that limit them to processing your data on our instructions.

| Provider | What they do | What they receive | Where |
|---|---|---|---|
| The founder's own computer, during the closed beta ([ADR 0039](../adr/0039-a-closed-beta-on-one-host-and-paid-routes.md)) | Hosting, the database, the keys | Everything we store, encrypted with a key for each person | Kathmandu, Nepal |
| Tailscale | Carries the connection between your phone and that computer (Funnel) | The encrypted connection; [to confirm: TLS ends on the founder's computer, so Tailscale cannot read it] | [to confirm] |
| Amazon Web Services, after the beta | Hosting, database, key management | Everything we store, in encrypted form | Mumbai, India |
| WorkOS, after the beta | Sign-in (during the beta Sakha signs you in with an invitation code and holds no email) | Your sign-in identity (email, name if given) | United States |
| Groq | Writes Sakha's replies and reads your words into memory when Gemini cannot, and always for the most personal things; hears what you say when Gemini cannot | The parts of your content needed to answer the current request | United States |
| Cerebras | A last fallback for replies and memory when Gemini and Groq cannot | The parts of your content needed to answer the current request, never the most personal things | United States |
| Microsoft (Azure Speech) | Speaks Sakha's replies when Gemini's voice cannot | The text of the reply being spoken | [the region of the key] |
| Google (Gemini API, paid), once a paid key works (Q-80) | The same work as the free tier below, without training | As the free tier below | United States and other regions where Google runs its models |
| Google (Gemini API, free tier) | Hears what you say aloud, speaks Sakha's replies, [reads your brain dumps], writes Sakha's chat replies and plans, and reads your chat messages for what to remember | Your voice recordings and the text of spoken replies, whatever they are about; [your dumps], your chat messages and the parts of your content needed to answer them, except text Sakha recognises as about the most personal things (a diagnosis, a breakup, pregnancy, abuse and the like), which goes only to providers that keep nothing | United States and other regions where Google runs its models |
| Pydantic (Logfire), when set up | Technical monitoring | Timings, error codes, costs, a random identifier; no content | Netherlands (European Union) |
| Pushover, when set up | Tells the founder when something breaks | An error's kind and code; no content and nothing about you | [to confirm] |
| [App store or merchant of record] | Payments, if you subscribe | Billing details; not your content | [TBD] |

Except for Google's free tier below, AI model providers do not use the requests we send to train their models.
Google's Gemini API free tier, which hears your voice, speaks Sakha's replies, holds the spoken conversation in Talk, searches the web for what you ask about, writes its chat replies and reads your dumps and chat messages for what to remember, may use them to provide, improve and develop Google's products and machine learning, and Google's human reviewers may read, annotate and process them after Google disconnects them from our account ([Gemini API terms](https://aistudio.google.com/docs/terms), checked 2026-11-03).
We chose this on 2026-11-03 for better Nepali speech (A-92), on 2026-11-04 for chat replies too (A-97), and on 2026-11-07 for everyone in the closed beta, each person told before anything is collected and asked to accept it (A-105); [counsel to review against Nepal Privacy Act s.12(4) and India's DPDP Rules before anyone but the founder uses Sakha; see the drafting notes].
They keep them for a limited time to detect abuse and then delete them:

| Provider | Kept for abuse detection | Longer only if |
|---|---|---|
| OpenAI | Up to 30 days | The law requires it |
| Anthropic | Up to 30 days | A request is flagged for a safety review (up to 2 years) |
| Google (Gemini API) | 55 days; on the free tier, what Google keeps to improve its products has no published limit | The law requires it |

[When a zero-retention agreement is in place with a provider, it keeps nothing after answering, except where the law requires; the table is updated when that happens.]
Sakha sends the most personal conversations (for example about health, relationships or distress) only to a provider under a zero-retention agreement; until one is in place, Sakha does not have those conversations with AI models [see drafting notes].
We send the least content a request needs and never send your account details or email address with it.
The current list of providers, with their retention terms, is at [DOMAIN]/subprocessors, and we tell you before adding a new one.

## 7. Transfers outside your country

During the closed beta your data is stored in Nepal, on the founder's computer; afterwards in India (Mumbai). It is processed by AI model providers mainly in the United States, and technical monitoring data, once set up, is stored in the European Union.
By turning on Sakha you give specific consent to these transfers, which we ask for separately during onboarding.
We choose providers with contractual protections, and we do not transfer your data to any country where the law of your country forbids it.

## 8. How long we keep it

| Data | Kept |
|---|---|
| Your content and account | Until you delete it or your account |
| Usage and cost records | Until you delete your account |
| Technical monitoring records | 30 days |
| Copies at AI model providers | 30 to 55 days depending on the provider, or none under a zero-retention agreement; Google's free tier publishes no limit for what it keeps to improve its products (section 6) |
| Database backups | Up to [30] days, then overwritten |
| A record that you deleted something or your account, so that restoring a backup cannot bring it back: an internal id and the time, no content | 35 days |
| [Security logs required by law] | [COUNSEL: India DPDP Rules require some logs for one year] |

When you delete an item, Sakha removes it and the memories built from it.
When you delete your account, we destroy your data key and delete your records.
Your content becomes unreadable in our live systems immediately.
Backups made before the deletion still contain your encrypted data and a copy of your key; they are overwritten within [30] days, after which deletion is complete.
We also ask our login provider to delete your sign-in identity.

## 9. Your rights

You can, at any time:
- see what Sakha knows about you, in the app, with where each item came from;
- correct or delete any item;
- export your data in an open format;
- withdraw any consent in settings, as easily as you gave it (Sakha will stop the processing that depended on it; it cannot undo processing already done);
- delete your account;
- nominate someone to exercise your rights if you die or cannot act yourself [India DPDP];
- complain to us, and if we do not resolve it, to your data protection authority (in India, the Data Protection Board of India).

Most of these work directly in the app.
For anything else, contact [PRIVACY EMAIL]; we may need to confirm it is you, usually by asking you to sign in.
Links: withdraw consent at [DOMAIN]/settings/consent, exercise your rights at [DOMAIN]/privacy/requests, complain to the Data Protection Board of India at [BOARD LINK].

## 10. Information about other people

When you tell Sakha about someone (for example a birthday or that a friend is moving), Sakha stores that note to help you.
Please share only what you need.
Sakha never contacts someone you mention without your approval, never looks them up online, and never infers sensitive traits about them.
If you are not a Sakha user and think we hold information about you, contact [PRIVACY EMAIL] and we will help.

## 11. Children

Sakha is only for people aged 18 or older.
We do not knowingly process data of anyone under 18.
If we learn an account belongs to someone under 18, we restrict it and delete it unless the person confirms they are an adult.

## 12. Changes

We will tell you in the app before a material change to this policy applies, and ask for consent again where the law requires.

## 13. Contact

[OPERATOR LEGAL NAME], [REGISTERED ADDRESS].
Privacy and grievance contact: [NAME], [PRIVACY EMAIL].

---

## Drafting notes (remove before publishing)

Every claim above maps to code or a decision; do not publish a claim that is not yet true in production.

| Claim | Where it is true | Status |
|---|---|---|
| Per-user data key wrapped by a master key; content bound to account, table, column, row | `pa_sakha_core.crypto`, `db/keyring.py`, [ADR 0017](../adr/0017-envelope-encryption-and-crypto-shred-scope.md) | Built (PR #62); KMS in staging with #18 |
| Each request sees only the user's rows | Forced row-level security, `pa_sakha_app` role ([ADR 0017](../adr/0017-envelope-encryption-and-crypto-shred-scope.md)) | Built |
| No standing staff access; break-glass logged and shown to the user | [ADR 0009](../adr/0009-security-privacy-baseline.md) | Not built; must exist before public launch |
| Monitoring holds no content and uses a random id | `pa_sakha_core.telemetry`, [ADR 0020](../adr/0020-metadata-only-tracing.md) | Built (PR #72); Logfire project with #17 |
| Usage records hold no content | `model_calls` table (PR #69) | Built |
| Deletion: immediate in live system, complete when backups age out | [ADR 0017](../adr/0017-envelope-encryption-and-crypto-shred-scope.md); `delete_account` | Built; the [30]-day backup cap must be configured in #18 |
| Login provider deletion | `delete_user` in `auth.py` | Built, best effort; retrying outbox is #65 |
| See, correct, export, delete items in the app | `pa_sakha_core.rights`, `/v1/memory`, `/v1/export`, `DELETE /v1/dumps/{id}` (#32) | API built; app screens come with the clients (M3, M4) |
| Deleting an item removes the memories built from it | `rights.delete_event`: items, facts it alone supports, orphaned people | Built (#32) |
| A deleted account or item is not brought back by a restored backup; the record of it holds ids and a time only, for 35 days | `pa_sakha_core.db.erasures`, `db.undone`, [after a restore](../architecture/after-a-restore.md) | Built; run against a real dump locally, not yet against RDS (#18) |
| Separate consent for sensitive data and transfers | Onboarding (M2) | Not built |
| AI providers keep up to 30 days, no training | Registry `retention_days`; [07 section 4.5](../research/07-privacy-legal-safety.md); [12](../research/12-legal-drafting-facts.md) | To confirm per provider contract (#20) |

- The honest claim follows [07 section 4.3](../research/07-privacy-legal-safety.md) and [ADR 0009](../adr/0009-security-privacy-baseline.md); "zero-knowledge" and "end-to-end encrypted" are banned words (project rules).
- Separate consent for sensitive information and for sending it to providers abroad follows Nepal Privacy Act s.12(4) (consent before giving health, family, employment or financial details to anyone else; the Act has no transfer rule) and itemised consent for India's DPDP Rules 2025; see [12](../research/12-legal-drafting-facts.md) for the verified provisions.
- India DPDP Rule 3 (in force 2027-05-13) needs a notice "understandable independently of any other information", an itemised description of the data and purposes, and links to withdraw consent, exercise rights and complain to the Board; Rule 14(3) caps grievance answers at 90 days and needs the period published ([12](../research/12-legal-drafting-facts.md)).
- Section 6's promise that intimate conversations go only to zero-retention providers is what the router enforces today (`NoZdrRouteError`, PR #69); every endpoint is `zdr = false` until #20, so the promise holds only because such turns are refused.
- Google's free tier (A-92), for counsel ([report 42](../research/42-gemini-speech-on-the-free-keys.md), checked 2026-11-03):
  The founder decided on 2026-11-03 to use Gemini anyway (A-93).
  Google's terms say "Do not submit sensitive, confidential, or personal information to the Unpaid Services", which is what A-92 sends ([terms](https://aistudio.google.com/docs/terms#data-use-unpaid)).
  The 55 days are the abuse-monitoring copy ([usage policies](https://aistudio.google.com/docs/usage-policies#how-we-handle-data)); no period is published for what the free tier keeps to improve Google's products or shows its reviewers.
  Voice clips and spoken replies go to Gemini whatever they are about, since a clip is heard before anything knows its subject; dumps, chat captures and chat turns (A-97, 2026-11-04) keep the most personal text away from it.
  The free tier may not serve users in the European Economic Area, Switzerland or the United Kingdom ([terms, Use Restrictions](https://aistudio.google.com/docs/terms#use-restrictions)), and Sakha has no check on where a user is.
- DeepSeek is not listed because no tier routes to it; adding it needs a founder decision (Q-17, #68) and a policy update, because it processes data in China.
- Open for counsel: whether the controller is the Nepal entity or a foreign parent (#1), the Nepali and Hindi versions, the one-year log rule, the nominee right, and whether Washington's My Health My Data Act needs a separate health-data consent for US users ([07 section 1.6](../research/07-privacy-legal-safety.md)).
