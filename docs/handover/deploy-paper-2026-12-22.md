# Deploy runbook: the paper account (D-032), Tue 22 Dec evening / Wed 23 Dec 2026

**Record of 22 to 25 December 2026, not instructions. Run no command from this page.** Current state:
[state-2026-12-25.md](state-2026-12-25.md). Automatic arming:
[D-035](../decisions/D-035-automatic-paper-arming.md). Install: [auto-arm.md](../runbooks/auto-arm.md).

The owner runs every command here on the host. Agents never run any of it.
Design: `docs/design/paper-account.md` (§11 pre-flight, §12 order, §12a rollback). This page is the exact sequence as built,
and it overrides the design where the two differ (the differences are listed at the end).

**Moved by one day (22 Dec).** The window first written here, Monday evening to Tue 03:45 New York, passed with the
releases unmerged.

**The owner's decisions of 23 Dec Sydney (22 Dec New York), which this page now follows** (recorded as the amendment
at the end of `docs/decisions/D-032-paper-account.md`):

1. **Wed 23 Dec (New York) is armed on the paper account if every gate of "Arming on Wed 23 Dec: the gates" passes.**
   If any gate is not met, Wednesday's session runs disarmed, and the first armed session is Mon 28 Dec.
2. `paper-main` is an **existing** paper account, the one ending JU0, which was the Trading Lab's stock bot account.
   No account is opened. That bot is paused, only QuantDesk may trade in the account, and you regenerate its key pair
   so that no other tool holds it (§0.2).
3. Its balance is **not** reset. Your arming figures limit the risk (§10 item 5 says what that means for the loss
   latches).
4. You suspended new orders on that account at the broker while it is handed over. Lift that before arming (gate 2).

**Window:** Tue 22 Dec 20:00 New York or later, disarmed, and **finished, rollback included, before Wed 03:45 NY** (from then the api,
execution and market-data deploys, `qd-install-units` and their rollbacks refuse; `--override-window` exists but is not for this).
The deploy itself is done disarmed, and nothing is armed on Tuesday evening: an arming for Wednesday's session can
only be made on Wednesday in New York (see the gates section). Thu 24 Dec is listed as an early close and Fri 25 Dec
as closed (read the calendar on the host, which is what arming goes by); the next full session is Mon 28 Dec.

**Prerequisite:** Monday's deploy (`deploy-2026-12-20.md`) is done, and **the rehearsals for Mon 21 Dec and Tue 22 Dec
have run** (step 1): the paper deploy moves the clone's journal aside, and a rehearsal run after that scores those days
insufficient.

