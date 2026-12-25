# Work order, 25 December 2026: the database rule and the owner's morning view

From the owner, for the session that is building automatic paper arming. It adds to that work. The order fixes and the
must-hold items of `docs/design/auto-arm.md` (pull request 185) stay first. Documentation only: merging this page
changes nothing that runs.

**Start here:** read part 1, answer its open points in pull request 185, then build in the order of part 2.
Prove each claim yourself before you build on it. "Lines" are at `origin/integration` of the named repository.

## Part 1. New rule: the database fails while a trade is open

### The owner's answer

On 25 December at 12:45 Sydney the owner asked for this rule to be built. **This replaces his answer f1** in the
design's item f ("by hand for the first nights"). He is not woken and does not close trades by hand at night. So:

- strike both must-hold items that rest on him waking: the steps in his hands, and the page shown to wake his phone;
- the alarm is still sent, and the steps for closing by hand stay ready for the morning;
- F5 changes from "not changed this weekend" to a must-hold item: the rule below, proven;
- change F5, item f and the drill of section 9 in pull request 185 to match.

### What happens today

- The order service may send only while it holds its lease, a row in Postgres. When Postgres cannot be reached, it may
  still reduce risk until its own lease runs out, about 110 s after the last renewal (execution `lease/lease.py`,
  `assert_may_reduce`; two minutes less a 10 s margin). New entries stop at once.
- After that it can send nothing: no exit, no close before the end of the session, no Kill 3.
- The stop resting at the broker still protects, but only until the close. After it, the contract can stay open with no
  stop, or run into its expiry.

### What professional desks do, and what fits here

- Published practice for automated trading is to watch the link to every component, and when one is lost to switch the
  system off and cancel its working orders (FIA, *Recommendations for Risk Controls for Trading Firms*, 2010).
- The FIA paper of July 2024 does not ask for positions to be closed automatically. It treats a kill switch as a last
  resort, and wants a separate way to see and cancel orders when the main link is down (sections 1.5 and 1.6).
- Such a desk has people on duty and a second way to trade. Here nobody is awake and there is no second way. So closing
  the one trade, while the service still may, takes the place of the person on duty. This is a judgement for this
  system, not a quoted industry rule.
- The second way to trade is the real professional answer. It is needed before real money, not this weekend: a second
  program that can sell brings the risk of selling twice.

### What was measured

Rig of execution pull request 57 (`e978112`), one option contract, a poll every 2 s, database down from second 0. The
script is `database-outage-rig-2026-12-25.py.txt` beside this page.

| Case | Result |
|---|---|
| Close starts between 10 and 106 s, the sell fills | closed within 1.5 s of the start |
| Close starts at 120 s | nothing can be sent; the trade stays open, its stop resting |
| The sell does not fill, tries go on until the lease runs out | **4 of 8 start times (40 to 47 s) end with no stop**, only an unfilled sell resting |
| The same, but the tries end at 60, 70, 80, 90 or 100 s | stop resting again in 40 of 40 runs |
| No option quote at the same time | the close is put off (`FLATTEN_DEFERRED`) and never happens in time; the stop stays |

So the simple rule ("after 60 s, close") is not safe. It needs a cut-off.

### The rule to build (execution only)

1. **Second 0, first failed renewal:** no new entry (already so). Page as today.
2. **After 45 s without one good renewal, and at least three failed ones, with a trade open:** start the close. Count
   from the start of the last good renewal. If a renewal succeeds before the stop is cancelled, do not close.
3. **Cut-off at 80 s:** cancel no stop and start no new sell after this. If the trade is still open, take the working
   sell back, put the stop back and confirm it at the broker before the lease runs out.
4. **No fresh quote:** do not wait the usual five minutes. Either sell on the broker's own price inside the collar, or
   leave the stop alone. Never cancel the stop first and then wait.
5. **Afterwards:** no new entry that night. Execution's suspended marker is set, so automatic arming stays off until the
   cause is fixed and the owner switches it on again. The marker must not need the database.
6. **Only for "cannot be reached".** When another holder has the lease, send nothing, as today. `acquire()` returns
   False for both cases now; the rule must tell them apart.
7. **Its own reason code**, shown in the night record as red: "the database failed; it closed the trade and stopped".

45 s and 80 s are starting values. Set them from measured worst cases and write down why.

### Open points to settle by test, before the code is trusted

