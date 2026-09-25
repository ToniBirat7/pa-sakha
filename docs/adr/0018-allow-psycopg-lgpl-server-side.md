# 0018. Allow psycopg (LGPL-3.0) in server-side code

- Status: Accepted
- Date: 2026-09-25
- Deciders: founder
- Refines: [0014](0014-dependency-license-policy.md)

## Context

ADR 0014 requires an ADR for any LGPL dependency.
psycopg 3, the Postgres driver used with SQLAlchemy and Alembic (and in IdeaBin), is licensed LGPL-3.0-only ([psycopg license](https://github.com/psycopg/psycopg/blob/master/LICENSE.txt)).
LGPL obligations attach to distribution; pa-sakha's backend runs only on our servers and is never shipped to users.
psycopg is imported unmodified as a separate library, which the LGPL permits even when distributed.
The alternative, asyncpg (Apache-2.0), needs a second driver or async Alembic for migrations and statement-cache changes behind transaction poolers.

## Decision

- psycopg and psycopg-binary are allowed in `packages/core-py` and `services/*` only.
- They are never bundled into Android, desktop, or web clients.
- We do not modify or vendor psycopg; if we ever need a patch, it is contributed upstream or this ADR is revisited.
- The license gate lists both packages as named exceptions pointing to this ADR.

## Consequences

- Any future server artifact shipped to customers (for example self-hosted enterprise) triggers a review of this ADR.
- Other LGPL packages still need their own ADR.
