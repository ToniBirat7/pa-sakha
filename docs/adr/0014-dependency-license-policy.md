# 0014. Dependency license policy

- Status: Accepted
- Date: 2026-09-25
- Deciders: founder
- Refined by: [0018](0018-allow-psycopg-lgpl-server-side.md) (psycopg allowed server-side)

## Context

2026 brought license traps: Screenpipe moved to a commercial license, Picovoice ended Porcupine's free tier, TEN forbids running on end-user devices, Cactus's license ends past $2M funding, openWakeWord's bundled models are non-commercial, Piper moved to GPL-3.0 ([02 TL;DR](../research/02-open-source.md)).
pa-sakha is closed source (ADR 0001).

## Decision

- Allowed: MIT, Apache-2.0, BSD-2/3, ISC, MPL-2.0 (file-level), Zlib, Unicode, CC0.
- Also allowed since 2026-10-04: MIT-CMU, the licence of Pillow (founder, A-52 in [open-questions](../plan/open-questions.md)).
- Also allowed since 2026-10-31, for fonts only: OFL-1.1 (SIL Open Font License), which lets a font be bundled and sold with software and forbids selling the font alone or reusing its reserved name for a changed copy (<https://openfontlicense.org/open-font-license-official-text/>, checked 2026-10-31; founder, A-88 in [open-questions](../plan/open-questions.md)).
- Needs an ADR: LGPL (dynamic linking only), model licenses with use restrictions, any vendor SDK with telemetry.
- Banned in shipped code: AGPL, GPL, SSPL, BSL, Elastic, Commons Clause, non-commercial model licenses, and the specific projects above.
- A license scanner runs in CI for Python, npm and Cargo once code lands.
- Model weights and voice models are reviewed per file, not per repository.

## Consequences

- Some convenient projects (basic-memory, Khoj, Honcho, FalkorDB) are reference-only.
- The custom "Hello Sakha" wake word is trained in-house.
