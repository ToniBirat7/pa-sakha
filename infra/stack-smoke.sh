#!/usr/bin/env bash
# Smoke test of the production shape (#18), `tools/check.sh stack`: build both images, start the stack with
# throwaway keys, sign in through the web proxy (dev sign-in), take the core loop's first steps,
# check the security headers, a graceful stop and a restart that finishes what was in
# flight, then tear everything down.
set -euo pipefail
cd "$(dirname "$0")/.."
compose=(docker compose -f infra/compose.stack.yml)
jar=$(mktemp)
trap '"${compose[@]}" down -v >/dev/null 2>&1 || true; rm -f "$jar"' EXIT

docker build -q -f services/api/Dockerfile -t pa-sakha-api . >/dev/null
docker build -q -f apps/web/Dockerfile -t pa-sakha-web . >/dev/null
PA_SAKHA_LOCAL_ROOT_KEY=$(python3 -c "import base64, os; print(base64.b64encode(os.urandom(32)).decode())")
PA_SAKHA_COOKIE_SECRET=$(python3 -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())")
export PA_SAKHA_LOCAL_ROOT_KEY PA_SAKHA_COOKIE_SECRET
fail() { echo "FAIL: $*" >&2; "${compose[@]}" logs --tail 50 >&2; exit 1; }
# A container that will not start says why before the trap takes the stack down.
"${compose[@]}" up -d || fail "the stack did not start"

web=http://localhost:8080
for _ in $(seq 1 180); do  # migrations, then the API's health check, then the web proxy
  curl -fs -o /dev/null "$web/" && break  # quiet: the first tries fail until the proxy is up
  sleep 1
done

# The page, its headers, and the SPA fallback.
headers=$(curl -fsS -D - -o /dev/null "$web/today")
grep -qi "content-security-policy: default-src 'self'" <<<"$headers" || fail "no CSP"
grep -qi "x-content-type-options: nosniff" <<<"$headers" || fail "no nosniff"
curl -fsS "$web/" | grep -q '<div id="root">' || fail "index.html not served"

# Signed out, then signed in through the proxy with the session cookie.
[ "$(curl -s -o /dev/null -w '%{http_code}' "$web/v1/me")" = 401 ] || fail "/v1/me without a session"
curl -fsS -c "$jar" -b "$jar" -L -o /dev/null "$web/v1/auth/web/login?next=/today" || fail "sign-in"
curl -fsS -b "$jar" "$web/v1/me" | grep -q '"adult_confirmed":false' || fail "session"
csrf=(-H "X-Pa-Sakha-Csrf: 1" -H "content-type: application/json")
[ "$(curl -s -o /dev/null -w '%{http_code}' -b "$jar" -X POST "$web/v1/me/adult-confirmation")" = 403 ] \
  || fail "a change without the CSRF header must be refused"
# 18+ and the notice of who reads what, accepted together (ADR 0039), at the server's version.
notice=$(sed -n 's/^NOTICE_VERSION = \([0-9]*\)$/\1/p' packages/core-py/src/pa_sakha_core/db/accounts.py)
curl -fsS -b "$jar" "${csrf[@]}" -X POST "$web/v1/me/adult-confirmation" \
  -d "{\"notice_version\":$notice}" || fail "18+"
curl -fsS -b "$jar" "${csrf[@]}" -X POST "$web/v1/onboarding" \
  -d '{"timezone":"Asia/Kathmandu","answers":{"name":"Smoke"}}' | grep -q '"crisis":false' \
  || fail "onboarding"
dump=$(curl -fsS -b "$jar" "${csrf[@]}" -X POST "$web/v1/dumps" \
  -d '{"text":"Call the bank tomorrow.","timezone":"Asia/Kathmandu"}')
grep -q '"status":"queued"' <<<"$dump" || fail "dump"
id=$(python3 -c "import json, sys; print(json.loads(sys.argv[1])['id'])" "$dump")
for _ in $(seq 1 30); do  # the DBOS worker picks it up; with no model keys it is held
  state=$(curl -fsS -b "$jar" "$web/v1/dumps/$id")
  grep -q '"status":"queued"' <<<"$state" || break
  sleep 1
done
grep -q '"status":"held"' <<<"$state" || fail "the workflow never ran: $state"
"${compose[@]}" exec -T api python -c \
  "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/ready', timeout=2)" \
  || fail "not ready"

# A deploy in the middle of work (ADR 0030): a dump taken just before the stop. The stop
# drains and exits cleanly within the grace period.
dump=$(curl -fsS -b "$jar" "${csrf[@]}" -X POST "$web/v1/dumps" \
  -d '{"text":"Renew the bike insurance on Friday.","timezone":"Asia/Kathmandu"}')
id=$(python3 -c "import json, sys; print(json.loads(sys.argv[1])['id'])" "$dump")
started=$(date +%s)
"${compose[@]}" stop api >/dev/null
code=$(docker inspect "$("${compose[@]}" ps -a -q api)" --format '{{.State.ExitCode}}')
[ "$code" = 0 ] || fail "api exited with $code on SIGTERM"
[ $(( $(date +%s) - started )) -lt 25 ] || fail "api took too long to stop"

# The next start finishes what the stop interrupted, or had already finished it: either way
# the dump taken before the stop does not stay queued.
"${compose[@]}" up -d --wait api web >/dev/null 2>&1 || fail "the api did not come back"
for _ in $(seq 1 60); do
  state=$(curl -fsS -b "$jar" "$web/v1/dumps/$id" 2>/dev/null || true)  # the proxy may lag
  grep -q '"status":"held"' <<<"$state" && break
  sleep 1
done
grep -q '"status":"held"' <<<"$state" || fail "a dump taken before the stop was left: $state"
echo "stack smoke test passed"
