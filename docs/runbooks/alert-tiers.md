# Alert tiers

Every page has one tier and one first action for the owner. The tier is the first word after `QuantDesk` in the
page ([telegram-paging.md](telegram-paging.md)); the helpers set it with the priority they pass to `qd_page`
(`bin/qd-lib.sh`), and the apps with the priority they pass to core's pager (`quantdesk_core.alerts`).

| Tier | Word in the page (priority) | Reaches the owner as | Means | Answer within |
|---|---|---|---|---|
| **URGENT** | `URGENT` (5) | Pushover at emergency priority (repeats until acknowledged) and Telegram, with sound | money, protection or the gateway may be affected now | minutes, at any hour of a session |
| **WARN** | `ALERT` (4), `NOTICE` (3) | `ALERT`: Pushover at high priority and Telegram, with sound; `NOTICE`: Telegram, with sound | something failed or was refused; the desk protected itself or nothing is at risk yet | before the next session |
| **INFO** | `INFO` (1-2) | Telegram, silent; the 07:00 health digest | a summary, a notice or a "cleared"; nothing failed | when convenient |

**Routing: the standard and today ([D-031](../decisions/D-031-second-pager.md)).** The operations standard is: URGENT
reaches the phone so that it is heard at any hour, WARN goes to Telegram, INFO goes to the daily digest. Since D-031
(2026-12-18) Pushover sits beside Telegram, routed by priority in one table, the same in core's pager and in the host's
`qd_page`:

| Priority | Word | Telegram | Pushover |
|---|---|---|---|
| 5 | URGENT | yes | emergency priority (2): repeats every 60 s for up to 50 minutes until acknowledged, through silent and Focus modes |
| 4 | ALERT | yes | high priority (1) |
| 3 and below | NOTICE, INFO | yes (INFO silent) | no |

