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
execution    qd_alpaca_live_key_id qd-execution-alpaca-live-key-id  10020 optional
market-data  qd_data_key_id       qd-market-data-alpaca-key-id     10021 required
api          qd_telegram_chat_id  qd-telegram-chat-id              10010 required
host         telegram_bot_token   qd-telegram-bot-token            0     required
host         telegram_chat_id     qd-telegram-chat-id              0     required
host         hc_ping_key          qd-hc-ping-key                   0     required
host         ghcr_read_token      qd-host-ghcr-read-token          0     required
M
b64() { printf '%s' "$1" | base64 -w0; }
answers() {   # live-key status, data value
  {
    if [[ "$1" == OK ]]; then echo "qd-execution-alpaca-live-key-id OK $(b64 test-live-1)"; else echo "qd-execution-alpaca-live-key-id $1"; fi
    echo "qd-market-data-alpaca-key-id OK $(b64 "$2")"
    echo "qd-telegram-bot-token OK $(b64 4242:fake-token-for-tests-only_x)"
    echo "qd-telegram-chat-id OK $(b64 -1007)"
    echo "qd-hc-ping-key OK $(b64 test-ping-key-123)"
    echo "qd-host-ghcr-read-token OK $(b64 test-ghcr)"
  } > "$STUB_ANSWERS"
}
run() { "$HERE/../secrets/qd-render-secrets" > "$T/out" 2>&1; echo $?; }
check() { local n="$1"; shift; if "$@"; then echo "ok   $n"; else echo "FAIL $n"; sed 's/^/     | /' "$T/out"; fails=$((fails+1)); fi; }
S="$QD_RUN/secrets"

answers MISSING test-data-1; rc=$(run)
check "optional live key missing: the rest renders (exit 0)" test "$rc" = 0
check "no live key file while it does not exist" test ! -e "$S/execution/qd_alpaca_live_key_id"
check "market-data file 0400 owned by 10021" test "$(stat -c '%a %u' "$S/market-data/qd_data_key_id")" = "400 10021"
check "market-data directory 0500 owned by 10021" test "$(stat -c '%a %u' "$S/market-data")" = "500 10021"
check "value rendered exactly" test "$(cat "$S/market-data/qd_data_key_id")" = test-data-1
check "paging file written, 0600" test "$(stat -c '%a' "$QD_PAGING")" = 600 -a -n "$(grep '^QD_TELEGRAM_BOT_TOKEN=4242:fake-token-for-tests-only_x$' "$QD_PAGING")"
check "paging file holds the chat id" grep -q '^QD_TELEGRAM_CHAT_ID=-1007$' "$QD_PAGING"
check "one Secret Manager secret, two apps: chat id rendered for api too" test "$(cat "$S/api/qd_telegram_chat_id")" = -1007
check "no value printed" bash -c "! grep -q 'test-data-1\|fake-token\|1007\|test-ping' '$T/out'"

answers OK test-data-1; rc=$(run)
check "live key appears: rendered for execution only" test "$rc" = 0 -a -f "$S/execution/qd_alpaca_live_key_id" -a ! -e "$S/api/qd_alpaca_live_key_id" -a ! -e "$S/market-data/qd_alpaca_live_key_id"
inode=$(stat -c %i "$S/market-data/qd_data_key_id")
rc=$(run)
check "unchanged value keeps its file (same inode)" test "$(stat -c %i "$S/market-data/qd_data_key_id")" = "$inode"

answers OK test-data-2; rc=$(run)
check "changed value: replaced and reported by name" test "$(cat "$S/market-data/qd_data_key_id")" = test-data-2 -a -n "$(grep 'changed: market-data/qd_data_key_id' "$T/out")"

: > "$STUB_LOG"; export STUB_READER_FAIL=1; rc=$(run)
check "Secret Manager unreachable: exit 1" test "$rc" = 1
check "Secret Manager unreachable: three tries, 5 s and 15 s apart" test "$(grep '^sleep' "$STUB_LOG" | paste -sd, -)" = "sleep 5,sleep 15"
check "Secret Manager unreachable: live files untouched" test "$(cat "$S/market-data/qd_data_key_id")" = test-data-2 -a -s "$S/execution/qd_alpaca_live_key_id"
unset STUB_READER_FAIL
: > "$STUB_LOG"; rm -f "$STUB_LOG.reads"; export STUB_READER_FAIL_TIMES=2; answers OK test-data-2b; rc=$(run)
check "the read answers on the third try: rendered (exit 0)" test "$rc" = 0 -a "$(cat "$S/market-data/qd_data_key_id")" = test-data-2b -a "$(grep -c '^sleep' "$STUB_LOG")" = 2
unset STUB_READER_FAIL_TIMES
answers OK test-data-2; rc=$(run)

