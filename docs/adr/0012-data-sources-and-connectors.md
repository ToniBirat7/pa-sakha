# 0012. Data sources and connectors: official APIs, user uploads, own extension; no scraping

- Status: Accepted
- Date: 2026-09-25
- Deciders: founder

## Context

Most "gradual discovery" data is not reachable through official APIs from South Asia: no YouTube watch-history API, Instagram personal accounts closed, Data Portability API EEA/UK only, Maps Timeline on device ([06 TL;DR](../research/06-connectors-and-data.md)).
Google Calendar, Contacts, Tasks and gmail.send are sensitive scopes (free verification); Gmail read is restricted and needs a yearly CASA assessment (about USD 540-4,500).
Unverified Google apps are capped at 100 users.
WhatsApp bans general-purpose AI assistants on its Business API since 2026-01-15; Telegram allows bots.
Note, 2026-10-10: Telegram has been blocked in Nepal since 2025-07-18, on the two mobile networks at least, and no lifting was found ([report 31](../research/31-alert-channels-and-telegram-in-nepal.md)); whether the Telegram bot stays a surface for Nepal is Q-57.
Composio's official pricing is 100k free calls per month, then $0.0003 per call (verified 2026-09-25).

## Decision

- Primary data source is the conversation itself (onboarding interview, dumps, rituals).
- Build in-house with our own verified OAuth clients: Google Calendar, Contacts, Tasks, gmail.send, YouTube subscriptions, drive.file; Microsoft Graph in the growth phase; Telegram bot.
- Start Google brand and sensitive-scope verification in M0.
- Gmail read only after CASA, and only if users rank email as a top job.
- Browsing history and YouTube history come from our own Chrome MV3 extension with a single disclosed purpose.
- Optional imports (Google Takeout, Meta DYI, WhatsApp chat export, LinkedIn export) are parsed with only derived signals kept.
- Long-tail connectors go through Composio or self-hosted Nango behind our own connector interface.
- Never: scraping, userbots, private APIs, cookie replay, Accessibility-API harvesting, SMS reading.
- Nepal job boards (Merojob, KumariJob) through partnership, not scraping.

## Consequences

- Personalization starts slower and is explicit; the product asks rather than infers invasively.
- Push channels (Gmail Pub/Sub, Calendar watch) need a renewal scheduler.
