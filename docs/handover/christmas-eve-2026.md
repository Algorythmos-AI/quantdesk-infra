# Christmas Eve full-preparation session, 24 Dec 2026

**Record of 22 to 25 December 2026, not instructions. Run no command from this page.** Current state:
[state-2026-12-25.md](state-2026-12-25.md). Automatic arming:
[D-035](../decisions/D-035-automatic-paper-arming.md). Install: [auto-arm.md](../runbooks/auto-arm.md).

Written Thu 24 Dec 2026, about 09:00 Sydney (Wed 23 Dec, 17:00 New York). For the owner, who answers part 2, and for
the deployment lead, who works through parts 3 to 5.

## Why this session matters

The owner decided on 24 Dec to deploy today and run the New York half day of Thu 24 Dec armed on paper, from end to
end, and to treat it exactly like real trading. Its purpose is to expose every loophole, drawback and missing piece now,
fix them over the weekend, and make Mon 28 Dec the first clean, full session. A short session is not a reason for less
care: a fault found tonight is the result we want, provided it is recorded.

**The eight gates are unchanged.** None is recorded as passed yet. A gate that is NO or not known means the session runs
disarmed, which still exercises everything but the orders.

## How to use this page

- It adds no rule. The runbook ([deploy-paper-2026-12-22.md](deploy-paper-2026-12-22.md), "RB") and the handover
  ([handover-armed-paper-2026-12-23.md](handover-armed-paper-2026-12-23.md)) hold the commands and the gates. Where
  they are wrong, part 3 says so with evidence, and the lead corrects them there.
- Six specialists read all nine repositories and three fresh reviewers then tried to disprove the findings. Only code,
  documents and test rigs were used. **Nothing on the host or at the broker was checked.**
- **Reproduced**: shown in a test rig by a reviewer. **Read**: the code path was read and holds. Findings the second
  round did not cover are marked **one review**.
- No dollar figure and no account number goes on this page or into the pull request: the repository is public.
- Sydney is 16 hours ahead of New York.

## 1. State

| What | State | Basis |
|---|---|---|
| QD-EXP-0004 and QD-DEC-0005 | ACCEPTED on research `integration` (749c5d3); still PROPOSED on `main` (b764e6f) | Read |
| `LATCH_BUILDS` and `EVIDENCE_BUILDS` | both empty, so gate 7 is open | Read |
| Not yet on `main` | research #35, #36, #37; console #81, #82; one docs commit each in infra and execution | Read |
| What the host runs, from the owner's status of Thu 24 Dec 07:21 Sydney | disarmed, root kill 1; api, console and research on the new releases; options-clone and market-data on the old ones; execution not running; no execution or clone timers | Host |
| How far the deploy of 23 Dec got | recorded as stopped inside step 6.3, with execution's old folder moved aside; to be confirmed by the read-only commands | Record |
| Execution's image for `LATCH_BUILDS` and `EVIDENCE_BUILDS` | digest of `main` 06194b5, read from its CI run; research #38 | Read |

## 2. Questions for the owner

Answer in a comment, for example `Q1 A, Q3 A`. The lead writes the answer and date here. Without an answer, the "until
answered" line holds.

