# P5 record: the first live session (owner)

**Template, not yet filled.** The owner fills it in. Agents never arm, kill, clear or place an order. They never see a
key, and they never fill in a dollar figure here.

It never holds a symbol, a price, an account number, a key or a host detail.

**The filled copy is kept privately (owner decision, 2026-12-16).** This repository is public: dates, counts, digests
and reason codes only. The owner fills in a private copy of this template, which holds the dollar limits and the
account fields, and it is never committed here. This repository records only the date of each part, its outcome
(passed / failed, stop / continue) and the reason codes. The blanks below are the template's, and they stay blank
here.

**Scope.** P5 is a **plumbing test, not a strategy test**:
- one engine (the Options Clone) and **one contract**;
- **stop after the first loss**;
- the **worst case of the whole session is one premium**, accepted in advance.

It proves the live path: the fill, the resting stop at the broker, the exit, the reconcile and the disarm. It says
nothing about whether the strategy works. That is P6's evidence gate.

It runs in two parts, on different days:

- **Part A, the canary.** One contract through the whole path, with the owner attended, ending in kill 3. The procedure
  is quantdesk-execution `docs/runbooks/first-contract-canary.md`, and its step 8 says what goes into Part A below.
- **Part B, P5 day one.** The first normal session, on a later day than a clean canary and a clean reconcile, armed with
  the owner's own limits.

## Preconditions (all ticked before Part A)

| Done | Precondition | Evidence (link or record) |
|---|---|---|
| [ ] | The live account is funded | the owner's note, date: ______ (no amount here) |
| [ ] | P4 experiment 1 is done: a resting option stop is accepted on the live account and triggers | record: ______ |
| [ ] | P3 is run or waived in writing. Which: ______ (run / waived) | record: ______ |
| [ ] | The dollar limits are set (the table below), and the Options Clone's own latches (`quantdesk-options-clone` `config/risk.yaml`, section O) are set to match | release or commit: ______ |
| [ ] | The go-live checklist is complete, apart from "first stop seen resting at the broker", which Part A provides | [go-live-checklist.md](go-live-checklist.md), every box ticked |
| [ ] | P2 closed | [p2-record.md](p2-record.md), "Closing" (owner, 2026-12-16) |

## Dollar limits (the owner's; blanks only)

These are the figures typed into the console's arm form (Live page, **Arm…**), which has no defaults. They are
filled in on the private copy only and entered with the owner's step-up code. Every blank here stays empty.

| Field | Part A (canary) | Part B (day one) |
|---|---|---|
| Budget: `options_clone` | ______ | ______ |
| Budget: `gap_hunter` | empty (not live in this phase) | empty (not live in this phase) |
| Per-trade loss limit | ______ | ______ |
| Day loss limit | ______ | ______ |
| Week loss limit | ______ | ______ |
| Max positions | ______ | ______ |
| Max gross | ______ | ______ |
| Hours armed | ______ | ______ |
| The api's arming ceilings in `api.json` (host, owner file) | at least the figures above: ______ | ______ |

**Check before arming:** the worst case of one premium fits inside the per-trade and the day loss limits. The
equity-fraction cap allows the entry, and max gross is at least twice the budget (the concentration rule). The canary
runbook's step 2 explains each rule. Write "checked" and the date: ______

## Start order and pre-arm checks

Do these in this order, on the day, outside 04:00–20:00 New York where a step changes the host. Each check is shown by
the command or page named beside it.

