# Sakha pilot: information and consent (draft v0)

> DRAFT - pending review by qualified legal counsel (#1, #21).
> Not published and not legal advice.
> For the Telegram concierge pilot (#23) only; the product uses the [Privacy Policy](privacy-policy.md) and [Terms](terms-of-service.md).
> This page is also the bot's privacy policy required by Telegram's bot developer terms.
> Drafting notes for reviewers are at the end and are removed before publishing.

## What this pilot is

Sakha is an early AI planning assistant.
For [3] weeks, a Telegram bot sends you a short morning plan prompt and an evening check-in, and you reply in any mix of English, Nepali or Hindi.
The goal is to learn how people plan their day and what helps, before we build the app.
It is run by [FOUNDER NAME], [CITY], who is personally responsible for your data during the pilot ("I", "me").
Taking part is voluntary, [unpaid], and you can stop at any time.

## Before you join, please know

1. **It is an AI, with a person behind it.**
   Replies are written by an AI model.
   I read the conversations to run the pilot and improve the prompts, so a human sees what you write.
   Do not share anything you would not want me to read.
2. **It is not for emergencies or health advice.**
   Sakha is a planner, not therapy, counselling or medical care.
   If you are in danger or thinking about harming yourself, contact the services in the [Crisis protocol](crisis-protocol.md), which the bot also sends if it notices signs of crisis.
3. **Keep it to planning.**
   During the pilot the bot does not discuss health, relationships or other very personal topics in depth, because the AI providers we can use today keep requests for a short time (point 5).
   If you raise one, it will say so and point you to people who can help.
4. **Telegram sees your messages.**
   Chats with bots are not end-to-end encrypted; Telegram stores them on its servers under its own [privacy policy](https://telegram.org/privacy), and the bot receives your Telegram name, username and profile photo.
5. **AI providers process your messages.**
   To write a reply, the text of your recent messages (never your Telegram name or username) is sent to one of: OpenAI, Anthropic or Google, mainly in the United States.
   They do not train on it; they keep it for 30 to 55 days to detect abuse and then delete it.
   By joining you consent to this transfer outside your country.
6. **You must be 18 or older.**

## What I keep, and for how long

| Data | Why | Kept |
|---|---|---|
| Your messages and the bot's replies | To run the pilot | Encrypted in our database (Mumbai, India); deleted within [30] days after the pilot ends |
| Your Telegram user id | To send you the prompts | Deleted within [30] days after the pilot ends |
| Whether you replied each day, and when | To measure whether the rituals help | Kept without your id or name, as counts |
| My written notes on patterns (for example "people plan in the evening, not the morning") | To design the app | Kept, with no names, quotes that identify you, or personal details |

I do not collect your messages to build AI training or evaluation datasets, do not sell anything, and do not share your data with anyone other than the providers above.
Technical monitoring records only timings, error codes and costs, never message text.

## Your choices

- Send `/stop` to stop receiving prompts.
- Send `/delete` to stop and have me delete your messages and Telegram id within [7] days.
- Ask me anything at [PILOT CONTACT].
- Complain to me first; if I do not resolve it, you may complain to the authority in your country (in India, the Data Protection Board of India).

## Consent

The bot asks you to confirm each point separately before the pilot starts:

- [ ] I am 18 or older.
- [ ] I understand Sakha is an AI, that [FOUNDER NAME] reads the conversations, and that Sakha is not for emergencies or health advice.
- [ ] I agree that my messages are stored as described above and sent to the AI providers listed, outside my country.
- [ ] I understand I can send `/stop` or `/delete` at any time.

If you do not confirm all four, the bot does not start and deletes the conversation.

---

## Drafting notes (remove before publishing)

- **Decided ([Q-18, #74](https://github.com/ToniBirat7/pa-sakha/issues/74), 2026-09-26): intimate topics stay out of the pilot.**
  The router refuses intimate turns while every endpoint is `zdr = false` (`NoZdrRouteError`; the override works only in local and test), so point 3 describes what the code will do today.
  The alternative is a pilot-only exception with explicit disclosure of 30 to 55 days of provider retention, which needs an ADR and a code change; it would teach more about real brain dumps but exposes pilot users' intimate text to non-ZDR retention.
- **Decided ([Q-19, #75](https://github.com/ToniBirat7/pa-sakha/issues/75), 2026-09-26): no transcripts from the pilot; SakhaMemBench v0 is synthetic.**
  The plan (M1) and #23 say "consented, anonymized transcript collection" as seed data for evals.
  Telegram's bot developer terms section 4.3 prohibit "any form of data collection aimed at creating large datasets, machine learning models and AI products", and section 4.2(c) requires deleting all data obtained through the Bot Platform when the bot stops ([telegram.org/tos/bot-developers](https://telegram.org/tos/bot-developers), checked 2026-09-26).
  So this draft collects no eval data from Telegram.
  Options: build eval data synthetically (SakhaMemBench personas), or collect donated excerpts later through our own app with its own consent.
- Telegram section 4.4(a) requires bot data encrypted at rest and stored apart from its key; storing pilot messages as sealed `events` under the per-user key ([ADR 0017](../adr/0017-envelope-encryption-and-crypto-shred-scope.md)) meets that.
- Telegram section 4 requires an accessible privacy policy for the bot; the bot links to this page.
- The founder reading conversations is a pilot-only exception to "no standing human access" in [ADR 0009](../adr/0009-security-privacy-baseline.md); it is disclosed and ends with the pilot.
- Provider retention: OpenAI up to 30 days, Anthropic up to 30 days (flagged content up to 2 years), Google Gemini API 55 days ([12](../research/12-legal-drafting-facts.md)).
- Separate, itemised confirmations follow India DPDP Rule 3 and the Nepal Individual Privacy Act's consent requirement for sensitive data and transfers ([12](../research/12-legal-drafting-facts.md)).
- Needs a Nepali translation before recruiting Nepal participants; the English text is the reviewed master.
