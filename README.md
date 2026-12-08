# quantdesk-infra

The infrastructure of QuantDesk, the live-money desk on Alpaca: the host bootstrap, one Docker Compose project per
app, the egress proxy, the firewall, secrets rendering, deploy and rollback, backups and anchors, monitoring, the
runbooks, and the architecture blueprint ([docs/architecture.md](docs/architecture.md)).

It runs on `quantdesk-host`, one GCP VM in a project only the owner can reach. **Everything here is run on the
host by the owner.** This repository produces files, scripts and runbooks; nothing in it reaches a host or a cloud
project by itself. The one exception is the owner's written, scoped deviation from D-030 for P1 and P2, recorded in
[docs/runbooks/p1-record.md](docs/runbooks/p1-record.md) and [docs/runbooks/p2-record.md](docs/runbooks/p2-record.md)
("Deviation from D-030, recorded"): an agent ran the named non-secret GCP and host steps in the owner's own signed-in
session, never with a secret value, an order or another project.

## Layout

```
docs/architecture.md     the blueprint (plan sections 1-11, made concrete for this host)
docs/secrets.md          which app gets which secret (names only)
docs/runbooks/           go-live, kill and flatten, incident, alert tiers, reboot, rollback drill, secret
                         rotation, backup and restore, the shared login, Telegram paging, the owner's P1 checklist
gcp/                     project bootstrap (owner steps) and vm/cloud-init.yaml (first boot)
compose/                 qd-platform, qd-execution, qd-market-data, qd-gap-hunter, qd-options-clone, qd-research
egress-proxy/squid.conf  the per-container egress allowlist
secrets/                 qd-render-secrets, qd-sm-read and the manifest
systemd/                 quantdesk.slice, the qd-* services and timers, docker.service's drop-ins
bin/                     qd-deploy, qd-rollback, qd-status, qd-render-units, qd-job, qd-hc-ping, qd-stack-live,
                         qd-secrets-after, qd-up, qd-install-units,
                         qd-firewall, qd-networks, qd-backup, qd-restore-test, qd-anchor, qd-alert,
                         qd-clock-check, qd-disk-check, qd-md-live, qd-deploy-notify, qd-proxy-check, qd-kill,
                         qd-lib.sh
jobs.schema.json         the jobs.yaml schema; jobs/<app>.yaml are the vendored copies the host renders
monitoring/              healthchecks.io checks and the ping contract; SLO definitions
ci/                      repository checks (compose hardening, secrets manifest, no production secret names)
tests/                   pytest, the deploy tests with test doubles (tests/stubs), proxy-test, stack-test
```

## How to run (development)

```bash
make ci            # what CI runs; prints SKIP for any tool this machine lacks
make proxy-test    # needs a Docker daemon: proves market-data cannot reach the trading host
make stack-test    # needs a Docker daemon: boots the hardened postgres and proxy
```
Python tools come from the shared venv `../.venv` (`uv pip install pyyaml pytest jsonschema yamllint`).

## How it is deployed

1. The owner bootstraps the project and VM ([gcp/project-bootstrap.md](gcp/project-bootstrap.md)) and follows
   [docs/runbooks/owner-p1-checklist.md](docs/runbooks/owner-p1-checklist.md).
2. The host holds a checkout of this repository at `/srv/quantdesk/infra`. Since 2026-12-06 (P2 step 3e in
   [docs/runbooks/p2-record.md](docs/runbooks/p2-record.md)) it is at the first release, `4fe54dd` (#41, the merge
   commit on `main`), and api, console and market-data run the `:main` image digests of that release. A later release
   is taken the same way: `git checkout` of the merge commit, `sudo qd-install-units` below, then `qd-deploy` per app.
   `qd-deploy-notify` (weekdays 17:15 New York) compares each deployed app with its `:main` image by build time and
   pages, silently, only when main's image was built after the one the host runs: it is quiet while an app has no
   release, while the host runs the release, and while the host runs a later integration build.
   `sudo qd-install-units` installs the helpers, units and the firewall from the checkout, outside the session and
   disarmed. It restarts Docker and every container (market-data streams drop); during P2 run it only before 04:00
   or after 20:00 New York.
3. Apps are deployed by digest: `sudo qd-deploy <app> sha256:<digest>`. It refuses every app while trading is armed
   and rolls back by itself on a failed health check. The session gate per app, as `QD_APPS` in `bin/qd-lib.sh`
   implements it: execution, market-data and `qd-deploy base` are refused in session (Mon-Fri 09:00-16:30 New York;
   holidays count as sessions; an unreadable clock counts as in session); gap-hunter and options-clone are refused
   only while one of their job containers runs; api, console and research are not gated in code. For those three
   the owner's rule is discipline, not code: no host deploy Mon-Fri 09:00-16:30 New York.

## What it never does

- It never holds a secret value, an account number or a host address. Secrets are names; values live in GCP
  Secret Manager, written by the owner.
- It never deploys by itself, never deploys while armed, never deploys execution, market-data or base in session
  (the other apps: the gate above), and never starts anything that places an order: that is `quantdesk-execution`,
  armed by the owner.
- It never gives a container a way out other than its allowlist, never lets a container reach the metadata server,
  and never lets the market-data container reach the trading host.
- It never touches the paper production (`trading-lab-research`, its host, its secrets or its accounts).