| Done | Check | Shown by |
|---|---|---|
| [ ] | Execution and the clone are un-parked and their units installed (it restarts Docker; outside the window) | `jobs/parked/` no longer holds them; `sudo qd-install-units` exit 0; `sudo qd-status` lists the `qd-execution-*` timers |
| [ ] | Execution is running and healthy before market-data | `sudo qd-status` |
| [ ] | Execution's calendar relay answers | go-live-checklist "Start order", step 2: the `curl … /calendar?start=…&end=…` line prints `200` |
| [ ] | market-data reads `ok`, not `degraded` | `curl -s --max-time 5 http://172.30.0.21:8081/health`, or the console's Operations page |
| [ ] | The four routes answer on the live key's entitlement | `/calendar`, `/option/chain/{root}`, `/option/quote/{occ}` and `/option/contracts/{root}` on market-data. `/calendar` answers 200, today's session is in its `sessions`, and its `fetched_at` is no older than 24 hours (once market-data #48 is released, also `quality.ok` true and `age_s` under 86,400): any one failing means do not arm. Read by hand (go-live-checklist "Start order", step 5): the 09:20 arm-window check does not cover the calendar's age until execution's stale-calendar refusal and the unparked job are released; then this reads "the 09:20 arm-window check exits 0". The other three answer 200 |
| [ ] | The 06:30 entitlement probe passed | `journalctl -u qd-market-data-entitlement-probe --since today`: exit 0 |
| [ ] | The 09:20 arming-window check passed | `journalctl -u qd-execution-arm-window-check --since today`: exit 0 |
| [ ] | No kill file in force, every app running | `sudo qd-status` |
| [ ] | No standing `ORDER_EVENTS_CONFLICT` page | the phone's pages (the console does not show the order-event feed's state) |
| [ ] | `accounts.json` allows the live account and denies every other | the owner's file on the host |
| [ ] | The six margin fields are read and none is `null` | canary step 1: `sudo qd-job execution account-fields job account-fields` (numbers only; the line goes into Part A) |
| [ ] | The Alpaca app is on the phone, signed in, with the live account selected and open on Orders | the owner |
| [ ] | The flatten runbook is on the phone | [kill-and-flatten.md](kill-and-flatten.md), "Manual fallback" |

**The abort rule** is the canary runbook's, at any step: Kill 3 · flatten, reason `CANARY_ABORT` (Part A) or `P5_ABORT`
(Part B). Two rules are absolute:
- no stop at the broker within 60 seconds of a fill means abort;
- the owner never waits to see what happens with an unprotected contract.

## Part A: the canary (results)

Filled from the canary runbook's step 8.

| Item | Value |
|---|---|
| Date (New York) | ______ |
| Arm: time, audit entry | ______ |
| Entry fill: time | ______ |
| Kill 1 at the fill: time | ______ |
| Stop seen resting at the broker: time; seconds from fill | ______ |
| The console's "protected at broker" badge seen | ______ |
| Kill 3: time | ______ |
| Flat: time; seconds from kill; collared sells it took | ______ |
| End-of-day reconcile exit code, now and at 16:45 | ______ |
| The six step-1 fields read, none `null` (the values are account figures: private copy only) | ______ (yes / no) |
| Disarm: time, audit entry | ______ |
| Refusal codes seen | ______ |
| Pages received | ______ |
| Every step read as written | ______ (yes / no; if no, the step and the incident record) |

**Part A decision:** ______ (passed: go to Part B on a later day / failed: incident, then repeat Part A). Owner, date:
______

## Part B: P5 day one (results)

The first normal session, armed with the owner's limits above. Its rules:
- one contract;
- after the first loss, kill 1 and disarm for the day;
- no size change before P6's pre-registered evidence gate.

| Item | Value |
|---|---|
| Date (New York) | ______ |
| Arm: time, audit entry | ______ |
| Entries sent; fills | ______ |
| For each fill: seconds from fill to the stop resting at the broker | ______ |
| Exits: how each ended (target, stop, the engine's own exit, kill) | ______ |
| Result of the session (R or the owner's own measure; no price) | ______ |
| A loss taken, and the stop after it: kill 1 time, disarm time | ______ |
| Latches reached (per-trade, day, the clone's own) | ______ |
| Refusal codes seen | ______ |
| Pages received | ______ |
| End-of-day reconcile exit code | ______ |
| Unexplained reconcile mismatch | ______ (none / describe and link the incident) |
| Every position protected at the broker while held | ______ |
| Disarm: time, audit entry | ______ |

## Decision after day one

**Stop or continue:** ______ (stop: the reason and the incident record / continue: the next session armed on the same
limits, counting toward P6's 10 sessions). Owner, date: ______

P6, as the go-live checklist's "Day one" paragraph puts it: 10 sessions with no unexplained reconcile mismatch, every
position protected at the broker and no latch breach, before any change of size, by a pre-registered evidence gate. It
is not decided here.
