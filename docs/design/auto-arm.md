# Automatic paper arming and unattended sessions: design and evidence

Draft for the owner, Fri 25 Dec 2026. Nothing here is built or decided until its decision record is merged. Times are
New York unless they say Sydney (New York + 16 hours until 13 March 2027). Findings come from code, simulations and
test rigs on private copies. **Nothing was checked on the host or at the broker.** No figures or account numbers belong on this page.

## 1. The owner's decisions, 25 Dec 2026

1. QuantDesk arms itself on **paper** when every check is green. If anything is not green, stale or unreadable, it does
   not arm, and his phone is told.
2. **Target: the full session of Mon 28 Dec 2026.** He sleeps through it. No arming by hand, no one watching.
3. He switches it on **once**, with his one-time code. No weekly or nightly renewal.
4. After a fault, a kill, a disarm or a loss limit it stays off until the cause is fixed and he switches it on again.
5. Read-only agents audit every session, one after another, and report to him.
6. After a few clean weeks, a fixed list of small safe repairs may run without asking him. Not part of this work.
7. Real money is a separate decision. Nothing here applies to it.

## 2. The protocol

| Step | When | What | Holds because |
|---|---|---|---|
| P1 Grant | once, daytime | Owner route with one-time code. Stores account, `paper`, limits and their hash | no machine key can reach it; one audit row |
| P2 Evidence | 09:05 to 09:38 | pager check (09:05, one retry 09:13), arming check (09:20), clone ready (09:25), turn-up | result files dated today, never the clock alone |
| P3 Decide | 09:40 | root writes one dated decision. Green only if every item in section 3 is true | root-owned folder; the arming key cannot write it |
| P4 Arm | after P3, by 09:55 | a separate container with its own key and one route sends **one** request. The api checks all again and writes attempt and arming together | one attempt a night, refused or not |
| P5 Take | within 60 s | execution takes it once. Paper only, no kill since issue. A refusal is final. Never restored after a restart | the day's mark is on disk before it is judged |
| P6 Confirm | by 09:59 | a second check confirms the arming. **No entry before it.** No confirmation: execution disarms itself | fails closed if the job or the api dies |
| P7 Run | 10:00 on | entries to 14:30; flat by 15:10; execution's backstop 15:50 | section 4 |
| P8 Stop | any time | for the day, or until the owner (section 5) | |
| P9 After | 16:45 on | reconcile, retry 17:05, score 17:30, facts file, audit agents from 19:00 | |

P2's turn-up check, P3, P4 and P6 are **one systemd unit** running its steps in order, not four timers. In a simulation
of a slow night, separate timers overlapped and the confirmation came after entries had opened.

## 3. Green means all of these

A session today. The **previous session's** reconcile file says `OK` (a missing file is red: today only a mismatch
blocks). No block, latch, kill or off-file. Pager passed today. Fresh readiness from the serving gateway, reconcile
clean. The clone is running, and its state is read again now, not from its 09:25 line. No failed pre-open check. Account
flat, no working order. Figures hash equals the grant's. Running image digests are the approved ones. Deploy lock free.
Disk space and clock in tolerance. The off-host alarm answered.

The broker stop test cannot run unattended: it needs the market open, the owner's typed yes, and another account's key.
**The first automatic trade is the test:** one contract. If its stop does not rest within the record's ceiling
(`r1_protect_ceiling_s`), execution closes the trade, disarms and stays off. The owner accepts this in the decision record.

## 4. What must be true before nobody watches

