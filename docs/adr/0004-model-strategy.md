# 0004. Model strategy: API frontier models, small on-device models, a registry, a router, and a Decider

- Status: Accepted
- Date: 2026-09-25
- Deciders: founder

## Context

Frontier reasoning improves every few months for free; pa-sakha's advantage is memory, product and trust ([04 section 2.1](../research/04-llm-and-agent-stack.md)).
A single model is either too expensive or too weak; balanced-stack cost is about $2.71 / $7.42 / $22.97 per light / medium / heavy user per month ([04 section 7](../research/04-llm-and-agent-stack.md)).
Models churn monthly (Haiku 4.5 may retire from 2026-10-15; the Gemini Flash promo ends 2026-12-31).
The founder's "Jev-like model for decisions" is TypeSafe AI's Jev, an early-access typed decision model (confirmed by the founder, 2026-09-25).
Vendor retention differs by model: some Anthropic models require 30-day retention and sit outside ZDR ([07 section 4.5](../research/07-privacy-legal-safety.md)).

## Options considered

1. API models only, one provider.
2. API frontier models plus small on-device and self-hosted models, multi-provider, routed.
3. Fine-tune or train own models now.

## Decision

Option 2.
- No pretraining; no fine-tuning in year one; revisit distillation of narrow high-volume tasks at about 50k weekly active users or when Nepali quality demands it.
- A model registry (config, not code) defines tiers, models, fallbacks, prices, ZDR flags and per-user budgets.
- Tiers: decider (classification), fast (most turns), agent (tool-heavy loops), deep (rare hard reasoning), batch (nightly memory work).
- Every small decision goes through a typed `Decider` interface: cheap LLM structured output first, Jev behind a flag and an eval, a distilled classifier later.
- A sensitivity router sends intimate or crisis turns only to models and endpoints covered by zero data retention.
- On device: wake word, VAD, PII masking for logs and analytics; nothing else until measured.
- Cost per user per day is a first-class metric, re-run monthly with fresh prices ([tools/cost-model](../../tools/cost-model/)).

## Consequences

- Code never hard-codes a model id; evals run per model before a registry change ships.
- Provider failover needs our own conversation format, not a vendor's thread object.
- Jev is never load-bearing while in early access.
