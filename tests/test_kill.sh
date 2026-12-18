#!/usr/bin/env bash
# bin/qd-kill: the record it writes is core's kill record, and after a clear the kill folder holds only ROOT and
# engine files (core reads every other file there as a kill, so an audit copy left inside would be a permanent
# state-1 kill). Uses the test doubles in tests/stubs.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
fails=0
T=$(mktemp -d)
export QD_TEST_PATHS=1 QD_ROOT="$T/srv" QD_RUN="$T/run" QD_PAGING="$T/paging" STUB_LOG="$T/log" STUB_PAGES="$T/pages" PATH="$HERE/stubs:$PATH"
mkdir -p "$QD_ROOT/control"
# A curl in front of the double notes whether core's kill lock (fd 8) is still open while qd-kill pages.
mkdir -p "$T/bin"
printf '#!/usr/bin/env bash\n{ : <&8; } 2>/dev/null && echo held >> "%s/fd8"\nexec "%s/stubs/curl" "$@"\n' "$T" "$HERE" > "$T/bin/curl"
chmod +x "$T/bin/curl"; export PATH="$T/bin:$PATH"
printf 'QD_TELEGRAM_BOT_TOKEN=4242:fake-token-for-tests-only_x\nQD_TELEGRAM_CHAT_ID=-1007\n' > "$QD_PAGING"
check() { local n="$1"; shift; if "$@"; then echo "ok   $n"; else echo "FAIL $n"; fails=$((fails+1)); fi; }
# shellcheck disable=SC2317,SC2329  # called through check
only_kill_files() {   # every entry in the kill folder is ROOT or an engine name
  local f n
  for f in "$QD_ROOT/control"/* "$QD_ROOT/control"/.[!.]*; do
    [[ -e "$f" ]] || continue
    n=$(basename "$f")
    [[ "$n" == ROOT || "$n" == .lock || "$n" =~ ^[a-z][a-z0-9_]{1,23}$ ]] || return 1
  done
}

"$HERE/../bin/qd-kill" 3 >/dev/null 2>&1; rc=$?
check "qd-kill 3: exit 0" test "$rc" = 0
check "qd-kill 3: paged" grep -q 'root kill state 3 set on the host' "$STUB_PAGES"
check "qd-kill 3: the kill lock is released before the page" test ! -e "$T/fd8"
check "ROOT is a kill record, state 3, scope root" test "$(jq -r '[.schema,.type,.state,.scope,.engine] | map(tostring) | join(" ")' "$QD_ROOT/control/ROOT")" = "quantdesk/control@1 kill 3 root null"
check "no temp file left in the kill folder" only_kill_files
echo '{"schema":"quantdesk/control@1","type":"kill","state":1,"scope":"engine","engine":"gap_hunter"}' > "$QD_ROOT/control/gap_hunter"

"$HERE/../bin/qd-kill" clear >/dev/null 2>&1; rc=$?
check "qd-kill clear: exit 0" test "$rc" = 0
check "qd-kill clear: paged" grep -q 'root kill cleared on the host' "$STUB_PAGES"
check "qd-kill clear: the kill lock is released before the page" test ! -e "$T/fd8"
check "after a clear, ROOT is gone" test ! -e "$QD_ROOT/control/ROOT"
check "after a clear, the kill folder holds only ROOT and engine files" only_kill_files
check "the engine's own kill is untouched" test -f "$QD_ROOT/control/gap_hunter"
check "the cleared record is kept in control-audit" bash -c "ls '$QD_ROOT/control-audit'/ROOT.cleared-* >/dev/null 2>&1"
"$HERE/../bin/qd-kill" clear >/dev/null 2>&1; rc=$?
check "a second clear with nothing in force is refused" test "$rc" = 2
"$HERE/../bin/qd-kill" 4 >/dev/null 2>&1; rc=$?
check "state 4 is refused" test "$rc" = 2 -a ! -e "$QD_ROOT/control/ROOT"
# never lower: the host can raise ROOT, never take a flatten down to "no entries" (core's KillFiles.set refuses the
# same; lowering is a clear, then a new kill)
state() { jq -r .state "$QD_ROOT/control/ROOT"; }
"$HERE/../bin/qd-kill" 3 >/dev/null 2>&1
"$HERE/../bin/qd-kill" 1 >/dev/null 2>&1; rc=$?
check "qd-kill 1 over a kill 3 is refused" test "$rc" = 2
check "the kill 3 stays in force" test "$(state)" = 3
"$HERE/../bin/qd-kill" 3 >/dev/null 2>&1; rc=$?
check "the same state again is accepted" test "$rc" = 0 -a "$(state)" = 3
"$HERE/../bin/qd-kill" clear >/dev/null 2>&1
"$HERE/../bin/qd-kill" 1 >/dev/null 2>&1 && "$HERE/../bin/qd-kill" 2 >/dev/null 2>&1; rc=$?
check "a kill 1 can be raised to 2" test "$rc" = 0 -a "$(state)" = 2
echo 'not json' > "$QD_ROOT/control/ROOT"
"$HERE/../bin/qd-kill" 1 >/dev/null 2>&1; rc=$?
check "an unreadable ROOT (read as state 1) can be replaced" test "$rc" = 0 -a "$(state)" = 1
# the lock core's writers hold (the api's kill and kill_clear): a held lock refuses, and nothing is written
"$HERE/../bin/qd-kill" 3 >/dev/null 2>&1
STUB_LOCKED=1 "$HERE/../bin/qd-kill" clear >/dev/null 2>&1; rc=$?
check "clear with the kill lock held is refused" test "$rc" != 0 -a "$(state)" = 3
"$HERE/../bin/qd-kill" clear >/dev/null 2>&1
STUB_LOCKED=1 "$HERE/../bin/qd-kill" 3 >/dev/null 2>&1; rc=$?
check "a kill with the kill lock held is refused, nothing written" test "$rc" != 0 -a ! -e "$QD_ROOT/control/ROOT"
check "the kill folder holds only kill files and core's lock" only_kill_files
rm -rf "$T"
exit "$fails"
