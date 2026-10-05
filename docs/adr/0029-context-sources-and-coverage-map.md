# 0029. Where context comes from: a source ladder, guided imports, and a coverage map

- Status: Accepted (2026-10-02, [A-40](../plan/open-questions.md))
- Date: 2026-10-01
- Deciders: founder
- Refines: [0012](0012-data-sources-and-connectors.md), [0025](0025-universal-capture-and-document-ingestion.md)

## Context

The founder asked how Sakha gets "all the context": social media, daily life, notes, what a person watches, career plans, learning, searches; through the tools and Model Context Protocol (MCP) servers providers give; "or if not, asking the user to add or tell verbally everything and then decide what the user provided and continue accordingly" (2026-10-01).

What was checked ([report 17](../research/17-context-sources-2026.md), 2026-10-01, a delta on [report 06](../research/06-connectors-and-data.md)):

- ADR 0012's core finding holds: from Nepal there is still no official route to watch history, search history, personal social accounts, messages or bank activity.
  Google's Data Portability API covers the EU, Switzerland and the UK only ([Google](https://support.google.com/accounts/answer/14452558)).
- MCP is not a shortcut to Google data: Google's Workspace MCP servers are a developer preview that may not ship in public applications, and they use our own OAuth client with the same sensitive and restricted scopes ([Google Workspace MCP](https://developers.google.com/workspace/guides/configure-mcp-servers)).
- Remote MCP servers that any client may connect to exist for Notion, Todoist, Linear, Atlassian, Stripe and Dropbox; Slack and Microsoft's are closed to a product like ours (report 17 section 1.2).
- The MCP specification is at revision 2026-07-28: stateless, client id metadata documents in place of dynamic client registration, sampling deprecated, tool annotations untrusted ([changelog](https://modelcontextprotocol.io/specification/2026-07-28/changelog), verified 2026-10-01).
- Self-hosted Nango, named in ADR 0012, no longer covers tools or syncs in its free edition and is under the Elastic License 2.0 ([Nango](https://nango.dev/docs/guides/platform/self-hosting)).
- Products that claim to know a person's whole life read mail, calendar, files and contacts plus their own chat memory; none shows what it does not see (report 17 section 5).
- Third-party tools are where agent attacks land: poisoned tool descriptions, changed tool definitions, injected results ([report 19 section 4.2](../research/19-agent-state-and-production.md)).
  ADR 0010 forbids third-party tools today, and the Guard is missing five things before that can change (report 19 section 4.4).

## Options considered

1. Chase passive context (history, feeds, messages) through aggregators, an extension and device signals now: the routes are closed, forbidden or expensive, and every one adds an injection surface before the brain is proven.
2. Conversation only: honest, but it ignores what a person can hand over in a minute (a calendar, a CV, an export).
3. A ladder ordered by value to the plan over cost and risk, where asking is a rung of its own and the product says what it sees and does not see.

## Decision

Option 3, in this order (report 17 section 6):

| Rung | Source | State |
|---|---|---|
| 0 | Conversation, dumps, rituals | Built |
| 1 | Guided questions per life area, each answer shown back before it is kept ([ADR 0028](0028-questions-instead-of-guesses.md)) | Built: one card with the morning plan, about one empty area (2026-10-05) |
| 2 | One item at a time: share, upload, link, screenshot (ADR 0025) | Text, PDF, Word, links built; images wait for the vision tier |
| 3 | Google Calendar, read, our own OAuth client | Built against the fake; live needs verification (#19) |
| 4 | Guided imports of the person's own exports: CV and LinkedIn first, then YouTube and search activity from Takeout | Next after rung 1 |
| 5 | Open MCP servers (Todoist, Notion), on request, no copy kept | After the brain gate, and after the Guard changes below |
| 6 to 8 | Android signals (sleep, steps, app time), the browser extension, mail | After the brain gate; mail last and only if people rank it a top job |
| Never | Scraping, userbots, private APIs, cookie replay, Accessibility harvesting, SMS reading (ADR 0012), and reading other apps' notifications (new) | |

Rules that go with it:

- Sakha never fills a life area by inference.
  A guess is put as a question and kept only on a yes.
- A guided import keeps signals, not rows: the person exports the file with the provider's own tool, Sakha reads only the files on an allow-list in the limited child process used for web pages, shows each derived signal with its evidence, and keeps what the person confirms, dated as a snapshot.
  The raw file is deleted when the review ends, or after seven days.
- A coverage map, compiled like the pages and never written by hand, states for every life area one of four things: live (a connector reads it), snapshot (from an import or shared item, with its date), told (from what the person said, with the date), or not seen.
  Areas that will stay unseen by design are listed too.
  The planner gets the map, so "I do not know that" is a statement from data.
- No aggregator (Composio, Nango, Pipedream, Arcade) for now: each would hold the person's tokens or content.
- Third-party MCP tools stay forbidden through Phase B.
  Before any is added the Guard needs: taint that outlives a turn, the tool description inside the pinned hash, remote reads treated as sending data out, our own tier per tool whatever the server declares, and typed readers for results (report 19 section 4.4).
- Sakha as an MCP server for the person's other assistants is a separate decision ([open questions](../plan/open-questions.md) Q-40).

## As built (2026-10-01)

The coverage map's first version: `pa_sakha_core.coverage`, `GET /v1/memory/coverage`, a section on the web and Android memory screens and the read-only `what_sakha_sees` tool.
Its areas come from structure (calendar, files and pages, goals, routines, tasks, people) and from the life area a fact about the person carries: work, learning, health, money, home, relationships, community, interests, or other ([report 22 section 1](../research/22-life-areas-and-extraction-schema.md)).
Home is the place and the household; relationships is the person's own ties and duties; community is faith, festivals and groups.
The chat's remember tool labels a fact with one of the nine; a fact without a label, or one that fits none, counts under "About you".
Health, money and faith lines give a count and nothing else.
Facts read from captures are filed by a small call of their own on the decider tier, right after extraction on the memory queue (`pa_sakha_core.memory.areas`): up to twenty of the person's unfiled facts a call, what the fact is about said before the area, the definitions in the instructions, and a fact the model cannot place filed as "other" so it is asked about once.
It is best effort: with no model free the facts wait for the next capture.
The label was first tried as a field of the extraction call and taken out; a later trial showed no cost a single run can see (0.913 without it, 0.90 with), so it stays out for the schema reasons in [report 22 section 2.2](../research/22-life-areas-and-extraction-schema.md), not for precision.
First measurement of the filing (`gate --suite areas`, 144 synthetic facts written by one labeller, one trial): 137 right, 0.97 in English and 0.93 in romanised Nepali.
Whether nine is the right list is the founder's ([open questions](../plan/open-questions.md) Q-45).
The planner does not get the map in its prompt; chat reads it through the tool.
The morning plan's model call only picks among the person's real items, so the map has nothing to change there.
Since 2026-10-05 the morning plan brings at most one question card about a life area memory holds nothing about (`questions.ask_about_area`).
The question and its answers are written in code and the area is picked by code: work, home, relationships, learning, interests, in that order.
Health, money and faith are never asked about by a card, since a fact of those kinds is not kept from one tap ([A-39](../plan/open-questions.md)).
Nothing is asked while a fact is unfiled, while three cards wait, about an area answered or skipped before, within thirty days of a card that ran out unseen, or within a day of a crisis.
Each card is written three ways, English, Nepali in Devanagari and Nepali in Latin letters, and shown in the way the person last wrote; the Nepali is the founder's ([A-59](../plan/open-questions.md)).
Whether the turn the answer starts keeps the fact has a case in the trajectories suite, in English and in romanised Nepali: both passed in two live trials (2026-10-05), the second with the area the fact is filed under graded as well; a first reading and not a bar.
Chat is also told, in one sentence after the person's message, which life areas memory holds no fact about (`chat.not_told`, counts only): without it a request that leaned on an empty area cost three lookups before Sakha said so, and with it one or two requests a turn (26 requests over the eight gap cases before, 8 and 15 on two runs after, single runs).
The sentence is left out while any of the person's facts is not yet filed under an area.
The trajectories suite has the first "does not assume" cases: four requests that lean on an area a new user never spoke about, where asking or saying so passes and a made-up figure fails.

## Consequences

- The product's promise changes from "knows your whole life" to "knows what you told it and what you handed it, and says which is which".
  Gemini's personal context already reads Gmail, Photos, Search and YouTube in Nepal ([Gemini](https://gemini.google/overview/personal-intelligence)); Sakha does not compete on passive Google history.
- Personalization is slower and costs the person answers; question fatigue is the risk, so questions come one area at a time and only when a plan needs them.
- Each rung ships with an eval: a "does not assume" suite for rung 1 (an empty area must produce a question or a stated gap, never an invention), and the injection suite extended with each new carrier (export files, tool descriptions, tool results).
- ADR 0012's "self-hosted Nango" line no longer holds; its "never" list gains notification reading.

## Founder decisions (2026-10-02)

A-40: accepted.
No third-party chat exports; a raw import file is deleted when its review ends; our own MCP server comes after Phase B and never serves highly sensitive facts; the positioning says outright that Sakha does not passively read social feeds or bank data.
A-45: the nine life areas stand, and faith and community is counted and never named on the coverage map.
Source: [open questions](../plan/open-questions.md), Answered.
