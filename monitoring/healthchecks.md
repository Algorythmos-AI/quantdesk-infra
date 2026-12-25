# Dead-man checks (healthchecks.io)

Off the VM, so a dead host, a dead Docker daemon or a dead gateway still pages. A new healthchecks.io account and
project ("quantdesk"), never the paper production's. Its alerts go to the owner's Telegram through healthchecks.io's
own Telegram integration (set up in its web UI; not the QuantDesk paging bot of
[../docs/runbooks/telegram-paging.md](../docs/runbooks/telegram-paging.md)), never to production's channels. The
URGENT checks are to ring Pushover at emergency priority as well
([D-031](../docs/decisions/D-031-second-pager.md)): that integration is set by the owner in healthchecks.io's web UI,
and it is not in place until the owner does so ("Owner steps" below). Until then every check reaches Telegram only.

The QuantDesk account was created on 2026-11-29 on a **second address of the owner's, not the address production's
account uses**. The address is private and is not written in this repository: it is in the owner's password manager
(entry "healthchecks.io quantdesk") and in the owner's agent notes. Anyone signed in to healthchecks.io who does not
see the `quantdesk` project is in the wrong account.

## The ping contract

- **Who pings.** Host helpers ping directly (`qd_hc` in `bin/qd-lib.sh`). Apps ping with core's `HealthChecks`
  through the proxy (execution, market-data and api have `hc-ping.com` in their allowlist). The engines and
  research have no egress and send nothing themselves: for a job that cannot ping, its systemd unit does, from the
  host (`bin/qd-hc-ping`, the `PINGS` table in `bin/qd-render-units`).
- **URL.** `https://hc-ping.com/<ping key>/<slug>` for success, `…/<slug>/fail` for a failure or a refusal,
  `…/<slug>/start` optionally at the start of a long run. The ping key is a secret (`qd-hc-ping-key`); it goes to
  curl in a config on stdin, never on a command line or in a log.
- **Body.** At most `exit <code>` or a fixed word. Never a symbol, price, quantity, account number or host name.
- **Never blocks.** 5-second timeout, errors ignored; a job never fails because healthchecks.io is down.
- **Slugs are lower-case `qd-…`** and are created by the owner exactly as below. Schedules use the Cron kind, time
  zone **America/New_York**. A grace covers the latest normal ping, early closes included.

## The plan's limit: 20 checks

The `quantdesk` project is on healthchecks.io's free plan, which holds **20 checks**; the table below names 25: 23, and
the two of 2026-12-26 that are not created yet (below). The owner decided on 2026-12-20 to stay on the free plan and to
leave these three out, because something else tells the owner when each job fails. Their jobs run as before: a ping to a
check that does not exist is ignored.

| Left out | What still tells the owner |
|---|---|
| `qd-execution-pager-check` | arming refuses `PAGER_UNVERIFIED` until a check passes; a crash or timeout pages through `qd-alert@` |
| `qd-api-health-digest` | a digest that cannot be built fails its unit, and `qd-alert@` pages; the api and Postgres have their own live checks |
| `qd-market-data-prune` | a failed or timed-out prune pages through `qd-alert@`; `qd-disk` pages when space runs low |

**What is lost:** for these three, a job that never starts is silent. The project is then full.

**Two more come beside the 20** (owner decision, 2026-12-26): `qd-trade-open` and the automatic arming's. No existing job
loses its check for them, `qd-drill` included, so room is made first. How is the owner's choice (proposed: a
plan that holds at least 22 checks; the first paid plan may hold only 20 too):
[../docs/runbooks/quiet-hours.md](../docs/runbooks/quiet-hours.md), part A, step 1.

## The checks

