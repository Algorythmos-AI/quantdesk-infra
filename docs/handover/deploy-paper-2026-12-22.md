# Deploy runbook: the paper account (D-032), Tue 22 Dec evening / Wed 23 Dec 2026

The owner runs every command here on the host. Agents never run any of it.
Design: `docs/design/paper-account.md` (§11 pre-flight, §12 order, §12a rollback). This page is the exact sequence as built,
and it overrides the design where the two differ (the differences are listed at the end).

**Moved by one day (22 Dec).** The window first written here, Monday evening to Tue 03:45 New York, passed with the
releases unmerged. The owner's decision, 22 Dec: **Wed 23 Dec is a disarmed first day.**

**Window:** Tue 22 Dec 20:00 New York or later, disarmed, and **finished, rollback included, before Wed 03:45 NY** (from then the api,
execution and market-data deploys, `qd-install-units` and their rollbacks refuse; `--override-window` exists but is not for this). Wednesday's
session runs disarmed on the paper account as the last check. **The first armed paper session is the owner's call after
that day, never Wed 23 Dec.** Thu 24 Dec is listed as an early close and Fri 25 Dec as closed (read the calendar on the
host, which is what arming goes by); the next full session is Mon 28 Dec.

**Prerequisite:** Monday's deploy (`deploy-2026-12-20.md`) is done, and **the rehearsals for Mon 21 Dec and Tue 22 Dec
have run** (step 1): the paper deploy moves the clone's journal aside, and a rehearsal run after that scores those days
insufficient.

