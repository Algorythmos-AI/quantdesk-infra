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
echo "bash ${BASH_VERSION}: the staging tests run the key loop and every jq filter on this bash"
setup() {
  T=$(mktemp -d)
  export QD_TEST_PATHS=1 QD_ROOT="$T/srv" QD_INFRA="$HERE/.." QD_RUN="$T/run" QD_PAGING="$T/paging" \
    STUB_LOG="$T/docker.log" STUB_STATE="$T" STUB_PAGES="$T/pages" PATH="$HERE/stubs:$PATH"
  unset STUB_RUN_RC STUB_RUN_WRITES STUB_MD_TODAY STUB_PSQL_ROWS STUB_PSQL_SNAP STUB_CLOSE_RC STUB_CLOSE_WRITES STUB_EXEC_STARTED STUB_EXEC_IMAGE
  export STUB_UTC_TODAY="$D"   # the evening of the session, UTC
  export STUB_NY_NOW="$D 1800"   # the evening of the session, New York
  # market-data's /calendar body (as tests/test_host_commands.py answers it) and curl's -w code
  CAL='{"covers":{"start":"2026-01-02","end":"2027-12-31"},"fetched_at":"2026-12-21T21:00:00+00:00","sessions":[{"date":"2026-12-18","open":"2026-12-18T09:30:00-05:00","close":"2026-12-18T16:00:00-05:00","half_day":false},{"date":"2026-12-21","open":"2026-12-21T09:30:00-05:00","close":"2026-12-21T16:00:00-05:00","half_day":false},{"date":"2026-12-24","open":"2026-12-24T09:30:00-05:00","close":"2026-12-24T13:00:00-05:00","half_day":true},{"date":"2026-12-28","open":"2026-12-28T09:30:00-05:00","close":"2026-12-28T16:00:00-05:00","half_day":false}],"start":"2026-12-21","end":"2026-12-28","quality":{"ok":true,"codes":[]}}'
  export STUB_CURL_ANSWER="$CAL"$'\n'200
  mkdir -p "$QD_ROOT/releases" "$QD_ROOT/options-clone/journal" "$QD_ROOT/options-clone/state/decisions"
  printf 'QD_IMAGE_RESEARCH=ghcr.io/algorythmos-ai/quantdesk-research@sha256:%064d\n' 1 > "$QD_ROOT/releases/research.env"
  printf '%s\n' '{"ts":"2026-12-21T14:25:00+00:00","event":"armed"}' \
    '{"ts":"2026-12-21T21:05:00+00:00","event":"session_end"}' > "$QD_ROOT/options-clone/journal/options_clone.jsonl"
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
check "execution's arm and disarm records: type, env, times and a disarm's reason_code only, no account, no limit" bash -c "
  printf '%s\n' '{\"type\":\"arm\",\"env\":\"live\",\"issued_at\":\"2026-12-18T14:00:00Z\",\"expires_at\":\"2026-12-18T21:00:00Z\"}' \
    '{\"type\":\"disarm\",\"ts\":\"2026-12-18T15:00:00Z\",\"reason_code\":\"OWNER\"}' | cmp -s - '$STAGE/execution-control.jsonl' \
  && ! grep -q 'acct\|usd\|budget' '$STAGE/execution-control.jsonl'"
check "the calendar is asked from nine days before today's UTC date (later than ten before the date) to a week after and staged as answered" bash -c "
  grep -q 'http://172.30.0.21:8081/calendar?start=2026-12-12&end=2026-12-28' '$STUB_PAGES.argv' \
  && printf '%s\n' '$CAL' | cmp -s - '$STAGE/calendar.json'"
check "the manifest: the date, every staged file's non-blank lines, the paper desk's file name" bash -c "
  test \"\$(jq -c 'del(.sources)' '$STAGE/manifest.json')\" = '{\"day\":\"$D\",\"counts\":{\"calendar.json\":1,\"clone-decisions.jsonl\":1,\"clone-journal.jsonl\":2,\"clone-plans.jsonl\":0,\"execution-control.jsonl\":2,\"execution-evidence.json\":1,\"execution-intents.jsonl\":0,\"execution-orders.jsonl\":0,\"lab.jsonl\":2},\"lab\":{\"name\":\"$D.jsonl\"},\"figures\":{\"missing\":true},\"execution_version\":null}'"
check "the staged folder and files are handed to research's uid" \
  bash -c "grep -q 'chown -h 10040:10040 .*qd-rehearsal\\..*/lab.jsonl' '$T/docker.log'"
check "research's rehearsal runs on its release, by date" \
  grep -q "compose .*run --rm --no-deps --name qd-research-rehearsal job --data /data/research/in --out /data/research/reports rehearsal --date $D" "$STUB_LOG"
rm -rf "$T"

# market-data's real range rule (STUB_MD_TODAY: its UTC date at the last refresh, which lags the clock by up to six
# hours): coverage from ten days before it, 503 for a range that starts earlier.
addd() { jq -nr --arg d "$1" --argjson n "$2" '$d | strptime("%Y-%m-%d") | mktime + $n * 86400 | strftime("%Y-%m-%d")'; }
for late in 1 6 12; do
  for lag in 0 1; do
    setup; utc=$(addd "$D" "$late"); export STUB_UTC_TODAY="$utc" STUB_MD_TODAY; STUB_MD_TODAY=$(addd "$utc" "-$lag")
    export STUB_NY_NOW="$utc 1200"; unset STUB_CURL_ANSWER
    want=$(addd "$utc" -9)   # the later of D-10 and UTC today-9 is always the second on or after D
    run "$LAB" "$D"
    check "an evening $late day(s) late (market-data refreshed $lag day(s) ago): its window is served, from $want" \
      bash -c "test $rc = 0 && test \"\$(jq -r .start '$STAGE/calendar.json')\" = $want"
    rm -rf "$T"
  done
done
setup; utc=$(addd "$D" 1); export STUB_UTC_TODAY="$utc" STUB_MD_TODAY="$utc"
check "the old window (ten days before the date) is refused by market-data a day later" bash -c "
  printf 'url = \"http://172.30.0.21:8081/calendar?start=2026-12-11&end=2026-12-28\"\n' | curl -K - | tail -1 | grep -qx 503"
rm -rf "$T"

# The owner's calendar records.
setup; utc=$(addd "$D" 12); export STUB_UTC_TODAY="$utc" STUB_MD_TODAY="$utc" STUB_NY_NOW="$utc 1200"
unset STUB_CURL_ANSWER
rm "$QD_ROOT/options-clone/journal/options_clone.jsonl"   # not needed for this record
SUDO_USER=label-of-owner run --calendar-unavailable "$D"
check "--calendar-unavailable: market-data's 503 is real, no archive covers it: the manifest alone, by owner (never a login) and when" \
  bash -c "test $rc = 0 && test \"\$(ls '$STAGE')\" = manifest.json \
    && jq -e '.counts == {} and .calendar.unavailable == true and .calendar.by == \"owner\" and (.calendar.at | endswith(\"Z\")) and (.lab | not)' '$STAGE/manifest.json' >/dev/null \
    && ! grep -rq label-of-owner '$STAGE' '$T/out' \
    && grep -q 'calendar?start=$D&end=$D' '$STUB_PAGES.argv'"
rm -rf "$T"

for transient in CALENDAR_UNAVAILABLE NOT_SERVING REST_429; do
  setup; utc=$(addd "$D" 12); export STUB_UTC_TODAY="$utc" STUB_MD_TODAY="$utc" STUB_NY_NOW="$utc 1200" STUB_MD_503="$transient"
  unset STUB_CURL_ANSWER
  run --calendar-unavailable "$D"
  check "--calendar-unavailable while market-data answers 503 $transient: exit 2, retry later, nothing staged" \
    bash -c "test $rc = 2 && test ! -e '$STAGE' && grep -q 'retry later' '$T/out'"
  unset STUB_MD_503; rm -rf "$T"
done

setup; utc=$(addd "$D" 12); export STUB_UTC_TODAY="$utc" STUB_NY_NOW="$utc 1200"
export STUB_CURL_ANSWER='{"error":{"codes":["CALENDAR_NOT_COVERED"],"detail":""}}'$'\n'503
run --calendar-unavailable "$D"
check "--calendar-unavailable when market-data does not serve today's window either: exit 2, retry later" \
  bash -c "test $rc = 2 && test ! -e '$STAGE' && grep -q 'retry later' '$T/out'"
rm -rf "$T"

setup; utc=$(addd "$D" 1); export STUB_UTC_TODAY="$utc" STUB_MD_TODAY="$utc" STUB_NY_NOW="$utc 1200"; unset STUB_CURL_ANSWER
run --calendar-unavailable "$D"
check "--calendar-unavailable while market-data still serves the day: exit 2, nothing staged" \
  bash -c "test $rc = 2 && test ! -e '$STAGE' && grep -q 'not 503' '$T/out'"
rm -rf "$T"

setup; utc=$(addd "$D" 12); export STUB_UTC_TODAY="$utc" STUB_MD_TODAY="$utc" STUB_NY_NOW="$utc 1200"; unset STUB_CURL_ANSWER
mkdir -p "$QD_ROOT/research/research/reports/rehearsal/options_clone/calendars"
echo '{"start":"2026-12-11","end":"2026-12-28"}' > "$QD_ROOT/research/research/reports/rehearsal/options_clone/calendars/2026-12-18.json"
run --calendar-unavailable "$D"
check "--calendar-unavailable for a day an archived window covers: exit 2, nothing staged" \
  bash -c "test $rc = 2 && test ! -e '$STAGE' && grep -q 'covers $D' '$T/out'"
rm -rf "$T"

setup; export STUB_NY_NOW="2026-12-28 1200"; run --calendar-unavailable 2026-12-26
check "--calendar-unavailable for a Saturday: exit 2" bash -c "test $rc = 2 && grep -q 'Saturday or a Sunday' '$T/out'"
rm -rf "$T"

setup; run --calendar-conflict "$D"
check "--calendar-conflict: today's fresh calendar alone and the manifest, with who and when" \
  bash -c "test $rc = 0 && test \"\$(ls '$STAGE' | tr '\n' ' ')\" = 'calendar.json manifest.json ' \
    && jq -e '.counts == {\"calendar.json\": 1} and .calendar.conflict == true and (.lab | not)' '$STAGE/manifest.json' >/dev/null"
rm -rf "$T"

RESULT="srv/research/research/reports/rehearsal/options_clone/$D.json"
for pair in 0:pass:PASS 1:fail:FAIL 3:insufficient:INSUFFICIENT 7:closed:CLOSED; do
  IFS=: read -r code v word <<<"$pair"
  setup; export STUB_RUN_RC=$code STUB_RUN_WRITES="$T/$RESULT={\"verdict\":\"$v\"}"; run "$LAB" "$D"
  check "research exits $code with a '$v' result: qd-rehearsal exits $code and says $word" \
    bash -c "test $rc = $code && grep -q '$D: $word' '$T/out' && ! grep -q 'ERROR' '$T/out'"
  rm -rf "$T"
done
for pair in 1: 3: 7: 1:pass 0:fail 7:pass 2: 4: 5: 6: 125:; do
  IFS=: read -r code v <<<"$pair"
  setup; export STUB_RUN_RC=$code
  [[ -z "$v" ]] || export STUB_RUN_WRITES="$T/$RESULT={\"verdict\":\"$v\"}"
  run "$LAB" "$D"
  with=""; [[ -z "$v" ]] || with=" with a $v result"
  check "research exits $code$with: no verdict printed, ERROR: exit $code" \
    bash -c "test $rc = $code && grep -q 'ERROR: exit $code, no verdict' '$T/out' && ! grep -qE ': (PASS|FAIL|INSUFFICIENT)' '$T/out'"
  rm -rf "$T"
done

# A day with a paper arming (env paper) is QD-EXP-0004's: research's `armed` command, its own result file and exits.
PAPER_ARM='{"schema":"quantdesk/control@1","type":"arm","account_ref":"acct-x","env":"paper","budgets":[{"engine":"options_clone","usd":7}],"per_trade_max_loss_usd":1,"per_day_max_loss_usd":2,"per_week_max_loss_usd":3,"max_positions":1,"max_gross_usd":9,"issued_at":"2026-12-21T14:00:00Z","expires_at":"2026-12-21T21:30:00Z","actor":"owner"}'
ARMED_RESULT="srv/research/research/reports/armed/options_clone/$D.json"
for pair in 0:pass:PASS 1:fail:FAIL 3:insufficient:INSUFFICIENT 8:not_armed:NOT_ARMED 7:closed:CLOSED; do
  IFS=: read -r code v word <<<"$pair"
  setup; echo "$PAPER_ARM" >> "$QD_ROOT/execution/journal/execution.jsonl"
  export STUB_RUN_RC=$code STUB_RUN_WRITES="$T/$ARMED_RESULT={\"verdict\":\"$v\"}"; run "$LAB" "$D"
  check "a paper-armed day runs research's armed command; exit $code with a '$v' result says $word" \
    bash -c "test $rc = $code && grep -q '$D: $word' '$T/out' && ! grep -q 'ERROR' '$T/out' \
      && grep -q 'armed --date $D' '$STUB_LOG' && ! grep -qE ' rehearsal --date [0-9-]+$' '$STUB_LOG'"
  rm -rf "$T"
done
for pair in 8: 7: 0:fail 8:pass 7:pass 3:pass 2: 4: 6:; do
  IFS=: read -r code v <<<"$pair"
  setup; echo "$PAPER_ARM" >> "$QD_ROOT/execution/journal/execution.jsonl"; export STUB_RUN_RC=$code
  [[ -z "$v" ]] || export STUB_RUN_WRITES="$T/$ARMED_RESULT={\"verdict\":\"$v\"}"
  run "$LAB" "$D"
  check "armed: research exits $code${v:+ with a $v result}: no verdict printed, ERROR: exit $code" \
    bash -c "test $rc = $code && grep -q 'ERROR: exit $code, no verdict' '$T/out' && ! grep -qE ': (PASS|FAIL|INSUFFICIENT|NOT_ARMED|CLOSED)' '$T/out'"
  rm -rf "$T"
done
setup; echo "${PAPER_ARM/paper/live}" >> "$QD_ROOT/execution/journal/execution.jsonl"; export STUB_RUN_RC=0 STUB_RUN_WRITES="$T/$RESULT={\"verdict\":\"pass\"}"
run "$LAB" "$D"
check "an arming under env live is not QD-EXP-0004's: the disarmed rehearsal runs" \
  bash -c "test $rc = 0 && grep -q ' rehearsal --date $D' '$STUB_LOG' && ! grep -q 'armed --date' '$STUB_LOG'"
rm -rf "$T"
# QD-EXP-0003's closing report on a paper-armed day: research's `rehearsal --close-only` first, once, then `armed`
REH_DIR="srv/research/research/reports/rehearsal/options_clone"
setup; echo "$PAPER_ARM" >> "$QD_ROOT/execution/journal/execution.jsonl"
export STUB_CLOSE_RC=7 STUB_CLOSE_WRITES="$T/$REH_DIR/$D.json={\"verdict\":\"closed\",\"experiment_state\":\"closed\"}"
export STUB_RUN_RC=0 STUB_RUN_WRITES="$T/$ARMED_RESULT={\"verdict\":\"pass\"}"; run "$LAB" "$D"
check "a paper-armed day with no QD-EXP-0003 closing report: rehearsal --close-only writes it (exit 7), then armed" \
  bash -c "test $rc = 0 && grep -q 'rehearsal --date $D --close-only' '$STUB_LOG' && grep -q 'armed --date $D' '$STUB_LOG' \
    && test \"\$(grep -n 'close-only' '$STUB_LOG' | cut -d: -f1)\" -lt \"\$(grep -n 'armed --date' '$STUB_LOG' | cut -d: -f1)\" \
    && grep -q 'QD-EXP-0003 is closed' '$T/out' && grep -q '$D: PASS' '$T/out'"
rm -rf "$T"
setup; echo "$PAPER_ARM" >> "$QD_ROOT/execution/journal/execution.jsonl"; mkdir -p "$T/$REH_DIR"
echo '{"verdict":"closed","experiment_state":"closed"}' > "$T/$REH_DIR/2026-12-18.json"
export STUB_RUN_RC=0 STUB_RUN_WRITES="$T/$ARMED_RESULT={\"verdict\":\"pass\"}"; run "$LAB" "$D"
check "QD-EXP-0003's closing report already written: no second close, armed runs" \
  bash -c "test $rc = 0 && ! grep -q 'close-only' '$STUB_LOG' && grep -q 'armed --date $D' '$STUB_LOG'"
rm -rf "$T"
setup; echo "$PAPER_ARM" >> "$QD_ROOT/execution/journal/execution.jsonl"; export STUB_CLOSE_RC=2
export STUB_RUN_RC=0 STUB_RUN_WRITES="$T/$ARMED_RESULT={\"verdict\":\"pass\"}"; run "$LAB" "$D"
check "before QD-EXP-0003's superseded_from (close-only refuses, 2): nothing closed, armed runs" \
  bash -c "test $rc = 0 && grep -q 'does not close' '$T/out' && grep -q '$D: PASS' '$T/out'"
rm -rf "$T"
setup; echo "$PAPER_ARM" >> "$QD_ROOT/execution/journal/execution.jsonl"; export STUB_CLOSE_RC=4 STUB_RUN_RC=0; run "$LAB" "$D"
check "the closing run fails (4): ERROR, exit 4, armed not run" \
  bash -c "test $rc = 4 && grep -q 'ERROR' '$T/out' && ! grep -q 'armed --date' '$STUB_LOG'"
rm -rf "$T"
# After QD-EXP-0003 closes, every full session is QD-EXP-0004's: a day with no paper arming is its not_armed (exit 8)
setup; export STUB_CLOSE_RC=7 STUB_CLOSE_WRITES="$T/$REH_DIR/$D.json={\"verdict\":\"closed\",\"experiment_state\":\"closed\"}"
export STUB_RUN_RC=8 STUB_RUN_WRITES="$T/$ARMED_RESULT={\"verdict\":\"not_armed\"}"; run "$LAB" "$D"
check "a day with no paper arming that closes QD-EXP-0003: armed runs after it, not_armed, exit 8" \
  bash -c "test $rc = 8 && grep -q 'close-only' '$STUB_LOG' && grep -q 'armed --date $D' '$STUB_LOG' \
    && ! grep -qE ' rehearsal --date [0-9-]+$' '$STUB_LOG' && grep -q '$D: NOT_ARMED' '$T/out'"
rm -rf "$T"
setup; mkdir -p "$T/$REH_DIR"; echo '{"verdict":"closed","experiment_state":"closed"}' > "$T/$REH_DIR/2026-12-18.json"
export STUB_RUN_RC=8 STUB_RUN_WRITES="$T/$ARMED_RESULT={\"verdict\":\"not_armed\"}"; run "$LAB" "$D"
check "QD-EXP-0003 already closed, no paper arming: armed (never rehearsal), not_armed, exit 8" \
  bash -c "test $rc = 8 && ! grep -q 'close-only' '$STUB_LOG' && grep -q 'armed --date $D' '$STUB_LOG' \
    && ! grep -qE ' rehearsal --date [0-9-]+$' '$STUB_LOG'"
rm -rf "$T"
setup; export STUB_CLOSE_RC=2 STUB_RUN_RC=0 STUB_RUN_WRITES="$T/$RESULT={\"verdict\":\"pass\"}"; run "$LAB" "$D"
check "before QD-EXP-0003 closes, a day with no paper arming: close-only refuses (2), rehearsal scores it" \
  bash -c "test $rc = 0 && grep -q 'close-only' '$STUB_LOG' && grep -qE ' rehearsal --date $D$' '$STUB_LOG' && ! grep -q 'armed --date' '$STUB_LOG'"
rm -rf "$T"

# The record a day is scored under is named by the day: up to Sunday 27 December QD-EXP-0004, from Monday 28 December
# QD-EXP-0005 (research refuses, exit 2, while that one is not accepted: no line may promise a score). And no PASS says
# that a held exit was judged.
WAS_D="$D"
for pair in 2026-12-23:QD-EXP-0004:QD-EXP-0005 2026-12-28:QD-EXP-0005:QD-EXP-0004; do
  IFS=: read -r D record other <<<"$pair"
  on() {   # a session of $D: its calendar, and with "armed" its paper arming, else QD-EXP-0003's closing report
    setup
    CAL=$(jq -c --arg d "$D" '.sessions |= (map(select(.date != $d)) + [{date: $d, open: ($d + "T09:30:00-05:00"),
      close: ($d + "T16:00:00-05:00"), half_day: false}] | sort_by(.date)) | .start = $d' <<<"$CAL")
    export STUB_CURL_ANSWER="$CAL"$'\n'200 STUB_RUN_RC="$2"
    DAY_RESULT="srv/research/research/reports/armed/options_clone/$D.json"
    if [[ "$1" == armed ]]; then echo "${PAPER_ARM//2026-12-21/$D}" >> "$QD_ROOT/execution/journal/execution.jsonl"; fi
    printf '%s\n' "{\"ts\":\"${D}T14:25:00+00:00\",\"event\":\"armed\"}" \
      "{\"ts\":\"${D}T21:05:00+00:00\",\"event\":\"session_end\"}" > "$QD_ROOT/options-clone/journal/options_clone.jsonl"
    mkdir -p "$T/$REH_DIR"
    [[ "$1" == armed ]] || echo '{"verdict":"closed","experiment_state":"closed"}' > "$T/$REH_DIR/2026-12-18.json"
    [[ -z "$3" ]] || export STUB_RUN_WRITES="$T/$DAY_RESULT={\"verdict\":\"$3\"}"
    run "$LAB" "$D"
  }
  for how in armed closed; do
    on "$how" 0 pass
    check "$D ($how): the day's record is $record, and PASS says what was not judged" \
      bash -c "test $rc = 0 && grep -q '$D belongs to $record' '$T/out' && ! grep -q '$other' '$T/out' \
        && grep -q '$D: PASS.*not judged: how long an exit was held' '$T/out'"
    rm -rf "$T"
    on "$how" 2 ""
    check "$D ($how): research refuses the day (2): $record is named, no score is promised, no verdict" \
      bash -c "test $rc = 2 && grep -q '$D belongs to $record.*refuses it while that record is not accepted' '$T/out' \
        && grep -q 'ERROR: exit 2, no verdict' '$T/out' && ! grep -qE 'scores (it|$D)|PASS' '$T/out'"
    rm -rf "$T"
  done
  on armed 7 closed
  check "$D: a closing report names $record" \
    bash -c "test $rc = 7 && grep -q '$D: CLOSED. $record is superseded' '$T/out' && ! grep -q '$other' '$T/out'"
  rm -rf "$T"
