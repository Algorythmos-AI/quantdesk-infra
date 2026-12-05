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
| Dollar limits | the arming record's budgets and limits, set by the owner |
| Alpaca support | the open questions of the plan (section 1), less options approval, which the dashboard answered on 2026-12-05: the "US residents" heading in the Terms, AUD funding costs, whether an OTO parent can be a stop-limit, DNE on the live account and its cut-off, the per-account rate limit, OTO legs after a partial fill |
| Tax and legal | the owner's own advisers |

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
| Live account funding | **not yet**: cash US$10.55 at the time of the read; the US$500 deposit is still to be made | 2026-12-05 |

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
