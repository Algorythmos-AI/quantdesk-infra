# Parked jobs files

`qd-install-units` renders and enables only `jobs/*.yaml`. A file here is kept valid by the tests
(`tests/test_render_units.py`) but installs no unit and no timer. Every unpark below ends with `qd-install-units`,
which restarts Docker and every container (market-data streams drop); during P2 run it only before 04:00 or after
20:00 New York.

| File | Why parked | Unpark |
|---|---|---|
| `gap-hunter.yaml` | Owner decision 2026-12-05: the Options Clone is the engine that goes live in this phase; Gap Hunter is built, its image is pinned, and it stays undeployed (no timer, no journal) until the next phase. | `git mv jobs/parked/gap-hunter.yaml jobs/` by pull request when the next phase starts, then the journal init and `qd-install-units` of `owner-p1-checklist.md` 5b. |
| `execution.yaml` | Parked 2026-12-06, when execution had no release on the host: a timer whose app has no deployed release fails at `qd-job` (exit 2) and pages through `qd-alert@` on every firing, five execution timers (the 09:05 `pager-check` with the other four), URGENT priority (`docs/handover/monday-host-run-review` finding 1). Execution has since been deployed: the 2026-12-18 host read shows it running and healthy, not armed ([state-2026-12-18.md](../../docs/handover/state-2026-12-18.md), "Host"). Its timers stay parked until they are unparked by pull request, so none of its scheduled jobs runs on the host. | In the P5 deploy pull request: `git mv jobs/parked/execution.yaml jobs/`, then the owner's `sudo qd-install-units` after `qd-deploy execution`. |
| `options-clone.yaml` | Parked with execution for the same reason (five timers, each would have paged daily). It has a release on the host too (the 2026-12-18 read shows a jobs-only image), but its timers stay parked, so none of its jobs runs on a schedule. | Same pull request as execution, after its deploy. |
| `research.yaml` | Same: not deployed (tca and drift have no data before live sessions). Two timers at 17:30 would page daily. | `git mv jobs/parked/research.yaml jobs/` in research's first deploy pull request. |

