#!/usr/bin/env bash
# bin/qd-md-live against the curl double (tests/stubs): a 200 pings qd-market-data-live and exits 0; a 503 or no
# answer pings /fail and exits 1; the ping carries the key from the paging file and a fixed body only.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
fails=0
check() { local n="$1"; shift; if "$@"; then echo "ok   $n"; else echo "FAIL $n"; fails=$((fails+1)); fi; }
setup() {
  T=$(mktemp -d)
  export QD_TEST_PATHS=1 QD_ROOT="$T/srv" QD_RUN="$T/run" QD_PAGING="$T/paging" STUB_PAGES="$T/pages" PATH="$HERE/stubs:$PATH"
  printf 'QD_HC_PING_KEY=fake-ping-key-for-tests\n' > "$QD_PAGING"
  : > "$STUB_PAGES"; : > "$STUB_PAGES.argv"
}

setup; STUB_CURL_ANSWER=200 "$HERE/../bin/qd-md-live" >/dev/null 2>&1; rc=$?
check "200: exit 0" test "$rc" = 0
check "200: one success ping to qd-market-data-live" \
  bash -c "grep -c 'hc-ping.com/fake-ping-key-for-tests/qd-market-data-live\"' '$STUB_PAGES' | grep -qx 1 && ! grep -q '/fail' '$STUB_PAGES'"
check "200: the ping body is the fixed word" grep -q -- '-d exit ok' "$STUB_PAGES.argv"
check "200: the key is never on a command line" bash -c "! grep -q fake-ping-key '$STUB_PAGES.argv'"
rm -rf "$T"

setup; STUB_CURL_ANSWER=503 "$HERE/../bin/qd-md-live" >/dev/null 2>&1; rc=$?
check "503: exit 1" test "$rc" = 1
check "503: one /fail ping" bash -c "grep -c 'qd-market-data-live/fail\"' '$STUB_PAGES' | grep -qx 1"
rm -rf "$T"

setup; STUB_CURL_ANSWER=000 "$HERE/../bin/qd-md-live" >/dev/null 2>&1; rc=$?
check "no answer: exit 1 and a /fail ping" bash -c "test $rc = 1 && grep -q 'qd-market-data-live/fail\"' '$STUB_PAGES'"
rm -rf "$T"

# Dropped tape rows (2026-12-09): /health is 200, so the ping is a success, but new drops exit 1 (the page).
drops() { mkdir -p "$QD_ROOT/market-data/tape/dropped"; printf '%s' "$2" > "$QD_ROOT/market-data/tape/dropped/$1.json"; }
setup; drops 2026-12-09 '{"backlog": 100, "late": 0, "stop": 0, "write": 0}'
STUB_CURL_ANSWER=200 "$HERE/../bin/qd-md-live" >/dev/null 2>&1; rc=$?
check "drops, first run: records the total and exits 0" bash -c "test $rc = 0 && grep -qx 100 '$QD_RUN/md-live.dropped'"
STUB_CURL_ANSWER=200 "$HERE/../bin/qd-md-live" >/dev/null 2>&1; rc=$?
check "drops, no new rows: exit 0" test "$rc" = 0
drops 2026-12-09 '{"backlog": 150, "late": 0, "stop": 0, "write": 2}'
: > "$STUB_PAGES"
STUB_CURL_ANSWER=200 "$HERE/../bin/qd-md-live" 2>"$T/err" >/dev/null; rc=$?
check "drops grew: exit 1 (OnFailure pages)" test "$rc" = 1
check "drops grew: the live ping is still a success" \
  bash -c "grep -q 'qd-market-data-live\"' '$STUB_PAGES' && ! grep -q '/fail' '$STUB_PAGES'"
check "drops grew: the log names the new rows" grep -q "dropped 52 tape rows" "$T/err"
drops 2026-12-08 '{"late": 7}'
STUB_CURL_ANSWER=200 "$HERE/../bin/qd-md-live" >/dev/null 2>&1; rc=$?
check "drops in another session add up: exit 1" bash -c "test $rc = 1 && grep -qx 159 '$QD_RUN/md-live.dropped'"
rm "$QD_ROOT/market-data/tape/dropped/2026-12-08.json"
STUB_CURL_ANSWER=200 "$HERE/../bin/qd-md-live" >/dev/null 2>&1; rc=$?
check "a session removed (archive, prune): total falls, exit 0" test "$rc" = 0
printf 'not json' > "$QD_ROOT/market-data/tape/dropped/2026-12-10.json"
STUB_CURL_ANSWER=200 "$HERE/../bin/qd-md-live" >/dev/null 2>&1; rc=$?
check "an unreadable file: not known, no page" test "$rc" = 0
rm -rf "$T"
exit "$fails"
