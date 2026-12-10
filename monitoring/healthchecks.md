# Dead-man checks (healthchecks.io)

Off the VM, so a dead host, a dead Docker daemon or a dead gateway still pages. A new healthchecks.io account and
project ("quantdesk"), never the paper production's. Its alerts go to the owner's Telegram through healthchecks.io's
own Telegram integration (set up in its web UI; not the QuantDesk paging bot of
[../docs/runbooks/telegram-paging.md](../docs/runbooks/telegram-paging.md)), never to production's channels.

The QuantDesk account was created on 2026-11-29 on a **second address of the owner's, not the address production's
account uses**. The address is private and is not written in this repository: it is in the owner's password manager
(entry "healthchecks.io quantdesk") and in the owner's agent notes. Anyone signed in to healthchecks.io who does not
see the `quantdesk` project is in the wrong account.

## The ping contract

- **Who pings.** Host helpers ping directly (`qd_hc` in `bin/qd-lib.sh`). Apps ping with core's `HealthChecks`
  through the proxy (execution, market-data and api have `hc-ping.com` in their allowlist). The engines and
  research have no egress and send nothing themselves: for a job that cannot ping, its systemd unit does, from the
  host (`bin/qd-hc-ping`, the `PINGS` table in `bin/qd-render-units`).
- **URL.** `https://hc-ping.com/<ping key>/<slug>` for success, `…/<slug>/fail` for a failure or a refusal,
  `…/<slug>/start` optionally at the start of a long run. The ping key is a secret (`qd-hc-ping-key`); it goes to
  curl in a config on stdin, never on a command line or in a log.
- **Body.** At most `exit <code>` or a fixed word. Never a symbol, price, quantity, account number or host name.
- **Never blocks.** 5-second timeout, errors ignored; a job never fails because healthchecks.io is down.
- **Slugs are lower-case `qd-…`** and are created by the owner exactly as below. Schedules use the Cron kind, time
  zone **America/New_York**. A grace covers the latest normal ping, early closes included.

## The checks

