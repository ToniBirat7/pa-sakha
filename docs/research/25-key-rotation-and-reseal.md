# 25. Key rotation and re-seal (delta on report 19, row 14)

Checked 2026-10-02.
Scope: what "rotation" should mean for per-user sealed data in this repository, when each kind is needed, and a design small enough to build next.
A delta on [report 19](19-agent-state-and-production.md) section 5.4 and section 6 row 14 ("`db/keyring.py` creates version 1 only; no rotate or re-seal code"), and on [ADR 0017](../adr/0017-envelope-encryption-and-crypto-shred-scope.md), [ADR 0021](../adr/0021-sealed-memory-store-and-in-app-retrieval.md), [ADR 0022](../adr/0022-staging-on-ecs-fargate-with-opentofu.md) and [ADR 0026](../adr/0026-sealed-per-user-retrieval-index.md).
"(observed)" marks something read in this repository on 2026-10-02 with its path and line, "(sourced)" a fact read on the linked page, "(my reading)" a conclusion of mine, "(my calculation)" arithmetic of mine, and "(my recommendation)" advice.
Every external page was read on 2026-10-02 through a fetch tool that returns the page as text, so a quoted sentence is worth one look by eye before a decision rests on it.
The two NIST documents were downloaded as PDF and read as extracted text.
Code was read between commits 192fc60 and 1b6e8a2 on `main`; `chat.py` and `agent/tools.py` had uncommitted edits by someone else at the end, so line numbers in those two files may be a few lines off.
No test, eval or model call was run, no key or `.env` was read, and no file in the repository was changed; nothing in section 4 has been executed.

## Short answer

1. The envelope is ready for rotation and nothing else is: the key version is inside every sealed blob and authenticated, readers already open any version, and `Keyring.create` accepts a version number, but no code makes version 2, re-seals a row, or removes one version (observed, section 1).
2. "Rotation" is three different jobs, and they answer different threats: re-wrapping data keys under a new root key (no data rewrite), giving a user a new data key and re-sealing their rows, and the cloud KMS's own automatic rotation, which does neither of the first two (sourced, section 2).
3. AWS KMS automatic rotation keeps every old key material, decrypts old ciphertext with it for ever, and by AWS's own words "will not mitigate the effect of a compromised data key" (sourced, section 2.2); turning it on is cheap hygiene, not an incident response.
4. The AES-GCM limit of 2^32 seals per key with random nonces is not a reason to rotate here: at 1,000 seals a day one user's key reaches it after about 11,800 years (my calculation, section 2.4).
5. The only rotation that answers a real compromise is a new data key plus a re-seal of every row and blob, and even that protects only what the attacker has not already copied (my reading, section 3).
6. Nine sealed tables cannot be re-sealed by the app role today because it has no `UPDATE (content)` on them, and `audit_log` has neither update nor delete; a re-seal needs a narrow second database role, not wider grants for the app (observed and my recommendation, sections 1.4 and 4.7).
7. Progress needs no cursor table: the key version sits in the first five bytes of each blob in the clear, so "rows still under the old version" is one SQL predicate per table, and a re-seal that selects on it is resumable and idempotent by construction (my reading, section 4.4).
8. Three things in the code would break a rotation as written: the KMS wrapper always decrypts with the configured key id and never reads `user_keys.wrapper_key_id`, so pointing at a new KMS key breaks every unwrap; the index reader does not catch `KeyShreddedError`, so a segment left under a destroyed version raises instead of falling back; and a document's blob has one fixed key and a hash of its sealed bytes in a row the app cannot update (observed, section 1.5).
9. Old key versions should be destroyed late and behind two checks (a header count of zero, and a full open of everything without the old key), because destroying a version that one forgotten table still uses is silent data loss (my recommendation, sections 4.10 and 5).
10. Founder decisions are few: whether an audit row's ciphertext may be rewritten, the scheduled periods, what is promised to users, and who may run it (section 6).

## 1. What exists today

### 1.1 The envelope

- A sealed blob is `0x01 | key_version (4 bytes, big endian) | nonce (12 bytes) | ciphertext and tag`, AES-256-GCM, with a fresh random 96-bit nonce from `os.urandom` for every seal (observed, `packages/core-py/src/pa_sakha_core/crypto.py:15-18`, `82-85`; ADR 0017 line 19).
- The key version is inside the blob and is authenticated: the five header bytes are prepended to the associated data on seal and on open, so changing the version byte makes the open fail (observed, `crypto.py:84-85`, `94-97`; test at `packages/core-py/tests/test_crypto.py:50`).
- No table has a separate key version column; the blob header is the only record of which version sealed a row (observed, `db/models.py`, every sealed table has only `content`).
- The associated data is `"{user_id}|{table}.{column}|{row_id}"` (observed, `crypto.py:78-79`).
- Readers take the version from the blob and ask the keyring for that version, so rows of several versions can coexist today with no change (observed, `memory/store.py:88-93`, `db/events.py:53-55`, `documents.py:351-352`).
- A second envelope format is already allowed for: an unknown first byte raises `DecryptionError` (observed, `crypto.py:102-108`).

### 1.2 The keyring

- `user_keys` has primary key `(user_id, version)` and columns `wrapped_dek`, `wrapper_key_id`, `created_at` (observed, `db/models.py:95-106`; `migrations/versions/0001_users_keys_events.py:44-55`).
- The app role has `SELECT, INSERT, DELETE` on `user_keys` and no `UPDATE`; the migration comment says "keys are never updated in place" (observed, `0001_users_keys_events.py:17-21`).
- `Keyring.create(session, user_id, version=1)` wraps a new 32-byte key and inserts the row; only account creation calls it, always with the default (observed, `db/keyring.py:32-46`; `db/accounts.py:26`, `56`).
- `Keyring.current` returns the row with the highest version; there is no "active" marker, so inserting version 2 makes it the write key at the next call (observed, `db/keyring.py:48-57`).
- `Keyring.get` returns one version or raises `KeyShreddedError` (observed, `db/keyring.py:59-63`).
- `Keyring.shred` deletes every version of the user and evicts them from this process's cache (observed, `db/keyring.py:65-68`).
- With a remote wrapper, unwrapped keys are cached per `(user_id, version)` for 60 seconds, up to 10,000 entries (observed, `db/keyring.py:17-21`, `70-84`).
- The data key is wrapped with associated data `"user_keys|{user_id}|{version}"`, which the KMS wrapper passes as encryption context (observed, `db/keyring.py:13-14`; `keys.py:58-62`, `74-75`).
- The local wrapper is AES-GCM under a root key from settings with a fixed id `local-v1`; the KMS wrapper calls `Encrypt` and `Decrypt` with the configured key id (observed, `crypto.py:46-71`; `keys.py:18-37`, `40-71`).
- What the keyring cannot do: pick the next version, mark a version as superseded, re-wrap a key, remove one version, or list the users who hold keys (observed, the whole of `db/keyring.py`).

