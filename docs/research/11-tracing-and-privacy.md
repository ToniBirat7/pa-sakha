# 11 - GenAI tracing, cost per user, and privacy

Research date: 2026-09-26.
Scope: how to implement [#17](https://github.com/ToniBirat7/pa-sakha/issues/17) (OpenTelemetry GenAI tracing and a cost-per-user-per-day dashboard) without breaking [ADR 0009](../adr/0009-security-privacy-baseline.md) and [ADR 0017](../adr/0017-envelope-encryption-and-crypto-shred-scope.md).
Builds on [04 section 8](04-llm-and-agent-stack.md).
Every external fact carries a source and the check date 2026-09-26 unless marked otherwise; "(unverified)" means no primary source confirmed it.
Some vendor pages were read through an automated fetcher that summarises; re-check prices before signing anything.

## 0. TL;DR

- The core tension is real: a trace that carries prompts and completions is a plaintext copy of user content outside our per-user keys, so crypto-shred cannot reach it and ZDR routing is bypassed at the observability hop.
- The OTel GenAI conventions agree: content attributes are Opt-In, instrumentations must not capture content by default, and production should store content externally with a reference on the span.
- Decision proposed: traces carry metadata only (tier, model, tokens, cost, latency, ZDR flag, random telemetry subject id), enforced by `include_content=False` plus a fail-closed attribute allowlist in our exporter.
- Cost per user per day comes from our own Postgres usage ledger, not from traces; traces are for debugging and latency, the ledger is for money and budgets.
- Backend now: Pydantic Logfire (EU region, free tier) over plain OTLP; switch to Grafana Cloud's Mumbai region or self-hosted Langfuse by changing an endpoint.
- Consented debug capture writes content to our own Postgres, sealed with the user's key, with a short TTL; the trace only holds a reference id.

## 1. OpenTelemetry GenAI semantic conventions

### 1.1 Status

- The GenAI conventions live in their own repository, `open-telemetry/semantic-conventions-genai` (Apache-2.0, last push 2026-09-26), which covers spans, metrics, events, MCP and provider specifics ([GitHub](https://github.com/open-telemetry/semantic-conventions-genai), 2026-09-26).
- The spans document is marked **Status: Development**, and every `gen_ai.*` attribute is badged Development; only borrowed attributes such as `error.type` and `server.address` are Stable ([gen-ai-spans.md](https://github.com/open-telemetry/semantic-conventions-genai/blob/main/docs/gen-ai/gen-ai-spans.md), 2026-09-26).
- The repository publishes no releases or tags yet, so pin by instrumentation version, not by a semconv release (`gh api repos/open-telemetry/semantic-conventions-genai/releases` returned an empty list, 2026-09-26).
- The old page on opentelemetry.io now only says the conventions "have moved" to that repository ([opentelemetry.io](https://opentelemetry.io/docs/specs/semconv/gen-ai/gen-ai-spans/), 2026-09-26).
- The Python helper `opentelemetry-util-genai` is 1.2b0, Development Status Beta ([PyPI](https://pypi.org/project/opentelemetry-util-genai/), 2026-09-26); `opentelemetry-sdk` is 1.45.0, Stable ([PyPI](https://pypi.org/project/opentelemetry-sdk/), 2026-09-26).

### 1.2 Attributes we need (inference span)

All from [gen-ai-spans.md](https://github.com/open-telemetry/semantic-conventions-genai/blob/main/docs/gen-ai/gen-ai-spans.md) (2026-09-26):
- Required: `gen_ai.operation.name` (`chat`, `generate_content`, ...), `gen_ai.provider.name`.
- Model: `gen_ai.request.model` (conditionally required), `gen_ai.response.model` (recommended).
- Tokens: `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.usage.cache_read.input_tokens`, `gen_ai.usage.cache_write.input_tokens`, `gen_ai.usage.reasoning.output_tokens`, plus audio, image and text splits.
- Other useful metadata: `gen_ai.conversation.id`, `gen_ai.response.finish_reasons`, `gen_ai.response.time_to_first_chunk`, `gen_ai.request.reasoning.level`, `gen_ai.prompt.name` and `gen_ai.prompt.version`.
- Cost: the span conventions define **no cost attribute**; a grep of the spans document and the attribute registry for "cost" finds nothing (2026-09-26).
- Vendors fill the gap themselves: Pydantic AI records an `operation.cost` histogram in USD when a price is known ([Pydantic AI Logfire docs](https://pydantic.dev/docs/ai/integrations/logfire/), 2026-09-26), and Langfuse reads `gen_ai.usage.cost` or infers cost from its model price table ([Langfuse OTel](https://langfuse.com/integrations/native/opentelemetry), [Langfuse cost tracking](https://langfuse.com/docs/observability/features/token-and-cost-tracking), 2026-09-26).
- Consequence for us: record cost under our own namespace (`pasakha.cost_usd`), computed from the model registry (ADR 0004), and do not depend on a vendor price table.

### 1.3 Content capture

- Content attributes are all **Opt-In**: `gen_ai.input.messages`, `gen_ai.output.messages`, `gen_ai.system_instructions`, `gen_ai.tool.definitions`, `gen_ai.prompt.variable`, `gen_ai.retrieval.query.text`, `gen_ai.retrieval.documents`, `gen_ai.memory.query.text` ([gen-ai-spans.md](https://github.com/open-telemetry/semantic-conventions-genai/blob/main/docs/gen-ai/gen-ai-spans.md), 2026-09-26).
- The spec says instrumentations "SHOULD NOT capture them by default, but SHOULD provide an option for users to opt in" (same source).
- It lists three patterns: default no content; content on span attributes, "best suited" where privacy rules do not apply "for example, in pre-production"; and content in external storage with references on the span, "recommended in production environments where ... sensitive data needs to be handled securely" (same source).
- The spec allows an in-process upload hook that receives the messages and the span and "SHOULD be able to enrich and modify" the span (same source).
- In Python contrib, `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT` takes `NO_CONTENT` (default), `SPAN_ONLY`, `EVENT_ONLY` or `SPAN_AND_EVENT`, and experimental features need `OTEL_SEMCONV_STABILITY_OPT_IN=gen_ai_latest_experimental` ([util-genai README](https://github.com/open-telemetry/opentelemetry-python-contrib/blob/main/util/opentelemetry-util-genai/README.rst), 2026-09-26).
- Pydantic AI does not use that variable; it has `InstrumentationSettings(include_content=..., include_binary_content=..., include_model_request_parameters=..., version=...)`, where `include_content=False` also drops tool arguments and results, and semconv version 5 is the default, 6 is opt-in, 2-4 are deprecated ([Pydantic AI Logfire docs](https://pydantic.dev/docs/ai/integrations/logfire/), 2026-09-26).
- Pydantic AI can export to any OTLP backend with `OTEL_EXPORTER_OTLP_ENDPOINT` and `logfire.configure(send_to_logfire=False)` (same source); `pydantic-ai-slim` is 2.51.0, MIT ([PyPI](https://pypi.org/project/pydantic-ai-slim/), 2026-09-26).

## 2. Pydantic Logfire

- Plans ([pydantic.dev/pricing](https://pydantic.dev/pricing), 2026-09-26):

| Plan | Price | Included | Overage | Retention |
|---|---|---|---|---|
| Personal | $0 | 10M records/month, 1 seat, 3 projects | none | 30 days |
| Team | $49/month | 10M records, 5 seats | $2 per 1M records | 30 days |
| Growth | $249/month | unlimited seats and projects, boilerplate BAA | $2 per 1M (unverified for Growth) | up to 90 days |
| Enterprise | custom | custom DPAs, SLAs | custom | custom, multi-year |

- Regions: US on GCP `us-east4` (Virginia) and EU on GCP `europe-west4` (Netherlands); no Asia region; Enterprise Dedicated can run in any GCP region ([data regions](https://pydantic.dev/docs/logfire/manage/data-regions/), [pricing](https://pydantic.dev/pricing), 2026-09-26).
- Compliance: "Logfire is SOC2 Type II certified", HIPAA with a BAA (boilerplate on Growth), GDPR, EU region ([compliance](https://pydantic.dev/docs/logfire/deploy/compliance/), 2026-09-26); a Data Processing Addendum is incorporated into the Logfire terms ([DPA](https://pydantic.dev/legal/data-processing-addendum), 2026-09-26); whether it includes SCCs was not checked (unverified).
- Scrubbing runs in the SDK before export, with default patterns (password, secret, api_key, auth, session, cookie, jwt, ssn, ...), `extra_patterns` and a callback ([scrubbing](https://pydantic.dev/docs/logfire/instrument/scrubbing/), 2026-09-26).
- Critical limit: scrubbing is deliberately disabled for LLM message attributes, and the docs recommend excluding message content entirely instead (same source).
- License: the `logfire` SDK is MIT, 5.1.1 ([PyPI](https://pypi.org/project/logfire/), 2026-09-26); the README states the server "is closed source" and can be self-hosted only with an enterprise license ([pydantic/logfire README](https://github.com/pydantic/logfire), 2026-09-26).
- Logfire accepts plain OTLP over HTTP/protobuf with `OTEL_EXPORTER_OTLP_HEADERS='Authorization=<write token>'` and `https://logfire-eu.pydantic.dev` for the EU region ([alternative clients](https://pydantic.dev/docs/logfire/guides/alternative-clients/), 2026-09-26), so we need no vendor SDK.

## 3. Langfuse

- The current server is v4 (latest release v4.46.0, 2026-09-25), not v3 ([GitHub releases](https://github.com/langfuse/langfuse/releases), [self-hosting](https://langfuse.com/self-hosting), 2026-09-26).
- ClickHouse acquired Langfuse on 2026-01-16; Langfuse says it stays open source and self-hostable ([ClickHouse blog](https://clickhouse.com/blog/clickhouse-acquires-langfuse-open-source-llm-observability), [Langfuse blog](https://langfuse.com/blog/joining-clickhouse), 2026-09-26).
- License: everything outside `ee/`, `web/src/ee/` and `worker/src/ee/` is MIT; those directories use a commercial license ([LICENSE](https://github.com/langfuse/langfuse/blob/main/LICENSE), 2026-09-26).
- EE-only for self-host includes organisation creators, instance management API, UI customisation ([self-hosting](https://langfuse.com/self-hosting), 2026-09-26) and, importantly, the **data retention** feature ([data retention](https://langfuse.com/docs/administration/data-retention), 2026-09-26); on MIT we would need our own ClickHouse TTL or a delete job.
- Components: web and worker containers, Postgres, ClickHouse, Redis or Valkey, and S3-compatible blob storage ([self-hosting](https://langfuse.com/self-hosting), 2026-09-26).
- Minimum production sizes: web 2 CPU/4 GiB, worker 2/4, Postgres 2/4, Redis 1/1.5, ClickHouse 2/8 ([scaling](https://langfuse.com/self-hosting/configuration/scaling), 2026-09-26).
- A single VM needs "at least 4 cores and 16 GiB of memory, e.g. a t3.xlarge" and 100 GiB disk, and Docker Compose "lacks high-availability, scaling capabilities, and backup functionality" ([docker compose](https://langfuse.com/self-hosting/deployment/docker-compose), 2026-09-26).
- Ingestion: OTLP over HTTP (JSON or protobuf) at `/api/public/otel`, no gRPC; it maps `user.id` and `session.id` to trace user and session ([Langfuse OTel](https://langfuse.com/integrations/native/opentelemetry), 2026-09-26).
- Masking is client-side only (`mask_otel_spans` in the Python SDK or an OTel Collector processor); there is no server-side masking ([masking](https://langfuse.com/docs/observability/features/masking), 2026-09-26).
- Cloud: Hobby free 50k units and 30 days; Core $29 with 100k units and 90 days; Pro $199 with 3 years, SOC2 and ISO27001 reports; Enterprise $2,499; overage $8 per 100k units falling to $6; regions US, EU or Japan, plus HIPAA on Enterprise; no India region ([pricing](https://langfuse.com/pricing), 2026-09-26).

### 3.1 Rough AWS Mumbai cost for self-hosted Langfuse

On-demand Linux prices in ap-south-1 from the AWS price list published 2026-09-25 ([AWS pricing JSON](https://b0.p.awsstatic.com/pricing/2.0/meteredUnitMaps/ec2/USD/current/ec2-ondemand-without-sec-sel/Asia%20Pacific%20(Mumbai)/Linux/index.json), 2026-09-26): t4g.xlarge $0.0896/h, t3.xlarge $0.1792/h, m7g.large $0.0583/h, t4g.medium $0.0224/h.
- Minimal single VM (Compose, not HA): t4g.xlarge about $65/month, plus 100 GiB gp3 about $9 (Mumbai gp3 price unverified), S3 and snapshots a few dollars: **about $75-80/month**, plus ClickHouse upgrades and backups done by hand.
- Split along Langfuse's minimums (two t4g.medium for web and worker, m7g.large for ClickHouse, small RDS Postgres and ElastiCache): **roughly $150-200/month** (RDS and ElastiCache prices not fetched, estimate).
- For comparison, Logfire's free tier costs $0 and Team costs $49 at up to 10M records.

## 4. Alternatives

| Option | OTLP in | Region fit | Cost | License and notes |
|---|---|---|---|---|
| Arize Phoenix 20.16.0 | yes (OTel native) | self-host in Mumbai; SQLite or Postgres 14+ | infra only | Elastic License 2.0 ([PyPI](https://pypi.org/project/arize-phoenix/), [LICENSE](https://github.com/Arize-ai/phoenix/blob/main/LICENSE), [architecture](https://arize.com/docs/phoenix/self-hosting/architecture), 2026-09-26); ADR 0014 bans Elastic in shipped code and an internal tool would still need an ADR |
| Grafana Cloud (Tempo) | yes | has an India region on AWS `ap-south-1` ([regions](https://grafana.com/docs/grafana-cloud/security-and-account-management/regional-availability/), 2026-09-26); free-tier availability there unverified | Free: 50 GB traces, 14-day retention; Pro $19/month then $0.05 process + $0.40 write + $0.10 retain per GB ([pricing](https://grafana.com/pricing/), 2026-09-26) | SaaS; generic trace UI, cost dashboards via TraceQL or metrics |
| AWS CloudWatch / X-Ray | yes, `https://xray.<region>.amazonaws.com/v1/traces`, HTTP only, SigV4 ([OTLP endpoints](https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/CloudWatch-OTLPEndpoint.html), 2026-09-26) | in ap-south-1, same IAM and KMS | span ingest $0.35/GB, indexed spans $0.75 per million, 100k traces free ([pricing](https://aws.amazon.com/cloudwatch/pricing/), 2026-09-26; US figures, Mumbai unverified) | Weak LLM UI; 200 KB span limit |
| SigNoz | yes | Cloud has US, EU and India regions | Cloud from $49/month, $0.30/GB traces, 15-day retention ([pricing](https://signoz.io/pricing/), 2026-09-26) | Core MIT, `ee/` commercial ([LICENSE](https://github.com/SigNoz/signoz/blob/main/LICENSE), 2026-09-26); self-host needs ClickHouse like Langfuse |
| OTel Collector in front of any of these | yes | runs in our VPC | one small container | `redactionprocessor` deletes attributes not on `allowed_keys` ("designed to fail closed"), beta for traces ([README](https://github.com/open-telemetry/opentelemetry-collector-contrib/tree/main/processor/redactionprocessor), 2026-09-26) |

## 5. Privacy analysis

- A trace vendor holding prompts is a second copy of user content under the vendor's key, not the user's DEK; deleting `user_keys` does not touch it, so ADR 0017's "deletion complete after the backup window" claim would be false for up to the vendor's retention (30 days to 3 years above).
- The ZDR guarantee in ADR 0009 is about the LLM hop; exporting the same text to an observability SaaS reintroduces retention the user was promised we avoid.
- Vendor scrubbing does not save us: Logfire skips LLM messages by design (section 2) and Langfuse masks only client-side (section 3), so the only reliable control is never emitting content.
- Non-content leaks to close as well: exception messages (Pydantic `ValidationError` echoes `input_value`), HTTP URLs and query strings, SQL parameters, log message bodies, client IPs and user agents.
- A pseudonymous id is still personal data for us: GDPR Recital 26 says pseudonymised data "which could be attributed to a natural person by the use of additional information should be considered to be information on an identifiable natural person" ([Recital 26](https://gdpr-info.eu/recitals/no-26/), 2026-09-26).
- For a recipient that cannot re-identify, the CJEU held on 2025-09-04 in EDPS v SRB (C-413/23 P) that such data may not be personal data ([Curia press release](https://curia.europa.eu/site/upload/docs/application/pdf/2025-09/cp250107en.pdf), [FPF analysis](https://fpf.org/blog/rethinking-personal-data-the-cjeus-contextual-turn-in-edps-vs-srb/), 2026-09-26); this lowers the risk at the vendor but we still sign the DPA.
- India's DPDP Act defines personal data as data "about an individual who is identifiable by or in relation to such data" (s. 2(t)) ([DPDPA text](https://www.dpdpa.com/dpdpa2023/chapter-1/section2.html), 2026-09-26), and cross-border transfer is allowed unless a country is blacklisted ([07 section 1.2](07-privacy-legal-safety.md)).
- So: a random, unlinkable telemetry subject id in traces is acceptable under GDPR and DPDP with a DPA; the raw `user_id`, email, name, phone or IP is not needed and is not sent.
- `user_id` is UUIDv7 (ADR 0017), which embeds the account creation time; a separate random UUIDv4 subject id avoids leaking that.
- If the mapping row (user to telemetry subject) is deleted at crypto-shred, residual traces become unlinkable even for us and age out with the 30-day trace retention, matching ADR 0017's 30-day backup window.
- DPDP expects processing and traffic logs to be kept at least one year ([07 section 1.2](07-privacy-legal-safety.md)); the usage ledger (no content) is the natural place for that, not the trace store.

## 6. Recommended design

### 6.1 Instrumentation

- Plain OpenTelemetry SDK (Apache-2.0) configured in `pa_sakha_core.telemetry`; no vendor SDK, so ADR 0014's "vendor SDK with telemetry" clause does not trigger and the backend is an env var.
- Pydantic AI: `Agent.instrument_all(InstrumentationSettings(include_content=False, include_binary_content=False, include_model_request_parameters=False, version=<pinned>))`.
- Contrib instrumentations for FastAPI, SQLAlchemy or asyncpg and httpx with URL query strings and SQL parameters off; `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=NO_CONTENT` set explicitly for any contrib GenAI instrumentor.
- An `AllowlistSpanExporter` wraps the OTLP exporter and drops every attribute not on an explicit list, drops span events except exception type and stack, and truncates span names to route templates; unknown keys are dropped, so new instrumentations fail closed.
- A unit test sends a real agent turn with a canary string through an in-memory exporter and fails if the canary appears anywhere in the exported spans.

### 6.2 What we record and what we never record

- Record: `gen_ai.operation.name`, `gen_ai.provider.name`, `gen_ai.request.model`, `gen_ai.response.model`, all `gen_ai.usage.*` token counts, `gen_ai.response.finish_reasons`, `gen_ai.response.time_to_first_chunk`, `error.type`, durations.
- Record, our namespace: `pasakha.tier` (decider, fast, agent, deep, batch), `pasakha.registry_version`, `pasakha.cost_usd`, `pasakha.zdr` (bool), `pasakha.sensitivity` (class label only), `pasakha.subject` (random telemetry id), `pasakha.tool.name` and outcome, `pasakha.approval` (requested, granted, denied).
- Never record: messages, system prompts, tool arguments and results, retrieval queries and documents, memory text, prompt variables, exception messages, email, name, phone, IP, user agent, OAuth scopes with account ids, raw `user_id`.
- Sampling: 100% of metadata spans while volume is small; intimate or crisis turns get the same metadata-only treatment, never more.

### 6.3 Cost per user per day

- Source of truth is a Postgres table `llm_usage`, written in the same code path that calls the model, one row per billable call: id (UUIDv7), `user_id`, `occurred_at`, `kind` (llm, embedding, stt, tts, tool), tier, provider, model id, registry version, token counts by type, audio seconds, `cost_usd numeric(12,8)`, latency ms, ZDR flag, `trace_id`.
- `cost_usd` = tokens by usage type times the registry price at call time (ADR 0004); where the provider returns a billed cost, store it too and alert on drift over 5%.
- Why not traces: the router enforces per-user budgets in the hot path (ADR 0004), finance needs more than 30 days, and traces may later be sampled or moved to another vendor.
- `llm_usage` is user-scoped with RLS forced (ADR 0017); cross-user reporting uses a `pa_sakha_reporting` role with a SELECT-only policy on this table, which holds no content columns.
- Dashboard: a SQL view `usage_daily` (user, UTC day, tier, model, sum cost, sum tokens, calls) plus a Logfire dashboard over `pasakha.cost_usd` grouped by `pasakha.subject`, tier and model for the visual; reconcile the two daily in a test.
- On account deletion, `llm_usage` rows are rolled into a non-personal `usage_daily_global` aggregate and deleted with the rest of the user's rows.

### 6.4 Consented debug capture

- Content capture is off in instrumentation everywhere, including staging with real users; dev with synthetic users may set `include_content=True` against a local backend only.
- A user can grant "share this conversation for debugging" for a bounded window (for example 7 days), recorded as an audited consent row.
- While granted, our agent wrapper writes the turn's messages to `debug_captures`, sealed with the user's DEK under ADR 0017's format, with RLS and a TTL job; the span gets only `pasakha.debug_capture_id` (the spec's external-storage pattern).
- Reading a capture is break-glass: logged and shown to the user (ADR 0009); crypto-shred removes it with the key, and nothing lands at the trace vendor.
- Crisis-classified turns are excluded from capture even under consent unless a safety review requires it (open question for [ADR 0011](../adr/0011-user-safety-and-compliance.md)).

### 6.5 Backend and retention

- Now (M0 to early M2): Logfire EU region, Personal plan, 30-day retention; move to Team ($49) above 10M records per month or a second seat.
- Volume check: 1,000 daily users x 20 turns x 25 spans is about 15M records per month, which is about $59/month on Team (section 2).
- Revisit and move to Grafana Cloud India or a Mumbai-hosted Langfuse or SigNoz when any holds: a customer or regulator needs India residency for telemetry, observability spend exceeds about $150/month, or we want Langfuse's annotation queues on synthetic eval traces.
- Retention: traces 30 days; `llm_usage` 13 months then aggregate; `debug_captures` 7 days.

## 7. Draft ADR 0019: Metadata-only GenAI tracing and a Postgres usage ledger

- Status: Proposed
- Date: 2026-09-26
- Deciders: founder

### Context

Issue #17 asks for OTel GenAI spans and a cost-per-user-per-day dashboard.
Prompts and completions in traces would create plaintext copies outside per-user keys, escaping crypto-shred (ADR 0017) and ZDR routing (ADR 0009).
The OTel GenAI conventions are still Development, make content Opt-In, and recommend external storage for sensitive content in production.
Logfire does not scrub LLM messages and Langfuse masks only client-side, so vendor scrubbing is not a control.

### Options considered

1. Full content traces to a SaaS (Logfire or Langfuse Cloud) with vendor scrubbing.
2. Full content traces to self-hosted Langfuse in Mumbai.
3. Metadata-only traces over plain OTLP to a SaaS, cost from a Postgres usage ledger, consented content sealed in our own database.

### Decision

Option 3.
- Instrument with the plain OpenTelemetry SDK and Pydantic AI `include_content=False`, `include_binary_content=False`; an allowlist exporter drops every attribute not explicitly approved.
- Traces carry model, tier, tokens, cost, latency, ZDR flag and a random per-user telemetry subject id; never content, raw user ids or contact details.
- Backend: Pydantic Logfire, EU region, 30-day retention, with a signed DPA; switching backends is an OTLP endpoint change.
- Cost per user per day is computed from the `llm_usage` Postgres table priced by the model registry; it also feeds per-user budgets.
- Consented debugging stores content in `debug_captures`, sealed with the user's key and expiring after 7 days; spans hold only a reference.

### Consequences

- Debugging a bad answer requires user consent or a synthetic reproduction; this is intended.
- Deleting the telemetry subject mapping at crypto-shred makes residual traces unlinkable; they expire within the same 30-day window as backups.
- Semconv attribute names may change while in Development; pin the Pydantic AI semconv version and review on upgrade.
- A canary test in CI guards against content leaking into spans.
