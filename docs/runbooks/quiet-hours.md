# Quiet hours, and the check for a dead server

**The rule (owner decision, 2026-12-25).** In the owner's quiet hours the phone makes a sound only for danger: a trade
is open and the system cannot protect or close it. Every other alarm is still sent, without sound, and read in the
morning. Outside the quiet hours nothing changes.

**State, 28 December 2026:** no quiet hours are set; in the first automatic nights every alarm rings (owner decision,
27 December). The outside check for an open trade is installed and has rung the phone. Current state:
[../handover/state-2026-12-28.md](../handover/state-2026-12-28.md). The steps below keep the mark **untried** until their own first run is
recorded here.

## The order of the one install (the same in auto-arm.md and quiet-hours.md)

**Done on 27 December 2026, without the quiet-hours setting. Do not run it again.**

The owner's steps, one at a time, while disarmed and flat. "Step" below is a step of [auto-arm.md](auto-arm.md), "The install, in this order".

1. Part A; and the secret: [auto-arm.md](auto-arm.md), "Before the checkout".
2. The checkout, the install, the render: step 2.
3. The key id, and the render again: step 3.
4. The look at execution's **new** digest: "Before part B".
5. **Only when it printed `yes`:** B1 to B3. Otherwise go on without the setting, and leave out B4 and B5 too.
6. The deploys: execution, then the api, then market-data if it has a new digest: step 4.
7. The scopes, and their look: step 5.
8. With the setting: B4 and B5.
9. Part C.
10. The arming's outside check, made on the website ([auto-arm.md](auto-arm.md), "The outside check", its step 1), and its name: step 6. Then [auto-arm.md](auto-arm.md), "A drill, on a day without a session". The standing yes last.

## What the host does

**The setting** is one line in one file the owner writes, `/srv/quantdesk/owner/quiet-hours.env`:

```
QD_QUIET_HOURS=<START>-<END> <Area/City>
```

Times are `HH:MM`, from the start up to, not including, the end, on the clock of that zone, summer and winter. A start
later than the end passes midnight. The zone has a slash (`Etc/UTC`, not `UTC`) and exists on the machine; from start to
end is more than 0 and at most 12 hours, so start and end swapped is refused. There is no default. Without the file there
are no quiet hours: every page rings.

**A line that is not exactly this.** The host and the apps hold one rule for the value, but the apps do not read the file:
compose does, and hands them what it made of it. So a wrong line does one of three things:

| The line | The host | The apps |
|---|---|---|
| has quotes around the value, a comment behind it, `export` before it, a blank at the end, Windows line ends, or stands there twice | rings at every page; `qd-status` says `NOT USABLE` | compose cleans the value, so an app created with it **keeps the quiet hours** |
| has a wrong value (no zone, hours that do not exist, start and end swapped) | the same | are handed the wrong value, and ring at every page |
| has an open quote, is broken after the hours, holds `${`, or a folder has the file's name | the same | compose cannot create an app that is handed the file, nor one that depends on such an app (**the console and cloudflared**, through the api), and none of their jobs starts. Postgres and the egress proxy can be created. What runs already runs on |

`qd-deploy`, `qd-rollback` and `qd-deploy base` therefore ask first, before they stop or change anything. They refuse with
exit 2 and name the file when compose cannot read the configuration. The service that runs is left alone. That holds for `base` and the console too, though neither is handed the file: compose
reads it for every service they depend on, and a failed switch would end with the running console stopped. `qd-deploy` of
the api, execution or market-data refuses also when only the host cannot use the line. `qd-rollback` then says so and goes
on: it is the way out of a bad release, and other quiet hours are the smaller harm.

**After a reboot** Docker starts the containers it had, whatever the line says. One that is missing is made by
`sudo qd-up`. With a line of the third kind it still starts postgres and the egress proxy, the order service's way to the
broker, and the apps that are not handed the file; for each of the others it names the file, and it ends with exit 1. A job asks nothing: with such a line it fails, and that is paged. So check the line right after it is
written (step B2), and **when `qd-status` says `NOT USABLE`, repair or remove the file before any deploy or reboot.**

The one file reaches the host's pages at every page; and as an environment file execution's service and its jobs, the
api's `api` and `job` services, and market-data's service and jobs. **A service keeps the value it was started with**:
after a change it must be created again. A job reads it at each run. Each app applies it from the release that knows it.

