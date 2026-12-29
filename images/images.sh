#!/usr/bin/env bash
# images.sh <api image> <api commit> <order service image> <its commit> <research image> <its commit> [<console image> <its commit>]
# The short look at the real images before an install: images as repo@sha256:..., commits those of main. No broker, no secret,
# no network inside. Give "-" as image to leave one out: it is then named as NOT checked and the end is not "all".
set -euo pipefail
K=$(cd "$(dirname "$0")" && pwd)
[[ $# -ge 6 ]] || { echo "usage: images.sh <api image> <commit> <order service image> <commit> <research image> <commit>" >&2; exit 2; }
api=$1 ac=$2 xs=$3 xc=$4 rs=$5 rc=$6 d=${3#*@} left=""
at() { curl -fsS --max-time 20 "https://raw.githubusercontent.com/Algorythmos-AI/$1/$2/$3" | tr -d '[:space:]'; }
if [[ $api != - ]]; then "$K/image-files.sh" api "$api" "$ac" "$(at quantdesk-api "$ac" CORE_SHA)"; else left+=" api"; fi
if [[ $xs != - ]]; then
  "$K/image-files.sh" execution "$xs" "$xc" "$(at quantdesk-execution "$xc" core.pin)"
  set +e; docker run --rm --network none "$xs" serve >/dev/null 2>&1; code=$?; set -e
  [[ $code == 3 ]] || { echo "DIFFERENT: the order service without secrets ended $code, not 3"; exit 1; }
  echo "same: the order service starts and refuses without secrets (3)"
else left+=" order-service"; fi
if [[ $rs != - ]]; then
  "$K/images-extra.sh" research "$rs"
  "$K/image-files.sh" research "$rs" "$rc"
  [[ $xs == - || ! $d =~ ^sha256:[0-9a-f]{64}$ ]] && { left+=" scorer-knows-build"; } || {
    docker run --rm --network none --entrypoint python "$rs" -c "
import sys; from quantdesk_research.rehearsal import armed as a
sys.exit(0 if '$d' in a.LATCH_BUILDS and '$d' in a.EVIDENCE_BUILDS else 'DIFFERENT: the scorer does not know $d')"
    echo "same: the scorer knows the order service's image $d"; }
else left+=" research"; fi
cs=${7:--} cc=${8:-}
if [[ $cs != - ]]; then "$K/images-extra.sh" console "$cs" "$cc"; else left+=" console"; fi
if [[ $api != - && $xs != - ]]; then  # one kill folder between the two real images, each with its own core
  v=$(docker volume create); trap 'docker volume rm -f "$v" >/dev/null' EXIT
  docker run --rm --network none -u 0 -v "$v:/control" --entrypoint python "$api" -c "import os; os.chown('/control', 10010, 10020); os.chmod('/control', 0o775)"
  P="import sys, datetime as dt; from pathlib import Path; from quantdesk_core.kill import KillFiles, KillState as S, KillError
k = KillFiles(Path('/control'), 'options_clone', engines=['options_clone', 'gap_hunter']); now = dt.datetime.now(dt.UTC)"
  w() { docker run --rm --network none -v "$v:/control" --entrypoint python "$api" -c "$P
$1"; }
  r() { got=$(docker run --rm --network none -v "$v:/control" --entrypoint python "$xs" -c "$P
s = k.read().state; print(0 if s is None else int(s))"); [[ $got == "$1" ]] || { echo "DIFFERENT: the order service reads kill $got, not $1 ($2)"; exit 1; }; }
  r 0 "no kill"
  for n in 1 2 3; do w "k.set(S($n), 'root', 'owner', 'IMAGE_CHECK', now)"; r "$n" "set by the api's image"; done
  w "
old = k.look('root').seen; k.set(S(3), 'root', 'owner', 'IMAGE_CHECK', now)
try: k.clear('root', 'owner', 'IMAGE_CHECK', now, seen=old)
except KillError as e: assert e.codes[0] == 'KILL_CHANGED', e.codes
else: sys.exit('DIFFERENT: a kill set since was cleared')"; r 3 "a clear of an older kill"
  w "k.clear('root', 'owner', 'IMAGE_CHECK', now, seen=k.look('root').seen)"; r 0 "cleared by its name"
  echo "same: the two images read one kill folder alike, and a kill set since stays"
fi
[[ -z $left ]] && echo "ALL looked at" || { echo "NOT looked at:$left"; exit 4; }