**Infra first.** Execution's release refuses to start without `QD_ACCOUNT_REF` (`ACCOUNT_REF_NOT_ALLOWED`), which only
the infra release (#166: #144, #146, #151, #153, #165) supplies. Never deploy execution or the options clone before
step 3 has put that release on the host. `docs/runbooks/d032-install-order.md` gives the order inside step 3 and why.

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
| 1 | You accept QD-DEC-0005 and QD-EXP-0004 on research `integration` (§0.3) | your figures file and `r1_protect_ceiling_s`. **Not done on 22 Dec:** both are still PROPOSED on research `main`. Not needed for the install or for Wednesday; needed before the first armed session (§10 item 6) |
| 2 | Release PRs into `main`: api → console → research → execution → options-clone | **done 22 Dec:** api #38, console #75 and #77, execution #54, options-clone #39, market-data #59 and research #34 are on `main`. Research #34 carries the `armed` command with the two records still PROPOSED, so a second research release follows row 1 |
| 3 | Infra into `integration`: #144, #146, #151, #153, #165 | **done 22 Dec**, each on green CI with two independent reviews. #142 was merged after research #34 and is on `main` through release #167, so step 3 installs the new `qd-rehearsal`. While QD-EXP-0004 is PROPOSED an armed evening ends "ERROR: exit 2, no verdict"; a disarmed evening is scored as before (step 9) |
| 4 | Infra release PRs into `main` (#166, then #167) | **done 22 Dec.** #166's body names two decisions that are still yours (AGENTS rule 1's "paper profile" wording, and whether your §0.2 steps are done) |
| 5 | This runbook (#152) into `integration` | **done 22 Dec**, on `main` through #167 |

On the host you read each release's digest with `sudo qd-main-digest <app>`, as on Monday.

### 0.2 Alpaca (owner, in the dashboard)

1. Open the **new** paper account under your login. It is not a lab account, and not market-data's data-key account.
   Its number starts `PA`.
2. Set its balance to the planned live funding. **A reset can change the account number:** read it again afterwards.
   Do it **before Tuesday's close (21:00 UTC, 22 Dec)**, so that close sets the broker's `last_equity` to the new balance and
   Wednesday records about 0. Execution's loss latches count each day as equity minus `last_equity` (less deposits and
   withdrawals); a change after Tuesday's close is recorded as Wednesday's result and trips `WEEK_LOSS` at the
   first armed poll (see §10 item 5). If the balance was already set before Monday's close, there is nothing to do.
3. Make its configuration equal to live, field by field: options **trading** level **2** (the account setting
   `max_options_trading_level` 2, then read `options_trading_level`: it must be exactly 2), `no_shorting` true,
   `max_margin_multiplier` "1", `pdt_check`, `dtbp_check`. Write the two side by side in your private notes.
   `options_approved_level` may read 3 (an existing paper account read approved 3, trading 3, 2x margin, shorting on), and
   no setting lowers the approval. Execution #46, #47 alone still refuse `ACCOUNT_FACTS_MISMATCH` unless **both** levels
   are exactly 2; execution #53 (owner's decision, 21 Dec) accepts approved 2 or more with trading exactly 2, so it must
   be in the execution release (row 2) before the first arm. Read both levels again after a balance reset.
4. Create its key pair and put it in Secret Manager as `qd-execution-alpaca-paper-key-id` and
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
6. Confirm that no third-party connector or tool you have linked to Alpaca holds this new account's key. That includes
   the "Alpaca Paper Trading" connector in your assistant app, which has order tools: one fill from outside execution
   is a reconcile mismatch at 16:45 NY. On 22 Dec that connector's account showed stock orders from another program
   (client ids starting `wt-S-`), options trading level 3, shorting on and 2x margin: if that is this account, item 3
   is not done and this item fails.

### 0.3 Records (owner)

1. Write `/srv/quantdesk/policy/paper-figures.json` (root-owned, 0600): the arming figures under `arm`,
   `paper_balance_usd`, and `nonce` from `openssl rand -hex 32`. Put its `sha256sum` into QD-EXP-0004's
   `paper_figures_sha256`.
2. Accept QD-DEC-0005 and QD-EXP-0004: your own commit on research `integration` setting each `status:` to
   `ACCEPTED` (#26 and #27 merged them as PROPOSED) and QD-EXP-0004's `r1_protect_ceiling_s` (research's check
   refuses QD-EXP-0004 as accepted while it is null), before the second research release (§10 item 6). In the same commit set
   QD-EXP-0003's `superseded_by: QD-EXP-0004` and `superseded_from:` the New York date of the **first armed paper
   session** (the superseding record's first session; it was written here as `"2026-12-23"` while Wednesday was to be
   armed, and that date is now wrong). It must be set before that session.
3. Leave `live_from` null. You set it only at the swap to live.
4. `LATCH_BUILDS` and `EVIDENCE_BUILDS` are code constants in research (`armed.py`). Fill them after step 6 (§10); until
   then every latch disarm scores as a fault, and R4/R5 read UNKNOWN.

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
sudo systemctl disable qd-execution-arm-window-check.timer   # while Pushover has no value (§10 item 2)
```

The install's Docker restart renders the secrets: the paper pair (enabled in 0.2.4) renders, and the live files stay as
they were until you disable the live pair in step 6.2.

Read: the install ends `exit 0`, and its output has `qd-egress-reset: egress-proxy restarted, healthy`,
`cloudflared restarted, healthy` and `proxy -> api.telegram.org: tunnel opened (200)`. The console drops for under a
minute while cloudflared restarts. Why: Docker runs with live-restore, so the daemon restart leaves the containers
running, and on 21 Dec the proxy then answered 503 to every new connection for two hours (pages lost, execution blind
to the broker) until it was restarted (infra #160). If the install exits 1 naming "the way out", run
`sudo qd-egress-reset` once; if that still does not print `tunnel opened (200)`, stop and go to the rollback.

## 4. Api, then console

Edit `api.json` and deploy the api **at once**: the old api refuses `env`, the new one refuses its absence.

```bash
sudoedit /srv/quantdesk/api/config/api.json   # set "env": "paper" and "account_refs": ["paper-main"]
d=$(sudo qd-main-digest api); echo "$d"; sudo qd-deploy api "$d"
```

**Exit 2 is a refusal and nothing changed** (`qd-deploy`'s own header: 0 deployed, 1 failed, 2 refused or misused): the
lock, an api job running (`jwks-refresh` runs at :07 past each hour), or a digest that is not `:main`'s. Read the line
it printed and run the same command again, not between :05 and :10. If you cannot retry within a few minutes, put the
file back (`sudo cp -a ~/api.json.before /srv/quantdesk/api/config/api.json`) before the next :07: on the old image the
hourly `jwks-refresh` refuses the new file and pages, and so would the api at its next restart. Edit it again before
you retry. That is not a failed deploy.

If `qd-deploy` exits 1 and its line says the pull failed and nothing changed, nothing changed: treat it as exit 2.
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
   #   {"env": "paper", "allow": {"paper-main": "<PA number>"},
   #    "deny": ["<the live account>", "<every lab account>", "<market-data's data-key account>"]}
   sudo install -d -m 0755 /srv/quantdesk/owner/execution
   echo 'QD_ACCOUNT_REF=paper-main' | sudo tee /srv/quantdesk/owner/execution/account.env >/dev/null
   ```
4. Initialise the paper journal with the digest you are about to deploy, then deploy:
   ```bash
   d=$(sudo qd-main-digest execution); echo "$d"
   sudo env QD_IMAGE_EXECUTION=ghcr.io/algorythmos-ai/quantdesk-execution@$d \
     docker compose -p qd-execution -f /srv/quantdesk/infra/compose/qd-execution.yaml \
     run --rm --no-deps --name qd-execution-init job init
   sudo qd-deploy execution "$d"
   sudo systemctl start 'qd-execution-*.timer'
   sudo systemctl disable --now qd-execution-arm-window-check.timer   # while Pushover has no value (§10 item 2)
   echo "$d"    # write it down: it goes into LATCH_BUILDS and EVIDENCE_BUILDS (§10)
   ```
   Read: `qd-deploy` exit 0, and `/health` ok. If it fails, its automatic rollback starts the old image on the paper
   policy, which refuses (`ACCOUNT_POLICY_INVALID`): "deploy and rollback both failed", an URGENT page, execution stopped.
   That is expected and safe (kill 1, the marker key): go to the rollback. Any `ACCOUNT_*`, `BROKER_KEY_*`, `ENV_*` or `JOURNAL_ACCOUNT_MISMATCH`
   code: stop and go to the rollback.

## 7. Options-clone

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
first line printed (`ts`) is now, and `calendar` is `ok`. If `calendar` is not ok, market-data started before the relay answered; restart it once:
`sudo docker compose -p qd-market-data -f /srv/quantdesk/infra/compose/qd-market-data.yaml --env-file /srv/quantdesk/releases/market-data.env restart market-data`.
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
sudo systemctl disable --now qd-execution-arm-window-check.timer   # while Pushover has no value (§10 item 2)
```

Read: every proxy line `ok` (the paper and live trading hosts allowed for execution, and a denied probe). Any other
line: stop and go to the rollback. Step 3's egress reset loaded the new `squid.conf`; this is the only check of its new rules. `qd-up` exit 0.

Then read the timers back, because `systemctl start` with a pattern says nothing when it matches no unit:
`systemctl list-timers 'qd-execution-*' 'qd-options-clone-*' 'qd-market-data-*' --all`. Every execution, clone and
market-data job timer has a next run, and `qd-execution-arm-window-check.timer` is not listed or has no next run
(`systemctl is-enabled qd-execution-arm-window-check.timer` says `disabled`). A missing execution timer
means no pager check, expiry sweep or end-of-day reconcile on Wednesday. Read market-data's `calendar` check once
more, as in step 7a: this `qd-up` started it again.

## 9. Disarmed checks (design §11 step 8)

- The console shows **PAPER** on every page, current (not late).
- Execution's `/health` is ok. No `ACCOUNT_*`, `BROKER_KEY_*` or `ENV_*` code anywhere: read the console's safety
  panel, and execution's log (`qd-status` shows only container state and health):
  `sudo docker compose -p qd-execution -f /srv/quantdesk/infra/compose/qd-execution.yaml logs --since 30m execution | grep -E 'ACCOUNT_|BROKER_KEY_|ENV_|JOURNAL_ACCOUNT'`
  prints nothing.
- `sudo qd-status` shows the paging lines as on Monday.
- Resume the URGENT healthchecks.

Then `sudo qd-kill clear` (it takes no reason code). **Do not arm.** Wednesday's session runs disarmed on the paper
account (the owner's decision, 22 Dec), and after 16:30 NY Wednesday you run Wednesday's rehearsal with the same
command as Monday's. It is the first run of the new `qd-rehearsal` (#142) on the host: it first asks research to close
QD-EXP-0003 and logs `QD-EXP-0003 does not close on <day> (research's line above says why); nothing of it written`,
which is expected while `superseded_from` is null, and then scores the day under QD-EXP-0003 as before. The moved
journals (steps 6 and 7) may make that score insufficient. Any line with `ERROR` is not expected: keep the
output and tell me.

## 10. Before the first armed session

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
   03:00 Sydney / 11:00 New York), never during a deploy, so Wednesday's disarmed session is the next chance, and it must have passed before any arm. The
   live path's fallback (execution release #37) has no paper support, so it is no way to arm on paper. If the probe
   fails or is missing, the slip date is Mon 28 Dec.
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
   While the Pushover secrets have no version, keep `qd-execution-arm-window-check.timer` disabled (every
   `qd-install-units`, step 3 included, re-enables it: disable it again after the install). Once Pushover has values,
   re-enable it: `sudo systemctl enable --now qd-execution-arm-window-check.timer`.
3. **Read Wednesday's 09:20 NY `arm-window-check` as a dry run** (only if its timer is enabled, item 2). It applies most of
   an arm's refusals and prints nothing: read its `arm_window_check` log line (`codes`; it also pages
   `ARM_WINDOW_NOT_READY` and exits 3). Every code there (for example `ACCOUNT_FACTS_MISMATCH`, `PAGER_UNVERIFIED`,
   `LATCHED`, `RECONCILE_BLOCK`, `CALENDAR_NOT_COVERED`) must be fixed before the armed day; `ready: true` is the pass. It
   cannot show the arm-only refusals (`ENV_MISMATCH`, `ACCOUNT_UNVERIFIED`, `LEASE_NOT_HELD`).
4. **The P4 result: one more check.** In the same `summary.json`, a top-level `position_intent_refused` means Alpaca
   refused the `position_intent` field itself. The script then sends its own later sells without the field, while the
   `with_sell_to_close` probe still sends it, so its refusal may be about the field, not the quantity; execution always
   sends it, so its sells would be refused the same way. That is a fail and no arm,
   whatever item 1's block says.
5. **The paper balance and the loss latches.** After Wednesday's 16:45 NY end-of-day job, read
   `<execution data>/latches/days.json`: Wednesday's entry must be about 0, and no latch file may exist. That job sets no
   latch; a loss is only acted on once armed, so a large negative Wednesday would let the next day arm and then trip
   `WEEK_LOSS` at the first armed poll, disarming for the rest of the week. If Wednesday's entry reads as a loss,
   there is no arm. Never edit a latch file or `days.json` by hand: stop and ask.
6. **The records and the builds, then a research release, before any arm.** Research `main` (#34) has QD-DEC-0005 and
   QD-EXP-0004 as PROPOSED and `LATCH_BUILDS` and `EVIDENCE_BUILDS` empty. In this order: your acceptance commit
   (§0.3 item 2, with `superseded_from` the first armed session's date); execution's digest from step 6.4 into
   `LATCH_BUILDS` and `EVIDENCE_BUILDS` (one research PR); a research release into `main`; then deploy it:
   `d=$(sudo qd-main-digest research); sudo qd-deploy research "$d"`. Without all of it the armed evening's report
   refuses (exit 2, no verdict).
7. The first armed day (the owner's call, not Wed 23 Dec): arm in the console only if items 1 to 5 passed, Wednesday's
   disarmed day was clean and the go-live checklist passes. The dialog shows the paper sentence, and it has no default dollar figure.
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
6. Infra: `sudo git -C /srv/quantdesk/infra checkout $(cat ~/paper-infra-before.txt)`,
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
   `sudo systemctl start 'qd-execution-*.timer' 'qd-options-clone-*.timer'` and
   `sudo systemctl disable --now qd-execution-arm-window-check.timer` (while Pushover has no value). Without the start,
   Wednesday has no clone session, pager check, expiry sweep or end-of-day reconcile.
9. Research: revert QD-EXP-0003's `superseded_by` and `superseded_from` (one research commit).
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
