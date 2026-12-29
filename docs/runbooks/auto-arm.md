# The night's automatic paper arming: the host side

**State, Mon 28 Dec 2026: released, installed on the host, and drilled; it has not armed a night yet.** The host side
was installed on 27 December (`b6322d09`), with the api (5dc89103) and execution (30b4d4c4) that provide the other side.
The drill below was run on 28 December and passed: "did not arm", one message on the phone, the outside check pinged. The
owner's standing yes has not been given. What is still open, and today's state: [../handover/state-2026-12-28.md](../handover/state-2026-12-28.md).
Steps marked "Untried" below were written before the install; that page says what has run since. D-035 is accepted and on
`main`.

**Installed before the rest is there it does no harm.** While the api, execution's program, the key, the standing yes
or the outside check is missing, a night is red: no request, one message at normal priority with the reasons, exit 0,
no page.

**What the owner sees until everything is in place:** the install switches the timer on, so from the next session on, every
session morning at about 09:40 New York, one Telegram message `automatic arming: did not arm`, with what is missing (for
example no standing yes, or a file that is missing). It makes a sound unless that time lies in the quiet hours
([quiet-hours.md](quiet-hours.md)). Nothing was armed and nothing has to be done. On a day without a session there is
no message. Once this checkout is installed, a night that armed sends one message too, without sound, at about 10:00 New
York: `INFO: automatic arming: armed`. A session morning with no message at all means that the server did not run, or
that Telegram did not accept it: the outside check tells, so it is made before the standing yes is given. When Telegram
did not accept a "did not arm", the unit fails and `qd-alert@` pages it, and the outside check, once it is named, gets
`/fail`.

Paper account only. The host never arms anything: it decides whether the night is green, starts the requester's own
container once, confirms, and tells the outcome. The api and execution check the night again on their side.

## The order of the one install (the same in auto-arm.md and quiet-hours.md)

**Done on 27 December 2026. Do not run it again;** it is kept as the record and for a new host.

The owner's steps, one at a time, while disarmed and flat. "Step" below is a step of "The install, in this order".

1. [quiet-hours.md](quiet-hours.md), part A; and the secret: "Before the checkout".
2. The checkout, the install, the render: step 2.
3. The key id, and the render again: step 3.
4. The look at execution's **new** digest: [quiet-hours.md](quiet-hours.md), "Before part B".
5. **Only when it printed `yes`:** B1 to B3. Otherwise go on without the setting, and leave out B4 and B5 too.
6. The deploys: execution, then the api, then market-data if it has a new digest: step 4.
7. The scopes, and their look: step 5.
8. With the setting: B4 and B5.
9. [quiet-hours.md](quiet-hours.md), part C.
10. The arming's outside check, made on the website ("The outside check", its step 1), and its name: step 6. Then "A drill, on a day without a session". The standing yes last.

## The night, New York time

One unit, `qd-auto-arm.service`, started by `qd-auto-arm.timer` Monday to Friday at 09:40. Its steps run in order, in
one program (`bin/qd-auto-arm`); no step has a timer of its own.

| Time | Step |
|---|---|
| 09:40:00 | **decide**: `qd-arm-decide` measures the host and writes `/srv/quantdesk/auto-arm/decisions/<day>.json`. A day without a session: no decision, outcome "closed day". A half day has a session and is red. Red: outcome "did not arm", told at once |
| 09:47:00 | **look once more**: measured again, the file replaced; red now is "did not arm" |
| 09:48:05 | **request, once**: the requester's container is started (09:48:05 to 09:54:00 only). A mark on the data disk is written first; with it no request is started again that day, after any restart or reboot. Right before the mark live market data and every off switch are read again |
| to 09:58:30 | **confirm**: once the api serves tonight's arming as taken by execution, `<day>.confirm.json` is written beside the decision, after every off switch is read again. The clock is read again once the file is in place: at or after 09:59:00, or when the api's answer is by then more than 60 s old, it is taken away and the night is not confirmed. If execution saw the file in that moment, it keeps the arming; it refuses every entry while the file is gone |
| 09:59:30 | **outcome**: read from the api after its 09:59 deadline (asked again every 15 s until 10:02:00), never taken from the requester's answer |

After a reboot: the timer is `Persistent=false`, so a 09:40 missed while the host was down is not made up for; that
night does not arm and the outside check alarms on the silence. Started by hand after 09:54:00 the unit requests
nothing and tells "did not arm: arming window passed". Started again after the request was sent, it never sends a
second one: it goes on to confirm (until 09:58:30) and to the outcome.

