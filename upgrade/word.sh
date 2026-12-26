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
  out=$(cd / && bash "$here/$2" 2>&1); res "  printed: [$out] after $((SECONDS - s)) s, then $(pgs)"
  for i in 1 2 3 4 5 6 7 8 9 10 11 12; do [[ "$(docker inspect -f '{{.State.Health.Status}}' "$(ex)")" == healthy && "$(python3 -c 'import json;print(json.load(open("/srv/quantdesk/execution/health.json"))["ts"][:0]+"x")' 2>/dev/null)" ]] && break; sleep 10; done
  sleep "$3"; told "$t0" "$1"; python3 -B "$here/look.py" "after: $1" $OKAY; }
pressed() {  # name, file, what: the terminal closed | ctrl-c, after 10 s, as an owner without root in a real terminal
  res "== $1, $3 after 10 s"; cp "$here/$2" /tmp/line; chmod 0644 /tmp/line; cp "$here/hang.py" /tmp/; chmod 0644 /tmp/hang.py
  (cd /tmp && runuser -u runner -- python3 -B /tmp/hang.py "$3") | tail -3 | tee -a $T
  sleep 3; res "  15 s: $(pgs)"; sleep 75; res "  90 s: $(pgs)"; sleep 60; res "  150 s: $(pgs); left running: $(pgrep -fc 'docker compose -p qd-platform ps -q postgres')"
  [[ "$(pgs)" == running/healthy* ]] || { res "   <<<<<< THE DATABASE STAYED AWAY"; docker start "$(pg)" >/dev/null; sleep 20; }; }
boot() {  # name, file: the script and docker both end inside the minute, docker comes back
  res "== $1: the server goes down after 15 s"; (cd / && bash "$here/$2" >/root/boot.txt 2>&1) & sleep 15; pkill -9 -f 'docker compose -p qd-platform ps -q postgres'; res "  before: $(pgs)"
  systemctl stop docker.socket docker; sleep 5; systemctl start docker; sleep 60; res "  60 s after docker came back: postgres $(pgs); order service $(docker inspect -f '{{.State.Status}}' "$(ex)")"
  "$SBIN/qd-up" 2>&1 | grep -iE 'postgres' | cut -c1-200 | tee -a $T; sleep 15; res "  after qd-up: $(pgs)"; }

res "== waiting until the pages of the deploys are out"; sleep 340
drill "A, the line of session 3, on the same New York day as the api deploy" drill_first.txt 60
docker restart "$(ex)" >/dev/null; sleep 340
drill "A, the safer line, order service started again before it" drill_a.txt 60
drill "A once more, the same day" drill_a.txt 60
drill "B, the order service started again while the database is away" drill_b.txt 200
for f in drill_first.txt drill_a.txt; do pressed "$f" $f "terminal closed"; pressed "$f" $f "ctrl-c"; done
res "== refusals"; touch $R/execution/armed; b=$(docker inspect -f '{{.State.StartedAt}}' "$(pg)"); for f in drill_a.txt drill_b.txt; do res "  $f with the armed file: [$(cd / && bash "$here/$f" 2>&1)]"; done; rm -f $R/execution/armed; [[ "$b" == "$(docker inspect -f '{{.State.StartedAt}}' "$(pg)")" ]] && res "  the database was not touched" || res "  <<<<<< TOUCHED"
boot "session 3's line" drill_first.txt
boot "the safer line" drill_a.txt
sleep 120; python3 -B "$here/look.py" "after both reboots" $OKAY
p=$(pg); docker rename "$p" away-pg; docker stop "$p" >/dev/null; docker rm "$p" >/dev/null
for f in drill_first.txt drill_a.txt drill_b.txt; do res "  $f without a postgres container: [$(cd / && bash "$here/$f" 2>&1)]"; done
say SUMMARY; cat $T; ! grep -q '<<<<<<\|HARNESS' $T
