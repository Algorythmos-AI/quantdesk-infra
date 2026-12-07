#!/bin/bash
# P2 evening row, production side (read-only): the 429 evidence in the paper lab's job logs for one New York day.
# Usage on the lab host:  sudo -u wt bash p2_429.sh 2026-12-07
# Prints counts, job names, times and exit codes only. Changes nothing.
set -u
DAY="${1:?usage: p2_429.sh YYYY-MM-DD (New York session day)}"
cd /home/wt/trading || exit 1
A=$(date -d "$DAY" +%Y%m%d); B=$(date -d "$DAY +1 day" +%Y%m%d)   # the NY day spans two Sydney-dated log files
JOBLOGS=$(ls logs/*_"$A".log logs/*_"$B".log 2>/dev/null | grep -vE '/paper_[os]_')   # runner journals left out: see note
echo "day $DAY (NY); job logs read: $(echo "$JOBLOGS" | grep -c .)"
# 1. HTTP 429 as a bare integer token (not 429.xx, not x429) in any job log. The data client (wt.data.alpaca) retries
#    a 429 without logging it, so this counts only 429s a job printed itself; 0 means "none observed", not "none".
if [ -n "$JOBLOGS" ]; then
  N=$(grep -hE '(^|[^0-9.])429([^0-9.]|$)' $JOBLOGS 2>/dev/null | wc -l | tr -d ' ')
else
  N=0
fi
echo "429 tokens in job logs: $N"
if [ "$N" != "0" ]; then
  grep -cE '(^|[^0-9.])429([^0-9.]|$)' $JOBLOGS 2>/dev/null | grep -v ':0$' | sed 's#^logs/##'
  echo "context (numbers masked):"
  grep -hoE '.{0,30}(^|[^0-9.])429([^0-9.]|$).{0,30}' $JOBLOGS 2>/dev/null | sed -E 's/[0-9]+(\.[0-9]+)?/<n>/g' | head -10
fi
# 2. The options fetch (wt.options.select_fetch) is the one path that reads the rate-limit headers: an un-honourable
#    429 ends it with exit 12 and a "rate-limit answer" line; an honoured one is waited out and leaves no line.
echo "rate-limit fetch errors: $(grep -h 'rate-limit answer' $JOBLOGS /dev/null 2>/dev/null | wc -l | tr -d ' ')"
echo "job ends with exit 12 (rate_limit): $(grep -hE 'end [a-z0-9-]+: exit 12' $JOBLOGS /dev/null 2>/dev/null | wc -l | tr -d ' ')"
echo "options-select ends:"
grep -hE 'end options-select: exit [0-9]+' $JOBLOGS /dev/null 2>/dev/null | sed -E 's/^\[jobs ([^]]*)\] /  \1 /' || true
exit 0
