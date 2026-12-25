# Quiet hours, and the check for a dead server

**The rule (owner decision, 2026-12-25).** In the owner's quiet hours the phone makes a sound only for danger: a trade
is open and the system cannot protect or close it. Every other alarm is still sent, without sound, and read in the
morning. Outside the quiet hours nothing changes.

No command on this page has been run on the server yet. Each is marked **untried** until its first run is recorded.

## What the host does

**The setting** is one line in one file the owner writes, `/srv/quantdesk/owner/quiet-hours.env`:

```
QD_QUIET_HOURS=<START>-<END> <Area/City>
```

Times are `HH:MM`, from the start up to, not including, the end, on the clock of that zone, summer and winter. A start
later than the end passes midnight. The zone has a slash (`Etc/UTC`, not `UTC`) and exists on the machine; from start to
end is more than 0 and at most 12 hours, so start and end swapped is refused. There is no default. Without the file, or
with a line that is not exactly this (two lines, quotes, a second space), there are no quiet hours: every page rings,
and `qd-status` says `NOT USABLE`. The host and the apps hold one rule and one table of good and bad settings.

The one file reaches the host's pages at every page; and as an environment file execution's service and its jobs, the
api's `api` and `job` services, and market-data's service and jobs. **A service keeps the value it was started with**:
after a change it must be created again. A job reads it at each run. Each app applies it from the release that knows it.

**A page of the host** (`qd_page`) that is not danger goes out in those hours on the same channels, under the same word
and as often as before, at Pushover's priority -1 and with Telegram's `disable_notification`.

**Danger, for the host, is one thing:** the order service is down AND a trade is open, or it cannot be told. "Down" is
said by three programs: `qd-deploy` and `qd-rollback` when execution did not come back (or the run stopped part-way),
and `qd-trade-watch` after 5 minutes without a life sign. A failed job, the bot, the database or a disk is not danger:
the stop rests at the broker and the order service closes its trades.

**Is a trade open?** is read from what the order service last wrote on the data volume (`qd_trade_state`):

| Answer | From | How old it may be |
|---|---|---|
| open | `execution/flat-view.json` shows a position, or a working order (it may fill) | any age |
| flat | the same file shows neither, and `execution/journal/execution.jsonl` shows no order step later than 30 seconds before the view's own read of the broker (`as_of`) | any age: every order is in the journal before it is sent, so nothing was sent since |
| cannot be told | anything else: a file missing or torn, a time ahead of the clock, an order step since the view | counts as open |

A life sign is `execution/health.json`, written after every poll; older than 60 seconds is not alive.

## The outside check: `qd-trade-open`

A dead server cannot say that it is dead, so this check lives at healthchecks.io. `qd-trade-watch` (host, twice a
minute, all week) tells it one word:

| What it finds | What it sends |
|---|---|
| a trade open or not known, and the order service alive | `start`, every time |
| flat | a success ping ("done"), then once an hour |
| the order service not alive, and not flat | nothing. If the last word was "done", one `start`, so that the clock runs |

### When it rings, if the order service or the server dies with a trade open

Counted from the programs and tested with their clocks; healthchecks.io's own delay after the grace is not measured.

| What dies | Who tells | After |
|---|---|---|
| the order service is silent or dead, the server lives | the host's own page (`qd-trade-watch`, rings) | 300 to 330 s after its last life sign |
| the same | the check: the last `start` is sent at most 60 s after the last life sign, then the grace runs | at most 360 s after its last life sign |
| the order service dies between an entry and the first `start` | the order is in the journal before it is sent, so the next look (at most 30 s) finds "not known" and sends one `start`; then the host's page as above | check: at most 330 s after the entry |
| the whole server, which is the one that pings | the check alone: the last `start` was at most 30 s before | at most 300 s |
| `qd-trade-watch` alone (its timer off, or failing) | the check alone | at most 300 s |
| the whole server, within 30 s of the first order after being flat | **nobody, by this check**: the last word was "done" | not covered |

In the last case the checks that hear a dead server by its silence (`qd-execution`, `qd-api-desk-watch`) still speak:
with sound as long as they keep Pushover, without it afterwards. The broker holds the stop meanwhile.

`qd-api-desk-watch` also says `POSITION_UNPROTECTED`. The new check does **not** cover that word: an order service that is
alive and cannot protect a position raises its own alarm, which rings. After step C4 a position that is unprotected
while the order service's own alarm is broken too makes no sound at night.

After a `start` with no word following, healthchecks.io rings when the grace has passed. So a dead server and a dead
order service both ring while a trade is open, and while flat neither does. After a gap the watch sends "done" and then
`start`: a check that is down is not brought back by a `start` alone, and would never ring again.

It reads two files and the end of the journal, without a lock, and pings straight from the host. It asks the order
service nothing, so it cannot hold up an order.

**The grace is 5 minutes (proposed).** An ordinary restart of the order service is a stop of at most 60 seconds, a
start, and its first poll; `qd-deploy` waits at most 3 minutes for it to be healthy. That sum is read from the settings,
not measured on the server. Flat, a deploy or a restart may take any time. With a trade open, one that lasts longer
than 5 minutes rings, and should.

**What it does not cover:**

