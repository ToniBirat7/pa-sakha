# 0013. Hosting region: Mumbai (AWS ap-south-1) for voice, API and data

- Status: Proposed
- Date: 2026-09-25
- Deciders:

## Context

Measured from Kathmandu: Mumbai 35 ms, Singapore 72 ms, Frankfurt 173 ms, US East 285 ms ([05 section 1.3](../research/05-voice-and-clients.md), IdeaBin ADR 0007).
Voice latency budgets are tight (p50 target about 850 ms), and the voice agent and memory reads sit on the hot path.
IdeaBin chose Singapore on Railway and Neon because neither offers an India region.
Per-user KMS keys and later attested enclaves favour a hyperscaler.
India's DPDP allows transfers abroad unless a country is blacklisted; Nepal has no residency rule ([07 section 1](../research/07-privacy-legal-safety.md)).

## Options considered

1. AWS ap-south-1 Mumbai for everything (RDS or Aurora Postgres, ECS or Fargate, KMS, S3).
2. Singapore on Railway plus Neon (IdeaBin precedent).
3. Split: voice in Mumbai, API and data in Singapore.

## Decision

Option 1, proposed; confirm at the M0 staging deploy after measuring LiveKit Cloud's nearest region and managed Postgres options.

## Consequences

- More ops than Railway; mitigated by IaC from day one and managed services only.
- EU and US users see 150-290 ms round trips; add a region when paid users there need it.
