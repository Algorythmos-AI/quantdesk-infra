#!/usr/bin/env bash
# qd-deploy, qd-rollback and the gate of qd-install-units against test doubles of docker, date, id, flock, timeout and
# curl (tests/stubs; curl also plays the registry that says which digest an app's `:main` tag names). Each case runs
# in a fresh temp QD_ROOT. Prints one line per case; exits non-zero if any case fails.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
BIN="$HERE/../bin"
fails=0
A="sha256:$(printf 'a%.0s' {1..64})"
B="sha256:$(printf 'b%.0s' {1..64})"
C="sha256:$(printf 'c%.0s' {1..64})"
REG=ghcr.io/algorythmos-ai

setup() {
  T=$(mktemp -d)
  export QD_TEST_PATHS=1 QD_ROOT="$T/srv" QD_RUN="$T/run" QD_PAGING="$T/paging" STUB_LOG="$T/docker.log" STUB_STATE="$T" \
         STUB_PAGES="$T/pages" STUB_GHCR="$T/ghcr" PATH="$HERE/stubs:$PATH" STUB_NOW="6 1000" QD_HEALTH_WAIT_S=1 QD_JOB_WAIT_S=0
  unset STUB_BAD_REFS STUB_PULL_FAIL STUB_DATE_FAIL STUB_LOCKED STUB_RUNNING_JOB STUB_PS_FAIL STUB_GHCR_FAIL STUB_TZ \
        STUB_TIMEOUT_EXPIRE STUB_CACHED STUB_IMAGE_DIGESTS STUB_HEADS STUB_DUMP_FAIL STUB_DUMP_EMPTY STUB_STEPDOWN_RC \
        STUB_ARM_ON_READ STUB_STOP_FAIL STUB_JOB_ON_READ STUB_HUP_ON_STEPDOWN STUB_ARM_ON_PULL STUB_NOW_ON_PULL STUB_JOB_ON_PULL STUB_PULL_TIMEOUT STUB_DOCKER_INACTIVE STUB_ACTIVE_UNITS STUB_COMPOSE_PULL_FAIL STUB_HUP_ON_UP STUB_JOB_ON_UP \
        STUB_GROUP_SIG_ON_UP STUB_GROUP_SIG_ON_DUMP STUB_CONFIG_FAIL STUB_CONFIG_OK_FIRST STUB_CONFIG_SLOW
  mkdir -p "$QD_ROOT/execution" "$QD_ROOT/infra/compose" "$QD_RUN/secrets/host" "$STUB_GHCR"
  printf 'QD_TELEGRAM_BOT_TOKEN=4242:fake-token-for-tests-only_x\nQD_TELEGRAM_CHAT_ID=-1007\n' > "$QD_PAGING"
  printf 'ghcr-reader\n' > "$T/ghcr-user"                                   # next to the paging file
  printf 'fake-ghcr-read-token-for-tests\n' > "$QD_RUN/secrets/host/ghcr_read_token"
  : > "$STUB_PAGES"; : > "$STUB_PAGES.argv"
}
# main_is <app> <digest>: the registry double's `:main` tag of the app names this digest (a release of it).
main_is() {
  local repo="algorythmos-ai/quantdesk-$1"
  mkdir -p "$STUB_GHCR/tags/$repo" "$STUB_GHCR/manifests"
  printf '%s\n' "$2" > "$STUB_GHCR/tags/$repo/main"
  printf '{"manifests":[]}\n' > "$STUB_GHCR/manifests/$2"
}
# dep <app> <digest> [options]: release the digest on main, then deploy it (what the owner does after a release).
# shellcheck disable=SC2317,SC2329  # called through run
dep() { main_is "$1" "$2"; "$BIN/qd-deploy" "$@"; }
recorded() { local n; n=$(grep -c "\"action\":\"$1\"" "$QD_ROOT/deploy/deploys.jsonl" 2>/dev/null); echo "${n:-0}"; }
run() { "$@" >"$T/out" 2>&1; echo $?; }
# ingroup <cmd...>: run it in a process group of its own, as a terminal does, so a signal sent to that group (Ctrl-C)
# cannot reach this script.
# shellcheck disable=SC2317,SC2329  # called through run
ingroup() { perl -e 'setpgrp(0, 0); exec @ARGV or die "exec: $!"' "$@"; }
check() {   # name condition...
  local name="$1"; shift
  if "$@"; then echo "ok   $name"; else echo "FAIL $name"; sed 's/^/     | /' "$T/out"; fails=$((fails+1)); fi
}
rel() { sed -n 's/^QD_IMAGE_[A-Z_]*=//p' "$QD_ROOT/releases/$1.env" 2>/dev/null; }
prev() { sed -n 's/^QD_IMAGE_[A-Z_]*=//p' "$QD_ROOT/releases/$1.env.previous" 2>/dev/null; }
last_result() { tail -1 "$QD_ROOT/deploy/deploys.jsonl" | jq -r .result; }

setup; rc=$(run "$BIN/qd-deploy" execution sha256:abc)
check "a malformed digest is refused (exit 2)" test "$rc" = 2
rc=$(run "$BIN/qd-deploy" execution "$(printf %s "$A" | tr a-f A-F)")
check "an upper-case digest is refused" test "$rc" = 2
rc=$(run "$BIN/qd-deploy" broker "$A")
check "an unknown app is refused" test "$rc" = 2
rc=$(run "$BIN/qd-deploy" "execution;id" "$A")
check "an app name with shell characters is refused" test "$rc" = 2

setup; touch "$QD_ROOT/execution/armed"; rc=$(run dep api "$A")
check "armed marker: even api is refused" test "$rc" = 2
check "armed marker: nothing pulled" test ! -s "$STUB_LOG"

for app in execution market-data api; do
  setup; export STUB_NOW="3 1000"; rc=$(run dep "$app" "$A")
  check "inside the window (Wed 10:00 NY): $app is refused" test "$rc" = 2
  check "inside the window: $app pulled nothing and has no release" test ! -s "$STUB_LOG" -a ! -e "$QD_ROOT/releases/$app.env"
  check "inside the window: the refusal names the window and the override flag" grep -q "Mon-Fri 04:00-20:00 America/New_York.*--override-window" "$T/out"
done
setup; export STUB_NOW="3 1000"; rc=$(run dep console "$A")
check "inside the window: console is not gated (exit 0)" test "$rc" = 0
setup; export STUB_NOW="3 1000"; rc=$(run dep research "$A")
check "inside the window: research is not gated (exit 0)" test "$rc" = 0
for app in gap-hunter options-clone; do
  setup; export STUB_NOW="3 1000"; rc=$(run dep "$app" "$A")
  check "jobs-only $app, no job running, inside the window: pulled and pinned (exit 0)" test "$rc" = 0 -a "$(rel "$app")" = "$REG/quantdesk-$app@$A"
  check "jobs-only $app: nothing started by up" bash -c "! grep -q ' up ' '$STUB_LOG'"
  setup; export STUB_RUNNING_JOB="$app-session"; rc=$(run dep "$app" "$A")
  check "jobs-only $app: refused while its job runs" test "$rc" = 2 -a ! -e "$QD_ROOT/releases/$app.env"
  unset STUB_RUNNING_JOB
  setup; export STUB_PS_FAIL=1; rc=$(run dep "$app" "$A")
  check "jobs-only $app: refused when running jobs cannot be listed (fail closed)" test "$rc" = 2
  unset STUB_PS_FAIL
done
setup; export STUB_RUNNING_JOB="options-clone-session"; rc=$(run dep gap-hunter "$A")
check "another engine's running job does not block gap-hunter" test "$rc" = 0
unset STUB_RUNNING_JOB
setup; export STUB_NOW="1 0344"; rc=$(run dep execution "$A")
check "more than 15 minutes before the window opens (Mon 03:44): allowed" test "$rc" = 0
for hm in 0345 0359; do
  setup; export STUB_NOW="1 $hm"; rc=$(run dep execution "$A")
  check "the 15 minutes before the window opens (Mon $hm): refused, nothing pulled" test "$rc" = 2 -a ! -s "$STUB_LOG"
  check "the 15 minutes before the window opens (Mon $hm): the refusal says so" grep -q "or in the 15 minutes before it opens" "$T/out"
done
setup; export STUB_NOW="1 0350"; rc=$(run dep console "$A")
check "the 15 minutes before the window: console is not gated" test "$rc" = 0
setup; export STUB_NOW="6 0350"; rc=$(run dep execution "$A")
check "Saturday 03:50: no window follows, allowed" test "$rc" = 0
setup; export STUB_NOW="1 0350"; rc=$(run "$BIN/qd-deploy" base)
check "the 15 minutes before the window: base is refused" test "$rc" = 2 -a ! -s "$STUB_LOG"
setup; run dep execution "$A" >/dev/null; run dep execution "$B" >/dev/null; export STUB_NOW="1 0350"; rc=$(run "$BIN/qd-rollback" execution)
check "the 15 minutes before the window: a rollback is refused" test "$rc" = 2 -a "$(rel execution)" = "$REG/quantdesk-execution@$B"
setup; export STUB_NOW="1 0400"; rc=$(run dep execution "$A")
check "the window opens at 04:00 sharp (Mon 04:00 refused)" test "$rc" = 2
for hm in 0859 0900 1630 1959; do
  setup; export STUB_NOW="5 $hm"; rc=$(run dep market-data "$A")
  check "the whole recording day is inside the window (Fri $hm refused)" test "$rc" = 2
done
setup; export STUB_NOW="5 2000"; rc=$(run dep execution "$A")
check "the window closes at 20:00 (Fri 20:00 allowed)" test "$rc" = 0
setup; export STUB_NOW="7 1000"; rc=$(run dep api "$A")
check "Sunday 10:00: api is allowed" test "$rc" = 0
setup; export STUB_DATE_FAIL=1; rc=$(run dep execution "$A")
check "the New York time cannot be read: execution refused (fail closed)" test "$rc" = 2
setup; export STUB_NOW="garbage"; rc=$(run dep execution "$A")
check "an unreadable time answer: execution refused" test "$rc" = 2
setup; export STUB_LOCKED=1; rc=$(run dep execution "$A")
check "another deploy holds the lock: refused" test "$rc" = 2

setup; rc=$(run dep execution "$A")
check "first deploy (Saturday): exit 0" test "$rc" = 0
check "first deploy: release file names the digest" test "$(rel execution)" = "$REG/quantdesk-execution@$A"
check "first deploy: recorded ok" test "$(last_result)" = ok
check "first deploy: no page" test ! -s "$STUB_PAGES"
rc=$(run dep execution "$A")
check "same digest again: nothing to do (exit 0)" test "$rc" = 0
rc=$(run dep execution "$B")
check "second deploy: exit 0" test "$rc" = 0
check "second deploy: previous digest kept" test "$(prev execution)" = "$REG/quantdesk-execution@$A"

export STUB_BAD_REFS="$C"; rc=$(run dep execution "$C")
check "unhealthy digest: exit 1" test "$rc" = 1
check "unhealthy digest: release back on the good digest" test "$(rel execution)" = "$REG/quantdesk-execution@$B"
check "unhealthy digest: the good digest is running again" test "$(cat "$T/running")" = "$REG/quantdesk-execution@$B"
check "unhealthy digest: recorded rolled-back" test "$(last_result)" = rolled-back
check "unhealthy digest: the owner is paged" grep -q "rolled back" "$STUB_PAGES"
check "the page names no digest and no host" bash -c "! grep -E 'sha256|quantdesk-host' '$STUB_PAGES' | cut -d'|' -f1-2 | grep -q ."
check "curl's command lines were recorded" test -s "$STUB_PAGES.argv"
check "the bot token and chat id never reach a command line" \
  bash -c "! grep -qE 'fake-token|1007|api.telegram.org' '$STUB_PAGES.argv' && ! grep -q 'fake-token' '$STUB_LOG'"
