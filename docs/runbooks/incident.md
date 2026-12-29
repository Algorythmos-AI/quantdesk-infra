# Incident

For any page about money, protection, reconciliation, the journal or the gateway: act first, then write it down.

## 1. Act (minutes)

1. **Are positions open, and are they protected at the broker?** Console Live page, or `sudo qd-status` and the
   Alpaca app. If anything is unprotected or behaving oddly: [kill-and-flatten.md](kill-and-flatten.md) state 1
   at least.
2. **Is it still happening?** A burst of orders, a stale feed, a clock jump: kill state 2 or 3.
3. Do not deploy, roll back or restart execution while armed; `qd-deploy` refuses anyway. Disarm first. A fix that
   cannot wait for 20:00 New York goes out disarmed with `--override-window <REASON_CODE>` (recorded and paged);
   name the reason code in the write-up.

## 2. Look (read-only)

```bash
sudo qd-status
journalctl -u 'qd-*' --since '1 hour ago'
sudo docker compose -p qd-execution logs --since 1h execution
sudo docker compose -p qd-platform logs --since 1h egress-proxy | grep TCP_DENIED   # who tried to go where
tail -n 20 /srv/quantdesk/deploy/deploys.jsonl
chronyc tracking
```
A denied `hc-ping.com:443` every 30 seconds is the host itself: `qd-trade-watch` asks whether the proxy still answers, while
the order service does not see the broker and a trade may be open.

Logs are JSON, one event per line, with no secrets. Pages carry no symbol or price: the detail is on the host.

## 3. Decide

