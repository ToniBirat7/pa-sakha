# 0021. Sealed memory store, in-app retrieval, and what "never hard-delete" means

- Status: Proposed
- Date: 2026-09-26
- Deciders: founder
- Refines: [0006](0006-memory-architecture.md)

## Context

ADR 0006 puts curated memory (facts, entities, versions) in Postgres with hybrid retrieval, and report 03 sketched full-text and pgvector indexes inside the database ([03 section 8.2](../research/03-memory-and-personalization.md)).
ADRs 0009 and 0017 seal all user content under a per-user key so that deleting the key makes it unreadable.
A plaintext full-text index or a plaintext embedding column would be a second, unsealed copy of that content, and embeddings can be partially inverted back to text ([07 section 4.2](../research/07-privacy-legal-safety.md)).
One user's curated memory is small: hundreds of facts in the first months and low thousands after years, and AES-GCM decrypts each in microseconds.
ADR 0006 also says "never hard-delete, supersede", while the privacy policy draft promises that deleting an item removes it ([docs/legal/privacy-policy.md](../legal/privacy-policy.md) section 8).

## Options considered

1. Plaintext search columns (tsvector, pgvector) next to sealed content: fast at any size, but an unsealed copy of the most sensitive data, outside crypto-shred.
2. Searchable encryption or deterministic token hashes: leaks term frequency, complex, and no library we would trust for Nepali and Devanagari.
3. Seal everything; load the user's active facts, decrypt, and rank in the application.

## Decision

Option 3.
- `facts`, `entities` and `fact_versions` seal every meaning-bearing field (subject, predicate, value, attribution, domain, sensitivity, names, aliases) in one blob per row, bound to user, table, column and row (ADR 0017).
- Plaintext columns are operational only: kind, trust, status, scope, confidence, validity window, timestamps, version, links to other rows and evidence event ids.
- Retrieval decrypts the user's active facts and entities and ranks them in process: lexical match in Devanagari and Latin scripts, entity and alias match, recency and confidence; high-sensitivity facts surface only when the question is about them.
  Budget: under 150 ms for 2,000 facts; measured at 81 to 123 ms locally on 2026-09-26 (fetch, decrypt and rank), so the next step when it tightens is a per-session decrypted cache.
- Embeddings wait until the registry has an embedding endpoint; they will be sealed like other content and scored in process.
- Relations are facts with an object entity rather than a separate table; episodes arrive with consolidation (#31).
- "Never hard-delete" binds automated writers (extraction, consolidation): they reinforce, supersede or flag conflicts, and keep versions.
  A user's own "forget" deletes the fact and all its versions, as the privacy policy promises; deleting the raw event it came from is a separate control that the "What Sakha knows" page adds (#32).

## Consequences

- No database query can search memory content, including ours in an incident; analytics over memory need a deliberate, decrypting job.
- Retrieval cost grows with the user's fact count; if a user passes about 10,000 active facts, archive cold facts ([03 section 2.4](../research/03-memory-and-personalization.md)) or add a per-session decrypted cache before considering an index.
- Revisit this ADR if attested enclaves (report 07 section 4.4) make an in-enclave index possible.