check "the bot token and chat id go to curl on stdin" grep -q 'bot4242:fake-token-for-tests-only_x/sendMessage.*chat_id=-1007' "$STUB_PAGES"
unset STUB_BAD_REFS

rc=$(run "$BIN/qd-rollback" execution)
check "rollback: exit 0" test "$rc" = 0
check "rollback: runs the previous digest" test "$(rel execution)" = "$REG/quantdesk-execution@$A"
rc=$(run "$BIN/qd-rollback" execution)
check "rollback twice goes forward again" test "$(rel execution)" = "$REG/quantdesk-execution@$B"
export STUB_NOW="2 1100"; rc=$(run "$BIN/qd-rollback" execution)
check "rollback inside the window is refused" test "$rc" = 2
export STUB_NOW="6 1000"

setup; export STUB_BAD_REFS="$A"; rc=$(run dep execution "$A")
check "first deploy unhealthy: exit 1" test "$rc" = 1
check "first deploy unhealthy: no release file left" test ! -e "$QD_ROOT/releases/execution.env"
check "first deploy unhealthy: the service is stopped" grep -q "compose.* stop execution" "$STUB_LOG"
check "first deploy unhealthy: recorded" test "$(last_result)" = failed-no-previous

setup; export STUB_BAD_REFS="$A $B"; STUB_BAD_REFS="" run dep execution "$A" >/dev/null
rc=$(run dep execution "$B")
check "deploy and rollback both unhealthy: exit 1" test "$rc" = 1
check "deploy and rollback both unhealthy: stopped and paged at priority 5" grep -q "^QuantDesk URGENT: .*both failed" "$STUB_PAGES"

setup; export STUB_PULL_FAIL="$A"; rc=$(run dep execution "$A")
check "pull fails: exit 1 and no release file" test "$rc" = 1 -a ! -e "$QD_ROOT/releases/execution.env"

setup; rc=$(run "$BIN/qd-rollback" execution)
check "rollback with no previous release: refused" test "$rc" = 2

# ---- qd-rollback: the refusals of qd-deploy hold for it too (docs/runbooks/rollback-drill.md) ---------------------------
# two_releases <app>: A, then B, deployed; B runs and A is the previous release. The logs are emptied after.
two_releases() { run dep "$1" "$A" >/dev/null; run dep "$1" "$B" >/dev/null; : > "$STUB_LOG"; : > "$STUB_PAGES"; }
# shellcheck disable=SC2317,SC2329  # called through check
unchanged() { test "$(rel "$1")" = "$REG/quantdesk-$1@$B" -a "$(prev "$1")" = "$REG/quantdesk-$1@$A"; }
setup; two_releases execution; touch "$QD_ROOT/execution/armed"; rc=$(run "$BIN/qd-rollback" execution)
check "rollback while armed, outside the window: refused, nothing pulled, no page" \
  bash -c "test $rc = 2 && test ! -s '$STUB_LOG' -a ! -s '$STUB_PAGES'"
check "rollback while armed: the refusal names the armed marker" grep -q "trading is armed" "$T/out"
check "rollback while armed: both release files unchanged" unchanged execution
setup; two_releases execution; export STUB_LOCKED=1; rc=$(run "$BIN/qd-rollback" execution)
check "rollback while another deploy holds the lock: refused, nothing pulled" test "$rc" = 2 -a ! -s "$STUB_LOG"
check "rollback while locked: both release files unchanged" unchanged execution
unset STUB_LOCKED
setup; two_releases options-clone; export STUB_RUNNING_JOB="options-clone-session"; rc=$(run "$BIN/qd-rollback" options-clone)
check "rollback of a jobs-only app while its job runs: refused, nothing pulled" \
  bash -c "test $rc = 2 && ! grep -q pull '$STUB_LOG'"
check "rollback while a job runs: both release files unchanged" unchanged options-clone
unset STUB_RUNNING_JOB
setup; two_releases execution; export STUB_PULL_FAIL="$A"; rc=$(run "$BIN/qd-rollback" execution)
check "rollback whose pull fails: exit 2, recorded pull-failed, nothing started" \
  bash -c "test $rc = 2 -a '$(last_result)' = pull-failed && ! grep -q ' up ' '$STUB_LOG'"
check "rollback whose pull fails: both release files unchanged" unchanged execution
check "rollback whose pull fails: the refusal says no local copy was held" grep -q "no local copy" "$T/out"
unset STUB_PULL_FAIL
setup; two_releases execution; export STUB_PULL_FAIL="$A" STUB_CACHED="$A"; rc=$(run "$BIN/qd-rollback" execution)
check "rollback with the registry down but the previous image held locally: exit 0, nothing pulled" \
  bash -c "test $rc = 0 && ! grep -q ' pull ' '$STUB_LOG' && grep -q 'using the local copy' '$T/out'"
check "rollback from the local copy: runs the previous digest, recorded ok" \
  test "$(rel execution)" = "$REG/quantdesk-execution@$A" -a "$(last_result)" = ok
unset STUB_PULL_FAIL STUB_CACHED
setup; two_releases execution; export STUB_CACHED="$A" STUB_IMAGE_DIGESTS="$REG/quantdesk-execution@$C"
rc=$(run "$BIN/qd-rollback" execution)
check "a local image under another digest is not used: the previous digest is pulled" \
  bash -c "test $rc = 0 && grep -q 'pull --quiet $REG/quantdesk-execution@$A' '$STUB_LOG' && ! grep -q 'using the local copy' '$T/out'"
unset STUB_CACHED STUB_IMAGE_DIGESTS
setup; two_releases execution; export STUB_CACHED="$A"; touch "$QD_ROOT/execution/armed"; rc=$(run "$BIN/qd-rollback" execution)
check "a local copy does not open the armed gate: refused" test "$rc" = 2 -a "$(rel execution)" = "$REG/quantdesk-execution@$B"
unset STUB_CACHED
setup; two_releases execution; cp "$QD_ROOT/releases/execution.env" "$QD_ROOT/releases/execution.env.previous"
rc=$(run "$BIN/qd-rollback" execution)
check "rollback when the previous release is the running one: refused, nothing pulled" \
  bash -c "test $rc = 2 && test ! -s '$STUB_LOG' && grep -q 'already runs its previous release' '$T/out'"
setup; two_releases execution
printf 'QD_IMAGE_EXECUTION=%s/quantdesk-execution:main\n' "$REG" > "$QD_ROOT/releases/execution.env.previous"
rc=$(run "$BIN/qd-rollback" execution)
check "rollback to a previous release that names a tag, not a digest: refused, nothing pulled" \
  bash -c "test $rc = 2 && test ! -s '$STUB_LOG' && grep -q 'does not name a digest' '$T/out'"
check "rollback to a tag: the running release file is unchanged" test "$(rel execution)" = "$REG/quantdesk-execution@$B"
setup; two_releases console; export STUB_NOW="3 1000"; rc=$(run "$BIN/qd-rollback" console)
check "rollback of console inside the window: not gated (exit 0), no override recorded" \
  test "$rc" = 0 -a "$(rel console)" = "$REG/quantdesk-console@$A" -a "$(recorded window-override)" = 0
for app in market-data api; do
  setup; two_releases "$app"; export STUB_NOW="3 1000"; rc=$(run "$BIN/qd-rollback" "$app")
  check "rollback of $app inside the window: refused, nothing pulled" bash -c "test $rc = 2 && test ! -s '$STUB_LOG'"
  check "rollback of $app inside the window: both release files unchanged" unchanged "$app"
done

# ---- base ------------------------------------------------------------------------------------------------------------
setup; rc=$(run "$BIN/qd-deploy" base)
check "base, Saturday: exit 0 and recorded" test "$rc" = 0 -a "$(last_result)" = ok
setup; export STUB_NOW="2 0500"; rc=$(run "$BIN/qd-deploy" base)
check "base inside the window (Tue 05:00): refused, nothing started" test "$rc" = 2 -a ! -s "$STUB_LOG"
setup; export STUB_NOW="3 1000"; touch "$QD_ROOT/execution/armed"; rc=$(run "$BIN/qd-deploy" base --override-window HOST_REPAIR)
check "base while armed, inside the window: refused even with the override, nothing recorded or paged" \
  test "$rc" = 2 -a ! -s "$STUB_LOG" -a "$(recorded window-override)" = 0 -a ! -s "$STUB_PAGES"
setup; rc=$(run "$BIN/qd-deploy" base --allow-non-main)
check "base takes no --allow-non-main" test "$rc" = 2

# ---- the configuration is asked for before anything is stopped or changed (compose refuses a whole project over one line)
Q=owner/quiet-hours.env
untouched() { ! grep -qE 'compose .* (up|stop|run|rm|down|pull)( |$)|docker (pull|stop|rm) ' "$STUB_LOG"; }
quiet_line() { mkdir -p "$QD_ROOT/owner"; printf '%b' "$1" > "$QD_ROOT/$Q"; }
for app in execution market-data api console; do
  setup; run dep "$app" "$A" >/dev/null; run dep "$app" "$B" >/dev/null; : > "$STUB_LOG"
  export STUB_CONFIG_FAIL="failed to read $QD_ROOT/$Q: line 2: unterminated quoted value \"SECRET-TEXT"
  rc=$(run dep "$app" "$C")
  check "$app, a line compose cannot read: refused (2), nothing pulled, stopped or started" test "$rc" = 2 -a "$(untouched; echo $?)" = 0
  check "...it names the file and the undo, never the file's text" \
    bash -c "grep -q 'compose cannot read $QD_ROOT/$Q.*rm -r $QD_ROOT/$Q' '$T/out' && ! grep -q SECRET-TEXT '$T/out' '$STUB_PAGES'"
  check "...the release files are as they were" test "$(rel "$app")" = "$REG/quantdesk-$app@$B" -a "$(prev "$app")" = "$REG/quantdesk-$app@$A"
  rc=$(run "$BIN/qd-rollback" "$app")
  check "$app rollback, the same line: refused (2), nothing touched" test "$rc" = 2 -a "$(untouched; echo $?)" = 0 -a "$(rel "$app")" = "$REG/quantdesk-$app@$B"
  check "...no page: what runs is left alone" test ! -s "$STUB_PAGES"
done
setup; export STUB_CONFIG_FAIL="failed to read $QD_ROOT/$Q: is a directory"; rc=$(run "$BIN/qd-deploy" base)
check "base, a line compose cannot read: refused (2), nothing pulled or started" test "$rc" = 2 -a "$(untouched; echo $?)" = 0
setup; two_releases execution; export STUB_NOW="3 1000" STUB_CONFIG_FAIL="failed to read $QD_ROOT/$Q: x"
for cmd in "$BIN/qd-deploy base" "dep execution $C" "$BIN/qd-rollback execution"; do
  # shellcheck disable=SC2086
  rc=$(run $cmd --override-window BROKER_API_CHANGE)
  check "with the override, a line compose cannot read (${cmd##*/}): refused (2), no override recorded or paged" \
    test "$rc" = 2 -a "$(recorded window-override)" = 0 -a ! -s "$STUB_PAGES" -a "$(untouched; echo $?)" = 0
