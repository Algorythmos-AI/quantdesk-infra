# Secrets: which app gets which

Names only. Every value lives in GCP Secret Manager in the QuantDesk project and is written by the owner alone
(`gcloud secrets versions add`, [runbooks/owner-p1-checklist.md](runbooks/owner-p1-checklist.md)). No agent,
script or test reads, writes or prints a value. Every credential is new: no value and no secret name of the
paper production is reused (`ci/check-no-prod-secret-names.py`).

The machine-readable list is [`secrets/manifest`](../secrets/manifest); CI checks it against the compose files
(`ci/check-secrets-manifest.py`).

## How they reach a container

1. `qd-secrets.service` runs `qd-render-secrets` as root at boot and every 15 minutes (`qd-secrets.timer`).
2. The Secret Manager reads run as `qd-secrets` (`qd-sm-read`), the only non-root uid `qd-firewall` lets reach the
   metadata server, with the access token of the VM's service account `qd-host-secrets`. That account holds
   `roles/secretmanager.secretAccessor` on each secret below, one binding per secret, and nothing else (but for the
   right to add to the report bucket, while the owner has [the host report](runbooks/host-report.md) on).
3. Everything is read into a stage first. If Secret Manager is unreachable, a required secret is missing, a read
   is refused or a value is empty, **nothing changes**: a live file is never truncated or removed by a failed read.
   The one exception is an `absent-ok` secret (the Pushover pair, below): when Secret Manager holds no value for it,
   its file is written with the absent marker instead, and the render goes on.
4. Each file lands at `/run/quantdesk/secrets/<app>/<file>` (tmpfs: gone at shutdown, never swapped to disk since
   swap is zram), mode 0400, owned by the uid the app's container runs as; the directory is 0500, same owner.
   An unchanged value keeps its file (same inode).
