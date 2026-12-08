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
  research have no egress and send nothing themselves.
- **URL.** `https://hc-ping.com/<ping key>/<slug>` for success, `…/<slug>/fail` for a failure or a refusal,
  `…/<slug>/start` optionally at the start of a long run. The ping key is a secret (`qd-hc-ping-key`); it goes to
  curl in a config on stdin, never on a command line or in a log.
- **Body.** At most `exit <code>` or a fixed word. Never a symbol, price, quantity, account number or host name.
- **Never blocks.** 5-second timeout, errors ignored; a job never fails because healthchecks.io is down.
- **Slugs are lower-case `qd-…`** and are created by the owner exactly as below. Schedules use the Cron kind, time
  zone **America/New_York**. A grace covers the latest normal ping, early closes included.

## The checks

Only slugs something actually pings are created. Read from the code at the final heads (2026-11-29; market-data's
three from `ec1c2d2`, 2026-12-05).

| Slug | Who pings (where) | Schedule (Cron, NY) | Grace | A page means |
|---|---|---|---|---|
| `qd-execution` | execution, every 60 s while its journal is healthy (`quantdesk-execution` `jobs.HC_SLUG`) | period 1 min (Simple) | 1 min | **the gateway went silent or its journal is unhealthy: paged within 2 minutes.** The broker-side stops are the backstop; see kill-and-flatten.md |
| `qd-api-audit-anchor` | api's `audit-anchor` job (`/fail` on a broken chain) | `50 16 * * 1-5` | 30 min | the control audit chain was not verified and anchored |
| `qd-api-health-digest` | api's `health-digest` job (`/fail` when something is stale or down) | `0 7 * * 1-5` | 30 min | the morning digest did not run, or found a service down |
| `qd-anchor` | `qd-anchor` (host) | `*/15 9-16 * * 1-5` | 20 min | journals not anchored off the host |
| `qd-market-data-live` | `qd-md-live` (host), every 5 min 04:00–19:55: `GET /health` on market-data's address; 200 (`ok` or `degraded`) pings, a 503 or no answer pings `/fail` and the unit fails (market-data's own `liveness-ping` job of `ec1c2d2` would do the same from inside, but is not rendered: one fixed job address, `docs/runbooks/p2-record.md` defect 2) | `*/5 4-19 * * 1-5` | 10 min | **market-data is not answering `/health`, or the job that asks cannot run: no data, so no entries.** The 60 s heartbeat to the api shows the same on the console; this one is off the host |
| `qd-market-data-probe` | the `entitlement-probe` job at 06:30 (`/fail` with the exit code when SIP or OPRA did not answer 200) | `30 6 * * 1-5` | 15 min (the job's timeout is 300 s) | the pre-session entitlement check did not run or failed: market-data serves nothing until a probe passes |
| `qd-market-data-archive` | the `tape-archive` job at 17:00 (`/fail` with the exit code when a session's upload or verify failed) | `0 17 * * 1-5` | 35 min (the job's timeout is 1800 s) | the day's tape did not reach R2 verified; the next run seals and uploads what is still due |
| `qd-backup` | `qd-backup` (host) | `30 19 * * *` | 2 h | the nightly backup did not finish |
| `qd-restore-test` | `qd-restore-test` (host) | `0 12 * * 6` | 3 h | the backups could not be read back: fix before the next session |
| `qd-disk` | `qd-disk-check` (host), every 15 min: the free space of the filesystem that holds `/srv/quantdesk`; 15 GB or more pings, less (or a `df` that cannot be read) pings `/fail` and the unit fails, which pages through `qd-alert@` | period 15 min (Simple) | 20 min | **under 15 GB free on the data disk, or the check cannot run.** `sudo qd-status` shows the free space and the size of the market-data tape; [../docs/runbooks/incident.md](../docs/runbooks/incident.md), "disk low" |
| `qd-drill` | the owner, by hand | period 1 min (Simple) | 1 min | the P1 drill ("the dead-man page fires"); paused afterwards |

### Wanted, but nothing pings them yet (do not create them until the named repo sends the ping)

| Wanted check | Why | Who must add the ping |
|---|---|---|
| the engines' session jobs (gap-hunter `session`, options-clone `session`) | a session that never started is silent: the engine is jobs-only and has no egress | **quantdesk-api**, from the heartbeats it already receives (or the job's exit, through the api relay); the engines cannot reach healthchecks.io |
| the expiry sweep (11:55, 14:55) and the end-of-day reconcile | a missed do-not-exercise or reconcile is only seen in the journal | **quantdesk-execution** (its jobs run with the ping key in place) |
| a check of the gateway that the gateway cannot keep green itself | `qd-execution` is pinged by execution, so a gateway that is alive but wrong keeps it green | **quantdesk-api**, from execution's published snapshots |

Unit failures of every rendered job still page through `qd-alert@` (systemd `OnFailure`), so a job that crashes or
times out is never silent; the table above is about jobs that never start or a host that is gone.

## What the owner does when one pages

Open `sudo qd-status` on the host (IAP SSH), then the unit's journal or the container's log
(`docker compose -p qd-<app> logs --since 30m`). For anything involving open positions, start at
[../docs/runbooks/kill-and-flatten.md](../docs/runbooks/kill-and-flatten.md); otherwise
[../docs/runbooks/incident.md](../docs/runbooks/incident.md).
