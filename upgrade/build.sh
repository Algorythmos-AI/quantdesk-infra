#!/usr/bin/env bash
# Builds the images of both versions from their own sources and Dockerfiles, and serves them on this runner alone under
# the registry's name. One thing is added to each: the stand-in's certificate authority.
set -euo pipefail
git config --global --add safe.directory '*'
mkdir -p /root/src /root/tls; cd /root/src
get() { git init -q "$2"; git -C "$2" fetch -q --depth 1 "https://github.com/Algorythmos-AI/quantdesk-$1.git" "$3"; git -C "$2" checkout -q --detach FETCH_HEAD; [[ "$(git -C "$2" rev-parse HEAD)" == "$3" ]]; }
get core core "$CORE_SHA"
cd /root/tls
openssl req -x509 -newkey rsa:2048 -nodes -days 5 -keyout ca.key -out ca.pem -subj "/CN=stand-in" 2>/dev/null
openssl req -newkey rsa:2048 -nodes -keyout leaf.key -out leaf.csr -subj "/CN=stand-in" 2>/dev/null
printf 'subjectAltName=DNS:ghcr.io,DNS:paper-api.alpaca.markets,DNS:api.telegram.org,DNS:api.pushover.net,DNS:hc-ping.com\nbasicConstraints=CA:FALSE\nextendedKeyUsage=serverAuth\n' > leaf.ext
openssl x509 -req -in leaf.csr -CA ca.pem -CAkey ca.key -CAcreateserial -days 5 -extfile leaf.ext -out leaf.pem 2>/dev/null
chmod 0644 ./*; cd /root/src
docker pull -q registry:2; docker pull -q nginx:1.27-alpine; docker pull -q python:3.12-slim
docker pull -q postgres:16.16-alpine3.24@sha256:f2f98726820d0342055351c6e9d36e705f5bfffb3dd53ff556325114b08afb6d
build() {   # app when sha
  local app="$1" d="$1-$2" sha="$3" u
  get "$app" "$d" "$sha"
  case "$app" in
    execution) cp -R core "$d/_core"; docker build -q -t "src-$d" "$d" ;;
    *) docker build -q --build-context core=core -t "src-$d" "$d" ;;
  esac
  u=$(docker inspect -f '{{.Config.User}}' "src-$d")
  mkdir -p "wrap-$d"; cp /root/tls/ca.pem "wrap-$d/"
  printf 'FROM src-%s\nUSER root\nCOPY ca.pem /ca.pem\nRUN python -c "import certifi; open(certifi.where(), chr(97)).write(open(chr(47)+chr(99)+chr(97)+chr(46)+chr(112)+chr(101)+chr(109)).read())"\nUSER %s\n' "$d" "$u" > "wrap-$d/Dockerfile"
  docker build -q -t "ghcr.io/algorythmos-ai/quantdesk-$app:sha-$sha" "wrap-$d"
}
build execution old "$EXECUTION_OLD"; build execution new "$EXECUTION_NEW"
build api old "$API_OLD"; build api new "$API_NEW"
build options-clone old "$CLONE_OLD"; build options-clone new "$CLONE_NEW"
# an order service that starts and works but never passes its health check, and an api the same
for a in execution api; do n=EXECUTION_NEW; [[ $a == api ]] && n=API_NEW
  printf 'FROM ghcr.io/algorythmos-ai/quantdesk-%s:sha-%s\nHEALTHCHECK CMD ["false"]\nLABEL sick=yes\n' "$a" "${!n}" | docker build -q -t "ghcr.io/algorythmos-ai/quantdesk-$a:sick" -
done
# a small substitute for the console: it starts and is healthy, nothing more
for v in "$CONSOLE_OLD" "$CONSOLE_NEW"; do printf 'FROM python:3.12-slim\nLABEL v=%s\nHEALTHCHECK --interval=2s CMD ["true"]\nCMD ["sleep","infinity"]\n' "$v" | docker build -q -t "ghcr.io/algorythmos-ai/quantdesk-console:sha-$v" -; done
# and for research, which has jobs only: it answers its start check, nothing more
for v in "$RESEARCH_OLD" "$RESEARCH_NEW"; do printf 'FROM python:3.12-slim\nLABEL r=%s\nENTRYPOINT ["true"]\n' "$v" | docker build -q -t "ghcr.io/algorythmos-ai/quantdesk-research:sha-$v" -; done
# the registry, by its real name, on this machine
docker network create registry-net >/dev/null
docker run -d --name registry --network registry-net registry:2 >/dev/null
cat > /root/tls/nginx.conf <<'N'
events {}
http { client_max_body_size 0; server { listen 443 ssl; ssl_certificate /tls/leaf.pem; ssl_certificate_key /tls/leaf.key;
  location = /token { default_type application/json; return 200 '{"token":"local"}'; }
  location /v2/ { proxy_pass http://registry:5000; proxy_set_header Host $http_host; proxy_set_header X-Forwarded-Proto https; proxy_read_timeout 900; } } }
N
docker run -d --name ghcr --network registry-net -p 127.0.0.1:443:443 -v /root/tls:/tls:ro -v /root/tls/nginx.conf:/etc/nginx/nginx.conf:ro nginx:1.27-alpine >/dev/null
echo "127.0.0.1 ghcr.io" >> /etc/hosts
install -D /root/tls/ca.pem /etc/docker/certs.d/ghcr.io/ca.crt
cp /root/tls/ca.pem /usr/local/share/ca-certificates/stand-in.crt; update-ca-certificates >/dev/null
sleep 3
: > /root/images.txt
for t in $(docker images --format '{{.Repository}}:{{.Tag}}' | grep '^ghcr.io/algorythmos-ai/'); do
  docker push -q "$t" >/dev/null
  dg=$(curl -fsSI -H 'Accept: application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.v2+json, application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.list.v2+json' "https://ghcr.io/v2/${t#ghcr.io/}" 2>/dev/null | tr -d '\r' | sed -n 's/^[Dd]ocker-[Cc]ontent-[Dd]igest: //p') || dg=""
  [[ -n "$dg" ]] || { r=${t%:*}; dg=$(curl -fsSI -H 'Accept: application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.v2+json, application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.list.v2+json' "https://ghcr.io/v2/${r#ghcr.io/}/manifests/${t##*:}" | tr -d '\r' | sed -n 's/^[Dd]ocker-[Cc]ontent-[Dd]igest: //p'); }
  a=${t#ghcr.io/algorythmos-ai/quantdesk-}; a=${a%:*}; k=${t##*:}
  w=SICK; for o in "$EXECUTION_OLD" "$API_OLD" "$CLONE_OLD" "$CONSOLE_OLD" "$RESEARCH_OLD"; do [[ $k == "sha-$o" ]] && w=OLD; done; for o in "$EXECUTION_NEW" "$API_NEW" "$CLONE_NEW" "$CONSOLE_NEW" "$RESEARCH_NEW"; do [[ $k == "sha-$o" ]] && w=NEW; done
  echo "$a-$w ghcr.io/algorythmos-ai/quantdesk-$a@$dg" >> /root/images.txt
done
cat /root/images.txt
