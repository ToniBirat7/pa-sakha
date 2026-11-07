# 0028. Sakha asks instead of guessing: questions as stored cards

- Status: Accepted (2026-10-02, [A-39](../plan/open-questions.md))
- Date: 2026-10-01
- Deciders: founder
- Refines: [0010](0010-agent-safety.md), [0024](0024-life-model-and-goal-hierarchy.md)

## Context

The founder: "we can't assume, we have to be sure and honest system and agentic pipeline that asks questions to choose just like Claude Code does, the UI and all" (2026-10-01).
Until now a question from Sakha was a sentence in a reply: nothing stored it, nothing offered answers, and nothing stopped the model from guessing instead.
The plan already limits asking to one question a turn and three a day outside rituals (B5), but only as an intention.

What the evidence says ([report 18](../research/18-asking-and-honesty.md), checked 2026-10-01):

- Shipped agents converged on one shape: one to four questions, each with a short header, two to four answers to pick from, several answers where the question allows, and free text as one more answer ([Claude Code user input](https://code.claude.com/docs/en/agent-sdk/user-input)).
- The Model Context Protocol restricts a form question to flat fields and forbids asking for secrets in it; declining and dismissing are separate answers ([MCP elicitation, 2025-11-25](https://modelcontextprotocol.io/specification/2025-11-25/client/elicitation); in revision 2026-07-28 the same request travels inside a retried call, [changelog](https://modelcontextprotocol.io/specification/2026-07-28/changelog)).
- Models do not hold a question budget by themselves: some over-ask in about half of sessions and others never ask, and what a model says it will do and the tool it calls agree only part of the time (report 18 section 3.1).
  So the budget belongs in code.
- A question is worth most before the work starts; asked late it can be worse than not asking (report 18 section 3.1).
- The first or "recommended" answer acts as a default (report 18 section 3.3), so order must not carry a preference Sakha cannot back with a fact.
- An answer picked from choices the model wrote is an endorsement of the model's words, and those words may have been steered by content the person did not write (ADR 0006, 0010).

## Options considered

1. Keep questions as text in replies: nothing to build, but no choices, no budget, no record, and no way to tell a guess from a question in an eval.
2. Pause the turn inside the agent framework (deferred tools) and resume it when the person answers: exact resume, but the paused state would have to be stored, and the framework's durable form keeps model and tool output unsealed ([report 19 section 1.3](../research/19-agent-state-and-production.md)).
3. A question is a stored, sealed row asked through a guarded tool; the turn ends; the answer becomes the person's next message and starts an ordinary turn.

## Decision

Option 3.

- A question is a row in `questions`: a header, one question, two to four answers, whether several may hold, and the answer given, all sealed; its status (open, answered, skipped, expired), whether the turn had read someone else's words (`tainted`), and its times are in the clear.
  It expires after three days.
- The model asks through the `ask_user` tool, of a new tier `ask`: allowed without approval, since a question changes nothing of the person's; denied in crisis mode; not counted as an action.
- Held by code, not by the prompt: one question a turn; at most three waiting at once; never the same question twice; answers must differ; never a password, a PIN or a code.
- Every card takes "something else" in the person's own words, and can be skipped.
- An answer is claimed once, whichever device sends it, and enters the conversation as the person's next message, so the next turn works from what they said.
- A question asked after untrusted content entered the turn says so on its card, and the turn its answer starts is tainted: nothing is written from it without approval.
- Answers are offered in no order of preference; Sakha marks none as recommended.
- The eval suite counts a question on a clear request as a failure, and a guess on an unclear one as a failure (S7; first cases in the trajectories suite).

Not decided here, and left for the founder ([open questions](../plan/open-questions.md) Q-39): whether a tapped answer is enough to confirm a health or money fact, whether one sheet may approve several suggested steps, the daily budget outside chat, and whether a question's text may show in a notification.

## Consequences

- "Sakha asked" is now a fact in the database, so over-asking and guessing are both measurable.
- A turn never waits inside a process for a person: nothing to resume, nothing unsealed to store.
  The cost is that the next turn re-reads the conversation instead of continuing mid-plan.
- Questions raised by code (an ambiguous capture, a fact to confirm, a connector consent) can use the same row and card later; the evening "is this right?" message and the goal-step cards are the first candidates.
- A second surface for the person to clear: questions and approvals should share one inbox on every client ([report 20 section 7](../research/20-client-software-2026.md)).
- Picked answers are words the model wrote; until answers carry a typed outcome, what they cause is still decided by the next turn's model, behind the same guard as any turn.

## As built (2026-10-01)

Migration 0025, `pa_sakha_core.questions`, the `ask` tier in the policy engine, `GET /v1/questions` and `POST /v1/questions/answers`, the card on the web and Android chat screens, and three clarify scenarios in the trajectories suite.
Since then: `GET /v1/inbox` and the "Needs you" strip on the web and Android Today screens.
Since 2026-10-08: a consequence line per answer, "Not now" (A-60), the evening's facts as one card kept with a tap, and the card in the desktop pill (keys 1 to 4, o for other words, Enter to answer, Escape for "Not now").
Since 2026-11-07 (A-107, [report 53](../research/53-zero-miss-extraction.md) section 4): a stretch read into memory (a dump, chat or Talk) that left facts pending or in conflict raises the same card at once, in the language the stretch was said in (`questions.CONFIRM_CARDS`, three ways, written in code), one at a time and at most three a day (`questions.ask_after_stretch`); a health or money fact is never offered by tap (A-61), and an unchosen fact stays pending for the evening's card.
Not built yet: push.
Since 2026-10-05 one kind of question is raised by code and not by a model: the life-area card that comes with the morning plan ([ADR 0029](0029-context-sources-and-coverage-map.md)).
The language of a reply to a card's answer is read from the answer alone, not from Sakha's own question.

## Founder decisions (2026-10-02)

A-39: accepted with the cautious defaults.
A tap confirms a preference; a health or money fact needs a typed or otherwise deliberate confirmation.
One question a turn, three a day outside chat and rituals.
A lock-screen notification says only "Sakha has a question".
Batch approval of goal steps was not answered, so steps stay one card each.
Source: [open questions](../plan/open-questions.md), Answered.
