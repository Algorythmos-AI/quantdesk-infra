#!/usr/bin/env bash
# The database away for a minute, disarmed and flat: the order service running, and started again meanwhile.
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd)
source <(sed '/^say "0 the old server"/,$d' "$here/run.sh"); here=$(cd "$(dirname "$0")" && pwd); T=/root/looks/summary.txt
source <(grep -E '^cutdeploy\(\)' "$here/run.sh")
APPS="execution api"
state() { cat $R/releases/*.env* | sha256sum; docker ps -a --no-trunc --format '{{.ID}} {{.Names}}' | sort | sha256sum; find $R -path $R/postgres -prune -o -path $R/infra -prune -o -type f -printf '%p\n' | sort | sha256sum; }
line() { sed "s/^A=execution; D=[^;]*;/A=$1; D=$2;/" "$here/word.txt"; }
word() {  # app, digest written in, wanted, what is tried
  local a b out err; line "$1" "$2" > /root/line; grep -q "^A=$1; D=$2; G=" /root/line || res "HARNESS: the line of $1"
  a=$(state); out=$(cd / && bash /root/line 2>/root/err); b=$(state); err=$(wc -c < /root/err)
  res "  $1: $4: [$out] error text $err bytes$([[ $out == "$3" ]] || echo "   <<<<<< WANTED $3")$([[ $a == "$b" ]] || echo '   <<<<<< SOMETHING CHANGED')"; }
fwd() { word "$1" "$(dig $1-NEW)" "$2" "forward line, $3"; }; bck() { word "$1" "$(dig $1-OLD)" "$2" "way-back line, $3"; }
files_to "$INFRA_OLD"; for a in $APPS; do main_is $a OLD; done
plat up -d --wait postgres >/dev/null 2>&1
c=$(QD_IMAGE_API=$(img api-OLD) plat run -d --no-deps job serve --init | tail -1); sleep 25; docker rm -f "$c" >/dev/null
deploy api; deploy execution; files_to "$INFRA_NEW"
main_is execution NEW; main_is api NEW; deploy execution; deploy api
pg() { docker ps -aq --filter label=com.docker.compose.project=qd-platform --filter label=com.docker.compose.service=postgres | head -1; }
ex() { docker ps -aq --filter label=com.docker.compose.service=execution --filter label=com.docker.compose.oneoff=False | head -1; }
pgs() { docker inspect -f '{{.State.Status}}/{{.State.Health.Status}} restart={{.HostConfig.RestartPolicy.Name}}' "$(pg)"; }
OKAY=TRADE_STREAM_DOWN,ARM_SOURCE_UNREACHABLE,ENTITLEMENT_LOST
told() { python3 -B "$here/drill.py" "$1" "$(docker inspect -f '{{.State.FinishedAt}}' "$(pg)")" "$(docker inspect -f '{{.State.StartedAt}}' "$(pg)")" "$2" | tee -a $T; }
drill() {  # name, file, seconds to wait afterwards
  local t0 s out; res "== $1"; python3 -B "$here/look.py" "before: $1" $OKAY; t0=$(date +%s.%N); s=$SECONDS
  out=$(cd / && if [[ $2 == plain ]]; then plain; else bash "$here/$2"; fi 2>&1); res "  printed: [$out] after $((SECONDS - s)) s, then $(pgs)"
  for i in 1 2 3 4 5 6 7 8 9 10 11 12; do [[ "$(docker inspect -f '{{.State.Health.Status}}' "$(ex)")" == healthy && "$(python3 -c 'import json;print(json.load(open("/srv/quantdesk/execution/health.json"))["ts"][:0]+"x")' 2>/dev/null)" ]] && break; sleep 10; done
  sleep "$3"; told "$t0" "$1"; python3 -B "$here/look.py" "after: $1" $OKAY; }
pressed() {  # name, file, what: the terminal closed | ctrl-c, after 10 s, as an owner without root in a real terminal
  res "== $1, $3 after 10 s"; cp "$here/$2" /tmp/line; chmod 0644 /tmp/line; cp "$here/hang.py" /tmp/; chmod 0644 /tmp/hang.py
  (cd /tmp && runuser -u runner -- python3 -B /tmp/hang.py "$3") | tail -3 | tee -a $T
  sleep 3; res "  15 s: $(pgs)"; sleep 75; res "  90 s: $(pgs)"; sleep 60; res "  150 s: $(pgs); left running: $(pgrep -fc 'docker compose -p qd-platform ps -q postgres')"
  [[ "$(pgs)" == running/healthy* ]] || { res "   <<<<<< THE DATABASE STAYED AWAY"; docker start "$(pg)" >/dev/null; sleep 20; }; }
boot() {  # name, file: the script and docker both end inside the minute, docker comes back
  res "== $1: the server goes down after 15 s"; (cd / && bash "$here/$2" >/root/boot.txt 2>&1) & sleep 15; pkill -9 -f 'docker compose -p qd-platform ps -q [p]ostgres'; res "  before: $(pgs)"
  systemctl stop docker.socket docker; sleep 5; systemctl start docker; sleep 60; res "  60 s after docker came back: postgres $(pgs); order service $(docker inspect -f '{{.State.Status}}' "$(ex)")"
  "$SBIN/qd-up" 2>&1 | grep -iE 'postgres' | cut -c1-200 | tee -a $T; sleep 15; res "  after qd-up: $(pgs)"; }

X=$R/execution; J=$X/journal/execution.jsonl
keep() { cp "$J" "/root/looks/journal-$1.jsonl"; }
short() { res "  $1: arm rows $(grep -c '"type":\s*"arm"' $J), disarm rows $(jq -c 'select(.type=="disarm")|.reason_code' $J | tr '\n' ' '), latches $(ls $X/latches | tr '\n' ' '), armed file $([[ -e $X/armed ]] && echo yes || echo no), marker of a suspension $([[ -e $X/auto-arm-suspended ]] && echo yes || echo no), api: $(python3 -B "$here/act.py" state | tail -1 | cut -c1-200)"; }
fresh() { docker stop "$(ex)" >/dev/null; python3 -B "$here/act.py" disarm >/dev/null; rm -rf $X; cp -a /root/clean $X; docker start "$(ex)" >/dev/null; sleep 160; }
hand() {  # an arming by hand, by the owner's own call; taken by the running order service, or else written as it would write it
  python3 -B "$here/act.py" arm | cut -c1-100; sleep 25; local n; n=$(jq -c 'select(.type=="arm")|.expires_at' $J | tail -1); python3 -B "$here/act.py" record > /root/record.json
  if [[ "$n" == "$(jq -c .expires_at /root/record.json)" ]]; then res "  the order service took the arming by itself"; else
    res "  the order service did not take it ($(docker logs --since 40s "$(ex)" 2>&1 | grep -oE '"codes": \[[^]]*\]|arm_refused[^}]*' | tail -1 | cut -c1-200)): the row is written into its journal while it is stopped"
    docker stop "$(ex)" >/dev/null; docker run --rm --network none --user 10020:10020 -v $X:/data -v /root/record.json:/r.json:ro --entrypoint python "$(img execution-NEW)" -B -c 'import json; from pathlib import Path; from quantdesk_execution.outbox.journal import Journal; Journal(Path("/data/journal/execution.jsonl")).append(json.load(open("/r.json")))' 2>&1 | tail -2; docker start "$(ex)" >/dev/null; sleep 45; fi; }
sleep 340; docker stop "$(ex)" >/dev/null; cp -a $X /root/clean; docker start "$(ex)" >/dev/null; sleep 160
N=0; snap() { N=$((N+1)); local d; d=/root/looks/snap/$(printf %02d $N)-$(tr -c 'a-zA-Z0-9\n' - <<<"$1"); mkdir -p "$d"; cp $J $X/pages.jsonl "$d/"; (cd $X && ls -A latches; ls auto-arm-suspended reconcile_block.json disarms.json armed 2>/dev/null) > "$d/left.txt"; ls -A $R/control > "$d/control.txt"; }
half() {  # the pager sends one page of a code per half hour (UTC): a case begins in a new one
  local w=$(( 1800 - $(date +%s) % 1800 + 45 )); res "  waiting $w s for a new half hour"; sleep $w; }
want() { local l; l=$(tail -1 /root/said); [[ "$l" == "$2" ]] && res "  ENDING of $1 as wanted: $l" || res "  <<<<<< ENDING of $1: [$l], wanted [$2]"; }
DOWN="STOP: THE DATABASE IS STILL DOWN"; ELSE="STOP: the database is back, but something else is not right"; NONE="STOP: nothing was stopped"
say_line() { snap "before $1"; (cd / && bash "$here/$1" 2>&1) | tee /root/said; sleep 45; snap "after $1 $(tail -1 /root/said)"; }
half; snap "before CASE A"; drill "CASE A" final_a.txt 60; snap "after CASE A"; grep -q 'printed: \[PASS\]' $T || res "  <<<<<< CASE A did not say PASS"; short after
fresh; half; snap "before CASE B"; drill "CASE B" final_b.txt 200; snap "after CASE B"; [[ $(grep "left the server" $T | grep -c "arm_source_unreachable") == 2 ]] || res "  <<<<<< A PAGE DID NOT LEAVE THE SERVER"; [[ $(grep -c 'printed: \[PASS\]' $T) == 2 ]] || res "  <<<<<< CASE B did not say PASS"; short after
for f in final_a.txt final_b.txt; do for k in "terminal closed" "ctrl-c"; do snap "before $f $k"; pressed "$f" $f "$k"; sleep 60; snap "after $f $k"; done; done
S=$(docker inspect -f '{{range .Mounts}}{{.Source}}{{"\n"}}{{end}}' "$(pg)" | grep /secrets/ | head -1); [[ -n "$S" ]] || res "HARNESS: no file to take away"
for f in final_a.txt final_b.txt; do
  res "== $f: the start fails (a file of the database is not there)"; (sleep 12; mv "$S" "$S.away") & say_line $f; want $f "$DOWN"; res "  $(pgs)"
  say_line final_cure.txt; want "the cure, fault still there" "$DOWN"; mv "$S.away" "$S"; say_line final_cure.txt; want "the cure" PASS; res "  $(pgs)"; sleep 60
  res "== $f: the order service does not come back"; (sleep $([[ $f == final_a.txt ]] && echo 30 || echo 110); docker stop "$(ex)" >/dev/null) & say_line $f; want $f "$ELSE"; res "  $(pgs)"; docker start "$(ex)" >/dev/null; sleep 90
  touch $X/armed; say_line $f; want "$f, armed file present" "$NONE"; rm -f $X/armed; done
snap "before reboot"; boot "final_a" final_a.txt; snap "after reboot"; say_line final_cure.txt; want "the cure after a reboot" PASS; res "  $(pgs)"
sleep 90; short "at the end"; p=$(pg); docker stop "$p" >/dev/null; docker rm "$p" >/dev/null; for f in final_a.txt final_b.txt; do say_line $f; want "$f, no postgres container" "$NONE"; done
say SUMMARY; cat $T; ! grep -q '<<<<<<\|HARNESS' $T
