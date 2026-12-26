#!/usr/bin/env bash
# bin/qd-status against the test doubles (tests/stubs): it runs to the end with nothing deployed, its "failed
# units" section lists what `systemctl list-units 'qd-*' --state=failed` reports, or "none", and its "disk" section
# shows the free space of the data disk and the size of the market-data tape.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
fails=0
check() { local n="$1"; shift; if "$@"; then echo "ok   $n"; else echo "FAIL $n"; sed 's/^/     | /' "$T/out"; fails=$((fails+1)); fi; }
setup() {
  T=$(mktemp -d)
  export QD_TEST_PATHS=1 QD_ROOT="$T/srv" QD_RUN="$T/run" QD_PAGING="$T/paging" STUB_LOG="$T/log" STUB_STATE="$T" STUB_PAGES="$T/pages" \
         PATH="$HERE/stubs:$PATH" STUB_NOW="6 1000"
  unset STUB_FAILED_UNITS STUB_DF STUB_DF_FAIL STUB_DF_GARBAGE
  mkdir -p "$QD_ROOT/control" "$QD_ROOT/infra/compose"
}
# status: runs qd-status into $T/out and keeps the lines of its "== failed units" section in $T/failed.
status() {
  "$HERE/../bin/qd-status" >"$T/out" 2>&1; rc=$?
  awk '$0 == "== failed units" {on=1; next} /^== / {on=0} on && NF' "$T/out" > "$T/failed"
}

setup; status
check "qd-status: exit 0 with nothing deployed" test "$rc" = 0
check "qd-status: a failed units section" grep -q '^== failed units$' "$T/out"
check "qd-status: no failed unit reads none" grep -qx none "$T/failed"
check "qd-status: asks systemctl for the failed qd-* units only" grep -q "systemctl list-units qd-\* --state=failed" "$STUB_LOG"
check "qd-status: Saturday is outside the deploy window" grep -q '^deploy window: outside (Mon-Fri 04:00-20:00 America/New_York): deploys allowed$' "$T/out"
check "qd-status: the timers section is still there" grep -q '^== timers$' "$T/out"
rm -rf "$T"

setup; export STUB_NOW="2 1930"; status
check "Tuesday 19:30: inside the deploy window, and who is refused" \
  grep -q '^deploy window: inside Mon-Fri 04:00-20:00 America/New_York: api, execution, market-data, base and qd-install-units are refused$' "$T/out"
rm -rf "$T"

setup; export STUB_FAILED_UNITS='qd-anchor.service loaded failed failed QuantDesk: anchor\nqd-md-live.service loaded failed failed QuantDesk: md-live'
status
check "two failed units: exit 0" test "$rc" = 0
check "two failed units: both are listed" bash -c "grep -q '^qd-anchor.service .*failed' '$T/failed' && grep -q '^qd-md-live.service .*failed' '$T/failed'"
check "two failed units: the journalctl hint follows" grep -q 'journalctl -u' "$T/failed"
check "two failed units: not none" bash -c "! grep -qx none '$T/failed'"
rm -rf "$T"

# ---- the disk section --------------------------------------------------------------------------------------------
GB=1048576   # KiB in a GiB
# shellcheck disable=SC2317,SC2329  # called through check
disk_line() { grep -c "^$1" "$T/out" | grep -qx 1 && grep "^$1" "$T/out" | grep -q -- "$2"; }

setup; export STUB_DF="$((47 * GB)) $((58 * GB))"; status
check "disk: a disk section" grep -q '^== disk$' "$T/out"
check "disk: free and total space of the data disk" disk_line 'data disk: ' "47.0 GiB free of 58.0 GiB ($QD_ROOT)\$"
check "disk: no tape folder yet says so" disk_line 'tape: ' 'none yet'
rm -rf "$T"

setup; export STUB_DF="$((12 * GB + GB / 2)) $((58 * GB))"; mkdir -p "$QD_ROOT/market-data/tape/2026-12-07"
dd if=/dev/zero of="$QD_ROOT/market-data/tape/2026-12-07/part" bs=1024 count=2048 2>/dev/null
status
check "disk low: exit 0 (the screen never fails)" test "$rc" = 0
check "disk low: the line says LOW and names the limit" disk_line 'data disk: ' '12.5 GiB free of 58.0 GiB .*LOW: under the 15 GiB limit'
check "tape: its size and its folder" disk_line 'tape: ' "0.0 GiB in $QD_ROOT/market-data/tape\$"
"$HERE/../bin/qd-status" --no-tape >"$T/out" 2>&1
check "tape: --no-tape does not measure it" disk_line 'tape: ' 'not measured$'
rm -rf "$T"

setup; export STUB_DF_FAIL=1; status
check "df fails: exit 0 and the line says UNREADABLE" bash -c "test $rc = 0 && grep -q '^data disk:    UNREADABLE' '$T/out'"
check "df fails: the rest of the screen is still there" grep -q '^== timers$' "$T/out"
rm -rf "$T"

# No systemctl at all (a workstation): the section says so instead of failing the screen. Only where PATH has none.
setup; mkdir -p "$T/nosys"
for b in "$HERE"/stubs/*; do n=$(basename "$b"); [[ "$n" == systemctl ]] || ln -s "$b" "$T/nosys/$n"; done
PATH="$T/nosys:$(printf '%s' "$PATH" | tr ':' '\n' | grep -vx "$HERE/stubs" | paste -sd: -)"
if command -v systemctl >/dev/null 2>&1; then
  echo "ok   qd-status: no-systemctl case not run here (this machine has one)"
else
  status
  check "no systemctl: exit 0 and the section says so" bash -c "test $rc = 0 && grep -q 'systemctl not available' '$T/failed'"
fi
rm -rf "$T"
exit "$fails"
