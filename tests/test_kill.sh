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
# A flock that lets another writer in right before the lock is had, a sync that notes what it was given, whether the new
# kill was in place by then and what had been said, and a mktemp and an mv that fail on demand (a full disk).
cat > "$T/bin/flock" <<SH
#!/usr/bin/env bash
[[ -z "\${LATE:-}" ]] || bash -c "\$LATE"
exec "$HERE/stubs/flock" "\$@"
SH
cat > "$T/bin/sync" <<SH
#!/usr/bin/env bash
echo "sync \$* state=\$(jq -r .state "$T/srv/control/ROOT" 2>/dev/null) said=\$(grep -c 'written;' "$T/out" 2>/dev/null)" >> "$T/syncs"
[[ -z "\${SYNC_FAILS:-}" || "\$*" != \$SYNC_FAILS ]]
SH
# shellcheck disable=SC2016  # for the double, not for here
printf '#!/usr/bin/env bash\n[[ -z "${DISK_FULL:-}" ]] || exit 1\nexec /usr/bin/mktemp "$@"\n' > "$T/bin/mktemp"
# shellcheck disable=SC2016  # for the double, not for here
printf '#!/usr/bin/env bash\n[[ -z "${MV_FAILS:-}" ]] || exit 1\nexec /bin/mv "$@"\n' > "$T/bin/mv"
chmod +x "$T/bin/"*; export PATH="$T/bin:$PATH"
printf 'QD_TELEGRAM_BOT_TOKEN=4242:fake-token-for-tests-only_x\nQD_TELEGRAM_CHAT_ID=-1007\n' > "$QD_PAGING"
check() { local n="$1"; shift; if "$@"; then echo "ok   $n"; else echo "FAIL $n"; fails=$((fails+1)); fi; }
# the owner's clear: look, then run the very command that was shown
shown() { "$HERE/../bin/qd-kill" clear "$@" 2>&1 | sed -n 's/.*sudo qd-kill clear //p' | tail -1; }
clear_shown() { local a; a=$(shown); [[ -n "$a" ]] || return 2; read -ra a <<< "$a"; "$HERE/../bin/qd-kill" clear "${a[@]}"; }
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

clear_shown >/dev/null 2>&1; rc=$?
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
clear_shown >/dev/null 2>&1
"$HERE/../bin/qd-kill" 1 >/dev/null 2>&1 && "$HERE/../bin/qd-kill" 2 >/dev/null 2>&1; rc=$?
check "a kill 1 can be raised to 2" test "$rc" = 0 -a "$(state)" = 2
echo 'not json' > "$QD_ROOT/control/ROOT"
"$HERE/../bin/qd-kill" 1 >/dev/null 2>&1; rc=$?
check "an unreadable ROOT (read as state 1) can be replaced" test "$rc" = 0 -a "$(state)" = 1
# the lock core's writers hold (the api's kill and kill_clear): a held lock refuses, and nothing is written
"$HERE/../bin/qd-kill" 3 >/dev/null 2>&1
read -ra named <<< "$(shown)"
STUB_LOCKED=1 "$HERE/../bin/qd-kill" clear "${named[@]}" >/dev/null 2>&1; rc=$?
check "clear with the kill lock held is refused" test "$rc" != 0 -a "$(state)" = 3
clear_shown >/dev/null 2>&1
STUB_LOCKED=1 "$HERE/../bin/qd-kill" 3 >/dev/null 2>&1; rc=$?
check "a kill with the kill lock held is refused, nothing written" test "$rc" != 0 -a ! -e "$QD_ROOT/control/ROOT"
check "the kill folder holds only kill files and core's lock" only_kill_files

