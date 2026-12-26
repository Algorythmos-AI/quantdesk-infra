# Handover: arming the options clone on paper, Wed 23 Dec 2026 (New York)

**Record of 22 to 25 December 2026, not instructions. Run no command from this page.** Current state:
[state-2026-12-25.md](state-2026-12-25.md). Automatic arming:
[D-035](../decisions/D-035-automatic-paper-arming.md). Install: [auto-arm.md](../runbooks/auto-arm.md).

Written Tue 22 Dec 2026, about 16:25 New York (Wed 23 Dec, 08:25 Sydney). It is for whoever takes over
with no memory of the work so far. It holds no dollar figure, no balance and no full account number: the owner has
those. Accounts are named by their last three characters.

Sydney is 16 hours ahead of New York this week. Every time below gives both.

**The runbook is `docs/handover/deploy-paper-2026-12-22.md` on `main` (ea1768d on 23 Dec; dc6b8be since 24 Dec).** This page says where things stand
and adds only the commands that page lacks. Where the two differ, the runbook wins, except for the items under
"What the runbook does not say".

## 1. The goal

Arm QuantDesk's options clone on the paper account (`paper-main`, the Alpaca paper account ending JU0) for the Wed 23
Dec New York session, 09:30 to 16:00 New York (Thu 24 Dec, 01:30 to 08:00 Sydney). Arm only if all eight gates of
the runbook's section "Arming on Wed 23 Dec: the gates" pass. If any gate fails or cannot be read, the session runs
disarmed and the first armed session is Mon 28 Dec.

## 2. Rules for whoever takes over

- Never see, ask for, print or store a key or secret. The owner types them.
- Never connect to the QuantDesk host, its cloud project or the lab host. The owner runs every host command. Give
  one command at a time, say what to read in the output, and check what is pasted back before the next.
- Never arm, disarm, kill, place or cancel an order, or start a deploy.
- No test trade in the account ending JU0. Only QuantDesk trades there.
- The owner approves and makes every merge into `main`. Work goes on a branch from `origin/integration`, by pull
  request, squash-merged on green checks.
- Commits are authored `skalaliya <skalaliya@gmail.com>`, with no co-author line and no tool attribution anywhere
  (D-016).
- No dollar limit, balance or account number goes into a repository. The one exception is the clone's own loss stops
  in `quantdesk-options-clone` `config/risk.yaml`.
- Do not weaken or edit a safety check to get past it.
- The owner's Mac is on Sydney time, so its date runs a day ahead of New York. Check the New York time before
  writing any time.

## 3. The state at 16:25 New York, Tue 22 Dec

"Read" means read by this page's writer from GitHub or the code. "Owner" means reported by the owner and not
checked here. Nothing on the host can be read from outside it.

### On `main` (read)

| Repo | `main` | Carries |
|---|---|---|
| quantdesk-infra | ea1768d | the runbook with #170 (order-events comparison), #171 (the gates), #173 (the account ending Y7I at level 2) |
| quantdesk-api | a8ae904 | release #42: orders, trades and decisions scoped to the served account |
| quantdesk-execution | 06194b5 | the paper key pair, the account gate, `position_intent` on every sell |
| quantdesk-options-clone | 7672b80 | release #46: the end-of-day flat check before every `session_end`; release #44: the clone's own day, week and peak loss stops, scaled to the owner's contract size |
| quantdesk-market-data | 1a4cdf3 | core v0.4.0 contracts |
| quantdesk-console | 84b48c0 | the environment label |
| quantdesk-research | b764e6f | records QD-EXP-0004 and QD-DEC-0005 still PROPOSED |

Every repo's `ci` on `main` is green. `integration` equals `main` except:

- **research** `integration` e41ee00 is ahead by #35: the corrected wording of QD-EXP-0004, a PROPOSED QD-DEC-0006
  (the scaled loss stops as a known difference) and a test change that lets the suite pass before and after the
  owner's acceptance. The acceptance commit goes on top of it.
- **execution** `integration` 243488c is ahead by one docs file (the canary runbook).
- **console** `integration` 587b635 is ahead by #78 (wording). Not for tonight.

