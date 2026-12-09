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
docs/runbooks/           go-live, kill and flatten, incident (and its write-up template), alert tiers (every
                         page and code), reboot, rollback drill, secret rotation, the weekly review, backup and
                         restore, the shared login, Telegram paging, the owner's P1 checklist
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
   is taken the same way: `git checkout` of the merge commit, `sudo /srv/quantdesk/infra/bin/qd-install-units` below
   (the checkout's copy: the installed one is the previous release's), then `qd-deploy` per app.
   `qd-deploy-notify` (weekdays 17:15 New York) compares each deployed app with its `:main` image by build time and
   pages, silently, only when main's image was built after the one the host runs: it is quiet while an app has no
   release, while the host runs the release, and while the host runs a later integration build.
   `sudo qd-install-units` installs the helpers, units and the firewall from the checkout, disarmed and outside
   the deploy window below. It restarts Docker and every container (market-data's streams drop), so it refuses
   inside the window.
3. Apps are deployed by digest: `sudo qd-deploy <app> sha256:<digest>`. The rules, as `bin/qd-lib.sh` implements them:
   - **Armed:** every app, `base` and `qd-install-units` are refused while trading is armed. Nothing overrides this.
   - **The deploy window:** Mon-Fri 04:00-20:00 New York, one constant (`QD_WINDOW_*`). Inside it execution,
     market-data, api, `qd-deploy base`, their rollbacks and `qd-install-units` are refused (holidays count as
     window days; an unreadable clock counts as inside), and from 15 minutes before it opens (03:45), because a
     pull and the health wait started then would end inside it. console and research are not gated; gap-hunter and
     options-clone are refused only while one of their job containers runs.
   - **The digest is the release:** `qd-deploy` refuses a digest that is not the one the app's `:main` tag names,
     and refuses when the registry cannot say. `--allow-non-main` deploys another build and is written to the
     deploy record; for execution, market-data and api it pages as well.
   - **Checked again before the change:** the image pull has a time limit (`QD_PULL_S`); arming, the window and
     running jobs are checked again after it, right before the first change (`refused-after-pull`). From the switch
     on, a dropped session or Ctrl-C does not stop the deploy: it finishes (or rolls back by itself), its output goes
     to `/srv/quantdesk/deploy/switch.log`; the same holds for `qd-rollback` from its first change and for `qd-deploy base`, and a success that nobody saw may be paged (best effort). `qd-install-units` takes the
     deploy lock and refuses while a job, the backup or the restore test runs.
   - **Health:** a service app must pass its health check; a jobs-only app must pass a start check (its `job`
     service run once on the new image with `--help`). On a failure `qd-deploy` rolls back by itself and pages.
   - **Emergencies:** `--override-window <REASON_CODE>` on `qd-deploy`, `qd-rollback` and `qd-install-units` opens
     the window for that one command. It is printed, recorded with its reason in `/srv/quantdesk/deploy/` and paged,
     right before the first change; an override that cannot be recorded is refused.

### The tape prune job (market-data PRs #17 and #21)

`jobs/market-data.yaml` names `tape-prune` (`prune --delete`, Mon-Fri 22:30 New York, 1800 s, 256M). Nothing here
checks which market-data image is deployed when `qd-install-units` renders it: a timer installed while market-data
still runs an image without the `prune` command fires at 22:30, the job exits non-zero and the unit pages. So for the
release that carries this file the order above is reversed, in this order, after 20:00 and disarmed:

1. `sudo qd-deploy market-data sha256:<digest>` with the `:main` digest of the market-data release that carries PRs #17
   and #21.
2. `git checkout` of this repository's release merge commit, then `sudo /srv/quantdesk/infra/bin/qd-install-units`.
   Both steps must be done the same evening before 22:30, or step 2 on a later evening; never step 2 alone.
3. On healthchecks.io create `qd-market-data-prune` as [monitoring/healthchecks.md](monitoring/healthchecks.md) gives it
   (Cron `30 22 * * 1-5`, America/New_York, grace 35 min).
4. Run one deleting pass by hand before relying on the timer, not between 22:30 and 23:00 (the timer's run) nor
   17:00-17:30 (the archive): `sudo qd-job market-data prune-hand job prune --delete`. It pings `qd-market-data-prune`.
   Read its log (`docker compose -p qd-market-data logs` does not hold a `run --rm` container's output: run it in the
   foreground, or as p2-report is run in docs/runbooks/p2-record.md, into a file): the `tape prune` line's
   `deleted_sessions`, and any `PRUNE_REMOTE_MISSING`, `PRUNE_REMOTE_SIZE_MISMATCH`, `PRUNE_REMOTE_CHECKSUM_MISMATCH`,
   `PRUNE_REMOTE_UNREACHABLE`, `PRUNE_REMOTE_UNREADABLE` or `PRUNE_UNREADABLE` code. Its R2 check has not met the real
   bucket before this run. A `PRUNE_REMOTE_*` code keeps the session (nothing is deleted); read it before the timer runs.

Every job on market-data's `job` service shares one fixed address, so two at once fail to start: the evening
`p2-report` by hand (40 minutes or more) runs in 20:05-22:15 and ends before 22:30, and a hand prune runs outside
17:00-17:30 and 22:30-23:00 and never beside `p2-report`. The retention is
market-data's `QD_MD_TAPE_RETENTION_DAYS` on the `job` service; unset, it is 7 days.

## What it never does

- It never holds a secret value, an account number or a host address. Secrets are names; values live in GCP
  Secret Manager, written by the owner.
- It never deploys by itself, never deploys while armed, never deploys execution, market-data, api or base inside
  the deploy window without the recorded and paged override (the other apps: the gate above), and never starts
  anything that places an order: that is `quantdesk-execution`,
  armed by the owner.
- It never gives a container a way out other than its allowlist, never lets a container reach the metadata server,
  and never lets the market-data container reach the trading host.
- It never touches the paper production (`trading-lab-research`, its host, its secrets or its accounts).