done
setup; export STUB_CONFIG_FAIL="failed to read $QD_ROOT/$Q: x" STUB_CONFIG_OK_FIRST=1; rc=$(run "$BIN/qd-deploy" base)
check "base, the line spoilt during the pull: refused (2), nothing started, recorded" \
  bash -c "test $rc = 2 && ! grep -q 'compose.* up' '$STUB_LOG' && test '$(last_result)' = refused-after-pull"
setup; run dep execution "$A" >/dev/null; export STUB_CONFIG_FAIL="failed to read $QD_ROOT/$Q: x" STUB_CONFIG_OK_FIRST=1; : > "$STUB_LOG"; rm -f "$T/config-asked"
rc=$(run dep execution "$B")
check "deploy, the line spoilt during the pull: refused (2), the service runs on, recorded" \
  bash -c "test $rc = 2 && ! grep -qE 'compose .*(up|stop)( |\$)' '$STUB_LOG' && test '$(last_result)' = refused-after-pull && test '$(rel execution)' = '$REG/quantdesk-execution@$A'"
setup; two_releases api; export STUB_HEADS="$A=0002:0002,0001 $B=0003:0003,0002,0001" STUB_CONFIG_FAIL="failed to read $QD_ROOT/$Q: x"
rc=$(run "$BIN/qd-rollback" api)
check "api rollback with a schema step-down: refused before the dump and the stop" \
  bash -c "test $rc = 2 && ! grep -q -e ' stop ' -e pg_dump -e downgrade '$STUB_LOG'"
setup; export STUB_CONFIG_FAIL="failed to read $QD_ROOT/owner/execution/account.env: line 1: x"; rc=$(run dep execution "$A")
check "another file compose cannot read: it is named, and the quiet hours are not blamed" \
  bash -c "test $rc = 2 && grep -q 'compose cannot read $QD_ROOT/owner/execution/account.env' '$T/out' && ! grep -q 'quiet' '$T/out'"
setup; run dep api "$A" >/dev/null; export STUB_CONFIG_FAIL="failed to read $QD_ROOT/releases/api.env: line 1: SECRET-TEXT"
for cmd in "dep console $A" "dep api $B" "$BIN/qd-deploy base"; do
  # shellcheck disable=SC2086
  rc=$(run $cmd)
  check "a damaged release file (${cmd##*/}): refused (2), and it says what the file holds and how to write it again" \
    bash -c "test $rc = 2 && grep -q 'compose cannot read $QD_ROOT/releases/api.env.*docker ps --no-trunc.*QD_IMAGE_API=.*tee $QD_ROOT/releases/api.env' '$T/out' && ! grep -q SECRET-TEXT '$T/out'"
done
# The image to write back, found with the command it prints: qd-up's line and --allow-non-main's do not count.
setup; run dep api "$A" >/dev/null; run dep api "$B" --allow-non-main >/dev/null
export STUB_HEADS="$A=0002:0002,0001 $B=0002:0002,0001"; run "$BIN/qd-rollback" api >/dev/null
jq -cn --arg r "$REG/quantdesk-api@$C" '{app:"api",action:"allow-non-main",result:"ok",to:$r}, {app:"api",action:"start",result:"ok",to:""}, {app:"console",action:"deploy",result:"ok",to:"other"}' >> "$QD_ROOT/deploy/deploys.jsonl"
export STUB_CONFIG_FAIL="failed to read $QD_ROOT/releases/api.env: line 1: x"; rc=$(run dep api "$C")
cure=$(sed -n "s/.*: sudo \(jq -r .* | tail -n 1\)\. .*/\1/p" "$T/out")
check "a damaged release file: the printed command finds the image of the last deploy or rollback that went well" \
  test "$rc" = 2 -a -n "$cure" -a "$(bash -c "$cure")" = "$REG/quantdesk-api@$A"
setup; export STUB_CONFIG_FAIL="some other words"; rc=$(run dep execution "$A")
check "no file named: refused, with the command that says why" bash -c "test $rc = 2 && grep -q 'docker compose -p qd-execution .*config -q' '$T/out'"
setup; export STUB_CONFIG_SLOW=1; rc=$(run dep execution "$A")
check "no answer in time: it goes on as before (0), and says so" bash -c "test $rc = 0 && grep -q 'did not say in time' '$T/out'"
setup; rc=$(run dep execution "$A")
check "no quiet file, no owner folder, no auto-arm folder: deployed (0)" test "$rc" = 0 -a ! -e "$QD_ROOT/owner" -a ! -e "$QD_ROOT/auto-arm"
for line in 'QD_QUIET_HOURS=\"22:00-07:00 Europe/London\"\n' 'QD_QUIET_HOURS=22:00-07:00 Europe/London # night\n' \
    'export QD_QUIET_HOURS=22:00-07:00 Europe/London\n' 'QD_QUIET_HOURS=22:00-07:00 Europe/London \n' \
    'QD_QUIET_HOURS=22:00-07:00 Europe/London\r\n' 'QD_QUIET_HOURS=22:00-07:00 Europe/London\nQD_QUIET_HOURS=22:00-07:00 Europe/London\n'; do
  setup; run dep execution "$A" >/dev/null; : > "$STUB_LOG"; quiet_line "$line"; rc=$(run dep execution "$B")
  check "a line compose cleans and the host cannot use ($line): refused (2), untouched" test "$rc" = 2 -a "$(untouched; echo $?)" = 0
  check "...and it says so" grep -q "the host cannot use the line in $QD_ROOT/$Q" "$T/out"
  rc=$(run dep console "$A")
  check "...the console, which is not handed the file, is deployed (0)" test "$rc" = 0
  setup; two_releases execution; quiet_line "$line"; rc=$(run "$BIN/qd-rollback" execution)
  check "...a rollback is the way back, so it goes on (0) and says it once" \
    test "$rc" = 0 -a "$(rel execution)" = "$REG/quantdesk-execution@$A" -a "$(grep -c "the host cannot use the line in $QD_ROOT/$Q" "$T/out")" = 1
done
setup; quiet_line 'QD_QUIET_HOURS=22:00-07:00 Europe/London\n'; rc=$(run dep execution "$A"); rc2=$(run dep api "$A"); rc3=$(run dep market-data "$A")
check "a good line: execution, api and market-data are deployed (0)" test "$rc$rc2$rc3" = 000
rc=$(run "$BIN/qd-deploy" base)
check "a good line: base too (0)" test "$rc" = 0
setup; quiet_line 'x\n'; rc=$(run "$BIN/qd-deploy" base)
check "a line only the host cannot use does not hold back base, which is not handed it (0)" test "$rc" = 0
unset STUB_CONFIG_FAIL STUB_CONFIG_OK_FIRST STUB_CONFIG_SLOW

# ---- the scopes file before an api rollback: said, never refused
scopes() { mkdir -p "$QD_ROOT/api/config"; printf '%s\n' "$1" > "$QD_ROOT/api/config/scopes.json"; }
same() { export STUB_HEADS="$A=0002:0002,0001 $B=0002:0002,0001"; }     # both images on one schema
says() { grep -c "$1" "$T/out"; }
for w in auto_arm arm_taken auto_suspended; do
  setup; two_releases api; same; scopes "{\"keys\":{\"x\":{\"ingest\":[\"$w\"]}}}"; rc=$(run "$BIN/qd-rollback" api)
  check "api rollback with $w in the scopes: one warning that names the runbook, before the switch, and it goes on (0)" \
    test "$rc" = 0 -a "$(says 'warning: .*scopes.json.*503.*rollback-drill.md')" = 1 -a "$(rel api)" = "$REG/quantdesk-api@$A" \
      -a "$(grep -n 'warning: ' "$T/out" | cut -d: -f1)" -lt "$(grep -n 'rolling api back' "$T/out" | head -1 | cut -d: -f1)"
done
setup; two_releases api; same; scopes '{"keys":{"x":{"ingest":["alerts"],"read":["control"]}}}'; rc=$(run "$BIN/qd-rollback" api)
check "api rollback without those words: no warning" test "$rc" = 0 -a "$(says 'warning: ')" = 0
setup; two_releases api; same; rc=$(run "$BIN/qd-rollback" api)
check "api rollback, no scopes file to read: it says so and goes on (0)" test "$rc" = 0 -a "$(says 'warning: cannot read .*scopes.json')" = 1
setup; two_releases api; same; mkdir -p "$QD_ROOT/api/config/scopes.json"; rc=$(run "$BIN/qd-rollback" api)
check "api rollback, a folder of that name: it says so and goes on (0)" test "$rc" = 0 -a "$(says 'warning: cannot read .*scopes.json')" = 1
setup; two_releases execution; scopes '{"keys":{"x":{"ingest":["arm_taken"]}}}'; rc=$(run "$BIN/qd-rollback" execution)
check "a rollback of another app says nothing about the scopes" test "$rc" = 0 -a "$(says 'warning: ')" = 0
unset STUB_HEADS

# ---- the override: logged, recorded, paged; the window only ------------------------------------------------------------
setup; export STUB_NOW="3 1000"; rc=$(run dep execution "$A" --override-window BROKER_API_CHANGE)
check "override inside the window: execution is deployed (exit 0)" test "$rc" = 0 -a "$(rel execution)" = "$REG/quantdesk-execution@$A"
check "override: the log line says so" grep -q "OVERRIDE: execution is changed inside the deploy window.*reason BROKER_API_CHANGE" "$T/out"
check "override: one window-override record with the reason, before the deploy record" \
  bash -c "head -1 '$QD_ROOT/deploy/deploys.jsonl' | jq -e '.action == \"window-override\" and .result == \"BROKER_API_CHANGE\" and .app == \"execution\"' >/dev/null"
check "override: the deploy itself is recorded ok" test "$(last_result)" = ok
check "override: the owner is paged once" bash -c "grep -c '^QuantDesk ALERT: deploy window overridden' '$STUB_PAGES' | grep -qx 1"
check "override: the page names the helper and the app, not the reason" \
  bash -c "grep 'deploy window overridden' '$STUB_PAGES' | cut -d'|' -f1-2 | grep -q 'qd-deploy for execution' && ! cut -d'|' -f1-2 '$STUB_PAGES' | grep -q BROKER_API_CHANGE"
