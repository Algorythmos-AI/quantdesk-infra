# Deploy runbook: the paper account (D-032), Tue 22 Dec 2026

The owner runs every command here on the host. Agents never run any of it.
Design: `docs/design/paper-account.md` (§11 pre-flight, §12 order, §12a rollback). This page is the exact sequence as built,
and it overrides the design where the two differ (the differences are listed at the end).

**Window:** Mon 21 Dec 20:00 New York or later, disarmed, not during a session. The first armed paper session is
**Wed 23 Dec**; Tuesday's session runs disarmed on the paper account as the last check.

**Prerequisite:** Monday's deploy (`deploy-2026-12-20.md`) is done and its rehearsal ran.

---

## 0. Before the window (no host)

### 0.1 Merges (owner), in this order

Each PR is a draft held until Monday's releases are merged. Merge into `integration`, then its release PR into `main`.

| # | Repo | PRs | Notes |
|---|---|---|---|
| 1 | core | #15 (already merged Monday) | carries v0.4.0; tag `v0.4.0` on main is your call |
| 2 | api | #36 → release | `api.json` gains `env` (step 3) |
| 3 | console | #69 → release | |
| 4 | research | #27 (accept QD-EXP-0004 first, §0.3), #29, #30, #32, then #26 (QD-DEC-0005, accept) → release | stacked; merge in order |
| 5 | execution | #46, then #47 (after its mutation check is green) → release | |
| 6 | options-clone | #37 → release | |
| 7 | infra | #144, #146, #151 (it retargets to integration once #146 merges), #141, #142 (only once research #30 is on main), #150 (only once api #36 is in integration) → release | |

Read each release's `:main` digest with `sudo qd-main-digest <app>` on the host in the window, as on Monday.

### 0.2 Alpaca (owner, in the dashboard)

1. Open the **new** paper account under your login. It is not a lab account, and not market-data's data key account.
   Its number starts `PA`.
2. Set its balance to the planned live funding. **A reset can change the account number:** read it again afterwards.
3. Account configuration equal to live, field by field: options level **2** on both accounts, `no_shorting` true,
   `max_margin_multiplier` "1", `pdt_check`, `dtbp_check`. Write the two side by side in your private notes.
4. Create its key pair. In Secret Manager: `qd-execution-alpaca-paper-key-id` and `qd-execution-alpaca-paper-secret-key`.
   **Disable every version of the live pair** (`qd-execution-alpaca-live-key-id` / `-secret-key`): exactly one pair may be
   enabled, or execution refuses `BROKER_KEY_AMBIGUOUS`.
5. Confirm that the "Alpaca Paper Trading" connector used in your Claude sessions does not hold this new account's key.

### 0.3 Records (owner)

1. Write `/srv/quantdesk/policy/paper-figures.json` (root, 0600; the arming figures under `arm`, `paper_balance_usd`, and
   `nonce` from `openssl rand -hex 32`). Put its `sha256sum` into QD-EXP-0004's `paper_figures_sha256`.
2. Accept QD-DEC-0005 and QD-EXP-0004 (research #26, #27). In QD-EXP-0003 set `superseded_by: QD-EXP-0004`,
   `superseded_from: "2026-12-23"`.
3. Leave `LATCH_BUILDS` and `EVIDENCE_BUILDS` empty until step 6 gives execution's digest; then add it to both (one
   research commit). Until then every latch disarm scores as a fault and R4/R5 read UNKNOWN.
4. Leave `live_from` null. You set it only at the swap to live.

### 0.4 Names are fixed

The paper account's ref is **`paper-main`** everywhere: `accounts.json`, `api.json`, `/srv/quantdesk/owner/execution/account.env`,
`/srv/quantdesk/owner/options-clone/account.yaml`. Never name the paper account `live-main`. Every mismatch refuses, but
only the name keeps paper evidence out of a live gate if the dates were ever wrong.

---

## 1. Preflight (host)

