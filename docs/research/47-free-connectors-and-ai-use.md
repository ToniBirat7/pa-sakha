# 47 - Free connectors and what may reach a model (as of 2026-11-04)

Date: 2026-11-04.
Scope: a delta on [report 17](17-context-sources-2026.md) (2026-10-01) and [report 06](06-connectors-and-data.md), read with [ADR 0012](../adr/0012-data-sources-and-connectors.md).
Audience: founder and engineering, for which connectors Sakha offers next and under what rule.
Method: web research on 2026-11-04 by three parallel readers (Google; social and consumer services; on-device, MCP and masking), merged here.
Every external fact was read on the linked page on 2026-11-04 unless it carries "(not verified)", which means a secondary source, a search result or a page that refused us (403, a bot wall).
"(my reading)" marks an interpretation of a policy, "(my design)" a recommendation.
Plain hyphens only; one sentence per line.

## 0. Summary

The founder asked which free connectors, MCP servers and exports a user can connect, from Google to YouTube to Chrome to social media, so Sakha has the whole context, with personal details masked before a model sees them.

1. The rule comes before any connector: content from a provider's API may go only to model endpoints that do not train on it and where no human reads it.
   Google's Workspace policy forbids "using user data to create, train, or improve a machine learning or artificial intelligence model beyond that specific user's personalized model" ([Workspace policy](https://developers.google.com/workspace/workspace-api-user-data-developer-policy), updated 2026-09-03), and Gemini's free tier uses what it gets "to provide, improve, and develop Google products and services and machine learning technologies", with "human reviewers" ([Gemini API terms](https://ai.google.dev/gemini-api/terms), effective 2026-03-23).
   So calendar event titles in a chat turn served by the free Gemini keys (A-97) break Google's policy (my reading); masking does not change that, since the rules cover "data derived from" the scopes.
   Several other platforms bind us the same way (Meta, Dropbox, X, Pinterest, Slack, Discord, Telegram), and two forbid model use outright, masked or not (Strava, Spotify).
2. Free for the user and open to a person in Nepal, with terms that allow model use on a non-training route: Google Calendar, Drive and Photos through their pickers, Google Tasks and Contacts, YouTube subscriptions, playlists and likes, Microsoft personal accounts (Outlook.com mail and calendar, OneDrive, To Do, contacts), iCloud calendar and contacts, Todoist, Notion, GitHub, and Threads.
3. History (YouTube watch and search history, Chrome history, Maps Timeline, Instagram, Facebook, LinkedIn, WhatsApp chats, Spotify, Netflix) has no live API for a Nepal user; the person's own export file, uploaded to Sakha, is the route.
4. On the phone, three sources cost nothing and need no provider's review: the device calendar (every calendar synced to the phone, Google's included), Health Connect (sleep and steps) and app usage totals.
5. For masking, the regex layer stays and names are masked from the person's own memory (a per-user map of the people they told Sakha about); no small model finds Devanagari names well enough.

## 1. The rule: what may reach a model

### 1.1 Google