setup; rc=$(run dep execution "$A" --override-window BROKER_API_CHANGE)
check "override outside the window: nothing to override, no record, no page" test "$rc" = 0 -a "$(recorded window-override)" = 0 -a ! -s "$STUB_PAGES"
setup; export STUB_NOW="3 1000"; touch "$QD_ROOT/execution/armed"; rc=$(run dep execution "$A" --override-window BROKER_API_CHANGE)
check "override while armed: still refused, nothing pulled, no page" test "$rc" = 2 -a ! -s "$STUB_LOG" -a ! -s "$STUB_PAGES"
setup; export STUB_NOW="3 1000" STUB_LOCKED=1; rc=$(run dep execution "$A" --override-window BROKER_API_CHANGE)
check "override while another deploy holds the lock: still refused" test "$rc" = 2 -a ! -s "$STUB_PAGES"
unset STUB_LOCKED
setup; export STUB_NOW="3 1000" STUB_RUNNING_JOB="options-clone-session"; rc=$(run dep options-clone "$A" --override-window BROKER_API_CHANGE)
check "the override flag does not lift the running-job rule of an engine" test "$rc" = 2 -a ! -e "$QD_ROOT/releases/options-clone.env" -a "$(recorded window-override)" = 0
unset STUB_RUNNING_JOB
# Nothing is recorded or paged for an override when the command is refused for another reason, or cannot be recorded.
setup; export STUB_NOW="3 1000"; main_is execution "$A"; rc=$(run "$BIN/qd-deploy" execution "$B" --override-window BROKER_API_CHANGE)
check "override with a digest that is not main's: refused, no override record, no page" test "$rc" = 2 -a "$(recorded window-override)" = 0 -a ! -s "$STUB_PAGES"
setup; export STUB_NOW="3 1000"; run dep execution "$A" --override-window BROKER_API_CHANGE >/dev/null; : > "$STUB_PAGES"
rc=$(run "$BIN/qd-deploy" execution "$A" --override-window BROKER_API_CHANGE)
check "override for the digest already running: nothing to do, no second record, no page" test "$rc" = 0 -a "$(recorded window-override)" = 1 -a ! -s "$STUB_PAGES"
setup; export STUB_NOW="3 1000"; : > "$QD_ROOT/deploy"; rc=$(run dep execution "$A" --override-window BROKER_API_CHANGE)
check "override that cannot be written to the deploy record: refused (exit 2)" test "$rc" = 2
check "override not recorded: nothing pulled, no release, no page" test ! -s "$STUB_LOG" -a ! -e "$QD_ROOT/releases/execution.env" -a ! -s "$STUB_PAGES"
check "override not recorded: the refusal says so" grep -q "could not be written to the deploy record" "$T/out"
setup; : > "$QD_ROOT/deploy"; rc=$(run dep execution "$A" --allow-non-main)
check "--allow-non-main that cannot be recorded: refused (exit 2), nothing pulled" test "$rc" = 2 -a ! -s "$STUB_LOG"
setup; export STUB_NOW="3 1000"; rc=$(run "$BIN/qd-rollback" execution --override-window BAD_RELEASE)
check "rollback with the override but no previous release: refused, nothing recorded or paged" test "$rc" = 2 -a "$(recorded window-override)" = 0 -a ! -s "$STUB_PAGES"
setup; run dep execution "$A" >/dev/null; run dep execution "$B" >/dev/null
export STUB_NOW="3 1000"; touch "$QD_ROOT/execution/armed"; : > "$STUB_PAGES"; rc=$(run "$BIN/qd-rollback" execution --override-window BAD_RELEASE)
check "rollback with the override while armed: refused, nothing recorded or paged" test "$rc" = 2 -a "$(recorded window-override)" = 0 -a ! -s "$STUB_PAGES"
setup; export STUB_NOW="6 1000" STUB_TZ=UTC; rc=$(run dep execution "$A")
check "a clock that does not answer in New York time: refused (fail closed)" test "$rc" = 2 -a ! -s "$STUB_LOG"
unset STUB_TZ
for bad in "" "because" "x" "BROKER API" 'A;id' "AB"; do
  setup; export STUB_NOW="3 1000"; rc=$(run dep execution "$A" --override-window "$bad")
  check "override with the reason '$bad': refused as misuse" test "$rc" = 2 -a ! -s "$STUB_LOG" -a ! -s "$STUB_PAGES"
done
setup; export STUB_NOW="3 1000"; rc=$(run dep execution "$A" --override-window)
check "override with no reason at all: refused" test "$rc" = 2
setup; rc=$(run dep execution "$A" --force)
check "an unknown option is refused" test "$rc" = 2 -a ! -s "$STUB_LOG"
setup; export STUB_NOW="3 1000"; rc=$(run "$BIN/qd-deploy" base --override-window HOST_REPAIR)
check "base with the override inside the window: exit 0, recorded and paged" \
  test "$rc" = 0 -a "$(recorded window-override)" = 1 -a "$(grep -c 'deploy window overridden' "$STUB_PAGES")" = 1

setup; run dep execution "$A" >/dev/null; run dep execution "$B" >/dev/null; export STUB_NOW="2 1100"
rc=$(run "$BIN/qd-rollback" execution --override-window BAD_RELEASE)
check "rollback with the override inside the window: exit 0 on the previous digest" test "$rc" = 0 -a "$(rel execution)" = "$REG/quantdesk-execution@$A"
check "rollback with the override: recorded and paged" test "$(recorded window-override)" = 1 -a "$(grep -c 'qd-rollback for execution' "$STUB_PAGES")" = 1
rc=$(run "$BIN/qd-rollback" execution --override-window bad)
check "rollback with a malformed reason: refused" test "$rc" = 2
rc=$(run "$BIN/qd-rollback" execution extra)
check "rollback with a stray argument: refused" test "$rc" = 2

# ---- the digest must be the one the app's :main tag names --------------------------------------------------------------
setup; main_is execution "$A"; rc=$(run "$BIN/qd-deploy" execution "$B")
check "a digest that is not main's: refused (exit 2)" test "$rc" = 2
check "not main's: nothing pulled, no release, no record" test ! -s "$STUB_LOG" -a ! -e "$QD_ROOT/releases/execution.env" -a ! -e "$QD_ROOT/deploy/deploys.jsonl"
check "not main's: the refusal names main's digest and the flag" grep -q "$A.*--allow-non-main" "$T/out"
rc=$(run "$BIN/qd-deploy" execution "$A")
check "main's own digest: deployed" test "$rc" = 0 -a "$(rel execution)" = "$REG/quantdesk-execution@$A"
rc=$(run "$BIN/qd-deploy" execution "$B" --allow-non-main)
check "--allow-non-main: another digest is deployed" test "$rc" = 0 -a "$(rel execution)" = "$REG/quantdesk-execution@$B"
check "--allow-non-main: recorded before the deploy record" \
  bash -c "tail -2 '$QD_ROOT/deploy/deploys.jsonl' | head -1 | jq -e '.action == \"allow-non-main\" and (.to | endswith(\"$B\"))' >/dev/null"
check "--allow-non-main: said in the log" grep -q -- "--allow-non-main: $B is not compared" "$T/out"
check "--allow-non-main on a gated app: paged once, without the digest" \
  bash -c "test \"\$(grep -c 'deploy of a build that is not the release' '$STUB_PAGES')\" = 1 && grep 'not the release' '$STUB_PAGES' | cut -d'|' -f1-2 | grep -q 'qd-deploy for execution with --allow-non-main' && ! cut -d'|' -f1-2 '$STUB_PAGES' | grep -q '${B#sha256:}'"
setup; rc=$(run "$BIN/qd-deploy" console "$B" --allow-non-main)
check "--allow-non-main on an app outside the window's rule: recorded, not paged" test "$rc" = 0 -a "$(recorded allow-non-main)" = 1 -a ! -s "$STUB_PAGES"
setup; main_is execution "$A"; export STUB_BAD_REFS="nothing" STUB_PULL_FAIL="$B"; rc=$(run "$BIN/qd-deploy" execution "$B" --allow-non-main)
check "--allow-non-main whose pull fails: still recorded and paged (the attempt is what is reported)" test "$rc" = 1 -a "$(recorded allow-non-main)" = 1 -a "$(grep -c 'not the release' "$STUB_PAGES")" = 1
unset STUB_PULL_FAIL STUB_BAD_REFS

setup; rc=$(run "$BIN/qd-deploy" execution "$A")
check "the app has no :main image (no release yet): refused" test "$rc" = 2 -a ! -s "$STUB_LOG"
check "no :main image: the refusal says so" grep -q "no :main image" "$T/out"
setup; main_is execution "$A"; export STUB_GHCR_FAIL=1; rc=$(run "$BIN/qd-deploy" execution "$A")
check "the registry does not answer: refused (fail closed), nothing pulled" test "$rc" = 2 -a ! -s "$STUB_LOG"
unset STUB_GHCR_FAIL
setup; main_is execution "$A"; rm -f "$QD_RUN/secrets/host/ghcr_read_token"; rc=$(run "$BIN/qd-deploy" execution "$A")
check "no registry read token: refused (fail closed)" test "$rc" = 2 -a ! -s "$STUB_LOG"
rc=$(run "$BIN/qd-deploy" execution "$A" --allow-non-main)
check "no registry read token, --allow-non-main: deployed without asking the registry" test "$rc" = 0 -a ! -s "$STUB_PAGES.ghcr"
setup; main_is execution "$A"; rm -f "$T/ghcr-user"; rc=$(run "$BIN/qd-deploy" execution "$A")
check "no registry user file: refused" test "$rc" = 2
setup; main_is api "$A"; main_is execution "$B"; rc=$(run "$BIN/qd-deploy" execution "$A")
check "another app's :main digest does not pass for execution" bash -c "test $rc = 2 && grep -q 'not the digest the :main tag of execution names ($B)' '$T/out'"
setup; run dep execution "$A" >/dev/null
check "the read token never reaches a command line" bash -c "! grep -q 'fake-ghcr-read-token' '$STUB_PAGES.argv' '$STUB_LOG'"
setup; run dep execution "$A" >/dev/null; : > "$STUB_PAGES.argv"; rc=$(run "$BIN/qd-deploy" execution "$A")
check "the digest already running: nothing to do, the registry is not asked" test "$rc" = 0 -a ! -s "$STUB_PAGES.argv"
setup; run dep execution "$A" >/dev/null; run dep execution "$B" >/dev/null; rc=$(run "$BIN/qd-rollback" execution)
check "rollback returns to a digest that is no longer main's without asking the registry" test "$rc" = 0 -a "$(rel execution)" = "$REG/quantdesk-execution@$A"

# ---- jobs-only apps: a start check on deploy ---------------------------------------------------------------------------
for app in options-clone gap-hunter research; do
  setup; rc=$(run dep "$app" "$A")
  check "jobs-only $app: deployed (exit 0)" test "$rc" = 0 -a "$(last_result)" = ok
  check "jobs-only $app: its job service was started once on the new image with --help" \
    bash -c "grep -c 'compose -p qd-$app .*--env-file .*/releases/$app.env run --rm --no-deps --name qd-startcheck-$app job --help\$' '$STUB_LOG' | grep -qx 1"
  check "jobs-only $app: the start check runs under timeout (60 s, then KILL after 10)" grep -qx "timeout -k 10 60" "$STUB_LOG"
  check "jobs-only $app: its container is not named as a job (the running-job rule never sees it)" bash -c "! grep -q 'name qd-$app-' '$STUB_LOG'"
  check "jobs-only $app: nothing started by up" bash -c "! grep -q ' up ' '$STUB_LOG'"
done
setup; export STUB_BAD_REFS="$A"; rc=$(run dep options-clone "$A")
check "first deploy fails its start check: exit 1, no release file left" test "$rc" = 1 -a ! -e "$QD_ROOT/releases/options-clone.env"
check "first deploy fails its start check: recorded and paged as a start check" \
  bash -c "test '$(last_result)' = failed-no-previous && grep -q 'first deploy of options-clone failed | The options-clone image failed its start check' '$STUB_PAGES'"
unset STUB_BAD_REFS
setup; run dep options-clone "$A" >/dev/null; export STUB_BAD_REFS="$B"; rc=$(run dep options-clone "$B")
check "a later deploy fails its start check: exit 1, back on the previous digest" test "$rc" = 1 -a "$(rel options-clone)" = "$REG/quantdesk-options-clone@$A"
check "a later deploy fails its start check: recorded rolled-back and paged" \
  bash -c "test '$(last_result)' = rolled-back && grep -q 'deploy of options-clone rolled back | The new options-clone image failed its start check' '$STUB_PAGES'"