done
D="$WAS_D"
setup; export STUB_RUN_RC=0 STUB_RUN_WRITES="$T/$RESULT={\"verdict\":\"pass\"}"; run "$LAB" "$D"
check "a disarmed day's PASS says what was not judged too" \
  bash -c "test $rc = 0 && grep -q '$D: PASS.*not judged: how long an exit was held' '$T/out'"
rm -rf "$T"

setup; echo "$PAPER_ARM" >> "$QD_ROOT/execution/journal/execution.jsonl"; mkdir -p "$(dirname "$T/$ARMED_RESULT")"; echo '{}' > "$T/$ARMED_RESULT"
run "$LAB" "$D"
check "a paper-armed day already scored: exit 2, nothing run" bash -c "test $rc = 2 && ! grep -q 'armed --date' '$STUB_LOG'"
rm -rf "$T"

setup; export STUB_NY_NOW="$D 1629"; run "$LAB" "$D"
check "the day itself before 16:30 New York: exit 2, nothing staged, nothing run" \
  bash -c "test $rc = 2 && test ! -e '$STAGE' && ! grep -q compose '$STUB_LOG' && grep -q '16:30' '$T/out'"
rm -rf "$T"

setup; export STUB_NY_NOW="2026-12-20 2200"; run "$LAB" "$D"
check "a day after today: exit 2, nothing staged" bash -c "test $rc = 2 && test ! -e '$STAGE'"
rm -rf "$T"

setup; export STUB_NY_NOW="$D 1630"; run "$LAB" "$D"
check "the day itself at 16:30 New York: staged and scored" bash -c "test $rc = 0 && test -e '$STAGE/manifest.json'"
rm -rf "$T"

setup; echo '{"ts":"2026-12-18T21:05:00+00:00","event":"session_end"}' > "$QD_ROOT/options-clone/journal/options_clone.jsonl"
run "$LAB" "$D"
check "today with no session_end row in the clone's journal: exit 2, nothing staged" \
  bash -c "test $rc = 2 && test ! -e '$STAGE' && grep -q 'no session_end' '$T/out'"
rm -rf "$T"

for how in paper no-paper; do
  setup; export STUB_NY_NOW="2026-12-22 1800" STUB_UTC_TODAY=2026-12-22
  echo '{"ts":"2026-12-21T14:25:00+00:00","event":"armed"}' > "$QD_ROOT/options-clone/journal/options_clone.jsonl"
  if [[ $how == paper ]]; then run "$LAB" "$D"; else run --no-paper-file "$D"; fi
  check "a past day ($how) the clone never ended: staged, research runs and scores it" \
    bash -c "test $rc = 0 && test -e '$STAGE/manifest.json' && test -e '$STAGE/clone-journal.jsonl' \
      && grep -q 'clone_not_ended' '$T/out' && grep -q compose '$STUB_LOG'"
  rm -rf "$T"
done

setup; mkdir -p "$T/elsewhere" "$QD_ROOT/research/research/in/rehearsal/options_clone"
ln -s "$T/elsewhere" "$STAGE"; run "$LAB" "$D"
check "a planted symbolic link at the staging folder: exit 2, nothing written through it" \
  bash -c "test $rc = 2 && test -z \"\$(ls -A '$T/elsewhere')\" && grep -q 'symbolic link' '$T/out'"
rm -rf "$T"

setup; mkdir -p "$T/elsewhere" "$QD_ROOT/research/research/in"
ln -s "$T/elsewhere" "$QD_ROOT/research/research/in/rehearsal"; run "$LAB" "$D"
check "a planted symbolic link on the way: exit 2, nothing written through it" \
  bash -c "test $rc = 2 && test -z \"\$(ls -A '$T/elsewhere')\""
rm -rf "$T"

setup; run "$LAB" "$D"; echo stale > "$STAGE/stale.txt"; run "$LAB" "$D"
check "a second staging replaces the first whole, and leaves no temporary folder" \
  bash -c "test $rc = 0 && test ! -e '$STAGE/stale.txt' && test -e '$STAGE/manifest.json' && test -z \"\$(ls -A '$QD_ROOT' | grep qd-rehearsal)\""
rm -rf "$T"

# An empty journal is its own case, never pipefail's silent 1 (1 is FAIL): the clone's (a past day: never ended) is
# staged and research scores it insufficient; execution's always starts with its genesis disarm, so empty refuses.
setup; utc=$(addd "$D" 1); export STUB_UTC_TODAY="$utc" STUB_MD_TODAY="$utc" STUB_NY_NOW="$utc 1200"; unset STUB_CURL_ANSWER
: > "$QD_ROOT/options-clone/journal/options_clone.jsonl"; run "$LAB" "$D"
check "an empty clone journal of a past day: staged, logged as empty, exit 0 (research: clone_not_ended)" \
  bash -c "test $rc = 0 && test -f '$STAGE/clone-journal.jsonl' && grep -q \"the clone's journal is empty\" '$T/out'"
rm -rf "$T"
setup; : > "$QD_ROOT/execution/journal/execution.jsonl"; run "$LAB" "$D"
check "an empty execution journal: refused (exit 2, never 1), named, nothing staged" \
  bash -c "test $rc = 2 && test ! -e '$STAGE' && grep -q \"execution's journal is empty\" '$T/out'"
rm -rf "$T"

setup; printf '%s\n' '{not json' '{"event":"after"}' >> "$QD_ROOT/execution/journal/execution.jsonl"; run "$LAB" "$D"
check "a failed staging leaves nothing: no staging folder, no temporary folder" \
  bash -c "test $rc = 2 && test ! -e '$STAGE' && test -z \"\$(ls -A '$QD_ROOT' | grep qd-rehearsal)\""
rm -rf "$T"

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

setup; SUDO_USER=label-of-owner run --no-paper-file "$D"
check "--no-paper-file: no paper file staged, by owner (never a login) and the time in the manifest, research runs" bash -c "
  test $rc = 0 && test ! -e '$STAGE/lab.jsonl' && ! grep -rq label-of-owner '$STAGE' '$T/out' \
  && jq -e '.lab.missing == true and .lab.by == \"owner\" and (.lab.at | test(\"Z\$\")) and (.counts | has(\"lab.jsonl\") | not)' '$STAGE/manifest.json' >/dev/null \
  && grep -q 'rehearsal --date $D' '$STUB_LOG'"
rm -rf "$T"

setup; export STUB_NY_NOW="2026-12-24 1800"
echo '{"ts":"2026-12-24T18:05:00+00:00","event":"session_end"}' >> "$QD_ROOT/options-clone/journal/options_clone.jsonl"
run --no-paper-file 2026-12-24   # a half day: the clone ended it, the calendar does not call it full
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

setup; printf '%s\n' '{not json' '{"event":"after"}' >> "$QD_ROOT/execution/journal/execution.jsonl"; run "$LAB" "$D"
check "a torn line in execution's journal that is not the last: exit 2, research not run" bash -c "test $rc = 2 \
  && ! grep -q 'qd-research-rehearsal' '$STUB_LOG' && test ! -e '$STAGE/execution-control.jsonl' && grep -q 'line 5, not the last' '$T/out'"
rm -rf "$T"

setup; printf '%s' '{"schema":"quantdesk/control@1","type":"disa' >> "$QD_ROOT/execution/journal/execution.jsonl"; run "$LAB" "$D"
check "a torn last line in execution's journal (no newline): skipped, staged, research runs" bash -c "test $rc = 0 \
  && test \"\$(wc -l < '$STAGE/execution-control.jsonl' | tr -d ' ')\" = 2 && grep -q 'torn line (line 5): skipped' '$T/out' \
  && grep -q 'qd-research-rehearsal' '$STUB_LOG'"
rm -rf "$T"

setup; echo '{"ts":"2026-12-21T21:06:00+00:0' >> "$QD_ROOT/options-clone/journal/options_clone.jsonl"; run "$LAB" "$D"
check "a torn last line in the clone's journal: skipped, the rest staged, session_end found" bash -c "test $rc = 0 \
  && test \"\$(grep -c . '$STAGE/clone-journal.jsonl')\" = 2 && ! grep -q '21:06' '$STAGE/clone-journal.jsonl'"
rm -rf "$T"

setup; { echo '{"ts":"2026-12-21T14:25:00+00:00","event":"armed"}'; echo '{torn'; echo '{"ts":"2026-12-21T21:05:00+00:00","event":"session_end"}'; } \
  > "$QD_ROOT/options-clone/journal/options_clone.jsonl"; run "$LAB" "$D"
check "a torn line in the clone's journal that is not the last: exit 2, nothing staged" bash -c "test $rc = 2 \
  && test ! -e '$STAGE' && grep -q 'not the last' '$T/out'"
rm -rf "$T"

# The owner's figures (QD-EXP-0004 R6): hashed and compared here, never staged.
FIG='{"nonce":"'"$(printf '%064d' 7)"'","arm":{"budgets":{"options_clone":7},"per_trade_max_loss_usd":1,"per_day_max_loss_usd":2,"per_week_max_loss_usd":3,"max_positions":1,"max_gross_usd":9},"paper_balance_usd":5}'
ARM_D='{"schema":"quantdesk/control@1","type":"arm","account_ref":"acct-x","env":"paper","budgets":[{"engine":"options_clone","usd":7}],"per_trade_max_loss_usd":1,"per_day_max_loss_usd":2,"per_week_max_loss_usd":3,"max_positions":1,"max_gross_usd":9,"issued_at":"2026-12-21T14:00:00Z","expires_at":"2026-12-21T21:30:00Z","actor":"owner"}'
armday() { echo "$ARM_D" >> "$QD_ROOT/execution/journal/execution.jsonl"; }   # the session's own arming; 18 Dec's is not compared
setup; armday; mkdir -p "$QD_ROOT/policy"; printf '%s\n' "$FIG" > "$QD_ROOT/policy/paper-figures.json"; run "$LAB" "$D"
sum=$(sha256sum "$QD_ROOT/policy/paper-figures.json" | cut -d' ' -f1)
check "the owner's figures: the manifest holds their sha256 and one boolean per field, never a figure" bash -c "test $rc = 0 \
  && jq -e --arg h '$sum' '.figures.sha256 == \$h and (.figures.armings | length) == 1
       and (.figures.armings[0].equal | to_entries | all(.value == true)) and (.figures.armings[0].equal | length) == 6' '$STAGE/manifest.json' >/dev/null \
  && ! grep -rqE '\"(usd|per_trade_max_loss_usd)\":[0-9]|paper_balance|$(printf '%064d' 7)' '$STAGE'"
rm -rf "$T"

setup; armday; mkdir -p "$QD_ROOT/policy"; printf '%s\n' "${FIG/\"max_positions\":1/\"max_positions\":2}" > "$QD_ROOT/policy/paper-figures.json"; run "$LAB" "$D"
check "an arming that differs from the owner's figures: that field's boolean is false" bash -c "test $rc = 0 \
  && jq -e '.figures.armings[0].equal.max_positions == false and .figures.armings[0].equal.max_gross_usd == true' '$STAGE/manifest.json' >/dev/null"
rm -rf "$T"

setup; armday; mkdir -p "$QD_ROOT/policy"; jq -c '.arm.budgets = [{engine: "options_clone", usd: 7.0}]' <<<"$FIG" > "$QD_ROOT/policy/paper-figures.json"; run "$LAB" "$D"
check "budgets written as the arm form's array, a usd as 7.0: equal, every boolean true" bash -c "test $rc = 0 \
  && grep -q 'engine' '$QD_ROOT/policy/paper-figures.json' \
  && jq -e '.figures.armings[0].equal | to_entries | all(.value == true)' '$STAGE/manifest.json' >/dev/null"
