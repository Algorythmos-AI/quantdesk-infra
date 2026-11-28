# Kill and flatten

Who: the owner. Agents never arm, kill or place an order. Keep this page on the phone.

## The three kill states (execution, plan section 4)

| State | What execution does | Use when |
|---|---|---|
| **1** | No new entries. Working orders stay; protective stops stay; exits keep being managed. | anything looks wrong and positions are protected |
| **2** | Cancel all working orders. (Whether the resting protective stops of open positions count as working orders is execution's definition: read its README before relying on state 2 with positions open.) | a burst of bad orders, or before stopping an engine |
| **3** | Flatten: cancel, wait for the confirmation, then close with collared marketable limits. A market order only as a last resort, never into a halt. | you want to be flat now |

Kill files are core's (`quantdesk_core.kill`): `/srv/quantdesk/control/ROOT` covers every engine and
`/srv/quantdesk/control/<engine>` one engine; each holds a JSON record with `state` 1, 2 or 3, and an engine obeys
the higher of the two. A file that cannot be read counts as state 1. Caps never block exits.

## 1. From the console (normal path)

Console → Live page → kill controls (behind Cloudflare Access plus a step-up). Choose 1, 2 or 3, confirm, and watch
the Live page: working orders go to zero (2, 3), positions to zero (3), each with its "protected at broker" badge
until the end. Every action is in the audit log.

## 2. From the host (console or tunnel down)

```bash
gcloud compute ssh quantdesk-host --zone=us-east1-b --tunnel-through-iap
sudo qd-kill 1          # or 2, or 3: writes the ROOT record in core's format, for every engine at once
sudo qd-status          # shows each kill file and its state; armed? which apps run?
```
Do not stop execution to "kill": stopping it does **not** flatten. Broker-side stops stay, but nothing manages the
positions.

Stopping an engine (its entries stop; execution cancels that engine's working orders when its heartbeat is lost):
```bash
sudo docker compose -p qd-gap-hunter stop        # or qd-options-clone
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
exercised automatically; if the host is down near the close on expiry day, close it by hand.

## After any kill

- Leave the kill in place until the cause is understood. Clear it from the console (it records the `kill_clear`
  in the audit log) only before the next arming; `sudo qd-kill clear` (moves ROOT aside, kept) is the fallback.
- The end-of-day reconciliation must be clean before the next arming.
- Write the incident: [incident.md](incident.md).
