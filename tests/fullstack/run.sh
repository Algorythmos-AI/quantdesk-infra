#!/usr/bin/env bash
# make fullstack-test: boots the real api image with its hardened Postgres from compose/qd-platform.yaml, on
# --internal networks only, with throwaway secrets generated here, and runs the scenario driver against it.
# Needs a Docker daemon and QD_IMAGE_API (an image reference, best by digest). Never run this on quantdesk-host.
set -euo pipefail
cd "$(dirname "$0")"
: "${QD_IMAGE_API:?set QD_IMAGE_API to the api image to test (repo@sha256:digest)}"
export QD_IMAGE_API
QD_FULLSTACK_WORK=$(mktemp -d "$PWD/.work.XXXXXX")
export QD_FULLSTACK_WORK
export QD_FULLSTACK_PROJECT=qd-fullstack-test
W=$QD_FULLSTACK_WORK

dc() { docker compose -p "$QD_FULLSTACK_PROJECT" -f ../../compose/qd-platform.yaml -f compose.yaml "$@"; }
# The networks keep the names compose/qd-platform.yaml declares external (with its static addresses), so this run
# removes only the networks it created itself, by the id `docker network create` returned: a qd-internal that was
# already on this machine is never touched (creating ours then fails, and the run stops before anything starts).
created_nets=()
# shellcheck disable=SC2317,SC2329  # called by the EXIT trap
cleanup() {
  dc down -v --remove-orphans >/dev/null 2>&1 || true
  for id in ${created_nets[@]+"${created_nets[@]}"}; do docker network rm "$id" >/dev/null 2>&1 || true; done
  # the api writes as uid 10010 into the work folder
  if sudo -n true 2>/dev/null; then sudo -n rm -rf "$W"; else rm -rf "$W" 2>/dev/null || true; fi
}
trap cleanup EXIT

hex() { head -c "$1" /dev/urandom | od -An -tx1 | tr -d ' \n'; }
digits() { head -c 8 /dev/urandom | od -An -tu8 | tr -d ' \n' | cut -c1-"$1"; }

# ---- throwaway secrets: generated per run, never printed, removed on exit ------------------------------------------
mkdir -p "$W/secrets" "$W/api/config" "$W/control"
probe_key=$(hex 32)
hex 24 >"$W/secrets/postgres_password"
hex 24 >"$W/secrets/qd_api_db_password"
hex 24 >"$W/secrets/qd_execution_db_password"
printf '1%s:%s' "$(digits 8)" "$(hex 20)" >"$W/secrets/qd_telegram_bot_token"   # the Bot API token shape
printf '1%s' "$(digits 9)" >"$W/secrets/qd_telegram_chat_id"
hex 16 >"$W/secrets/qd_hc_ping_key"
# The Pushover pair is absent-ok: the stack must start with the render's absent marker, as on a host with no value.
printf '__qd_absent__\n' >"$W/secrets/qd_pushover_app_token"
printf '__qd_absent__\n' >"$W/secrets/qd_pushover_user_key"
printf '{"fullstack-probe":"%s"}' "$probe_key" >"$W/secrets/qd_ingest_keys"
printf '%s' "$probe_key" >"$W/secrets/fullstack_probe_key"                     # the driver signs with it
head -c 20 /dev/urandom | base32 | tr -d '=\n' >"$W/secrets/qd_totp_secret"
hex 32 >"$W/secrets/qd_console_key"
hex 32 >"$W/secrets/tunnel_token"
# The owner's Access identity for this run: an RSA key whose public half is the api's whole JWKS (see the driver).
openssl genrsa -out "$W/secrets/access_owner_key.pem" 2048 2>/dev/null
chmod 0644 "$W"/secrets/*   # test values; on the host they are 0400 and owned by the app's uid

# ---- the api's policy and scopes: test values, one probe key ------------------------------------------------------
# `env` (D-032): required by the api from quantdesk-api #36 on (no default); an api before it refuses the key.
cat >"$W/api/config/api.json" <<JSON
{
  "env": "paper",
  "access": {
    "team_domain": "qd-fullstack-test.cloudflareaccess.com",
    "audience": "$(hex 16)",
    "owner_email": "owner@example.invalid",
    "owner_actor": "owner",
    "jwks_path": "/data/config/jwks.json"
  },
  "ceilings": {
    "per_engine_budget_usd": 0, "total_budget_usd": 0, "per_trade_max_loss_usd": 0, "per_day_max_loss_usd": 0,
    "per_week_max_loss_usd": 0, "max_positions": 0, "max_gross_usd": 0, "max_arm_hours": 1
  },
  "account_refs": ["fullstack-acct"],
  "engines": ["options_clone"],
  "expected_services": {"market-data": {"stale_after_s": 5}}
}
JSON
cat >"$W/api/config/scopes.json" <<'JSON'
{"keys": {"fullstack-probe": {"ingest": ["health", "alerts"], "read": ["health", "control"], "services": ["market-data"]}}}
JSON
python3 -I fullstack_driver.py jwks "$(openssl rsa -in "$W/secrets/access_owner_key.pem" -noout -modulus)" \
  >"$W/api/config/jwks.json"
chmod 0644 "$W"/api/config/*
chmod 0777 "$W/api" "$W/control"   # the api (uid 10010) writes its journals, spool and kill files here

# ---- networks as the host has them, but every one --internal (no egress at all) ----------------------------------
for spec in qd-internal:172.30.0.0/24 qd-engines:172.30.1.0/24 qd-egress:172.30.2.0/24; do
  id=$(docker network create --internal --subnet "${spec#*:}" "${spec%%:*}")
  created_nets+=("$id")
done

echo "fullstack: starting postgres, api ($QD_IMAGE_API) and the probe client"
if ! dc up -d --wait --wait-timeout 180 postgres api probe; then
  echo "FAIL fullstack: the stack did not become healthy"
  dc ps -a || true
  dc logs --no-color --tail 200 postgres api || true
  exit 1
fi

rc=0
python3 -I fullstack_driver.py || rc=$?
if [[ $rc -ne 0 ]]; then
  echo "---- logs (last 200 lines each) ----"
  dc logs --no-color --tail 200 postgres api || true
fi
exit "$rc"