rm -rf "$T"

setup; mkdir -p "$QD_ROOT/policy"; echo '{"arm":{}}' > "$QD_ROOT/policy/paper-figures.json"; run "$LAB" "$D"
check "a figures file with no nonce: recorded unreadable, no hash staged" bash -c "test $rc = 0 \
  && jq -e '.figures == {\"unreadable\":true}' '$STAGE/manifest.json' >/dev/null"
rm -rf "$T"

# QD-EXP-0004's inputs: field-filtered order events, intents and both desks' plans, each source hashed.
setup
{
  echo '{"schema":"quantdesk/order_event@1","event":"fill","seq":7,"intent_id":"i1","engine":"options_clone","account_ref":"acct-x","client_order_id":"c1","broker_order_id":"b1","broker_status":"filled","qty_filled":1,"avg_price":1.5,"reason_code":null,"raw":"{\"filled_at\":\"2026-12-21T15:04:01.5Z\",\"symbol\":\"SYMX\"}","ts":"2026-12-21T15:04:03Z"}'
  echo '{"schema":"quantdesk/order_event@1","event":"fill","seq":8,"intent_id":"i2","engine":"options_clone","account_ref":"acct-x","client_order_id":"c2","broker_order_id":"b2","broker_status":"filled","qty_filled":1,"avg_price":1.5,"reason_code":null,"raw":"not json","ts":"2026-12-21T15:06:03Z"}'
  echo '{"schema":"quantdesk/order_event@1","event":"rejected","seq":9,"intent_id":"i3","engine":"options_clone","account_ref":"acct-x","client_order_id":null,"broker_order_id":null,"broker_status":null,"qty_filled":null,"avg_price":null,"reason_code":"MAX_POSITIONS","reason_codes":["MAX_POSITIONS","LATCH_DAY"],"raw":null,"ts":"2026-12-21T15:08:00Z"}'
  echo '{"schema":"quantdesk/order_event@1","event":"fill","seq":1,"intent_id":"i0","engine":"options_clone","account_ref":"acct-x","client_order_id":"c0","broker_order_id":"b0","broker_status":"filled","qty_filled":1,"avg_price":1.5,"reason_code":null,"raw":null,"ts":"2026-12-18T15:00:00Z"}'
  echo '{"schema":"quantdesk/intent@1","intent_id":"i1","engine":"options_clone","account_ref":"acct-x","asset_class":"option","symbol":"SYMX","occ":"SYMX261221C00001000","side":"buy","kind":"entry","risk":{"max_loss_usd":5},"reason_code":"ENTRY","created_at":"2026-12-21T15:04:00Z"}'
  # the New York day, not the UTC date: 22:00 New York on the 21st is the 22nd in UTC (staged); 22:00 on the 20th is
  # the 21st in UTC (not staged)
  echo '{"schema":"quantdesk/order_event@1","event":"cancel_confirmed","seq":10,"intent_id":"i1","engine":"options_clone","account_ref":"acct-x","client_order_id":"c1","broker_order_id":"b1","broker_status":"canceled","qty_filled":0,"avg_price":null,"reason_code":null,"raw":null,"ts":"2026-12-22T03:00:00.250000+00:00"}'
  echo '{"schema":"quantdesk/order_event@1","event":"cancel_confirmed","seq":2,"intent_id":"i0","engine":"options_clone","account_ref":"acct-x","client_order_id":"c0","broker_order_id":"b0","broker_status":"canceled","qty_filled":0,"avg_price":null,"reason_code":null,"raw":null,"ts":"2026-12-21T03:00:00Z"}'
} >> "$QD_ROOT/execution/journal/execution.jsonl"
mkdir -p "$QD_ROOT/options-clone/state/plans" "$T/plans"   # the paper desk's var/options/plans beside var/options/decisions
echo '{"trade_id":"2026-12-21-O-1","date":"2026-12-21","root":"R1","symbol":"SYMX261221C00001000","side":"call","setup":"s","signal_bar":"10:02","state":"closed","fill":1.5,"filled_at":"2026-12-21T10:04:03-05:00","exit_reason":"time","exit_at":"2026-12-21T10:30:00-05:00","entry_id":"i1","exit_ids":["i4"],"protect_id":"","limit":1.6}' \
  > "$QD_ROOT/options-clone/state/plans/plan_2026-12-21-O-1.json"
echo '{"trade_id":"2026-12-18-O-1","root":"R1"}' > "$QD_ROOT/options-clone/state/plans/plan_2026-12-18-O-1.json"
echo '{"trade_id":"2026-12-21-O-1","root":"R1","symbol":"SYMX","side":"call","setup":"s","signal_bar":"10:02","state":"cancelled","fill":null,"filled_at":"","exit_reason":"","exit_at":"","broker_stop":"","limit":1.6}' \
  > "$T/plans/plan_2026-12-21-O-1.json"
echo '{"bar":"10:02","root":"R1","action":"entered","word":"R1 above","event":"earnings R1","signals":[{"setup":"s","side":"call","gates":{"g":{"value":1,"note":"R1"},"spy_vs_vwap":{"value":"R1 above"},"name_vs_vwap":{"value":1},"remaining_move":{"value":2},"shock":{"value":{"paused_until":"10:30","move":"R1 3%"}},"event":{"value":"earnings R1"}},"contract_miss":{"age_s":3,"reason":"stale-quote","occ":"SYMX261221C00001000"},"reason":"g","failed":["g"],"why":{"codes":["X"],"text":"R1"},"strike":101}]}' >> "$LAB"
echo '{"bar":"10:02","root":"R1","action":"entered"}' >> "$QD_ROOT/options-clone/state/decisions/$D.jsonl"
# The clone's quote-not-usable refusals, as it logs them: the nearest contract at the chain (its age and count also in
# `why`, its codes in the miss only), the chosen contract at the last look (with `halted`), and values no scorer may be
# handed in clear: codes that are not the stale code (a ticker with an underscore and an option symbol among them) and
# ages that are not a number.
QNU='"reason":"quote-not-usable","failed":["contract"]'
{ printf '{"bar":"11:10","root":"R1","action":"signal-refused","word":"R1 above","signals":['
  printf '{"setup":"s","side":"call","contract_miss":{"reason":"quote-not-usable","expiry":"2026-12-21","modelled":true,"delta":0.5,"codes":["QUOTE_STALE"],"age_s":7.25,"candidates":3,"occ":"SYMX261221C00001000"},%s,"why":{"age_s":7.25,"candidates":3}},' "$QNU"
  printf '{"setup":"s","side":"put","contract_miss":{"reason":"quote-not-usable","codes":["QUOTE_STALE","QUOTE_LOCKED","QUOTE_STALE"],"age_s":45,"halted":true,"occ":"SYMX261221P00001000"},%s,"why":{}},' "$QNU"
  printf '{"setup":"t","side":"call","contract_miss":{"reason":"quote-not-usable","codes":["QUOTE_STALE"],"age_s":5.5,"halted":false},%s,"why":{}},' "$QNU"
  printf '{"setup":"t","side":"put","contract_miss":{"reason":"quote-not-usable","codes":null,"age_s":null,"halted":null},%s,"why":{}},' "$QNU"
  printf '{"setup":"u","side":"call","contract_miss":{"reason":"quote-not-usable","codes":["QUOTE_STALE","R1","SYMX261221C00001000",101,null,"quote_stale","X",["QUOTE_STALE"],"R1\\nQUOTE_STALE","BRK_B","SYMX_261221C00001000","FREE_TEXT_R1","QUOTE_STALE_R1","QUOTE_CROSSED","STREAM_GAP"],"age_s":2,"halted":"R1"},%s,"why":{}},' "$QNU"
  printf '{"setup":"u","side":"put","contract_miss":{"reason":"quote-not-usable","codes":"R1","age_s":2,"halted":1},%s,"why":{}},' "$QNU"
  printf '{"setup":"v","side":"call","contract_miss":{"reason":"quote-not-usable","codes":{"R1":["QUOTE_STALE"]},"age_s":2,"halted":["R1"]},%s,"why":{}},' "$QNU"
  printf '{"setup":"w","side":"call","contract_miss":{"reason":"quote-not-usable","codes":["QUOTE_STALE"],"age_s":"R1 45","halted":false},%s,"why":{}},' "$QNU"
  printf '{"setup":"w","side":"put","contract_miss":{"reason":"quote-not-usable","codes":["QUOTE_STALE"],"age_s":"45","halted":false},%s,"why":{}},' "$QNU"
  printf '{"setup":"x","side":"call","contract_miss":{"reason":"quote-not-usable","codes":["QUOTE_STALE"],"age_s":true,"halted":false},%s,"why":{}},' "$QNU"
  printf '{"setup":"x","side":"put","contract_miss":{"reason":"quote-not-usable","codes":["QUOTE_STALE"],"age_s":{"R1":45},"halted":false},%s,"why":{}},' "$QNU"
  printf '{"setup":"y","side":"call","contract_miss":{"reason":"stale-quote","age_s":["R1",45]},%s,"why":{}},' "$QNU"
  printf '{"setup":"y","side":"put","contract_miss":{"reason":"stale-quote","age_s":12.3},%s,"why":{}}' "$QNU"
  printf ']}\n'; } >> "$QD_ROOT/options-clone/state/decisions/$D.jsonl"
# health@1's version is execution's package version, the same on every build: never the build's identity
echo '{"schema":"quantdesk/health@1","service":"execution","version":"0.1.0","status":"ok"}' > "$QD_ROOT/execution/health.json"
EXEC_DIGEST="sha256:$(printf '%064d' 48)"
export STUB_EXEC_IMAGE="ghcr.io/algorythmos-ai/quantdesk-execution@$EXEC_DIGEST"   # the running container's image
cj="$QD_ROOT/options-clone/journal/options_clone.jsonl"
{ head -1 "$cj"
  echo '{"ts":"2026-12-21T14:26:00+00:00","event":"names","names":["R1"],"dropped":{"R1":"levels_bars_quality"},"note":"R1 dropped"}'
  echo '{"ts":"2026-12-21T14:27:00+00:00","event":"premarket","levels_bars_quality":{"R1":1},"spot":{"R1":101.5}}'
  echo '{"ts":"2026-12-21T15:04:00+00:00","event":"order_sent","root":"R1","symbol":"SYMX261221C00001000"}'
  tail -1 "$cj"; } > "$cj.new" && mv "$cj.new" "$cj"
export STUB_EXEC_STARTED="2026-12-21T13:00:00.123456789Z"   # execution's container started before the session's arm
echo '{"schema":"quantdesk/control@1","type":"arm","account_ref":"acct-x","env":"paper","issued_at":"2026-12-21T14:00:00Z","expires_at":"2026-12-21T21:30:00Z","actor":"owner"}' \
  >> "$QD_ROOT/execution/journal/execution.jsonl"
run "$LAB" "$D"
tok=$(jq -r '.root' "$STAGE/clone-plans.jsonl" 2>/dev/null)
check "QD-EXP-0004: every staged file's own bytes hashed, execution's orders and intents each with their own entry" \
  bash -c "test $rc = 0 \
  && for n in lab.jsonl clone-journal.jsonl clone-decisions.jsonl execution-control.jsonl execution-orders.jsonl execution-intents.jsonl; do \
       test \"\$(jq -r --arg n \$n '[.sources[] | select(.staged == \$n)] | if length == 1 then .[0].sha256 else \"none\" end' '$STAGE/manifest.json')\" \
         = \"\$(sha256sum '$STAGE'/\$n | cut -d' ' -f1)\" || exit 1; done"
check "QD-EXP-0004: a root is staged only as this run's token, the same in both desks' plans, the decision lines and the paper desk's file" \
  bash -c "[[ '$tok' =~ ^r[0-9a-f]{16}$ ]] && ! grep -rq '\"R1\"' '$STAGE' \
  && test \"\$(jq -r .root '$STAGE/lab-plans.jsonl')\" = '$tok' \
  && grep -q '\"root\":\"$tok\"' '$STAGE/lab.jsonl' && grep -q '\"root\":\"$tok\"' '$STAGE/clone-decisions.jsonl' \
  && grep -qx '{\"bar\":\"10:04\"}' '$STAGE/lab.jsonl'"
