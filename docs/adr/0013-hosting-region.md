# 0013. Hosting region: Mumbai (AWS ap-south-1) for voice, API and data

- Status: Accepted
- Date: 2026-09-25
- Deciders: founder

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

Option 1.
- Media: LiveKit Cloud pinned to the `india` region group ([LiveKit region pinning](https://docs.livekit.io/home/cloud/region-pinning/), verified 2026-09-25).
- App, workflows and data: AWS ap-south-1 with RDS or Aurora Postgres (pgvector), S3 and KMS.
- Neon is out: it has no India region; its nearest is Singapore ([Neon regions](https://neon.com/docs/introduction/regions), verified 2026-09-25).
- Before staging goes live, measure RTT and voice turn latency from Kathmandu on Ncell, NTC and fibre and record the numbers here ([#5](https://github.com/ToniBirat7/pa-sakha/issues/5)).

## Consequences

- More ops than Railway; mitigated by IaC from day one and managed services only.
- EU and US users see 150-290 ms round trips; add a region when paid users there need it.
