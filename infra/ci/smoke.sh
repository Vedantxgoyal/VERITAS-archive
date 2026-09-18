#!/usr/bin/env bash
set -euo pipefail

COMPOSE="${COMPOSE:-docker compose -f docker-compose.yml}"
BASE_URL="https://localhost:${HTTPS_PORT:-8443}"
CURL="curl --silent --show-error --insecure --max-time 15"
failures=0

compose() { MSYS_NO_PATHCONV=1 $COMPOSE "$@"; }

pass() { printf 'PASS  %s\n' "$1"; }
fail() { printf 'FAIL  %s\n' "$1"; failures=$((failures + 1)); }

expect_status() {
  local description="$1" expected="$2"
  shift 2
  local actual
  actual="$($CURL --output /dev/null --write-out '%{http_code}' "$@")"
  if [ "$actual" = "$expected" ]; then pass "$description ($actual)"; else fail "$description: expected $expected, got $actual"; fi
}

json_field() {
  sed -n "s/.*\"$1\":\"\\([^\"]*\\)\".*/\\1/p"
}

for _ in $(seq 1 60); do
  if $CURL --output /dev/null --fail "$BASE_URL/system/live"; then break; fi
  sleep 2
done

expect_status "liveness through the proxy" 200 "$BASE_URL/system/live"
expect_status "readiness (database and redis)" 200 "$BASE_URL/system/health"
expect_status "metrics are not exposed publicly" 404 "$BASE_URL/metrics"
expect_status "protected route rejects anonymous access" 401 "$BASE_URL/auth/me"

if $CURL --head "$BASE_URL/system/live" | grep -qi '^strict-transport-security:'; then
  pass "HSTS header present"
else
  fail "HSTS header missing"
fi

if $CURL --head "$BASE_URL/system/live" | grep -qi '^server:'; then
  fail "Server header leaks software identity"
else
  pass "Server header stripped"
fi

compose exec -T backend python -m scripts.seed_admin >/dev/null
ADMIN_EMAIL="$(grep -E '^SEED_ADMIN_EMAIL=' .env | cut -d= -f2-)"
ADMIN_PASSWORD="$(grep -E '^SEED_ADMIN_PASSWORD=' .env | cut -d= -f2-)"
LOGIN_BODY="{\"email\":\"$ADMIN_EMAIL\",\"password\":\"$ADMIN_PASSWORD\"}"

login_response="$($CURL --request POST --header 'Content-Type: application/json' --data "$LOGIN_BODY" "$BASE_URL/auth/login")"
access_token="$(printf '%s' "$login_response" | json_field access_token)"
refresh_token="$(printf '%s' "$login_response" | json_field refresh_token)"

if [ -n "$access_token" ] && [ -n "$refresh_token" ]; then pass "login issues an access and refresh token"; else fail "login did not return tokens"; fi

expect_status "access token authorises /auth/me" 200 --header "Authorization: Bearer $access_token" "$BASE_URL/auth/me"

refresh_response="$($CURL --request POST --header 'Content-Type: application/json' --data "{\"refresh_token\":\"$refresh_token\"}" "$BASE_URL/auth/refresh")"
new_access="$(printf '%s' "$refresh_response" | json_field access_token)"
new_refresh="$(printf '%s' "$refresh_response" | json_field refresh_token)"
if [ -n "$new_access" ] && [ "$new_refresh" != "$refresh_token" ]; then pass "refresh rotates the token pair"; else fail "refresh did not rotate tokens"; fi

expect_status "replayed refresh token is rejected" 401 --request POST --header 'Content-Type: application/json' --data "{\"refresh_token\":\"$refresh_token\"}" "$BASE_URL/auth/refresh"
expect_status "reuse revoked the whole token family" 401 --request POST --header 'Content-Type: application/json' --data "{\"refresh_token\":\"$new_refresh\"}" "$BASE_URL/auth/refresh"

login_response="$($CURL --request POST --header 'Content-Type: application/json' --data "$LOGIN_BODY" "$BASE_URL/auth/login")"
access_token="$(printf '%s' "$login_response" | json_field access_token)"
expect_status "logout succeeds" 204 --request POST --header 'Content-Type: application/json' --header "Authorization: Bearer $access_token" --data '{}' "$BASE_URL/auth/logout"
expect_status "logged-out access token is revoked immediately" 401 --header "Authorization: Bearer $access_token" "$BASE_URL/auth/me"

$CURL --output /dev/null --header 'X-Forwarded-For: 6.6.6.6' --header 'X-Request-ID: smoke-spoof-check' --request POST --header 'Content-Type: application/json' --data '{"email":"nobody@example.com","password":"x"}' "$BASE_URL/auth/login"
if compose logs --no-color backend 2>&1 | grep 'smoke-spoof-check' | grep -q '6\.6\.6\.6'; then
  fail "client-supplied X-Forwarded-For was trusted"
else
  pass "client-supplied X-Forwarded-For is not trusted"
fi

statuses=""
for _ in $(seq 1 14); do
  statuses="$statuses $($CURL --output /dev/null --write-out '%{http_code}' --request POST --header 'Content-Type: application/json' --data '{"email":"victim@example.com","password":"bad"}' "$BASE_URL/auth/login")"
done
case "$statuses" in *429*) pass "brute force is rate limited";; *) fail "no 429 after repeated bad logins:$statuses";; esac

compose exec -T backup sh /scripts/backup.sh once >/dev/null
latest="$(compose exec -T backup sh -c 'ls -t /backups/*.dump | head -1' | tr -d '\r')"
if [ -n "$latest" ]; then pass "backup file created"; else fail "no backup file found"; fi

compose exec -T backup sh /scripts/restore.sh "$latest" veritas_restore_check >/dev/null
live_users="$(compose exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tAc "select count(*) from users"' | tr -d '\r')"
restored_users="$(compose exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d veritas_restore_check -tAc "select count(*) from users"' | tr -d '\r')"
compose exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d postgres -qc "DROP DATABASE veritas_restore_check"' >/dev/null
if [ -n "$live_users" ] && [ "$live_users" = "$restored_users" ]; then pass "restore rehearsal matches live data ($restored_users users)"; else fail "restore mismatch: live=$live_users restored=$restored_users"; fi

if [ "$failures" -gt 0 ]; then
  printf '\n%s check(s) failed\n' "$failures"
  exit 1
fi
printf '\nAll smoke checks passed\n'
