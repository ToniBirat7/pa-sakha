# Concierge pilot bot (#23)

Telegram bot for the 3-week morning plan and evening check-in pilot.
It stores messages sealed under each participant's key in the same database as the API, and runs model replies through `LlmRuntime` on the `fast` tier.
What participants agree to is [docs/legal/pilot-consent.md](../../docs/legal/pilot-consent.md); keep the bot's texts (`texts.py`) in step with it.

## Safety order for every message

1. Crisis keyword screen (English, Nepali, Hindi, romanised): fixed resources for the participant's country, a content-free alert to the founder, no model call.
2. Personal-topic keyword screen: fixed redirect, no model call (A-14).
3. Model reply; if the model flags a personal topic, its reply is replaced by the redirect.

Messages from steps 1 and 2, and flagged ones from step 3, are stored as held and never sent to a model again.
The screens are keyword lists in `safety.py`, not a classifier; the founder reviews them before the pilot and reviews every alert the same day.

## Before the pilot (founder)

1. Counsel has reviewed the drafts in [docs/legal](../../docs/legal/README.md), and each crisis number in `safety.py` has been called from its country.
2. Create the bot with @BotFather; turn off "Allow Groups".
3. Publish [pilot-consent.md](../../docs/legal/pilot-consent.md) at a public URL, with the placeholders filled.
4. Provider API keys (#20) and a root key for the database.

## Run

```sh
export PA_SAKHA_LOCAL_ROOT_KEY=...            # keep it: losing it makes stored messages unreadable
export PA_SAKHA_OPENAI_API_KEY=... PA_SAKHA_GEMINI_API_KEY=... PA_SAKHA_ANTHROPIC_API_KEY=...
export PA_SAKHA_PILOT_TELEGRAM_BOT_TOKEN=...
export PA_SAKHA_PILOT_CONSENT_URL=https://...
export PA_SAKHA_PILOT_ADMIN_CHAT_ID=...       # your own chat id, for crisis alerts
export PA_SAKHA_PILOT_ENDS_ON=2026-11-15      # prompts and reading stop after this day
.venv/bin/python -m pa_sakha_pilot
```

Prompts go out at 08:00 and 20:30 in each participant's time zone (`PA_SAKHA_PILOT_MORNING_AT`, `PA_SAKHA_PILOT_EVENING_AT`), once a day, within a 2-hour window.

## Founder tools

- `python -m pa_sakha_pilot.admin read <telegram id> --reason "<why>"` decrypts one conversation; every use is logged, and it stops working after `ENDS_ON`.
- `python -m pa_sakha_pilot.admin report` prints ritual replies by week (the week-3 retention gate) and crisis screen counts by day; no ids.
- `python -m pa_sakha_pilot.admin purge --yes` deletes every participant; run it within 30 days of the pilot ending (pilot-consent.md).
