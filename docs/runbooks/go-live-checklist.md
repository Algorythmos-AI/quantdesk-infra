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
| Alpaca support | the four open questions of the plan (section 1): Australian eligibility and options approval, the "US residents" heading in the Terms, AUD funding costs, whether an OTO parent can be a stop-limit |
| Tax and legal | the owner's own advisers |

**Before day one:** the journals of execution and the engine are initialised (owner-p1-checklist.md, 5b), and the
engine's owner files are in place.

**Day one** (phase P5): one engine, 1 share or 1 contract, armed for one session. Then 10 sessions with no
unexplained reconcile mismatch, every position protected at the broker, and no latch breach, before any change of
size (phase P6, by a pre-registered evidence gate).
