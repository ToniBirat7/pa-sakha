# 0020. Metadata-only GenAI tracing to Logfire EU; cost from the Postgres ledger

- Status: Accepted
- Date: 2026-09-26
- Deciders: founder

## Context

Issue #17 asks for OpenTelemetry GenAI spans and a cost-per-user-per-day view ([11-tracing-and-privacy.md](../research/11-tracing-and-privacy.md)).
Prompts and completions in traces would be plaintext copies outside per-user keys, escaping crypto-shred ([ADR 0017](0017-envelope-encryption-and-crypto-shred-scope.md)) and ZDR routing ([ADR 0009](0009-security-privacy-baseline.md)).
The OTel GenAI conventions are still in Development, make content opt-in, and recommend external storage for sensitive content ([semantic-conventions-genai](https://github.com/open-telemetry/semantic-conventions-genai), checked 2026-09-26).
Logfire deliberately does not scrub LLM messages, so vendor scrubbing is not a control ([Logfire scrubbing](https://pydantic.dev/docs/logfire/instrument/scrubbing/), checked 2026-09-26).
Even with `include_content=False`, Pydantic AI 2.50 still emits `gen_ai.input.messages`, `gen_ai.output.messages`, `pydantic_ai.all_messages` and full tool schemas (structure, not text), and the FastAPI instrumentation emits the raw path, full URL, client IP and user agent (measured 2026-09-26).

## Options considered

1. Full content traces to a SaaS with vendor scrubbing.
2. Full content traces to self-hosted Langfuse in Mumbai (about USD 75-200 per month, six services).
3. Metadata-only traces over plain OTLP to a SaaS; cost from our own ledger; consented content sealed in our own database.

## Decision

- Option 3, exporting to Pydantic Logfire in the EU region with 30-day retention.
- Two independent layers: Pydantic AI instrumentation with content, binary content and request parameters off; then an allowlist exporter that keeps only approved attribute keys, reduces exceptions to their type, and drops status text.
- Traces identify a user only by `users.telemetry_subject` (random UUIDv4), never `users.id` (UUIDv7 leaks sign-up time), email, IP or user agent.
- Cost per user per day comes from the `model_calls` ledger (ADR 0004) through the `usage_daily` view, which runs with the caller's privileges so row-level security applies.
- Plain OpenTelemetry SDK and OTLP/HTTP; no vendor SDK; switching backends is a change of `PA_SAKHA_OTLP_ENDPOINT`.
- Consented debugging (content sealed with the user's key, 7-day expiry, spans hold only a reference) is a separate feature, not tracing.
- Added 2026-09-29 (A-21): labels derived from content for online evals (for example "the person restated a fact Sakha already had", "plan item edited before accepting") may be computed in the request path and stored as booleans or counts on the person's own rows, under row-level security; they never become span attributes.

## Consequences

- Debugging a bad answer needs user consent or a synthetic reproduction.
- Deleting a user deletes the subject mapping; residual traces become unlinkable and expire within 30 days, the same window as backups.
- Every new span attribute needs an allowlist entry and canary coverage; unknown keys are dropped by default.
- Telemetry leaves South Asia for the EU; revisit (Grafana Cloud India, or Langfuse or SigNoz in Mumbai) if residency is required or spend passes about USD 150 per month.