5. Compose mounts them as file secrets at `/run/secrets/<name>` inside the container. Apps read secrets only from
   there (core's config), never from the environment.
6. A changed value replaces the file. **A running container keeps the old value until it restarts**: a compose
   file secret is a bind mount of the file. Rotation therefore ends with a restart
   ([runbooks/secret-rotation.md](runbooks/secret-rotation.md)).

## The list

| App (uid) | File in the container (`/run/secrets/…`) | Secret Manager name | Required |
|---|---|---|---|
| **execution** (10020) | `qd_alpaca_live_key_id` | `qd-execution-alpaca-live-key-id` | `absent-ok`: from the swap to live (D-032) |
| execution | `qd_alpaca_live_secret_key` | `qd-execution-alpaca-live-secret-key` | `absent-ok`: from the swap to live |
| execution | `qd_alpaca_paper_key_id` | `qd-execution-alpaca-paper-key-id` | `absent-ok`: the paper period only (D-032); disabled at the swap |
| execution | `qd_alpaca_paper_secret_key` | `qd-execution-alpaca-paper-secret-key` | `absent-ok`: the paper period only |
| execution | `qd_execution_db_password` | `qd-db-execution-password` | yes |
| execution | `qd_engine_keys`: JSON `{"<key_id>": {"engine": "<engine>", "key": "<hex>"}}`, one entry per engine, the same keys as the engines' own `qd_publish_key` | `qd-execution-engine-keys` | yes |
| execution | `qd_publish_key` (signs execution's calls to the api) | `qd-execution-publish-key` | yes |
| execution (the one-shot `auto-arm` only) | `qd_auto_arm_key` (signs the night's one automatic arming request, [runbooks/auto-arm.md](runbooks/auto-arm.md)) | `qd-execution-auto-arm-key` | no (`optional`) |
| gap-hunter (10030) | `qd_publish_key` (its own key: intents to execution, publishes to api) | `qd-gap-hunter-publish-key` | yes |
| options-clone (10031) | `qd_publish_key` (its own key) | `qd-options-clone-publish-key` | yes |
| research (10040) | none: it reads no secret, database or network (its README); add rows only when its code does | | |
| console (10011) | `qd_console_key` (key id `console`, set as `QD_CONSOLE_KEY_ID`) | `qd-console-key` | yes |
| execution | `qd_telegram_bot_token`, `qd_telegram_chat_id`, `qd_hc_ping_key` | `qd-telegram-bot-token`, `qd-telegram-chat-id`, `qd-hc-ping-key` | yes |
| execution | `qd_pushover_app_token`, `qd_pushover_user_key` | `qd-pushover-app-token`, `qd-pushover-user-key` | absent-ok (the marker when missing) |
| **market-data** (10021) | `qd_data_key_id` | `qd-market-data-alpaca-key-id` | yes |
| market-data | `qd_data_secret_key` | `qd-market-data-alpaca-secret-key` | yes |
| market-data | `qd_r2_account_id`, `qd_r2_key_id`, `qd_r2_secret_key` (the tape bucket `QD_MD_TAPE_BUCKET`) | `qd-r2-account-id`, `qd-market-data-r2-key-id`, `qd-market-data-r2-secret-key` | yes |
| market-data | `qd_telegram_bot_token`, `qd_telegram_chat_id`, `qd_hc_ping_key` | `qd-telegram-bot-token`, `qd-telegram-chat-id`, `qd-hc-ping-key` | yes |
| market-data | `qd_pushover_app_token`, `qd_pushover_user_key` | `qd-pushover-app-token`, `qd-pushover-user-key` | absent-ok |
| market-data | `qd_publish_key` (signs its `health@1` publishes to the api) | `qd-market-data-publish-key` | yes |
| api (10010) | `qd_api_db_password` | `qd-db-api-password` | yes |
| api | `qd_telegram_bot_token`, `qd_telegram_chat_id` | `qd-telegram-bot-token`, `qd-telegram-chat-id` | yes |
| api | `qd_pushover_app_token`, `qd_pushover_user_key` | `qd-pushover-app-token`, `qd-pushover-user-key` | absent-ok |
| api | `qd_hc_ping_key` | `qd-hc-ping-key` | yes |
| api | `qd_ingest_keys` | `qd-api-ingest-keys` | yes |
| api | `qd_totp_secret` (the owner's step-up; base32, created by the owner) | `qd-api-totp-secret` | yes |
| postgres (70) | `postgres_password` | `qd-db-admin-password` | yes |
| postgres | `api_db_password`, `qd_execution_db_password` | `qd-db-api-password`, `qd-db-execution-password` | yes (first start only: role creation) |
| cloudflared (65532) | `tunnel_token` | `qd-cloudflared-tunnel-token` | yes |
| host (root) | `restic_password`, `restic_repository`, `r2_endpoint`, `r2_backup_key_id`, `r2_backup_secret`, `r2_anchor_key_id`, `r2_anchor_secret`, `telegram_bot_token`, `telegram_chat_id`, `hc_ping_key`, `ghcr_read_token` | `qd-host-*`, `qd-telegram-bot-token`, `qd-telegram-chat-id`, `qd-hc-ping-key` | yes |
| host | `pushover_app_token`, `pushover_user_key` | `qd-pushover-app-token`, `qd-pushover-user-key` | absent-ok |

**The two rules CI enforces:**
- Both broker key pairs, live (`qd_alpaca_live_*`) and paper (`qd_alpaca_paper_*`, D-032), are rendered **only for
  execution**, each under its own Secret Manager name. Every file name follows core's
  `qd_` prefix (the final list in WAVE2's integration decisions).
- `qd_hc_ping_key` is optional for execution in its own code; infra renders it always (the host needs the same
  secret), because a compose file secret whose file is missing stops the container from starting.
- The api's `qd_ingest_keys` must hold the key ids and keys of every signer that publishes to it: execution, each
  engine (`qd_publish_key`), the console (`console`) and the cloud routines. Execution's `qd_engine_keys` holds the
  engines' keys. The owner generates each key once (`openssl rand -hex 32`) and types it into both secrets.
- The market-data key pair (the copied, data-only paper pair) is rendered **only for market-data**. It is a
  trading-capable key in principle (Alpaca has no read-only keys); the egress proxy is what keeps market-data off
  the trading host, and `make proxy-test` proves it.

## The Pushover pair: `absent-ok`

`secrets/manifest`'s last column has three values:

| Value | Secret Manager has no usable value (MISSING: no version yet, or the newest version disabled or destroyed) | Used for |
|---|---|---|
| `required` | the whole render refuses; nothing changes | everything else, Telegram included |
| `optional` | no file is written (an existing one is left alone), so a service that mounts it **cannot start** | the automatic arming's key: only the one-shot `auto-arm` mounts it, and without it that night does not arm |
| `absent-ok` | the file is written with exactly `__qd_absent__` and a newline, 0400, owned by the app's uid, like a real value | the Pushover pair, and the two broker key pairs (D-032) |

Why `absent-ok`: the Pushover pair is a second paging channel beside Telegram. The render is all or nothing and
`/run` is empty after a reboot, so a `required` Pushover secret that is missing or disabled would stop **every**
container at the next boot, execution's exits included; an `optional` one would stop the three projects that mount
it. A Pushover problem must never do either. With the marker the mount always has its file; the apps (core) and the
host's `qd_page` read the marker, an empty value or a malformed one as "Pushover not configured" and keep paging on
Telegram alone. The cost: a missing Pushover secret is silent at the render (the render's output names the files it
wrote as absent). `sudo qd-status` shows it in its paging section: Pushover `configured`, or `OFF` with the reason
(absent, missing or malformed), never a value. The apps' morning pager check (D-031 rule 5) is not shipped yet: until
it is, `qd-status` is the only place a Pushover that is off shows.

Why the broker key pairs are `absent-ok` (D-032, [design/paper-account.md](design/paper-account.md) 7.2): execution
mounts both pairs, so with `optional` a pair the owner has not created would leave no file and the project could not
start; and at the swap the owner disables the paper versions, which `optional` would leave on disk as a stale file
while `absent-ok` replaces it with the marker. What kept execution down before a key existed is now core's
`read_broker_keys`: with neither pair present it refuses (`BROKER_KEY_ABSENT`), and with both (`BROKER_KEY_AMBIGUOUS`).
An execution image older than that core reads only the live pair and takes the marker as a key value: this manifest
ships only with or after the execution release that reads both pairs.

`ci/check-secrets-manifest.py` allows `absent-ok` only on the Pushover files and the four broker key files, requires
the broker key files to be `absent-ok`, under their own names and for execution only, and keeps Telegram `required`.

What `absent-ok` does **not** cover:
- **A read that fails** (403, 5xx, timeout) refuses the whole render, as for any secret. The VM's account is bound
  secret by secret, so for a secret that does not exist at all Secret Manager answers 403, not 404. **Create both
  secrets before this manifest reaches the host**, with no version if there is no value yet, and the binding,
  exactly as for the live key ([../gcp/project-bootstrap.md](../gcp/project-bootstrap.md), section 4). A secret with
  no version answers 404 and is rendered as the marker. A version whose value is empty is not the marker: the reader
  takes an empty payload as an error, which refuses the whole render.
- **Order on the host.** The compose files mount the two files, which exist only after a render with this manifest,
  and the helpers in `/usr/local/sbin` are copies: until `qd-install-units` has copied the new `qd-render-secrets`,
  the old one refuses the new manifest (`absent-ok` is a bad line to it) and changes nothing. Outside a session, and
  before any job timer fires (each job run creates a container): update the checkout, `sudo qd-install-units`, then
  `sudo systemctl start qd-secrets.service` and check that the render succeeded and named the absent files. Run
  the three steps together: the installed render reads the manifest from the checkout, so between the checkout and
  `qd-install-units` every 15-minute render refuses, and a reboot in that gap leaves `/run` with no secrets.
- **A new value replaces the marker in the file, not in a running container** (a bind mount): restart api,
  execution and market-data after adding the first version, as for any rotation
  ([runbooks/secret-rotation.md](runbooks/secret-rotation.md)).
- **What reads as MISSING.** `qd-sm-read` asks for `versions/latest`, and `latest` is the most recently **created**
  version, not the newest enabled one
  ([REST reference](https://cloud.google.com/secret-manager/docs/reference/rest/v1/projects.secrets.versions/access)).
  So MISSING is: no version at all (404), or a newest version that is disabled or destroyed (400
  `FAILED_PRECONDITION`, "... is in DISABLED state" or "DESTROYED state"), **even when an older version is still
  enabled**. Every other answer, any other 400 included, is an error that refuses the whole render. So: rotate by
  adding a new version and then disabling the old one; to retire a secret (D-032: the paper pair at the swap, or the
  live pair) disable **every** version; to go back to an older value, add it again as a new version, never by
  disabling the newest. A `required` secret that reads MISSING still refuses the whole render; only an `absent-ok`
  one becomes the marker. To turn Pushover off on purpose, add a version whose value is `__qd_absent__` (or disable
  every version): every reader takes a value that is not 30 letters and digits as "not configured".

**Not secrets** (plain files, set by the owner): `/etc/quantdesk/ghcr-user` (the GitHub account that owns the
read-only GHCR token).

## Host files derived from the secrets

- `/etc/quantdesk/paging` (root 0600, on disk): `QD_TELEGRAM_BOT_TOKEN`, `QD_TELEGRAM_CHAT_ID`, `QD_HC_PING_KEY`,
  `QD_PUSHOVER_APP_TOKEN`, `QD_PUSHOVER_USER_KEY` (the Pushover pair's value, or the absent marker). On disk on
  purpose, so `qd-alert` can page after a reboot when Secret Manager is what is broken. `qd_page` sends every page to
  Telegram and priority 5 and 4 to Pushover as well (5 emergency, 4 high); Pushover is off when either value is
  empty, the marker or not 30 letters and digits.
- `/root/.docker/config.json`: the pull credential for GHCR, written by `docker login --password-stdin` when the
  token changes. The login goes through the Docker daemon, which starts after the render at boot, so a login that is
  due while Docker is not up, or that was refused, is done by the next run (15 minutes).

## What never happens

- No secret in the environment of a container, a compose file, a unit file, a command line or a log line. The
  helpers pass values to `curl` in a config on stdin (`-K -`); restic reads its repository and password from
  `*_FILE` variables, and the R2 key is only in the environment of root's restic process (readable by root alone).
- No `.env` file with a secret anywhere (`*.env` is git-ignored; release files hold digests only).
- No secret in instance metadata or in cloud-init.
