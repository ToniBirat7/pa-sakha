# 06 - Connectors and personal data ingestion (as of 2026-09-25)

Scope: which personal data sources pa-sakha can actually reach, legally and technically, and at what cost.
Audience: founder and engineering, for connector roadmap decisions.
Method: web research on 2025-2026 sources, official docs fetched where possible.
Anything marked "(unverified)" comes from memory or a single secondary source and must be checked before building on it.
The web search budget ran out mid-research, so some secondary items (Takeout export formats, WhatsApp export limits, Safari/Firefox details) rely on prior knowledge and are flagged.

Corrections (2026-10-01, sources in [report 17 section 2](17-context-sources-2026.md)): self-hosted Nango's free edition no longer covers tools or syncs and is under the Elastic License 2.0; Composio's paid plan is "Pro" at USD 29 with a USD 29 usage credit (the free 100,000 calls and USD 0.0003 a call are unchanged); the Data Portability API covers the EU, Switzerland and the UK, not the whole EEA; Google Workspace APIs have new quotas for projects created from 2026-05-01 with charges above daily thresholds planned; the Calendar API now lists narrower scopes.
The conclusions below stand.

## TL;DR

1. The founder's "gradual discovery" list (Instagram follows, YouTube history, Chrome history, places visited) is mostly NOT reachable through official APIs for a Nepal-based user.
   The realistic paths are (a) a browser extension, (b) user-uploaded data exports, and (c) on-device mobile APIs.
