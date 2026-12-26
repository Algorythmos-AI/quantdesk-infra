#!/usr/bin/env bash
# The deploy with the id of the release written into the command: main right, main naming another image, no registry.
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
deploy api; deploy execution; files_to "$INFRA_NEW"
running() { docker ps --no-trunc --filter "label=com.docker.compose.service=$1" --format '{{.ID}}'; cat $R/releases/$1.env $R/releases/$1.env.previous 2>/dev/null; }
fixed() {  # app, wanted exit, wanted: same|new, what is tried
  local a b rc out; a=$(running $1); out=$($SBIN/qd-deploy "$1" "$(dig $1-NEW)" 2>&1); rc=$?; b=$(running $1)
  res "== $1: $4: exit $rc$([[ $rc == "$2" ]] || echo " <<<<<< WANTED $2"), container and release file $([[ "$a" == "$b" ]] && echo unchanged || echo changed)$([[ $3 == same && "$a" != "$b" || $3 == new && "$a" == "$b" ]] && echo ' <<<<<< NOT WANTED')"; res "$(tail -2 <<<"$out" | cut -c1-420)"; }
for a in execution api; do
  main_is $a OLD; fixed $a 2 same "main still names the old version"
  printf 'FROM %s\nLABEL late=yes\n' "$(img $a-NEW)" | docker build -q -t "ghcr.io/algorythmos-ai/quantdesk-$a:main" - >/dev/null; docker push -q "ghcr.io/algorythmos-ai/quantdesk-$a:main" >/dev/null
  fixed $a 2 same "main names another new image"; word $a "$(dig $a-OLD)" PASS "way-back line after the refusal"
  docker stop ghcr >/dev/null; fixed $a 2 same "the registry does not answer"; word $a "$(dig $a-OLD)" PASS "way-back line after the refusal"; docker start ghcr >/dev/null; sleep 3
  main_is $a NEW; fixed $a 0 new "main names the release"; word $a "$(dig $a-NEW)" PASS "forward line"
done
say SUMMARY; cat $T; ! grep -q '<<<<<<\|HARNESS' $T
