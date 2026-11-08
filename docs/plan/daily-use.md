# The founder's two weeks of daily use (B8)

The brain gate's longest item is two weeks of the founder using Sakha for their own day (B8, #120, A-23), so it starts first, by 2026-10-30 for the 2026-11-13 target ([work plan from Day 22](implementation-plan.md#work-plan-from-day-22-2026-10-29-four-lanes-in-order)).
This page says what has to be in place once, how the stack is started and stopped on demand, and what the two weeks produce.
It was checked against the code and the local settings on 2026-10-29 (setting names and counts only, never values).

## Once, before the first day (the founder)

1. A local root key for the founder's data.
   `pa_sakha_core.keys.create_key_wrapper` refuses to start without `PA_SAKHA_LOCAL_ROOT_KEY` in `local`, and it is not set in `.env` today.
   Generate it with `python -c "import base64, os; print(base64.b64encode(os.urandom(32)).decode())"` and put it in `.env` yourself (the assistants never write `.env`).
   Keep a second copy off this laptop: every data key is wrapped by it, so losing it loses everything written in the two weeks, and changing it later means `pa_sakha_core.db.reseal rewrap`.
2. A clean account.
   The `pasakha` database holds 2 users from earlier development runs; their data keys are wrapped by whatever root key those runs had, so a new key leaves them unreadable.
   The founder's account is created on first sign-in.
   Whether to delete those two (through `db.erasures.erase`, never by hand) is the founder's call.
