# D-035: the paper account may arm itself each trading night, after one standing yes from the owner

- **Date:** 2026-12-25
- **Decided by:** the owner. He stated the decisions on 25 Dec 2026. This record is drafted from them and from a
  review of the design on 25 December.
- **Status:** decided, and accepted by the owner; merged on 26 December 2026. The code follows it once the release of the
  order service, the api and the host scripts is deployed. Item 7 was changed by the owner on 26 December 2026.
- **Supersedes:** nothing. **Amends:** D-030, D-032 items 9 and 3, and D-031 (which messages ring at night), for the
  paper account only (the table below).

The design is [../design/auto-arm.md](../design/auto-arm.md) (pull request 185; it is merged before this record). This record says what is decided. The design says how, and what is still open.

## Context

- Under D-030 and D-032 the owner arms every session himself. The market opens at 09:30 New York time, which is the
  middle of the night in Sydney. An armed session needs him awake at that hour.
- He wants the paper account to run a whole night alone: check itself, arm if all is well, trade by its rules, close
  everything, reconcile and report. If something is not well, it must stay off and tell his phone.
- A design for this was written and then challenged in a review on 25 December. The review corrected a number of its
  claims and found items that must hold before nobody watches. Those are the must-hold items of the design.
- Many rule texts say that the owner arms each session. A decision was needed before any of them changes.

## Decision

1. **It may arm itself.** On a trading night the paper account may arm itself, by its own rules, after one standing
   yes from the owner. He gives that yes once, with his one-time code. Nobody arms by hand. There is no nightly or
   weekly renewal.
2. **Only when every check is green and fresh.** If any check is red, stale or cannot be read, it does not arm that
   night, and it tells the owner's phone. Missing or stale live market data is such a red check (his rule of
   26 Dec 2026).
