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

Check: `cloud-init status` is `done` and Docker is disabled:
```bash
gcloud compute ssh quantdesk-host --zone=us-east1-b --tunnel-through-iap -- \
  'cloud-init status; systemctl is-enabled docker; ls -ld /srv/quantdesk/*'
```

## 2. The accounts that live outside GCP (all new; nothing of production's)

1. **ntfy:** choose a new long random topic (`openssl rand -hex 16`), subscribe to it on the phone →
   `qd-ntfy-topic`.
2. **healthchecks.io:** a new project "quantdesk"; Settings → API Access → a ping key → `qd-hc-ping-key`;
   Integrations → ntfy (the QuantDesk topic) and email; create the checks of
   [../../monitoring/healthchecks.md](../../monitoring/healthchecks.md), each paused until the app that pings it is deployed.
3. **Cloudflare R2:** buckets, locks and tokens as in [backup-restore.md](backup-restore.md) "R2 setup" →
   `qd-host-r2-*`, `qd-host-restic-*`.
4. **GHCR:** a fine-grained GitHub token, **read-only**, Packages: read, on the `quantdesk-*` packages only →
   `qd-host-ghcr-read-token`; the account name it belongs to goes in `/etc/quantdesk/ghcr-user` (step 4).
5. **Cloudflare Tunnel and Access** (Zero Trust dashboard):
   - Networks → Tunnels → Create a tunnel (cloudflared, remotely managed) named `quantdesk-console`. Copy the
     token it shows → `qd-cloudflared-tunnel-token`. Do not run the install command it suggests: the tunnel runs
     as the `cloudflared` container.
   - Public hostname: `<CONSOLE_HOSTNAME>` → service `http://console:3000`.
   - Access → Applications → Self-hosted, `<CONSOLE_HOSTNAME>`, policy: allow `<OWNER_EMAIL>` only, with a
     hardware-key or one-time-PIN method; session duration short (e.g. 8 h). Copy the application's AUD tag for the
     api's configuration (not a secret).
   - Optionally a second Access application for the api's ingest path, with a service token for the cloud
     routines' second target → `qd-api-ingest-keys` as the api's README describes.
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
gcloud compute ssh quantdesk-host --zone=us-east1-b --tunnel-through-iap
sudo git clone https://github.com/Algorythmos-AI/quantdesk-infra.git /srv/quantdesk/infra
#   (username: your GitHub account; password: a fine-grained token with Contents: read on quantdesk-infra only,
#    typed at the prompt; do not store it: `sudo git -C /srv/quantdesk/infra config credential.helper ""`)
sudo git -C /srv/quantdesk/infra checkout <RELEASE_COMMIT_OF_MAIN>
```

## 4. Install the units, the firewall and Docker

```bash
printf '%s\n' '<GHCR_ACCOUNT_NAME>' | sudo tee /etc/quantdesk/ghcr-user >/dev/null
sudo /srv/quantdesk/infra/bin/qd-install-units     # firewall first, then Docker, networks, timers
                                                    # (refuses Mon-Fri 09:00-16:30 New York and while armed)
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

The api's configuration first: copy `config/api.example.json` and `config/scopes.example.json` from
quantdesk-api to `/srv/quantdesk/api/config/api.json` and `scopes.json`, fill in the Access team, AUD tag and
scopes (no secret goes in them), then `sudo chown 10010:10010 /srv/quantdesk/api/config/*`.


```bash
sudo bash -c '. /usr/local/sbin/qd-lib.sh; qd_restic_env; restic init'   # once
sudo qd-deploy base                                  # postgres, egress-proxy, cloudflared (pinned digests)
sudo qd-deploy api sha256:<API_DIGEST_FROM_CI_SUMMARY>
sudo qd-deploy console sha256:<CONSOLE_DIGEST_FROM_CI_SUMMARY>
sudo qd-status
```
Digests come from each repository's CI job summary on `main`.

## 5b. Engines, market-data and execution (when their phase comes)

**Journals first, once per app, before its first start or first job** (core's `ledger.create`: an append refuses a
missing journal). Each init refuses to overwrite an existing journal.

Engines: `qd-deploy` only pulls and pins them, so the job runner can use the pinned image straight away:
```bash
sudo qd-deploy gap-hunter sha256:<DIGEST>    && sudo qd-job gap-hunter init-journal job init-journal
sudo qd-deploy options-clone sha256:<DIGEST> && sudo qd-job options-clone init-journal job init-journal
```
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

**Gap Hunter's owner files** in `/srv/quantdesk/owner/gap-hunter/` (root:10030, 0640 each; never committed):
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
   Access, never the console.
2. **Restore test passes:** `sudo systemctl start qd-backup.service` and then `sudo systemctl start qd-restore-test.service`;
   `journalctl -u qd-restore-test -n 5` ends with "repository checked". (It also runs every Saturday.)
3. **The dead-man page fires:** on healthchecks.io unpause `qd-drill`; ping it once
   with the host's own ping key, which never appears on screen:
   `sudo bash -c '. /usr/local/sbin/qd-lib.sh; qd_hc qd-drill'`;
   wait 3 minutes without pinging: the phone receives the page. Pause `qd-drill` again.
4. **The proxy blocks the trading host from market-data:** `sudo qd-proxy-check` (before market-data and execution
   are deployed) prints `ok denied: market-data -> api.alpaca.markets` and the positive controls.

P1 is done when all four are true. Record the date of each in the owner's notes.

## Rollback of P1

Delete the workloads: `sudo docker compose -p qd-platform -f /srv/quantdesk/infra/compose/qd-platform.yaml down`,
or delete the instance (project-bootstrap.md "Rebuild").