check "a later deploy fails its start check: the previous image passed it again" \
  bash -c "grep -c 'name qd-startcheck-options-clone job --help' '$STUB_LOG' | grep -qx 3"
unset STUB_BAD_REFS
setup; export STUB_TIMEOUT_EXPIRE=1; rc=$(run dep options-clone "$A")
check "the start check runs out of time: exit 1, no release, the container removed" \
  bash -c "test $rc = 1 -a ! -e '$QD_ROOT/releases/options-clone.env' && test \"\$(grep -c 'docker rm -f qd-startcheck-options-clone' '$STUB_LOG')\" = 2"
check "the start check runs out of time: the page says what a jobs-only app is left with" \
  bash -c "grep -q 'options-clone has no release, so its jobs refuse to start' '$STUB_PAGES' && ! grep -q 'is stopped' '$STUB_PAGES'"
unset STUB_TIMEOUT_EXPIRE
setup; run dep options-clone "$A" >/dev/null; export STUB_BAD_REFS="$A $B"; rc=$(run dep options-clone "$B")
check "neither image passes the start check: recorded, paged URGENT without 'is stopped'" \
  bash -c "test $rc = 1 -a '$(last_result)' = rollback-failed && grep -q 'passed its start check, and its release file names the previous image again' '$STUB_PAGES' && ! grep -q 'is stopped' '$STUB_PAGES'"
unset STUB_BAD_REFS
setup; run dep options-clone "$A" >/dev/null; run dep options-clone "$B" >/dev/null; export STUB_BAD_REFS="$A"; rc=$(run "$BIN/qd-rollback" options-clone)
check "rollback of a jobs-only app runs the start check and names it when it fails" \
  bash -c "test $rc = 1 -a '$(last_result)' = failed-restored && grep -q 'The previous options-clone image failed its start check' '$STUB_PAGES'"
check "rollback of a jobs-only app that failed: back on the image from before" test "$(rel options-clone)" = "$REG/quantdesk-options-clone@$B"
unset STUB_BAD_REFS
setup; run dep execution "$A" >/dev/null
check "a service app gets no start check" bash -c "! grep -q startcheck '$STUB_LOG'"

# ---- qd-install-units: the same window, the same override ---------------------------------------------------------------
# Only the refusals are run here: past them the helper writes to /etc and /usr/local/sbin. `install` is doubled as
# well, so a gate that wrongly let a case through could still change nothing on this machine.
units() {
  mkdir -p "$T/noinstall"; printf '#!/bin/sh\nexit 1\n' > "$T/noinstall/install"; chmod +x "$T/noinstall/install"
  PATH="$T/noinstall:$PATH" "$BIN/qd-install-units" "$@" >"$T/out" 2>&1; echo $?
}
setup; export QD_INFRA="$HERE/.."
for now in "3 1000" "1 0345" "1 0400" "5 1959" "2 1700"; do
  export STUB_NOW="$now"; rc=$(units)
  check "qd-install-units inside the window ($now): refused" test "$rc" = 2
  check "qd-install-units inside the window ($now): the refusal names the window" grep -q "units is not changed inside the deploy window (Mon-Fri 04:00-20:00" "$T/out"
done
export STUB_NOW="3 1000"; touch "$QD_ROOT/execution/armed"; rc=$(units --override-window HOST_REPAIR)
check "qd-install-units while armed, inside the window: refused even with the override" \
  bash -c "test $rc = 2 -a '$(recorded window-override)' = 0 && grep -q 'trading is armed' '$T/out'"
rm -f "$QD_ROOT/execution/armed"
# With the override the helper renders, then must record before its first change; here the record cannot be written
# (`install` is doubled to fail), so it stops there.
if /usr/bin/python3 -c 'import yaml' 2>/dev/null; then   # the helper renders with the system python
  rc=$(units --override-window HOST_REPAIR)
  check "qd-install-units with an override that cannot be recorded: refused, no page" \
    bash -c "test $rc = 2 && grep -q 'could not be written to the deploy record' '$T/out' && ! grep -q 'deploy window overridden' '$STUB_PAGES'"
else
  echo "SKIP qd-install-units with an override that cannot be recorded: /usr/bin/python3 has no yaml here"
fi
export STUB_NOW="6 1000"
rc=$(units --override-window nope)
check "qd-install-units with a malformed reason: refused" test "$rc" = 2
rc=$(units --anything)
check "qd-install-units with an unknown argument: refused" test "$rc" = 2
export STUB_DATE_FAIL=1; rc=$(units)
check "qd-install-units when the time cannot be read: refused (fail closed)" test "$rc" = 2
unset STUB_DATE_FAIL
# F55-1: Docker is restarted only with the deploy lock held and no job running.
units_d() {   # as units, with `install -d` working, so the run gets as far as the lock and the job check
  mkdir -p "$T/noinstall"
  # shellcheck disable=SC2016  # the double's own arguments
  printf '#!/bin/sh\n[ "$1" = -d ] && exec /usr/bin/install "$@"; exit 1\n' > "$T/noinstall/install"
  chmod +x "$T/noinstall/install"; PATH="$T/noinstall:$PATH" "$BIN/qd-install-units" >"$T/out" 2>&1; echo $?
}
rc=$(STUB_RUNNING_JOB=api-anchor units_d)
check "qd-install-units while a job runs: refused, docker not restarted" \
  bash -c "test $rc = 2 && grep -q 'a job is running' '$T/out' && ! grep -q 'restart docker' '$STUB_LOG'"
rc=$(STUB_LOCKED=1 units_d)
check "qd-install-units while a deploy holds the lock: refused, docker not restarted" \
  bash -c "test $rc = 2 && grep -q 'another deploy or rollback is running' '$T/out' && ! grep -q 'restart docker' '$STUB_LOG'"
rc=$(STUB_PS_FAIL=1 units_d)
check "qd-install-units when running jobs cannot be listed: refused (fail closed)" test "$rc" = 2
rc=$(STUB_ACTIVE_UNITS=qd-backup.service units_d)
check "qd-install-units while the backup runs: refused, docker not restarted" \
  bash -c "test $rc = 2 && grep -q 'backup or the restore test is running' '$T/out' && ! grep -q 'restart docker' '$STUB_LOG'"
rc=$(STUB_DOCKER_INACTIVE=1 STUB_PS_FAIL=1 units_d)
check "qd-install-units at first boot (docker not running): no job check" bash -c "! grep -q 'running jobs\|a job is running' '$T/out'"
unset QD_INFRA

# The gate the helper calls, with the override (run from the library: the helper would go on to install).
gate() { bash -c '. "$1/qd-lib.sh"; QD_PROG=qd-install-units; QD_OVERRIDE="$2"; qd_window_gate units' _ "$BIN" "$1" >"$T/out" 2>&1; echo $?; }
setup; export STUB_NOW="3 1000"; rc=$(gate "")
check "the units gate inside the window, no override: closed" test "$rc" = 1
rc=$(gate HOST_REPAIR)
check "the units gate inside the window, with the override: open, recorded, paged" \
  bash -c "test $rc = 0 && jq -e '.app == \"units\" and .action == \"window-override\" and .result == \"HOST_REPAIR\"' '$QD_ROOT/deploy/deploys.jsonl' >/dev/null && grep -q 'qd-install-units for units inside the deploy window' '$STUB_PAGES'"
setup; rc=$(gate "")
check "the units gate outside the window: open, nothing recorded" test "$rc" = 0 -a ! -e "$QD_ROOT/deploy/deploys.jsonl"

# ---- the paths are fixed: the caller's environment moves nothing without the tests' own flag ---------------------------
paths() { bash -c '. "$1/qd-lib.sh"; printf "%s\n" "$QD_ROOT" "$QD_INFRA" "$QD_RUN" "$QD_PAGING" "$QD_ARMED" "$QD_DEPLOY_LOG" "$QD_HEALTH_WAIT_S" "$QD_START_CHECK_S"' _ "$BIN" | paste -sd' ' -; }
setup
want="/srv/quantdesk /srv/quantdesk/infra /run/quantdesk /etc/quantdesk/paging /srv/quantdesk/execution/armed /srv/quantdesk/deploy 180 60"
got=$(unset QD_TEST_PATHS; QD_INFRA="$T/infra" QD_HEALTH_WAIT_S=1 QD_START_CHECK_S=1 paths)
check "without the tests' flag, QD_ROOT, QD_INFRA, QD_RUN, QD_PAGING and the waits from the environment are ignored" test "$got" = "$want"
got=$(QD_TEST_PATHS=yes paths)
check "any other value of the flag is not the flag" test "$got" = "$want"
got=$(paths)
check "with the flag (the tests), the paths follow the environment" test "$(printf '%s' "$got" | cut -d' ' -f1,3,4)" = "$QD_ROOT $QD_RUN $QD_PAGING"
check "no helper, unit or compose file sets the flag" bash -c "! grep -rIl QD_TEST_PATHS '$HERE/../bin' '$HERE/../secrets' '$HERE/../systemd' '$HERE/../compose' '$HERE/../gcp' 2>/dev/null | grep -v '/qd-lib.sh\$' | grep -q ."
check "the library reads the flag and never sets it" bash -c "! grep -qE '^[^#]*QD_TEST_PATHS=' '$BIN/qd-lib.sh'"
touch "$QD_ROOT/execution/armed"; : > "$STUB_PAGES"
rc=$( (unset QD_TEST_PATHS; "$BIN/qd-deploy" execution "$A" --allow-non-main >"$T/out" 2>&1; echo $?) )
check "a helper run without the flag does not act on the test tree (no pull, no page, no record there)" \
  test ! -s "$STUB_LOG" -a ! -s "$STUB_PAGES" -a ! -e "$QD_ROOT/releases/execution.env"

# ---- qd_page: Telegram (docs/runbooks/telegram-paging.md) -----------------------------------------------------------
page() { bash -c '. "$1/qd-lib.sh"; qd_page "$2" "$3" "$4"' _ "$BIN" "$@"; }

setup; rc=$(run page "t5" "b5" 5); page "t2" "b2" 2 2>/dev/null
check "qd_page: returns 0" test "$rc" = 0
check "qd_page: priority 5 is URGENT and not silent" grep -q "^QuantDesk URGENT: t5 | b5 | .* silent=false$" "$STUB_PAGES"
check "qd_page: priority 2 is INFO and silent" grep -q "^QuantDesk INFO: t2 | b2 | .* silent=true$" "$STUB_PAGES"

setup; printf 'QD_TELEGRAM_BOT_TOKEN=4242:fake-token-for-tests-only_x\n' > "$QD_PAGING"; rc=$(run page "t" "b" 4)
check "qd_page: no chat id, no send, exit 0" test "$rc" = 0 -a ! -s "$STUB_PAGES"
check "qd_page: says why it did not send" grep -q "no usable Telegram" "$T/out"

setup; printf 'QD_TELEGRAM_BOT_TOKEN=4242:x"\nQD_TELEGRAM_CHAT_ID=1\n' > "$QD_PAGING"; rc=$(run page "t" "b" 4)
check "qd_page: a malformed token is never sent" test "$rc" = 0 -a ! -s "$STUB_PAGES"

