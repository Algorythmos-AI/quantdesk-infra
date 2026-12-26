# Owner checklist: phase P1 (platform)

Every step is the owner's. Placeholders are `<LIKE_THIS>`; **never put a real value in this file, a ticket, a
pull request or a chat.** Values are typed at hidden prompts. The order matters: each step's check passes before
the next starts.

P1's acceptance (plan, section 8): **the console behind Access; the restore test passes; the dead-man page fires;
the proxy blocks the trading host from market-data.**

## 1. GCP project, identity, network, VM

Follow [../../gcp/project-bootstrap.md](../../gcp/project-bootstrap.md) sections 0–7 (project, budget alert,
owner-only IAM, no default service account, the `qd-host-secrets` account, the IAP-only firewall, the shielded
VM from `gcp/vm/cloud-init.yaml`, the snapshot schedule). Leave the live-key secrets out until P5.

**Section 4 (the secrets loop) waits for step 2**: its values (topic, ping key, tokens, signing keys) do not exist
yet. Do sections 0–3 and 5–7 now, then step 2 below, then section 4 with every value in hand. `qd-render-secrets`
(step 4) renders nothing until every `required` name of `secrets/manifest` has a version, the engines' and
execution's signing keys included; only the broker key pairs (`qd-execution-alpaca-live-*` and, in the paper period, `qd-execution-alpaca-paper-*`) may
have no version: they are `absent-ok`, but each name must exist with the VM's binding (section 4), or the render refuses.

Check: `cloud-init status` is `done` and Docker is disabled:
```bash
gcloud compute ssh <VM_NAME> --zone=<ZONE> --tunnel-through-iap -- \
  'cloud-init status; systemctl is-enabled docker; ls -ld /srv/quantdesk/*'
```

## 2. The accounts that live outside GCP (all new; nothing of production's)

1. **Telegram:** create the paging bot, press Start in its chat, get your chat id and send a test page:
   [telegram-paging.md](telegram-paging.md) steps 1-3 → `qd-telegram-bot-token`, `qd-telegram-chat-id`. (ntfy is
   no longer used; `qd-ntfy-topic` is not needed.)