2. Google Calendar, Contacts, Tasks, and Gmail send are "sensitive" scopes: free verification, a few weeks, no paid audit.
   Gmail read and full Drive read are "restricted" scopes: annual CASA security assessment, now roughly USD 540-4,500 per year and 4-12+ weeks ([deepstrike](https://deepstrike.io/blog/google-casa-security-assessment-2025), [Google](https://developers.google.com/identity/protocols/oauth2/production-readiness/restricted-scope-verification)).
3. Google's Data Portability API (the only official way to get YouTube watch history, Search activity, and Chrome history server-side) is limited to EEA/UK users and to "porting" use cases, so it does not help a South Asian launch ([Google policy](https://developers.google.com/data-portability/policy), [DTI 2025](https://dtinit.org/blog/2025/03/03/report-out-portability-in-practice)).
4. Meta banned general-purpose AI assistants from the WhatsApp Business API from 2026-01-15; only the EEA (EC interim measures, June 2026), Italy and Brazil have forced exceptions ([TechCrunch](https://techcrunch.com/2025/10/18/whatssapp-changes-its-terms-to-bar-general-purpose-chatbots-from-its-platform), [EC](https://ec.europa.eu/commission/presscorner/detail/en/ip_26_1276)).
   Sakha cannot use WhatsApp as its chat surface in Nepal/India. Telegram can.
5. Several consumer APIs are effectively closed to a startup: Spotify (5 dev users, extended quota needs 250k MAU and a registered org), Instagram personal accounts (no API since Dec 2024), LinkedIn (4 profile fields), Strava (explicit AI-use ban), Indeed (no public API), Udemy (affiliate API discontinued 2025-01-01).
6. Managed connector platforms are fine for the long tail; Composio's official pricing for signups from 2026-08-15 is 100k free tool calls per month, then $29/month Scale with $0.0003 per call over 100k ([composio.dev/pricing](https://composio.dev/pricing), verified 2026-09-25). A competitor blog reporting a 13-16x overage increase ([Scalekit](https://www.scalekit.com/blog/composio-pricing-change)) conflicts with the official page; trust the official page.
   Build Google and Microsoft in-house with your own OAuth clients. Use Nango (self-hostable) or similar for the long tail.
7. Do not build core features on scraping, userbots, Accessibility-API harvesting of other apps, or SMS reading.
   They violate ToS or store policy, get accounts banned, and can kill the app store listing.

## 1. Google

### 1.1 OAuth scope tiers (the single most important constraint)

Google classifies scopes as non-sensitive, sensitive, or restricted.
Unverified apps requesting sensitive or restricted scopes are capped at 100 new users for the lifetime of the project, and the cap cannot be reset ([Google Cloud Help](https://support.google.com/cloud/answer/7454865?hl=en), [Unipile 2026](https://www.unipile.com/google-oauth-100-user-limit/)).
Sensitive-scope verification is free and typically takes days to a few weeks; brand verification alone is 2-3 business days ([Google](https://developers.google.com/identity/protocols/oauth2/production-readiness/restricted-scope-verification)).
Restricted scopes additionally require a CASA (Cloud Application Security Assessment) by a Google-empanelled lab if data is accessed "from or through a third-party server", renewed at least every 12 months ([Google](https://developers.google.com/identity/protocols/oauth2/production-readiness/restricted-scope-verification)).
2026 CASA Tier 2 via self-serve labs is reported at about USD 540-1,000 per year, and USD 500-4,500 depending on tier; the older manual assessment cost USD 15,000-75,000 ([deepstrike 2026](https://deepstrike.io/blog/google-casa-security-assessment-2025)).
Several startups report passing Tier 2 in days to weeks ([Orbis](https://meetorbis.com/blog/how-we-passed-google-casa-tier-2-with-claude), [CellCog](https://cellcog.ai/blog/casa-security-assessment/)).
End-to-end restricted verification is 4-12+ weeks ([deepstrike](https://deepstrike.io/blog/google-casa-security-assessment-2025)).
Gotcha: apps in "Testing" publishing status get refresh tokens that expire after 7 days (unverified from this session, well-known Google behavior), so beta testers will be logged out weekly until the app is "In production".

Gmail scope classification, fetched from the official scope page ([Google Gmail scopes](https://developers.google.com/workspace/gmail/api/auth/scopes)):

| Gmail scope | Class | Implication |
|---|---|---|
| gmail.labels | non-sensitive | labels only, useless for context |
| gmail.send | sensitive | Sakha can SEND mail without CASA |
| gmail.readonly | restricted | reading inbox needs CASA |
| gmail.metadata | restricted | even headers-only needs CASA |
| gmail.compose | restricted | drafts need CASA (surprising) |
| gmail.modify | restricted | needs CASA |

Calendar: full `calendar` and `calendar.events` are sensitive (no CASA) ([Google Calendar auth](https://developers.google.com/workspace/calendar/api/auth)).
The fetched page summary listed `calendar.readonly` and `calendar.events.readonly` as non-sensitive; historically they were sensitive, so verify in the Cloud console before relying on it.
Contacts (People API `contacts.readonly`) and Tasks (`tasks`) are sensitive scopes (unverified classification from this session, consistent with Google's historic lists).
Drive: `drive.file` (only files the user picks or the app creates) is non-sensitive and is the right default; `drive.readonly` and `drive` are restricted and need CASA (unverified from this session, consistent with Google's restricted-scope list).

Recommendation: launch with Calendar + Contacts + Tasks + gmail.send + drive.file (sensitive tier only, no CASA), then add gmail.readonly with CASA Tier 2 once there is paying demand.
Budget roughly USD 1-5k per year and one engineer-month for the first CASA cycle, including fixing findings.

### 1.2 YouTube Data API

Watch history is not available.
The `HL` (history) and `WL` (watch later) playlist IDs still appear but `playlistItems.list` returns empty lists, and has since about 2016 ([YouTube revision history](https://developers.google.com/youtube/v3/revision_history), [Google issue tracker](https://issuetracker.google.com/issues/35172816)).
What remains via OAuth (`youtube.readonly`): the user's subscriptions, their own playlists, liked videos (LL playlist, unverified whether still populated), and channel info.
Subscriptions alone are a strong interest signal and are cheap to fetch.
Quota: 10,000 units/day per project for most endpoints, and the fetched quota page now describes a separate default bucket of 100 `search.list` calls/day ([YouTube quota](https://developers.google.com/youtube/v3/determine_quota_cost)).
Search at scale needs a quota increase request (audit by YouTube API Services team); plan for it early if Sakha recommends videos.

### 1.3 Data Portability API (the "official Takeout API")

Resource groups include Chrome history/bookmarks, My Activity (Search, YouTube, Maps, Play, Shopping), Maps saved places, YouTube channel/playlists/subscriptions, Discover follows, Fitbit device events ([Google scopes](https://developers.google.com/data-portability/user-guide/scopes)).
Since 2025-02-20 it supports time-based access (30 or 180 days) with 24-hour refreshes and time filters on `my_activity` and `chrome_history` ([release notes](https://developers.google.com/data-portability/docs/release-notes)).
It is only available in select jurisdictions, notably the EU/EEA and UK, with no timeline for expansion ([DTI, March 2025](https://dtinit.org/blog/2025/03/03/report-out-portability-in-practice)).
It is not available to users under 18 ([overview](https://developers.google.com/data-portability/user-guide/overview)).
The policy restricts it to apps whose primary purpose is moving or copying data to another service, with use limited to features visible in the UI; restricted scopes require CASA ([policy](https://developers.google.com/data-portability/policy)).
Verdict for pa-sakha: P2, only for an EU/UK expansion, and only framed as "bring your Google history into Sakha".
It does not help Nepal/India users.

### 1.4 Google Maps Timeline

Timeline moved from Google servers to on-device storage during 2024-2025; users had to migrate or lose data ([Android Police](https://www.androidpolice.com/google-maps-timeline-location-data-on-device-migration/), [heise](https://www.heise.de/en/news/Google-Maps-If-you-want-to-keep-your-timeline-you-have-to-act-10218699.html), [MileageWise 2025](https://www.mileagewise.com/help/google-maps-timeline-changed-in-2025/)).
There is no server-side API to a user's Timeline.
The Data Portability API still exposes Maps My Activity, starred places, and some Maps profile data, EEA/UK only.
The remaining user path is the on-device "Export Timeline data" option in Maps settings, producing a JSON file the user can share (unverified exact menu path and format).
Better path for Sakha: collect location from its own mobile app with explicit consent (significant-location changes on iOS, geofences on Android), not from Google.

### 1.5 Google Fit, Health Connect, Google Health API

Google Fit APIs stopped new sign-ups on 2024-05-01 and shut down at the end of 2026 ([Android migration FAQ](https://developer.android.com/health-and-fitness/health-connect/migration/fit/faq), [Mindbowser 2026](https://www.mindbowser.com/google-fit-to-health-connect/)).
Health Connect is the Android replacement, on-device, built into Android 14+ ([Wikipedia](https://en.wikipedia.org/wiki/Health_Connect)).
Health Connect defaults to reading only 30 days before the first permission grant; older data needs `PERMISSION_READ_HEALTH_DATA_HISTORY`, and background reads need `READ_HEALTH_DATA_IN_BACKGROUND` ([Android docs](https://developer.android.com/health-and-fitness/health-connect/read-data)).
Google Play requires a health-permissions declaration for Health Connect access (unverified detail, standard Play policy).
The Fitbit Web API is being replaced by the Google Health API, launched around end of May 2026, with legacy Fitbit endpoints decommissioned around 2026-09-30 and users forced to re-consent ([Fitbit community](https://community.fitbit.com/t5/Web-API-Development/Introducing-the-next-phase-of-the-Fitbit-Web-API/td-p/5821061), [Validic](https://help.validic.com/space/VCS/5513478151/Fitbit+to+Google+Health+API+Developer+Transition+Guide)).

## 2. Microsoft, Apple, productivity tools

### 2.1 Microsoft Graph (Outlook mail/calendar, OneDrive, To Do)

Microsoft Graph supports personal Microsoft accounts (outlook.com, hotmail) with delegated permissions such as Mail.Read, Calendars.ReadWrite, Files.Read, Tasks.ReadWrite ([OneDrive permissions](https://learn.microsoft.com/en-us/onedrive/developer/rest-api/concepts/permissions_reference?view=odsp-graph-online)).
There is no paid security assessment comparable to CASA for personal-account delegated access.
Publisher verification through the Microsoft partner program is free and removes the "unverified" label ([Unipile 2026](https://www.unipile.com/microsoft-graph-oauth-email/)).
Work/school tenants may block user consent and require admin approval ([Microsoft Q&A](https://learn.microsoft.com/en-us/answers/questions/5709982/tenant-specific-admin-approval-required-issue-afte)).
Graph change-notification subscriptions provide push; mail subscriptions expire within days and must be renewed (unverified exact max, about 7 days).
Verdict: Outlook email read is far cheaper to integrate than Gmail read. Still, Gmail share in South Asia is much higher, so Microsoft is P1.

### 2.2 Apple

There is no public iCloud API for mail, photos, notes, or reminders.
EventKit (calendars and reminders) and Contacts are on-device frameworks on iOS, iPadOS, macOS, watchOS, with full-access and write-only authorization levels ([Apple EventKit](https://developer.apple.com/documentation/eventkit)).
So iOS calendar/reminders data reaches Sakha only through the Sakha iOS or macOS app, synced up with consent.
iCloud Calendar and Contacts are reachable server-side via CalDAV/CardDAV using an app-specific password the user generates (unverified from this session; long-standing Apple behavior).
Asking users to paste an app-specific password is high-friction and trains a bad security habit; use it only as an advanced option.
HealthKit is on-device only, needs the iOS app, and App Store rules restrict use of health data for advertising and data mining (unverified exact guideline numbering, check App Store Review Guideline 5.1.3).
Screen Time data is not exportable to third parties except through the privacy-preserving DeviceActivity framework, which cannot send raw usage off-device (unverified).

### 2.3 Notion, Todoist, Slack, Discord, Telegram

Notion: public OAuth integrations are free; the user chooses which pages to share; rate limit about 3 requests/second per integration (unverified).
Todoist: free REST API with OAuth, good for tasks import/export (unverified pricing, historically free).
Slack: since 2025-05-29, commercially distributed non-Marketplace apps are limited to 1 request/minute and 15 messages per call on `conversations.history`; internal apps keep 50+ req/min ([Slack changelog](https://docs.slack.dev/changelog/2025/05/29/rate-limit-changes-for-non-marketplace-apps/)).
Slack is a work tool; for pa-sakha it is P2, and needs Marketplace approval to be usable at all.
Discord: OAuth scopes give identity and guild list, not message history; self-bots (automating a user account) violate Discord's ToS (unverified from this session, long-standing policy). Verdict: never for ingestion.
Telegram: the Bot API is free and fully allowed, and a Telegram bot is an excellent Sakha chat channel in South Asia ([Telegram](https://core.telegram.org/api)).
Telegram Business lets Premium users connect a bot that processes and answers their chats on their behalf, which is a sanctioned path to personal chats with consent ([Telegram bots](https://core.telegram.org/api/bots)).
User-account automation via MTProto "userbots" violates a strict reading of Telegram's ToS and gets accounts limited ([teleproto FAQ](https://docs.teleproto.dev/faq)). Verdict: bot yes, userbot never.

## 3. Social, media, messaging

### 3.1 WhatsApp

There is no API to a user's personal WhatsApp chats.
The WhatsApp Business Platform is for businesses messaging customers.
Meta changed the Business Solution Terms to bar general-purpose AI assistants, effective immediately for new API users from 2025-10-15 and for everyone from 2026-01-15 ([TechCrunch Oct 2025](https://techcrunch.com/2025/10/18/whatssapp-changes-its-terms-to-bar-general-purpose-chatbots-from-its-platform), [respond.io](https://respond.io/blog/whatsapp-general-purpose-chatbots-ban)).
Italy's AGCM ordered suspension in Dec 2025, Brazil's CADE ordered suspension in Jan 2026, and the European Commission imposed EEA-wide interim measures on 2026-06-09; ChatGPT returned to WhatsApp in the EEA on 2026-07-13 ([EC](https://ec.europa.eu/commission/presscorner/detail/en/ip_26_1276), [TechCrunch Jan 2026](https://techcrunch.com/2026/01/13/brazil-orders-meta-to-suspend-policy-banning-third-party-ai-chatbots-from-whatsapp), [Memeburn](https://memeburn.com/chatgpt-returns-to-whatsapp-in-europe/)).
Nepal and India have no such order, so a "talk to Sakha on WhatsApp" channel is banned there.
Narrow, structured uses (reminders, appointment confirmations as templated notifications) remain allowed ([respond.io](https://respond.io/blog/whatsapp-general-purpose-chatbots-ban)); a reminder-only WhatsApp notification channel might be defensible, but get Meta BSP confirmation first.
User-initiated chat export (.txt, optional media) from the WhatsApp app is legal for the user to share with Sakha.
Export caps are roughly 10,000 messages with media and 40,000 without (unverified).
Exported chats contain other people's messages; process them locally or with strict minimization and delete raw files after extraction.

### 3.2 Instagram / Facebook (Meta)

The Instagram Basic Display API reached end of life on 2024-12-04; personal accounts can no longer be accessed through any official API ([Spotlight](https://spotlightwp.com/help/preparing-for-the-end-of-instagram-basic-display-api-what-to-expect-and-how-to-adapt/), [Behold](https://behold.so/updates/basic-display-api-deprecated/)).
The Instagram API with Instagram Login only supports Business and Creator accounts and does not return a follow list ([gist, April 2026](https://gist.github.com/jameschapman2c/65eff9f54a2d350b17a6ce5127b9fe42)).
The only legitimate path to "who the user follows" is Meta's "Download Your Information" export in JSON, which contains followers/following, liked posts, saved items, and ad interests (unverified exact file layout; delivery minutes to days).
Verdict: DYI import is P1 as an optional onboarding boost; Graph API is never for this purpose.

### 3.3 X (Twitter)

X moved to pay-per-use in Feb 2026; legacy Basic was force-migrated after 2026-06-01 and Pro after 2026-09-01 ([MediaNama](https://www.medianama.com/2026/02/223-x-developer-api-pricing-pay-per-use-model/), [Blotato](https://www.blotato.com/blog/twitter-api-pricing)).
Official rates: post read USD 0.005, user read USD 0.010, following/followers USD 0.010 per resource, likes USD 0.001, post create USD 0.015 (USD 0.20 with a URL); 3M post reads/month cap ([X docs](https://docs.x.com/x-api/getting-started/pricing)).
The cheaper USD 0.001 "owned reads" rate applies only when the authenticated user owns the developer app, so not for third-party users ([X docs](https://docs.x.com/x-api/getting-started/pricing)).
Pulling one user's 500 follows once costs about USD 5; fine as a paid opt-in, too expensive as a default for millions. X data export archive is free. Verdict: P2.

### 3.4 LinkedIn

Sign In with LinkedIn (OIDC) returns id, name, and picture, plus email; everything else needs a partner agreement ([swarmhit](https://www.swarmhit.com/blog/linkedin-profile-api), [connectsafely 2026](https://connectsafely.ai/articles/linkedin-api-complete-guide-2026)).
The DMA Member Data Portability API (3rd party) lets apps fetch a member's full data with consent, but only for members in the EU/EEA and Switzerland ([Microsoft Learn](https://learn.microsoft.com/en-us/linkedin/dma/member-data-portability/member-data-portability-3rd-party/?view=li-dma-data-portability-2026-08), [LinkedIn Help](https://www.linkedin.com/help/linkedin/answer/a6214075)).
For South Asian users: LinkedIn "Get a copy of your data" export (positions, education, skills, connections CSV) or a resume/profile PDF upload.
Scraping LinkedIn with a logged-in account violates the User Agreement and LinkedIn litigates aggressively (hiQ v. LinkedIn ended in a 2022 judgment against hiQ, unverified detail). Verdict: export/PDF P0 for career features; API never beyond login.

### 3.5 Spotify

Development mode apps are limited to 5 allowlisted users and the app owner needs Premium; extended quota since 2025-05-15 requires a registered business with at least 250k MAU ([Spotify blog](https://developer.spotify.com/blog/2025-04-15-updating-the-criteria-for-web-api-extended-access), [Vorp Labs](https://vorplabs.com/agent-tools/spotify-api-changes)).
Audio features, recommendations, and related artists were deprecated for new apps on 2024-11-27; more endpoint families were removed in Feb-Mar 2026 ([Spotify changelog](https://developer.spotify.com/documentation/web-api/references/changes/february-2026), [Medium](https://medium.com/@apollinereymond/spotifys-api-lock-down-the-end-of-open-data-for-the-music-business-0a9bf07dba27)).
Verdict: Web API is effectively unavailable to pa-sakha before 250k MAU. Use the Spotify privacy-page export (account data within days; "extended streaming history" can take up to 30 days, unverified). P2.

### 3.6 Strava and wearables

Strava's November 2024 API agreement allows displaying a user's data only to that user and explicitly prohibits using Strava API data in AI models ([Strava press](https://press.strava.com/articles/updates-to-stravas-api-agreement), [MediaNama](https://www.medianama.com/2024/11/223-strava-revises-api-rules-to-restrict-data-sharing-and-training-ai-models-using-user-data/)).
Developers dispute whether LLM inference counts; Strava has not given a clear public safe harbor ([Strava community](https://communityhub.strava.com/developers-api-7/ai-inference-with-strava-data-is-it-prohibited-under-the-new-api-agreement-13256)).
Verdict: never, unless Strava grants written permission. Read workouts from Health Connect / HealthKit instead, where Strava usually writes them anyway.
Garmin reportedly permits AI use and WHOOP is silent ([Sahha](https://sahha.ai/blog/health-api-ai-restrictions/)); both are niche in Nepal. P2.

## 4. Finance (South Asia)

India: the RBI Account Aggregator framework is live with 60+ financial information providers per AA as of early 2026; FIUs must be certified via Sahamati, and TSPs like Setu handle certification ([HyperVerge](https://hyperverge.co/blog/best-account-aggregators/), [Setu docs](https://docs.setu.co/data/account-aggregator/licenses-and-go-live/go-live)).
No AA publishes a rate card; pricing is negotiated ([HyperVerge](https://hyperverge.co/blog/best-account-aggregators/)).
An FIU generally has to be an entity regulated by a financial sector regulator, which a PA startup is not (unverified; confirm with Setu/Sahamati).
Nepal: there is no production open-banking API a consumer app can use today.
A secondary source describes an NRB draft Open Banking Framework with a Phase 1 deadline of 2026-09-30 and a "Data Access Licence" for fintechs ([Nepal Database](https://www.nepaldatabase.com/nepal-open-banking-guidelines-2026-what-banks-and-fintechs-need-to-know)); I could not find the circular on nrb.org.np, so treat it as unverified.
NRB's September 2026 fintech strategy framework exists but the fetched summary did not mention open banking specifics ([NRB PDF](https://www.nrb.org.np/contents/uploads/2026/09/Strategic-Framework-of-the-Fintech-Strategy-for-Digital-Financial-Services.pdf)).
Android SMS parsing: Google Play only allows READ_SMS for default SMS handlers or listed exceptions, and budgeting apps may not exfiltrate non-financial SMS ([Play policy](https://support.google.com/googleplay/android-developer/answer/10208820?hl=en)). A PA app is unlikely to get the exception.
Realistic finance path: statement PDF/CSV upload, forwarding bank alert emails (only if Gmail read is enabled), manual quick-add by voice. Finance is P2 for pa-sakha overall; it is a regulated rabbit hole.

## 5. Browser data

### 5.1 Chrome extension (MV3)

`chrome.history` gives URL, title, visit times, and visit counts for the history Chrome retains locally (about 90 days, unverified).
`chrome.tabs` plus a content script gives current-page context, which is the most valuable signal for "what is the user doing right now".
The history permission shows the install warning "Read and change your browsing history on all your signed-in devices" (unverified exact wording) and draws in-depth review.
Chrome Web Store Limited Use: browsing activity collection is prohibited except where required for a user-facing feature described prominently in the listing and UI; no ads, no sale, no human reading without consent ([Limited Use](https://developer.chrome.com/docs/webstore/program-policies/limited-use)).
From 2026-08-01 data must be "strictly necessary" to the extension's single disclosed purpose, all collection must be prominently disclosed, and changes in data handling after install must be proactively disclosed ([Chrome blog 2026](https://developer.chrome.com/blog/cws-policy-updates-2026)).
Design implication: define the single purpose as "Sakha, your personal assistant, learns from what you browse to help you" and make the extension a thin sensor with an in-extension on/off toggle, domain blocklist, and incognito excluded.
Summarize or classify on-device or on your server, then drop raw URLs after a short retention window; store topics and time spent, not full URL logs.
YouTube watch history falls out of this for free: youtube.com/watch visits in history or via a content script give video IDs, then fetch metadata via the YouTube Data API ([bhanueso blip](https://bhanueso.dev/blips/youtube-watch-history-extension)).
Edge, Brave, Opera, Arc accept the same MV3 extension; Firefox supports WebExtensions `history` with AMO review; Safari requires a Safari Web Extension shipped inside an Xcode app via the App Store, and Safari's `history` API support is limited (unverified).

### 5.2 Reading browser history files from a desktop app

Chrome stores history in an SQLite file (`History` in the profile directory) that is locked while Chrome runs; tools copy it and read the copy (unverified details, common practice).
This is technically easy and not a ToS issue for the user's own machine, but on macOS Safari's `History.db` requires Full Disk Access, which is a scary permission prompt (unverified).
It also bypasses browser consent UX, so security tools may flag it.
Verdict: use a one-time "import my past 90 days" from the desktop app as an onboarding boost, and the extension for ongoing capture.

## 6. Desktop activity capture

ActivityWatch-style tracking (active app, window title, AFK) is open source, cheap, and privacy-friendlier than screenshots (unverified license detail: MPL-2.0).
macOS needs Accessibility and/or Screen Recording permission to read window titles; Wayland on Linux restricts window introspection by design (unverified).
Screen OCR tools: screenpipe (YC S26, about 20k GitHub stars, local SQLite + FTS5, free personal use, commercial from USD 25/month) records screen and audio locally and exposes it via MCP ([GitHub](https://github.com/screenpipe/screenpipe), [ToolPilot](https://toolpilot.tools/tools/screenpipe)).
Microsoft Recall lessons: launched May 2024 on-by-default with a plaintext database, was pulled, and returned in April 2025 as opt-in with encryption and filters, yet researchers still found sensitive data captured ([TechRepublic](https://www.techrepublic.com/article/news-signal-blocks-windows-recall-privacy/)).
Signal enabled DRM screen-capture blocking to stop Recall from logging chats, and criticized the lack of app-level opt-out controls ([Help Net Security](https://www.helpnetsecurity.com/2025/05/22/signal-blocks-microsoft-recall-from-screenshotting-conversations/), [Schneier](https://www.schneier.com/blog/archives/2025/05/signal-blocks-windows-recall.html)).
Lessons for Sakha: off by default, visible indicator while capturing, app/site exclusions (banking, password managers, private browsing, messaging apps), local-only raw storage, short retention, and never upload screenshots.
Screen capture also records third parties (other people's messages, video calls), which raises consent issues under Nepal's Individual Privacy Act 2018 and India's DPDP Act (unverified applicability; see legal research).
Verdict: app/window time tracking P1 on desktop; screen OCR P2 as an explicit "Deep Memory" opt-in, local-only; never as default.

## 7. Data export import (bootstrap strategy)

| Export | How the user gets it | What Sakha gets | Time to receive | Onboarding fit |
|---|---|---|---|---|
| Google Takeout | takeout.google.com, select products | YouTube watch/search history, Chrome history, My Activity, saved places | minutes to days by size (unverified) | Good if user selects only YouTube + Chrome + My Activity |
| Maps Timeline | Maps settings on phone, export JSON (unverified path) | Places visited | Immediate | Medium, mobile only |
| Meta DYI | Accounts Center, Download your information, JSON | Instagram following, likes, saved, ad interests | Minutes to days (unverified) | Good for interests |
| WhatsApp chat export | Per-chat export to file | Relationship context, birthdays, plans | Immediate | Medium, per chat, third-party data |
| LinkedIn export | Settings, Get a copy of your data | Positions, education, skills, connections | Minutes to about 24h (unverified) | Very good for career features |
| Spotify | Privacy settings, download data | Streaming history | Days, extended up to 30 days (unverified) | Low |
| Netflix | Account, viewing activity download CSV (unverified) | Titles watched | Immediate | Low-medium |
| X archive | Settings, download archive | Posts, likes, follows | Up to about 24h+ (unverified) | Low in Nepal |

Realism: exports are high-friction (several steps, waits, large zip files) and completion will be low for mass-market users, especially on mobile and slow connections in Nepal.
Make every import optional, show a concrete payoff ("import YouTube history and Sakha will suggest courses that match what you already watch"), and support resumable uploads.
Parse on-device where possible (desktop app or WASM in browser), extract only derived features (topics, entities, counts), and discard raw files by default.
Parsers break when formats change; keep them as versioned, tested modules with sample fixtures and failure telemetry.
Takeout supports scheduled exports every 2 months for a year (unverified), which could give periodic refreshes without an API.
Treat export import as a bootstrap, not the ongoing data pipeline; the ongoing pipeline is conversation + calendar + tasks + extension.

## 8. Connector infrastructure: build vs managed

| Option | What it is | Pricing (Sept 2026) | Fit for pa-sakha |
|---|---|---|---|
| Composio | Largest agent tool catalog (250+ toolkits), SDK | Free 100k tool calls/month (hard cap); Scale USD 29/month with 100k calls then USD 0.0003 per call; applies to signups from 2026-08-15 ([composio.dev/pricing](https://composio.dev/pricing), verified 2026-09-25) | Viable for the long tail; review data handling and SOC 2 first |
| Nango | Open-core auth + syncs + tools, 900+ APIs | Free 10 connections; PAYG USD 50 base, USD 0.29 per connection; enterprise down to about USD 0.01 per connection; BYOC self-host on enterprise ([Nango](https://nango.dev/pricing/)) | Best long-tail option; self-host to cap cost |
| Pipedream Connect | 3,000+ apps, managed auth | Usage-based; Workday agreed to acquire Pipedream on 2025-11-19 ([Workday](https://newsroom.workday.com/2025-11-19-Workday-Signs-Definitive-Agreement-to-Acquire-Pipedream)); a competitor claims no releases since Oct 2025 ([Nango blog](https://nango.dev/blog/composio-alternatives/)) | Avoid for consumer core; enterprise roadmap risk |
| Arcade.dev | Auth-first MCP tool runtime, about 112 integrations, no syncs/webhooks ([Nango blog](https://nango.dev/blog/composio-alternatives/)) | Not verified | Good pattern reference for per-user scoped auth |
| Merge, Paragon | B2B unified APIs / embedded iPaaS (HRIS, CRM, ATS) | Enterprise | Wrong market, skip |
| Klavis | Open-source hosted MCP servers (unverified pricing) | Not verified | Evaluate for MCP long tail |

Scale math: at 1M connected users with 3 connections each, even USD 0.29 per connection is about USD 870k/month; USD 0.01 enterprise pricing is about USD 30k/month.
Managed platforms also usually present their own OAuth client unless you bring yours, and Google verification is per OAuth client, so you need your own verified client anyway for trust and branding.
Recommendation: build Google (Calendar, Contacts, Tasks, Gmail, YouTube), Microsoft Graph, and Telegram in-house from day one; self-host Nango (or equivalent) for the long tail (Notion, Todoist, GitHub, etc.) once there is demand.

Core engineering requirements for in-house connectors:
- Token vault: encrypt refresh tokens with envelope encryption (cloud KMS key per environment, data key per user), never log tokens, rotate on refresh (Microsoft rotates refresh tokens; Google may not).
- Refresh handling: handle `invalid_grant` (user revoked, password change, 6-month inactivity, Testing-mode 7-day expiry) by marking the connection broken and asking the user to reconnect in-app (unverified exact Google expiry rules; documented in Google OAuth docs).
- Incremental auth: request scopes only when a feature needs them, which improves consent rates and verification scope justification.
- Push over polling: Gmail `users.watch` to a Cloud Pub/Sub topic must be renewed at least every 7 days, Google recommends daily, then `history.list` for deltas ([Gmail push](https://developers.google.com/workspace/gmail/api/guides/push)).
- Calendar `events.watch` channels expire (at most about 7 days) and have no auto-renew, then use `syncToken` for deltas ([Calendar push](https://developers.google.com/workspace/calendar/api/guides/push), [emulate PR](https://github.com/vercel-labs/emulate/pull/257)).
- A renewal scheduler (per-user watch expiry table) plus a reconciliation poll every few hours to catch dropped notifications.
- Quotas are per project, so one abusive or buggy user can starve everyone; enforce per-user budgets and exponential backoff.
- Tenant isolation tests: every connector call must be keyed by user id from the session, never from model output.

## 9. Acting on the user's behalf

Allowed technically: Gmail send (sensitive scope), Calendar event create/update, Microsoft Graph mail/calendar writes, Telegram bot messages to the user, Todoist/Notion writes.
Not allowed or not available: sending WhatsApp/Instagram/LinkedIn messages as the user, posting on Instagram personal accounts, anything via userbots.
Risks: wrong recipient, wrong tone, double-booking, irreversible deletes, and indirect prompt injection (an email or web page instructing the agent to forward data or send mail).
Approval UX recommendations:
- Tier actions: read (autonomous), reversible writes to the user's own data (autonomous with undo, e.g. create a calendar hold), anything touching another person (always confirm with a preview), destructive or financial (confirm plus re-auth).
- Draft-first for email: Sakha writes, the user taps "send"; note Gmail drafts need `gmail.compose` which is restricted, so before CASA keep drafts inside Sakha and send via `gmail.send`.
- Show the exact recipients, subject, body, and calendar time in local timezone before sending; add a 10-30 second undo window where possible.
- Never let content from ingested data (emails, pages, chats) authorize an action; actions come only from the user's own instruction in the session.
- Rate limit outgoing actions per user and alert on anomalies; keep an append-only audit log the user can see.
- Calendar booking with other people: propose times, send an invite only after confirmation; never accept invites automatically in early versions.

## 10. Jobs and courses sources

| Source | Access | Cost | Risk | Priority |
|---|---|---|---|---|
| LinkedIn Jobs | No public job search API; partner programs only | n/a | Scraping violates User Agreement | never (scraping) |
| Indeed | Publisher API shut down 2023; no open API in 2026 ([jobspipe](https://jobspipe.dev/blog/indeed-publisher-api)) | n/a | Scraping violates ToS | never |
| Adzuna API | Free key; about 25 calls/min, 250/day, 2,500/month default; 16+ countries incl. India (unverified India coverage) ([jobspipe Sept 2026](https://jobspipe.dev/blog/adzuna-api)) | Free, higher tiers by agreement | Low | P1 for India |
| JSearch (RapidAPI) | Aggregates Google for Jobs results | Free 200 req/month; Pro USD 25 for 10k + USD 0.003 overage ([RapidAPI](https://rapidapi.com/letscrape-6bRBa3QguO5/api/jsearch/pricing), [jobspipe](https://jobspipe.dev/blog/jsearch-api-direct)) | Medium: upstream is scraped data | P1 prototype, P2 at scale |
| ATS job boards (Greenhouse, Lever, Ashby public board APIs) | Public JSON per company (unverified per vendor) | Free | Low | P1 for remote/international roles |
| Merojob (Nepal) | No public API; robots.txt allows all crawlers and sets `Content-Signal: ai-train=no, search=yes, ai-input=yes` (fetched 2026-09-25, [robots](https://merojob.com/robots.txt)) | Partnership TBD | Medium; ToS not reviewed | P0 via partnership, light polite crawl of sitemap only as a fallback after legal review |
| KumariJob, JobsNepal (Nepal) | No public API found | Partnership TBD | Medium | P1 via partnership |
| Naukri (India) | No public API; ToS prohibits automated access (unverified) | n/a | High | never scrape; partner or skip |
| Coursera | Public read-only catalog API and affiliate program (unverified current status) ([apis.io](https://apis.io/providers/coursera/)) | Free / affiliate revenue | Low | P1 |
| Udemy | Affiliate API discontinued 2025-01-01 ([Udemy](https://www.udemy.com/developers/affiliate/)) | n/a | n/a | never (API) |
| edX | Catalog/discovery API for partners (unverified) | n/a | Low | P2 |
| YouTube search | Data API, 100 search calls/day default bucket ([quota](https://developers.google.com/youtube/v3/determine_quota_cost)) | Free, quota increase via audit | Low | P0 for free learning content |

Recommendation: for Nepal, the highest-value move is a data partnership with Merojob and/or KumariJob (job feed plus referral revenue), not scraping.
Merojob's robots.txt signals willingness for AI input, which is a good opening for a partnership conversation.

## 11. Master table

| Source | Data available | Access method | Approval / verification | Cost | Legal / ToS risk | Priority |
|---|---|---|---|---|---|---|
| Google Calendar | Events, free/busy, create/edit | REST + OAuth, events.watch push | Sensitive-scope verification | Free | Low | P0 |
| Google Contacts (People API) | Names, birthdays, phones, emails | REST + OAuth | Sensitive-scope verification | Free | Low | P0 |
| Google Tasks | Task lists | REST + OAuth | Sensitive-scope verification | Free | Low | P0 |
| Gmail send | Send as user | REST + OAuth (gmail.send) | Sensitive-scope verification | Free | Medium (action risk) | P0 |
| Gmail read | Inbox, threads, attachments | REST + OAuth + Pub/Sub push | Restricted: CASA annually | About USD 540-4,500/yr + eng time | Medium | P1 |
| Google Drive (picked files) | Files user selects | Picker + drive.file | Non-sensitive | Free | Low | P1 |
| Google Drive (full) | All files | drive.readonly | Restricted: CASA | Shared CASA | Medium | P2 |
| YouTube (subscriptions, playlists) | Subs, own playlists | Data API + OAuth | Sensitive-scope verification (unverified class) | Free within quota | Low | P0 |
| YouTube watch history | Not available via API | Extension or Takeout upload | CWS review | Free | Low if disclosed | P1 via extension/Takeout |
| Google Data Portability API | Search, YouTube, Chrome, Maps activity | REST, time-based access | Restricted + CASA; EEA/UK users only; porting use case | CASA | Medium (use-case limits) | P2 (EU only) |
| Maps Timeline | Places visited | On-device export only | None | Free | Low | P2 (use own location instead) |
| Sakha mobile location | Places, routines | Own app, OS permission | App store review, background location justification | Free | Medium (sensitive data) | P1 |
| Health Connect (Android) | Steps, sleep, workouts | On-device API | Play health declaration | Free | Medium | P1 |
| HealthKit (iOS) | Steps, sleep, workouts | On-device API | App Store review | Free | Medium | P1 |
| Google Fit API | n/a, shut down end 2026 | n/a | n/a | n/a | n/a | never |
| Google Health API (Fitbit) | Fitbit data | REST + OAuth | New platform, re-consent | Free (unverified) | Low | P2 |
| Microsoft Graph (Outlook, OneDrive, To Do) | Mail, calendar, files, tasks | REST + OAuth, subscriptions | Publisher verification (free); tenant admin consent for work accounts | Free | Low | P1 |
| Apple Calendar/Reminders/Contacts | Events, reminders, contacts | EventKit/Contacts on-device; CalDAV with app password | App Store review | Free | Low | P1 (via iOS/macOS app) |
| Notion | Pages user shares | Public OAuth integration | Notion integration listing optional | Free | Low | P2 |
| Todoist | Tasks, projects | REST + OAuth | None notable | Free | Low | P2 |
| Slack | Messages, channels | OAuth app | Marketplace approval for usable rate limits | Free | Low | P2 |
| Telegram bot | Messages user sends to Sakha | Bot API | None | Free | Low | P0 (chat channel) |
| Telegram Business connected bot | User's private chats (Premium users) | Bot API business connection | User opt-in | Free | Low-medium | P2 |
| Telegram userbot (MTProto) | All chats | User session automation | n/a | Free | High (ToS, bans) | never |
| WhatsApp Business API as Sakha channel | Chat with Sakha | Cloud API | Banned for general-purpose AI outside EEA/IT/BR since 2026-01-15 | Per-message fees | High | never in South Asia (monitor) |
| WhatsApp chat export | Chat text/media | User-shared file | None | Free | Medium (third-party data) | P1 |
| Instagram personal | Follows, likes | None via API; DYI export | n/a | Free | Low via DYI; high via scraping | P1 (DYI), never (scraping) |
| Facebook | Likes, groups, events | DYI export | n/a | Free | Low | P2 |
| X (Twitter) | Follows, likes, posts | Pay-per-use API or archive | Developer account | USD 0.001-0.010 per resource | Low | P2 |
| LinkedIn | Profile, positions, connections | OIDC basics; export CSV/PDF; DMA API EU only | Partner program for more | Free | High if scraped | P0 (export/PDF), never (scrape) |
| Spotify | Top artists, history | Web API (5 users) or export | Extended quota needs 250k MAU org | Free | Low | P2 (export) |
| Netflix | Viewing history | User CSV download | n/a | Free | Low | P2 |
| Strava | Workouts | REST + OAuth | API agreement bans AI use | Free / paid tiers (unverified) | High | never |
| Discord | Identity, guild list | OAuth | n/a | Free | High if self-bot | never (ingestion) |
| India Account Aggregator | Bank, MF, insurance data | FIU via TSP (Setu, Finvu) | Regulated-entity requirement (unverified) | Negotiated | High (regulatory) | P2 / never for v1 |
| Nepal banks | Statements | Open banking draft (unverified); PDF upload today | NRB licence (unverified) | n/a | High | P2 (PDF upload) |
| Android SMS | Bank alerts, OTPs | READ_SMS | Play exception unlikely | Free | High (Play removal) | never |
| Chrome extension | History, tabs, page context | MV3 extension | CWS review, Limited Use, 2026-08-01 rules | USD 5 one-time dev fee (unverified) | Medium, manageable | P0 |
| Chrome history file | Past about 90 days of URLs | Desktop app reads SQLite copy | None (OS permissions on macOS) | Free | Medium (trust) | P1 (one-time import) |
| Firefox / Safari extension | History, tabs | WebExtension / Safari Web Extension | AMO / App Store review | Apple dev USD 99/yr | Medium | P2 |
| Desktop app/window tracking | Active app, titles, idle | Desktop agent (ActivityWatch-style) | macOS Accessibility permission | Free | Medium | P1 |
| Screen OCR (screenpipe/Recall-style) | Everything on screen | Local capture + OCR | OS screen-recording permission | Compute/storage | High (third parties, breach impact) | P2 opt-in, local-only |
| Accessibility-API harvesting of other apps | Other apps' content | OS accessibility | Violates Play accessibility policy on Android (unverified detail) | Free | High | never |
| Google Takeout upload | YouTube, Chrome, activity | User upload | None | Free | Low | P1 |
| Meta DYI upload | Instagram/Facebook activity | User upload | None | Free | Low | P1 |
| LinkedIn export / resume PDF | Career history | User upload | None | Free | Low | P0 |
| Adzuna | Job listings (India and others) | REST API key | Signup | Free tier | Low | P1 |
| JSearch | Aggregated jobs | RapidAPI | Signup | Free 200/mo; USD 25 for 10k | Medium | P1 prototype |
| Merojob / KumariJob | Nepal jobs | Partnership (no API) | Business deal | TBD | Low with deal, medium crawl | P0 (partnership) |
| Naukri / LinkedIn Jobs / Indeed | Jobs | No public API | n/a | n/a | High if scraped | never (scraping) |
| Coursera | Course catalog | Catalog/affiliate API (unverified) | Affiliate signup | Free | Low | P1 |
| Udemy | Course catalog | Affiliate API discontinued 2025 | n/a | n/a | n/a | never |
| YouTube search | Videos for learning | Data API | Quota audit for scale | Free | Low | P0 |

## 12. Phased connector roadmap

Phase 0 (months 0-2, before launch): no third-party OAuth needed.
- Onboarding interview (voice/text) as the primary data source.
- Telegram bot channel for Nepal/India users; native app for everything else.
- Resume/LinkedIn PDF upload for career features.
- YouTube Data API search (API key, no user OAuth) and Coursera catalog for course suggestions; Adzuna for India jobs; start Merojob/KumariJob partnership talks.
- Start Google OAuth brand + sensitive-scope verification immediately; it gates the 100-user cap.

Phase 1 (months 2-5, private beta to public launch):
- Google Calendar, Contacts (birthdays), Tasks, gmail.send, YouTube subscriptions, drive.file, all in-house with your own verified OAuth client.
- Calendar push (events.watch) with renewal scheduler and syncToken deltas.
- Chrome MV3 extension (Chrome, Edge, Brave) with explicit single purpose, toggle, blocklist, short raw retention.
- Mobile: Health Connect and HealthKit read (steps, sleep), EventKit/Contacts on iOS, opt-in location.
- Optional imports: Google Takeout (YouTube + Chrome), Meta DYI (Instagram following), WhatsApp chat export for key relationships.
- Approval UX for sends and bookings, audit log, undo.

Phase 2 (months 5-9, growth):
- Gmail read after CASA Tier 2 (budget USD 1-5k/yr plus fixes); Pub/Sub push; only if metrics show email is a top requested job.
- Microsoft Graph (Outlook mail/calendar, To Do, OneDrive).
- Desktop app/window activity tracking with daily summaries.
- One-time Chrome history file import from the desktop app.
- Self-hosted Nango (or similar) for Notion, Todoist, GitHub, and long-tail requests.
- Nepal job-board partnership live.

Phase 3 (9+ months, scale and new markets):
- Data Portability API and LinkedIn DMA API for EU/UK users if Sakha expands there.
- Screen OCR "Deep Memory" mode, local-only, off by default.
- X pay-per-use as a paid opt-in, Spotify export import, Netflix CSV.
- Re-evaluate India Account Aggregator via a regulated partner, and Nepal open banking once NRB publishes a final framework.
- Re-check WhatsApp policy status in India/Nepal (competition authorities may follow the EU).

## 13. Recommendation on ToS-violating approaches

Do not rely on scraping, userbots, private APIs, cookie-session replay, Accessibility-API harvesting, or SMS interception for any core feature.
Reasons:
- Account bans hit the user, not you, and destroy trust in a product whose value is trust.
- Store removal risk: Google Play's SMS/Call Log and Accessibility policies and Chrome's Limited Use policy are enforced with takedowns, and a takedown of the main app kills the business.
- Legal exposure: contractual claims (LinkedIn, Meta litigate), plus privacy law on third-party data (the user's contacts' messages), under India's DPDP Act and Nepal's Individual Privacy Act 2018 (see legal research).
- Brittleness: private endpoints and page layouts change without notice, which turns connectors into permanent on-call load.
- Fundraising and partnerships: diligence will flag it, and Google/Microsoft verification reviewers look at what your app does.
Acceptable gray areas, with legal review: polite crawling of public job listings where robots.txt allows and ToS does not forbid it, as a stopgap before a partnership.
Everything else should come from official APIs, the user's own device via OS APIs with consent, the Sakha browser extension, or files the user chooses to upload.
The product design answer to "we cannot get Instagram follows via API" is to ask the user, infer from conversation, and offer an optional DYI import, not to scrape.

## 14. Risks and open questions

- Google verification delays can block launch past 100 users; start verification in Phase 0 with a real privacy policy and a demo video.
- CASA scope creep: if you later add drive.readonly or gmail.modify, the assessment scope grows; request the narrowest scopes.
- WhatsApp ban removes the most natural chat channel in South Asia; Telegram adoption in Nepal is lower than WhatsApp and Viber (unverified), so the native app and a lightweight Android widget matter more.
- Extension review may reject a vague "assistant" purpose; write the listing and in-product disclosures before writing code.
- Managed connector pricing can change overnight (Composio repriced for new signups on 2026-08-15); keep the connector layer behind your own interface so providers are swappable.
- Nepal open banking claims could not be verified from NRB primary sources; do not plan finance features on them.
- Several items in this report are marked unverified because the research session's web search budget ran out; re-check them before implementation.
