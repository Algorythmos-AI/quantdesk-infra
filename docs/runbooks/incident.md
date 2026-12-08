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
Logs are JSON, one event per line, with no secrets. Pages carry no symbol or price: the detail is on the host.

## 3. Decide

| Page | First step |
|---|---|
| reconcile mismatch | arming is blocked by itself; compare execution's journal with Alpaca's activities for the day; explain every line |
| journal write failure | entries stopped by themselves; check the disk (`df -h /srv`), the journal's last lines, the chain |
| gateway silent (`qd-execution`) | Alpaca app: positions and their stops; then the host |
| engine heartbeat lost (kill 1 set by execution, paged by execution) | `journalctl -u 'qd-<engine>-*' --since today`; the kill stays until the owner clears it |
| expiry sweep failed (`qd-execution-expiry-sweep`) | before 15:00 ET: do-not-exercise by hand in the Alpaca app ([kill-and-flatten.md](kill-and-flatten.md), "Expiry day") |
| data stale | entries stop by themselves; `qd-market-data` logs, the stream status, any 429 ([shared-login.md](shared-login.md)) |
| clock skew | `chronyc sources`; execution disarms at 2 s |
| deploy rolled back | nothing urgent: the previous image runs; read the deploy record |
| anchor, backup, restore test | fix before the next session ([backup-restore.md](backup-restore.md)) |
| session started again (`qd-options-clone-session stopped early`) | the engine reloads its plans and the off-switches it keeps on disk or in its journal. Two it keeps in memory only (pages lost; the poll keeps failing) start cleared, so entries can be on again after a restart: if entries were off for one of those before the stop, turn them off again (the engine's entries-off file, or kill state 1), then read `journalctl -u qd-options-clone-session`. A stop by `systemctl stop` sends the same page and is not started again |
| secrets rendered after a failed try (`qd-secrets-after`) | a service Docker started without its secrets is still down: `sudo qd-status`, then `sudo qd-up` ([reboot.md](reboot.md), section 5) |
| api, console, Postgres or tunnel not healthy (`qd-stack-live`, two reads in a row) | `sudo qd-status`; `docker compose -p qd-platform logs --since 30m <service>`; `sudo qd-up` starts one that is not running |
| disk low (`qd-disk-check`: under 15 GB free) | `sudo qd-status`, section "disk": the free space and the size of the tape; `sudo du -xh --max-depth=2 /srv/quantdesk \| sort -h \| tail` shows what grew. Never remove a journal or an outbox. A tape session is removed only after the `tape-archive` job has verified its upload (`journalctl -u qd-market-data-tape-archive`) |

## 4. Write it down (same day)

A written postmortem is **required** for any loss outside the model and for any reconcile mismatch (plan,
section 9). In `quantdesk-research` (RESTRICTED): what happened (UTC times), what the desk did by itself, what the
owner did, the cost in dollars, the cause, and **the test that now fails without the fix**: every lesson becomes a
named test in the repository that owns the cause.

Before the next arming: the fix merged and deployed outside the session, the reconciliation clean, the kill cleared
by the owner (console `kill_clear`).
