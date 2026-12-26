#!/usr/bin/env bash
# The one-word look BEFORE any deploy, with the ids that the release files name written into it.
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
for a in api console execution options-clone research; do deploy $a; done
files_to "$INFRA_NEW"; for a in $APPS; do main_is $a NEW; done
keep() { mkdir -p /root/looks/$1; cp $R/releases/*.env /root/looks/$1/; chmod -R a+rX /root/looks/$1; }
five() { for a in $APPS; do word $a "$(sed -n 's/.*@//p' $R/releases/$a.env)" "$([[ $1 == good || $a == options-clone || $a == research ]] && echo PASS || echo STOP)" "$2"; done; }
say "1 good: nothing deployed yet"; keep case1; five good "case 1, the id its release file names"
say "2 the release file names another image, which is on the host; the container is the old one"
for a in $APPS; do docker pull -q "$(img $a-NEW)" >/dev/null; cp -p $R/releases/$a.env /root/$a.keep; sed -i "s|=.*|=$(img $a-NEW)|" $R/releases/$a.env; done
keep case2; five other "case 2, the id its release file names"
for a in $APPS; do word $a "$(dig $a-OLD)" STOP "case 2, the true old id written in"; done
for a in $APPS; do cp -p /root/$a.keep $R/releases/$a.env; done; five good "files put back"
say SUMMARY; cat $T; ! grep -q '<<<<<<\|HARNESS' $T