```bash
sudo qd-status | tee ~/paper-before-status.txt          # armed: no
docker compose version                                    # 2.24 or later (#151's env_file needs it)
sudo git -C /srv/quantdesk/infra rev-parse HEAD | tee ~/paper-infra-before.txt
sudo cp -a /srv/quantdesk/policy/accounts.json ~/accounts.json.before
sudo cp -a /srv/quantdesk/api/config/api.json ~/api.json.before   # path: read it in compose/qd-api.yaml first
```

Check in the console and in the Alpaca dashboard: no open position and no working order on the live account. If either is
not empty, stop.

**Kill entries for the whole window:** `sudo qd-kill 1`. It writes `/srv/quantdesk/control/ROOT`, outside every folder moved below.

## 2. Infra

Not at :05-:10 past the hour, not from 19:30 NY (backup). Pause the URGENT healthchecks with "manual resume".

```bash
sudo git -C /srv/quantdesk/infra fetch
sudo git -C /srv/quantdesk/infra checkout origin/main
sudo /srv/quantdesk/infra/bin/qd-install-units
```

**Do not render the secrets yet** (`docs/secrets.md`): the new manifest makes the disabled live pair into marker files,
which the running (old) execution would read as its key. They are rendered in step 6, with execution stopped.

## 3. Api, then console

Edit `api.json` and deploy the api **at once** (the old api refuses `env`, the new one refuses its absence):

```bash
sudoedit /srv/quantdesk/api/config/api.json   # set "env": "paper" and "account_refs": ["paper-main"]
d=$(sudo qd-main-digest api); echo "$d"; sudo qd-deploy api "$d"
```

If `qd-deploy` says it rolled back: `sudo cp -a ~/api.json.before /srv/quantdesk/api/config/api.json && sudo qd-up`, and stop.

```bash
d=$(sudo qd-main-digest console); echo "$d"; sudo qd-deploy console "$d"
```

Expected until step 6: the console shows "Environment unknown", and the api refuses the old execution's `live-main`
snapshots and order events (422 `UNKNOWN_ACCOUNT_REF`), so the desk reads late. Disarmed, this is safe. Keep the gap short.

## 4. Research

```bash
d=$(sudo qd-main-digest research); echo "$d"; sudo qd-deploy research "$d"
```

## 5. Proxy check (execution stopped)

```bash
sudo systemctl stop 'qd-execution-*.timer'
sudo docker compose -p qd-execution -f /srv/quantdesk/infra/compose/qd-execution.yaml down
sudo qd-proxy-check
```

Read: execution is allowed `paper-api.alpaca.markets` and the live trading host, and denied everything else.

## 6. Execution: the paper journal, the secrets, the deploy

1. Move live-main's execution state aside (nothing is deleted; it stays in backups):
   ```bash
   sudo mv /srv/quantdesk/execution /srv/quantdesk/execution.live-main.$(date -u +%Y%m%dT%H%MZ)
   sudo install -d -o 10020 -g 10020 -m 0750 /srv/quantdesk/execution
   ```
2. Write the policy and the account ref:
   ```bash
   sudoedit /srv/quantdesk/policy/accounts.json
   #   {"env": "paper", "allow": {"paper-main": "<PA number>"}, "deny": ["<every lab account>", "<the live account>"]}
   sudo install -d -m 0755 /srv/quantdesk/owner/execution
   echo 'QD_ACCOUNT_REF=paper-main' | sudo tee /srv/quantdesk/owner/execution/account.env >/dev/null
   ```
3. Render the secrets (now the paper pair renders, the live pair becomes the marker):
   ```bash
   sudo systemctl start qd-secrets.service
   ```
