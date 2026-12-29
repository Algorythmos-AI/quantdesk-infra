#!/usr/bin/env bash
# The install with the order service stopped, on a stand-in host: a throwaway GitHub runner with real systemd, real Docker
# (live-restore), the real scripts, networks, firewall, proxy and Postgres, and the real order service images.
# NEVER on quantdesk-host. Not real here: the tunnel (a sleeping container), the secrets (made up), the pages (their hosts
# resolve to this machine). While the order service runs the proxy has no way out, so nothing reaches a broker with a
# made-up key; the way out is open only while it is stopped.
#   standin.sh <old infra commit> <new infra commit> <old execution digest> <new execution digest>
set -uo pipefail
[[ "${GITHUB_ACTIONS:-}" == true && "$(id -u)" == 0 && ! -e /srv/quantdesk ]] || { echo "only as root on a fresh GitHub runner" >&2; exit 2; }
here=$(cd "$(dirname "$0")" && pwd); src=$1 old=$2 new=$3 olddig=$4 newdig=$5
R=/srv/quantdesk; bad=0
step() { printf '\n===== %s  %s\n' "$(date -u +%H:%M:%S)" "$*"; }
want() { local n=$1; shift; if "$@"; then echo "ok   $n"; else echo "FAIL $n"; bad=$((bad+1)); fi; }
die() { echo "STOPPED: $*"; docker ps -a; exit 1; }
state() { docker compose -p qd-execution ps -a --format '{{.Service}} {{.State}}'; }
runs() { docker inspect -f '{{.State.Running}} {{.State.Health.Status}} {{.Config.Image}}' "$(docker compose -p qd-execution ps -q execution)"; }
proxy() { docker compose -p qd-platform ps -q egress-proxy; }
cut_off() { docker network disconnect qd-egress "$(proxy)"; }
open_up() { docker network connect --ip 172.30.2.2 qd-egress "$(proxy)"; }
ref() { echo "ghcr.io/algorythmos-ai/quantdesk-execution@$1"; }

step "0 the stand-in host"
printf '127.0.0.1 api.telegram.org api.pushover.net hc-ping.com\n' >> /etc/hosts
install -d /etc/quantdesk $R /run/quantdesk/secrets/host
git config --global --add safe.directory "*"
git clone -q "$src" /srv/standin-src; cd /srv/standin-src || exit 2
git config user.name standin; git config user.email standin@example.invalid
# shellcheck disable=SC2034  # read as ${!w}
for w in old new; do
  git checkout -q --detach "${!w}" || die "no commit ${!w}"
  python3 "$here/patch.py" . && git commit -qam "stand-in: a sleeping tunnel" && git branch -f "s-$w"
done
git branch -f main s-old
git clone -q -b main /srv/standin-src $R/infra; cd / || exit 2
[[ $(docker info -f '{{.CgroupDriver}}') == systemd ]] || die "Docker does not use systemd's cgroups"
sed -n '/path: \/etc\/docker\/daemon.json/,/^  - path/p' $R/infra/gcp/vm/cloud-init.yaml | sed -n '/^      {/,/^      }/p' > /etc/docker/daemon.json
jq . /etc/docker/daemon.json || die "daemon.json"
useradd --system --no-create-home qd-secrets 2>/dev/null || true
install -d /etc/systemd/system/qd-secrets.service.d
printf '[Service]\nExecStart=\nExecStart=/bin/true\nExecStopPost=\n' > /etc/systemd/system/qd-secrets.service.d/standin.conf
python3 "$here/made_up.py" $R/infra || die "no made-up secrets"
printf 'QD_TELEGRAM_BOT_TOKEN=1234:standin\nQD_TELEGRAM_CHAT_ID=1\n' > /etc/quantdesk/paging
printf '%s\n' "$GHCR_USER" > /etc/quantdesk/ghcr-user
( umask 077; printf '%s\n' "$GHCR_TOKEN" > /run/quantdesk/secrets/host/ghcr_read_token ); unset GHCR_TOKEN
install -d -o 70 -g 70 -m 0700 $R/postgres/data
install -d -o 10020 -g 10020 $R/execution $R/execution/journal; install -d -o 10010 -g 10020 -m 0775 $R/control
install -d $R/policy $R/owner/execution $R/releases $R/deploy $R/auto-arm/decisions
printf '{"env":"paper","allow":{"standin":"PA0STANDIN01"},"deny":["PA0STANDIN99"]}\n' > $R/policy/accounts.json
echo QD_ACCOUNT_REF=standin > $R/owner/execution/account.env
systemctl restart docker || die "Docker does not start with the host's daemon.json"
echo "live restore: $(docker info --format '{{.LiveRestoreEnabled}}')"

