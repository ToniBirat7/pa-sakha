# 0001. Closed source in one private monorepo

- Status: Accepted
- Date: 2026-09-25
- Deciders: founder

## Context

pa-sakha is a consumer business whose moat is memory quality, coaching method, trust, and local context, not code secrecy alone.
Clients (Android, Windows, web, later iOS and macOS), a Python backend, a voice service, and evals must change together while the API contract is young.
Open-core would strengthen the privacy story but doubles release and governance work before product-market fit ([02 section 11](../research/02-open-source.md)).

## Options considered

1. Closed source, one private monorepo - simplest, atomic cross-client changes, one CI.
2. Open core (Apache-2.0 or AGPL core, paid cloud) - trust signal, more work, competitors can fork.
3. Fully open source - hosting-only monetization.
4. Polyrepo per client - independent release cadence, but contract drift and duplicated tooling.

## Decision

Option 1: closed source, private repository `ToniBirat7/pa-sakha`, one monorepo.
Individual libraries (for example a connector SDK or the memory eval set) may be open-sourced later by a new ADR.

## Consequences

- One CI, one issue tracker, atomic changes across API and clients.
- Dependencies must be license-compatible with a proprietary product ([ADR 0014](0014-dependency-license-policy.md)).
- Per-component versioning and release tags are needed once clients ship ([ADR 0015](0015-versioning-and-releases.md)).