- The whole server dies within half a minute of the first order after being flat: the last word was "done".
- The order service is alive and cannot protect or close: its own alarms say that.
- healthchecks.io, or the server's way to it, is down for 5 minutes while a trade is open: it rings for nothing.
- A release of execution that does not write `flat-view.json` yet: nothing is ever "flat", so an order service that is
  down for 5 minutes rings at any time.
- A position opened by hand in the broker's app while the order service is down.
- market-data's own alarms, until its release knows the setting.

## The owner's steps: one at a time

Do the next step only when the last one passed. Flat, nothing armed, outside the deploy window.

### A. Before the install: healthchecks.io (website)

1. **Make the check.** The project holds 20 checks and is full, so one must go or be changed: that is the owner's
   choice. Proposed: change `qd-drill`, since step C2 proves the same ring. Name and slug `qd-trade-open`, kind Simple,
   period **365 days**, grace **5 minutes**, not paused.
   *Pass:* the project shows `qd-trade-open` with "365 days" and "5 minutes".
2. **Pushover on two checks only.** On `qd-trade-open` switch Pushover (emergency priority) on. On `qd-api-desk-watch`
   leave it on until step C4: until the new check has been seen to ring, it is the one that says that a held position is
   not protected, or that the order service is silent. On every other check switch Pushover off, and leave Telegram and
   email on.
   *Pass:* in the list of checks the Pushover icon is lit on two rows, `qd-trade-open` and `qd-api-desk-watch`.
3. **Its "up again" message without sound.** In Integrations, open the Pushover integration: the priority for "down"
   is emergency; if there is one for "up", set the lowest.
   *Pass:* the integration's page shows both.
4. **Silence healthchecks.io's own chat in Telegram.** It cannot send without sound. On the phone open the chat in which
   healthchecks.io's bot writes (not the QuantDesk bot's chat) and mute it for ever. If that is one chat with other
   pages, stop and say so.
   *Pass:* the chat shows the crossed-out bell.
5. **Email.** Check that the phone's sleep mode does not let the mail app through.
   *Pass:* the mail app is not in the list of allowed apps.

### B. The setting (server)

1. Write it, with the owner's own values. **Untried.**

   ```
   printf 'QD_QUIET_HOURS=%s\n' '<START>-<END> <Area/City>' | sudo install -m 0644 /dev/stdin /srv/quantdesk/owner/quiet-hours.env
   ```

   *Pass:* it prints nothing.
2. Read it back. **Untried.**

   ```
   sudo cat /srv/quantdesk/owner/quiet-hours.env
   ```

   *Pass:* exactly one line, as written.
3. After the install of this release, see that the host understands it. **Untried.**

   ```
   sudo qd-status | grep 'quiet hours'
   ```

   *Pass:* `quiet hours  set; now: with sound` by day (`now: quiet` inside the hours). `NOT USABLE` or `none`: every
   page rings; go back to step 1.
4. After the apps' containers were created again by their release, see that they hold it. **Untried.** Once for each:

   ```
   sudo docker compose -p qd-execution exec execution printenv QD_QUIET_HOURS
   sudo docker compose -p qd-platform exec api printenv QD_QUIET_HOURS
   sudo docker compose -p qd-market-data exec market-data printenv QD_QUIET_HOURS
   ```

   *Pass:* each prints the values. This shows that the app was given them, not that its release uses them.
5. See that the order service and the api read it (their releases that know the setting write one line at each start).
   **Untried.** Once for each:

   ```
   sudo docker compose -p qd-execution logs --no-log-prefix execution 2>&1 | grep quiet_hours | tail -n 1
   sudo docker compose -p qd-platform logs --no-log-prefix api 2>&1 | grep quiet_hours | tail -n 1
   ```

   *Pass:* a line of the last start with `quiet_hours` and the state `on`. `unset`, `unreadable`, `not_set`, or no line:
   that service rings at every page. Their jobs read the same file at each run.

### C. The check (server, after the install)

1. See that the watch runs and the check hears it. **Untried.**

   ```
   systemctl list-timers qd-trade-watch.timer --no-pager
   ```

   *Pass:* one line with a next run less than a minute away, and on the website `qd-trade-open` is green with a last
   ping of today.
2. The ring itself, phone on silent and in sleep mode. **Untried.**

   ```
   sudo qd-hc-ping qd-trade-open start
   ```

   *Pass:* it prints nothing, and 5 to 7 minutes later the phone rings through sleep mode. If it does not ring, look at
   the check's pings: a success ping may have come in between (the hourly one). Then do this step once more. A second
   silence is a failed test: do not arm.
3. Acknowledge it in Pushover, then bring the check back. **Untried.**

   ```
   sudo qd-hc-ping qd-trade-open
   ```

   *Pass:* the check is green again, and nothing makes a sound.
4. Only after steps 1 to 3 passed: on the website switch Pushover off on `qd-api-desk-watch`, and leave Telegram and
   email on.
   *Pass:* the Pushover icon is lit on one row, `qd-trade-open`.

## The undo

- **The quiet hours:** `sudo rm /srv/quantdesk/owner/quiet-hours.env`. **Untried.** The host rings again from the next page
  on; an app rings again once its container is created again.
- **The check**, only while flat: `sudo systemctl disable --now qd-trade-watch.timer`, then pause `qd-trade-open` on the
  website. **Untried.** In the other order the next ping wakes the paused check. With a trade open, leave both alone. Then nothing tells the owner
  of a dead server at night: switch Pushover on `qd-execution` on again.
