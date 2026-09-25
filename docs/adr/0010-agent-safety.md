# 0010. Agent safety: plan-then-execute with provenance, deterministic policy, HITL tiers, first-party connectors

- Status: Accepted
- Date: 2026-09-25
- Deciders: founder

## Context

Sakha has the lethal trifecta by design: private data, untrusted content (email, web, invites), and the ability to act externally ([07 section 5](../research/07-privacy-legal-safety.md)).
Filters alone do not stop prompt injection; MCP tool poisoning succeeds 36.5% of the time on average in MCPTox ([04 section 6.2](../research/04-llm-and-agent-stack.md)).
One public incident ("Sakha emailed my boss something I did not write") could end the brand.

## Decision

- Plan-then-execute: the planner sees only the user's request and trusted memory; untrusted content goes through a quarantined reader with no tools that returns typed fields tagged `untrusted`.
- A deterministic policy engine (not an LLM) checks every side-effecting call for tier, taint, sink and budget.
- Tiers: read-only autonomous; reversible writes on the user's own data with undo; any send, share, purchase, delete or first contact with a new person needs per-action approval showing the exact recipient and content; no blanket "always allow" for new recipients.
- Least privilege per session: a summarizing session has no send tool.
- First-party connectors only in v1; tool schemas pinned by hash; no user-installed MCP servers.
- Remote images and links in agent output are not auto-rendered.
- Append-only audit log of every side-effecting call with argument provenance, approver and model.
- Injection and memory-poisoning suites run in CI; model changes re-run safety evals.

## Consequences

- Some flows need an extra tap; that is the product, not friction to optimize away.
- Tool implementations must declare their tier and sinks.
