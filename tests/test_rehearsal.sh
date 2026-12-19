#!/usr/bin/env bash
# bin/qd-rehearsal against the docker, chown and curl doubles (tests/stubs): it stages the paper desk's file, the clone's
# decision file and journal and four fields of execution's arm and disarm records under research's data folder, runs research's `rehearsal` on its release and passes the
# verdict's exit code on; it refuses, staging nothing, without the paper-desk file, either journal, a research
# release, a calendar, or when the session is already scored; and it records the owner's --no-paper-file.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
fails=0
check() { local n="$1"; shift; if "$@"; then echo "ok   $n"; else echo "FAIL $n"; sed 's/^/     | /' "$T/out"; fails=$((fails+1)); fi; }
D=2026-12-21
setup() {
  T=$(mktemp -d)
  export QD_TEST_PATHS=1 QD_ROOT="$T/srv" QD_INFRA="$HERE/.." QD_RUN="$T/run" QD_PAGING="$T/paging" \
    STUB_LOG="$T/docker.log" STUB_STATE="$T" STUB_PAGES="$T/pages" PATH="$HERE/stubs:$PATH"
  unset STUB_RUN_RC
  # market-data's /calendar body (as tests/test_host_commands.py answers it) and curl's -w code
  CAL='{"covers":{"start":"2026-01-02","end":"2027-12-31"},"fetched_at":"2026-12-21T21:00:00+00:00","sessions":[{"date":"2026-12-21","open":"2026-12-21T09:30:00-05:00","close":"2026-12-21T16:00:00-05:00","half_day":false},{"date":"2026-12-24","open":"2026-12-24T09:30:00-05:00","close":"2026-12-24T13:00:00-05:00","half_day":true},{"date":"2026-12-28","open":"2026-12-28T09:30:00-05:00","close":"2026-12-28T16:00:00-05:00","half_day":false}],"start":"2026-12-21","end":"2026-12-28","quality":{"ok":true,"codes":[]}}'
  export STUB_CURL_ANSWER="$CAL"$'\n'200
  mkdir -p "$QD_ROOT/releases" "$QD_ROOT/options-clone/journal" "$QD_ROOT/options-clone/state/decisions"
  printf 'QD_IMAGE_RESEARCH=ghcr.io/algorythmos-ai/quantdesk-research@sha256:%064d\n' 1 > "$QD_ROOT/releases/research.env"
  echo '{"event":"armed"}' > "$QD_ROOT/options-clone/journal/options_clone.jsonl"
  echo '{"bar":"10:04"}' > "$QD_ROOT/options-clone/state/decisions/$D.jsonl"
  LAB="$T/paper/$D.jsonl"; mkdir -p "$T/paper"
  printf '%s\n\n%s\n' '{"bar":"10:04"}' '{"bar":"14:28"}' > "$LAB"   # a blank line is not counted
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

setup; run "$LAB" "$D"
check "a full evening: exit 0" test "$rc" = 0
check "the clone's and the paper desk's inputs are staged, as copies" bash -c "cmp -s '$LAB' '$STAGE/lab.jsonl' \
  && cmp -s '$QD_ROOT/options-clone/journal/options_clone.jsonl' '$STAGE/clone-journal.jsonl' \
  && cmp -s '$QD_ROOT/options-clone/state/decisions/$D.jsonl' '$STAGE/clone-decisions.jsonl'"
check "execution's arm and disarm records: four fields each, no account, no limit" bash -c "
  printf '%s\n' '{\"type\":\"arm\",\"issued_at\":\"2026-12-18T14:00:00Z\",\"expires_at\":\"2026-12-18T21:00:00Z\"}' \
    '{\"type\":\"disarm\",\"ts\":\"2026-12-18T15:00:00Z\"}' | cmp -s - '$STAGE/execution-control.jsonl' \
  && ! grep -q 'acct\|usd\|budget' '$STAGE/execution-control.jsonl'"
check "the calendar is asked from the first session to a week after the date and staged as answered" bash -c "
  grep -q 'http://172.30.0.21:8081/calendar?start=2026-12-21&end=2026-12-28' '$STUB_PAGES.argv' \
  && printf '%s\n' '$CAL' | cmp -s - '$STAGE/calendar.json'"
check "the manifest: the date, every staged file's non-blank lines, the paper desk's file name" bash -c "
  test \"\$(jq -c . '$STAGE/manifest.json')\" = '{\"day\":\"$D\",\"counts\":{\"calendar.json\":1,\"clone-decisions.jsonl\":1,\"clone-journal.jsonl\":1,\"execution-control.jsonl\":2,\"lab.jsonl\":2},\"lab\":{\"name\":\"$D.jsonl\"}}'"
check "the staged files belong to research's uid" grep -q "chown 10040:10040 $STAGE/lab.jsonl.tmp" "$T/docker.log"
check "research's rehearsal runs on its release, by date" \
  grep -q "compose .*run --rm --no-deps --name qd-research-rehearsal job --data /data/research/in --out /data/research/reports rehearsal --date $D" "$STUB_LOG"
rm -rf "$T"

for pair in 1:FAIL 3:INSUFFICIENT 6:"not a full session" 2:REFUSED 4:ERROR; do
  code="${pair%%:*}"; word="${pair#*:}"
  setup; export STUB_RUN_RC=$code; run "$LAB" "$D"
  check "research exits $code: qd-rehearsal exits $code and says '$word'" bash -c "test $rc = $code && grep -q '$word' '$T/out'"
  rm -rf "$T"
done

setup; rm "$QD_ROOT/options-clone/state/decisions/$D.jsonl"; run "$LAB" "$D"
check "no clone decision file: staged without it, research decides" \
  bash -c "test $rc = 0 && test ! -e '$STAGE/clone-decisions.jsonl' && grep -q 'no decision file' '$T/out'"
rm -rf "$T"

setup; run "$T/missing.jsonl" "$D"
check "no paper-desk file: exit 2, nothing staged, nothing run" \
  bash -c "test $rc = 2 && test ! -e '$STAGE' && ! grep -q compose '$STUB_LOG' && grep -q 'missing or unreadable' '$T/out'"
rm -rf "$T"

setup; cp "$LAB" "$T/paper/2026-12-22.jsonl"; run "$T/paper/2026-12-22.jsonl" "$D"
check "a paper-desk file named for another day: exit 2, nothing staged" \
  bash -c "test $rc = 2 && test ! -e '$STAGE' && grep -q 'must be named $D.jsonl' '$T/out'"
rm -rf "$T"

setup; export STUB_CURL_ANSWER=$'unavailable\n503'; run "$LAB" "$D"
check "the calendar does not answer 200: exit 2, nothing staged, nothing run" \
  bash -c "test $rc = 2 && test ! -e '$STAGE' && ! grep -q compose '$STUB_LOG' && grep -q \"answered '503'\" '$T/out'"
rm -rf "$T"

setup; run --no-paper-file "$D"
check "--no-paper-file: no paper file staged, the owner and the time in the manifest, research runs" bash -c "
  test $rc = 0 && test ! -e '$STAGE/lab.jsonl' \
  && jq -e '.lab.missing == true and (.lab.by | length > 0) and (.lab.at | test(\"Z\$\")) and (.counts | has(\"lab.jsonl\") | not)' '$STAGE/manifest.json' >/dev/null \
  && grep -q 'rehearsal --date $D' '$STUB_LOG'"
rm -rf "$T"

setup; run --no-paper-file 2026-12-24
check "--no-paper-file for a day that is not a full session: exit 2, nothing staged" \
  bash -c "test $rc = 2 && test ! -e '$QD_ROOT/research/research/in/rehearsal/options_clone/2026-12-24' && grep -q 'not a full session' '$T/out'"
rm -rf "$T"

setup; run "$LAB" "$D"; run --no-paper-file "$D"
check "--no-paper-file when a paper-desk file is staged: exit 2" bash -c "test $rc = 2 && grep -q 'already staged' '$T/out'"
rm -rf "$T"

for args in "--no-paper-file" "--no-paper-file $D extra"; do
  setup; read -ra a <<<"$args"; run "${a[@]}"
  check "'$args': usage, exit 2" bash -c "test $rc = 2 && grep -q usage '$T/out'"
  rm -rf "$T"
done

setup; : > "$LAB"; run "$LAB" "$D"
check "an empty paper-desk file: exit 2, nothing staged" bash -c "test $rc = 2 && test ! -e '$STAGE'"
rm -rf "$T"

setup; rm "$QD_ROOT/execution/journal/execution.jsonl"; run "$LAB" "$D"
check "no execution journal: exit 2, nothing staged" bash -c "test $rc = 2 && test ! -e '$STAGE' && grep -q 'execution' '$T/out'"
rm -rf "$T"

setup; echo '{not json' >> "$QD_ROOT/execution/journal/execution.jsonl"; run "$LAB" "$D"
check "an execution journal line jq cannot read: exit 2, research not run" bash -c "test $rc = 2 \
  && ! grep -q 'qd-research-rehearsal' '$STUB_LOG' && test ! -e '$STAGE/execution-control.jsonl'"
rm -rf "$T"

setup; rm "$QD_ROOT/options-clone/journal/options_clone.jsonl"; run "$LAB" "$D"
check "no clone journal: exit 2, nothing staged" bash -c "test $rc = 2 && test ! -e '$STAGE' && grep -q 'journal' '$T/out'"
rm -rf "$T"

setup; rm "$QD_ROOT/releases/research.env"; run "$LAB" "$D"
check "research not deployed: exit 2, nothing staged" bash -c "test $rc = 2 && test ! -e '$STAGE' && grep -q 'no release' '$T/out'"
rm -rf "$T"

setup; mkdir -p "$QD_ROOT/research/research/reports/rehearsal/options_clone"
echo '{}' > "$QD_ROOT/research/research/reports/rehearsal/options_clone/$D.json"; run "$LAB" "$D"
check "already scored: exit 2, nothing staged over its inputs" bash -c "test $rc = 2 && test ! -e '$STAGE' && grep -q 'written once' '$T/out'"
rm -rf "$T"

for bad in 21-12-2026 "2026-12-21;x" ""; do
  setup; run "$LAB" "$bad"
  check "a bad date '$bad': exit 2" test "$rc" = 2
  rm -rf "$T"
done

setup; run
check "no argument: usage, exit 2" bash -c "test $rc = 2 && grep -q usage '$T/out'"
rm -rf "$T"
exit "$fails"
