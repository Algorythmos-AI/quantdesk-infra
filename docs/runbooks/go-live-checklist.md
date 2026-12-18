# Go-live readiness checklist (owner)

The plan's live readiness checklist, verbatim (section 8). **All true before the first arming.** Only the owner
ticks it, arms, and sets limits.

- [ ] P0–P4 passed.
- [ ] End-of-day broker reconciliation green on a dry run against the empty live account.
- [ ] Restore test passed.
- [ ] The off-host dead-man page verified.
- [ ] The Alpaca-app flatten runbook is on the owner's phone.
- [ ] The strategy's own evidence gate is met (owner-chosen, pre-registered).
- [ ] Dollar limits set.
- [ ] Alpaca support's answers received.
- [ ] The owner's tax and legal check done.

## How each one is shown (pointers, not extra conditions)

| Item | Evidence |
|---|---|
| P0–P4 passed | each phase's acceptance in the plan; P1's in [owner-p1-checklist.md](owner-p1-checklist.md), step "acceptance" |
| Reconcile dry run | execution's end-of-day job run against the funded-but-empty live account; its journal line and the api's reconcile state clean (no off-host check pings it yet) |
| Restore test | the latest `qd-restore-test` run green (`journalctl -u qd-restore-test`), on a host with real journals |
| Dead-man page | the `qd-drill` page received on the phone, and `qd-execution` left without a ping (execution stopped outside the session) until its page arrives |
| Alpaca-app runbook | [kill-and-flatten.md](kill-and-flatten.md), section "Manual fallback", saved on the phone and walked through once with the app open (no order placed) |
| Evidence gate | the pre-registered record in `quantdesk-research` |
| Dollar limits | the arming record's budgets and limits, set by the owner ([p5-record.md](p5-record.md), "Dollar limits") |
| Alpaca support | the open questions of the plan (section 1), less options approval, which the dashboard answered on 2026-12-05: the "US residents" heading in the Terms, AUD funding costs, whether an OTO parent can be a stop-limit, DNE on the live account and its cut-off, the per-account rate limit, OTO legs after a partial fill |
| Tax and legal | the owner's own advisers |

## Before the first arming: start order, drills and the one-contract canary

These are how the items above are reached, in the order they are done. They add no condition to the list.

**1. Start order: execution before market-data.** market-data reads the session calendar from execution's read-only
relay (`GET /calendar` on `qd-internal`) and serves no data until it has one. So when execution is deployed for the
first time (P5), and after any restart of both:

