#!/usr/bin/env bash
# The stand-in server: the host's real scripts, compose files and folders; made-up secrets; no way out of its networks.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd); R=/srv/quantdesk
hex() { head -c "$1" /dev/urandom | od -An -tx1 | tr -d ' \n'; }
mkdir -p $R /etc/quantdesk /root/fullstack /root/standin/log
git clone -q "$here/.." $R/infra; git -C $R/infra checkout -q "$INFRA_OLD"
cp "$here/../tests/fullstack/fullstack_driver.py" /root/fullstack/
S=/run/quantdesk/secrets
db_api=$(hex 24); db_ex=$(hex 24); gw=$(hex 32); clone=$(hex 32); console=$(hex 32); auto=$(hex 32); tg="1$(date +%s):$(hex 20)"
git -C $R/infra show "$INFRA_NEW:secrets/manifest" | grep -vE '^#|^ *$' | while read -r app name _ uid mode; do
  case "$name" in
    qd_api_db_password|api_db_password) v=$db_api ;; qd_execution_db_password) v=$db_ex ;;
    qd_alpaca_live_*) v=__qd_absent__ ;; qd_alpaca_paper_key_id) v=PK$(hex 9 | tr a-f A-F) ;; qd_alpaca_paper_secret_key) v=$(hex 20) ;;
    *telegram_bot_token) v=$tg ;; *telegram_chat_id) v=123456789 ;; *pushover_app_token|*pushover_user_key) v=$(hex 15) ;;
    qd_engine_keys) v="{\"options-clone\":{\"engine\":\"options_clone\",\"key\":\"$clone\"}}" ;;
    qd_publish_key) if [[ $app == execution ]]; then v=$gw; elif [[ $app == options-clone ]]; then v=$clone; else v=$(hex 32); fi ;;
    qd_auto_arm_key) v=$auto ;; qd_console_key) v=$console ;;
    qd_ingest_keys) v="{\"gateway-1\":\"$gw\",\"options-clone\":\"$clone\",\"console\":\"$console\",\"auto-arm\":\"$auto\"}" ;;
    qd_totp_secret) v=$(head -c 20 /dev/urandom | base32 | tr -d '=\n') ;; *) v=$(hex 24) ;;
  esac
  install -d -m 0755 "$S/$app"; printf '%s' "$v" > "$S/$app/$name"; chown "$uid" "$S/$app/$name"; chmod 0400 "$S/$app/$name"
done
echo local > /etc/quantdesk/ghcr-user
install -d $R/releases $R/deploy $R/owner/execution $R/owner/options-clone $R/policy $R/api/config
install -d -o 70 -g 70 -m 0700 $R/postgres/data
install -d -o 10010 -g 10010 $R/api; install -d -o 10031 -g 10031 $R/options-clone; install -d -m 2777 $R/control
echo QD_ACCOUNT_REF=live-main > $R/owner/execution/account.env
echo '{"env":"paper","allow":{"live-main":"PA0000000042"},"deny":["PA3VG00001"]}' > $R/policy/accounts.json
openssl genrsa -out /root/owner.pem 2048 2>/dev/null
cat > $R/api/config/api.json <<J
{"env":"paper","access":{"team_domain":"qd-stand-in.cloudflareaccess.com","audience":"$(hex 16)","owner_email":"owner@example.invalid","owner_actor":"owner","jwks_path":"/data/config/jwks.json"},
"ceilings":{"per_engine_budget_usd":500,"total_budget_usd":500,"per_trade_max_loss_usd":100,"per_day_max_loss_usd":200,"per_week_max_loss_usd":400,"max_positions":2,"max_gross_usd":500,"max_arm_hours":8},
"account_refs":["live-main"],"engines":["options_clone"],"expected_services":{"execution":{"stale_after_s":90},"market-data":{"stale_after_s":90}}}
J
cat > $R/api/config/scopes.json <<'J'
{"keys":{"gateway-1":{"ingest":["snapshot","order_events","health","disarm"],"read":["control"],"services":["execution"]},
"options-clone":{"ingest":["options","journal","health","alerts"],"read":["control"],"services":["options-clone"]},
"console":{"read":["health","control","audit","snapshot","orders"]}}}
J
python3 -I /root/fullstack/fullstack_driver.py jwks "$(openssl rsa -in /root/owner.pem -noout -modulus 2>/dev/null)" > $R/api/config/jwks.json
chown -R 10010:10010 $R/api; chmod 0600 $R/api/config/*
# the networks by their real names and ranges, every one internal: no way out
docker network create --internal --subnet 172.30.0.0/24 qd-internal >/dev/null; docker network create --internal --subnet 172.30.1.0/24 qd-engines >/dev/null; docker network create --internal --subnet 172.30.2.0/24 qd-egress >/dev/null
docker run -d --name standin-proxy --network qd-internal --ip 172.30.0.2 --network-alias egress-proxy --restart always -v "$here/standin.py:/s.py:ro" -v /root/tls:/tls:ro -v /root/standin/log:/log python:3.12-slim python /s.py proxy >/dev/null
