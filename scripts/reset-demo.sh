#!/usr/bin/env bash
# reset-demo.sh — bring the compose stack to a known demo state.
#
# Volume-nukes Postgres + ClickHouse, brings everything back up, logs in
# with the seed creds, forces a password change, registers one demo
# cluster against the compose ClickHouse, and runs a few illustrative
# queries so the history view isn't empty on first navigation.
#
# Idempotent: re-run safely — everything resets. Designed for the
# README's "Demo reset" section and the slice 9 Playwright bootstrap
# (which expects must_change_password=true + 0 clusters on start).
#
# Requires: docker compose, curl, jq, python (for the Fernet check).

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
cd "$ROOT"

BACKEND_URL="${HOIHO_BACKEND_URL:-http://localhost:8000}"

# ---- colour helpers (degrade gracefully on non-tty) ------------------

if [[ -t 1 ]]; then
  GREEN=$'\033[0;32m'
  YELLOW=$'\033[0;33m'
  RED=$'\033[0;31m'
  DIM=$'\033[2m'
  RESET=$'\033[0m'
else
  GREEN=""; YELLOW=""; RED=""; DIM=""; RESET=""
fi

say() { echo "${GREEN}==>${RESET} $*"; }
warn() { echo "${YELLOW}!!${RESET} $*" >&2; }
die() { echo "${RED}!!${RESET} $*" >&2; exit 1; }

# ---- preflight -------------------------------------------------------

command -v docker >/dev/null || die "docker not found"
command -v curl >/dev/null || die "curl not found"
command -v jq >/dev/null || die "jq not found — install with your package manager"

if [[ ! -f .env ]]; then
  die ".env missing. Copy .env.example and fill in the keys (see README § Keys)."
fi

# Seed creds live in .env. If HOIHO_INITIAL_SUPERUSER_PASSWORD still has
# the placeholder, the post-nuke login will obviously fail — spell it out.
SEED_EMAIL="$(grep -E '^HOIHO_INITIAL_SUPERUSER_EMAIL=' .env | cut -d= -f2-)"
SEED_PASSWORD="$(grep -E '^HOIHO_INITIAL_SUPERUSER_PASSWORD=' .env | cut -d= -f2-)"
[[ -n "$SEED_EMAIL" ]] || die "HOIHO_INITIAL_SUPERUSER_EMAIL not set in .env"
[[ -n "$SEED_PASSWORD" ]] || die "HOIHO_INITIAL_SUPERUSER_PASSWORD not set in .env"

# ---- 1. volume nuke --------------------------------------------------

say "docker compose down -v (wipes postgres + clickhouse volumes)"
docker compose down -v >/dev/null 2>&1 || true

# ---- 2. back up clean ------------------------------------------------

say "docker compose up -d --wait (four services healthy)"
docker compose up -d --wait

say "backend reachable at $BACKEND_URL"
for _ in $(seq 1 30); do
  if curl -sf -o /dev/null "$BACKEND_URL/healthz"; then break; fi
  sleep 1
done
curl -sf -o /dev/null "$BACKEND_URL/healthz" || die "backend didn't answer /healthz"

# ---- 3. login with seed + force-change to demo password --------------

DEMO_PASSWORD="demo-password-1234"
COOKIES="$(mktemp)"
trap 'rm -f "$COOKIES"' EXIT

say "login as $SEED_EMAIL (seed password)"
http=$(curl -s -o /dev/null -w '%{http_code}' -c "$COOKIES" \
  -X POST "$BACKEND_URL/auth/login" \
  -H 'Content-Type: application/json' \
  -d "$(jq -nc --arg e "$SEED_EMAIL" --arg p "$SEED_PASSWORD" '{email:$e, password:$p}')")
[[ "$http" == "200" ]] || die "seed login failed (HTTP $http). Check HOIHO_INITIAL_SUPERUSER_PASSWORD in .env."

say "change-password (forced-change flow)"
http=$(curl -s -o /dev/null -w '%{http_code}' -b "$COOKIES" \
  -X POST "$BACKEND_URL/me/change-password" \
  -H 'Content-Type: application/json' \
  -d "$(jq -nc --arg c "$SEED_PASSWORD" --arg n "$DEMO_PASSWORD" '{current_password:$c, new_password:$n}')")
[[ "$http" == "200" ]] || die "change-password failed (HTTP $http)"

# Sessions aren't rotated by change-password; cookie still works.
say "admin password is now: ${DIM}${DEMO_PASSWORD}${RESET}"

# ---- 4. register one demo cluster ------------------------------------

say "register 'demo-ro' against the compose clickhouse (hoiho_ro user)"
http=$(curl -s -o /dev/null -w '%{http_code}' -b "$COOKIES" \
  -X POST "$BACKEND_URL/clusters" \
  -H 'Content-Type: application/json' \
  -d '{"name":"demo-ro","tier":"dev","ro_url":"http://clickhouse:8123","ro_user":"hoiho_ro","ro_password":"hoiho_ro_password","notes":"seeded by scripts/reset-demo.sh"}')
[[ "$http" == "201" ]] || die "cluster create failed (HTTP $http)"

CID=$(curl -s -b "$COOKIES" "$BACKEND_URL/clusters" | jq -r '.clusters[] | select(.name=="demo-ro") | .id')
[[ -n "$CID" ]] || die "couldn't find the demo-ro cluster id post-create"

# ---- 5. run a few illustrative queries so history has content --------

say "running 3 illustrative queries (populates /queries history)"
for sql in \
  "SELECT count(*) FROM demo.events" \
  "SELECT kind, count(*) AS n FROM demo.events GROUP BY kind ORDER BY n DESC" \
  "SELECT id, ts, user_id, kind FROM demo.events ORDER BY ts DESC LIMIT 5"
do
  http=$(curl -s -o /dev/null -w '%{http_code}' -b "$COOKIES" \
    -X POST "$BACKEND_URL/clusters/$CID/query" \
    -H 'Content-Type: application/json' \
    -d "$(jq -nc --arg s "$sql" '{sql:$s}')")
  [[ "$http" == "200" ]] || warn "query '$sql' returned HTTP $http"
done

# One deliberately-rejected query so history shows a "rejected" badge too.
say "running 1 rejected query (INSERT) so history shows the rejection path"
curl -s -o /dev/null -b "$COOKIES" \
  -X POST "$BACKEND_URL/clusters/$CID/query" \
  -H 'Content-Type: application/json' \
  -d '{"sql":"INSERT INTO demo.events VALUES (1, now(), 1, '"'"'click'"'"')"}'

# ---- done ------------------------------------------------------------

cat <<EOF

${GREEN}demo state ready.${RESET}

  frontend:    http://localhost:3000
  admin email: $SEED_EMAIL
  admin pw:    $DEMO_PASSWORD
  registered:  demo-ro → http://clickhouse:8123

To nuke again: ${DIM}./scripts/reset-demo.sh${RESET}
EOF