step "0a the host as it is now: infra $old, order service $olddig"
$R/infra/bin/qd-install-units; echo "exit $? (1 is right here: no proxy runs yet)"
( set -o pipefail; cd $R/infra && /usr/local/sbin/qd-up ); echo "exit $?"
want "postgres and proxy run" test "$(docker compose -p qd-platform ps --format '{{.Service}} {{.Health}}' | sort | tr '\n' ' ')" = "cloudflared healthy egress-proxy healthy postgres healthy "
systemctl reset-failed docker.service   # the runner's own starts count towards systemd's limit of three a minute
/usr/local/sbin/qd-install-units; rc=$?; (( rc )) && journalctl -u docker.service --no-pager -n 40; want "the old infra installs clean once the proxy runs (exit $rc)" test $rc = 0
docker pull -q "$(ref "$olddig")" || die "cannot pull the old order service"
echo "QD_IMAGE_EXECUTION=$(ref "$olddig")" > $R/releases/execution.env
docker run --rm --network none -e QD_ACCOUNT_REF=standin -v $R/execution:/data "$(ref "$olddig")" init; echo "journal: exit $?"
cut_off
/usr/local/sbin/qd-up; rc=$?; want "qd-up starts the old order service (exit $rc)" test $rc = 0
runs; [[ "$(runs)" == "true healthy $(ref "$olddig")" ]] || { docker logs --tail 40 "$(docker compose -p qd-execution ps -aq execution)"; die "the old order service is not healthy here: nothing after this would prove anything"; }
jq -c '{status, checks: [.checks[]? | select(.status != "ok") | .name + " " + .code]}' $R/execution/health.json