### 1.3 Crypto-shred

- `delete_account` rolls up spend, deletes all `user_keys` rows, deletes the user (foreign keys cascade to every sealed row), and drops the retrieval cache; the routes then delete the user's blob directory (observed, `db/accounts.py:77-88`; `services/api/src/pa_sakha_api/routes/me.py:48`; `routes/webhooks.py:69`).
- Another process may hold the unwrapped key for up to 60 seconds after a shred (observed, `db/keyring.py:17-20`).
- Backups still hold the wrapped keys until they age out; ADR 0017 caps that at 30 days and ADR 0022 proposes 7-day RDS backups (observed, ADR 0017 lines 23-24; ADR 0022 line 27).
- Shred already handles several versions, since it deletes by `user_id` (observed, `db/keyring.py:66`).

### 1.4 Every place sealed content lives

All rows bind to `user_id`, the table name, a column label and a row id through `field_aad`.
"App may update content" is the grant on the `pa_sakha_app` role.

| Location | Column label and row id in the associated data | Sealed by | App may update content |
|---|---|---|---|
| `events.content` | `events.content`, event id | `db/events.py:29-32` | No: `SELECT, INSERT, DELETE` (`0001:21`) |
| `entities.content` | `entities.content`, entity id | `memory/store.py:145`, `157` | Yes (`0006:116`) |
| `facts.content` | `facts.content`, fact id | `memory/store.py:288`, `384` | Yes (`0006:117-120`) |
| `fact_versions.content` | `fact_versions.content`, the fact id, not the version | `memory/store.py:194-196` | No (`0006:109`) |
| `memory_index_segments.content` | `memory_index_segments.content`, the segment's `id` column (the primary key is `user_id`) | `memory/retrieve.py:362-371` | Yes, all privileges (`0024:78`) |
| `items.content` | `items.content`, item id | `life.py:118`, `agent/tools.py:302`, `dump/extract.py:559` | Yes (`0007:93-95`) |
| `approvals.content` | `approvals.content`, approval id | `agent/guard.py:150` | No: only `status`, `decided_at` (`0009:82`) |
| `audit_log.content` | `audit_log.content`, entry id | `agent/guard.py:189` | No, and no delete: `SELECT, INSERT` (`0009:76`) |
| `questions.content` | `questions.content`, question id | `questions.py:143`, `232` | Yes (`0025:47`) |
| `messages.content` | `messages.content`, message id | `chat.py:259`, `rituals.py:488` | No (`0010:42`) |
| `rituals.content` | `rituals.content`, ritual id | `rituals.py:435` | No: only `status`, `completed_at` (`0011:101`, `0017:39`) |
| `pages.content` | `pages.content`, page id | `memory/pages.py:386`, `396` | Yes (`0014:84`) |
| `debug_captures.content` | `debug_captures.content`, capture id | `debug.py:114` | No (`0015:75`); rows expire |
| `connections.content` | `connections.content`, connection id | `connectors/calendar.py:91`, `97`, `217` | Yes (`0016:85-88`) |
| `calendar_events.content` | `calendar_events.content`, event id | `connectors/calendar.py:147` | Yes (`0016:89-91`) |
| `attachments.content` (file name) | `attachments.content`, attachment id | `documents.py:279` | No (`0023:70`) |
| `document_chunks.content` | `document_chunks.content`, chunk id | `documents.py:288` | No (`0023:70`) |
| Blob store, key `{user_id}/{attachment_id}` | `attachments.blob`, attachment id | `documents.py:241-266` | Overwrite by `put`; `attachments.blob_sha256` is a hash of the sealed bytes and the app cannot update it |
| `user_keys.wrapped_dek` | wrapped by the root key, bound to the text `user_keys`, the user id and the version (`db/keyring.py:13-14`) | `db/keyring.py:32-46` | No (`0001:20`) |

That is 17 sealed tables, one blob location and the wrapped keys themselves, which matches the 18 `LargeBinary` columns in `db/models.py` (observed, a search of the file).
The `dbos` schema holds ids only by rule and no sealed content (observed, project `CLAUDE.md` gotchas; not re-verified against the workflow code for this report).
The session cookie is sealed by a different secret, `PA_SAKHA_COOKIE_SECRET`, and is outside this report (observed, `services/api/src/pa_sakha_api/web_session.py:36`; `settings.py:106-107`).

### 1.5 What in the code a rotation would trip on (observed unless marked)

