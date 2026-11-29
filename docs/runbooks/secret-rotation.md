# Secret rotation

Owner only. Values are typed into `gcloud`, never pasted into a file, a chat or a pull request. Rotate outside
the session, **disarmed**.

| Secret | Schedule |
|---|---|
| Live trading key (`qd-execution-alpaca-live-*`) | **every 90 days**, on the owner's calendar; at once if exposure is suspected |
| Market-data key pair (`qd-market-data-alpaca-*`) | **never regenerate while it is lent** ([shared-login.md](shared-login.md)); a new copy only when the paper production rotates its own pair |
| Cloudflare tunnel token | yearly, or when a device that saw it is lost |
| R2 tokens, GHCR read token | yearly, and when the issuing account changes |
| healthchecks ping key, ntfy topic | when exposed (the ntfy topic is public by nature; change it if it gets noisy) |
| database passwords | yearly (also requires `ALTER ROLE`, below) |
| signing keys (`qd-*-publish-key`, `qd-console-key`, `qd-execution-engine-keys`, the api's `qd-api-ingest-keys`) | yearly; a key changes in its holder's secret and in the verifier's map in the same window, then both restart |

## How a rotation works

1. **New value at the issuer** (Alpaca: generate a new key pair for the live account in the dashboard; it shows
   the secret once).
2. **Into Secret Manager**, as a new version:
   ```bash
   read -rs -p "value: " v; echo; printf '%s' "$v" | gcloud secrets versions add <SECRET_NAME> --data-file=-; unset v
   ```
3. **Onto the host:** `sudo systemctl start qd-secrets.service` (or wait for the 15-minute timer). It prints
   `changed: <app>/<file>`, never a value.
4. **Into the app:** a running container keeps the old value (compose file secrets are bind mounts), so restart
   it, outside the session:
   ```bash
   sudo docker compose -p qd-execution -f /srv/quantdesk/infra/compose/qd-execution.yaml \
     --env-file /srv/quantdesk/releases/execution.env restart execution
   ```
5. **Check** it is healthy (`sudo qd-status`) and, for the live key, that execution's account check passes (its log).
6. **Revoke the old value at the issuer**, then disable the old version:
   `gcloud secrets versions disable <OLD_VERSION> --secret=<SECRET_NAME>`.

**Database passwords** need the role changed too: `sudo docker exec -it $(sudo docker compose -p qd-platform ps -q postgres) psql -U qd_admin -d quantdesk`
then `\password qd_api` (typed, not on a command line), add the same value as a new version, render, and restart
the api.

**Removing a secret entirely** (for example the live key after closing the account): disable its versions in Secret
Manager, then remove the rendered file at once, because a missing optional secret leaves the old file in tmpfs
until reboot: `sudo rm /run/quantdesk/secrets/execution/qd_alpaca_live_*` and stop execution.

**Suspected exposure:** kill state 1, disarm, revoke at the issuer first (that is what stops misuse), then rotate.