Only slugs something pings, or that a release about to be deployed will ping, are created. Read from the code at the
final heads (2026-11-29; market-data's three from `ec1c2d2`, 2026-12-05; `qd-market-data-prune` from PR #17 `3122f46`, at 22:30 from PR #21, merged as `a9babe8`, 2026-12-09;
`qd-api-health-digest` from quantdesk-api `0e605a7`, and the fit rule and the desk watch from the open pull requests
[execution #41](https://github.com/Algorythmos-AI/quantdesk-execution/pull/41) at `3455d86` and
[api #30](https://github.com/Algorythmos-AI/quantdesk-api/pull/30) at `0a8e030`, 2026-12-18).

| Slug | Who pings (where) | Schedule (Cron, NY) | Grace | A page means |
|---|---|---|---|---|
| `qd-execution` | execution, once a minute (`quantdesk-execution` `jobs.HC_SLUG`). Today: a success ping while its journal is healthy, nothing otherwise. **Once execution #41 is released:** the fit rule below, a success ping while fit and `/fail` with one reason word while not | period 1 min (Simple) | 1 min today; **2 min once #41 is released** | **the gateway went silent or its journal is unhealthy: paged within 2 minutes (3 once the grace is 2).** Once #41 is released, also: armed or holding and not fit to manage positions; the reason word is the last ping's body, on the check's page in healthchecks.io. The broker-side stops are the backstop; see kill-and-flatten.md |
| `qd-api-audit-anchor` | api's `audit-anchor` job (`/fail` on a broken chain) | `50 16 * * 1-5` | 30 min | the control audit chain was not verified and anchored |
| `qd-api-health-digest` (**left out**, see "The plan's limit": the job runs, its pings are ignored) | api's `health-digest` job: a success ping every time the digest is built, whatever it found (`quantdesk-api` `jobs.run_digest`). It never sends `/fail`: a degraded desk is told by the digest's own priority-4 page. A digest that cannot be built exits non-zero and pings nothing, so this check pages after its grace and `qd-alert@` pages the unit | `0 7 * * 1-5` | 30 min | the morning digest did not run or could not be built. It never means a service was found down: the digest's own page says that |
| `qd-api-desk-watch` | **once api #30 is released:** the api's desk watch, a thread in `serve`, every 60 s, all week: success while the desk is not watched or is fine, `/fail` with `SNAPSHOT_STALE`, `POSITION_UNPROTECTED` or `DB_UNREADABLE` (below). **Create it before deploying the api release that carries #30**: a ping to a slug not yet created is refused and nothing pages | period 1 min (Simple) | 2 min | **armed or holding, and execution's snapshots have stopped reaching the api, or a position has had no stop at the broker for over 60 s in the session**; or the api cannot read its database |
| `qd-api-clone-heartbeat` | **once api #30 is released:** the same watcher: success outside its window, `/fail` with `HEARTBEAT_STALE` or `DB_UNREADABLE` (below). **Create it with the one above** | period 1 min (Simple) | 2 min | **options_clone is armed or holding in the session and its heartbeat is lost** (over 30 s old, missing, or its snapshot over 120 s old) |
| `qd-api-page-lost` | **once [api #34](https://github.com/Algorythmos-AI/quantdesk-api/pull/34) is released:** the same watcher, every 60 s, all week, whether or not the desk is watched: `/fail` with `PAGE_LOST` while the api holds a record of a priority-5 page it could not deliver, `/fail` with `PAGER_UNAVAILABLE` while it cannot build its pager, success (`none_lost`) otherwise (below). **Create it before deploying the api release that carries #34** | period 1 min (Simple) | 2 min | **a priority-5 page (an engine's, relayed by the api, or the api's own) reached neither Pushover nor Telegram.** It stays down until the owner clears it on the host: it never heals by itself |
| `qd-anchor` | `qd-anchor` (host) | `*/15 9-16 * * 1-5` | 20 min | journals not anchored off the host |
| `qd-market-data-live` | `qd-md-live` (host), every 5 min 04:00–19:55: `GET /health` on market-data's address; 200 (`ok` or `degraded`) pings, a 503 or no answer pings `/fail` and the unit fails; on a 200 it also adds up `tape/dropped/*.json` and pages "market-data is dropping tape rows" itself when the total has grown (at most hourly; the ping and the unit stay a success) (market-data's own `liveness-ping` job of `ec1c2d2` would do the same from inside, but is not rendered: one fixed job address, `docs/runbooks/p2-record.md` defect 2) | `*/5 4-19 * * 1-5` | 10 min | **market-data is not answering `/health`, or the job that asks cannot run: no data, so no entries.** The 60 s heartbeat to the api shows the same on the console; this one is off the host |
| `qd-market-data-probe` | the `entitlement-probe` job at 06:30 (`/fail` with the exit code when SIP or OPRA did not answer 200) | `30 6 * * 1-5` | 15 min (the job's timeout is 300 s) | the pre-session entitlement check did not run or failed: market-data serves nothing until a probe passes |
| `qd-market-data-archive` | the `tape-archive` job at 17:00 (`/fail` with the exit code when a session's upload or verify failed) | `0 17 * * 1-5` | 125 min (the job's timeout is 7200 s and it pings only when it ends). **Owner step: raise the grace from 35 to 125 min in healthchecks.io before `qd-install-units` renders the 7200 s unit**, or a run longer than 35 min pages at 17:35 | the day's tape did not reach R2 verified; the next run seals and uploads what is still due |
| `qd-market-data-prune` | the `tape-prune` job (`prune --delete`) at 22:30, with its exit code (`/fail` on exit 1, a session past retention that could not be proven against its upload receipt and R2 and so was kept, or exit 2, a refusal: `TAPE_LOCKED`, a retention or bucket setting not valid). A listing by hand (`prune` without `--delete`) never pings. **Create it only after the market-data release that carries PR #17 is deployed and `sudo qd-install-units` has rendered `qd-market-data-tape-prune.timer`** | `30 22 * * 1-5` | 35 min (the job's timeout is 1800 s) | the local tape was not pruned: sessions past retention stay on the data disk. Nothing is lost (a session is deleted only against a verified receipt and R2); watch `qd-disk` |
| `qd-api-live` | `qd-stack-live` (host), every 5 min, all week: Docker's health for the api container; `running/healthy` pings; `starting`, a first bad read, and a round during a deploy or rollback send nothing; a second bad read in a row (or no container twice) pings `/fail` and the unit fails, which pages through `qd-alert@` as well | period 5 min (Simple) | 10 min | **the api is not healthy, or the host or Docker is gone.** No sign-in, no kill from the console: `sudo qd-kill` on the host still works |
| `qd-console-live` | `qd-stack-live`, the same for the console container | period 5 min (Simple) | 10 min | the console is not healthy |
| `qd-postgres-live` | `qd-stack-live`, the same for Postgres (`pg_isready`) | period 5 min (Simple) | 10 min | **Postgres is not accepting connections**: the api and execution cannot write |
| `qd-tunnel-live` | `qd-stack-live`, the same for cloudflared (its own readiness: a connection to the edge is up) | period 5 min (Simple) | 10 min | the tunnel is down: the console is not reachable from outside. This is not a request from outside through the tunnel (see "Wanted" below) |
| `qd-options-clone-session` | `qd-clone-turnup` (host) at 09:30 and 16:30, from what the bot wrote in its journal (and at 13:30: the end of a half day; on a full day only whether a bot that reported in still runs): a success ping when the bot's line is there or the day is closed; `/fail` with every page, so it is never green while the bot is absent (the same fault then rings twice: the page, and this check). **Until the release that carries `qd-clone-turnup` is installed**, the session's unit pings it when the job starts, on `0 9 * * 1-5`: change the schedule in healthchecks.io the same evening as `qd-install-units`, or it rings at 09:10 the next morning. **Before that install**, `sudo qd-status` must show Pushover `configured`, and this check must have the Pushover integration ("Owner steps", item 4): without them neither the page nor `/fail` can wake the owner | `30 9,16 * * 1-5` | 10 min | **the options bot is absent, or nobody checked** (the host is down, the timer is off, the check crashed): `journalctl -u qd-clone-turnup` and `journalctl -u qd-options-clone-session` |
| `qd-execution-expiry-sweep` | the unit `qd-execution-expiry-sweep.service` when a run ends (`ExecStopPost`): success by systemd's result, `/fail` otherwise. **Create it only when `jobs/parked/execution.yaml` is moved out of `parked/`** | `55 11,14 * * 1-5` | 10 min (the job's timeout is 120 s) | **an expiry sweep did not run or failed**: see expiry-day in kill-and-flatten.md |
| `qd-execution-eod-reconcile` | the unit `qd-execution-eod-reconcile.service` when the run ends, the same way. **Create it with the one above** | `45 16 * * 1-5` | 20 min (the job's timeout is 600 s) | the end-of-day reconcile did not run or failed |
| `qd-execution-pager-check` | the unit `qd-execution-pager-check.service` when a run ends (`ExecStopPost`, `qd-hc-ping … exit`): success only when execution's `pager-check` job exited 0 (Pushover and Telegram each accepted one quiet test), `/fail` otherwise. Exit 3 (a channel refused, was unreachable or is not configured) is the unit's `SuccessExitStatus`: the unit does not fail, so `qd-alert@` does not page, and this check is the only alert. Exit 1 (the verdict could not be written), a crash or a timeout fails the unit, and `qd-alert@` pages it as for every `qd-execution…` unit. **Create it only when `jobs/parked/execution.yaml` is moved out of `parked/`, with an execution release that has the job (A9)** | `5 9 * * 1-5` | 15 min (the job's timeout is 120 s) | **this morning's pager check failed or did not run: no arming today** (execution refuses `PAGER_UNVERIFIED` until a check passes; run it again by hand once the channel is fixed: `sudo systemctl start qd-execution-pager-check.service`). WARN, Telegram only: the check never rings at 01:05 Sydney (decision 4). Without a Pushover pair the check can never pass, so this WARN comes every weekday until the pair is set |
| `qd-backup` | `qd-backup` (host) | `30 19 * * *` | 2 h | the nightly backup did not finish |
| `qd-restore-test` | `qd-restore-test` (host) | `0 12 * * 6` | 3 h | the backups could not be read back: fix before the next session |
| `qd-disk` | `qd-disk-check` (host), every 15 min: the free space of the filesystem that holds `/srv/quantdesk`; 15 GiB (`QD_DISK_MIN_GB`, in GiB) or more pings, less (or a `df` that cannot be read) pings `/fail` and the unit fails, which pages through `qd-alert@` | period 15 min (Simple) | 20 min | **under 15 GiB free on the data disk, or the check cannot run.** `sudo qd-status` shows the free space and the size of the market-data tape; [../docs/runbooks/incident.md](../docs/runbooks/incident.md), "disk low" |
| `qd-trade-open` (**not created yet**: the owner's step, [../docs/runbooks/quiet-hours.md](../docs/runbooks/quiet-hours.md) part A: an additional check, once there is room) | `qd-trade-watch` (host), twice a minute, all week: `/start` while a trade is open or it cannot be told and the order service is alive and can speak; a success ping once flat, then hourly; nothing when the order service is dead, cannot speak or is in a restart loop, and not flat | period 365 days (Simple): silence while flat never pages | 5 min, counted from the last `/start` | **a trade is open and the server or the order service went silent** |
| the automatic arming's (**not created yet**: the owner chooses the name and writes it into `/etc/quantdesk/auto-arm`, [../docs/runbooks/auto-arm.md](../docs/runbooks/auto-arm.md): an additional check, once there is room) | `qd-auto-arm` (host), when the night ends: a success ping when it armed, when the day has no session, and when "did not arm" was told and accepted; `/fail` when it is not known whether it armed, when a message was not accepted, or when the run ended without an outcome | `40 9 * * 1-5` | 25 min | the night's automatic arming did not run, or its message did not go out |
| `qd-drill` | the owner, by hand | period 1 min (Simple) | 1 min | the P1 drill ("the dead-man page fires"); paused afterwards |

### `qd-execution`: the fit rule (once execution #41 is released)

Read from `quantdesk-execution` `jobs.fit_ping` and `Gateway.fitness` at `3455d86`; its `docs/kill-states.md` has the
full text. Until #41 is released, the row above ("Today") is what runs.

- **Watching** is armed, or holding: a trade of the desk holds a position, the last broker view shows a position of
  any size, or reconcile has confirmed a position finding. Not watching (disarmed and flat, as on a weekend): a success
  ping while the journal is healthy, else nothing, as today. A quiet weekend never pages.
- **Watching, in the session:** fit when every condition holds. The first that fails, in this fixed order, is the
  reason word: `JOURNAL_FAILURE`, `LEASE_NOT_HELD`, `BROKER_VIEW_STALE` (account view over 30 s old),
  `RECONCILE_MISMATCH` (a confirmed position finding), `BROKER_CLOCK_STALE` (no good broker clock read in 90 s),
  `CALENDAR_NOT_COVERED`, `TRADE_STREAM_DOWN` (down for 300 s or more), `UNPROTECTED_LATCH`, `POSITION_UNPROTECTED`
  (a held position with no stop resting at the broker for all of it, past its 2-poll latch), `ENTITLEMENT_LOST`,
  `PAGE_LOST`, `PAGER_UNAVAILABLE`. A fit that cannot be worked out is `FIT_UNREADABLE`.
- **Watching, outside the regular session** (today's close has passed, or the calendar shows no session today or one
  not yet open; a day that cannot be told gets the full rule): only the first four are asked, journal, lease, broker
  view and reconcile. Holding after today's close does not by itself fail the check; it is paged once per New York day
  as `OVERNIGHT_HOLD` at priority 4 (held in memory, so a restart the same day pages it again).
- **Failing** starts once 2 of the last 3 ticks were unfit, and sends `/fail` every tick with the tick's word (the last
  word on a fit tick) until 2 fit ticks in a row; then a success ping resolves the check. A first unfit tick, and a
  tick on which the gateway's lock is busy for over 5 s, send nothing at all. The body is the word only.
- The ping only reports. It never disarms, flattens, cancels, or changes a latch or `entries_off`.

These words are not execution pages: each is the body of a `/fail` ping, read on the `qd-execution` check's page in healthchecks.io (its last pings). Several share a
name with an execution page code (`BROKER_VIEW_STALE`, `ENTITLEMENT_LOST`, `RECONCILE_MISMATCH`), which arrives on its
own as `execution: <code>`.

### The desk watch: `qd-api-desk-watch` and `qd-api-clone-heartbeat` (once api #30 is released)

Read from `quantdesk-api` `desk_watch.py` and its README ("Desk watch") at `0a8e030`. The watcher only reads: it writes
no row and never arms, disarms or kills. It pings both checks every minute, all week, with the ping key the api
already holds; the body is one fixed word.

| Check | `/fail` word | When |
|---|---|---|
| `qd-api-desk-watch` | `SNAPSHOT_STALE` | the desk is watched (an account armed by the api's own arm record, not the snapshot's flag, or its newest snapshot holds a position) and that account's newest snapshot is over 120 s old, or there is none. At any hour |
| | `POSITION_UNPROTECTED` | watched, and **inside the regular session only** (from market-data's calendar; Monday to Friday 09:30-16:00 New York when it cannot say): a position an engine lists has shown no stop at the broker in at least two snapshots in a row, for over 60 s (counted from the open at the earliest). After the close a hold needs only fresh snapshots; execution pages that hold itself |
| `qd-api-clone-heartbeat` | `HEARTBEAT_STALE` | on a session day from 09:25 New York to the close, while options_clone is armed or holding: its heartbeat age is missing or over 30 s, the newest snapshot does not list it, or that snapshot is over 120 s old |
| both | `DB_UNREADABLE` | the api cannot read its database (a 5 s limit on each read) |

### `qd-api-page-lost` (once api #34 is released)

The api records every priority-5 page it could not deliver in `/srv/quantdesk/api/page-lost.json` (UTC times and a count, never the page's text). That covers an engine's page answered 503 `PAGE_LOST` by the relay, a loss the flush thread finds, and a loss found by a job (anchor, digest). The same watcher pings `/fail PAGE_LOST` while that record exists, and also when a loss could not be written or the api's data folder cannot be read or written (fail closed). Because the record is a file, the check is judged even when the database is down.

The page that was lost went to Pushover and Telegram, so **this check must reach the owner some other way**. See "Integrations" below.

It never heals by itself. Once you know what the lost page meant to say (the engine's journal, the broker), clear it on the host:

```bash
sudo qd-job api clear-page-lost job clear-page-lost                       # prints count, first_at, last_at; clears nothing
sudo qd-job api clear-page-lost job clear-page-lost --through <last_at>   # clears it only if <last_at> is still the record's
```

`<last_at>` is copied exactly as the first command prints it, in the form `2026-12-19T14:30:05.123456Z`. The api writes and accepts only that `Z` form, because `qd-job` refuses an argument with a `+`. A loss recorded after you looked changes `last_at`, so the clear is refused and prints the new count and `last_at`. For a record that cannot be read, use `--through UNREADABLE`. The check recovers within two minutes.

With no loss on record, the same check fails `PAGER_UNAVAILABLE` while the api cannot build its pager (a bad Telegram pair): no page can be sent at all. A priority-5 page relayed then is recorded as a loss. Every api process also shows `page_record` down on its own `/health` (the console's Operations page) while a loss is held.

A check fails once 2 of its last 3 ticks were bad; a first bad tick sends nothing, never a success. Not watched, or
outside its window, a check pings success. A broker position that no engine lists makes the desk watched but is not
judged for protection here: execution's reconcile owns it (`UNKNOWN_POSITION`). A watcher that stops, or an api
process that dies, sends nothing, so both checks page after their grace.

### Integrations: which checks ring Pushover

**Since the owner's decision of 2026-12-25 only `qd-trade-open` keeps Pushover, beside the paused `qd-drill`** (it rings
only in the owner's drill), and `qd-api-desk-watch` until
the lead says otherwise ([../docs/runbooks/quiet-hours.md](../docs/runbooks/quiet-hours.md), "Later"; it says `POSITION_UNPROTECTED`, and `SNAPSHOT_STALE` while a trade is
held; it also fails while armed and flat, which is no danger). With a trade open and the order service silent or dead,
the host pages 300 to 330 s after its last life sign (30 to 60 s after it can no longer be read at all) and `qd-trade-open` rings at most 360 s after it; one that lives but
sees no broker and cannot send its alarms (the egress proxy is dead) is treated alike, within 400 s; with the whole
server dead it rings at most 300 s later, and healthchecks.io's own delay comes on top. Not covered: the whole server dead within 30 s of the first order after being
flat, and `POSITION_UNPROTECTED`, which is the order service's own alarm
([../docs/runbooks/quiet-hours.md](../docs/runbooks/quiet-hours.md), "When it rings"). Every other check goes to Telegram and
email ([../docs/runbooks/quiet-hours.md](../docs/runbooks/quiet-hours.md), part A, not done yet). The table below is what
holds until then, and what "Owner steps" 4 sets up.

Tier as in [../docs/runbooks/alert-tiers.md](../docs/runbooks/alert-tiers.md). Pushover is attached by the owner
("Owner steps" below); until then every row reaches Telegram only.

| Check | Tier | Integrations |
|---|---|---|
| `qd-execution`, `qd-api-desk-watch`, `qd-api-clone-heartbeat` (the last two once created for api #30) | URGENT | Pushover at emergency priority, and Telegram |
| `qd-api-page-lost` (once created for api #34) | URGENT | **a channel other than Pushover and Telegram**, such as healthchecks.io's email or SMS (or a phone call) integration. Pushover and Telegram may be attached as well, but they are the channels whose loss this check reports, so they cannot be the only ones |
| `qd-market-data-live`, `qd-anchor`, `qd-postgres-live` | URGENT | Pushover at emergency priority, and Telegram |
| `qd-options-clone-session`, `qd-execution-expiry-sweep`, `qd-execution-eod-reconcile` (once their jobs leave `jobs/parked/` and the checks are created) | URGENT | Pushover at emergency priority, and Telegram |
| `qd-drill` | none (the owner's drill) | Pushover at emergency priority, and Telegram, so that the drill proves the emergency path |
| every other check above | WARN | Telegram only |

### Wanted or planned, but nothing pings them yet (do not create them until the named release sends the ping)

| Wanted check | Why | Who must add the ping |
|---|---|---|
| gap-hunter's `session` job | a session that never started is silent: the engine is jobs-only and has no egress. It needs a check of what it wrote, as `qd-clone-turnup` does for options-clone, not a ping when its job starts | **quantdesk-infra**, when `jobs/parked/gap-hunter.yaml` leaves `parked/` |
| a request from outside through the tunnel to the console | `qd-tunnel-live` reads cloudflared's own readiness on the host; a broken route, certificate or access rule at the edge keeps it green | a probe that runs off the host (nothing in these repositories does) |

The two api rows that stood here ("a session that started but stopped trading" and "a check of the gateway that the
gateway cannot keep green itself") are `qd-api-clone-heartbeat` and `qd-api-desk-watch` above.

Unit failures of every rendered job still page through `qd-alert@` (systemd `OnFailure`), so a job that crashes or
times out is never silent; the table above is about jobs that never start or a host that is gone. One job is started
again after a failure, options-clone's `session` (`RESTART` in `bin/qd-render-units`: 10 s apart, at most 3 starts in
8 hours, so 3 a session, never after exit 2 or 3); each of its failed runs pages at once ("stopped early"), and the unit's failure
pages when systemd gives up.

## Owner steps: the fit rule, the desk watch and Pushover

Each in healthchecks.io's web UI, in the `quantdesk` project. No step here reads, prints or types the ping key.

1. **Before deploying the api release that carries api #30:** create `qd-api-desk-watch` and
   `qd-api-clone-heartbeat`, exactly these slugs, kind Simple, period 1 min, grace 2 min. You should see both in the
   project with no ping yet; after the deploy, both show a ping each minute.
2. **Before deploying the api release that carries api #34:** create `qd-api-page-lost`, exactly this slug, kind
   Simple, period 1 min, grace 2 min. Attach an integration that is **not** Pushover or Telegram (healthchecks.io's
   email or SMS, or a phone call), because a lost page means those two just failed. Send it a test from
   healthchecks.io and confirm that it arrives on that channel. After the deploy, it shows a `none_lost` ping each
   minute.
3. **`qd-execution`:** confirm it is Simple, period 1 min, grace 1 min. **When you deploy execution #41, raise the
   grace to 2 min** in the same window. Under #41 a single unfit tick, or a tick where the gateway lock is busy for more
   than 5 s, sends no ping at all; with a 1-minute grace the next ping then lands right on the deadline and can ring the
   emergency channel for nothing. A 2-minute grace absorbs one silent tick; a dead gateway still pages within 3 minutes.
4. **Pushover at emergency priority** (once Pushover is set up for D-031): add a Pushover integration at emergency
   priority and attach it to every URGENT row of "Integrations" above, and to `qd-drill`. Keep Telegram attached to
   each. You should see both integrations on each of those checks, and Telegram alone on the WARN checks.
5. **Around host work** ([D-031](../docs/decisions/D-031-second-pager.md), item 8): pause the URGENT checks before a
   deploy or `qd-install-units`, and resume them afterwards, so a planned gap in the pings does not ring the emergency
   channel. A resumed check says nothing until its first ping, so a job that never starts would stay silent: after resuming
   one, run `sudo qd-hc-ping <check>` once on the host and see it turn green.
6. **End-to-end test, with the iPhone on silent and in Sleep focus:** run the dead-man drill of
   [../docs/runbooks/owner-p1-checklist.md](../docs/runbooks/owner-p1-checklist.md) ("The dead-man page fires") on
   `qd-drill`: unpause it, ping it once, then stop pinging. When it goes down the phone must ring through silent and
   Sleep, and keep ringing until you acknowledge it in Pushover; Telegram shows the alert too. Pause `qd-drill`
   again, and write the date and result in [../docs/runbooks/p5-record.md](../docs/runbooks/p5-record.md). A stopped
   ping that does not ring is a failed test: do not arm until it rings.

## What the owner does when one pages

Open `sudo qd-status` on the host (IAP SSH), then the unit's journal or the container's log
(`docker compose -p qd-<app> logs --since 30m`). For anything involving open positions, start at
[../docs/runbooks/kill-and-flatten.md](../docs/runbooks/kill-and-flatten.md); otherwise
[../docs/runbooks/incident.md](../docs/runbooks/incident.md).