Only slugs something actually pings are created. Read from the code at the final heads (2026-11-29; market-data's
three from `ec1c2d2`, 2026-12-05; `qd-market-data-prune` from PR #17 `3122f46`, at 22:30 from PR #21, merged as `a9babe8`, 2026-12-09).

| Slug | Who pings (where) | Schedule (Cron, NY) | Grace | A page means |
|---|---|---|---|---|
| `qd-execution` | execution, every 60 s while its journal is healthy (`quantdesk-execution` `jobs.HC_SLUG`) | period 1 min (Simple) | 1 min | **the gateway went silent or its journal is unhealthy: paged within 2 minutes.** The broker-side stops are the backstop; see kill-and-flatten.md |
| `qd-api-audit-anchor` | api's `audit-anchor` job (`/fail` on a broken chain) | `50 16 * * 1-5` | 30 min | the control audit chain was not verified and anchored |
| `qd-api-health-digest` | api's `health-digest` job (`/fail` when something is stale or down) | `0 7 * * 1-5` | 30 min | the morning digest did not run, or found a service down |
| `qd-anchor` | `qd-anchor` (host) | `*/15 9-16 * * 1-5` | 20 min | journals not anchored off the host |
| `qd-market-data-live` | `qd-md-live` (host), every 5 min 04:00–19:55: `GET /health` on market-data's address; 200 (`ok` or `degraded`) pings, a 503 or no answer pings `/fail` and the unit fails; on a 200 it also adds up `tape/dropped/*.json` and pages "market-data is dropping tape rows" itself when the total has grown (at most hourly; the ping and the unit stay a success) (market-data's own `liveness-ping` job of `ec1c2d2` would do the same from inside, but is not rendered: one fixed job address, `docs/runbooks/p2-record.md` defect 2) | `*/5 4-19 * * 1-5` | 10 min | **market-data is not answering `/health`, or the job that asks cannot run: no data, so no entries.** The 60 s heartbeat to the api shows the same on the console; this one is off the host |
| `qd-market-data-probe` | the `entitlement-probe` job at 06:30 (`/fail` with the exit code when SIP or OPRA did not answer 200) | `30 6 * * 1-5` | 15 min (the job's timeout is 300 s) | the pre-session entitlement check did not run or failed: market-data serves nothing until a probe passes |
| `qd-market-data-archive` | the `tape-archive` job at 17:00 (`/fail` with the exit code when a session's upload or verify failed) | `0 17 * * 1-5` | 125 min (the job's timeout is 7200 s and it pings only when it ends). **Owner step: raise the grace from 35 to 125 min in healthchecks.io before `qd-install-units` renders the 7200 s unit**, or a run longer than 35 min pages at 17:35 | the day's tape did not reach R2 verified; the next run seals and uploads what is still due |
| `qd-market-data-prune` | the `tape-prune` job (`prune --delete`) at 22:30, with its exit code (`/fail` on exit 1, a session past retention that could not be proven against its upload receipt and R2 and so was kept, or exit 2, a refusal: `TAPE_LOCKED`, a retention or bucket setting not valid). A listing by hand (`prune` without `--delete`) never pings. **Create it only after the market-data release that carries PR #17 is deployed and `sudo qd-install-units` has rendered `qd-market-data-tape-prune.timer`** | `30 22 * * 1-5` | 35 min (the job's timeout is 1800 s) | the local tape was not pruned: sessions past retention stay on the data disk. Nothing is lost (a session is deleted only against a verified receipt and R2); watch `qd-disk` |
| `qd-api-live` | `qd-stack-live` (host), every 5 min, all week: Docker's health for the api container; `running/healthy` pings; `starting`, a first bad read, and a round during a deploy or rollback send nothing; a second bad read in a row (or no container twice) pings `/fail` and the unit fails, which pages through `qd-alert@` as well | period 5 min (Simple) | 10 min | **the api is not healthy, or the host or Docker is gone.** No sign-in, no kill from the console: `sudo qd-kill` on the host still works |
| `qd-console-live` | `qd-stack-live`, the same for the console container | period 5 min (Simple) | 10 min | the console is not healthy |
| `qd-postgres-live` | `qd-stack-live`, the same for Postgres (`pg_isready`) | period 5 min (Simple) | 10 min | **Postgres is not accepting connections**: the api and execution cannot write |
| `qd-tunnel-live` | `qd-stack-live`, the same for cloudflared (its own readiness: a connection to the edge is up) | period 5 min (Simple) | 10 min | the tunnel is down: the console is not reachable from outside. This is not a request from outside through the tunnel (see "Wanted" below) |
| `qd-options-clone-session` | the unit `qd-options-clone-session.service`, once it has started the session job at 09:00 (`ExecStartPost`); a start after a failure pings again. **Create it only when `jobs/parked/options-clone.yaml` is moved out of `parked/`** | `0 9 * * 1-5` | 10 min | the session job was not started: no entries today. A job that starts and then fails pages through `qd-alert` |
| `qd-execution-expiry-sweep` | the unit `qd-execution-expiry-sweep.service` when a run ends (`ExecStopPost`): success by systemd's result, `/fail` otherwise. **Create it only when `jobs/parked/execution.yaml` is moved out of `parked/`** | `55 11,14 * * 1-5` | 10 min (the job's timeout is 120 s) | **an expiry sweep did not run or failed**: see expiry-day in kill-and-flatten.md |
| `qd-execution-eod-reconcile` | the unit `qd-execution-eod-reconcile.service` when the run ends, the same way. **Create it with the one above** | `45 16 * * 1-5` | 20 min (the job's timeout is 600 s) | the end-of-day reconcile did not run or failed |
| `qd-backup` | `qd-backup` (host) | `30 19 * * *` | 2 h | the nightly backup did not finish |
| `qd-restore-test` | `qd-restore-test` (host) | `0 12 * * 6` | 3 h | the backups could not be read back: fix before the next session |
| `qd-disk` | `qd-disk-check` (host), every 15 min: the free space of the filesystem that holds `/srv/quantdesk`; 15 GiB (`QD_DISK_MIN_GB`, in GiB) or more pings, less (or a `df` that cannot be read) pings `/fail` and the unit fails, which pages through `qd-alert@` | period 15 min (Simple) | 20 min | **under 15 GiB free on the data disk, or the check cannot run.** `sudo qd-status` shows the free space and the size of the market-data tape; [../docs/runbooks/incident.md](../docs/runbooks/incident.md), "disk low" |
| `qd-drill` | the owner, by hand | period 1 min (Simple) | 1 min | the P1 drill ("the dead-man page fires"); paused afterwards |

### Wanted, but nothing pings them yet (do not create them until the named repo sends the ping)

| Wanted check | Why | Who must add the ping |
|---|---|---|
| gap-hunter's `session` job | a session that never started is silent: the engine is jobs-only and has no egress. Its unit can ping the way options-clone's does (one line in `PINGS`) once the job is rendered | **quantdesk-infra**, when `jobs/parked/gap-hunter.yaml` leaves `parked/` |
| a session that started but stopped trading | the start ping says the job was started, not that it is still working | **quantdesk-api**, from the heartbeats it already receives |
| a check of the gateway that the gateway cannot keep green itself | `qd-execution` is pinged by execution, so a gateway that is alive but wrong keeps it green | **quantdesk-api**, from execution's published snapshots |
| a request from outside through the tunnel to the console | `qd-tunnel-live` reads cloudflared's own readiness on the host; a broken route, certificate or access rule at the edge keeps it green | a probe that runs off the host (nothing in these repositories does) |

Unit failures of every rendered job still page through `qd-alert@` (systemd `OnFailure`), so a job that crashes or
times out is never silent; the table above is about jobs that never start or a host that is gone. One job is started
again after a failure, options-clone's `session` (`RESTART` in `bin/qd-render-units`: 10 s apart, at most 3 starts in
8 hours, so 3 a session, never after exit 2 or 3); each of its failed runs pages at once ("stopped early"), and the unit's failure
pages when systemd gives up.

## What the owner does when one pages

Open `sudo qd-status` on the host (IAP SSH), then the unit's journal or the container's log
(`docker compose -p qd-<app> logs --since 30m`). For anything involving open positions, start at
[../docs/runbooks/kill-and-flatten.md](../docs/runbooks/kill-and-flatten.md); otherwise
[../docs/runbooks/incident.md](../docs/runbooks/incident.md).
