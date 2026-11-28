#!/usr/bin/env bash
# Boots the hardened base services of compose/qd-platform.yaml (read-only root, cap_drop ALL, no-new-privileges,
# fixed non-root uids, tmpfs) on a laptop or CI runner and checks they become healthy and do what they must:
# postgres creates its three login roles from secrets; the proxy answers. Needs a Docker daemon.
# cloudflared is not started (it needs a real tunnel token). Never run this on quantdesk-host.
set -euo pipefail
cd "$(dirname "$0")"
QD_TEST_SECRETS=$(mktemp -d "$PWD/.secrets.XXXXXX")   # under the checkout: Docker VMs on a Mac mount only $HOME
export QD_TEST_SECRETS
for n in postgres_password api_db_password research_db_password execution_db_password; do
  head -c 24 /dev/urandom | od -An -tx1 | tr -d ' \n' > "$QD_TEST_SECRETS/$n"
done
chmod 0644 "$QD_TEST_SECRETS"/*        # test passwords; on the host they are 0400 and owned by uid 70
dc() { docker compose -p qd-stack-test -f ../../compose/qd-platform.yaml -f override.yaml "$@"; }
# shellcheck disable=SC2329  # called by the EXIT trap
cleanup() {
  dc down -v --remove-orphans >/dev/null 2>&1 || true
  for n in qd-internal qd-engines qd-egress; do docker network rm "$n" >/dev/null 2>&1 || true; done
  rm -rf "$QD_TEST_SECRETS"
}
trap cleanup EXIT
docker network create --internal --subnet 172.30.0.0/24 qd-internal >/dev/null
docker network create --internal --subnet 172.30.1.0/24 qd-engines >/dev/null
docker network create --subnet 172.30.2.0/24 qd-egress >/dev/null

dc up -d --no-deps --wait --wait-timeout 120 postgres egress-proxy
fail=0
cid=$(dc ps -q postgres)
roles=$(docker exec "$cid" psql -U qd_admin -d quantdesk -Atc "select string_agg(rolname, ',' order by rolname) from pg_roles where rolname like 'qd_%'")
if [[ "$roles" == "qd_admin,qd_api,qd_execution,qd_research" ]]; then echo "ok   postgres: roles $roles"; else echo "FAIL postgres roles: $roles"; fail=1; fi
# The api migrates on `serve`: qd_api must be able to create tables (public and readmodel); research reads them.
ddl=$(docker exec "$cid" psql -U qd_api -d quantdesk -Atc "create table public.t_ddl(x int); create table readmodel.t_ddl(x int); select 'ddl-ok'" 2>&1 | tail -1)
if [[ "$ddl" == ddl-ok ]]; then echo "ok   postgres: qd_api has DDL rights"; else echo "FAIL qd_api DDL: $ddl"; fail=1; fi
rd=$(docker exec "$cid" psql -U qd_research -d quantdesk -Atc "select count(*) from public.t_ddl" 2>&1 | tail -1)
if [[ "$rd" == 0 ]]; then echo "ok   postgres: qd_research reads the api's tables"; else echo "FAIL qd_research read: $rd"; fail=1; fi
for svc in postgres egress-proxy; do
  c=$(dc ps -q "$svc")
  ro=$(docker inspect -f '{{.HostConfig.ReadonlyRootfs}} {{.HostConfig.CapDrop}} {{.Config.User}} {{.HostConfig.CgroupParent}}' "$c")
  echo "ok   $svc runs hardened: $ro"
  [[ "$ro" == "true [ALL] "* ]] || { echo "FAIL $svc is not hardened"; fail=1; }
done
exit "$fail"