- **A database that hangs is slower than one that refuses.** Each connection may take 5 s and each query 2 s
  (`lease/connect.py`, `lease.py`), before every send, and a poll has a 5 s budget (`gateway.py:98`). The rig above
  refuses at once, so its times are the best case. Measure with a paused Postgres.
- The broker is slow or rate limited at the same moment. The sell is partly filled. The sell fills while it is being
  taken back. Never sell more than is held.
- The database returns at 44, 46, 79 and 81 s, and goes up and down every few seconds.
- The bot asks for its own exit in the same seconds. Kill 3 in the same seconds.
- The full disk (F4) together with the lost database.
- A second gateway may take the lease only after it has run out: prove no send after that moment.

### What the rule does not cover

- The order service restarts while the database is down: it holds no lease and can send nothing.
- The whole server or its network is down, or the broker cannot be reached.
- A trade that could not be sold before the cut-off.

In these cases the stop at the broker is the only protection, and it ends at the close. The broker offers orders that
last beyond a day for options as limit orders only, by its own guide, so a stop cannot be kept overnight. Say this in
the design's limits. It needs the second way to trade before real money.

Also check, and state the evidence: no backup, update or timer restarts Postgres during a session.

### Proof wanted

A failing test first for each line of the rule and each open point, on SQLite and on a real Postgres that is stopped,
paused and restarted; then the offline night with the bot joined; two independent reviews, because it is on the order
path; then the drill on the host by the owner, disarmed, with the market closed. Release it together with the fixes of
pull requests 57 and 62. **If it is not proven by Mon 28 Dec 17:30 Sydney, the system stays off that night,** as for
every other must-hold item.

## Part 2. The arming switch and the morning view

### Why
I am the product owner. From Monday the system runs while I sleep. In the morning I must see on one page, on my phone, what happened and what needs me. Today I cannot: five reviewers and one challenger read the code (`origin/integration`) and found the points below. Check each one yourself before you build on it.

### What was found
1. **There is no switch for my one-time yes.** The console forwards five actions only (`quantdesk-console src/lib/control.ts:3`). The api route exists only in `prototype-api.patch`. No plan lists a console form.
2. **The prototype can show "on" while the system is suspended.** `auto_state` returns `granted: true` until I revoke it, also after a kill or disarm.
3. **After 08:00 Sydney, the Today page reads the same for a night that armed and traded and a night that never armed** (`api control.py:136-141`, `console safety.ts:503-508`).
4. **"Reconcile OK" on Live is not the 08:45 check.** It is execution's running check (`gateway.py:2643`). The 16:45 New York result is a file on the server that the api never serves. After a mismatch the page can stay green while the next arming is blocked.
5. **The bot's decisions, its clean finish, the pre-open result, crashes and backups never reach the api.** `/decisions` answers the same zeros for a dead night, a holiday and a quiet night.
6. **"Flat" can be old news.** If the broker cannot be read, execution keeps the old positions and stamps the snapshot "now" (`gateway.py:1228-1233`).
7. **No message says that a night finished well.** The "health digest ok" goes out at 23:00 Sydney, before the session. A failed pager test with both pagers dead tells nobody.
8. **The bot's outside check goes green when its job starts.** The turn-up check that fixes this is on infra `main`, not installed. Do not let it slip past Monday.

### What to build, in this order

#### Before Monday: must
**A. The switch.** Api route and console form to give and withdraw my standing yes.
- Giving it needs my one-time code. Withdrawing it needs no code: off must be easier than on.
- It shows three states: on, off, suspended with the reason and time. "Suspended" is read from execution's own marker, never guessed.
- It shows the limits it covers and "matches the server: yes / no".
- It is given last, after every deploy and drill, because a later kill, disarm or kill clear stops it. Deadline Mon 28 Dec 17:30 Sydney.

**B. One "did not arm" message** with the reason in plain words, at normal priority, that does not ring as an emergency. It is the most likely first message, so test it best and prove it on my phone.

**C. One infra install only this weekend,** with the turn-up check in it. It restarts Docker and starts all timers, so never do it twice.