1. `KmsKeyWrapper.unwrap` passes the configured `KeyId` to `Decrypt` (`keys.py:64-68`), and nothing reads `user_keys.wrapper_key_id` after it is written (`db/keyring.py:43` is the only use outside the model and migration).
   AWS says that with a `KeyId` given, "If the ciphertext was encrypted under a different KMS key, the `Decrypt` operation fails" ([Decrypt](https://docs.aws.amazon.com/kms/latest/APIReference/API_Decrypt.html), sourced).
   So changing `PA_SAKHA_KMS_KEY_ID` to a new KMS key makes every existing user unreadable until it is changed back (my reading).
2. `Sealer` asks for the current version once and keeps it for its lifetime (`memory/store.py:79-86`), and `Keyring.current` is a plain read with no lock (`db/keyring.py:48-57`), so a transaction that began before version 2 was committed can still write a version 1 row after a re-seal has passed that table (my reading).
3. `_from_segment` catches `DecryptionError` and `ValidationError` only (`memory/retrieve.py:265-268`); a missing key version raises `KeyShreddedError` from `Keyring.get`, which is a different class (`crypto.py:21-26`), so a segment left under a destroyed version makes `snapshot` raise (my reading, not run).
4. All versions of one fact share the same associated data, because `fact_versions` binds to the fact id (`memory/store.py:194-196`, read at `rights.py:162`).
   A re-seal must use the same recipe, and it means two version blobs of one fact can be swapped without detection (my reading; a weakness that exists today, independent of rotation).
5. The blob key does not depend on the key version, and `original` refuses bytes whose hash differs from `attachments.blob_sha256` (`documents.py:241-242`, `340-352`), so re-sealing a blob in place has a window where the file and its row disagree.
6. Only `LocalBlobStore` exists; the S3 store the docstring mentions is not written (`documents.py:76-77`).
7. Row-level security means a rotation job sees one user at a time and cannot list users; existing cross-user jobs use `SECURITY DEFINER` roster functions (`0014_consolidation.py:150-151`, `0016_connections.py:113-114`).
8. An update of `facts.content` fires three triggers per row: it stamps `changed_version`, bumps `users.memory_version`, and drops every page citing the fact (`0024_memory_index.py:52-59`; `0020_memory_version.py:53-60`; `0014_consolidation.py:108`); an update of `entities.content` and any change to `items` drop pages too (`0014:127`; `0019_life_pages.py:60`).
9. The index segment is dropped by trigger only on delete, not on update (`0024_memory_index.py:90-97`), so a re-seal of facts leaves a segment sealed under the old version in place.

## 2. What rotation should mean here

### 2.1 Three jobs with one name

| Kind | What changes | What is rewritten | What it answers |
|---|---|---|---|
| (a) Re-wrap | The root key that wraps each user's data key | One `user_keys.wrapped_dek` per user and version; no content | A root key at the end of its period; moving to another KMS key, account or region; retiring a root key so that old backups of wrapped keys die with it |
| (b) Re-key and re-seal | The user's data key | Every sealed row and blob of that user | A data key that may have been seen; an envelope or algorithm change; a data key at the end of its period |
| (c) KMS automatic rotation | The key material inside one KMS key | Nothing in our database | A compliance rule that says "rotate yearly"; nothing else |

(my reading of the sources below)

### 2.2 What AWS KMS rotation does and does not do (sourced, checked 2026-10-02)

- Automatic rotation changes only the current key material: "When you use the rotated KMS key to decrypt ciphertext, AWS KMS uses the key material that was used to encrypt it", and the key id and ARN do not change ([Rotate AWS KMS keys](https://docs.aws.amazon.com/kms/latest/developerguide/rotate-keys.html)).
- Old material is never removed: "AWS KMS retains all key material for a KMS key with `AWS_KMS` origin, even if key rotation is disabled. AWS KMS deletes key material only when you delete the KMS key" (same page).
- It does not touch data: "Key rotation has no effect on the data that the KMS key protects. It does not rotate the data keys that the KMS key generated or re-encrypt any data protected by the KMS key. Key rotation will not mitigate the effect of a compromised data key" (same page).
- It is supported "only on symmetric encryption KMS keys with key material that AWS KMS generates" (same page).
- The period defaults to 365 days and can be set from 90 to 2560 days ([EnableKeyRotation](https://docs.aws.amazon.com/kms/latest/APIReference/API_EnableKeyRotation.html)).
- On-demand rotation starts a rotation at once, does not change the automatic schedule, and can be done "a maximum of 25 times per KMS key" ([RotateKeyOnDemand](https://docs.aws.amazon.com/kms/latest/APIReference/API_RotateKeyOnDemand.html)).
- Price: a key is USD 1 a month, and "the first and second rotation of the key adds $1/month", capped after the second; requests are USD 0.03 per 10,000 with 20,000 free a month ([AWS KMS pricing](https://aws.amazon.com/kms/pricing/), checked 2026-10-02).
- `ReEncrypt` "Decrypts ciphertext and then reencrypts it entirely within AWS KMS", can move a ciphertext to another KMS key or re-encrypt under the same key to change its encryption context, and needs `kms:ReEncryptFrom` and `kms:ReEncryptTo` ([ReEncrypt](https://docs.aws.amazon.com/kms/latest/APIReference/API_ReEncrypt.html)).
- Manual rotation means a new KMS key: "be sure to keep the original KMS key enabled so that AWS KMS can decrypt data that the original KMS key encrypted" ([Rotate keys manually](https://docs.aws.amazon.com/kms/latest/developerguide/rotate-keys-manually.html)).
- Deleting a KMS key has a waiting period of 7 to 30 days (default 30) and afterwards "you can no longer decrypt the data that was encrypted under that KMS key" ([Delete an AWS KMS key](https://docs.aws.amazon.com/kms/latest/developerguide/deleting-keys.html)).
- What this means here (my reading): after an automatic rotation, existing `wrapped_dek` values stay under the old material and still unwrap; new wraps use the new material; nothing in the application changes.
  To move an existing wrapped key onto the new material, call `ReEncrypt` with the same key and the same encryption context and store the result, which is kind (a).
  Because old material is kept for the life of the KMS key, only manual rotation followed by deletion of the old KMS key makes old wrapped keys (for example in a leaked backup) unopenable.

### 2.3 Cryptoperiods (sourced, NIST SP 800-57 Part 1 Rev. 5, May 2020)

- Symmetric data-encryption key: "An encryption key used to encrypt smaller volumes of data might have an originator-usage period of up to two years", and "Where data is maintained in encrypted form, a symmetric data-encryption key needs to be maintained until that data is re-encrypted under a new key or destroyed" (section 5.3.6, item 6; [PDF](https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-57pt1r5.pdf)).
- Symmetric key-wrapping key: "If a relatively small number of keys are to be wrapped under a key-wrapping key, the originator-usage period of the key-wrapping key could be up to two years" (section 5.3.6, item 7).
- Table 1 gives "< 2 years" originator use and "< OUP + 3 years" recipient use for both, and "About 1 year" for a symmetric master key.
- NIST also says why stored data gets longer periods: "Cryptoperiods are generally made longer for stored data because the overhead of generating new keys and re-encrypting all data that was encrypted using the old keys may be burdensome" (section 5.3.3.1).
- And it asks for a plan: "A compromise-recovery plan shall be documented and easily accessible" (section 5.5, page 51 of the PDF).
- These are recommendations for US federal systems, not a rule that binds this product (my reading).
- In NIST's terms, stopping new seals under version 1 ends its originator-usage period without any re-seal; the re-seal is what lets the old key be destroyed (my reading).

### 2.4 AES-GCM limits and whether they matter here

- NIST SP 800-38D section 8.3: with random nonces, "The total number of invocations of the authenticated encryption function shall not exceed 2^32, including all IV lengths and all instances of the authenticated encryption function with the given key" ([PDF](https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-38d.pdf), November 2007; the exponent is typeset as superscript in the PDF).
- NIST announced on 2024-03-06 that it "has decided to revise this publication" ([SP 800-38D page](https://csrc.nist.gov/pubs/sp/800/38/d/final)); I did not find or read a revised text, so the 2007 limit is the one used here.
- The code's scheme is the random construction: 12 random bytes per seal under one data key per user (observed, `crypto.py:82-85`).
- One seal is one invocation, whatever the size, so a row, a document and a whole index segment each count once (my reading).
- 2^32 is about 4.29 billion seals per user key.
- At 1,000 seals a day for one user, which is generous for messages, events, items, fact versions, page compiles, token refreshes and segment writes together, the limit is reached after about 11,800 years; at 100,000 a day, after about 118 years (my calculation: 2^32 / 1,000 / 365).
- The chance of two equal nonces among n seals is about n^2 / 2^97: about 6 in 10^18 after a million seals, and 2^-33 at the limit (my calculation).
- The local root key seals one wrapped key per user and version, so it would need billions of users to matter; KMS manages its own counters (my reading).
- Conclusion: nonce exhaustion is not a reason to rotate at this scale; if a single key ever sealed in bulk (a migration that re-seals in a loop many times a day for years), the count would need a second look (my reading).

### 2.5 Key versions in Tink and the AWS Encryption SDK

- Tink: "a Keyset is a list of keys, with one designated primary key", the primary encrypts and the others stay for decryption, and each key has "a key status which allows to disable keys without removing them from a keyset" ([Tink keysets](https://developers.google.com/tink/design/keysets)).
- Tink's rotation order: "First, the KMS should add a new key to the keyset (but not yet set it as a primary). Then, the new keyset needs to be rolled out to all binaries...Only then should the new key be made primary" (same page).
- Tink ciphertexts carry a 5-byte prefix, "1 byte version: `0x01`" and "4 bytes key hint: This is the key ID of the key used", and "these prefixes are not authenticated and cannot be relied on for security purposes" ([Tink wire format](https://developers.google.com/tink/wire-format)).
- The envelope here has the same shape, one format byte and a 4-byte key version, with one difference: the header is authenticated (observed, `crypto.py:84-85`), so the version in a blob can be trusted for "is anything still under version 1" (my reading).
- Tink's "roll out before making primary" step exists because binaries hold keysets; here every process reads `user_keys` from the database on each `Keyring.current`, so a committed version 2 is visible to all at once, and the only laggards are transactions already in flight (my reading, from `db/keyring.py:48-57`).
- The AWS Encryption SDK "encrypts each message with a unique data key" and stores the encrypted data key in the message, which removes re-seal from data-key rotation at the cost of one wrapped key per row ([concepts](https://docs.aws.amazon.com/encryption-sdk/latest/developer-guide/concepts.html)).
  ADR 0017 chose one key per user so that deleting a few rows shreds everything; a key per row would put a wrapped key in every row of every backup (my reading).
- The same page describes key commitment, a property plain AES-GCM lacks: "it's possible to decrypt a ciphertext under two different keys".
  It matters when an attacker can choose keys; here the application picks the key by user and version, so I see no present attack, and the format byte leaves room for a committing format later (my reading).
- Google Cloud KMS states the same split as AWS: "data encrypted with previous key versions isn't automatically re-encrypted with the new key version", and to retire a version you "re-encrypt your data" and verify "a key version is no longer in use before destroying the key version" ([Cloud KMS key rotation](https://docs.cloud.google.com/kms/docs/key-rotation)).

### 2.6 Where the sources disagree

1. How often: Google's page gives "such as every 90 days" as an example, AWS defaults to 365 days, NIST allows up to two years for low-volume data and wrapping keys.
   These are a vendor example, a vendor default and a standard's upper bound, not a contradiction; I trust NIST for the principle (period follows volume and the cost of compromise) and treat the vendor numbers as defaults.
2. How many messages: AWS writes that "When 256-bit data keys encrypt millions of messages they can become exhausted", while NIST's stated limit for random-nonce GCM is 2^32, about 4.3 billion.
   I trust the NIST number, which is the specification; the AWS sentence is general advice for keys used once or a few times, and it does not state a mode or a bound.
3. On-demand rotations per key: the AWS API reference says 25; my memory of the 2024 launch was 10, and I did not open the launch post.
   I trust the API reference as read today.

## 3. When each kind is actually needed

| Event | What is exposed | What to do | Kind |
|---|---|---|---|
| Credentials that may call `kms:Decrypt` leak (the task role), and the database was readable too | Every data key the attacker unwrapped, so every user in the worst case | Revoke the credentials first; then new data keys and a re-seal for the affected users; re-wrap alone does nothing, since the data keys themselves are known | (b) for all affected |
| The same, but the database was not readable | Nothing: `Decrypt` without the wrapped keys opens nothing | Revoke; check CloudTrail; optional on-demand KMS rotation for the record | (c) at most |
| A database dump or backup leaks, KMS access intact | Ciphertext and wrapped keys, unreadable without KMS | Nothing cryptographic is forced; to make that copy dead for ever, move to a new KMS key, re-wrap, and delete the old KMS key after the backup window | (a) then delete the old root |
| One user's data key is seen (a memory dump, a log bug) | That user's content, in any copy the attacker has or gets | New data key and re-seal for that user; old ciphertext copies already taken stay readable to the attacker | (b) for one user |
| The local root key leaks (`PA_SAKHA_LOCAL_ROOT_KEY`) | Local and test data only: staging and production refuse a local key (observed, `keys.py:20-28`) | Generate a new one; local data can be dropped | none in production |
| Staff offboarding | With KMS, staff hold IAM permissions, not key bytes; "The key material never leaves AWS KMS unencrypted" (sourced, rotate-keys page, said there of multi-Region copies) | Remove IAM access; rotate only if logs show `Decrypt` calls outside the service | none, or (b) |
| A scheduled period ends | Nothing | KMS automatic rotation for the root; for data keys, a founder choice (section 6) | (c), optionally (a) and (b) |
| The envelope or algorithm changes (for example a committing format) | Nothing | Add format 2, then run the same re-seal with "header is not the target" as the predicate | (b) machinery, same key or a new one |

- A re-seal after a data key compromise does not make stolen ciphertext safe; it protects new writes and any copy the attacker did not already take (my reading; NIST: "confidence in the confidentiality of the data is reduced with the passage of time").
- Realistic before launch: none of these as an operation, because staging is not live (ADR 0022 is Proposed) and there is no production data (my reading).
- What is realistic to need on short notice after launch is kind (b) for one user or all users, and it cannot be improvised: it touches 17 tables, grants and a blob store (my reading).
- Kind (c) is one line of infrastructure code when the KMS key is created (my reading).

## 4. A design for this codebase, smallest first

Everything in this section is my recommendation unless marked.

### 4.1 Step zero: three fixes that cost little and unblock the rest

1. Unwrap with the key the row names: pass `user_keys.wrapper_key_id` into `KeyWrapper.unwrap`, and let the KMS wrapper use it as `KeyId` after checking it against a configured set of accepted key ids.
   AWS allows omitting `KeyId` for symmetric keys but calls naming it "a best practice" (sourced, Decrypt page), so keep naming it, from the row.
2. Catch `KeyShreddedError` beside `DecryptionError` in `_from_segment`, so an unreadable segment always means "decrypt the facts instead".
3. Add a registry of sealed locations in one module (table, row-id column, column label), and a test that walks `Base.metadata` for every `LargeBinary` column and fails when one is in neither the registry nor an explicit exclusion (`user_keys.wrapped_dek`).
   This test is the guard against the worst failure in section 5: a new sealed table that rotation does not know.

As built, 2026-10-02: all three are in `main`.
`KeyWrapper.unwrap` takes the row's `wrapper_key_id`; the KMS wrapper asks KMS with it after checking it against the configured key and `PA_SAKHA_KMS_OLD_KEY_IDS`, and refuses a row that names any other key.
The row records the value the process was configured with, so `PA_SAKHA_KMS_KEY_ID` should be a key id or ARN and not an alias: an alias moved to a new key would name the wrong key for old rows.
The segment defect of section 1.5 item 3 was reproduced by a test before the fix (a segment sealed under a version whose key row is deleted made retrieval raise).
The registry is `pa_sakha_core/db/sealed.py`, held by `tests/test_sealed.py`.

### 4.2 Data model

- Keep "current is the highest version": it is what the code does, and a committed insert is seen by every process at once, so a separate "active" pointer adds a second source of truth without removing a race (my reading of section 2.5).
- Add two nullable timestamps to `user_keys`: `superseded_at` (set on version N when N+1 is created) and `resealed_at` (set when a verification pass found nothing under it).
- Grant the rotation role `UPDATE (wrapped_dek, wrapper_key_id, superseded_at, resealed_at)` on `user_keys`; the app role keeps `SELECT, INSERT, DELETE`.
- Add `Keyring.rotate(session, user_id)`: read the highest version, create the next, unwrap what was just wrapped and compare before commit, stamp `superseded_at` on the old one.
  Two rotations at once collide on the primary key and one fails, which is the wanted outcome (my reading of `0001:46-49`).
- No cursor or progress table: progress is the data itself (section 4.4).
- A roster function in the style of `consolidation_roster()` returns `(user_id, version)` pairs that are superseded and not yet resealed, so a sweep can find unfinished work without reading across users.

### 4.3 Kind (a): re-wrap, no data rewrite

- For each `user_keys` row whose `wrapper_key_id` (or, for the same KMS key after an automatic rotation, whose age) is not the target: unwrap and wrap again, or call `ReEncrypt` with the row's source key, the destination key and the same encryption context on both sides, then update `wrapped_dek` and `wrapper_key_id` in one statement.
- `ReEncrypt` keeps the data key inside KMS; unwrap and wrap puts it in process memory, where it already is on every request, so either is acceptable and `ReEncrypt` is one call instead of two (my reading).
- Idempotent by predicate: a row already under the target is skipped.
- Cost: one request per row, USD 0.03 per 10,000 (sourced), so 100,000 users is about USD 0.30 (my calculation).
- The local wrapper needs a way to hold two root keys by id for the test of this path; nothing more.
- The old KMS key may be deleted only when no `user_keys` row names it in the live database and the newest backup that names it has aged out; the KMS waiting period of 7 to 30 days fits ADR 0022's 7-day backups (my reading).

### 4.4 Kind (b): re-key and re-seal, safe to interrupt

The predicate that drives everything: a row is "old" when its first five bytes are not `0x01` followed by the target version.
In SQL that is roughly `substring(content from 1 for 5) <> :target_header` on a `bytea` column, with the header built by the application (my reading; not run against Postgres 18).

Order of operations for one user:

1. Begin: take the user's row lock (`one_writer`), call `Keyring.rotate`, delete the user's index segment, commit.
   From this commit every new `Sealer` writes the new version.
2. For each registry table, in batches of a few hundred rows: select old rows by the predicate, and for each one open the bytes with the old key, seal the same bytes with the new key and the same associated data, open the new blob once to prove the binding, then `UPDATE ... SET content = :new WHERE id = :id AND content = :old`.
   The re-seal works on bytes and never parses the JSON inside, so a content schema that has drifted cannot stop it (my reading of report 19 section 5.4).
3. Order of tables: `entities`, `facts`, `fact_versions` first with the row lock held per batch; then the tables no memory writer touches (`events`, `messages`, `items`, `approvals`, `questions`, `audit_log`, `rituals`, `connections`, `calendar_events`, `attachments`, `document_chunks`, `debug_captures`); `pages` last.
4. Blobs (section 4.9).
5. Rebuild: call `store_index`, which seals a new segment under the new key; pages recompile on the next read.
6. Verify (section 5), stamp `resealed_at`.
7. Destroy the old version later (section 4.10).

Why it is safe to stop anywhere:

- Each batch is one transaction; a crash loses at most one batch.
- A second run selects by the same predicate, so rows already re-sealed are not touched again and their ciphertext does not change.
- The compare-and-swap on the old bytes means a row that someone else changed between read and write is left alone; if that writer used the old key it is still "old" and the next pass takes it.
- Reads never notice: section 1.1 shows readers pick the key from the blob.

As built, 2026-10-03 (`pa_sakha_core.db.reseal`, migration 0033): steps 1, 2 and 3 for the rows in Postgres.
`Keyring.rotate` makes the next version, opens its own wrap before storing it and stamps `superseded_at` on the old one; `start` takes the row lock, rotates and drops the index segment; `reseal` rewrites each table's old rows in batches with the compare-and-swap, memory tables under the row lock; `remaining` is the header count per table.
The role is `pa_sakha_rotator`: `SELECT` and `UPDATE (content)` on the sealed tables, and what the fact, entity and item triggers do with invoker rights (the memory version, the version counter, deleting pages).
Two things differ from the text above.
The compare-and-swap names the row by the column its content is bound to and by the old bytes, since `fact_versions` has no `id` of its own.
Pages are not sealed again in practice: rewriting a fact drops the pages that cite it, and the next read compiles them under the new key.
Tested: every row under the new header and the export unchanged, with the old key row then deleted and everything still read; a run stopped part way and finished by the next, with rows already done left byte for byte; a row changed between read and write left to its writer; a wrong binding stopping before any write; the rotator unable to see or change another person's rows; the app role still unable to change an audit row and the rotator unable to change any other column; a key that does not unwrap to itself never stored.
Blobs (4.9) built the same day: the key of a file's bytes is `{user}/{attachment}.{sha256}` (a dot, not a third path part, so a file stored under the earlier key `{user}/{attachment}` can lie beside it and is still read); `reseal_files` writes the new object, then moves `attachments.blob_sha256` with the compare-and-swap; the old object stays; deleting a document removes every object that starts with its prefix, which the store can now list.
Not built: `resealed_at`, the roster, the sweep for objects no row names, destroying the old version (4.10), the workflow on the memory queue (4.6), re-wrap (4.3). An old version is therefore kept, and stays readable.

As built, 2026-10-04 (migration 0034): the check, the destroying and the job, with three differences from sections 4.2, 4.6 and 4.10.
`verify` counts headers, then opens every row and file with the current key alone, and only then stamps `resealed_at`; anything left under an older key takes the stamp away again.
`destroy` runs 30 days after the stamp (A-47): in one transaction it locks the key rows, counts and opens everything once more, deletes the stored files sealed under the old version that no row names, and then the key rows.
First difference: no `FOR KEY SHARE` in `Keyring.current`.
With 30 days between the check and the destroying, a transaction that read the old version as current cannot still be open, so nothing that seals pays for a lock or dirties the key row; a row written under the old key after the check is found by the recount, the key is kept and its 30 days start again (tested).
The soak in section 4.10 was a few days and bounded by the backup window; the rule here holds only while the keep time stays far above the longest transaction.
Second difference: the rotator may `DELETE` from `user_keys`, held by a restrictive policy to versions that are superseded and stamped, so the role can never delete a current key whatever its code does (tested).
Third difference: no workflow on the memory queue.
The job is a command of its own, `python -m pa_sakha_core.db.reseal start|finish <user id>` and `sweep`, which reads `rotation_roster()` (the ids of people with a superseded version, executable by the rotator alone) and finishes or destroys for each; one person's failure does not stop the rest.
A batch on the memory tables takes the person's row lock as every writer does, so the queue adds nothing to safety, and the API's database login stays outside the rotator role, which is the stricter reading of A-47.
The sweep for objects no row names is narrower than section 4.9: only objects under a version being destroyed are deleted, since a store without object ages cannot tell an orphan from an upload in flight; an orphan under the current key stays until its document or account is deleted.
Re-wrap (4.3) was built the same day (migration 0035): `Keyring.rewrap` unwraps each of a person's data keys with the root key its row names and wraps it under the current one, opens the new wrap and compares before storing, and replaces the row only if it still holds what was read; `python -m pa_sakha_core.db.reseal rewrap` does it for everyone `rewrap_roster(key_id)` lists.
It uses unwrap and wrap, not `ReEncrypt`, so the wrapper keeps its two operations; it acts on rows that name another key id, not on the age of a wrap inside one KMS key.
The local wrapper was not given a second root key: the tests use two KMS keys in `moto`, which answers the question in section 8 for `Encrypt` and `Decrypt` with two keys (`ReEncrypt` was not tried).
Still not built: an S3 store with its versioning rules, the scheduled run of `sweep` in deployment, and the rotation drill (section 7, item 8).
Measured on 2026-10-04 on a local machine, one person with 20,000 facts and 300 entities: the re-seal of 20,300 rows took 22.8 s (about 1.1 ms a row, so the person's row lock is held about 0.2 s for a batch of 200), `verify` 0.47 s and `destroy` 0.48 s; the first retrieval afterwards, with the index segment dropped, took 1.9 s. At 2,000 facts: 2.5 s, 0.08 s, 0.08 s and 0.16 s.
The ADR is [0032](../adr/0032-key-rotation.md) (Proposed) and the page for after a compromise is [after-a-key-compromise.md](../architecture/after-a-key-compromise.md).

### 4.5 Reads while two versions coexist

- Nothing to build: `Sealer.open`, `read_event_text` and `documents.original` already resolve the version per blob (observed, section 1.1).
- A request that touches rows of both versions pays one extra unwrap, cached for 60 seconds with KMS (observed, `db/keyring.py:70-84`).
- The retrieval cache holds decrypted content keyed by `memory_version`, so it is indifferent to key versions; the fact updates bump the version and it reloads once (observed, `memory/retrieve.py:306-331`).

### 4.6 The row lock and the memory queue

- Run the re-seal as a workflow on the memory queue with the user as the partition key, so it never overlaps extraction, consolidation or an index build for that user (observed: `partition_concurrency=1` at `services/api/src/pa_sakha_api/workflows.py:607-612`).
- Workflow input is the user id and the target version only, which respects the "ids only" rule for the `dbos` schema.
- It is a new workflow, so no `DBOS.patch_async` is needed (my reading of the project gotcha).
- Chat-path writers do not use the queue; they take `one_writer` (observed, `memory/store.py:202-209`).
  So each batch on `entities`, `facts` and `fact_versions` takes `one_writer` first, as every writer must, and holds it only for that batch.
  A chat turn's `remember` then waits for one batch at most, not for the whole user.
- Taking the lock first also matches the lock order the fact triggers need: a fact update locks the user's row through `bump_memory_version` (observed, `0020_memory_version.py:47-48`; the ordering rule is at `memory/store.py:206-208`).
- Tables outside memory need no lock; the compare-and-swap is enough.

### 4.7 The append-only tables: `audit_log`, `fact_versions`, `events`, `messages`

- The choice is between rewriting their ciphertext and keeping the old key for ever.
  Keeping the old key defeats the purpose after a compromise, since the audit log holds exact recipients and content (observed, `db/models.py:453-454`).
- So re-seal them, but not as the app role: create a role `pa_sakha_rotator` (no login, no `BYPASSRLS`) with `SELECT` and `UPDATE (content)` on the registry tables and nothing else.
  The existing policies are created without a `TO` clause, so they bind this role as well and it stays inside `app.user_id` (observed, `0001:78`, `0009:80`; my reading of Postgres policy defaults, not re-read today).
- The app role's grants do not change: `audit_log` stays insert-and-read for it, and `events`, `messages`, `fact_versions` stay without update.
- What a re-seal changes in an audit row is the ciphertext bytes only; every plaintext column, the id, and the decrypted content stay identical, and the test in section 5 asserts that.
- Whether that still counts as "append-only" in what users are told is a founder decision (section 6).

### 4.8 Index segment and pages

- Segment: delete it in step 1 and let `store_index` write a new one at the end; never re-seal it in place.
  ADR 0026 already says "key rotation rebuilds the index", and `store_index` is the only writer allowed (observed, ADR 0026 line 40; project gotcha).
  Between the two, readers fall back to decrypting every fact, which is the designed path (observed, `memory/retrieve.py:321-327`).
- Pages: the fact, entity and item updates drop the pages that cite them by trigger (section 1.5 item 8), and compiling is deterministic code with no model call (observed, `memory/pages.py:1-18` and its imports).
  Re-seal whatever pages remain in the last table pass; deleting them all instead is equally correct, since reads recompile what is missing.
- A side effect to accept: every fact gets a new `changed_version`, so the next `store_index` sees a drift above `REBASE_AT` and rebuilds, which is what is wanted (observed, `memory/retrieve.py:59`, `346-354`).

### 4.9 Blobs

- Problem: one fixed key per document, a hash of the sealed bytes in a row, and two stores (file and row) that cannot commit together (section 1.5 item 5).
- Smallest safe change: make the blob key content-addressed, `{user_id}/{attachment_id}/{blob_sha256}`, so the row names exactly the object it means.
- Re-seal of one document: read and open the old object, seal with the new key, `put` under the new hash, then update `attachments.blob_sha256` with the same compare-and-swap, commit, and leave the old object in place.
- A crash after `put` and before commit leaves an unreferenced sealed object, which is harmless and is removed by a sweep that lists the user's prefix against the rows.
- Old objects are deleted after the backup window, not at once: database backups do not contain blobs, so a database restored to a point before the re-seal needs the old object to still exist (my reading).
- On S3 with versioning on, an overwrite or a plain delete keeps the earlier version: "a simple `DELETE` cannot permanently delete an object" and "To delete versioned objects permanently, you must use `DELETE Object versionId`" (sourced, [S3 deleting object versions](https://docs.aws.amazon.com/AmazonS3/latest/userguide/DeletingObjectVersions.html), checked 2026-10-02).
  The S3 store is not written yet (observed), so decide versioning and a lifecycle rule when it is; account deletion has the same question.

### 4.10 Backups, and when the old version may be destroyed

- A backup taken before the rotation holds old ciphertext and the old wrapped key together, so it restores to a readable state on its own; destroying the old version in the live database does not break it (my reading).
- A restore to a point in the middle of a re-seal holds both versions and both keys, which is the coexistence case and reads normally (my reading).
- After a compromise, backups that predate the rotation still hold content under the exposed key until they age out; shortening that means deleting backups early, which trades recovery for exposure and is a founder call (section 6).
- Destroying the old `user_keys` row gains little security after a compromise (the attacker has the key, not the row) and risks real loss if any row was missed; so do it late (my reading).
- Conditions, all in one transaction that first locks the old key row `FOR UPDATE`:
  1. `resealed_at` is set and older than a soak period shorter than the backup window, so a missed row is still recoverable from backup.
  2. The header count for the old version is zero in every registry table.
  3. No blob referenced by `attachments` carries the old header.
  4. No `memory_index_segments` row carries the old header.
- To make condition 2 hold against writers in flight, `Keyring.current` takes `FOR KEY SHARE` on the row it returns; the destroyer's `FOR UPDATE` then waits for every transaction that sealed with the old key, and counts after they have committed.
  Postgres: `FOR KEY SHARE` blocks `SELECT FOR UPDATE` and `DELETE` and nothing else, and locking clauses require "`UPDATE` privilege as well (for at least one column of each table so selected)" (sourced, [explicit locking](https://www.postgresql.org/docs/current/explicit-locking.html), [SELECT](https://www.postgresql.org/docs/current/sql-select.html)).
  So the app role needs an `UPDATE` grant on one harmless `user_keys` column for this, which is a small change to "keys are never updated in place" and should be said in the migration (my reading; the lock's cost on every seal was not measured).
- Without that lock, the fallback is a wait longer than the longest transaction before the final count; the turn deadline is 180 seconds (observed, `chat.py:525`), but workflow steps have no such bound that I found, so the lock is the safer choice (my reading).

## 5. Failure modes and tests

| Failure | What happens with the design above | Test |
|---|---|---|
| Crash halfway through a table | Mixed versions; reads work; a second run finishes | Stop after k rows, read everything through `rights.export`, run again, assert all headers are the target and rows done in the first run kept their exact bytes |
| Crash between creating version 2 and re-sealing anything | New writes use version 2, old rows stay; the roster finds the unfinished rotation | Create only, then run the sweep |
| A row written with the old key during the re-seal | The next pass re-seals it; destroy waits on the key share lock and then counts it | Make a `Sealer`, seal once to pin version 1, rotate fully in another session, insert with the pinned sealer, assert verify reports one row and destroy refuses |
| A concurrent content change between read and write | Compare-and-swap updates nothing; the writer's value stands | Change `items.content` between the rotation's read and its update |
| Wrong associated data in the registry (for example `fact_versions` bound to its own key instead of the fact id, or a segment bound to `user_id` instead of its `id`) | The old blob fails to open and the batch stops before writing; if the seal side were wrong, the open-after-seal check fails before the update | A registry entry with a wrong row-id column must raise and change nothing |
| A sealed table missing from the registry | The header count never sees it; destroying the old key would lose it | The `LargeBinary` metadata test in section 4.1; and the "open everything" check below |
| Something still opens only with the old version | Must be found before destroy | Two checks: the SQL header count per table, and a full read of every row and blob through a keyring that refuses the old version (it also catches a wrong binding that a header count cannot) |
| Segment left under the old version | Dropped in step 1; `_from_segment` falls back if one is ever met | After destroy, `snapshot` returns the same facts and a new segment has the target header |
| Blob put, row not updated | Row still names the old object, which still opens; an orphan remains | Fail between `put` and commit, open the document, run the orphan sweep |
| Row updated, old blob deleted too early, database restored | The restored row names an object that is gone | A restore drill with a rotation between backup and restore (needs staging) |
| The rotation role reaches another user | Row-level security must stop it | Run a batch with `app.user_id` set to A and ids of B |
| The app role can now change audit rows | It must not | Assert `UPDATE audit_log` as `pa_sakha_app` still fails, and that the rotation role can change `content` and no other column |
| A forgotten fact comes back through an index built during rotation | The live-count check and the delete trigger already guard this | Forget a fact mid-rotation and search for it afterwards |
| The KMS wrap of the new key is unusable | Unwrap-and-compare inside `rotate` fails before commit | A wrapper that returns garbage once |
| A shred during a rotation | All versions go; the workflow finds no key and ends | Delete the account mid-rotation |

- The existing KMS tests use `moto` (observed, `packages/core-py/tests/test_kms.py:20-28`); whether `moto` implements `ReEncrypt` and rotation faithfully was not checked.
- A rotation drill belongs beside the restore drill ADR 0022 already plans: rotate one synthetic user in staging each month and read everything back (my recommendation).

## 6. Founder decisions and plain engineering

Founder decisions:

1. May the ciphertext of an `audit_log` row be rewritten by a dedicated role during a re-seal, with the plaintext provably unchanged, or must audit rows stay byte-for-byte fixed (which means their key version can never be destroyed)?
2. Scheduled periods: KMS automatic rotation on at 365 days (about USD 1 to 2 a month more per key after the first rotations, sourced), and whether data keys are rotated on a schedule at all or only on an event; NIST's suggestion is under two years of use for sealing.
3. What users are promised: whether the privacy policy mentions rotation, and what a person is told when their key is rotated because of an incident (the notification duty itself is a legal question this report did not research).
4. After a compromise, whether backups that predate the re-seal are deleted early, which shortens the exposure and removes the ability to restore to those days.
5. Who may run a rotation in production, and whether each run is recorded for the user the way break-glass debug reads are.
6. Whether a person can ask for a rotation themselves; my recommendation is no, since it adds a costly action with no clear benefit to them.
7. The soak period before an old version is destroyed, bounded by the backup window (7 days proposed in ADR 0022, 30 days in ADR 0017).

Plain engineering:

- The three fixes in section 4.1.
- The registry, `Keyring.rotate`, the byte-level re-seal with compare-and-swap, the roster function, the rotation role and its grants.
- The memory-queue workflow and its use of `one_writer`.
- Dropping and rebuilding the segment; leaving pages to the triggers.
- The content-addressed blob key and the orphan sweep.
- The header-count and open-everything verification, and the destroy guard.
- Enabling automatic rotation in the OpenTofu code once the period is chosen.
- An ADR that records "rotation" as the three kinds, the append-only choice and the destroy rule, since ADR 0017 and ADR 0026 both mention rotation without defining it.

## 7. Recommendation in order

1. Fix the unwrap to use `user_keys.wrapper_key_id`, and catch `KeyShreddedError` in `_from_segment`; both are small and one of them is an outage waiting for the first KMS key change.
2. Add the sealed-location registry and the `LargeBinary` completeness test.
3. Ask the founder questions 1, 2 and 7 of section 6, and write the ADR.
4. Build `Keyring.rotate`, the rotation role, and the byte-level re-seal for database rows, with the tests of section 5 on the local wrapper.
5. Add the destroy step with both verifications and the key share lock, kept behind the soak period.
6. Change the blob key to be content-addressed and add blob re-seal and the orphan sweep, before the S3 store is written rather than after.
7. Add re-wrap (kind a) with `ReEncrypt`, and the two-key local wrapper for its tests.
8. When staging exists: turn on KMS automatic rotation, set the S3 versioning and lifecycle rules, and run one rotation drill together with the first restore drill.
9. Write the compromise-recovery page in `docs/` that names who does what, as NIST asks, once steps 4 to 7 exist.

## 8. Not verified

- Nothing in section 4 was run; the SQL header predicate, the compare-and-swap under `READ COMMITTED`, the `FOR KEY SHARE` behaviour through SQLAlchemy and the trigger effects of a content-only update were reasoned from the migrations and the Postgres pages, not executed.
- The claim that a segment under a destroyed version makes `snapshot` raise comes from reading `retrieve.py:265-268` and `crypto.py:21-26`; it was not reproduced.
- That policies without a `TO` clause apply to a new role was taken from memory of the Postgres documentation, not re-read today.
- The cost of a key share lock on every `Keyring.current` call was not measured.
- Whether `moto` supports `ReEncrypt`, on-demand rotation or several key materials was not checked.
- The seals-per-day figure in section 2.4 is an assumption, not a measurement from this code.
- The `dbos` schema was taken to hold no sealed content on the strength of the project rule; the workflow code was not audited for it here.
- The S3 behaviour is from the AWS page; no bucket exists and no S3 store is written.
- NIST SP 800-38D is under revision; I did not find or read a draft of the revision, so the limit quoted is the 2007 text.
- The 2024 AWS launch post for on-demand rotation was not opened; the limit of 25 is from the API reference as fetched today.
- AWS and Google pages were read as text returned by a fetch tool, not in a browser; quotes are as returned.
- Tink quotes came through the same tool as short extracts; the page was not read in full.
- The legal duty to notify users after a key compromise was not researched.
- The line numbers are from the tree between commits 192fc60 and 1b6e8a2; a commit landed while this was written and was not diffed.

## Sources (all accessed 2026-10-02)

- AWS KMS, Rotate AWS KMS keys: https://docs.aws.amazon.com/kms/latest/developerguide/rotate-keys.html
- AWS KMS, Rotate keys manually: https://docs.aws.amazon.com/kms/latest/developerguide/rotate-keys-manually.html
- AWS KMS API, EnableKeyRotation: https://docs.aws.amazon.com/kms/latest/APIReference/API_EnableKeyRotation.html
- AWS KMS API, RotateKeyOnDemand: https://docs.aws.amazon.com/kms/latest/APIReference/API_RotateKeyOnDemand.html
- AWS KMS API, ReEncrypt: https://docs.aws.amazon.com/kms/latest/APIReference/API_ReEncrypt.html
- AWS KMS API, Decrypt: https://docs.aws.amazon.com/kms/latest/APIReference/API_Decrypt.html
- AWS KMS, Delete an AWS KMS key: https://docs.aws.amazon.com/kms/latest/developerguide/deleting-keys.html
- AWS KMS pricing: https://aws.amazon.com/kms/pricing/
- AWS Encryption SDK, concepts: https://docs.aws.amazon.com/encryption-sdk/latest/developer-guide/concepts.html
- Amazon S3, Deleting object versions from a versioning-enabled bucket: https://docs.aws.amazon.com/AmazonS3/latest/userguide/DeletingObjectVersions.html
- NIST SP 800-57 Part 1 Rev. 5, Recommendation for Key Management: https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-57pt1r5.pdf
- NIST SP 800-38D, Galois/Counter Mode: https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-38d.pdf
- NIST SP 800-38D publication page and revision note: https://csrc.nist.gov/pubs/sp/800/38/d/final
- Google Tink, keysets: https://developers.google.com/tink/design/keysets
- Google Tink, wire format: https://developers.google.com/tink/wire-format
- Google Cloud KMS, key rotation: https://docs.cloud.google.com/kms/docs/key-rotation
- PostgreSQL, explicit locking: https://www.postgresql.org/docs/current/explicit-locking.html
- PostgreSQL, SELECT (locking clause privileges): https://www.postgresql.org/docs/current/sql-select.html
