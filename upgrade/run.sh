#!/usr/bin/env bash
# The whole way: the old versions with a past, the release in its order, the way back, forward again, and cut deploys.
# Every deploy, rollback and look is the host's own script, unchanged. Each step's exit code is written down; no step stops
# the run. Results: /root/looks/summary.txt.
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd); R=/srv/quantdesk; SBIN=/usr/local/sbin; T=/root/looks/summary.txt
mkdir -p /root/looks /opt/cut; install -m 0755 "$here/docker-cut" /opt/cut/docker
say() { printf '\n==================== %s  (%s)\n' "$*" "$(date -u +%T)"; }
res() { echo "$*" | tee -a $T; }
img() { sed -n "s/^$1 //p" /root/images.txt; }
dig() { img "$1" | sed 's/.*@//'; }
main_is() {  # the tag main of an app names this image from now on: a merge to main
  local app="$1" ref; ref=$(img "$app-$2"); /usr/bin/docker pull -q "$ref" >/dev/null
  /usr/bin/docker tag "$ref" "ghcr.io/algorythmos-ai/quantdesk-$app:main"; /usr/bin/docker push -q "ghcr.io/algorythmos-ai/quantdesk-$app:main" >/dev/null
  [[ "$($SBIN/qd-main-digest "$app" 2>/dev/null)" == "$(dig "$app-$2")" ]] || res "HARNESS: main of $app is not $2"; }
q() { local n="$1" want="$2" rc=0; shift 2; "$@" 2>&1 | cut -c1-700; rc=${PIPESTATUS[0]}; res "  step $n: exit $rc (wanted $want)$([[ $rc == "$want" ]] || echo '   <<<<<< DIFFERENT')"; }
deploy() { q "deploy $1 ${3:-}" "${2:-0}" "$SBIN/qd-deploy" "$1" "$($SBIN/qd-main-digest "$1" 2>/dev/null)"; }
back() { q "rollback $1 ${3:-}" "${2:-0}" "$SBIN/qd-rollback" "$1"; }
status() { "$SBIN/qd-status" --no-tape 2>/dev/null | sed -n '/^== QuantDesk/,/^kill/p;/^APP/,/^== last/p' | sed '$d'; }
files_to() { git -C $R/infra checkout -q "$1"; (cd $R/infra && install -m 0755 bin/qd-* secrets/qd-render-secrets secrets/qd-sm-read $SBIN/ && chmod 0644 $SBIN/qd-lib.sh); res "  host files: $(git -C $R/infra rev-parse --short HEAD)"; }
look() { local s="${3:-100}"; sleep "$s"; python3 -B "$here/look.py" "$1" "${2:-}"; }
plat() { docker compose -p qd-platform -f $R/infra/compose/qd-platform.yaml "$@"; }
logs() { docker compose -p "$1" logs --no-log-prefix --since "$3" "$2" 2>&1; }
events() { logs qd-execution execution "$1" | grep -oE '"event": "[a-z_]+"' | sort | uniq -c | sort -rn | head -40; }
apicodes() { logs qd-platform api "$1" | grep -oE 'KEY_SCOPE|scopes_unavailable|SCOPES_[A-Z_]+|auto_suspended|KEY_UNKNOWN|"code": ?"[A-Z_]+"' | sort | uniq -c; }

