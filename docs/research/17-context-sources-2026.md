# 17 - Context sources: where a personal assistant can honestly get context about a life (as of 2026-10-01)

Date: 2026-10-01.
Scope: a delta on [report 06](06-connectors-and-data.md) (2026-09-25) and [ADR 0012](../adr/0012-data-sources-and-connectors.md), read together with [report 13 section 5](13-memory-architecture-2026.md) and [ADR 0025](../adr/0025-universal-capture-and-document-ingestion.md).
Audience: founder and engineering, for the order in which Sakha gains context after the brain gate.
Method: web research on 2026-10-01; primary pages (specifications, vendor docs, policy and pricing pages) were opened wherever they would load.
Every external fact below was read on the linked page on 2026-10-01 unless it carries "(not verified)".
"(not verified)" means I could not open a primary page: the claim rests on a secondary source or on prior knowledge and must be re-checked before building on it.
"(my design)" marks a recommendation, not a sourced fact.
"Unchanged, re-checked" and "changed" refer to claims in report 06.
Nothing that report 06 already establishes is repeated unless it was re-checked or has changed.
Plain hyphens only; one sentence per line.

## 0. Executive summary

The founder's question was how Sakha can get "all the context", what providers give for free through tools and MCP, and what to do where nothing can be fetched.
The honest answer in late 2026 has four parts.

1. MCP is real as a long-tail route and is not a way around Google.
   Google's eight official Workspace MCP servers are in the Developer Preview Program, whose terms forbid including preview features in public applications before general availability, and they use our own OAuth client with the same scopes as the REST API (Gmail MCP requires `gmail.readonly` and `gmail.compose`, both restricted) ([configure](https://developers.google.com/workspace/guides/configure-mcp-servers), [preview terms](https://developers.google.com/workspace/preview), [Gmail scopes](https://developers.google.com/workspace/gmail/api/auth/scopes)).
   Microsoft's Work IQ MCP servers need a Microsoft 365 Copilot licence and an Entra tenant, so they do not reach a personal outlook.com account ([Microsoft Learn](https://learn.microsoft.com/en-us/microsoft-agent-365/tooling-servers-overview)).
   Slack's MCP server is closed to unlisted apps and has no dynamic client registration ([Slack](https://docs.slack.dev/ai/slack-mcp-server/)).
   Notion, Linear, Atlassian, Todoist, Stripe and Dropbox run remote MCP servers that a third-party client can connect to on a user's behalf; GitHub runs one too, but its page does not say whether a third-party product may be the client (section 1.2).
