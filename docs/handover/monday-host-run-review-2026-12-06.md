# Monday host run review: the host, Mon 2026-12-07 (P2 session 1)

Read-only review of the repos on `integration` (infra `d9d92cd`, market-data `5b0822b`, api `f65280e`, research `b618cad`).
No host was touched. All times are New York (UTC-5) unless marked.

## Summary

1. Execution, options-clone and research have no release on the host. Their 11 timers still fire, `qd-job` refuses with exit 2, and each refusal pages through `qd-alert@`. That is 8 pages by 16:30 and 12 for the day (5 of them URGENT), every weekday.
2. The 07:00 health digest sends three notices for the one "execution down" page the owner accepted: the api's own notice, the `qd-alert` page for its exit 1, and the healthchecks `/fail`.
3. The market-data schedule, slugs, zones and grace periods match the P2 acceptance rows and `healthchecks.md`. Nothing collides on Monday, because `liveness-ping` is not rendered and `qd-md-live` is a host curl, not a container.
4. Three things run on the host for the first time on Monday, with no record of an earlier run: `qd-anchor` (09:00, URGENT hourly if it fails), `tape-archive` (17:00) and the never-pinged healthchecks checks (a check in state "new" does not alert).
5. Nothing that fails leaves a kill file, latch or journal that would block P5. The 429 check on the production host has no written command: not found.

## Findings (ranked by Monday impact)

### 1. page-storm: undeployed apps' timers page on every firing
- **Evidence:**
  - Timers are enabled for every `jobs/*.yaml` regardless of release: `bin/qd-install-units:26-28,60-62`.
  - The unit has no Condition and has `OnFailure=qd-alert@%n.service`: `bin/qd-render-units:119,123-133`.
  - `qd-job` refuses when the app has no release: `bin/qd-job:16`, and `qd_die` exits 2 (`bin/qd-lib.sh:31`).
  - `qd-alert` sends one page per unit per hour (`bin/qd-alert:15-23`). `qd-execution*` pages are priority 5 URGENT (`bin/qd-alert:26`).
  - The records support "no release": execution is "pinned only, not deployed" (`docs/runbooks/p2-record.md:21`), and neither record has a `qd-deploy execution|options-clone|research`.
- **What happens Monday:** each of the following refuses and pages.
  - 06:45 options-clone radar-select (ALERT)
  - 07:00 execution deliveries-read (URGENT)
  - 08:55 options-clone pipeline-check-pre-open (ALERT)
  - 09:00 options-clone session (ALERT)
  - 09:20 execution arm-window-check (URGENT)
  - 11:55 and 14:55 execution expiry-sweep (2 URGENT; they are 3 h apart, so the hourly dedupe does not merge them)
  - 16:30 options-clone review (ALERT)
  - That is **8 pages by 16:30**. After that: 16:45 eod-reconcile (URGENT), 17:30 research tca and drift (2 ALERT), 18:30 options-clone pipeline-check-after-close (ALERT). **12 for the day, about 60 a week.** Schedules: `jobs/execution.yaml:8,16,24,32`, `jobs/options-clone.yaml:8,15,22,29,36`, `jobs/research.yaml:7,14`.
  - If research does have a release, the missing input exits 3 (`quantdesk-research/src/quantdesk_research/jobs/cli.py:14`), which still pages.
  - Five URGENT false alarms a day train the owner to ignore URGENT. That is a real risk while `qd-md-live` pages count for P2.
- **State left behind:** none that blocks P5 or feeds the console.
  - `qd-job` exits before `docker compose run`, so no container runs and nothing is written under `/srv/quantdesk`.
  - The only traces are the tmpfs stamp `/run/quantdesk/alert/<unit>` and systemd's "failed" unit state. `qd-status` does not show failed units (no "failed" in `bin/qd-status`).
  - The armed marker is written only by execution (`bin/qd-lib.sh:15`).
- **Skip path:** none in the units. The existing mechanism is `jobs/parked/`: "installs no unit and no timer" (`jobs/parked/README.md:3-4`). It holds only `gap-hunter.yaml`, so it is not used for these three apps.
- **Fix:**
  - quantdesk-infra PR: `git mv jobs/{execution,options-clone,research}.yaml jobs/parked/`. Bring them back in P5 and at research's first deploy.
  - Owner host command: `sudo qd-install-units`. It disables the dropped units (`bin/qd-install-units:39-45`). It also **restarts Docker** (`:55`), which cuts market-data's streams, so run it before Mon 04:00 or after 20:00.
  - Stopgap without a PR: `sudo systemctl disable --now 'qd-execution-*.timer' 'qd-options-clone-*.timer' 'qd-research-*.timer'`. The next `qd-install-units` undoes it.