# the owner's look at the container itself, word for word as he pastes it
owner_look() { local out rc c
  case "$1" in execution) c='sudo docker inspect --format '"'{{.Config.Image}}'"' "$(sudo docker compose -p qd-execution ps -q execution)"' ;;
    api) c='sudo docker inspect --format '"'{{.Config.Image}}'"' "$(sudo docker compose -p qd-platform ps -q api)"' ;; esac
  out=$(cd / && bash -c "$c" 2>&1); rc=$?; echo "$out"; while read -r a b; do out=${out//$b/$a}; done < /root/images.txt; res "    the owner's look at $1 ($2): $out  exit $rc"; }
# a finished trade's plan, written and read by the bot's own image on the host's own folder, as its jobs run
bot() { docker run --rm --network none --user 10031:10031 -v $R/options-clone:/data --entrypoint python "$(img options-clone-$1)" -B -c "$2" 2>&1 | tail -3; }
bot_reads() { res "    the bot's $1 image reads: $(bot "$1" 'from pathlib import Path; from quantdesk_options_clone.plan import PlanStore; s = PlanStore(Path("/data/state/plans")); print([(p.trade_id, p.state, p.exit_fill, p.recorded) for p in s.load_all()], "damaged", getattr(s, "damaged", "no such word"))')"; }
bot_writes() { res "    the bot's $1 image writes: $(bot "$1" 'from pathlib import Path; from quantdesk_options_clone.plan import OptionPlan, PlanStore; PlanStore(Path("/data/state/plans")).save(OptionPlan("'"$2"'-O-1", "'"$2"'", "ABC", "ABC261224C00020000", "call", "retest", "PDH", 20.0, 19.0, None, 2.0, 2.0, 1.0, "09:50", state="closed", seq=2, fill=2.0, exit_fill=2.4, recorded=True)); print("ok")')"; }

# the owner's look at the bot's plan files with the new image, word for word as he pastes it (plan_look.txt); it must change nothing
plan_look() { local d=$R/options-clone/state a b out
  a=$(cd $R/options-clone && find . -printf '%p %m %u %s %T@\n' | sort | sha256sum; find $R/options-clone -type f -exec sha256sum {} + | sort | sha256sum); out=$(cd / && bash "$here/plan_look.txt" 2>&1 | cut -c1-500)
  b=$(cd $R/options-clone && find . -printf '%p %m %u %s %T@\n' | sort | sha256sum; find $R/options-clone -type f -exec sha256sum {} + | sort | sha256sum)
  res "    the look at the plan files ($1): $out"; [[ "$a" == "$b" ]] && res "      nothing changed on the disk" || res "      <<<<<< THE FOLDER CHANGED"; }
plan_looks() { local d=$R/options-clone/state/plans
  plan_look "a finished trade"
  printf '{"trade_id": "2026-12-21-O-1"' > $d/plan_2026-12-21-O-1.json; chown 10031:10031 $d/plan_2026-12-21-O-1.json; plan_look "one file cut short"; rm -f $d/plan_2026-12-21-O-1.json
  sed 's/"closed"/"open"/; s/12-22-O-1/12-22-O-2/' $d/plan_2026-12-22-O-1.json > $d/plan_2026-12-22-O-2.json; chown 10031:10031 $d/plan_2026-12-22-O-2.json; plan_look "one trade still open"; rm -f $d/plan_2026-12-22-O-2.json
  mv $d $d.away; plan_look "no such folder"; mv $d.away $d; }

say "0 the old server"
files_to "$INFRA_OLD"
for a in execution api options-clone; do main_is $a OLD; done
plat up -d --wait postgres >/dev/null 2>&1; res "  postgres up: exit $?"
c=$(QD_IMAGE_API=$(img api-OLD) plat run -d --no-deps job serve --init 2>/root/looks/init.txt | tail -1); sleep 25; docker logs "$c" 2>&1 | tail -5; docker rm -f "$c" >/dev/null; ls $R/api
deploy api; python3 -B "$here/act.py" past; res "  the owner's acts on the old control service: exit $?"
deploy execution; deploy options-clone
bot_writes OLD 2026-12-22; owner_look execution "old"; owner_look api "old"
look "0 old versions on their own days" "TRADE_STREAM_DOWN" 150; status; events 5m
docker exec "$(plat ps -q postgres)" pg_dump -U qd_admin quantdesk > /root/looks/before.sql

say "1 the host's files (secret already in the key map)"
files_to "$INFRA_NEW"; look "1 new host files, old versions" "TRADE_STREAM_DOWN" 40; status
echo 'QD_QUIET_HOURS=22:00-07:00 Australia/Sydney' > $R/owner/quiet-hours.env

say "2 order service"
for a in execution api options-clone; do main_is $a NEW; done
deploy execution; owner_look execution "5a, after step 5"; plan_looks; look "2 new order service, old control service" "TRADE_STREAM_DOWN" 150; status; events 3m; apicodes 3m
say "3 bot at once"
deploy options-clone; bot_reads NEW; bot_writes NEW 2026-12-23; look "3 new bot" "TRADE_STREAM_DOWN" 5
say "4 control service"
deploy api; owner_look api "after step 6"; look "4 new control service, old scope words" "TRADE_STREAM_DOWN,ARM_SOURCE_UNREACHABLE" 130; status; events 3m; apicodes 2m
say "5 the new scope words"
words_in() { cp -p $R/api/config/scopes.json /root/scopes.old; jq '.keys["auto-arm"]={"control":["auto_arm"],"read":["control"]}|.keys["gateway-1"].ingest+=["arm_taken","auto_suspended"]' /root/scopes.old > $R/api/config/.n; chown 10010:10010 $R/api/config/.n; chmod 0600 $R/api/config/.n; mv $R/api/config/.n $R/api/config/scopes.json; }
words_out() { cp -p /root/scopes.old $R/api/config/scopes.json; }
words_in; look "5 all new, new words" "TRADE_STREAM_DOWN" 130; events 2m; apicodes 90s
q "the requester's read of the state" 0 bash -c ". $SBIN/qd-lib.sh; qd_arm_state $SBIN"

say "6 a restart of everything new, no market data at all, then a market-data service with nothing in it"
docker restart "$(docker ps -q --filter label=com.docker.compose.service=execution)" "$(plat ps -q api)" >/dev/null; look "6a restarted, no market-data service" "TRADE_STREAM_DOWN,ARM_SOURCE_UNREACHABLE" 130
docker run -d --name nodata --network qd-internal --ip 172.30.0.21 --network-alias market-data -v "$here/standin.py:/s.py:ro" python:3.12-slim python /s.py nodata >/dev/null
docker restart "$(docker ps -q --filter label=com.docker.compose.service=execution)" >/dev/null; look "6b restarted, market-data answers 503" "TRADE_STREAM_DOWN" 130; status

say "7 the way back: order service, bot"
back execution; look "7a old order service on what the new one wrote, new control service with the new words" "TRADE_STREAM_DOWN" 150; status; events 3m; apicodes 3m
back options-clone; look "7b both back" "TRADE_STREAM_DOWN" 5
bot_reads OLD
say "8 the way back: control service, first WRONG (words left in), then right"
back api; look "8a old control service, new words left in the file" "TRADE_STREAM_DOWN,ARM_SOURCE_UNREACHABLE" 100; status; apicodes 90s
words_out; look "8b words out" "TRADE_STREAM_DOWN" 100; status
say "9 the way back: host files; containers made again from the old files"
files_to "$INFRA_OLD"; docker rm -f "$(docker ps -q --filter label=com.docker.compose.service=execution)" "$(plat ps -q api)" >/dev/null
q "qd-up without cloudflared and proxy of our own" 1 "$SBIN/qd-up"; look "9 all old again" "TRADE_STREAM_DOWN,ARM_SOURCE_UNREACHABLE" 130; status
cutdeploy() { CUT="$2" PATH=/opt/cut:$PATH "$SBIN/qd-deploy" "$1" "$(dig "$1-NEW")" 2>&1 | cut -c1-300; sleep 2; }
runs() {  # what the CONTAINER itself was made from, not what the release file says
  local c n; c=$(docker ps -aq --filter "label=com.docker.compose.service=$1" --filter label=com.docker.compose.oneoff=False | head -1)
  [[ -n "$c" ]] || { echo "NO CONTAINER"; return; }
  n=$(docker inspect -f '{{.Config.Image}} {{.State.Status}}/{{if .State.Health}}{{.State.Health.Status}}{{end}} made {{.Created}}' "$c"); while read -r a b; do n=${n//$b/$a}; done < /root/images.txt; echo "$n"; }
said() { local n; n=$("$SBIN/qd-status" --no-tape 2>/dev/null | sed -n "/^APP/,/^== base/s/^$1  *//p" | head -1); while read -r a b; do b=${b##*@sha256:}; n=${n//${b:0:12}/$a}; done < /root/images.txt; res "    qd-status says of $1: $(echo $n)"; }
after() { res "    after $1: container: $(runs "$2" | tr '\n' ';')  file: $(python3 -c "import act" 2>/dev/null; f=$(cat $R/releases/$2.env); while read -r a b; do f=${f//$b/$a}; done < /root/images.txt; echo "$f")  previous: $(f=$(cat $R/releases/$2.env.previous 2>/dev/null); while read -r a b; do f=${f//$b/$a}; done < /root/images.txt; echo "$f")"; }
say "9b the FIRST deploy of the release is cut: the old container was made from the old host files"
files_to "$INFRA_NEW"; after "before it" execution
cutdeploy execution before; after "the cut" execution; deploy execution 0 "repeated"; after "the repeat" execution; said execution; owner_look execution "first deploy cut"
q "the look at the setting of the automatic start (prints nothing: exit 1)" 1 docker compose -p qd-execution exec -T execution printenv QD_AUTO_ARM_DECISIONS
"$SBIN/qd-up" 2>&1 | grep execution; after "qd-up" execution
back execution 0 "as the cure"; after "the cure" execution; look "9b after the cure" "TRADE_STREAM_DOWN" 60
say "10 forward again, all"
files_to "$INFRA_NEW"; deploy execution 0 again; deploy options-clone 0 again; deploy api 0 again; words_in
look "10 forward again" "TRADE_STREAM_DOWN,ARM_SOURCE_UNREACHABLE" 130; status

for app in execution api; do
  [[ $app == api ]] && words_out
  say "11 $app cut during the pull"
  back $app 0 "to begin"; docker rmi -f "$(img $app-NEW)" >/dev/null 2>&1; cutdeploy $app pull; after "the cut in the pull" $app; deploy $app 0 "repeated"; after "the repeat" $app; said $app
  say "12 $app cut after the release file, before the container"
  back $app 0 "to begin"; cutdeploy $app before; after "the cut before the change" $app; deploy $app 0 "repeated"; after "the repeat" $app; said $app; owner_look $app "after the cut and the repeat"; status
  back $app 0 "as a cure"; after "the rollback as a cure" $app; deploy $app 0 "after the cure"; after "the deploy after the cure" $app
  say "13 $app cut there, the container gone too, then qd-up"
  back $app 0 "to begin"; cutdeploy $app before; docker rm -f "$(docker ps -q --filter label=com.docker.compose.service=$app)" >/dev/null; after "the container is gone" $app; deploy $app 0 "repeated"; after "the repeat" $app; said $app; "$SBIN/qd-up" 2>&1 | grep -E "$app"; after "qd-up" $app
  say "14 $app cut while the container is changed"
  back $app 0 "to begin"; CUT_S=2 cutdeploy $app during; after "the cut in the change" $app; deploy $app 0 "repeated"; after "the repeat" $app; said $app; "$SBIN/qd-up" 2>&1 | grep -E "$app"; sleep 45; after "qd-up and 45 s" $app
  ls -A $R/releases | tr '\n' ' '
done
words_in; look "14 after all cuts" "TRADE_STREAM_DOWN,ARM_SOURCE_UNREACHABLE" 110; status
say "15 a new order service that works and fails its health check: the script goes back by itself"
back execution 0 "to begin"; sleep 20; docker tag ghcr.io/algorythmos-ai/quantdesk-execution:sick ghcr.io/algorythmos-ai/quantdesk-execution:main; docker push -q ghcr.io/algorythmos-ai/quantdesk-execution:main >/dev/null
s=$SECONDS; deploy execution 1 "that fails"; res "    it took $((SECONDS - s)) s"; after "the script's own way back" execution; owner_look execution "after the script's own way back"; look "15 after the script's own way back" "TRADE_STREAM_DOWN" 130; status
say "the database, before and after"
docker exec "$(plat ps -q postgres)" pg_dump -s -U qd_admin quantdesk | sha256sum; grep -c . /root/looks/before.sql
tail -30 $R/deploy/deploys.jsonl | jq -c '[.app,.action,.result]'
say "SUMMARY"; cat $T