**A page of the host** (`qd_page`) that is not danger goes out in those hours on the same channels, under the same word
and as often as before, at Pushover's priority -1 and with Telegram's `disable_notification`.

**Danger, for the host, is one thing:** the order service is down AND a trade is open, or it cannot be told. "Down" is
said by three programs: `qd-deploy` and `qd-rollback` when execution did not come back (or the run stopped part-way),
and `qd-trade-watch`, in three cases:

- no life sign for 5 minutes, or none that can be read (missing, torn, or of a time still to come) at two looks in a row;
- a life sign, but **it cannot speak** for 5 minutes: it does not see the broker AND its own alarms do not leave the server;
- it was started three times within 10 minutes (a restart loop).

A broker outage alone does not ring from the host: that is the order service's own alarm. In the quiet hours it says so
**without sound** at first (`BROKER_UNREACHABLE`, `BROKER_VIEW_STALE`), and rings when it could not have sold for 5
minutes while a trade is held (`CANNOT_CLOSE`). A release that knows the quiet hours but not `CANNOT_CLOSE` would never
ring for it: the look before part B is for that. A failed job, the bot, the database or a disk is not danger: the stop
rests at the broker and the order service closes its trades.

**Is a trade open?** is read from what the order service last wrote on the data volume (`qd_trade_state`):

| Answer | From | How old it may be |
|---|---|---|
| open | `execution/flat-view.json` shows a position, or a working order (it may fill) | any age |
| flat | the same file shows neither, and `execution/journal/execution.jsonl` shows no order step later than 30 seconds before the view's own read of the broker (`as_of`), and reaches back to that time | any age: every order is in the journal before it is sent, so nothing was sent since |
| cannot be told | anything else: a file missing or torn, a time ahead of the clock, an order step since the view | counts as open |

A life sign is `execution/health.json`, written after every poll; older than 60 seconds is not alive.