# ---- qd-rollback api: the schema step-down (A1) -----------------------------------------------------------------------
# B runs (newest migration 0003), A is the previous release (0002) unless a case says otherwise.
# shellcheck disable=SC2317,SC2329  # called through check
in_order() { local log="$1" n=0 line; shift; for p in "$@"; do line=$(grep -n -- "$p" "$log" | head -1 | cut -d: -f1); [[ -n "$line" && "$line" -gt "$n" ]] || return 1; n=$line; done; }
# shellcheck disable=SC2317,SC2329  # called through check
dumps() { find "$QD_ROOT/backups/pre-step-down" -name 'api-*.dump' -size +0 2>/dev/null | wc -l | tr -d ' '; }

setup; two_releases api; export STUB_HEADS="$A=0002:0002,0001 $B=0002:0002,0001"; rc=$(run "$BIN/qd-rollback" api)
check "api rollback, same migration in both images: exit 0, no dump and no step-down" \
  bash -c "test $rc = 0 && ! grep -q 'pg_dump' '$STUB_LOG' && ! grep -q ' downgrade ' '$STUB_LOG'"
check "api rollback, same migration: runs the previous digest" test "$(rel api)" = "$REG/quantdesk-api@$A"
unset STUB_HEADS

setup; two_releases api; export STUB_HEADS="$A=0002:0002,0001 $B=0003:0003,0002,0001"; rc=$(run "$BIN/qd-rollback" api)
check "api rollback across a migration: exit 0, runs the previous digest" test "$rc" = 0 -a "$(rel api)" = "$REG/quantdesk-api@$A"
check "api rollback across a migration: dump, stop, step-down to 0002, then the previous image up, in that order" \
  in_order "$STUB_LOG" "exec .* pg_dump" " stop api" "run --rm --no-deps --name qd-stepdown-api job downgrade 0002" " up "
check "api rollback across a migration: the step-down runs on the current image (before the swap)" \
  test "$(cat "$STUB_STATE/stepdown-ref")" = "$REG/quantdesk-api@$B"
check "api rollback across a migration: one non-empty dump on the host" test "$(dumps)" = 1
check "api rollback across a migration: recorded stepped-down with the dump path, then ok" \
  bash -c "grep -q '\"result\":\"stepped-down\".*\"note\":\"$QD_ROOT/backups/pre-step-down/api-' '$QD_ROOT/deploy/deploys.jsonl' && test '$(last_result)' = ok"
check "api rollback across a migration: the images are read with no network and no pull" \
  bash -c "grep -q 'run --rm --pull never --network none --entrypoint python $REG/quantdesk-api@$A' '$STUB_LOG'"
unset STUB_HEADS

setup; two_releases api; export STUB_HEADS="$A=0002:0002,0001 $B=0003:0003,0002,0001" STUB_DUMP_FAIL=1; rc=$(run "$BIN/qd-rollback" api)
check "api rollback, the dump fails: refused (2), api never stopped, nothing stepped down" \
  bash -c "test $rc = 2 && ! grep -q ' stop ' '$STUB_LOG' && ! grep -q ' downgrade ' '$STUB_LOG'"
check "api rollback, the dump fails: recorded dump-failed, no dump file left" \
  bash -c "test '$(last_result)' = dump-failed && test \"\$(find '$QD_ROOT/backups' -type f 2>/dev/null | wc -l | tr -d ' ')\" = 0"
check "api rollback, the dump fails: release files unchanged" unchanged api
unset STUB_DUMP_FAIL

setup; two_releases api; export STUB_HEADS="$A=0002:0002,0001 $B=0003:0003,0002,0001" STUB_DUMP_EMPTY=1; rc=$(run "$BIN/qd-rollback" api)
check "api rollback, an empty dump: refused (2), nothing stopped" bash -c "test $rc = 2 && ! grep -q ' stop ' '$STUB_LOG'"
unset STUB_DUMP_EMPTY

setup; two_releases api; export STUB_HEADS="$A=0002:0002,0001 $B=0003:0003,0002,0001" STUB_STEPDOWN_RC=2; rc=$(run "$BIN/qd-rollback" api)
check "api rollback, the step-down is refused: exit 1, nothing swapped, the current image up again" \
  bash -c "test $rc = 1 && test '$(rel api)' = '$REG/quantdesk-api@$B' && test \"\$(cat '$STUB_STATE/running')\" = '$REG/quantdesk-api@$B'"
check "api rollback, the step-down is refused: recorded step-down-failed-restored, paged at priority 4" \
  bash -c "test '$(last_result)' = step-down-failed-restored && grep -q '^QuantDesk ALERT: rollback of api refused' '$STUB_PAGES'"
check "api rollback, the step-down is refused: release files unchanged" unchanged api
unset STUB_STEPDOWN_RC

setup; two_releases api; export STUB_HEADS="$A=0002:0002,0001 $B=0003:0003,0002,0001" STUB_STEPDOWN_RC=1 STUB_BAD_REFS="$B"; rc=$(run "$BIN/qd-rollback" api)
check "api rollback, step-down fails and the current image does not come back: exit 1, stopped, URGENT page" \
  bash -c "test $rc = 1 && test '$(last_result)' = step-down-failed-stopped && grep -q '^QuantDesk URGENT: api is down' '$STUB_PAGES'"
unset STUB_STEPDOWN_RC STUB_BAD_REFS

setup; two_releases api; export STUB_HEADS="$A=0002:0002,0001 $B=0003:0003,0002,0001" STUB_BAD_REFS="$A"; rc=$(run "$BIN/qd-rollback" api)
check "api rollback, stepped down but the previous image unhealthy: exit 1, the current image back (it migrates up again)" \
  bash -c "test $rc = 1 && test '$(last_result)' = failed-restored && test '$(rel api)' = '$REG/quantdesk-api@$B'"
unset STUB_BAD_REFS

setup; two_releases api; export STUB_HEADS="$B=0003:0003,0002,0001"; rc=$(run "$BIN/qd-rollback" api)
check "api rollback, the previous image's migration cannot be read: refused (2), nothing stopped or dumped" \
  bash -c "test $rc = 2 && test '$(last_result)' = schema-unknown && ! grep -q -e ' stop ' -e pg_dump '$STUB_LOG'"
check "api rollback, head unreadable: release files unchanged" unchanged api
setup; two_releases api; export STUB_HEADS="$A=0002+0002b:0002,0002b,0001 $B=0003:0003,0002,0001"; rc=$(run "$BIN/qd-rollback" api)
check "api rollback, an image with two newest migrations: refused (2), nothing stopped" \
  bash -c "test $rc = 2 && ! grep -q ' stop ' '$STUB_LOG'"
unset STUB_HEADS

setup; two_releases api; export STUB_HEADS="$A=0002:0002,0001 $B=0003:0003,0002,0001"; touch "$QD_ROOT/execution/armed"; rc=$(run "$BIN/qd-rollback" api)
check "api rollback while armed: refused before any image is read" bash -c "test $rc = 2 && test ! -s '$STUB_LOG'"
unset STUB_HEADS

setup; two_releases api; export STUB_HEADS="$A=0002:0002,0001 $B=0003:0003,0002,0001"; run "$BIN/qd-rollback" api >/dev/null; : > "$STUB_LOG"; : > "$STUB_PAGES"
rc=$(run "$BIN/qd-rollback" api)
check "api forward again after a step-down: exit 0, runs the newer digest" test "$rc" = 0 -a "$(rel api)" = "$REG/quantdesk-api@$B"
check "api forward again: no dump, no step-down, no page (the newer image migrates up)" \
  bash -c "! grep -q -e pg_dump -e ' downgrade ' '$STUB_LOG' && test ! -s '$STUB_PAGES'"
unset STUB_HEADS

setup; two_releases api; export STUB_HEADS="$A=0009:0009,0008 $B=0003:0003,0002,0001"; rc=$(run "$BIN/qd-rollback" api)
check "api rollback between unrelated migration histories: refused (2), nothing stopped" \
  bash -c "test $rc = 2 && test '$(last_result)' = schema-unknown && ! grep -q ' stop ' '$STUB_LOG'"
unset STUB_HEADS

setup; two_releases api; export STUB_HEADS="$A=0002:0002,0001 $B=0003:0003,0002,0001" STUB_RUNNING_JOB=api-jwks; rc=$(run "$BIN/qd-rollback" api)
check "api rollback while an api job runs: refused (2) before any image is read" \
  bash -c "test $rc = 2 && ! grep -q -e 'entrypoint python' -e ' pull ' '$STUB_LOG'"
unset STUB_HEADS STUB_RUNNING_JOB

setup; two_releases api; export STUB_HEADS="$A=0002:0002,0001 $B=0003:0003,0002,0001"; mkdir -p "$QD_ROOT/backups/pre-step-down"
for i in 1 2 3 4 5 6; do echo old > "$QD_ROOT/backups/pre-step-down/api-2026010${i}T000000Z.dump"; touch -t 20260101000$i "$QD_ROOT/backups/pre-step-down/api-2026010${i}T000000Z.dump"; done
rc=$(run "$BIN/qd-rollback" api)
check "pre-step-down dumps: the newest five are kept, today's among them" \
  bash -c "test $rc = 0 && test \"\$(ls '$QD_ROOT/backups/pre-step-down' | wc -l | tr -d ' ')\" = 5 && ls '$QD_ROOT/backups/pre-step-down' | grep -qv '^api-2026010'"
unset STUB_HEADS

setup; run dep api "$A" >/dev/null; : > "$STUB_LOG"; export STUB_HEADS="$A=0002:0002,0001 $B=0003:0003,0002,0001" STUB_BAD_REFS="$B"; rc=$(run dep api "$B")
check "deploy of an api that migrates and then fails: the new image steps the schema down before the old one starts" \
  bash -c "test $rc = 1 && test '$(cat "$STUB_STATE/stepdown-ref" 2>/dev/null)' = '$REG/quantdesk-api@$B' && grep -q '\"result\":\"stepped-down\"' '$QD_ROOT/deploy/deploys.jsonl'"
check "...and the previous image runs again (recorded rolled-back)" \
  bash -c "test '$(last_result)' = rolled-back && test '$(rel api)' = '$REG/quantdesk-api@$A'"
unset STUB_HEADS STUB_BAD_REFS

setup; run dep api "$A" >/dev/null; : > "$STUB_LOG"; export STUB_HEADS="$A=0002:0002,0001 $B=0002:0002,0001" STUB_BAD_REFS="$B"; rc=$(run dep api "$B")
check "deploy of an api with the same migration that fails: no step-down" \
  bash -c "test $rc = 1 && ! grep -q ' downgrade ' '$STUB_LOG' && test '$(last_result)' = rolled-back"
unset STUB_HEADS STUB_BAD_REFS

setup; two_releases api; mkdir -p "$QD_ROOT/backups/pre-step-down"
for i in 1 2 3 4 5; do echo old > "$QD_ROOT/backups/pre-step-down/api-2026010${i}T000000Z.dump"; done
export STUB_HEADS="$A=0002:0002,0001 $B=0003:0003,0002,0001" STUB_ARM_ON_READ="$QD_ROOT/execution/armed"; rc=$(run "$BIN/qd-rollback" api)
check "api rollback, armed while the images were read: refused (2) after the dump, before the stop" \
  bash -c "test $rc = 2 && grep -q pg_dump '$STUB_LOG' && ! grep -q -e ' stop ' -e ' downgrade ' '$STUB_LOG'"
check "api rollback, armed during the reads: release files unchanged" unchanged api
check "api rollback, refused after the dump: that dump is removed and the five earlier ones stay" \
  bash -c "test \"\$(ls '$QD_ROOT'/backups/pre-step-down/api-*.dump | wc -l | tr -d ' ')\" = 5 && ! ls '$QD_ROOT'/backups/pre-step-down | grep -qv '^api-2026010'"