step "3.1-3.3"
want "live restore" test "$(docker info --format '{{.LiveRestoreEnabled}}')" = true
git -C /srv/standin-src branch -f main s-new; git -C $R/infra fetch -q
want "origin/main is the new infra" test "$(git -C $R/infra rev-parse origin/main)" = "$(git -C /srv/standin-src rev-parse s-new)"
step "3.5 stop"
# no broker here, so no flat view of its own: one made up in its form, as of now
n=$(date -u +%Y-%m-%dT%H:%M:%S+00:00); printf '{"schema":"quantdesk-execution/flat-view@1","ts":"%s","as_of":"%s","positions":0,"working_orders":0}\n' "$n" "$n" > $R/execution/flat-view.json
t0=$(date +%s); docker compose -p qd-execution stop execution; echo "took $(( $(date +%s) - t0 )) s"
want "3.5 execution exited" test "$(state)" = "execution exited"
got=$(bash -c '. /usr/local/sbin/qd-lib.sh; qd_trade_state'); echo "$got"; tail -3 $R/execution/journal/execution.jsonl | jq -c '{ts, schema, type}'; want "3.5b still flat while stopped (view made up)" test "$got" = flat
pid_pg=$(docker inspect -f '{{.State.StartedAt}}' "$(docker compose -p qd-platform ps -q postgres)")
open_up
step "3.6 checkout, 3.7 install"
git -C $R/infra checkout -q origin/main && git -C $R/infra log -1 --format='HEAD is now at %h'
t0=$(date +%s); $R/infra/bin/qd-install-units > /tmp/iu.txt 2>&1; rc=$?; grep -v "^$" /tmp/iu.txt | tail -50; echo "exit $rc, took $(( $(date +%s) - t0 )) s"
want "3.7 exit 0" test $rc = 0
want "3.7 tunnel opened (200)" grep -q "tunnel opened (200)" /tmp/iu.txt
want "postgres was not restarted" test "$pid_pg" = "$(docker inspect -f '{{.State.StartedAt}}' "$(docker compose -p qd-platform ps -q postgres)")"
want "3.9 the stopped order service stays stopped through Docker's restart" test "$(state)" = "execution exited"
step "3.7b from the order service's own address"
got=$(for u in https://paper-api.alpaca.markets/v2/account https://api.telegram.org; do docker run --rm --network qd-internal --ip 172.30.0.20 --read-only --cap-drop ALL --security-opt no-new-privileges curlimages/curl:8.23.0@sha256:3fb7e13e5d179a845c97d78204f3f1064d1907037f26a3ebf91710571151fd93 -s -o /dev/null --max-time 10 -x http://172.30.0.2:3128 -w '%{http_connect}\n' "$u"; done)
echo "$got"; want "3.7b 200 twice" test "$got" = $'200\n200'
step "3.8 timers"
n=$(systemctl list-timers 'qd-*' --all --no-legend --no-pager | wc -l); systemctl list-timers 'qd-*' --all --no-pager | grep auto-arm; echo "timers: $n"
want "qd-auto-arm.timer is there" systemctl is-active --quiet qd-auto-arm.timer
cut_off

step "6.1 the new order service onto the stopped one"
t0=$(date +%s); qd-deploy execution "$newdig"; rc=$?; echo "exit $rc, took $(( $(date +%s) - t0 )) s"; tail -5 $R/deploy/switch.log
want "6.1 exit 0" test $rc = 0
want "6.1 running, healthy, the new image" test "$(runs)" = "true healthy $(ref "$newdig")"
want "6.1 the way back is the old image" grep -qxF "QD_IMAGE_EXECUTION=$(ref "$olddig")" $R/releases/execution.env.previous
jq -c '{status, checks: [.checks[]? | select(.status != "ok") | .name + " " + .code]}' $R/execution/health.json

step "W2 the way back"
qd-rollback execution; rc=$?; echo "exit $rc"; want "W2 back on the old image" test "$rc $(runs)" = "0 true healthy $(ref "$olddig")"

step "6.0 the other way: stopped, then qd-up"
docker compose -p qd-execution stop execution; want "stopped" test "$(state)" = "execution exited"
qd-up; rc=$?; echo "exit $rc"; want "6.0 qd-up starts the same version" test "$rc $(runs)" = "0 true healthy $(ref "$olddig")"
step "6.1 as a normal deploy after 6.0"
qd-deploy execution "$newdig"; rc=$?; want "deploy on the running one" test "$rc $(runs)" = "0 true healthy $(ref "$newdig")"

step "a new image that cannot start, onto a stopped service: does the deploy put the old one back?"
docker compose -p qd-execution stop execution
mv $R/policy/accounts.json $R/policy/accounts.away        # the order service then refuses to start
( sleep 45; mv $R/policy/accounts.away $R/policy/accounts.json ) &
QD_HEALTH_WAIT_S=40 qd-deploy execution "$olddig" --allow-non-main; rc=$?; wait
echo "exit $rc"; tail -6 $R/deploy/switch.log
want "a failed deploy says so (exit 1) and the version before runs again" test "$rc $(runs)" = "1 true healthy $(ref "$newdig")"

step "W5 infra back, order service stopped"
docker compose -p qd-execution stop execution; open_up
git -C $R/infra checkout -q s-old 2>/dev/null || git -C $R/infra checkout -q "$(git -C /srv/standin-src rev-parse s-old)"
$R/infra/bin/qd-install-units > /tmp/iu2.txt 2>&1; rc=$?; tail -3 /tmp/iu2.txt; want "W5 exit 0 and 200" test "$rc $(grep -c 'tunnel opened (200)' /tmp/iu2.txt)" = "0 1"
cut_off
want "still stopped after W5" test "$(state)" = "execution exited"
step "W6 qd-rollback onto the stopped order service"
sed -n 's/^QD_IMAGE_[A-Z_]*=.*@//p' $R/releases/execution.env.previous
qd-rollback execution; rc=$?; echo "exit $rc"; tail -4 $R/deploy/switch.log
want "W6 the old image runs, healthy" test "$rc $(runs)" = "0 true healthy $(ref "$olddig")"
step "the deploy record"; jq -c '[.action,.app,.result]' $R/deploy/deploys.jsonl
echo; if (( bad )); then echo "STAND-IN: $bad FAILED"; exit 1; fi; echo "STAND-IN: all passed"
