#!/usr/bin/env bash
# bin/qd-rehearsal against the docker and chown doubles (tests/stubs): it stages the paper desk's file, the clone's
# decision file and journal and four fields of execution's arm and disarm records under research's data folder, runs research's `rehearsal` on its release and passes the
# verdict's exit code on; it refuses, staging nothing, without the paper-desk file, either journal, a research
# release, or when the session is already scored.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
fails=0
check() { local n="$1"; shift; if "$@"; then echo "ok   $n"; else echo "FAIL $n"; sed 's/^/     | /' "$T/out"; fails=$((fails+1)); fi; }
D=2026-12-21
setup() {
  T=$(mktemp -d)
  export QD_TEST_PATHS=1 QD_ROOT="$T/srv" QD_INFRA="$HERE/.." QD_RUN="$T/run" QD_PAGING="$T/paging" \
    STUB_LOG="$T/docker.log" STUB_STATE="$T" PATH="$HERE/stubs:$PATH"
  unset STUB_RUN_RC
  mkdir -p "$QD_ROOT/releases" "$QD_ROOT/options-clone/journal" "$QD_ROOT/options-clone/state/decisions"
  printf 'QD_IMAGE_RESEARCH=ghcr.io/algorythmos-ai/quantdesk-research@sha256:%064d\n' 1 > "$QD_ROOT/releases/research.env"
  echo '{"event":"armed"}' > "$QD_ROOT/options-clone/journal/options_clone.jsonl"
  echo '{"bar":"10:04"}' > "$QD_ROOT/options-clone/state/decisions/$D.jsonl"
  echo '{"bar":"14:28"}' > "$T/lab.jsonl"
  mkdir -p "$QD_ROOT/execution/journal"
  {
    echo '{"event":"intent_received","engine":"execution","raw":"{}"}'
    echo '{"schema":"quantdesk/control@1","type":"arm","account_ref":"acct-x","env":"live","budgets":[{"engine":"options_clone","usd":7}],"per_trade_max_loss_usd":1,"per_day_max_loss_usd":2,"per_week_max_loss_usd":3,"max_positions":1,"max_gross_usd":9,"issued_at":"2026-12-18T14:00:00Z","expires_at":"2026-12-18T21:00:00Z","actor":"owner"}'
    echo '{"schema":"quantdesk/control@1","type":"disarm","account_ref":"acct-x","reason_code":"OWNER","actor":"owner","ts":"2026-12-18T15:00:00Z"}'
    echo '{"schema":"quantdesk/control@1","type":"kill","state":1}'
  } > "$QD_ROOT/execution/journal/execution.jsonl"
  : > "$STUB_LOG"
  STAGE="$QD_ROOT/research/research/in/rehearsal/options_clone/$D"
}
run() { "$HERE/../bin/qd-rehearsal" "$@" >"$T/out" 2>&1; rc=$?; }

setup; run "$T/lab.jsonl" "$D"
check "a full evening: exit 0" test "$rc" = 0
check "the clone's and the paper desk's inputs are staged, as copies" bash -c "cmp -s '$T/lab.jsonl' '$STAGE/lab.jsonl' \
  && cmp -s '$QD_ROOT/options-clone/journal/options_clone.jsonl' '$STAGE/clone-journal.jsonl' \
  && cmp -s '$QD_ROOT/options-clone/state/decisions/$D.jsonl' '$STAGE/clone-decisions.jsonl'"
check "execution's arm and disarm records: four fields each, no account, no limit" bash -c "
  printf '%s\n' '{\"type\":\"arm\",\"issued_at\":\"2026-12-18T14:00:00Z\",\"expires_at\":\"2026-12-18T21:00:00Z\"}' \
    '{\"type\":\"disarm\",\"ts\":\"2026-12-18T15:00:00Z\"}' | cmp -s - '$STAGE/execution-control.jsonl' \
  && ! grep -q 'acct\|usd\|budget' '$STAGE/execution-control.jsonl'"
check "the staged files belong to research's uid" grep -q "chown 10040:10040 $STAGE/lab.jsonl.tmp" "$T/docker.log"
check "research's rehearsal runs on its release, by date" \
  grep -q "compose .*run --rm --no-deps --name qd-research-rehearsal job --data /data/research/in --out /data/research/reports rehearsal --date $D" "$STUB_LOG"
rm -rf "$T"

for code in 1 3; do
  setup; export STUB_RUN_RC=$code; run "$T/lab.jsonl" "$D"
  check "research exits $code: qd-rehearsal exits $code and says so" bash -c "test $rc = $code && grep -qE 'FAIL|INSUFFICIENT' '$T/out'"
  rm -rf "$T"
done

setup; rm "$QD_ROOT/options-clone/state/decisions/$D.jsonl"; run "$T/lab.jsonl" "$D"
check "no clone decision file: staged without it, research decides" \
  bash -c "test $rc = 0 && test ! -e '$STAGE/clone-decisions.jsonl' && grep -q 'no decision file' '$T/out'"
rm -rf "$T"

setup; run "$T/missing.jsonl" "$D"
check "no paper-desk file: exit 2, nothing staged, nothing run" \
  bash -c "test $rc = 2 && test ! -e '$STAGE' && ! grep -q compose '$STUB_LOG' && grep -q 'missing or unreadable' '$T/out'"
rm -rf "$T"

setup; : > "$T/lab.jsonl"; run "$T/lab.jsonl" "$D"
check "an empty paper-desk file: exit 2, nothing staged" bash -c "test $rc = 2 && test ! -e '$STAGE'"
rm -rf "$T"

setup; rm "$QD_ROOT/execution/journal/execution.jsonl"; run "$T/lab.jsonl" "$D"
check "no execution journal: exit 2, nothing staged" bash -c "test $rc = 2 && test ! -e '$STAGE' && grep -q 'execution' '$T/out'"
rm -rf "$T"

setup; echo '{not json' >> "$QD_ROOT/execution/journal/execution.jsonl"; run "$T/lab.jsonl" "$D"
check "an execution journal line jq cannot read: exit 2, research not run" bash -c "test $rc = 2 \
  && ! grep -q 'qd-research-rehearsal' '$STUB_LOG' && test ! -e '$STAGE/execution-control.jsonl'"
rm -rf "$T"

setup; rm "$QD_ROOT/options-clone/journal/options_clone.jsonl"; run "$T/lab.jsonl" "$D"
check "no clone journal: exit 2, nothing staged" bash -c "test $rc = 2 && test ! -e '$STAGE' && grep -q 'journal' '$T/out'"
rm -rf "$T"

setup; rm "$QD_ROOT/releases/research.env"; run "$T/lab.jsonl" "$D"
check "research not deployed: exit 2, nothing staged" bash -c "test $rc = 2 && test ! -e '$STAGE' && grep -q 'no release' '$T/out'"
rm -rf "$T"

setup; mkdir -p "$QD_ROOT/research/research/reports/rehearsal/options_clone"
echo '{}' > "$QD_ROOT/research/research/reports/rehearsal/options_clone/$D.json"; run "$T/lab.jsonl" "$D"
check "already scored: exit 2, nothing staged over its inputs" bash -c "test $rc = 2 && test ! -e '$STAGE' && grep -q 'written once' '$T/out'"
rm -rf "$T"

for bad in 21-12-2026 "2026-12-21;x" ""; do
  setup; run "$T/lab.jsonl" "$bad"
  check "a bad date '$bad': exit 2" test "$rc" = 2
  rm -rf "$T"
done

setup; run
check "no argument: usage, exit 2" bash -c "test $rc = 2 && grep -q usage '$T/out'"
rm -rf "$T"
exit "$fails"
