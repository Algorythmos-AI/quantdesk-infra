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

# Dropped tape rows (2026-12-09): /health is 200 and the unit never fails for them; qd-md-live pages on its own,
# once an hour, with its own words, and keeps the total on the data disk.
drops() { mkdir -p "$QD_ROOT/market-data/tape/dropped"; printf '%s' "$2" > "$QD_ROOT/market-data/tape/dropped/$1.json"; }
tg() { printf 'QD_HC_PING_KEY=fake-ping-key-for-tests\nQD_TELEGRAM_BOT_TOKEN=4242:fake-token-for-tests-only_x\nQD_TELEGRAM_CHAT_ID=-1007\n' > "$QD_PAGING"; }
OKTG='{"ok":true,"result":{}}'
run() { STUB_CURL_ANSWER=200 STUB_TG_ANSWER="${TG:-$OKTG}" "$HERE/../bin/qd-md-live" 2>>"$T/err" >/dev/null; }
pages() { grep -c 'market-data is dropping tape rows' "$STUB_PAGES" || true; }
state() { sed -n 1p "$QD_ROOT/monitor/md-live.dropped"; }

setup; tg; drops 2026-12-09 '{"backlog": 100, "late": 0, "stop": 0, "write": 0}'
run; rc=$?
check "drops, first run: records the total on the data disk, exit 0, no page" bash -c "test $rc = 0 && test \"\$(sed -n 1p '$QD_ROOT/monitor/md-live.dropped')\" = 100 && ! grep -q 'dropping tape rows' '$STUB_PAGES'"
run; check "drops, no new rows: no page" test "$(pages)" = 0
drops 2026-12-09 '{"backlog": 150, "late": 0, "stop": 0, "write": 2}'
run; rc=$?
check "drops grew: exit 0 (the unit does not fail)" test "$rc" = 0
check "drops grew: one drop page, in its own words" test "$(pages)" = 1
check "drops grew: the live ping is still a success" \
  bash -c "grep -q 'qd-market-data-live\"' '$STUB_PAGES' && ! grep -q '/fail' '$STUB_PAGES'"
check "drops grew: the log names the new rows" grep -q "dropped 52 tape rows" "$T/err"
check "drops grew: the total moves on" test "$(state)" = 152
drops 2026-12-08 '{"late": 7}'
run
check "more drops within the hour: no second page" test "$(pages)" = 1
check "more drops within the hour: the total is held for the next page" test "$(state)" = 152
touch -t 202001010000 "$QD_RUN/alert/md-live-dropped"
run
check "after the hour: one page for everything since" bash -c "test \"\$(grep -c 'dropping tape rows' '$STUB_PAGES')\" = 2 && grep -q 'dropped 7 tape rows' '$T/err'"
check "after the hour: the total moves on" test "$(state)" = 159
rm -rf "$T"

setup; tg; drops 2026-12-05 '{"late": 1000}'; drops 2026-12-09 '{"backlog": 10}'; run
printf 'not json' > "$QD_ROOT/market-data/tape/dropped/2026-12-05.json"
drops 2026-12-09 '{"backlog": 20}'
run
check "an unreadable file: logged by name, at its last good figure" grep -q "cannot read the dropped counts in 2026-12-05.json; it counts at its last good figure, 1000" "$T/err"
check "an unreadable file: paged once" bash -c "test \"\$(grep -c 'dropped counts unreadable' '$STUB_PAGES')\" = 1"
check "an unreadable file does not hide drops in the others" bash -c "test \"\$(grep -c 'dropping tape rows' '$STUB_PAGES')\" = 1 && grep -q 'dropped 10 tape rows' '$T/err'"
touch -t 202001010000 "$QD_RUN/alert/md-live-dropped"; run
check "the same unreadable file: not paged again" bash -c "test \"\$(grep -c 'dropped counts unreadable' '$STUB_PAGES')\" = 1"
drops 2026-12-05 '{"late": 1000}'; touch -t 202001010000 "$QD_RUN/alert/md-live-dropped"; run
check "the file reads again: no false burst" test "$(pages)" = 1
check "the file reads again: total unchanged" test "$(state)" = 1020
rm -rf "$T"

setup; tg; drops 2026-12-09 '{"backlog": 10}'; run
drops 2026-12-09 '{"backlog": 40}'
TG=refused run; rc=$?
check "Telegram refuses the drop page: the run fails (qd-alert@ tries)" test "$rc" = 1
check "Telegram refuses the drop page: the paged total is held" test "$(state)" = 10
TG='{"ok":true}' run; rc=$?
check "Telegram back: the page goes out at once, for every row since" bash -c "test $rc = 0 && grep -q 'dropped 30 tape rows since the last page' '$T/err' && test \"\$(sed -n 1p '$QD_ROOT/monitor/md-live.dropped')\" = 40"
rm -rf "$T"

setup; tg; drops 2026-12-09 '{"backlog": 10}'; run
rm -rf "$QD_RUN"; drops 2026-12-09 '{"backlog": 15, "stop": 3}'
run
check "after a reboot (QD_RUN empty): drops since the last run still page" test "$(pages)" = 1
rm -rf "$T"
setup; tg; drops 2026-12-09 '{"backlog": 10}'
mkdir -p "$QD_ROOT/monitor/md-live.dropped.tmp"    # a folder where the temp file goes: the write fails
run; rc=$?
check "the state cannot be written: the run fails" test "$rc" = 1
check "the state cannot be written: logged" grep -q "cannot write .*md-live.dropped" "$T/err"
rm -rf "$T"

# D-031 rule 4: Pushover is configured and refuses; Telegram takes both pages of a run. One notice names Pushover on
# Telegram, after both pages (at most one notice a run keeps the run under TimeoutStartSec=45), and none the next run
# the same New York day.
po() { tg; printf 'QD_PUSHOVER_APP_TOKEN=%s\nQD_PUSHOVER_USER_KEY=%s\n' "$(printf 'a%.0s' {1..30})" "$(printf 'u%.0s' {1..30})" >> "$QD_PAGING"; }
setup; po; drops 2026-12-05 '{"late": 1}'; drops 2026-12-09 '{"backlog": 10}'; run
printf 'not json' > "$QD_ROOT/market-data/tape/dropped/2026-12-05.json"; drops 2026-12-09 '{"backlog": 20}'
STUB_PO_ANSWER='{"status":0}' run; rc=$?
check "Pushover refuses both pages: the run still passes (Telegram took them)" test "$rc" = 0
check "Pushover refuses both pages: both went to Telegram" bash -c "grep -q 'dropping tape rows' '$STUB_PAGES' && grep -q 'dropped counts unreadable' '$STUB_PAGES'"
check "Pushover refuses both pages: one notice names it, after both pages" \
  bash -c "test \"\$(grep -c 'Pushover did not accept a page' '$STUB_PAGES')\" = 1 && tail -1 '$STUB_PAGES' | grep -q 'did not accept a page'"
check "Pushover refuses both pages: the notice names the first page" bash -c "tail -1 '$STUB_PAGES' | grep -q 'market-data is dropping tape rows'"
drops 2026-12-09 '{"backlog": 30}'; touch -t 202001010000 "$QD_RUN/alert/md-live-dropped"
STUB_PO_ANSWER='{"status":0}' run
check "the same day: no second notice" bash -c "test \"\$(grep -c 'Pushover did not accept a page' '$STUB_PAGES')\" = 1"
rm -rf "$T"
exit "$fails"
