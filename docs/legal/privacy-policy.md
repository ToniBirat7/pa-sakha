# Privacy Policy (draft v0)

> DRAFT - pending review by qualified legal counsel (#1, #21).
> Not published and not legal advice.
> Placeholders in square brackets are filled when the entity (#1), domain (#66) and vendor contracts (#17, #18, #20) are in place.
> Drafting notes for reviewers are at the end and are removed before publishing.

Last updated: [DATE].

## 1. The short version

- Sakha keeps what you tell it so it can plan with you and remember what matters to you.
- Your content is encrypted with a key unique to you before we store it.
- During the closed beta, Sakha runs on the founder's own computer in Nepal, and the founder is the only person who runs it.
  The founder does not browse your content (section 5 says when it is opened).
- We never sell your data, never use it for advertising, and never train AI models on it ourselves.
- Your voice, Sakha's spoken replies, your Talk conversations, your brain dumps, your chat messages with the recent conversation before them, your morning plans, what you ask Sakha to search the web for, and the parts of what Sakha knows about you that an answer draws on go to Google's Gemini API on its free tier, where Google may use them to improve its products and its reviewers may read them, and Google publishes no limit on how long it keeps them (section 6).
- A typed message or dump that Sakha recognises as about the most personal things is answered by Groq first, which keeps nothing, and by Google's free tier when Groq is busy; later messages carry it to Google as part of the conversation.
- AI model providers process your content outside Nepal; Google keeps it up to 55 days to detect abuse (section 6).
- You can see, correct, export and delete your data at any time.
  When you delete your account, your content becomes unreadable in our live systems at once, and the last copies in our backups are gone within 30 days.

## 2. Who is responsible

[OPERATOR LEGAL NAME], Kathmandu, Nepal, is responsible for your personal data in Sakha ("we", "us").
During the closed beta that is the founder, [NAME], in person.
Grievance and privacy contact: [NAME], [PRIVACY EMAIL]; or write to us with Tell the team in Sakha's settings.
We answer requests and complaints within [30] days, and never later than the law allows (90 days in India).

## 3. What we collect

| What | Examples | Why |
|---|---|---|
| Account | A random account id; your invitation code and sign-in tokens, stored only as one-way hashes; when each device signed in or out; when you confirmed you are 18 or older and accepted the notice of who reads what, and which version. During the beta we hold no email address or name | To create your account, keep it secure, and meet our 18+ rule |
| Devices | Device type (Android, iPhone, Windows, Mac, Linux, web) and when each device last used Sakha | To keep your sign-ins working, and to sign them out when you ask |
| Your content | Messages (typed, or your words from voice and Talk; Sakha never stores the audio), brain dumps, files, pictures and web pages you add, plans, tasks, and the memories Sakha builds from them, including notes about people you mention | To provide Sakha to you |
| Turns you share for debugging | Only if you turn on debug sharing in settings: your conversations with Sakha's AI for up to 7 days, encrypted with your key | To find and fix a bad answer |
| Notes and reports you send us | A note from Tell the team in settings, or a reply you report with your note; the time each was sent and read | To fix what you tell us about; a note is written for our staff, so they read it, and no AI model ever sees it |
| Usage and cost | For each AI request: time, which model tier, number of words processed (tokens) and the cost; never the words themselves | To enforce fair-use limits and keep Sakha affordable |
| Technical records | Request timings, errors and response codes, tied to a random identifier rather than your account | To keep Sakha working and find bugs |

We do not read your SMS, scrape your social media, or collect data from other apps on your device.
If Sakha later offers connections such as your calendar, each one is off until you turn it on, and we will explain what it reads before you do.

## 4. Sensitive information

What you tell Sakha may include sensitive information, such as your physical or mental health, mood, relationships, religion, or finances.
We process it only to help you, and only with your explicit consent, which you give when you confirm you are 18 or older and accept the notice of who reads what, before Sakha collects anything.
To withdraw it, delete your account in settings, which stops all processing at once.
Sakha does not diagnose conditions, and it does not infer sensitive traits about other people you mention.

## 5. How we protect it

- Your content is encrypted with a data key unique to you, and that key is itself encrypted by a master key.
  During the closed beta the master key is kept on the founder's computer; afterwards it is held in a key management service.
- Each encrypted item is bound to your account and to its place in our database, so it cannot be moved to another account and still be read.
- Our database lets each request see only the signed-in user's rows.
- Your invitation code and sign-in tokens are stored only as one-way hashes.
- Before your typed words reach an AI model, Sakha replaces exact figures and identifying numbers it recognises, such as amounts of money, with placeholders; it can miss some, and it cannot do this for your voice.
- During the closed beta the founder alone runs Sakha and holds the key that can unlock your data, so the founder could open it; the founder does not browse it.
  The founder reads the notes you send with Tell the team, which are written for the founder.
  A turn you chose to share for debugging, or a reply you reported, is opened only by a read that first records the founder's name and reason, which you see in settings; a reply from a moment of crisis is never opened.
- Backups are made on the founder's computer, encrypted the same way, and deleted after 30 days.
- Our monitoring records only technical details (timings, error codes, costs); it never records what you say or what Sakha answers, and it identifies you only by a random identifier that is deleted with your account.

What encryption does not mean: Sakha's servers can decrypt your content, because Sakha must read it to help you, including when you are not using the app (for example, to send a reminder).
This means Sakha is not "end-to-end encrypted" or "zero-knowledge", and we could be legally compelled to hand over data we hold.
We will tell you about such a request unless the law forbids it.

## 6. Who else processes your data

We use a small number of service providers, under their published terms for business customers; during the beta we have no contract of our own with any of them.

| Provider | What they do | What they receive | Where |
|---|---|---|---|
| The founder's own computer, during the closed beta ([ADR 0039](../adr/0039-a-closed-beta-on-one-host-and-paid-routes.md)) | Hosting, the database, the keys | Everything we store, encrypted with a key for each person | Kathmandu, Nepal |
| Tailscale | Carries the connection between your phone and that computer (Funnel) | The encrypted connection; [to confirm: TLS ends on the founder's computer, so Tailscale cannot read it] | [to confirm] |
| Amazon Web Services, after the beta | Hosting, database, key management | Everything we store, in encrypted form | Mumbai, India |
| WorkOS, after the beta | Sign-in (during the beta Sakha signs you in with an invitation code and holds no email) | Your sign-in identity (email, name if given) | United States |
| Groq | Writes Sakha's replies and reads your words into memory when Gemini cannot, and first for the most personal things; reads the pictures you add; hears what you say when Gemini cannot | The parts of your content needed to answer the current request | United States |
| Cerebras | Not in use during the beta | Nothing | United States |
| Microsoft (Azure Speech) | Not in use during the beta | Nothing | India (Central India) |
| Google (Gemini API, paid) | Not in use during the beta: there is no billed key | Nothing | United States and other regions where Google runs its models |
| Google (Gemini API, free tier) | Hears what you say aloud, holds the spoken conversation in Talk, speaks Sakha's replies, reads your brain dumps, writes Sakha's chat replies and morning plans, makes small decisions about your day, reads your chat messages for what to remember, and searches the web for what you ask about | Your voice and everything said in Talk, whatever it is about; the text of spoken replies; your dumps and chat messages with the recent conversation before them, what Sakha knows about you that an answer draws on, and your open items. A typed message or dump Sakha recognises as about the most personal things (a diagnosis, a breakup, pregnancy, abuse and the like) when Groq is busy, and later messages send it to Google as part of the recent conversation | United States and other regions where Google runs its models |
| Pydantic (Logfire), when set up | Technical monitoring | Timings, error codes, costs, a random identifier; no content | Netherlands (European Union) |
| Pushover, when set up | Tells the founder when something breaks | An error's kind and code; no content and nothing about you | [to confirm] |
| [App store or merchant of record] | Payments, if you subscribe | Billing details; not your content | [TBD] |

Except for Google's free tier below, AI model providers do not use the requests we send to train their models.
Google's Gemini API free tier, which hears your voice, speaks Sakha's replies, holds the spoken conversation in Talk, searches the web for what you ask about, writes its chat replies and reads your dumps and chat messages for what to remember, may use them to provide, improve and develop Google's products and machine learning, and Google's human reviewers may read, annotate and process them after Google disconnects them from our account ([Gemini API terms](https://aistudio.google.com/docs/terms), checked 2026-11-03).
We chose this on 2026-11-03 for better Nepali speech (A-92), on 2026-11-04 for chat replies too (A-97), on 2026-11-07 for everyone in the closed beta, each person told before anything is collected and asked to accept it (A-105), and on 2026-11-08 for the most personal things when Groq is busy (A-108); [counsel to review against Nepal Privacy Act s.12(4) and India's DPDP Rules before anyone but the founder uses Sakha; see the drafting notes].
What the providers in use keep:

| Provider | Kept | Longer only if |
|---|---|---|
| Google (Gemini API) | 55 days to detect abuse; on the free tier, what Google keeps to improve its products has no published limit | The law requires it |
| Groq | Nothing after answering: zero data retention is turned on for our account ([Groq: your data](https://console.groq.com/docs/your-data), checked 2026-09-29; turned on 2026-09-30) | The law requires it |

A typed message or dump that Sakha recognises as about the most personal things (for example about health, relationships or distress) is answered by Groq first, and by Google's free tier only when Groq is busy.
A message that follows Sakha reading your calendar never goes to Google's free tier, and a picture is read only by a provider that keeps nothing.
Your voice and Talk go to Google whatever they are about, because Sakha cannot know what a clip says before it is heard.
We send the least content a request needs and never send your account details with it.
This section is the current list of providers, and we tell you in the app before adding a new one.

## 7. Transfers outside your country

During the closed beta your data is stored in Nepal, on the founder's computer; afterwards in India (Mumbai). It is processed by AI model providers mainly in the United States, and technical monitoring data, once set up, is stored in the European Union.
You consent to these transfers when you accept the notice of who reads what, before Sakha collects anything.
We choose providers with contractual protections, and we do not transfer your data to any country where the law of your country forbids it.

## 8. How long we keep it

| Data | Kept |
|---|---|
| Your content and account | Until you delete it or your account |
| Notes you send with Tell the team, replies you report, a record of each time one was read, and what Sakha did for you (its action log) | Until you delete your account; a report until you withdraw it |
| Turns you share for debugging | 7 days, or until you stop sharing |
| An invitation code | 7 days, or until it is used |
| A device's sign-in | 90 days from its last use, or until it is signed out |
| Usage and cost records | Per request for 13 months, then only as daily totals that name no one; deleting your account turns them into such totals at once |
| Records of background work, which name your account id but hold no content | 30 days |
| Technical records with no account in them (timings and errors) | 30 days |
| Copies at AI model providers | Google: 55 days to detect abuse, and no published limit for what its free tier keeps to improve its products; Groq: nothing (section 6) |
| Database backups | 30 days, then deleted |
| A record that you deleted something or your account, so that restoring a backup cannot bring it back: an internal id and the time, no content | 35 days |
| [Security logs required by law] | [COUNSEL: India DPDP Rules require some logs for one year] |

When you delete an item, Sakha removes it and the memories built from it.
When you delete your account, we destroy your data key and delete your records.
Your content becomes unreadable in our live systems immediately.
Backups made before the deletion still contain your encrypted data and a copy of your key; they are deleted within 30 days, after which deletion is complete.
Your sign-ins are deleted with your account; during the beta there is no outside login provider to ask.

## 9. Your rights

You can, at any time:
- see what Sakha knows about you, in the app, with where each item came from;
- correct or delete any item;
- export your messages, dumps, items, memories and pages, as JSON or Markdown, from settings;
- stop debug sharing, and withdraw a report, in settings;
- withdraw your consent by deleting your account in settings, which stops all processing at once (it cannot undo processing already done);
- ask us for anything the export leaves out, such as your uploaded files or your notes to the team;
- complain to us, and if we do not resolve it, to the authorities of your country.

Most of these work directly in the app.
For anything else, write to us with Tell the team in settings, or contact [PRIVACY EMAIL]; we may need to confirm it is you, usually by asking you to sign in.

## 10. Information about other people

When you tell Sakha about someone (for example a birthday or that a friend is moving), Sakha stores that note to help you.
Please share only what you need.
Sakha never contacts someone you mention without your approval, never looks them up online, and never infers sensitive traits about them.
If you are not a Sakha user and think we hold information about you, contact [PRIVACY EMAIL] and we will help.

## 11. Children

Sakha is only for people aged 18 or older.
We do not knowingly process data of anyone under 18.
If Sakha sees a sign that an account belongs to someone under 18, it restricts the account until the person confirms again that they are 18 or older.

## 12. Changes

We will tell you in the app before a material change to this policy applies, and ask for consent again where the law requires.

## 13. Contact

[OPERATOR LEGAL NAME], Kathmandu, Nepal.
Privacy and grievance contact: [NAME], [PRIVACY EMAIL].

---

## Drafting notes (remove before publishing)

Every claim above maps to code or a decision; do not publish a claim that is not yet true in production.

| Claim | Where it is true | Status |
|---|---|---|
| Per-user data key wrapped by a master key; content bound to account, table, column, row | `pa_sakha_core.crypto`, `db/keyring.py`, [ADR 0017](../adr/0017-envelope-encryption-and-crypto-shred-scope.md) | Built (PR #62); during the beta the root key is `PA_SAKHA_LOCAL_ROOT_KEY` on the founder's computer (`keys.py`), KMS in staging with #18 |
| Each request sees only the user's rows | Forced row-level security, `pa_sakha_app` role ([ADR 0017](../adr/0017-envelope-encryption-and-crypto-shred-scope.md)) | Built |
| Founder's access during the beta: recorded reads of shared turns and reported replies, shown to the person; notes to the team read by hand | `pa_sakha_core.debug` (`read_capture`, `read_report`), `pa_sakha_core.feedback`, [ADR 0009](../adr/0009-security-privacy-baseline.md) | Built; no approval step or time limit, and no technical bar on the founder's standing access, which the text says; a bar must exist before public launch |
| Monitoring holds no content and uses a random id | `pa_sakha_core.telemetry`, [ADR 0020](../adr/0020-metadata-only-tracing.md) | Built (PR #72); Logfire project with #17 |
| Usage records hold no content; per request for 13 months, then user-less totals; rolled up on deletion | `model_calls` table (PR #69), `workflows.retire_ledger`, `accounts.delete_account` | Built |
| Deletion: immediate in live system, complete when backups age out | [ADR 0017](../adr/0017-envelope-encryption-and-crypto-shred-scope.md); `delete_account`; `tools/stack.sh backup` deletes backups older than 30 days | Built for the beta: pruning runs with each backup, so a backup older than 30 days survives only if no backup is made after it; RDS's cap with #18 |
| Login provider deletion | `delete_user` in `auth.py`, `identity_deletions_owed` | Built with its retrying outbox (#65); a no-op in invite mode, where sign-ins cascade with the account |
| See, correct, export, delete items in the app | `pa_sakha_core.rights`, `/v1/memory`, `/v1/export`, `DELETE /v1/dumps/{id}` (#32) | Built in the API, the phone and the web; the export leaves out files, notes to the team, report notes, consent and sign-in records and the action log, which the text says |
| Deleting an item removes the memories built from it | `rights.delete_event`: items, facts it alone supports, orphaned people | Built (#32) |
| A deleted account or item is not brought back by a restored backup; the record of it holds ids and a time only, for 35 days | `pa_sakha_core.db.erasures`, `db.undone`, [after a restore](../architecture/after-a-restore.md) | Built; `tools/stack.sh drill` ran it on the founder's real backup on 2026-11-07; not yet against RDS (#18) |
| Consent before anything is collected | One notice accepted with the 18+ (`accounts.passed_gate`, `NOTICE_VERSION`) | Built; no separate consent for sensitive data or transfers, and withdrawal is account deletion, which the text says |
| Google keeps 55 days and its free tier trains; Groq keeps nothing | `models.free.toml` `retention_days`, `zdr`, `trains`, `allowed_by`, `intimate_allowed_by` (A-92, A-97, A-98, A-100, A-102, A-108) | Built; Cerebras, Azure, Pushover and Logfire have no keys in the beta (checked by setting names, 2026-11-07) |
| Invite sign-in, codes and tokens as hashes | `db/sign_ins.py`, `auth.InviteProvider` (ADR 0039) | Built |
| Notes to the team | `pa_sakha_core.feedback`, migration 0069 | Built |

- The honest claim follows [07 section 4.3](../research/07-privacy-legal-safety.md) and [ADR 0009](../adr/0009-security-privacy-baseline.md); "zero-knowledge" and "end-to-end encrypted" are banned words (project rules).
- Separate consent for sensitive information and for sending it to providers abroad follows Nepal Privacy Act s.12(4) (consent before giving health, family, employment or financial details to anyone else; the Act has no transfer rule) and itemised consent for India's DPDP Rules 2025; see [12](../research/12-legal-drafting-facts.md) for the verified provisions.
- India DPDP Rule 3 (in force 2027-05-13) needs a notice "understandable independently of any other information", an itemised description of the data and purposes, and links to withdraw consent, exercise rights and complain to the Board; Rule 14(3) caps grievance answers at 90 days and needs the period published ([12](../research/12-legal-drafting-facts.md)).
- Section 6's promise that a typed intimate message goes to a provider that keeps nothing first is what the router enforces (`NoZdrRouteError`, PR #69): Groq's endpoints are `zdr = true` since A-27, and only a tier whose `intimate_allowed_by` names A-108 adds the free Gemini keys after them; a turn that read the calendar skips every endpoint that trains (`NotOnProviderData`).
  Only the current message is checked (`safety.is_personal` in `chat.py`, `extract.py`, `rituals.py`); earlier messages go with later turns as conversation, and Talk's card carries the last messages to Gemini Live, which A-97 accepted and the text now says.
- Google's free tier (A-92), for counsel ([report 42](../research/42-gemini-speech-on-the-free-keys.md), checked 2026-11-03):
  The founder decided on 2026-11-03 to use Gemini anyway (A-93).
  Google's terms say "Do not submit sensitive, confidential, or personal information to the Unpaid Services", which is what A-92 sends ([terms](https://aistudio.google.com/docs/terms#data-use-unpaid)).
  The 55 days are the abuse-monitoring copy ([usage policies](https://aistudio.google.com/docs/usage-policies#how-we-handle-data)); no period is published for what the free tier keeps to improve Google's products or shows its reviewers.
  Voice clips and spoken replies go to Gemini whatever they are about, since a clip is heard before anything knows its subject; dumps, chat captures and chat turns (A-97, 2026-11-04) keep the current message away from it when it is about the most personal things, not the conversation before it.
  The free tier may not serve users in the European Economic Area, Switzerland or the United Kingdom ([terms, Use Restrictions](https://aistudio.google.com/docs/terms#use-restrictions)), and Sakha has no check on where a user is.
- DeepSeek is not listed because the router never serves it to a person (it trains and is not Google, `router.py`); it is in the free registry for synthetic evals only; adding it needs a founder decision (Q-17, #68) and a policy update, because it processes data in China.
- Open for counsel: whether the controller is the Nepal entity or a foreign parent (#1), the Nepali and Hindi versions, the one-year log rule, the nominee right, and whether Washington's My Health My Data Act needs a separate health-data consent for US users ([07 section 1.6](../research/07-privacy-legal-safety.md)).
