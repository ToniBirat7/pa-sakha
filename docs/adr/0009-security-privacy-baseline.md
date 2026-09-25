# 0009. Security and privacy baseline: per-user envelope encryption, crypto-shredding, honest claims, ZDR routing

- Status: Accepted
- Date: 2026-09-25
- Deciders: founder
- Refined by: [0017](0017-envelope-encryption-and-crypto-shred-scope.md) (backup window for crypto-shred)

## Context

Sakha will hold a user's life plus OAuth tokens that can act.
Cloud LLMs and server-side background agents must read plaintext, so "zero-knowledge, cannot decrypt under subpoena" is false and risks FTC deception enforcement ([07 section 4.3](../research/07-privacy-legal-safety.md)).
Retrofitting per-user encryption later is very expensive ([07 section 9](../research/07-privacy-legal-safety.md)).
LLM vendor retention changed in 2026; some models require 30-day retention ([07 section 4.5](../research/07-privacy-legal-safety.md)).

## Options considered

1. Zero-knowledge end-to-end encryption (Antigravity).
2. Per-user envelope encryption with KMS, crypto-shredding, ZDR vendor contracts, enclaves later.
3. Database-level encryption at rest only.

## Decision

Option 2.
- Each user has a data encryption key wrapped by KMS; content columns, blobs, tokens and audit records use it.
- Deleting an account destroys the key, which makes backups and derived data unreadable.
- No standing human access to user content; break-glass access is logged and user-visible.
- Apply for zero data retention with every LLM vendor; the model registry flags ZDR per endpoint; intimate turns route only to ZDR endpoints.
- Honest public claim, reviewed by counsel: encrypted per user, never sold, never used for ads or training, readable by the AI only to serve the user.
- Export and verifiable delete ship in v1.
- Confidential computing (attested enclaves for the memory service) is a later maturity step.

## Consequences

- Every table and blob write goes through the encryption layer from the first commit.
- Search indexes over encrypted content need care (embeddings and FTS are derived data inside the same trust boundary).
- Vendor contracts and DPAs are part of launch readiness.
