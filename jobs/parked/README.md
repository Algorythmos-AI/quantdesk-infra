# Parked jobs files

`qd-install-units` renders and enables only `jobs/*.yaml`. A file here is kept valid by the tests
(`tests/test_render_units.py`) but installs no unit and no timer.

| File | Why parked | Unpark |
|---|---|---|
| `gap-hunter.yaml` | Owner decision 2026-12-05: the Options Clone is the engine that goes live in this phase; Gap Hunter is built, its image is pinned, and it stays undeployed (no timer, no journal) until the next phase. | `git mv jobs/parked/gap-hunter.yaml jobs/` by pull request when the next phase starts, then the journal init and `qd-install-units` of `owner-p1-checklist.md` 5b. |
