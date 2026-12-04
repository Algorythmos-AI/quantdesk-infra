# P3 result: golden replays against production (state on 2026-12-05)

One page on what P3 proved, what it did not, and what the owner does next. Records: `quantdesk-research`
QD-EXP-0001 (Gap Hunter), QD-EXP-0002 (options clone), QD-DEC-0003 (PROPOSED). Procedure:
`quantdesk-research/docs/replay-extraction.md`.

## Verdicts

| Experiment | Verdict | Why |
|---|---|---|
| QD-EXP-0001 Gap Hunter | **not run** (no Results section written) | no inputs exist yet; under the pre-registered 20-of-20 rule a run today would record `insufficient` (at most 6 comparable full sessions, 2026-11-23 to 12-02) |
| QD-EXP-0002 options clone | **not run** | same; 10 comparable full sessions on 2026-12-05 (from 2026-11-19), 20 on 2026-12-18 |

Nothing was replayed, so no difference exists to explain or register. No experiment record was edited.

## What P3 established

1. **Production's backups do not hold what the replay layout assumes.** The nightly restic set (`var`, `data/live`,
   `logs`) holds the journals, the clone's decision lines, names and plan files; the 09:25 pool and pre-market
   parquet files are in the Friday snapshots only. Never persisted: 1-minute bars (both engines), the stock quote
   stream (both; each gap row keeps the one quote it acted on), the option chain and its quotes (the lab tape
   records the focus names' quotes to a separate bucket, within tier limits), the clone's marks (only the pre-market
   high and low are kept exactly). Read literally, the experiments' selection rule picks zero sessions.
2. **QD-DEC-0003 (PROPOSED) declares the substitutes** before any session is viewed: the owner's SIP re-fetch of
   bars and quotes, the lab tape for option quotes, the engine's marks helper checked against the recorded
   pre-market high and low, production's recorded state blocks as a plan input, the session window bounded by the
   production logic the port matches, levels compared for sent orders only, broker refusals counted as entries.
   The 20-of-20 rule is not changed.
3. **The extraction is built and tested.** `scripts/extract_replay_inputs.py` turns a restored snapshot plus the
   owner's fetched files into the harness layout with sha256s, a reference trace and declared sources; 19 tests
   load its output through the real harness loader. It prints counts and codes only.
4. **Two port bugs were found before any production data was touched**, by running synthetic sessions through
   converter, loader and the real deciders:
   - the clone decided every bar as if free to enter; production's refusals on an open position, a latch, a pause
     or the kill switch would have shown as changed decisions on every such bar
     (`quantdesk-options-clone#2`: reads `plan.state_blocks`, `kill` heads REASON_ORDER);
   - Gap Hunter's selection raised on the plan's Decimal numbers and swallowed the error as `selection_failed`,
     so a replay would have picked no name, silently (`quantdesk-gap-hunter#2`: floats at `Pool.from_plan`).
   The clone also emits stop and target only when it enters, as production's decision lines record them.
   Both are behaviour-identical to production; live paths are unchanged.
5. **A synthetic round trip passes.** Each engine's own test fixture was written in production's file shapes, run
   through the converter, the harness loader and the real decider, and compared with a reference built from that
   same trace: `pass` for both, through the harness command line as the owner will run it.

## What P3 did not prove

- That either engine matches production on any real session. Not one session has been replayed.
- That the substitutes reproduce what production saw: quote visibility timing, the day's volume at decision time,
  and tape coverage can differ from what production had; these are listed as replay limits, not as port bugs.
- A refusal on a gate production does not have (`halt`, `expiry-day`, the clone's shock pause) is a changed
  decision, not an excused one: neither decider emits the QD-DEC-0001 decision-change codes yet (follow-up).
- Anything about production's rules after the port: Gap Hunter's momentum rules (from 2026-12-03) are not ported,
  so Gap Hunter cannot reach 20 comparable sessions under the ported rules. Following them is a registered decision
  for the owner.

## Owner steps, in order

1. Review and merge the three PRs: `quantdesk-research#2` (procedure, converter, QD-DEC-0003),
   `quantdesk-options-clone#2`, `quantdesk-gap-hunter#2`. Accept or amend QD-DEC-0001, QD-EXP-0001/0002 and
   QD-DEC-0003 (all PROPOSED); a replay run before acceptance is not an experiment.
2. Decide: **run now** (counts and codes only, verdict `insufficient` for both) or **wait** until the clone has 20
   comparable sessions (2026-12-18). Gap Hunter needs a decision on its rules first.
3. Create read-only R2 tokens for `wt-backups` and `wt-lab-tape`, restore the named paths, fetch SIP bars and
   quotes in your own shell, copy the tape parts (`replay-extraction.md` §3); revoke the tokens after.
4. Clone only: a marks helper in `quantdesk-options-clone` (`scripts/replay_marks.py`, from daily and pre-market
   bars, using the engine's own `levels.py`) is a follow-up; without `marks/<date>.json` the converter refuses the
   clone's sessions. A `factory()` for the clone decider is a one-line follow-up for the harness CLI.
5. Convert, replay, and write the Results sections of QD-EXP-0001/0002 once each (verdict, counts, codes). Every
   unexplained difference then becomes an engine fix PR or a new registered decision change.

Never done here and never to be done by an agent: writing to the backup bucket, touching the host, placing an order.
