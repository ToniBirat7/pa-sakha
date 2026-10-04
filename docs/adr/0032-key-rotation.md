# 0032. Key rotation: three kinds, a role of its own, old versions destroyed after 30 days

- Status: Accepted (2026-10-04, [A-56](../plan/open-questions.md); it records the founder's answers in A-47, and A-55 adds that a rotation is shown to the person and only the operator starts one)
- Date: 2026-10-04
- Deciders: founder
- Refines: [0017](0017-envelope-encryption-and-crypto-shred-scope.md), [0026](0026-sealed-per-user-retrieval-index.md)

## Context

ADR 0017 says "key rotation adds a new DEK version; old versions stay until data is re-sealed" and ADR 0026 says "key rotation rebuilds the index".
Neither says what rotation is, who may do it, or when an old key goes.
[Report 25](../research/25-key-rotation-and-reseal.md) found that the word covers three different jobs, that the code could not survive the first change of root key, and that four tables the app may only add to hold content a compromised key would expose.
The founder answered the questions that were his on 2026-10-02 (A-47).
Since then the three jobs were built and tested (report 25, as-built notes of 2026-10-02 to 2026-10-04), so this ADR records decisions that already have code behind them.

## Options considered

1. Leave rotation undefined and rely on KMS automatic rotation: it changes nothing a person's data key sealed, and does nothing after a data key was seen.
2. Rotate data keys on a calendar for every person: a full rewrite of every sealed row for everyone, for a risk the AES-GCM limits do not show at this volume (report 25 section 2.4).
3. Three kinds, each with its own trigger: the root key on a calendar inside KMS, data keys wrapped again when the root key is replaced, and a person's data key replaced with everything sealed again only on an event.

## Decision

Option 3.

- "Rotation" means one of three things, and a change says which:
  1. The yearly rotation inside one KMS key. It needs nothing from us (A-47).
  2. Re-wrap: a new root key. Every data key is wrapped again under it; no content is rewritten. An old root key stays accepted until no row names it and the backups that do have aged out.
  3. Re-key and re-seal: a person gets a new data key and every sealed row and stored file of theirs is sealed again under it. This is what answers a data key that may have been seen. It happens on an event, never on a calendar (A-47).
- Sealing again is done by a database role of its own, `pa_sakha_rotator`, and by nothing else (A-47).
  It may change the sealed content of a row and no other column, inside one person at a time under row-level security.
  The app's rights do not change: the audit log, events, messages and fact versions stay append-only for it.
  A re-seal changes ciphertext and never plaintext; a test asserts a person's export is the same before and after.
- The job runs as a command of its own with its own database login, not inside the API.
- Every sealed column is listed in one registry, and a test fails when a binary column is in neither the registry nor its list of exclusions.
  A column the job does not know would be lost when its key is destroyed.
- A re-seal is safe to stop anywhere: what is left is read from the rows themselves, each batch is one transaction, and a row is replaced only if it still holds what was read.
- The retrieval index is never sealed again in place: it is dropped and rebuilt by its one writer. Compiled pages are dropped by trigger and recompiled on read.
- An old data key version is destroyed 30 days after a check found nothing left under it and opened every row and file with the new key alone (A-47).
  The destroying counts and opens everything again in the same transaction.
  Anything found under the old key keeps it and starts the 30 days again.
  The 30 days must stay far longer than any transaction lives; that is what makes it safe without a lock on every seal.
- The database refuses to let the rotator delete a key version that is not superseded and checked, whatever the job's code does.

## Consequences

- After a suspected compromise there is a procedure with commands: [after a key compromise](../architecture/after-a-key-compromise.md).
- A new sealed table costs two extra lines in its migration (the registry and the rotator's grants); tests hold both.
- For 30 days after a re-seal, backups and the live database still hold the old key and, in backups, the old ciphertext. Deleting backups early to shorten that is a separate decision (report 25 section 6, item 4), not taken here.
- Measured on a local machine: 20,300 rows sealed again in 23 s, the person's memory locked about 0.2 s at a time; the check and the destroying under half a second each (report 25).
- Decided after this was written ([A-55](../plan/open-questions.md)): a rotation is recorded as a row the person can read in their security log, and only the operator starts one. Not decided: what people are told after a compromise (A-47 left it open; the legal duty was not researched).
- Not built: the schedule that runs the daily sweep in deployment, an S3 store with its versioning rules, and a rotation drill beside the restore drill of ADR 0022.

## Founder decisions

A-47 (2026-10-02): audit rows may be sealed again, only through a database role the re-seal job alone uses; the root key rotates yearly in KMS; data keys rotate on an event, not on a calendar; an old key version is kept 30 days.