- The general [User Data Policy](https://developers.google.com/terms/api-services-user-data-policy) (last updated 2024-02-15) allows transfers only "To provide or improve your appropriate access or user-facing features that are visible and prominent in the requesting application's user interface and only with the user's consent", and says nothing of AI.
- The AI rules are in the [Workspace policy](https://developers.google.com/workspace/workspace-api-user-data-developer-policy), which covers "Gmail, Google Chat, Google Drive, Google Sheets, and other Google Workspace APIs, MCPs"; Calendar, Tasks and People are Workspace APIs (my reading).
  - "These requirements apply to data derived from both Sensitive and Restricted scopes."
  - "All other transfers, uses, or sale of user data is completely prohibited, including: ... Transferring, selling, or using user data to create, train, or improve a machine learning or artificial intelligence model beyond that specific user's personalized model for the appropriate use case or user-facing feature."
  - "Do not allow humans to read user data, unless: You have obtained and documented the user's explicit consent".
  - An agent must "granularly require users to confirm the MCP, tool, skill, or other agentic behavior invocation."
  - For restricted scopes: "Protecting against prompt injection techniques by either using Google Cloud Platform's Model Armor or other prompt injection protection."
- Google's [FAQ](https://support.google.com/cloud/answer/13463817?hl=en) on it: "Google User Data may not be used to train or improve foundational or frontier models or be stored in conjunction with such models."
- [Gemini API terms](https://ai.google.dev/gemini-api/terms): on unpaid use, "Google uses the content you submit ... to provide, improve, and develop Google products and services and machine learning technologies", "human reviewers may read, annotate, and process your API input and output", and "Do not submit sensitive, confidential, or personal information to the Unpaid Services."
  It is a "Paid Service" only "through a Cloud Project associated with an active billing account", and then "Google doesn't use your prompts ... or responses to improve our products".
- Consequences (my reading):
  - Google API data may go to a model for a feature the person sees and agreed to, on an endpoint that neither trains nor lets humans read: Groq (Sakha's non-training route) or a billed Gemini project.
  - The free Gemini keys are never such an endpoint, whoever the data's owner is: the policy has no exception for Google itself.
  - A-92 and A-97 accept training risk for the person's own words; they cannot accept it for Google API data, which binds us as the developer at OAuth verification and after.
  - A Takeout file the person uploads is not Google API data; only Gemini's own "do not submit personal information" line applies, which A-92 already weighs.
  - One developer reported a verification rejection because their integration sent Google data to providers whose terms reserve training rights ([X post](https://x.com/realBobbyHealy/status/2007404130499694909), not verified).

### 1.2 Other platforms

| Platform | Clause | Effect |
|---|---|---|
| Strava | [API Policy](https://www.strava.com/legal/api_policy) 5.3 (from 2026-06-01): no use with an AI application, including "ingestion into a context window or working memory"; 5.4 covers de-identified data; 6.2 caches 7 days at most | No connector |
| Spotify | [Developer Terms](https://developer.spotify.com/terms) IV.2.1: no "otherwise ingesting Spotify Content into a machine learning or AI model" | No connector |
| Meta | [Platform Terms](https://developers.facebook.com/terms/) 5.a.i.1: a service provider must "Process Platform Data solely for you and at your direction"; 3.a.v: no building or augmenting user profiles without consent | Non-training route only |
| X | [Developer Agreement](https://docs.x.com/developer-terms/agreement) III.A(k) (2026-04-27): no "fine-tune or train a foundation or frontier model" | Non-training route only |
| Pinterest | [Developer Guidelines](https://policy.pinterest.com/en/developer-guidelines): no use "to train, fine-tune, or otherwise improve or develop" AI | Non-training route only |
| Slack | [API Terms](https://slack.com/terms-of-service/api): no "use API Data to train a large language model" | Non-training route only |
| Telegram | [Bot Developer Terms](https://telegram.org/tos/bot-developers) 4.3: no data collection for "machine learning models" | Non-training route only |
| TikTok | [Developer Terms](https://www.tiktok.com/legal/page/global/tik-tok-developer-terms-of-service/en) III.3(h): no "build, help build, or supplement any profiles ... on any individual" | No connector (my reading: a personal profile is what Sakha builds) |
| Dropbox | [Terms](https://www.dropbox.com/developers/terms) 3.5: use User Data "only as authorized by the User" | Non-training route only |
| Microsoft | [API Terms](https://learn.microsoft.com/en-us/legal/microsoft-apis/terms-of-use) 3.b.4: no copies "except as necessary to enable an intended usage scenario"; 3.c: email APIs only for sync or backup unless customers grant otherwise | Non-training route, keep only what a feature needs |

## 2. Google, per source

Sensitive-scope verification is free, and "Google does not charge the developer any fees for security assessment" ([FAQ](https://support.google.com/cloud/answer/13463817?hl=en)); an unverified app is capped at 100 users "over the entire lifetime of the project".
Restricted scopes need a paid CASA assessment "once a year", a full retest each time (same FAQ); prices on labs' own pages could not be opened, and secondary sources give USD 540 to 3,000 a year (not verified).

| Data | Route and scope | Class | Cost to us | Nepal |
|---|---|---|---|---|
| Calendar (built) | `calendar.events.readonly`; narrower `calendar.events.owned.readonly`, `calendar.calendarlist.readonly` | Sensitive ([example](https://developers.google.com/identity/protocols/oauth2/production-readiness/sensitive-scope-verification)) | Free verification, demo video | Yes |
| Drive, picked files | `drive.file` with the Picker | Non-sensitive ([Drive scopes](https://developers.google.com/workspace/drive/api/guides/api-specific-auth)) | Basic verification | Yes |
| Photos, picked | Picker API `photospicker.mediaitems.readonly`; the Library API reaches only app-made items since 2025-03-31 ([updates](https://developers.google.com/photos/support/updates)) | Not stated | Free | Yes |
| Tasks | `tasks.readonly` ([Tasks](https://developers.google.com/workspace/tasks/auth)) | Likely sensitive (not verified) | Free verification | Yes |
| Contacts | People API `contacts.readonly`, `contacts.other.readonly` | Sensitive (not verified on a Google page) | Free verification | Yes |
| YouTube | `youtube.readonly`: subscriptions, own playlists, liked videos; "users' watch history and watch later lists are, indeed, not accessible via the API" ([revision history](https://developers.google.com/youtube/v3/revision_history)) | Sensitive (not verified) | 10,000 units a day, a list costs 1 ([quota](https://developers.google.com/youtube/v3/determine_quota_cost)); stored data refreshed or deleted within 30 days, deleted within 7 on request ([policies](https://developers.google.com/youtube/terms/developer-policies), updated 2026-11-01) | Yes |
| Gmail | `gmail.readonly` and the other read scopes | Restricted ([Gmail scopes](https://developers.google.com/workspace/gmail/api/auth/scopes)) | CASA yearly, tokens encrypted at rest, keys in an HSM, prompt-injection protection | Yes |
| Drive, everything | `drive.readonly` | Restricted | CASA yearly | Yes |
| Keep | Enterprise only, through domain-wide delegation ([Keep](https://developers.google.com/workspace/keep/api/guides)) | - | - | No consumer route |
| Fit | "will be deprecated in 2026", no sign-ups since 2024-05-01 ([Fit](https://developers.google.com/fit)) | - | - | Dead; Health Connect on the phone instead |
| Chrome history, bookmarks | No web API; our own extension with `history` and `bookmarks` ([chrome.history](https://developer.chrome.com/docs/extensions/reference/api/history)) | Chrome Web Store review | USD 5 once (report 06) | Yes |
| Maps Timeline | On the device; Settings, Location, Timeline, "Export Timeline data" ([Maps Help](https://support.google.com/maps/answer/6258979?hl=en&co=GENIE.Platform%3DAndroid)) | - | A parser | Export only |
| Watch, search and web history | Takeout (YouTube `watch-history.json` and `search-history.json` when JSON is chosen; Chrome `BrowserHistory.json`; not verified) ([Takeout](https://support.google.com/accounts/answer/3024190?hl=en)) | - | Parsers | Export only |
| Data Portability API | The EU, Switzerland and the United Kingdom only ([Account Help](https://support.google.com/accounts/answer/14452558?hl=en)) | Restricted | - | No |

Changed since report 17:
- The Workspace MCP servers are still Developer Preview, now nine with Classroom ([configure](https://developers.google.com/workspace/guides/configure-mcp-servers)); from November 11, 2026 they reject any OAuth client not marked as agentic, and an app with both user and agent workflows "must create and maintain separate OAuth 2.0 client IDs for each workflow" ([release notes](https://developers.google.com/workspace/release-notes), [Manage OAuth Clients](https://support.google.com/cloud/answer/15549257?hl=en)); whether Sakha's chat agent reading Calendar over REST needs the second client is a question for verification (my reading).
- The legacy Fitbit Web API was turned off on 2026-11-02; the Google Health API replaces it ([Google Health API](https://developers.google.com/health)).
- YouTube's 30-day store-or-refresh and 7-day deletion rules were in neither earlier report.

## 3. Social and consumer services

"Free" is free for the user; the cost column is fees to us.

| Service | What an app can read about the person | Cost to us | Nepal | Verdict (my design) |
|---|---|---|---|---|
| Microsoft personal accounts | Outlook.com mail and calendar, OneDrive, To Do, contacts through Graph's `consumers` tenant ([Graph auth](https://learn.microsoft.com/en-us/graph/auth-v2-user)) | Free | Yes | Build, calendar and To Do first |
| iCloud | CalDAV and CardDAV with an app-specific password, which needs two-factor authentication ([Apple](https://support.apple.com/en-us/102654)) | Free | Yes | Build after Microsoft |
| Todoist | OAuth `data:read`; "You can use our API for free" ([Todoist](https://developer.todoist.com/api/v1/)) | Free | Yes | Build (or its MCP, section 5) |
| Notion | Public OAuth integration, the person picks the pages, no marketplace review ([Notion](https://developers.notion.com/docs/authorization)) | Free | Yes | Build (or its MCP) |
| GitHub | REST with OAuth, 5,000 requests an hour per user ([GitHub](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api)) | Free | Yes | For people who code |
| Dropbox | Up to 500 users in development; 2 weeks to production once 50 are linked ([guide](https://docs.dropboxapi.com/dropbox-api/docs/developer-resources/developer-guide)) | Free | Yes | Later, picked files only |
| Threads | `threads_basic`, replies and insights: the person's own posts; App Review per permission; a grant lasts 90 days ([Threads](https://developers.facebook.com/docs/threads/get-started)); personal profiles appear eligible (not verified) | Free | Yes | Later, if users post there |
| Facebook Login | `user_posts`, `user_likes`, `user_photos`, birthday, hometown; Advanced Access needs Business Verification and App Review ([permissions](https://developers.facebook.com/docs/permissions)) | Free | Yes | Later; the export gives the same with no review |
| Instagram | Professional accounts only: their own media, comments, insights ([Instagram platform](https://developers.facebook.com/docs/instagram-platform)); a personal account gives nothing | Free | No | Export only |
| WhatsApp | No personal-chat API; per-chat "Export chat" gives a text file in a ZIP, without view-once or disappearing messages ([WhatsApp](https://faq.whatsapp.com/1180414079177245)) | Free | Yes | Export only |
| LinkedIn | Sign-in basics; the portability API is for EEA members ([LinkedIn DMA](https://learn.microsoft.com/en-us/linkedin/dma/member-data-portability/member-data-portability-3rd-party/)) | Free | No | Export only |
| X | Pay per use: a post read USD 0.005, a follow 0.010 ([pricing](https://docs.x.com/x-api/getting-started/pricing)) | Paid | Yes | Export, or a paid opt-in later |
| TikTok | Display API: profile, counts, public videos ([scopes](https://developers.tiktok.com/doc/tiktok-api-scopes)); portability for EEA and UK only ([portability](https://developers.tiktok.com/doc/data-portability-api-get-started)) | Free | Display only | No (terms, 1.2) |
| Reddit | Approval needed for every app since November 2025 (not verified) | Gated | Unknown | Export only |
| Spotify | Recently played, top items; 5 users in development mode, extended quota needs 250k monthly users ([quota](https://developer.spotify.com/documentation/web-api/concepts/quota-modes)) | Closed to us | No | No (terms); export only |
| Strava | Activities, with a developer subscription ([policy](https://www.strava.com/legal/api_policy)) | Paid | Yes | No (terms) |
| Pinterest, Snapchat, Discord | Boards and pins; display name only; servers and connections, no messages ([Snap](https://developers.snap.com/snap-kit/login-kit/overview), [Discord](https://docs.discord.com/developers/topics/oauth2)) | Free | Yes | No (little content, or terms) |
| Goodreads, Letterboxd, Evernote | No new keys, or LLM use refused (not verified) | - | - | No |
| Telegram | A bot sees only what is sent to it ([Bot API](https://core.telegram.org/bots/api)); blocked on Nepal's mobile networks since 2025-07-18 (not verified) | Free | Blocked | The pilot only (Q-57) |
| eSewa, Khalti, banks | Merchant payment APIs only; no consumer history API found (not verified) | - | - | Statement upload |

Exports the person can upload, beyond report 17's list: Snapchat "Download My Data" ([Snap](https://help.snapchat.com/hc/en-us/articles/7012305371156-How-do-I-download-my-data-from-Snapchat)), Spotify account data and lifetime extended streaming history as JSON ([Spotify](https://support.spotify.com/us/article/understanding-your-data/)), and Reddit, Goodreads and Letterboxd CSVs (not verified).
A person's own export is not "API data" under the developer terms read here (my reading); for Spotify and Strava the founder should confirm, since those terms are hostile in spirit.

## 4. On the phone and in the browser

- Device calendar (`CalendarContract`): `READ_CALENDAR` is a runtime permission with no special Play declaration ([Play policy](https://support.google.com/googleplay/android-developer/answer/16558241?hl=en)), and it sees every calendar synced to the phone, Google's included, without Google's OAuth verification; `expo-calendar` (MIT, [Expo](https://github.com/expo/expo/blob/main/LICENSE)) reads it.
  Data read from the device's calendar provider is not Google API data (my reading), so the training rule of section 1.1 does not bind it, though the person's own privacy still argues for the non-training route.
- Health Connect: reads 30 days back from the first grant unless `PERMISSION_READ_HEALTH_DATA_HISTORY` is held, needs the Play health apps form with each data type justified ([publish](https://developer.android.com/health-and-fitness/health-connect/publish), [read data](https://developer.android.com/health-and-fitness/guides/health-connect/develop/read-data)); `react-native-health-connect` is MIT (not verified).
- App usage (`PACKAGE_USAGE_STATS`): granted in Settings, events kept "for a few days" ([UsageStatsManager](https://developer.android.com/reference/android/app/usage/UsageStatsManager)); Play names no declaration for it.
- Contacts: from 2027-01-27, apps targeting Android 17 may hold `READ_CONTACTS` only when the system Contact Picker cannot serve ([Play](https://support.google.com/googleplay/android-developer/answer/16935362?hl=en), [picker](https://developer.android.com/about/versions/17/features/contact-picker?hl=en)); the picker is the route.
- Notifications: never (Android 15 redacts one-time codes from ordinary listeners; ADR 0012).
- Chrome extension: since 2026-08-01 data must be "strictly necessary to the extension's disclosed single purpose", disclosed in the product's own interface before consent ([CWS update](https://developer.chrome.com/blog/cws-policy-updates-2026), [user data FAQ](https://developer.chrome.com/docs/webstore/program-policies/user-data-faq)), and transferred only "If necessary to providing or improving your single purpose" ([Limited Use](https://developer.chrome.com/docs/webstore/program-policies/limited-use)).

## 5. MCP

- The current revision is still 2026-07-28 ([versioning](https://modelcontextprotocol.io/specification/versioning)); one count found only 8 of 109 servers speaking it on 2026-10-02 (not verified), so a client still speaks 2025-11-25 as well.
- Remote servers a third-party app may use on a person's behalf, free to us:
  - Notion (`mcp.notion.com/mcp`, OAuth with PKCE, dynamic registration and client ID metadata documents, a refresh replay revokes the grant) ([Notion](https://developers.notion.com/guides/mcp/build-mcp-client)).
  - Todoist (`ai.todoist.net/mcp`, the same, one-hour tokens) ([Todoist](https://developer.todoist.com/api/v1/)).
  - Linear (with a new read-only endpoint) ([Linear](https://linear.app/docs/mcp)).
  - Canva, generally available since 2026-10-27 ([Canva](https://www.canva.dev/blog/developers/canva-mcp-ga/)).
  - Asana v2, pre-registered clients only ([Asana](https://developers.asana.com/docs/integrating-with-asanas-mcp-server)).
  - Atlassian, at Rovo credits a call ([Atlassian](https://support.atlassian.com/atlassian-rovo-mcp-server/docs/getting-started-with-the-atlassian-remote-mcp-server/)).
  - Dropbox, with our own Dropbox app ([Dropbox](https://help.dropbox.com/integrations/connect-dropbox-mcp-server)).
- Google's servers stay in preview (section 2), and Microsoft's Work IQ MCP, generally available since October, still needs a Microsoft 365 tenant ([Learn](https://learn.microsoft.com/en-us/microsoft-agent-365/tooling-servers-overview)); neither reaches a personal account.
- What a server returns is someone else's words (ADR 0010) and goes on the non-training route.

## 6. Masking personal details

- Sakha's masker (`pa_sakha_core.masking`, `llm/masked.py`) already hands figures and identifiers to the provider as handles (phone, account, card, citizenship, passport, health readings, money), Devanagari digits included; it does not mask names or places.
- Presidio moved to the Data Privacy Stack organisation, still MIT, with reversible handles only as a sample, not built in ([transition](https://presidio.dataprivacystack.org/project_transition/), [sample](https://presidio.dataprivacystack.org/samples/python/pseudonymization/)).
- LLM Guard was archived on 2026-07-09 ([GitHub](https://github.com/protectai/llm-guard)).
- OpenAI's Privacy Filter (Apache-2.0, 1.5B parameters with 50M active) is "Primarily English" and warns of weaker results on non-Latin scripts ([GitHub](https://github.com/openai/privacy-filter)).
- On Devanagari Hindi person names, F1 was 0.010 for GLiNER, 0.345 for OpenAI's filter, 0.843 for a fine-tuned XLM-R and 0.875 for GPT-4o ([arXiv 2608.02616](https://arxiv.org/html/2608.02616v1)); Nepali was not tested, and the main Nepali NER dataset is "Non-commercial purposes only" ([EverestNER](https://github.com/nowalab/everest-ner)).
- Design (my design):
  1. Keep the regex layer; it already does Nepal's identifiers.
  2. Mask names from the person's own memory: each person entity gets a stable sealed handle such as "[p3 person]", matched in both scripts with surname-only and honorific variants ("Sita didi"), and sent with the relationship ("[p3 person] (your sister)") so the model keeps what it needs and loses the caste and ethnicity cues a surname carries.
  3. Handles stable per user, not per run, so turns and prompt caches agree.
  4. A name model only if an eval of 200 or more Nepali turns in both scripts shows it adds recall.
  5. Masking stays the second layer: non-training, zero-retention routing is the guarantee (ADR 0009).

## 7. Build order (my design)

1. Route connector content only to non-training endpoints: a turn or a plan that holds Google API data (or any connector's content) sends every later request to Groq or a billed endpoint, never to the free Gemini keys; and state Google's Limited Use affirmation in the privacy policy.
   The routing was built on 2026-11-04 (`llm.provenance`, the router's `NotOnProviderData`); the privacy policy line is not written yet.
2. Device calendar on Android beside Google Calendar's OAuth, and Calendar verified with the narrowest scopes.
3. Picked files: Drive with `drive.file` and the Picker, the Photos Picker, the Android share sheet (ADR 0025).
4. Microsoft personal calendar and To Do, Google Tasks, then Todoist and Notion (API or MCP).
5. Guided imports of the person's own exports: YouTube watch and search history, Chrome history, Maps Timeline, Instagram and Facebook, LinkedIn, WhatsApp chats, Spotify, Netflix.
6. Names masked from memory (section 6).
7. Health Connect sleep and steps, app usage totals, YouTube subscriptions and likes with the 30-day refresh, the Chrome extension.
8. Deferred: Gmail and full Drive (CASA yearly), Google and Microsoft MCP (preview, tenants), Threads and Facebook Login (App Review).
9. Not built: Strava, Spotify, TikTok, Reddit, Pinterest, Snapchat, Discord, Goodreads, Letterboxd, Evernote, Keep, Fit, Data Portability.

## 8. For the founder

- Q-74: Google API data needs a non-training route: Groq alone, or a billed Gemini project for those turns?
- Q-75: Gmail read needs a yearly CASA assessment (USD 540 or more, not verified); is mail worth that before launch, or does it wait?
