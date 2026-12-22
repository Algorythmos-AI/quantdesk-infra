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
api          qd_pushover_app_token qd-pushover-app-token           10010 absent-ok
api          qd_pushover_user_key qd-pushover-user-key             10010 absent-ok
host         pushover_app_token   qd-pushover-app-token            0     absent-ok
host         pushover_user_key    qd-pushover-user-key             0     absent-ok
M
b64() { printf '%s' "$1" | base64 -w0; }
# The Pushover pair's answers: PO_APP and PO_USER are MISSING, ERROR or OK:<value> (OK: alone is an empty value).
PO_APP=MISSING; PO_USER=MISSING
po() { if [[ "$2" == OK:* ]]; then echo "$1 OK $(b64 "${2#OK:}")"; else echo "$1 $2"; fi; }
answers() {   # live-key status, data value
  {
    po qd-pushover-app-token "$PO_APP"
    po qd-pushover-user-key "$PO_USER"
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
# shellcheck disable=SC2317,SC2329  # called through check
is_absent() { cmp -s "$1" <(printf '__qd_absent__\n'); }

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
check "Pushover pair missing (absent-ok): the render still succeeds" test "$rc" = 0
check "absent-ok missing: the file holds exactly the marker and a newline" is_absent "$S/api/qd_pushover_app_token"
check "absent-ok missing: both of the pair, for the app and the host" bash -c "for f in api/qd_pushover_user_key host/pushover_app_token host/pushover_user_key; do cmp -s '$S/'\$f <(printf '__qd_absent__\\n') || exit 1; done"
check "absent-ok marker: 0400 owned by the app's uid, like a real secret" test "$(stat -c '%a %u' "$S/api/qd_pushover_app_token")" = "400 10010"
check "absent-ok marker: the paging file carries the marker for both" test "$(grep -c '^QD_PUSHOVER_\(APP_TOKEN\|USER_KEY\)=__qd_absent__$' "$QD_PAGING")" = 2
check "absent-ok marker: the output names the absent files" grep -q 'rendered as absent.*api/qd_pushover_app_token' "$T/out"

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

# ---- the Pushover pair (absent-ok) --------------------------------------------------------------------------------
check "a required secret missing: no Pushover file changed either" is_absent "$S/api/qd_pushover_app_token"

PO_APP=OK:test-po-app-1; PO_USER=OK:test-po-user-1; answers OK test-data-2; rc=$(run)
check "Pushover pair present: rendered (exit 0)" test "$rc" = 0
check "Pushover pair present: the value replaces the marker exactly" test "$(cat "$S/api/qd_pushover_app_token")" = test-po-app-1 -a "$(cat "$S/host/pushover_user_key")" = test-po-user-1
check "Pushover pair present: 0400 owned by the app's uid" test "$(stat -c '%a %u' "$S/api/qd_pushover_user_key")" = "400 10010"
check "Pushover pair present: in the paging file" bash -c "grep -q '^QD_PUSHOVER_APP_TOKEN=test-po-app-1$' '$QD_PAGING' && grep -q '^QD_PUSHOVER_USER_KEY=test-po-user-1$' '$QD_PAGING'"
check "Pushover pair present: paging file still 0600" test "$(stat -c '%a' "$QD_PAGING")" = 600
check "Pushover pair present: no value printed" bash -c "! grep -q 'test-po-' '$T/out'"
inode=$(stat -c %i "$QD_PAGING"); rc=$(run)
check "Pushover pair unchanged: the paging file is left alone (same inode)" test "$rc" = 0 -a "$(stat -c %i "$QD_PAGING")" = "$inode"

PO_APP=OK:test-po-app-1; PO_USER=MISSING; answers OK test-data-2; rc=$(run)
check "one of the pair absent: rendered (exit 0)" test "$rc" = 0
check "one of the pair absent: the present one keeps its value, the other is the marker" bash -c "test \"\$(cat '$S/api/qd_pushover_app_token')\" = test-po-app-1 && cmp -s '$S/api/qd_pushover_user_key' <(printf '__qd_absent__\\n')"
check "one of the pair absent: the paging file says so" bash -c "grep -q '^QD_PUSHOVER_APP_TOKEN=test-po-app-1$' '$QD_PAGING' && grep -q '^QD_PUSHOVER_USER_KEY=__qd_absent__$' '$QD_PAGING'"

PO_APP=OK:; PO_USER=MISSING; answers OK test-data-2; rc=$(run)
check "absent-ok whose value decodes empty: rendered (exit 0)" test "$rc" = 0
check "absent-ok whose value decodes empty: the marker, not an empty file" is_absent "$S/api/qd_pushover_app_token"

PO_APP=OK:test-po-app-2; PO_USER=OK:test-po-user-2; answers OK test-data-2; rc=$(run)
: > "$STUB_LOG"; PO_APP=ERROR; PO_USER=OK:test-po-user-3; answers OK test-data-3; rc=$(run)
check "a Pushover read that fails (ERROR): the whole render refuses (exit 1)" test "$rc" = 1
check "a Pushover read that fails: tried three times first" test "$(grep '^sleep' "$STUB_LOG" | paste -sd, -)" = "sleep 5,sleep 15"
check "a Pushover read that fails: nothing changed, the marker is not written" test "$(cat "$S/api/qd_pushover_app_token")" = test-po-app-2 -a "$(cat "$S/api/qd_pushover_user_key")" = test-po-user-2 -a "$(cat "$S/market-data/qd_data_key_id")" = test-data-2
check "a Pushover read that fails: the paging file keeps the last good pair" grep -q '^QD_PUSHOVER_APP_TOKEN=test-po-app-2$' "$QD_PAGING"

PO_APP=MISSING; PO_USER=MISSING; answers OK test-data-3; sed -i 's/^qd-market-data-alpaca-key-id OK .*/qd-market-data-alpaca-key-id MISSING/' "$STUB_ANSWERS"; rc=$(run)
check "a required secret missing beside an absent Pushover pair: exit 1, nothing changed" test "$rc" = 1 -a "$(cat "$S/api/qd_pushover_app_token")" = test-po-app-2

answers OK test-data-2; rc=$(run)
check "the Pushover secrets removed from Secret Manager: the markers replace the values" bash -c "test $rc = 0 && cmp -s '$S/api/qd_pushover_app_token' <(printf '__qd_absent__\\n') && grep -q '^QD_PUSHOVER_APP_TOKEN=__qd_absent__$' '$QD_PAGING'"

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

# ---- the paper broker key pair (D-032 7.2: absent-ok, execution only) --------------------------------------------
cat >> "$QD_SECRETS_MANIFEST" <<'M'
execution    qd_alpaca_paper_key_id qd-execution-alpaca-paper-key-id 10020 absent-ok
execution    qd_alpaca_paper_secret_key qd-execution-alpaca-paper-secret-key 10020 absent-ok
M
paper() { echo "qd-execution-alpaca-paper-key-id $1"; echo "qd-execution-alpaca-paper-secret-key $2"; }
answers OK test-data-2; paper "OK $(b64 test-paper-id-1)" "OK $(b64 test-paper-secret-1)" >> "$STUB_ANSWERS"; rc=$(run)
check "paper pair present: rendered (exit 0)" test "$rc" = 0
check "paper pair present: the values, 0400 owned by execution's uid" bash -c "test \"\$(cat '$S/execution/qd_alpaca_paper_key_id')\" = test-paper-id-1 && test \"\$(stat -c '%a %u' '$S/execution/qd_alpaca_paper_secret_key')\" = '400 10020'"
check "paper pair present: rendered for no other app" bash -c "! ls '$S'/*/qd_alpaca_paper_* 2>/dev/null | grep -v '/execution/'"
check "paper pair present: no value printed" bash -c "! grep -q 'test-paper-' '$T/out'"
answers OK test-data-2; paper MISSING MISSING >> "$STUB_ANSWERS"; rc=$(run)
check "paper pair disabled (qd-sm-read: MISSING for a disabled newest version, tests/test_sm_read.sh): rendered (exit 0)" test "$rc" = 0
check "paper pair disabled: the marker replaces both values, never the old key" \
  bash -c "cmp -s '$S/execution/qd_alpaca_paper_key_id' <(printf '__qd_absent__\\n') && cmp -s '$S/execution/qd_alpaca_paper_secret_key' <(printf '__qd_absent__\\n')"

check "no stage directory left behind" bash -c "! ls -d '$S'/.stage.* 2>/dev/null | grep -q ."
rm -rf "$T"
exit "$fails"
