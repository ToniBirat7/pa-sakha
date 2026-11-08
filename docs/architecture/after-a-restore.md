# After a restore

What to do when the database is restored from a backup, for a drill or for real.
This page is a procedure, written before staging exists: sections 2 and 3 are run on every test run against a real dump restored beside the database it came from (`pg_dump` and `pg_restore`, `packages/core-py/tests/test_restore_drill.py`), and nothing here was run against RDS.
The decisions behind it are in [ADR 0017](../adr/0017-envelope-encryption-and-crypto-shred-scope.md) (a backup still holds a deleted person's wrapped key until it ages out) and [ADR 0022](../adr/0022-staging-on-ecs-fargate-with-opentofu.md) (7-day RDS backups, a monthly restore drill).

Who does what: today there is one operator, the founder.
Every step here is the operator's.

## Why a restore needs more than the restore

A backup is the database as it was.
Between that moment and now, people did things the restored database has not heard of:

| What happened since the backup | In the restored database | Put right by |
|---|---|---|
| An account was deleted | The account, its rows and its wrapped keys are back, readable | Section 2: `erasures replay` deletes it again |
| A fact or an episode was forgotten, a capture or a document deleted | The row is back, and used | Section 2: the replay forgets or deletes it again |
| Sharing with the operator was stopped | The consent is running again and the kept turns are back | Section 2: the replay stops it again and deletes the kept turns |
| A fact was corrected by the person | The old value is back | Nothing: it is lost with everything else written since the backup, and the person is told (section 4) |
| A person's data key was rotated | The old key version and the content under it, consistent with each other | Nothing to do; a rotation started for a compromise is started again ([after a key compromise](after-a-key-compromise.md)) |
| A root key was replaced | Wrapped keys naming the old root key | The old KMS key is kept until the newest backup naming it has aged out, so they still open; run `reseal rewrap` again |
| Captures, chat, tasks, approvals | Gone | Nothing; this is the loss a restore accepts |
| Files uploaded | Bytes in the blob store with no row | Left; they are sealed, and the keys of a deleted person are gone |
| Files of a person deleted since | Rows with no bytes | Section 2 deletes the rows |

The first row is the one that would break a promise: the privacy policy says a deleted account's last copies are gone when backups age out, which holds only if a restore never puts one back in service.

## How a deletion is remembered

Before an account is deleted, its id and the time are written to the blob store under `erased/`, outside the database (`pa_sakha_core.db.erasures`).
Nothing else is written: no name, no email, no content.
A record is kept for 35 days, longer than any backup is kept (RDS keeps automated backups for at most 35 days; [AWS](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_WorkingWithAutomatedBackups.BackupRetention.html), checked 2026-10-10), and older ones are dropped by the daily blob sweep (in S3 a lifecycle rule drops them after 36 days as well); before 2026-11-04 each deletion listed every record to prune them, inside its transaction.
The record is written first, so a deletion that committed is always on record.
If the deletion then fails, the record is taken back: the person saw an error and may keep the account, and a record left behind would have a replay delete an account in use.
It is taken back only once the account is seen to be still there, under its row lock, so a second request that failed while the first was deleting leaves the first one's record alone.
What is left: a process that ends between the record and the deletion leaves a record of an account that was not deleted, so before a replay on a database in service, compare its first count with the deletions expected.
A record cut short when its process ended, or dropped by another deletion at the same moment, does not stop the next deletion.

Every deletion goes through it: the app, the sign-in provider's webhook, and the pilot bot's `/delete`, declined consent and end-of-pilot purge (a test holds that nothing else deletes an account).
What a person deletes or stops short of their account is noted the same way, under `undone/`: a fact forgotten (in the app or by asking Sakha in chat), something kept from a day deleted, a capture deleted, a document deleted, sharing stopped, a plan dropped, a calendar disconnected (`pa_sakha_core.db.undone`).
A note is a name with no content: the time, the kind, the person's id and the row's id, kept for the same 35 days.
The function that deletes writes the note, inside its transaction and before the commit, so no caller can leave it out; one whose commit then failed leaves a note of something its owner asked to have deleted.
Sharing a person started again after stopping it is not stopped by the older note.
When the person deletes their account, their notes are dropped: the one record of the account says all that is left to say.
Not noted: a correction (the older value comes back with a restore).
A calendar disconnected is noted since 2026-11-10: revoking its token at Google is best effort, so a restored token could still open the calendar the person disconnected. Deleting an account revokes the calendar at Google first, the same way, best effort and within ten seconds.

Not covered: a restore of the blob store itself to an older state, which would lose the records with it.
With S3 the `erased/` and `undone/` prefixes must therefore not be rolled back with the rest; that is a rule for the store's design, not built.

## 1. Restore beside, not over

1. Restore to a new instance (a point-in-time restore on RDS always makes one; [AWS](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_PIT.html), checked 2026-10-10).
2. Keep the API pointed away from it until section 2 has run.
3. A copy restored for a drill never serves the app against the real blob store: a document deleted or uploaded there would change the bytes the database in service names. The replay alone is safe against it, since what it deletes is already deleted there.

## 2. Delete again what was deleted

With the app role's settings for the restored instance and the same blob store:

```sh
.venv/bin/python -m pa_sakha_core.db.erasures replay
```

It prints two lines of two counts: account deletions on record and accounts it deleted again, then items and sharing on record and how many it deleted or stopped again.
It is safe to run twice, and on a database that was never restored it deletes nothing, except an account whose deletion was cut off by its process ending (above).
Each account goes the way a deletion in the app does: spend rolled into totals with no user in them, keys shredded, rows deleted, files removed.
The person's user at the sign-in provider was deleted the first time.
Workflow records the backup brought back still list the person's id for up to 30 days, as ADR 0030 says of backups.

## 3. Check

1. `.venv/bin/alembic -c packages/core-py/alembic.ini check` against the restored instance: the schema is the one the code expects.
2. `python -m pa_sakha_core.ops health` and `ops levels`: the reporting role reads.
3. Sign in as the operator's own account and read one fact: keys unwrap.

## 4. Tell people

What was written after the backup's moment is gone.
Say so in the app, with the time, before anyone finds a task or a correction missing.

## For a drill

Sections 1 to 3 against a scratch instance, then delete the instance.
Record the date, how long the restore took, and both counts from section 2 in the progress log.

On the laptop host (ADR 0039) `tools/stack.sh drill` does all of it for the newest backup in `pa-sakha-backups`: it restores the dump into a scratch database `pasakha_drill` beside the one in service, brings it to head and runs `alembic check`, replays the deletions on record against the same blob store, opens every sealed row and file of every person with the key version its header names (`pa_sakha_core.db.drill`, which prints counts and times only), and drops the scratch database.
That opening is a stronger section 3.3 than reading one fact: a wrapped key that no longer unwraps under the root key in service, or a row whose bytes its key does not open, stops the drill.
The first run, on 2026-11-07's backup, passed in 6 seconds: 242 sealed rows of one person opened, 1,149 deletions on record and none of them held by the backup.
