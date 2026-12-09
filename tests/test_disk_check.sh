#!/usr/bin/env bash
# bin/qd-disk-check against the df and curl doubles (tests/stubs): 15 GiB or more free pings qd-disk and exits 0; less,
# or a df that cannot be read, pings /fail and exits 1 (the unit's OnFailure pages). The limit is QD_DISK_MIN_GB, in GiB.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
fails=0
GB=1048576   # KiB in a GiB
check() { local n="$1"; shift; if "$@"; then echo "ok   $n"; else echo "FAIL $n"; sed 's/^/     | /' "$T/out"; fails=$((fails+1)); fi; }
setup() {
  T=$(mktemp -d)
  export QD_TEST_PATHS=1 QD_ROOT="$T/srv" QD_RUN="$T/run" QD_PAGING="$T/paging" STUB_PAGES="$T/pages" PATH="$HERE/stubs:$PATH"
  unset STUB_DF STUB_DF_FAIL STUB_DF_GARBAGE
  mkdir -p "$QD_ROOT"
  printf 'QD_HC_PING_KEY=fake-ping-key-for-tests\n' > "$QD_PAGING"
  : > "$STUB_PAGES"; : > "$STUB_PAGES.argv"
}
disk() { "$HERE/../bin/qd-disk-check" >"$T/out" 2>&1; rc=$?; }

setup; export STUB_DF="$((47 * GB)) $((58 * GB))"; disk
check "47 GiB free: exit 0" test "$rc" = 0
check "47 GiB free: one success ping to qd-disk" \
  bash -c "grep -c 'hc-ping.com/fake-ping-key-for-tests/qd-disk\"' '$STUB_PAGES' | grep -qx 1 && ! grep -q '/fail' '$STUB_PAGES'"
check "47 GiB free: the key is never on a command line" bash -c "! grep -q fake-ping-key '$STUB_PAGES.argv'"
rm -rf "$T"

setup; export STUB_DF="$((15 * GB)) $((58 * GB))"; disk
check "exactly 15 GiB free: exit 0 (the limit is under 15 GiB)" test "$rc" = 0
rm -rf "$T"

setup; export STUB_DF="$((15 * GB - 1)) $((58 * GB))"; disk
check "one KiB under 15 GiB: exit 1" test "$rc" = 1
check "one KiB under 15 GiB: one /fail ping" bash -c "grep -c 'qd-disk/fail\"' '$STUB_PAGES' | grep -qx 1"
check "one KiB under 15 GiB: the log names the free space and the limit" grep -q 'disk low: 15.0 GiB free .*limit 15 GiB' "$T/out"
rm -rf "$T"

setup; export STUB_DF="$((2 * GB)) $((58 * GB))"; disk
check "2 GiB free: exit 1 and a /fail ping" bash -c "test $rc = 1 && grep -q 'qd-disk/fail\"' '$STUB_PAGES'"
rm -rf "$T"

setup; export STUB_DF_FAIL=1; disk
check "df fails: exit 1 and a /fail ping (an unreadable disk is not a healthy one)" bash -c "test $rc = 1 && grep -q 'qd-disk/fail\"' '$STUB_PAGES'"
check "df fails: no success ping" bash -c "! grep -q 'qd-disk\"' '$STUB_PAGES'"
rm -rf "$T"

setup; export STUB_DF_GARBAGE=1; disk
check "df answers without numbers: exit 1" test "$rc" = 1
rm -rf "$T"

setup; export STUB_DF="$((47 * GB)) $((58 * GB))"; rm -f "$QD_PAGING"; disk
check "no ping key configured: still exit 0, nothing sent" bash -c "test $rc = 0 && test ! -s '$STUB_PAGES'"
rm -rf "$T"
exit "$fails"
