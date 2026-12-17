# P2 record: market data on the host, five sessions (owner evidence)

Phase P2 of the plan (revision 4, table of phases; revision 5 adds "the OPRA stream and chain routes proven for 5
sessions"): quantdesk-market-data runs on the host for **five clean sessions** with the calendar **degraded**
(execution, which relays the broker's calendar, is not deployed until the live key exists in P5). This repository is
public, so the record holds **dates, statuses, commits, digests, counts, percentages and reason codes only**: never a
symbol, a price, a headline, an address, an account number or a host name. The owner keeps the raw pastes.

Started 2026-12-05 (Sydney). Follows [p1-record.md](p1-record.md) ("What P2 needs"). Status: **closed** on the five
sessions as written, confirmed by the owner on 2026-12-16 ("Closing" below).

## Inputs fixed for P2

| Repository | Commit | Image digest (CI "image" job, pushed manifest) | CI run |
|---|---|---|---|
| quantdesk-market-data | `ec1c2d24c1257ed0ac844ff9026b02cea90619eb` (PR #3: calendar degraded, pings, `p2-report`) | `sha256:22a9718fc37fb90644860ceaae072ff2354f495d696d587e2885e81aadaac78b` | [47465207285](https://github.com/Algorythmos-AI/quantdesk-market-data/actions/runs/47465207285) |
| quantdesk-infra | `751f9ee3e39f9217531b258d35d7a5c2958c692f` (PR #29: `jobs/market-data.yaml` at `ec1c2d2` without `liveness-ping`; the host unit `qd-md-live`; renderer: no start-rate limit on job units) | n/a | [#29](https://github.com/Algorythmos-AI/quantdesk-infra/pull/29) |
| quantdesk-console | `459d204` (PR #2: options-first nav, Readiness, Risk and Calendar pages, `kill_clear` and `close_delivery` controls; deployed in the same window so the owner sees it before session 1) | `sha256:e2478231545ecaf6cb7ff890333e88899ff28f4f5cf60018a912a77f26f71d61` | [47467619747](https://github.com/Algorythmos-AI/quantdesk-console/actions/runs/47467619747) |
| quantdesk-infra | `3222fa11939c3494937831ed9253bed8685829b9` (PR #31: compose passes the api `QD_API_READINESS` and `QD_API_CALENDAR_URL`; `docs/runbooks/desk-feed.md`) | n/a | [#31](https://github.com/Algorythmos-AI/quantdesk-infra/pull/31) |
| quantdesk-api | `f65280e` (PR #3: desk reads `/readiness`, `/calendar`, `/deliveries`, `/decisions`; core 0.2.0 snapshot fields) | `sha256:e4425a255479b7944d22f1243982d9ab4994d1218d68b337b92a25c7daea5c25` | [47470137340](https://github.com/Algorythmos-AI/quantdesk-api/actions/runs/47470137340) |
| quantdesk-console | `7ff4c57` (PR #3: reads the desk feed: marks and R now, entries-off codes, gross, deliveries, calendar, decisions; replaces `459d204` on the host) | `sha256:1731cd7f1d528d8d6e8f048823dc9133770c8a31414c61ca86efaed027301e67` | [47470252216](https://github.com/Algorythmos-AI/quantdesk-console/actions/runs/47470252216) |
| quantdesk-console | `8938a43` (PR #4: `readiness.json` ticks options Level 2 done; replaces `7ff4c57` on the host, step 3c) | `sha256:12b0d008350d4bcdac726bca7023f08ecac665a7eb09996f0b89219df09de78e` | [47481674818](https://github.com/Algorythmos-AI/quantdesk-console/actions/runs/47481674818) |
| quantdesk-infra | `235153f` (PR #36: the jobs of the three apps with no release parked; deploy-notify skips an app with no release; the host's checkout since step 3d) | n/a | [#36](https://github.com/Algorythmos-AI/quantdesk-infra/pull/36) |
| quantdesk-api | `a9a0e7a` (PR #4: the 07:00 health digest sends one notice; replaces `f65280e` on the host, step 3d) | `sha256:7b8093f7567651c975f04d3566b8655afcfd0367c479e57f322649ffaf18a0a9` | [47581856644](https://github.com/Algorythmos-AI/quantdesk-api/actions/runs/47581856644) |
| quantdesk-execution | `d302998` (release PR #12, the merge commit on `main`: the first release, `integration` through #11; replaces the earlier pin `5721028`) | `sha256:24239e1ef2c453999d0c61080ac074181a1b6b405d03de02a1b96d2f7f4bf0e0` (the `:main` image, read from the image job's log of the run): **pinned only, not deployed** until P5 (the live key) | [47649825941](https://github.com/Algorythmos-AI/quantdesk-execution/actions/runs/47649825941) |
| quantdesk-api | `97e2175` (release PR #7, the merge commit on `main`; same tree as `a9a0e7a`) | `sha256:c7081fcf7ba7b4be0ea1831622aca04c3213506b0e7474fe15dd8ea0fe1d0145` (the `:main` image, step 3e) | [47649871337](https://github.com/Algorythmos-AI/quantdesk-api/actions/runs/47649871337) |
| quantdesk-console | `cb8a790` (release PR #8, the merge commit on `main`; same tree as `8938a43`) | `sha256:b79fef3e7100413c5b9fab64d361bcd3bbea58f51ce265f444ca3326fda47b02` (the `:main` image, step 3e) | [47649881135](https://github.com/Algorythmos-AI/quantdesk-console/actions/runs/47649881135) |
| quantdesk-market-data | `22ada03` (release PR #7, the merge commit on `main`; same tree as `ec1c2d2`) | `sha256:a109c15b1f8cff8777e9380c1f722db54ad13f33463ccacb0cfae286f661332e` (the `:main` image, step 3e) | [47649834067](https://github.com/Algorythmos-AI/quantdesk-market-data/actions/runs/47649834067) |
| quantdesk-infra | `4fe54dd` (release PR #41, the merge commit on `main`; same tree as `235153f`; the host's checkout since step 3e) | n/a | [47649892160](https://github.com/Algorythmos-AI/quantdesk-infra/actions/runs/47649892160) |
| quantdesk-market-data | `4b6c33d9` (release PR #11, the merge commit on `main`; carries #8, #9 and #10: core pin `91eab81`, contracts bundle `8d836a10…`, defect 3's fix; streams, tape, budget and ledger code unchanged) | `sha256:00d018b795005ce2c6d38b964bb66e790c344a9156b2f547f2b612bfa8bac2ce` (the `:main` image, step 3f) | [47929324541](https://github.com/Algorythmos-AI/quantdesk-market-data/actions/runs/47929324541) |
| quantdesk-market-data | `aea8cf0` (release PR #13, squash-merged onto `main` with one parent, so not the merge commit the README asks for; the same tree as integration `9f33613`; carries #12, defect 4's fix: tape writes on a dedicated thread, the heartbeat tick on the minute boundary, a loop-lag monitor; tape bytes, wire format and the health body unchanged) | `sha256:a9327dfbea02d64011d1ac9ebb4ede0fcec4944bbb75873e9b65b4a90e76bc31` (the `:main` image, step 3g) | [47992163203](https://github.com/Algorythmos-AI/quantdesk-market-data/actions/runs/47992163203) |
| quantdesk-console | `13f21440` (release PR #12, the merge commit on `main`; carries #9, #10 and #11: the Readiness page reads P2 in progress) | `sha256:f8d79373b51f1d5c119ff771a448b25e3cbef686a29d4b915203d27bd767e11b` (the `:main` image, step 3f) | [47927211753](https://github.com/Algorythmos-AI/quantdesk-console/actions/runs/47927211753) |
| quantdesk-infra | `81c88cd8` (release PR #51, squash-merged onto `main` with one parent, the same tree as integration `1dc3b43b`; carries #42–#50, host-side only #48: the `job` service of the three compose files no longer inherits the image HEALTHCHECK, defect 6; the host's checkout since step 3h) | n/a | [47997811277](https://github.com/Algorythmos-AI/quantdesk-infra/actions/runs/47997811277) |
| quantdesk-infra | `d6707cfe` (release PR #69, the merge commit on `main`; the same tree as integration `8cdc53e9`; contents: [#69](https://github.com/Algorythmos-AI/quantdesk-infra/pull/69); the host's checkout since step 3i) | n/a | [48243743753](https://github.com/Algorythmos-AI/quantdesk-infra/actions/runs/48243743753) |
| quantdesk-console | `ffc25bd0` (release PR #21, the merge commit on `main`; the same tree as integration `b446155c`; contents: [#21](https://github.com/Algorythmos-AI/quantdesk-console/pull/21)) | `sha256:2c7c271d5c77254b8f5ae0c84aa417ddaa57f58c330bc5ee1633e37bb69e2a77` (the `:main` image, step 3i) | [48243705509](https://github.com/Algorythmos-AI/quantdesk-console/actions/runs/48243705509) |
| quantdesk-api | `26df5e7f` (release PR #20, the merge commit on `main`; the same tree as integration `68ed043e`; contents: [#20](https://github.com/Algorythmos-AI/quantdesk-api/pull/20); migration 0003) | `sha256:5410bb87d180e30e4490d38d09ed3997e605969fd92cd16a50b818dc41808d44` (the `:main` image, step 3i) | [48243718868](https://github.com/Algorythmos-AI/quantdesk-api/actions/runs/48243718868) |
| quantdesk-market-data | `bc0d4453` (release PR #22, the merge commit on `main`; the same tree as integration `a9babe87`; contents: [#22](https://github.com/Algorythmos-AI/quantdesk-market-data/pull/22)) | `sha256:bf24d6619163a2235796ce29862c2d044f5e93478cf2a65e9317a977ad0e6948` (the `:main` image, step 3i) | [48243730382](https://github.com/Algorythmos-AI/quantdesk-market-data/actions/runs/48243730382) |
| quantdesk-market-data | `30b3337c` (release PR #25, the merge commit on `main`; carries #23: the archive retries each object, resumes by HEAD and logs the cause; step 3i-2) | `sha256:08bc4a3a65a7caa24acb7e796f686dfaf28c95431b603d214cf34883448caef9` | [48405769222](https://github.com/Algorythmos-AI/quantdesk-market-data/actions/runs/48405769222) |
| quantdesk-market-data | `7fda282f` (release PR #28, the merge commit on `main`; carries #26: `p2-report`'s loop lag from per-tick figures; session 4 ran on it, step 3i-2) | `sha256:f4d2404eaeededd8529a89cdeb0d85c8862fc5183a1079c1d17c6c162882da7b` | [48476636384](https://github.com/Algorythmos-AI/quantdesk-market-data/actions/runs/48476636384) |
| quantdesk-market-data | `a900cd4a` (release PR #31, the merge commit on `main`; carries #29 and #30: tape parts encoded and compressed in separate processes; step 3i-2) | `sha256:7749c0ad882ad1593736a711c3efeb40d7bf3579530df556912b50e35734c91c` | [48684157915](https://github.com/Algorythmos-AI/quantdesk-market-data/actions/runs/48684157915) |
| quantdesk-market-data | `883d92d1` (release PR #33, the merge commit on `main`; carries #32: the archive uploads through a bounded pool with one shared retry budget; session 5 ran on it, step 3i-2) | `sha256:7992445002877f133078df8a5531b9c6e4545638427f8ea37b1ae94c2299b566` | [48708940090](https://github.com/Algorythmos-AI/quantdesk-market-data/actions/runs/48708940090) |

The four rows above were added on 2026-12-16, at the close. The deploys were made between sessions 3 and 5 and were not
recorded at the time. Step 3i-2 records them from the host's deploy records (`/srv/quantdesk/deploy/`). Each digest
matches the image that the release's own `main` push built.

P2 began on the `integration` digests, as P1 did; the host moved from market-data `5e82bc6` (digest `sha256:f848ee67…`,
row 5e of the P1 record) to `ec1c2d2`. On 2026-12-06, before session 1, the first release of every quantdesk repository
went to `main` (merge commits, the same trees as the integration commits above) and the host took it (step 3e): session
1 ran on that release, only the image tag and the checkout commit had moved. Between sessions 1 and 2 (step 3f,
2026-12-08 03:01 UTC) market-data moved to `4b6c33d9` (defect 3's fix: the core pin and the contracts bundle; the
streams, tape, budget and ledger code are the same) and the console to `13f21440`. Still before session 2 (step 3g, 2026-12-08 05:21 UTC) market-data moved to
`aea8cf0` (defect 4's fix: the tape writer thread, the heartbeat tick and the loop-lag monitor; the recorded bytes and
the health body are the same); session 2 ran on those. Before session 3 (step 3i, 2026-12-09) the release of
2026-12-09 went to the host: market-data `bc0d4453` (the event-loop CPU fixes), api `26df5e7f`, console `ffc25bd0`
and infra `d6707cfe`. The market-data image per session:

| Session | market-data image |
|---|---|
| 1 (2026-12-07) | `a109c15b` (release `22ada03`), then `00d018b7` (release `4b6c33d9`, step 3f, between sessions 1 and 2) |
| 2 (2026-12-08) | `aea8cf0` (digest `a9327dfb…`, step 3g) |
| 3 (2026-12-09) | release `bc0d4453` (digest `bf24d661…`, step 3i) |
| 4 (2026-12-10) | release `7fda282f` (digest `f4d2404e…`, deployed 2026-12-10 05:52 UTC, step 3i-2) |
| 5 (2026-12-11) | release `883d92d1` (digest `79924450…`, deployed 2026-12-11 03:54 UTC, step 3i-2); the tape encoders in separate processes (#29, #30) arrived on 2026-12-11 01:01 UTC |

Until the close, this table said sessions 3–5 all ran `bc0d4453`, and that was wrong. Sessions 4 and 5 each ran on a
later release, deployed outside the window the night before (step 3i-2).

## What "degraded" means here (the premise, corrected)

With no validated calendar market-data **runs**: the 06:30 entitlement probe, both streams (SIP, OPRA), the tape, the
17:00 archive, the 60 s heartbeat to the api and the three dead-man pings. The streams carry the configured P2
symbols (ten stocks on SIP; near-the-money contracts of each root on OPRA, read from the OPRA chain on the data host,
refreshed hourly). The recording window is fixed at 04:00–20:00 New York on every date, and each tape session written
meanwhile carries `"calendar": "degraded"` in its manifest. `/health` is HTTP 200 `degraded` (`calendar` `down`,
`recording_window` `degraded`, everything else `ok`); the console shows the same through the heartbeat.

What it does **not** do: every engine-facing data route (`/quote`, `/option/quote`, `/option/chain`, `/snapshots`,
`/bars`, `/halt`, `/news`, `/corporate_actions`, `/calendar`, `/option/contracts`, `/assets`) and `POST /arrival`
answer `503 CALENDAR_UNAVAILABLE`, fail-closed, after the entitlement check. Before `ec1c2d2` a missing calendar did
not gate these routes (P1 record, "Premise correction"). So P2 proves the **streams, entitlement, tape, budget and
pings**, not the routes: proving `/option/chain` and `/option/quote` answers (revision 5's wording) needs a calendar
and is carried to P5, item 1 of "What P5 needs" below.

## Acceptance (what the five rows must show)

From the plan (revision 4, P2; `docs/runbooks/shared-login.md`) and the P1 record's list:

1. **Entitlement verified** every session: the 06:30 probe job answers SIP 200 and OPRA 200, exits 0, pings
   `qd-market-data-probe`; the service's own re-checks (`entitlement service … not_200=0`).
2. **Stream uptime** per feed, from the heartbeat ticks inside the 04:00–20:00 window (960 minutes): both at or above
   99 % of the window, and every outage explained (reconnects are logged; a 406 "connection limit" is a shared-login
   collision and stops the phase).
3. **Completeness at least production's tape, compared read-only.** The paper production records option quotes with
   a REST recorder on its own host (trading-lab-research). The comparison is **counts only**: for the session, the
   number of OPRA quote rows QuantDesk's tape holds for the roots both systems cover, against the number of option
   quote rows production's recorder wrote for the same roots and session. QuantDesk's count must be at or above
   production's. The owner reads production's count on the production host (read-only) and pastes the number; the
   agent never touches that host. The roots compared are named in the owner's notes, never here.
4. **Zero 429s.** `rest_429 count=0` in QuantDesk's ledger, `/budget` `halvings=0` and `rate_per_min=1000` (the
   budget stays at 1,000 calls a minute for the whole phase), and **zero 429s in production's logs** for the session
   (the owner's read-only check on the production host). **Any 429 anywhere stops the phase**: the row is marked, the
   parent session is told, and nothing is changed until the owner decides.
5. **The tape archived**: the 17:00 archive job exits 0, pings `qd-market-data-archive`, and the session's parts are
   in `qd-md-tape`, verified (`sealed=yes` in the next day's report).
6. **The pings arrive**: 192 `qd-market-data-live` pings a session (`qd-md-live`, every 5 minutes, 04:00–19:55), one
   `qd-market-data-probe`, one `qd-market-data-archive`; no check paged.
7. **The heartbeat reaches the api**: `heartbeat delivered` equals the ticks, `failed=0`; the console shows
   market-data `degraded`, never `NEVER_REPORTED`.

A session is **clean** when every item holds. The five sessions need not be consecutive, but each must be a full
weekday session (no early close), and a row that fails is kept, explained, and not counted.

Disk: after the first session the tape's bytes per session are projected over the five sessions and the tape prune's
retention (market-data's `QD_MD_TAPE_RETENTION_DAYS`, 7 days when unset, as the host runs it) against the 60 GB disk;
a projected shortfall is a stop-and-report, like a 429.

**Disk after session 2 (read 2026-12-09 01:15 UTC; a stop-and-report):** the root filesystem is 58G with 15G used and
43G free; the tape folder holds 8.7G for the two sessions. Session 2 alone wrote 5,311,056,094 bytes (SIP 490 MB, OPRA
4.82 GB; session 1 wrote 3.5 GB). At session 2's size, the space left for the tape (free plus the tape, less the 2 GiB
guard) holds about ten sessions, so with nothing removed the guard trips around the tenth session (2026-12-18), before
the prune frees anything. P2's own five sessions fit. The fix is the tape prune job in quantdesk-market-data (it
removes only sessions whose upload is verified), which must be deployed before the canary.

**Projection with the prune at its 7-day default (2026-12-09, from the numbers above; GiB throughout).** Space for the
tape: 43 free + 8.7 tape - 2 guard = 49.7 GiB; session 2 = 5,311,056,094 bytes = 4.95 GiB. The 22:30 run (weekdays only)
deletes a session whose 17:00 close is more than 7 days old, and any 7 calendar days hold at most 5 weekday sessions,
so after a run at most 5 sealed sessions are kept. The peak is just before the next run, the same on every weekday evening
(a Monday's follows the Friday run): those 5, the one sealed at 17:00 that day and the one recording (counted whole, so an upper bound):
7 x 4.95 = 34.6 GiB. Free space at the peak is 43 + 8.7 - 34.6 = 17.1 GiB.

- **The 2 GiB guard** (the tape stops): 49.7 - 34.6 = 15.1 GiB of headroom, about 3 sessions. A session is deleted only
  under a verified upload receipt, so each weekday the archive fails adds one: after 3 sessions of upload lag
  17.1 - 3 x 4.95 = 2.25 GiB is still free, so the guard trips during the fourth. With no lag it trips once a session
  reaches (51.7 - 2) / 7 = 7.1 GiB.
- **`qd-disk`** (WARN): its floor is 15 GiB, not GB (`bin/qd-disk-check`: `free_kb < QD_DISK_MIN_GB * 1048576`). The
  margin at the peak is 17.1 - 15 = 2.1 GiB, so it pages after one session of upload lag, and **with no lag and no fault
  once a session passes (51.7 - 15) / 7 = 5.24 GiB, about 6 % above session 2.** A `qd-disk` page on a weekday evening
  after a large session may be only this. Nothing here changes it; the owner's choices:
  - a lower `QD_MD_TAPE_RETENTION_DAYS` on market-data's `job` service. 5 does not lower the Monday peak (the Friday
    run still keeps Monday to Friday); 4 does, to 6 sessions (29.7 GiB, free 22.0 GiB, `qd-disk` quiet up to
    6.1 GiB a session); 3 to 5 sessions;
  - or a lower `QD_DISK_MIN_GB` (bin/qd-lib.sh): at 10, `qd-disk` stays quiet with no lag up to (51.7 - 10) / 7 =
    5.96 GiB a session, still above the 2 GiB guard.

## The daily procedure

After 20:00 New York (the window has closed), on the host over IAP SSH, numbers and codes only:

Once `qd-market-data-tape-prune.timer` is installed (README, "The tape prune job"), start `p2-report` by 21:30 and see it end
(`docker ps`) before 22:30: every market-data job shares one fixed address, so it and the 22:30
prune cannot run at once.

```bash
# p2-report takes 40 minutes or more (defect 5): start it in the background, read the file when the container is gone
sudo setsid nohup qd-job market-data p2-report job p2-report --day <YYYY-MM-DD> > /tmp/p2-report-<YYYY-MM-DD>.txt 2>&1 < /dev/null &
#  = docker compose -p qd-market-data run --rm job p2-report --day <YYYY-MM-DD>, on the current release
sudo docker ps --filter name=p2-report; sudo cat /tmp/p2-report-<YYYY-MM-DD>.txt
curl -s http://172.30.0.21:8081/budget; echo      # market-data's fixed address on qd-internal (bin/qd-md-live)
curl -s http://172.30.0.21:8081/entitlement; echo
sudo qd-status
```

`p2-report` reads the day's ledger (`/data/p2/<day>.jsonl`: heartbeats with stream states, REST 429s, entitlement
probes), the probe job's `entitlement/<day>.json`, and the tape folders `tape/<day>` (17:00 the evening before to
17:00) and `tape/<day+1>` (17:00 to 20:00). The healthchecks.io check pages are read in the owner's browser for the
ping counts. Then the owner's two read-only numbers from the production host: the 429 count in production's logs for
the session, and production's option-quote row count for the compared roots.

**Session 1 only, timed reads of the healthchecks page** (a check that has never been pinged does not alert, so a
broken ping key or path pages nobody on its first day): about 04:10 New York `qd-market-data-live` shows a ping;
about 06:40 `qd-market-data-probe`; `qd-market-data-archive` when the archive ends (about 17:35 under the 1800 s unit; up to 19:00 once
`qd-install-units` has rendered the 7200 s one). A check still "new" at those times is a
finding for the evening row, not a wait.

**The production 429 count** (row B, "429s in production's logs"). Since release `5ec38f08` (lab PR #827, on the
host from 09:32 UTC on 2026-12-07, before session 1's jobs started) production's data client (`src/wt/data/alpaca.py`,
the `get` loop) writes one stderr line per 429 it waits on, `alpaca: 429 on <route>; waiting <N>s (attempt k/n)`,
into the log of the job or runner that made the call. [`p2_429.sh`](p2_429.sh) (written 2026-12-07 by the
trading-lab-research session; dry-run on the production host for the 2026-12-04 session, 26 job logs, 0 of
everything; amended 2026-12-08 to read the two runner journals as well, since Gap Hunter's runner uses the same client)
counts those lines. It is read-only and prints counts, file names, job names, times and exit codes, never a log line.
Copy it to the production host (`scp`, or paste it into a file under `/tmp`) and run it there after the close, as the
owner, with the New York session day:

```bash
sudo -u wt bash /tmp/p2_429.sh 2026-12-07
```

It reads the day's two Sydney-dated log files (`logs/<name>_<YYYYMMDD>.log`; a New York day spans two of them) and
prints: the count of `alpaca: 429 on` lines across every log of the day, the runner journals `paper_o_*` and
`paper_s_*` included, and for a non-zero count the count per file (row B takes this number); the count of any other
bare `429` token a job printed itself (bare integers only, so a price such as `429.50` is not one; the runner
journals are left out of this second count, since their numbers are record ids, not statuses), with number-masked
context lines for the owner's judgement at the terminal, never pasted into this record; the count of the options
fetch's "rate-limit answer" errors; the count of job ends with exit 12 (`select_fetch.EXIT_RATE_LIMIT`, a 429 it could
not honour); and each `options-select` end line with its exit code. The first count is exact for the data client from
session 1 on. An honoured 429 in the options fetch, which has its own request path, is waited out and leaves no line,
so its 0 means "none observed", not "none".

**Before session 1 (owner, outside the window): done** in the step 3d host run, 2026-12-05 23:24–23:26 UTC (18:24
New York). `sudo systemctl start qd-anchor.service && journalctl -u qd-anchor -n 5 --no-pager`. The anchor's first
ever run would otherwise be 09:00 Monday, URGENT hourly if the R2 anchor key, endpoint or the write-once PUT is
wrong. One harmless write-once object.

## Session rows

**Owner decision, 2026-12-09:** sessions 1 (2026-12-07) and 2 (2026-12-08) count toward the five, so session 5 is
Fri 2026-12-11. This is about the count only: each row's own status below stands as written (rows 1 and 2 stay "not
clean as written").

### A. QuantDesk's numbers (from `p2-report`, `/budget`, healthchecks.io)

| # | Session (NY) | Entitlement job SIP / OPRA | Service probes (n, not 200) | Stream uptime SIP / OPRA (% of 960 min; ticks in window) | Tape SIP parts / bytes / rows | Tape OPRA parts / bytes / rows | Calendar stamp, sealed | 429s / halvings / rate | Heartbeat delivered / failed | Pings live / probe / archive | Status |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 2026-12-07 | 200 / 200 (job exit 0, probe pinged 06:30) | 132, 0 (last 200 / 200) | 95.7 / 95.1 of 960; 919 ticks in the window, SIP up on 919, OPRA up on 913 (41 minutes have no tick: defect 4, so these are lower bounds) | 34,818 / 614,002,482 / 41,619,857 | 33,965 / 2,927,045,646 / 165,667,427 | `degraded`, sealed=yes, 207,287,284 rows; the 17:00–20:00 part is in `2026-12-08` (759 SIP parts, 1,336,627 rows), unsealed until that day's archive | 0 / 0 / 1000 (`rest_429 count=0` in the ledger; `/budget` read after the step 3f restart) | 1101 / 182 (`network_ConnectTimeout`; defect 4) | 192 (3 of them `/fail`: 09:40, 11:00, 15:00 New York; the check went down three times) / 1 / 1 | **not clean as written**: items 2, 6 and 7 not met (defect 4); item 3's count criterion met (Table B; owner confirms); item 5 met (the 2026-12-08 report: that folder, which holds this session's 17:00–20:00 part, is `sealed=yes`); whether the row counts is the owner's decision |
| 2 | 2026-12-08 | 200 / 200 (job `code=None` both; the 06:30 probe ping not read here) | 123, 0 (last 200 / 200) | 100.0 / 99.9 of 960; 960 ticks in the window, SIP up on 960, OPRA up on 959 | 52,944 / 490,336,247 / 32,563,724 | 51,827 / 4,820,719,847 / 271,722,688 | `degraded` (1,222 degraded ticks, 0 ok), sealed=yes, 304,286,412 rows; the 17:00–20:00 part is in `2026-12-09` (387 SIP parts, 434,692 rows), unsealed until that day's archive | 0 / not read / not read (`rest_429 count=0` in the ledger; `/budget` not read) | 1199 / 23 (`network_ConnectTimeout`, `timeout_SendDeadline`; defect 4, not fixed) | not read yet | **not clean as written**: item 7 not met (23 failed sends) and defect 4 not fixed (`loop_lag` in the defects below); items 1 and 2 met; item 4 met on both sides (Table B); item 5 not met: the 2026-12-08 tape archive run failed (1 session not archived; it stays on disk with no upload receipt, so nothing can be pruned; the fix is in quantdesk-market-data #23); items 3 and 6 not yet read; whether the row counts is the owner's decision |
| 3 | 2026-12-09 | 200 / 200 (job `code=None` both; the probe job ran once and exited 0) | 145, 0 (last 200 / 200) | 100.0 / 100.0 of 960; 960 ticks in the window, both feeds up on every tick | 59,852 / 548,518,883 / 36,979,982 | 137,568 / 10,759,631,441 / 612,429,481 | `degraded` (1,439 degraded ticks, 0 ok), sealed=yes, 649,409,463 rows, all inside the folder's 04:00–20:00 window; **88,171,931 rows dropped to the backlog**, `complete=no` (defect 9) | 0 / not read / not read (`rest_429 count=0` in the ledger; `/budget` not read for the session) | 1436 / 3 (`network_ConnectTimeout` at 16:45 UTC inside the window; two `network_ConnectError` at 01:36 and 01:54 UTC on 12-10, after the window, around the 01:42 UTC deploy of step 3i-2) | not read on healthchecks.io. On the host: `qd-md-live` ran 192 times, each exited 0 (a 200 ping); the probe job exited 0; **the 17:00 archive exited 1** (`sessions=2 failed=2`) and paged | **not clean as written**. Item 1 met. Item 2 met. Item 3 not read. Item 4 met on QuantDesk's side (ledger 0; `/budget` not read); production's count not read. Item 5 not met on the day (defect 10); the session's receipt was verified later (2026-12-11 22:28 UTC, 197,421 objects, 0 problems). Item 6 not met: the archive paged (and a `qd-secrets` page, not a P2 check); ping counts not read. Item 7 not met: 3 failed sends (defect 4; lag max 6,664 ms); the console not read. The tape is incomplete (defect 9). No tape-drop page (infra #75 reached the host on 12-10). |
| 4 | 2026-12-10 | 200 / 200 (job `code=None` both; the probe job exited 0) | 146, **1** (SIP status 0, no answer, at 20:32 UTC; the next re-check 200; last 200 / 200) | 100.0 / 100.0 of 960; 960 ticks in the window, both feeds up on every tick | 91,757 / 660,346,819 / 43,976,271 | 152,918 / 12,004,418,393 / 680,537,009 | `degraded` (1,442 degraded ticks, 0 ok), sealed=yes, 724,513,280 rows; **53,989,401 rows dropped to the backlog**, `complete=no` (defect 9) | 0 / not read / not read (`rest_429 count=0` in the ledger) | 1442 / 0 | not read on healthchecks.io. On the host: `qd-md-live` ran 192 times, each exited 0; it also logged dropped-row lines (infra #75), which page at most once an hour; the pages sent were not counted; the probe job exited 0; **the 17:00 archive ended on `deadline` at 18:50 New York** (exit 1, paged), and so did a hand run at 22:55 | **not clean as written**. Item 1 not met (one service re-check without an answer). Item 2 met. Item 3 not read. Item 4 met on QuantDesk's side; production's count not read. Item 5 not met on the day (defect 10); the receipt was verified later (2026-12-11 23:31 UTC, 244,676 objects, 0 problems). Item 6 not met: the archive paged, and dropped-row pages went out (count not read); ping counts not read. Item 7: heartbeat half met (1442 / 0); the console not read. Lag max 1,218 ms (defect 4). The tape is incomplete (defect 9). |
| 5 | 2026-12-11 | 200 / 200 (job `code=None` both; the probe job exited 0) | 144, 0 (last 200 / 200) | 100.0 / 100.0 of 960; 960 ticks in the window, both feeds up on every tick | 80,894 / 593,843,936 / 39,424,998 | 136,292 / 10,662,037,621 / 604,786,583 | `degraded` (1,440 degraded ticks, 0 ok), sealed=yes, 644,211,581 rows; **31,932,641 rows dropped to the backlog**, `complete=no` (defect 9) | 0 / not read / not read (`rest_429 count=0` in the ledger) | 1440 / 0 | not read on healthchecks.io. On the host: `qd-md-live` ran 192 times, each exited 0; it also logged dropped-row lines, which page at most once an hour; the probe job exited 0; the 17:00 archive exited 0 at 18:31: it uploaded 282,133 objects, resuming the earlier partial uploads, and finished 12-09 and 12-10 | **not shown clean**: no item read is unmet, but items 3, 4 (production's side), 6 and 7 (the console) are not read. Item 1 met. Item 2 met. Item 3 not read. Item 4 met on QuantDesk's side; production's count not read. Item 5 met: the session's receipt was verified (the next weekday's archive, 2026-12-14 22:32 UTC, 217,187 objects, 0 problems). Item 6 not read on healthchecks.io: the host's three jobs exited 0, and dropped-row lines were logged (pages gated hourly, not counted; a `qd-anchor` page, not a P2 check). Item 7: heartbeat half met (1440 / 0); the console not read. Lag max 857 ms. The tape is incomplete (defect 9). |

### B. The owner's read-only checks on the production host

| # | Session (NY) | 429s in production's logs | Production option-quote rows (compared roots) | QuantDesk OPRA rows (same roots) | Completeness | Date checked |
|---|---|---|---|---|---|---|
| 1 | 2026-12-07 | 0 (`p2_429.sh 2026-12-07` after the close: 20 logs read, runner journals included; other tokens 0, fetch errors 0, exit-12 ends 0, `options-select` exit 0) | 3,579,526 (the lab tape's `rows.option` for the session: every option-quote row of its four focus names, tiers 1 and 2; all four are in QuantDesk's P2 roots, so the compared roots are the four) | 121,651,873 (OPRA quote rows, `T=q`, for the same four roots in the sealed 2026-12-07 tape: the whole of production's 09:30–16:00 lies inside it; 164,710,079 over all ten P2 roots) | **count criterion met; owner confirms**: QuantDesk holds more rows than production on every compared root (34× in total; the smallest ratio 24.8×). Rows, not contract coverage: QuantDesk streams 40 contracts per root, production sampled 429 tier-1 and 4,535 tier-2 contracts across the four names | 2026-12-08 03:19 UTC (429s), 04:44 UTC (counts; read by the agent at the owner's request, see the deviation note) |
| 2 | 2026-12-08 | 0 (`p2_429.sh 2026-12-08` after the close, the script on `integration`: 26 logs read, runner journals included; other tokens 0, fetch errors 0, exit-12 ends 0, `options-select` exit 0) | not read | not counted | not read for this session | 2026-12-09 01:10 UTC (429s; read by the agent at the owner's request, see the deviation note) |
| 3 | 2026-12-09 | not read (the owner's check on the production host) | not read | not counted | not read for this session | — |
| 4 | 2026-12-10 | not read (the owner's check on the production host) | not read | not counted | not read for this session | — |
| 5 | 2026-12-11 | not read (the owner's check on the production host) | not read | not counted | not read for this session | — |

## Steps

Times in the Evidence column are UTC with New York in brackets; the Date column is the UTC date.

| # | Step | Status | Evidence (SAFE facts) | Date |
|---|---|---|---|---|
| 1 | infra pull request: `jobs/market-data.yaml` at `ec1c2d2`, the three checks in `monitoring/healthchecks.md`, P1 record amended, this record | **done** | PR #29 squash-merged into `integration` as `751f9ee` (CI green: Analyze ×2, CodeQL, containers, test) | 2026-12-05 |
| 2 | healthchecks.io: `qd-market-data-live` (`*/5 4-19 * * 1-5`, grace 10 min), `qd-market-data-probe` (`30 6 * * 1-5`, grace 15 min), `qd-market-data-archive` (`0 17 * * 1-5`, grace 35 min), Cron kind, America/New_York, Telegram and email integrations attached | **done** | created 2026-12-05 (Saturday, Sydney) in the QuantDesk healthchecks.io account by the owner (through the parent session), before session 1: three checks, Cron kind, America/New_York, grace 10, 15 and 35 minutes, each attached to the project's email and Telegram integrations; none pinged yet. The host's `qd-md-live`, `entitlement-probe` and `tape-archive` pings count from Monday 2026-12-07; the pings of day 0 went to slugs that did not exist then | 2026-12-05 |
| 3 | host, outside 09:00–16:30 New York: infra checkout at the merged commit; `sudo qd-install-units` (new `qd-md-live.timer`; job units without a start limit); `sudo qd-deploy market-data sha256:22a9718f…`; `/health` 200 `degraded` (calendar `down`, streams, entitlement, tape, heartbeat `ok`); the three pings sent (not yet counted: the slugs did not exist then); console shows market-data `degraded` | **done (day 0)** | run 2026-12-05 02:32–02:35 UTC (Friday 21:32 New York, outside the gate) from a script shipped by `scp` and run `</dev/null`. Infra checkout `751f9ee`. `qd-install-units` exit 0: 32 job units rendered, `qd-md-live.timer` and `qd-execution-deliveries-read.timer` newly enabled, Docker restarted (every container restarted and came back healthy). `qd-deploy market-data` exit 0: now `sha256:22a9718f…` (previous `sha256:f848ee67…`), container healthy. `/health` HTTP 200 `degraded`: entitlement, stream_sip, stream_opra, halts, budget, tape `ok`; calendar `down` `CALENDAR_UNREACHABLE`; recording_window `degraded` `FIXED_WINDOW_0400_2000`. `/entitlement` ok, SIP 200, OPRA 200, `page_lost` false. `/budget` rate 1000, halvings 0, requests_sent 22. `qd-md-live` run once: Result success, exit 0. `entitlement-probe` job run once: `ok: true`, exit 0. Console: `qd-deploy console` exit 0 to `sha256:e2478231…` (previous `sha256:45fc0886…`), `/api/livez` 200, `/readiness` 200 (59,684 bytes, rendered from the committed JSON: the api serves no `/readiness`). The pings went to slugs that do not exist yet (the checks are created at step 2), so none is counted; the healthchecks page is read from session 1 | 2026-12-05 |
| 3b | desk feed ([desk-feed.md](desk-feed.md)), outside the gate: infra checkout `3222fa1`; `sudo qd-deploy api sha256:e4425a25…`; the console key's four read scopes added to the host's `scopes.json` (owner file, edited in place, non-secret); `sudo qd-deploy console sha256:1731cd7f…`; `/readyz`, `/readiness`, `/calendar` and the console's Options, Risk, Calendar pages checked | **done** | run 2026-12-05 04:11–04:13 UTC (Friday 23:11 New York) from a script shipped by `scp`. Infra checkout `3222fa1` (compose now passes the api its readiness path and calendar relay). `qd-deploy api` exit 0: now `sha256:e4425a25…` (previous `sha256:ee01ca1c…`, P1), healthy; `/readyz` 200 `ready` (database, migrations, journals true); keyless `GET /readiness` 401 (the route exists). `scopes.json` **before**: `keys.console.read` = snapshot orders positions audit tca drift attribution replay gates trades health sse control focus edition (15); **after**: the same plus readiness calendar deliveries decisions (19); the edit was gated on the new api answering (an api that does not know a read name refuses the whole file and every machine call answers 503), written by atomic replace with owner and mode kept, parses, and a copy of the file before the edit is kept at `/root/scopes.json.before-desk-feed` on the host: **a rollback of the api below `f65280e` must restore that copy first.** api log after the edit: `scopes_unavailable` 0, `KEY_SCOPE` 0. Keyless probes: `/readiness` 401, `/calendar` 401, `/deliveries` 401, `/decisions` 422 (query checked before the key); market-data's own `/calendar` 503 `CALENDAR_UNAVAILABLE`. `qd-deploy console` exit 0: now `sha256:1731cd7f…` (previous `sha256:e2478231…`), healthy, `/api/livez` 200. Pages, each 200: `/options` (45,578 bytes; "no snapshot", "not reported": no execution yet), `/risk`, `/calendar` ("calendar unavailable", as expected without a validated calendar), `/readiness` (59,684 bytes, "committed copy": the api answers 404 `NO_READINESS`, no owner file yet). Keyed reads in the api log in the window: `/decisions` 200, `/calendar` 503, `/readiness` 404; no keyed `/deliveries` read was made by those pages | 2026-12-05 |
| 3c | console only, outside the gate: `sudo qd-deploy console sha256:12b0d008…` (quantdesk-console `8938a43`, PR #4: `readiness.json` ticks options Level 2 done, dollar limits partial), after infra checkout `5762f3d` (#34, docs only); api, market-data and execution untouched | **done** | run 2026-12-05 05:14–05:15 UTC (Saturday 00:14 New York) from a script shipped by `scp` and run `</dev/null`. `qd-deploy console` exit 0: now `sha256:12b0d008…` (previous `sha256:1731cd7f…`), container healthy, `/api/livez` 200. `/readiness` 200 (60,863 bytes, "committed copy": the api still answers 404 `NO_READINESS`); the page HTML read on the host holds `item-options_level_2` with the `good` badge (Done) and the Level 2 evidence text, three Done badges in all (phases P0, P1 and this item). `/options`, `/live`, `/risk` 200. `qd-status`: 23 timers, next `qd-backup` Sun 00:30 UTC, session timers Monday. Access note: Cloud Shell access restored | 2026-12-05 |
| 3d | pre-session fixes from the 2026-12-06 host-run review (`docs/handover/monday-host-run-review-2026-12-06.md`): the jobs files of the three apps with no release (execution, options-clone, research) parked, so their eleven timers stop failing at `qd-job` and paging (about 12 pages a weekday, 5 URGENT); `qd-deploy-notify` skips an app with no release; the api's 07:00 digest sends one notice (quantdesk-api); session-1 timed healthchecks reads and the Sunday `qd-anchor` run added above | **done** | infra #36 (`235153f`), api #4 (`a9a0e7a`) and execution #8 (`767ff0a`, not deployed: P5) merged 2026-12-05 23:20 UTC (18:20 New York). Host run 2026-12-05 23:24–23:26 UTC (18:24 New York, outside the window) from a script shipped by `scp` and run `</dev/null`: parked-app timers before 11; infra checkout `235153f`; `qd-install-units` rendered 10 units and removed the 11 execution, options-clone and research timers and services ("no jobs file names it"); Docker restarted, every container back healthy; `qd-deploy api` exit 0, now `sha256:7b8093f7…` (previous `sha256:e4425a25…`), `/readyz` 200 `ready`; market-data `/health` 200 `degraded` with entitlement, both streams, halts, budget `ok` after the restart; console `/api/livez` 200; `qd-anchor` run once: `Result=success`, 4 journals anchored at `anchors/2026-12-05/232605Z.json` (so Monday 09:00 is its second run). `qd-status`: 12 timers (clock-check, secrets, jwks-refresh, backup, md-live, entitlement-probe, health-digest, anchor, audit-anchor, tape-archive, deploy-notify, restore-test), none of the parked apps | 2026-12-05 |
| 3e | the first release onto the host, outside the gate: infra checkout `4fe54dd` (#41 on `main`); `sudo qd-install-units`; the `:main` digests of api, console and market-data read from the registry with the host's read token and cross-checked against each release's `sha-<merge commit>` tag; `sudo qd-deploy api`, `console`, then `market-data` (last: the restart drops both streams); `qd-status` | **done** | run 2026-12-06 20:03–20:04 UTC (Sunday 15:03 New York) from a script shipped by `scp` and run `</dev/null`, after the nine release PRs merged 2026-12-06. Checks: disarmed, outside the session, Docker up, token and user present. Checkout `235153f` → `4fe54dd`; `qd-install-units` exit 0 (10 units rendered, three networks ok, 12 timers, installed `qd-deploy`, `qd-deploy-notify` and `qd-status` match the checkout). Digests matched their `sha-` tags. `qd-deploy api` exit 0: now `sha256:c7081fcf…` (previous `sha256:7b8093f7…`), healthy; `qd-deploy console` exit 0: now `sha256:b79fef3e…` (previous `sha256:12b0d008…`), healthy; `qd-deploy market-data` exit 0: now `sha256:a109c15b…` (previous `sha256:22a9718f…`), healthy. `qd-status` exit 0: armed no, no failed units, api, console and market-data `running/healthy`, postgres, egress-proxy and cloudflared healthy, 12 timers, next `qd-md-live` Monday 09:00 UTC. The first Monday `qd-deploy-notify` (22:15 UTC) is expected quiet: the host runs the release | 2026-12-06 |
| 3f | between sessions 1 and 2, outside the window: `sudo qd-deploy market-data sha256:00d018b7…` (release `4b6c33d9`, defect 3's fix), then `sudo qd-deploy console sha256:f8d79373…` (release `13f21440`, the Readiness page); `qd-status`; the console's Operations and Readiness pages read afterwards; the session-1 reads | **done** | run 2026-12-08 03:00–03:03 UTC (Monday 22:00 New York), at the owner's request in chat, typed into the owner's Cloud Shell as `gcloud compute ssh … --command` lines (the D-030 deviation below; a fresh SSH-in-browser tab froze under automation, and lines over about 300 characters freeze Cloud Shell's renderer). `qd-deploy market-data` exit 0 at 03:01:06 UTC: now `sha256:00d018b7…` (previous `sha256:a109c15b…`), healthy. `qd-deploy console` exit 0 at 03:02:37 UTC: now `sha256:f8d79373…` (previous `sha256:b79fef3e…`), healthy. `qd-status`: api `sha256:c7081fcf…` unchanged; api, console, market-data `running/healthy`; postgres, egress-proxy, cloudflared healthy; 12 timers. Operations page afterwards: market-data `Degraded`, `CALENDAR_UNREACHABLE`, heard 39 s before (defect 3 closed); Readiness page: P2 in progress, session 1 of 5. The restart reset `/budget` (requests_sent 24, halvings 0, rate 1000 after it), so row 1's 429 evidence is the ledger's `rest_429 count=0`; `/entitlement` after: ok, SIP 200, OPRA 200, `page_lost` false. `p2-report --day 2026-12-07` ran after the deploy, on the new image, in the background (about 10 minutes of CPU: defect 5); row 1 is filled from it, from healthchecks.io and from the production 429 count | 2026-12-08 |
| 3g | before session 2, outside the window: `sudo qd-deploy market-data sha256:a9327dfb…` (release `aea8cf0`, defect 4's fix); `qd-status`; the `/health` loop-lag headers; the console's Operations page | **done** | run 2026-12-08 05:20–05:23 UTC (Tuesday 00:20 New York), on the owner's decision in chat, typed into the owner's Cloud Shell as in 3f (the deviation below). `qd-deploy market-data` exit 0 at 05:21:32 UTC: now `sha256:a9327dfb…` (previous `sha256:00d018b7…`), container healthy. `qd-status`: market-data `a9327dfbea02` running/healthy; api `c7081fcf` and console `f8d79373` unchanged; base services healthy. `/health` 200 with `x-qd-loop-lag-max-ms: 49` and `x-qd-loop-lag-p99-ms: 50` (start-up); body `degraded` for the known calendar check and `FIXED_WINDOW_0400_2000` outside the window; contracts `8d836a10…`; entitlement, SIP, OPRA, halts and budget ok. Operations page at 05:23 UTC: market-data Degraded (`CALENDAR_UNREACHABLE`, as before), heard 14 s earlier, no contract mismatch. Session 2 is the first on the fix. | |
| 3h | before session 2, outside the window: the host's infra checkout moved to release `81c88cd8` (#51; #48, defect 6's fix, is the only host-side change); no `qd-install-units` (nothing under `bin/` or `systemd/` changed; `qd-job` reads the compose file from the checkout at every run) | **done** | run 2026-12-08 05:54–05:57 UTC (Tuesday 00:54 New York), on the owner's decision in chat, typed into the owner's Cloud Shell as in 3f. `sudo git fetch origin main && sudo git checkout 81c88cd8` in `/srv/quantdesk/infra`: `git log -1` as root shows `81c88cd`, working tree clean; the three compose files each carry one `disable: true`. `qd-status` at 05:56:45 UTC: not armed, no failed units, api `c7081fcf`, console `f8d79373`, market-data `a9327dfbea02` all running/healthy; no container restarted. The first job on the new file is the 2026-12-08 evening `p2-report`. (A first attempt ended in git's "dubious ownership" error from an unprivileged `git log` after the sudo'd checkout; the checkout itself had succeeded.) | |
| 4 | sessions 1–5 (rows above) | **done** | row 1 read 2026-12-08 03:14–03:22 UTC: not clean as written (defect 4); item 3 read 04:44 UTC: count criterion met, owner confirms; row 2 read 2026-12-09 01:10–01:50 UTC: not clean as written (defect 4 not fixed); owner decision 2026-12-09: sessions 1 and 2 count toward the five, so session 5 is Fri 2026-12-11 (the count only; the rows' statuses stand); rows 3–5 read at the close, 2026-12-16 06:53–07:30 UTC, read-only. The ledger figures come from `p2-report`'s own code (`p2_report.py` at market-data `1f78c81`), run against the ledger, manifests and receipts without its tape scan. Per-feed parts, bytes and rows come from each sealed manifest's per-part `rows`. That sum equalled a full gunzip count on 2026-12-12 and 12-14, and the session total on 12-09, 12-10, 12-11 and 12-15. The rest comes from the job journals and deploy records. With the owner's word in chat, the full `p2-report --day 2026-12-09` was started at 06:55 UTC. The agent stopped it at 07:09 UTC on a wrong estimate of its length. It had half of the OPRA parts left in string order, not 97 %. It was started again at 07:19 UTC and ended by 08:07 UTC, about 46 minutes, because it also reads the next day's folder. No page and no `/fail` ping came of the stop. Its every line equals row 3 as written, and its gunzip row counts equal the manifest sums for both folders it reads: 12-09 (SIP 36,979,982, OPRA 612,429,481) and 12-10 (SIP 43,976,271, OPRA 680,537,009). So rows 3 and 4's per-feed counts are confirmed by a full count. Row 5's per-feed counts rest on the manifest sum alone, which equalled a full count on four folders. Each row is not clean as written | 2026-12-16 |
| 5 | closing: this record final, "What P5 needs" filled, parent session told | **done**: closed on the five sessions as written, owner confirmed 2026-12-16 | "Closing" and "What P5 needs" below; state page [state-2026-12-16.md](../handover/state-2026-12-16.md) | 2026-12-16 |

### Step 3i: the release of 2026-12-09 (before session 3)

Follows step 3h in the table above. **Done**, 2026-12-09, outside the window: the release of 2026-12-09, all merge
commits on `main`: console #21 `ffc25bd0`, api #20 `26df5e7f`, market-data #22 `bc0d4453`, infra #69 `d6707cfe`.

- Infra checkout `d6707cfe` and `sudo qd-install-units`: 07:13–07:15 UTC (Wednesday 02:13 New York).
- `sudo qd-deploy console` 07:21 UTC: now `sha256:2c7c271d…`.
- `sudo qd-deploy api` 07:28 UTC: now `sha256:5410bb87…`; alembic at 0003, index `ix_order_events_event_ts` present.
- `sudo qd-deploy market-data` 07:40 UTC (last: the restart drops both streams): now `sha256:bf24d661…`; contracts lock
  checked. Session 3 is the first on market-data `bc0d4453`.

### Step 3i-2: host changes between sessions 3 and 5 (recorded at the close)

**Done, recorded late.** These changes were made between sessions 3 and 5 and not written down at the time. They are
written here on 2026-12-16 from the host's own records: the deploy records under `/srv/quantdesk/deploy/` (each
`result: ok`, its `by` the owner's login) and the reflog of the infra checkout. The log of every agent call to the
host (`qd-host`) holds none of them, so none was made through an agent's wrapper. Times are UTC, with New York in brackets.
Every change was outside 04:00–20:00 New York.

| Time | Change | Release |
|---|---|---|
| 2026-12-10 01:29 (12-09 20:29) | infra checkout `d6707cfe` → `b037ab3` | infra #74 (carries #59, #68, #71, #72, #73) |
| 2026-12-10 01:42 (12-09 20:42) | market-data `bf24d661…` → `08bc4a3a…` | market-data #25 `30b3337c` (#23) |
| 2026-12-10 01:53 (12-09 20:53) | the host restarted (a new boot in `journalctl --list-boots`); the host has 4 vCPUs today | not recorded at the time |
| 2026-12-10 05:15 (12-10 00:15) | infra checkout → `cd03c27` | infra #79 (carries #75: `qd-md-live` pages when market-data drops tape rows; and #76, #77) |
| 2026-12-10 05:52 (12-10 00:52) | market-data → `f4d2404e…` | market-data #28 `7fda282f` (#26) |
| 2026-12-11 01:00 (12-10 20:00) | infra checkout → `8be69f2` | infra #82 (carries #80, #81, #83) |
| 2026-12-11 01:01 (12-10 20:01) | market-data → `7749c0ad…` | market-data #31 `a900cd4a` (#29, #30) |
| 2026-12-11 03:54 (12-10 22:54) | market-data → `79924450…` | market-data #33 `883d92d1` (#32) |
| 2026-12-12 01:13 (12-11 20:13) | infra checkout → `4592e6c` | infra #86 (carries #85) |
| 2026-12-12 06:02 (12-12 01:02) | infra checkout → `4570376` | infra #89 (carries #88) |

**Not read:** whether `qd-install-units` ran after each checkout. These records do not show it. After step 3j
(2026-12-13) every unit was rendered again from `0f53035`, so the units the host runs today do not depend on it.
Because session 3 ran before #75 reached the host, it had no tape-drop page. Sessions 4 and 5 had one.

### Step 3j: the release of 2026-12-13 (after the independent review)

**Done**, 2026-12-13 05:26–05:31 UTC (Sunday 00:26 New York), outside the window, not armed, typed by the owner on the
host. Releases on `main`: infra #92 `0f53035`, api #27 `1e8c3ef`, console #28 `504bfaf`, execution #31 `52d466f`,
options-clone #16 `d1176b0`, market-data #38 `4434aeb`. Digests checked against each release's `ci` push before the
run; `qd-deploy` checks them against `:main` again.

- Infra checkout `4570376` → `0f53035`, working tree clean; `sudo qd-install-units` exit 0 (12 units rendered, three
  networks ok, 15 timers); Docker restarted, every container back healthy. `/usr/local/sbin/qd-kill` holds core's
  kill lock (the #91 change is installed).
- `sudo qd-deploy`, each `ok` and healthy, in this order: api `sha256:9f1ad464…` (previous `sha256:d38ed71b…`),
  console `sha256:e803d11b…` (previous `sha256:4a37d814…`), execution `sha256:c07bdf3a…` (previous
  `sha256:77ed71af…`), options-clone `sha256:42a4eb0b…` (first deploy), market-data `sha256:5363e880…` (previous
  `sha256:79924450…`; last, as its restart drops both streams).
- `qd-status` 05:30:56 UTC: armed no, no failed units, every app and base service `running/healthy`.
- The next session is the first on market-data #35/#37 (the ledger off the event loop, defect 4): its `p2-report`
  `loop_lag`, `enc_failures` and `ledger_drops` decide whether defect 4 is closed.

**Note:** the tape archive run of 2026-12-08 failed, so one session is not archived: it stays on disk with no upload
receipt, and the prune (which removes only sessions with a verified receipt) cannot remove it. The fix is in
quantdesk-market-data PR #23.

### Step 3k: the market-data releases of 2026-12-14 and 12-15

**Done**, 2026-12-15, outside the window, not armed, typed by the owner on the host. Each release is a merge commit on
`main`, and its image was pushed by `main`'s `ci`. Only market-data changed.

- 01:41:20 UTC: `sudo qd-deploy market-data` to `sha256:1fc75a4d…` (#40 `c0a08ca`, from #39: defect 7's fix; previous
  `sha256:5363e880…`). Healthy, 0 restarts, every `/health` check ok, entitlement probed ok. `/budget` read 22 requests
  sent, which is 2 entitlement probes and P2's 20 reads (a quote and a chain read for each of 10 roots).
- 05:53:18 UTC: to `sha256:c60713a0…` (#42 `ec06f9e`, from #41: `GET /streams`). At 05:54, `/streams` showed the stock
  stream live with 10 quotes and 10 trades acknowledged, the option stream live with 400 quotes and 400 trades
  acknowledged, and P2 at 40 contracts on each of 10 roots, 0 failed roots. The pass ran after midnight New York, so it
  picked from that day's expiries.
- 06:37:55 UTC: to `sha256:1aaa3c23…` (#44 `1f78c81`, from #43: defect 8's fix). At 06:38: healthy, 0 restarts, no
  warnings; `/streams` unchanged (400 and 400 acknowledged, 40 a root, 0 failed). `qd-job` runs the tape prune on the
  app's deployed image, so the 2026-12-16 03:30 UTC run is the first on the fix.
- Free disk 64.1 GiB of 115.2 GiB, and the tape uses 42.9 GiB.

**Sessions from 2026-12-14 run with a real calendar** (execution's relay, deployed 2026-12-13). They are outside P2 as
written: five sessions with the calendar degraded, fixed by the owner as 2026-12-07 to 12-11, and acceptance item 7
expects the console to show market-data `degraded`. None gets a row here unless the owner revises P2's acceptance.
2026-12-14 ran on `sha256:5363e880…` with no P2 load (defect 7). 2026-12-15 is the first session with P2's load on the
stall fix (#35, #37), which is evidence for P5's criterion 3, not a P2 row.

**Earlier sessions' tape drops**, from each manifest's `dropped_rows.backlog`: 2026-12-10 dropped 6.9% of its rows to the
tape backlog and 2026-12-11 dropped 4.7%. Both ran on builds before 2026-12-13. Rows 3–5 must count them.

## Defects found in P2 (fixed in the P2 pull request unless said otherwise)

1. **Job units carried a start-rate limit that counts timer starts.** `qd-render-units` wrote `StartLimitIntervalSec=6h`
   and `StartLimitBurst=3` on every job service. systemd counts every start against it, not only restarts, so a job
   that fires more than three times in six hours is refused from its fourth start, marked failed, and pages through
   `qd-alert@`. That is the api's hourly `jwks-refresh` (`*-*-* *:07`, live on the host since P1 step 4) and
   market-data's new 5-minute `liveness-ping`. The production renderer this one was ported from exempts interval jobs
   for exactly this reason. Fixed: `StartLimitIntervalSec=0` on every job unit (they are `Restart=no`, so there is no
   loop to bound), with a test. Applied on the host at step 3 (`qd-install-units` re-rendered at 02:33 UTC on
   2026-12-05, before the fourth hourly `jwks-refresh` start of the day at 03:07 UTC): every rendered job unit now
   carries `StartLimitIntervalSec=0` and no `StartLimitBurst`. The `jwks-refresh` journal for 2026-12-05 before the
   fix held one failed start (01:07 UTC) and one success (02:07 UTC); the hourly runs are read again at session 1.
2. **One fixed address for every market-data job.** The compose `job` service is pinned to one address on
   `qd-internal` (the egress allowlist is by source address), so two market-data jobs cannot run at once: the second
   `docker compose run` fails to attach. `liveness-ping` (every 5 minutes) coincides with `entitlement-probe` at 06:30
   (up to 300 s) and with `tape-archive` from 17:00 (up to 7200 s, so to 19:00; 1800 s before infra PR #71): one of
   each pair fails, pages, and sends no ping.
   **Decided 2026-12-05 (parent session): (b) for P2.** A static host unit, `qd-md-live.timer` → `bin/qd-md-live`
   (`Mon..Fri 04..19:00/5:00` New York, like `qd-clock-check`), asks `/health` on market-data's address from the host
   and pings `qd-market-data-live` with the host's key: 200 pings, a 503 or no answer pings `/fail` and the unit fails
   (one page an hour through `qd-alert@`). `liveness-ping` is left out of the vendored `jobs/market-data.yaml`, which
   says so. Infra only, no egress-allowlist change. **Follow-up owned by quantdesk-market-data after P2:** (a) a compose
   service and address of its own (.33) for the liveness job, the squid allowlist extended with two independent
   reviews, `make proxy-test` and the architecture table updated, and `service:` changed in its `jobs.yaml`; then the
   host unit is retired and the job rendered.
3. **The console marked market-data `down (CONTRACT_MISMATCH)` while it ran.** Seen on the console's Operations page
   during session 1 (2026-12-07): the api reported market-data `down` with that code, although its heartbeat arrived
   every minute and its own `/health` was `degraded` as the premise above describes (`calendar` `down`,
   `recording_window` `degraded`, the rest `ok`). Cause: two core pins, two contracts bundles. quantdesk-api `f65280e`
   (step 3b, deployed 2026-12-05 04:11 UTC) moved its core pin to `91eab81` (0.2.0, the desk feed) and vendors bundle
   `8d836a10…`; quantdesk-market-data pins core `1b8db6ba` (since its PR #2) and vendors bundle `24e9e5c9…` (unchanged
   since its PR #1, so `ec1c2d2`, `22ada03` and the `:main` image on the host all carry it). `quantdesk_api/health.py`
   marks a heartbeat whose `contracts_sha256` differs from the api's bundle as `down` (`CONTRACT_MISMATCH`), so the
   state has held since step 3b and was first seen in session 1. What the code shows: the api's check changes only the
   status it reports for market-data; market-data's own startup check (its vendored bundle against its pinned core's)
   passed, and core's diff between the two pins adds `calendar` and `readiness` and optional snapshot fields, none of
   which market-data produces. Session 1's own numbers are row 1's, read as usual. **Fix, not in a P2 pull request:** quantdesk-market-data
   [#10](https://github.com/Algorythmos-AI/quantdesk-market-data/pull/10) pins core `91eab81` and re-vendors the bundle
   (`8d836a10…`, byte-identical to core's lock). It changes nothing on the host until the owner deploys the new image
   (`sudo qd-deploy market-data <digest>`, outside 04:00–20:00 New York, never during a session); the Inputs table and a
   step row are added then. **Acceptance item 7** says the console shows market-data `degraded`, never `NEVER_REPORTED`:
   in session 1 it showed `down (CONTRACT_MISMATCH)` because of this defect, while the heartbeat half of the item
   (`delivered` equals the ticks, `failed=0`) is read from `p2-report` as usual. Whether row 1 counts under item 7, and
   whether the item's wording stays as it is, is the owner's decision; neither is changed here. A deploy of the fix
   between sessions also amends the sentence under the Inputs table that the code under test is unchanged in sessions
   1–5. **Closed 2026-12-08 (step 3f):** market-data `4b6c33d9` deployed at 03:01 UTC; the Operations page then showed
   market-data `degraded`, `CALENDAR_UNREACHABLE`. The Inputs table and the sentence under it are amended above.
4. **The api heartbeat fails through the US session, and heartbeat ticks go missing (not fixed here).** Session 1's
   ledger holds 1283 heartbeats, 182 of them `network_ConnectTimeout` (the publisher's 3 s client timeout to the api on
   `qd-internal`): none before 12:00 UTC, none after 21:00 UTC (16:00 New York), and rising through the day: 1, 1, 8,
   12, 16, 20, 30, 47 and 47 per hour from 12:00 to 20:59 UTC. Ticks per hour fell from 60 to 53–55 over the same
   hours, so 919 of the window's 960 minutes have a tick. The publisher sleeps 60 s after each send, so a failed send
   stretches its period by up to 3 s: about 9 of the 41 missing minutes. The rest, and the three `qd-md-live`
   failures (`/health` answered 503 at 14:40:01 UTC, and nothing within 10 s at 16:00:11 and 20:00:10 UTC), point at
   the service's event loop being blocked for seconds at a time under session load. One stream drop was logged
   (`background loop iteration failed loop=p2 exc=ConnectionClosedError`, 16:06:46 UTC; OPRA `down` on 6 ticks).
   On the record: item 2's percentages are of 960 minutes and so lower bounds (SIP was up on every tick present);
   item 7's `failed=0` is not met; item 6's "no check paged" is not met (three `/fail` pings, three downtimes on the
   check). **Owned by quantdesk-market-data, with the api for its side:** measure loop latency and the api's accept
   latency during a session, find the blocking work (tape part writes and gzip, JSON encoding, the budget) and move
   it off the loop; consider a tick that does not wait on the send. Sessions 2–5 are expected to show the same until
   then; whether they count is the owner's decision. **Probable cause, and a fix open (2026-12-08):** quantdesk-market-data
   PR #12 (`fix/loop-stall`), from the code path and the hourly curve; a laptop soak reproduced stalls of about 0.2 s
   per part, not the seconds seen on the host, so the `loop_lag` line of the first session after the deploy confirms
   or refutes it. The per-part flush ran on the event loop and listed the whole session folder to pick the
   next part number (cost growing with the parts already written, so worst at the close), then gzipped and fsynced
   the part there too. The fix writes full buffers on a dedicated thread with the part number cached, puts the
   heartbeat tick on the minute boundary with the send in its own task (a cut-off send is reported as
   `timeout_SendDeadline`, never a silent gap), and adds a loop-lag monitor (warnings over 0.5 s; max and p99 as
   `/health` response headers and in the `hb` ledger rows; `p2-report` prints `loop_lag` and `tape_writer` lines).
   Tape bytes, order, names, seal and manifest are unchanged; part sizes may vary. **Released and deployed (2026-12-08):** release PR #13 (`aea8cf0` on `main`, squash-merged, the same tree as
   integration), image `sha256:a9327dfb…`, deployed at 05:21 UTC before session 2 (step 3g). Session 2 is the first
   session on the fix: its `loop_lag` and `tape_writer` lines and items 2, 6 and 7 confirm or refute the cause. Session
   1's row stands as read. **Refuted by session 2 (2026-12-08's report):** `loop_lag ticks=1200 max_ms=8273 p99_ms=1470
   over_500ms=5031 tick_max_ms_over_500=411`, while `tape_writer inline_flushes=0 pending_rows_max=7820 writer_errors=0`.
   The writer thread does its work and the part flush is off the loop, but the loop still stalls for seconds; failed
   heartbeat sends fell from 182 to 23, not to 0. The service was seen at about 99 % of one core at 13:11 New York, so
   the loop is CPU-bound rather than blocked on I/O. The next suspects are the per-event JSON encoding of tape rows and
   the budget bookkeeping, both on the loop. **Open**; sessions 3–5 are expected to show the same until a further fix is
   deployed, and whether they count is the owner's decision.
   **Sessions 3–5 and after (read at the close, 2026-12-16, from each day's ledger):**

   | Session (build) | `loop_lag` max_ms | wakes over 500 ms | ticks with a wake over 500 ms | heartbeat failed |
   |---|---|---|---|---|
   | 3, 12-09 (`bc0d4453`) | 6,664 | 330 | 154 | 3 |
   | 4, 12-10 (`7fda282f`) | 1,218 | 59 | 25 | 0 |
   | 5, 12-11 (`883d92d1`, encoders in their own processes) | 857 | 2 | 2 | 0 |
   | 12-15, full P2 load, not a P2 row (`1f78c81`; the ledger off the loop, #35 and #37) | 606 | 6 | 6 | 0 |

   p99 was 10 ms on each day. **Closed by** market-data #18 and #20 (event-loop CPU, release #22), #29 and #30 (tape
   encoding in separate processes, release #31) and #35 and #37 (the ledger off the loop, releases #36 and #38). Under
   full P2 load on 2026-12-15, every heartbeat was delivered and no wake reached 1 s. The change that removed each part
   of the stall is not isolated. The figures above fall at each release, and that is all they show.
9. **Tape rows dropped to the writer's backlog under load (quantdesk-market-data).** When the writer could not keep up,
   the recorder dropped rows at its memory bound and counted them in the manifest's `dropped_rows.backlog`. Counting
   began with #18 in release #22 (`bc0d4453`, session 3's build), so rows 1 and 2 carry no figure. Each figure below is the dropped rows as a
   share of the rows offered (rows written plus dropped):

   | Session | Dropped | Share |
   |---|---|---|
   | 3, 12-09 | 88,171,931 | 12.0 % |
   | 4, 12-10 | 53,989,401 | 6.9 % |
   | 5, 12-11 | 31,932,641 | 4.7 % |
   | 12-15 | none | 0 |

   On 12-15 the manifest's `dropped_rows` is `{}`, which means none: `tape.py` documents `{}` as "nothing dropped" and
   `test_loop_cpu.py` pins it. That session sealed 557,055,637 rows, with up to 835,528 rows held and 1,116,851
   pending at the peak.
   - The report's `complete` flag is `no` for sessions 3–5. Each of them is missing rows, and item 3's counts are
     compared on what was kept.
   - **Fixed by** the same releases as defect 4. The writer keeps up once the encoders run in their own processes and
     the ledger is off the loop.
   - **Proven** for one full-load session (2026-12-15). The headroom left at the memory bound on a busier day is not
     measured.
10. **The tape archive missed its deadline on full sessions (quantdesk-market-data).**
   - The 17:00 archive failed on 2026-12-09: it exited 1 at 17:23 New York, with `sessions=2 failed=2`, and paged.
   - It failed again on 2026-12-10 at 18:50, code `deadline`, while still uploading 2026-12-07, and paged.
   - A hand run that evening (22:55 New York) also ended on `deadline`, at 00:45 New York on 12-11.
   - **Fixed by** market-data #23 (retry per object and resume by HEAD, release #25) and #32 (uploads through a bounded
     pool, release #33).
   - The 2026-12-11 17:00 run exited 0 at 18:31, with 282,133 objects. The runs of 2026-12-14 and 12-15 also exited 0.
   - Every P2 session from 2026-12-09 to 12-11 has a verified receipt with 0 problems:
     - 12-09: 197,421 objects, uploaded 2026-12-11 22:28 UTC;
     - 12-10: 244,676 objects, uploaded 2026-12-11 23:31 UTC;
     - 12-11: 217,187 objects, uploaded 2026-12-14 22:32 UTC.
5. **`p2-report` reads the whole tape (not fixed here).** Its tape section gunzips every part of the session (34,818
   SIP and 33,965 OPRA parts, 3.5 GB) and counts rows line by line: about 10 minutes of CPU on the host. The first two
   runs on 2026-12-08 were cut off at 120 s (exit 124) and read as a hang; `docker top` showed the process on CPU.
   The daily procedure above now runs it in the background and reads the file. **Owned by quantdesk-market-data:**
   take the row counts from the sealed manifest, or cache a count per part.
6. **Job containers run the image healthcheck (not fixed here).** The compose `job` service inherits the image's
   `HEALTHCHECK`, so every job container also runs `python -m quantdesk_market_data healthcheck` against a port the job
   does not serve (seen in `docker top` of the report container, which `docker ps` showed as `unhealthy`). Harmless:
   wasted CPU and a misleading status. **Fix, a follow-up infra pull request:** `healthcheck: {disable: true}` on the
   `job` service in `compose/qd-market-data.yaml`, with the compose test updated. Fixed by #48, which disables it on the
   `job` service of `qd-market-data.yaml`, `qd-execution.yaml` and `qd-platform.yaml` (the other three images'
   healthcheck tests only the image itself).

7. **A real calendar switched the P2 subscriptions off (quantdesk-market-data).** `_p2_loop` subscribed the P2 roots only
   while the calendar was degraded. Execution's calendar relay (deployed 2026-12-13) gave market-data a real calendar, so
   on 2026-12-14 nothing subscribed them and no engine ran. For 14:30–15:20 UTC the tape held 218 parts (0.9 MB), against
   28,541 parts (2.5 GB) for the same window on 2026-12-11. **Fixed by market-data #39** (released as #40, step 3k): P2
   subscribes whenever the entitlement gate is ok, and a refresh releases the contracts it no longer picks.
8. **The tape prune outlasted its 30-minute limit (quantdesk-market-data).** Before deleting a session, the prune asked
   the bucket about each file one HEAD at a time. On 2026-12-15, 03:30–04:00 UTC, it pruned 2026-12-05 and 12-06 (8
   files each), then was stopped part-way through 2026-12-07 (68,785 files) and paged. It failed closed: 12-07 is
   untouched, `pruning/` is empty and there is no 12-07 record. Each later run would stop at the same session. The cause
   is inferred from the timing; no request was timed. **Fixed by market-data #43** (released as #44, step 3k): up to 32
   HEADs in flight, at most 128 queued, stopping at the first failure; any failure still keeps the session. Proven by the
   first run after the deploy (2026-12-16 03:30 UTC) if 2026-12-07 logs `"action":"deleted"` well inside 30 minutes.

## Deviation from D-030, recorded

The owner's written authorisation to the P1 session (P1 record, "Deviation from D-030") extends to P2 by the parent
session's brief: the agent may run GCP and host commands in the owner's own signed-in browser session (Cloud Shell,
IAP SSH to the host) and create non-secret objects in the owner's healthchecks.io account. It never types,
pastes, reads back or screenshots a secret value, never opens another GCP project, never touches the paper
production's host (the read-only 429 and tape checks there are the owner's), and never places an order.

**Session 1's production reads (2026-12-08, recorded as a further deviation):** at the owner's request in chat, the
agent itself ran the read-only 429 count (`p2_429.sh`) and the item 3 counts on the paper production's host, with the
lab's standing read-only method (counts only; the roots stay in the owner's notes). The QuantDesk side of item 3 was a
one-off count over the sealed 2026-12-07 tape on the host (OPRA quote rows per root from the parts, at idle priority,
after the window). Later sessions follow the record as written unless the owner says otherwise.

## Closing (step 5, 2026-12-16)

**What P2 proved, on the five sessions as written (2026-12-07 to 12-11, calendar degraded):**

- **Entitlement held.** The 06:30 probe job answered SIP 200 and OPRA 200 on every session. The service's own
  re-checks had one non-200 in five sessions: SIP status 0, no answer, at 2026-12-10 20:32 UTC. The next re-check
  answered 200.
- **The streams stayed up.** On sessions 3–5 both feeds were up on every one of the 960 window minutes. Session 2 was
  100.0 % and 99.9 % (OPRA down on one tick). Session 1's 95.7 % and 95.1 % are lower bounds, because 41 minutes had
  no tick (defect 4).
- **No 429 on QuantDesk's side.** The ledger's `rest_429 count=0` holds on every session, at a budget of 1,000 a minute.
  - `/budget` read `halvings=0` whenever it was read.
  - Production's own 429 count was read for sessions 1 and 2 (0 each) and **not read** for sessions 3–5.
- **Every session is archived and verified.** Each has an upload receipt with 0 problems, although the 17:00 runs of
  2026-12-09 and 12-10 failed first (defect 10). The prune deletes a session only under such a receipt, and on
  2026-12-16 it did so for 2026-12-07 and 12-08.
- **Item 3's count criterion is met for session 1 only.** QuantDesk holds 34 times production's option-quote rows on the
  compared roots. Sessions 2–5 were **not read**.

**What P2 did not prove:**

- **No session is shown clean.** Rows 1–4 each fail at least one item: rows 1–2 on defect 4, row 3 on items 5, 6 and 7
  (defects 10 and 4), and row 4 on items 1, 5 and 6 (defect 10). Row 5 fails none of the items read, but items 3, 4
  (production's side), 6 and 7 (the console) are not read. Defect 9's dropped rows are not an acceptance item, but
  they leave the tape of sessions 3–5 incomplete.
- **The tape is not complete on sessions 3–5** (defect 9): 12.0 %, 6.9 % and 4.7 % of rows were dropped. Sessions 1–2
  were not counted.
- **The console's showing of `degraded`** (item 7, second half) was read on sessions 1 and 2 only.
- **The healthchecks.io ping counts** (item 6) were read for session 1 only. The host's own job journals stand in for
  sessions 3–5. They show what was sent, not what was received.
- **The four option routes under a real calendar** (below).

**Defects and where each was fixed:**

| # | Defect | Fixed by | State |
|---|---|---|---|
| 1 | job units' start-rate limit | infra #29 | closed |
| 2 | one fixed address for every market-data job | infra `qd-md-live` (decision (b)) | worked around; (a), a job service of its own, is **open** (market-data) |
| 3 | contracts bundle mismatch | market-data #10, release #11 | closed |
| 4 | event-loop stalls under load | market-data #12 (#13), #18 and #20 (#22), #29 and #30 (#31), #35 and #37 (#36, #38) | closed under one full-load session (2026-12-15) |
| 5 | `p2-report` reads the whole tape | none; the sealed manifest's per-part `rows` gives the same counts (checked at the close) | **open** (market-data): about an hour for a full P2 day, reading two days' folders |
| 6 | job containers ran the image healthcheck | infra #48 | closed |
| 7 | a real calendar switched P2 off | market-data #39, release #40 | closed |
| 8 | the prune outlasted its 30 minutes | market-data #43, release #44 | closed: 2026-12-16 run, 19.5 min, 12-07 and 12-08 deleted |
| 9 | tape rows dropped to the backlog | the releases of defect 4 | **reopened 2026-12-16**: 345,819 rows dropped at the open, in an OPRA burst about 2.2 times 2026-12-15's largest (below) |
| 10 | archive deadline on full sessions | market-data #23 (#25), #32 (#33) | closed: every run since 2026-12-11 17:00 exited 0 |

**The 2026-12-15 session is not a P2 row.** It ran with a real calendar, and it is evidence for P5 criterion 3 only:
- full P2 load: 400 option contracts on 10 roots, and all 10 stock roots;
- 557,055,637 rows sealed, 0 dropped;
- loop lag max 606 ms, p99 10 ms, 6 wakes over 500 ms;
- heartbeat 1,441 delivered and 0 failed;
- `rest_429 count=0`.

**The 2026-12-16 session reopens defect 9.** A real calendar; the subscription size was not read. Read after the seal (22:35 UTC):
- 542,492,365 rows sealed, 345,819 dropped to the backlog (0.064 %); late, write, stop and disk drops 0. The manifest
  says `complete=no`.
- All the drops came in one minute at the open. The service's heartbeats show the writer's pending rows go from 418
  (14:32:50 UTC) to 571,873 (14:33:50), with 290,373 held; by 14:34:50 `backlog_dropped` is 345,819, and it does not
  rise again. The service's status and its `tape` check read `degraded` from 14:34:50; both streams (SIP and OPRA)
  stayed `ok`.
- The event loop did not stall in that minute: the largest tick in it was 89 ms.
- Peak held rows were 439,694, about half of 2026-12-15's 835,528 with none dropped. Row counts do not set the bound:
  the writer drops once its buffer reaches 256 MiB (`MAX_BUFFER_BYTES`), counted in bytes.
- **Cause: an OPRA burst faster than the writer drains.** The tape itself, counted per 10 s, shows recorded OPRA rows
  rising from about 29,000 a second (14:32:30 UTC) to 117,097 a second (14:33:50–14:34:00): about 4.6 million rows in
  50 s. 2026-12-15's largest burst (14:43:30–14:45:00) peaked at 52,502 a second. On 2026-12-16 SIP stayed between
  1,100 and 3,550 a second. The dropped rows are not in the tape, so the real peak was higher.
- Nothing else on the host ran in that minute that did not also run on 2026-12-15: the journal shows the usual
  one-minute checks, and Ubuntu's `apt-news`, `esm-cache` and `packagekit` starting at 14:33:48–14:34:21, as they did
  at 14:33:48–14:33:50 on 2026-12-15 with nothing dropped. The encoders did not fail (`enc_failures` 0), and
  sysstat's 10-minute average shows iowait under 1.1 % on both days.
  The container runs 3 encoders (`QD_MD_TAPE_ENCODERS=3`) under a 3.5-CPU and 2 GiB limit on a 4-CPU host. Whether
  the drain was limited by CPU or by the encoder count is not measured at one-second resolution.
- Loop lag on 2026-12-16, as read at 22:35 UTC: max 994 ms, p99 10 ms, 8 wakes over 500 ms. The 994 ms tick was at
  14:54:50 UTC, 20 minutes after the drop, and the 8 wakes came between 14:54:50 and 16:49:50 UTC, none in the minute
  of the drop. Heartbeat 1,055 delivered and 0 failed (17:35 New York, the day not over); `rest_429 count=0`.

**Owner decision (2026-12-16, in chat): P2 closed on the five sessions as written.** The alternative, not taken: revise
acceptance item 7 (the console shows market-data `degraded`) to count sessions with a real calendar, and add 2026-12-15
as a row. That row would still lack item 3 (production's counts) and item 6 (healthchecks.io), unless the owner reads
them.

## What P5 needs from P2's evidence

1. **The routes.** With a real calendar (execution's relay, deployed 2026-12-13), `/calendar` answers 200 (read
   2026-12-16 07:01 UTC).
   - P2's pass read a chain and a quote for each of 10 roots inside the service: 0 failed roots, 22 requests on
     2026-12-15.
   - All four routes answered 200 over HTTP on 2026-12-16 at 09:21 UTC, with the market closed. The chain and quote
     answers were stale as they should be (`QUOTE_STALE`), so a live answer was not read.
   - **The pre-flight check (owner decision, 2026-12-16).** `/calendar` answers 200, today's session is in its
     `sessions`, and its `fetched_at` is no older than 24 hours. Any one failing means do not arm. The other three routes
     answer 200. The 200 itself shows a real calendar is loaded: the route refuses with 503 `CALENDAR_UNAVAILABLE`
     without one. `fetched_at` covers what the 200 does not: a loaded calendar is kept while its daily refresh fails, and
     `/health` still reads `ok`. A limit inside market-data, in `/health` and on `/calendar`, is
     quantdesk-market-data issue #46, after P5. The check is in the
     [go-live checklist](go-live-checklist.md), start order, step 5.
2. **The budget step.** P2's `used_last_min` peaks were **not read** per session (`/budget` resets on each restart).
   The budget stays at 1,000 a minute, with 0 429s and 0 halvings throughout. The first written budget step
   (`shared-login.md`, rule 2) still needs a measured peak.
3. **Criterion 3 under load.** One full-load session (2026-12-15) with no dropped rows and no stall; the next one
   (2026-12-16) dropped rows at the open and reopened defect 9. Each later
   session's manifest `dropped_rows` and `loop_lag` add to it. A session with backlog drops reopens defect 9.
4. **Open follow-ups**, none blocking P5 by itself:
   - defect 2 (a), a job service of its own, and defect 5 (a row count without gunzip), both owned by market-data;
   - production's 429 count and item 3's counts for sessions 3–5, which are the owner's to read or to waive.
