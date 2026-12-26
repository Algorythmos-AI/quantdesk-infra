#!/usr/bin/env bash
# The one-word look (word.txt) on the stand-in server: good deploys, cut ones, no container, wrong digests.
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd)
source <(sed '/^say "0 the old server"/,$d' "$here/run.sh"); here=$(cd "$(dirname "$0")" && pwd); T=/root/looks/summary.txt
source <(grep -E '^cutdeploy\(\)' "$here/run.sh")
APPS="execution api console options-clone"
state() { cat $R/releases/*.env* | sha256sum; docker ps -a --no-trunc --format '{{.ID}} {{.Names}}' | sort | sha256sum; find $R -path $R/postgres -prune -o -path $R/infra -prune -o -type f -printf '%p\n' | sort | sha256sum; }
word() {  # app, wanted, what is tried, [a typed digest in place of the registry's]
  local c a b out err rc; c=$(sed "s/^A=execution;/A=$1;/" "$here/word.txt"); if [[ $# -ge 4 ]]; then c=${c/'$(sudo qd-main-digest $A 2>/dev/null)'/$4}; fi
  a=$(state); out=$(cd / && bash -c "$c" 2>/root/err); rc=$?; b=$(state); err=$(wc -c < /root/err)
  res "  $1: $3: [$out] exit $rc, error text $err bytes$([[ $out == "$2" ]] || echo "   <<<<<< WANTED $2")$([[ $a == "$b" ]] || echo '   <<<<<< SOMETHING CHANGED')"; }
say "the old versions"; files_to "$INFRA_OLD"; for a in $APPS; do main_is $a OLD; done
plat up -d --wait postgres >/dev/null 2>&1
c=$(QD_IMAGE_API=$(img api-OLD) plat run -d --no-deps job serve --init | tail -1); sleep 25; docker rm -f "$c" >/dev/null
deploy api; deploy console; deploy execution; deploy options-clone
for a in $APPS; do word $a PASS "old version deployed and named by main"; done
files_to "$INFRA_NEW"; for a in $APPS; do main_is $a NEW; done
for a in $APPS; do word $a STOP "new release is out, not deployed yet"; done
for a in execution api console options-clone; do cutdeploy $a before; deploy $a 0 "repeated after the cut"
  case $a in options-clone) word $a "$(grep -q "$(dig $a-NEW)" $R/releases/$a.env && echo PASS || echo STOP)" "cut, then repeated; release file: $(grep -o '@.*' $R/releases/$a.env | cut -c1-20)";; *) word $a STOP "first deploy cut, then repeated";; esac
  back $a 0 "the cure"; word $a STOP "after the rollback, main still names the new one"; word $a PASS "after the rollback, the old digest typed" "$(dig $a-OLD)"; deploy $a 0 "after the cure"; word $a PASS "good deploy"; done
for a in $APPS; do d=$(dig $a-NEW); l=${d: -1}; n=0; [[ $l == 0 ]] && n=1
  word $a PASS "the right digest typed" "$d"; word $a STOP "one character of the digest wrong" "${d%?}$n"; word $a STOP "one character missing" "${d%?}"; word $a STOP "sha256: forgotten" "${d#sha256:}"; word $a STOP "no digest" ""; done
word exection STOP "the app's name mistyped"
docker stop ghcr >/dev/null; for a in $APPS; do word $a STOP "the registry does not answer"; done; docker start ghcr >/dev/null; sleep 3
for a in execution api console; do c=$(docker ps -q --filter label=com.docker.compose.service=$a); docker stop "$c" >/dev/null; word $a STOP "container stopped"; docker rm "$c" >/dev/null; word $a STOP "no container"; done
i=$(img options-clone-NEW); docker rmi -f "$(docker image inspect -f '{{.Id}}' "$i")" >/dev/null; word options-clone STOP "its image is not on the server"
mv $R/releases/options-clone.env /root/away; word options-clone STOP "no release file"; mv /root/away $R/releases/options-clone.env
say SUMMARY; cat $T; ! grep -q '<<<<<<\|HARNESS' $T