1. Deploy or start execution first and wait until it is healthy (`sudo qd-status`).
2. Check that the relay answers, from the host (execution's fixed address in `compose/qd-execution.yaml`):
   ```bash
   d=$(TZ=America/New_York date +%F); curl -s -o /dev/null -w '%{http_code}\n' --max-time 5 "http://172.30.0.20:8000/calendar?start=$d&end=$d"    # 200
   ```
3. Start market-data after that. If market-data was already running before the relay answered, restart it, outside
   04:00-20:00 New York (its streams drop), so it reads the calendar at once instead of on its next refresh:
   ```bash
   sudo docker compose -p qd-market-data -f /srv/quantdesk/infra/compose/qd-market-data.yaml \
     --env-file /srv/quantdesk/releases/market-data.env restart market-data
   ```
4. Confirm: market-data's `/health` reads `ok`, not `degraded` for the calendar
   (`curl -s --max-time 5 http://172.30.0.21:8081/health`, or the console), and the 06:30 `entitlement-probe` of
   the next session passes; and, once [market-data #48](https://github.com/Algorythmos-AI/quantdesk-market-data/pull/48)
   is released, its `/calendar` `quality.ok` is true and `age_s` under 86,400 (step 5's command prints both).
5. On the day of an arming, read market-data's `/calendar` for today. It must answer 200, list today's session in
   `sessions`, and carry a `fetched_at` no older than 24 hours; once market-data #48 is released, also `quality.ok`
   true and `age_s` under 86,400. Any one failing means **do not arm**. Until #48 is released, market-data keeps a
   loaded calendar while its refresh fails and its `/health` does not show that (quantdesk-market-data issue #46).
   With #48, `/health` shows it (`calendar` `degraded` `CALENDAR_STALE` past 24 h, `down` `CALENDAR_NOT_COVERED`
   without today and the next three sessions) and market-data pages it ([alert-tiers.md](alert-tiers.md),
   market-data), but it still serves, and nothing refuses an arming over it.
   ```bash
   d=$(TZ=America/New_York date +%F); curl -s --max-time 5 "http://172.30.0.21:8081/calendar?start=$d&end=$d" \
     | python3 -c 'import json,sys,datetime as t; d=json.load(sys.stdin); a=t.datetime.now(t.timezone.utc)-t.datetime.fromisoformat(d["fetched_at"]); q=d.get("quality") or {}; print("sessions", len(d["sessions"]), "fetched_h", round(a.total_seconds()/3600, 1), "age_s", d.get("age_s"), "quality_ok", q.get("ok"))'
   ```
   `sessions 1` and `fetched_h` at most 24 (and, once #48 is released, `quality_ok True` and `age_s` under 86400):
   go on. Anything else, an error included (a 503, `sessions 0`, more than 24 hours, or after #48 `quality_ok False`
   or `age_s None`): do not arm. Before #48 the last two print `None`.

   **This step stays a reading by hand.** The calendar's age is not yet checked by the 09:20 arm-window check:
   execution's refusal of a stale calendar (at arming and at 09:20) is planned and not built, and the arm-window job
   is still parked (`jobs/parked/execution.yaml`). Once both that refusal and the unparked job are released, this step
   becomes "the 09:20 arm-window check exits 0" (`journalctl -u qd-execution-arm-window-check --since today`).

**2. Drills, each recorded with its date in the phase record.**

- [reboot.md](reboot.md): the host restarted once, everything back by itself.
- [rollback-drill.md](rollback-drill.md): `qd-rollback` there and back for every deployed app.
- [kill-and-flatten.md](kill-and-flatten.md): kill 1, 2 and 3 from the console and from the phone, and the host
  fallback `qd-kill`, with nothing open.
- [backup-restore.md](backup-restore.md): the restore test on real journals (the "Restore test" item).
- [alert-tiers.md](alert-tiers.md): one page of each tier received on the phone.

**3. The one-contract canary (P5 pre-step, owner-attended).** The first arming is not a normal session. It is the
canary of `quantdesk-execution` `docs/runbooks/first-contract-canary.md`: one contract through the whole live path,
with the owner at the console and the phone for the whole run (arm, the clone's own first entry, the stop seen
resting at the broker, kill 3, flat, the end-of-day reconcile, disarm). Read that runbook the day before; its step 0
requires this checklist to be complete apart from the first stop seen at the broker, which the canary provides. Its
abort rule is kill 3 at any step that does not read as written. The first normal session is the next session after
a clean canary and a clean reconcile, never the same day.

## Dollar limits: owner decisions so far

The limits themselves are set by the owner in the arming record at P5. These are the decisions and facts they must
respect, written down before any arming.

| Decision or fact | Value | Date |
|---|---|---|
| Starting live capital | **US$500** | 2026-12-05 |
| Engine that goes live first | **the Options Clone only**; Gap Hunter is built and stays undeployed until the next phase | 2026-12-05 |
| Alpaca options approval (Level 2) on the live account | **hard prerequisite for P5** (the only live engine trades options) | 2026-12-05 |
| Options Level 2 on the live account | **granted**: read by the owner in the Alpaca dashboard (account page, options trading level 2). Algo Trader Plus (SIP and OPRA) active on the login, plan Commission-Free, no positions or orders | 2026-12-05 |
| Short selling on the live account | **off** (account configuration, saved by the owner) | 2026-12-05 |
| Maximum margin multiplier on the live account | **1x** (account configuration, saved by the owner): buying power is cash only, whatever the equity | 2026-12-05 |
| Live account funding | **funded: yes, US$428.66** (read by the owner in the Alpaca dashboard; no positions) | 2026-12-16 |
| Starting capital as funded | the owner chose to start below the planned US$500, with the US$428.66 funded | 2026-12-16 |

What US$500 means for the arming step (to act on at P5, not before):

- **Buying power 1x, no shorting.** Alpaca gives an account under US$2,000 of equity 1x buying power and no short
  selling, and the owner has also fixed both in the account's own configuration (short selling off, maximum margin
  multiplier 1x, 2026-12-05), so neither changes when the equity grows. Every engine is long-only today; nothing
  may assume margin.
- **The sizing rule binds.** The gateway sizes each order at the least of the engine budget, equity × a fraction and
  buying power, read fresh (`architecture.md`, "Money"). For the Options Clone that is one contract's premium × 100
  against those three; a premium above the per-trade latch makes the trade unaffordable, so it is refused, not sized
  down. (Gap Hunter's paper book assumed a US$600 maximum notional, more than the whole account; it matters when
  Gap Hunter goes live in the next phase.)
- **Day one is 1 share or 1 contract**, as the plan says, and no size change before the P6 evidence gate.
- **Loss limits are small dollar figures.** Percentages of US$500 are a few dollars: a 2% day latch is US$10, a 1%
  per-trade loss is US$5. A single contract's premium or one share of a high-priced stock can exceed a latch by
  itself; the owner picks limits that still allow one trade, or keeps that engine disarmed.
- **Options approval is a hard prerequisite, and it is met.** The Options Clone is the only engine going live, so
  Level 2 options approval on the live account had to be confirmed before P5; the owner read it in the Alpaca
  dashboard on 2026-12-05 (table above). Do-not-exercise on the live account is still unconfirmed (support).
- **Day-trade rules.** The desk is intraday only (flat by the close minus 10 minutes). Ask Alpaca support whether
  the pattern-day-trader limit applies to this account at this equity (it has applied to margin accounts under
  US$25,000: at most 3 day trades in 5 business days), and whether a cash account changes that (settled funds
  only). Until answered, count day trades in the arming plan.

**Before day one:** the journals of execution and the engine are initialised (owner-p1-checklist.md, 5b), and the
engine's owner files are in place.

**Day one** (phase P5): one engine, 1 share or 1 contract, armed for one session. Then 10 sessions with no
unexplained reconcile mismatch, every position protected at the broker, and no latch breach, before any change of
size (phase P6, by a pre-registered evidence gate).