**Q1. Did you accept QD-EXP-0004 and QD-DEC-0005 yourself (research #37)?** Needed by 11:45 today.
- A. Yes.
- B. No, or not sure: the lead stops and the acceptance is reviewed.
- Until answered: research is not released, so gate 7 stays NO. Answer: **A**, the owner, Thu 24 Dec 2026, 07:39 Sydney
  (in the lead's session); the owner merged research #37 at 07:46.

**Q2. When is the first armed paper session?** Answered 24 Dec by the owner: **Thu 24 Dec New York, the half day**, if
all eight gates pass. This also accepts that the canary runbook asks for a full-length day.
**Changed twice on Thu 24 Dec 2026.** Early in the afternoon the lead held the deploy until Friday. The owner then
decided to deploy the same day, and the deploy finished on 24 December. The night ran **disarmed** (part 6). The next
possible armed session is Mon 28 Dec New York (Tue 29 Dec, 01:30 Sydney), if all eight gates pass.

**Q3. What do we do if an arming is refused tonight?** The safe answer and the answer that protects Monday's score
differ (finding S1).
- A. While you are awake and watching, leave the refused arming standing and fix the cause; it then arms **by itself**.
  Disarm at once if the cause is not understood, if you stop watching, or at 03:30 Sydney. **Recommended.**
- B. Always disarm at once. Safest and simplest, but Monday then scores `fail`.
- Until answered: B. Answer: **A, with Kill 1 pressed at once**, the owner, Thu 24 Dec 2026, about 11:30 Sydney (in the
  lead's session). On `ARM_REFUSED`: press Kill 1, leave the arming standing, find the cause. Clear the kill only when
  the cause is understood and fixed, and before 03:30 Sydney; otherwise disarm. Never arm a second time.

**Q4. Do you accept that a fault tonight can make Monday's score `fail`, even if Monday itself runs perfectly?**
QD-EXP-0004 counts everything from Wed 16:00 New York in Monday's session.
- A. Yes. The rule stands, and the first session that can score clean may then be Tue 29 Dec. **Recommended:** changing
  a scoring rule hours before the session it judges weakens the evidence.
- B. No: run tonight disarmed. This removes the arming risks, though an execution fault still counts.
- Until answered: the lead asks again before arming. Answer: **A**, the owner, Thu 24 Dec 2026, about 11:35 Sydney (in the
  lead's session). The rule stands.

*Q5 to Q9 below were not answered on this page, and merging it decides none of them.*

**Q5. What must paper show before real money?** Your plan is ten clean armed paper sessions. D-032 item 10 says paper does
not count toward P5's ten clean sessions, which are **live** ones after day one, and QD-EXP-0004 leaves the paper
threshold to you.
- A. Ten full paper sessions scored `pass`, **and** the go-live checklist and P5 preconditions. **Recommended.** Say
  whether the ten must be in a row; the recommendation is ten in total, restarting after a `FAIL` on R1 or R3.
- B. Another number or another meaning of "clean".
- Until answered: no live arming. Answer: ______

**Q6. How will the live account fit your cap on one contract?** One entry may use at most a quarter of equity, so live
needs four times the cap. Paper has far more, so it can take trades live would refuse.
- A. Fund live to at least four times the cap before P5.
- B. Lower the cap, on paper too, and accept fewer trades.
- C. Decide after the paper sessions.
- No recommendation: it is your money. Until answered: no live arming. Answer: ______

**Q7. When is the console fix #82 released?** The false all-clear is narrower than first thought: mainly shares delivered
by an exercise or assignment, which would show the next business day.
- A. In today's deploy if it is on `main` by 11:45, otherwise before Monday. **Recommended.**
- B. Later: check the broker's positions page by hand until then.
- Until answered: not deployed today. Answer: ______

**Q8. Do you accept QD-DEC-0006 (the clone's scaled loss stops)?** A day on which the clone's own stop trips scores `fail`
either way, because the scorer does not read the record.
- A. Accept it and leave the scorer alone for now. **Recommended.**
- B. Accept it and change QD-EXP-0004 and the scorer too, before the sessions they would score.
- C. Do not accept it.
- Until answered: it stays PROPOSED. Answer: ______

**Q9. Who runs repairs on the host (D-034, #180)?**
- A. You run every repair from a runbook, count the need for four weeks, then decide again. **Recommended.**
- B. Some repairs run without asking you: this needs a new design and a change to D-030.
- Until answered: D-030 stands. Answer: ______

**Also decided, gate 8 line 1.** P3, the replay of the strategy, was never run. The owner waived it for paper on Thu
24 Dec 2026, 07:55 Sydney, and confirmed about 11:35 that the waiver counts as a YES in the go-live checklist **on paper
only**. It never counts for real money. Nothing yet shows that the strategy makes money.

## 3. Findings

### Result of the challenge, Thu 24 Dec, 09:25 to 09:40 Sydney

Eight read-only reviewers, each told to disprove its area, and the lead's own reading of the serious ones. Nothing was
struck. "Rig" means released code run offline. The changed advice below **replaces** the action in the tables after it.

| # | Verdict | What changes |
|---|---|---|
| D1, D4, D6, D7 | KEPT | D1 also covers step 3, which starts every timer again. D4: no merge to execution `main` today. D6 is mostly moot: step 3 is recorded as done |
| D2 | CORRECTED | **No `sudo qd-up` before step 6.4 is green**: it would start the old execution on the paper policy |
| D3 | CORRECTED | Nothing can be scored now: `bin/qd-rehearsal:192` needs execution's journal, which step 6.1 moved. After 6.4, count each day's `session_end` rows; a day that has one is scored before step 7, the others may wait. 23 Dec is refused before 16:00 Sydney without such a row. An unscored day stops Monday's scoring (exit 4) until it is scored; it does not lose Monday |
| D5 | CORRECTED | `api.json.before` goes back before the api's rollback. There is no `qd-rollback base` |
| S1 | KEPT | Rig: a refused arming armed by itself later, with no new page. With Kill 1 on, the entry was still refused |
| S2, S3, S4 | KEPT | S2: "In dispute" for about a minute is normal; proof is the arming tile reading Armed **and** `qd-status` reading armed |
| S5 | KEPT, wider | **The clone's fill pages go to Telegram only**, and a stuck exit never pages while the console can read "All clear". Watch the console and the broker's app from 02:00 |
| S6, T6 | KEPT | corrected in this pull request |
| S7 | CORRECTED | Sign in at about 00:40, not 23:00: six hours from 23:00 ends at the close |
| T1 | KEPT | The stop stays until Kill 3 or execution's own backstop at 04:50; both try again on every poll |
| T2 | CORRECTED | Never cancel the resting stop first. Wait until execution is healthy and two minutes past its restart, then Kill 3. Only if it is not flat after 60 seconds, with `RESTARTED_WITH_OPEN_TRADES` and `UNPROTECTED_NO_ROOM` paged, cancel the one working sell in the app, and place no sell yourself: Kill 3 sells on its next poll. Never cancel into a halt or with no bid. Docker restarts execution by itself after a crash |
| T3, M3 | CORRECTED | M3 also matters tonight: a poll more than 2 seconds behind makes a healthy position exit as `blind` (rig) |
| T4, T7 | KEPT | An entry that fills in the two minutes after a restart has no stop until they end |
| T5 | CORRECTED | The halt feed must be **connected** before 20:00, so the last market-data start is at 19:00. A later stream drop brings the fault back at any hour: read each exposed name's state again at 01:20 and 01:50 |
| M1 | CORRECTED | **Today's deploy can fail Monday without any arming**: some faults are journalled as disarms while unarmed. After step 9 read the disarm rows and the lost pages |
| M2, M5, M6 | KEPT | |
| M4 | CORRECTED | The `plans` folder must stand beside the folder given to `qd-rehearsal` |
| Part 4 | KEPT | Every time was computed again with the released code. Add 00:40, clear the kill, and 00:55, the pre-open check |

**Missed by the first round:** an order placed by hand can make execution disarm itself, and can leave a trade open in
its books that refuses Monday's arming, with no documented repair (rig). A reviewed repair joins item 12. Monday is
scored once its 08:45 reconcile result exists and well before Wed 30 Dec 01:05 Sydney: earlier or later is a permanent
`fail`. Execution is not restarted between an arming and that session's score. `max_arm_hours` must cover Monday, about
6.1 hours.

**Against deploying today:** its own author concluded to deploy, because waiting leaves the host half-changed and does
not protect Monday. It stops if a rollback file or execution's old folder is missing. **Against arming tonight:** no
engineering reason to refuse a one-contract canary, but a normal full session tonight would break the go-live
checklist, which puts it on a later day than the canary.

### Before the deploy

| # | Finding | Evidence | Action |
|---|---|---|---|
| D1 | Repeating the runbook on a part-updated host overwrites its own "before" files, and can label a paper journal `live-main`, so rollback has two candidates. Read | RB:171-175, 345, 410, 736 | Establish the host's state first (part 5). Skip finished steps; never repeat steps 1, 6.1 or 7 |
| D2 | `qd-deploy` answers "nothing to do" and starts nothing when the release file already names that digest. An edited `api.json` is not loaded either. Read | `bin/qd-deploy:101-104` | `sudo qd-up` starts what is down. A running api needs a reviewed restart command (see #182) |
| D3 | 21, 22 and 23 Dec must be scored, in order, **before** the clone's journal moves. Afterwards each gets a permanent `insufficient`, and any unscored day blocks Monday. Read | `bin/qd-rehearsal:172-191, 222`; research `jobs/cli.py:556, 744` | Score first. If a `live-main` clone folder already exists, stop and find each day's journal |
| D4 | One research release can do the work of two: execution's `main` digest can go into both constants before the deploy. Tested | research `armed.py:277, 462`; `tests/test_armed.py:481` pins one of them | Freeze execution `main` (06194b5). If step 6.4 prints another digest, redo the constants |
| D5 | Rollback of api, execution, market-data and base is refused from 19:45 Sydney, and `.previous` holds one step only. Read | `bin/qd-lib.sh:126-137, 389-401` | Save the full digests first; go or no-go at 17:30. For the api use `qd-rollback`, which handles the schema |
| D6 | The unit install refuses while the backup runs: from 11:30, for up to two hours. Read | `systemd/qd-backup.timer`; `bin/qd-install-units:44` | Plan step 3 after it ends |
| D7 | Runbook and handover carry full-day times, and an old `superseded_from`. The accepted value is 2026-12-24. Read | RB:149, 576-595, 691 | Use part 4. Correct the text, never the accepted record |

### At arming

| # | Finding | Evidence | Action |
|---|---|---|---|
| S1 | **RB:700 says to disarm on `ARM_REFUSED`. That makes Monday `fail` for good, even after a successful second arming.** Leaving the refused arming in place means it can arm by itself later. Reproduced in the scorer | research `armed_job.py:405, 662`; execution `gateway.py:935`; api `control.py:282` | Arm once, only after the 01:05 and 01:20 checks are clean. Then Q3 |
| S2 | The console's green answer means the api recorded the arming, not that execution took it. Read | console `control-form.ts:160`; execution `gateway.py:953` | Wait for execution's own row to say armed, with no dispute |
| S3 | Some arming figures are accepted but can never trade. One contract needs budget and per-trade loss of at least its full cost, max gross at least **twice** that, equity at least four times. Reproduced | execution `risk/guard.py:191` | Run the true-or-false check in part 5 |
| S4 | The clone's own entries can stay off although the desk is armed, if reconcile was not clean when it started. Not always paged. Read | options-clone `runner.py:446` | Reconcile clean before 01:25. After it, the `off` list in the clone's `armed` line is empty, or only `not-armed` |
| S5 | A failed clone session pages at high priority, not emergency. Whether it rings on a silent phone depends on the phone. The clone's worst cases do page as emergency. Read | `bin/qd-alert:67`; core `pushover.py:71` | Test it on the owner's phone, on silent, before arming. Confirm the heartbeat check exists |
| S6 | The stop test must use a contract that expires after Thu 24 Dec, not after Wed 23. Read | handover, step I | Correct it. Arming after 02:00 is accepted tonight, so do not rush the test |
| S7 | The recorded console sign-in lasts 6 hours. Read; the present setting was not checked | `docs/runbooks/p1-record.md:95` | Sign in again after 23:00, on both devices |

### While a trade is open

| # | Finding | Evidence | Action tonight |
|---|---|---|---|
| T1 | **An exit that cannot go out at once is never sent again**, by the gateway or by the clone, its forced flatten included. The resting stop stays until the close. Reproduced twice | execution `oms/manager.py:866, 901, 937`; options-clone `intent_book.py:375` | "Exiting" with no sell at the broker after 60 seconds: Kill 3. It worked in the rig, and can take 5 minutes |
| T2 | **If execution dies just after the broker accepts an order, a restart loses the link to it, and Kill 3 cannot close the position.** Reproduced twice | execution `oms/manager.py:524, 957, 974` | No restart while a trade or order is open. If it dies: **do not cancel first**; follow the corrected T2 above |
| T3 | **One failed quote read sells a healthy position as `blind`.** The rule is meant to wait 120 seconds, but needs a position mark that execution never sends. Reproduced | options-clone `decide.py:366`, `intents.py` (`mark=None`); `config/options_clone.yaml:41` | Record every `blind` exit as suspect |
| T4 | After any execution restart, up to 2 minutes pass without exits, new stops or Kill 3. A stop already resting stays. Reproduced | execution `lease/lease.py:33` | Wait it out; do not restart again |
| T5 | After a market-data restart or reconnect past 20:00 Sydney, a name outside the ten defaults (GOOGL, PLTR, AVGO) can read "halt unknown" all session. That blocks entries and can set off T1. Reproduced | market-data `halts.py`, `settings.py:16` | Finish restarts before 20:00. Check the halt state of every focus name before 02:00 |
| T6 | The emergency flatten card says to open the **live** account. Read | `docs/runbooks/kill-and-flatten.md:62` | Tonight it is the **paper** account. Correct the card before arming |
| T7 | **A paper position can stay open over Christmas** if a host, feed or broker fault lasts to the close. Option stops lapse at 05:00 Sydney, and nothing can be sold until Monday's open. Read | execution `protect/orders.py:4`; `oms/manager.py` | The owner reads the paper account's positions from 04:25 to 05:00 |

### For Monday

| # | Finding | Evidence | Action |
|---|---|---|---|
| M1 | These events from Wed 16:00 New York on make Monday `fail`: an arming never taken, any disarm by execution (a true loss latch included), a lost page, a new journal after an arming. An owner disarm **after** execution took the arming does not. Reproduced in the scorer | research `armed_job.py:209, 405, 662`; `armed.py:201-234` | Never move, re-initialise or edit execution's journal after tonight's arming |
| M2 | The clone refuses a stale quote under a name the scorer does not know, so a missed entry the lab took is unexplained and Monday fails. Read twice | market-data `quality.py:56`; options-clone `chain.py:260`; research `session.py:200` | Fix, or register the mapping |
| M3 | A slow poll refuses the freshest quotes as `future-quote`, and that signal is lost. Read twice | options-clone `runner.py:852, 890` | Read the clock again after the chain read |
| M4 | Monday scores `insufficient` without the lab's `plans/` folder beside its `decisions/` folder, or without execution's page ledger and alert state. One review, run in the scorer | `bin/qd-rehearsal:486` | Add the copy step; confirm both files exist |
| M5 | Execution's `unprotected` and `stop_slippage` latches and the reconcile block survive the weekend and refuse arming. The clone's drawdown latch survives too: the desk arms and the clone never enters. Read twice | execution `latches.py:35`, `eod.py:79`; options-clone `limits.py:155` | List them after 08:45 Friday |
| M6 | A new execution image over the weekend needs its digest added to the constants and research deployed again. One review | research `armed.py` | Include it in the fix plan |

## 4. The session, minute by minute

Read from the code and the timers, and checked twice. The timers installed on the host were not checked.

| New York, Thu | Sydney, Fri | What |
|---|---|---|
| 09:05 | 01:05 | Pager check (gate 4) |
| 09:20 | 01:20 | Arming check (gate 5) |
| 09:25, 09:30 | 01:25, 01:30 | The clone prepares; the market opens |
| 09:45 | 01:45 | Stop test (gate 1), then arm only on eight YES |
| 10:00 to 11:30 | 02:00 to 03:30 | New entries. One sent near the end can fill minutes later |
| 11:45 | 03:45 | Contracts expiring that day are closed |
| 11:55 | 03:55 | Do-not-exercise sweep |
| 12:10, 12:20 | 04:10, 04:20 | The clone closes the rest, then checks it is flat |
| 12:25 | 04:25 | Emergency page if the clone still holds something. The owner starts reading positions |
| 12:50 | 04:50 | Execution's own backstop closes anything left |
| 13:00 | 05:00 | Close. Option stops lapse |
| 16:45 | 08:45 | End-of-day reconcile |

**No trade is not a failed rehearsal**, but it proves less. Good without a trade: the clone's `armed` line says half day,
decisions run from 10:00 to 11:30, it verifies flat at 12:20, writes `session_end`, and the reconcile is clean. Orders,
the resting stop, exits and fill pages then stay **untested** and are recorded as such. Do not raise the cap to force a
trade.

## 5. Work for the lead, in order

An item is done only when its evidence is written beside it. Merges to `main`, host commands, keys, figures, arming and
disarming are the owner's: give him one command at a time and say what a pass looks like. Times are Sydney, today, and
are targets except the 12:00 opening and the 19:45 hard stop.

| # | By | Item | Done when |
|---|---|---|---|
| 1 | now | Challenge this page: try to disprove parts 3 and 4 and record what fails | each finding is kept, corrected or struck |
| 2 | now | The host's state, with the read-only commands below | versions, account and journal labels written in part 1; execution is disarmed |
| 3 | after 6.4 | Score 21, 22 and 23 Dec in order (D3, as corrected) | three results, or the owner accepts a loss in writing |
| 4 | 11:45 | Q1 answered; digest into both constants and the test; one research release (D4); console if Q7 is A | research `main` is green and shows both records ACCEPTED |
| 5 | 11:45 | Correct RB, handover and flatten card: D7, S1, S6, T6 | merged into `integration` |
| 6 | 12:00 | Save full digests and "before" files under new names (D1, D5) | written down |
| 7 | 17:00 | The deploy by the runbook, one step at a time, after the backup ends; not 14:30 to 15:00 | runbook step 9 is green: gate 3 |
| 8 | 17:30 | Go or no-go | the owner's word; any rollback ends by 19:45 |
| 9 | 19:00 | Last market-data start (T5); phone test (S5); arming figures (S3); old connector off (gate 2); checklist (gate 8) | each written as YES or NO |
| 10 | Fri 01:05 on | Part 4 with the owner | eight YES and armed, or disarmed with the reason |
| 11 | Fri 09:00 | Session report: every fault, page, refusal, latch and `blind` exit, with times | added to this page |
| 12 | weekend | Fix T1, T2, T3, M2, M3 and what tonight adds: a failing test first, two reviews for execution, then M6 | released and deployed by Mon 19:45 |
| 13 | Mon | The eight gates again for the full session, with full-day times | eight YES, or disarmed |

**Changed by the owner on 24 December, about 10:15 Sydney: "add them tonight".** #177, #178, #182, #175 (switched off),
#179 and #181 are on `main` through release #184, and the clone's flat check (#45) through options-clone #46. Each was
reviewed by agents that had not seen its reasoning. The install is step 3a of the runbook. #180 waits for the owner's own
reading.

If the fixes in item 12 are not proven by Monday 17:30 Sydney, the lead says so plainly and the owner decides whether
Monday is armed.

### Read-only host commands (the owner runs them, one at a time)

```bash
sudo qd-status
sudo git -C /srv/quantdesk/infra rev-parse HEAD
sudo tail -n 40 /srv/quantdesk/deploy/deploys.jsonl
sudo sh -c 'ls -ld /srv/quantdesk/execution* /srv/quantdesk/options-clone* /srv/quantdesk/owner/*/*'
sudo sh -c 'for f in /srv/quantdesk/execution*/journal/execution.jsonl; do echo "$f"; head -1 "$f" | jq -c "{type,account_ref,ts}"; done'
sudo jq '{env, allow:(.allow|keys)}' /srv/quantdesk/policy/accounts.json
sudo ls /srv/quantdesk/research/research/reports/rehearsal/options_clone/
sudo sha256sum /srv/quantdesk/policy/paper-figures.json
ls -l ~/*.before ~/paper-*
```

The hash must equal `paper_figures_sha256` in QD-EXP-0004. Never make the figures file again: a new one has a new hash.

S3's check prints only `true` or `false`. It assumes the budget is the cap on one contract:

```bash
sudo jq '.arm.budgets[0].usd as $b | .arm.max_gross_usd >= 2*$b and .arm.per_trade_max_loss_usd >= $b and .paper_balance_usd >= 4*$b and .arm.max_positions == 1' /srv/quantdesk/policy/paper-figures.json
```

## 6. Session report, night of Thu 24 to Fri 25 Dec

Written Fri 25 Dec, 06:10 Sydney, and completed at 08:55, from read-only reads of the host. All times are Sydney.

**The end-of-day reconcile ran at 08:45 and is clean:** code `OK`, 0 mismatches, 0 orders at the broker that the journal
does not hold. It compared 0 fills, because there were none, so it says nothing yet about reconciling a real trade. At
08:52 no unit was failed, nothing was armed and every app was healthy.

**Result: ran disarmed.** The owner had not replied by 01:20, so under the rule agreed that day the root kill was not
cleared, the stop test was not run, and gates 1 and 8 stayed open. No system fault caused it. No order was sent.

| Gate | Result |
|---|---|
| 1 Stop test | NO, not run |
| 2 Account clear and old bot off | good at 00:42; the last look at 01:15 was not done |
| 3 Deploy, 6 and 7 | YES |
| 4 Pager check, 01:05 | passed, both pagers accepted |
| 5 Arming check, 01:20 | ready, no codes |
| 8 Checklist | NO, waiting for gate 1 |

### What worked

- The pre-open check at 00:55: 94 checks, 0 failed, 20 warnings.
- The clone's first session on this host. It saw the half day, wrote all 225 decision lines (5 names, 45 bars, 10:00 to
  11:28 New York), was flat at its 04:20 check with a clean reconcile, and ended normally with 0 trades.
- The do-not-exercise sweep at 03:55 ended normally.
- No container restarted, and no QuantDesk service failed after the deploy afternoon.
- The bot's review at 08:30: its journal's chain verified, no reason given against the session.
- Execution sent no alert overnight. Its page list holds one entry, `ARM_WINDOW_NOT_READY`, from Thu 15:02.

### Every fault, warning, refusal and odd exit

| Time | What | Reading |
|---|---|---|
| Thu 15:02 to 15:05 | Arming check, reconcile and sweep failed when their timers were started | Starting a stopped timer with an old last run starts its job at once. The reconcile's log says `Address already in use`: several containers started together. Runbook fix, W1 |
| Fri 00:55 | 20 warnings | 17 are small vendor differences, 2 are pre-market moves since the radar. One is larger: a previous-week low for a name not traded that night. To be explained, W7 |
| 01:30:01 | `GAP_CHECK_SKIPPED_NO_BARS` | Harmless, from the code: one second after the open there are no bars to check, and no fault code is set |
| 02:00 to 02:08 | Market word `unknown` for all 5 names, 5 bars each | From the code: not enough bars yet for the averages |
| 02:04 | The only signal, refused as `entries-off` | Expected while disarmed with a kill on. It also failed the room and spread checks, so on this record an armed desk would have refused it too |
| 02:41 | Two tunnel errors, `context canceled` | A console request ended before its answer. No sign of an outage |
| 04:16:28 | **Execution: `BrokenPipeError` while answering an engine-state read** | The caller stopped waiting before the answer. Once in the night, with nothing open. It was a temporary job on the engines network, very probably the options bot, whose client waits 5 seconds and tries up to three times. The answer needs the gateway's lock, which a poll holds while it reads the broker. A busy execution is **likely, not proven**. With a trade open, such a delay could trigger M3. W4 |
| 06:01:49 | The owner cleared the root kill on the host | After the close. The owner then chose to leave it clear. Reason not given. The desk is not armed |

Execution's journal holds one `disarm` line, from Thu 14:53. It is the line that starts every new journal, which the
scorer leaves out when the journal's chain verifies. No other disarm was written. The bot's own alerts were not read, and
pages received on the phone were not compared with the host's records.

### What the night did not prove

Orders, fills, the resting stop, exits, flatten, fill pages and the arming itself stay **untested on this release**.

### Weekend fix plan, in order

Each code fix starts with a failing test. Execution and any order path need two reviews by people or agents that have not
seen the reasoning. Deploy window: Sat 26 Dec 12:00 to Mon 28 Dec 19:45.

| # | Item | Proven when |
|---|---|---|
| W1 | Runbook: safe timer start, timers by name, `sudo journalctl` | merged; the Monday steps use it |
| W2 | T1: an exit that cannot go out is sent again | the rig case passes; two reviews |
| W3 | T2: a restart keeps its link to an accepted order, so Kill 3 can close; plus a reviewed repair for a trade left open in the books | the rig cases pass; two reviews |
| W4 | T3 and M3: one failed quote or a slow poll no longer sells a healthy position; find the 04:16 caller and delay | the rig cases pass; the cause is written down |
| W5 | M2: the scorer knows the clone's stale-quote refusal | scorer test passes |
| W6 | M6: release and deploy, new execution digest in research's constants. Console #81 and #82 (Q7) if the owner agrees | host versions read back; every app healthy |
| W7 | Explain the larger pre-open warning | cause written down |
| W8 | Score 23 Dec, then 24 Dec, before Monday's; stage the lab's decisions and `plans` folders | a result for each day, or the owner's written word |
| W9 | Night card rewritten for a full session | checked twice against the timers |
| W10 | Execution: position findings on two different symbols in consecutive polls no longer disarm the desk (`gateway.py:1393-1417`) | test passes; two reviews |
| W11 | Install infra `dc6b8be` in its own reviewed slot | installed and healthy, or a new date set |

**To be proven by Mon 28 Dec, 17:30 Sydney:** W1 to W6, W8 and W9, with a clean reconcile and no latch in force. If W2, W3
or W4 is not proven, the lead says so and recommends running disarmed. Gates 1, 2, 4 and 5 are done again that night.
