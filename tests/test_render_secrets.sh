#!/usr/bin/env bash
# secrets/qd-render-secrets against a test double of the Secret Manager reader (tests/stubs-secrets). Needs root
# and Linux (it chowns to the apps' uids): CI runs it with sudo; elsewhere it prints SKIP.
# The values below are test strings, not credentials.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
if [[ "$(id -u)" -ne 0 || "$(uname -s)" != Linux ]]; then echo "SKIP test_render_secrets: needs root on Linux (CI runs it with sudo)"; exit 0; fi
id -u qd-secrets >/dev/null 2>&1 || useradd --system --no-create-home qd-secrets
fails=0
T=$(mktemp -d)
export QD_RUN="$T/run" QD_PAGING="$T/etc/paging" QD_SECRETS_MANIFEST="$T/manifest" STUB_ANSWERS="$T/answers" \
       STUB_LOG="$T/log" PATH="$HERE/stubs-secrets:$PATH"
cat > "$QD_SECRETS_MANIFEST" <<'M'
# app file sm uid req
execution    alpaca_live_key_id   qd-execution-alpaca-live-key-id  10020 optional
market-data  alpaca_data_key_id   qd-market-data-alpaca-key-id     10021 required
api          ntfy_topic           qd-ntfy-topic                    10010 required
host         ntfy_topic           qd-ntfy-topic                    0     required
host         hc_ping_key          qd-hc-ping-key                   0     required
host         ghcr_read_token      qd-host-ghcr-read-token          0     required
M
b64() { printf '%s' "$1" | base64 -w0; }
answers() {   # live-key status, data value
  {
    if [[ "$1" == OK ]]; then echo "qd-execution-alpaca-live-key-id OK $(b64 test-live-1)"; else echo "qd-execution-alpaca-live-key-id $1"; fi
    echo "qd-market-data-alpaca-key-id OK $(b64 "$2")"
    echo "qd-ntfy-topic OK $(b64 test-topic)"
    echo "qd-hc-ping-key OK $(b64 test-ping-key-123)"
    echo "qd-host-ghcr-read-token OK $(b64 test-ghcr)"
  } > "$STUB_ANSWERS"
}
run() { "$HERE/../secrets/qd-render-secrets" > "$T/out" 2>&1; echo $?; }
check() { local n="$1"; shift; if "$@"; then echo "ok   $n"; else echo "FAIL $n"; sed 's/^/     | /' "$T/out"; fails=$((fails+1)); fi; }
S="$QD_RUN/secrets"

answers MISSING test-data-1; rc=$(run)
check "optional live key missing: the rest renders (exit 0)" test "$rc" = 0
check "no live key file while it does not exist" test ! -e "$S/execution/alpaca_live_key_id"
check "market-data file 0400 owned by 10021" test "$(stat -c '%a %u' "$S/market-data/alpaca_data_key_id")" = "400 10021"
check "market-data directory 0500 owned by 10021" test "$(stat -c '%a %u' "$S/market-data")" = "500 10021"
check "value rendered exactly" test "$(cat "$S/market-data/alpaca_data_key_id")" = test-data-1
check "paging file written, 0600" test "$(stat -c '%a' "$QD_PAGING")" = 600 -a -n "$(grep '^QD_NTFY_TOPIC=test-topic$' "$QD_PAGING")"
check "no value printed" bash -c "! grep -q 'test-data-1\|test-topic\|test-ping' '$T/out'"

answers OK test-data-1; rc=$(run)
check "live key appears: rendered for execution only" test "$rc" = 0 -a -f "$S/execution/alpaca_live_key_id" -a ! -e "$S/api/alpaca_live_key_id" -a ! -e "$S/market-data/alpaca_live_key_id"
inode=$(stat -c %i "$S/market-data/alpaca_data_key_id")
rc=$(run)
check "unchanged value keeps its file (same inode)" test "$(stat -c %i "$S/market-data/alpaca_data_key_id")" = "$inode"

answers OK test-data-2; rc=$(run)
check "changed value: replaced and reported by name" test "$(cat "$S/market-data/alpaca_data_key_id")" = test-data-2 -a -n "$(grep 'changed: market-data/alpaca_data_key_id' "$T/out")"

export STUB_READER_FAIL=1; rc=$(run)
check "Secret Manager unreachable: exit 1" test "$rc" = 1
check "Secret Manager unreachable: live files untouched" test "$(cat "$S/market-data/alpaca_data_key_id")" = test-data-2 -a -s "$S/execution/alpaca_live_key_id"
unset STUB_READER_FAIL

answers OK test-data-3; sed -i 's/^qd-ntfy-topic OK .*/qd-ntfy-topic ERROR/' "$STUB_ANSWERS"; rc=$(run)
check "one read refused: exit 1 and nothing changed" test "$rc" = 1 -a "$(cat "$S/market-data/alpaca_data_key_id")" = test-data-2

answers OK test-data-3; sed -i 's/^qd-market-data-alpaca-key-id OK .*/qd-market-data-alpaca-key-id MISSING/' "$STUB_ANSWERS"; rc=$(run)
check "a required secret missing: exit 1 and nothing changed" test "$rc" = 1 -a "$(cat "$S/market-data/alpaca_data_key_id")" = test-data-2

check "no stage directory left behind" bash -c "! ls -d '$S'/.stage.* 2>/dev/null | grep -q ."
rm -rf "$T"
exit "$fails"
