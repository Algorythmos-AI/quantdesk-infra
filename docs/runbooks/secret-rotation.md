# Secret rotation

Owner only. Values are typed into `gcloud`, never pasted into a file, a chat or a pull request. Rotate outside
the session, **disarmed**.

| Secret | Schedule |
|---|---|
| Live trading key (`qd-execution-alpaca-live-*`) | **every 90 days**, on the owner's calendar; at once if exposure is suspected |
| Market-data key pair (`qd-market-data-alpaca-*`) | **never regenerate while it is lent** ([shared-login.md](shared-login.md)); a new copy only when the paper production rotates its own pair |
| Cloudflare tunnel token | yearly, or when a device that saw it is lost |
| R2 tokens | yearly, and when the issuing account changes |
| GHCR read token (classic, `read:packages`) | **before GitHub expires it** (90-day tokens, see the dates below), and when the issuing account changes |
| healthchecks ping key | when exposed |
| Telegram bot token | when exposed: @BotFather `/revoke`, then a new version ([telegram-paging.md](telegram-paging.md), "Rotation") |
| Pushover app token and user key (`qd-pushover-app-token`, `qd-pushover-user-key`) | when exposed: a new application token (or user key) at pushover.net, a new version of each, render, restart api, execution and market-data. Disabling the newest version reads as absent, even with an older one enabled. To turn Pushover off, add a version `__qd_absent__` or disable every version ([../secrets.md](../secrets.md), "The Pushover pair") |
| database passwords | yearly (also requires `ALTER ROLE`, below) |
| signing keys (`qd-*-publish-key`, `qd-console-key`, `qd-execution-engine-keys`, the api's `qd-api-ingest-keys`) | yearly; a key changes in its holder's secret and in the verifier's map in the same window, then both restart |

## Due dates

The dates of the values that exist now. Each row is also on the owner's calendar; when a value is renewed, change
its row here in the same pull request that records it.

| Secret | Issued | Expires by itself | Renew by |
|---|---|---|---|
| `qd-host-ghcr-read-token` (GitHub classic token, `read:packages` only, the owner's GitHub account) | 2026-11-29 | **2027-02-27** (GitHub stops it) | **2027-02-20** |
| R2 account tokens `qd-host-backup`, `qd-host-anchor`, `qd-market-data-tape` (`qd-host-r2-*`, `qd-market-data-r2-*`) | 2026-11-29 | never (no TTL) | 2027-11-29 (yearly) |
| `qd-hc-ping-key` | 2026-11-29 | never | only when exposed |
| `qd-telegram-bot-token`, `qd-telegram-chat-id` | not yet (owner: [telegram-paging.md](telegram-paging.md)) | never | only when exposed |
| `qd-pushover-app-token`, `qd-pushover-user-key` | not yet (owner) | never | only when exposed |

What a missed GHCR renewal breaks: `qd-deploy` can no longer pull once the `quantdesk-*` packages are private (while
they are public the pull works anonymously). Renew early: a new classic token, a new Secret Manager version of
`qd-host-ghcr-read-token`, `sudo qd-render-secrets`, then revoke the old token on GitHub.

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
   it, outside the deploy window (Mon-Fri 04:00-20:00 New York):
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

**Removing a secret entirely** (for example a broker key pair at the D-032 swap): first make sure the host has the
reader that knows a disabled version (`sudo qd-install-units` from a checkout that has it; the reader is a copy in
`/usr/local/sbin`, and the older one refuses every render on a disabled newest version). Then disable **every** version
in Secret Manager. The render reads the newest version only (`latest` is the most recently created one), so a disabled or
destroyed newest version is "no value": an `absent-ok` secret (the broker pairs, Pushover) is rendered as the marker
at the next render, and a `required` one refuses the whole render. Disable every version anyway, so that no older
enabled value is left that could come back. Then `sudo systemctl start qd-secrets.service` and check that the render
names the files as absent before restarting the app.

**Suspected exposure:** kill state 1, disarm, revoke at the issuer first (that is what stops misuse), then rotate.