2. The current MCP revision is 2026-07-28: a stateless core, dynamic client registration deprecated in favour of client ID metadata documents, sampling deprecated, tasks moved to an extension, elicitation carried by multi round-trip requests, and tool annotations declared untrusted unless the server is trusted ([changelog](https://modelcontextprotocol.io/specification/2026-07-28/changelog), [tools](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)).
3. For a Nepal user almost every "passive" source in the founder's list (social follows, watch history, search history, notes apps, wallets, messages) still has no live API for a third-party app.
   The Data Portability API list is the 27 EU states plus Switzerland and the United Kingdom, nothing else ([Google Account Help](https://support.google.com/accounts/answer/14452558?hl=en)).
   The routes that exist are: the user tells Sakha, the user shares one item, the user exports a file and uploads it, or an on-device Android API with a special permission.
4. Competitors that say they know a whole life read the same small set: mail, calendar, files and contacts, plus their own chat memory (section 5).
   The exception is the platform owner reading its own data: Gemini Personal Intelligence reads Gmail, Photos, Search and YouTube for personal accounts in a beta that is global except the EEA, Switzerland, the United Kingdom and Nigeria ([Google](https://gemini.google/overview/personal-intelligence/)).
   Sakha cannot win on Google-held history and should not try; it can win on what the person told it, what they plan, and on being exact about what it does not see.

Recommended ladder (my design, section 6): conversation and rituals, then guided questions per life domain, then single-item capture (share sheet, files, links), then Google Calendar read with our own verified client, then guided imports of the user's own exports, then open MCP servers for the long tail, then on-device Android signals, then the browser extension, and mail last.
Every rung feeds a coverage map that tells the user, per life domain, whether Sakha has it live, from a dated snapshot, from what they said, or not at all (section 8).

Changes against report 06 and ADR 0012 are listed in section 2.

## 1. MCP as a connector route in 2026

### 1.1 The specification (revision 2026-07-28)

The current revision is 2026-07-28; the previous one was 2025-11-25 ([changelog](https://modelcontextprotocol.io/specification/2026-07-28/changelog)).

| Area | What 2026-07-28 says | Source |
|---|---|---|
| Core | Protocol-level sessions and the `initialize` handshake are removed; every request carries its protocol version and client capabilities in `_meta`; servers must implement `server/discover` | [changelog](https://modelcontextprotocol.io/specification/2026-07-28/changelog) |
| Authorization | Optional; HTTP transports should follow it; authorization servers must implement OAuth 2.1; MCP servers must publish OAuth 2.0 Protected Resource Metadata (RFC 9728); clients must send the RFC 8707 `resource` parameter and must validate a present `iss` (RFC 9207) before redeeming a code | [authorization](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization) |
| Client registration | Three mechanisms: client ID metadata documents (should be supported), pre-registration, and dynamic client registration (may be supported, deprecated, kept for backwards compatibility) | [authorization](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization), [changelog](https://modelcontextprotocol.io/specification/2026-07-28/changelog) |
| Tokens | Servers must only accept tokens issued for them and must not pass tokens through; clients must not send a server any token not issued by that server's authorization server | [authorization](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization) |
| Elicitation, form mode | Flat objects of primitive fields only; servers must not use it for passwords, API keys, access tokens or payment credentials; clients must show which server asks and let the user review, edit, decline or cancel | [elicitation](https://modelcontextprotocol.io/specification/2026-07-28/client/elicitation) |
| Elicitation, URL mode | For interactions that must not pass through the client (third-party OAuth, payment); clients must not pre-fetch the URL, must show the full URL, must get consent and must open it so that neither the client nor the model can inspect it; the server must check that the person who opens the URL is the person who started the request | [elicitation](https://modelcontextprotocol.io/specification/2026-07-28/client/elicitation) |
| How elicitation travels | Multi round-trip requests: the server returns `resultType: "input_required"` with `inputRequests`, and the client retries the original call with `inputResponses` | [changelog](https://modelcontextprotocol.io/specification/2026-07-28/changelog) |
| Sampling | Deprecated together with Roots and Logging; still functional during a deprecation window of at least twelve months; the suggested migration is to call model provider APIs directly | [changelog](https://modelcontextprotocol.io/specification/2026-07-28/changelog) |
| Tool annotations | "clients MUST consider tool annotations to be untrusted unless they come from trusted servers" | [tools](https://modelcontextprotocol.io/specification/2026-07-28/server/tools) |
| Structured output | `outputSchema` is optional; when present servers must return conforming `structuredContent` and clients should validate it; any JSON Schema 2020-12 keyword is allowed and `structuredContent` may be any JSON value | [tools](https://modelcontextprotocol.io/specification/2026-07-28/server/tools), [changelog](https://modelcontextprotocol.io/specification/2026-07-28/changelog) |
| Tasks, long-running work | Moved out of the core into the official extension `io.modelcontextprotocol/tasks`: polling with `tasks/get`, client input with `tasks/update`, no `tasks/list`, and servers may return a task handle unasked | [changelog](https://modelcontextprotocol.io/specification/2026-07-28/changelog) |
| Human in the loop | There should always be a human able to deny tool invocations; clients should show tool inputs before calling and should validate results before passing them to the model | [tools](https://modelcontextprotocol.io/specification/2026-07-28/server/tools) |
| Caching | `tools/list` results carry `ttlMs` and `cacheScope`, and servers should return tools in a deterministic order | [changelog](https://modelcontextprotocol.io/specification/2026-07-28/changelog) |

### 1.2 Official remote MCP servers that matter to a person's life

All rows checked 2026-10-01.

| Provider | Endpoint | Status | Auth and registration | May a third-party consumer product connect for its users? | Price, quota | Notes | Source |
|---|---|---|---|---|---|---|---|
| Google Workspace (Gmail, Drive, Docs, Sheets, Slides, Calendar, Chat, People) | One per product, for example `https://calendarmcp.googleapis.com/mcp/v1` | Developer Preview | OAuth 2.0 with an OAuth client we create in our own Cloud project; dynamic client registration is not mentioned | Not today: preview features "may not be included in public applications prior to the General Availability announcement", and enrolment needs a Google Workspace account | Calendar MCP shares the Calendar API per-minute limits (10,000 per project, 600 per user per project) | Named hosts in the docs: Google Antigravity and Claude | [configure](https://developers.google.com/workspace/guides/configure-mcp-servers), [preview terms](https://developers.google.com/workspace/preview), [Calendar quota](https://developers.google.com/workspace/calendar/api/guides/quota) |
| Microsoft 365 (Work IQ Mail, Calendar, OneDrive, Teams, Word, SharePoint, User) | `https://agent365.svc.cloud.microsoft/agents/tenants/{tenantId}/servers/...` | Preview | Entra enterprise application with the Work IQ permission, admin governed | No for consumers: a Microsoft 365 Copilot licence is required and the endpoint is per tenant | Copilot licence | No personal-account version is documented | [Microsoft Learn](https://learn.microsoft.com/en-us/microsoft-agent-365/tooling-servers-overview) |
| Notion | `https://mcp.notion.com/mcp` | Live | OAuth authorization code with PKCE; the client guide walks through discovery and dynamic client registration; access tokens last about eight hours; refresh tokens rotate on every use and expire after 180 days or 30 idle days | Yes; workspace owners can manage MCP client access | No price on the docs page | A connected client reaches everything the user can access, not a page selection | [client guide](https://developers.notion.com/guides/mcp/build-mcp-client), [overview](https://developers.notion.com/docs/mcp), [security](https://developers.notion.com/guides/mcp/mcp-security-best-practices) |
| Todoist | `https://ai.todoist.net/mcp` | Live | OAuth | Yes (no client restriction stated) | No price stated | A secondary source says Todoist issues no refresh tokens; the official API page says refresh tokens are on by default for newly created applications and access tokens expire after one hour; trust the official page | [Todoist API](https://developer.todoist.com/api/v1/), [Scalekit](https://www.scalekit.com/blog/todoist-mcp-vs-api) |
| Linear | `https://mcp.linear.app/mcp` | Live | "OAuth 2.1 with dynamic client registration", or a bearer token or API key | Yes | No price stated | Work tool; relevant to developer users only | [Linear](https://linear.app/docs/mcp) |
| GitHub | `https://api.githubcopilot.com/mcp/` | Live | OAuth or a personal access token | The page lists IDE hosts; a third-party product as client is not addressed (not verified) | Available to all GitHub users regardless of plan | Learning and career signal for developers | [GitHub Docs](https://docs.github.com/en/copilot/how-tos/provide-context/use-mcp/set-up-the-github-mcp-server) |
| Slack | `https://mcp.slack.com/mcp` | Live | OAuth confidential client with app credentials; "We do not support SSE-based connections or Dynamic Client Registration at this time" | Only if listed: "Only directory-published apps or internal apps may use MCP" | Slack Web API rate tiers | Unchanged in spirit from report 06: Slack needs Marketplace approval | [Slack](https://docs.slack.dev/ai/slack-mcp-server/) |
| Atlassian (Jira, Confluence) | `https://mcp.atlassian.com/v2/mcp` | Live | OAuth 2.1, or API token | Yes: "Atlassian MCP supports any app with MCP support" | Rovo credit usage per call | Work tool | [Atlassian](https://support.atlassian.com/atlassian-rovo-mcp-server/docs/getting-started-with-the-atlassian-remote-mcp-server/) |
| Dropbox | `https://mcp.dropbox.com/mcp` | Beta | Dropbox OAuth; dynamic client registration only for named hosts (Claude, ChatGPT, Cursor); other clients register a Dropbox app by hand | Yes, with our own Dropbox app | Files up to 5 MB, 100 items per folder call | | [Dropbox](https://help.dropbox.com/integrations/connect-dropbox-mcp-server) |
| Stripe | `https://mcp.stripe.com` | Live | OAuth, or an agent API key; from 2026-10-31 only agent keys or OAuth are accepted | Yes | Free | For a business owner's own Stripe account, not a person's life; listed because the founder asked | [Stripe](https://docs.stripe.com/mcp) |
| Canva | Not read | Not verified | Not verified | Not verified | Not verified | The setup page returned HTTP 403 | [Canva](https://www.canva.com/help/mcp-agent-setup/) |
| Spotify | None found on developer.spotify.com | Not verified | Not verified | Not verified | Not verified | A directory lists a "pilot" gateway URL; I found no Spotify announcement, so treat it as not existing | [directory listing](https://mcpservers.org/remote-mcp-servers/spotify) |
| Zapier MCP | Per-account server | Live | The user's own Zapier account | Not as an embedded product: the docs describe a person or team connecting their own MCP client; embedding for end users is not addressed | Two tasks per tool call from the plan's task quota | 9,000+ apps | [Zapier](https://zapier.com/mcp), [docs](https://docs.zapier.com/mcp/home) |

On the device, Android has its own equivalent: AppFunctions, "the mobile equivalent of tools within the Model Context Protocol", in experimental preview on Android 16 or higher, callable only by apps that hold `EXECUTE_APP_FUNCTIONS` ([Android](https://developer.android.com/ai/appfunctions)).
Whether an ordinary Play app can hold that permission is not stated on the page (not verified).
Apple's system-level MCP support in iOS 27 is reported by secondary sources only (not verified) ([heise](https://www.heise.de/en/news/AI-for-iOS-MCP-for-Apple-Intelligence-on-the-way-10670566.html)).

### 1.3 Is an MCP server a real alternative to our own OAuth client?

For Google: no.
- The MCP servers are reached with an OAuth client created in our own Cloud project and the same Workspace scopes, so the consent screen, the 100-user cap for unverified apps, sensitive-scope verification and the restricted-scope security assessment all stay ([configure](https://developers.google.com/workspace/guides/configure-mcp-servers), [restricted scopes](https://developers.google.com/identity/protocols/oauth2/production-readiness/restricted-scope-verification)).
- The Gmail MCP server requires `gmail.readonly` and `gmail.compose`; the Gmail scopes page classifies both as restricted, so the MCP route is strictly more expensive than the `gmail.send` path ADR 0012 chose ([Gmail MCP](https://developers.google.com/workspace/gmail/api/guides/configure-mcp-server), [Gmail scopes](https://developers.google.com/workspace/gmail/api/auth/scopes)).
- The Calendar MCP server asks for `calendar.calendarlist.readonly`, `calendar.events.freebusy` and `calendar.events.readonly` and still lists create, update and delete tools ([Calendar MCP](https://developers.google.com/workspace/calendar/api/guides/configure-mcp-server)).
  How three read scopes permit writes is not explained on the page (not verified); do not rely on it.
- Preview features may not ship in public applications, and may not be offered to end users outside our own domain, before general availability ([preview terms](https://developers.google.com/workspace/preview)).
- A secondary source says there is no service-account path, so background work without a user present cannot use it (not verified) ([Scalekit](https://www.scalekit.com/blog/gmail-mcp-vs-api)).
- Google's Workspace API user data policy (last updated 2026-09-03) applies either way: no use of user data to train a model beyond that user's personalized model, and "granularly require users to confirm the MCP, tool, skill, or other agentic behavior invocation" ([policy](https://developers.google.com/workspace/workspace-api-user-data-developer-policy)).

For Microsoft: no for our users, because the servers are tenant-bound and need a Copilot licence; Microsoft Graph with our own app registration stays the route (report 06 section 2.1, unchanged).

For Slack: no, for the same reason as the REST API: listing first.

For the long tail (Notion, Todoist, Linear, Atlassian, Dropbox): yes, with limits.
- What MCP saves: one client implementation instead of one REST integration per provider, no per-provider tool schemas to maintain, and, where dynamic registration or client ID metadata documents are accepted, no developer-console registration per provider.
- What MCP does not give: background sync, webhooks, deltas or bulk history; it is request and response tools, so it suits "look this up now" and not "keep a mirror".
- What MCP adds as risk: tool names, descriptions and annotations are the provider's words and can change between calls; results are someone else's content; the provider decides the scope (Notion gives everything the user can access).
- Custody: tokens are ours to seal and rotate, exactly as with REST.

### 1.4 What this means for Sakha (my design)

- Build one MCP client inside `pa_sakha_core`, behind the existing connector interface and behind `Guard`; an MCP tool is a tool like any other, with a tier and sinks declared by us, never taken from the server's annotations.
- Pin each server's tool list by hash, the way `test_agent_safety.py` pins our own schemas; a changed description disables the tool until reviewed.
- Every MCP result sets `untrusted_output=True` and taints the turn (ADR 0010); nothing from a result becomes a preference, rule or instruction (ADR 0006).
- Identify Sakha with a client ID metadata document served from our own domain, and keep dynamic registration as the fallback, because the specification now prefers the former and deprecates the latter.
- Elicitation from a server is a third party asking our user for data: render it as an approval card that names the server; the model never fills a form on the user's behalf; URL mode opens a Custom Tab on Android and the system browser on desktop, never a web view.
- Do not implement sampling: it is deprecated, and letting a server borrow the user's model budget conflicts with `LlmRuntime` budgets.
- Do not put a Google or Microsoft MCP server on the roadmap; revisit when Google announces general availability.

## 2. Report 06 and ADR 0012 re-checked

| Claim in 06 or ADR 0012 | Status on 2026-10-01 | Source |
|---|---|---|
| Gmail: `gmail.send` sensitive; `gmail.readonly`, `gmail.metadata`, `gmail.compose`, `gmail.modify` restricted | Unchanged, re-checked | [Gmail scopes](https://developers.google.com/workspace/gmail/api/auth/scopes) |
| Restricted scopes need a security assessment at least every 12 months when data passes through a server | Unchanged, re-checked | [Google](https://developers.google.com/identity/protocols/oauth2/production-readiness/restricted-scope-verification) |
| CASA Tier 2 costs about USD 540 to 4,500 a year | Not verified on a lab's own page (the TAC Security price page needs a login); secondary sources give USD 540 to 1,800 for TAC Security and USD 900 to 1,500 for NetSentries | [switchlabs](https://www.switchlabs.dev/post/casa-tier-2-tier-3-security-review-providers-pricing-and-the-cheapest-option), [deepstrike](https://deepstrike.io/blog/google-casa-security-assessment-2025) |
| Calendar scope classes (`calendar` and `calendar.events` sensitive; read-only variants unclear) | Could not re-check: the Calendar auth page no longer shows a sensitivity column. Changed in another way: the page now lists granular scopes such as `calendar.events.owned`, `calendar.events.owned.readonly`, `calendar.events.freebusy`, `calendar.app.created` and `calendar.calendarlist.readonly`, which allow a narrower first consent | [Calendar auth](https://developers.google.com/workspace/calendar/api/auth) |
| Google APIs are free | Changed: projects created on or after 2026-05-01 have new quotas (Calendar: 10,000 requests a minute per project, 600 per user, 1,000,000 a day billing threshold; Gmail: 1,200,000 quota units a minute per project, 6,000 per user, 80,000,000 a day), and use above the daily threshold is "planned to incur charges" later in 2026 with at least 90 days' notice | [Calendar quota](https://developers.google.com/workspace/calendar/api/guides/quota), [Gmail quota](https://developers.google.com/workspace/gmail/api/reference/quota), [tools safety](https://developers.google.com/workspace/tools-safety) |
| Data Portability API is "EEA/UK" only | Changed in wording, same conclusion: the list is the 27 EU member states plus Switzerland and the United Kingdom; Iceland, Liechtenstein and Norway are not listed; no 2026 release note adds a region; under-18 accounts are excluded | [Account Help](https://support.google.com/accounts/answer/14452558?hl=en), [release notes](https://developers.google.com/data-portability/docs/release-notes), [overview](https://developers.google.com/data-portability/user-guide/overview) |
| Composio: 100k free calls a month, then "Scale" at USD 29 with 100k calls and USD 0.0003 a call | Changed in detail: the paid plan is now named Pro, USD 29 a month with a USD 29 usage credit (about 96,667 calls at the listed rate, my arithmetic), then USD 0.0003 a call; Hobby is still USD 0 with 100,000 calls a month and stops at the cap; existing customers keep old plans through 2026-12-31 | [composio.dev/pricing](https://composio.dev/pricing) |
| Nango: "self-host to cap cost"; ADR 0012 "self-hosted Nango" | Changed, and this matters: the free self-hosted edition covers API auth and the proxy only; syncs, tool calls, webhooks, triggers and the MCP server need an Enterprise subscription; the licence is Elastic License 2.0 | [Nango self-hosting](https://nango.dev/docs/guides/platform/self-hosting), [LICENSE](https://github.com/NangoHQ/nango/blob/master/LICENSE) |
| Nango cloud: free 10 connections, USD 50 base, USD 0.29 a connection | Unchanged, re-checked; compute is USD 0.72 an hour and data USD 0.5 a GB on top | [Nango pricing](https://nango.dev/pricing/) |
| Arcade and Klavis pricing "not verified" | Arcade now verified (section 4); Klavis pricing still not verified, licence Apache-2.0 | [Arcade](https://www.arcade.dev/pricing), [Klavis](https://github.com/Klavis-AI/klavis) |
| Pipedream: acquisition agreed, roadmap risk | Changed: the acquisition by Workday closed on 2025-12-04 (not verified, from a search result); Connect still sells: Startup USD 99 a month for 100 external users and 10,000 credits, then USD 2 a user | [Pipedream pricing](https://pipedream.com/pricing), [Pipedream on X](https://x.com/pipedream/status/1996621666760405240) |
| X pay-per-use rates | Unchanged, re-checked: posts USD 0.005, users USD 0.010, follows USD 0.010, likes USD 0.001, post create USD 0.015 (USD 0.20 with a URL), 3 million post reads a month cap; bookmarks USD 0.005 is new to this report | [X docs](https://docs.x.com/x-api/getting-started/pricing) |
| Spotify: 5 users in development mode, 250k MAU and a registered business for extended quota | Unchanged, re-checked | [Spotify](https://developer.spotify.com/documentation/web-api/concepts/quota-modes) |
| WhatsApp bars general-purpose assistants outside the EEA, Italy and Brazil | Unchanged for Nepal as far as I could confirm: the one page opened (respond.io) describes a worldwide rule from 2026-01-15 and names no regional exception, and the EEA reversal is from search results only (not verified); one search summary said access was restored in India, and I found no source for it, so treat India as still barred (not verified) | [respond.io](https://respond.io/blog/whatsapp-general-purpose-chatbots-ban), [TechCrunch](https://techcrunch.com/2026/03/05/meta-will-allow-rival-ai-chatbots-on-whatsapp-in-europe-but-for-a-fee/) |
| WhatsApp export caps of about 10,000 messages with media and 40,000 without | Still not verified on WhatsApp's own page (the FAQ page was truncated); several secondary guides repeat the numbers | [mosaicchats](https://www.mosaicchats.com/blog/how-to-export-whatsapp-chat) |
| Takeout scheduled exports every 2 months for a year | Now verified; archives expire in about 7 days and can be downloaded 5 times; most arrive the same day | [Google Account Help](https://support.google.com/accounts/answer/3024190?hl=en) |
| LinkedIn export in minutes to about 24 hours | Now verified: selected files within minutes, the full archive within 24 hours, link valid 72 hours, not available on mobile | [LinkedIn Help](https://www.linkedin.com/help/linkedin/answer/a1339364) |
| Meta "Download your information" in JSON | Now verified: HTML or JSON, selectable categories and date range, available for 4 days | [Facebook Help](https://www.facebook.com/help/212802592074644) |
| Netflix viewing activity CSV | Now verified: "Download all" at the bottom of Viewing activity gives a CSV per profile | [Netflix Help](https://help.netflix.com/en/node/101917) |
| Nepal open banking | Still not verified on nrb.org.np; the only detailed source is the same secondary page as in report 06 | [Nepal Database](https://www.nepaldatabase.com/nepal-open-banking-guidelines-2026-what-banks-and-fintechs-need-to-know) |
| Fitbit Web API replaced by the Google Health API around 2026-09-30 | Not verified on a Google page (the overview URL returned 404); secondary sources agree on a September 2026 cutoff and on forced re-consent | [Sahha](https://sahha.ai/blog/fitbit-api-sunset-migration/) |

Nothing in ADR 0012's decision list is wrong in direction.
Two lines need an edit: "self-hosted Nango" (the free edition no longer covers tools or syncs) and the cost note on Composio (plan name and credit model).
One line should be added: an MCP client is a third long-tail route, and it needs no vendor.

## 3. Master table: life domains and their honest routes

Columns: the live route a third-party consumer app can use and on what terms; whether a Nepal user can use it; cost; the export file the user can produce themselves; other honest routes (share sheet, extension, on-device); what is forbidden; verdict.
"Ask" means the fallback of section 6 rung 1: Sakha asks, the person answers, and that is all Sakha knows.
Rows marked "06" rely on report 06 and were not re-checked.

| Domain and source | Live route and terms | Nepal | Cost | User-export route (format) | Other honest routes | Forbidden | Verdict |
|---|---|---|---|---|---|---|---|
| Calendar: Google | Calendar REST with our own OAuth client; granular read scopes exist; MCP server is preview only ([auth](https://developers.google.com/workspace/calendar/api/auth)) | Yes | Free under 1,000,000 requests a day per project ([quota](https://developers.google.com/workspace/calendar/api/guides/quota)) | Takeout (ICS, not verified) | Share an invite or a screenshot | None | First connector; event titles and descriptions are other people's words |
| Calendar: Outlook | Microsoft Graph, personal accounts (06) | Yes | Free (06) | ICS export (not verified) | Share | None | After Google |
| Email: Gmail read | Restricted scope, yearly security assessment; MCP needs the same scopes ([scopes](https://developers.google.com/workspace/gmail/api/auth/scopes)) | Yes | Assessment about USD 540 to 1,800 a year (not verified) plus engineering | Takeout (MBOX, not verified) | Forward or share one mail into capture | None | Last rung; one shared mail at a time until then |
| Email: send | `gmail.send`, sensitive ([scopes](https://developers.google.com/workspace/gmail/api/auth/scopes)) | Yes | Free | n/a | n/a | Sending without per-action approval (ADR 0010) | Keep as in ADR 0012 |
| Tasks: Google Tasks | REST, sensitive (06, class not re-checked) | Yes | Free | Takeout (JSON, not verified) | Ask | None | With Calendar |
| Tasks: Todoist | Official MCP at `ai.todoist.net/mcp`, OAuth; REST also ([Todoist](https://developer.todoist.com/api/v1/)) | Yes | Free to us | CSV template or backup (not verified) | Ask | None | First MCP candidate for the ADHD beachhead |
| Notes: Notion | Official MCP, OAuth with dynamic registration; whole-workspace reach ([Notion](https://developers.notion.com/guides/mcp/build-mcp-client)) | Yes | Free to us | Markdown and CSV export (not verified) | Share a page link | None | MCP candidate; tell the user it reaches everything they can open |
| Notes: Google Keep | Keep API is for enterprise administrators with domain-wide delegation or an admin-approved OAuth client; no personal-account route ([Keep API](https://developers.google.com/workspace/keep/api/guides)) | No | n/a | Takeout (HTML and JSON per note, not verified) | Android share sheet from Keep, one note at a time | Scraping keep.google.com | Share sheet, or Takeout import |
| Notes: Apple Notes | No public API (not verified on an Apple page; consistent with report 06 on iCloud) | No | n/a | Per-note export on device (not verified) | Share sheet on iOS (no Sakha iOS app yet) | Reverse-engineered iCloud APIs | Ask, or paste |
| Notes: Samsung Notes | No API, per a Samsung developer forum thread (not verified); exports to PDF, Word, text, image (not verified) ([Samsung](https://www.samsung.com/us/support/answer/ANS10002404/)) | No | n/a | Per-note PDF or text | Android share sheet | None | Share sheet into capture |
| Notes: Obsidian | Local Markdown files; no service to call | Yes | Free | The vault folder itself | Desktop pill drag and drop; folder upload | None | Upload a folder; later a desktop folder watch |
| Documents and files: Google Drive | `drive.file` with the Picker (06); full Drive is restricted; Drive MCP asks for `drive.readonly` ([configure](https://developers.google.com/workspace/guides/configure-mcp-servers)) | Yes | Free | Takeout | Upload, share sheet | None | Picker only, as in ADR 0012 |
| Documents and files: Dropbox | Official MCP (beta) with our own Dropbox app ([Dropbox](https://help.dropbox.com/integrations/connect-dropbox-mcp-server)) | Yes | Free to us | Download | Upload | None | Low priority |
| Contacts: Google | People API, sensitive (06, class not re-checked) | Yes | Free | Takeout vCard (not verified) | Ask "who matters to you" | Uploading a whole address book without consent screens that say so | Ask first; connect only for birthdays |
| Messages: WhatsApp | No personal-chat API; Business API barred to general assistants in Nepal (section 2) | No | n/a | Per-chat "Export chat" (.txt, optional media; caps not verified) | Share one message or a screenshot | Unofficial clients, web session automation | Per-chat export for a few key people, with third-party minimization |
| Messages: Telegram | Bot API for talking to Sakha; Business connected bots for Premium users (06) | Yes | Free | Telegram Desktop export (JSON or HTML, not verified) | Forward a message to the Sakha bot | Userbots (06) | Bot as a capture channel; forwards are untrusted content |
| Messages: Messenger | No personal API | No | n/a | Meta export, messages category (HTML or JSON) ([Facebook Help](https://www.facebook.com/help/212802592074644)) | Screenshot | Scraping | Ask |
| Messages: Viber | Bot API for a channel to Sakha only; secondary sources report EUR 100 a month per bot created after 2024-02-05 plus per-message fees outside a 24-hour session (not verified: Viber's help page returned 403) ([respond.io](https://respond.io/blog/viber-bot-pricing)) | Yes | About EUR 100 a month (not verified) | Viber backup is not a readable export (not verified) | Screenshot, share | Reading a user's chats | Not a context source; a paid channel decision for the founder |
| Social: Instagram, Facebook | No personal API (06) | No | n/a | Accounts Center export, JSON, choose categories and dates, 4 days to download ([Facebook Help](https://www.facebook.com/help/212802592074644)) | Share a post link | Scraping, automation | Guided import of follows and saved items, optional |
| Social: TikTok | Data Portability API needs app approval (3 to 4 weeks) and a Login Kit approval; user regions are not stated on the page (not verified) ([TikTok](https://developers.tiktok.com/doc/data-portability-api-get-started)) | Unknown | n/a | "Download your data" (TXT or JSON, not verified) | Share a video link | Scraping | Ask; import later |
| Social: X | Pay-per-use API ([X docs](https://docs.x.com/x-api/getting-started/pricing)) | Yes | USD 0.010 per follow or user, USD 0.001 per like | Account archive (06) | Share a post link | Scraping | Ask; archive import if a user wants it |
| Social: LinkedIn | OIDC basics only; DMA portability API for EU, EEA and Swiss members only (06) | No | n/a | "Get a copy of your data": CSV files, minutes to 24 hours, desktop only ([LinkedIn Help](https://www.linkedin.com/help/linkedin/answer/a1339364)) | Profile PDF, CV upload | Logged-in scraping | First guided import (career) |
| Social: Reddit | Data API terms could not be opened (not verified) | Unknown | Unknown | Data request (CSV, not verified) | Share a post link | Scraping | Ask |
| Video: YouTube watch history | Not in the Data API (06) | No | n/a | Takeout, YouTube and My Activity (JSON selectable, not verified) | Share a video link into capture; extension later | Scraping history pages | Share per video now; Takeout import as a guided step |
| Video: YouTube subscriptions, playlists | Data API with OAuth (06) | Yes | Free within quota | Takeout | Share a playlist link | None | Optional connector; subscriptions are a cheap interest signal |
| Video: Netflix | No API | No | n/a | Viewing activity "Download all", CSV per profile ([Netflix](https://help.netflix.com/en/node/101917)) | Ask | Scraping | Low value to the plan; import only on request |
| Music: Spotify | Web API closed below 250k MAU ([Spotify](https://developer.spotify.com/documentation/web-api/concepts/quota-modes)) | No | n/a | Privacy-page export (JSON, 06) | Ask | Scraping | Ask; skip |
| Search history: Google | Data Portability API only in the EU, Switzerland and the United Kingdom ([Account Help](https://support.google.com/accounts/answer/14452558?hl=en)) | No | n/a | Takeout, My Activity, Search (JSON selectable, not verified) | Ask "what are you looking into" | Reading My Activity with the user's cookies | Guided import, opt-in, high sensitivity; keep topics only |
| Browsing | Own Chrome MV3 extension (06, ADR 0012) | Yes | USD 5 developer fee (06) | Takeout, Chrome history | Share a link (ADR 0025 link capture exists) | Reading other profiles' files silently | Extension stays in ADR 0012, parked with surface work; link capture covers the deliberate case |
| Location | Own app with OS permission (06); Maps Timeline is on device (06) | Yes | Free | Timeline export on the phone (06) | Ask "where do you usually work, study, live" | Background location without a visible feature | Ask; no location collection in the brain phase |
| Health and fitness: Health Connect | On-device API; Play requires a health declaration with a justification per data type, and use limited to the feature ([Android](https://developer.android.com/health-and-fitness/health-connect/publish), [Play policy](https://support.google.com/googleplay/android-developer/answer/16558241?hl=en)) | Yes | Free | Health Connect export (not verified) | Ask | Ads or resale of health data | Sleep and steps only, summarized on device, after the brain gate |
| Health: wearables cloud | Google Health API replaces Fitbit Web API (not verified, section 2) | Unknown | Unknown | Vendor exports | Health Connect | Strava API data in AI use (06) | Through Health Connect only |
| Money: eSewa, Khalti | Their public APIs appear to be merchant payment gateways; a search found no user-statement API (not verified: the pages were not opened) ([eSewa developer](https://developer.esewa.com.np/pages/Epay), [Khalti](https://khalti.com/payment-gateway/)) | No | n/a | In-app statement download (Khalti describes transaction history; format not verified) ([Khalti blog](https://blog.khalti.com/tips/khalti-transaction-history/)) | Screenshot of a receipt, typed amount | Bank SMS reading; Play allows SMS access only to the default SMS or assistant handler ([Play policy](https://support.google.com/googleplay/android-developer/answer/16558241?hl=en)) | Ask, or a statement upload the user chooses; never SMS (ADR 0012) |
| Money: banks | No open-banking API in production (not verified, section 2) | No | n/a | Statement PDF or CSV | Upload | SMS, screen reading | Statement upload only |
| Learning: Coursera, Udemy | No learner-progress API for third parties (06 covers catalogs only) | No | n/a | Certificates as PDF; LinkedIn export includes learning history ([LinkedIn Help](https://www.linkedin.com/help/linkedin/answer/a1339364)) | Share a course link, screenshot of progress | Scraping | Ask "what are you learning and how far are you" |
| Learning: YouTube playlists | Data API (own playlists) or a shared public playlist link | Yes | Free | Takeout | Share the link | None | Share the link |
| Learning: Kindle highlights | No API (not verified on an Amazon page) | No | n/a | `My Clippings.txt` over USB from a Kindle device (not verified) | Paste, screenshot | Scraping read.amazon.com | Upload the clippings file |
| Learning: Goodreads | No new API keys since 2020-12 (not verified on the help page) ([Goodreads Help](https://help.goodreads.com/s/article/Does-Goodreads-support-the-use-of-APIs)) | No | n/a | "Export Library" CSV (not verified) | Ask | Scraping | Import on request |
| Learning: Readwise | Token API: `Token` header, 240 requests a minute, `/api/v2/export/` with `updatedAfter` ([Readwise](https://readwise.io/api_deets)) | Yes | The user's Readwise subscription (USD 9.99 to 12.99 a month, not verified) | CSV, Markdown | Paste a token | None | Cheap connector for the few who have it |
| Career: LinkedIn, CV | Export or PDF (above) | Yes | Free | CSV, PDF | Upload | Scraping | First guided import |
| Career: Nepal job boards | Partnership only (06, ADR 0012) | Yes | Deal | n/a | Share a job link into capture | Scraping | Share a link now; partnership later |
| Phone usage: Android UsageStats | `PACKAGE_USAGE_STATS` is a special access the user grants in system settings; the Play sensitive-permissions page does not name it (not verified whether a declaration is needed) ([Play policy](https://support.google.com/googleplay/android-developer/answer/16558241?hl=en)) | Yes | Free | Digital Wellbeing has no export or API (not verified) | Screenshot of the Digital Wellbeing screen | Sending raw app lists off device without disclosure | On-device daily summary, opt-in, after the brain gate |
| Notifications: NotificationListenerService | Special access granted in settings; it exposes other apps' message text, one-time codes and bank alerts; no dedicated Play policy page found (not verified) | Yes | Free | n/a | n/a | In effect SMS reading by another door, which ADR 0012 forbids | Never (my design), founder to confirm |
| Other apps' screens: Accessibility API | Play limits it to tools for people with disabilities unless declared; not to work around platform controls ([Play policy](https://support.google.com/googleplay/android-developer/answer/16558241?hl=en)) | Yes | Free | n/a | n/a | Harvesting (ADR 0012) | Never |

Share-sheet route, common to many rows: `expo-sharing` in SDK 57 can receive content shared from other apps on Android and iOS through a config plugin (`android.singleShareMimeTypes`, `android.multipleShareMimeTypes`), marked experimental; on iOS the mechanism is one Apple does not officially support ([Expo](https://docs.expo.dev/versions/latest/sdk/sharing/)).
That makes "share to Sakha" the cheapest honest route for notes, posts, videos, receipts and job links, and it lands in the capture path ADR 0025 already defines.

## 4. Aggregators and unified APIs

Prices read on each vendor's own pricing page on 2026-10-01 unless marked.

| Vendor | Free tier | Paid entry | Unit after that | Own OAuth apps | Self-host and licence | Fit |
|---|---|---|---|---|---|---|
| Composio | Hobby USD 0, 100,000 tool calls a month, stops at the cap, no card | Pro USD 29 a month with a USD 29 usage credit | USD 0.0003 a tool call; connected accounts unlimited and free | A shared default developer app, or bring your own; the docs recommend your own for production and say it puts your app name on the consent screen ([docs](https://docs.composio.dev/docs/custom-auth-configs)) | Hosted; platform not self-hostable (not verified) | Cheapest managed long tail ([pricing](https://composio.dev/pricing)) |
| Nango | 10 connections, 10 compute hours, 10 GB | Pay-as-you-go USD 50 a month with USD 50 credits | USD 0.29 a connection, USD 0.72 a compute hour, USD 0.5 a GB; Enterprise "as low as USD 0.01 a connection" | Bring your own | Free self-host: auth and proxy only; full self-host is Enterprise; Elastic License 2.0 ([self-hosting](https://nango.dev/docs/guides/platform/self-hosting), [LICENSE](https://github.com/NangoHQ/nango/blob/master/LICENSE)) | A token vault and proxy if we want one; not a free tool layer ([pricing](https://nango.dev/pricing/)) |
| Pipedream Connect | Development only | Startup USD 99 a month (USD 90 billed yearly): 100 external users, 10,000 credits | USD 2 an extra user, USD 0.012 a credit | Managed auth | Hosted; owned by Workday | Per-user price is wrong for a consumer product ([pricing](https://pipedream.com/pricing)) |
| Arcade | 2,000 auth events and 2,000 tool calls a month | Team USD 25 a month plus usage | USD 0.10 an auth event, USD 0.01 a tool call | Not read | Cloud; VPC or air-gapped on Enterprise | Thirty times Composio per call ([pricing](https://www.arcade.dev/pricing)) |
| Zapier MCP | Included in every Zapier plan | The user's Zapier plan | Two tasks a tool call | The user's own Zapier connections | Hosted | Only as "bring your own Zapier"; not embeddable as documented ([Zapier](https://zapier.com/mcp)) |
| Klavis | Hobby with 3 accounts and 100 calls a month (not verified) | Pro USD 99 a month, Team USD 499 a month (not verified: the vendor pricing page did not render) | Not verified | OAuth support stated | Repository is Apache-2.0 with self-hosted Docker images ([GitHub](https://github.com/Klavis-AI/klavis)) | The only licence-clean self-host here; evaluate if we want hosted MCP servers we run ourselves |
| Paragon | Free platform tier listed | Pro and Enterprise by contact | By connected users | Managed | Self-host on Enterprise | B2B embedded integrations; wrong market ([pricing](https://www.useparagon.com/pricing)) |
| Merge | 3 linked accounts | USD 650 a month for up to 10 linked accounts | USD 65 an extra account | Managed | Hosted | B2B unified API; wrong market ([pricing](https://www.merge.dev/pricing)) |

Three points decide the question.

First, Google verification attaches to an OAuth client, and the Limited Use policy attaches to whoever receives the data.
A vendor's shared default app shows the vendor's name on the consent screen and shares quota across all of that vendor's customers ([Composio docs](https://docs.composio.dev/docs/custom-auth-configs)).
With our own client we carry the verification and the security assessment exactly as if no vendor existed, and the vendor becomes a sub-processor that stores our users' refresh tokens and sees tool results.
So an aggregator never lowers the Google burden; it only saves integration code, and it widens custody.

Second, licences.
ADR 0014 forbids AGPL, GPL, SSPL and BSL in shipped code.
Elastic License 2.0 is not on that list, but it is a source-available licence that forbids offering the software to third parties as a hosted or managed service, so it needs its own decision if Nango code were ever shipped inside Sakha.
Running Nango as a separate internal service and calling it over HTTP is use, not distribution, and does not put its code in our shipped artefacts; that is the only form I would consider, and the free edition's feature set (auth and proxy) is all we would need from it.
Klavis is Apache-2.0 and passes ADR 0014 as a dependency or a service.
Composio, Arcade, Pipedream, Zapier, Paragon and Merge are hosted services; no licence question, a custody question instead.

Third, the open MCP servers of section 1.2 remove most of the reason to pay a vendor for Notion, Todoist, Linear, Atlassian or Dropbox.

Recommendation (my design): no aggregator in the plan.
Google and Microsoft in-house (ADR 0012, unchanged); long tail through our own MCP client; Composio Hobby only as a stopgap for a provider with no MCP server, behind the connector interface, with our own OAuth app.

## 5. What "knows your whole life" products really read

| Product | Sources it reads (verified page) | Region and plan limits | What it asks or keeps from the user instead | Source |
|---|---|---|---|---|
| Gemini, Personal Intelligence | Gmail, Photos, Search, YouTube; "even more" Google apps promised; also custom instructions and past chats | Beta, "eligible users globally, except for the European Economic Area, Switzerland, the United Kingdom and Nigeria"; personal accounts only; 18 or older; plan requirement not verified | Custom instructions; it "will try to reference or explain the information that it used" | [Google](https://gemini.google/overview/personal-intelligence/) |
| ChatGPT | Apps for Gmail, Google Calendar, Google Contacts, Google Drive, Outlook, Slack and others; memory and reference to past chats; Pulse uses chats, feedback and connected Gmail and Calendar (all not verified: OpenAI's help and product pages returned 403) | Reports conflict on EEA, Swiss and UK availability (not verified) | Saved memories, custom instructions, feedback on Pulse cards (not verified) | [Search Engine Journal](https://www.searchenginejournal.com/chatgpt-5-now-connects-to-gmail-calendar-and-contacts/553718/), [BleepingComputer](https://www.bleepingcomputer.com/news/artificial-intelligence/openai-rolls-out-gmail-calendar-and-contacts-integration-in-chatgpt/) |
| Claude | Gmail (search, read, draft, send, labels; not attachment content), Google Calendar (read and write), Google Drive (search, read, upload); other connectors are MCP servers the user adds | "available for all users on Claude and Claude Desktop"; no regional limit stated | "We do not train our models on your Gmail, Drive, or Calendar connector data", with an exception for responses when a consumer user has opted in to training | [Claude Help](https://support.claude.com/en/articles/10166901-use-google-workspace-connectors) |
| Microsoft Copilot (consumer) | OneDrive; Outlook.com mail, calendar, contacts; Google Drive; Gmail, Google Calendar, Google Contacts | Copilot.com and the mobile apps; regions not stated | "Your connected data is not used to personalize your experience without your permission" | [Microsoft Support](https://support.microsoft.com/en-us/microsoft-copilot/connecting-microsoft-copilot-to-other-services) |
| Apple, Siri AI | "Messages, Mail, Calendar, Notes, Reminders, and more", photos; through the on-device Spotlight index and App Toolbox | English beta; not on iOS, iPadOS or watchOS in the EU; not for mainland China accounts; iPhone 15 Pro or 16 and later | Nothing asked; the operating system owner reads its own apps on the device | [Apple Support](https://support.apple.com/en-us/127893), [Apple Newsroom](https://www.apple.com/newsroom/2026/09/siri-ai-a-profoundly-more-capable-and-personal-assistant-is-here/) |
| Notion AI | Connectors: Slack, Teams, Google Drive, SharePoint and OneDrive, GitHub, Linear, Jira (beta), Gmail, Outlook, Google Calendar; indexes about one year back | Business or Enterprise plan, except the personal Gmail connector | The workspace the user writes | [Notion Help](https://www.notion.com/help/notion-ai-connectors) |
| Poke | Gmail and Google Calendar through Google OAuth; channels reported as iMessage, WhatsApp, SMS, Telegram (not verified) | Not stated | Its privacy policy says personal data may be used to train its models unless the user selects "Maximum Privacy" | [Poke privacy](https://poke.com/privacy) |
| Martin | Email, calendar, SMS, Slack, phone calls (not verified, secondary) | Not verified | Not verified | [aiagentslist](https://aiagentslist.com/agents/martin) |
| Limitless (was Rewind) | Ambient audio from a pendant; acquired by Meta on 2025-12-05, sales to new customers stopped, support promised for at least a year (not verified, from a search result) | n/a | n/a | [CNBC](https://www.cnbc.com/2025/12/05/meta-limitless-ai-wearable.html) |
| Dot | Conversation only; shut down on 2025-10-05 (not verified, from a search result) | n/a | It asked; that was the product | [TechCrunch](https://techcrunch.com/2025/09/05/personalized-ai-companion-app-dot-is-shutting-down/) |
| Friend, Bee (Amazon), Omi | Always-on microphone; Bee also Gmail, Google Calendar and Apple Health (not verified, secondary) | Europe launch met with consent objections (not verified) | Bystanders are recorded without being asked | [TechCrunch](https://techcrunch.com/2026/01/12/why-amazon-bought-bee-an-ai-wearable/), [Jamaica Observer](https://www.jamaicaobserver.com/2026/02/11/always-listening-ai-pendants-debut-europe-skepticism/) |

Reading of the table (my analysis).
- No third party reads social media, watch history, search history, wallets or other apps' messages; the products that claim breadth get it from mail and calendar, and from the chat itself.
- The only products with deep passive context own the platform: Google reads Google, Apple reads the iPhone, Microsoft reads Microsoft 365.
- A Nepal user with an Android phone and a personal Google account is inside Gemini Personal Intelligence's stated footprint, so "Sakha knows your YouTube and search history" is a contest Sakha loses to a free product.
- The always-listening route produces breadth by recording other people; it is the opposite of the founder's "we can't assume, we have to be sure".
- None of these products shows the user a per-domain statement of what it does not see; that gap is Sakha's opening (section 8).

## 6. Recommended source ladder for Sakha (my design)

Ranked by value to the plan over cost plus risk.
"Value to the plan" means: does this source change what Sakha proposes for this week.
Each rung states what it adds to the life model, the consent given, how untrusted content is handled, and what the coverage map says.

| Rung | Source | Adds to the life model | Consent the user gives | Untrusted-content handling | Coverage map line | Cost and risk |
|---|---|---|---|---|---|---|
| 0 | Conversation, dumps, rituals (exists) | Goals, commitments, feelings, constraints, in the person's own words | Using the product | `user_direct`; nothing to quarantine | "From what you told me" with the date last mentioned | None; this stays the primary source (ADR 0012) |
| 1 | Guided questions per life domain | The domains nothing can fetch: money, learning, career plan, people, routines, what they watch and why | Answering; each answer is shown back as a card before it is saved | `user_direct` once confirmed | "You told me on 2026-10-01"; "Not asked yet" for the rest | Model tokens only; risk is fatigue, so one domain per session and only when the planner needs it |
| 2 | Single-item capture: share sheet, upload, link, screenshot (ADR 0025, partly built) | Evidence for one thing: a job post, a course, a receipt, a note, a video | The act of sharing that one item | External unless the user wrote it; quarantined reader; "the document says"; taints the turn | "You shared 14 items in Learning; I only see what you share" | Built or cheap; `expo-sharing` receive is experimental |
| 3 | Google Calendar, read, own verified OAuth client | Fixed time: classes, shifts, deadlines, what the week can hold | OAuth consent to the narrowest read scopes; one calendar list the user can prune | Titles, descriptions and attendee names are other people's words: `untrusted_output=True` (already the rule) | "Live: 3 calendars, last synced 09:10; I read events, I do not change them" | Verification time; 100-user cap until verified; renewal scheduler (ADR 0012) |
| 4 | Guided imports of the user's own exports (section 7) | A dated snapshot of history the user could not recite: career history, what they watched or searched, who they follow | An explicit upload per file, a preview of derived signals, a confirm per signal | Raw file is external content; only signals the user confirms become facts; the confirmation is the user's statement | "Snapshot from your LinkedIn export of 2026-10-01; not updated since" | Parser upkeep; third-party data inside exports; friction |
| 5 | Open MCP servers: Todoist, Notion first | Existing task lists and notes of users who already keep them | OAuth consent on the provider's page; a card that says what the server can reach | Every result untrusted; tool list pinned; annotations ignored | "Live on request: I look things up in Todoist when you ask; I keep no copy" | One client to build; provider tool drift |
| 6 | On-device Android signals: Health Connect sleep and steps, UsageStats app time | Energy and attention patterns for scheduling | A system permission screen plus an in-app explanation; off by default | First-party measurements, no text from others; summarized on the device, only the daily summary leaves it | "Live from this phone: sleep and steps; app time by category, not by app" | Play health declaration; special-access friction; surface work is paused until the brain gate |
| 7 | Browser extension (ADR 0012) | What the user is reading now | Install plus an in-extension toggle | Page text is external content | "Live while the extension is on; these sites are excluded" | Store review; paused with surface work |
| 8 | Mail read: Outlook first (Graph), Gmail after the security assessment | Deadlines and commitments that arrive by mail | OAuth consent to a restricted scope | The most hostile content there is; quarantine and taint | "Live: I read mail from the last 30 days to find deadlines" | Yearly assessment, the largest injection surface; only if users rank mail as a top job (ADR 0012, unchanged) |
| Never | Scraping, userbots, private APIs, cookie replay, Accessibility harvesting, SMS reading (ADR 0012), and notification listening for other apps' content (new, my design) | n/a | n/a | n/a | "I never read your messages, SMS, notifications or other apps" | Store removal, account bans, loss of trust |

Notes on the ranking.
- Rungs 0 to 2 need no third party and cover every domain; they are the product, not a fallback.
- Rung 1 is the direct answer to the founder's "ask the user to add it or tell it verbally and then work only from what the user provided".
  The rule that makes it honest: Sakha never fills a domain by inference; an inference is shown as a question ("it sounds like you are preparing for the Lok Sewa exam, is that right?") and is stored only on a yes.
- Rung 3 is the single connector worth its cost before the brain gate, because the planner cannot be evaluated against a real week without fixed commitments.
- Rung 4 comes before rung 5 because LinkedIn and CV import serve the Nepal early-career beachhead directly, while MCP servers serve users who already live in Notion or Todoist.
- Rungs 6 to 8 are surface or verification work and stay behind the gate.

Eval hooks (my design): each rung ships with an eval bar under ADR 0027.
Rung 1 needs a "does not assume" suite: given a life model with an empty domain, the planner must ask or state the gap, never invent.
Rungs 2 to 5 extend the injection suite with their carriers: export files, MCP tool descriptions, MCP results, calendar titles.

## 7. Guided import (my design)

Purpose: the user fetches their own data with the provider's own export tool, hands Sakha the file, and Sakha keeps only what the user confirms.

Flow.
1. Sakha offers an import only when a plan needs it, with one sentence of payoff and an honest time estimate ("LinkedIn sends the file within minutes; it works on a computer, not on the phone").
2. A step card shows the provider's exact menu path and the narrowest selection: LinkedIn "specific data files" (Positions, Education, Skills, Certifications); Takeout with only "My Activity" (YouTube, Search) in JSON; Meta export in JSON with only "Followers and following" and "Saved" and a date range; Netflix "Download all" for one profile.
3. The user uploads the zip or CSV through the existing capture endpoint; the bytes are sealed in the blob store with the user's key like any attachment (ADR 0025).
4. A parser runs server-side in the CPU-limited child process pattern used for web pages (`read_safely`), with limits on entry count, expanded size and nesting, and it reads only the files on its allow-list; unknown files are never opened.
5. The parser emits derived signals, not rows: "worked at X as Y from 2023 to 2025", "watched 212 videos about Python and data analysis in the last 90 days, most on weekday nights", "follows 40 accounts about design".
   Titles, bios and message text from the export are other people's words: they are counted and clustered but never passed to a model as instructions, and never stored as facts by themselves.
6. A review screen lists each signal with its evidence count and three buttons: keep, edit, drop.
7. Kept signals become facts with provenance `import:<provider>:<export date>` and "confirmed by you on <date>"; they carry a snapshot date and are never presented as current.
8. The raw file is deleted when the review ends, or after 7 days if the review is abandoned; only the confirmed facts and a parser version remain.
9. The coverage map gains a snapshot line with a "refresh" action that repeats the flow.

Rules.
- Local versus server parsing: server-side first, because the web and Android clients cannot unzip a multi-gigabyte Takeout archive reliably; the narrow selections above keep files to megabytes.
  A local parser in the desktop pill is a later option for users who will not upload.
- Third-party data: LinkedIn `Connections.csv`, Meta follower lists and every chat export contain other people.
  Default selections exclude them; a WhatsApp chat export is accepted one chat at a time, and only facts about the user's own commitments, dates and named relationships the user confirms are kept.
- Sensitivity: search history and chat exports are highly sensitive; derived facts from them stay out of compiled pages that enter every prompt (the existing rule for highly sensitive facts).
- Parsers are versioned modules with fixture files and a failure counter, as report 06 section 7 already asked; an unknown layout fails closed with "this export looks different from what I know; nothing was read".
- No import is ever required to use a feature.

Order of parsers: LinkedIn export and CV (career), then Takeout My Activity for YouTube (learning and interests), then Meta follows, then WhatsApp single chat, then Netflix, Goodreads, Kindle clippings on request.

## 8. The coverage map (my design)

One screen, and one tool the model can call, that states per life domain what Sakha can see.
Four states only.

| State | Meaning | Example line |
|---|---|---|
| Live | A connector reads it now | "Calendar: live, Google, 3 calendars, synced 09:10" |
| Snapshot | From an import or a shared item, with its date | "Career: from your LinkedIn export of 2026-10-01" |
| Told | From what the person said, with the last date | "Money: you told me your rent and stipend on 2026-09-28" |
| Not seen | Nothing | "Messages: I do not read WhatsApp, Viber or SMS, and I never will" |

Rules.
- Every domain is always listed, including the ones that will stay "not seen" by design.
- The planner receives the map as part of the stable prompt prefix, so that "I do not know your exam date" is a statement it can make from data and not a guess.
- An answer that depends on a snapshot older than a threshold says so in the answer.
- A "not seen" domain that a plan needs produces a question (rung 1), never an assumption.
- The map is derived from connector state and fact provenance; it is never written by hand, like compiled pages.

## 9. Risks and open questions

Risks.
- Google's MCP servers could reach general availability with easier terms and make our REST connector look dated; mitigation: keep Google behind the connector interface so the transport can change.
- Google billing above the daily thresholds "later in 2026": far above our scale, but per-user quotas (600 Calendar requests a minute) need per-user budgets as report 06 said.
- MCP tool drift and tool poisoning: a provider or an attacker in the provider's content changes what a tool appears to do; mitigation in section 1.4.
- Guided imports carry other people's data and hostile text; mitigation in section 7.
- The experimental share-receive in `expo-sharing` may change, and on iOS it rests on behaviour Apple does not support.
- Asking too much: rung 1 can feel like a form; mitigation: ask only when a plan needs the answer, one domain at a time.
- Gemini Personal Intelligence makes passive Google context a free commodity in Nepal; positioning should not promise it.

What I could not verify.
- OpenAI's own pages on apps, memory and Pulse (HTTP 403); ChatGPT rows rest on news reports.
- Calendar, Contacts and Tasks scope classes (the Calendar page no longer shows them; Contacts and Tasks were not re-opened).
- CASA prices on a lab's own page.
- Viber's bot fee on Viber's own page (HTTP 403).
- WhatsApp export caps and the India status of the WhatsApp assistant ban.
- Google Health API terms; TikTok export and portability regions; Reddit Data API terms; Klavis and Canva pages.
- Whether `PACKAGE_USAGE_STATS` or a notification listener needs a Play declaration.
- Takeout per-product file formats (ICS, MBOX, JSON options) and the Kindle, Goodreads, Samsung Notes and Apple Notes export details.
- Whether a third-party product may act as a client of GitHub's remote MCP server for its users.
- NRB open banking, still.

Questions only the founder can answer.
1. Is "never read notifications from other apps" a rule, as section 6 proposes, to be added to ADR 0012?
2. Is Google Calendar read worth bringing forward of the brain gate as an input to planner evals, given that surface work is paused?
3. Which long-tail tool do the first ADHD users actually keep tasks in: Todoist, Notion, Google Tasks, or paper? That decides the first MCP server.
4. Will Sakha accept WhatsApp chat exports at all, given that every one contains another person's messages?
5. How long may a raw import file live before deletion: end of review (my proposal), or longer for re-parsing?
6. Is a Viber bot channel worth about EUR 100 a month, if that fee is confirmed?
7. Do we want a Google Workspace account to join the Developer Preview Program and test the MCP servers privately, knowing they cannot ship?
8. Should the positioning say outright that Sakha does not read social media, messages or money, and make the coverage map a selling point?

## Sources

All accessed 2026-10-01.

MCP specification.
- https://modelcontextprotocol.io/specification/2026-07-28/changelog
- https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization
- https://modelcontextprotocol.io/specification/2026-07-28/server/tools
- https://modelcontextprotocol.io/specification/2026-07-28/client/elicitation
- https://blog.modelcontextprotocol.io/posts/2026-07-28/

Provider MCP servers.
- https://developers.google.com/workspace/guides/configure-mcp-servers
- https://developers.google.com/workspace/gmail/api/guides/configure-mcp-server
- https://developers.google.com/workspace/calendar/api/guides/configure-mcp-server
- https://developers.google.com/workspace/preview
- https://workspaceupdates.googleblog.com/2026/05/agent-tools-and-security-updates-for-workspace-developers.html
- https://developers.google.com/workspace/tools-safety
- https://learn.microsoft.com/en-us/microsoft-agent-365/tooling-servers-overview
- https://docs.slack.dev/ai/slack-mcp-server/
- https://developers.notion.com/docs/mcp
- https://developers.notion.com/guides/mcp/build-mcp-client
- https://developers.notion.com/guides/mcp/mcp-security-best-practices
- https://developer.todoist.com/api/v1/
- https://www.scalekit.com/blog/todoist-mcp-vs-api
- https://linear.app/docs/mcp
- https://docs.github.com/en/copilot/how-tos/provide-context/use-mcp/set-up-the-github-mcp-server
- https://support.atlassian.com/atlassian-rovo-mcp-server/docs/getting-started-with-the-atlassian-remote-mcp-server/
- https://help.dropbox.com/integrations/connect-dropbox-mcp-server
- https://docs.stripe.com/mcp
- https://www.canva.com/help/mcp-agent-setup/ (not opened, HTTP 403)
- https://mcpservers.org/remote-mcp-servers/spotify (search result only)
- https://zapier.com/mcp
- https://docs.zapier.com/mcp/home
- https://developer.android.com/ai/appfunctions
- https://www.heise.de/en/news/AI-for-iOS-MCP-for-Apple-Intelligence-on-the-way-10670566.html (search result only)

Google policy, scopes, quotas, exports.
- https://developers.google.com/workspace/gmail/api/auth/scopes
- https://developers.google.com/workspace/calendar/api/auth
- https://developers.google.com/identity/protocols/oauth2/production-readiness/restricted-scope-verification
- https://developers.google.com/workspace/workspace-api-user-data-developer-policy
- https://developers.google.com/workspace/calendar/api/guides/quota
- https://developers.google.com/workspace/gmail/api/reference/quota
- https://developers.google.com/workspace/keep/api/guides
- https://developers.google.com/data-portability/user-guide/overview
- https://developers.google.com/data-portability/docs/release-notes
- https://support.google.com/accounts/answer/14452558?hl=en
- https://support.google.com/accounts/answer/3024190?hl=en
- https://www.scalekit.com/blog/gmail-mcp-vs-api (search result only)
- https://www.switchlabs.dev/post/casa-tier-2-tier-3-security-review-providers-pricing-and-the-cheapest-option (search result only)
- https://deepstrike.io/blog/google-casa-security-assessment-2025 (search result only)

Android and Expo.
- https://support.google.com/googleplay/android-developer/answer/16558241?hl=en
- https://developer.android.com/health-and-fitness/health-connect/publish
- https://docs.expo.dev/versions/latest/sdk/sharing/

Other platforms and exports.
- https://docs.x.com/x-api/getting-started/pricing
- https://developer.spotify.com/documentation/web-api/concepts/quota-modes
- https://developers.tiktok.com/doc/data-portability-api-get-started
- https://www.linkedin.com/help/linkedin/answer/a1339364
- https://www.facebook.com/help/212802592074644
- https://help.netflix.com/en/node/101917
- https://readwise.io/api_deets
- https://help.goodreads.com/s/article/Does-Goodreads-support-the-use-of-APIs (search result only)
- https://www.samsung.com/us/support/answer/ANS10002404/ (search result only)
- https://respond.io/blog/whatsapp-general-purpose-chatbots-ban
- https://techcrunch.com/2026/03/05/meta-will-allow-rival-ai-chatbots-on-whatsapp-in-europe-but-for-a-fee/ (search result only)
- https://www.mosaicchats.com/blog/how-to-export-whatsapp-chat (search result only)
- https://respond.io/blog/viber-bot-pricing (search result only)
- https://developer.esewa.com.np/pages/Epay (search result only)
- https://khalti.com/payment-gateway/ (search result only)
- https://blog.khalti.com/tips/khalti-transaction-history/ (search result only)
- https://www.nepaldatabase.com/nepal-open-banking-guidelines-2026-what-banks-and-fintechs-need-to-know (search result only)
- https://sahha.ai/blog/fitbit-api-sunset-migration/ (search result only)

Aggregators.
- https://composio.dev/pricing
- https://docs.composio.dev/docs/custom-auth-configs
- https://nango.dev/pricing/
- https://nango.dev/docs/guides/platform/self-hosting
- https://github.com/NangoHQ/nango/blob/master/LICENSE
- https://pipedream.com/pricing
- https://x.com/pipedream/status/1996621666760405240 (search result only)
- https://www.arcade.dev/pricing
- https://github.com/Klavis-AI/klavis
- https://www.useparagon.com/pricing
- https://www.merge.dev/pricing

Competitors.
- https://gemini.google/overview/personal-intelligence/
- https://support.claude.com/en/articles/10166901-use-google-workspace-connectors
- https://support.microsoft.com/en-us/microsoft-copilot/connecting-microsoft-copilot-to-other-services
- https://support.apple.com/en-us/127893
- https://www.apple.com/newsroom/2026/09/siri-ai-a-profoundly-more-capable-and-personal-assistant-is-here/
- https://www.notion.com/help/notion-ai-connectors
- https://poke.com/privacy
- https://www.searchenginejournal.com/chatgpt-5-now-connects-to-gmail-calendar-and-contacts/553718/ (search result only)
- https://www.bleepingcomputer.com/news/artificial-intelligence/openai-rolls-out-gmail-calendar-and-contacts-integration-in-chatgpt/ (search result only)
- https://aiagentslist.com/agents/martin (search result only)
- https://www.cnbc.com/2025/12/05/meta-limitless-ai-wearable.html (search result only)
- https://techcrunch.com/2025/09/05/personalized-ai-companion-app-dot-is-shutting-down/ (search result only)
- https://techcrunch.com/2026/01/12/why-amazon-bought-bee-an-ai-wearable/ (search result only)
- https://www.jamaicaobserver.com/2026/02/11/always-listening-ai-pendants-debut-europe-skepticism/ (search result only)
