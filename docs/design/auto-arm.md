# Automatic paper arming and unattended sessions: design and evidence

**The design, with its history. Built, released and installed on 27 December 2026; today's state is in
[../handover/state-2026-12-28.md](../handover/state-2026-12-28.md).** The notes below keep the state of their own date.

Draft for the owner, Fri 25 Dec 2026. The owner accepted D-035: on 26 December 2026 he had it merged on
his written instruction, after the design. It takes effect when it reaches `main`. What is built already is said in the
notes "Code, 26 Dec". Times are New York unless they say Sydney (New York + 16 hours until 13 March 2027). Findings come from code, simulations and
test rigs on private copies. **Nothing was checked on the host or at the broker.** No figures or account numbers belong on this page.

**Updated 25 Dec 2026 after a review of this design** (the next section). Where a line changed, a "Changed 25 Dec" note
under its table or paragraph says what it said before and why. The section numbers, P1 to P9 and F1 to F12 are kept.
**Changed again the same day** by the owner's second answer on a database that fails while a trade is open (the rule
comes from pull request 189, part 1): F5, section 5, the drill of section 9 and item f. Those notes say "Changed 25 Dec,
second answer".
**Changed 26 Dec 2026** by the owner's decisions on lines d, g and i (an extra outside alarm; a new scoring record). Those
notes say "Changed 26 Dec".
**Brought to the code's state the same day**, in sections 2 and 3 only (and P6's line in the first table, F11, and the
reconcile marker of section 5): the note
"Code, 26 Dec" says what is built, and where. Built means written and tested on a branch. It does not mean reviewed,
released, installed or proven.
The decision record is D-035, `docs/decisions/D-035-automatic-paper-arming.md`, in its own pull request. The owner
accepted D-035: on 26 December 2026 he had it merged on his written instruction, after the design. It takes effect when
it reaches `main`.

Code references are repo-relative, at each repository's `integration` branch on 25 Dec 2026 (api `20a44ed`,
execution `243488c`, core `db5e664`, clone `57f5c8d`, research `d4b54a5`, market-data `50e669b`, infra `6735283`),
unless a line says `main` or names a patch of `docs/design/auto-arm/`. In execution and the clone a bare path is under
`src/quantdesk_execution/` or `src/quantdesk_options_clone/`.

## Challenge of 25 December: what changed

A review on 25 December read every claim of this page against the code, and a second reading checked the findings
without seeing them first. "One reading" below means nobody confirmed it a second time. Nothing was run on the host.

| Item | Verdict | In one line |
|---|---|---|
| P1 Grant | kept, one line corrected | no service key can reach the owner's route; root on the host is above it, and the host is trusted |
| P2 Evidence | corrected | there is no retry job: a 09:05 New York pager check that fails once is red, and that night is not armed |
| P3 Decide | corrected | the api must read the decision file itself; in the prototype it takes the requester's word |
| P4 Arm | corrected | the window is 09:48 to 09:55 New York; a request outside it must not use the night up |
| P5 Take | kept | fails closed: a single failed read during the take ends that night's attempt |
| P6 Confirm | kept as designed, one word corrected | not built on 25 Dec, built since (section 2); a missing confirmation drops the arming for the night and suspends nothing |
| P7 Run | corrected | the flatten starts at 15:10 New York, the flat check is 15:20; on its expiry day a contract is flat by 14:45 |
| P8 Stop | corrected | one class only, until the owner; each side holds its own stops durably |
| P9 After | corrected | scoring is the owner's own command, not a job; no night's green may depend on a score |
| F1 | kept, mechanism corrected | one re-sender, the clone; execution runs a re-post again |
| F2 | fault kept, fix corrected, "30 s" struck | relink from the outbox; after a restart at least two minutes can pass without a stop |
| F3 | kept, wider, cause corrected | the clone never gets the broker's mark; execution publishes it |
| F4 | kept, widened | more saves than one can stop an exit |
| F5 | fault kept and restated; the fix is now a must-hold item | the risk is larger than written; the owner decided on 25 Dec: execution closes the trade, with a cut-off |
| F6 | kept, simplified | execution flattens a silent engine's own trades; the bound is about 12 minutes |
| F7 | corrected | closers already exist; no new one is added |
| F8 | kept, source named | loss limits are judged while a position is open, from the day's journalled arming record |
| F9 | corrected, no build | the stop already goes back in the normal case; two gaps are refused on purpose |
| F10 | corrected | after a reboot the clone's session is not started again and nothing installed notices |
| F11 | kept | one outside check, pinged with the night's final outcome |
| F12 | corrected | cause named; the rule "never start a group of timers together" is kept |
| B1 | corrected | the lock budget does not bound the poll's broker reads |
| R1 | kept | failing tests are up |
| M2 | kept, fix corrected | the clone records the quality codes with the age; research maps only the stale code |
| Three broker refusals | kept as today, plus the suspension | new on this page |
| Green list (section 3) | corrected | six items sharpened; "the off-host alarm answered" struck |
| First-trade rule (section 3) | corrected | the existing closers act; the 10 s figure is the scorer's measure |
| Stop rules (section 5) | corrected | one class |
| Trap 1 | kept, stronger | an execution rollback needs the grant revoked and the scope removed first |
| Trap 2 | corrected | there is no "signed record's type": one named exception, one allowlisted line |
| Trap 3 | kept | an automatic arming scores `fail` today; the scorer holds one execution digest |
| Trap 4 | kept | |
| Trap 5 | kept, incomplete | the full list is the table of the decision record |
| Trap 6 | corrected | an arming runs for 6.2 hours or more; the ceiling on the host is not known |
| Trap 7 | struck | the arming always ends at 16:00 New York; no calendar is read on the arm path |
| Trap 8 | corrected | the hash of the figures is a tripwire and no secret |
| Trap 9 | kept | the host report stays off |
| Trap 10 | kept | three limits, not two; not changed this weekend |
| Section 8 | corrected | the full run: 129 changes, 64 not caught |
| Section 9, items 3 and 5 | corrected, narrowed | only 24 Dec, through the replay, if the owner fetches the files; one drill widened |

## 1. The owner's decisions, 25 Dec 2026

1. QuantDesk arms itself on **paper** when every check is green. If anything is not green, stale or unreadable, it does
   not arm, and his phone is told.
2. **Target: the full session of Mon 28 Dec 2026.** He sleeps through it. No arming by hand, no one watching.
3. He switches it on **once**, with his one-time code. No weekly or nightly renewal.
4. After a fault, a kill, a disarm or a loss limit it stays off until the cause is fixed and he switches it on again.
5. Read-only agents audit every session, one after another, and report to him.
6. After a few clean weeks, a fixed list of small safe repairs may run without asking him. Not part of this work.
7. Real money is a separate decision. Nothing here applies to it.

## 2. The protocol

