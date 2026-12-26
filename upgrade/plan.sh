#!/usr/bin/env bash
# The look at the bot's plan files (plan_look.txt), on the stand-in server, over files the OLD image wrote.
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd)
source <(sed '/^say "0 the old server"/,$d' "$here/run.sh"); here=$(cd "$(dirname "$0")" && pwd); T=/root/looks/summary.txt; P=$R/options-clone/state/plans
all() { (cd $R/options-clone && find . -printf '%p %m %u %s %T@\n' | sort; find . -type f -exec sha256sum {} + | sort) | sha256sum; }
try() {  # wanted last word, what is tried
  local a b out; a=$(all); out=$(cd / && bash /root/plan_look 2>&1 | cut -c1-600); b=$(all)
  res "== $2"; res "$out"; [[ "$(tail -1 <<<"$out")" == "$1" ]] || res "   <<<<<< WANTED $1"; [[ "$a" == "$b" ]] || res "   <<<<<< THE FOLDER CHANGED"; }
other() { sed "s/\"closed\"/\"$1\"/; s/12-22-O-1/12-22-O-2/" $P/plan_2026-12-22-O-1.json > $P/plan_2026-12-22-O-2.json; chown 10031:10031 $P/plan_2026-12-22-O-2.json; try "$2" "one trade $1"; rm -f $P/plan_2026-12-22-O-2.json; }
files_to "$INFRA_OLD"; for a in api execution options-clone; do main_is $a OLD; done
plat up -d --wait postgres >/dev/null 2>&1; c=$(QD_IMAGE_API=$(img api-OLD) plat run -d --no-deps job serve --init | tail -1); sleep 25; docker rm -f "$c" >/dev/null
deploy api; deploy execution; deploy options-clone; bot_writes OLD 2026-12-22
J=$R/options-clone/journal; install -d -o 10031 -g 10031 $J
res "  the OLD image writes a journal: $(bot OLD 'from pathlib import Path; from quantdesk_options_clone.journal import Journal; j = Journal(Path("/data/journal/options_clone.jsonl")); j.init(); [j.write("check", n=i) for i in range(6)]; print(len(j.broken()), "breaks")' | tail -1)"
files_to "$INFRA_NEW"; main_is options-clone NEW
docker rmi -f "$(docker image inspect -f '{{.Id}}' "$(img options-clone-NEW)")" >/dev/null 2>&1   # as on the server: the new image is not there yet
written() { sed "s/^D=[^;]*;/D=$1;/" "$here/plan_look.txt" > /root/plan_look; grep -q "^D=$1; sudo docker run" /root/plan_look || res "HARNESS: the line"; }
now() { docker ps --no-trunc --format '{{.ID}} {{.Image}}' | sort; cat $R/releases/*.env*; }
g=$(dig options-clone-NEW); was=$(now)
docker stop ghcr >/dev/null; written "$g"; try STOP "the registry does not answer, the image not on the server"; docker start ghcr >/dev/null; sleep 3
written "sha256:$(printf 'a%.0s' {1..64})"; try STOP "a digest that does not exist"; written "${g%?}"; try STOP "one character missing"
written "$g"; try PASS "a finished trade, the new image not on the server yet"
docker stop ghcr >/dev/null; try PASS "the registry does not answer, the image already on the server"; docker start ghcr >/dev/null; sleep 3
for s in entering open exiting; do other $s STOP; done; other unresolved PASS
printf '{"trade_id": "2026-12-21-O-1"' > $P/plan_2026-12-21-O-1.json; chown 10031:10031 $P/plan_2026-12-21-O-1.json; try STOP "one file cut short"; rm -f $P/plan_2026-12-21-O-1.json
install -m 0600 -o root -g root $P/plan_2026-12-22-O-1.json $P/plan_2026-12-23-O-1.json; try STOP "one file of another owner, not readable"; rm -f $P/plan_2026-12-23-O-1.json
mv $P $P.away; mkdir $P; chown 10031:10031 $P; try PASS "an empty folder"; rmdir $P; try STOP "no such folder"; mv $P.away $P
F=$J/options_clone.jsonl; cp -p $F /root/journal
sed -i '4s/"n":2/"n":7/' $F; try STOP "journal: line 4 changed afterwards"; cp -p /root/journal $F
sed -i 3d $F; try STOP "journal: line 3 taken out"; cp -p /root/journal $F
truncate -s -1 $F; try STOP "journal: the last line has no end"; cp -p /root/journal $F
: > $F; try STOP "journal: empty"; rm -f $F; try STOP "journal: no file"; mv $J $J.away; try STOP "journal: no folder"; mv $J.away $J; cp -p /root/journal $F
try PASS "all put back"
[[ "$was" == "$(now)" ]] && res "before any deploy: containers and release files as before" || res "<<<<<< A CONTAINER OR A RELEASE FILE CHANGED"
say SUMMARY; cat $T; ! grep -q '<<<<<<\|HARNESS' $T