### 2. page-storm: the 07:00 digest is three notices, not the one page the owner accepted
- **Evidence:**
  - The owner accepted "a daily 'execution down' digest page" (`docs/runbooks/p1-record.md:89`).
  - The api sends its own notice at priority 4 (`quantdesk-api/src/quantdesk_api/jobs.py:87-88`).
  - It pings `qd-api-health-digest/fail` (`jobs.py:89-90`; check `monitoring/healthchecks.md:35`).
  - It returns 1 (`jobs.py:91`), so the unit fails and `qd-alert@qd-api-health-digest` pages too.
- **What happens:** three notices around 07:00, landing with finding 1's 06:45 and 07:00 pages: about five pages between 06:45 and 07:00.
- **Fix:**
  - quantdesk-api `src/quantdesk_api/jobs.py`: return 0 once the digest notice has gone out. Keep a non-zero exit for "digest could not be built".
  - Or quantdesk-infra `monitoring/healthchecks.md`: record that the `qd-api-health-digest` check is paused until P5. Pausing it is an owner step in the healthchecks UI.
  - No host command.

### 3. page-storm (risk): `qd-anchor` has its first run at 09:00 Monday, URGENT priority
- **Evidence:**
  - The timer runs `Mon..Fri 09..16:00/15:00` (`systemd/qd-anchor.timer:5`), so its first ever run is a weekday session.
  - The P1 record has no `qd-anchor` run. P1 tested only backup and restore (`docs/runbooks/p1-record.md:51`).
  - It needs `r2_anchor_key_id`, `r2_anchor_secret` and `r2_endpoint`, and a write-once PUT with `If-None-Match: *` (`bin/qd-anchor:15-44`).
  - A failure fails the unit and pings `qd-anchor/fail` (`:15,43-45`). Pages are priority 5 (`bin/qd-alert:26`).
- **What happens:** if the anchor key, endpoint or conditional PUT is wrong, the owner gets up to 8 URGENT `qd-alert` pages from 09:00 to 16:45 (one an hour), plus healthchecks pages, all during the session.
- **Fix:**
  - Owner host command, Sunday: `sudo systemctl start qd-anchor.service; journalctl -u qd-anchor -n 5`. It writes one harmless write-once object.
  - Record the result in `docs/runbooks/p2-record.md` (quantdesk-infra).

### 4. silent-failure: the archive and the healthchecks pings are first exercised on Monday
- **Evidence:**
  - Day 0 ran `entitlement-probe` and `qd-md-live` once, but not `archive`. The pings went to slugs that did not exist (`docs/runbooks/p2-record.md:119-120`).
  - A missing ping key means "no pings (logged once), not a failed job" (`quantdesk-market-data/src/quantdesk_market_data/pings.py:4-5`).
  - The egress path is allowed: `egress-proxy/squid.conf:17,28,43`.
- **What happens:** a healthchecks.io check that has never had a ping stays "new" and does not alert. A key or slug problem therefore pages nobody and shows only in the evening count (acceptance 6, `p2-record.md:63-64`). A failing archive job still pages through `qd-alert`.
- **Fix:**
  - The owner reads the healthchecks page at about 04:10 (live is up), 06:40 (probe) and 17:35 (archive) on Monday.
  - quantdesk-infra `docs/runbooks/p2-record.md` "daily procedure": add these three timed reads for session 1.

### 5. silent-failure: the production 429 count has no written command (Q4: not found)
- **Evidence:**
  - `docs/runbooks/p2-record.md:89-90`: "Then the owner's two read-only numbers from the production host: the 429 count in production's logs for the session".
  - `docs/runbooks/shared-login.md:31-41` and `p2-record.md:57-59` say why the count matters, but no command, log path or grep pattern appears in any infra doc.
- **What happens:** acceptance row 4 (`p2-record.md:57-59`, "Any 429 anywhere stops the phase") depends on whoever reads it choosing a method each day. Results are not reproducible across the five sessions.
- **Fix:**
  - quantdesk-infra `docs/runbooks/p2-record.md` "daily procedure": add the exact read-only command for the production host, and where its job logs live.
  - The owner, or the trading-lab-research session, supplies it. No QuantDesk host command is needed.

### 6. cosmetic: market-data schedule, slugs and zones line up (Q2: no mismatch found)
- **Evidence:**
  - **Live:** `systemd/qd-md-live.timer:5` (`Mon..Fri 04..19:00/5:00 America/New_York`) against the check `*/5 4-19 * * 1-5`, grace 10 (`monitoring/healthchecks.md:37`; `p2-record.md:119`). That gives 192 pings (acceptance 6, `p2-record.md:63`).
  - **Probe:** `jobs/market-data.yaml:11,15` (06:30, 300 s) against `30 6`, grace 15 (`healthchecks.md:38`).
  - **Archive:** `jobs/market-data.yaml:19,23` (17:00, 1800 s) against `0 17`, grace 35 (`healthchecks.md:39`).
  - **Zone:** job timers get America/New_York appended (`bin/qd-render-units:49,149`), and the checks are America/New_York, so DST does not matter.
  - **Slugs:** identical in `pings.py:18-20`, `bin/qd-md-live:16,20` and `healthchecks.md:37-39`.
  - **First ping at 04:00:** not at risk. The entitlement gate does not expire daily (`entitlement.py:61-69`), and the streams stayed up outside the window on day 0 (`p2-record.md:120`).