| Step | When (New York) | What | Holds because |
|---|---|---|---|
| P1 Grant | once, daytime | Owner route with one-time code. Stores account, `paper`, limits and their hash | no service key can reach it (root on the host is above it, and the host is trusted); one audit row |
| P2 Evidence | 09:05 to 09:38 | pager check (09:05, **no retry**: a failed check is red), arming check (09:20), clone ready (09:25), turn-up | result files dated today, never the clock alone |
| P3 Decide | 09:40, and again at 09:47 | root writes one dated decision to a root-owned file. Green only if every item in section 3 is true; the second look measures everything again and replaces the file, and red at either look ends the night. **The api reads that file itself** and refuses a decision that is not today's, not fresh, not green on every item, or that does not match the figures hash | root-owned folder; the arming key cannot write it, and holding that key is not enough to arm |
| P4 Arm | 09:48 to 09:55 | the unit waits until 09:48:05 and starts no request at or after 09:54:00. Right before the request it reads the off switches and live market data once more. A separate container with its own key and one route sends **one** request. The api reads the decision, checks its own state again and writes attempt and arming together | one attempt a night; a request outside the window is refused and does not use the night up |
| P5 Take | within 60 s | execution takes it once. Paper only, no kill since issue, and only if its suspended marker can be read and written. A refusal is final, also when its cause was one failed read; only a start that is not finished, and until 09:57 an account that cannot be read, are asked again at the next poll. Never restored after a restart | the day's mark is on disk before it is judged |
| P6 Confirm | by 09:59 | a second check confirms the arming: root writes the confirmation until 09:58:30, and one that is not in place before 09:59:00 is taken away again. **No entry before it.** No confirmation: execution drops the arming for the night. Built, not released (Code, 26 Dec). Also: with no take report from execution by 09:59 the api **withdraws** the arming | fails closed if the job or the api dies |
| P7 Run | 10:00 on | entries to 14:30; the flatten starts at 15:10 and the flat check is 15:20; execution's backstop 15:50. On its expiry day a contract is flat by 14:45, in the clone and in execution | section 4 |
| P8 Stop | any time | one class: until the owner (section 5). A stop on execution's side (a disarm, kill or latch) leaves execution's durable "suspended" marker; the owner's own disarm is held by the api. No automatic arming while either stands; only the owner clears it | a file of execution's and the api's audit row, not one report between them |
| P9 After | 16:45 on | reconcile (no retry job), facts file, audit agents from 19:00. Scoring stays the owner's own evening command | no night's green depends on a score |

P3, P4, P6 and the reading of the outcome are **one systemd unit** running its steps in order, not four timers. P2's
turn-up check keeps its own unit; the decision reads its two facts again itself. In a simulation of a slow night,
separate timers overlapped and the confirmation came after entries had opened.

**A missing or late confirmation, by itself, writes no suspended marker.** Execution drops the arming for that night and
the outcome is "did not arm", one message. No trade was possible before the confirmation, so the market saw no failure;
and with a marker here a single late message would end all later automatic nights. **Every real fault or kill does write
the marker, whenever it happens, armed or not:** before the take, between the take and the confirmation, and after the
arming has ended (an end-of-day reconcile mismatch, a position held overnight). This is a reading of the owner's rules 1
and 4; he said yes to it on 27 Dec ("Open for the owner", line n).

**Changed 25 Dec.**

- **P1.** Said "no machine key can reach it". Service keys are refused before anything else is read (api
  `src/quantdesk_api/security.py:159-162`), but root on the host stands above that route. The host is trusted; the line
  now says so. One reading.
- **P2.** Said "one retry 09:13". No such job exists, and the renderer refuses two whole times in one calendar entry
  (infra `bin/qd-render-units:70-71, 141-142`). A retry would be a new job with a new name. For Monday there is none.
  The check's own failure is treated as a success by its unit (`bin/qd-render-units:90-94`). Confirmed by a second
  reading.
- **P3.** Said "the arming key cannot write it" and, in P4, "the api checks all again". The prototype's api checks only
  its own state (`docs/design/auto-arm/prototype-api.patch:305-367`); the green decision is read by the requester
  (`prototype-execution.patch:118-145`). So the api must read the root-owned file itself. Confirmed by a second reading.
- **P4.** Said "after P3, by 09:55". The prototype accepts a request only from 09:48 to 09:55 on both sides
  (`prototype-api.patch:234, 317`; `prototype-execution.patch:56`), so the unit waits. The attempt is written even when
  the window is the only fault (`prototype-api.patch:311-312, 357-363`): a request at the wrong time must not count as
  the night's one attempt. Confirmed by a second reading.
- **P5.** Kept. Added in words: a single failed read during the take ends that night's attempt. A false "did not arm" is
  accepted; a wrong arming is not. One reading. The marker condition comes from P8.
- **P6.** Kept as designed, with one word corrected and "not built" added. Said "no confirmation: execution disarms
  itself". A disarm would suspend (P8) and end the later nights; execution drops the arming instead (the paragraph
  above). Not built: neither the prototype nor execution has a confirm state, and entries are allowed as soon as
  execution is armed (execution `gateway.py:682-683`). Execution reports only a disarm to the api
  (`api_client.py:119-129`), never a take, so the api would go on showing "armed" for an arming that execution refused
  or never took. Added rule: with no take report by 09:59 New York the api withdraws the arming and then serves no arm
  record; an execution that reads none lets its arming go (`gateway.py:926-931`), ahead of the clone's first entry at
  10:00 New York, and the phone message then matches the truth. If the api is down at 09:59, execution finds no readable
  source and keeps entries off (`gateway.py:919-924`); the confirm lock in execution holds either way. Tests wanted:
  when the take report is lost there is no entry and exactly one "did not arm" message; a late confirmation alone does
  not suspend; a kill between the take and the confirmation does. Confirmed by a second reading.
- **P7.** Said "flat by 15:10". 15:10 is when the flatten starts; the flat check is 15:20 (clone
  `config/options_clone.yaml:113-114`). On its expiry day a contract takes no entry after 14:30 and is flat by 14:45 in
  the clone (`decide.py:65-66, 80-89`) and 75 minutes before the close in execution (`risk/limits.py:46`). With
  nearest-expiry contracts that is most trades. Confirmed by a second reading.
- **P8.** Said "for the day, or until the owner". The owner's decision 4 knows one class. Today execution reports a
  disarm to the api once, with a 3 s timeout and no retry (execution `api_client.py:50-52, 119-129`;
  `gateway.py:705-706`); a stop that rests on that one report can be lost. Hence the marker. Which side holds what: (a)
  a stop on execution's side: the marker, and the report to the api as well; (b) a disarm the owner makes through the
  api: it is kept by the api, and execution just lets the arming go and writes **no** marker on that path, since that
  path also runs each evening as the arming's window closes (`gateway.py:926-931`); (c) a disk that cannot be written:
  today a disarm that cannot be journalled or saved is only paged (`gateway.py:700-706, 728-744`), so a take is refused
  whenever the marker is unreadable or its folder is not writable, and the decision step treats an unreadable marker as
  red. Test wanted: a reconcile mismatch after the window suspends the next night. Confirmed by a second reading.
- **P9.** Said "retry 17:05, score 17:30". Neither job exists. Scoring is the owner's command, needs the lab's file and
  has no timer (infra `bin/qd-rehearsal:2-8`; `jobs/parked/README.md:11`), and a result is written once (research
  `src/quantdesk_research/rehearsal/armed_job.py:738-745`). Confirmed by a second reading.

**Code, 26 Dec.** The host's side is infra pull request 190, execution's is `31fd836`, the api's `3d63f28`.

- **P3 to P6.** The lines of the table above now say what the host's code does, and for P5 execution's. The host reads
  the outcome from the api from 09:59:30, until 10:02:00 at the latest. Before it confirms, the api's answer must be at
  most 60 s old, looked at again right before the confirmation is written and once more when it is in place.
- **P6 and P8, how a report reaches the api.** Execution now reports the take, a refused or dropped arming, and a
  disarm, each until the api answers it: a take only until 09:59, the others at most until the session or the day is
  over. No poll waits for a report. **The client gives a report up after 3 s, and it goes out again after 6 s:** 5 s
  must have passed since the last send, and polls are 2 s apart. Later sends wait 10 s, 30 s and then 60 s each time. A
  report that is not back after 10 s is left behind; that is only the second net, for a send that the 3 s did not end.
  So the notes above that say "not built" (P6), "never a take", and "once, with a 3 s timeout and no retry", describe
  execution as it was on 25 Dec.
- **P8.** The host has a suspended marker of its own, beside execution's. It writes one when the previous session has no
  reconcile result at all, and it ends only with a standing yes given later than it.