check "the decision lines: only the fields the scorers read, so no ticker in clear" \
  bash -c "jq -se '.[-1] == {bar: \"10:02\", root: \"$tok\", action: \"entered\", signals: [{setup: \"s\", side: \"call\",
             gates: {shock: {value: {paused_until: \"10:30\"}}, event: {value: \"other\"}}, contract_miss: {age_s: 3, reason: \"stale-quote\"}, reason: \"g\", failed: [\"g\"], why: {codes: [\"X\"]}}]}' \
       '$STAGE/lab.jsonl' >/dev/null && ! sed 's/$tok//g' '$STAGE/lab.jsonl' '$STAGE/clone-decisions.jsonl' | grep -qE 'R1|SYMX|101'"
staged_miss() {   # staged_miss <n>...: the staged contract_miss of those signals of the 11:10 line, keys sorted, one a line
  local n
  for n in "$@"; do
    jq -scS --argjson n "$n" '.[-1] | select(.bar == "11:10" and .action == "signal-refused" and (.signals | length) == 13)
      | .signals[$n] | select(.reason == "quote-not-usable" and .failed == ["contract"]) | .contract_miss' \
      "$STAGE/clone-decisions.jsonl" 2>/dev/null
  done
}
check "a quote-not-usable refusal at the chain: the staged line keeps market-data's stale code and the quote's age" \
  test "$(staged_miss 0; jq -sc '.[-1].signals[0].why' "$STAGE/clone-decisions.jsonl" 2>/dev/null)" \
    = '{"age_s":7.25,"codes":["QUOTE_STALE"],"reason":"quote-not-usable"}'$'\n''{}'
check "a quote-not-usable refusal at the last look: the stale code in its place, any other code as other, the age, and halted as written (true, false, null)" \
  test "$(staged_miss 1 2 3)" = '{"age_s":45,"codes":["QUOTE_STALE","other","QUOTE_STALE"],"halted":true,"reason":"quote-not-usable"}
{"age_s":5.5,"codes":["QUOTE_STALE"],"halted":false,"reason":"quote-not-usable"}
{"age_s":null,"codes":null,"halted":null,"reason":"quote-not-usable"}'
check "a code is kept only when it is exactly QUOTE_STALE: every other element (another code, a ticker with an underscore, an option symbol, text) is staged as other in its place, never dropped; so is a code list or a halted that is not one" \
  test "$(staged_miss 4 5 6)" \
    = '{"age_s":2,"codes":["QUOTE_STALE","other","other","other","other","other","other","other","other","other","other","other","other","other","other"],"halted":"other","reason":"quote-not-usable"}
{"age_s":2,"codes":"other","halted":"other","reason":"quote-not-usable"}
{"age_s":2,"codes":"other","halted":"other","reason":"quote-not-usable"}'
check "an age is kept only when it is a number or null: text, a boolean, an object or a list is staged as other, for either reason" \
  test "$(staged_miss 7 8 9 10 11 12)" \
    = '{"age_s":"other","codes":["QUOTE_STALE"],"halted":false,"reason":"quote-not-usable"}
{"age_s":"other","codes":["QUOTE_STALE"],"halted":false,"reason":"quote-not-usable"}
{"age_s":"other","codes":["QUOTE_STALE"],"halted":false,"reason":"quote-not-usable"}
{"age_s":"other","codes":["QUOTE_STALE"],"halted":false,"reason":"quote-not-usable"}
{"age_s":"other","reason":"stale-quote"}
{"age_s":12.3,"reason":"stale-quote"}'
check "nothing of a refused quote's codes, age or halt reaches the staged line in clear" \
  test "$(sed "s/$tok//g" "$STAGE/clone-decisions.jsonl" | grep -cE 'R1|SYMX|101|BRK|FREE|CROSSED|LOCKED|GAP|quote_stale')" = 0
check "the clone's journal: only the rows and fields the scorers read, its roots as this run's tokens" \
  bash -c "jq -se 'map(.event) == [\"armed\",\"names\",\"premarket\",\"session_end\"]
             and .[1] == {ts: \"2026-12-21T14:26:00+00:00\", event: \"names\", names: [\"$tok\"], dropped: {\"$tok\": \"levels_bars_quality\"}}
             and .[2] == {ts: \"2026-12-21T14:27:00+00:00\", event: \"premarket\", levels_bars_quality: {\"$tok\": 1}}' \
       '$STAGE/clone-journal.jsonl' >/dev/null && ! sed 's/$tok//g' '$STAGE/clone-journal.jsonl' | grep -qE 'R1|SYMX|101'"
check "QD-EXP-0004: an empty field is staged as null, and execution's version is its running container's image digest" \
  bash -c "jq -se '.[0].filled_at == null and .[0].exit_reason == null and .[0].broker_stop == null' '$STAGE/lab-plans.jsonl' >/dev/null \
  && jq -se '.[0].protect_id == null' '$STAGE/clone-plans.jsonl' >/dev/null \
  && jq -e --arg v \"$EXEC_DIGEST\" '.execution_version == \$v' '$STAGE/manifest.json' >/dev/null"
rm -rf "$STAGE"; run "$LAB" "$D"
check "QD-EXP-0004: the key is drawn per run, so a root's token differs from one run to the next" \
  bash -c "test $rc = 0 && test \"\$(jq -r .root '$STAGE/clone-plans.jsonl')\" != '$tok'"
# execution restarted after the close: its health now describes another process than the session's
rm -rf "$STAGE"; export STUB_EXEC_STARTED="2026-12-21T21:40:00Z"; run "$LAB" "$D"
check "execution restarted after the session's arm: its version is unknown (null), never the evening's" \
  bash -c "test $rc = 0 && jq -e '.execution_version == null' '$STAGE/manifest.json' >/dev/null"
rm -rf "$STAGE"; export STUB_EXEC_STARTED="2026-12-21T13:00:00Z" STUB_EXEC_IMAGE="ghcr.io/algorythmos-ai/quantdesk-execution:main"
run "$LAB" "$D"
check "execution's container runs an image by tag, not by digest: its version is unknown (null)" \
  bash -c "test $rc = 0 && jq -e '.execution_version == null' '$STAGE/manifest.json' >/dev/null"
rm -rf "$STAGE"; unset STUB_EXEC_STARTED STUB_EXEC_IMAGE; run "$LAB" "$D"
check "execution's start time unreadable: its version is unknown (null)" \
  bash -c "test $rc = 0 && jq -e '.execution_version == null' '$STAGE/manifest.json' >/dev/null"
check "QD-EXP-0004's inputs: the day's order events with the broker's fill time, intents, both desks' plans, no account, raw, symbol or price" \
  bash -c "test $rc = 0 \
  && jq -se 'length == 4 and .[0].broker_filled_at == \"2026-12-21T15:04:01.5Z\" and .[1].broker_filled_at == null
             and .[2].reason_codes == [\"MAX_POSITIONS\",\"LATCH_DAY\"] and .[3].seq == 10' '$STAGE/execution-orders.jsonl' >/dev/null \
  && jq -se 'length == 1 and .[0].kind == \"entry\"' '$STAGE/execution-intents.jsonl' >/dev/null \
  && jq -se 'length == 1 and .[0].filled == true and .[0].entry_id == \"i1\" and .[0].expiry == \"2026-12-21\"' '$STAGE/clone-plans.jsonl' >/dev/null \
  && jq -se '.[0].expiry == null' '$STAGE/lab-plans.jsonl' >/dev/null \
  && jq -se '.[0].filled == false' '$STAGE/lab-plans.jsonl' >/dev/null \
  && ! grep -rqE 'acct-x|SYMX|:1\\.[56][,}]|avg_price|\"raw\"|\"limit\"' '$STAGE' \
  && jq -e '(.sources | map(.sha256 | test(\"^[0-9a-f]{64}$\")) | all) and (.sources | length) == 9' '$STAGE/manifest.json' >/dev/null"
rm -rf "$T"

setup; mkdir -p "$QD_ROOT/options-clone/state/plans"; echo '{torn' > "$QD_ROOT/options-clone/state/plans/plan_$D-O-1.json"; run "$LAB" "$D"
check "a plan file that cannot be read: exit 2, nothing staged" bash -c "test $rc = 2 && test ! -e '$STAGE'"
rm -rf "$T"

setup; mkdir -p "$QD_ROOT/options-clone/state/plans"; echo '{}' > "$T/elsewhere.json"
ln -s "$T/elsewhere.json" "$QD_ROOT/options-clone/state/plans/plan_$D-O-1.json"; run "$LAB" "$D"
check "a plan file that is a symbolic link: exit 2, nothing staged" bash -c "test $rc = 2 && test ! -e '$STAGE'"
# Files another service owns: a symbolic link at the file, or on the way to it, is refused; nothing is staged.
setup; mv "$QD_ROOT/options-clone/journal/options_clone.jsonl" "$T/cj"; ln -s "$T/cj" "$QD_ROOT/options-clone/journal/options_clone.jsonl"
run "$LAB" "$D"
check "the clone's journal is a symbolic link: exit 2, nothing staged" bash -c "test $rc = 2 && test ! -e '$STAGE' && grep -q 'symbolic link' '$T/out'"
rm -rf "$T"

setup; mv "$QD_ROOT/execution/journal" "$T/ej"; mkdir "$QD_ROOT/execution/journal"
ln -s "$T/ej/execution.jsonl" "$QD_ROOT/execution/journal/execution.jsonl"; run "$LAB" "$D"
check "execution's journal is a symbolic link: exit 2, nothing staged" bash -c "test $rc = 2 && test ! -e '$STAGE'"
rm -rf "$T"

setup; mv "$QD_ROOT/execution/journal" "$T/ej"; ln -s "$T/ej" "$QD_ROOT/execution/journal"; run "$LAB" "$D"
check "execution's journal folder is a symbolic link elsewhere: resolves outside, exit 2, nothing staged" \
  bash -c "test $rc = 2 && test ! -e '$STAGE' && grep -q 'resolves outside' '$T/out'"
rm -rf "$T"

# a file swapped for a link between the check and the copy: the copy (cp -P) is a link, and it is refused
setup; mkdir -p "$T/cpbin"
cat > "$T/cpbin/cp" <<'STUB'
#!/usr/bin/env bash
for a; do dst=$a; done
case "$dst" in */execution.jsonl) ln -s /etc/hosts "$dst"; exit 0 ;; esac
exec /bin/cp "$@"
STUB
chmod +x "$T/cpbin/cp"; PATH="$T/cpbin:$PATH" run "$LAB" "$D"
check "the journal's copy is not a regular file: exit 2, nothing staged" \
  bash -c "test $rc = 2 && test ! -e '$STAGE' && grep -q 'not a regular file' '$T/out'"
rm -rf "$T"

setup; mv "$QD_ROOT/options-clone/state/decisions/$D.jsonl" "$T/dec"; ln -s "$T/dec" "$QD_ROOT/options-clone/state/decisions/$D.jsonl"
run "$LAB" "$D"
check "the clone's decision file is a symbolic link: exit 2, nothing staged" bash -c "test $rc = 2 && test ! -e '$STAGE'"
rm -rf "$T"

setup; mkdir -p "$QD_ROOT/policy"; echo '{}' > "$T/fig"; ln -s "$T/fig" "$QD_ROOT/policy/paper-figures.json"; run "$LAB" "$D"
check "the owner's figures file is a symbolic link: exit 2, nothing staged" bash -c "test $rc = 2 && test ! -e '$STAGE'"
rm -rf "$T"

# Each journal is read once, into a root-owned snapshot: its size and sha256 logged, the snapshot removed after.
setup; run "$LAB" "$D"
check "each journal is read once into a snapshot, logged by size and sha256, and the snapshot is removed" bash -c "test $rc = 0 \
  && grep -q \"read execution.jsonl: \$(wc -c < '$QD_ROOT/execution/journal/execution.jsonl' | tr -d ' ') bytes, sha256 \$(sha256sum '$QD_ROOT/execution/journal/execution.jsonl' | cut -d' ' -f1)\" '$T/out' \
  && grep -q \"read clone-journal.jsonl: .* sha256 \$(sha256sum '$QD_ROOT/options-clone/journal/options_clone.jsonl' | cut -d' ' -f1)\" '$T/out' \
  && test -z \"\$(ls -A '$QD_ROOT' | grep qd-rehearsal)\""
rm -rf "$T"

# The ten-day edge: market-data still holds the day, though the window (nine days before the UTC date) starts after it.
setup; utc=$(addd "$D" 10); export STUB_UTC_TODAY="$utc" STUB_MD_TODAY="$utc" STUB_NY_NOW="$utc 1200"; unset STUB_CURL_ANSWER
run "$LAB" "$D"
check "the ten-day edge: the window is asked from the day itself and starts there" bash -c "test $rc = 0 \
  && grep -q 'calendar?start=$D&end=' '$STUB_PAGES.argv' && jq -e --arg d '$D' '.start == \$d' '$STAGE/calendar.json' >/dev/null"
rm -rf "$T"

setup; utc=$(addd "$D" 11); export STUB_UTC_TODAY="$utc" STUB_MD_TODAY="$utc" STUB_NY_NOW="$utc 1200"; unset STUB_CURL_ANSWER
run "$LAB" "$D"
check "a day past the edge: market-data's CALENDAR_NOT_COVERED, and the window from nine days before the UTC date" \
  bash -c "test $rc = 0 && jq -e --arg s '$(addd "$utc" -9)' '.start == \$s' '$STAGE/calendar.json' >/dev/null"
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

# The api's audit rows for arm and disarm of the day (the owner's disarms live there): action, ts (the api's own, with
# microseconds), actor kind, a disarm's reason, and an arm's record issued_at and env (the api writes issued_at to the
# second, execution journals it unchanged: research matches the two by it), read from postgres through docker exec;
# the owner's actor label and every other payload field never leave it.
setup; export STUB_PSQL_ROWS='{"action":"arm","ts":"2026-12-21T14:00:00.734512Z","actor_kind":"owner","reason":null,"issued_at":"2026-12-21T14:00:00Z","env":"paper"}
{"action":"disarm","ts":"2026-12-21T16:00:00.120000Z","actor_kind":"owner","reason":"OWNER","issued_at":null,"env":null}'
run "$LAB" "$D"
check "the api's arm and disarm audit rows of the day: action, ts, actor kind, reason, issued_at and env only" \
  bash -c "test $rc = 0 && jq -se 'length == 2 and .[0].issued_at == \"2026-12-21T14:00:00Z\" and .[0].env == \"paper\"
             and .[1] == {action: \"disarm\", ts: \"2026-12-21T16:00:00.120000Z\", actor_kind: \"owner\", reason: \"OWNER\", issued_at: null, env: null}
             and all(.[]; keys == [\"action\",\"actor_kind\",\"env\",\"issued_at\",\"reason\",\"ts\"])' '$STAGE/api-audit.jsonl' >/dev/null \
    && grep -q '{record,issued_at}' '$STUB_LOG' && grep -q '{record,env}' '$STUB_LOG' \
    && grep -q \"WHEN payload::json ->> 'via' = 'access' AND actor <> 'execution' THEN 'owner'\" '$STUB_LOG' \
    && grep -q \"WHEN payload::json ->> 'via' = 'gateway-1' AND actor = 'execution' THEN 'execution'\" '$STUB_LOG' \
    && grep -q \"ELSE 'unknown' END\" '$STUB_LOG' \
    && grep -q \"WHEN action = 'disarm' THEN payload::json #>> '{record,ts}' END\" '$STUB_LOG' \
    && grep -q \"ts::timestamptz > '2026-12-18T16:00:00-05:00'::timestamptz\" '$STUB_LOG' \
    && grep -q \"ts::timestamptz <= '2026-12-21T16:00:00-05:00'::timestamptz\" '$STUB_LOG' && ! grep -q 'substr(ts' '$STUB_LOG' \
    && jq -e '.sources | map(.staged) | index(\"api-audit.jsonl\")' '$STAGE/manifest.json' >/dev/null"
rm -rf "$T"
# a half day never ends a span: with 18 Dec a half day, 21 Dec's span opens at 17 Dec's close (fourth audit)
setup; export STUB_PSQL_ROWS='{"action":"arm","ts":"2026-12-21T14:00:00.734512Z","actor_kind":"owner","reason":null,"issued_at":"2026-12-21T14:00:00Z","env":"paper"}'
CAL=$(jq -c '.sessions |= ([{date: "2026-12-17", open: "2026-12-17T09:30:00-05:00", close: "2026-12-17T16:00:00-05:00", half_day: false}]
  + map(if .date == "2026-12-18" then .close = "2026-12-18T13:00:00-05:00" | .half_day = true else . end))' <<<"$CAL")
export STUB_CURL_ANSWER="$CAL"$'\n'200
run "$LAB" "$D"
check "a half day never ends a span: the audit window opens at the previous full session's close" \
  bash -c "test $rc = 0 && test -s '$STAGE/api-audit.jsonl' \
    && grep -q \"ts::timestamptz > '2026-12-17T16:00:00-05:00'::timestamptz\" '$STUB_LOG' \
    && ! grep -q '2026-12-18T13:00:00-05:00' '$STUB_LOG'"
rm -rf "$T"
# the window opens at the previous session's close by the staged calendar: with none in it, nothing can say when
setup; export STUB_PSQL_ROWS='{"action":"arm","ts":"2026-12-21T00:30:00Z","actor_kind":"owner","reason":null,"issued_at":"2026-12-21T00:30:00Z","env":"paper"}'
CAL=$(jq -c '.sessions |= map(select(.date != "2026-12-18"))' <<<"$CAL"); export STUB_CURL_ANSWER="$CAL"$'\n'200
run "$LAB" "$D"
check "no previous session in the staged calendar: no api-audit.jsonl staged (research reads it as missing), logged" \
  bash -c "test $rc = 0 && test ! -e '$STAGE/api-audit.jsonl' && grep -q 'previous session' '$T/out'"
rm -rf "$T"
setup; X="$QD_ROOT/execution"; mkdir -p "$X/alerts"; echo '{}' > "$X/alerts/state.json"
printf '%s\n' '{"channel":null,"code":"X","event":"page","outcome":"queued","priority":5,"proc":"serve","ts":"2026-12-21T15:00:00+00:00"}' > "$X/pages.jsonl"
CAL=$(jq -c '.sessions |= map(select(.date != "2026-12-18"))' <<<"$CAL"); export STUB_CURL_ANSWER="$CAL"$'\n'200
run "$LAB" "$D"
check "no previous session in the staged calendar: the page ledger and delivery latches have no span, staged as unreadable" \
  bash -c "test $rc = 0 && jq -e '.pages == \"unreadable\" and .deliveries.serve == \"unreadable\"' '$STAGE/execution-evidence.json' >/dev/null"
rm -rf "$T"
setup; export STUB_PSQL_ROWS='{"action":"disarm","ts":"2026-12-21T16:00:00Z","actor_kind":"owner","reason":"OWNER","issued_at":null,"env":null,"actor":"label"}'
run "$LAB" "$D"
check "an audit row with any other field: refused, nothing staged" bash -c "test $rc = 2 && test ! -e '$STAGE'"
rm -rf "$T"
# the actor as the row came in: neither execution's gateway key nor the owner's route is `unknown`, staged as such
setup; export STUB_PSQL_ROWS='{"action":"arm","ts":"2026-12-21T14:00:00.734512Z","actor_kind":"unknown","reason":null,"issued_at":"2026-12-21T14:00:00Z","env":"paper"}'
run "$LAB" "$D"
check "an audit row from any other key: staged with actor kind unknown (research never takes it for the owner's)" \
  bash -c "test $rc = 0 && jq -se 'length == 1 and .[0].actor_kind == \"unknown\"' '$STAGE/api-audit.jsonl' >/dev/null"
rm -rf "$T"
setup; export STUB_PSQL_ROWS='{"action":"arm","ts":"2026-12-21T14:00:00Z","actor_kind":"admin","reason":null,"issued_at":"2026-12-21T14:00:00Z","env":"paper"}'
run "$LAB" "$D"
check "an audit row with an actor kind outside owner, execution, unknown: refused, nothing staged" \
  bash -c "test $rc = 2 && test ! -e '$STAGE'"
rm -rf "$T"
setup; export STUB_PSQL_ROWS=''; touch "$T/psql-up"; export QD_EXECUTION_KEY_ID="x'; DROP TABLE audit; --"; run "$LAB" "$D"; unset QD_EXECUTION_KEY_ID
check "an execution key id that is not a key id: refused before any query, nothing staged" \
  bash -c "test $rc = 2 && test ! -e '$STAGE' && ! grep -q 'DROP' '$STUB_LOG'"
rm -rf "$T"
# A night the api armed by itself (the automatic paper arming): the scorer also needs the grant the arm names, whatever
# ended it, and whether the arming was taken or withdrawn, each row with its number in the chain. The query says which
# night it is (an arm by the automatic actor in the span); any other night's rows keep today's six fields.
auto_row() {   # auto_row <action> <actor kind> <seq> [<jq change>]: one staged row of such a night
  jq -nc --arg a "$1" --arg k "$2" --argjson s "$3" '{action: $a, ts: "2026-12-21T14:48:05.734512Z", actor_kind: $k,
    reason: null, issued_at: null, env: null, seq: $s, grant_seq: null, arm_seq: null, taken: null,
    account_ref: null}'" | ${4:-.}"
}
NIGHT="$(auto_row standing_grant owner 4 '.env = "paper"')
$(auto_row auto_attempt auto 9)
$(auto_row arm auto 10 '.env = "paper" | .issued_at = "2026-12-21T14:48:05Z" | .grant_seq = 4')
$(auto_row arm_taken execution 11 '.arm_seq = 10 | .taken = true')
$(auto_row auto_withdrawn auto 12 '.arm_seq = 10')
$(auto_row kill owner 13)"
setup; export STUB_PSQL_ROWS="$NIGHT"; run "$LAB" "$D"
check "a night armed by the api itself: the grant, the attempt, the take, a withdrawal and a kill are staged as they came" \
  bash -c "test $rc = 0 && diff <(jq -cS . <<<'$NIGHT') <(jq -cS . '$STAGE/api-audit.jsonl') \
    && grep -q \"WHEN actor = 'auto.standing'\" '$STUB_LOG' && grep -q \"payload::json ->> 'via' = 'auto-arm' THEN 'auto'\" '$STUB_LOG'"
rm -rf "$T"
for bad in '.grant_seq = "4"' '.taken = "yes"' '.seq = null' '.seq = 1.5' '.action = "arm_refused"' '.actor_kind = "admin"' \
           '.actor = "label"' 'del(.taken)'; do
  setup; STUB_PSQL_ROWS=$(auto_row kill owner 13 "$bad"); export STUB_PSQL_ROWS; run "$LAB" "$D"
  check "an audit row of such a night with $bad: refused, nothing staged" bash -c "test $rc = 2 && test ! -e '$STAGE'"
  rm -rf "$T"
done
setup; export STUB_PSQL_ROWS='{"action":"kill","ts":"2026-12-21T16:00:00Z","actor_kind":"owner","reason":null,"issued_at":null,"env":null}'
run "$LAB" "$D"
check "a row of any other action without its number: refused, as before" bash -c "test $rc = 2 && test ! -e '$STAGE'"
rm -rf "$T"
for bad in "x'; DROP TABLE audit; --" access gateway-1; do
  setup; export STUB_PSQL_ROWS=''; touch "$T/psql-up"; export QD_AUTO_ARM_KEY_ID="$bad"; run "$LAB" "$D"; unset QD_AUTO_ARM_KEY_ID
  check "the automatic arming's key id '$bad' (no key id, or another's): refused before any query, nothing staged" \
    bash -c "test $rc = 2 && test ! -e '$STAGE' && ! grep -q 'FROM audit' '$STUB_LOG'"
  rm -rf "$T"
done
setup; export STUB_PSQL_ROWS=''; touch "$T/psql-up"; run "$LAB" "$D"
check "postgres up, no arm or disarm that day (zero rows): an empty api-audit.jsonl staged, exit 0" \
  bash -c "test $rc = 0 && test -f '$STAGE/api-audit.jsonl' && test ! -s '$STAGE/api-audit.jsonl'"
rm -rf "$T"
setup; unset STUB_PSQL_ROWS; run "$LAB" "$D"
check "postgres not running: no api-audit.jsonl staged (research reads the owner's disarms as unknown), logged" \
  bash -c "test $rc = 0 && test ! -e '$STAGE/api-audit.jsonl' && grep -q 'audit rows could not be read' '$T/out'"
rm -rf "$T"

# R6: the api's snapshots of the day (its `snapshots` table, ingested from execution's signed POST /ingest/snapshot),
# staged as a count per `env` value only: no account, engine, figure or time leaves postgres.
setup; export STUB_PSQL_SNAP='{"env":"paper","n":412}
{"env":null,"n":3}'
run "$LAB" "$D"
check "R6: the day's snapshots staged as a count per env, nothing else" \
  bash -c "test $rc = 0 && jq -se '. == [{env: \"paper\", n: 412}, {env: null, n: 3}]' '$STAGE/api-snapshots.jsonl' >/dev/null \
    && grep -q \"doc ->> 'env'\" '$STUB_LOG' && grep -q 'America/New_York' '$STUB_LOG' \
    && jq -e '.sources | map(.staged) | index(\"api-snapshots.jsonl\")' '$STAGE/manifest.json' >/dev/null \
    && jq -e '.counts[\"api-snapshots.jsonl\"] == 2' '$STAGE/manifest.json' >/dev/null"
rm -rf "$T"
setup; export STUB_PSQL_SNAP='{"env":"paper","n":4,"account_ref":"paper-main"}'; run "$LAB" "$D"
check "R6: a snapshot row with any other field: refused, nothing staged" bash -c "test $rc = 2 && test ! -e '$STAGE'"
rm -rf "$T"
setup; export STUB_PSQL_SNAP='{"env":"paper","n":0}'; run "$LAB" "$D"
check "R6: a snapshot count that is not a positive integer: refused, nothing staged" bash -c "test $rc = 2 && test ! -e '$STAGE'"
rm -rf "$T"
setup; touch "$T/psql-up"; run "$LAB" "$D"
check "R6: postgres up, no snapshot that day: an empty api-snapshots.jsonl staged (research reads R6 as UNKNOWN)" \
  bash -c "test $rc = 0 && test -f '$STAGE/api-snapshots.jsonl' && test ! -s '$STAGE/api-snapshots.jsonl'"
rm -rf "$T"
setup; run "$LAB" "$D"
check "R6: postgres not running: no api-snapshots.jsonl staged, logged" \
  bash -c "test $rc = 0 && test ! -e '$STAGE/api-snapshots.jsonl' && grep -q 'snapshots could not be read' '$T/out'"
rm -rf "$T"

# R1-R5 (execution #47, PR 7b): the end-of-day result, the reconcile block's presence, the standing unprotected latch,
# the 09:05 pager check and the day's page ledger, each field-filtered and shape-checked; no figure, ticker or account.
setup
X="$QD_ROOT/execution"; mkdir -p "$X/eod" "$X/latches"
echo '{"code":"OK","compared":4,"date":"2026-12-21","mismatches":0,"orphans":0,"ran_at":"2026-12-21T21:45:02.1Z"}' > "$X/eod/$D.json"
echo '{"key":"2026-12-21","code":"UNPROTECTED","at":"2026-12-21T15:10:00+00:00","symbol":"SYMX"}' > "$X/latches/unprotected"
echo '{"schema":"quantdesk/pager_check@1","ny_date":"2026-12-21","ts":"2026-12-21T14:05:00Z","channels":{"telegram":"accepted","pushover":"refused"}}' > "$X/pager-check.json"
echo '{"order":"b9","qty":3}' > "$X/reconcile_block.json"
mkdir -p "$X/alerts"   # core's per-channel delivery latches (state.json); alerts-jobs absent
echo '{"pushover|latch_unprotected:2026-12-21@987654":{"firing":true,"since":"2026-12-21T15:10:02+00:00","via":"sent"},"telegram|latch_unprotected:2026-12-21@987654":{"firing":true,"since":"2026-12-21T15:10:03+00:00","via":"spooled"},"telegram|disarmed_owner:2026-12-20@987600":{"firing":true,"since":"2026-12-20T15:00:00+00:00","via":"sent"},"telegram|disarmed_latch:2026-12-17@987000":{"firing":true,"since":"2026-12-17T15:00:00+00:00","via":"sent"},"qd:channel:telegram:2026-12-21":{"firing":true},"telegram|SYMX buy:2026-12-21@1":{"firing":true,"since":"2026-12-21T15:00:00+00:00","via":"sent"}}' > "$X/alerts/state.json"
{ echo '{"channel":null,"code":"UNPROTECTED","event":"page","outcome":"queued","priority":5,"proc":"serve","ts":"2026-12-21T15:10:01+00:00"}'
  echo '{"channel":null,"code":"PAGER_OK","event":"page","outcome":"queued","priority":4,"proc":"job","ts":"2026-12-20T14:05:00+00:00"}'
  echo '{"channel":null,"code":"DISARMED_RECONCILE_MISMATCH","event":"page","outcome":"queued","priority":5,"proc":"job","ts":"2026-12-22T02:00:00.5+00:00"}'
  echo '{"channel":null,"code":"LATE","event":"page","outcome":"queued","priority":5,"proc":"job","ts":"2026-12-21T02:00:00+00:00"}'
  echo '{"channel":null,"code":"FRIDAY","event":"page","outcome":"queued","priority":5,"proc":"job","ts":"2026-12-18T20:59:00+00:00"}'
  echo '{"channel":null,"code":"NEXT","event":"page","outcome":"queued","priority":5,"proc":"job","ts":"2026-12-22T05:00:00+00:00"}'
} > "$X/pages.jsonl"
echo '{"schema":"quantdesk/order_event@1","event":"sent","seq":11,"intent_id":"i1","engine":"options_clone","account_ref":"acct-x","client_order_id":"i1-x1","broker_order_id":"b5","broker_status":"accepted","qty_filled":0,"avg_price":null,"reason_code":null,"raw":"{\"type\":\"limit\",\"limit_price\":\"1.55\",\"symbol\":\"SYMX\"}","ts":"2026-12-21T15:30:00Z"}' >> "$X/journal/execution.jsonl"
run "$LAB" "$D"
check "R1-R5: the evidence staged field-filtered, the reconcile block only as present, the span's pages only" \
  bash -c "test $rc = 0 && jq -e '. == {eod: {date: \"2026-12-21\", ran_at: \"2026-12-21T21:45:02.1Z\", compared: 4, mismatches: 0, orphans: 0, code: \"OK\", eod_previous_ran_at: null, not_flat: false},
             reconcile_block: true, latch_unprotected: {code: \"UNPROTECTED\", at: \"2026-12-21T15:10:00+00:00\"},
             pager_check: {ny_date: \"2026-12-21\", channels: {telegram: \"accepted\", pushover: \"refused\"}},
             pages: [{channel: null, code: \"UNPROTECTED\", event: \"page\", outcome: \"queued\", priority: 5, proc: \"serve\", ts: \"2026-12-21T15:10:01+00:00\"},
                     {channel: null, code: \"PAGER_OK\", event: \"page\", outcome: \"queued\", priority: 4, proc: \"job\", ts: \"2026-12-20T14:05:00+00:00\"},
                     {channel: null, code: \"DISARMED_RECONCILE_MISMATCH\", event: \"page\", outcome: \"queued\", priority: 5, proc: \"job\", ts: \"2026-12-22T02:00:00.5+00:00\"},
                     {channel: null, code: \"LATE\", event: \"page\", outcome: \"queued\", priority: 5, proc: \"job\", ts: \"2026-12-21T02:00:00+00:00\"}],
             deliveries: {serve: [{code: \"LATCH_UNPROTECTED\", channel: \"pushover\", accepted: true, ts: \"2026-12-21T15:10:02+00:00\", date: \"2026-12-21\"},
                                  {code: \"DISARMED_OWNER\", channel: \"telegram\", accepted: true, ts: \"2026-12-20T15:00:00+00:00\", date: \"2026-12-20\"},
                                  {code: \"LATCH_UNPROTECTED\", channel: \"telegram\", accepted: false, ts: \"2026-12-21T15:10:03+00:00\", date: \"2026-12-21\"}], job: null},
             journal_chain_ok: false, auto_first_night: null, auto_night: null}' \
       '$STAGE/execution-evidence.json' >/dev/null && ! grep -rqE 'SYMX|\"b9\"|\"order\"|acct-x|1\.55' '$STAGE' \
    && jq -se 'map(select(.event == \"sent\"))[0] | .order_type == \"limit\" and .broker_status == \"accepted\"' '$STAGE/execution-orders.jsonl' >/dev/null"
rm -rf "$T"
setup; run "$LAB" "$D"
check "R1-R5: none of execution's evidence files there: each null, the block absent, nothing refused" \
  bash -c "test $rc = 0 && jq -e '. == {eod: null, reconcile_block: false, latch_unprotected: null, pager_check: null, pages: null, deliveries: {serve: null, job: null}, journal_chain_ok: false, auto_first_night: null, auto_night: null}' '$STAGE/execution-evidence.json' >/dev/null"
rm -rf "$T"
setup; X="$QD_ROOT/execution"; mkdir -p "$X/eod"
echo '{"code":"OK","compared":4,"date":"2026-12-21","mismatches":"none","orphans":0,"ran_at":"2026-12-21T21:45:02Z"}' > "$X/eod/$D.json"
printf '%s\n' '{"channel":null,"code":"X","event":"page","outcome":"queued","priority":5,"proc":"serve","ts":"2026-12-21T15:00:00+00:00","text":"R1"}' > "$X/pages.jsonl"
echo 'not json' > "$X/pager-check.json"
mkdir -p "$X/alerts-jobs"; echo '["telegram|x:2026-12-21@1"]' > "$X/alerts-jobs/state.json"
run "$LAB" "$D"
check "R1-R5: an evidence file of another shape is staged as unreadable, never as its content" \
  bash -c "test $rc = 0 && jq -e '.eod == \"unreadable\" and .pages == \"unreadable\" and .pager_check == \"unreadable\" and .deliveries.job == \"unreadable\" and .deliveries.serve == null' '$STAGE/execution-evidence.json' >/dev/null \
    && ! grep -q R1 '$STAGE/execution-evidence.json'"
rm -rf "$T"
# execution's journal hash chain (core's ledger: each line's prev_sha256 is the sha256 of the line before, genesis 64
# zeros), verified on the whole snapshot: a torn last line is a break there, while the rest of staging skips it.
chain() {
  python3 -I - "$QD_ROOT/execution/journal/execution.jsonl" <<'PY'
import hashlib, json, sys
p = sys.argv[1]
prev, out = "0" * 64, []
for line in open(p, encoding="utf-8").read().splitlines():
    r = json.loads(line)
    r["prev_sha256"] = prev
    b = json.dumps(r, sort_keys=True, separators=(",", ":"))
    out.append(b)
    prev = hashlib.sha256(b.encode()).hexdigest()
open(p, "w", encoding="utf-8").write("\n".join(out) + "\n")
PY
}
setup; chain; printf '%s' '{"schema":"quantdesk/control@1","ty' >> "$QD_ROOT/execution/journal/execution.jsonl"; run "$LAB" "$D"
check "R1-R5: a torn last line breaks the chain (as core's verify_chain reports it): journal_chain_ok false, the rest staged" \
  bash -c "test $rc = 0 && jq -e '.journal_chain_ok == false' '$STAGE/execution-evidence.json' >/dev/null \
    && grep -q 'BROKEN' '$T/out' && test -s '$STAGE/execution-control.jsonl'"
rm -rf "$T"
setup; chain; run "$LAB" "$D"
check "R1-R5: execution's whole journal chains: journal_chain_ok true" \
  bash -c "test $rc = 0 && jq -e '.journal_chain_ok == true' '$STAGE/execution-evidence.json' >/dev/null"
rm -rf "$T"
setup; chain; J="$QD_ROOT/execution/journal/execution.jsonl"; sed 's/"actor":"owner"/"actor":"x"/' "$J" > "$J.e" && mv "$J.e" "$J"; run "$LAB" "$D"
check "R1-R5: an edited line breaks the chain: journal_chain_ok false, logged" \
  bash -c "test $rc = 0 && jq -e '.journal_chain_ok == false' '$STAGE/execution-evidence.json' >/dev/null && grep -q 'chain' '$T/out'"
rm -rf "$T"
setup; X="$QD_ROOT/execution"; mkdir -p "$X/latches"; ln -s /etc/hostname "$X/latches/unprotected"; run "$LAB" "$D"
check "R1-R5: an evidence file that is a symbolic link refuses, nothing staged" bash -c "test $rc = 2 && test ! -e '$STAGE'"
rm -rf "$T"

# ---- the rules of the automatic nights ----
# The order service's mark of the first automatic night (its data folder's auto-arm-first-night: state, ny_date, ts),
# staged as `auto_first_night` with its state and ts only. No file is null (no mark yet: the first night); a file that is
# there and cannot be read as one, a link included, is "unreadable", never null and never a refused evening.
# shellcheck disable=SC2317,SC2329  # called by name, through check
mark_is() {   # mark_is <json>: staged, the key there, and exactly that value
  [[ "$rc" == 0 ]] && jq -e --argjson w "$1" 'has("auto_first_night") and .auto_first_night == $w' "$STAGE/execution-evidence.json" >/dev/null
}
for state in pending passed; do
  setup; echo '{"ny_date": "2026-12-18", "state": "'$state'", "ts": "2026-12-18T21:45:02.123456+00:00"}' > "$QD_ROOT/execution/auto-arm-first-night"
  run "$LAB" "$D"
  check "the first automatic night's mark, $state: its state and ts, nothing else" \
    mark_is '{"state":"'$state'","ts":"2026-12-18T21:45:02.123456+00:00"}'
  rm -rf "$T"
done
setup; run "$LAB" "$D"
check "no mark of the first automatic night: the key is staged as null" mark_is null
rm -rf "$T"
OK_MARK='{"ny_date": "2026-12-18", "state": "passed", "ts": "2026-12-18T21:45:02+00:00"}'
for bad in '' 'not json' '[]' '"passed"' '{"state":"passed"}' "$OK_MARK $OK_MARK" "${OK_MARK/passed/done}" "${OK_MARK/\"passed\"/true}" \
           "${OK_MARK/2026-12-18T21:45:02+00:00/yesterday}" "${OK_MARK/T21:45:02+00:00/T21:45:02}" "${OK_MARK/\"ny_date\": \"2026-12-18\", /}" \
           "${OK_MARK/\"ny_date\": \"2026-12-18\"/\"ny_date\": \"2026-12-21\"}" "$OK_MARK$(printf '%4096s' '')"; do
  setup; printf '%s\n' "$bad" > "$QD_ROOT/execution/auto-arm-first-night"; run "$LAB" "$D"
  check "a mark of another shape (${bad:0:72}): unreadable, the evening goes on" mark_is '"unreadable"'
  rm -rf "$T"
done
setup; echo "$OK_MARK" > "$T/mark"; ln -s "$T/mark" "$QD_ROOT/execution/auto-arm-first-night"; run "$LAB" "$D"
check "a mark that is a symbolic link, though to a good one: unreadable, never read through" mark_is '"unreadable"'
rm -rf "$T"
setup; ln -s "$T/nowhere" "$QD_ROOT/execution/auto-arm-first-night"; run "$LAB" "$D"
check "a mark that is a dangling link: unreadable, never null" mark_is '"unreadable"'
rm -rf "$T"
setup; mkdir "$QD_ROOT/execution/auto-arm-first-night"; run "$LAB" "$D"
check "a folder where the mark should be: unreadable" mark_is '"unreadable"'
rm -rf "$T"
setup; mv "$QD_ROOT/execution" "$T/x"; ln -s "$T/x" "$QD_ROOT/execution"; run "$LAB" "$D"
check "execution's data folder is a link: whether there is a mark is not known: unreadable, never null" mark_is '"unreadable"'
rm -rf "$T"
if [[ "$(/usr/bin/id -u)" != 0 ]]; then   # root reads anything
  setup; echo "$OK_MARK" > "$QD_ROOT/execution/auto-arm-first-night"; chmod 000 "$QD_ROOT/execution/auto-arm-first-night"; run "$LAB" "$D"
  check "a mark that may not be read: unreadable" mark_is '"unreadable"'
  rm -rf "$T"
  setup; chmod 0311 "$QD_ROOT/execution"; run "$LAB" "$D"
  check "execution's data folder cannot be listed: unreadable, never null" mark_is '"unreadable"'
  chmod 0755 "$QD_ROOT/execution"; rm -rf "$T"
fi
# The order service's record of the night's own automatic arming (its data folder's auto-arm-night), staged as `auto_night`
# with ny_date, status, issued_at and capped only. `capped` is a real true or false, or null: a record without it never
# says that the night was capped. No file is null; one that is there and cannot be read as a record is "unreadable".
# shellcheck disable=SC2317,SC2329  # called by name, through check
night_is() {   # night_is <json>: staged, the key there, and exactly that value
  [[ "$rc" == 0 ]] && jq -e --argjson w "$1" 'has("auto_night") and .auto_night == $w' "$STAGE/execution-evidence.json" >/dev/null
}
night_of() {   # night_of <jq change>: a record as the order service writes it, changed
  jq -nc '{ny_date: "2026-12-21", status: "taken", issued_at: "2026-12-21T14:00:00Z", figures_sha256: "f00d", confirmed: true,
    codes: ["SOME_CODE"], until: "2026-12-21T21:00:00Z", untold: false, suspended: false, seen_out: false,
    owner_disarmed: false, capped: true, ts: "2026-12-21T14:00:03+00:00"} | '"$1"
}
NIGHT_WANT='{"ny_date":"2026-12-21","status":"taken","issued_at":"2026-12-21T14:00:00Z","capped":true}'
for change in 'del(.capped)' '.capped = null' '.capped = "true"' '.capped = 1' '.capped = [true]'; do
  setup; night_of "$change" > "$QD_ROOT/execution/auto-arm-night"; run "$LAB" "$D"
  check "the night's record, $change: capped is null, never true" night_is "$(jq -c '.capped = null' <<<"$NIGHT_WANT")"
  rm -rf "$T"
done
for change in '.' '.capped = false' '.status = "judging"' '.status = "refused"' '.status = "dropped"' '.status = "ended"' \
              '.ny_date = "2026-12-22"' '.issued_at = null' '.issued_at = "2026-12-21T09:00:00-05:00"'; do
  setup; night_of "$change" > "$QD_ROOT/execution/auto-arm-night"; run "$LAB" "$D"
  check "the night's record, $change: its four fields as they are, nothing else" night_is "$(jq -c "$change" <<<"$NIGHT_WANT")"
  rm -rf "$T"
done
setup; run "$LAB" "$D"
check "no record of an automatic night: the key is staged as null" night_is null
rm -rf "$T"
for change in 'del(.ny_date)' '.ny_date = "tonight"' '.ny_date = 20261221' 'del(.status)' '.status = "capped"' '.status = true' \
              '.issued_at = "this morning"' '.issued_at = "2026-12-21T14:00:00"' '.issued_at = 5' '[.]' '"taken"' \
              '.codes = ("x" * 16400)'; do
  setup; night_of "$change" > "$QD_ROOT/execution/auto-arm-night"; run "$LAB" "$D"
  check "a night's record of another shape (${change:0:48}): unreadable, the evening goes on" night_is '"unreadable"'
  rm -rf "$T"
done
setup; { night_of .; night_of .; } > "$QD_ROOT/execution/auto-arm-night"; run "$LAB" "$D"
check "two records in the night's file: unreadable" night_is '"unreadable"'
rm -rf "$T"
setup; echo 'not json' > "$QD_ROOT/execution/auto-arm-night"; run "$LAB" "$D"
check "a night's file that is not JSON: unreadable" night_is '"unreadable"'
rm -rf "$T"
setup; night_of '.codes = ("x" * 8000)' > "$QD_ROOT/execution/auto-arm-night"; run "$LAB" "$D"
check "a night's record longer than a mark may be and within its own limit is read" night_is "$NIGHT_WANT"
rm -rf "$T"
setup; night_of . > "$T/night"; ln -s "$T/night" "$QD_ROOT/execution/auto-arm-night"; run "$LAB" "$D"
check "a night's record that is a symbolic link: unreadable, never read through" night_is '"unreadable"'
rm -rf "$T"
setup; mkdir "$QD_ROOT/execution/auto-arm-night"; run "$LAB" "$D"
check "a folder where the night's record should be: unreadable" night_is '"unreadable"'
rm -rf "$T"
setup; night_of . > "$QD_ROOT/execution/auto-arm-night"; echo "$OK_MARK" > "$QD_ROOT/execution/auto-arm-first-night"; run "$LAB" "$D"
check "the mark and the night's record are staged side by side" \
  bash -c "test $rc = 0 && jq -e '.auto_first_night.state == \"passed\" and .auto_night.capped == true' '$STAGE/execution-evidence.json' >/dev/null \
    && ! grep -rqE 'f00d|SOME_CODE|figures_sha256|owner_disarmed' '$STAGE/execution-evidence.json'"
rm -rf "$T"
if [[ "$(/usr/bin/id -u)" != 0 ]]; then   # root reads anything
  setup; night_of . > "$QD_ROOT/execution/auto-arm-night"; chmod 000 "$QD_ROOT/execution/auto-arm-night"; run "$LAB" "$D"
  check "a night's record that may not be read: unreadable, never null" night_is '"unreadable"'
  rm -rf "$T"
fi
# The quantity an entry's order was sent for (`qty` of its `sent` row, read from the journaled request): an integer,
# null when it cannot be read, and null on every other row. Nothing else of the request is staged.
sent_row() {   # sent_row <client order id> <raw as JSON text> [<event>]
  jq -nc --arg c "$1" --arg r "$2" --arg e "${3:-sent}" '{schema: "quantdesk/order_event@1", event: $e, seq: 11, intent_id: "i1",
    engine: "options_clone", account_ref: "acct-x", client_order_id: $c, broker_order_id: "b5", broker_status: null,
    qty_filled: 3, avg_price: 1.5, reason_code: null, raw: $r, ts: "2026-12-21T15:30:00Z"}' >> "$QD_ROOT/execution/journal/execution.jsonl"
}
raw_of() {   # raw_of <qty as JSON>: the request as execution journals it (outbox/store.py request_json)
  printf '{"asset_class":"option","client_order_id":"i1-e1","kind":"entry","limit_price":"1.55","position_intent":"buy_to_open","qty":%s,"requested_by":null,"side":"buy","stop_loss":null,"stop_price":null,"symbol":"SYMX","tif":"day","type":"limit"}' "$1"
}
QTY_WANT=(1 5 1 null null null null null null null null null null null)
QTY_RAW=("$(raw_of 1)" "$(raw_of 5)" "$(raw_of 1.0)" "$(raw_of '"1"')" "$(raw_of 1.5)" "$(raw_of -1)" "$(raw_of true)" "$(raw_of null)" "$(raw_of '[1]')"
  "$(raw_of 1)x" 'not json' '' '[1]' '{"kind":"entry"}')
setup; for r in "${QTY_RAW[@]}"; do sent_row i1-e1 "$r"; done; run "$LAB" "$D"
check "the quantity of an entry's sent row: an integer, null when it is no whole number or cannot be read" \
  bash -c "test $rc = 0 && test \"\$(jq -c .qty '$STAGE/execution-orders.jsonl' | tr '\n' ' ')\" = '${QTY_WANT[*]} ' \
    && jq -se 'all(.[]; has(\"qty\"))' '$STAGE/execution-orders.jsonl' >/dev/null \
    && ! grep -rqE 'SYMX|1\\.55|acct-x|limit_price|position_intent|\"raw\"' '$STAGE'"
rm -rf "$T"
setup; for leg in p1 x1 f1 e; do sent_row "i1-$leg" "$(raw_of 2)"; done; sent_row i1-e1 "$(raw_of 2)" broker_response; sent_row i1-e1 "$(raw_of 2)" fill
run "$LAB" "$D"
check "the quantity is an entry's sent row's alone: null on a stop, an exit, a flatten, another id and every other event" \
  bash -c "test $rc = 0 && jq -se 'length == 6 and all(.[]; has(\"qty\") and .qty == null and .lost == null)
             and all(.[]; keys == [\"broker_filled_at\",\"broker_status\",\"client_order_id\",\"engine\",\"event\",\"intent_id\",\"lost\",\"order_type\",\"qty\",\"qty_filled\",\"reason_code\",\"reason_codes\",\"seq\",\"ts\"])' \
    '$STAGE/execution-orders.jsonl' >/dev/null"
rm -rf "$T"
# The end-of-day run before this session's own (the newest result file of an earlier day) as `eod_previous_ran_at`, and
# whether the night ended flat as `not_flat`: true when the run says it did not (its own key, or the code EOD_NOT_FLAT,
# which it writes without the key), false on a clean run (code OK), null when the run does not say.
eod_file() {   # eod_file <day> <ran_at> <code> [<jq change>]
  mkdir -p "$QD_ROOT/execution/eod"
  jq -nc --arg d "$1" --arg r "$2" --arg c "$3" '{code: $c, compared: 4, date: $d, mismatches: 0, orphans: 0, ran_at: $r}'" | ${4:-.}" \
    > "$QD_ROOT/execution/eod/$1.json"
}
# shellcheck disable=SC2317,SC2329  # called by name, through check
eod_is() {   # eod_is <jq test on the staged eod>
  [[ "$rc" == 0 ]] && jq -e ".eod | $1" "$STAGE/execution-evidence.json" >/dev/null
}
TONIGHT_RAN=2026-12-21T21:45:02+00:00
setup; eod_file 2026-12-17 2026-12-17T21:45:02+00:00 OK; eod_file 2026-12-18 2026-12-18T21:45:03.5+00:00 RECONCILE_MISMATCH
eod_file "$D" "$TONIGHT_RAN" OK; eod_file 2026-12-22 2026-12-22T21:45:02+00:00 OK; run "$LAB" "$D"
check "the end-of-day result: this run's time and the time of the newest run of an earlier day, never of a later one" \
  eod_is '. == {date: "2026-12-21", ran_at: "'$TONIGHT_RAN'", compared: 4, mismatches: 0, orphans: 0, code: "OK",
                eod_previous_ran_at: "2026-12-18T21:45:03.5+00:00", not_flat: false}'
rm -rf "$T"
for case in 'OK|.|false' 'RECONCILE_MISMATCH|.not_flat = true|true' 'EOD_NOT_FLAT|.|true' 'RECONCILE_MISMATCH|.|null' \
            'EOD_POSITIONS_UNREADABLE|.|null' 'OK|.not_flat = true|true' 'OK|.block_unwritten = true|false'; do
  IFS='|' read -r code change want <<<"$case"
  setup; eod_file "$D" "$TONIGHT_RAN" "$code" "$change"; run "$LAB" "$D"
  check "a run with the code $code ($change): not_flat $want, and with no run before it no previous time" \
    eod_is "has(\"not_flat\") and .not_flat == $want and has(\"eod_previous_ran_at\") and .eod_previous_ran_at == null and (has(\"block_unwritten\") | not)"
  rm -rf "$T"
done
setup; eod_file "$D" "$TONIGHT_RAN" OK '.not_flat = "no"'; run "$LAB" "$D"
check "a not_flat that is no true or false: the whole result is unreadable, as any other odd field" eod_is '. == "unreadable"'
rm -rf "$T"
for change in '.ran_at = "x"' '.date = "2026-12-17"' '.ran_at = "'$TONIGHT_RAN'"' '.ran_at = "2026-12-17T21:45:02+00:00"' 'del(.ran_at)' '[.]'; do
  setup; eod_file 2026-12-17 2026-12-17T21:45:02+00:00 OK; eod_file 2026-12-18 2026-12-18T21:45:02+00:00 OK "$change"
  eod_file "$D" "$TONIGHT_RAN" OK; run "$LAB" "$D"
  check "the run before is not readable ($change): no previous time, never an older run's, and tonight's result stays" \
    eod_is '.code == "OK" and .ran_at == "'$TONIGHT_RAN'" and .eod_previous_ran_at == null'
  rm -rf "$T"
done
setup; eod_file 2026-12-18 2026-12-18T21:45:02+00:00 OK; run "$LAB" "$D"
check "no result of this session's own day: null as before, whatever ran before it" eod_is '. == null'
rm -rf "$T"
setup; eod_file "$D" "$TONIGHT_RAN" OK; ln -s "$QD_ROOT/execution/eod/$D.json" "$QD_ROOT/execution/eod/2026-12-18.json"; run "$LAB" "$D"
check "the result of the run before is a symbolic link: refused as every evidence file, nothing staged" bash -c "test $rc = 2 && test ! -e '$STAGE'"
rm -rf "$T"
# A page of execution's quiet hours: its key ends in `@quiet` before the delivery ledger's own bucket. It is the same page
# as the one under the plain key, sent without sound: staged and counted alike. research reads a page of a code and a
# day as delivered when any row of it says accepted, so where both kinds were written for one code and day and one of
# them reached no channel, no row of that code and day may say accepted.
latch_file() {   # latch_file <alerts|alerts-jobs> <key>=<via> ...: core's delivery latches of that folder
  local dir="$QD_ROOT/execution/$1" kv out='{}'; shift; mkdir -p "$dir"
  for kv in "$@"; do
    out=$(jq -c --arg k "${kv%=*}" --arg v "${kv##*=}" '.[$k] = {firing: true, since: "2026-12-21T15:10:02+00:00", via: $v}' <<<"$out")
  done
  printf '%s\n' "$out" > "$dir/state.json"
}
# shellcheck disable=SC2317,SC2329  # called by name, through check
delivered_is() {   # delivered_is <serve as "channel code accepted;...">|<job alike>: every staged row, no other field
  [[ "$rc" == 0 ]] && [[ "$(jq -r '.deliveries | [.serve, .job] | map(if type == "array" then map(
      if keys == ["accepted", "channel", "code", "date", "ts"] and .date == "2026-12-21" and .ts == "2026-12-21T15:10:02+00:00"
      then "\(.channel) \(.code) \(.accepted)" else "odd" end) | join(";") else tostring end) | join("|")' \
    "$STAGE/execution-evidence.json")" == "$1" ]]
}
K=no_stop_order_unknown_t1:2026-12-21; N=NO_STOP_ORDER_UNKNOWN_T1
setup; latch_file alerts "pushover|$K@quiet@987654=sent" "telegram|$K@quiet@987654=spooled"; run "$LAB" "$D"
check "a page sent without sound is staged as the plain page is, under the plain code" delivered_is "pushover $N true;telegram $N false|null"
rm -rf "$T"
setup; latch_file alerts "pushover|$K@quiet@987654=spooled" "telegram|$K@quiet@987654=spooled"; run "$LAB" "$D"
check "a page without sound that no channel took is a lost page" delivered_is "pushover $N false;telegram $N false|null"
rm -rf "$T"
setup; latch_file alerts "pushover|$K@quiet@987654=sent" "pushover|$K@987655=sent"; run "$LAB" "$D"
check "both kinds for one code and day, both delivered: delivered" delivered_is "pushover $N true;pushover $N true|null"
rm -rf "$T"
setup; latch_file alerts "pushover|$K@quiet@987654=sent" "pushover|$K@987655=spooled" "telegram|$K@987655=spooled" \
  "pushover|disarmed_latch:2026-12-21@987655=sent"; run "$LAB" "$D"
check "the plain page lost, the one without sound delivered: no row of that code and day says accepted, another code's stays" \
  delivered_is "pushover DISARMED_LATCH true;pushover $N false;pushover $N false;telegram $N false|null"
rm -rf "$T"
setup; latch_file alerts "pushover|$K@quiet@987654=spooled" "pushover|$K@987655=sent"; run "$LAB" "$D"
check "the page without sound lost, the plain one delivered: the same" delivered_is "pushover $N false;pushover $N false|null"
rm -rf "$T"
setup; latch_file alerts "pushover|$K@987655=sent"; latch_file alerts-jobs "pushover|$K@quiet@987654=spooled"; run "$LAB" "$D"
check "one kind delivered by the gateway, the other lost by a job: the loss shows in both folders" \
  delivered_is "pushover $N false|pushover $N false"
rm -rf "$T"
setup; latch_file alerts "pushover|$K@quiet@987654=spooled" "telegram|$K@quiet@987654=sent" "pushover|$K@987655=sent" "telegram|$K@987655=spooled"
run "$LAB" "$D"
check "each kind taken by one channel: neither is lost, every row as it was" \
  delivered_is "pushover $N false;pushover $N true;telegram $N true;telegram $N false|null"
rm -rf "$T"
setup; latch_file alerts "pushover|$K@987654=spooled" "pushover|$K@987655=sent"; run "$LAB" "$D"
check "one kind only, in two half hours: as before" delivered_is "pushover $N false;pushover $N true|null"
rm -rf "$T"
setup; latch_file alerts "pushover|$K@loud@987654=sent" "pushover|$K@quiet=sent" "pushover|$K@quiet@quiet@987654=sent"; run "$LAB" "$D"
check "a key with any other mark is passed over, as before" delivered_is "|null"
rm -rf "$T"
# A page that was sent and whose condition then ended: core's `resolve` rewrites its row as {"firing": false, "resolved": ts},
# without `via` and `since`. The row says only that the channel had latched the page. For priority 5 core latches a page only
# on a channel that sent it, so the row with the page's own line in the page ledger (which has the priority) proves the
# delivery. Below 5 a page that only waits in the spool is latched too: nothing proves it, and it is staged with null.
cleared() {   # cleared <alerts|alerts-jobs> <key> ...: these rows as core leaves them, in the folder's file
  local f="$QD_ROOT/execution/$1/state.json" k; shift
  [[ -f "$f" ]] || { mkdir -p "$(dirname "$f")"; echo '{}' > "$f"; }
  for k in "$@"; do
    jq -c --arg k "$k" '.[$k] = {firing: false, resolved: "2026-12-21T15:40:00.123456+00:00"}' "$f" > "$f.t" && mv "$f.t" "$f"
  done
}
page_line() {   # page_line <serve|job> <code> <priority> [ts] [event]: one line of the page ledger
  jq -nc --arg p "$1" --arg c "$2" --argjson n "$3" --arg t "${4:-2026-12-21T15:10:02+00:00}" --arg e "${5:-page}" \
    '{channel: null, code: $c, event: $e, outcome: "queued", priority: $n, proc: $p, ts: $t}' >> "$QD_ROOT/execution/pages.jsonl"
}
E=entitlement_lost:2026-12-21; EN=ENTITLEMENT_LOST
setup; latch_file alerts "pushover|disarmed_latch:2026-12-21@987655=sent"; cleared alerts "pushover|$E@987654" "telegram|$E@987654"
page_line serve $EN 5; page_line serve $EN 2 2026-12-21T15:39:59+00:00 resolve; run "$LAB" "$D"
check "a page sent and later cleared: delivered on the channels that had it, at its ledger time, and the other pages still read" \
  delivered_is "pushover DISARMED_LATCH true;pushover $EN true;telegram $EN true|null"
rm -rf "$T"
setup; cleared alerts "pushover|$E@quiet@987654"; cleared alerts-jobs "telegram|$E@quiet@987654"
page_line serve $EN 5; page_line job $EN 5; run "$LAB" "$D"
check "the same for a page sent without sound, in both folders" delivered_is "pushover $EN true|telegram $EN true"
rm -rf "$T"
# A Monday with the data feed still off when its New York day starts, and back 45 minutes later. Sunday's page, never cleared,
# stands beside it.
setup; mkdir -p "$QD_ROOT/execution/alerts"
echo '{"pushover|entitlement_lost:2026-12-20@quiet@989900":{"firing":true,"since":"2026-12-20T05:01:36+00:00","via":"sent"},
  "pushover|entitlement_lost:2026-12-21@quiet@989948":{"firing":false,"resolved":"2026-12-21T05:46:10.5+00:00"},
  "telegram|entitlement_lost:2026-12-21@quiet@989948":{"firing":false,"resolved":"2026-12-21T05:46:10.5+00:00"}}' > "$QD_ROOT/execution/alerts/state.json"
page_line serve $EN 5 2026-12-20T05:01:35+00:00; page_line serve $EN 5 2026-12-21T05:01:35+00:00
page_line serve $EN 2 2026-12-21T05:46:10+00:00 resolve; run "$LAB" "$D"
check "the data feed's page sent at the start of the New York day and cleared: the folder is read, every page delivered" bash -c "test $rc = 0 && jq -e '.deliveries.serve
  == [{code: \"$EN\", channel: \"pushover\", accepted: true, ts: \"2026-12-20T05:01:36+00:00\", date: \"2026-12-20\"},
      {code: \"$EN\", channel: \"pushover\", accepted: true, ts: \"2026-12-21T05:01:35+00:00\", date: \"$D\"},
      {code: \"$EN\", channel: \"telegram\", accepted: true, ts: \"2026-12-21T05:01:35+00:00\", date: \"$D\"}]' '$STAGE/execution-evidence.json' >/dev/null"
rm -rf "$T"
setup; latch_file alerts "pushover|$K@987654=sent"; cleared alerts "pushover|$E@987654"; run "$LAB" "$D"
check "cleared, with no page ledger: not known for that page only, never accepted" bash -c "test $rc = 0 && jq -e '.deliveries.serve
  == [{code: \"$EN\", channel: \"pushover\", accepted: null, ts: null, date: \"$D\"},
      {code: \"$N\", channel: \"pushover\", accepted: true, ts: \"2026-12-21T15:10:02+00:00\", date: \"$D\"}]' '$STAGE/execution-evidence.json' >/dev/null"
rm -rf "$T"
no_proof() {   # no_proof <what>: the one cleared row of the gateway's folder is staged as not known
  check "cleared, $1: not known" bash -c "test $rc = 0 && jq -e '.deliveries.serve | length == 1 and .[0].accepted == null' '$STAGE/execution-evidence.json' >/dev/null"
  rm -rf "$T"
}
setup; cleared alerts "pushover|$E@987654"; page_line serve $EN 4; run "$LAB" "$D"; no_proof "a page below priority 5 (core latches a spooled one too)"
setup; cleared alerts "pushover|$E@987654"; page_line job $EN 5; run "$LAB" "$D"; no_proof "with a line of the other process only"
setup; cleared alerts "pushover|$E@987654"; page_line serve OTHER 5; run "$LAB" "$D"; no_proof "with a line of another code only"
setup; cleared alerts "pushover|$E@987654"; page_line serve $EN 5 2026-12-21T04:59:59+00:00; run "$LAB" "$D"
no_proof "with a line of the New York day before only"
setup; cleared alerts "pushover|$E@987654"; page_line serve $EN 5 2026-12-21T15:41:00+00:00; run "$LAB" "$D"
no_proof "with a line from after it was cleared only"
setup; cleared alerts "pushover|$E@987654"; page_line serve $EN 5 2026-12-21T15:10:02+00:00 lapsed; run "$LAB" "$D"
no_proof "with no line of a page sent"
setup; cleared alerts "pushover|$E@987654"; page_line serve $EN 5; echo '{"odd":1}' >> "$QD_ROOT/execution/pages.jsonl"; run "$LAB" "$D"
no_proof "with a page ledger that cannot be read"
setup; latch_file alerts "pushover|$K@quiet@987654=spooled"; cleared alerts "pushover|$K@987655"; page_line serve $N 5; run "$LAB" "$D"
check "the plain page sent and cleared, the one without sound lost: the loss still shows" delivered_is "pushover $N false;pushover $N false|null"
rm -rf "$T"
setup; cleared alerts "pushover|$K@quiet@987654" "pushover|$K@987655"; page_line serve $N 5; run "$LAB" "$D"
check "both kinds sent and cleared: delivered" delivered_is "pushover $N true;pushover $N true|null"
rm -rf "$T"
setup; latch_file alerts "telegram|$E@987654=spooled"; run "$LAB" "$D"
check "a page no channel took stays not accepted" delivered_is "telegram $EN false|null"
rm -rf "$T"
# research can say "not known" of a page it requires, or judges by being there, only for the whole folder: a null row there
# would read as a lost page, or as one of this session though its time is not known.
for code in disarmed_latch latch_unprotected latch_stop_slippage no_stop_order_unknown_t1 protect_missing_t2; do
  setup; cleared alerts "pushover|$code:$D@987654"; run "$LAB" "$D"
  check "cleared with no proof, a page research judges ($code): the folder is not read, as before" delivered_is "unreadable|null"
  rm -rf "$T"
  setup; cleared alerts "pushover|$code:$D@987654"; page_line serve "$(tr '[:lower:]' '[:upper:]' <<<"$code")" 5; run "$LAB" "$D"
  check "the same with its ledger line: delivered" delivered_is "pushover $(tr '[:lower:]' '[:upper:]' <<<"$code") true|null"
  rm -rf "$T"
done
for odd in '{"firing":false}' '{"firing":true,"resolved":"2026-12-21T15:40:00+00:00"}' '{"firing":false,"resolved":"soon"}' \
  '{"firing":false,"resolved":"2026-12-21T15:40:00+00:00","text":"x"}' '{"firing":false,"resolved":"2026-12-21T10:40:00-05:00"}' \
  '{"firing":false,"resolved":"2026-12-21T15:40:00+00:00","via":"sent"}' 'null' '[]'; do
  setup; mkdir -p "$QD_ROOT/execution/alerts"; page_line serve $EN 5
  jq -nc --arg k "pushover|$E@987654" --argjson v "$odd" '{($k): $v}' > "$QD_ROOT/execution/alerts/state.json"; run "$LAB" "$D"
  check "a row of any other shape is still odd, the folder not read: $odd" delivered_is "unreadable|null"
  rm -rf "$T"
done
# The audit query itself, run over a made-up audit table (tests/fixtures/audit_sql.py: sqlite, not Postgres): the arm
# that a withdrawal or a take of the span names is staged though it was made before the span, with its grant and
# whatever ended that grant since; and nothing else of before the span.
audit_table() {   # audit_table <rows, one JSON object a line>: docker answers the audit query from them
  printf '%s\n' "$1" > "$T/audit.jsonl"; mkdir -p "$T/bin"
  cat > "$T/bin/docker" <<EOF
#!/usr/bin/env bash
if [[ "\$*" == *"FROM audit"* ]]; then
  echo "docker \$*" >> "\$STUB_LOG"; exec python3 -I "$HERE/fixtures/audit_sql.py" "$T/audit.jsonl" "\${*: -1}" 2>> "$T/sql.err"
fi
exec "$HERE/stubs/docker" "\$@"
EOF
  chmod +x "$T/bin/docker"
}
table_run() { PATH="$T/bin:$PATH" run "$LAB" "$D"; }
api_row() {   # api_row <seq> <ts> <actor> <action> <account or -> <payload>: a row as the api writes it (audit.append)
  jq -nc --argjson s "$1" --arg t "$2" --arg a "$3" --arg n "$4" --arg r "$5" --argjson p "$6" \
    '{seq: $s, ts: $t, actor: $a, action: $n, account_ref: (if $r == "-" then null else $r end), payload: $p}'
}
yes_row() { api_row "$1" "$2" owner standing_grant "${3:-paper-main}" '{"record":{"env":"paper"},"via":"access"}'; }
arm_row() {   # arm_row <seq> <ts to the second, no zone> <grant seq> [<account>]
  api_row "$1" "$2.734512Z" auto.standing arm "${4:-paper-main}" '{"record":{"env":"paper","issued_at":"'"$2"'Z"},"via":"auto-arm","auto":{"grant_seq":'"$3"'}}'
}
taken_row() { api_row "$1" "$2" gateway-1 arm_taken paper-main '{"record":{"taken":'"$4"'},"via":"gateway-1","arm_seq":'"$3"'}'; }
gone_row() { api_row "$1" "$2" auto.standing auto_withdrawn paper-main '{"arm_seq":'"$3"',"codes":["TAKE_REFUSED"]}'; }
kill_row() { api_row "$1" "$2" owner "$3" - '{"via":"access"}'; }
EARLIER="$(yes_row 1 2026-12-15T15:00:00Z)
$(arm_row 2 2026-12-16T14:48:05 1)
$(taken_row 3 2026-12-16T14:49:00Z 2 true)
$(api_row 4 2026-12-16T20:00:00Z owner disarm paper-main '{"record":{"reason_code":"OWNER","ts":"2026-12-16T20:00:00Z"},"via":"access"}')
$(yes_row 5 2026-12-17T15:00:00Z)
$(arm_row 6 2026-12-18T14:48:05 5)
$(kill_row 7 2026-12-18T15:00:00Z kill)
$(kill_row 8 2026-12-18T15:10:00Z kill_clear)
$(api_row 9 2026-12-18T15:20:00Z owner standing_revoke paper-main '{"via":"access"}')
$(api_row 10 2026-12-18T15:30:00Z owner arm paper-main '{"record":{"env":"paper","issued_at":"2026-12-18T15:30:00Z"},"via":"access"}')
$(yes_row 11 2026-12-18T20:00:00Z)"
TONIGHT="$(api_row 13 2026-12-21T14:48:04Z auto.standing auto_attempt paper-main '{"via":"auto-arm"}')
$(arm_row 14 2026-12-21T14:48:05 11)
$(taken_row 15 2026-12-21T14:49:00Z 14 true)"
seqs() { jq -r .seq "$STAGE/api-audit.jsonl" 2>/dev/null | tr '\n' ' '; }
setup; audit_table "$EARLIER"$'\n'"$TONIGHT"; table_run
check "the query over a made-up table: tonight's own rows, its grant from before the span and no other earlier row" \
  test "$rc $(seqs)" = "0 11 13 14 15 "
rm -rf "$T"
for case in "gone_row 12 2026-12-21T14:47:00Z 6" "taken_row 12 2026-12-21T14:47:00Z 6 false"; do
  setup; audit_table "$EARLIER"$'\n'"$($case)"$'\n'"$TONIGHT"; table_run
  check "an earlier night's arm named in the span (${case%% *}): staged, with its grant and all that followed it, no owner's arm, nothing older" \
    test "$rc $(seqs)" = "0 5 6 7 8 9 11 12 13 14 15 "
  check "and that arm in the same fields as tonight's: its grant, its own time, the automatic actor (${case%% *})" \
    jq -se 'map(select(.seq == 6))[0] | .action == "arm" and .actor_kind == "auto" and .grant_seq == 5 and .env == "paper"
            and .issued_at == "2026-12-18T14:48:05Z" and .ts == "2026-12-18T14:48:05.734512Z"' "$STAGE/api-audit.jsonl"
  rm -rf "$T"
done
setup; audit_table "$EARLIER"$'\n'"$TONIGHT"$'\n'"$(gone_row 16 2026-12-21T15:00:00Z 99)"; table_run
check "a withdrawal that names an arm the api does not hold: only the row itself" test "$rc $(seqs)" = "0 11 13 14 15 16 "
rm -rf "$T"
setup; audit_table "$EARLIER"$'\n'"$TONIGHT"$'\n'"$(gone_row 16 2026-12-21T21:00:01Z 6)"; table_run
check "a withdrawal written after this session's close: another session's, nothing is staged for it" test "$rc $(seqs)" = "0 11 13 14 15 "
rm -rf "$T"
setup; audit_table "$EARLIER"$'\n'"$(gone_row 12 2026-12-21T14:47:00Z 6)
$(api_row 13 2026-12-21T14:50:00Z owner arm paper-main '{"record":{"env":"paper","issued_at":"2026-12-21T14:50:00Z"},"via":"access"}')"; table_run
check "a night armed by hand, an earlier automatic arm withdrawn in its span: its one row in its six fields, as before" \
  bash -c "test $rc = 0 && jq -se '. == [{action: \"arm\", ts: \"2026-12-21T14:50:00Z\", actor_kind: \"owner\", reason: null, issued_at: \"2026-12-21T14:50:00Z\", env: \"paper\"}]' '$STAGE/api-audit.jsonl'"
rm -rf "$T"
# Whose each row of such a night is: `account_ref`, never the label but a token under the run's own random key, the same
# for the same account within the night, another in every run; null for a row the api writes with no account.
LIVE_YES=$(yes_row 12 2026-12-18T21:30:00Z live-main)
setup; audit_table "$EARLIER"$'\n'"$LIVE_YES"$'\n'"$TONIGHT"$'\n'"$(kill_row 16 2026-12-21T20:30:00Z kill)"; table_run
# shellcheck disable=SC2016  # $m is jq's own variable
check "each row of an automatic night says whose it is by a token, null for a kill, two accounts two tokens" \
  jq -se '(map({key: (.seq | tostring), value: .account_ref}) | from_entries) as $m | ($m | keys | length) == 6 and $m["16"] == null
          and ([$m["11", "13", "14", "15"]] | unique | length) == 1 and $m["11"] != $m["12"]
          and all($m["11", "12"]; type == "string" and test("^a[0-9a-f]{16}$"))' "$STAGE/api-audit.jsonl"
check "the account's label is in no staged file, no line printed, no command and nothing else left behind" \
  bash -c "test $rc = 0 && test -s '$STAGE/api-audit.jsonl' && test \"\$(grep -rlE 'paper-main|live-main' '$T')\" = '$T/audit.jsonl'"
one=$(jq -r 'select(.seq == 11) | .account_ref' "$STAGE/api-audit.jsonl" 2>/dev/null); rm -rf "$T"
setup; audit_table "$EARLIER"$'\n'"$TONIGHT"; table_run
check "another run, another token for the same account" \
  bash -c "test $rc = 0 && test -n '$one' && test \"\$(jq -r 'select(.seq == 11) | .account_ref' '$STAGE/api-audit.jsonl')\" != '$one'"
rm -rf "$T"
for bad in '.account_ref = ""' '.account_ref = "Paper Main"' '.account_ref = 12' '.account_ref = true' '.account_ref = ["paper-main"]' \
           '.account_ref = "paper-main\npaper-two"' '.account_ref = "a\"b"' 'del(.account_ref)'; do
  setup; STUB_PSQL_ROWS=$(auto_row kill owner 13 "$bad"); export STUB_PSQL_ROWS; run "$LAB" "$D"
  check "an audit row of an automatic night with $bad: refused, nothing staged" bash -c "test $rc = 2 && test ! -e '$STAGE'"
  rm -rf "$T"
done
setup; export STUB_PSQL_ROWS='{"action":"arm","ts":"2026-12-21T14:50:00Z","actor_kind":"owner","reason":null,"issued_at":"2026-12-21T14:50:00Z","env":"paper","account_ref":"paper-main"}'
run "$LAB" "$D"
check "a row of a night armed by hand with an account: refused, as any other odd field, nothing staged" \
  bash -c "test $rc = 2 && test ! -e '$STAGE' && ! grep -q paper-main '$T/out'"
rm -rf "$T"
# An action the command does not know is staged, not left out: only then can research say that it cannot read the night.
# The five it knows and does not stage stay out. A name of any other form than the api's own is staged as null.
FIVE="$(api_row 16 2026-12-21T15:01:00Z owner arm_refused paper-main '{"via":"access"}')
$(api_row 17 2026-12-21T15:02:00Z owner step_up_failed - '{"via":"access"}')
$(api_row 18 2026-12-21T15:03:00Z owner step_up_used - '{"via":"access"}')
$(api_row 19 2026-12-21T15:04:00Z owner close_delivery - '{"via":"access"}')
$(api_row 20 2026-12-21T15:05:00Z owner grant_refused paper-main '{"via":"access"}')"
staged_actions() { jq -rs 'map("\(.seq)=\(.action)") | join(" ")' "$STAGE/api-audit.jsonl" 2>/dev/null; }
setup; audit_table "$EARLIER"$'\n'"$TONIGHT"$'\n'"$FIVE"; table_run
check "the five actions the command knows and does not stage: left out, as before" test "$rc $(seqs)" = "0 11 13 14 15 "
rm -rf "$T"
before=$(api_row 12 2026-12-18T20:30:00Z owner grant_paused paper-main '{"via":"access"}')
during=$(api_row 21 2026-12-21T15:06:00Z auto.standing auto_suspended paper-main '{"codes":["X"]}')
after=$(api_row 22 2026-12-21T21:00:01Z owner grant_paused paper-main '{"via":"access"}')
setup; audit_table "$(printf '%s\n' "$EARLIER" "$before" "$TONIGHT" "$FIVE" "$during" "$after")"; table_run
check "an unknown action in the span, and one between the grant and the span's start: staged with its name; after the close: not" \
  test "$rc $(staged_actions)" = "0 11=standing_grant 12=grant_paused 13=auto_attempt 14=arm 15=arm_taken 21=auto_suspended"
# shellcheck disable=SC2016  # $a is jq's own variable
check "such a row in the fields of any other row of that night: its account's token, its actor's kind, nothing of its payload" \
  jq -se '(map(select(.seq == 14))[0].account_ref) as $a | map(select(.seq == 12 or .seq == 21)) | map(.actor_kind) == ["owner", "unknown"]
          and all(.[]; .account_ref == $a and ([.reason, .issued_at, .env, .grant_seq, .arm_seq, .taken] | all(. == null)) and (keys | length) == 11)' \
  "$STAGE/api-audit.jsonl"
rm -rf "$T"
before=$(api_row 0 2026-12-15T14:00:00Z owner grant_paused paper-main '{"via":"access"}')
setup; audit_table "$(printf '%s\n' "$before" "$EARLIER" "$TONIGHT")"; table_run
check "an unknown action before tonight's grant: nothing of tonight's, not staged" test "$rc $(seqs)" = "0 11 13 14 15 "
rm -rf "$T"
for odd in 'Grant-Paused' 'grant paused' 'grant_paused2' $'grant_paused\n' 'a_name_longer_than_the_api' ''; do
  before=$(api_row 12 2026-12-18T20:30:00Z owner "$odd" paper-main '{"via":"access"}')
  during=$(api_row 16 2026-12-21T15:06:00Z owner "$odd" paper-main '{"via":"access"}')
  setup; audit_table "$(printf '%s\n' "$EARLIER" "$before" "$TONIGHT" "$during")"; table_run
  check "an unknown action of another form ($(jq -nc --arg o "$odd" '$o')): both rows staged, the name null and nowhere printed" \
    bash -c "test '$rc $(staged_actions)' = '0 11=standing_grant 12=null 13=auto_attempt 14=arm 15=arm_taken 16=null' \
      && ! grep -rqiE 'grant.paused|a_name_longer' '$STAGE' '$T/out'"
  rm -rf "$T"
done
setup; audit_table "$EARLIER"$'\n'"$(api_row 13 2026-12-21T14:50:00Z owner arm paper-main '{"record":{"env":"paper","issued_at":"2026-12-21T14:50:00Z"},"via":"access"}')
$(api_row 14 2026-12-21T15:06:00Z owner grant_paused paper-main '{"via":"access"}')"; table_run
check "an unknown action on a night armed by hand: its arm in six fields and nothing more, as before" \
  bash -c "test $rc = 0 && jq -se 'length == 1 and .[0].action == \"arm\" and (.[0] | keys | length) == 6' '$STAGE/api-audit.jsonl'"
rm -rf "$T"
for bad in '.action = "arm_refused"' '.action = "step_up_failed"' '.action = "step_up_used"' '.action = "close_delivery"' '.action = "grant_refused"' '.action = "kill_clear_refused"' \
           '.action = "Kill"' '.action = "kill\n"' '.action = ""' '.action = "a_name_longer_than_the_api"' '.action = 3' '.action = ["kill"]' 'del(.action)'; do
  setup; STUB_PSQL_ROWS=$(auto_row kill owner 13 "$bad"); export STUB_PSQL_ROWS; run "$LAB" "$D"
  check "an audit row of an automatic night that the query never makes, with $bad: refused, nothing staged" \
    bash -c "test $rc = 2 && test ! -e '$STAGE'"
  rm -rf "$T"
done
# ---- end of the rules of the automatic nights ----

setup; run
check "no argument: usage, exit 2" bash -c "test $rc = 2 && grep -q usage '$T/out'"
rm -rf "$T"
setup; echo 'not json R1' >> "$LAB"; run "$LAB" "$D"
check "a decision line that is not JSON: exit 2, nothing staged (it could hold a ticker)" bash -c "test $rc = 2 && test ! -e '$STAGE'"
rm -rf "$T"
# A line that is not a JSON object refuses wherever it stands, in either desk's file: jq's exit says only how its last
# input went, so a bad line before the last one must not be skipped. STALE is a refusal the scorer would explain, CUT a
# crossed-quote refusal cut short before its end: staged without CUT, the night would read as explained.
STALE='{"bar":"10:06","root":"R1","action":"signal-refused","signals":[{"setup":"s","side":"call","contract_miss":{"reason":"quote-not-usable","codes":["QUOTE_STALE"],"age_s":7.5},"reason":"quote-not-usable","failed":["contract"],"why":{}}]}'
CUT='{"bar":"10:04","root":"R1","action":"signal-refused","signals":[{"setup":"s","side":"call","contract_miss":{"reason":"quote-not-usable","codes":["QUOTE_CROSSED"'
desk_file() { if [[ "$1" == paper ]]; then printf '%s' "$LAB"; else printf '%s' "$QD_ROOT/options-clone/state/decisions/$D.jsonl"; fi; }
for desk in paper clone; do
  while IFS='|' read -r where what bad <&3; do
    setup; f=$(desk_file "$desk")
    case "$where" in
      first) printf '%s\n%s\n%s\n' "$bad" "$STALE" "$STALE" > "$f" ;;
      middle) printf '%s\n%s\n%s\n' "$STALE" "$bad" "$STALE" > "$f" ;;
      last) printf '%s\n%s\n%s\n' "$STALE" "$STALE" "$bad" > "$f" ;;
      next-to-last-before-a-blank) printf '%s\n%s\n\n' "$STALE" "$bad" > "$f" ;;
      last-with-no-newline) printf '%s\n%s\n%s' "$STALE" "$STALE" "$bad" > "$f" ;;
    esac
    run "$LAB" "$D"
    check "the $desk desk's decisions, $what as the $where line: exit 2, nothing staged" \
      bash -c "test $rc = 2 && test ! -e '$STAGE' && grep -q 'is not a JSON object' '$T/out'"
    rm -rf "$T"
  done 3<<LINES
first|text that is not JSON|not json R1
first|a JSON array|["R1"]
middle|a line cut short|$CUT
middle|a JSON string|"R1"
middle|a JSON number|101
middle|two objects on one line|{"bar":"10:04"} {"root":"R1"}
next-to-last-before-a-blank|a line cut short|$CUT
last|a line cut short|$CUT
last|JSON null|null
last-with-no-newline|a line cut short|$CUT
LINES
  setup; f=$(desk_file "$desk"); if [[ "$desk" == paper ]]; then staged=lab.jsonl; else staged=clone-decisions.jsonl; fi
  printf '%s\n\n%s\n   \n%s\n' "$STALE" "$STALE" "$STALE" > "$f"; run "$LAB" "$D"
  check "the $desk desk's decisions, three whole lines with blank lines between: exit 0, the three staged" \
    bash -c "test $rc = 0 && test \"\$(grep -c QUOTE_STALE '$STAGE/$staged')\" = 3"
  rm -rf "$T"
done
# Whether each trade of ours lost, as one word (`lost`) on the last closing fill row of the trade, worked out from the order
# service's own fills. Every price here is invented, and none of them, nor any amount, may reach the staged folder.
# shellcheck disable=SC2317,SC2329  # called by name, through check
leg() {   # leg <seq> <order> <filled so far> <price> [<change of the row>] [<change of the broker's order>]
  jq -nc --argjson seq "$1" --arg leg "$2" --argjson q "$3" --argjson px "$4" '
    ({filled_qty: ($q | tostring), filled_avg_price: ($px | tostring), filled_at: "2026-12-21T15:30:00Z", symbol: "SYMX"} | '"${6:-.}"') as $raw
    | {schema: "quantdesk/order_event@1", event: "fill", seq: $seq, intent_id: "i1", engine: "options_clone", account_ref: "acct-x",
       client_order_id: (if $leg == "none" then null else "i1-" + $leg end), broker_order_id: ("b" + $leg), broker_status: "filled",
       qty_filled: $q, avg_price: $px, reason_code: null, raw: ($raw | tojson), ts: "2026-12-21T15:30:01Z"} | '"${5:-.}"
}
# shellcheck disable=SC2317,SC2329  # called by name, through check
lost_is() {   # lost_is <json list>: staged, the key on every order row, and these [seq, word] pairs where it is not null
  [[ "$rc" == 0 ]] && jq -se --argjson w "$1" 'all(.[]; has("lost")) and (map(select(.lost != null) | [.seq, .lost]) == $w)' \
      "$STAGE/execution-orders.jsonl" >/dev/null \
    && ! grep -rqE '7[.]3[0-9]|avg_price|filled_avg|SYMX|acct-x|"raw"' "$STAGE"
}
trade() {   # trade <name> <json list> <row>...: one evening with these fill rows
  local name="$1" want="$2"; shift 2
  setup; printf '%s\n' "$@" >> "$QD_ROOT/execution/journal/execution.jsonl"; run "$LAB" "$D"
  check "a trade of ours, $name" lost_is "$want"; rm -rf "$T"
}
BUY=$(leg 21 e1 1 7.35)
trade "sold for less than it cost: lost" '[[22,"yes"]]' "$BUY" "$(leg 22 x1 1 7.32)"
trade "sold at the price paid: lost, by the fees alone, as the bot counts it" '[[22,"yes"]]' "$BUY" "$(leg 22 x1 1 7.35)"
trade "sold for one cent more: not lost" '[[22,"no"]]' "$BUY" "$(leg 22 x1 1 7.36)"
trade "sold for less than a cent more: unknown" '[[22,"unknown"]]' "$BUY" "$(leg 22 x1 1 7.3502)"
trade "sold by its stop: lost" '[[22,"yes"]]' "$BUY" "$(leg 22 p1 1 7.31)"
trade "closed by a flatten: not lost" '[[22,"no"]]' "$BUY" "$(leg 22 f1 1 7.39)"
trade "still open: no word" '[]' "$BUY"
trade "a later total on the same order counts alone, never the sum" '[[24,"no"]]' \
  "$(leg 21 e1 1 7.30 '.event = "partial_fill"')" "$(leg 22 e1 2 7.32)" "$(leg 23 x1 1 7.31 '.event = "partial_fill"')" "$(leg 24 x1 2 7.34)"
trade "the same rows in another order in the file" '[[24,"no"]]' \
  "$(leg 24 x1 2 7.34)" "$(leg 22 e1 2 7.32)" "$(leg 23 x1 1 7.31 '.event = "partial_fill"')" "$(leg 21 e1 1 7.30 '.event = "partial_fill"')"
trade "a later row that corrects the price of the same quantity counts" '[[23,"yes"]]' "$BUY" "$(leg 22 x1 1 7.39)" "$(leg 23 x1 1 7.33)"
trade "a corrected price that stands first in the file still counts" '[[23,"yes"]]' "$(leg 23 x1 1 7.33)" "$BUY" "$(leg 22 x1 1 7.39)"
trade "part sold by one order and the rest by another" '[[23,"no"]]' "$(leg 21 e1 2 7.33)" "$(leg 22 p1 1 7.32)" "$(leg 23 x1 1 7.38)"
trade "less sold than bought: unknown" '[[22,"unknown"]]' "$(leg 21 e1 2 7.35)" "$(leg 22 x1 1 7.39)"
trade "sold with no purchase on record: unknown" '[[22,"unknown"]]' "$(leg 22 x1 1 7.39)"
trade "a fill that names no order: unknown" '[[22,"unknown"]]' "$BUY" "$(leg 22 x1 1 7.39)" "$(leg 23 none 1 7.39)"
trade "an order that is not the trade's own: unknown" '[[22,"unknown"]]' "$BUY" "$(leg 22 x1 1 7.39)" "$(leg 23 q1 1 7.39)"
trade "no price on the row: unknown" '[[22,"unknown"]]' "$BUY" "$(leg 22 x1 1 7.39 '.avg_price = null')"
trade "a price that is a text: unknown" '[[22,"unknown"]]' "$BUY" "$(leg 22 x1 1 7.39 '.avg_price = "7.39"')"
trade "a quantity that is no whole number: unknown" '[[22,"unknown"]]' "$BUY" "$(leg 22 x1 1 7.39 '.qty_filled = 0.5')"
trade "an earlier row with no quantity: unknown" '[[23,"unknown"]]' "$BUY" "$(leg 22 x1 1 7.31 '.qty_filled = null')" "$(leg 23 x1 1 7.39)"
trade "the broker's own price differs from the row's: unknown" '[[22,"unknown"]]' "$BUY" "$(leg 22 x1 1 7.39 . '.filled_avg_price = "7.31"')"
trade "the broker's order holds no price: unknown" '[[22,"unknown"]]' "$BUY" "$(leg 22 x1 1 7.39 . '.filled_avg_price = null')"
trade "the broker's order cannot be read: unknown" '[[22,"unknown"]]' "$BUY" "$(leg 22 x1 1 7.39 '.raw = "not json"')"
trade "bought on another day: left out" '[]' "$(leg 21 e1 1 7.35 '.ts = "2026-12-18T15:30:01Z"')" "$(leg 22 x1 1 7.39)"
trade "part sold on another day: unknown" '[[22,"unknown"]]' "$(leg 21 e1 2 7.35)" "$(leg 22 x1 1 7.39)" "$(leg 23 x2 1 7.39 '.ts = "2026-12-22T15:30:01Z"')"
trade "of another engine: no word" '[]' "$(leg 21 e1 1 7.35 '.engine = "gap_hunter"')" "$(leg 22 x1 1 7.31 '.engine = "gap_hunter"')"
exit "$fails"