Open pull requests, all to be left alone: execution #55, market-data #45, options-clone #17 (draft), console #79.

### Not deployed (read from the record of the last deploy, 20 Dec)

The host still runs the 20 Dec images and an infra checkout at f6e2fb6. Nothing of 22 Dec is on the host until the
owner's deploy. So until the runbook's step 3, the host's own `bin/qd-rehearsal` and
`docs/runbooks/rehearsal-evening.md` are the older ones: use the command in section 5, step E.

### Done by the owner (owner)

- The lab's stock bot was stopped at 15:28 New York on 22 Dec with its own kill for that desk alone. Its status
  showed that desk stopped and the others running.
- The broker-side suspension on the account ending JU0 is lifted. The account reads: options trading level 2,
  shorting off, multiplier 1, no position, no order since 21 Dec 19:00 New York.
  (Read as well, through the broker's API at 16:07 New York: `trade_suspended_by_user` false, `trading_blocked`
  false, level 2, no position, no open order.)
- The key pair of the account ending JU0 was regenerated.
- `qd-execution-alpaca-paper-key-id` exists with version 1. `qd-execution-alpaca-paper-secret-key` exists with
  versions 1 and 2; **version 1 holds the wrong value, version 2 is right.** The host's account can read both
  secrets.
- The account ending Y7I (market-data's key, used for the stop test) was changed from options level 3 to 2 and read
  back. Its key pair must never be regenerated: market-data runs on it.

### Open, in the order it blocks

1. **The new pair is not confirmed to work, and version 1 of the secret key is not confirmed disabled.** The host
   reads `versions/latest` of each secret (`secrets/qd-sm-read`), so it takes version 2 while that is the
   most recently created version (a disabled newest version reads as missing; it never falls back to an older
   one). Disable version 1, so it can never be read by number or enabled again by mistake. The pair is confirmed
   at the runbook's step 6.4 and step 9: the `account-fields` job prints numbers and execution's log shows no
   `BROKER_KEY_*` code. Never by a test order.
2. **The old access to the account ending JU0 is not dead.** After the pair was regenerated, the "Alpaca Paper
   Trading" connector still read the account (16:07 New York). If it is linked by an authorisation grant and not by
   the key pair, regenerating does not end it; which one it is was not verified. It has order tools. The owner
   disconnects it before arming, and gate 2 stays open until that is done.
3. **The lab host still holds the old key lines for that desk.** The owner removes them after the lab's run of 22
   Dec ends.
4. **Pushover.** `qd-pushover-app-token` and `qd-pushover-user-key` need values **before the runbook's step 6.4**,
   because execution reads them once, when it starts. Without them every arming is refused `PAGER_UNVERIFIED`, the
   09:20 check is switched off, and there is no arm.
5. The rehearsals, the deploy, the acceptance, the build constants, the second research release, the stop test and
   the gates: section 5.

## 4. What the runbook does not say

- **Gate 1 is not passed.** The stop test of 22 Dec (14:19 New York, the account ending Y7I) met every criterion of
  the probe, but that account then read level 3 and the account ending JU0 reads 2. The owner decided to repeat it
  at level 2. Command and pass criteria: section 5, step I.
- **The clone's own cap on a contract's price is far above the owner's.** The owner's cap exists only in the arming
  figures, so execution refuses dearer entries `SIZE_ZERO`: no page, only the journal and the clone's decision log.
  The clone picks the strike nearest the share price and has no fallback to a cheaper one. Expect few fills,
  possibly none. The owner decided not to change the contract rules. After the session, count the `SIZE_ZERO`
  refusals for the owner.
- **A day the clone's own day stop trips scores FAIL that evening**, whether or not QD-DEC-0006 is accepted: the
  scorer does not read it.
- **Research scores the day `armed` only if the arming was issued at or before 10:00 New York.** A later arming is
  accepted by the api (its only clock rule is 16:30 and the same New York day) but scores `partial`.
- **Before any live arming, remind the owner:** one entry may use at most a quarter of equity, so the live account
  needs four times the owner's cap on one contract.

## 5. What is left, in order

Each step names its machine. "Host" is the QuantDesk host, as root through `sudo`, by the owner.

### E. The rehearsals of Mon 21 and Tue 22 Dec. From 16:30 New York Tue (08:30 Sydney Wed), before step F

Host. The deploy moves the clone's journal, and those days cannot be scored afterwards.

1. Ask the owner whether Monday 21 Dec was scored. Sessions are scored in order: an unscored Monday refuses Tuesday
   with exit 4 and names the day.
2. The owner copies the lab's decision file of the session to the host under its own name, `<date>.jsonl` (the lab's
   `var/options/decisions/<date>.jsonl`).