## 3. Green means all of these

A session today, by the calendar. The **previous session**, named by the calendar and never by the newest file, has a
reconcile file that says `OK`, from a run at or after 16:00 on that session's own date, or later (a missing file is red:
today only a mismatch blocks). No block, latch, kill, off-file or suspended marker, and a marker that cannot be read is
red. Pager passed today. Fresh readiness from the serving gateway, reconcile clean. The clone is running, and its state
is read again now, not from its 09:25 line. No failed pre-open check, and a check that did not run is red. Account flat,
no working order. Figures hash equals the grant's. Running image digests are the approved ones. Deploy lock free, tested
by trying the lock. Disk space and clock in tolerance, measured by the decision step itself. **Live market data is
there** (the owner's rule of 26 Dec): market-data's own health report, at most 60 s old, has its access, both of its
live streams, the halt feed and the calendar, each exactly once and each `ok`; not `ok`, missing, stale, unreadable or
no answer within 5 s is red. It is read at both looks and right before the request. Its other checks (request budget,
tape, single routes) cost no night. **And it is arriving** (the owner's answer of 27 Dec, "Open for the owner", line o):
the report calls a stream `ok` that is connected and subscribed and sends nothing, so when the report is good,
market-data's `/streams` is asked too, for at most 5 s more. The last message of each of the two streams, stocks and
options, must be at most 60 s old by the host's clock and not more than 5 s ahead of it, and so must the answer itself;
anything else is red. This does not show which data arrives: the stock stream also carries every symbol's trading status
and price bands, and those alone keep it fresh, so it does not prove stock quotes or trades. The options stream carries
only quotes and trades. The 60 s on the report say nothing about the age of its facts: market-data stamps it (`ts`) when
it is asked, so that limit only catches a wrong clock or a stored copy. The access is probed about every 10 minutes, and
the calendar may be up to 24 hours old.

**The last armed session passed** (the score lock, 29 Dec, built and not installed): research's result of the newest full
session that was armed says `pass`, or the owner approved this one night by name after exactly that result
(`qd-arm-after-score`). Until then the decision never looked at the score, and a night could arm after a `fail`. The rules,
the words and the install order: [../runbooks/auto-arm.md](../runbooks/auto-arm.md), "After a night that did not pass".

The decision file carries today's session kind and its close, from the calendar, and the account's label. On a closed
day no decision is written.

The broker stop test cannot run unattended: it needs the market open, the owner's typed yes, and another account's key.
**The first automatic trade is the test:** one contract. No new closer is built for it. The closers that exist act
without the owner: execution closes the trade after more than three tries to rest the stop again, the clone closes it
after 60 s unprotected or three protect tries, and execution's unprotected latch trips at two fresh polls. Each of them
suspends (P8). The owner accepts this in the decision record.

**Changed 25 Dec.**

- **"A session today".** The helper `bin/qd-session-today` answers `closed` only on a positive answer and lets the job
  run on every error (infra `bin/qd-session-today:10-13`). That is right for a check and wrong for an arming: it must
  never gate one. Confirmed by a second reading.
- **"The previous session's reconcile file".** The reconcile job runs every weekday, holidays included, and writes a
  file on every run (infra `jobs/execution.yaml:32-33`; execution `jobs.py:257-262`). On the Monday after a holiday the
  newest file is the holiday's. Confirmed by a second reading.
- **"No failed pre-open check".** Added: a check that did not run is red.
- **"Deploy lock free".** The lock is a `flock` on a file that always exists (infra `bin/qd-lib.sh:589-593`): test it
  with `flock -n`, not by looking for the file.
- **"Disk space and clock in tolerance".** Both exist only as pagers (infra `bin/qd-disk-check`, `bin/qd-clock-check`);
  no result file comes from either. The decision step must measure them.
- **"The off-host alarm answered": struck.** The infra installed on the host has no way to know that a ping arrived (the
  flag that says so, `QD_HC_SENT` in `bin/qd-lib.sh:323-330`, is on `main` and not in the installed commit `ea1768d`). A
  taken ping would not prove that the outside service can reach the phone either.
- **The prototype's item list** (`prototype-execution.patch:58-61`) still lists `stop_test_passed` and `audit_not_red`;
  the owner's decisions take both away. It has no item for the deploy lock.
- **The first-trade rule.** Said: "if its stop does not rest within the record's ceiling (`r1_protect_ceiling_s`),
  execution closes the trade, disarms and stays off". That ceiling (10 s) lives only in research's record and scorer
  (research `registry/records/experiments/QD-EXP-0004.md:14`); no code in execution reads it. The closers named above
  are execution `oms/manager.py:75, 493-496, 749-759`, clone `intent_book.py:27-30, 282-287` and execution
  `gateway.py:1596-1600`. Still to prove by test: what happens within 60 s when a stop was sent and never acknowledged
  (it counts as working today), and that the time from fill to stop is measured with the broker's own timestamps rather
  than with poll times. Confirmed by a second reading.

## 4. What must be true before nobody watches

Ref: T, S and M are findings of the Christmas Eve page (#183). "Rig" means reproduced with test doubles; "read" means
read in the code.

| # | Must hold | Evidence today |
|---|---|---|
| F1 | T1: an exit that could not go out is sent again until flat. **One re-sender, the clone:** it re-posts the same exit, same id and same limit, and execution runs it again. Execution never sends an engine's exit again on its own. The collar never widens while nothing was sent. A forced close takes the place of a held exit one time only, never two sells. An exit the broker does not know is ended. Each exit is tied, inside execution, to the first trade it matched and never sells a newer one. A held exit leaves a durable record that is not a refusal | rig: never retried. Rig: a naive retry sold a newer trade. Read: a held exit is answered as accepted with no order |
| F2 | T2: an order lost to a crash between "the broker took it" and "saved" is relinked at load from the outbox; no new save before sending. After a restart **a position can be without its stop for at least two minutes**; the measured figure will come from the offline rig | rig: Kill 3 closes after a lost exit, not after a lost flatten or stop. Rig: the wait for the old lease alone was 120 s |
| F3 | T3 and M3: one bad or late quote never sells a healthy position. Execution publishes the broker's mark and its time (`broker_mark`, `broker_mark_at`) in its engine-state answer; the clone reads it, and reads its clock after each answer arrives. Left as it is: with no price at all the clone sells blind, as the lab does | rig: sold at once. Read: the clone is never given a mark. Not proven: how often the broker updates its price for a held option |
| F4 | A full disk never stops an exit: once the stop is cancelled, no failed save may keep the sell from going out or the stop from being rested again | rig: the stop was cancelled and nothing sold. Read: more saves on the exit, flatten and protect paths can raise in the same way |
| F5 | A database outage: before the open it is red. Mid-trade: **the database rule below must be built in execution and proven.** After 45 s without a renewal, execution starts to close the trade; at a cut-off of at most 80 s, if the trade is still open, it puts the stop back. Both are starting values, to be set from measurement | rig: after about 110 s no exit, Kill 3 included. Rig, the rule tried by script: without a cut-off 4 of 8 start times ended with no stop; with one at 60 to 100 s the stop was back in 40 of 40 runs. That database refused at once. With one that hangs, first measurements (single runs) show the rule does not hold without step 0 of the rule below. Read: the stop at the broker lasts only to the close |
| F6 | An engine that has been silent for 10 minutes in session while a trade of its own is open, **counted from execution's own start too**: execution flattens that engine's trades using the collared flatten it already has, sends a page at the waking priority, and suspends. In all about 12 minutes | rig: open until 15:50. Read: after 30 s entries go off; no close, no page, no latch |
| F7 | The first-fill rule of section 3: the existing closers, proven by test | read: two closers and a latch exist, counted in tries and polls, not seconds |
| F8 | After a restart: open trade protected, exits run once the old lease has expired (F2), **loss limits still counted** from the day's journalled arming record, no new entry until the owner | rig: unarmed, a loss past the limits tripped nothing |
| F9 | A flatten that does not fill puts the stop back between tries. It already does in the normal case. **No build** | read: stop back after 10 s. The earlier rig figure (299 s) was not run again |
| F10 | A reboot never leaves a trade unmanaged without a waking page. Covered by F6, F11, the one-trade cap in execution, and a drill | read: the clone's session is not started again, and nothing installed notices |
| F11 | One check outside the host, which receives one ping a night: success for an armed night, a closed day, and a red night whose message was accepted; `/fail` for every other end, and for a run that died. So it alarms on a `/fail`, and on silence. **It is an extra alarm: no existing job loses its own** (changed 26 Dec) | read: the pager check's own failure pages nobody. The outside project is full, so it needs room first |
| F12 | Job containers that share an address never start together: never start a group of timers together | seen on 24 Dec: `Address already in use` |

By the owner's rule (the decision record, item 9), he gives the standing yes only when every must-hold item is
proven. **The must-hold items are:** F1 to F12; B1, R1, M2 and the three broker refusals (below); everything section 6
lists under "Not in it, and needed"; the clock check that disarms on one slow read ("New items", 1); the first night's
one trade; no arming and no trade without live market data; the ring of his phone for a trade that can be
neither protected nor closed, proven by test (proposed: also by one real ring); and the new scoring record with the scorer's part, accepted
by the owner. (Changed 26 Dec: said "every item of this table", which left the others out.) The first automatic night is planned for Mon 28 Dec 2026: an item not proven by 17:30 Sydney that day (01:30
New York) means no standing yes, and with no standing yes the system does not arm. That is its own rule and needs no
new code. No item is called proven to meet a date.

**Changed 25 Dec.**

- **F1.** Said "retried until flat, bound to its trade id, capped at the lots held". The cause is in the answer: a held
  exit is answered `accepted` with no order (execution `gateway.py:2257-2261`), a second post of it is a `duplicate`
  that runs nothing (`gateway.py:1814-1821`), and the clone reads "pending" and waits (clone `intents.py:551-552`,
  `intent_book.py:375-378`). An exit settled as absent is not an ended state (`outbox/machine.py:45`). An exit intent
  carries no trade id, so the binding is made inside execution (`gateway.py:2229`). The cap at the lots held already
  exists. How a held exit is answered is **provisional**: the author proposes, two readers look only for a double sell.
  Four points of it are fixed. (a) A held exit writes no `rejected` row: the scorer counts every such row, and one whose
  codes are not in the registered list fails the night (research
  `src/quantdesk_research/rehearsal/armed_job.py:326-340`; `registry/records/decisions/QD-DEC-0005.md:168`). (b) It
  leaves a durable record that is not a refusal: its reason codes, the first and last time it was held, how often it was
  re-posted, and whether and when it sold; the night's report shows it. (c) Whether an exit is still open with nothing
  sent is read from the durable intent and the outbox's orders, never from results held in memory, which a restart
  rebuilds from `rejected` rows only (`gateway.py:445-462`). Test: hold an exit, restart, re-post it; it sells exactly
  once. (d) The **judging** of a held exit is the owner's, in the new scoring record (section 7, trap 3; changed 26 Dec). Proposed: an exit that was
  held and then sold is listed in the report, and one held for longer than a limit of his choosing is judged in the
  night's score. It does not change what a clean first night means (line h). F6 must be proven before F1 counts as proven: with the clone as the only re-sender, a dead clone leaves a held
  exit unsent until F6 acts. Confirmed by a second reading and by a run.
- **F2.** Said "order ids are saved before sending" and "the stop is back within 30 s". No new save is needed: the
  journal row is written before the call (execution `oms/sender.py:92`) and the ids can be found again at load
  (`outbox/store.py:298`). "30 s" is struck: a restarted execution may neither send nor cancel while the lease of the
  dead process still runs (`lease/lease.py:33, 43-51, 186-201`; `oms/sender.py:85-87, 247-250`), and tests hold that
  lease in place deliberately (`tests/unit/test_core_roles.py:507-512`). The relink, the next poll and the stop come
  after that wait; nobody has run the total. Answered: line a. Confirmed by a second reading and in a rig.
- **F3.** Said "and never loses a signal". T3 is a port fault: the lab loads the broker's mark each poll, the clone is
  given none (clone `intents.py:604`), so one lost quote read sells. Execution holds that mark (`types.py:62`). M3: the
  clone reads its clock once, before its reads (`runner.py:853`), so a slow answer makes a fresh quote look stamped
  ahead. Answered in lines b and c, both because a rule is registered: a failed chain read still costs that bar's signal (a bar
  is judged once), and one failed read of the stock bars still closes an open trade, as the lab does. Confirmed by a
  second reading. From two independent reviews of the fix (25 Dec), which sent it back, four requirements: the clock read
  after an answer is used only to tell whether a quote is stamped ahead of the clock, while every age and every
  rule's own time check keep the poll's start; a mark remembered for one trade is never used for the next trade in the
  same contract; a mark that cannot be read, or that an order could not carry, is no mark and never an error;
  execution publishes the broker's own price, and nothing when the broker gave none. Kept, because it is the
  registered rule (clone `runner.py:1138-1150`): with a stale bid and a mark, the lower price and the newer age. See
  "Open for the owner", item m.
- **F4.** Said "every save on the exit path may fail without raising". Widened: the trade-file save raises (execution
  `oms/trades.py:159-172`) at `oms/manager.py:791` and `969`, which lie between the confirmed cancel and the sell; at
  `989` after the send; at `1132`, `1141` and `1185` in the flatten; at `711` ahead of a page; and, through `note()`
  (`120-122`), at `479` where a missing stop is recorded. The clone then gets `EXIT_FAILED` as its answer and nobody is
  paged (`gateway.py:2259-2260`). Confirmed by a second reading.
- **F5.** Said "never stops an exit from the sole writer", with the broker's stop as the protection. Restated, because
  the risk was understated. The stop of an option rests as a day order (execution `protect/orders.py:4-5, 21-24`), so it
  protects only until the close. No sell and no cancel goes out without the lease (`oms/sender.py:85-87, 247-250`), and
  the exit path touches the database for the lease and for nothing else: once it has lapsed, after about 110 s, the
  closes at 14:45 and 15:10, neither the 15:50 backstop nor Kill 3 can send. An execution that restarts during the
  outage holds no lease and can send nothing from its first moment (`lease/lease.py:186-197`). The result can be a
  contract carried into its expiry, or kept overnight unprotected. Execution's own pager needs no database: it sends
  `LEASE_LOST`, and sends it again while the fault lasts (`gateway.py:120-123, 1348-1350`); the test that names its
  priority (`docs/red-green.md:942`) was not run. Then only the owner can end it, by closing the position himself at the
  broker. "Carry on as sole writer" is struck: it contradicts execution `AGENTS.md` rule 14 (never weaken a fail-closed
  default) and a test that pins it (`tests/unit/test_pre_freeze.py:155-157`: at 108 s an exit goes, at 110 s it is
  refused). Confirmed by a second reading. **Changed 25 Dec, second answer:** said "Pending owner, item f" and, in the table,
  "Not changed this weekend". The owner has answered: he is not woken and closes nothing by hand at night, so execution
  closes the trade while its lease still lets it. The rule stands under "The database rule" below. It does not carry on
  past the lease, so "sole writer" stays struck.
- **F6.** Said "the heartbeat names the trades it manages". Execution knows its own trades, so the heartbeat stays as it
  is (`http_api.py:224-226`). "Counted from process start too" is kept: heartbeats are held in memory only and there is
  none after a restart (`kill/controller.py:40-50`), so a clone that was already dead when execution restarted must
  count as silent from execution's start. The bound is about 12 minutes, not 10: the clone keeps beating for up to 120 s
  after its last finished poll (clone `session_job.py:101-102`). Today, after 30 s without a beat, entries go off and
  that engine's working entry orders are cancelled (`risk/limits.py:48`; `kill/controller.py:61, 91-97`). Confirmed by a
  second reading.
- **F7.** Said "today: latches and pages only". Wrong: see the first-trade note of section 3. No third closer is added.
- **F8.** Kept. With no arming held the loss check returns immediately, and it takes its limits from the arming in
  memory (execution `gateway.py:1524-1540`). A restart never brings an automatic arming back, so the limits must come
  from the day's journalled arming record. To build: the loss latches are evaluated whenever a position is open, with or
  without an arming. Test it across a restart.
- **F9.** Said "rig: 299 s without a stop". The normal case puts the stop back after 10 s: cancel, confirm, protect
  (execution `oms/manager.py:1031-1052`; confirmed by a second reading). Two gaps are left open on purpose, an
  unconfirmed cancel and a sell whose outcome is unknown for up to 120 s: a stop put back there would be a second sell
  for the same lots. The 120 s figure: one reading.
- **F10.** Said "a reboot brings execution back, then the clone, exits only". The clone's timer is not replayed after a
  reboot (infra `bin/qd-render-units:231`) and no exits-only unit exists; the decision unit would not run again either.
  A crashed clone comes back as a full session and its entries can come back on, which is why the one-trade cap must
  live in execution. Not proven: what a container does when the boot secrets render failed (see "Not checked by
  anyone"). Confirmed by a second reading.
- **F11.** Kept. The outside project holds 20 checks and is full by the owner's decision of 20 Dec (infra
  `monitoring/healthchecks.md:30-43`). **Changed 26 Dec, the owner's decision:** said "one must be freed". No alarm is
  taken from an existing job; the project gets room for an additional one first, which is the owner's step. Until the
  new alarm exists and has been seen to ring, F11 is not proven. The rule for the ping is under "New items".
- **F12.** Said "wait for each other". The cause is one fixed address per job service (infra
  `compose/qd-execution.yaml:125`) together with a stopped timer that fires at once when it is started. The installer
  enables every timer with an immediate start, and restarts Docker, the proxy and the tunnel
  (`bin/qd-install-units:84-98`). Confirmed by a second reading.

**Also from the state page (#186):**

- **B1,** execution too slow to answer the clone. **Changed 25 Dec,** corrected: the lock budget (execution
  `gateway.py:95`) does not bound the poll's broker reads (`gateway.py:1229-1231`; `broker/base.py:33-34`), and the
  engine-state read waits on the same lock with no bound (`gateway.py:2379`). Failing tests are up (execution pull
  request 58). The fix comes in two parts. The second moves reads out of the lock and lands only once it is proven that
  no order decision would then act on an older view than it does today.
- **R1,** findings on two symbols taken as one. Kept. Failing tests are up (execution pull request 58).
- **M2,** a refused quote the scorer cannot explain. **Changed 25 Dec:** kept, fix corrected: the clone writes
  `quote-not-usable` with no age (clone `chain.py:260-261, 305-307`) while the scorer can explain `stale-quote` only,
  and only with an age (research `src/quantdesk_research/rehearsal/session.py:201-205`). A mapping in research alone is
  wrong, because that one word also stands for halted, crossed and locked quotes. The clone records the quality codes
  together with the age, and research maps only the stale code, up to an age of 60 s. Confirmed by a second reading.
- **Three broker refusals** (new on this page). Kept as today: after three refusals of a sell the trade is blocked and
  paged once, its stop is put back and ordinary exits are no longer sent; the flatten keeps trying in session, one
  collared limit order each 30 s and never a market order (execution `oms/manager.py:43, 49, 848-857, 991-997`). Added:
  under automatic arming the suspended marker is set as well. Nobody has checked that page's priority. Confirmed by a
  second reading.

**The database rule (F5).** The owner's answer of 25 Dec: "Yes, build the rule" (from pull request 189, part 1,
which holds the first measurements). It is to be built in execution only.

0. **First, a limit of our own on every database call.** A server that hangs answers nothing, so the limit must be kept
   on execution's side: at most about 2 s of waiting for the database in one whole poll, then the poll goes on as with a
   database that cannot be reached. This stands on its own, whatever becomes of the rest. A call given up may leave our
   own old session holding its lock for a while: that is "cannot be reached", never "another holder".
1. **Second 0, the first failed renewal:** no new entry (already so). The page goes out as today.
2. **After 45 s without one good renewal, and at least three failed ones, with a trade open:** start the close. The time
   counts from the start of the last good renewal. If a renewal succeeds before the stop is cancelled, do not close.
3. **Cut-off, at most 80 s (first value 70 s):** after this cancel no stop and start no new sell. If the trade is still
   open, take the working sell back, put the stop back and confirm it at the broker before the lease runs out. Never a
   stop beside a sell whose cancel is not confirmed: that could sell twice. Then the trade stays without a stop, with
   its own page: a named limit.
4. **No fresh quote:** leave the stop alone and try again each poll until the cut-off. The stop is cancelled only when a
   price for the sell is in hand.
5. **Afterwards:** no new entry that night. Execution's suspended marker is set (P8), so automatic arming stays off
   until the cause is fixed and the owner switches it on again. The marker must not need the database. The same when the
   outage lasts 45 s with no trade open while armed: a reading of "after a fault it stays off", which the owner
   confirmed on 27 Dec (line n).
6. **Only for "cannot be reached".** When another holder has the lease, send nothing, as today. `acquire()` answers
   False for both cases now; the rule must tell them apart.
7. **Its own reason code,** shown in the night record as red: "the database failed; it closed the trade and stopped".

**45 s, 70 s and 80 s are starting values.** They are set from measured worst cases with step 0 in place, and the reason
is written down. The first rig's database refused at once, so its times are the best case.

**To settle by test before the code is trusted:** a database that hangs; a broker that is slow or rate limited at the
same moment; a sell that is partly filled, or that fills while it is being taken back (never sell more than is held);
the database back at 44, 46, 79 and 81 s, and going up and down every few seconds; the clone's own exit, or Kill 3, in
the same seconds; a full disk (F4) together with the lost database; no send after the moment a second gateway may take
the lease. Also to check, with the evidence stated: no backup, update or timer restarts Postgres during a session.

**Proof wanted:** a failing test first for each line of the rule and each point above, on SQLite and on a real Postgres
that is stopped, paused and restarted; then the offline night with the clone joined; two independent reviews; then the
owner's drill (section 9, item 5). It is released together with the fixes of execution pull requests 57 and 62. What the
rule does not cover is in "Open for the owner", item f.

The turn-up check of P2 is on `main` (`dc6b8be`) and **not installed** on the host: install it in its own slot
first, on Saturday 26 Dec. The arming units follow in a second install on Sunday, after the owner's merges (his answer
of 25 Dec).

**The first automatic night is the canary:** one contract and one trade at most, then no new entry that night. No
existing switch gives this (the arming holds no entry count, core `src/quantdesk_core/safety.py:235-248`; only the clone
counts entries, clone `limits.py:114`). It is new code in execution that counts from execution's own durable trade
files. Its refusal code goes onto the scorer's registered list before it ships. The cap may not take the form of a
disarm, because decision 4 would then stop the later nights. The scoring record has to say how the canary night is
scored. **Changed by the owner on 26 December 2026:** later nights do not follow the normal rules by themselves. Every
automatic night makes one purchase of one contract at most, until he lifts it with his own file `policy/auto-arm-cap`
(D-035 item 7). What "clean" means is his answer in "Open for the owner", line h.

**Never:** a second sell for the same lots, a short position, a market order on an option, an automatic Kill 2. (The
resting option stop is a plain stop order. What it becomes at the broker once triggered is under "Not checked by
anyone".)

## 5. Stop rules

**One class only: until the owner.** Every disarm, every kill and every loss limit suspends automatic arming durably
(P8). Nothing brings it back but the owner, after the cause is fixed: `sudo qd-kill clear` alone must not.

- **Suspends today, through a disarm, latch or kill that exists:** the day-loss limit; an unprotected position; a
  reconcile mismatch; a kill.
- **Needs new code before it suspends:** any execution restart (today the owner's arming is restored after one); an
  exit unfilled after five minutes (a page only today); a position held overnight (a page only today); the week and
  peak loss limits (the week latches end with the week, and execution has no peak latch); three broker refusals of a
  sell; two `blind` exits in one day (nothing counts them today); no reconcile result (**Code, 26 Dec:** built, the host's
  own marker, which `bin/qd-arm-decide` writes); a journal, contract or stop
  fault; a trade the rules cannot explain; the database rule (F5).
- **Not stops:** a missing or late confirmation by itself (section 2). The clone's own entry rules for a day (five
  entries, the pause and the end after losses in a row) are trading rules: they end entries for that day inside the
  clone and are unchanged.

On Monday all of them work through the suspended marker; the arming chain's pull request carries the detail.

**Changed 25 Dec.** Said two classes, "for the day" and "until the owner". The owner's decision 4 has one, and the
prototype already stops the grant on any disarm row. "For the day" is struck. Which rules need new code: execution
`gateway.py:944-948` (restore after a restart), clone `runner.py:1211-1222` (the five-minute page), execution
`gateway.py:1524-1526` (limits unarmed). The clone's own entry rules for a day were listed under "for the day"; they
are named here as trading rules, not stops (line n). **Changed 25 Dec, second answer:** the database
rule was added to the list.

## 6. What the prototype proved

`docs/design/auto-arm/`: patches on api 20a44ed and execution 243488c, and a joined test. **For reading, not for
merging.**

| Run | Result |
|---|---|
| Execution, new tests | 143 passed |
| Api, new tests | 47 passed, 47 skipped: the Postgres half was **not run** |
| Both programs joined | passed on SQLite; the Postgres half skipped |
| Api, full suite | 2 failures, the same 2 without the change (they need a non-root user) |
| Execution, full suite | 2 failures, both rules against the word "paper" in `src` and docs: D-032 item 3 |

Shown: all green arms once; each red stays off; a refusal that later turns green never arms; a replay, a second or a
lost request never arms twice; a kill set and cleared between two reads is seen; a restart never restores the arming;
arming by hand still works.

Not in it, and needed: the api reading the decision file itself (P3); the window rule of P4; P6's lock, the take
report and the withdrawal; the suspended marker (P8); the session kind and close in the decision (trap 7); the
one-trade cap; the root decision step; the separate container and key; F1 to F12. Its item list still names a stop
test and an audit verdict: remove both.

**Changed 25 Dec.** The "not in it" list grew by the first six entries; "all green arms once" was shown with the
requester, not the api, judging green (P3).

## 7. Traps

1. **Order of release.** The released execution knows nothing of automatic arming and would retry a refused one: release
   **execution before the api**. An unknown scope makes the api refuse every machine call: deploy the api **before**
   `scopes.json` names the new scope, and take the scope out **before** any api rollback. **An execution rollback comes
   only after the grant is revoked and the scope removed.**
2. **Paper only, in code.** `paper` must be a literal in the api. Execution's isolation tests forbid the word and any
   comparison. The decision record names **one exception** to D-032 item 3, and execution carries **one allowlisted
   line** for it.
3. **Scoring.** QD-EXP-0004 counts only the owner's own arming, so an automatic one scores `fail`
   (`arm_not_from_owner`). The scorer also knows a single execution digest, so the digest of a new build has to be
   **added** to it before Monday's score. **QD-EXP-0004 is not edited.** A new record, linked to it, says what data had
   already been seen and how an automatic night is scored. It is accepted **before** the first automatic arming,
   together with `qd-rehearsal`'s actor query and the scorer's part, which has to know the new record. Failing tests are
   up (research pull request 40). Changed 26 Dec.
4. **Monday's span is open since Wed 23 Dec 16:00.** Any execution disarm, lost page or new journal this weekend counts
   in Monday's score. A weekend deploy must not cause one.
5. **Rules that say the owner arms each session:** the full list, by repository, file and line, is the table "Rules this
   record changes" of the decision record. The decision record comes first.
6. **Length.** 09:48 to 16:00 is at least 6.2 hours: check `max_arm_hours` on the host. One read of the server.
7. **Expiry.** The arming ends at a fixed 16:00 and the arm path reads no calendar. The decision file must carry the
   day's session kind and close; no decision on a closed day (section 3).
8. **Figures.** The owner's figures file stays readable by root only. Root compares its hash. The hash is a tripwire
   against a changed file, not a secret: nothing may rely on it being unknown.
9. **The host report leaks (#175).** Audit agents get a closed list of facts instead: names from a fixed list, whole
   numbers, yes or no, dates. No log, broker or market text. Private storage: these repositories are public.
10. **Clone, market-data and gateway disagree on time:** the clone and market-data take a quote up to 2 s ahead,
    execution refuses past 1 s (clone `chain.py:26`, market-data `src/quantdesk_market_data/occ.py:16`, execution
    `risk/limits.py:29`). Decide on one, with a record. Not changed this weekend.

**Changed 25 Dec.**

- **Trap 1.** Kept, and made stronger: the released execution would read an automatic arming record as the owner's and
  bring it back after a restart (execution `main`, `src/quantdesk_execution/gateway.py:918-977`). Hence the last
  sentence. Confirmed by a second reading.
- **Trap 2.** Said "or execution must take it from the signed record's type". No such thing exists: arm records are not
  signed and their schema is closed (core `contracts/control.schema.json:14-17`). The rules it meets are execution
  `scripts/check_no_paper_host.py:15, 34-39` and `tests/unit/test_d032_env.py:184`. The prototype's lookup in a table is
  a branch by another name. One reading.
- **Trap 3.** Said "the record may still change now, because no armed session has lines yet". Monday's span already
  holds data that was read, and research's rule is never to edit a record after its data was viewed (research
  `AGENTS.md:29-31`). So the amendment says what was already seen, and the owner merges it. A new record instead would
  need scorer work (the experiment id is fixed in research `src/quantdesk_research/rehearsal/armed.py:29`). The digest
  lists are `armed.py:277, 462`; the actor query is infra `bin/qd-rehearsal:652-655`. Confirmed by a second reading.
  **Changed 26 Dec, the owner's decision:** the record is not amended in place. The new record and its scorer work are
  made, and the old record stays as it was read.
- **Trap 5.** Named only some places. The list is complete in the decision record.
- **Trap 6.** Said "09:40 to 16:00 is more than 6.1 hours". The window opens at 09:48. The example config holds 8 hours
  (api `config/api.example.json:18`); the host's value is unknown.
- **Trap 7.** Said "the api takes it from the calendar, so a half day ends at its own close". Struck: the end is a
  constant (`prototype-api.patch:234, 345`) and the only day test is the weekday (`prototype-api.patch:317`). Confirmed
  by a second reading.
- **Trap 8.** Said "nothing else reads it". The hash is not a secret. One reading.
- **Trap 10.** Said two limits. There are three.

## 8. The trading rules

A full run on 25 Dec changed 129 rule values in the clone, one at a time, each against the clone's whole test suite.
**65 changes were caught, 64 were not.** Not caught, among others:

room to move (2.0) and its edge; shock-bar size; the pause before and after news; the Fed-day blackout; the start of
the late delta; the lowest delta; the spread limit, in percent and in dollars; both volume limits; quote age at its
edge; a quote from the future; profit at the next level; break-even and target; the bar stall; the retest and wick
rules; the half-day last entry; the first and last entry at their edges; the expiry-day times; the pause after two
losses and its length; done after three losses; entries, attempts and orders per day; the blind exit at its edge.

The tests run the loss limits at the lab's figures only, never at the owner's.

A rule without a test can break unseen. Add a test on each side of each limit. **Change no value:** the rules are frozen.

**Changed 25 Dec.** Said "46 rule values, 28 caught, 18 not", from a run that was cut short. It was done again in full;
all 18 are still not caught. One run.

## 9. Proof without the market

1. **Rigs:** every item of section 4, and each one again with a second fault at the same time.
2. **A whole night, offline:** the real api, execution, clone and market-data code with a fake broker and a fast clock,
   from 16:00 to 16:00. Full day, half day, holiday; then with a crash, a full disk, no database, a dropped feed, a
   refused order, a slow secrets job and a reboot. After every run: flat or explained, one arming at most, every order
   accounted for. All of it under `tests/`: the repositories forbid simulators in shipped code.
3. **One recorded day:** 24 Dec only, through research's replay, if the owner fetches the files from the host. It must
   give the same 225 decisions again, compared by name, bar, action and reason, not byte for byte. 21 to 23 Dec are
   not available. See item 4 before any recorded day is used.
4. **Not to be used:** the 20 sessions from 19 Nov to 18 Dec. QD-EXP-0002 and QD-DEC-0003 allow one sealed look. Engineering tests
   on them would spoil the only evidence on the strategy. Using 24 Dec is safe only while the replay's cut date is 19,
   20 or 21 Dec; the cut date is the owner's to set, so confirm it with him first.
5. **Drills on the host, disarmed, market closed:** stop the database (the page must be seen to go out while execution
   keeps running, and again when execution restarts during the outage; it need not be shown to wake the owner), fill a
   test disk, kill execution and the clone, reboot, block both pagers, turn off the decision timer. The owner runs the
   database drill after the database rule (F5) is proven by tests and in the offline night. No trade is open in the
   drill, so it does not prove the close.

**What only the market can prove:** a real stop resting and filling, cancel-then-sell timing, the broker refusing an
oversell, real quotes and halts. That is why the first night is one contract with the strictest stop rules.

This proves that the machine follows its rules. It does not prove that the rules make money: the replay (P3) was never run.

**Changed 25 Dec.** Item 3 said "the host's own tape and journals of 21 to 24 Dec". The clone ran on this host for the
first time on 24 Dec, and its decisions used bars and chains that were fetched, not taped. Item 4 gained its last
sentence: a later cut date would move the sealed sample onto 21 Dec and after (research
`docs/p3-readiness-2026-12.md:44-45`). One reading. Item 5: the database drill gained its two cases (F5). **Changed
25 Dec, second answer:** under the earlier answer to item f this drill also had to show that the page wakes the owner's phone.
That is struck: he is not woken.

## New items found by the challenge

1. **The clock check can disarm on one slow read.** Execution disarms on one clock sample over its 2 s bound, and the
   sample includes the read's own delay (execution `gateway.py:1239-1253`; core `src/quantdesk_core/clock.py:217-226`).
   A disarm row is written also when nothing is armed (`gateway.py:685-702`), and it counts in Monday's score. Because
   every real disarm suspends, armed or not, this would end the automatic nights: **it must be fixed before the
   switch-on.** A failing test comes first: a delayed answer with a true skew of zero must not disarm. The fix is
   provisional; it may not widen the 2 s bound. Confirmed by a second reading.
2. **First night, one trade.** New code in execution; see the canary paragraph of section 4.
3. **Leaving the one-contract mode.** Answered: see "Open for the owner", item h.
4. **Scoring Monday needs the earlier results.** Results for 21, 22 and 23 Dec have to be there first; without them the
   tool stops and gives no score. 23 Dec can be recorded without the lab's file; it then scores `insufficient` for good.
   Confirmed by a second reading.
5. **Alerts.** Today "did not arm" pages nobody. On a red night two or three pages can arrive. No message ever reports a
   good outcome. A clone session that failed pages at priority 4 with the infra that is installed, and at 5 with `main`
   (infra `bin/qd-alert:67-74`). When the 09:05 New York pager check fails, nobody is told until the 09:20 check.
   Confirmed by a second reading.
6. **Installing infra `main` on the host** starts all static timers together and restarts both Docker and the proxy
   (infra `bin/qd-install-units:84-98`). The host report stays off only while its switch file is absent
   (`systemd/qd-report.service:4`). A safe order is needed before that install.
7. **Rule tests.** Section 8.
8. **An armed night can stay green and take no trade.** The clone may pick a contract dearer than the owner's limit for
   one contract allows; execution refuses it, and the refusal does not page. The rule is not changed. See "Open for the
   owner", items h and k. Confirmed by a second reading.
9. **A night can score `fail` when one broker read is slow during an exit.** True today, with no change: an exit refused
   because a broker read was slow or unreadable writes a `rejected` row whose codes are not in the registered list, and
   the registered rule scores every such code as a defect (research `registry/records/decisions/QD-DEC-0005.md:168`).
   The rule is not changed; a scorer test pins it. See "Open for the owner", item l.

**The outcome ping (F11) and a red pager.** If a night did not arm because the pager itself is red, the ping must not
cover that up. Three outcomes earn the success ping at the outside check: an arming that was confirmed; a closed day;
and a night that did not arm **whose "did not arm" message the pager took**. Anything else gets the fail ping, and the
outside service then raises the alarm by its own route, at night without sound (line e): no trade is open then. For that it needs at least one route to the phone that does not
hang on the host's pager settings. Nobody has checked what is attached there today.

**The order in which execution's changes land** (`gateway.py` has one writer at a time):

1. the failing tests of pull request 58;
2. the broker's mark in the engine-state answer, then R1, then the first part of B1 (the second only with its proof);
3. F1 and F2, rebased on step 2;
4. the clock-check sample, F8's loss latches while a position is open, F4's saves;
5. F6, the silent clone;
6. the arming chain's side in execution: the take, the suspended marker, the confirm lock, the one-trade cap.

Each of steps 4, 5 and 6 waits until the one before it is on its branch.

## Open for the owner

The decision record D-035 says that the owner accepts the limits listed here, as this section stands at the commit he
merges. He may strike any line here first. Lines a, b, c, e, f, h, j, k, l and m carry his answers of 25 Dec 2026, lines d,
g and i his decisions of 26 Dec 2026. **Limits found later,** in the test nights of 25 and 26 Dec, are put to him in one
list of their own. None of them is accepted by this page: each is cured, or carries his answer here, before he gives the
standing yes.

- **a. Answered by the owner, 25 Dec 2026: "Yes, accept it".** After a restart of the order service in the middle of a
  sale a position can be without its stop for about two minutes. Measured offline: up to 118 s; longer, and paged, while
  the broker's order list cannot be read. Cost: for that time nothing protects the trade. It is measured again in the
  offline nights; if it is clearly longer than two minutes, he is asked again.
- **b. Answered by the owner, 25 Dec 2026: "Yes, all three" (b, j and l), for the first nights.** A failed read of the
  option chain loses that bar's signal. Cost: a trade the rules would have taken is not taken, and the night's score
  must explain it.
- **c. Answered by the owner, 25 Dec 2026: "Yes, keep the rule".** The bars rule stays: one failed read of the stock
  bars closes an open trade, as the lab does. Cost: a healthy trade can be closed early.
- **d. Confirmed by the owner, 26 Dec 2026: keep it as designed.** One class of stop: until the owner. Any disarm, the
  daily loss limit included, keeps the system off until he switches it on again. Cost: every disarm, a day-loss limit included, ends the automatic nights
  until he switches on again; some nights are lost for a small cause. (This is decision 3 of the record: striking it
  here means changing the record too.)
- **e. Answered by the owner, 25 Dec 2026: "Only for danger".** At night his phone rings only when a trade is open and
  the system cannot protect or close it. Every other message, "did not arm" among them, is still sent, without sound, and
  he reads it in the morning. A page of the highest priority that cannot be delivered still stops new entries. Where this
  page says that a message has the waking priority (F6, F10), this answer decides whether it rings. Cost: he learns of a
  night that did not arm only in the morning.
- **f. Answered by the owner, 25 Dec 2026, his second answer: execution closes the trade itself. The database goes out in the
  middle of a trade.** After about 110 s the order service can send nothing: no exit, no close before the end of the
  session, no Kill 3. The stop resting at the broker protects only until the close. A contract can then run into its
  expiry, or stay open overnight without a stop.
  - **His answer:** the database rule of section 4 (F5) is to be built, and it is a must-hold item. He is not woken and
    does not close trades by hand at night. The alarm is still sent, and the steps for closing by hand stay ready for
    the morning.
  - **Cost:** a database that is away for longer than the rule's first limit (45 s to start with) closes a healthy
    trade, and automatic arming then stays off until he switches it on again. It is new code on the order path, with two
    reviews.
  - **What the rule does not cover:** (1) the order service restarts while the database is down: it holds no lease and
    can send nothing; (2) the whole server or its network is down, or the broker cannot be reached; (3) a trade that
    could not be sold before the cut-off. In these cases the stop at the broker is the only protection, and it ends at
    the close. The broker offers orders that last beyond a day for options as limit orders only, by its own guide, so a
    stop cannot be kept overnight. This needs a second way to trade before real money.
  - **Changed 25 Dec, second answer.** Said "f1, by hand for the first nights", with the closing rule (f2, after 60 s) not
    built. This answer replaces it. Two must-hold items that rested on him waking are struck: the steps for closing by
    hand in his hands, and the page shown to wake his phone (for this rule only: the ring of line e stays). The plain f2 is not what is built: without a cut-off it can
    end with no stop (F5).
- **g. Decided by the owner, 26 Dec 2026: struck.** Said "one of the 20 outside checks is freed for the outcome ping".
  No outside alarm is taken from an existing job. The night's result gets its own, additional alarm. This is must-hold
  item F11: without that alarm there is no standing yes.
- **h. Answered by the owner, 25 Dec 2026: what counts as a clean first night.** (The part "later nights use the normal
  rules" was replaced by him on 26 Dec 2026: one purchase of one contract every automatic night until he lifts it, D-035
  item 7.) His rule: if the first night is clean, later nights use the
  normal rules; if it is not, the system stays off until he switches it on again. Clean means, as he confirmed: the night
  ended flat, the end-of-day reconcile is clean, a stop was resting at the broker before any exit, no disarm, no kill,
  no lost page. A night with no trade is neither, as he confirmed: the one-contract mode stays on for the next night,
  with no new switch-on. The system applies this itself.
- **i. Decided by the owner, 26 Dec 2026: a new record.** Said "QD-EXP-0004 is amended in place". It is not edited. A
  new record, linked to it, says what data had already been seen, how an automatic night and the one-contract night are
  scored, and how a held exit is judged (F1). It and the scorer's part are accepted before the first automatic arming.
  If they are not ready by the deadline, that night stays off. Cost: scorer work before Monday.
- **j. Answered by the owner, 25 Dec 2026: "Yes, all three", for the first nights.** No retry job for the pager check on
  Monday. Cost: one failed 09:05 New York check costs that night.
- **k. Answered by the owner, 25 Dec 2026: a first night with no trade.** An armed night can stay green and pass
  without a trade (new item 8). The one-contract test is then made on the next night (item h).
- **l. Answered by the owner, 25 Dec 2026: "Yes, all three", for the first nights.** The registered scoring rule is not
  changed: one slow broker read during an exit can make that night score `fail` (new item 9). Cost: a night can fail its
  score for a cause that harmed no trade.
- **m. Answered by the owner, 25 Dec 2026: "Yes, keep it".** The registered price rule is not changed for the first
  automatic nights: when the option quote is older than 5 s, a trade is priced on the
  lower of that older bid and the broker's own price for the position. Until now the clone was never given the
  broker's price, so this rule has not yet run here; the lab applies it only to a quote older than 60 s. Cost: if the
  broker's price is old and low while the real bid is fine, a healthy trade can be sold at its stop. How the broker
  sets that price, and how often it moves, is not checked (see "Not checked by anyone"). The other way, using the
  broker's price only when a poll has no bid at all, is a change of a registered rule and needs its own record.
- **n. Answered by the owner, 27 Dec 2026: "Yes" to all four readings of his rules, with two additions.** The code is
  built as written here.
  (1) A night whose confirmation is late or missing only did not arm, by analogy with a red check (D-035, item 3); the
  next night is checked afresh. Cost: a fault that shows only as a late confirmation costs one night after another, each
  with its message. **His addition, after Monday 28 Dec, not built yet:** after three such nights in a row automatic
  arming stays off until he has looked at it.
  (2) A real fault or a kill switches the system off also when nothing is armed. Cost: a fault at the weekend or after
  the close ends the automatic nights until he switches on again.
  (3) A database outage of 45 s while armed, with no trade open, is such a fault. Cost: the same, for an outage that
  harmed no trade.
  (4) The bot's own daily entry rules, such as the pause after losses in a row, are trading rules and not stops: they end
  that day's entries and leave the next night alone. Cost: after such a day the next night still arms by itself. **His
  addition, after Monday 28 Dec, not built yet:** when they trip on two days in a row, it stays off until he switches it
  on again.
- **o. Answered by the owner, 27 Dec 2026: "No".** The question was whether a stream that is connected and silent may arm
  the night. It must not: when the arming decision is made the market is open, so live data must really be arriving, not
  only be connected. Built: section 3, "Live market data is there". Until then market-data's report alone was asked, and
  that calls a stream `ok` that is connected and subscribed and sends nothing.

## Not checked by anyone

- What a container does when the boot secrets render has failed. The runbook and the unit file agree that Docker starts
  all the same (infra `docs/runbooks/reboot.md:36`; `systemd/docker.service.d/qd-secrets.conf:2-7`). The runbook adds
  that a container whose secret files are missing does not come up, and stays down until the owner's one command
  (`reboot.md:36, 72`). That last claim was not run.
- Whether the other containers survive the installer's restart of Docker: two files of infra say different things
  (`bin/qd-install-units:5-6`; `gcp/vm/cloud-init.yaml:128-129`).
- The total time without a stop after a restart (F2): only the lease wait was measured.
- The priority of the `LEASE_LOST` page (F5) and of the page after three broker refusals.
- The console's code, beyond a search for the words that say who arms.
- The host's own values: `max_arm_hours`, the scopes, the timers, the results for 21 and 22 Dec.
- The outside alarm service itself: which checks exist, and what is attached to them.
- Whether the broker turns a triggered option stop into a market order. What the broker does on an oversell.
- How often the broker updates its price for an option that is held (F3).
- How often a normal exit is held back for a single poll (F1).
- The lab's rules against the clone's, rule by rule.
- The prototype's execution suite and its joined test were not run again in this review.