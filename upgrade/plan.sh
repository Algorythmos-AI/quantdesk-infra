#!/usr/bin/env bash
# The look at the bot's plan files (plan_look.txt), on the stand-in server, over files the OLD image wrote.
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd)
source <(sed '/^say "0 the old server"/,$d' "$here/run.sh"); here=$(cd "$(dirname "$0")" && pwd); T=/root/looks/summary.txt; P=$R/options-clone/state/plans
all() { (cd $R/options-clone && find . -printf '%p %m %u %s %T@\n' | sort; find . -type f -exec sha256sum {} + | sort) | sha256sum; }
try() {  # wanted last word, what is tried
  local a b out; a=$(all); out=$(cd / && bash "$here/plan_look.txt" 2>&1 | cut -c1-600); b=$(all)
  res "== $2"; res "$out"; [[ "$(tail -1 <<<"$out")" == "$1" ]] || res "   <<<<<< WANTED $1"; [[ "$a" == "$b" ]] || res "   <<<<<< THE FOLDER CHANGED"; }
other() { sed "s/\"closed\"/\"$1\"/; s/12-22-O-1/12-22-O-2/" $P/plan_2026-12-22-O-1.json > $P/plan_2026-12-22-O-2.json; chown 10031:10031 $P/plan_2026-12-22-O-2.json; try "$2" "one trade $1"; rm -f $P/plan_2026-12-22-O-2.json; }
files_to "$INFRA_OLD"; main_is options-clone OLD; deploy options-clone; bot_writes OLD 2026-12-22
files_to "$INFRA_NEW"; main_is options-clone NEW
docker rmi -f "$(docker image inspect -f '{{.Id}}' "$(img options-clone-NEW)")" >/dev/null 2>&1   # as on the server: the new image is not there yet
try PASS "a finished trade, the new image not on the server yet"
for s in entering open exiting; do other $s STOP; done; other unresolved PASS
printf '{"trade_id": "2026-12-21-O-1"' > $P/plan_2026-12-21-O-1.json; chown 10031:10031 $P/plan_2026-12-21-O-1.json; try STOP "one file cut short"; rm -f $P/plan_2026-12-21-O-1.json
install -m 0600 -o root -g root $P/plan_2026-12-22-O-1.json $P/plan_2026-12-23-O-1.json; try STOP "one file of another owner, not readable"; rm -f $P/plan_2026-12-23-O-1.json
mv $P $P.away; mkdir $P; chown 10031:10031 $P; try PASS "an empty folder"; rmdir $P; try STOP "no such folder"; mv $P.away $P
docker stop ghcr >/dev/null; try STOP "the registry does not answer"; docker start ghcr >/dev/null
say SUMMARY; cat $T; ! grep -q '<<<<<<\|HARNESS' $T