3. One day at a time, the older first:

   ```bash
   sudo qd-rehearsal /path/to/2026-12-22.jsonl 2026-12-22
   ```

   This is the command of the host's present checkout (f6e2fb6). Read the last line: `PASS`, `FAIL`, `INSUFFICIENT`
   with a reason, or `ERROR: exit <n>, no verdict`. Exit 0, 1 and 3 are all a scored day. Exit 2 is a refusal (read
   the message: before 16:30 New York, no `session_end` in the clone's journal yet, already scored, out of order).
   Exit 4 names an earlier day to score first. The table is in `docs/runbooks/rehearsal-evening.md`.
4. If the lab's file of a day does not exist: `sudo qd-rehearsal --no-paper-file <date>`, which scores it
   `insufficient`.

Fail here does not block arming. A day left unscored is lost for QD-EXP-0003, which is the owner's to accept.

### F. The paper deploy. 20:00 Tue to 03:45 Wed New York (12:00 to 19:45 Sydney Wed); aim to end by 01:00 (17:00)

Host. Follow the runbook from section 1 to section 9, in order, rollback included. Before it:

- Pushover has values (section 3, open item 4).
- The owner writes the figures file (step G1) at any time before the acceptance commit. It does not depend on the
  deploy.

Points to hold the owner to, all in the runbook:

- Step 1: the order-events comparison must print `0`, or the owner decides knowingly (the runbook says what a held
  feed looks like on the api the host runs today).
- Step 3 first. Never execution or the clone before the infra checkout is on `main`.
- Step 4: the `api.json` ceilings at or above every arming figure; the `jq -e` check prints `true`.
- Step 6.3: `accounts.json` allows the account ending JU0 as `paper-main` and does not also deny it; the `jq -e`
  check prints `true`. The other paper accounts and the live account stay on the deny list.
- Step 6.4: read the Pushover line **before** the deploy, and write down execution's digest. It goes into step H.
- Step 7: `qd-main-digest options-clone` logs that the image was built from 7672b80 (since 24 Dec; it was 1ca288a).
- Step 9: health ok, the console shows the environment label, `account-fields` prints numbers, every timer has a
  next run, no `ACCOUNT_*`, `BROKER_KEY_*`, `ENV_*` or `JOURNAL_ACCOUNT` code.

If a step fails and its own text does not say how to go on: the runbook's rollback, and Wednesday runs on the 20
Dec state, disarmed. Go or no-go is the owner's; a proposal is to roll back if step 9 is not green by 01:30 New
York (17:30 Sydney).

### G. The acceptance. Before step H; any time after G1

**G1. The figures file (host).** Run once. A second run makes a new nonce and so a new hash.

```bash
sudo ls -l /srv/quantdesk/policy/
```

Read: `accounts.json` is there and `paper-figures.json` is not. If it is there already, stop and ask the owner
which file is the true one. Then the write, with the owner's own figures in place of each `<...>` (they are in the
owner's private note, not here):

```bash
sudo bash -c 'umask 077; jq -n --arg nonce "$(openssl rand -hex 32)" "{nonce: \$nonce, arm: {budgets: [{engine: \"options_clone\", usd: <budget>}], per_trade_max_loss_usd: <per trade>, per_day_max_loss_usd: <per day>, per_week_max_loss_usd: <per week>, max_positions: <positions>, max_gross_usd: <gross>}, paper_balance_usd: <balance>}" > /srv/quantdesk/policy/paper-figures.json'
```

`budgets` holds only the engines the owner gives a budget in the arm dialog: the console sends no entry for an
engine left empty, and the evening's comparison is exact. Then:

```bash
sudo ls -l /srv/quantdesk/policy/paper-figures.json
sudo jq -e '(.nonce | test("^[0-9a-f]{64}$")) and (.arm | keys == ["budgets","max_gross_usd","max_positions","per_day_max_loss_usd","per_trade_max_loss_usd","per_week_max_loss_usd"]) and (.arm.budgets | length == 1)' /srv/quantdesk/policy/paper-figures.json
sudo sha256sum /srv/quantdesk/policy/paper-figures.json
```

Read: `-rw------- 1 root root`, then `true`, then 64 hex digits. If the check does not print `true` (a
placeholder left in makes `jq` fail and leaves an empty file), the file is not valid: `sudo rm` it and write it
again; the hash is not yet used anywhere. The owner pastes back only `true` and the hash,
never the file or the nonce. The hash is public by design. The file is never edited afterwards: the evening's check
R6 fails when its hash differs from the record's.

**G2. The acceptance commit (the owner's, on research `integration`, on top of e41ee00).** The records are the
owner's to accept; prepare nothing beyond this list.

| File | Change |
|---|---|
| `registry/records/experiments/QD-EXP-0004.md` | `status: ACCEPTED`; `paper_figures_sha256: "<the hash of G1>"`; `r1_protect_ceiling_s: <the owner's number>` |
| `registry/records/decisions/QD-DEC-0005.md` | `status: ACCEPTED` |
| `registry/records/experiments/QD-EXP-0003.md` | `superseded_by: QD-EXP-0004`; `superseded_from:` the New York date of the first armed paper session (accepted on 24 Dec as `"2026-12-24"`, research #37) |
| `tests/test_registry.py` | the two pinned statuses, `PROPOSED` to `ACCEPTED` |

Pass: `make ci` green (registry: 0 issues). What the evening then scores, and a disarmed Wednesday: section 7.

On `r1_protect_ceiling_s`: the gateway's own bound is in polls, not seconds. It latches `unprotected` when an open
trade has no stop working at all for `unprotected_polls_latch` (2) fresh polls, at 2.0 s a poll
(`risk/limits.py`, `__main__.py`); a stop sent and not yet answered counts as working. R1's clock runs from the
broker's fill time to the first poll that sees the stop resting. The number is the owner's.

### H. The build constants and the second research release. After step F's 6.4, before arming

1. Branch from research `origin/integration`. In `src/quantdesk_research/rehearsal/armed.py` put execution's image
   digest from step 6.4, as `sha256:<64 hex>`, into `LATCH_BUILDS` and `EVIDENCE_BUILDS` (both empty today: with
   them empty every `LATCH` disarm is a fault and R5 is never PASS). The test
   `test_no_build_is_known_to_include_48_yet` must change in the same commit. Pull request into `integration`,
   squash on green.
2. Release pull request, research `integration` into `main`. The owner merges it, with a merge commit.
3. Host, when `main`'s `ci` (test and image) is green. Research is not held by the deploy window, but no deploy runs
   while the desk is armed:

   ```bash
   d=$(sudo qd-main-digest research); echo "$d"; sudo qd-deploy research "$d"
   ```

   Read: the log names the release's merge commit, exit 0, and `sudo qd-status` shows research on the first 12 hex
   digits of `$d`. Exit 2 is a refusal with nothing changed; run it again.

Fail: gate 7 stays open, no arm.

### I. Wednesday morning, New York (Thu 24 Dec, Sydney)

**The first armed session moved to Thu 24 Dec New York, a half day.** The times below are those of a full session from
10:00 on; for the half day use `christmas-eve-2026.md`, part 4.

| New York | Sydney | What | Who and where |
|---|---|---|---|
| 08:55 | 00:55 | the clone's pre-open report: the editions feed its names | timer; the owner reads it on the host |
| 09:05 | 01:05 | `qd-execution-pager-check`: gate 4 | timer; owner reads `journalctl` |
| before 09:20 | 01:20 | the connector is disconnected, the account ending JU0 is flat with no open order, the suspension is off: gate 2 | owner, Alpaca dashboard |
| 09:20 | 01:20 | `qd-execution-arm-window-check`: gate 5 | timer; owner reads `journalctl` |
| 09:00, 09:25 | 01:00, 01:25 | the clone's session job starts (timer, 09:00); its own start is 09:25 | timer |
| 09:45 | 01:45 | the stop test at level 2: gate 1 | owner, his Mac |
| by 10:00 | 02:00 | the owner arms in the console, if all eight gates are YES | owner |
| 10:00 to 14:30 | 02:00 to 06:30 | the clone's entry window | |
| 15:10 | 07:10 | the clone closes anything open | |
| 16:45 | 08:45 | end-of-day reconcile; it must be clean | timer |
| after the 16:45 reconcile has ended | after 08:45 | `sudo qd-rehearsal /path/to/2026-12-23.jsonl 2026-12-23` (or `--no-paper-file 2026-12-23`). Not before: once the build constants are filled, a missing end-of-day result is R4 `FAIL`, and a result is written once | owner, host |

Exact job names, `journalctl` lines and what each exit means are in the runbook's gates section and section 10.

**The stop test (the owner's Mac, folder `~/Code/quantdesk/reviews/p4-exp1`).** It runs on the account ending Y7I,
never on the one ending JU0.

- The contract: an SPY call that expires **after the day of the test** (for Thu 24 Dec: Mon 28 Dec or later), ask 0.30 to 1.00, spread at most 0.10. On 22 Dec a
  strike about five points above the share price fitted. Any option quote source will do; the account ending JU0
  will have no connector by then. The symbol's form is `SPY` + `YYMMDD` + `C` + the strike times 1000 in eight
  digits.
- The key pair of the account ending Y7I is in the owner's password manager, or in Secret Manager as
  `qd-market-data-alpaca-key-id` and `qd-market-data-alpaca-secret-key`. The owner has it to hand before 09:45.

```bash
cd ~/Code/quantdesk/reviews/p4-exp1
caffeinate -i python3 -I p4_stop.py --env paper --symbol <SYMBOL> --offset 0.05 --wait-min 1 --probe-second-stop
```

- Before typing `yes`: every check reads `[PASS]`, and the line `options level >= 2: level N` shows **2**. The
  script passes at 3 too, so this is read by eye. Anything else: type `no`, and gate 1 fails.
- Do not press Ctrl-C. The run ends in about three minutes and prints a `Files:` line.
- Pass, read from the `summary.json` that line names, never from the terminal alone: `result` is
  `STOP_TRIGGERED_FILLED` or `STOP_RESTED_NOT_TRIGGERED`; `rested` true with `new` in `rested_statuses`;
  `unknown_statuses` empty; `flat` true; no `short_seen`; no top-level `position_intent_refused`;
  `second_stop_probe.with_sell_to_close.outcome` is `refused`, its `about_qty` true, and its `error` is about the
  quantity held or about not selling uncovered options; the check `options level >= 2` has detail `level 2`.
- Any other answer, a run that cannot start, or no file by 10:00 New York: gate 1 is not passed. No arm on
  Wednesday. The run of 22 Dec is in `reviews/p5-evidence/p4/api-paper-20261222T191918Z-ac9272ba/` for comparison.
- Endings that need a hand (`Flat: NO`, a short position): `reviews/p4-exp1/STAGE1-RUN-DAY-CHECKLIST.md`, "Closing
  by hand".

**Arming.** The owner types the figures of his figures file into the arm dialog, field for field. A field that
differs fails R6 that evening. The first armed session is run as execution's
`docs/runbooks/first-contract-canary.md` describes: one contract, one position, the owner watching, and a filled
entry with no stop at the broker within 60 seconds is Kill 3.

## 6. The eight gates

| # | Gate | State | Evidence |
|---|---|---|---|
| 1 | Broker stop test at options level 2 | **open** | Read: the 22 Dec `summary.json` meets every probe criterion, at level 3. Owner: the account ending Y7I is now at 2. The repeat is step I |
| 2 | Lab bot paused; the account ending JU0 flat, no open order; suspension lifted; no other tool can trade in it | **open** | Owner: bot stopped, suspension lifted. Read at 16:07 New York: flat, no open order, suspension off. Open: the connector still reads the account |
| 3 | Deploy finished, health ok, no refusal code | **open** | not started |
| 4 | Pager check accepted on both channels, 09:05 New York Wed | **open** | Pushover has no value yet (owner) |
| 5 | Arming check clean, 09:20 New York Wed | **open** | runs only if the timer is enabled, which needs Pushover before step 6.4 |
| 6 | Figures chosen; the clone's loss stops released and deployed; api ceilings at or above every figure | **open** | Owner: figures chosen. Read: the stops are on the clone's `main` 7672b80. Open: the figures file, the ceilings (step 4), the clone's deploy (step 7) |
| 7 | Records accepted, builds filled, research released and deployed | **open** | Read: records PROPOSED on `integration` e41ee00; the suite passes before and after acceptance. Open: steps G and H |
| 8 | The paper-applicable lines of `docs/runbooks/go-live-checklist.md` reviewed with the owner | **open** | not started; which lines apply on paper is the owner's reading |

None is passed. None is unknown in the sense of unreadable: each has a named reading above or in the runbook.

## 7. What the evening scores, and a disarmed Wednesday after the acceptance

Checked on 22 Dec by running research's own commands at `integration` e41ee00 on a copy of the registry with exactly
the changes of step G2, and inputs staged in the shape the evening command writes. Not run on the host.

- **It is safe to commit and deploy the acceptance before knowing whether Wednesday is armed**, in the sense
  that a disarmed Wednesday holds nothing back: it is scored by the `armed` command, and Mon 28 Dec scored `pass`
  after it in the same run. Its verdict is `not_armed` (exit 8) only if no disarm of execution lies in its span;
  after step 6.4's `init` it is `fail` (exit 1), see below. Thu 24 Dec is a half day: exit 6, nothing written, and
  the evening command prints `ERROR: exit 6, no verdict`, which is expected.
- **The acceptance acts only once it is in the deployed research image**: the registry is copied into the image.
  A commit that is not released and deployed leaves the host answering exit 2, "QD-EXP-0004 is not ACCEPTED".
  On an armed day nothing is written then, so the day can be scored later, but a late run stages the host's
  state of that later moment. On a disarmed day without the deployed acceptance the evening command scores the day
  under QD-EXP-0003 and writes that result.
- **Wed 23 Dec must be scored before any later day**: without its result, 24 and 28 Dec answer exit 4 and name it.
- **Mon 21 and Tue 22 Dec must have their QD-EXP-0003 results first** (step E). Without them the closing run of
  QD-EXP-0003 answers exit 4, the evening command prints "QD-EXP-0003's closing run exited 4; nothing scored", and
  `armed` never runs. The owner can read which days have a result:
  `sudo ls /srv/quantdesk/research/research/reports/rehearsal/options_clone/`.
- **Wednesday is expected to score `fail`, armed or not, as the code stands.** Read in the code and confirmed by
  the run: research calls any `disarm` in execution's journal between Tuesday's close and Wednesday's close a
  fault unless it is a loss latch (`rehearsal/armed.py`, `disarms`), and the first line of a new journal is a
  `disarm` with reason `OWNER` (execution `outbox/journal.py`, `create`), written by `init` in the runbook's step
  6.4, inside that span. An armed Wednesday with every other check passing scored `fail` in the run. This changes
  nothing that trades. Whether the first line of a journal should count is a rule of QD-EXP-0004, so it is the
  owner's decision, and a change to the scorer would have to be released and deployed before Wednesday evening's
  `sudo qd-rehearsal` (research deploys only while the desk is disarmed). Not started.
- Other ways a Wednesday scores `fail`: the api recorded an arming that execution then refused (for example the
  pager not accepted). `insufficient` when the api's audit rows are not staged.

## 8. Where things are

- The runbook: `docs/handover/deploy-paper-2026-12-22.md` (`main`).
- The decision: `docs/decisions/D-032-paper-account.md`, with the amendment of 22 Dec.
- The evening command: `docs/runbooks/rehearsal-evening.md`.
- The canary: quantdesk-execution `docs/runbooks/first-contract-canary.md`.
- On the owner's Mac only, in no repository: `~/Code/quantdesk/reviews/` (the day's notes in
  `handover-2026-12-22.md`, the stop-test script and checklist in `p4-exp1/`, its evidence in `p5-evidence/p4/`).