# ---- a clear names the kill that was shown
kill_cmd="$HERE/../bin/qd-kill"
files() { (cd "$QD_ROOT/control" && for f in ROOT gap_hunter; do [[ -e "$f" ]] && cat "$f"; done; true); }
rm -f "$QD_ROOT/control/ROOT" "$QD_ROOT/control/gap_hunter"
engine_kill() { printf '{"schema":"quantdesk/control@1","type":"kill","state":%s,"scope":"engine","engine":"gap_hunter","actor":"owner","reason_code":"OWNER","ts":"2026-12-01T15:00:00+00:00"}\n' "$1" > "$QD_ROOT/control/.gap_hunter.new" && /bin/mv -f "$QD_ROOT/control/.gap_hunter.new" "$QD_ROOT/control/gap_hunter"; }
export QD_ROOT kill_cmd; export -f engine_kill
for scope in root engine; do
  if [[ "$scope" == root ]]; then where=(); f=ROOT; set_kill() { "$kill_cmd" "$1" >/dev/null 2>&1; }
  else where=(gap_hunter); f=gap_hunter; set_kill() { engine_kill "$1"; }; fi
  export -f set_kill
  set_kill 2
  out=$("$kill_cmd" clear ${where[@]+"${where[@]}"} 2>&1); rc=$?
  check "$scope: a bare clear changes nothing" test "$rc" = 2 -a "$(jq -r .state "$QD_ROOT/control/$f")" = 2
  check "$scope: it shows the state, who set it and when" grep -Eq "in force in $f: kill state 2, set by owner[.a-z]* at 20.*, reason OWNER" <<< "$out"
  read -ra named <<< "$(shown ${where[@]+"${where[@]}"})"
  for newer in 2 3; do
    read -ra named <<< "$(shown ${where[@]+"${where[@]}"})"
    set_kill "$newer"; before=$(files)
    out=$("$kill_cmd" clear "${named[@]}" 2>&1); rc=$?
    check "$scope: a kill $newer set since it was shown stays" test "$rc" = 2 -a "$(files)" = "$before" -a "$(jq -r .state "$QD_ROOT/control/$f")" = "$newer"
    check "$scope: and the kill now in force is shown" grep -q "in force in $f: kill state $newer," <<< "$out"
    if [[ "$scope" == engine ]]; then engine_kill 2; else clear_shown >/dev/null 2>&1; set_kill 2; fi
    read -ra named <<< "$(shown ${where[@]+"${where[@]}"})"
    LATE='LATE= set_kill '"$newer" "$kill_cmd" clear "${named[@]}" >/dev/null 2>&1; rc=$?
    check "$scope: a kill $newer set right before the lock is had stays" test "$rc" = 2 -a "$(jq -r .state "$QD_ROOT/control/$f")" = "$newer"
    if [[ "$scope" == engine ]]; then engine_kill 2; else clear_shown >/dev/null 2>&1; set_kill 2; fi
  done
  read -ra named <<< "$(shown ${where[@]+"${where[@]}"})"
  last=$(( ${#named[@]} - 1 ))
  wrong=("${named[@]}"); wrong[last - 1]=1
  "$kill_cmd" clear "${wrong[@]}" >/dev/null 2>&1; rc=$?
  check "$scope: the state must be the one shown too" test "$rc" = 2 -a -e "$QD_ROOT/control/$f"
  "$kill_cmd" clear "${named[@]:0:last}" >/dev/null 2>&1; rc=$?
  check "$scope: a state with no id is refused" test "$rc" = 2 -a -e "$QD_ROOT/control/$f"
  "$kill_cmd" clear "${named[@]}" >/dev/null 2>&1; rc=$?
  check "$scope: the kill that was shown is cleared, and kept" test "$rc" = 0 -a ! -e "$QD_ROOT/control/$f" -a -n "$(find "$QD_ROOT/control-audit" -name "$f.cleared-*")"
done
echo 'not json' > "$QD_ROOT/control/ROOT"
out=$("$kill_cmd" clear 2>&1)
check "a ROOT that cannot be read is shown as what it counts as, state 1" test -n "$(grep "in force in ROOT: kill state 1, its record cannot be read" <<< "$out")" -a -n "$(grep "sudo qd-kill clear 1 " <<< "$out")"
read -ra named <<< "$(shown)"
cp -p "$QD_ROOT/control/ROOT" "$T/before"; echo 'NOT JSON' > "$QD_ROOT/control/ROOT"; touch -r "$T/before" "$QD_ROOT/control/ROOT"
"$kill_cmd" clear "${named[@]}" >/dev/null 2>&1; rc=$?
check "the same file and time with other bytes is another kill, and stays" test "$rc" = 2 -a "$(cat "$QD_ROOT/control/ROOT")" = "NOT JSON"
: > "$T/syncs"
clear_shown >/dev/null 2>&1; rc=$?
check "a ROOT that cannot be read can be cleared as shown" test "$rc" = 0 -a ! -e "$QD_ROOT/control/ROOT"
check "a clear is synced too, once the file is gone: the evidence and the kill folder" grep -q "^sync $QD_ROOT/control-audit $QD_ROOT/control state= " "$T/syncs"
mkdir -p "$T/user"; printf '#!/usr/bin/env bash\necho 1000\n' > "$T/user/id"; chmod +x "$T/user/id"
"$kill_cmd" 1 >/dev/null 2>&1; read -ra named <<< "$(shown)"
out=$(PATH="$T/user:$PATH" "$kill_cmd" clear "${named[@]}" 2>&1); rc=$?
check "a clear is for root only" test "$rc" = 2 -a "$(state)" = 1 -a "$out" = "qd-kill: run with sudo"
clear_shown >/dev/null 2>&1

# ---- one lock for all: core's .lock is never replaced, and a lock that is no longer the one at its path is no lock
cat > "$T/bin/install" <<SH
#!/usr/bin/env bash
# core makes the lock, and takes it, right before this one would
[[ "\$*" != */control/.lock* ]] || { : > "$QD_ROOT/control/.lock"; touch "$T/replaced"; }
exec /usr/bin/install "\$@"
SH
chmod +x "$T/bin/install"
rm -f "$QD_ROOT/control/.lock"
umask 077; "$kill_cmd" 1 >/dev/null 2>&1; rc=$?; umask 022
check "with no lock file yet the kill is written, and the lock can be read by core's user" test "$rc" = 0 -a "$(state)" = 1 -a -n "$(find "$QD_ROOT/control/.lock" -perm 0664)"
check "a lock that core made at the same moment is not replaced" test ! -e "$T/replaced"
rm -f "$T/bin/install"
export T
# shellcheck disable=SC2317,SC2329  # called through LATE
new_lock() {   # another file takes the lock's name, at the first call for it only (once) or at each
  echo x >> "$T/flocks"
  [[ "${1:-}" != once || $(wc -l < "$T/flocks") -eq 1 ]] || return 0
  : > "$QD_ROOT/control/.lock.new"; /bin/mv -f "$QD_ROOT/control/.lock.new" "$QD_ROOT/control/.lock"
}
export -f new_lock
for act in 3 clear; do
  read -ra named <<< "$(shown)"; [[ "$act" == clear ]] || named=()
  : > "$T/flocks"
  LATE='new_lock once' \
    "$kill_cmd" "$act" ${named[@]+"${named[@]}"} >/dev/null 2>&1; rc=$?
  check "$act: a lock that was replaced meanwhile is let go, and the one that is there now is taken" test "$rc" = 0 -a "$(wc -l < "$T/flocks" | tr -d ' ')" = 2
done
"$kill_cmd" 1 >/dev/null 2>&1
out=$(LATE=new_lock "$kill_cmd" 3 2>&1); rc=$?
check "a lock that is replaced every time: the kill is not said to be written" test "$rc" != 0 -a "$(state)" = 1 -a -n "$(grep "KILL STATE 3 WAS NOT WRITTEN" <<< "$out")"
clear_shown >/dev/null 2>&1

# ---- "written" is said only of a kill that is read back
mkdir "$QD_ROOT/control/ROOT"; : > "$STUB_PAGES"
out=$("$kill_cmd" 3 2>&1); rc=$?
check "ROOT is a folder: not written, loud and paged, and nothing is put into it" \
  test "$rc" != 0 -a -n "$(grep "KILL STATE 3 WAS NOT WRITTEN" <<< "$out")" -a -z "$(grep "written;" <<< "$out")" -a -z "$(ls -A "$QD_ROOT/control/ROOT")" -a -n "$(grep "NOT set on the host" "$STUB_PAGES")"
rm -rf "$QD_ROOT/control/ROOT"
mkdir -p "$T/lost"; printf '#!/usr/bin/env bash\nexit 0\n' > "$T/lost/mv"; chmod +x "$T/lost/mv"
out=$(PATH="$T/lost:$PATH" "$kill_cmd" 3 2>&1); rc=$?
check "a kill that is not there when read back is not said to be written" test "$rc" != 0 -a -n "$(grep "KILL STATE 3 WAS NOT WRITTEN" <<< "$out")" -a -z "$(grep "written;" <<< "$out")"

# ---- a kill said to be written is on the disk, the rename too
: > "$T/syncs"; "$kill_cmd" 2 > "$T/out" 2>&1; rc=$?
check "the control folder is synced after the rename and before the kill is said to be written" \
  test "$rc" = 0 -a -n "$(grep -E "^sync $QD_ROOT/control state=2 said=0$" "$T/syncs")"
check "the record is synced before the rename" grep -Eq "^sync $QD_ROOT/control-audit/\.ROOT\.[A-Za-z0-9]+ state= " "$T/syncs"
for what in "*/control" "*/.ROOT.*"; do   # the folder after the rename; the record before it
  clear_shown >/dev/null 2>&1
  out=$(SYNC_FAILS="$what" "$kill_cmd" 3 2>&1); rc=$?
  check "a sync of $what that fails: the kill is in force, it is said that it may not last, and it is an error" \
    test "$rc" = 1 -a "$(state)" = 3 -a -n "$(grep "a power cut may lose it" <<< "$out")" -a -z "$(grep "written;" <<< "$out")"
done
clear_shown >/dev/null 2>&1

# ---- a kill that cannot be written is never a silent end
for fault in DISK_FULL MV_FAILS; do
  : > "$STUB_PAGES"; rm -f "$T/fd8"
  out=$(env "$fault=1" "$kill_cmd" 3 2>&1); rc=$?
  check "$fault: an error, and loud, with what is in force" test "$rc" != 0 -a -n "$(grep "KILL STATE 3 WAS NOT WRITTEN" <<< "$out")" -a -n "$(grep "in force in ROOT now: kill state 0" <<< "$out")"
  check "$fault: paged, with the lock given back first" test -n "$(grep "root kill state 3 NOT set on the host" "$STUB_PAGES")" -a ! -e "$T/fd8"
  check "$fault: nothing is left behind" test ! -e "$QD_ROOT/control/ROOT" -a -z "$(find "$QD_ROOT/control-audit" -name ".ROOT*")"
done
"$kill_cmd" 1 >/dev/null 2>&1; before=$(cat "$QD_ROOT/control/ROOT")
mkdir -p "$T/cut"; jq_real=$(command -v jq)
# shellcheck disable=SC2016  # for the double, not for here
printf '#!/usr/bin/env bash\nif [[ "$1" == -cn ]]; then "%s" "$@" | head -c 40; else exec "%s" "$@"; fi\n' "$jq_real" "$jq_real" > "$T/cut/jq"; chmod +x "$T/cut/jq"
out=$(PATH="$T/cut:$PATH" "$kill_cmd" 3 2>&1); rc=$?
check "a record that was cut short never takes the place of the kill in force" test "$rc" != 0 -a "$(cat "$QD_ROOT/control/ROOT")" = "$before" -a -n "$(grep "KILL STATE 3 WAS NOT WRITTEN" <<< "$out")"
clear_shown >/dev/null 2>&1; "$kill_cmd" 1 >/dev/null 2>&1
out=$(DISK_FULL=1 "$kill_cmd" 3 2>&1)
check "a full disk over a kill 1: that one stays and is named" test "$(state)" = 1 -a -n "$(grep "in force in ROOT now: kill state 1" <<< "$out")"
rm -rf "$T"
exit "$fails"