- **For later:** market-data's `__main__.py:124-130` counts a 503 as liveness success, while `:136` says a 503 is a failure. Settle which one the `liveness-ping` job uses before defect 2's follow-up renders it.
- **Fix:** none for Monday. For the follow-up: quantdesk-market-data `src/quantdesk_market_data/__main__.py`.

### 7. cosmetic: defect 2 is still true at HEAD, but nothing collides on Monday (Q3)
- **Evidence:**
  - The job service is still pinned to one address: `compose/qd-market-data.yaml:103` (`<market-data job address>`). The allowlist is by source address (`egress-proxy/squid.conf:17`).
  - `liveness-ping` is not rendered (`jobs/market-data.yaml:2-5`).
  - `qd-md-live` curls `<market-data address>` from the host and starts no container (`bin/qd-md-live:12-14`).
  - The probe (06:30, up to 06:35) and the archive (17:00, up to 17:30) do not overlap.
- **What happens:** no Monday collision, no missed ping. The residual risk is a manual `qd-job market-data …` started inside 06:30–06:35 or 17:00–17:30. That would make the timer job fail to attach, page through `qd-alert`, and skip its ping, so the healthchecks check pages after the 15 or 35 minute grace. The procedure runs `p2-report` after 20:00 (`p2-record.md:76-79`), so this is fine.
- **Fix:** none for Monday. Defect 2's follow-up (a) is owned by quantdesk-market-data (`p2-record.md:146-150` (defect 2, from line 138)).

### 8. cosmetic: deploy-notify at 17:15 can page, or point at a P5-gated deploy
- **Evidence:**
  - It exits 1, and pages, when `/etc/quantdesk/ghcr-user` is missing (`bin/qd-deploy-notify:13-14`). Only the checklist asks for that file (`docs/runbooks/owner-p1-checklist.md:156`), and the P1 record does not show it was written.
  - An app with no release has an empty current ref, so it counts as "waiting" (`bin/qd-deploy-notify:27-29`). The silent page would then say `sudo qd-deploy execution …`.
  - Today this does not happen: "Nothing is released to `main` yet" (`p2-record.md:24`), so the `:main` lookup fails and the app is skipped (`:26`).
- **Fix:**
  - quantdesk-infra `bin/qd-deploy-notify`: add `[[ -n "$cur" ]] || continue` after line 27.
  - Owner host check: `sudo test -s /etc/quantdesk/ghcr-user && echo ok`.

### 9. cosmetic: the `qd-status` expiry-sweep time does not match the job file
- **Evidence:** `jobs/execution.yaml:16` gives `Mon..Fri 11:55,14:55` NY, which is 16:55 and 19:55 UTC. The `qd-status` list given to me shows 16:14 UTC. Every other listed time matches its yaml, and the app repos' `jobs.yaml` calendars equal the vendored copies, apart from market-data's unrendered `liveness-ping`. I could not explain the difference.
- **Fix:** owner host check `systemctl list-timers qd-execution-expiry-sweep.timer`. It is moot once finding 1 parks the timer.

### 10. cosmetic: other host activity through Monday 16:30 is expected to be quiet
- **qd-backup:** daily at 19:30 NY (`systemd/qd-backup.timer:6`), not only Sunday. It was verified in P1 A2 (`p1-record.md:51`). Expect success and the `qd-backup` ping (`healthchecks.md:40`), no page.
- **qd-restore-test:** Saturday 12:00 (`systemd/qd-restore-test.timer:6`), already past for this week.
- **jwks-refresh:** hourly (`jobs/api.yaml:23`). Since defect 1 the start-limit is fixed (`bin/qd-render-units:120`), so no page is expected.
- **audit-anchor:** Monday 16:50 (`jobs/api.yaml:7`). The api is deployed and its journals exist (`p1-record.md:48`). Expected exit 0 and a `qd-api-audit-anchor` ping (`healthchecks.md:34`).
- **qd-clock-check and qd-secrets:** boot and interval timers (`systemd/qd-clock-check.timer`, `systemd/qd-secrets.timer`). They page only on real faults.
- **Research tca and drift:** see finding 1.
- **Digest:** see finding 2.
- **Fix:** none.
