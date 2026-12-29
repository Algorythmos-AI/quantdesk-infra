# Kill and flatten

Who: the owner. Agents never arm, kill or place an order. Keep this page on the phone.

## The hand rule (paper account; decided by the owner, 26 December 2026)

**While the order service runs, never buy, sell or cancel anything by hand in the paper account.** Not after a page, and
not when a trade is still open after 15:50 New York. The order service puts its stop back by itself, so its stop and a
sell by hand can both fill, and the account is then short. In 3,360 simulated hand sales no order of steps was safe
while the service ran, and waiting longer did not help. Use **Kill 3**, **Kill 1** or **Disarm**, and tell the lead.

- This replaces every "close by hand", "cancel by hand" and "flatten by hand" on this page, the whole card in section 3
  included, and in the other runbooks. The card is kept for the record only. It must be written and tested anew before
  real money.
- **It holds for every message on the phone too.** `FLATTEN REQUIRED` from the options bot (15:25 New York, 07:25 Sydney)
  still says "close it by hand in the Alpaca app": do not. The order service closes the trade itself at 15:50 New York.
  If you are awake and want it closed sooner, use Kill 3.
- The price of the rule: if the service does not sell before the close, the contract is still held after it, perhaps
  without a stop. The owner accepted that for the paper account.
- It holds as well while the server or the order service is down: it can come back at any moment and act on what it
  last knew. The stop at the broker is then the only protection, until the close.
- Do-not-exercise is no order. Sending it by hand before the deadline stays allowed.

## The three kill states (execution, plan section 4)

| State | What execution does | Use when |
|---|---|---|
| **1** | No new entries; working entry orders are cancelled. Protective stops stay; exits keep being managed. | anything looks wrong and positions are protected |
| **2** | Cancel all working orders except the protective stops of open positions, which stay (execution `kill/controller.py`). | a burst of bad orders, or before stopping an engine |
| **3** | Flatten: cancel, wait for the confirmation, then close with collared marketable limits. A market order only for shares, as a last resort, never into a halt. | you want to be flat now |

Kill files are core's (`quantdesk_core.kill`): `/srv/quantdesk/control/ROOT` covers every engine and
`/srv/quantdesk/control/<engine>` one engine; each holds a JSON record with `state` 1, 2 or 3, and an engine obeys
the higher of the two. A file that cannot be read counts as state 1. Caps never block exits.

## 1. From the console (normal path)

Console → Live page → kill controls (behind Cloudflare Access plus a step-up). Choose 1, 2 or 3, confirm, and watch
the Live page: working orders go to zero (2, 3), and the positions execution's own trades hold go to zero (3), each
with its "protected at broker" badge until the end. Execution never sells a position it does not know: a stray one
(`UNKNOWN_POSITION`, paged, and it disarms) stays open through kill 3 and is not touched by hand either ("The hand rule"): tell the lead. Stock
delivered by an option exercise or assignment also stays open through kill 3 and is closed with `close_delivery`.
Every action is in the audit log.

A kill only goes **up** through those buttons: Kill 1 or Kill 2 over a kill 3 is refused (`KILL_WOULD_LOWER`). The
way down is **Clear kill…** on the same bar: choose the scope (every engine, or one), give a reason code
(`[A-Z0-9_]{2,32}`, why it is safe) and the one-time code, and either clear it completely or
**lower it to kill 1 or 2**. It calls
`POST /control/kill_clear` (with `lower_to` when lowering) and the row is in the audit log. Host fallback when the
console or the tunnel is down: `sudo qd-kill 1|2|3` only **raises** ROOT (a lower state over a higher one is refused,
exit 2). To go down, `sudo qd-kill clear` first: it changes nothing, shows the kill in force and prints the one command
that removes exactly that kill, `sudo qd-kill clear <state> <id>`. Run that with `&& sudo qd-kill <lower state>` on the
same line, since no kill is in force between the two (section 2 and "After any kill"). A kill set since it was shown, the
same state again included, is refused and stays: look again. Lower a host kill only when the desk is disarmed: disarming is the
console's (Live page, **Disarm**) and the host has no command for it, so while the desk is armed and the console is
unreachable, keep the higher kill until the console is back (a higher kill only takes risk off). `clear` removes the
ROOT file, which is also where the console's kill for every engine is written; `sudo qd-kill clear <engine>` does the same
for one engine's own kill (`gap_hunter`, `options_clone`). Setting or lowering one engine's kill is outside `qd-kill`'s
reach and is the console's. None of these writes an api audit row.

