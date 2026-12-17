# Kill and flatten

Who: the owner. Agents never arm, kill or place an order. Keep this page on the phone.

## The three kill states (execution, plan section 4)

| State | What execution does | Use when |
|---|---|---|
| **1** | No new entries; working entry orders are cancelled. Protective stops stay; exits keep being managed. | anything looks wrong and positions are protected |
| **2** | Cancel all working orders except the protective stops of open positions, which stay (execution `kill/controller.py`). | a burst of bad orders, or before stopping an engine |
| **3** | Flatten: cancel, wait for the confirmation, then close with collared marketable limits. A market order only as a last resort, never into a halt. | you want to be flat now |

Kill files are core's (`quantdesk_core.kill`): `/srv/quantdesk/control/ROOT` covers every engine and
`/srv/quantdesk/control/<engine>` one engine; each holds a JSON record with `state` 1, 2 or 3, and an engine obeys
the higher of the two. A file that cannot be read counts as state 1. Caps never block exits.

## 1. From the console (normal path)

Console → Live page → kill controls (behind Cloudflare Access plus a step-up). Choose 1, 2 or 3, confirm, and watch
the Live page: working orders go to zero (2, 3), and the positions execution's own trades hold go to zero (3), each
with its "protected at broker" badge until the end. Execution never sells a position it does not know: a stray one
(`UNKNOWN_POSITION`, paged, and it disarms) stays open through kill 3 and is closed by hand at the broker. Stock
delivered by an option exercise or assignment also stays open through kill 3 and is closed with `close_delivery`.
Every action is in the audit log.

A kill only goes **up** through those buttons: Kill 1 or Kill 2 over a kill 3 is refused (`KILL_WOULD_LOWER`). The
way down is **Clear kill…** on the same bar: choose the scope (every engine, or one), give a reason code
(`[A-Z0-9_]{2,32}`, why it is safe), and either clear it completely or **lower it to kill 1 or 2**. It calls
`POST /control/kill_clear` (with `lower_to` when lowering) and the row is in the audit log. Host fallback when the
console or the tunnel is down: `sudo qd-kill 1|2|3` only **raises** ROOT (a lower state over a higher one is refused,
exit 2); to go down, `sudo qd-kill clear && sudo qd-kill <lower state>` on one line, since no kill is in force between
the two (section 2 and "After any kill"). Lower a host kill only when the desk is disarmed: disarming is the
console's (Live page, **Disarm**) and the host has no command for it, so while the desk is armed and the console is
unreachable, keep the higher kill until the console is back (a higher kill only takes risk off). `clear` removes the
ROOT file, which is also where the console's kill for every engine is written; a kill for one engine is outside
`qd-kill`'s reach and is lowered from the console. Neither writes an api audit row.

## 2. From the host (console or tunnel down)

```bash
gcloud compute ssh <VM_NAME> --zone=<ZONE> --tunnel-through-iap
sudo qd-kill 1          # or 2, or 3: writes the ROOT record in core's format, for every engine at once
sudo qd-status          # shows each kill file and its state; armed? which apps run?
```
Do not stop execution to "kill": stopping it does **not** flatten. Broker-side stops stay, but nothing manages the
positions.

Stopping an engine: the engines are jobs-only, so stop the running job and its timer (its heartbeat stops, and
execution puts that engine into kill 1 within 30 seconds):
```bash
sudo systemctl stop qd-gap-hunter-gap-hunter-session.service     # or qd-options-clone-session.service
sudo systemctl stop qd-gap-hunter-gap-hunter-session.timer       # so it does not start again today
```

## 3. Manual fallback: the Alpaca app (host unreachable, or execution not answering)

The broker-side stops are already protecting every position. This is for getting flat by hand.

> **Owner to confirm the exact taps** in the current Alpaca app, with the live account open, and correct this
> section. The outline below is what to look for, not a recorded sequence.

1. Open the Alpaca app, sign in, and make sure the **live** account is selected (not a paper account).
2. **Orders:** cancel every open order, except the protective stops of positions you are not closing.
3. **Positions:** close each position. Prefer a limit near the bid (sells) or ask (buys) over a market order; never
   send a market order into a halted symbol.
4. Check Orders again: nothing left working that you did not intend.
5. Then on a computer: `sudo qd-kill 1` as soon as the host is reachable, so nothing
   re-enters, and write the incident ([incident.md](incident.md)).

**Options:** closing a long option means selling it to close. On expiry day, an in-the-money contract left open is
exercised automatically; if the host is down near the close on expiry day, close it by hand **before 14:45 ET**,
and if anything expiring is still open at 14:55 ET submit a do-not-exercise instruction in the app (Alpaca's cut-off
for it is 15:00 ET).

## Expiry day (options; all times New York)

| Time | What the desk does by itself | If it did not |
|---|---|---|
| 14:30 | no openings on contracts expiring today | kill 1 for options-clone (`sudo qd-kill 1` covers every engine) |
| **14:45** | **flat** on every contract expiring today (collared exits) | close by hand in the Alpaca app |
| **14:55** | **do-not-exercise sweep**: execution's `expiry-sweep` job submits DNE for anything expiring still held | submit DNE in the app before 15:00 |
| evening | the end-of-day reconcile checks exercises and assignments | incident, before the next arming |

Check the sweep: `journalctl -u qd-execution-expiry-sweep --since today`. A failure pages (`qd-alert@`).

## Engine heartbeats

Each engine posts `POST /v1/heartbeat` to execution at least every 10 seconds while it runs. **30 seconds of
silence puts that engine into kill 1** (no entries; its working entries are cancelled; its intents are refused with
`ENGINE_HEARTBEAT_LOST`). Execution does not page it today, and the hold lifts by itself when the heartbeat returns
(read from quantdesk-execution `120e666`). Execution's health snapshot carries each engine's `heartbeat_age_s`.
(No off-host check covers an engine yet: monitoring/healthchecks.md, "Wanted"). Exits stay managed by execution and
the broker-side stops.

## After any kill

- Leave the kill in place until the cause is understood. Clear it from the console (Live page, **Clear kill…**:
  scope, reason code, clear or lower to 1 or 2; the api records the `kill_clear` in the audit log) only before the
  next arming. `sudo qd-kill clear` is the host fallback for when the console is unreachable: it moves ROOT to
  `/srv/quantdesk/control-audit/ROOT.cleared-<time>` (kept as evidence, shown by `qd-status`) and writes no api audit
  row, so name it in the incident. Never leave any other file in `/srv/quantdesk/control`: core reads every file
  there except an engine's own as a kill.
- The end-of-day reconciliation must be clean before the next arming.
- Write the incident: [incident.md](incident.md).
