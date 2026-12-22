#!/usr/bin/env bash
# Proves the egress allowlist with the shipped squid.conf. Needs a Docker daemon; needs no internet: an allowed
# request is one the proxy did not refuse (it may still fail upstream offline), a denied one is the proxy's 403.
set -euo pipefail
cd "$(dirname "$0")"
dc() { docker compose -f compose.yaml "$@"; }
trap 'dc down -v --remove-orphans >/dev/null 2>&1 || true' EXIT
dc up -d --wait --wait-timeout 60
fail=0

# connect_code <client> <url> [extra curl args]: the proxy's answer to the CONNECT (000 = no answer).
connect_code() {
  local client="$1" url="$2"; shift 2
  dc exec -T "$client" curl -s -o /dev/null --max-time 8 -x http://172.30.0.2:3128 -w '%{http_connect}' "$@" "$url" 2>/dev/null || true
}
http_code() {
  dc exec -T "$1" curl -s -o /dev/null --max-time 8 -x http://172.30.0.2:3128 -w '%{http_code}' "$2" 2>/dev/null || true
}
expect_denied() {   # <what> <code>
  if [[ "$2" == 403 ]]; then echo "ok   denied:  $1"; else echo "FAIL denied:  $1 (proxy answered '$2', expected 403)"; fail=1; fi
}
expect_allowed() {
  if [[ "$2" != 403 && "$2" != 000 ]]; then echo "ok   allowed: $1 (proxy answered $2)"; else echo "FAIL allowed: $1 (proxy answered '$2')"; fail=1; fi
}

# The acceptance test of phase P1: market-data cannot reach the trading host.
expect_denied  "market-data -> api.alpaca.markets:443"            "$(connect_code as-market-data https://api.alpaca.markets/v2/account)"
expect_denied  "market-data -> paper-api.alpaca.markets:443"      "$(connect_code as-market-data https://paper-api.alpaca.markets/v2/account)"
expect_allowed "market-data -> data.alpaca.markets:443"           "$(connect_code as-market-data https://data.alpaca.markets/v2/stocks/bars)"
expect_allowed "market-data -> stream.data.alpaca.markets:443"    "$(connect_code as-market-data https://stream.data.alpaca.markets/v2/sip)"
expect_denied  "market-data -> IP literal 1.1.1.1:443"            "$(connect_code as-market-data https://1.1.1.1/)"
expect_denied  "market-data -> data.alpaca.markets:8443"          "$(connect_code as-market-data https://data.alpaca.markets:8443/)"
expect_denied  "market-data -> plain http data.alpaca.markets"    "$(http_code as-market-data http://data.alpaca.markets/)"
# Paging and the tape (integration decisions 2026-11-29): market-data may page and write to R2, nothing more.
expect_allowed "market-data -> api.telegram.org:443"              "$(connect_code as-market-data https://api.telegram.org/)"
expect_denied  "market-data -> ntfy.sh:443 (paging moved to Telegram)" "$(connect_code as-market-data https://ntfy.sh/)"
expect_allowed "market-data -> hc-ping.com:443"                   "$(connect_code as-market-data https://hc-ping.com/)"
expect_allowed "market-data -> <account>.r2.cloudflarestorage.com" "$(connect_code as-market-data https://abc123.r2.cloudflarestorage.com/)"
expect_denied  "market-data -> r2.cloudflarestorage.com.evil.example" "$(connect_code as-market-data https://abc.r2.cloudflarestorage.com.evil.example/)"
expect_denied  "market-data -> api.cloudflare.com:443"            "$(connect_code as-market-data https://api.cloudflare.com/)"
# Positive control for the trading host: a dead or deny-all proxy cannot pass this file.
expect_allowed "execution -> api.alpaca.markets:443"              "$(connect_code as-execution https://api.alpaca.markets/v2/account)"
# D-032 (docs/design/paper-account.md 7.1): while QuantDesk trades the owner's paper account, execution and its job
# reach the paper trading host beside the live one; no other source does.
expect_allowed "execution -> paper-api.alpaca.markets:443"        "$(connect_code as-execution https://paper-api.alpaca.markets/v2/account)"
expect_allowed "execution job -> paper-api.alpaca.markets:443"    "$(connect_code as-execution-job https://paper-api.alpaca.markets/v2/account)"
for client in as-api as-api-job as-market-data-job as-unknown; do
  expect_denied "${client#as-} -> paper-api.alpaca.markets:443"   "$(connect_code "$client" https://paper-api.alpaca.markets/v2/account)"
