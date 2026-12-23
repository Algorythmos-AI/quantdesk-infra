# Owner decisions and open work, Thu 24 Dec 2026

Written Thu 24 Dec 2026, 08:45 Sydney (Wed 23 Dec, 16:45 New York). For the owner, who answers part 1, and for the
deployment lead, who works through part 2 in order.

This page adds no rule. The runbook ([deploy-paper-2026-12-22.md](deploy-paper-2026-12-22.md)) and the handover
([handover-armed-paper-2026-12-23.md](handover-armed-paper-2026-12-23.md)) hold the commands and the eight gates.
Where this page differs from them, they win. Their dates are Wednesday's: correct every date before using a step.

**Read** means read from GitHub for this page. **Not known** means it can only be read on the host, by the owner.

## State

| What | State | Basis |
|---|---|---|
| QD-EXP-0004 and QD-DEC-0005 | ACCEPTED on research `integration` (749c5d3); still PROPOSED on `main` (b764e6f) | Read |
| `LATCH_BUILDS` and `EVIDENCE_BUILDS` | both empty, so gate 7 is open | Read |
| Not yet on `main` | research #35, #36, #37; console #81, #82; one docs commit each in infra and execution | Read |
| Which versions the host runs, and whether the paper deploy finished | not known | Host |
| The eight gates | none recorded as passed | Read |

## Part 1. Questions for the owner

Answer in a comment on this pull request, for example `Q1 A, Q2 B`. The lead writes each answer and its date into
this page. No answer means the "until answered" line holds. Never write a dollar figure or an account number here.

### Q1. Did you accept QD-EXP-0004 and QD-DEC-0005 yourself (research #37)?

- **A.** Yes.
- **B.** No, or not sure: the lead stops and the acceptance is reviewed before any release.

Until answered: research is not released to `main`.
Answer: ______

### Q2. When is the first armed paper session? (answered)

- **A.** Mon 28 Dec New York (from 01:30 Tue 29 Dec Sydney), a full-length day and the first one QD-EXP-0004 scores.
- **B.** Thu 24 Dec New York (from 01:30 Fri 25 Dec Sydney), a half day, armed on paper from end to end but not scored.

Answer: **B** (the owner, 24 Dec 2026). The half day is there to find what is missing, the weekend is for the fixes,
and Mon 28 Dec is the first full, scored session. The eight gates are unchanged: a gate that is NO or not known means
the half day runs disarmed, which still exercises everything but the orders.

### Q3. What must paper show before real money?

You plan to go live after ten clean armed paper sessions. D-032 item 10 says paper sessions do not count toward P5's
ten clean sessions. Those ten are **live** sessions, after day one. QD-EXP-0004 sets no paper threshold and leaves it
to you, so your ten need writing down as a separate rule.

- **A.** Ten scored paper sessions with the verdict `pass`, **and** the whole go-live checklist and the P5
  preconditions. P5's own ten live sessions stay as they are. **Recommended.**
- **B.** Another number, or another meaning of "clean": say which.

If A or B: must the ten be in a row, or ten in total? Recommended: ten in total, with the count starting again after
a `FAIL` on R1 (a stop resting in time) or R3.

Until answered: no live arming.
Answer: ______

### Q4. How will the live account fit your cap on one contract?

One entry may use at most a quarter of equity, so the live account needs four times that cap. The paper balance is
far larger, so paper can take trades that live would refuse.

- **A.** Fund the live account to at least four times the cap before P5. A larger buffer keeps it true after a loss.
- **B.** Lower the cap to a quarter of the live equity or less, on paper too, and accept fewer trades.
- **C.** Decide after the paper sessions.

No recommendation: it is your money. Paper matches live only under A or B.
Until answered: no live arming. Paper is not held back.
Answer: ______

### Q5. Do you accept QD-DEC-0006 (the clone's scaled loss stops)?

It is still PROPOSED. Accepting it records the difference, but the scorer does not read it: a day on which the
clone's own day stop trips still scores `fail`.

- **A.** Accept it, and leave the scorer as it is. **Recommended** for Monday: no scoring rule changes just before the
  first scored session.
- **B.** Accept it, and have the scorer treat such a day as explained. This needs a change to QD-EXP-0004 and to the
  scorer, released before the sessions it would score.
- **C.** Do not accept it.

Until answered: it stays PROPOSED and such a day scores `fail`.
Answer: ______

### Q6. Who runs repairs on the host (D-034, #180)?

- **A.** You run every repair, and a suggestion comes from a runbook. Count for four weeks how often one was needed,
  then decide again. This is what #180 now proposes. **Recommended.**
- **B.** Some repairs run without asking you. This needs a new design and a change to D-030.

Until answered: D-030 stands and nothing is built.
Answer: ______

### Q7. Is the console safety fix (#82) released before the first armed session?

Without it the console can show an all-clear while the broker holds a position that no engine lists.

- **A.** Yes, release and deploy it first. **Recommended.**
- **B.** No: check positions at the broker directly until it is out.

Until answered: the lead prepares the release and does not deploy it.
Answer: ______

## Part 2. Work for the lead, one item at a time

An item is done only when its evidence is written beside it. Merges to `main`, host commands, keys, dollar figures,
arming and disarming are the owner's. Give him one command at a time.

| # | Item | Needs | Done when |
|---|---|---|---|
| 1 | Establish what the host runs now, and that execution is disarmed | host output from the owner | the version of each app is written here |
| 2 | Score the unscored sessions in order (21, 22, then 23 Dec), after the 16:45 New York reconcile has ended and **before** the deploy moves the clone's journal | item 1 | each day has a result, or the owner accepts its loss in writing |
| 3 | Correct the dates in the runbook and the handover steps for today and for Mon 28 Dec | nothing | merged into `integration` |
| 4 | Finish the paper deploy. Window today: 12:00 to 19:45 Sydney, rollback included | items 1 to 3 | gate 3 is YES, and execution's image digest is written down |
| 5 | Put that digest into `LATCH_BUILDS` and `EVIDENCE_BUILDS` in research, with the test that pins them | item 4 | merged into `integration` on green checks |
| 6 | The second research release: `integration` into `main`, then its deploy | Q1, item 5 | `main` shows both records ACCEPTED, and gate 7 is YES |
| 7 | The console release with #82 | Q7 | deployed, health ok |
| 8 | The other gates: the old connector to the paper account is off (2), figures and ceilings (6), checklist review (8) | the owner | each is YES with evidence |
| 9 | The morning of the first armed session: pager check (4), arming check (5), the stop test at options level 2 (1) | items 4 to 8, Q2 | eight YES, or the session runs disarmed |
| 10 | Write the answers to Q3 to Q6 into the records they belong to | the answers | each has its own pull request |
| 11 | #177, #178, #175, #179, in that order; #181 follows #179. All are on hold | the first armed session is over | reviewed and merged, or closed |

Times for item 9, Sydney, the same on Fri 25 Dec and Tue 29 Dec: pager check 01:05, arming check 01:20, stop test 01:45,
arming by 02:00. The stop test therefore leaves 15 minutes at most before arming.

Any gate NO or not known: stay disarmed.