Ref: T, S and M are findings of the Christmas Eve page (#183). "Rig" means reproduced with test doubles.

| # | Must hold | Evidence today |
|---|---|---|
| F1 | T1: an exit that cannot go out is retried until flat. Bound to its **trade id**, capped at the lots held, dropped when that trade closes | rig: never retried. Rig: a naive retry sold a newer trade |
| F2 | T2: order ids are saved before sending and relinked on restart. If the broker does not know the order, the stop is back within 30 s | rig: Kill 3 cannot close. Rig: a naive relink left no stop for 120 s |
| F3 | T3 and M3: one bad or late quote never sells a healthy position, and never loses a signal | rig: sold at once |
| F4 | A full disk never stops an exit: every save on the exit path may fail without raising | rig: the stop was cancelled and nothing sold |
| F5 | A database outage never stops an exit from the sole writer | rig: after about 110 s no exit, Kill 3 included |
| F6 | The clone silent for 10 minutes with a trade open: execution closes it. Counted from process start too; the heartbeat names the trades it manages | rig: open until 15:50 |
| F7 | The first-fill rule of section 3 | today: latches and pages only |
| F8 | After a restart: open trade protected, exits run, **loss limits still counted**, no new entry that day | rig: unarmed, a loss past the limits tripped nothing |
| F9 | A flatten that does not fill puts the stop back between tries | rig: 299 s without a stop |
| F10 | A reboot brings execution back, then the clone, exits only | read: the clone does not come back |
| F11 | An alarm from outside the host when no decision was made by 10:00 | read: the pager check's own failure pages nobody |
| F12 | Job containers that share an address wait for each other | seen on 24 Dec: `Address already in use` |

**Also from the state page (#186):** B1, execution too slow to answer the clone; R1, findings on two symbols taken as one.
The turn-up check of P2 is on `main` (`dc6b8be`) and **not installed** on the host: install it in its own slot first.

**The first automatic night is the canary:** one contract and one trade at most, then no new entry. Later nights follow
the normal rules once it was clean. Proposed for the decision record; the owner accepts it there.

**Never:** a second sell for the same lots, a short position, a market order on an option, an automatic Kill 2.

## 5. Stop rules

- **For the day:** the day-loss limit; five entries; three losses; any execution restart; two `blind` exits; an exit
  unfilled after five minutes.
- **Until the owner:** week or peak loss; an unprotected position; a reconcile mismatch or no result; a position held
  overnight; a journal, contract or stop-test fault; a trade the rules cannot explain. This suspends the grant durably:
  `sudo qd-kill clear` alone must not bring arming back.

## 6. What the prototype proved

`docs/design/auto-arm/`: patches on api 20a44ed and execution 243488c, and a joined test. **For reading, not for
merging.**

| Run | Result |
|---|---|
| Execution, new tests | 143 passed |
| Api, new tests | 47 passed, 47 skipped: the Postgres half was **not run** |
| Both programs joined | passed on SQLite; the Postgres half skipped |
| Api, full suite | 2 failures, the same 2 without the change (they need a non-root user) |
| Execution, full suite | 2 failures, both rules against the word "paper" in `src` and docs: D-032 item 3 |

Shown: all green arms once; each red stays off; a refusal that later turns green never arms; a replay, a second or a
lost request never arms twice; a kill set and cleared between two reads is seen; a restart never restores the arming;
arming by hand still works.

Not in it, and needed: P6's lock; the root decision step; the separate container and key; F1 to F12. Its item list still
names a stop test and an audit verdict: remove both.

## 7. Traps

1. **Order of release.** The released execution knows nothing of automatic arming and would retry a refused one: release
   **execution before the api**. An unknown scope makes the api refuse every machine call: deploy the api **before**
   `scopes.json` names the new scope, and take the scope out **before** any api rollback.
2. **Paper only, in code.** `paper` must be a literal in the api. Execution's isolation tests forbid the word and any
   comparison: the decision record must name one exception, or execution must take it from the signed record's type.
3. **Scoring.** QD-EXP-0004 counts only the owner's own arming, so an automatic one scores `fail`. The record may still
   change now, because no armed session has lines yet. It must be amended and accepted **before** the first automatic
   arming, together with `qd-rehearsal`'s actor query, the scorer and execution's new digest.
4. **Monday's span is open since Wed 23 Dec 16:00.** Any execution disarm, lost page or new journal this weekend counts
   in Monday's score. A weekend deploy must not cause one.
5. **Rules that say the owner arms each session:** infra `AGENTS.md`, D-030, D-032 item 9, and pages in api, execution
   and console. The decision record comes first.
6. **Length.** 09:40 to 16:00 is more than 6.1 hours: check `max_arm_hours`.
7. **Expiry.** The api takes it from the calendar, so a half day ends at its own close.
8. **Figures.** The owner's figures file stays readable by root only. Root compares its hash; nothing else reads it.
9. **The host report leaks (#175).** Audit agents get a closed list of facts instead: names from a fixed list, whole
   numbers, yes or no, dates. No log, broker or market text. Private storage: these repositories are public.
10. **Clone and gateway disagree on time:** the clone takes a quote up to 2 s ahead, execution refuses past 1 s
    (`chain.py`, `risk/limits.py`). Decide on one, with a record.

## 8. The trading rules

One run changed 46 rule values in the clone, one at a time, and ran most of its tests. **28 changes were caught, 18 were
not.** One reviewer, cut short: run it again in full first. Not caught:

room to move (2.0) and its edge; shock-bar size; the pause before news; the Fed-day blackout; the start of the late
delta; the spread limit, in percent and in dollars; both volume limits; quote age at its edge; a quote from the
future; profit at the next level; the bar stall; the half-day last entry; the pause after two losses and its length;
done after three losses.

A rule without a test can break unseen. Add a test on each side of each limit. **Change no value:** the rules are frozen.

## 9. Proof without the market

1. **Rigs:** every item of section 4, and each one again with a second fault at the same time.
2. **A whole night, offline:** the real api, execution, clone and market-data code with a fake broker and a fast clock,
   from 16:00 to 16:00. Full day, half day, holiday; then with a crash, a full disk, no database, a dropped feed, a
   refused order, a slow secrets job and a reboot. After every run: flat or explained, one arming at most, every order
   accounted for. All of it under `tests/`: the repositories forbid simulators in shipped code.
3. **Recorded days:** the host's own tape and journals of 21 to 24 Dec, if they exist. The owner fetches them. 24 Dec
   must give the same 225 decisions again.
4. **Not to be used:** the 20 sessions from 19 Nov to 18 Dec. QD-EXP-0002 and QD-DEC-0003 allow one sealed look. Engineering tests
   on them would spoil the only evidence on the strategy.
5. **Drills on the host, disarmed, market closed:** stop the database, fill a test disk, kill execution and the clone,
   reboot, block both pagers, turn off the decision timer.

**What only the market can prove:** a real stop resting and filling, cancel-then-sell timing, the broker refusing an
oversell, real quotes and halts. That is why the first night is one contract with the strictest stop rules.

This proves that the machine follows its rules. It does not prove that the rules make money: the replay (P3) was never run.