#### Safe to add before Monday, only if reviewed in time
**D. The night record and one morning message.** One read-only host job at 17:05 New York (09:05 Sydney until 13 March 2027), in the same single install as C, else leave it out. Build it as the design's facts file (P9), not as a second one. If it fails, trading is not touched.
- It writes one small dated file with a closed list of fields. Each is yes, no or not known.
- It sends one message per session, for example: "Night of Mon 28 Dec: finished, all checked. Armed: yes. Trades: 1. Closed: yes. Books match: yes. Needs you: nothing." On a closed day it says so.
- No figures, no text copied from logs. A missing or old file is "could not check", never fine.
- An outside check is pinged only after the pager took the message. The 20 checks are full: propose which one to free.

**E. The morning page, console only,** as the first thing I see. The layout is in part 3. Until F is live it shows "not visible here" for the 08:45 check, the bot's finish and the reason for not arming, and it can never show green.
- Replace "until the owner arms it" and its variants, also in `options-day.ts:30`. Rename "Reconcile" on Live to "Live account check".

#### After Monday
**F. The api serves the night record** read-only, one per session, kept as history. Earliest slot Tue 29 Dec from 12:00 Sydney. Green is allowed only after one real night was compared by hand with the record.
**G. The daily audit gets the same closed record.** Today it sees only public GitHub, so until then it must say "I did not see the night". Bring me the options first; no new public door without my yes.
**H. A weekly page:** nights armed against nights due, rules followed, refused signals by reason, fill price against expected price.

### Rules for the verdict (first match wins)
- **Red:** a fault disarm, a loss limit, a system kill, a position open or without a stop after the close, books that do not match, or a page known to be lost.
- **Not known:** anything needed is missing, unreadable, too old or for another session.
- **Off by the owner:** my own kill or disarm. It has its own words and is not a fault.
- **Closed:** weekend or holiday; show the last session and its date.
- **Amber:** everything was read, flat and matched, but it did not arm or a check failed.
- **Green:** everything was read for the right session and was good. A loss taken by the rules is still green. A night with no trade is green for the page, but the page says separately whether the one-contract test is passed, not yet or failed (D-035 item 7).

Traps the challenger found:
- The bot's `armed` line means "the bot is up", not "trading is armed". Use execution's arm record and the confirmation.
- `eod/<date>.json` can say `OK` with unknown open orders. Require OK, 0 mismatches and 0 orphans, and treat an empty count as not known.
- Every new journal starts with an owner disarm row. Do not count it.
- The backup runs after 17:05, so show its date and never let it decide the verdict.
- "No lost page" cannot be proven. Say "none known lost".
- Friday's session is reported on Saturday morning. The page says "as at" with the time.

### Limits
- Must not disturb the arming work: page files are new (`src/app/morning/page.tsx`, `src/lib/morning.ts`) plus one nav line and its tests. Merge the switch first.
- No change to the core contract file this weekend; a changed file makes services on another version read as down.
- Tests with invented data only. No amounts, account numbers or addresses in the public repos. The host report stays off.
- Failing test first, an independent review, and a proof for each point. Only I merge to `main` and run server commands.
- I sleep through the session. I am not woken, I do not arm by hand and I do not close trades by hand at night.

### Report back
In plain words, before Mon 28 Dec 17:30 Sydney: for the database rule and A to E: proven, not proven or left out, with the evidence, and what I must do in which order.

## Part 3. The morning page, layout

Phone width first. One column, in this order. Example words only.

1. **Top bar:** QuantDesk, the PAPER badge, the Stop button.
2. **"Last night"** and the night in Sydney dates: "Night of Mon 28 to Tue 29 December".
3. **Verdict card,** coloured, with the word as well as the colour, one headline, one sentence and "As at 09:05 today":
   - GREEN "Worked as planned": "It armed itself, took one trade by the rules, closed it, and the books match."
   - AMBER "Safe, but it did not trade": "One check failed, so it stayed off all night: the price feed was too slow at 01:48."
   - RED "It stopped itself": "At 03:12 its records and the broker disagreed. It stopped new trades and closed the one it had."
   - NOT KNOWN "Do not assume it worked": "The bot never reported that it finished, so nobody can say the night was good."
4. **Needs you:** a short numbered list, or "Nothing needs you."
5. **What happened,** five lines, each with its time and Yes, No or Not known: bot ran start to finish; armed itself;
   trades (won, lost or none, without a good or bad colour); everything closed; books match the broker.
6. **Tonight:** what it will do, automatic arming on, off or suspended, and the button for it.
7. **Look closer:** the trade, every check, refused signals, earlier nights.

Left out on purpose: live prices, charts, heartbeat ages, the readiness list for real money, codes.
