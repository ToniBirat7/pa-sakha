# 0005. Backend: Python, FastAPI, Pydantic AI, DBOS on Postgres

- Status: Accepted
- Date: 2026-09-25
- Deciders: founder

## Context

The hardest problems (memory quality, retrieval, evals, voice agents) have Python-first ecosystems ([04 section 4.4](../research/04-llm-and-agent-stack.md)).
Rituals, consolidation, connector sync and approvals are long-running and must survive deploys without repeating paid LLM calls.
The founder already runs this stack in IdeaBin (IdeaBin ADR 0001), so tooling and knowledge transfer.
The Antigravity actor mesh plus LangGraph is overbuilt for year one ([04 section 4.5](../research/04-llm-and-agent-stack.md)).

## Options considered

1. Python: FastAPI + Pydantic AI + DBOS on Postgres; OpenAPI to a generated TypeScript client.
2. TypeScript end to end: Hono + Mastra or Vercel AI SDK + Inngest or Restate.
3. LangGraph + Temporal.

## Decision

Option 1.
- One deployable (`services/api`) runs FastAPI and DBOS workflows; the voice agent is a separate service.
- Agents are Pydantic AI with our own thin orchestration; LangGraph is the fallback.
- Durable execution is DBOS on the application Postgres; Temporal is the upgrade path.
- Strict typing (pyright), ruff, pytest; clients use a generated API client only.
- The Claude Agent SDK may run the nightly vault-compilation job in a sandbox, off the realtime path.

## Consequences

- One database to operate for app data, memory and workflow state.
- Three languages in the repo (Python, TypeScript, Rust in the desktop shell).
- Watch DBOS limits on workflow volume and payload size as users grow.