4. Initialise the paper journal with the digest you are about to deploy, then deploy:
   ```bash
   d=$(sudo qd-main-digest execution); echo "$d"
   sudo env QD_IMAGE_EXECUTION=ghcr.io/algorythmos-ai/quantdesk-execution@$d \
     docker compose -p qd-execution -f /srv/quantdesk/infra/compose/qd-execution.yaml \
     run --rm --no-deps --name qd-execution-init job init
   sudo qd-deploy execution "$d"
   sudo systemctl start 'qd-execution-*.timer'
   echo "$d"    # write it down: it goes into LATCH_BUILDS and EVIDENCE_BUILDS (0.3.3)
   ```
   Read: `qd-deploy` exit 0; `/health` ok. Any `ACCOUNT_*`, `BROKER_KEY_*`, `ENV_*` or `JOURNAL_ACCOUNT_MISMATCH` code: stop,
   and go to the rollback.

## 7. Options-clone

```bash
sudo install -d -m 0755 /srv/quantdesk/owner/options-clone
echo 'account_ref: paper-main' | sudo tee /srv/quantdesk/owner/options-clone/account.yaml >/dev/null
sudo chown 10031 /srv/quantdesk/owner/options-clone/account.yaml
sudo mv /srv/quantdesk/options-clone /srv/quantdesk/options-clone.live-main.$(date -u +%Y%m%dT%H%MZ)
sudo install -d -o 10031 -g 10031 -m 0750 /srv/quantdesk/options-clone
d=$(sudo qd-main-digest options-clone); echo "$d"; sudo qd-deploy options-clone "$d"
sudo qd-job options-clone init-journal job init-journal
```

The clone's old state is moved aside because its saved plans carry the `live-main` ref, and its week P&L and drawdown latch
read every saved plan.

## 8. Disarmed checks (design §11 step 8)

- The console shows **PAPER** on every page, current (not late).
- Execution's `/health` ok; no `ACCOUNT_*`, `BROKER_KEY_*` or `ENV_*` code anywhere (console safety panel, `qd-status`).
- `sudo qd-status` shows the paging lines as on Monday.
- Resume the URGENT healthchecks.

Then `sudo qd-kill clear` with its reason code. Do **not** arm. Tuesday's session runs disarmed on the paper account.

## 9. Wednesday 23 Dec

- Arm in the console (the dialog shows the paper sentence; no default dollar figure). Only if Tuesday's disarmed day was
  clean and the go-live checklist passes.
- After 16:30 NY: `sudo qd-rehearsal --close-only` first (QD-EXP-0003's closing report), then the armed command, the same
  evening (core prunes the delivery latches after about two days).

---

## Rollback (all of it, disarmed)

1. If the new execution can still trade, flatten on it first (kill 3), then `sudo qd-kill 1`; disarm if armed. A paper
   position still open after this is closed only by you in the Alpaca dashboard.
2. Stop execution, its timers, and the clone's timers.
3. Restore the files: `~/accounts.json.before`, `~/api.json.before`. Remove `/srv/quantdesk/owner/execution/account.env`.
4. Secrets: re-enable one live key version in Secret Manager **and** disable the paper pair (otherwise the live files stay
   the marker and the old image reads the marker as its key).
5. Infra: `sudo git -C /srv/quantdesk/infra checkout $(cat ~/paper-infra-before.txt)`, `sudo /srv/quantdesk/infra/bin/qd-install-units`,
   `sudo systemctl start qd-secrets.service`.
6. Execution state: move `/srv/quantdesk/execution` aside as `execution.paper-main.<UTC time>` and move the dated
   `live-main` folder back. Same for `/srv/quantdesk/options-clone`.
7. `sudo qd-rollback execution`, `sudo qd-rollback api`, `sudo qd-rollback console`, `sudo qd-rollback options-clone`
   (the old infra has no `/data/owner` mount, so the new clone would stop with `ACCOUNT_FILE_MISSING`), `sudo qd-up`.
8. Health, `qd-status`, the console. `qd-kill clear` only when the broker view and the journal agree.

## Where this differs from the design

- The account ref comes from `/srv/quantdesk/owner/execution/account.env` (infra #151), not a compose value.
- The secrets are rendered in step 6 with execution stopped, not in step 1 (#146 `docs/secrets.md`).
- The rollback re-enables the live key version and rolls back the clone (§12a missed both).
- The api/console deploy opens a short window in which the desk reads late (api #36 accepts one ref only).