done
expect_denied  "execution -> paper-api.alpaca.markets:80 (plain http)" "$(http_code as-execution http://paper-api.alpaca.markets/)"
expect_denied  "execution -> alpaca.markets:443 (only the two trading hosts)" "$(connect_code as-execution https://alpaca.markets/)"
# Core's QD_PROXY_URL names the proxy by its service name: it must resolve on qd-internal and behave the same.
by_name=$(dc exec -T as-execution curl -s -o /dev/null --max-time 8 -x http://egress-proxy:3128 -w '%{http_connect}' https://api.alpaca.markets/v2/account 2>/dev/null || true)
expect_allowed "execution via http://egress-proxy:3128 -> api.alpaca.markets" "$by_name"
by_name=$(dc exec -T as-market-data curl -s -o /dev/null --max-time 8 -x http://egress-proxy:3128 -w '%{http_connect}' https://api.alpaca.markets/v2/account 2>/dev/null || true)
expect_denied  "market-data via http://egress-proxy:3128 -> api.alpaca.markets" "$by_name"
expect_denied  "execution -> data.alpaca.markets:443"             "$(connect_code as-execution https://data.alpaca.markets/v2/stocks/bars)"
expect_allowed "execution -> api.telegram.org:443"                "$(connect_code as-execution https://api.telegram.org/)"
expect_denied  "execution -> ntfy.sh:443 (paging moved to Telegram)" "$(connect_code as-execution https://ntfy.sh/)"
expect_allowed "execution -> hc-ping.com:443"                     "$(connect_code as-execution https://hc-ping.com/)"
expect_denied  "execution -> <account>.r2.cloudflarestorage.com"  "$(connect_code as-execution https://abc123.r2.cloudflarestorage.com/)"
expect_denied  "unknown container -> api.telegram.org:443"        "$(connect_code as-unknown https://api.telegram.org/)"
expect_denied  "execution -> telegram.org:443 (only the Bot API host)" "$(connect_code as-execution https://telegram.org/)"
expect_denied  "execution -> example.com:443"                     "$(connect_code as-execution https://example.com/)"
expect_denied  "unknown container -> api.alpaca.markets:443"      "$(connect_code as-unknown https://api.alpaca.markets/)"
expect_denied  "unknown container -> data.alpaca.markets:443"     "$(connect_code as-unknown https://data.alpaca.markets/)"

# Paging (D-031): every source that pages, services and job containers alike, reaches the three paging hosts
# (Telegram's Bot API, Pushover's API, the dead-man pings) and no other Pushover host; an unknown container none of them.
for client in as-api as-api-job as-execution as-execution-job as-market-data as-market-data-job; do
  expect_allowed "${client#as-} -> api.pushover.net:443"   "$(connect_code "$client" https://api.pushover.net/)"
  expect_allowed "${client#as-} -> api.telegram.org:443"   "$(connect_code "$client" https://api.telegram.org/)"
  expect_allowed "${client#as-} -> hc-ping.com:443"        "$(connect_code "$client" https://hc-ping.com/)"
  expect_denied  "${client#as-} -> pushover.net:443 (only the API host)" "$(connect_code "$client" https://pushover.net/)"
done
expect_denied  "unknown container -> api.pushover.net:443"        "$(connect_code as-unknown https://api.pushover.net/)"
expect_denied  "unknown container -> hc-ping.com:443"             "$(connect_code as-unknown https://hc-ping.com/)"
expect_denied  "execution -> client.pushover.net:443"             "$(connect_code as-execution https://client.pushover.net/)"
expect_denied  "execution -> api.pushover.net:80 (plain http)"    "$(http_code as-execution http://api.pushover.net/)"
# The new clients are no wider than their service: no trading host for the api, its job or the market-data job, no
# data host and no Access JWKS for the execution job.
expect_denied  "api -> api.alpaca.markets:443"                    "$(connect_code as-api https://api.alpaca.markets/v2/account)"
expect_denied  "api job -> api.alpaca.markets:443"                "$(connect_code as-api-job https://api.alpaca.markets/v2/account)"
expect_denied  "market-data job -> api.alpaca.markets:443"        "$(connect_code as-market-data-job https://api.alpaca.markets/v2/account)"
expect_denied  "execution job -> data.alpaca.markets:443"         "$(connect_code as-execution-job https://data.alpaca.markets/v2/stocks/bars)"
expect_denied  "execution job -> <team>.cloudflareaccess.com:443" "$(connect_code as-execution-job https://team.cloudflareaccess.com/cdn-cgi/access/certs)"

# No way round the proxy: the internal network has no route out.
if dc exec -T as-market-data curl -s -o /dev/null --max-time 5 --noproxy '*' https://1.1.1.1/ 2>/dev/null; then
  echo "FAIL direct:   market-data reached the internet without the proxy"; fail=1
else
  echo "ok   direct:   market-data has no route out except the proxy"
fi

# Denials are logged, with the source.
logged=no
for _ in 1 2 3 4 5 6 7 8 9 10; do
  log=$(dc logs egress-proxy 2>/dev/null || true)     # not piped into grep -q: with pipefail, SIGPIPE would fail it
  if grep -q '"src":"172.30.0.21".*api.alpaca.markets.*TCP_DENIED' <<<"$log"; then logged=yes; break; fi
  sleep 1
done
if [[ "$logged" == yes ]]; then
  echo "ok   logged:  the market-data -> trading-host denial is in the proxy log"
else
  echo "FAIL logged:  no denial line for market-data -> api.alpaca.markets"; fail=1
fi

exit "$fail"