unset STUB_HEADS STUB_ARM_ON_READ

# The session drops during the step-down: a HUP arrives and the terminal is gone (stderr closed from the start). From
# its first change the rollback finishes instead of undoing.
setup; two_releases api; export STUB_HEADS="$A=0002:0002,0001 $B=0003:0003,0002,0001" STUB_HUP_ON_STEPDOWN=1
rc=0; "$BIN/qd-rollback" api >/dev/null 2>&- </dev/null || rc=$?
check "api rollback, HUP during the step-down with no terminal: it finishes (exit 0, ok, files swapped)" \
  bash -c "test $rc = 0 && test '$(last_result)' = ok && test '$(rel api)' = '$REG/quantdesk-api@$A' && test '$(prev api)' = '$REG/quantdesk-api@$B'"
check "api rollback, HUP during the step-down: no ALERT or URGENT page" bash -c "! grep -qi 'interrupted\|is down' '$STUB_PAGES'"
check "api rollback, HUP during the step-down: the switch log has the run" grep -q "rolling api back to" "$QD_ROOT/deploy/switch.log"
unset STUB_HEADS STUB_HUP_ON_STEPDOWN

setup; two_releases api; export STUB_HEADS="$A=0002:0002,0001 $B=0003:0003,0002,0001" STUB_JOB_ON_READ=1; rc=$(run "$BIN/qd-rollback" api)
check "api rollback, an api job started while the images were read: refused (2) after the dump, before the stop" \
  bash -c "test $rc = 2 && grep -q pg_dump '$STUB_LOG' && ! grep -q -e ' stop ' -e ' downgrade ' '$STUB_LOG'"
unset STUB_HEADS STUB_JOB_ON_READ

setup; two_releases api; export STUB_HEADS="$A=0002:0002,0001 $B=0003:0003,0002,0001"; rc=$(run "$BIN/qd-rollback" api)
check "api step-down: a leftover qd-stepdown-api container is removed before the run" \
  in_order "$STUB_LOG" "rm -f qd-stepdown-api" "run --rm --no-deps --name qd-stepdown-api job downgrade 0002"
check "api step-down: the dump is readable by its owner only" \
  bash -c "f=\$(ls '$QD_ROOT'/backups/pre-step-down/api-*.dump | head -1); test \"\$(stat -c %a \"\$f\" 2>/dev/null || stat -f %Lp \"\$f\")\" = 600"
unset STUB_HEADS

setup; two_releases api; export STUB_HEADS="$A=0002:0002,0001 $B=0003:0003,0002,0001" STUB_STOP_FAIL=1; rc=$(run "$BIN/qd-rollback" api)
check "api step-down when the api does not stop: no downgrade runs, nothing swapped, exit 1" \
  bash -c "test $rc = 1 && ! grep -q ' downgrade ' '$STUB_LOG' && test '$(rel api)' = '$REG/quantdesk-api@$B'"
unset STUB_HEADS STUB_STOP_FAIL

setup; two_releases api; export STUB_HEADS="$A=0002:0002,0001 $B=0003:0003,0002,0001"; rm -f "$QD_ROOT/deploy/deploys.jsonl"; mkdir -p "$QD_ROOT/deploy/deploys.jsonl"
rc=$(run "$BIN/qd-rollback" api)
check "api step-down with a deploy record that cannot be written: the swap still happens (the api is not left stopped)" \
  test "$(cat "$STUB_STATE/running")" = "$REG/quantdesk-api@$A"
unset STUB_HEADS

setup; two_releases execution; export STUB_HEADS="$A=0002:0002,0001 $B=0003:0003,0002,0001"; rc=$(run "$BIN/qd-rollback" execution)
check "a rollback of another app never reads migrations or dumps" \
  bash -c "test $rc = 0 && ! grep -q -e 'entrypoint python' -e pg_dump '$STUB_LOG'"
unset STUB_HEADS

setup; rc=$(STUB_CURL_ANSWER='{"ok":false,"description":"Forbidden"}' run page "t" "b" 4)
check "qd_page: a refused send is logged and still exits 0" test "$rc" = 0
check "qd_page: the refusal is logged" grep -q "Telegram unreachable or refused" "$T/out"

# 58-M1: the gates are checked again after the pull, which can take minutes, before anything changes.
setup; run dep execution "$A" >/dev/null; : > "$STUB_PAGES"; : > "$STUB_LOG"; export STUB_ARM_ON_PULL="$QD_ROOT/execution/armed"
rc=$(run dep execution "$B")
check "armed during the deploy's pull: refused" test "$rc" = 2
check "armed during the deploy's pull: the release file is unchanged" test "$(rel execution)" = "$REG/quantdesk-execution@$A"
check "armed during the deploy's pull: no compose up" bash -c "! grep -q 'compose.* up' '$STUB_LOG'"
check "armed during the deploy's pull: recorded" test "$(last_result)" = refused-after-pull
setup; run dep market-data "$A" >/dev/null; export STUB_NOW_ON_PULL="3 1000"; rc=$(run dep market-data "$B")
check "the window opens during the deploy's pull: refused, release unchanged" \
  test "$rc" = 2 -a "$(rel market-data)" = "$REG/quantdesk-market-data@$A"
setup; run dep api "$A" >/dev/null; export STUB_JOB_ON_PULL=1; rc=$(run dep api "$B")
check "an api job starts during the deploy's pull: refused, release unchanged" \
  test "$rc" = 2 -a "$(rel api)" = "$REG/quantdesk-api@$A"
setup; rc=$(STUB_PULL_TIMEOUT=1 run dep execution "$A")
check "a pull past its time limit: nothing changed" test "$rc" = 1 -a ! -e "$QD_ROOT/releases/execution.env"
setup; run dep execution "$A" >/dev/null; rc=$(run dep execution "$B")
check "the deploy's pull runs under the time limit, in the foreground" grep -q "^timeout --foreground -k 10 600$" "$STUB_LOG"
setup; two_releases execution; export STUB_ARM_ON_PULL="$QD_ROOT/execution/armed"; rc=$(run "$BIN/qd-rollback" execution)
# shellcheck disable=SC2317,SC2329  # called through check
refused_unchanged() { test "$rc" = 2 && unchanged "$1"; }
check "armed during the rollback's pull: refused, both release files unchanged" refused_unchanged execution
setup; two_releases market-data; export STUB_NOW_ON_PULL="3 1000"; rc=$(run "$BIN/qd-rollback" market-data)
check "the window opens during the rollback's pull: refused, both release files unchanged" refused_unchanged market-data
# R12-a F11: qd-deploy base pulls first, under the time limit, and checks again before `up`.
setup; export STUB_ARM_ON_PULL="$QD_ROOT/execution/armed"; rc=$(run "$BIN/qd-deploy" base)
check "base: armed during the pull: refused, nothing started" bash -c "test $rc = 2 && ! grep -q 'compose.* up' '$STUB_LOG'"
check "base: armed during the pull: recorded refused-after-pull" test "$(last_result)" = refused-after-pull
setup; export STUB_NOW_ON_PULL="1 0350"; rc=$(run "$BIN/qd-deploy" base)
check "base: the window opens during the pull: refused, nothing started" bash -c "test $rc = 2 && ! grep -q 'compose.* up' '$STUB_LOG'"
setup; rc=$(run "$BIN/qd-deploy" base)
check "base: only missing images are pulled, under the time limit, and up pulls nothing" \
  bash -c "test $rc = 0 && grep -q '^timeout --foreground -k 10 600$' '$STUB_LOG' && grep -q 'compose.* pull --quiet --policy missing' '$STUB_LOG' && grep -q 'compose.* up .*--pull never' '$STUB_LOG'"
setup; rc=$(STUB_COMPOSE_PULL_FAIL=1 run "$BIN/qd-deploy" base)
check "base: a failed pull: exit 1, nothing started, recorded pull-failed" \
  bash -c "test $rc = 1 && ! grep -q 'compose.* up' '$STUB_LOG' && test '$(last_result)' = pull-failed"
# R12-b F1: an override given while the window was closed is recorded and paged once the pull carries the run into it.
setup; run dep execution "$A" >/dev/null; : > "$STUB_PAGES"; export STUB_NOW_ON_PULL="1 0350"
rc=$(run dep execution "$B" --override-window LATE_FIX)
check "override given before the window, pull runs into it: deployed" test "$rc" = 0 -a "$(rel execution)" = "$REG/quantdesk-execution@$B"
check "override given before the window, pull runs into it: recorded once" test "$(recorded window-override)" = 1
check "override given before the window, pull runs into it: paged once" test "$(grep -c 'deploy window overridden' "$STUB_PAGES")" = 1
setup; two_releases market-data; export STUB_NOW_ON_PULL="1 0350"; rc=$(run "$BIN/qd-rollback" market-data --override-window LATE_FIX)
check "rollback with an override given before the window, pull runs into it: recorded and paged once" \
  bash -c "test $rc = 0 -a '$(recorded window-override)' = 1 && test \$(grep -c 'deploy window overridden' '$STUB_PAGES') = 1"
setup; export STUB_NOW="3 1000"; run dep execution "$A" --override-window HOST_REPAIR >/dev/null
check "an override inside the window: recorded once, though the gates are checked twice" test "$(recorded window-override)" = 1
# R12-b F3: a deploy record that cannot be written does not cost the failure page.
# shellcheck disable=SC2317,SC2329  # called through run
norecord() {   # a jq that cannot build a deploy record line (as on a full disk, the record step fails)
  mkdir -p "$T/norecord"; local real; real=$(command -v jq)
  printf '#!/usr/bin/env bash\n[[ "$*" == *"--arg by"* ]] && exit 1\nexec %q "$@"\n' "$real" > "$T/norecord/jq"
  chmod +x "$T/norecord/jq"; PATH="$T/norecord:$PATH" "$@"
}
setup; two_releases execution; export STUB_BAD_REFS="$A $B"
rc=$(run norecord "$BIN/qd-rollback" execution)
check "rollback fails and the record cannot be written: still exit 1 and the URGENT page" \
  bash -c "test $rc = 1 && grep -q 'is down: rollback failed' '$STUB_PAGES'"
setup; run dep execution "$A" >/dev/null; main_is execution "$B"; rc=$(run norecord "$BIN/qd-deploy" execution "$B")
check "a good deploy whose record cannot be written: exit 0, the new release in place" \
  test "$rc" = 0 -a "$(rel execution)" = "$REG/quantdesk-execution@$B"

# Audit P2, round 2: from the swap on, an interrupt does not stop the deploy; it finishes and records once.
setup; run dep execution "$A" >/dev/null; : > "$STUB_PAGES"; export STUB_HUP_ON_UP="$B"; rc=$(run dep execution "$B")
check "HUP during the switch: the deploy finishes (exit 0, ok, the new image runs)" \
  bash -c "test $rc = 0 && test '$(last_result)' = ok && test '$(rel execution)' = '$REG/quantdesk-execution@$B' && test \"\$(cat '$STUB_STATE/running')\" = '$REG/quantdesk-execution@$B'"
check "...the switch's progress is in the switch log, and nothing was paged (the session could still read the end)" \
  bash -c "grep -q 'switching execution' '$QD_ROOT/deploy/switch.log' && test ! -s '$STUB_PAGES'"
