#!/usr/bin/env bash
# The founder's daily-use stack, on demand (docs/plan/daily-use.md). Nothing here starts at boot
# or login: the API and `tailscale serve` run as transient user units that end with the session.
#
#   tools/stack.sh start    Postgres, the schema at head, the API on :8000, `tailscale serve 8000`
#   tools/stack.sh start --public   the same behind Tailscale Funnel, open to the internet (ADR 0039)
#   tools/stack.sh status   what is running, and /health on the laptop and through the tailnet
#   tools/stack.sh backup   the database and the sealed files into pa-sakha-backups/<date>
#   tools/stack.sh drill    the newest backup restored beside, checked, dropped
#   tools/stack.sh stop     the API, `tailscale serve`, then Postgres
set -euo pipefail
cd "$(dirname "$0")/.."

compose=(docker compose -f infra/docker-compose.yml)
BACKUPS="$(dirname "$PWD")/pa-sakha-backups"
API=pa-sakha-api
SERVE=pa-sakha-tsserve

running() { systemctl --user is-active --quiet "$1"; }

healthy() {  # healthy <url>: answers within 5 seconds
  curl -fsS --max-time 5 "$1/health" >/dev/null 2>&1
}

tailnet_name() {
  tailscale status --json 2>/dev/null | python3 -c \
    'import json,sys; print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))' 2>/dev/null || true
}

# Sign-in by invitation whatever the reach (ADR 0039): `dev` makes whoever reaches the API the
# founder, and the API refuses it when PA_SAKHA_PUBLIC is set. Codes: python -m pa_sakha_core.beta
start() {
  local public=0 name url
  [[ ${1:-} == --public ]] && public=1
  name=$(tailnet_name)
  url=${name:+https://$name}
  "${compose[@]}" up -d --wait db
  prune_backups
  .venv/bin/alembic -c packages/core-py/alembic.ini upgrade head
  running "$API" || systemd-run --user --quiet --unit "$API" --working-directory "$PWD" \
    --setenv=PA_SAKHA_AUTH_MODE=invite --setenv=PA_SAKHA_PUBLIC="$public" \
    --setenv=PA_SAKHA_PUBLIC_URL="${url:-http://127.0.0.1:8000}" \
    .venv/bin/python -m pa_sakha_api
  for _ in $(seq 30); do healthy http://127.0.0.1:8000 && break; sleep 1; done
  # Only the unit's own API is put on the tailnet or the internet: a process started by hand
  # on :8000 (perhaps with dev sign-in, where whoever reaches it is the founder) is not.
  if ! ours_on_8000; then
    echo "port 8000 is not held by the $API unit: stop that process, then start again" >&2
    return 1
  fi
  if command -v tailscale >/dev/null && ! running "$SERVE"; then
    if ((public)); then
      systemd-run --user --quiet --unit "$SERVE" tailscale funnel 8000
    else
      systemd-run --user --quiet --unit "$SERVE" tailscale serve 8000
    fi
  fi
  status
}

ours_on_8000() {  # whether the process listening on :8000 is the API unit's own
  local pid
  pid=$(systemctl --user show -p MainPID --value "$API" 2>/dev/null || true)
  [[ -n $pid && $pid != 0 ]] || return 1
  ss -Hltnp 'sport = :8000' 2>/dev/null | grep -q "pid=$pid,"
}

status() {
  local unit
  for unit in "$API" "$SERVE"; do
    printf '%-18s %s\n' "$unit" "$(systemctl --user is-active "$unit" 2>/dev/null || true)"
  done
  printf '%-18s %s\n' postgres "$("${compose[@]}" ps --format '{{.State}}' db 2>/dev/null || true)"
  if healthy http://127.0.0.1:8000; then echo "api                ok"; else echo "api                down"; fi
  local name
  name=$(tailnet_name)
  if [[ -n $name ]]; then
    if healthy "https://$name"; then echo "tailnet            ok ($name)"
    else echo "tailnet            down ($name)"; fi
  fi
}

# The root key in .env is never copied beside a backup: a dump and its key together are a
# person's whole life in clear. Restoring: docs/plan/daily-use.md, then `erasures replay`.
backup() {
  local into
  into="$BACKUPS/$(date +%F)"
  mkdir -p "$into"
  "${compose[@]}" exec -T db pg_dump -U pasakha -Fc pasakha > "$into/pasakha.dump.part"
  mv "$into/pasakha.dump.part" "$into/pasakha.dump"
  tar -C "${PA_SAKHA_BLOB_DIR:-$HOME/.local/share/pa-sakha/blobs}/.." -czf "$into/blobs.tgz" \
    "$(basename "${PA_SAKHA_BLOB_DIR:-$HOME/.local/share/pa-sakha/blobs}")"
  local tables
  tables=$("${compose[@]}" exec -T db pg_restore -l < "$into/pasakha.dump" | grep -c "TABLE DATA")
  echo "backup in $into: $tables tables, $(du -sh "$into" | cut -f1)"
  prune_backups
}

# Backups older than KEEP_DAYS are deleted: a deletion is on record for 35 days
# (pa_sakha_core.db.undone.KEPT), so an older backup would bring a deleted account back with
# nothing left to delete it again, and the privacy policy promises the last copies are gone
# within 30 days. Only folders named as `backup` names them are touched. Pruned on every
# start and drill as well, so a pause in backups never leaves an old one behind.
KEEP_DAYS=30
prune_backups() {
  local cutoff folder name
  cutoff=$(date -d "$KEEP_DAYS days ago" +%F)
  for folder in "${BACKUPS:?}"/20[0-9][0-9]-[0-1][0-9]-[0-3][0-9]; do
    [[ -d $folder ]] || continue
    name=$(basename "$folder")
    if [[ ! $name > $cutoff ]]; then  # the day KEEP_DAYS ago is past as well
      rm -rf -- "${BACKUPS:?}/${name:?}"
      echo "deleted the backup of $name (older than $KEEP_DAYS days)"
    fi
  done
}

# A restore drill (docs/architecture/after-a-restore.md, "For a drill"): the newest backup
# restored into a scratch database beside the one in service, brought to head, replayed and
# opened throughout with the root key in service, then dropped. Counts and times only.
drill() {
  local from scratch=pasakha_drill started
  prune_backups
  from=$(find "$BACKUPS" -mindepth 1 -maxdepth 1 -type d | sort | tail -1)
  [[ -f $from/pasakha.dump ]] || { echo "no backup in $BACKUPS"; return 1; }
  tar -tzf "$from/blobs.tgz" >/dev/null
  started=$SECONDS
  "${compose[@]}" exec -T db dropdb -U pasakha --if-exists "$scratch"
  "${compose[@]}" exec -T db createdb -U pasakha "$scratch"
  if "${compose[@]}" exec -T db pg_restore -U pasakha -d "$scratch" --exit-on-error \
    < "$from/pasakha.dump" && .venv/bin/python -m pa_sakha_core.db.drill "$scratch"; then
    echo "drill passed on $(basename "$from") in $((SECONDS - started)) s"
  else
    echo "drill FAILED on $(basename "$from")"
    "${compose[@]}" exec -T db dropdb -U pasakha --if-exists "$scratch"
    return 1
  fi
  "${compose[@]}" exec -T db dropdb -U pasakha --if-exists "$scratch"
}

stop() {
  systemctl --user stop "$API" "$SERVE" 2>/dev/null || true
  "${compose[@]}" stop db
}

case "${1:-}" in
  start) start "${2:-}" ;;
  status | backup | drill | stop) "$1" ;;
  *) sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
esac
