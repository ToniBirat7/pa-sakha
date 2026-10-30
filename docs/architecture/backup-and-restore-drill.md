# Backup and restore drill

This is the operator's monthly drill for the staging design in [ADR 0022](../adr/0022-staging-on-ecs-fargate-with-opentofu.md) and [infra/tofu](../../infra/tofu/README.md).
It is a procedure, not a record of a staging run: OpenTofu has not been applied, and the RDS half of the drill still needs an AWS account.
The local `pg_dump` and `pg_restore` proof is `test_a_dump_restored_beside_brings_a_deleted_account_back_until_the_replay` in [test_restore_drill.py](../../packages/core-py/tests/test_restore_drill.py).

## What is backed up

The design sets a daily `20:00-21:00` RDS backup window, seven days of automated backup retention, storage encryption and a final snapshot when production is destroyed ([data.tf](../../infra/tofu/data.tf), [AWS automated backup guide](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_WorkingWithAutomatedBackups.html), AWS behavior last checked in this repository 2026-10-10).
The monthly drill restores one recovery point to a new instance beside staging; a point-in-time restore creates a new DB instance ([AWS RDS restore guide](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_PIT.html), checked 2026-10-10 in [after a restore](after-a-restore.md)).
RDS backups cover the database, including wrapped data keys, but the uploaded file bytes and deletion records are in the separate S3 blob bucket ([blobs.tf](../../infra/tofu/blobs.tf), [erasures.py](../../packages/core-py/src/pa_sakha_core/db/erasures.py), [undone.py](../../packages/core-py/src/pa_sakha_core/db/undone.py)).
The `erased/` account records and `undone/` item and sharing records stay in that bucket for 35 days in the app, with a 36-day S3 expiration backstop; the bucket is not restored to an earlier state ([blobs.tf](../../infra/tofu/blobs.tf)).
The bucket has encryption and access blocks but no independent backup or versioning in this design, so this drill does not prove recovery from loss of the bucket itself.
The root KMS key and the storage KMS key must remain usable for the recovered database and blob objects; the root key rotation procedure is [after a key compromise](after-a-key-compromise.md).

## Before restoring

1. Record the date, staging DB instance identifier, chosen recovery time, deployed migration revision, blob bucket name and the current metadata counts of `users`, `user_keys` and `events` through the migration login.
2. Check that the `erased/` and `undone/` prefixes are available in the staging blob bucket, and record their object counts without opening content.
3. Check that the recovery time is within the configured seven-day retention and that the scratch instance will use staging's private DB subnet group and security group ([data.tf](../../infra/tofu/data.tf)).
4. Keep the API and its workers pointed at the existing instance; do not put a restored instance in service before the replay and checks below ([after a restore](after-a-restore.md)).

## Restore beside staging

1. Restore the chosen point in time to a new, clearly named scratch DB instance using the RDS point-in-time restore operation, with the staging subnet group and DB security group ([AWS RDS restore guide](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_PIT.html), last checked 2026-10-10).
2. Wait until the scratch instance is available, then connect from a private task or host that can reach it; do not attach the API service or its scheduled workflows.
3. Point only the operator process at the scratch database, using its app role, every root KMS key id needed by the recovered wrapped keys and the staging `PA_SAKHA_BLOB_BUCKET`; use the scratch migration login only for schema and metadata checks.
4. Confirm the migration revision is the expected one and run `.venv/bin/alembic -c packages/core-py/alembic.ini check` with the scratch migration login; a mismatch stops the drill before replay ([CLAUDE.md](../../CLAUDE.md)).
5. Count `users`, `user_keys` and `events` on the scratch instance through the migration login and compare them with the recorded staging counts, allowing for writes between the selected recovery time and the present.

## Replay and check before service

Run the replay against the scratch database, with the live staging blob bucket and the scratch app role:

```sh
.venv/bin/python -m pa_sakha_core.db.erasures replay
```

The command prints the number of account records and accounts deleted again, followed by the number of item or sharing notes and actions done again ([erasures.py](../../packages/core-py/src/pa_sakha_core/db/erasures.py)).
Investigate any account replayed that was not expected to have been deleted since the recovery time; a record left by a process that died before deletion needs investigation before any restored database serves traffic ([after a restore](after-a-restore.md)).
Check that every account deleted after the recovery point is absent from `users` and `user_keys`, and that the noted facts, episodes, captures, documents and sharing are absent or stopped.
Run the replay a second time and require zero additional deletions or stops; the local test above proves this on a restored dump.
Check a retained person's sealed row can still be read with the current root key, and compare the scratch row counts with the recovery point and replay counts.
Record the restore duration, recovery point, both replay count pairs, migration check, row checks and any failure in the operations record outside this repository.
Delete the scratch instance only after recording the result and confirming that the API still points at staging.

For a real restore, follow [after a restore](after-a-restore.md) before moving traffic, including telling people about writes lost after the recovery point.
Do not restore the S3 bucket to an older state, because that would lose the deletion records needed for replay.