A priority-5 page counts as delivered when either channel took it; each channel has its own spool and dedupe; when one
channel fails and the other works, the working one carries "Pushover did not accept a page" or "Telegram did not accept
a page" (once a New York day per failed channel). **Pushover applies only where it is configured and the code that
routes to it is released and deployed**: the host's `qd_page` and an app's pager use Pushover only when both Pushover
secrets hold a value. While a secret has no value (its file holds the absent marker), or on a host or app release that
predates D-031, every page goes to Telegram alone, as before: URGENT and WARN then differ only in the word, and URGENT
is heard only if Telegram is allowed in every Focus mode ([telegram-paging.md](telegram-paging.md)). `sudo qd-status`,
section "paging", shows whether Pushover is configured on the host (never a value). INFO is sent at once but silently,
and the 07:00 digest (the api's `health-digest` job) summarises service health, not the INFO pages of the day; folding
INFO into the digest is still an owner decision (the last section).

**Quiet hours (owner decision, 2026-12-25; [quiet-hours.md](quiet-hours.md)).** The tier says how serious a page is; it no
longer says alone whether the phone makes a sound. In the owner's quiet hours a page goes out as the tables say, but
**without sound on both channels** (Pushover priority -1, Telegram `disable_notification`), unless it is danger: a trade
is open, or it cannot be told, and the system cannot protect or close it. The setting is one owner-written file, the
same for the host and the apps; missing or unreadable, everything rings. For the host, danger is only the order service
being down while a trade is open or not known; those rows say **rings at night** below. Which pages of an app ring is in
that app's repository, and holds from the release that knows the setting: until then an app's page rings as before.

A dead-man alert from healthchecks.io ([../../monitoring/healthchecks.md](../../monitoring/healthchecks.md)) does not
carry these words: it is sent by healthchecks.io's own Telegram integration and names the check. Its tier is in the
second table.

Rules that hold for every page: fixed words only (no symbol, price, quantity, account number or host name); one
page per failing unit per hour on the host, and once per code per New York day in the apps; a page that cannot be
sent never fails its caller on the host. In the apps a priority-5 page that can be neither sent nor spooled is lost:
execution then turns entries off (`PAGE_LOST`) and market-data serves nothing (`PAGE_LOST`, a 503) until a page goes
through again. Once [execution #39](https://github.com/Algorythmos-AI/quantdesk-execution/pull/39) is released,
execution instead keeps entries off after a lost priority-5 page until the next New York day, across restarts, and a
gateway with no pager at all keeps entries off with `PAGER_UNAVAILABLE` for as long as that lasts; exits, stops and
flattening never read either code. `PAGE_LOST` and `PAGER_UNAVAILABLE` are states, not pages: no page can say them.

**Where the codes come from.** Every code below was read from the code, not from a document, at these heads of
`integration` (2026-12-09): this repository; quantdesk-execution `120e666`; quantdesk-market-data `af8378b`;
quantdesk-api `474f132`; quantdesk-core `35c2099` (it sends no page of its own: it delivers, spools and dedupes the
others'). When an app adds, removes or re-prioritises a page, its row changes here in the same release.

## Pages sent by the host

| Page (title) | Sent by | Tier | The one first action |
|---|---|---|---|
| `qd-execution… failed` (any execution job or unit; `qd-execution-arm-window-check` is skipped, and pages nothing, on a day market-data's calendar confirms has no session: `qd-session-today`, its ExecCondition) | `qd-alert@` | URGENT | Alpaca app: positions and their stops; then [incident.md](incident.md) |
| `qd-options-clone-session failed`, `qd-options-clone-exits failed` (the exits-only unit started by hand) | `qd-alert@` | URGENT | no bot runs and systemd will not start it again. Alpaca app: any open position and its stop; then [incident.md](incident.md), "session started again" |
| `qd-firewall failed` | `qd-alert@` | URGENT | Docker does not start without it: `journalctl -u qd-firewall`, then [reboot.md](reboot.md), section 5 |
| `qd-clock-check failed` | `qd-alert@` | URGENT | `chronyc tracking` and `chronyc sources`; do not arm until the offset is under 100 ms |
| `qd-anchor failed` | `qd-alert@` | URGENT | `journalctl -u qd-anchor`; fix before the next session ([backup-restore.md](backup-restore.md)) |
| `options bot has not turned up` | `qd-clone-turnup`, 09:30 New York | URGENT | `journalctl -u qd-options-clone-session`: the bot's journal has no `armed` line today. It tries until 09:58; first entries are at 10:00 |
| `options bot reported in, then stopped` | `qd-clone-turnup`, 09:30 and 13:30 | URGENT | Alpaca app: any open position and its stop; then `journalctl -u qd-options-clone-session` |
| `options bot did not finish its day` | `qd-clone-turnup`, 16:30 (13:30 on a half day, and again at 16:30) | URGENT | Alpaca app: any open position and its stop; then `journalctl -u qd-options-clone-session` |
| `options bot may have left a trade open` | `qd-clone-turnup`, 16:30 (13:30 on a half day) | URGENT | Alpaca app: is the position open, and does it have its stop? The bot has ended and manages nothing; it had a trade open, or could not tell |
| `options bot check could not run` (the journal or the New York time cannot be read), `qd-clone-turnup failed` | `qd-clone-turnup`, `qd-alert@` | URGENT | `journalctl -u qd-clone-turnup` and `journalctl -u qd-options-clone-session`: is the bot up? |
| `the order service is down and a trade may be open`, `the order service starts again and again and a trade may be open`, `the order service cannot be heard and a trade may be open` | `qd-trade-watch`, once an hour: after 5 minutes without a life sign or at the second look that finds none it can read; at the third start within 10 minutes; after 5 minutes without the broker and without a way out for its alarms | URGENT, **rings at night** | Alpaca app: is a position open, and does it have its stop? Look only: [kill-and-flatten.md](kill-and-flatten.md), "The hand rule" |
| `<app> is down: deploy and rollback both failed` | `qd-deploy` | URGENT; for execution **rings at night** unless flat | `sudo qd-status`; anything open at the broker: [kill-and-flatten.md](kill-and-flatten.md) |
| `<app> is down: rollback failed` | `qd-rollback` | URGENT; for execution **rings at night** unless flat | the same |
| `base services unhealthy after deploy` | `qd-deploy base` | URGENT | `sudo qd-status`, section "base services" |
| `<app>: deploy stopped part-way`, `<app>: rollback stopped part-way` | `qd-deploy`, `qd-rollback` (record `aborted`) | URGENT; for execution **rings at night** unless flat | `sudo qd-status`, then `/srv/quantdesk/deploy/switch.log`; [rollback-drill.md](rollback-drill.md) |
| `<app> is down: rollback step-down failed` | `qd-rollback api` | URGENT | `sudo qd-up`; [rollback-drill.md](rollback-drill.md), api section |
| `market-data is dropping tape rows` | `qd-md-live` (at most hourly) | WARN | market-data is up but the session's tape is not complete: `journalctl -u qd-md-live` names how many rows; then market-data's `/health` tape check and `docker stats` for its CPU |
| `market-data dropped counts unreadable` | `qd-md-live` (once per file) | WARN | `journalctl -u qd-md-live` names the file under market-data's `tape/dropped/`; it counts at its last good figure until it reads again |
| any other `qd-… failed`: the rendered jobs (`qd-api-audit-anchor`, `qd-api-health-digest`, `qd-api-jwks-refresh`, `qd-market-data-entitlement-probe`, `qd-market-data-tape-archive`, `qd-market-data-tape-prune`), `qd-backup`, `qd-restore-test`, `qd-secrets`, `qd-md-live`, `qd-stack-live`, `qd-disk-check`, `qd-deploy-notify` | `qd-alert@` | WARN | `journalctl -u <unit>` and `sudo qd-status`; the row for that page in [incident.md](incident.md) |
| `qd-… stopped early` (only a job started again after a failure: today `qd-options-clone-session`, once rendered) | `qd-alert --stopped` | WARN | [incident.md](incident.md), "session started again" |
| `qd-report failed` | `qd-alert@` | WARN | `journalctl -u qd-report` says `a secret's value is in ...`: a secret is in the host's logs or a journal, do not wait. Without that line the run was stopped or was too slow, and nothing leaked. No report was sent either way: [host-report.md](host-report.md), "When no report comes" |
| `deploy of <app> rolled back` | `qd-deploy` | WARN | nothing now: the previous image runs. Read the deploy record before trying again |
| `first deploy of <app> failed` | `qd-deploy` | WARN; for execution **rings at night** unless flat | the app is stopped and has no release: read the container's log, deploy a fixed digest |
| `rollback of <app> failed` | `qd-rollback` | WARN | the image from before the rollback runs again; [rollback-drill.md](rollback-drill.md), "What a failure looks like" |
| `rollback of <app> refused` | `qd-rollback api` | WARN | the schema step-down failed and the current image runs again; [rollback-drill.md](rollback-drill.md), api section |
| `deploy window overridden` | `qd-deploy`, `qd-rollback`, `qd-install-units` | WARN | confirm it was you; name the reason code in the write-up ([incident-writeup.md](incident-writeup.md)) |
| `deploy of a build that is not the release` | `qd-deploy --allow-non-main` (execution, market-data, api) | WARN | confirm it was you; return to the `:main` digest at the next release |
| `Pushover did not accept a page`, `Telegram did not accept a page` (D-031 rule 4) | `qd_page_sure` (`qd-alert@`, `qd-deploy`, `qd-rollback`) and `qd-md-live`, on the channel that took the page, at most once a New York day per failed channel | WARN | until it is fixed, pages may reach you on one channel only. Check the provider (Pushover: app token and user key still valid; Telegram: the bot not blocked), then `sudo qd-status`, section "paging" |
| `secrets rendered after a failed try` | `qd-secrets-after` | WARN | `sudo qd-status`, then `sudo qd-up` ([reboot.md](reboot.md), section 5) |
| `automatic arming: did not arm` | `qd-auto-arm`, once a session, from 09:40 New York (NOTICE, Telegram only, no sound in the quiet hours) | WARN | read the reasons in it; nothing was armed. Expected every session morning until all of [auto-arm.md](auto-arm.md), "The install, in this order", is done, and on every half day after it |
| `automatic arming: armed` | `qd-auto-arm`, on a session it armed, at about 10:00 New York (INFO, Telegram only, never a sound) | INFO | nothing: the night armed by itself. It says what the last armed session's score was |
| `automatic arming: not known` | `qd-auto-arm`, once a session, by 10:03 New York (the same) | WARN | the console's Live page: is it armed? If that is not wanted, disarm there. Then the day's files, as the message says |
| `root kill state <n> set on the host` | `qd-kill` | WARN | confirm it was you; [kill-and-flatten.md](kill-and-flatten.md), "After any kill" |
| `root kill state <n> NOT set on the host` | `qd-kill` | WARN | the kill you asked for is not in force: read what the command said, use the console's kill; [kill-and-flatten.md](kill-and-flatten.md), section 2 |
| `root kill cleared on the host`, `an engine's kill cleared on the host` | `qd-kill` | WARN | confirm it was you; name it in the incident (no api audit row is written) |
| `deploy of <app> finished`, `rollback of <app> finished`, `deploy of base finished` | `qd-deploy`, `qd-rollback` | NOTICE | nothing: the session that started it ended and the run finished (best effort; a failure pages its own row) |
| `arm-window-check skipped: market closed today`, `pipeline-check-pre-open skipped: market closed today` | `qd-session-today` (the ExecCondition of `qd-execution-arm-window-check` and of `qd-options-clone-pipeline-check-pre-open`), once per skip | INFO | nothing: market-data's calendar has no session today and sessions on both sides; `journalctl -u <the unit>` has the covers, fetched_at and row counts. A skip on a day that should trade is an incident: the check did not run |
| `release ready` | `qd-deploy-notify` | INFO | run the `qd-deploy` lines it names, outside the window and disarmed, when you choose to |

## Dead-man checks (healthchecks.io)

Every check of [../../monitoring/healthchecks.md](../../monitoring/healthchecks.md), including the liveness checks
and job pings added with #57. A check added there gets its row here in the same pull request.

In the quiet hours only `qd-trade-open` may ring, and `qd-api-desk-watch` until `qd-trade-open` is live and has been
seen to ring (step C2 there): those keep Pushover, and so does `qd-drill`, which is paused and rings only in the
owner's drill. The others reach Telegram (that chat is
muted on the phone) and email. That is the owner's own step ([quiet-hours.md](quiet-hours.md), part A); until it is done
they ring as their tier says.

| Check | Tier | The one first action |
|---|---|---|
| `qd-trade-open` | URGENT, **rings at night** | the server or the order service has been silent for 5 to 6 minutes while a trade is open, or it cannot be told. Alpaca app: is the position there, and does it have its stop? Then [kill-and-flatten.md](kill-and-flatten.md), "The hand rule" |
| `qd-execution` | URGENT | Alpaca app: positions and their stops (the broker-side stops are the backstop); then the host. Once [execution #41](https://github.com/Algorythmos-AI/quantdesk-execution/pull/41) is released, read the reason word in healthchecks.io, the body of the check's last `/fail` ping: the first failing condition of the fit rule (`JOURNAL_FAILURE`, `LEASE_NOT_HELD`, `BROKER_VIEW_STALE`, `RECONCILE_MISMATCH`, `BROKER_CLOCK_STALE`, `CALENDAR_NOT_COVERED`, `TRADE_STREAM_DOWN`, `UNPROTECTED_LATCH`, `POSITION_UNPROTECTED`, `ENTITLEMENT_LOST`, `PAGE_LOST`, `PAGER_UNAVAILABLE`, or `FIT_UNREADABLE`): [../../monitoring/healthchecks.md](../../monitoring/healthchecks.md), "the fit rule" |
| `qd-api-desk-watch` (created for [api #30](https://github.com/Algorythmos-AI/quantdesk-api/pull/30)) | URGENT, **rings at night until `qd-trade-open` was seen to ring**, then Telegram and email only | the word is the body of the check's last `/fail` ping, in healthchecks.io. `SNAPSHOT_STALE`: execution's snapshots stopped reaching the api, so treat it as `qd-execution` above; `POSITION_UNPROTECTED`: Alpaca app, is the position protected? If not, [kill-and-flatten.md](kill-and-flatten.md) state 1 at least; `DB_UNREADABLE`: `sudo qd-status`, Postgres |
| `qd-api-page-lost` (created for [api #34](https://github.com/Algorythmos-AI/quantdesk-api/pull/34); reaches you by email or SMS from healthchecks.io, not Pushover or Telegram) | URGENT | a priority-5 page reached neither Pushover nor Telegram, so you may have missed an URGENT page. Alpaca app: positions and their stops; then each engine's journal and `sudo docker compose -p qd-platform logs --since 1h api` (`page_lost`) to see what was lost. Then fix the channel ("Pushover did not accept a page" above). `PAGER_UNAVAILABLE` (no loss yet): the api cannot build its pager, so no page can go out; `sudo qd-status`, section "paging". Clear a loss with `sudo qd-job api clear-page-lost job clear-page-lost --through <last_at>`, with `<last_at>` copied exactly as the command without `--through` prints it (`...Z`): [../../monitoring/healthchecks.md](../../monitoring/healthchecks.md), "`qd-api-page-lost`" |
| `qd-api-clone-heartbeat` (created for api #30) | URGENT | the word as above. `HEARTBEAT_STALE`: the clone's session may have stopped; Alpaca app: positions and their stops, then `journalctl -u qd-options-clone-session`; `DB_UNREADABLE`: as above |
| `qd-market-data-live` (04:00-19:55 New York) | URGENT | no data means no entries: `sudo qd-status`, then market-data's log |
| `qd-anchor` | URGENT | as `qd-anchor failed` above |
| `qd-postgres-live` | URGENT | the api and execution cannot write: `sudo qd-status`, section "base services" |
| `qd-api-live` | WARN | `sudo qd-status`; the kill still works from the host (`sudo qd-kill`) |
| `qd-console-live`, `qd-tunnel-live` | WARN | `sudo qd-status`; `sudo qd-up` starts one that is not running |
| `qd-disk` | WARN | [incident.md](incident.md), "disk low" |
| `qd-market-data-probe` | WARN | before 09:00: market-data serves nothing until a probe passes; `journalctl -u qd-market-data-entitlement-probe` |
| `qd-market-data-archive` | WARN | the next run uploads what is still due; `journalctl -u qd-market-data-tape-archive` |
| `qd-market-data-prune` | WARN | sessions past retention stay on disk; nothing is lost. `journalctl -u qd-market-data-tape-prune` (the `tape prune` line: `deleted_sessions` and the reason codes), then `qd-disk` |
| `qd-api-audit-anchor`, `qd-api-health-digest` | WARN | `journalctl -u qd-api-<job>`, then the console |
| `qd-backup`, `qd-restore-test` | WARN | fix before the next session ([backup-restore.md](backup-restore.md)) |
| `qd-options-clone-session` | URGENT | the options bot is absent (its own page says how), or the turn-up check did not run: `journalctl -u qd-clone-turnup`, then `journalctl -u qd-options-clone-session` |
| `qd-execution-expiry-sweep`, `qd-execution-eod-reconcile` (created when their jobs leave `jobs/parked/`) | URGENT | the sweep or the reconcile did not run: [incident.md](incident.md), the row for it |
| the automatic arming's own check (created 27 December 2026; the name in `/etc/quantdesk/auto-arm`, [auto-arm.md](auto-arm.md)) | WARN | the night did not end as a run should, or never ran: the console's Live page: is it armed? Then `journalctl -u qd-auto-arm` |
| `qd-drill` | none | the owner's own drill; paused afterwards |

## Pages sent by the apps

The apps page with core's pager. The title names the service (`QD execution`, `market data`), the text carries the
code. A condition page (one that holds while something is wrong) is followed by a silent INFO "cleared" or
"recovered" page when it stops; that INFO page needs no action.

### execution (every page at priority 5: URGENT)

`runtime.py` sends every execution page at priority 5, as `execution: <code in lower case>`. A page about one trade
carries `_T<n>`, a number the trade is given the first time it is paged that day (`protect_missing_t1`); execution's
log (`docker compose -p qd-execution logs --since 1h execution`) names the trade. The tier below is the tier the phone receives today; where the standard would put a code lower, the last column
says so, and it stays URGENT until the owner decides (the last section).

| Code | Means | The one first action | Standard tier, if lower |
|---|---|---|---|
| `DISARMED_RECONCILE_MISMATCH` | the broker and the journal disagree; execution disarmed | [incident.md](incident.md) section 1, then explain every line of the day's activities | |
| `DISARMED_JOURNAL_FAILURE` | the journal could not be written; execution disarmed | `df -h /srv` and the journal's last lines; never edit the journal | |
| `DISARMED_CLOCK_SKEW` | the broker's clock and the host's differ by 2 s or more; execution disarmed | `chronyc tracking`; do not arm until the offset is under 100 ms | |
| `DISARMED_CONTRACT_MISMATCH` | the contracts bundle inside execution's image does not match its lock; execution disarmed | `sudo qd-status`: which execution release runs; return to the last good one with `qd-rollback`, disarmed and outside the window | |
| `DISARMED_LATCH` | a loss latch tripped; the session is over for the day | Alpaca app: positions and their stops; no new arming today | |
| `UNKNOWN_POSITION`, `POSITION_SHORTFALL`, `SHORT_POSITION` | a position finding on two polls in a row; entries off, execution disarmed | [incident.md](incident.md) section 1; compare the Alpaca app with the console's Live page | |
| `UNKNOWN_ORDER`, `UNKNOWN_LEG_EVIDENCE` | a working order that is not the desk's, or one whose terms differ from what the desk sent; execution disarmed | look at the open orders in the Alpaca app; cancel nothing by hand ([kill-and-flatten.md](kill-and-flatten.md), "The hand rule"); tell the lead | |
| `STRAY_ORDER_CANCELLED`, `EXCESS_SELLS_CANCELLED` | the desk cancelled one of its own orders it could not account for | execution's log for the trade; nothing to do if the position is protected | WARN |
| `PROTECT_MISSING`, `UNPROTECTED_NO_ROOM`, `H1_PROTECTION_TIMEOUT`, `PROTECT_FAILED_CLOSING` | a position of the desk has no resting stop at the broker | Alpaca app: is the position protected? If not, [kill-and-flatten.md](kill-and-flatten.md) state 1 at least | |
| `PROTECTED_SHORTFALL` | the stop covers less than the position | Alpaca app: look at the position and its stop; Kill 3 if it stays; nothing by hand ([kill-and-flatten.md](kill-and-flatten.md), "The hand rule") | |
| `STOP_LIMIT_UNFILLED` | a stop-limit triggered and did not fill; the desk cancels it and exits by its ladder | watch the next page; [kill-and-flatten.md](kill-and-flatten.md) if it stays open | |
| `LATE_FILL_AFTER_ABSENT` | an entry the desk had given up on filled after all; it is managed as a trade | Alpaca app: the position and its stop | |
| `EXIT_NO_BID`, `FLATTEN_NO_BID`, `FLATTEN_DEFERRED`, `FLATTEN_LADDER_EXHAUSTED` | an exit or flatten waits: no bid, a halt, or the price ladder ran out | Alpaca app: look at the position; nothing by hand ([kill-and-flatten.md](kill-and-flatten.md), "The hand rule") | |
| `EXIT_POSITION_SHORTFALL`, `SELL_NO_FRESH_POSITION` | the desk could not confirm the position before selling, so it did not sell | Alpaca app: the position; the stop stays in place | |
| `SELL_REFUSED_REPEATEDLY` | the broker refused the exit three times (`MAX_SELL_REFUSALS`); the desk stopped trying | Alpaca app: why the order is refused; nothing by hand ([kill-and-flatten.md](kill-and-flatten.md), "The hand rule"); tell the lead | |
| `FLATTEN_FAILED` (or the cause's own code, below) | a flatten of one trade failed; the desk tries again next poll | nothing by hand ([kill-and-flatten.md](kill-and-flatten.md), "The hand rule"); tell the lead if it repeats | |
| `TRADE_SYNC_FAILED` (or the cause's own code, below) | one trade could not be brought up to date this poll | watch for a repeat; execution's log for the trade and the cause | WARN |
| `LEASE_LOST` | armed, and execution does not hold the one-writer lease (kept in Postgres) | `sudo qd-status`: Postgres healthy? A second execution running? Never two writers | |
| `BROKER_UNREACHABLE`, `BROKER_VIEW_STALE` | no fresh broker view for over a minute; stops already at the broker stand | Alpaca app: positions and their stops; then the egress proxy's log | |
| `BROKER_RATE_LIMITED` | the broker answered 429 | [shared-login.md](shared-login.md), "429s" | |
| `BROKER_ACK_TERMS_DIFFER`, `DUPLICATE_TERMS_DIFFER` | the broker answered an order with terms other than those sent; the leg is unknown | Alpaca app: the open orders; [incident.md](incident.md) section 1 | |
| `BROKER_REJECTED_ENTRY_<class>` | the broker refused an entry (buying power, a 422, ...) | nothing now; entries go on; read the class in the log before the next session | WARN |
| `ARM_REFUSED`, `ARM_SOURCE_UNREACHABLE` | an arming was refused or could not be read | execution's log: the refused checks | WARN |
| `ARM_WINDOW_NOT_READY` | 09:20: an arming now would be refused (exit 3, so `qd-alert@` pages too); not sent on a day market-data's calendar confirms has no session, when the host skips the job (`qd-session-today`); a half day is checked | the job's log names each reason; fix before arming, or do not arm today | WARN |
| `ARMED_MARKER_UNWRITABLE` | the armed marker that the host's deploy gate reads could not be written or removed, so the gate may not match the arming | `df -h /srv`; deploy nothing until `sudo qd-status` and the console agree on armed | |
| `DISARM_FILE_UNREADABLE` | the file with the last disarms was damaged when a new arming was taken; it is written anew, and automatic arming stays suspended if it was | nothing tonight; tell the lead | |
| `DISARM_FILE_UNWRITABLE`, `DISARM_REPORT_FAILED` | a disarm happened but could not be written to disk, or the api was not told | the console may still say armed: trust the page, then `sudo qd-status` | |
| `ENTITLEMENT_LOST` | market-data cannot prove its data entitlement; entries off until it can | market-data's page of the same name, below | |
| `KILL_FILE_UNREADABLE` | a kill file, or a stray file in the kill folder, could not be read; that engine is held at kill 1 (core's `kill.py`) | the `kill:` lines of `sudo qd-status`; then the kill folder | |
| `CASH_FLOWS_UNREADABLE`, `EOD_CASH_FLOWS_UNREADABLE` | the day's deposits and withdrawals could not be read; the day latch is not adjusted | do not move cash while armed; read the activities in the Alpaca app | WARN |
| `ARRIVAL_MARK_FAILED` | a cost-analysis mark was not written; orders are not affected | nothing now; read the log before the next session | INFO |
| `RECONCILE_MISMATCH`, `EOD_RECONCILE_BROKER_UNREADABLE`, `EOD_OPTION_EVENTS_UNREADABLE` | the end-of-day reconcile found a difference or could not read the broker | before the next arming: [incident.md](incident.md), "reconcile mismatch" | |
| `DNE_SWEEP_FAILED`, `DNE_SWEEP_NO_CALENDAR`, `DNE_SWEEP_BROKER_UNREADABLE`, `DNE_REFUSED` | the expiry-day do-not-exercise sweep failed or was refused | before 15:00 New York: do-not-exercise by hand ([kill-and-flatten.md](kill-and-flatten.md), "Expiry day") | |
| `DNE_SENT` | a do-not-exercise was sent | nothing; execution's log has the contract | INFO |
| `OPTION_DELIVERY`, `SHORT_DELIVERY` | an exercise or assignment left shares in the account | Alpaca app: the delivered position; it is closed only by the owner (`close_delivery`) | |
| `DELIVERY_PROTECTED` | a delivered position now has a plain stop | close it with the console's `close_delivery` when you choose | WARN |
| `DELIVERIES_NO_CALENDAR`, `DELIVERIES_UNREADABLE` | the deliveries job could not read the calendar or the broker | `journalctl -u qd-execution-*`; before the next session | WARN |

**Once [execution #41](https://github.com/Algorythmos-AI/quantdesk-execution/pull/41) is released**, one execution page
is sent at priority 4 (WARN), not 5: `OVERNIGHT_HOLD`, once per New York day, when a position is still held after
today's close (a restart the same day sends it again). First action: Alpaca app, the position and its stop (the
desk is intraday, and a day stop lapses at the close); then [kill-and-flatten.md](kill-and-flatten.md). The fit rule's reason
words are not pages: each is the body of a `/fail` ping to the `qd-execution` dead-man check (above), read in
healthchecks.io, even where a word is also an execution page code.

**The cause's own code.** `TRADE_SYNC_FAILED` and `FLATTEN_FAILED` page the code the failure carried when it has one.
Those read today: `LEASE_NOT_HELD` (as `LEASE_LOST`), `JOURNAL_FAILURE` (as `DISARMED_JOURNAL_FAILURE`),
`BROKER_TRANSPORT`, `BROKER_ERROR` (as `BROKER_UNREACHABLE`), `BROKER_REJECTED`, `BROKER_DUPLICATE` (as
`SELL_REFUSED_REPEATEDLY`), `BROKER_RATE_LIMITED`, `RATE_BUDGET` (as `BROKER_RATE_LIMITED`), `API_UNREACHABLE` (the
api's log; the console may be stale). Any other code is unclassified: see "Not classified".

### market-data

Every code is sent as `market data` with the code, once per key while it keeps firing.

| Code | Priority (tier) | Means | The one first action |
|---|---|---|---|
| `ENTITLEMENT_PROBE_FAILED` | 5 (URGENT) | the 06:30 probe did not get SIP and OPRA: nothing is served until a probe passes | `journalctl -u qd-market-data-entitlement-probe`; the Alpaca data subscription |
| `ENTITLEMENT_LOST` | 5 (URGENT) | the entitlement was lost during the day; nothing is served | the same; execution's entries are off until it passes |
| `DATA_AUTH_401`, `STREAM_AUTH_FAILED` | 5 (URGENT) | the data key was refused | [shared-login.md](shared-login.md): has the pair been changed? Never regenerate it while it is lent |
| `DATA_FORBIDDEN_403`, `STREAM_NOT_ENTITLED` | 5 (URGENT) | the subscription does not cover a feed | the Alpaca data subscription |
| `STREAM_406_CONNECTION_LIMIT` | 5 (URGENT) | another connection on the shared login holds the stream | [shared-login.md](shared-login.md) |
| `STREAM_PROTOCOL_ERROR` | 5 (URGENT) | the stream answered with an error code market-data does not know | market-data's log (`docker compose -p qd-market-data logs --since 30m`) |
| `REST_429_BUDGET_HALVED` | 5 (URGENT) | Alpaca said 429: the request budget was halved (each halving pages) | [shared-login.md](shared-login.md), "429s"; `docs/runbooks/p2_429.sh` for the count |
| `TAPE_DISK_LOW`, `TAPE_WRITE_FAILED` | 5 (URGENT) | the tape cannot be written | [incident.md](incident.md), "disk low" |
| `STREAM_INTERNAL_ERROR`, `STREAM_SYMBOL_LIMIT` | 4 (WARN) | a stream error the service recovers from, or too many symbols asked for | market-data's log before the next session |
| `ARCHIVE_NOT_CONFIGURED`, `ARCHIVE_UPLOAD_FAILED` | 4 (WARN) | the day's tape did not reach R2 | `journalctl -u qd-market-data-tape-archive`; the next run uploads what is due |
| `TAPE_LOCKED` (key `md-archive-locked`) | 4 (WARN) | the archive run found the tape lock held (a prune run by hand was running) and did nothing; it is not retried before the next scheduled run, which resolves the page | `journalctl -u qd-market-data-tape-archive`; do not run a prune by hand between 17:00 and 19:00 |
| `TAPE_HEADROOM_LOW` (key `md-tape-headroom`; once market-data's tape-headroom change is released) | 4 (WARN) | the tape's buffer reached half its bound: no row is lost yet, but a burst twice as long would have been. Resolved once the buffer is back under a tenth; `/health` check `tape_headroom` is degraded meanwhile | `/health` header `x-qd-tape-buffer-pct`; that night's `p2-report` `tape_headroom` line. The margin is gone: [postmortems/2026-12-tape-row-loss.md](../postmortems/2026-12-tape-row-loss.md), and market-data's `docs/tape-capacity.md`, "How we will know" |
| `TAPE_SESSION_INCOMPLETE` (key `md-tape-incomplete-<date>`; once that change is released) | 4 (WARN) | the service sealed a session with dropped rows (17:00:15 New York); the page names the date and the cause that dropped the most: `backlog`, `write`, `stop`, `late`, `disk` | `p2-report` for that date (`complete=no`, the drop counts by cause); `backlog` is a capacity shortfall: the post-mortem above |
| `CALENDAR_STALE`, `CALENDAR_NOT_COVERED` (keys `md-calendar-stale`, `md-calendar-uncovered`; once [market-data #48](https://github.com/Algorythmos-AI/quantdesk-market-data/pull/48) is released) | 4 (WARN) | the held calendar is over 24 h old, or does not reach today and the next three sessions; sent once when it goes bad, and once more if it worsens from stale to not covered. market-data keeps serving | `/calendar`: `age_s` and `quality.codes` (with the last refresh failure); then market-data's log. Do not arm until `quality.ok` is true ([go-live-checklist.md](go-live-checklist.md), "Start order", step 5) |
| the same codes, key `md-calendar-0900` (once #48 is released) | 5 (URGENT) from 09:00 to 09:30 New York; 4 (WARN) if first checked later, up to 16:00 | the calendar is still not sound on the morning of a session day (a weekend, or a holiday the calendar holds, is not one; an uncovered weekday is); once per New York day | the same; do not arm today until `quality.ok` is true |

Once market-data #48 is released, the calendar pages above are resolved (a silent "recovered") when a refresh
succeeds. None is sent while no calendar is held at all: that is `calendar: degraded`, and nothing is served.

### api

| Page | Priority (tier) | Means | The one first action |
|---|---|---|---|
| `Audit chain broken` (key `audit-chain`) | 5 (URGENT) | the control audit chain failed its check | do not arm; [incident.md](incident.md) section 1, then `journalctl -u qd-api-audit-anchor` |
| `QuantDesk health digest`, degraded | 4 (WARN) | a service or an api check is not ok at 07:00 | the services it names: `sudo qd-status` |
| `QuantDesk health digest`, ok | 2 (INFO) | everything was ok at 07:00 | nothing |
| an engine's page, relayed (`/internal/alerts`) | as the engine sent it | an engine's own code, paged once per key per New York day | the runbook of the engine's repository |

## Checking the tiers reach the phone

Before the first arming, and after any change to paging: one page of each tier received and heard (or, for INFO,
seen without a sound).

| Tier | How to raise one without touching trading |
|---|---|
| URGENT | the `qd-drill` check of healthchecks.md (unpause, wait for its alert, pause again); once `qd-trade-open` has its place, [quiet-hours.md](quiet-hours.md), C2 |
| WARN | `sudo qd-kill 1`, then `sudo qd-kill clear` and the command it prints, outside a session with nothing armed (two pages; the clear is kept in `control-audit`) |
| INFO | the next `release ready` notice or 07:00 digest |

A WARN raised inside the quiet hours arrives without sound: that is a pass there, and a fail by day.

## Not classified

Each of these can reach the phone and has no row above. Until it has one, treat it as its priority says and start at
[incident.md](incident.md) section 1.

| What | Why it is not classified here |
|---|---|
| the engines' codes (quantdesk-options-clone, quantdesk-gap-hunter), relayed by the api | outside the four repositories read for this table; their tiers belong in a table like this one when the engine is rendered |
| any other cause code under `TRADE_SYNC_FAILED` or `FLATTEN_FAILED` | the code is whatever the failing call carried; only the ones listed above are known from the code |
| the `<class>` of `BROKER_REJECTED_ENTRY_<class>` | the class comes from the broker's answer; the row above covers every class the same way |

## Open decisions for the owner

1. **Routing.** Whether URGENT gets a channel that passes Do Not Disturb (a phone call or a second app), and whether
   INFO pages are folded into the 07:00 digest instead of being sent one by one. Both are changes in core's pager and
   the host's `qd_page`, not here. **The first half is decided: [D-031](../decisions/D-031-second-pager.md)
   (2026-12-18)**, Pushover beside Telegram for URGENT (emergency priority) and ALERT (high priority), routed as
   "Routing" above says, with Telegram alone wherever Pushover is not configured or not yet released. The INFO digest
   stays open.
2. **Execution's tiers.** Execution sends every code at priority 5. The codes with a lower "standard tier" above would
   then be heard as WARN or INFO. That is a change in quantdesk-execution's `runtime.py`.