2. **healthchecks.io:** a new project "quantdesk"; Settings → API Access → a ping key → `qd-hc-ping-key`;
   Integrations → Telegram (healthchecks.io's own integration) and email; create the checks of
   [../../monitoring/healthchecks.md](../../monitoring/healthchecks.md), each paused until the app that pings it is deployed.
3. **Cloudflare R2:** buckets, locks and tokens as in [backup-restore.md](backup-restore.md) "R2 setup" →
   `qd-host-r2-*`, `qd-host-restic-*`.
4. **GHCR:** a personal access token **(classic)** with the single scope `read:packages` (ghcr.io does not accept
   fine-grained tokens for pulls; the scope cannot be narrowed to the `quantdesk-*` packages, so give it an expiry
   and diary it) → `qd-host-ghcr-read-token`; the account name it belongs to goes in `/etc/quantdesk/ghcr-user`
   (step 4). While the packages are public the pull works without it, but `qd-render-secrets` still needs the
   name to exist.
5. **Cloudflare Tunnel and Access** (Zero Trust dashboard):
   - Networks → Tunnels → Create a tunnel (cloudflared, remotely managed) named `quantdesk-console`. Copy the
     token it shows → `qd-cloudflared-tunnel-token`. Do not run the install command it suggests: the tunnel runs
     as the `cloudflared` container.
   - Public hostname: `<CONSOLE_HOSTNAME>` → service `http://console:3000`.
   - Integrations → Identity providers → add **One-time PIN** (a new Zero Trust organisation has only the "Cloudflare"
     login, which signs in with the Cloudflare account's address and is refused by an owner-only policy).
   - Access → Applications → Self-hosted, `<CONSOLE_HOSTNAME>`, policy: allow `<OWNER_EMAIL>` only, with a
     hardware-key or one-time-PIN method; session duration short (e.g. 8 h). Copy the application's AUD tag for the
     api's configuration (not a secret).
   - Optionally a second Access application for the api's ingest path, with a service token for the cloud
     routines' second target → `qd-api-ingest-keys` as the api's README describes. The full steps (hostname, path
     rule, Access, key, restart, test, rollback): [routine-ingest.md](routine-ingest.md).
   - Notifications → tunnel health alert to the owner's email.

6. **The api's step-up secret** (`qd-api-totp-secret`): generate a base32 TOTP seed on a trusted machine, e.g.
   `python3 -c 'import base64,secrets; print(base64.b32encode(secrets.token_bytes(20)).decode())'`, add it to the
   authenticator app on the phone (manual entry, TOTP, SHA-1, 6 digits, 30 s), and type the same seed into
   `add_secret qd-api-totp-secret`. Do not keep it anywhere else.
7. **R2 for market-data's tape:** a bucket (the name in compose, `QD_MD_TAPE_BUCKET`, default `qd-md-tape`;
   change it in `compose/qd-market-data.yaml` by pull request if you name it otherwise) and one token for that
   bucket only → `qd-market-data-r2-key-id` / `qd-market-data-r2-secret-key`; the account id → `qd-r2-account-id`.
   (Research reads no secret today, so it gets no token.)

8. **Signing keys** (one per signer, each `openssl rand -hex 32`, typed, never stored elsewhere), and the key id
   each signer sends (from its code or config):

   | Signer | Secret | Key id | Verified by |
   |---|---|---|---|
   | execution | `qd-execution-publish-key` | `gateway-1` (`QD_API_KEY_ID` default) | api (`qd-api-ingest-keys`) |
   | the automatic arming's requester | `qd-execution-auto-arm-key` | `auto-arm` | api (scope: control `auto_arm`, read `control`; [auto-arm.md](auto-arm.md)) |
   | market-data | `qd-market-data-publish-key` | `market-data-1` | api |
   | gap-hunter | `qd-gap-hunter-publish-key` | `gap-hunter-1` (to execution **and** to the api's alert relay) | execution (`qd-execution-engine-keys`) and api |
   | options-clone | `qd-options-clone-publish-key` | `options-clone-1` (to execution and the api) | execution and api |
   | console | `qd-console-key` | `console` | api |
   | cloud routines | (in the routine's own store) | `routine` | api |

   Then the two maps: `qd-execution-engine-keys` = `{"gap-hunter-1": {"engine": "gap_hunter", "key": "<…>"},
   "options-clone-1": {"engine": "options_clone", "key": "<…>"}}` (engine names as in each engine's config), and the
   api's `qd-api-ingest-keys` holding every id in the table that the api verifies, the same key under the same id
   (its format and each id's scopes are in quantdesk-api's README and `config/scopes.example.json`; `gap-hunter-1`
   needs the `alerts` scope).

   **This phase (Options Clone only):** `gap-hunter-1` stays out of both maps and out of the api's `scopes.json`.
   `qd-gap-hunter-publish-key` is still created, because `secrets/manifest` requires the name for `qd-render-secrets`
   to render; when Gap Hunter is unparked, add `gap-hunter-1` to both maps (new versions) with that same key.

   A key typed twice at hidden prompts must match byte for byte, so generate each once in the shell and write every
   place it goes from the same variable, in one Cloud Shell session, echoing nothing (`SA` as in section 4):
   ```bash
   put_secret() {   # put_secret <name>: the value on stdin, never on a command line
     gcloud secrets describe "$1" >/dev/null 2>&1 || \
       gcloud secrets create "$1" --replication-policy=user-managed --locations=<REGION>
     gcloud secrets versions add "$1" --data-file=-
     gcloud secrets add-iam-policy-binding "$1" --member="serviceAccount:${SA}" \
       --role=roles/secretmanager.secretAccessor >/dev/null
   }
   k_ex=$(openssl rand -hex 32); k_md=$(openssl rand -hex 32); k_gh=$(openssl rand -hex 32)
   k_oc=$(openssl rand -hex 32); k_co=$(openssl rand -hex 32)
   printf '%s' "$k_ex" | put_secret qd-execution-publish-key
   printf '%s' "$k_md" | put_secret qd-market-data-publish-key
   printf '%s' "$k_gh" | put_secret qd-gap-hunter-publish-key
   printf '%s' "$k_oc" | put_secret qd-options-clone-publish-key
   printf '%s' "$k_co" | put_secret qd-console-key
   jq -cn --arg oc "$k_oc" \
     '{"options-clone-1": {engine: "options_clone", key: $oc}}' \
     | put_secret qd-execution-engine-keys
   read -rs -p "routine key (from the routine's own store; empty = add it later as a new version): " k_rt; echo
   jq -cn --arg ex "$k_ex" --arg md "$k_md" --arg oc "$k_oc" --arg co "$k_co" --arg rt "$k_rt" \
     '{"gateway-1": $ex, "market-data-1": $md, "options-clone-1": $oc, "console": $co, routine: $rt}
      | if .routine == "" then del(.routine) else . end' | put_secret qd-api-ingest-keys
   unset k_ex k_md k_gh k_oc k_co k_rt
   ```
   (`research` is in the scopes example but reads no secret today: no key for it until quantdesk-research sends.)
9. **The account policy** (not a secret manager value: a file on the host, written by you, never committed):
   ```bash
   sudo install -m 0640 -o root -g 10020 /dev/stdin /srv/quantdesk/policy/accounts.json <<'JSON'
   {"allow": {"<ACCOUNT_REF>": "<LIVE_ACCOUNT_NUMBER>"}, "deny": ["<PAPER_ACCOUNT_1>", "<PAPER_ACCOUNT_2>", "<PAPER_ACCOUNT_3>"]}
   JSON
   ```
   `deny` lists the paper production's accounts. Before P5 the live account does not exist yet: write the file at
   P5 with the real numbers; execution refuses to arm without it.

Put each value into Secret Manager with `add_secret <name>` from project-bootstrap.md section 4.

## 2b. GitHub (before any CI can pass)

1. **Actions billing.** GitHub refuses to start jobs on these private repositories ("recent account payments have
   failed or your spending limit needs to be increased"): Organization settings → Billing and plans → fix the
   payment method and set the Actions spending limit above zero. Then re-run the open pull requests' checks.
2. **`QD_CORE_READ_TOKEN`.** The other repositories' CI checks out the pinned `quantdesk-core`. The token is optional
   while `quantdesk-core` is public (an empty or unset secret means an anonymous checkout) and required again once it
   is private. Create a
   fine-grained personal access token (or a GitHub App) owned by the organisation: repository access
   `quantdesk-core` only, permission Contents: read-only, an expiry you will diary. Add it as an organisation
   Actions secret named `QD_CORE_READ_TOKEN`, available to the `quantdesk-*` repositories (Settings → Secrets and
   variables → Actions). It never goes to the host.

## 3. Infra checkout on the host

```bash
gcloud compute ssh <VM_NAME> --zone=<ZONE> --tunnel-through-iap
sudo git clone https://github.com/Algorythmos-AI/quantdesk-infra.git /srv/quantdesk/infra
#   (username: your GitHub account; password: a fine-grained token with Contents: read on quantdesk-infra only,
#    typed at the prompt; do not store it: `sudo git -C /srv/quantdesk/infra config credential.helper ""`)
sudo git -C /srv/quantdesk/infra checkout <RELEASE_COMMIT_OF_MAIN>
```
**P1 note:** until the first Release PR lands, `main` of every `quantdesk-*` repository is the initial commit and
publishes no image. P1 therefore checks out the `integration` commit that passed CI, and step 5's digests come from
the `integration` CI runs; write the commit and digests in `p1-record.md`. From the first release on, `main` only.
While the repositories are public the clone needs no credential; once they are private, use the token exactly as
above.

## 4. Install the units, the firewall and Docker

```bash
printf '%s\n' '<GHCR_ACCOUNT_NAME>' | sudo tee /etc/quantdesk/ghcr-user >/dev/null
sudo /srv/quantdesk/infra/bin/qd-install-units     # firewall first, then Docker, networks, timers
                                                    # (refuses Mon-Fri 04:00-20:00 New York and while armed)
# qd-install-units restarts Docker and every container (market-data streams drop);
# during P2 run it only before 04:00 or after 20:00 New York.
sudo qd-firewall --check | head -20                 # QD-CONTAINERS and QD-HOST present, jumps first
sudo systemctl start qd-secrets.service && journalctl -u qd-secrets -n 5 --no-pager
sudo qd-status
```
Check: `qd-render-secrets` reports the files current (names only), `/etc/quantdesk/paging` exists (root 0600),
`docker network ls` shows `qd-internal`, `qd-engines`, `qd-egress`.

Metadata block check (both must fail: the `qd` user, and a container on Docker's routed default bridge):
```bash
sudo -u qd curl -s -m 3 -H 'Metadata-Flavor: Google' http://169.254.169.254/computeMetadata/v1/project/project-id; echo " rc=$?"
sudo docker run --rm curlimages/curl:8.23.0@sha256:3fb7e13e5d179a845c97d78204f3f1064d1907037f26a3ebf91710571151fd93 -s -m 3 http://169.254.169.254/ ; echo " rc=$?"
```

## 5. Base services and the platform

The api's configuration first. The host has no quantdesk-api checkout; fetch the two examples at the commit you
deploy (host processes are not behind the proxy):
```bash
for f in api scopes; do
  sudo curl -fsSL -o /srv/quantdesk/api/config/$f.json \
    https://raw.githubusercontent.com/Algorythmos-AI/quantdesk-api/<API_COMMIT>/config/$f.example.json
done
sudoedit /srv/quantdesk/api/config/api.json     # team_domain, audience (the AUD tag), owner_email, the ceilings
sudoedit /srv/quantdesk/api/config/scopes.json   # this phase: delete the gap-hunter-1 entry (Options Clone only)  # one entry per key id of step 2.8; no secret goes in either file
sudo chown 10010:10010 /srv/quantdesk/api/config/*; sudo chmod 0600 /srv/quantdesk/api/config/*
```
In `api.json` also add `"jwks_url": "https://<TEAM>.cloudflareaccess.com/cdn-cgi/access/certs"` inside `access`:
without it the api never fetches the Access keys and refuses every owner request. The JWKS file itself
(`/data/config/access-jwks.json`) is written by the api on its first fetch, and hourly by the `jwks-refresh` job.
`expected_services` lists what must heartbeat: in P1 only `market-data` reports, so a listed `execution` is `down`
until P5 and the 07:00 health digest pages priority 4 every weekday. Keep it listed and accept the daily page, or
list `market-data` alone until P5 (the owner's call; record it).

```bash
sudo bash -c '. /usr/local/sbin/qd-lib.sh; qd_restic_env; restic init'   # once
sudo qd-deploy base                                  # postgres, egress-proxy, cloudflared (pinned digests)
# The api's two journals (control-fallback, audit-anchors), once, before its first deploy: `serve --init` creates
# them and then serves, so it is stopped by the timeout (SIGINT = Ctrl-C: compose stops and removes the container).
sudo env QD_IMAGE_API=ghcr.io/algorythmos-ai/quantdesk-api@sha256:<API_DIGEST> \
  timeout -s INT --kill-after=15 60 docker compose -p qd-platform -f /srv/quantdesk/infra/compose/qd-platform.yaml \
  run --rm --no-deps --name qd-api-init job serve --init
sudo ls -l /srv/quantdesk/api/*.jsonl              # two files, each non-empty
sudo qd-deploy api sha256:<API_DIGEST>
curl -s http://<api address>:8000/readyz; echo        # {"status":"ready", ...}: database, migrations, journals true
sudo qd-job api jwks-refresh job jwks               # the first JWKS fetch, through the proxy; exit 0
sudo ls -l /srv/quantdesk/api/config/access-jwks.json
sudo qd-deploy console sha256:<CONSOLE_DIGEST>
sudo qd-status
```
Digests come from each repository's CI job summary (`main` from the first release; `integration` in P1, see step
3). On the host, `sudo qd-main-digest <app>` prints the digest the app's `:main` tag names now, alone on stdout, read
with the host's GHCR read token the same way `qd-deploy` checks it; on stderr it names the commit whose `sha-<commit>`
tag (the bare `<commit>` for options-clone and research) names the same digest, so you can compare it with the
release's merge commit, or says "commit not known". It deploys nothing. It exits 1 with nothing on stdout when the app
has no `:main` image yet or the registry does not answer, so
`sudo qd-deploy <app> "$(sudo qd-main-digest <app>)"` then refuses instead of deploying something else. Read the
digest again after any release merge: a new `:main` makes the old one refused as "not the :main digest". The api's container health check is `/livez`, so a deploy before `serve --init` passes but `/readyz` stays 503,
`/health` shows the journals down and the 16:50 `audit-anchor` job exits 1 and pages: hence the order above.

## 5b. Engines, market-data and execution (when their phase comes)

**This phase: the Options Clone only** (owner decision 2026-12-05). After the platform and market-data, the deploy
order is execution, then options-clone. Gap Hunter is built and its image may be pinned, but it stays undeployed
until the next phase: its jobs file is parked (`jobs/parked/gap-hunter.yaml`, so `qd-install-units` installs no
Gap Hunter timer), no journal init is run for it, and `gap-hunter-1` is in neither `qd-execution-engine-keys` nor
the api's ingest keys and scopes. Alpaca options approval (Level 2) on the live account is therefore a hard
prerequisite for P5: ask support early.

**Market-data (P1, after acceptance 4 below):** it has no journal to initialise. Its calendar is execution's relay
(`QD_MD_CALENDAR_URL`), so until P5 its `/health` is HTTP 200 `degraded` with the `calendar` check `down`, and (from
market-data `ec1c2d2`) every engine-facing data route answers `503 CALENDAR_UNAVAILABLE`; the streams, tape, probes,
pings and heartbeat run ([p2-record.md](p2-record.md)). It is the first container that uses the shared Alpaca login, so deploy it outside
both sessions (the gate refuses Mon–Fri 04:00–20:00 New York; the digest must be the one the `:main` tag names,
or pass `--allow-non-main` for another build):
```bash
sudo qd-deploy market-data sha256:<MARKET_DATA_DIGEST>
curl -s http://<market-data address>:8081/health; echo       # 200 "degraded" (calendar down) is the expected state until P5
```

**Journals first, once per app, before its first start or first job** (core's `ledger.create`: an append refuses a
missing journal). Each init refuses to overwrite an existing journal. (The api's are in step 5.)

Engines: `qd-deploy` pulls and pins them and runs one start check (`job --help`, with the app's secrets and mounts
in place), so the job runner can use the pinned image straight away:
```bash
sudo qd-deploy options-clone sha256:<DIGEST> && sudo qd-job options-clone init-journal job init-journal
# next phase only (not now): sudo qd-deploy gap-hunter sha256:<DIGEST> && sudo qd-job gap-hunter init-journal job init-journal
```
Execution's account ref comes from one owner file, read by both its services and by `init` (D-032; there is no
default, so without it every command refuses `ACCOUNT_REF_NOT_ALLOWED`). It must equal the one ref in `accounts.json`; write that ref in place of `<ACCOUNT_REF>`, before the init below:
```bash
sudo install -d -m 0755 /srv/quantdesk/owner/execution
printf 'QD_ACCOUNT_REF=%s\n' '<ACCOUNT_REF>' | sudo install -m 0644 /dev/stdin /srv/quantdesk/owner/execution/account.env
```
The gateway reads this file when its container is created, the jobs at each run. After changing it, recreate the
gateway while disarmed (`qd-deploy` on the same digest and `qd-up` leave a running container as it is), or the gateway
and the jobs disagree on the account.

The options clone reads the same ref from its own owner file, mounted read-only at `/data/owner`. Both files must
name the same ref: a different one arms, and every intent is then refused `ACCOUNT_REF_MISMATCH`.
```bash
sudo install -d -m 0755 /srv/quantdesk/owner/options-clone
echo 'account_ref: <ACCOUNT_REF>' | sudo tee /srv/quantdesk/owner/options-clone/account.yaml >/dev/null
sudo chown 10031 /srv/quantdesk/owner/options-clone/account.yaml
sudo cat /srv/quantdesk/owner/execution/account.env /srv/quantdesk/owner/options-clone/account.yaml
```
The order these land in during the paper period, and how to go back: [d032-install-order.md](d032-install-order.md).

Execution: **the first `qd-deploy execution` must come after this init.** Execution's healthcheck fails until its
journal exists, so a deploy before the init fails its health check and, with nothing to roll back to, stops the
gateway and pages. `qd-deploy` starts the gateway, which needs its journal, so initialise it with the digest you are about to
deploy, then deploy (its compose project needs every secret file in place, the live key included, so this is P5):
```bash
sudo env QD_IMAGE_EXECUTION=ghcr.io/algorythmos-ai/quantdesk-execution@sha256:<DIGEST> \
  docker compose -p qd-execution -f /srv/quantdesk/infra/compose/qd-execution.yaml \
  run --rm --no-deps --name qd-execution-init job init          # python -m quantdesk_execution init
sudo qd-deploy execution sha256:<DIGEST>
```

**Gap Hunter's owner files** (next phase; not needed while it is parked) in `/srv/quantdesk/owner/gap-hunter/` (root:10030, 0640 each; never committed):
```bash
sudo install -m 0640 -o root -g 10030 /dev/stdin /srv/quantdesk/owner/gap-hunter/overlay.yaml <<'YAML'
decision_record: ""            # QD-DEC-nnnn only after that record reads ACCEPTED; empty = exits only
paths:
  shares_file: /data/owner/shares_outstanding.json
  catalyst_rules: /data/owner/catalyst_rules.yaml
YAML
```
plus `shares_outstanding.json` (`{"SYMBOL": shares, ...}`) and `catalyst_rules.yaml` (your phrase list) in the same
folder. The engine reads them read-only at `/data/owner` (`QD_GAP_HUNTER_CONFIG=/data/owner/overlay.yaml`). Turning
entries on is changing `decision_record` in `overlay.yaml`; it applies from the next job.

## 6. Acceptance

1. **Console behind Access:** open `https://<CONSOLE_HOSTNAME>` in a private window: Access asks for the owner's
   login; another account is refused. `curl -sI https://<CONSOLE_HOSTNAME>` from anywhere shows a redirect to
   Access, never the console. The console itself only checks that the Access header is present, so the edge must
   be the gate: `curl -s -o /dev/null -w '%{http_code}\n' -H 'Cf-Access-Jwt-Assertion: x' https://<CONSOLE_HOSTNAME>/`
   must also answer 302 (never 200 or 401 from the console).
2. **Restore test passes:** `sudo systemctl start qd-backup.service` and then `sudo systemctl start qd-restore-test.service`;
   `journalctl -u qd-restore-test -n 5` ends with "repository checked". (It also runs every Saturday.)
3. **The dead-man page fires:** on healthchecks.io unpause `qd-drill`; ping it once
   with the host's own ping key, which never appears on screen:
   `sudo bash -c '. /usr/local/sbin/qd-lib.sh; qd_hc qd-drill'`;
   wait 3 minutes without pinging: the phone receives the page. Pause `qd-drill` again.
4. **The proxy blocks the trading host from market-data:** `sudo qd-proxy-check` **before** `qd-deploy market-data`
   (it refuses once market-data's address is in use) prints `ok denied: market-data -> api.alpaca.markets` and the
   positive controls, exit 0. Then deploy market-data (step 5b).

P1 is done when all four are true. Record the date of each in the owner's notes and in
[p1-record.md](p1-record.md) (dates, statuses, commits and digests only).

What acceptance 3 proves is the page path (healthchecks.io → Telegram → phone) with a check the owner pings by hand.
No check is pinged by the api's liveness today (`monitoring/healthchecks.md`, "Wanted"), so "the page fires when
the api is stopped" is not yet provable; the daily `qd-api-health-digest` is the nearest signal.

## Rollback of P1

Delete the workloads: `sudo docker compose -p qd-platform -f /srv/quantdesk/infra/compose/qd-platform.yaml down`,
or delete the instance (project-bootstrap.md "Rebuild").
