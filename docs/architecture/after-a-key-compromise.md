# After a key compromise

What to do when a key may have been seen by someone who should not have it.
This page is a procedure, written before staging exists: every command below was run locally and none in production.
The decisions behind it are in [ADR 0032](../adr/0032-key-rotation.md) and [report 25](../research/25-key-rotation-and-reseal.md).

Who does what: today there is one operator, the founder.
Every step here is the operator's unless it says otherwise.
Only the operator starts a rotation, through the rotation job's own database login, and the person sees it in their security log ([A-55](../plan/open-questions.md)): `GET /v1/me/security`, shown in the web app's settings, says when their key was changed and whether everything is sealed again yet.

## First: which key

| What may have been seen | What it opens | What answers it |
|---|---|---|
| One person's data key (a memory dump, a log line, a debug session) | Everything of that person sealed under that version, in the live database and in backups | Section 1 |
| The database login of the API | Ciphertext only. Sealed content stays sealed without the root key | Change the login's password; no rotation |
| The local root key (development and tests only) | Every data key it wrapped | It protects nothing real. Make a new one and a new local database |
| Use of the KMS key (a leaked role or credential that may call Decrypt) | Every data key, while the access lasts | Section 2, then section 1 for everyone the logs show was unwrapped by the wrong caller |
| The rotator's database login | Nothing readable. It can rewrite ciphertext, and cannot delete a current key | Change the login's password; run the check of section 3 for the people it touched |

A leaked model provider key is a different incident: it opens no stored content.
Revoke it at the provider and replace it in the environment.

## 1. One person's data key

1. Stop whatever exposed it.
2. Give the person a new data key and seal everything again:

   ```sh
   .venv/bin/python -m pa_sakha_core.db.reseal start <user id>
   ```

   The command prints the new version, then what is still under an older key (`nothing` when it is through) and what was destroyed (nothing, on the first day).
   It is safe to stop and to run again; `finish <user id>` does everything except making a new key.
3. From the moment the command has made the new key, everything new is sealed under it.
   Reads keep working throughout: each sealed row names the version that opens it.
4. Run the sweep daily (step 5 of section 3); it finishes anything a writer was ahead of, and 30 days after the check passed it destroys the old version and the stored files sealed under it.
5. Until then the old key still opens old ciphertext in backups taken before the rotation.
   Deleting those backups early shortens that and removes the ability to restore to those days; it is the founder's decision each time, and nothing here does it.

How long it takes, measured locally: about 1.1 ms a row (20,300 rows in 23 s), with the person's memory locked about 0.2 s at a time.

## 2. The root key

1. Stop the access: remove the role, credential or policy that allowed the calls.
2. Make a new KMS key.
   Set `PA_SAKHA_KMS_KEY_ID` to it (a key id or ARN, never an alias) and add the old one to `PA_SAKHA_KMS_OLD_KEY_IDS`, for the API and for the job, and deploy.
   From then on new data keys are wrapped by the new key and old ones still open.
3. Wrap every data key again under the new key:

   ```sh
   .venv/bin/python -m pa_sakha_core.db.reseal rewrap
   ```

   It prints how many data keys were wrapped again and how many people could not be done.
   No content is rewritten. It is safe to run again; a second run prints 0.
4. When it prints 0 and 0, remove the old key id from `PA_SAKHA_KMS_OLD_KEY_IDS`.
   Schedule the old KMS key for deletion only after the newest backup that names it has aged out; KMS itself waits 7 to 30 days before deleting (sourced in [report 25](../research/25-key-rotation-and-reseal.md), sections 2.2 and 4.3).
5. Wrapping again does not help for a data key that was already unwrapped by the wrong caller.
   Read the KMS logs for Decrypt calls from that caller, and do section 1 for each person whose key was unwrapped.
   When the logs cannot tell, that is everyone.

## 3. Checking, and the daily sweep

- What is still under an older key for one person: `finish <user id>` prints it.
- The check that starts the 30 days counts headers and then opens every row and file with the new key alone; it runs inside `finish` and `sweep`.
- A row that the new key does not open stops the check and is never marked as done.
  That is a defect to look at, not something to retry.
- The sweep, once a day, as the rotator's own login:

  ```sh
  .venv/bin/python -m pa_sakha_core.db.reseal sweep
  ```

  It prints counts by outcome: `done`, `left` (a writer was ahead; the next run takes it), `destroyed`, `deleted` (the account is gone), or the name of an error.
  One person's failure does not stop the others.
- The schedule that runs the sweep in deployment is not built.

## What this page does not cover

- What people are told, and whether the law requires telling them or a regulator: not decided and not researched (A-47).
- Backups: no restore drill has been run, and a rotation drill beside it is planned with staging (ADR 0022).
- Uploaded files in S3: the store is local today; versioning and lifecycle rules are to be set when the S3 store is written.