**One run at a time.** The whole run holds one lock, taken before anything is read or removed; `qd-arm-decide` by hand
takes the same one. A second run does nothing, writes nothing, sends nothing and ends with exit 0. If the lock is held at
09:40 by something else (`qd-arm-decide` by hand, or what a killed run left behind), the night waits for it until
09:45:00, or for one minute when it starts later. Still held then: "did not arm: another command on the server held the
night's lock", or "not known" when the request had been sent. So while somebody
runs `sudo qd-auto-arm` by hand, the unit started by the timer ends at once: if that run by hand is then killed, no
outcome is written and only the outside check's silence tells. Do not run it by hand between 09:40 and 10:03.

**The off switches** are the entries off-file, the kill folder, the loss latches, the reconcile block and both
"suspended" markers. One that is set, or cannot be read, after the last look stops the night there: "stopped right
before the request" or "stopped before the confirmation", with the switch named as it was found. Why a night was not
confirmed is kept in `/srv/quantdesk/auto-arm/state/<day>.unconfirmed` and stays that night's answer after a restart.

**The latches** are the files in `/srv/quantdesk/execution/latches`. `week` ends with its week; `day`, `correlated` and
`engine_<name>` with their day. Every other name stands until the owner takes the file away, also one this server does
not know (a newer execution's): the message says which it is, and the decision file has an unknown one's name. Execution's
own books there, `days.json` and `stop_slips.json`, are no latches. The names are one list, `QD_ARM_LATCHES` in
`bin/qd-lib.sh`; the tests hold it to `tests/fixtures/latch-names.json`. Whoever changes a latch in execution runs
`pytest tests/test_auto_arm.py -k latch_names` with `QD_TEST_SRC_EXECUTION` naming its checkout, and adds the name there.
The folder is made with the first file in it: none yet is no latch, as long as `/srv/quantdesk/execution` is there to read.

## The decision

Green is every one of twenty-one items true, each measured at that moment from a file dated today or a live read. An item
that is false, stale, missing or unreadable is red. The file gives every item its value, its source and its age, the
session's kind and close from the calendar (`null` while `session_today` is red), the account label (`account_ref`) and the sha256 of the owner's figures. The
label is the one `QD_ACCOUNT_REF` line of `/srv/quantdesk/owner/execution/account.env`, the file execution takes it from;
missing, empty, or named twice, the item `gateway_ready` is red and the log says why. The api refuses a decision whose
label is not the request's. The file never holds a figure, a secret, an account number, a symbol or a price. The items
and what each reads are listed at the top of `bin/qd-arm-decide`.

`gateway_ready` is red also without **live market data**: no data, or stale data, does not arm (owner decision,
2026-12-26). The decision asks market-data's `/health` at its fixed address, for at most 5 s, and wants a report at most
60 s old that holds each of `entitlement`, `stream_sip`, `stream_opra`, `halts` and `calendar` exactly once, every one
`ok`. Its other checks (request budget, tape, single routes) cost no night, also when `/health` answers 503 because of
one. When that report is good, `/streams` at the same address is asked, for at most 5 s more: the last message of **both**
streams (`sip` and `opra`, `last_message_at`) must be at most 60 s old by the host's clock and not more than 5 s ahead of
it, and so must the answer (`served_at`). A stream that is connected and sends nothing does not arm the night (owner
decision, 2026-12-27); the message then says "no live market data is arriving".

Both are read at 09:40, at 09:47 and once more right before the request. For any other cause the message says "live
market data not ready", with "(no answer)", "(its report is old)", "(a check is missing)" or "(its report is not
readable)" when that is the cause. The log names the checks; for the streams it says `sip_no_data` or `opra_no_data`
(sends nothing), `sip` or `opra` (its time is not there, or is not one), or `streams` (no good answer from `/streams`).

Only during the session can this be green: with the market closed no option data arrives, so `sudo qd-arm-decide` by
hand is then red on `gateway_ready`. The same for a market-data that was started a moment
before and has had no message yet. **A stream that dropped, or was connected again, less than 60 s ago still counts as
live:** only the time of its last message is read, not its state. A market-data without `/streams` (before its pull request 41) makes every night red,
told as "live market data not ready (its report is not readable)".

**What this check cannot show.** Which data arrives. The stock stream (`sip`) also carries every symbol's trading status
and price bands; these alone keep its time fresh, so a fresh `sip` does not prove stock quotes or trades. The options
stream (`opra`) carries only quotes and trades. "At most 60 s old" for the report says nothing about the age of its
facts: market-data stamps the report's time when it is asked, so that limit only catches a wrong clock or a stored copy. The
entitlement is probed about every 10 minutes, and the calendar may be up to 24 hours old. Between the request and the
confirmation neither is read again.

**Why `halts` is in the list.** It is `ok` once the SIP stream has acknowledged the subscription to trading halts and
price bands, on any day, whether or not anything is halted. Without it market-data cannot say that a symbol is trading,
which is part of live data. A market-data whose report has no `halts` (or lacks any other of the five) makes every night
red: `gateway_ready` `missing`, told at 09:40 as "live market data not ready (a check is missing)", and nothing arms
until a release with it runs. Every release of market-data so far has it.

`previous_reconcile_ok` counts only a reconcile that ran at or after 16:00 New York on the previous session's own date,
or on a later date. The job runs at 16:45 on every weekday, half days too. A run by hand before that is red with the
value `before_close`, also when it said OK: it knows nothing of the rest of the day.

`session_today` is green on a full session only: the calendar says that it is no half day, and that it closes at 16:00 New
York. When the two do not agree the item is red, `unreadable` ("market calendar not readable"). When only today's own row
is bad, the session before it is looked at as on any day: a reconcile result that is missing suspends the automatic arming
("suspended", below). The calendar is read when the decision is made, at 09:40 and at 09:47, as market-data holds it at that
moment.

**On a half day the system does not arm by itself:** the item is red with the value `half_day`, and the night ends as "did
not arm" with one message, "half day: the system does not arm by itself". It is never told as a closed day, and that night
cannot be approved (`qd-arm-after-score` refuses it). The next full session is decided as usual, on the last armed
session's score. Arming by hand in the console is as it was. **A half day armed by hand has no score, so the next full
session does not arm by itself and cannot be approved;** the way on is a full session the owner arms by hand, and its score
("After a night that did not pass", below).

`last_score_ok` is the score lock: "After a night that did not pass", below.

The bot's `armed` line counts only with a time of today of its own, the arm-window check only if it ended at 09:15 or
later today, and the clock only while chrony's last update is at most two hours old.

A file with a second JSON document in it is unreadable, and so red, wherever one is read. **Limit:** the same key twice
in one object is not seen: `jq` keeps the last. Our own services write these files.

A red decision is final for the night: the unit does not measure again after it. That includes a red decision made by
hand that morning with `sudo qd-arm-decide`, also before 09:40.

## The outcome, exactly one

`/srv/quantdesk/auto-arm/state/<day>.outcome` (root only):

| Outcome | Means | Message | Outside check |
|---|---|---|---|
| `armed_confirmed` | the api serves the arming as armed and taken after 09:59, its switch is on, execution left no "suspended" marker, and root confirmed it in time. Also when the owner withdrew the standing yes after the take: by rule tonight still runs and later nights do not (`note` in the file and the log says it) | ONE, `INFO: automatic arming: armed`: never a sound, sent last, and whether it leaves changes nothing (the file's `message` stays `none`; `<day>.armed-message` beside it says `accepted` or not) | success |
| `closed_day` | no session today | none | success |
| `did_not_arm` | with its reasons: the red items, or the window passed, the request refused, the arming not taken by 09:59, taken and let go again, taken and then suspended or stopped, or taken and not confirmed (stopped, too late, the api's answer more than 60 s old when the confirmation was to be written or was just in place, or the confirmation could not be written), or the night's lock held by another command. Not when execution saw a confirmation that was taken away again: it then keeps the arming, with every entry refused, and the night is `not_established` | ONE, `NOTICE: automatic arming: did not arm` (Telegram: silent in the owner's quiet hours, with sound outside them, [quiet-hours.md](quiet-hours.md)) | success when the pager accepted the message, otherwise `/fail` |
| `not_established` | none of the three could be shown: the api was not readable after 09:59, its switch was not known, or it served as armed an arming root did not confirm | ONE, `NOTICE: automatic arming: not known`, with why; it does not claim that the night armed or did not | `/fail`, and the unit fails |

The night's own fields go first: no state of the switch makes up for an arming that is not served as armed and taken.
A switch that is missing, or has no `ended_by`, is not known; it is asked again until 10:02:00 like an api that cannot
be read. It is never read as "the owner withdrew".

When the request was refused, or turned away without using the night's one attempt, the message also gives the codes the
requester was answered with, at most five and then how many more, for example `arm request refused (SETTINGS_CHANGED)`.
Two codes get a sentence of their own instead, because the owner has to act: the night is shut until a new yes is given
in the app. `ATTEMPT_UNREADABLE`: an arm request on record cannot be read. `ATTEMPT_AHEAD`: one dated for a later day is
on record, from a clock that was ahead; first see that the server's clock is right (`chronyc tracking`), then give the
new yes. The codes are in the log and in the outcome file (`request_codes`) too. Only the codes of a fixed list are copied
(`QD_ARM_CODES` in `bin/qd-lib.sh`); anything else is said as "other reason". The codes decide nothing: armed or not is
read from the api. **A new code in the api, core or execution is "other reason" here until it is in that list.** The
tests hold the list to `tests/fixtures/arm-codes.json`, and to the services' own source where it lies beside this
checkout; this repository's CI has no such source. So whoever changes a code runs, in this repository,
`pytest tests/test_auto_arm.py -k every_code` with `QD_TEST_SRC_API`, `QD_TEST_SRC_CORE` and `QD_TEST_SRC_EXECUTION`
naming the three checkouts. The words the api only says at the owner's own Stop are left out by name, each with its
reason (`OWNERS_STOP` in that test). Its answers to the owner's own arm, yes and Clear (`OWNERS_ASK`) are in the list
although the night's request is never answered with them; a test says when the api uses any of these anywhere else.

The message names each reason in fixed words, by what was measured: a file that is missing, old or not readable is said
as that, never as "in force", "not flat" or "do not match". It carries no symbol, price, account or host name. A unit that fails is
paged by `qd-alert@` as every failed unit is. A run that died without an outcome sends `/fail` from its `ExecStopPost`.

## After a night that did not pass

**The score lock.** The night arms by itself only when the last armed session was scored `pass`. The score is the result
research writes once for every full session, when the evening command (`sudo qd-rehearsal`) is run:
`/srv/quantdesk/research/research/reports/armed/options_clone/<day>.json`. **So every full session must be scored before
09:40 New York of the next one.** Without a score that night does not arm.

| The newest results before tonight | `last_score_ok` | The word in the decision | The message |
|---|---|---|---|
| `pass` | green | `pass` | |
| `fail`, `insufficient` or `closed`, and the owner approved this night after it | green | `approved` | |
| `fail` | red | `fail` | the last armed session's score was FAIL |
| `insufficient` | red | `insufficient` | the last armed session's score was INSUFFICIENT |
| `closed` | red | `closed` | the last session has a closing report in place of a score |
| `not_armed` | the one before it decides, and so on back | that one's | that one's |
| a full session with no result | red | `not_scored` | a full session has no score yet |
| a half day that execution was armed on, by hand or by itself (its own journal says) | red | `half_day_armed` | a half day that was armed has no score |
| a file that is a link, too large, not JSON, of another day or record, of a day with no session, with an unknown verdict, or that contradicts itself; a folder that is a link or cannot be read; a half day of which execution's journal cannot say whether it was armed | red | `unreadable` | the last session's score is not readable |
| the calendar cannot be read | red | `unreadable` | the last session's score not known: market calendar not readable |
| only `not_armed` for as long as the calendar goes back (a week), and before that a `pass` | red | `too_old` | the last armed session's score is over a week old |
| no armed session was ever scored | red | `never_scored` | no armed session has ever been scored |

- `not_armed` neither blocks nor clears: a `fail` stays in force until an armed session after it passes.
- `closed` is the closing report of a superseded experiment. It takes the place of that day's one result and is written
  before anything of the day is looked at, so that session may have been armed and gone wrong: red.
- Half days are never scored; for a past day the calendar's half-day mark alone says which it was. One that was not
  armed is walked past. **One that was armed blocks, and cannot be approved:** the way on is a full session the owner
  arms by hand, and its score.
- `never_scored` cannot be approved, for there is no result to name. The way in is a session the owner arms by hand, and
  its score.
- The records whose results are known are a fixed list (`QD_ARM_SCORE_RECORDS` in `bin/qd-lib.sh`). **A new experiment, or
  a change to the shape of research's result, needs a change here first:** until then its results are `unreadable`, no
  night arms by itself, and no approval is possible.
- The lock is only for the automatic arming. Arming by hand in the console is as it was.

**Approving one night.** Only the owner, on the host. **The latest time is 09:39:59 New York of that night
(01:39:59 the next morning in Sydney while Sydney is 16 hours ahead), and before any decision of that night is written:**
`sudo qd-arm-decide` by hand that day writes one, and from then on an approval is refused. **Untried.**

For the session of 29 December after the result of 28 December: before 01:40 Sydney on 30 December.

1. Read that night first, all of it: what the evening command printed, the result file, and what was done about it. An
   approval without knowing why the night did not pass is the thing this lock is there to prevent.
2. Ask what the coming night rests on (it writes nothing, exit 3):

   ```
   sudo qd-arm-after-score <night, YYYY-MM-DD, New York>
   ```

   *Pass:* it names a session, its verdict and the file, and prints the command of step 3 whole.
3. Type that command:

   ```
   sudo qd-arm-after-score <night> <that session> <its verdict>
   ```

   *Pass:* `approved: the night of <night>, once, ...`, exit 0. Anything else: nothing was approved, and the line says why.

It arms nothing by itself: every other item must be green and the standing yes in force. It counts for that night alone and
after that result alone, and can be given at most four days ahead. A day that the calendar marks as a half day is refused;
the closing time of a later day is judged by that night's own decision. The record is root's,
`/srv/quantdesk/auto-arm/approvals/<night>.json`; the act is a line in `/srv/quantdesk/deploy/deploys.jsonl`
(`arm-after-score`). A record that is not root's, not whole, of another night or another result, or too old is void: the
night is red and the message adds "the approval on the server does not count for tonight". A session with no readable
result cannot be approved: score it first. To take an approval back before 09:40: `sudo rm` that record; after that,
the off switches above.

**A red decision is final:** an approval given after 09:40, or after `sudo qd-arm-decide` by hand that day, comes too late.

**Installing it (not done).** The api asks for exactly the items it knows (`ITEMS` in its `standing.py`), so its list needs
`last_score_ok` as well. With only one side installed, whichever it is, the api refuses every request with `DECISION_RED`:
no night arms by itself, one message says "arm request refused (DECISION_RED)", and arming by hand still works. Order:
while disarmed and flat, outside the deploy window, this repository first (`qd-install-units`), then the api, both before
the next 09:40. Going back: both, in any order; one alone arms nothing. Execution reads no item and needs no change.

## The outside check: its name is a setting

The unit pings ONE healthchecks.io check. This repository does not create it and does not name it: it is an
additional check, and no existing job loses its own (owner decision, 2026-12-26). The project is full with 20, so room
is made first: [quiet-hours.md](quiet-hours.md), part A, step 1. The name is one line in the root-owned file
`/etc/quantdesk/auto-arm`:

```
QD_AUTO_ARM_CHECK=<the check's slug>
```

**How the owner makes the check** (website; after quiet-hours.md, part A, and before step 6 of the install below).
**Untried.**

1. In the **same** healthchecks.io project as the others (the server has one ping key), add a check. Name and slug: the
   owner's choice, both the same, beginning with `qd-`, then only small letters, digits and hyphens (example:
   `qd-auto-arm`). Kind **Cron**, schedule `40 9 * * 1-5`, time zone **America/New_York**, grace **25 minutes** (the last
   ping of a night is at 10:03), not paused. Telegram and email on, **Pushover off**: a night that did not arm never
   rings. A new check may get every integration by default (not checked): look at the row.
   *Pass:* the project shows the check with these values, 22 checks in all (`qd-trade-open` among them), and no lit
   Pushover icon on its row.

A check that was never pinged does not alarm. The drill below, after step 6, sends its first ping.

**Without the file** (not set up yet) no ping is sent, and a closed day or a "did not arm" whose message was accepted
ends well; an armed night without it, or a message not accepted, fails the unit, which pages. **With a name in it that
is not a slug** every night fails and pages: a setting that is there must work. So write the file before the standing yes
is given: until then nothing outside the host notices a night that never ran. The check must reach the owner by a channel
that does not depend on the host's pager credentials: it is what speaks when the message could not be sent.

## Before the checkout

The secret **`qd-execution-auto-arm-key`** must exist in Secret Manager, bound to the host's account, BEFORE this
checkout reaches the host. The render reads the manifest from the checkout, so the new line counts from that moment, not
from the install. Create and bind it as `gcp/project-bootstrap.md` section 4 does for the others.

This command only looks (it prints who may read the secret, never its value; run it where `gcloud` is signed in):

```
gcloud secrets get-iam-policy qd-execution-auto-arm-key --project <PROJECT_ID> \
  --flatten='bindings[].members' --filter='bindings.role=roles/secretmanager.secretAccessor' \
  --format='value(bindings.members)'
```

- **Pass:** a line `serviceAccount:<the host's service account>`, the same account the other secrets are bound to.
- **`NOT_FOUND`:** the secret does not exist. **Nothing printed, or another account:** it is not bound. In both cases
  stop: do not update the checkout.
- **Skipped:** Secret Manager answers 403 for the name, and one 403 refuses the whole render. Every 15-minute render
  then refuses and pages; the running containers keep their files, but after a reboot `/run` holds no secret and no
  container starts, until the binding exists or the checkout goes back.

A secret that is bound but has no version yet does not refuse the render: no file is written, only the requester's
container cannot start, and that night does not arm. The command does not show whether there is a version.

## The install, in this order

**Done on 27 December 2026. Do not run these steps again on the host that has them.**

**The scopes come after the new api, never before.** The api refuses its whole scopes file when it holds one word it does
not know, and answers 503 to every machine: the order service, market-data, the bot and the console. The api that runs
before this release does not know `auto_arm`, `arm_taken` and `auto_suspended`.

1. "Before the checkout" has passed.
2. The checkout, then the install and the render. **Untried.**

   ```
   sudo /srv/quantdesk/infra/bin/qd-install-units
   ```

   (The checkout's own copy: the installed one is the previous release's.) *Pass:* it ends with exit 0 (`echo $?` prints
   `0`). Then:

   ```
   sudo systemctl start qd-secrets.service
   systemctl show -p Result qd-secrets.service
   sudo ls -ln /run/quantdesk/secrets/execution/qd_auto_arm_key
   ```

   *Pass:* `Result=success`, then one line that begins with `-r--------` and names the owner `10020`. `No such file or
   directory`: the secret has no version yet; add its value (`gcp/project-bootstrap.md`, section 4) and render again.
3. The same key under the id `auto-arm` in the api's key map, then the render again: [routine-ingest.md](routine-ingest.md),
   steps 5 and 7, with these changes. **Untried.**

   - **Step 5:** generate no key. In Cloud Shell, instead of the line `read -rs -p "routine key ...`:
     `k_rt=$(gcloud secrets versions access latest --secret=qd-execution-auto-arm-key)`. It prints nothing. In the
     commands `{routine: $ENV.RT}` becomes `{"auto-arm": $ENV.RT}`, and `(.routine | type == "string")` becomes
     `(.["auto-arm"] | type == "string")`. *Pass:* the list of ids after equals the one before plus `auto-arm`.
   - **Step 7:** `has("routine")` becomes `has("auto-arm")`, and **leave out its last two lines, the restart of the api**
     and the look after it: step 4 below creates the api again. *Pass:* `map ok`.

   The id alone may go in early: a key without an entry in the scopes is refused, and nothing else changes. **No scopes
   yet.**
4. The deploys, one after the other, each only when the one before has passed. **Untried.**

   ```
   sudo qd-deploy execution sha256:<new digest>
   sudo qd-deploy api sha256:<new digest>
   ```

   *Pass:* `execution now runs <new digest>`, then `api now runs <new digest>`. Both have the decisions folder only once
   their container is created again, and only a **new** digest does that: `already runs ...; nothing to do` (exit 0) means
   that the container is the old one, without the folder. Then market-data the same way, if it has a new digest.
5. The scopes, only when step 4 ended with `api now runs <new digest>`. In `/srv/quantdesk/api/config/scopes.json`: a new
   entry `auto-arm` with `control` `["auto_arm"]` and `read` `["control"]`, nothing else; and in the entry of the order
   service (`gateway-1`) the two `ingest` words `arm_taken` and `auto_suspended` beside those it has. Without them no
   take is noted and no night is ever armed. The api's `config/scopes.example.json` of the same commit shows both. This
   makes a copy, checks it and puts it in place in one move; the old file is kept. Run it once: a second run would keep the
   new file as the old one. **Untried.**

   ```
   d=/srv/quantdesk/api/config
   sudo cp -p "$d/scopes.json" "$d/scopes.json.before-auto-arm"
   sudo jq '.keys["auto-arm"] = {"control": ["auto_arm"], "read": ["control"]} | .keys["gateway-1"].ingest |= (. + (["arm_taken","auto_suspended"] - .))' "$d/scopes.json" | sudo tee "$d/.scopes.new" >/dev/null
   sudo jq -e '(.keys["auto-arm"] == {"control": ["auto_arm"], "read": ["control"]}) and (["arm_taken","auto_suspended"] - .keys["gateway-1"].ingest == [])' "$d/.scopes.new" && sudo chown 10010:10010 "$d/.scopes.new" && sudo chmod 0600 "$d/.scopes.new" && sudo mv -f "$d/.scopes.new" "$d/scopes.json"
   ```

   *Pass:* `true`. Anything else, or nothing: `scopes.json` was not touched; `sudo rm -f "$d/.scopes.new"`, and stop.
   **The way back:** `sudo mv -f "$d/scopes.json.before-auto-arm" "$d/scopes.json"`.

   The api reads the file again by itself. Then look at once. **Untried.**

   ```
   sleep 90; sudo docker compose -p qd-platform logs --no-log-prefix --since 80s api | grep -E 'scopes_unavailable|KEY_SCOPE|auto_suspended'
   ```

   *Pass:* one or two lines with `auto_suspended` and the outcome `stored` (the order service sends that report every
   minute), and none with `scopes_unavailable` or `KEY_SCOPE`. `scopes_unavailable`: the way back above, at once.
   `KEY_SCOPE`: a word is missing at the key it names. **Nothing printed proves nothing:** no machine asked in that time; look again.
6. The outside check's name. The check itself is made first: "The outside check: its name is a setting", its step 1, passed. **Untried.**

   ```
   printf 'QD_AUTO_ARM_CHECK=%s\n' '<slug>' | sudo install -m 0644 /dev/stdin /etc/quantdesk/auto-arm
   sudo cat /etc/quantdesk/auto-arm
   ```

   *Pass:* exactly one line, with the check's slug. Then the drill below. The standing yes last.

**Going back to an older api:** take the entry `auto-arm` and the two `ingest` words out of the scopes first
([rollback-drill.md](rollback-drill.md), "Scopes before an api rollback").

The timer is new, so installing it starts nothing: it first runs at the next weekday 09:40 New York. A timer that was
stopped by hand and is enabled again may run its service at once; for this one, outside 09:40 to 09:54 on a session
day, that run requests nothing.

## A drill, on a day without a session

**Never from 16:00 Sydney (midnight New York) before a session:** a red decision made by hand is final for that night.
Run on 28 December 2026, before that hour, and passed.

For a weekend or a holiday, by New York's date, with nothing armed. It proves that the programs start, that the host's
calendar is read, and that a closed day sends nothing. It does not prove a request, a confirmation or a message. Every
file it leaves carries its own date, so the next session's night starts clean. Both commands are **untried**.

**Never on a session day:** a red decision made by hand is final for that night.

1. `sudo qd-arm-decide; echo "exit $?"`
   *Pass:* the last two lines are `closed` and `exit 4`. No message, no decision file. `red` and `exit 3`: the calendar
   could not be read, or the day has a session; stop. The red decision counts for that New York date only.
2. After 09:40 New York time of that day (earlier the unit ends at once and writes nothing):
   `sudo systemctl start qd-auto-arm.service; sudo sh -c 'cat /srv/quantdesk/auto-arm/state/*.outcome | tail -n 1'`
   *Pass:* a line with that day's `ny_date`, `"outcome":"closed_day"`, `"message":"none"`, and `"ping":"not_set_up"`
   while no outside check is named (`"ok"` once it is). The phone stays silent.

To see that the kill folder's lock file is there (looks only; the decision does not count it as a kill):

```
sudo ls -l /srv/quantdesk/control/.lock
```

*Pass:* one line that begins with `-rw-rw-r--`. `No such file or directory`: no program has set or cleared a kill yet;
the first that does makes it.

## Switching it off, without an install

```
sudo systemctl disable --now qd-auto-arm.timer
sudo systemctl stop qd-auto-arm.service      # only if it is running now
```

Nothing else starts the unit and nothing else reads what it writes except the api and execution, for which no decision
and no confirmation mean no automatic arming. Everything else goes on working. An outside check, once named, must be
paused by the owner: it alarms on the silence. This does not end an arming already given: that is `disarm` or the kill
switch.

- The next install (`sudo /srv/quantdesk/infra/bin/qd-install-units`) of a checkout that has the timer switches it on again. To keep it off, disable it again
  after the install.
- **Going back to an older checkout: FIRST, while flat, disable both timers that it does not have:**
  `sudo systemctl disable --now qd-auto-arm.timer qd-trade-watch.timer` (then pause the checks of both on the website;
  [quiet-hours.md](quiet-hours.md), "The undo"). **Untried.** `qd-install-units` does not remove a unit of
  `systemd/` that the older checkout does not have: the timer would stay on with a program that no longer fits the
  older `qd-lib.sh`. If it was forgotten, the unit is skipped every weekday (`ConditionPathExists` on the program in
  the checkout): nothing runs and nothing pages, but the outside check alarms on the silence. After the disable the
  files left behind start nothing.

## What the owner does by hand, and what never (26 December 2026)

- Nothing is bought, sold or cancelled by hand in the paper account: [kill-and-flatten.md](kill-and-flatten.md), "The hand rule".
- **A Stop is pressed at once when it is needed**, also while another request still waits. Then look: the console must
  show it as in force. If not, press it again, or press Disarm. If Stop gives no answer, press Disarm.
- **After Disarm or Withdraw, look** that the console shows it as off, and once more about a minute later.
- After a Disarm or a Withdraw in the night, do not arm by hand again in the same night.
- "Suspended" is not "off": a new yes lifts it. Only Withdraw or a Stop is sure.
- After a fault, switch automatic arming on again only once its cause is fixed.
- The morning page says "entry outcome unknown": tell the lead first. Only when nothing is held, no order works and the
  desk is disarmed is the order service restarted, before the next arming. Not after `DATABASE_LOST_NOT_LATCHED` or
  `LATCH_UNREADABLE`, and a plan that is `unresolved` is not changed by it. Clearing the latch alone leaves the bot
  blocked without a page.

## Suspended: two markers, one rule

`not_suspended` is red while either marker is there, and red when either cannot be read.

- **Execution's**, `/srv/quantdesk/execution/auto-arm-suspended`: execution writes it on its own stops and removes it
  by the rule below. The host only reads it.
- **The host's**, `/srv/quantdesk/auto-arm/suspended`: written by `qd-arm-decide` when the previous session has no
  reconcile result at all. Without it that stop would be forgotten a day later.

No host command clears a marker; `sudo qd-kill clear` does not. A marker is over when the owner switches automatic
arming on again, which is a new standing yes: the api's state then shows `granted_at` later than the marker's time, and
the marker's owner removes it (the host's at the next decision, once its session is no longer the previous one; on a day
whose own calendar row is bad it stays until a later decision).

A marker that is empty or cannot be read is never over by that rule: it has no time to compare. It stays, and the
night stays red, until the owner removes it on the host, after reading why it is there:

```
sudo rm /srv/quantdesk/auto-arm/suspended
```

and for execution's marker in the same state, `sudo rm /srv/quantdesk/execution/auto-arm-suspended`.

## The pager check's exit 3

`qd-execution-pager-check.service` takes the 09:05 check's exit 3 as success, so that a refused test page does not ring
in the night. Here the same result is red (`pager_passed_today`), and the night's message then goes out on the channel
that may be the broken one: when the pager does not accept it, the outside check gets `/fail` and the unit fails. So a
failed pager check is no longer silent on a session morning, provided the outside check above exists and reaches the
owner on its own channel.

## What the other services must provide

Nothing here invents the other side; each item is red, or the outcome not established, until it exists.

- **The requester's program**, in execution's image as `python -m quantdesk_execution.auto_arm`. The container is the
  compose service `auto-arm` of `compose/qd-execution.yaml`: its own key and nothing else secret, one fixed address no
  proxy rule names, the decisions folder read-only, never started by `up` and never restarted. Two arguments:
  `request` sends the one request, inside its own window and once a night by its own mark in
  `/srv/quantdesk/auto-arm/requester`, and prints one JSON line whose `result` is kept for the record (`requested`,
  `refused`, `unclear`, `already_sent`, `outside_window`, `no_decision`, `mark_unreadable`, `mark_unwritable`); it
  decides nothing. `state` prints one JSON line, `quantdesk/auto-arm-state@1`: `ny_date`, `ts` (when the api
  answered), `granted`, `granted_at`, `grant_figures_sha256`, `night` {`attempted`, `refused`, `armed`, `taken`,
  `judged`}, `switch` {`state`: `on`, `off`, `suspended` or `not_known`; `ended_by`: null or an object}, and `outcome` as the api gives it (`taken`, `did_not_arm`, `pending`): without it an arming taken and let
  go again before 09:59 is told as "arming not taken by 09:59". **`granted_at` is needed for the host's marker to end** (below): without it
  the marker stays, and every night stays red, until the owner removes the file. **Without `switch` no night is ever
  `armed_confirmed`**. The install switches this unit on before that release is there; until then every night is red and
  says so ("The install, in this order"). Unknown keys are ignored. A line
  of more than 2,000 characters is not read, and the log says how long it was; the longest real one has under 700.
- **The api**: reads the day's decision itself; serves the state above, where `judged` is true only once it has applied
  its 09:59 rule to tonight's arming (kept because execution reported it taken, or withdrawn); hashes the grant's six
  figures by core's canonical JSON, as `qd-arm-decide` does; does not use the night's one attempt up on a request
  outside its window.
- **Execution**: the marker above; `/srv/quantdesk/execution/flat-view.json`,
  `quantdesk-execution/flat-view@1` with `ts`, `as_of` (the last good read of the broker behind it, as its reconcile
  gives it; never the time of writing), and `positions` and `working_orders` as whole numbers, rewritten at least
  every minute. The decision believes it, and the reconcile check, only while the readiness document's `broker_view`
  check is ok: a gateway that cannot read the broker goes on serving its last view; its report to the api that it took the arming; no entry until it reads the day's confirmation file.
  A dated result file of its 09:20 check would be better than systemd's record of the unit, which a reboot forgets.
