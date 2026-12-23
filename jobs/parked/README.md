# Parked jobs files

`qd-install-units` renders and enables only `jobs/*.yaml`. A file here is kept valid by the tests
(`tests/test_render_units.py`) but installs no unit and no timer. Every unpark below ends with `qd-install-units`,
which restarts Docker and every container (market-data streams drop); during P2 run it only before 04:00 or after
20:00 New York.

| File | Why parked | Unpark |
|---|---|---|
| `gap-hunter.yaml` | Owner decision 2026-12-05: the Options Clone is the engine that goes live in this phase; Gap Hunter is built, its image is pinned, and it stays undeployed (no timer, no journal) until the next phase. | `git mv jobs/parked/gap-hunter.yaml jobs/` by pull request when the next phase starts, then the journal init and `qd-install-units` of `owner-p1-checklist.md` 5b. |
| `research.yaml` | Stays parked through the disarmed rehearsal (QD-EXP-0003, from 2026-12-21). Both its timers would page URGENT on every weekday: `drift` loops over both engines and Gap Hunter never has input (exit 3), and `tca` has no events or intents while execution is not armed (exit 3); both fire on 24 and 25 December too. The rehearsal's scoring needs the paper desk's file, which only the owner brings in, so it runs inside the owner's evening command, `sudo qd-rehearsal <paper-desk decision file> [YYYY-MM-DD]` (bin/qd-rehearsal, [runbook](../../docs/runbooks/rehearsal-evening.md)), not on a timer. Research's image must still be deployed for that command (`qd-job` refuses an app with no release). | When trading is armed and tca and drift have inputs every session, and drift reads only engines that run: `git mv jobs/parked/research.yaml jobs/`, re-vendored from research, in that pull request. |

Unparked on 2026-12-19 for the disarmed rehearsal: `execution.yaml` and `options-clone.yaml` (now in `jobs/`). Their
timers page on every firing until their apps have a deployed release, so the owner deploys execution (a release that
carries the 09:05 `pager-check` command) and options-clone before `sudo qd-install-units`.

**Parking `options-clone.yaml` again:** `qd-clone-turnup.timer` is a unit of its own and stays on, so it would page URGENT
on every weekday. Stop it in the same evening (`sudo systemctl disable --now qd-clone-turnup.timer`), and pause the
dead-man check `qd-options-clone-session`. `qd-install-units` turns the timer on again at every run.
