#!/usr/bin/env bash
# The one-word look with the digest written into it beforehand: forward with the new one, on the way back with the old one.
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd)
source <(sed '/^say "0 the old server"/,$d' "$here/run.sh"); here=$(cd "$(dirname "$0")" && pwd); T=/root/looks/summary.txt
source <(grep -E '^cutdeploy\(\)' "$here/run.sh")
APPS="execution api console options-clone research"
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
for a in api console execution options-clone research; do deploy $a; fwd $a STOP "old version running"; bck $a PASS "old version running"; done
files_to "$INFRA_NEW"; for a in $APPS; do main_is $a NEW; done
for a in execution options-clone api research console; do deploy $a; fwd $a PASS "good deploy"; bck $a STOP "new version running"; done
for a in console research api options-clone execution; do back $a; bck $a PASS "good rollback"; fwd $a STOP "rolled back"; done
say "a wrong image is what main names: the deploy takes it, the line must not"
for a in execution api; do t=$(img $a-SICK); docker tag "$(img $a-NEW)" x >/dev/null 2>&1; printf 'FROM %s\nLABEL late=yes\n' "$(img $a-NEW)" | docker build -q -t "ghcr.io/algorythmos-ai/quantdesk-$a:main" - >/dev/null; docker push -q "ghcr.io/algorythmos-ai/quantdesk-$a:main" >/dev/null; deploy $a 0 "of an image that is not the release"; fwd $a STOP "another image than the release runs"; back $a; bck $a PASS "good rollback from it"; done
say "a new version that is not healthy: the script goes back by itself"
docker tag "$(img execution-SICK)" ghcr.io/algorythmos-ai/quantdesk-execution:main; docker push -q ghcr.io/algorythmos-ai/quantdesk-execution:main >/dev/null; deploy execution 1 "that fails"; bck execution PASS "after the script's own way back"; fwd execution STOP "after the script's own way back"
main_is execution NEW; cutdeploy execution before; deploy execution 0 "repeated after the cut"; fwd execution STOP "cut, then repeated"; bck execution STOP "cut, then repeated: file and container disagree"
docker stop ghcr >/dev/null; for a in api console options-clone research; do bck $a "$([[ $a == console || $a == api || $a == options-clone || $a == research ]] && echo PASS)" "the registry does not answer"; done; docker start ghcr >/dev/null
say SUMMARY; cat $T; ! grep -q '<<<<<<\|HARNESS' $T