**Can it speak?** The same file says whether it sees the broker (`broker_view`). Its word on its own pages (`pager`) is not
enough: once an urgent page was lost it stays turned for the day, also when the pages go out again; and when the way out
dies after the broker's page was sent, it turns only at the order service's next urgent page, minutes later. So while it does not see the broker, the host looks at two things.
Does the egress proxy answer at all? (One request of the host's own, 5 seconds at most.) Did the order service lose an
urgent page since it last saw the broker (`page-lost.json`), with none sent after it (`alerts/state.json`)?

## The outside check: `qd-trade-open`

A dead server cannot say that it is dead, so this check lives at healthchecks.io. `qd-trade-watch` (host, twice a
minute, all week) tells it one word:

| What it finds | What it sends |
|---|---|
| a trade open or not known, and the order service alive | `start`, every time |
| flat | a success ping ("done"), then once an hour |
| the order service not alive, unable to speak or in a restart loop, and not flat | nothing. If the last word was "done", one `start`, so that the clock runs |

### When it rings, if the order service or the server dies with a trade open

Counted from the programs and tested with their clocks; healthchecks.io's own delay after the grace is not measured.

| What dies | Who tells | After |
|---|---|---|
| the order service is silent or dead, the server lives | the host's own page (`qd-trade-watch`, rings) | 300 to 330 s after its last life sign |
| the order service's life sign is missing or cannot be read | the host's own page, at the second such look in a row | 30 to 60 s after it became so |
| the order service is silent or dead, the server lives | the check: the last `start` is sent at most 60 s after the last life sign, then the grace runs | at most 360 s after its last life sign |
| the egress proxy is gone: the order service lives, sees no broker, and neither its alarms nor the api's can leave | the host's own page, which does not use the proxy. The order service says after 9 to 10 s that it does not see the broker (measured on the real one), and the next look counts from there | 310 to 345 s after the proxy died |
| the same | the check: no `start` from that look on | at most 340 s after |
| the proxy answers, but lets nothing out (503) | the host's own page, once the order service's first urgent page was lost: raised after about 30 s, lost after about 90 s (measured). It counts from when that page was raised | at most 400 s after |
| the same | the check: the last `start` is sent before that loss is seen | at most 420 s after |
| the order service starts again and again, each life long enough for one life sign (every 60 to 270 s) | the host's own page, at the third start within 10 minutes | 3 minutes (every 60 s) to 14 minutes (every 270 s) after the first restart |
| the order service dies between an entry and the first `start` | the order is in the journal before it is sent, so the next look (at most 30 s) finds "not known" and sends one `start`; then the host's page as above | check: at most 330 s after the entry |
| the whole server, which is the one that pings | the check alone: the last `start` was at most 30 s before | at most 300 s |
| `qd-trade-watch` alone (its timer off, or failing) | the check alone | at most 300 s |
| the whole server, within 30 s of the first order after being flat | **nobody, by this check**: the last word was "done" | not covered |

In the last case the checks that hear a dead server by its silence (`qd-execution`, `qd-api-desk-watch`) still speak:
with sound as long as they keep Pushover, without it afterwards. The broker holds the stop meanwhile.

`qd-api-desk-watch` also says `POSITION_UNPROTECTED`. The new check does **not** cover that word: an order service that is
alive and cannot protect a position raises its own alarm, which rings. `qd-api-desk-watch` therefore keeps Pushover for now
("Later" below).

After a `start` with no word following, healthchecks.io rings when the grace has passed. So a dead server and a dead
order service both ring while a trade is open, and while flat neither does. After a gap the watch sends "done" and then
`start`: a check that is down is not brought back by a `start` alone, and would never ring again.

It reads a few small files and the end of the journal, without a lock, and pings straight from the host. It asks the
order service nothing, so it cannot hold up an order.

**The grace is 5 minutes (proposed).** An ordinary restart of the order service is a stop of at most 60 seconds, a
start, and its first poll; `qd-deploy` waits at most 3 minutes for it to be healthy. That sum is read from the settings,
not measured on the server. Flat, a deploy or a restart may take any time. With a trade open, one that lasts longer
than 5 minutes rings, and should.

**What it does not cover:**

- The whole server dies within half a minute of the first order after being flat: the last word was "done".
- The order service is alive and cannot protect or close: its own alarms say that.
- The proxy still answers but lets nothing out, and it began **after** the order service's page about the broker had gone
  out: the host hears of it only when the order service raises its next urgent alarm. A proxy that is gone is seen in any
  order.
- The order service sees the broker and only its alarms do not leave: it can still protect and close. The outside check
  `qd-api-page-lost` and the api's silence tell of it.
- healthchecks.io, or the server's way to it, is down for 5 minutes while a trade is open: it rings for nothing.
- A release of execution that does not write `flat-view.json` yet: "not known" never ends and nothing is ever "flat". So an
  order service that is down for 5 minutes rings at any time, and so do three starts of it within 10 minutes, **also on
  the day of the install and although nothing is open**. Look in the broker's app; if nothing is open, there is nothing to do.
- The watch itself stands still for more than 150 seconds (the server is overloaded or was paused) while the proxy answers
  but lets nothing out (503): what happened before the gap no longer counts. If the order service lost its urgent page
  before that, the host rings only when the next one is lost; the silent check rings if the gap is longer than its grace.
- A position opened by hand in the broker's app while the order service is down.
- market-data's own alarms, until its release knows the setting.

## The owner's steps: one at a time

Do the next step only when the last one passed. Flat, nothing armed, outside the deploy window.

### A. Before the install: healthchecks.io (website)

1. **Make room for two more checks.** The project holds 20 checks and is full. No check is taken from an existing job
   (owner decision, 2026-12-26): `qd-trade-open` and the arming night's own check ([auto-arm.md](auto-arm.md), "The outside
   check") come beside the 20, and `qd-drill` keeps its place. So the account's limit has to rise first. How is the owner's
   choice; proposed: a plan that holds at least 22 checks, for the **same** project, since the server has one ping key and
   a check in another project would never hear it. The first paid plan may hold only 20 too: look before paying.
   *Pass:* the account's page shows a limit of 22 checks or more, and the project still lists all 20.
2. **Make the check, but only after the order service that writes `flat-view.json` has been deployed,** not before the
   install: until then the watch can never say that all is closed, and the check could only ring falsely. Made
   afterwards it turns green by itself within two minutes. A new one, name and slug `qd-trade-open`, kind Simple, period **365 days**, grace **5 minutes**, not
   paused.
   *Pass:* the project shows `qd-trade-open` with "365 days" and "5 minutes", and 21 checks in all (22 if the arming
   night's is made already).
3. **Pushover on three checks only.** On `qd-trade-open` switch Pushover (emergency priority) on. On `qd-api-desk-watch`
   leave it on ("Later" below): until the new check has been seen to ring, it is the one that says that a held position is
   not protected, or that the order service is silent. On `qd-drill` leave it on too: it is paused, and rings only when
   the owner runs the drill. On every other check switch Pushover off, and leave Telegram and email on.
   *Pass:* in the list of checks the Pushover icon is lit on three rows, `qd-trade-open`, `qd-api-desk-watch` and
   `qd-drill`, and `qd-drill` shows "paused".
4. **Its "up again" message without sound.** In Integrations, open the Pushover integration: the priority for "down"
   is emergency; if there is one for "up", set the lowest.
   *Pass:* the integration's page shows both.
5. **Silence healthchecks.io's own chat in Telegram.** It cannot send without sound. On the phone open the chat in which
   healthchecks.io's bot writes (not the QuantDesk bot's chat) and mute it for ever. If that is one chat with other
   pages, stop and say so.
   *Pass:* the chat shows the crossed-out bell.
6. **Email.** Check that the phone's sleep mode does not let the mail app through.
   *Pass:* the mail app is not in the list of allowed apps.

### Before part B: does the order service ring when it cannot close?

**The setting only together with an order service that has `CANNOT_CLOSE`.** Without it a broker outage in the quiet hours,
with a trade open, would make no sound at all. This asks the image itself, before it is deployed. It pulls the image if
it is not there, has no network, no key and no folder, and is gone afterwards. `<digest>` is the one execution's deploy
will be given. **Untried.**

```
sudo docker run --rm --network none --entrypoint python ghcr.io/algorythmos-ai/quantdesk-execution@sha256:<digest> -I -c 'import importlib.util as u, sys; u.find_spec("quantdesk_execution.quiet") or sys.exit("old"); from quantdesk_execution import quiet; from quantdesk_execution.risk import trade_watch as t; print("yes" if getattr(t, "CANNOT_CLOSE", "") in quiet.RINGS else "NO")'
```

*Pass:* `yes`. Anything else: stop, and do not write the setting.

- `NO`, or an error: it may know the quiet hours and not this code, which is the dangerous case. If the setting is there
  already, take it away before that image is deployed: `sudo rm -r /srv/quantdesk/owner/quiet-hours.env`.
- `old`: it knows no quiet hours and rings at every page, whatever the setting says. Wait for the release that says `yes`.

The same look belongs before **every** later deploy or rollback of execution to another image, as long as the setting stands.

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

   Then see that compose can read it, for the three projects that are handed it. It starts and changes nothing.
   **Untried.**

   ```
   for p in qd-execution qd-platform qd-market-data; do sudo docker compose -p "$p" -f "/srv/quantdesk/infra/compose/$p.yaml" config -q && echo "$p ok"; done
   ```

   *Pass:* three lines, `qd-execution ok`, `qd-platform ok` and `qd-market-data ok`, and nothing else. If one is missing,
   take the setting away at once, or that project's jobs fail and its services cannot be created: `sudo rm -r
   /srv/quantdesk/owner/quiet-hours.env`. Run the check again (three times `ok`), then go back to step 1.
   An older release's compose files do not name the file, so there the answer is always `ok`: if the setting was written
   before this release's files were on the server, run this check again right after the install, before step 3.
3. After the install of this release, see that the host understands it. **Untried.**

   ```
   sudo qd-status | grep 'quiet hours'
   ```

   *Pass:* `quiet hours  set; now: with sound` by day (`now: quiet` inside the hours). `NOT USABLE` or `none`: every
   page of the host rings; take the file away as in step 2 and go back to step 1. **`NOT USABLE` means: repair or remove the file
   before any deploy and before any reboot.** Until then `qd-deploy` refuses, and after a reboot a missing service may not
   come back.
4. After the apps' containers were created again by their release, see that they hold it. Only a deploy of a **new** digest
   creates them again: with the digest that already runs, `qd-deploy` says `already runs ...; nothing to do` (exit 0) and
   the container keeps what it was started with. **Untried.** Once for each:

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

**First: an order service that writes `flat-view.json` must run.** An older release does not write it. Then nothing is ever
"flat": the watch says `start` all the time, and the check rings at any stop of the order service, day or night. So do
part C after execution's own deploy, not before. This looks and changes nothing. **Untried.**

```
sudo jq -r .as_of /srv/quantdesk/execution/flat-view.json; date -u
```

*Pass:* two times (UTC), at most a minute apart. `No such file`, or a time that stands still when you run it again: stop
here, and do part C after the order service's deploy.

**Then: the host can ask the egress proxy.** If it cannot, a broker outage with a trade open looks like a server that
cannot speak, and rings after 5 minutes. This looks and changes nothing. **Untried.**

```
curl -s -o /dev/null --max-time 5 -x http://172.30.0.2:3128 -w '%{http_connect}\n' https://hc-ping.com/
```

*Pass:* `403`: the proxy lives, and refuses the host, which is none of its clients. `000`: stop, and do not go on with
part C.

1. See that the watch runs and the check hears it. **Untried.**

   ```
   systemctl list-timers qd-trade-watch.timer --no-pager
   ```

   *Pass:* one line with a next run less than a minute away, and on the website `qd-trade-open` is green with a last
   ping of today.
2. The ring itself, phone on silent and in sleep mode. Only when the first look above passed and nothing is open: without
   `flat-view.json` the watch sends `start` twice a minute, each moves the check's clock, and it **can never ring**. **Untried.**

   ```
   sudo qd-hc-ping qd-trade-open start
   ```

   It prints nothing, **and that proves nothing**: it prints nothing and ends with exit 0 also when the ping key is
   missing or the ping did not arrive. So look at the website now: the check's newest ping is a "start" of this minute.
   If it is not, stop.

   *Pass:* that "start", and 5 to 7 minutes later the phone rings through sleep mode. If it does not ring, look at
   the check's pings: a success ping may have come in between (the hourly one). Then do this step once more. A second
   silence is a failed test: do not arm.
3. **Always, also when step 2 did not ring or you stop here.** Acknowledge the page in Pushover if one came, then bring the
   check back. Without this step the check stays down until the next hourly ping, and one that is down does not ring for a
   trade. **Untried.**

   ```
   sudo qd-hc-ping qd-trade-open
   ```

   *Pass:* on the website the check is green again with a ping of this minute (the command itself prints nothing either
   way), and nothing makes a sound.

### Later, only on the lead's word: Pushover off on `qd-api-desk-watch`

Not part of this install, and not before the order service that writes `flat-view.json` runs. Two conditions: the release in which the host rings for an order service that cannot speak is
live, and the ring of step C2 has been heard once.

On the website switch Pushover off on `qd-api-desk-watch`, and leave Telegram and email on.
*Pass:* the Pushover icon is lit on two rows, `qd-trade-open` and `qd-drill` (paused).

**Until then**, at night: that check also rings when **nothing is open**, if the server, the egress proxy or the api is
silent, or if the system is armed and the api hears nothing from the order service. Look whether a trade is open; if none
is, it can wait until the morning.

## The undo

- **Going back to an older checkout of this repository: FIRST, while flat,** `sudo systemctl disable --now
  qd-auto-arm.timer qd-trade-watch.timer`, **then** pause `qd-trade-open` and the arming's check, if it is made, on the
  website, then the checkout and its own install. **Untried.**
  `qd-install-units` of an older checkout does not take away a unit it does not know: both timers would stay on. The watch is
  then skipped and the check rings on the silence if its last word was "start". And at the next checkout of a newer
  release, until its install, the new program stands beside the older `qd-lib.sh`: it refuses to run, sends nothing, and `qd-trade-watch failed`
  is paged once an hour. So go from a checkout to its install without a stop in between.
- **The quiet hours:** `sudo rm /srv/quantdesk/owner/quiet-hours.env`. **Untried.** The host rings again from the next page
  on; an app rings again once its container is created again.
- **The check**, only while flat: `sudo systemctl disable --now qd-trade-watch.timer`, then pause `qd-trade-open` on the
  website. **Untried.** In the other order the next ping wakes the paused check. With a trade open, leave both alone.
  Then nothing tells the owner of a dead server at night: switch Pushover on `qd-execution` on again.
- **After an undo of the check, the next install switches it on again:** `sudo qd-install-units` enables every timer, and the
  first ping of the watch wakes the paused check. So right after each install, while the undo should stand, do both steps
  again, in this order: `sudo systemctl disable --now qd-trade-watch.timer`, then pause `qd-trade-open` on the website.
  **Untried.** *Pass:* `systemctl is-enabled qd-trade-watch.timer` prints `disabled`, and the check shows "paused".
