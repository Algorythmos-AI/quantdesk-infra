#!/usr/bin/env bash
# qd-deploy and qd-rollback against test doubles of docker, date, id, flock and curl (tests/stubs). Each case runs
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
  export QD_ROOT="$T/srv" QD_RUN="$T/run" QD_PAGING="$T/paging" STUB_LOG="$T/docker.log" STUB_STATE="$T" \
         STUB_PAGES="$T/pages" PATH="$HERE/stubs:$PATH" STUB_NOW="6 1000" QD_HEALTH_WAIT_S=1
  unset STUB_BAD_REFS STUB_PULL_FAIL STUB_DATE_FAIL STUB_LOCKED STUB_RUNNING_JOB STUB_PS_FAIL
  mkdir -p "$QD_ROOT/execution" "$QD_ROOT/infra/compose"
  printf 'QD_TELEGRAM_BOT_TOKEN=4242:fake-token-for-tests-only_x\nQD_TELEGRAM_CHAT_ID=-1007\n' > "$QD_PAGING"
  : > "$STUB_PAGES"
}
run() { "$@" >"$T/out" 2>&1; echo $?; }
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

setup; touch "$QD_ROOT/execution/armed"; rc=$(run "$BIN/qd-deploy" api "$A")
check "armed marker: even api is refused" test "$rc" = 2
check "armed marker: nothing pulled" test ! -s "$STUB_LOG"

for app in execution market-data; do
  setup; STUB_NOW="3 1000" rc=$(STUB_NOW="3 1000" run "$BIN/qd-deploy" "$app" "$A")
  check "in session (Wed 10:00 NY): $app is refused" test "$rc" = 2
done
for app in gap-hunter options-clone; do
  setup; export STUB_NOW="3 1000"; rc=$(run "$BIN/qd-deploy" "$app" "$A")
  check "jobs-only $app, no job running, in session: pulled and pinned (exit 0)" test "$rc" = 0 -a "$(rel "$app")" = "$REG/quantdesk-$app@$A"
  check "jobs-only $app: nothing started by up" bash -c "! grep -q ' up ' '$STUB_LOG'"
  setup; export STUB_RUNNING_JOB="$app-session"; rc=$(run "$BIN/qd-deploy" "$app" "$A")
  check "jobs-only $app: refused while its job runs" test "$rc" = 2 -a ! -e "$QD_ROOT/releases/$app.env"
  unset STUB_RUNNING_JOB
  setup; export STUB_PS_FAIL=1; rc=$(run "$BIN/qd-deploy" "$app" "$A")
  check "jobs-only $app: refused when running jobs cannot be listed (fail closed)" test "$rc" = 2
  unset STUB_PS_FAIL
done
setup; export STUB_RUNNING_JOB="options-clone-session"; rc=$(run "$BIN/qd-deploy" gap-hunter "$A")
check "another engine's running job does not block gap-hunter" test "$rc" = 0
unset STUB_RUNNING_JOB
setup; export STUB_NOW="1 0900"; rc=$(run "$BIN/qd-deploy" execution "$A")
check "the gate opens at 09:00 sharp (Mon 09:00 refused)" test "$rc" = 2
setup; export STUB_NOW="5 1630"; rc=$(run "$BIN/qd-deploy" execution "$A")
check "the gate closes at 16:30 (Fri 16:30 allowed)" test "$rc" = 0
setup; export STUB_NOW="3 1000"; rc=$(run "$BIN/qd-deploy" api "$A")
check "in session: api is allowed" test "$rc" = 0
setup; export STUB_DATE_FAIL=1; rc=$(run "$BIN/qd-deploy" execution "$A")
check "the New York time cannot be read: execution refused (fail closed)" test "$rc" = 2
setup; export STUB_NOW="garbage"; rc=$(run "$BIN/qd-deploy" execution "$A")
check "an unreadable time answer: execution refused" test "$rc" = 2
setup; export STUB_LOCKED=1; rc=$(run "$BIN/qd-deploy" execution "$A")
check "another deploy holds the lock: refused" test "$rc" = 2

setup; rc=$(run "$BIN/qd-deploy" execution "$A")
check "first deploy (Saturday): exit 0" test "$rc" = 0
check "first deploy: release file names the digest" test "$(rel execution)" = "$REG/quantdesk-execution@$A"
check "first deploy: recorded ok" test "$(last_result)" = ok
check "first deploy: no page" test ! -s "$STUB_PAGES"
rc=$(run "$BIN/qd-deploy" execution "$A")
check "same digest again: nothing to do (exit 0)" test "$rc" = 0
rc=$(run "$BIN/qd-deploy" execution "$B")
check "second deploy: exit 0" test "$rc" = 0
check "second deploy: previous digest kept" test "$(prev execution)" = "$REG/quantdesk-execution@$A"

export STUB_BAD_REFS="$C"; rc=$(run "$BIN/qd-deploy" execution "$C")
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
check "rollback in session is refused" test "$rc" = 2
export STUB_NOW="6 1000"

setup; export STUB_BAD_REFS="$A"; rc=$(run "$BIN/qd-deploy" execution "$A")
check "first deploy unhealthy: exit 1" test "$rc" = 1
check "first deploy unhealthy: no release file left" test ! -e "$QD_ROOT/releases/execution.env"
check "first deploy unhealthy: the service is stopped" grep -q "compose.* stop execution" "$STUB_LOG"
check "first deploy unhealthy: recorded" test "$(last_result)" = failed-no-previous

setup; export STUB_BAD_REFS="$A $B"; STUB_BAD_REFS="" run "$BIN/qd-deploy" execution "$A" >/dev/null
rc=$(run "$BIN/qd-deploy" execution "$B")
check "deploy and rollback both unhealthy: exit 1" test "$rc" = 1
check "deploy and rollback both unhealthy: stopped and paged at priority 5" grep -q "^QuantDesk URGENT: .*both failed" "$STUB_PAGES"

setup; export STUB_PULL_FAIL="$A"; rc=$(run "$BIN/qd-deploy" execution "$A")
check "pull fails: exit 1 and no release file" test "$rc" = 1 -a ! -e "$QD_ROOT/releases/execution.env"

setup; rc=$(run "$BIN/qd-rollback" execution)
check "rollback with no previous release: refused" test "$rc" = 2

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

setup; rc=$(STUB_CURL_ANSWER='{"ok":false,"description":"Forbidden"}' run page "t" "b" 4)
check "qd_page: a refused send is logged and still exits 0" test "$rc" = 0
check "qd_page: the refusal is logged" grep -q "Telegram unreachable or refused" "$T/out"

exit "$fails"