3. **One class of stop.** After any fault, kill, disarm or loss limit it stays off until the cause is fixed and the
   owner switches it on again. There is no "off for today only". A night that only failed to arm under item 2 is not
   such a stop: he gets one message, and the next night is checked afresh. A red check that comes from a real fault
   still stops, because the fault itself does (the owner's answer of 25 Dec 2026). The daily loss limit is such a stop
   too (his decision of 26 Dec 2026).
4. **Paper account only.** Real money is a separate decision. It is not covered by this record.
5. **Trading rules and limits are unchanged.** No value of a rule changes.
6. **The first automatic night is the one-contract test.** One contract. One trade at most. After that trade, no new
   entries that night. The first automatic trade is accepted as the test of the stop. This replaces the attended
   first-contract run, which needed the owner at the console and the phone for the whole run. It also replaces that
   run's abort rule, under which he pressed the kill himself when a step did not read as written. In its place the
   system's own closers act without him: if the stop is not resting at the broker, the system closes the trade itself
   and then stays off under item 3.
7. **Later nights.** *Changed by the owner on 26 December 2026.* Every automatic night makes one purchase of one contract
   at most, until the owner lifts this limit with his own file `policy/auto-arm-cap`. An arming by hand is not covered.
   (Before: "If the first night is clean, later nights use the normal rules.") If the first night is not clean, the system stays
   off until the owner switches it on again. **Clean means all four:** the night ended flat; the end-of-day reconcile
   is clean; a stop was resting at the broker before any exit; no disarm, no kill and no lost page. The system applies
   this by itself (the owner's answer of 25 Dec 2026). If a night in the one-contract test takes no trade, the test
   moves to the next night and the one-contract limit stays; no new switch-on is needed (the owner's answer of
   25 Dec 2026).
8. **Agents.** An agent never holds a key, never places an order and never arms. Keys, commands on the server, merges
   to main, accepting records, and kills remain the owner's alone.
9. **"Ready" means proven.** The owner gives the standing yes only when every must-hold item of the design is
   proven. They are the ones its section 4 names, the new scoring record and the scorer's part among them. The first automatic night is planned for the session of Monday 28 December 2026. If any item is not proven
   by 17:30 Sydney time that day (01:30 New York time), the system stays off that night, because he has not given the
   yes or has withdrawn it, and the
   first automatic night moves to the next session for which every item is proven, with no new decision
   record: he gives the standing yes then. No item is called proven to meet a date.
10. **At night his phone rings only for danger.** It rings only when a trade is open and the system cannot protect or
    close it. Every other message, "did not arm" among them, is still sent, without sound, and he reads it in the
    morning. A page of the highest priority that cannot be delivered still stops new entries (the owner's answer of
    25 Dec 2026).

## Accepted limits for the first nights

The owner accepts the limits listed in the section "Open for the owner" of the design, as that section stands in the
commit of the design that he merges. He may strike any of them there before he merges. They are not written out here:
a record holds no detail of a defect that is not yet fixed. A limit found after that commit is not accepted by this
record: it is cured, or he answers it in that section, before he gives the standing yes.

Three of those lines are his decisions of 26 Dec 2026. Any disarm keeps the system off until he switches it on again.
The night's result gets its own, additional alarm outside the host,
and no existing job loses its alarm. The scoring record QD-EXP-0004 is not edited: a new record, linked to it, says what
data had already been seen and how an automatic night is scored.

## Rules this record changes

Every place found whose text says that the owner arms each session, or that he is present for the first trade. **This
record changes none of them.** Each is changed by its own pull request, after this record is accepted. Line numbers
are at each repository's `integration` branch on 25 Dec 2026. Repository names are short for `quantdesk-<name>`.

| Repository | File and line | The words | What it becomes |
|---|---|---|---|
| organisation log | `algorythmos-handbook` `docs/decisions.md:37`, the D-030 entry (read on 25 Dec 2026) | "Only the owner opens and funds the account, holds and enters keys, sets every dollar limit and arms a session" | gains a pointer to D-035: on the paper account one standing yes replaces arming each session; live is unchanged |
| infra | `docs/decisions/D-032-paper-account.md:50-54` (item 9) | "arms each session" | read with D-035. The text is not rewritten (records are append-only); D-032's status line and index line gain "amended by D-035" |
| infra | `docs/decisions/D-032-paper-account.md:94-96` (amendment, point 3) | "and arms each session" | the same |
| infra | `docs/decisions/D-032-paper-account.md:31-35` (item 3) | "No code in the order path branches on `env` (the page prefix, the api's `ENV_MISMATCH` check and the console's label may)" | one named exception, and no more: **the paper-only check of an automatic arming**, where the api issues one and in one line of execution where it is taken. Read with D-035; the text is not rewritten |
| infra | `docs/decisions/D-032-paper-account.md:85-86` and `docs/handover/deploy-paper-2026-12-22.md:529-531` | "the first armed session is Mon 28 Dec"; in the handover page, "with the same gates read again that morning" | on an automatic night the system's own checks take the place of the owner reading the gates; the gate of the broker stop test is replaced by item 6 |
| infra | `AGENTS.md:8-9` | "arms every session" | arms every session on the live account; on the paper account gives the one standing yes of D-035 |
| infra | `README.md:133-134` | "`quantdesk-execution`, armed by the owner" | armed by the owner, or on the paper account by its own rules under D-035 |
| infra | `docs/architecture.md:24-25` | "sets every dollar limit and arms every session" | as `AGENTS.md` |
| infra | `docs/architecture.md:188` | "off unless the owner arms one session" | off unless the owner arms one session, or the paper account arms itself under D-035 |
| infra | `docs/runbooks/alert-tiers.md:9-10` | URGENT and ALERT reach the owner "with sound" | on the paper account at night, with sound only as item 10 says; everything else is sent without sound. Outside the night, and on the live account, unchanged |
| infra | `docs/runbooks/go-live-checklist.md:3-4` | "Only the owner ticks it, arms, and sets limits" | stands for the live account; one sentence added for the paper account under D-035 |
| infra | `docs/runbooks/go-live-checklist.md:82-88` | "The one-contract canary (P5 pre-step, owner-attended)", "Its abort rule is kill 3 at any step that does not read as written" | stands for the live account; on the paper account the first automatic night of item 6 takes its place |
| infra | `docs/runbooks/p5-record.md:24` | "with the owner attended, ending in kill 3" | the same |
| infra | `bin/qd-rehearsal:634-641, 652-655` | an arming row is staged as `owner`, `execution` or `unknown` | gains a named kind for an automatic arming made under the standing yes, so that the scorer can tell it from `unknown` |
| api | `AGENTS.md:12` | "arms trading sessions" (in the list of what the owner alone does) | as infra `AGENTS.md` |
| api | `README.md:19` | the row of `POST /control/arm`: "owner: Access JWT **and** `x-qd-step-up` (TOTP)" | stands; one row added for the automatic route |
| api | `README.md:277-278` | "or arms trading by itself: only the owner"; "It never accepts an arm record, a kill or a clear from a machine key" | one exception named: the automatic arming of D-035, paper only. Kill and clear stay the owner's |
| api | `SECURITY.md:18` | "Owner routes ... refuse any machine key; arming and clearing a kill also need a single-use TOTP code" | stands for the owner's routes; the automatic route is described beside it |
| api | `src/quantdesk_api/control.py:3` | "Who may call: the owner ... and never a machine key" | stands for this module; the automatic route lives apart from it |
| console | `AGENTS.md:12` | "arms trading sessions" | as infra `AGENTS.md` |
| console | `src/lib/now-state.ts:65` | "Trading is off until the owner arms it." | words that are also true on an automatic night |
| console | `src/lib/safety.ts:416` | "No entry is sent until the owner arms again." | the same |
| console | `src/lib/safety.ts:507-508` | "Trading is off until the owner arms it." | the same; `test/unit/safety.test.ts:141` pins these words and changes with them |
| core | `AGENTS.md:12` | "arms trading sessions" | as infra `AGENTS.md` |
| core | `contracts/control.schema.json:5` | "Only the owner arms" | only the owner arms, or the paper account itself under D-035. A contract change in core. Its copies follow by each repository's own sync: `contracts/control.schema.json:5` in api, console, execution, gap-hunter, market-data and options-clone; research `src/quantdesk_research/schemas/core/control.schema.json:5`; console `src/gen/control.ts:4` |
| core | `src/quantdesk_core/safety.py:4, 236` | "Trading is off unless the owner arms it for one session"; "The owner's arming for one session" | the same |
| execution | `AGENTS.md:12, 24` | "arms trading sessions"; "Keys and arming are the owner's." | as infra `AGENTS.md` |
| execution | `src/quantdesk_execution/gateway.py:6` | "The owner's arm record is read from quantdesk-api" | names the automatic arming beside the owner's |
| execution | `scripts/check_no_paper_host.py:1-3` and `tests/unit/test_d032_env.py` (`test_d032_env_isolation`) | the word "paper" appears nowhere in shipped source past a file's first line; no order-path module names or compares the environment | both stand, with the one named exception of D-032 item 3 above: one listed line in execution where an automatic arming is refused unless it is for the paper account. The check and the test name that one place and refuse any other |
| execution | `docs/runbooks/arming-refusals.md:49` | "until the owner arms again" | until the owner arms again, or on the paper account switches automatic arming on again |
| execution | `docs/runbooks/first-contract-canary.md:1-4` | "owner-attended"; "the owner, at the console and with the phone, for the whole run" | stands for the live account; a first section says that on the paper account item 6 of D-035 takes its place |
| execution | `docs/runbooks/first-contract-canary.md:20-33, 56-57` | "The abort rule"; "no stop at the broker within 60 seconds of the fill means abort" | the same: on the paper account the system's own closers act without him |
| gap-hunter | `AGENTS.md:12` | "arms trading sessions" | as infra `AGENTS.md` |
| market-data | `AGENTS.md:13` | "arms trading sessions" | as infra `AGENTS.md` |
| options-clone | `AGENTS.md:39` | "and arms sessions" | as infra `AGENTS.md` |
| options-clone | `docs/differences.md:228` | "The owner arms with" (his limit for one contract) | words that also hold for the standing yes; the limit itself is unchanged |
| research | `AGENTS.md:11, 35` | "Keys and arming are the owner's."; "and arms sessions" | as infra `AGENTS.md` |
| research | `registry/records/experiments/QD-EXP-0004.md:74` | "A session counts only when execution was armed by the owner for it" | the text is not rewritten: a new record linked to this one (the design's line i) says that an automatic arming under the standing yes counts |
| research | `registry/records/experiments/QD-EXP-0004.md:83-100` | "An arming counts only when it is the owner's." | the same new record |
| research | `registry/records/experiments/QD-EXP-0004.md:358-362, 371-373` | the verdict words "took no arm that was not the owner's", "took an arm not from the owner"; the stop rule "the owner disarms before the next session" | the same new record; it also says how the one-contract night is scored |

**These lines stand** and are listed so that nobody changes them: every "Agents never ... arm trading" line (infra
`AGENTS.md:12-14`, api `AGENTS.md:14`, core `README.md:71`, infra `docs/runbooks/kill-and-flatten.md:3`, `docs/runbooks/p5-record.md:3`,
and the same sentence in each other repository). Item 8 keeps them. The console's live-readiness pages
(`src/app/readiness/page.tsx:51, 103`, `src/app/live/page.tsx:62`) speak of the live account and stand.

## Supersedes

Nothing. D-030, D-031 and D-032 stay in force. This record amends them for the paper account only:

- D-030, and D-032 item 9: "the owner arms each session" becomes, on the paper account, one standing yes.
- D-032 item 3: one named exception, as the table says. No other order-path code may branch on the environment name.
- D-031: which messages ring at night, by item 10. Its two channels and their routes stay.
- The attended first-contract run and its abort rule: replaced on the paper account by item 6.

On the live account every one of these stands as written.

## Consequences

- **Nothing of the arming chain merges before this record is accepted.** The design and its prototype are for
  reading. The first pull request of the chain names this record.
- **To build first,** each in its own reviewed pull request: the owner's route for the standing yes; the nightly
  decision on the host; the one arming request with its own key; the take, the confirmation, the durable stop and the
  one-trade limit in the order service; the order service's rule for a database that fails while a trade is open; the
  "did not arm" message and one alarm from outside the host; the new scoring record and the scorer's part.
- **To prove first:** the must-hold items of the design (its section 4), by the proof plan of its section 9. Item 9
  of this record holds the system off until they are proven.
- **The owner's own steps:** accept this record; merge each pull request; create the new arming key and its scope;
  install the units on the host; give the standing yes; run the drills. Nobody else can do these.
- **The rule texts of the table** change after this record, each in its own repository. Until they do, this record is
  the source where they differ.
- **Costs.** The owner is not present for the first trade. A night can be lost to one failed check. After any stop
  the system waits for him, even when the cause is small. The limits he accepts for the first nights are those of the
  design's section "Open for the owner".
- **Not changed:** every trading rule and limit; the live account and everything D-030 says of it; the two paging channels (D-031);
  the rule that agents never hold a key, place an order or arm.