**Infra first.** Execution's release refuses to start without `QD_ACCOUNT_REF` (`ACCOUNT_REF_NOT_ALLOWED`), which only
the infra release (#166: #144, #146, #151, #153, #165) supplies. Never deploy execution or the options clone before
step 3 has put that release on the host. `docs/runbooks/d032-install-order.md` gives the order inside step 3 and why.

**Corrected on Thu 24 Dec 2026 (Sydney).** The deploy began on Wed 23 Dec and stopped part-way. Read the host's state
before any step, and never repeat a finished one: not step 1's backups, step 3, 6.1's `mv` or step 7's `mv`. **Do not
run `sudo qd-up` before step 6.4 is green:** it would start the old execution image on the paper policy. The first
armed session is the half day of Thu 24 Dec New York; its times are in `christmas-eve-2026.md`, part 4. Where a
section below still says Wednesday, its times are those of a full session.

---

## 0. Before the window (no host)

### 0.1 Merges and releases, in this order

State on Mon 21 Dec 07:00 Sydney (Sun 20 Dec 15:00 New York). Monday's live-path releases are on `main`; the paper
code below is merged into `integration` and **not released**. Nothing here goes into any `main` until you confirm
Monday's deploy is finished: `qd-deploy` takes whatever `:main` names at that moment. Each release is a PR
`integration` → `main`, merged with a merge commit, and **only on your go-ahead, one at a time**.

Already merged into `integration` (19 and 20 Dec):

| Repo | PRs | Notes |
|---|---|---|
| core | #16 (v0.4.0) | on `main` through release #15 with Monday's releases; the `v0.4.0` tag is your call |
| api | #36, #37 (21 Dec), #39, #40 (22 Dec) | release PR #38. `api.json` gains `env` (step 4); #37: no false `qd-api-clone-heartbeat` page once the clone ends flat at verify_flat. #39: the former account's snapshot rows are kept and not served, so the desk does not read late beside `paper-main`; until the paper account's first snapshot the engine reads not known (404 `NO_SNAPSHOT`). #40: the gateway's own order events (a delivery close) are stored |
| console | #69, #70, #72 (21 Dec); #73, #74, #76 (22 Dec) | #69, #70 and #72 are on `main` through release #71; #73 and #74 through release #75 (merged 22 Dec, 07:16 UTC). #73: Risk gains dollars made or lost on closed trades beside the day and week limits, Trades gains a blotter of the last 100 closed trades that names each symbol (your decision, 22 Dec). #74: the arm form says the longest arming that can be made now and refuses, before the step-up code, one that would end after 16:30 New York. Step 4's console deploy takes `main` as it is then. #76 is release PR #77, not needed this phase: it only changes what the arming tile says when an arming funds one of two engines, and the host runs the options clone alone |
| research | #24, #26 (QD-DEC-0005, **PROPOSED**), #27 (QD-EXP-0004, **PROPOSED**), #29, #30, #32 | merging #26 and #27 did **not** accept the records: acceptance is your own commit (§0.3) |
| execution | #46, #47 (both `mutation` checks green), #53 (options level, holiday deliveries), #56 (`ENTRY_STOP_AT_BID`: an option stop, as sent, at or above the bid is refused before any send) | release PR #54. Sends `position_intent`, as Monday's release #49 already does: see §10 item 1 |
| options-clone | #37, #38 (21 Dec), #40 (`ENTRY_STOP_AT_BID` counts as refused before send; pairs with execution #56), #41 (22 Dec: a close the gateway makes itself, at the expiry cut-off, the session's end or kill 3, ends the engine's trade at that leg's price; before, it re-sent a stop and paged "a lot was sold by hand"), #42 (22 Dec: core v0.4.0 and its contract bundle; the pipeline check's page names the check family that failed instead of "(host)"; no source change) | release PR #39. #38: the session job asks market-data for a calendar window it holds; on 21 Dec it stopped at 09:05 New York on a 503 and sent no heartbeat |
| market-data | #58 (21 Dec), #60 (22 Dec) | release PR #59. #60 moves it to core v0.4.0 and that contract bundle. **Deploy it in step 7a, after the api and after execution, never before the api:** the api marks a service whose bundle differs from its own `down (CONTRACT_MISMATCH)`. So between the api's deploy (step 4) and market-data's (step 7a) the Host page reads market-data as not known and `/health` reads down: expected, not a fault. Without #60 it stays so for the whole paper period and the 07:00 digest pages each weekday |
| infra | #141, #150, #160, #164 (21 Dec) | #164: the 08:55 pre-open check is skipped on a holiday. #160: `qd-install-units` runs `qd-egress-reset` after its Docker restart (step 3) |

Still to do, in this order:

| # | What | Waits for |
|---|---|---|
| 1 | You accept QD-DEC-0005 and QD-EXP-0004 on research `integration` (§0.3) | your figures file and `r1_protect_ceiling_s`. **Not done on 22 Dec:** both are still PROPOSED on research `main` (b764e6f). Not needed for the install; **needed before any arming, so before Wednesday's if Wednesday is to be armed** (gate 7, §10 item 6) |
| 2 | Release PRs into `main`: api → console → research → execution → options-clone | **done 22 Dec:** api #38, console #75 and #77, execution #54, options-clone #39, market-data #59 and research #34 are on `main`. Research #34 carries the `armed` command with the two records still PROPOSED, so a second research release follows row 1 |
| 3 | Infra into `integration`: #144, #146, #151, #153, #165 | **done 22 Dec**, each on green CI with two independent reviews. #142 was merged after research #34 and is on `main` through release #167, so step 3 installs the new `qd-rehearsal`. While QD-EXP-0004 is PROPOSED an armed evening ends "ERROR: exit 2, no verdict"; a disarmed evening is scored as before (step 9) |
| 4 | Infra release PRs into `main` (#166, then #167) | **done 22 Dec.** #166's body names two decisions that are still yours (AGENTS rule 1's "paper profile" wording, and whether your §0.2 steps are done) |
| 5 | This runbook (#152) into `integration` | **done 22 Dec**, on `main` through #167 |
| 6 | The api's release #42 into `main` | **done:** api `main` is a8ae904. Step 4 deploys whatever `:main` names then |
| 7 | The options clone's own loss stops (options-clone #43) released into `main` | **done 22 Dec:** #43 is on the clone's `main` (1ca288a) through its release PR, options-clone #44. The clone's `ci` run on that commit finished green. In step 7, `qd-main-digest options-clone` also logs the commit `:main` was built from (`built from commit <40 hex>`): it must start `7672b80` since 24 Dec (release #46, the end-of-day flat check; it was `1ca288a`). If it names another commit, or says `commit not known`, the image is not proven to hold #43: stop and tell me. Needed for gate 6 |
| 8 | Research, a second time: your acceptance commit, the build constants, a research release, a second research deploy | after step 6.4 gives execution's digest. All of it before any arming (gate 7, §10 item 6). Research is not window-gated, so the second deploy may be done after 03:45 NY on Wednesday, while disarmed |

On the host you read each release's digest with `sudo qd-main-digest <app>`, as on Monday.

### 0.2 Alpaca (owner, in the dashboard)

1. **No account is opened** (your decision, 22 Dec New York). `paper-main` is the existing paper account ending JU0,
   formerly the Trading Lab's stock bot account. It must not be the account behind market-data's data key (that one
   stays on the deny list). Its number starts `PA`.
   Before execution first starts on it (step 6.4), all of these are true, read by you in the Alpaca dashboard with
   that account selected:
   - the lab's stock bot is paused and stays paused. Only QuantDesk may trade in this account;
   - the account holds **no position and no open order**. Execution never adopts or sells a position it did not
     open and never cancels an order that is not its own: each poll reports it (`UNKNOWN_POSITION`, `UNKNOWN_ORDER`),
     and an arming is refused `RECONCILE_UNCLEAN` while it is there;
   - nothing but execution fills an order in it on a session day. The 16:45 NY end-of-day job compares the
     journal's fills with the broker's fills of that New York date; one fill from outside is `RECONCILE_MISMATCH`,
     which blocks the next arming.
2. **Dropped (your decision, 22 Dec New York): the balance is not reset.** Nothing in execution needs a particular
   balance. Its loss latches count the change in the account's equity since the broker's previous close, not its
   level (§10 item 5), and its sizing takes the least of the engine's budget, a quarter of equity, buying power and
   the per-trade figure, so on a larger balance your arming figures are what bind. **Do not reset the balance now:**
   a reset can change the account number, and a change of equity after Tuesday's close counts as Wednesday's result.
3. Make its configuration equal to live, field by field: options **trading** level **2** (the account setting
   `max_options_trading_level` 2, then read `options_trading_level`: it must be exactly 2), `no_shorting` true,
   `max_margin_multiplier` "1", `pdt_check`, `dtbp_check`. Write the two side by side in your private notes.
   `options_approved_level` may read 3 (an existing paper account read approved 3, trading 3, 2x margin, shorting on), and
   no setting lowers the approval. This account was the lab bot's, so do not assume any of these already holds. Execution #46, #47 alone still refuse `ACCOUNT_FACTS_MISMATCH` unless **both** levels
   are exactly 2; execution #53 (owner's decision, 21 Dec) accepts approved 2 or more with trading exactly 2, so it must
   be in the execution release (row 2) before the first arm (it is: execution `main` 06194b5).
4. **Regenerate** the account's key pair in the Alpaca dashboard (your decision: so that no other tool holds the
   pair QuantDesk uses), and put the new pair in Secret Manager as `qd-execution-alpaca-paper-key-id` and
   `qd-execution-alpaca-paper-secret-key`. **Do not disable the live pair yet**; that is step 6.2. Create each secret
   as the live pair was made (`gcp/project-bootstrap.md`), and **grant the VM's account on each one**. The account is
   granted secret by secret, so without the binding Secret Manager answers 403, the whole render refuses, and every
   15-minute run pages:
   ```bash
   for s in qd-execution-alpaca-paper-key-id qd-execution-alpaca-paper-secret-key; do
     gcloud secrets create "$s" --replication-policy=user-managed --locations=us-east1
     gcloud secrets add-iam-policy-binding "$s" --member="serviceAccount:${SA}" \
       --role=roles/secretmanager.secretAccessor --format=none
   done
   ```
   (`SA` is the VM's account, as in `project-bootstrap.md`.) If you already created the two secrets, run only the
   `add-iam-policy-binding` line for each. Then add each value as the secret's first version.
5. Check Google's exact answer for a disabled version once (#153 matches its text; if it differs, the render refuses,
   which is safe but blocks step 6.2): create a throwaway secret `qd-test-disable` with one version, disable it, run
   `gcloud secrets versions access latest --secret=qd-test-disable`, and check the error says `is in DISABLED state`.
   Then delete the throwaway secret. It holds no real value.
6. Confirm that no third-party connector or tool you have linked to Alpaca holds this account's **new** key. That includes
   the "Alpaca Paper Trading" connector, which has order tools: one fill from outside execution
   is a reconcile mismatch at 16:45 NY. On 22 Dec that connector's account showed stock orders from another program
   (client ids starting `wt-S-`), options trading level 3, shorting on and 2x margin. If that is the account ending
   JU0, item 3 was not done then: do it. After regenerating the pair (item 4), check that the connector and the bot
   can no longer read the account (whether the broker ends the old pair at once is not verified here), and give the
   new pair to nothing but Secret Manager.
7. **The broker-side suspension.** You suspended new orders on this account while it is handed over. Leave it on
   through the deploy if you wish; it must be **lifted before arming** (gate 2). What execution reads of this, from
   its code (execution `main` 06194b5): of the broker's account it reads `status`, `trading_blocked` and
   `account_blocked`, and refuses `ACCOUNT_NOT_TRADABLE` at an arming, in the 09:20 check and on every entry unless
   `status` is `ACTIVE` and both are false. It does **not** read `trade_suspended_by_user` at all. Read through the
   broker's API on 22 Dec at 14:07 New York, with your suspension on, the account showed
   `trade_suspended_by_user: true` and `trading_blocked: false`: the suspension does not turn `trading_blocked` on,
   so no check of ours catches a suspension left on, and an arming would succeed and then have every order refused
   at the broker. Read the setting yourself, in the dashboard, on the morning of the arming.

### 0.3 Records (owner)

1. Write `/srv/quantdesk/policy/paper-figures.json` (root-owned, 0600): the arming figures under `arm`,
   `paper_balance_usd`, and `nonce` from `openssl rand -hex 32`. Put its `sha256sum` into QD-EXP-0004's
   `paper_figures_sha256`. The evening's report compares every figure of each arming with `arm` in this file
   (QD-EXP-0004's R6), so what you type in the arm dialog must equal it, field by field. Neither `qd-rehearsal` nor
   research's code reads `paper_balance_usd`; QD-EXP-0004's own table still describes it as the planned live funding,
   which your decision not to reset the balance changes. That wording is yours to settle in the acceptance commit.
2. Accept QD-DEC-0005 and QD-EXP-0004: your own commit on research `integration` setting each `status:` to
   `ACCEPTED` (#26 and #27 merged them as PROPOSED) and QD-EXP-0004's `r1_protect_ceiling_s` (research's check
   refuses QD-EXP-0004 as accepted while it is null), before the second research release (§10 item 6). In the same commit set
   QD-EXP-0003's `superseded_by: QD-EXP-0004` and `superseded_from:` the New York date of the **first armed paper
   session** (the superseding record's first session). The value accepted on 24 Dec is `"2026-12-24"` (research #37);
   never edit the accepted record. It must be
   set before that session. If a gate then fails and Wednesday runs disarmed with that date already committed:
   research has a result for a full session with no arming (`not_armed`), but what Wednesday's rehearsal then
   writes under each record was not checked for this page. Tell me before Wednesday's rehearsal.
3. Leave `live_from` null. You set it only at the swap to live.
4. `LATCH_BUILDS` and `EVIDENCE_BUILDS` are code constants in research (`armed.py`), empty on research `main`. Fill
   them with step 6.4's digest (§10 item 6); until then every latch disarm scores as a fault, and R4/R5 read UNKNOWN.

### 0.4 Names are fixed

The paper account's ref is **`paper-main`** everywhere: `accounts.json`, `api.json`,
`/srv/quantdesk/owner/execution/account.env` and `/srv/quantdesk/owner/options-clone/account.yaml`. Never name the paper
account `live-main`. Every mismatch refuses; the name and the registry dates are what keep paper evidence out of every
live gate.

---

## 1. The rehearsals and preflight (host)

After 16:30 NY Tuesday, run Tuesday's rehearsal as `deploy-2026-12-20.md` says (and Monday's, if it has not run), before anything below.

```bash
sudo qd-status | tee ~/paper-before-status.txt          # armed: no
docker compose version                                    # 2.24 or later (#151's env_file needs it)
sudo git -C /srv/quantdesk/infra rev-parse HEAD | tee ~/paper-infra-before.txt
sudo cp -a /srv/quantdesk/policy/accounts.json ~/accounts.json.before
sudo cp -a /srv/quantdesk/api/config/api.json ~/api.json.before
```

Check in the console and in the Alpaca dashboard: no open position and no working order on the live account. If either
is not empty, stop.

**Execution's order events have all reached the api** (execution still running, before step 2). Step 4 makes the api
refuse `live-main` (422 `UNKNOWN_ACCOUNT_REF`) and step 6 moves execution's journal aside, so an event the api has not
taken by then never reaches it: the journal keeps it, the api's order history does not. Execution publishes each
journalled order event until the api answers 200, and nothing on the host shows how many still wait, so compare the two
records:

```bash
sudo jq -r 'select(.schema == "quantdesk/order_event@1") | "\(.engine)|\(.intent_id)|\(.seq)"' \
  /srv/quantdesk/execution/journal/execution.jsonl | LC_ALL=C sort -u > ~/paper-journal-events.txt
pg=$(sudo docker ps -q --filter label=com.docker.compose.project=qd-platform --filter label=com.docker.compose.service=postgres | head -1)
sudo docker exec "$pg" psql -U qd_admin -d quantdesk -At -v ON_ERROR_STOP=1 \
  -c "SELECT engine || '|' || intent_id || '|' || seq FROM order_events" | LC_ALL=C sort -u > ~/paper-api-events.txt
wc -l ~/paper-journal-events.txt ~/paper-api-events.txt
LC_ALL=C comm -23 ~/paper-journal-events.txt ~/paper-api-events.txt | tee ~/paper-events-missing.txt | wc -l      # 0
```

Read: `$pg` is not empty, neither command printed an error, and the last line prints `0`: every order event in the
journal is in the api. The first `wc -l` count is the journal's: if the journal holds order events and it reads 0, jq
did not read the journal, and the final `0` proves nothing (a desk that has never journalled an order event reads 0
truthfully; `sudo ls -l /srv/quantdesk/execution/journal/` shows whether the file is there and not empty). The api's
file may be longer (it also holds events of earlier journals).

Not 0: wait two minutes and run it again (the publisher's tick is 60 s). Still not 0:

```bash
cut -d'|' -f1 ~/paper-events-missing.txt | sort | uniq -c
sort -t'|' -k3,3n ~/paper-events-missing.txt | head -1
sudo docker compose -p qd-execution -f /srv/quantdesk/infra/compose/qd-execution.yaml logs execution | grep -E 'order_events?_'
```

If the lowest-seq missing line's engine is `execution` (the gateway's own event for a delivery or its close), the api
on the host, which predates api #40, refuses it as `UNKNOWN_ENGINE` and execution holds every event after it: waiting
does not help, and no step tonight delivers them, because the api that takes that engine arrives in step 4 together
with the refusal of `live-main`. Whatever the cause, keep `~/paper-events-missing.txt` and tell me before step 2.
Nothing is lost from the journal, which step 6 keeps; going on means the api's order history of `live-main` lacks
those events, and that is your decision. Run the same comparison before any later change of the account ref, the swap
to live included.

`sudo qd-kill 1` (no entries for the whole window). It writes `/srv/quantdesk/control/ROOT`, outside every folder moved
below.

## 2. Stop execution before anything changes

First pause the URGENT healthchecks, with "manual resume" ticked. `qd-execution` is a 1-minute check, so stopping
execution would page URGENT within 3 minutes.

The infra checkout alone changes the secrets: the 15-minute `qd-secrets.timer` and the install's Docker restart both run
the new renderer. From then both key pairs hold real values until step 6.2 retires the live pair, and the old execution
must never start in between.

```bash
sudo systemctl stop 'qd-execution-*.timer'
sudo docker compose -p qd-execution -f /srv/quantdesk/infra/compose/qd-execution.yaml down
```

## 3. Infra

Start the install between :10 and :55 past the hour (its egress reset can take about 4 minutes, and its probe uses the address of `jwks-refresh`, which runs at :07), not from 22:30 to 23:00 NY (market-data's `tape-prune` uploads through the proxy, which the install restarts), and not while `qd-backup` runs (from 19:30 NY, up to 2 hours). The URGENT healthchecks stay paused from step 2.
Execution's checks will be red until step 6: expected.

```bash
sudo git -C /srv/quantdesk/infra fetch
sudo git -C /srv/quantdesk/infra checkout origin/main
sudo /srv/quantdesk/infra/bin/qd-install-units
sudo systemctl stop 'qd-execution-*.timer'      # the install re-enables them; keep them off until step 6
sudo qd-status | grep '^pushover'               # which Pushover case applies: read below
```

**The Pushover case, read once here and used in steps 6, 8 and the rollback.** The install has just rendered the
secrets, and `qd-status` prints the state of the host's Pushover pair, which is rendered from the same two secrets
(`qd-pushover-app-token`, `qd-pushover-user-key`) as execution's:

- `pushover   configured (priority 5 and 4)`: **case A, Pushover holds values.** Leave
  `qd-execution-arm-window-check.timer` **enabled**, here and in every later step. This is the case an armed
  Wednesday needs.
- `pushover   OFF: ...` (a secret has no version, no pair in the paging file, or a malformed value): **case B.**
  Then, and only then: `sudo systemctl disable qd-execution-arm-window-check.timer`. Its 09:20 run would refuse
  `PAGER_UNVERIFIED` and page each morning. In case B no arming is accepted either (§10 item 2), so Wednesday
  runs disarmed unless the values arrive and §10 item 2 is done before the 09:05 NY pager check.
- `pushover   NOT KNOWN`: you ran it without `sudo`.

`qd-status` reads the host's paging file, not execution's process: it says the secrets hold well-formed values, not
that Pushover accepts them. That is what the 09:05 pager check proves (gate 4).

The install's Docker restart renders the secrets: the paper pair (enabled in 0.2.4) renders, and the live files stay as
they were until you disable the live pair in step 6.2.

Read: the install ends `exit 0`, and its output has `qd-egress-reset: egress-proxy restarted, healthy`,
`cloudflared restarted, healthy` and `proxy -> api.telegram.org: tunnel opened (200)`. The console drops for under a
minute while cloudflared restarts. Why: Docker runs with live-restore, so the daemon restart leaves the containers
running, and on 21 Dec the proxy then answered 503 to every new connection for two hours (pages lost, execution blind
to the broker) until it was restarted (infra #160). If the install exits 1 naming "the way out", run
`sudo qd-egress-reset` once; if that still does not print `tunnel opened (200)`, stop and go to the rollback.

## 3a. The second infra install (24 Dec only: the bot's alarms, the host report switched off)

Infra release #184, `main` at `dc6b8be`, from the installed `ea1768d`. **Run it after the 12:00 status and before the
account file of step 6.3**, while execution is stopped: start between :10 and :55, at 13:40 Sydney at the latest, and
only when the 11:30 backup has ended. Too late, or refused: leave it for Friday 12:10. Never after step 9: it restarts
the proxy under a running execution and market-data.

Before it: `sudo qd-status` shows Pushover `configured`, disarmed; in healthchecks.io the check
`qd-options-clone-session` has Pushover attached. Then one line at a time:

```bash
sudo git -C /srv/quantdesk/infra rev-parse HEAD          # ea1768d...
sudo git -C /srv/quantdesk/infra fetch
sudo git -C /srv/quantdesk/infra rev-parse origin/main   # dc6b8be..., otherwise stop
sudo git -C /srv/quantdesk/infra checkout origin/main
sudo /srv/quantdesk/infra/bin/qd-install-units; echo "exit $?"
sudo systemctl stop 'qd-execution-*.timer' 'qd-options-clone-*.timer'   # the install starts every timer
systemctl list-timers 'qd-*' --all
```

Pass: `exit 0`, `egress-proxy restarted, healthy`, `cloudflared restarted, healthy`, `tunnel opened (200)`; no next run
for an execution or options-clone timer; `qd-clone-turnup.timer` next at 09:30 New York. `qd-report.timer`
also shows a next run within 10 minutes: expected, its unit is skipped. Exit 2: refused, nothing changed. Exit 1 means
installed, with something to look at, so no undo by reflex:

- it names "the way out": `sudo qd-egress-reset` once. If that prints `tunnel opened (200)`, go on with the last two
  lines of the block. If it does not, use the undo below.
- it names timers that are not active: `systemctl status <timer>`, still run the last two lines, then stop and tell me.

Straight after a pass, in healthchecks.io: the schedule of `qd-options-clone-session` becomes `30 9,16 * * 1-5`, New York,
grace 10 minutes. With the old one it rings falsely at 09:10. If the check was paused, run
`sudo qd-hc-ping qd-options-clone-session` once. Do not start `qd-clone-turnup` by hand: it would page.

**Never create `/etc/quantdesk/report-bucket`** (the host report has open leaks, #175).

**The bot stays off tonight, for any reason:** `sudo systemctl disable --now qd-clone-turnup.timer` and pause its check,
or it pages URGENT at 09:30, 13:30 and 16:30. The glob `qd-options-clone-*.timer` does not match it.

**Undo.** A checkout of the old commit and an install leave the new timers behind, so remove them first:

```bash
sudo systemctl disable --now qd-clone-turnup.timer qd-report.timer
sudo rm -f /etc/systemd/system/qd-{clone-turnup,report}.{service,timer} /usr/local/sbin/qd-{clone-turnup,report,report-send}
sudo git -C /srv/quantdesk/infra checkout ea1768d
sudo /srv/quantdesk/infra/bin/qd-install-units; echo "exit $?"
sudo systemctl stop 'qd-execution-*.timer' 'qd-options-clone-*.timer'
```

Then put the healthchecks.io schedule back to `0 9 * * 1-5`.

## 4. Api, then console

Edit `api.json` and deploy the api **at once**: the old api refuses `env`, the new one refuses its absence.

```bash
sudoedit /srv/quantdesk/api/config/api.json   # set "env": "paper", "account_refs": ["paper-main"], and the ceilings (below)
sudo python3 -m json.tool /srv/quantdesk/api/config/api.json >/dev/null && echo ok
sudo jq -e '(.ceilings|keys) == ["max_arm_hours","max_gross_usd","max_positions","per_day_max_loss_usd","per_engine_budget_usd","per_trade_max_loss_usd","per_week_max_loss_usd","total_budget_usd"] and (.ceilings|all(.[]; type=="number")) and .ceilings.max_arm_hours>0 and .ceilings.max_arm_hours<=24 and (.ceilings.max_positions|.==floor and .<=100) and .env=="paper" and .account_refs==["paper-main"]' /srv/quantdesk/api/config/api.json   # true; false or an error: fix the file before the deploy
d=$(sudo qd-main-digest api); echo "$d"; sudo qd-deploy api "$d"
```

**The arming ceilings, in the same edit.** `api.json` has a `ceilings` object with exactly these eight fields
(quantdesk-api `config.py`, `Ceilings`; no other key is allowed in it, and none has a default):

| Ceiling in `api.json` | The arming figure it caps | Refusal when the figure is above it |
|---|---|---|
| `per_engine_budget_usd` | each engine's budget | `BUDGET_ABOVE_CEILING` |
| `total_budget_usd` | the budgets added together | `TOTAL_BUDGET_ABOVE_CEILING` |
| `per_trade_max_loss_usd` | per trade | `PER_TRADE_LOSS_ABOVE_CEILING` |
| `per_day_max_loss_usd` | per day | `PER_DAY_LOSS_ABOVE_CEILING` |
| `per_week_max_loss_usd` | per week | `PER_WEEK_LOSS_ABOVE_CEILING` |
| `max_gross_usd` | max gross | `GROSS_ABOVE_CEILING` |
| `max_positions` | max positions | `POSITIONS_ABOVE_CEILING` |
| `max_arm_hours` | the hours from the arming to its end | `ARM_TOO_LONG` |

Set each one **at or above your figure** for that field (the figures of `paper-figures.json`, §0.3), and no higher
than you mean it to be. The figures themselves must satisfy per trade ≤ per day ≤ per week, or the arming is
refused `ARM_INVALID` (core's `ArmingRecord`, which the api applies before it records anything). What the api does with them (quantdesk-api `control.py`, `arm`):

- a figure **above** its ceiling refuses the arming: 422 `ARM_REFUSED` with the code from the table, an
  `arm_refused` row in the audit, nothing armed. A figure equal to its ceiling is accepted;
- a ceiling of **0** therefore refuses every arming, because the api also refuses any dollar figure or listed budget
  under one dollar and fewer than one position (`ARM_ZERO_LIMIT`). The canary runbook recorded the host's ceilings
  as 0: if they still are, no arming is possible until this edit;
- `max_arm_hours` must be above 0 and at most 24, or the api does not start (`CONFIG_INVALID`, as for any key it
  does not know). An arming made just after the 09:20 check and ending at 16:30 NY is a little under 7 hours 10 minutes
  long: 7.2 is enough for it;
- **the file is read once, when the api starts.** A ceiling changed after this deploy has no effect until the api
  starts again, and this page gives no api restart: get them right in this edit.

**Exit 2 is a refusal and nothing changed** (`qd-deploy`'s own header: 0 deployed, 1 failed, 2 refused or misused): the
lock, an api job running (`jwks-refresh` runs at :07 past each hour), or a digest that is not `:main`'s. Read the line
it printed and run the same command again, not between :05 and :10. If you cannot retry within a few minutes, put the
file back (`sudo cp -a ~/api.json.before /srv/quantdesk/api/config/api.json`) before the next :07: on the old image the
hourly `jwks-refresh` refuses the new file and pages, and so would the api at its next restart. Edit it again before
you retry. That is not a failed deploy.

If `qd-deploy` exits 1 and its line says the pull failed and nothing changed, nothing changed: treat it as exit 2.
**On 24 Dec do not run the `qd-up` below; stop and ask the lead** (the api and the console are already deployed).
Any other exit 1 (the old api refuses the new `api.json`, so its automatic rollback fails too): `sudo cp -a ~/api.json.before /srv/quantdesk/api/config/api.json && sudo qd-up`, then
stop and go to the rollback. `qd-up` starts every released app that is not running, the old execution included (down
since step 2, its release still Monday's image, the live pair still rendered until step 6.2). Stop it again at once:
`sudo docker compose -p qd-execution -f /srv/quantdesk/infra/compose/qd-execution.yaml down`.

```bash
d=$(sudo qd-main-digest console); echo "$d"; sudo qd-deploy console "$d"
```

Until step 6 the console shows "Environment unknown" and the desk reads late. Disarmed, that is expected.

## 5. Research

```bash
d=$(sudo qd-main-digest research); echo "$d"; sudo qd-deploy research "$d"
```

## 6. Execution: the paper journal, the secrets, the deploy

1. Move live-main's execution state aside. Nothing is deleted, and it stays in the backups.
   ```bash
   sudo docker compose -p qd-execution -f /srv/quantdesk/infra/compose/qd-execution.yaml down
   sudo mv /srv/quantdesk/execution /srv/quantdesk/execution.live-main.$(date -u +%Y%m%dT%H%MZ)
   sudo install -d -o 10020 -g 10020 -m 0700 /srv/quantdesk/execution
   ```
2. In Secret Manager, **disable every version** of `qd-execution-alpaca-live-key-id` and
   `qd-execution-alpaca-live-secret-key` (exactly one pair may be enabled, or execution refuses `BROKER_KEY_AMBIGUOUS`).
   Then render and check it succeeded:
   ```bash
   sudo systemctl start qd-secrets.service
   systemctl status qd-secrets.service --no-pager | head -5      # Active: inactive (dead), status=0/SUCCESS
   ```
   This needs infra #153 in the release (without it, a disabled version fails the whole render). Disable **every**
   version of each live secret: `latest` is the newest created version, so one disabled newest version is enough for
   the reader, but an older enabled one would come back the moment a version is added.
3. Write the policy and the account ref:
   ```bash
   sudoedit /srv/quantdesk/policy/accounts.json
   #   {"env": "paper", "allow": {"paper-main": "<the PA number of the account ending JU0>"},
   #    "deny": ["<the live account>", "<market-data's data-key account>",
   #             "<every OTHER lab account: never the one ending JU0>"]}
   sudo install -d -m 0755 /srv/quantdesk/owner/execution
   echo 'QD_ACCOUNT_REF=paper-main' | sudo tee /srv/quantdesk/owner/execution/account.env >/dev/null
   sudo jq -e 'def n: gsub("^\\s+|\\s+$";"")|ascii_upcase; (keys==["allow","deny","env"]) and .env=="paper" and (.allow|keys==["paper-main"]) and (.deny|type=="array" and length>0) and ((.allow["paper-main"]|n) as $a | .deny|map(n)|index($a)==null)' \
     /srv/quantdesk/policy/accounts.json        # true: the three keys, env paper, one allowed account, a deny list that does not hold it
   ```
   **The account ending JU0 was a lab account, and it must not be in `deny` now.** The rule is core's
   (`AccountPolicy`, at the commit execution pins): a policy whose allowed number is also denied does not load,
   `ACCOUNT_POLICY_INVALID` (detail word `denied`), and execution refuses to start (exit 3, log line
   `refused_to_start`). `ACCOUNT_DENYLISTED` is the other case: the policy loads, and the number the broker returns
   for the key in use is in `deny`. `deny` may not be empty (`ACCOUNT_POLICY_INVALID`, word `deny`), and the three
   keys `env`, `allow`, `deny` are the only ones allowed. The `jq` line prints no number; it compares the text as
   written, while core compares after trimming spaces and upper-casing, so write each number plainly.
4. Initialise the paper journal with the digest you are about to deploy, then deploy:
   ```bash
   sudo qd-status | grep '^pushover'    # case A or B, as in step 3: read it BEFORE the deploy starts execution
   d=$(sudo qd-main-digest execution); echo "$d"
   sudo env QD_IMAGE_EXECUTION=ghcr.io/algorythmos-ai/quantdesk-execution@$d \
     docker compose -p qd-execution -f /srv/quantdesk/infra/compose/qd-execution.yaml \
     run --rm --no-deps --name qd-execution-init job init
   sudo qd-deploy execution "$d"
   sudo systemctl start 'qd-execution-*.timer'
   echo "$d"    # write it down: it goes into LATCH_BUILDS and EVIDENCE_BUILDS (§10)
   ```
   Case B only (the first line read `OFF`): `sudo systemctl disable --now qd-execution-arm-window-check.timer`.
   Case A (it read `configured` before the deploy): `sudo systemctl enable --now qd-execution-arm-window-check.timer`
   (it does nothing if the timer is already enabled; step 3 disabled it if Pushover was `OFF` then); execution reads the pair once, when it starts,
   so this start has it. A pair that turns `configured` only **after** execution has started (the render runs every
   15 minutes) is not in the running process: that is case B until §10 item 2's restart is done.
   Read: `qd-deploy` exit 0, and `/health` ok. If it fails, its automatic rollback starts the old image on the paper
   policy, which refuses (`ACCOUNT_POLICY_INVALID`): "deploy and rollback both failed", an URGENT page, execution stopped.
   That is expected and safe (kill 1, the marker key): go to the rollback. Any `ACCOUNT_*`, `BROKER_KEY_*`, `ENV_*` or `JOURNAL_ACCOUNT_MISMATCH`
   code: stop and go to the rollback.

## 7. Options-clone

The clone's release with its own loss stops (options-clone #43, release PR #44) and its
end-of-day flat check (#45, release PR #46) is on the clone's `main`, 7672b80 (§0.1 row 7). `qd-main-digest` below names whatever `:main` is at that moment and logs the commit it was built
from: read that line, it must start `7672b80` for gate 6, and the digest `d8e2567c5f94`.

**STOP. Before running this block,** count the `session_end` rows of each past session not yet scored. A day that has
one is scored before the block's `mv` (it needs step 6.4's new execution journal); afterwards it can only read
`insufficient`.

```bash
sudo install -d -m 0755 /srv/quantdesk/owner/options-clone
echo 'account_ref: paper-main' | sudo tee /srv/quantdesk/owner/options-clone/account.yaml >/dev/null
sudo chown 10031 /srv/quantdesk/owner/options-clone/account.yaml
# Both owner files must name the same ref: a different one arms, and every intent is then refused
# ACCOUNT_REF_MISMATCH before execution's journal, with no order event and no page.
sudo cat /srv/quantdesk/owner/execution/account.env /srv/quantdesk/owner/options-clone/account.yaml
sudo mv /srv/quantdesk/options-clone /srv/quantdesk/options-clone.live-main.$(date -u +%Y%m%dT%H%MZ)
sudo install -d -o 10031 -g 10031 -m 0700 /srv/quantdesk/options-clone
d=$(sudo qd-main-digest options-clone); echo "$d"; sudo qd-deploy options-clone "$d"
sudo qd-job options-clone init-journal job init-journal
```

Then start the clone's timers: `sudo systemctl start 'qd-options-clone-*.timer'`. Without
them its session job does not run.

The clone's old state is moved aside because its saved plans carry the `live-main` ref, and its week P&L and drawdown
latch read every saved plan.

## 7a. Market-data

Execution relays the broker calendar that market-data reads, so market-data goes after execution (step 6), as on
20 Dec. Not from 22:30 to 23:00 NY (`tape-prune`). Look at the alert spool first, as on 20 Dec, so an old priority-5
file is not mistaken for a new loss:

```bash
sudo find /srv/quantdesk/market-data/alerts/spool -type f -name '*.json' -ls
d=$(sudo qd-main-digest market-data); echo "$d"
sudo qd-deploy market-data "$d"
sudo qd-status
curl -sS --max-time 5 http://172.30.0.21:8081/health | jq -r '.ts, .status, (.checks[] | "\(.name) \(.status) \(.code // "")")'
```

Read: `qd-deploy` exit 0 (exit 2 is a refusal with nothing changed, as in step 4), HEALTH `running/healthy`, the
first line printed (`ts`) is now, and `calendar` is `ok`. If `calendar` is not ok, market-data started before the relay answered: wait five minutes and read
it again, because it fetches the calendar again by itself. Do not restart it for this. Its last start on the eve of a
session must leave the halt feed connected before 04:00 New York; after a later start or reconnect, a name outside the
default symbols can read halt `unknown` for the whole day.
After this the console's Host page no longer reads market-data as `CONTRACT_MISMATCH`.

This deploy and its rollback are window-gated: if it is skipped tonight, the next chance is Wed 20:00 NY, and
Wednesday's Host page reads market-data down all session and the 07:00 digest pages.

## 8. Proxy check (execution and market-data stopped)

`qd-proxy-check` refuses to run (exit 2) while execution or market-data is attached. It runs last, so that `qd-up`
afterwards starts execution and market-data on their new releases. Not from 22:30 to 23:00 NY: market-data's
`tape-prune` runs then, and `down` would kill it.

```bash
sudo systemctl stop 'qd-execution-*.timer'
sudo docker compose -p qd-execution -f /srv/quantdesk/infra/compose/qd-execution.yaml down
sudo docker compose -p qd-market-data -f /srv/quantdesk/infra/compose/qd-market-data.yaml down
sudo qd-proxy-check
sudo qd-up
sudo systemctl start 'qd-execution-*.timer'
sudo qd-status | grep '^pushover'    # use step 6.4's reading: a `configured` first seen here is still case B until §10 item 2's restart
```

Case B only: `sudo systemctl disable --now qd-execution-arm-window-check.timer`. Case A: `sudo systemctl enable --now qd-execution-arm-window-check.timer` (it does nothing if already enabled).

Read: every proxy line `ok` (the paper and live trading hosts allowed for execution, and a denied probe). Any other
line: stop and go to the rollback. Step 3's egress reset loaded the new `squid.conf`; this is the only check of its new rules. `qd-up` exit 0.

Then read the timers back, because `systemctl start` with a pattern says nothing when it matches no unit:
`systemctl list-timers 'qd-execution-*' 'qd-options-clone-*' 'qd-market-data-*' --all`. Every execution, clone and
market-data job timer has a next run. `qd-execution-arm-window-check.timer`: in case A it has a next run too (Wed
09:20 New York) and `systemctl is-enabled qd-execution-arm-window-check.timer` says `enabled`; in case B it is not
listed or has no next run, and `is-enabled` says `disabled`. A missing execution timer
means no pager check, expiry sweep or end-of-day reconcile on Wednesday, and without the pager check no arming. Read market-data's `calendar` check once
more, as in step 7a: this `qd-up` started it again.

## 9. Disarmed checks (design §11 step 8)

- The console shows **PAPER** on every page, current (not late).
- Execution's `/health` is ok. No `ACCOUNT_*`, `BROKER_KEY_*` or `ENV_*` code anywhere: read the console's safety
  panel, and execution's log (`qd-status` shows only container state and health):
  `sudo docker compose -p qd-execution -f /srv/quantdesk/infra/compose/qd-execution.yaml logs --since 30m execution | grep -E 'ACCOUNT_|BROKER_KEY_|ENV_|JOURNAL_ACCOUNT'`
  prints nothing.
- `sudo qd-status` shows the paging lines: `telegram   configured`, and for an armed Wednesday
  `pushover   configured (priority 5 and 4)` (case A of step 3).
- **The account as execution reads it**, through the gateway's own adapter (one read of the broker's account, nothing
  sent):
  ```bash
  sudo qd-job execution account-fields job account-fields
  ```
  It prints one JSON line with six numbers: `equity`, `buying_power`, `options_buying_power`, `regt_buying_power`,
  `maintenance_margin`, `last_maintenance_margin` (`null` where the broker sent none). Exit 0: the paper key read
  an account. It does **not** prove the account is the policy's: that is execution's own check at its start
  (step 6.4, where a wrong account stops it with an `ACCOUNT_*` code). Exit 1: the
  broker could not be read; try again. Exit 3: it could not start; its `refused_to_start` line names the code.
  `maintenance_margin` or `last_maintenance_margin` `null` means every entry is refused `MARGIN_UNREADABLE`
  (execution's canary runbook, step 1). **The line holds your balance: copy it into no pull request, issue or
  chat.** It prints no account number, and it does **not** print `status`, `trading_blocked`, `account_blocked`,
  `last_equity`, the options levels, shorting or the multiplier. The 09:20 check and the arming read `status`, the
  two blocked fields and the account facts themselves; nothing prints `last_equity`.
- The timers, read back in step 8.
- **The radar and options editions and the clone's names** cannot be read tonight: the radar is built on the
  session's morning, and the clone's own check of both runs at 08:55 NY (`qd-options-clone-pipeline-check-pre-open`,
  skipped only on a full holiday). It reads the radar and the options edition back from the api, checks them
  against market-data and the option listings, and writes a report. After 08:55 NY on Wednesday:
  ```bash
  day=$(TZ=America/New_York date +%F)
  journalctl -u qd-options-clone-pipeline-check-pre-open --since today | tail -20
  sudo jq -r '"fails \(.fails) warns \(.warns)", (.checks[] | select(.id | test("^(data\\.reachable|options\\.(present|session)|focus\\.(present|tradeable)|radar\\.(present|date|fresh))$")) | "\(.id) ok=\(.ok) \(.detail)")' \
    "/srv/quantdesk/options-clone/var/pipeline-check/$day-pre-open.json"
  ```
  Read: the journal's last line is `pipeline check pre-open for <today>: <n> checks, 0 failed, <n> warnings`; and
  the `jq` lines show `options.session ok=true`, `focus.present ok=true` with a count of focus names above 0,
  `radar.date ok=true` and `radar.fresh ok=true`. A line `options.present` or `radar.present` appears only when that
  edition is **missing** from the api (they are written only as failures). **The job exits 0 even when a check
  failed** (a failed check pages, once a day; only a crash exits non-zero), so a green unit is not the answer: the
  report is. The report names symbols: it stays on the host. `focus.tradeable` lists the focus names that have a
  contract the clone may trade; the clone takes only names on its own desk list and tops up with its two index
  names.
- Resume the URGENT healthchecks.

Then `sudo qd-kill clear` (it takes no reason code; the api refuses any arming while a kill is in force,
`KILL_IN_FORCE`). **Nothing is armed tonight.** Whether Wednesday is armed is decided on Wednesday morning by the
gates below; until every gate has passed, the desk stays disarmed.

After 16:30 NY Wednesday you run Wednesday's rehearsal (§10 item 8 for an armed day; for a disarmed Wednesday
after the acceptance commit was already made, see §0.3 item 2 first). It is the first
run of the new `qd-rehearsal` (#142) on the host. While QD-EXP-0003's `superseded_from` is null (the acceptance
commit of §0.3 not made, so Wednesday was not armed) it first asks research to close QD-EXP-0003 and logs
`QD-EXP-0003 does not close on <day> (research's line above says why); nothing of it written`, which is expected
then, and scores the day under QD-EXP-0003 as before. The moved journals (steps 6 and 7) may make that score
insufficient. Any line with `ERROR` is not expected: keep the output and tell me.

## Arming on Wed 23 Dec: the gates

Wednesday is armed only if **every** gate below has passed, each read where the table says. One gate not met, or not
read: **do not arm**; Wednesday's session runs disarmed on the paper account, exactly as this page first planned, and
the first armed session is Mon 28 Dec, with the same gates read again that morning.

| # | Gate | Where it is read | Passes when |
|---|---|---|---|
| 1 | The broker stop test passed **on an account at options trading level 2** | the test run's `summary.json`, by §10 items 1 and 4, and the run's check line `options level >= 2: level N` | every criterion of both items holds and N is 2. A missing or unanswered result is a fail. The run of 22 Dec (14:19 New York, the account ending Y7I) met every criterion of the probe, but that account read level 3 and the account ending JU0 reads 2, so by your decision the gate is open until a repeat at level 2: set the account ending Y7I to level 2 and run it again on Wednesday from 09:45 New York, the script's earliest start. The script passes its own check at level 3 too, so read N by eye before typing `yes`. Run it with `--wait-min 1`: the terminal shows the probe seconds after the fill, but `summary.json` is written only when the run ends, a few minutes later, and the gate is read from the file. Arm only after it. Research scores the day `armed` only if the arming was issued at or before 10:00 New York (the first entry time); an arming after 10:00 is accepted by the api but scores `partial` that evening |
| 2 | The lab bot is paused; the account ending JU0 holds no position and no open order; the broker-side suspension is lifted | by you, in the Alpaca dashboard with that account selected, on Wednesday morning (§0.2 items 1 and 7) | all three are true **by 09:20 New York**, and no order has filled in the account on Wednesday's date (a fill that is not execution's, a closing sale of the bot's leftovers included, is `RECONCILE_MISMATCH` at 16:45 and blocks the next arming). No check of ours reads the suspension setting. A position or order that is not execution's shows as `RECONCILE_UNCLEAN` in gate 5, and the clone, at its own start at 09:25, turns its entries off for the session when the gateway's account view is not clean or holds a position no plan knows |
| 3 | The deploy finished: every step of this page exit 0, execution's `/health` ok, no refusal code | step 9 | step 9 read as written, the proxy check of step 8 all `ok`, the timers of step 8 each with a next run |
| 4 | `qd-execution-pager-check`, 09:05 New York, accepted on **both** channels | `journalctl -u qd-execution-pager-check --since today`, and `sudo jq -c . /srv/quantdesk/execution/pager-check.json` | the `pager_check` log line has `"passed": true`, `"pushover": "accepted"` and `"telegram": "accepted"`; the file's `ny_date` is today in New York. See below for its exits |
| 5 | `qd-execution-arm-window-check`, 09:20 New York, clean | `journalctl -u qd-execution-arm-window-check --since today` | the `arm_window_check` log line has `"ready": true` and `"codes": []`. See below |
| 6 | Your figures are chosen; the clone's own loss stops are released and deployed; the api's ceilings are at or above every figure | `paper-figures.json` (§0.3); options-clone #44 and #46 on the clone's `main` (they are, 7672b80) before step 7 ran, and `sudo qd-status` shows for `options-clone` the first 12 hex digits of what `sudo qd-main-digest options-clone` prints; the `ceilings` of `api.json` as edited in step 4 | all three. A ceiling below a figure refuses the arming at the api with the code of step 4's table, and nothing is armed |
| 7 | QD-DEC-0005 and QD-EXP-0004 accepted, the builds filled, research released and deployed a second time | research `main` on GitHub; `sudo qd-status` shows for `research` the first 12 hex digits of what `sudo qd-main-digest research` prints after that release | §10 item 6 done in its order |
| 8 | The paper-applicable items of `docs/runbooks/go-live-checklist.md` reviewed | that checklist, read by you line by line | each line is marked met, or not applicable on paper with your reason. Which lines apply on paper is your reading; the checklist is written for the live account. Its start-order step 5 (market-data's `/calendar` for today) is a reading by hand on the day of an arming |

**Gate 4, the pager check** (`jobs/execution.yaml`: `Mon..Fri 09:05`, New York time; `bin/qd-render-units`):
exit 0 means both channels accepted a quiet test. **Exit 3 means it ran and a channel did not accept, and that does
not fail the unit and does not page you** (by design, so that a 09:05 failure does not ring at night in Sydney; its
dead-man ping reports the failure): silence at 09:05 is not a pass, so read the line. Any other exit fails the unit
and pages. After fixing a channel, run it again by hand: `sudo systemctl start qd-execution-pager-check.service`.
Each run first removes the earlier verdict, so the file always holds the last run's.

**Gate 5, the arm-window check** (`Mon..Fri 09:20`; skipped only on a day market-data's calendar confirms has no
session): exit 0 means an arming would be accepted now by every refusal it applies; exit 3 means not ready, with each
code in the `codes` list; it pages (`ARM_WINDOW_NOT_READY`) and the unit fails. It applies the account's
policy, `ACCOUNT_NOT_TRADABLE`, the account facts, the journal's chain, an end-of-day reconcile block, the contract
hashes, the calendar, the loss latches and today's pager check, and, from the serving gateway's health, whether it
is running and its reconcile and calendar are clean. **It cannot show** the refusals that only the arming meets:
`ENV_MISMATCH`, `ACCOUNT_UNVERIFIED`, `LEASE_NOT_HELD`, `JOURNAL_FAILURE`, a serving execution that was started
without one of the two pager channels (`PAGER_UNVERIFIED` again, §10 item 2), and anything about your figures (the
api's ceilings, R6). In case B of step 3 its timer is disabled; then there is no clean 09:20 read and no arming.

### Why it cannot be armed on Tuesday evening

- The api writes the arming's start itself, as the moment of the request, and refuses an arming that does not end on
  the same New York day (`ARM_NOT_SAME_NY_DAY`) by 16:30 New York (`ARM_AFTER_1630_ET`) (quantdesk-api `control.py`,
  `arm`); core refuses the same record again (`ARM_INVALID`; quantdesk-core `safety.py`, `ArmingRecord.from_dict`,
  `ARM_LATEST_ET`). An arming made on Tuesday evening can only end on Tuesday. After 16:30 New York no
  arming is accepted at all that day.
- Execution refuses an arming (`PAGER_UNVERIFIED`) unless `pager-check.json` holds a passing check stamped with
  **today's** New York date, both channels accepted (quantdesk-execution `gateway.py`, `pager_check_passed` and
  `common_arm_codes`). Wednesday's is written at 09:05.
- So Wednesday's arming is made on Wednesday, after 09:05 and 09:20 New York. **Do not arm earlier on Wednesday
  either:** the api would record it, execution would refuse it and page `ARM_REFUSED`, and then check that same
  record again on every poll (`gateway.py`, `_read_arm`), so it would take effect by itself the moment the 09:05
  check passes, before you have read gate 5.

### Wednesday's timeline (New York time, from `jobs/*.yaml` and the clone's config)

**These are the times of a full session.** On the half day of Thu 24 Dec the entries end at 11:30, the clone flattens at
12:10 and checks it is flat at 12:20, execution closes anything left at 12:50, and the market closes at 13:00: arm to end
at 13:00, not 16:30.

| New York | What | Unit, or who |
|---|---|---|
| 06:30 | market-data's entitlement probe | `qd-market-data-entitlement-probe` |
| 06:45 | the clone's `radar-select` job | `qd-options-clone-radar-select` |
| 07:00 | the previous session's option deliveries; the api's health digest (one page) | `qd-execution-deliveries-read`, `qd-api-health-digest` |
| 08:55 | the clone's pre-open check of the radar and the options edition (step 9's read) | `qd-options-clone-pipeline-check-pre-open` |
| 09:00 | the clone's session job starts and waits for its own start at 09:25 | `qd-options-clone-session` |
| 09:05 | the pager check: **gate 4** | `qd-execution-pager-check` |
| before 09:20 | lift the broker-side suspension (gate 2), so that the 09:20 check reads the account as it will be at the arming | you, in the Alpaca dashboard |
| 09:20 | the arm-window check: **gate 5** | `qd-execution-arm-window-check` |
| after gates 4 and 5, before 10:00 | read gates 1, 2, 3, 6, 7 and 8 once more, then arm in the console, to end by 16:30 | you |
| 10:00 to 14:30 | the clone's entry window (`config/options_clone.yaml`: `first_entry`, `last_entry`); it flattens at 15:10, verifies flat at 15:20 | the clone |
| 11:55 and 14:55 | the expiry-day backstop | `qd-execution-expiry-sweep` |
| 16:30 | the latest end of any arming; the clone's review | `qd-options-clone-review` |
| 16:45 | the end-of-day reconcile; it also records the day's result for the week latch (§10 item 5) | `qd-execution-eod-reconcile` |
| 16:50 | the api's audit anchor | `qd-api-audit-anchor` |
| after 16:30, once the clone's session has ended | the rehearsal, by hand (§10 item 8). It refuses earlier | you: `sudo qd-rehearsal ...` |
| 17:00, 18:30, 22:30 | the tape archive, the clone's after-close check, the tape prune | `qd-market-data-tape-archive`, `qd-options-clone-pipeline-check-after-close`, `qd-market-data-tape-prune` |

Arm before 10:00 New York if the evening's report is to read the session as armed: research counts a session
`armed` only when the arming began at or before the clone's first entry time and lasts past its last entry time
with no disarm between, and `partial` when it covers only part of that window. A clone that started unarmed drops
its `not-armed` hold on the first poll that reads the gateway as armed; nothing has to be restarted. Its holds
`reconcile mismatch` and `a position no plan knows`, set at its 09:25 start, are not dropped that way (gate 2).

### The first armed session: execution's canary runbook

`quantdesk-execution` `docs/runbooks/first-contract-canary.md` is the owner-attended procedure for a first arming.
Read it before Wednesday. What it says, in short: you are at the console with the phone for the whole run; you arm
with the smallest budget that buys one contract, max positions 1; the one entry is the clone's own first signal (no
signal by 12:00 New York, or by 11:30 on a half day: disarm, the canary did not run); at the fill you set kill 1, and within 60 seconds of the
fill you see the protective stop resting at the broker, in the Alpaca app; then kill 3, and the position is flat
within 5 minutes or you close it by hand in the order the runbook gives; then the end-of-day reconcile run by hand
(exit 0), disarm, clear the kill, and the record. Its abort rule: at any step that does not read as written, kill 3.
Its step 1 is the `account-fields` read of step 9 above, and its step 0 repeats gates 4 and 5.

It was written for the live account and has not been rewritten for paper, and it puts the first normal session on
another day than the canary. Whether Wednesday is run as that canary or with your full figures is your decision;
one fact bears on it: the evening's report compares every arming with `paper-figures.json` (R6), so an arming
with other figures than the file's is an R6 fail that evening.

## 10. Before arming: each gate in detail (Wed 23 Dec if every gate passes, otherwise Mon 28 Dec)

1. **P4 Stage 1's second-stop probe must have run with `with_sell_to_close` and passed, or there is no arm.**
   Every execution build after execution release #37 sends `position_intent`, the paper builds included, so this gates any arm
   at all. Read it in the run's `summary.json`, never the terminal: `second_stop_probe.with_sell_to_close.outcome` is
   `refused`, `about_qty` is `true`, **and** the recorded `error` body says the sell exceeds the quantity held or
   available, or that the account may not sell uncovered options (either way Alpaca refused a second sell-to-close
   stop beyond the position). The top-level `second_stop_probe.outcome` is the plain probe's, not this gate. `about_qty` is only a word match: a
   refusal about `position_intent` itself, the options level or buying power can set it too, so the `error` text
   decides; if it names anything but the quantity held, it is not a pass. `accepted` fails. `skipped`, `error`,
   `unknown`, a refusal with `about_qty: false`, no result on file, or a run that did not get that far are not an
   answer, so they also mean no arm. Stage 1 runs on market-data's data-key paper account, not `paper-main`; if the
   two accounts' options levels differ, the answer may not carry over: check that they match before relying on it. Stage 1 needs an open session (its checklist aims for
   03:00 Sydney / 11:00 New York), never during a deploy, and it must have passed before any arm: for an armed Wednesday that is
   the repeat at level 2 on Wednesday morning (gate 1). The
   live path's fallback (execution release #37) has no paper support, so it is no way to arm on paper. If the probe
   fails or is missing, Wednesday runs disarmed and the first armed session is Mon 28 Dec at the earliest.
2. **Pushover must work, or there is no arm.** Arming refuses `PAGER_UNVERIFIED` for two separate reasons,
   and both must be clear:
   - the serving execution process must have been **started** with both pager channels (Pushover and Telegram). It
     reads them once, at start: if the two Pushover secrets get their values after step 6.4, render them
     (`sudo systemctl start qd-secrets.service`) and restart execution, disarmed and not during a New York session:
     `sudo docker compose -p qd-execution -f /srv/quantdesk/infra/compose/qd-execution.yaml --env-file /srv/quantdesk/releases/execution.env restart execution`
     (as `docs/runbooks/secret-rotation.md` step 4; `qd-deploy` with the same digest does nothing), then `sudo qd-status`;
   - today's pager check (`<execution data>/pager-check.json`, written by the 09:05 NY `qd-execution-pager-check` job)
     must show **both** channels `accepted` for that New York date. On the armed day, arm only after that job has run and
     passed; a Pushover failure that morning means no arm.
   Which case applies is read in step 3 (`sudo qd-status | grep '^pushover'`). **Case A, the Pushover secrets held
   values before execution was deployed in step 6.4:** the first bullet is already met by that start, and
   `qd-execution-arm-window-check.timer` stays enabled throughout. **Case B, no value yet:** keep that timer
   disabled (every `qd-install-units`, step 3 included, re-enables it: disable it again after the install). Once
   Pushover has values, do the first bullet, then re-enable it:
   `sudo systemctl enable --now qd-execution-arm-window-check.timer`.
3. **Wednesday's 09:20 NY `arm-window-check` is gate 5** (it runs only if its timer is enabled, item 2). It applies most of
   an arm's refusals and prints nothing: read its `arm_window_check` log line (`codes`; it also pages
   `ARM_WINDOW_NOT_READY` and exits 3). Every code there (for example `ACCOUNT_FACTS_MISMATCH`, `ACCOUNT_NOT_TRADABLE`,
   `PAGER_UNVERIFIED`, `LATCHED`, `RECONCILE_BLOCK`, `RECONCILE_UNCLEAN`, `CALENDAR_NOT_COVERED`) means no arming until it is fixed and the
   check, run again by hand (`sudo systemctl start qd-execution-arm-window-check.service`), reads `ready: true`. It
   cannot show the arm-only refusals (`ENV_MISMATCH`, `ACCOUNT_UNVERIFIED`, `LEASE_NOT_HELD`).
4. **The P4 result: one more check.** In the same `summary.json`, a top-level `position_intent_refused` means Alpaca
   refused the `position_intent` field itself. The script then sends its own later sells without the field, while the
   `with_sell_to_close` probe still sends it, so its refusal may be about the field, not the quantity; execution always
   sends it, so its sells would be refused the same way. That is a fail and no arm,
   whatever item 1's block says.
5. **The loss latches on an account whose balance was not reset** (from execution's code, `main` 06194b5:
   `risk/latches.py`, `gateway.py` `_latches` and `_read_flows`, `jobs.py` `_eod_reconcile`).
   - **What is counted.** The day's figure is the account's `equity` minus the broker's `last_equity` (the equity
     at the previous session's close), less today's deposits and withdrawals as read once at the arming. It is a
     change, not a level, so the size of the balance does not enter it, and not resetting it changes nothing here.
     It is the **whole account's** change, not only what QuantDesk traded.
   - **When it acts.** Only while armed. On every armed poll: at or below minus your per-day figure, the day latch
     trips (`DAY_LOSS`); the days already recorded for the same ISO week plus today, at or below minus your per-week
     figure, the week latch trips (`WEEK_LOSS`). Either disarms the session (reason `LATCH`) and stops entries;
     exits and protection carry on. The day latch ends with its New York date, the week latch with its ISO week.
   - **Wednesday, armed.** `days.json` does not exist yet: step 6.1 gave execution an empty data folder, so Monday
     and Tuesday are not in the week's sum and the week's figure on Wednesday is Wednesday's alone. **There is no
     earlier `days.json` entry to read before Wednesday's arming** (the 16:45 job writes Wednesday's only that
     afternoon), and nothing on the host prints `last_equity`. So the condition is gate 2: on an account that held no
     position at Tuesday's close and has had no fill since, the day's figure should start at 0. If the bot's
     positions were still open at Tuesday's close, or anything else moved the account's equity after it, that
     movement is in Wednesday's figure from the first armed poll: read today's change of the account's equity in
     the Alpaca dashboard before arming, and if it is a loss that reaches your per-day or per-week figure, do not arm.
   - **After Wednesday.** The 16:45 NY job records Wednesday's figure in
     `/srv/quantdesk/execution/latches/days.json`, armed or not, and sets no latch itself. That entry counts in the
     week's sum on Thu 24 Dec (the same ISO week) and not on Mon 28 Dec (a new one). Before any later arming read
     it: `sudo cat /srv/quantdesk/execution/latches/days.json`, and `sudo ls -la /srv/quantdesk/execution/latches/`
     shows no latch file (`day`, `week`, `correlated`, `unprotected`, `stop_slippage`; `days.json` and
     `stop_slips.json` are records, not latches, and the folder does not exist before the first 16:45 run). A latch
     file in force refuses the arming `LATCHED`, in the 09:20 check too.
   - Never edit a latch file or `days.json` by hand: stop and ask.
6. **The records and the builds, then a research release, before any arm (gate 7).** Research `main` (#34, b764e6f) has QD-DEC-0005 and
   QD-EXP-0004 as PROPOSED and `LATCH_BUILDS` and `EVIDENCE_BUILDS` empty. In this order: your acceptance commit
   (§0.3 item 2; done on 24 Dec in research #37, with `superseded_from: "2026-12-24"`); execution's digest from step 6.4 into
   `LATCH_BUILDS` and `EVIDENCE_BUILDS` (one research PR); a research release into `main`; then deploy it a second time:
   `d=$(sudo qd-main-digest research); echo "$d"; sudo qd-deploy research "$d"`. Research is not window-gated
   (`bin/qd-lib.sh`, `QD_APPS`: its gate is `no`), so this deploy is not refused after 03:45 NY on Wednesday; like
   every deploy it is refused while armed, so it comes **before** the arming. Without all of it the armed evening's report
   refuses (exit 2, no verdict).
7. The arming itself, Wed 23 Dec, or Mon 28 Dec if a gate failed: arm in the console only when every gate of
   "Arming on Wed 23 Dec: the gates" has passed that morning. The dialog shows the paper sentence, and it has no default dollar figure:
   type the figures of `paper-figures.json`. Read the result line ("Armed and audited" with an audit entry), then
   within about a minute the engine's card shows armed too; an `ARM_REFUSED` page means execution refused what the
   api recorded. **Corrected 24 Dec: do not disarm by reflex, and never arm a second time to fix it.** Execution checks a
   refused arming again on every poll, so it can arm by itself later, with no new page; and an arming execution never
   takes scores the next scored session `fail`. Run the 09:20 check by hand (item 3) and read its codes. Whether the
   refused arming stays standing or is disarmed is the owner's answer to Q3 in `christmas-eve-2026.md`; without an
   answer, disarm.
8. That day after 16:30 NY: `sudo qd-rehearsal <decisions file> <that New York date>` (or `--no-paper-file`), the same evening. It needs
   infra #142 on the host for the armed command (on `main` through #167, installed in step 3) and item 6 done. It runs
   QD-EXP-0003's closing report and then the armed command. Core prunes the delivery latches after about two days, so
   this cannot wait.

---

## Rollback (all of it, disarmed)

1. If the new execution can still trade: kill 3 (flatten) on it and wait until flat, then disarm. A paper position still
   open after this is closed only by you, in the Alpaca dashboard. Then `sudo qd-kill clear` and `sudo qd-kill 1` (kill
   will not lower a state directly).
2. Stop execution and the clone:
   ```bash
   sudo systemctl stop 'qd-execution-*.timer' 'qd-options-clone-*.timer'
   sudo docker compose -p qd-execution -f /srv/quantdesk/infra/compose/qd-execution.yaml down
   ```
3. Api and console together: `sudo cp -a ~/api.json.before /srv/quantdesk/api/config/api.json`, then
   `sudo qd-rollback api` and `sudo qd-rollback console`.

   **`qd-rollback` only for an app whose deploy in this window ended exit 0.** Otherwise its `.previous` file names the
   release before Monday's, and rolling back would undo Monday.
4. `sudo cp -a ~/accounts.json.before /srv/quantdesk/policy/accounts.json` and
   `sudo rm /srv/quantdesk/owner/execution/account.env`.
5. Secret Manager: re-enable the **newest** version of **each** live secret (the render reads `latest`, the most
   recently created version: re-enabling an older one leaves the file the marker; or add the old value again as a new version) (`qd-execution-alpaca-live-key-id` and `-secret-key`), and
   disable both paper secrets, then check the render as in 6.2. Without this the live files stay the marker, and the old image reads the marker as its key.
6. If step 3a was done, first the two lines at the top of its undo (the `disable --now` and the `rm`): the old install
   does not remove `qd-clone-turnup.timer`, and it would page URGENT for a bot that is off. Put the healthchecks.io
   schedule back too.
   Infra: `sudo git -C /srv/quantdesk/infra checkout $(cat ~/paper-infra-before.txt)`,
   `sudo /srv/quantdesk/infra/bin/qd-install-units`, `sudo systemctl start qd-secrets.service`. The install re-enables the
   execution and clone timers: stop them again (`sudo systemctl stop 'qd-execution-*.timer' 'qd-options-clone-*.timer'`)
   until step 8. The infra you go back to predates #160, so its install does not reset the way out (it also leaves the
   proxy on the new `squid.conf` until a restart): run `sudo qd-egress-reset` by hand (the step 3 install left it in
   `/usr/local/sbin`; the old install deletes no helper) and read `proxy -> api.telegram.org: tunnel opened (200)`, exit
   0. Not between :05 and :10 past the hour. If it is missing or fails twice, stop and tell me before step 7.
7. State: move `/srv/quantdesk/execution` aside as `execution.paper-main.<UTC time>` and move the dated `live-main` folder
   back. Do the same for `/srv/quantdesk/options-clone`.
8. (Same rule as step 3: only apps deployed exit 0 tonight.) `sudo qd-rollback execution`, `sudo qd-rollback options-clone` (the old infra has no `/data/owner` mount, so the new
   clone would stop with `ACCOUNT_FILE_MISSING`), `sudo qd-rollback research`, `sudo qd-rollback market-data` (the api you
   went back to in step 3 is on the old contract bundle, and would read the new market-data as `CONTRACT_MISMATCH`;
   like the api's and execution's, this rollback refuses from Wed 03:45 NY), then `sudo qd-up`, then
   `sudo systemctl start 'qd-execution-*.timer' 'qd-options-clone-*.timer'` and, in case B of step 3 only
   (`sudo qd-status | grep '^pushover'` reads `OFF`), `sudo systemctl disable --now qd-execution-arm-window-check.timer`. Without the start,
   Wednesday has no clone session, pager check, expiry sweep or end-of-day reconcile.
9. Research: if the acceptance commit was already made, revert QD-EXP-0003's `superseded_by` and `superseded_from` (one research commit). After a rollback nothing is armed on Wednesday.
10. Health, `qd-status`, the console. `qd-kill clear` only when the broker view and the journal agree.

## Where this differs from the design

- The account ref comes from `/srv/quantdesk/owner/execution/account.env` (infra #151), not from a compose value.
- Execution is stopped before the infra checkout, because the checkout and the install render the new secrets.
- The live pair is disabled in step 6, with execution down, not in the pre-flight.
- The proxy check runs last (step 8), with market-data stopped too, so that `qd-up` starts only new images.
- Market-data is deployed too (step 7a): core v0.4.0 changed the contract bundle, and the api reads an older bundle as
  `down (CONTRACT_MISMATCH)`. An earlier copy of this page left the step out.
- The install's own egress reset (infra #160, after the 21 Dec outage) is read in step 3, and done by hand in rollback
  step 6; the design predates it.
- The rollback re-enables the live key versions and rolls back the clone and research; the design's §12a missed these.
- The api and console deploy opens a short window in which the desk reads late, because api #36 accepts one ref only.
- The owner's decisions of 22 Dec New York (the amendment in `docs/decisions/D-032-paper-account.md`): the paper
  account is an existing one (the account ending JU0, formerly a lab account), not a new one, so it is allowed and
  must not be denied (step 6.3); its balance is not reset (the design's §11 step 2 is dropped); and Wed 23 Dec is
  armed if every gate passes, with a disarmed Wednesday and an armed Mon 28 Dec as the fallback.
- Step 4 sets the api's arming ceilings in the same edit as `env`; the design's order did not name them.