| Page | First step |
|---|---|
| reconcile mismatch | arming is blocked by itself; compare execution's journal with Alpaca's activities for the day; explain every line |
| journal write failure | entries stopped by themselves; check the disk (`df -h /srv`), the journal's last lines, the chain |
| gateway silent (`qd-execution`) | Alpaca app: positions and their stops; then the host |
| engine heartbeat lost (the engine is held at kill 1 and its intents are refused `ENGINE_HEARTBEAT_LOST`; after 10 minutes with its trade open the order service closes the trade, latches, disarms and pages `LATCH_ENGINE_SILENT`; execution's health snapshot carries `heartbeat_age_s`) | `journalctl -u 'qd-<engine>-*' --since today`; the hold lifts when the heartbeat returns |
| expiry sweep failed (`qd-execution-expiry-sweep`) | before 15:00 ET: do-not-exercise by hand in the Alpaca app ([kill-and-flatten.md](kill-and-flatten.md), "Expiry day") |
| data stale | entries stop by themselves; `qd-market-data` logs, the stream status, any 429 ([shared-login.md](shared-login.md)) |
| clock skew | `chronyc sources`; execution disarms at 2 s |
| deploy rolled back | nothing urgent: the previous image runs; read the deploy record |
| anchor, backup, restore test | fix before the next session ([backup-restore.md](backup-restore.md)) |
| session started again (`qd-options-clone-session stopped early`) | the engine reloads its plans and the off-switches it keeps on disk or in its journal. Two it keeps in memory only (pages lost; the poll keeps failing) start cleared, so entries can be on again after a restart: if entries were off for one of those before the stop, turn them off again (the engine's entries-off file, or kill state 1), then read `journalctl -u qd-options-clone-session`. A crash, a container killed for memory (exit 137) included, is started again; a `systemctl stop` is not (whether it pages depends on how `timeout` reports the stop: see the trial below). After the third start in 8 hours systemd starts it no more (the second page, `qd-options-clone-session failed`, URGENT), and refuses a manual start too: while a position is open, start it again for exits only, as a unit with the same limits and paging (it outlives the SSH or Cloud Shell session): `sudo systemctl reset-failed qd-options-clone-session.service`, then `sudo systemd-run --collect --unit=qd-options-clone-exits --slice=quantdesk.slice -p RuntimeMaxSec=27000 -p KillMode=mixed -p OnFailure=qd-alert@qd-options-clone-exits.service.service -p 'ExecStopPost=-/usr/bin/docker rm -f qd-options-clone-session' -E TZ=UTC -E QD_JOB_MEMORY_MAX=1G /usr/local/sbin/qd-job options-clone session job session --exits-only`. Before the clone is unparked the owner tries this line once, outside a session, with `/bin/true` in place of the qd-job command and without the `ExecStopPost` part (that part removes a running session's container). In the same sitting, try the time limit with the unit's own settings on a stand-in command: `sudo systemd-run --collect --unit=qd-timeout-trial -p Restart=on-failure -p RestartSec=10 -p RestartPreventExitStatus='2 3 124' -p StartLimitIntervalSec=28800 -p StartLimitBurst=3 -p OnFailure=qd-alert@qd-timeout-trial.service.service -p 'ExecStopPost=-/usr/local/sbin/qd-alert --stopped qd-timeout-trial.service 2 3 124' /usr/bin/timeout -k 60 60 sleep 600`; after 60 s `systemctl status qd-timeout-trial` should show exit 124, one `failed` page and no restart; start it again and `systemctl stop` it, and note whether that paged. A session that reached its time limit (`qd-options-clone-session failed`, exit 124) is over and is not started again |
| secrets rendered after a failed try (`qd-secrets-after`) | a service Docker started without its secrets is still down: `sudo qd-status`, then `sudo qd-up` ([reboot.md](reboot.md), section 5) |
| api, console, Postgres or tunnel not healthy (`qd-stack-live`, two reads in a row) | `sudo qd-status`; `docker compose -p qd-platform logs --since 30m <service>`; `sudo qd-up` starts one that is not running (not the api after `deploy failed, schema not stepped down`: rollback-drill.md) |
| disk low (`qd-disk-check`: under 15 GiB free; `QD_DISK_MIN_GB` is in GiB) | `sudo qd-status`, section "disk": the free space and the size of the tape; `sudo du -xh --max-depth=2 /srv/quantdesk \| sort -h \| tail` shows what grew. Never remove a journal or an outbox. A tape session is removed only after the `tape-archive` job has verified its upload (`journalctl -u qd-market-data-tape-archive`), and only by the `tape-prune` job (22:30 weekdays, `journalctl -u qd-market-data-tape-prune`) or the same command by hand (`sudo qd-job market-data prune-hand job prune --delete`, outside 17:00-19:00, when the archive holds the tape lock and a prune is refused with `TAPE_LOCKED`, and 22:30-23:00), never with `rm` |

### A rollback is refused

`qd-rollback` refuses (exit 2) and prints why. Two cases need more than waiting:

- **`trading is armed` while nothing is armed.** The marker `/srv/quantdesk/execution/armed` is written and removed by
  execution; it can stay behind if execution stopped while armed or could not remove it (`ARMED_MARKER_UNWRITABLE`).
  No flag overrides it, by design. Safe action, in this order: disarm from the console (kill state 1 at least);
  confirm at the broker that nothing is working that should not be; confirm `sudo qd-status` and the console agree
  that execution is disarmed or stopped. Only then remove the marker by hand (`sudo rm /srv/quantdesk/execution/armed`),
  name it in the write-up, and run the rollback. Execution writes the marker again at the next arming. Never remove
  it while execution reports armed. Who acts: the owner.
- **`refused after the pull`** (recorded `refused-after-pull`). Arming, the window or a running job changed while the image was pulled; nothing changed. Run the command again once the gate is open.
- **`could not pull ..., and Docker holds no local copy of it`** (recorded `pull-failed`). `qd-rollback` uses the copy
  of the previous image that Docker still holds under the same digest; this means the copy was pruned and the
  registry cannot be reached. Safe action: leave the app on what it runs, check the registry's status and the host's
  read token (`sudo qd-status`; [secret-rotation.md](secret-rotation.md), the GHCR row), and roll back when it answers.
  If the running release is the problem and execution is affected, stay disarmed meanwhile. Never prune images on
  the host while a release may still need rolling back. Who acts: the owner.

## URGENT codes: one entry each

Every URGENT page in [alert-tiers.md](alert-tiers.md), in one line: what it means, the first thing to look at, the
action that is safe whatever the cause, and who acts. "Desk" means the software already did its part before the page
was sent; every action after that is the owner's (D-030). Safe actions never arm, never deploy while armed, and never
edit a journal, an outbox or a release file by hand.

| Page or code | Means | First check | Safe action | Who acts |
|---|---|---|---|---|
| `qd-execution… failed`, dead-man `qd-execution` | the gateway or one of its jobs stopped, or went silent | Alpaca app: positions and their stops | kill state 1 from the console or `sudo qd-kill 1`; the broker-side stops stand | owner |
| `qd-firewall failed` | the host firewall did not load; Docker does not start | `journalctl -u qd-firewall` | [reboot.md](reboot.md), section 5; nothing is armed while Docker is down | owner |
| `qd-clock-check failed`, `DISARMED_CLOCK_SKEW` | the clock is off | `chronyc tracking`, `chronyc sources` | stay disarmed until the offset is under 100 ms | desk disarms; owner |
| `qd-anchor failed`, dead-man `qd-anchor` | journals were not anchored off the host | `journalctl -u qd-anchor` | fix before the next session ([backup-restore.md](backup-restore.md)) | owner |
| `<app> is down: deploy and rollback both failed`, `<app> is down: rollback failed` | neither image passed its check; a service app is stopped | `sudo qd-status` | anything open: [kill-and-flatten.md](kill-and-flatten.md); then deploy a known-good digest, disarmed | owner |
| `base services unhealthy after deploy`, dead-man `qd-postgres-live` | Postgres, the proxy or the tunnel is not healthy | `sudo qd-status`, section "base services" | `sudo qd-up`; no arming until the api and execution can write | owner |
| dead-man `qd-market-data-live` | market-data is not answering `/health` | `sudo qd-status`; market-data's log | nothing to close: no data means no entries | owner |
| `options bot has not turned up`, `options bot check could not run`, `qd-clone-turnup failed`, dead-man `qd-options-clone-session` | the bot did not report in, or nobody could check | `journalctl -u qd-options-clone-session` and `journalctl -u qd-clone-turnup` | none needed to stay safe: a bot that is not up sends no entry. A position from an earlier day: Alpaca app, is its stop there? | owner |
| `options bot reported in, then stopped`, `options bot may have left a trade open`, `options bot did not finish its day` | the job stopped after its start, or the market closed and the bot did not sign off. Expected at 13:30 and 16:30 on a day the owner stopped the session by hand ([kill-and-flatten.md](kill-and-flatten.md)) | Alpaca app: any open position and its stop | the stops at the broker stand; [kill-and-flatten.md](kill-and-flatten.md) if one is missing | owner |
| dead-man `qd-execution-expiry-sweep`, `qd-execution-eod-reconcile` | a sweep or the evening reconcile did not run | `journalctl -u <unit>` | sweep: do-not-exercise by hand before 15:00 ([kill-and-flatten.md](kill-and-flatten.md), "Expiry day") | owner |
| `DISARMED_RECONCILE_MISMATCH`, `UNKNOWN_POSITION`, `POSITION_SHORTFALL`, `SHORT_POSITION`, `UNKNOWN_ORDER`, `UNKNOWN_LEG_EVIDENCE`, `RECONCILE_MISMATCH` | the broker and the journal disagree | the Alpaca app against the console's Live page | stay disarmed; explain every line before the next arming; never adopt an unknown position | desk disarms; owner |
| `DISARMED_JOURNAL_FAILURE` | the journal could not be written | `df -h /srv`; the journal's last lines | stay disarmed; free space without removing a journal or an outbox | desk disarms; owner |
| `DISARMED_CONTRACT_MISMATCH` | execution's image fails its contract check | `sudo qd-status`: which execution release runs | stay disarmed; `qd-rollback execution` outside the window | desk disarms; owner |
| `DISARMED_LATCH` | a loss latch tripped | Alpaca app: positions and stops | no arming today | desk disarms; owner |
| `PROTECT_MISSING`, `UNPROTECTED_NO_ROOM`, `H1_PROTECTION_TIMEOUT`, `PROTECT_FAILED_CLOSING`, `PROTECTED_SHORTFALL` | a position has no stop, or a stop for less than it | Alpaca app: the position and its stop | kill state 1 at least, Kill 3 if it stays; nothing by hand ([kill-and-flatten.md](kill-and-flatten.md), "The hand rule") | desk retries; owner |
| `STOP_LIMIT_UNFILLED`, `EXIT_NO_BID`, `FLATTEN_NO_BID`, `FLATTEN_DEFERRED`, `FLATTEN_LADDER_EXHAUSTED`, `FLATTEN_FAILED` | an exit is waiting or failed | Alpaca app: the position | let the desk retry; nothing by hand, also when it stops ([kill-and-flatten.md](kill-and-flatten.md), "The hand rule") | desk retries; owner |
| `EXIT_POSITION_SHORTFALL`, `SELL_NO_FRESH_POSITION`, `SELL_REFUSED_REPEATEDLY` | the desk did not, or could not, sell | Alpaca app: the position and why an order is refused | nothing by hand ([kill-and-flatten.md](kill-and-flatten.md), "The hand rule"): the stop stays; tell the lead | owner |
| `LATE_FILL_AFTER_ABSENT` | an entry filled after the desk gave up on it | Alpaca app: the position and its stop | none if protected; kill state 1 if not | desk manages; owner checks |
| `LEASE_LOST` | execution lost the one-writer lease | `sudo qd-status`: two executions? | stop the second one; never two writers on the account | owner |
| `BROKER_UNREACHABLE`, `BROKER_VIEW_STALE`, `BROKER_RATE_LIMITED` | no fresh view of the account | Alpaca app; the proxy's log; [shared-login.md](shared-login.md) for a 429 | kill state 1 if it lasts; stops already at the broker stand | owner |
| `BROKER_ACK_TERMS_DIFFER`, `DUPLICATE_TERMS_DIFFER` | the broker holds an order on other terms than sent | Alpaca app: open orders | cancel nothing by hand ([kill-and-flatten.md](kill-and-flatten.md), "The hand rule"); tell the lead; then the reconcile | owner |
| `ARMED_MARKER_UNWRITABLE`, `DISARM_FILE_UNWRITABLE`, `DISARM_REPORT_FAILED` | an arming state could not be written or reported | `df -h /srv`; `sudo qd-status` against the console | trust the page over the console; deploy nothing until they agree | owner |
| `KILL_FILE_UNREADABLE` | a kill file could not be read; the engine is held at kill 1 | `sudo qd-status`, section "kill" | leave it held; fix the file's owner or mode | desk holds; owner |
| `ENTITLEMENT_LOST` (both services), `ENTITLEMENT_PROBE_FAILED`, `DATA_AUTH_401`, `DATA_FORBIDDEN_403`, `STREAM_AUTH_FAILED`, `STREAM_NOT_ENTITLED`, `STREAM_406_CONNECTION_LIMIT`, `STREAM_PROTOCOL_ERROR` | market-data cannot serve trusted data | market-data's log; [shared-login.md](shared-login.md) | nothing to close: entries are off by themselves; never regenerate the lent pair | desk stops entries; owner |
| `REST_429_BUDGET_HALVED` | Alpaca rate-limited market-data | `docs/runbooks/p2_429.sh` | nothing; the budget recovers; find the other caller on the shared login | owner |
| `TAPE_DISK_LOW`, `TAPE_WRITE_FAILED` | the tape cannot be written | "disk low" above | never remove a journal, an outbox or an unverified tape session | owner |
| `DNE_SWEEP_FAILED`, `DNE_SWEEP_NO_CALENDAR`, `DNE_SWEEP_BROKER_UNREADABLE`, `DNE_REFUSED` | the do-not-exercise sweep did not complete | Alpaca app: today's expiring contracts | do-not-exercise by hand before 15:00 New York | owner |
| `OPTION_DELIVERY`, `SHORT_DELIVERY` | an exercise or assignment left shares | Alpaca app: the delivered position | the desk protects a long delivery; close it with `close_delivery`; a short: nothing by hand, tell the lead | desk protects; owner |
| `Audit chain broken` (api) | the control audit chain failed its check | `journalctl -u qd-api-audit-anchor` | do not arm until the break is explained | owner |
| `EOD_RECONCILE_BROKER_UNREADABLE`, `EOD_OPTION_EVENTS_UNREADABLE` | the evening reconcile could not read the broker | the job's log; the Alpaca app's activities for the day | stay disarmed until a reconcile runs clean | owner |
| `STRAY_ORDER_CANCELLED`, `EXCESS_SELLS_CANCELLED` | the desk cancelled one of its own orders it could not account for | Alpaca app: the position still has its stop | none if protected; kill state 1 if not | desk cancels; owner checks |
| `TRADE_SYNC_FAILED` | one trade was not brought up to date this poll | execution's log: the trade and the cause code | none while it does not repeat; if it does, the row of the cause code | desk retries; owner |
| `BROKER_REJECTED_ENTRY_<class>` | the broker refused an entry; entries go on | execution's log: the class | none now; explain it before the next session | owner |
| `ARM_REFUSED`, `ARM_SOURCE_UNREACHABLE`, `ARM_WINDOW_NOT_READY` | an arming was, or would be, refused | execution's log: the refused checks | do not arm until each check passes | owner |
| `CASH_FLOWS_UNREADABLE`, `EOD_CASH_FLOWS_UNREADABLE` | the day's deposits and withdrawals could not be read | Alpaca app: the day's activities | move no cash while armed | owner |
| `ARRIVAL_MARK_FAILED` | a cost-analysis mark was not written; orders unaffected | execution's log | none | owner, when convenient |
| `DNE_SENT` | a do-not-exercise was sent | execution's log | none | none |
| `DELIVERY_PROTECTED` | a delivered position now has a plain stop | Alpaca app: the position and its stop | close it with `close_delivery` when you choose | desk protects; owner |
| `DELIVERIES_NO_CALENDAR`, `DELIVERIES_UNREADABLE` | the deliveries job could not read the calendar or the broker | the job's log | before the next session: Alpaca app for any delivered position | owner |
| any URGENT code with no row here | not classified ([alert-tiers.md](alert-tiers.md), "Not classified") | section 1 above | kill state 1 at least | owner |

**The bot is off for a day or longer, or infra goes back to a release without `qd-clone-turnup`:** the turn-up check does
not stop with the bot's timers. `sudo systemctl disable --now qd-clone-turnup.timer`, and pause
`qd-options-clone-session` at healthchecks.io; otherwise it pages URGENT three times a day. Every `qd-install-units` of a
release that has it turns it on again.

## 4. Write it down (same day)

A written postmortem is **required** for any loss outside the model and for any reconcile mismatch (plan,
section 9). In `quantdesk-research` (RESTRICTED): what happened (UTC times), what the desk did by itself, what the
owner did, the cost in dollars, the cause, and **the test that now fails without the fix**: every lesson becomes a
named test in the repository that owns the cause.

Before the next arming: the fix merged and deployed outside the session, the reconciliation clean, the kill cleared
by the owner (console `kill_clear`).

Use [incident-writeup.md](incident-writeup.md) for the write-up, for every URGENT page and for every use of
`--override-window`, not only the two cases above. Its filled copies are RESTRICTED: they go to `quantdesk-research`,
never to this repository or an issue.