# One secret's call times out (qd-sm-read prints ERROR and still exits 0): the whole read is tried again, 5 s and
# 15 s apart, and a later answer renders.
answers OK test-data-2c; sed 's/^qd-market-data-alpaca-key-id OK .*/qd-market-data-alpaca-key-id ERROR/' "$STUB_ANSWERS" > "$STUB_ANSWERS.err"
: > "$STUB_LOG"; rm -f "$STUB_LOG.reads"; export STUB_ERROR_TIMES=1; rc=$(run)
check "one secret timed out once: tried again, rendered (exit 0)" test "$rc" = 0 -a "$(cat "$S/market-data/qd_data_key_id")" = test-data-2c -a "$(grep '^sleep' "$STUB_LOG" | paste -sd, -)" = "sleep 5"
check "the retry names the secret, not its value" bash -c "grep -q 'qd-market-data-alpaca-key-id' '$T/out' && ! grep -q 'test-data-2c\\|fake-token\\|test-ping' '$T/out'"
unset STUB_ERROR_TIMES
answers OK test-data-2; rc=$(run)

: > "$STUB_LOG"
answers OK test-data-3; sed -i 's/^qd-telegram-bot-token OK .*/qd-telegram-bot-token ERROR/' "$STUB_ANSWERS"; rc=$(run)
check "one read refused: exit 1 and nothing changed" test "$rc" = 1 -a "$(cat "$S/market-data/qd_data_key_id")" = test-data-2
check "one read refused: three tries, 5 s and 15 s apart, before giving up" test "$(grep '^sleep' "$STUB_LOG" | paste -sd, -)" = "sleep 5,sleep 15"

answers OK test-data-3; sed -i 's/^qd-market-data-alpaca-key-id OK .*/qd-market-data-alpaca-key-id MISSING/' "$STUB_ANSWERS"; rc=$(run)
check "a required secret missing: exit 1 and nothing changed" test "$rc" = 1 -a "$(cat "$S/market-data/qd_data_key_id")" = test-data-2

# The registry login goes through the daemon, and Docker starts after this unit: while Docker is not up, the login
# waits for the next run.
echo test-ghcr-user > "$T/etc/ghcr-user"
export DOCKER_CONFIG="$T/docker"; mkdir -p "$DOCKER_CONFIG"; echo '{"auths":{}}' > "$DOCKER_CONFIG/config.json"   # a login exists
answers OK test-data-2; sed -i "s|^qd-host-ghcr-read-token OK .*|qd-host-ghcr-read-token OK $(b64 test-ghcr-2)|" "$STUB_ANSWERS"
: > "$STUB_LOG"; export STUB_DOCKER_DOWN=1; rc=$(run)
check "Docker not up: rendered (exit 0), no login, the login is left due" test "$rc" = 0 -a -e "$S/.ghcr-login-due" -a -z "$(grep 'docker login' "$STUB_LOG")"
unset STUB_DOCKER_DOWN; rc=$(run)
check "Docker up on the next run: one login, nothing left due" test "$rc" = 0 -a ! -e "$S/.ghcr-login-due" -a "$(grep -c 'docker login' "$STUB_LOG")" = 1
# A login that is refused is tried again by the next run, though the token no longer changes.
sed -i "s|^qd-host-ghcr-read-token OK .*|qd-host-ghcr-read-token OK $(b64 test-ghcr-3)|" "$STUB_ANSWERS"
: > "$STUB_LOG"; export STUB_LOGIN_FAIL=1; rc=$(run)
check "the login is refused: rendered (exit 0) and the login is left due" test "$rc" = 0 -a -e "$S/.ghcr-login-due" -a "$(grep -c 'docker login' "$STUB_LOG")" = 1
unset STUB_LOGIN_FAIL; : > "$STUB_LOG"; rc=$(run)
check "the next run, token unchanged: logs in again, nothing left due" test "$rc" = 0 -a ! -e "$S/.ghcr-login-due" -a "$(grep -c 'docker login' "$STUB_LOG")" = 1
: > "$STUB_LOG"; rc=$(run)
check "a run with nothing due and nothing changed: no login" test "$rc" = 0 -a -z "$(grep 'docker login' "$STUB_LOG")"
unset DOCKER_CONFIG

check "no stage directory left behind" bash -c "! ls -d '$S'/.stage.* 2>/dev/null | grep -q ."
rm -rf "$T"
exit "$fails"
