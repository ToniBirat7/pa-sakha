# Architecture Decision Records

One decision per file: `NNNN-short-title.md`, copied from [0000-template.md](0000-template.md).
Status flow: Proposed -> Accepted -> (Superseded by NNNN).
Never edit an accepted ADR's decision; write a new one that supersedes it.
No stack choice is final until it has an Accepted ADR.

| ADR | Title | Status |
|---|---|---|
| [0001](0001-closed-source-private-monorepo.md) | Closed source in one private monorepo | Accepted |
| [0002](0002-beachhead-and-positioning.md) | Beachhead: hybrid, Nepal as lab, global English paid launch | Accepted |
| [0003](0003-first-surfaces.md) | First surfaces: Android and Windows widget, plus web | Accepted |
| [0004](0004-model-strategy.md) | Model strategy: API models, registry, router, Decider | Accepted |
| [0005](0005-backend-stack.md) | Backend: Python, FastAPI, Pydantic AI, DBOS | Accepted |
| [0006](0006-memory-architecture.md) | Memory: three layers on Postgres, provenance, write gate | Accepted |
| [0007](0007-voice-architecture.md) | Voice: cascade, front/back split, Dump and Talk | Accepted |
| [0008](0008-client-stack.md) | Clients: Expo, Tauri + React, React web | Accepted |
| [0009](0009-security-privacy-baseline.md) | Security and privacy baseline | Accepted |
| [0010](0010-agent-safety.md) | Agent safety: plan-then-execute, policy engine, HITL | Accepted |
| [0011](0011-user-safety-and-compliance.md) | User safety: 18+, companion-law baseline, never therapy | Accepted |
| [0012](0012-data-sources-and-connectors.md) | Data sources: official APIs, uploads, extension; no scraping | Accepted |
| [0013](0013-hosting-region.md) | Hosting region: Mumbai | Accepted |
| [0014](0014-dependency-license-policy.md) | Dependency license policy | Accepted |
| [0015](0015-versioning-and-releases.md) | Versioning and releases | Accepted |
| [0016](0016-auth-workos-authkit.md) | Auth: WorkOS AuthKit, system browser + PKCE | Accepted |
| [0017](0017-envelope-encryption-and-crypto-shred-scope.md) | Envelope format, row isolation, crypto-shred scope (refines 0009) | Accepted |
| [0018](0018-allow-psycopg-lgpl-server-side.md) | Allow psycopg (LGPL-3.0) server-side (refines 0014) | Accepted |
| [0019](0019-native-auth-broker-and-mobile-redirect.md) | Native sign-in brokered by our API; mobile private-use scheme first (refines 0016) | Accepted |
| [0020](0020-metadata-only-tracing.md) | Metadata-only GenAI tracing to Logfire EU; cost from the Postgres ledger | Accepted |
| [0021](0021-sealed-memory-store-and-in-app-retrieval.md) | Sealed memory store, in-app retrieval, user forget deletes (refines 0006) | Accepted |
| [0022](0022-staging-on-ecs-fargate-with-opentofu.md) | Staging and production on ECS Fargate and RDS, in OpenTofu | Accepted |
| [0023](0023-local-quality-gate-instead-of-hosted-ci.md) | A local quality gate instead of hosted CI, for now | Accepted |
| [0024](0024-life-model-and-goal-hierarchy.md) | Life model: goal hierarchy, full bi-temporal facts, observation log (refines 0006, 0021) | Accepted |
| [0025](0025-universal-capture-and-document-ingestion.md) | Universal capture: text, voice notes, images, documents, links (refines 0006, 0010, 0012) | Accepted |
| [0026](0026-sealed-per-user-retrieval-index.md) | Sealed per-user retrieval index and one memory queue per user (refines 0021, 0005) | Accepted |
| [0027](0027-eval-program-as-release-gate.md) | The eval program is the release gate (refines 0023) | Accepted |
| [0028](0028-questions-instead-of-guesses.md) | Sakha asks instead of guessing: questions as stored cards (refines 0010, 0024) | Accepted |
| [0029](0029-context-sources-and-coverage-map.md) | Where context comes from: a source ladder, guided imports, a coverage map (refines 0012, 0025) | Accepted |
| [0030](0030-turn-state-that-survives.md) | State that survives: taint, exactly-once messages and actions, durable turns (refines 0005, 0010, 0021) | Accepted |
| [0031](0031-client-software-one-inbox.md) | Client software: one inbox, our own card types, push that only wakes (refines 0003, 0008) | Accepted |
| [0032](0032-key-rotation.md) | Key rotation: three kinds, a role of its own, old versions destroyed after 30 days (refines 0017, 0026) | Accepted |
| [0033](0033-reading-the-persons-own-past-captures.md) | What happened on a past day: a read tool over the person's own captures (refines 0021, 0030) | Accepted |
| [0034](0034-the-whole-life-kept-and-sensitive-figures-masked.md) | The whole of a life kept: episodes, a listening reply, sensitive figures masked before a provider sees them | Accepted |
| [0035](0035-voice-first-assistant.md) | Voice first: Sakha is an assistant you call and talk to | Proposed |
| [0036](0036-local-embeddings-for-other-words.md) | Local embeddings for other words: one small model in the process, filling what the words leave empty (refines 0026) | Accepted |
| [0037](0037-voice-over-our-own-websocket.md) | Voice over our own WebSocket through the API, not LiveKit (amends 0007's transport) | Accepted |
| [0038](0038-live-front-and-background-brain.md) | A Live front that speaks only what the brain wrote, and a brain that reads the conversation in the background (amends 0007 and 0037's "behind a flag"; refines 0027, 0030, 0035) | Accepted |
| [0039](0039-a-closed-beta-on-one-host-and-paid-routes.md) | A closed beta from the founder's laptop: invite sign-in, the free keys for everyone with their consent, the APK by hand (refines 0016, 0022, 0010) | Accepted |
| [0040](0040-bubblewrap-as-an-exec-only-sandbox.md) | bubblewrap (LGPL-2.1) as the sandbox the API execs for model-written code, never linked or shipped; gVisor under the container in production (refines 0014, 0010) | Proposed |
