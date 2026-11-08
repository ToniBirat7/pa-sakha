#!/usr/bin/env bash
# The local quality gate (ADR 0023): run it before every push to main.
#
#   tools/check.sh              docs, python, typescript (the default; a few minutes)
#   tools/check.sh docs python  any subset of: docs python clock typescript web desktop mobile stack
#   tools/check.sh all          everything, including the slow suites
#
# python, clock and web need the dev Postgres (docker compose -f infra/docker-compose.yml up -d);
# clock also needs libfaketime.
set -euo pipefail
cd "$(dirname "$0")/.."
# The venv is shared and installs the main checkout's sources (editable), so a worktree's gate
# would test main's code: its own sources go first (pyproject's pyright extraPaths do the same).
export PYTHONPATH="$PWD/packages/core-py/src:$PWD/evals/src:$PWD/services/api/src:$PWD/services/pilot-bot/src${PYTHONPATH:+:$PYTHONPATH}"
export CARGO_TARGET_DIR=${CARGO_TARGET_DIR:-$HOME/.cache/pa-sakha/cargo-target}

py=(packages services evals tools/license-check tools/openapi tools/docs-check conftest.py)

step() { printf '\n== %s\n' "$*"; }

# Weight budgets (report 28): what a client downloads may not grow unseen.
# Raise a limit in the same change that needs it, with the reason in its message.
WEB_JS_GZIP=125000      # bytes of JavaScript, gzipped; 81,793 on 2026-10-02, 115,602 with the reply renderer (report 44)
DESKTOP_JS_GZIP=95000   # the pill's page; 74,241 on 2026-10-02
ANDROID_BUNDLE=4200000  # Hermes bytecode; 2,939,120 on 2026-10-02, 3,601,736 with the reply renderer (report 44); raised to 4.2 MB by the founder (A-110)

within() {  # within <what> <limit> <bytes>
  printf '%s: %s bytes (limit %s)\n' "$1" "$3" "$2"
  [[ $3 -le $2 ]] || { echo "$1 is over its budget" >&2; exit 1; }
}

docs() {
  step docs
  python3 tools/docs-check/check_docs.py
}

python() {
  step python
  .venv/bin/ruff check "${py[@]}"
  .venv/bin/ruff format --check "${py[@]}"
  .venv/bin/pyright
  .venv/bin/alembic -c packages/core-py/alembic.ini upgrade head
  .venv/bin/alembic -c packages/core-py/alembic.ini check
  .venv/bin/pytest -q
  .venv/bin/python tools/license-check/check_licenses.py python
}

# The suite started half a minute before midnight where the tests' people live: a test that
# reads "today" twice gets two days (two ritual tests did, report 29). The clock is faked for
# the tests only; Postgres keeps the real one, so the few tests that compare a row's age with
# the app's clock are marked `real_clock` and left out.
clock() {
  step python across midnight
  command -v faketime >/dev/null || { echo "the clock stage needs libfaketime" >&2; exit 1; }
  TZ=Asia/Kathmandu faketime "$(TZ=Asia/Kathmandu date +%F) 23:59:30" \
    .venv/bin/pytest -q -p no:cacheprovider -m "not live and not real_clock"
}

typescript() {
  step typescript
  pnpm lint
  pnpm typecheck
  pnpm test
  pnpm generate:api
  git diff --exit-code packages/ts-core/openapi.json packages/ts-core/src/schema.ts
  pnpm --filter @pa-sakha/web build
  within "web JavaScript" "$WEB_JS_GZIP" "$(gzip -9 -c apps/web/dist/assets/*.js | wc -c)"
  python3 tools/license-check/check_licenses.py node
}

web() {
  step web end to end
  local log
  log=$(mktemp)
  pnpm --filter @pa-sakha/web e2e 2>&1 | tee "$log"
  # A request the server answered with an unhandled error can leave every test green (the
  # page asks again, or never needed the answer): the server's own log is read as well.
  if grep -q "Traceback (most recent call last)" "$log"; then
    rm -f "$log"
    echo "the test server logged an unhandled error (see above)" >&2
    exit 1
  fi
  rm -f "$log"
}

desktop() {
  step desktop
  pnpm --filter @pa-sakha/desktop build
  within "pill JavaScript" "$DESKTOP_JS_GZIP" "$(gzip -9 -c apps/desktop/dist/assets/*.js | wc -c)"
  (
    cd apps/desktop/src-tauri
    cargo fmt --check
    cargo clippy --all-targets --locked -- -D warnings
    cargo test --locked --lib
  )
  python3 tools/license-check/check_licenses.py rust
  step desktop sign-in and capture against the e2e server
  .venv/bin/python services/api/tests/e2e_server.py --port 8011 &
  server=$!
  # EXIT, not RETURN: a failing step ends the script under `set -e` and skips a RETURN trap,
  # which left the server holding the port for the next run.
  trap 'kill $server 2>/dev/null || true' EXIT
  for _ in $(seq 1 60); do curl -fsS -o /dev/null http://127.0.0.1:8011/health && break; sleep 1; done
  (cd apps/desktop/src-tauri && PA_SAKHA_E2E_API=http://127.0.0.1:8011 cargo test --locked --test native_flow)
  kill $server 2>/dev/null || true
  trap - EXIT
}

mobile() {
  step android bundle
  out=$(mktemp -d)
  trap 'rm -rf "${out:?}" apps/mobile/.expo' EXIT
  (cd apps/mobile && CI=1 pnpm exec expo export --platform android --output-dir "$out")
  within "android bundle" "$ANDROID_BUNDLE" "$(cat "$out"/_expo/static/js/android/*.hbc | wc -c)"
  rm -rf "${out:?}" apps/mobile/.expo
  trap - EXIT
}

stack() {
  step production-shaped stack
  infra/stack-smoke.sh
}

stages=("$@")
[[ ${#stages[@]} -eq 0 ]] && stages=(docs python typescript)
[[ ${stages[0]} == all ]] && stages=(docs python clock typescript web desktop mobile stack)
for stage in "${stages[@]}"; do
  case $stage in
    docs | python | clock | typescript | web | desktop | mobile | stack) "$stage" ;;
    *) echo "unknown stage: $stage" >&2; exit 2 ;;
  esac
done
printf '\nall checks passed: %s\n' "${stages[*]}"
