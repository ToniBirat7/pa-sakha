# 31. Alert channels, and Telegram in Nepal

Asked for Q-56 (where an alert should reach the founder), 2026-10-08.
Every fact below was checked on 2026-10-08 at the URL beside it; anything not found is marked unverified.
The alerts carry counts only, never a person's content (`pa_sakha_core.ops`, migration 0046).

## 1. Telegram is blocked in Nepal

- The Nepal Telecommunications Authority directed providers to block Telegram on 2025-07-18, citing fraud and other crime on it ([IFEX](https://ifex.org/nepal-government-bans-telegram-app-for-enabling-criminal-activities/), [myRepublica](https://myrepublica.nagariknetwork.com/news/nta-bans-telegram-app-in-nepal-55-42.html)).
- OONI recorded the block as ongoing ([OONI](https://explorer.ooni.org/findings/284032502800)).
- After the September 2025 protests the other platforms were reopened, but the NTA said the Telegram restriction still stands; many internet providers had reopened it without permission and were warned, while Nepal Telecom and Ncell kept it blocked ([Techpana, 2025-10-12](https://techpana.com/2025/153500/ban-on-other-social-media-platforms-lifted-but-telegram-still-restricted-isps-warned-of-action-of-reopening-it)).
- Telegram applied to register in Nepal in August 2025 ([Kathmandu Post](https://kathmandupost.com/science-technology/2025/08/27/telegram-moves-to-register-in-nepal-after-government-ban)).
- Unverified: any lifting in 2026; none was found.
- Searched again on 2026-10-10, in English and in Nepali: still no report of a lifting or of a completed registration. The newest dated source remains Techpana's of 2025-10-12, so the state today is unverified, not confirmed either way; in early September 2025 Telegram was listed as still in the registration process ([Annapurna Express](https://theannapurnaexpress.com/story/58255/)). One test on an Ncell or Nepal Telecom SIM without a VPN would settle it.

Consequence beyond alerts: the concierge pilot (#23) and ADR 0012's "Telegram bot" surface assume Telegram reaches people in Nepal on mobile data, which the two mobile operators block (Q-57).

## 2. Channels for an alert

| Channel | Cost at 10 to 100 a month | Nepal | What the provider sees | Setup |
|---|---|---|---|---|
| Pushover | $4.99 once per platform after a 30-day trial ([pricing](https://pushover.net/pricing)); 10,000 messages a month free per account ([API](https://pushover.net/api)) | Unverified | Deleted once delivered, or after 21 days ([privacy](https://pushover.net/privacy)); optional end-to-end encryption with a key on the device ([API](https://pushover.net/api)) | An account and an app token |
| SNS to email, from CloudWatch alarms | 10 alarm metrics free, then $0.10 each a month ([CloudWatch](https://aws.amazon.com/cloudwatch/pricing/)); email from SNS: first 1,000 a month free (secondary source, [CloudZero](https://www.cloudzero.com/blog/aws-sns-pricing)) | Email works anywhere | AWS and the mailbox provider | Part of the AWS account staging needs (#18) |
| SES email | $0.10 per 1,000 ([SES](https://aws.amazon.com/ses/pricing/)); a new account's sandbox still sends to verified addresses ([SES](https://docs.aws.amazon.com/ses/latest/dg/request-production-access.html)) | Email works anywhere | AWS and the mailbox provider | Verify the address |
| ntfy | Hosted free without sign-up (the topic name is the secret), or $6 a month for reserved topics ([ntfy.sh](https://ntfy.sh/)); self-hosting is free, Apache 2.0 or GPLv2 ([GitHub](https://github.com/binwiederhier/ntfy)) | Unverified | Cached 12 hours, no end-to-end encryption ([privacy](https://docs.ntfy.sh/privacy/)) | Android needs "instant delivery" for prompt alerts ([docs](https://docs.ntfy.sh/subscribe/phone/)) |
| SNS SMS | $0.2327 a message to Nepal ([pricing](https://aws.amazon.com/end-user-messaging/pricing/)); the default spend limit is $1 a month ([SNS](https://docs.aws.amazon.com/sns/latest/dg/sms_preferences.html)) | Supported with sender ids, one carrier partner ([AWS](https://docs.aws.amazon.com/sms-voice/latest/userguide/phone-numbers-sms-by-country.html)); delivery to Ncell or Nepal Telecom unverified | The carrier | Sandbox of 10 verified numbers ([SNS](https://docs.aws.amazon.com/sns/latest/dg/sns-sms-sandbox.html)) |
| Telegram bot | Free ([Bot FAQ](https://core.telegram.org/bots/faq)) | Blocked on mobile data (section 1) | Stored on Telegram's servers, not end-to-end ([FAQ](https://telegram.org/faq)) | A bot token |

AWS Chatbot posts only to Slack, Microsoft Teams and Amazon Chime ([AWS](https://docs.aws.amazon.com/chatbot/latest/adminguide/what-is.html)).

## 3. Recommendation (mine)

Pushover first: one payment, a quota far above need, and an emergency priority that repeats until acknowledged ([API](https://pushover.net/api)).
CloudWatch alarms to an SNS email as the second, because they fire from AWS's side when the API itself is down, which an alert sent by the API cannot.
Not Telegram while Nepal's mobile operators block it, and not SMS at about $0.23 a message with delivery to Nepali networks unverified.
The choice is the founder's (Q-56).

## 4. Channels for the pilot, if not Telegram (added 2026-10-10)

Asked for Q-57.
Checked on 2026-10-10 at the URL beside each fact; prices from resellers' pages are marked as such.

| Channel | Reaches a phone in Nepal | May an AI assistant run on it | Cost for 30 people, 3 weeks | What is still to build |
|---|---|---|---|---|
| Telegram bot (as built) | Blocked on Nepal Telecom and Ncell mobile data (section 1); works abroad | Yes | Free | Nothing |
| WhatsApp Business Platform | Yes | No: since 2026-01-15 its terms bar AI providers from distributing an assistant as the main service ([respond.io](https://respond.io/blog/whatsapp-general-purpose-chatbots-ban), [Business Standard](https://www.business-standard.com/technology/tech-news/meta-bans-ai-chatbots-from-whatsapp-business-api-chatgpt-to-shut-down-jan-2026-125102200335_1.html)); ADR 0012 already records this | Not applicable | Not applicable |
| Viber bot | Yes; Viber completed its registration in Nepal in 2025 ([Annapurna Express](https://theannapurnaexpress.com/story/58255/)) | Not checked | EUR 100 a month for each bot made after 2024-02-05, plus a charge for each message the bot starts outside a 24-hour session, as resellers report it ([respond.io](https://respond.io/blog/viber-bot-pricing), [SleekFlow](https://help.sleekflow.io/viber/viber-channel-overview)); Viber's own rate sheet was not found | A second bot adapter, and the morning and evening prompts are exactly the messages that are charged |
| Our own web app | Yes, any browser | Ours | Free beyond staging (#18) | The web app has no notifications: nothing reminds a person at 08:00, which a ritual retention measure depends on |
| Our own Android app | Yes | Ours | Free beyond staging (#18) | Built with notifications, but paused at M3 and not yet run on a phone; a build to hand out |

What this changes (mine): when the pilot was planned on Day 1 there was no app, and a bot was the cheap way to learn.
Now the rituals, the question cards and the inbox exist on web and Android, and a pilot on them would also lift A-15's limit, since transcripts given through our own app under its own consent are ours to ask for.
Against it: the pilot would then measure the product rather than the idea, it waits on staging (#18) and counsel, and without a reminder on a phone the 30% week-3 gate would be measuring the missing reminder.
The choice is the founder's (Q-57).