setup; export STUB_HUP_ON_UP="$A"; rc=$(run dep execution "$A")
check "HUP during a first deploy: it finishes (exit 0, ok)" \
  bash -c "test $rc = 0 && test '$(last_result)' = ok && test '$(rel execution)' = '$REG/quantdesk-execution@$A'"
setup; run dep execution "$A" >/dev/null; export STUB_HUP_ON_UP="$A" STUB_BAD_REFS="$B"; rc=$(run dep execution "$B")
check "HUP while a failed deploy restores the previous image: the restore finishes, recorded once (rolled-back)" \
  bash -c "test $rc = 1 && test '$(last_result)' = rolled-back && test '$(rel execution)' = '$REG/quantdesk-execution@$A' && test \$(grep -c '\"result\":\"rolled-back\"' '$QD_ROOT/deploy/deploys.jsonl') = 1"
unset STUB_BAD_REFS
setup; run dep api "$A" >/dev/null; : > "$STUB_LOG"; export STUB_HEADS="$A=0002:0002,0001 $B=0003:0003,0002,0001" STUB_HUP_ON_UP="$B"
rc=$(run dep api "$B")
check "HUP during an api deploy across a migration: it finishes on the new image, with no step-down" \
  bash -c "test $rc = 0 && test '$(last_result)' = ok && ! grep -q 'job downgrade' '$STUB_LOG' && test '$(rel api)' = '$REG/quantdesk-api@$B'"
check "...docker runs in a session of its own after the swap (setsid), not before it (the pull)" \
  bash -c "p=\$(grep -n ' pull ' '$STUB_LOG' | tail -1 | cut -d: -f1); s=\$(grep -n '^setsid ' '$STUB_LOG' | head -1 | cut -d: -f1); test -n \"\$p\" -a -n \"\$s\" && test \"\$s\" -gt \"\$p\" && grep -qE '^setsid (docker|timeout)$' '$STUB_LOG'"
unset STUB_HEADS STUB_HUP_ON_UP
setup; run dep execution "$A" >/dev/null; rm -f "$QD_ROOT/deploy/switch.log"; mkdir "$QD_ROOT/deploy/switch.log"; rc=$(run dep execution "$B")
check "a switch log that cannot be written refuses before the swap (exit 2, the release unchanged)" \
  bash -c "test $rc = 2 && test '$(rel execution)' = '$REG/quantdesk-execution@$A'"
# Audit F10, round 2: a failed api deploy never steps the schema down beside an api job, and says so.
setup; run dep api "$A" >/dev/null; : > "$STUB_LOG"; export STUB_HEADS="$A=0002:0002,0001 $B=0003:0003,0002,0001" STUB_BAD_REFS="$B" STUB_JOB_ON_UP=1
rc=$(run dep api "$B")
check "failed api deploy with an api job running: no step-down, recorded step-down-skipped, the previous image back" \
  bash -c "test $rc = 1 && ! grep -q 'job downgrade' '$STUB_LOG' && grep -q '\"result\":\"step-down-skipped\".*\"note\":\"api-job-running\"' '$QD_ROOT/deploy/deploys.jsonl' && test '$(last_result)' = rolled-back"
unset STUB_BAD_REFS
setup; run dep api "$A" >/dev/null; : > "$STUB_PAGES"
export STUB_HEADS="$A=0002:0002,0001 $B=0003:0003,0002,0001" STUB_BAD_REFS="$A $B" STUB_JOB_ON_UP=1
rc=$(run dep api "$B")
check "...and when the previous image cannot start either: the release names the new image again, for qd-rollback api" \
  bash -c "test $rc = 1 && test '$(rel api)' = '$REG/quantdesk-api@$B' && test \"\$(sed -n 's/^QD_IMAGE_API=//p' '$QD_ROOT/releases/api.env.previous')\" = '$REG/quantdesk-api@$A' && grep -q 'qd-rollback api' '$STUB_PAGES' && grep -q 'release-on-new:api-job-running' '$QD_ROOT/deploy/deploys.jsonl'"
unset STUB_HEADS STUB_BAD_REFS STUB_JOB_ON_UP

# Round 2 review R2-1: a step-down that fails (or meets an api job started after the wait) also leaves the release on
# the new image when the previous one cannot start, and an unreadable migration plan is recorded too.
setup; run dep api "$C" >/dev/null; run dep api "$A" >/dev/null; : > "$STUB_PAGES"
export STUB_HEADS="$A=0002:0002,0001 $B=0003:0003,0002,0001" STUB_STEPDOWN_RC=1 STUB_BAD_REFS="$A $B"
rc=$(run dep api "$B")
check "failed step-down and the previous image cannot start: the release names the new image, for qd-rollback api" \
  bash -c "test $rc = 1 && test '$(rel api)' = '$REG/quantdesk-api@$B' && test \"\$(sed -n 's/^QD_IMAGE_API=//p' '$QD_ROOT/releases/api.env.previous')\" = '$REG/quantdesk-api@$A' && grep -q 'release-on-new:step-down-failed' '$QD_ROOT/deploy/deploys.jsonl'"
unset STUB_HEADS STUB_STEPDOWN_RC STUB_BAD_REFS
setup; run dep api "$A" >/dev/null; export STUB_BAD_REFS="$B"; rc=$(run dep api "$B")
check "failed api deploy whose migration plan cannot be read: recorded step-down-skipped plan-unreadable" \
  bash -c "test $rc = 1 && grep -q '\"result\":\"step-down-skipped\".*\"note\":\"plan-unreadable\"' '$QD_ROOT/deploy/deploys.jsonl'"
check "...and the failure's last line reaches the terminal" grep -q "deploy of api rolled back (exit 1" "$T/out"
unset STUB_BAD_REFS

# Finish-on-interrupt for qd-rollback and qd-deploy base (as for the qd-deploy switch).
setup; two_releases execution; export STUB_HUP_ON_UP="$A"; rc=$(run "$BIN/qd-rollback" execution)
check "rollback, HUP while the previous image starts: it finishes (exit 0, ok, swapped), no page" \
  bash -c "test $rc = 0 && test '$(last_result)' = ok && test '$(rel execution)' = '$REG/quantdesk-execution@$A' && test ! -s '$STUB_PAGES'"
check "rollback: the start line and the end line reach the terminal" \
  bash -c "grep -q 'rolling execution back to .*finishes even if this session ends' '$T/out' && grep -q 'qd-rollback: execution now runs' '$T/out'"
check "rollback: docker runs in a session of its own after the switch begins" grep -qE "^setsid (docker|timeout)" "$STUB_LOG"
unset STUB_HUP_ON_UP
setup; two_releases execution; export STUB_BAD_REFS="$A" STUB_HUP_ON_UP="$B"; rc=$(run "$BIN/qd-rollback" execution)
check "rollback that fails, HUP during the restore: the restore finishes, failed-restored recorded once" \
  bash -c "test $rc = 1 && test '$(last_result)' = failed-restored && test \"\$(grep -c failed-restored '$QD_ROOT/deploy/deploys.jsonl')\" = 1 && grep -q 'rollback of execution failed; .*(exit 1' '$T/out'"
check "...and the release files name what ran before" unchanged execution
unset STUB_BAD_REFS STUB_HUP_ON_UP
setup; two_releases execution; rm -f "$QD_ROOT/deploy/switch.log"; mkdir -p "$QD_ROOT/deploy/switch.log"; rc=$(run "$BIN/qd-rollback" execution)
check "rollback with an unwritable switch log: refused (2), nothing changed" bash -c "test $rc = 2 && ! grep -q 'compose.* up' '$STUB_LOG'"
check "...release files unchanged" unchanged execution
setup; export STUB_HUP_ON_UP=any; rc=$(run "$BIN/qd-deploy" base)
check "base, HUP during the restart: it finishes (exit 0, ok), no page" bash -c "test $rc = 0 && test '$(last_result)' = ok && test ! -s '$STUB_PAGES'"
check "base: up runs under a time limit, in a session of its own" \
  bash -c "grep -q '^setsid timeout' '$STUB_LOG' && grep -qE '^timeout -k 10 [0-9]+$' '$STUB_LOG'"
unset STUB_HUP_ON_UP
setup; rm -f "$QD_ROOT/deploy/switch.log"; mkdir -p "$QD_ROOT/deploy/switch.log"; rc=$(run "$BIN/qd-deploy" base)
check "base with an unwritable switch log: refused (2), nothing started" bash -c "test $rc = 2 && ! grep -q 'compose.* up' '$STUB_LOG'"

# Round 2 (R15): signals to the whole process group (what Ctrl-C and a dropped terminal send), an unseen end, an
# unexpected failure after the first change, and Ctrl-C before it.
setup; two_releases execution; export STUB_GROUP_SIG_ON_UP=INT; rc=$(run ingroup "$BIN/qd-rollback" execution)
check "rollback, Ctrl-C (INT to the group) while the previous image starts: it finishes (0, ok, swapped), no page" \
  bash -c "test $rc = 0 && test -e '$T/sig-sent' && test '$(last_result)' = ok && test '$(rel execution)' = '$REG/quantdesk-execution@$A' && test ! -s '$STUB_PAGES'"
unset STUB_GROUP_SIG_ON_UP
setup; export STUB_GROUP_SIG_ON_UP=TERM; rc=$(run ingroup "$BIN/qd-deploy" base)
check "base, TERM to the group during the restart: it finishes (0, ok)" bash -c "test $rc = 0 && test -e '$T/sig-sent' && test '$(last_result)' = ok"
unset STUB_GROUP_SIG_ON_UP
setup; run dep execution "$A" >/dev/null; main_is execution "$B"; export STUB_GROUP_SIG_ON_UP=QUIT; rc=$(run ingroup "$BIN/qd-deploy" execution "$B")
check "deploy, QUIT to the group during the switch: it finishes (0, ok)" bash -c "test $rc = 0 && test -e '$T/sig-sent' && test '$(last_result)' = ok"
unset STUB_GROUP_SIG_ON_UP
setup; two_releases execution; rc=0; "$BIN/qd-rollback" execution 2>/dev/null | true; rc=${PIPESTATUS[0]}
check "rollback whose terminal pipe is gone: it finishes (0, ok) and pages that it finished" \
  bash -c "test $rc = 0 && test '$(last_result)' = ok && grep -q 'rollback of execution finished' '$STUB_PAGES'"
setup; two_releases execution; mkdir "$QD_ROOT/releases/.execution.env.stash/"; rc=$(run "$BIN/qd-rollback" execution)
check "rollback whose release file cannot be written after the first change: recorded aborted, paged URGENT, said" \
  bash -c "test $rc != 0 && test '$(last_result)' = aborted && grep -q 'URGENT.*rollback stopped part-way' '$STUB_PAGES' && grep -q 'stopped part-way' '$T/out'"
check "...the aborted record names both images" \
  bash -c "tail -1 '$QD_ROOT/deploy/deploys.jsonl' | jq -e '.from != \"\" and .to != \"\"' >/dev/null"
setup; two_releases api; export STUB_HEADS="$A=0002:0002,0001 $B=0003:0003,0002,0001" STUB_GROUP_SIG_ON_DUMP=INT
rc=$(run ingroup "$BIN/qd-rollback" api)
check "api rollback, Ctrl-C during the dump (before any change): it stops, nothing stopped or stepped down" \
  bash -c "test $rc != 0 && test -e '$T/dump-sig-sent' && ! grep -q -e ' stop ' -e ' downgrade ' '$STUB_LOG'"
check "...release files unchanged" unchanged api
unset STUB_HEADS STUB_GROUP_SIG_ON_DUMP

exit "$fails"