The console's clear also names the kill the dialog showed. `KILL_CHANGED` or `STOP_SINCE_REQUEST` in its answer:
another kill (or a stop) came since, nothing was cleared; open the dialog again and read what is there. The answer says
whether the one-time code was used (`STEP_UP_SPENT`: wait for the next one). `KILL_NOT_NAMED`: the page is older than the
api; load it anew, and until the console is updated use the host.

## 2. From the host (console or tunnel down)

```bash
gcloud compute ssh <VM_NAME> --zone=<ZONE> --tunnel-through-iap
sudo qd-kill 1          # or 2, or 3: writes the ROOT record in core's format, for every engine at once
sudo qd-status          # shows each kill file and its state; armed? which apps run?
```
`KILL STATE <n> WAS NOT WRITTEN` (also paged): the kill you asked for is not there, mostly because the disk is full. The
lines after it say what is in force. Use the console's kill, or free space and run it again. `IN FORCE, but the disk did
not confirm it`: the kill works now, and a power cut may lose it.

Do not stop execution to "kill": stopping it does **not** flatten. Broker-side stops stay, but nothing manages the
positions.

Stopping an engine: the engines are jobs-only, so stop the running job and its timer (its heartbeat stops, and
execution puts that engine into kill 1 within 30 seconds):
```bash
sudo systemctl stop qd-gap-hunter-gap-hunter-session.service     # or qd-options-clone-session.service
sudo systemctl stop qd-gap-hunter-gap-hunter-session.timer       # so it does not start again today
```
Stopping options-clone by hand can send an URGENT `qd-options-clone-session failed` page: acknowledge it.

## 3. Manual fallback: the flatten card (Alpaca app). NOT IN USE on the paper account

**Do not use this card on the paper account: see "The hand rule" at the top.**

For an URGENT page in the night (in December a regular session is about 01:30 to 08:00 Sydney time, a half day 01:30
to 05:00), when the console, the host or execution cannot be reached. A resting broker-side stop protects a position
only until that day's close, and only if Orders shows it: check. One step at a time; do not skip ahead.

**If the console still works, use Kill 3 there first**, and give it 5 minutes: it sells again by itself on every poll.
An order placed by hand is the last resort. It can make execution disarm itself, and it can block the next arming; if it
is the only way to get flat, do it anyway. Still not flat after 5 minutes:

- **Console works:** press **Disarm**, then **Clear kill…**, "Lower it to kill 2", and wait 15 seconds. Under kill 3
  execution would keep cancelling and selling against you. Then step 1 below.
- **Console unreachable:** leave the kill as it is, and use the steps below.

1. **Acknowledge** the page.
2. **Open the Alpaca app on the account the desk trades.** During the paper sessions that is the desk's **paper** account
   (the runbook of the session names it), not the live one; after the swap to live it is the live account. Read **Positions**, then **Orders**.
   - Taps to confirm (owner): how to switch to that account; where Positions and Orders are.
3. **Nothing open** (no position, no working order): **stop.** Look at the host in the morning.
   An order working but no position: cancel that order, then stop.
4. **A position open:** close it, one position at a time.
   1. A **limit** sell for it already working that you did not place: the desk is still flattening. (A resting
      **stop** is not that: go on to 2.) Do not add a sell; read Orders again in a minute. Two exceptions.
      **Console unreachable and the same position still open after 5 minutes:** check 2 below first; if there is a
      bid and no halt, cancel the working limit sell, then go on to 3. **Execution restarted with the trade open:**
      wait two full minutes after the newest `RESTARTED_WITH_OPEN_TRADES` page (it may not be able to sell before
      that), then Kill 3 (console, or `sudo qd-kill 3` on the host). Only if the position is still open 60 seconds later, both
      `RESTARTED_WITH_OPEN_TRADES` and `UNPROTECTED_NO_ROOM` were paged, and there is a bid and no halt: cancel that
      one sell, add none, and let Kill 3 sell. Before that, the sell you see may be the only stop: leave it.
   2. Is there a bid, and is it trading? **No bid, or halted: stop here.** Leave its stop in place; never sell into
      a halt. Look again in a few minutes.
   3. **Cancel its resting stop first.** Wait until Orders shows it cancelled. (A sell sent while the stop still rests
      is refused, or sells twice.) A running execution puts the stop back within 1 to 2 seconds, so the sell can be
      refused for insufficient quantity: cancel the new stop and send the sell again at once. **Never cancel its
      stop more than three times in all, the first one included.** After a fourth, execution puts no stop back and
      sells by itself about once a minute: read Orders before every sell, and never add one beside its sell.
   4. **Sell to close: limit at the bid.**
   5. Not filled in **about 30 seconds**: lower the limit **one step**, wait again, repeat. Change the one order;
      never send a second sell while one is working.
   6. **Options: never a market order.** Shares: a market order only as a last resort, never into a halt.
   - Taps to confirm (owner): cancelling one order; selling to close with a limit; changing a working order's limit;
     what a halt looks like in the app.
5. **Then the host, when you can reach it:** `sudo qd-kill 1` (section 2), so nothing re-enters. If a higher
   kill is already on, leave it.
   **Never re-arm before morning.** Write the incident then ([incident.md](incident.md)).

**Expiry day** (options; New York time, read it from a New York clock on the phone; in December 14:45 New York is
06:45 Sydney; on a half day 11:45, 11:55 and 12:00 New York are 03:45, 03:55 and 04:00 Sydney):

| | Regular day (16:00 close) | Half day (13:00 close) |
|---|---|---|
| still open: Kill 3, never a sell by hand | **before 14:45** | **before 11:45** |
| the desk sends do-not-exercise (close minus 65 minutes) | 14:55 | 11:55 |
| do-not-exercise in by hand at the latest | **before 15:00** (Alpaca's deadline) | **before 12:00** |

An in-the-money contract left open at expiry is exercised automatically. If anything expiring is still held after the
desk's do-not-exercise time, submit do-not-exercise by hand before the deadline. On any day the desk is flat on
every trade 10 minutes before the close (15:50; 12:50 on a half day). One still open after that is not sold by hand
("The hand rule").
- Taps to confirm (owner): where do-not-exercise is in the app (if the app has none, Alpaca support); whether
  Alpaca's half-day deadline is 12:00 New York.

## Expiry day (options; all times New York)

| Time (half day) | What the desk does by itself | If it did not |
|---|---|---|
| 14:30 (11:30) | no openings on contracts expiring today | kill 1 for options-clone (`sudo qd-kill 1` covers every engine) |
| **14:45** (11:45) | **flat** on every contract expiring today (collared exits) | Kill 3; nothing by hand ("The hand rule") |
| **14:55** (11:55) | **do-not-exercise sweep**: execution's `expiry-sweep` job submits DNE for anything expiring still held | submit DNE in the app before 15:00 (12:00) |
| evening | the end-of-day reconcile checks exercises and assignments | incident, before the next arming |

Check the sweep: `sudo journalctl -u qd-execution-expiry-sweep --since today`. A failure pages (`qd-alert@`).

## Engine heartbeats

Each engine posts `POST /v1/heartbeat` to execution at least every 10 seconds while it runs. **30 seconds of
silence puts that engine into kill 1** (no entries; its working entries are cancelled; its intents are refused with
`ENGINE_HEARTBEAT_LOST`), and the hold lifts by itself when the heartbeat returns. **After 10 minutes of silence with a
trade of that engine open, the order service closes the trade itself, latches, disarms and pages** (in the release with
automatic arming). Execution's health snapshot carries each engine's `heartbeat_age_s`.
The api also pings the off-host check `qd-api-clone-heartbeat`; it alarms only when the heartbeat is lost
while the clone is armed or holds a position in the session. Exits stay managed by execution and the broker-side stops.

## After any kill

- Leave the kill in place until the cause is understood. Clear it from the console (Live page, **Clear kill…**:
  scope, reason code, clear or lower to 1 or 2; the api records the `kill_clear` in the audit log) only before the
  next arming. `sudo qd-kill clear`, then the command it prints, is the host fallback for when the console is
  unreachable: it moves ROOT to
  `/srv/quantdesk/control-audit/ROOT.cleared-<time>` (kept as evidence, shown by `qd-status`) and writes no api audit
  row, so name it in the incident. Never leave any other file in `/srv/quantdesk/control`: core reads every file
  there except an engine's own as a kill.
- The end-of-day reconciliation must be clean before the next arming.
- Write the incident: [incident.md](incident.md).
