#!/bin/bash
# P2 evening row, production side (read-only): the 429 evidence in the paper lab's logs for one New York day.
# Usage on the lab host:  sudo -u wt bash p2_429.sh 2026-12-07
# Prints counts, file names, job names, times and exit codes only. Changes nothing.
set -u
DAY="${1:?usage: p2_429.sh YYYY-MM-DD (New York session day)}"
cd "${P2_ROOT:-/home/wt/trading}" || exit 1
A=$(date -d "$DAY" +%Y%m%d); B=$(date -d "$DAY +1 day" +%Y%m%d)   # the NY day spans two Sydney-dated log files
ALL=(/dev/null); for f in logs/*_"$A".log logs/*_"$B".log; do [ -f "$f" ] && ALL+=("$f"); done   # /dev/null: grep -c always names files
JOB=(/dev/null); for f in "${ALL[@]:1}"; do [[ $f =~ /paper_[os]_ ]] || JOB+=("$f"); done   # without the two runner journals: see 2
echo "day $DAY (NY); logs read: $(( ${#ALL[@]} - 1 )) (job logs $(( ${#JOB[@]} - 1 )), plus the runner journals)"
sum() { awk -F: '{ s += $NF } END { print s + 0 }'; }   # adds up grep -c's per-file counts
# 1. Row B. Since release 5ec38f08 (2026-12-07) the data client (wt.data.alpaca, AlpacaREST.get) writes one stderr
#    line per 429 it waits on, `alpaca: 429 on <route>; waiting <N>s (attempt k/n)`, into the log of the job or runner
#    that made the call. Gap Hunter's runner (paper_s) uses that client, so the runner journals are read here too;
#    only the count per file is printed, never a line.
N1=$(grep -cF 'alpaca: 429 on ' "${ALL[@]}" | sum)
echo "429s the data client waited on (row B): $N1"
if [ "$N1" != "0" ]; then
  grep -cF 'alpaca: 429 on ' "${ALL[@]}" | grep -v ':0$' | sed 's#^logs/##'
fi
# 2. Any other bare 429 token a job printed itself (not 429.xx, not x429, not 4290), job logs only: the runner journals hold
#    record numbers, not statuses. 0 means "none observed", not "none".
other() { grep -hE '(^|[^0-9A-Za-z.])429([^0-9A-Za-z.]|$)' "${JOB[@]}" | grep -vF 'alpaca: 429 on ' || true; }
N=$(other | grep -c . || true)
echo "other 429 tokens in job logs: $N"
if [ "$N" != "0" ]; then
  echo "context (numbers masked):"
  other | grep -oE '.{0,30}(^|[^0-9A-Za-z.])429([^0-9A-Za-z.]|$).{0,30}' | sed -E 's/[0-9]+(\.[0-9]+)?/<n>/g' | head -10
fi
# 3. The options fetch (wt.options.select_fetch) is the one path that reads the rate-limit headers: an un-honourable
#    429 ends it with exit 12 and a "rate-limit answer" line; an honoured one is waited out and leaves no line.
echo "rate-limit fetch errors: $(grep -cF 'rate-limit answer' "${JOB[@]}" | sum)"
echo "job ends with exit 12 (rate_limit): $(grep -cE 'end [a-z0-9-]+: exit 12' "${JOB[@]}" | sum)"
echo "options-select ends:"
grep -hE 'end options-select: exit [0-9]+' "${JOB[@]}" | sed -E 's/^\[jobs ([^]]*)\] /  \1 /' || true
exit 0