3. How the phone reaches the API.
   Sign-in is `auth_mode = "dev"`: `pa_sakha_api.auth.DevProvider` takes any token of the form `dev:<subject>`, so anyone who can reach the API can be the founder.
   It must therefore never listen on a network others share, and `python -m pa_sakha_api` refuses a `--host` other than loopback or a Tailscale address (100.64.0.0/10) while sign-in is dev.
   Two safe ways: a USB cable with `adb reverse` (apps/mobile/README.md step 4), which works only beside the laptop; or the API bound to the laptop's Tailscale address, reachable from the phone anywhere on the founder's own tailnet.
   Away from the laptop the phone needs more than the API: a debug build loads its JavaScript from Metro on port 8081 and fixes `EXPO_PUBLIC_PA_SAKHA_API` when Metro bundles, and it crashes on about one cold start in eight (#111).
   A release build refuses plain HTTP by default, and Android's exceptions take host names, not an address range ([report 33](../research/33-tailscale-and-groq-limits.md)).
   So for daily use away from the laptop the API stays on 127.0.0.1, `tailscale serve 8000` (in the foreground, ended with the API) gives it the laptop's `https://<machine>.<tailnet>.ts.net` name with a Let's Encrypt certificate, and the writer builds a release APK with that address fixed in it.
   The founder turns on HTTPS certificates once, on the DNS page of the Tailscale admin console.
   WorkOS sign-in (`auth_mode = "workos"`, ADR 0016) is the real fix and waits on Q-16.
4. A cookie secret, so the browser stays signed in across restarts.
   Without `PA_SAKHA_COOKIE_SECRET` each API start makes a new one (`web_session.CookieSealer`), and the web app signs in again at every start.
   Generate it with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` and put it in `.env` beside the root key.
5. Optional: alerts.
   With `PA_SAKHA_ALERT_PUSHOVER_TOKEN` and `PA_SAKHA_ALERT_PUSHOVER_USER` set, the hourly health check reaches the founder's phone (`pa_sakha_core.alerting`); neither is set today, so problems show only in the API's log and `python -m pa_sakha_core.ops health`.

## Each day, on demand

Nothing starts at boot (CLAUDE.md rules): the founder starts the stack when they use it and stops it after.

`tools/stack.sh start` does the first three steps below in one go (the API and `tailscale serve` as transient units, which a restart ends), `tools/stack.sh status` says what is up, including `/health` through the tailnet address, and `tools/stack.sh stop` ends it; after a restart, `start` again.
The steps one by one:

| Step | Command (from the repo root) |
|---|---|
| Database | `docker compose -f infra/docker-compose.yml up -d` |
| Schema at head | `.venv/bin/alembic -c packages/core-py/alembic.ini upgrade head` |
| API | `.venv/bin/python -m pa_sakha_api`, and for the phone away from the laptop `tailscale serve 8000` beside it; to keep both running with no terminal open, as transient units that end with the session: `systemd-run --user --unit pa-sakha-api --working-directory "$PWD" .venv/bin/python -m pa_sakha_api` and `systemd-run --user --unit pa-sakha-tsserve tailscale serve 8000` |
| Web | `pnpm --filter @pa-sakha/web dev`, then http://localhost:5173 |
| Android | the debug build with `EXPO_PUBLIC_PA_SAKHA_API` pointing at the API (apps/mobile/README.md) |
| Stop | Ctrl-C the API and web (or `systemctl --user stop pa-sakha-api pa-sakha-tsserve`), then `docker compose -f infra/docker-compose.yml stop` |

`main` is what the founder runs; a merge during the two weeks reaches the founder's stack at the next start, after `alembic upgrade head`.

## Back up each evening

Everything the two weeks write lives on this laptop's system disk, which has filled once and stopped Postgres: the database in the Docker volume `pa-sakha_db`, the sealed files in `~/.local/share/pa-sakha/blobs` (`PA_SAKHA_BLOB_DIR`), and the root key in `.env`.
With the stack running, `tools/stack.sh backup` does the three lines below and counts the tables in the dump it wrote (the first was taken on 2026-11-03: 56 tables). By hand, from the repo root:

```sh
B="/run/media/tonibirat/New Volume/pa-sakha-backups/$(date +%F)"; mkdir -p "$B"
docker compose -f infra/docker-compose.yml exec -T db pg_dump -U pasakha -Fc pasakha > "$B/pasakha.dump"
tar -C ~/.local/share/pa-sakha -czf "$B/blobs.tgz" blobs
```

The root key is never copied beside the backup: a dump and its key together are the founder's whole life in clear.
Each backup deletes the ones older than 30 days, as the privacy policy promises: a deletion stays on record for 35 days, so an older backup would bring a deleted account back with nothing left to delete it again.
`start` and `drill` prune the same way, so a pause in backups never leaves an old one behind.
To restore, follow [after a restore](../architecture/after-a-restore.md): the dump goes into a new database beside the one in service (`createdb`, then `pg_restore -d <new>`), `python -m pa_sakha_core.db.erasures replay` runs against it (with `PA_SAKHA_DATABASE_URL` naming it) and the blob folder in service, deleting again the accounts and the items deleted since, and only then is the API pointed at it.
The blob folder in service holds the records of what was deleted after the backup (`erased/`, `undone/`), so it is never unpacked over from a backup; the backup's `blobs.tgz` is unpacked only when the folder itself is lost, and then the records written since the backup are lost with it.

## Which models answer

The settings load `models.free.toml` with `allow_training_endpoints` off, as the API requires (`settings.refuse_eval_routes`).
The founder's chat turns go to Groq, where Zero Data Retention is on in every organization behind the keys (A-27, [Groq rate limits](https://console.groq.com/docs/rate-limits), checked 2026-09-30); 2 app keys are set.
Groq's limits are per organization: 1,000 requests and 200,000 tokens a day for each model (same source).
Since 2026-11-03 three things go to Gemini's free keys first, by the founder's decision (A-92 in [open questions](open-questions.md)): hearing a clip (`POST /v1/voice`, `/v1/voice/words`), saying a reply in the Aoede voice (`POST /v1/voice/speech`), and sorting a dump or a chat message into memory (the `extract` tier).
On the free tier Google may use what it gets to improve its products, and people may read it ([Gemini API terms](https://ai.google.dev/gemini-api/terms), checked 2026-11-03); a dump marked intimate still goes only to endpoints that keep nothing.
When Gemini is busy, hearing falls to Groq Whisper and speaking to a voice on the device.
Before anyone but the founder uses Sakha, the in-app privacy notice and the Play data-safety form must say this, and counsel reviews it (A-92's condition).
Evals use their own Groq keys (`PA_SAKHA_EVAL_GROQ_API_KEYS`, 2 set), so a night's eval queue does not spend the founder's day.
The one billed Gemini key (A-30) is still refused by Google (A-76), so it adds nothing.

## What is not there yet

- Google Calendar: no client id or secret is set, so the calendar card stays off.
- Notifications that reach the phone when the app is closed: reminders are scheduled on the phone when it syncs, and a late answer shows at the next open; there is no push service (Q-73, [report 41](../research/41-notifications-that-reach-the-phone.md)).
  Reminders are exact alarms since 2026-11-03; on the Oppo, Settings, "Reminders on time" names the battery switches that keep Sakha running.
  Once, to measure (report 41 step 0): set three reminders 10, 30 and 60 minutes ahead, swipe Sakha away, lock the phone, and note when each rings.
- The Play data-safety form's answers for A-92 and counsel's review of the notice.

## What the two weeks produce

- Debug capture with consent (A-23): the founder turns it on in Settings under debug sharing ("Share for 7 days", so once more after the first week); every read of a capture is recorded and listed there.
- `python -m pa_sakha_core.kpi` and `python -m pa_sakha_core.ops levels` read at the end of each week (metadata only, the reporting role).
- A short note each day in the founder's own words: what Sakha got right, what it got wrong, what it should have asked.
- At the end, a written verdict against B8's bar in the [Phase B table](implementation-plan.md), calibrating the simulated users (Aarav, Sunita, Maya).
