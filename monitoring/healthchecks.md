# Dead-man checks (healthchecks.io)

Off the VM, so a dead host, a dead Docker daemon or a dead gateway still pages. A new healthchecks.io account and
project ("quantdesk"), never the paper production's. Its ntfy integration uses the QuantDesk topic (`qd-ntfy-topic`),
never production's.

## The ping contract

- **Who pings.** Host helpers ping directly (`qd_hc` in `bin/qd-lib.sh`). execution, market-data and api may
  reach `hc-ping.com` through the proxy and ping their own checks. The engines have no egress; the **api** pings
  their checks from the heartbeats they publish to it. The `*-alive` checks of the gateway and the engines are
  pinged by the api, so a dead gateway cannot keep its own check green.
- **URL.** `https://hc-ping.com/<ping key>/<slug>` for success, `…/<slug>/fail` for a failure or a refusal,
  `…/<slug>/start` optionally at the start of a long run. The ping key is a secret (`qd-hc-ping-key`); it goes to
  curl in a config on stdin, never on a command line or in a log.
- **Body.** At most `exit <code>` or a fixed word. Never a symbol, price, quantity, account number or host name.
- **Never blocks.** 5-second timeout, errors ignored; a job never fails because healthchecks.io is down.
- **Slugs are lower-case `qd-…`** and are created by the owner exactly as below. Schedules use the Cron kind, time
  zone **America/New_York**. A grace covers the latest normal ping, early closes included.

## The checks

| Slug | Who pings | Schedule (Cron, NY) | Grace | A page means |
|---|---|---|---|---|
| `qd-execution-alive` | api, every 30 s while execution's heartbeat is fresh | period 1 min (Simple) | 1 min | **the gateway went silent: paged within 2 minutes** (plan, section 4). The broker-side stops are the backstop; see kill-and-flatten.md |
| `qd-market-data-alive` | api, while market-data's freshness is inside its SLO | period 1 min (Simple) | 2 min | market data stale or down (entries stop by themselves) |
| `qd-gap-hunter-alive` | api, from the engine's heartbeat to execution (every ≤ 10 s; 30 s silence = kill 1), in session | `*/1 9-16 * * 1-5` | 3 min | the engine stopped in session (its working orders are cancelled by execution) |
| `qd-options-clone-alive` | api, from the engine's heartbeat, in session | `*/1 9-16 * * 1-5` | 3 min | as above |
| `qd-api-alive` | api itself | period 1 min (Simple) | 2 min | the api, the tunnel's backend or the host is down |
| `qd-expiry-sweep` | api, when execution reports the 14:55 DNE sweep (expiry days; on other days the job reports "nothing expiring") | `55 14 * * 1-5` | 20 min | the do-not-exercise sweep did not run: act before 15:00 ET (kill-and-flatten.md) |
| `qd-reconcile` | api, when execution reports the end-of-day reconciliation | `25 16 * * 1-5` | 1 h 30 min | the broker reconciliation did not run or did not end clean (a mismatch also pages by itself and blocks the next arming) |
| `qd-anchor` | `qd-anchor` (host) | `*/15 9-16 * * 1-5` | 20 min | journals not anchored off the host |
| `qd-backup` | `qd-backup` (host) | `30 19 * * *` | 2 h | the nightly backup did not finish |
| `qd-restore-test` | `qd-restore-test` (host) | `0 12 * * 6` | 3 h | the backups could not be read back: fix before the next session |
| `qd-drill` | the owner, by hand | period 1 min (Simple) | 1 min | the drill in owner-p1-checklist.md (P1 acceptance: "the dead-man page fires"); paused afterwards |

Eleven checks, inside the free plan's twenty. The four `*-alive` checks of the apps are created at P1 but stay
**paused** until the app is deployed, or they page for something that does not run yet.

## What the owner does when one pages

Open `sudo qd-status` on the host (IAP SSH), then the unit's journal or the container's log
(`docker compose -p qd-<app> logs --since 30m`). For anything involving open positions, start at
[../docs/runbooks/kill-and-flatten.md](../docs/runbooks/kill-and-flatten.md); otherwise
[../docs/runbooks/incident.md](../docs/runbooks/incident.md).
