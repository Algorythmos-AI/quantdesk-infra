# Alert tiers

Every page has one tier and one first action for the owner. The tier is the first word after `QuantDesk` in the
page ([telegram-paging.md](telegram-paging.md)); the helpers set it with the priority they pass to `qd_page`
(`bin/qd-lib.sh`).

| Tier | Word in the page (priority) | Reaches the owner as | Means | Answer within |
|---|---|---|---|---|
| **URGENT** | `URGENT` (5) | Telegram, with sound | money, protection or the gateway may be affected now | minutes, at any hour of a session |
| **WARN** | `ALERT` (4), `NOTICE` (3) | Telegram, with sound | something failed or was refused; the desk protected itself or nothing is at risk yet | before the next session |
| **INFO** | `INFO` (1-2) | Telegram, silent; the 07:00 health digest | a summary or a notice; nothing failed | when convenient |

A dead-man alert from healthchecks.io ([../../monitoring/healthchecks.md](../../monitoring/healthchecks.md)) does not
carry these words: it is sent by healthchecks.io's own Telegram integration and names the check. Its tier is in the
second table.

Rules that hold for every page: fixed words only (no symbol, price, quantity, account number or host name); one
page per failing unit per hour; a page that cannot be sent never fails its caller on the host.

## Pages sent by the host

| Page (title) | Sent by | Tier | The one first action |
|---|---|---|---|
| `qd-execution… failed` (any execution job or unit) | `qd-alert@` | URGENT | Alpaca app: positions and their stops; then [incident.md](incident.md) |
| `qd-firewall failed` | `qd-alert@` | URGENT | Docker does not start without it: `journalctl -u qd-firewall`, then [reboot.md](reboot.md), section 5 |
| `qd-clock-check failed` | `qd-alert@` | URGENT | `chronyc tracking` and `chronyc sources`; do not arm until the offset is under 100 ms |
| `qd-anchor failed` | `qd-alert@` | URGENT | `journalctl -u qd-anchor`; fix before the next session ([backup-restore.md](backup-restore.md)) |
| `<app> is down: deploy and rollback both failed` | `qd-deploy` | URGENT | `sudo qd-status`; anything open at the broker: [kill-and-flatten.md](kill-and-flatten.md) |
| `<app> is down: rollback failed` | `qd-rollback` | URGENT | the same |
| `base services unhealthy after deploy` | `qd-deploy base` | URGENT | `sudo qd-status`, section "base services" |
| any other `qd-… failed` (a job, backup, restore test, secrets render, liveness check) | `qd-alert@` | WARN | `journalctl -u <unit>` and `sudo qd-status`; the row for that page in [incident.md](incident.md) |
| `deploy of <app> rolled back` | `qd-deploy` | WARN | nothing now: the previous image runs. Read the deploy record before trying again |
| `first deploy of <app> failed` | `qd-deploy` | WARN | the app is stopped and has no release: read the container's log, deploy a fixed digest |
| `rollback of <app> failed` | `qd-rollback` | WARN | the image from before the rollback runs again; [rollback-drill.md](rollback-drill.md), "What a failure looks like" |
| `root kill state <n> set on the host` | `qd-kill` | WARN | confirm it was you; [kill-and-flatten.md](kill-and-flatten.md), "After any kill" |
| `root kill cleared on the host` | `qd-kill` | WARN | confirm it was you; name it in the incident (no api audit row is written) |
| `release ready` | `qd-deploy-notify` | INFO | run the `qd-deploy` lines it names, outside the window and disarmed, when you choose to |

## Dead-man checks (healthchecks.io)

| Check | Tier | The one first action |
|---|---|---|
| `qd-execution` | URGENT | Alpaca app: positions and their stops (the broker-side stops are the backstop); then the host |
| `qd-market-data-live` (04:00-19:55 New York) | URGENT | no data means no entries: `sudo qd-status`, then market-data's log |
| `qd-anchor` | URGENT | as `qd-anchor failed` above |
| `qd-market-data-probe` | WARN | before 09:00: market-data serves nothing until a probe passes; `journalctl -u qd-market-data-entitlement-probe` |
| `qd-market-data-archive` | WARN | the next run uploads what is still due; `journalctl -u qd-market-data-tape-archive` |
| `qd-api-audit-anchor`, `qd-api-health-digest` | WARN | `journalctl -u qd-api-<job>`, then the console |
| `qd-backup`, `qd-restore-test` | WARN | fix before the next session ([backup-restore.md](backup-restore.md)) |

## Pages sent by the apps

api, execution and market-data send their own pages with the same words and priorities, and the api relays the
engines'. Each page carries a reason code; the first action for a code is in the runbook of the repository that owns
it (`quantdesk-execution`, `quantdesk-market-data`, `quantdesk-api`, `quantdesk-options-clone`), and for anything
about money, protection, reconciliation or the journal it is always [incident.md](incident.md), section 1.

## Checking the tiers reach the phone

Before the first arming, and after any change to paging: one page of each tier received and heard (or, for INFO,
seen without a sound).

| Tier | How to raise one without touching trading |
|---|---|
| URGENT | the `qd-drill` check of healthchecks.md (unpause, wait for its alert, pause again) |
| WARN | `sudo qd-kill 1` then `sudo qd-kill clear`, outside a session with nothing armed (two pages; the clear is kept in `control-audit`) |
| INFO | the next `release ready` notice or 07:00 digest |
