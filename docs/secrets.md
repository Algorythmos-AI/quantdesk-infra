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
   `roles/secretmanager.secretAccessor` on each secret below, one binding per secret, and nothing else.
3. Everything is read into a stage first. If Secret Manager is unreachable, a required secret is missing, a read
   is refused or a value is empty, **nothing changes**: a live file is never truncated or removed by a failed read.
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
| **execution** (10020) | `alpaca_live_key_id` | `qd-execution-alpaca-live-key-id` | from go-live (P5); until then execution cannot start |
| execution | `alpaca_live_secret_key` | `qd-execution-alpaca-live-secret-key` | from go-live (P5) |
| execution | `execution_db_password` | `qd-db-execution-password` | yes |
| execution | `qd_ntfy_topic`, `qd_hc_ping_key` | `qd-ntfy-topic`, `qd-hc-ping-key` | yes |
| **market-data** (10021) | `qd_data_key_id` | `qd-market-data-alpaca-key-id` | yes |
| market-data | `qd_data_secret_key` | `qd-market-data-alpaca-secret-key` | yes |
| market-data | `qd_r2_account_id`, `qd_r2_key_id`, `qd_r2_secret_key` (the tape bucket `QD_MD_TAPE_BUCKET`) | `qd-r2-account-id`, `qd-market-data-r2-key-id`, `qd-market-data-r2-secret-key` | yes |
| market-data | `qd_ntfy_topic`, `qd_hc_ping_key` | `qd-ntfy-topic`, `qd-hc-ping-key` | yes |
| api (10010) | `qd_api_db_password` | `qd-db-api-password` | yes |
| api | `qd_ntfy_topic` | `qd-ntfy-topic` | yes |
| api | `qd_hc_ping_key` | `qd-hc-ping-key` | yes |
| api | `qd_ingest_keys` | `qd-api-ingest-keys` | yes |
| api | `qd_totp_secret` (the owner's step-up; base32, created by the owner) | `qd-api-totp-secret` | yes |
| postgres (70) | `postgres_password` | `qd-db-admin-password` | yes |
| postgres | `api_db_password`, `research_db_password`, `execution_db_password` | the three `qd-db-*-password` | yes (first start only: role creation) |
| cloudflared (65532) | `tunnel_token` | `qd-cloudflared-tunnel-token` | yes |
| research (10040) | `research_db_password` | `qd-db-research-password` | yes |
| research | `qd_r2_account_id`, `qd_r2_key_id`, `qd_r2_secret_key` (its reports) | `qd-r2-account-id`, `qd-research-r2-key-id`, `qd-research-r2-secret-key` | yes |
| research | `r2_prod_readonly_key_id`, `r2_prod_readonly_secret` | `qd-research-r2-prod-ro-key-id`, `qd-research-r2-prod-ro-secret` | no (until the owner creates the read-only token on production's backups) |
| gap-hunter, options-clone, console | none | | |
| host (root) | `restic_password`, `restic_repository`, `r2_endpoint`, `r2_backup_key_id`, `r2_backup_secret`, `r2_anchor_key_id`, `r2_anchor_secret`, `ntfy_topic`, `hc_ping_key`, `ghcr_read_token` | `qd-host-*`, `qd-ntfy-topic`, `qd-hc-ping-key` | yes |

**The two rules CI enforces:**
- The live trading key (`alpaca_live_*`) is rendered **only for execution**. File names follow core's `qd_` prefix;
  the live key's two files keep the names execution reads (`alpaca_live_key_id`, `alpaca_live_secret_key`).
- The market-data key pair (the copied, data-only paper pair) is rendered **only for market-data**. It is a
  trading-capable key in principle (Alpaca has no read-only keys); the egress proxy is what keeps market-data off
  the trading host, and `make proxy-test` proves it.

**Not secrets** (plain files, set by the owner): `/etc/quantdesk/ghcr-user` (the GitHub account that owns the
read-only GHCR token), `/etc/quantdesk/ntfy-server` (optional, default `https://ntfy.sh`).

## Host files derived from the secrets

- `/etc/quantdesk/paging` (root 0600, on disk): `QD_NTFY_TOPIC`, `QD_HC_PING_KEY`, and `QD_NTFY_SERVER` when set.
  On disk on purpose, so `qd-alert` can page after a reboot when Secret Manager is what is broken.
- `/root/.docker/config.json`: the pull credential for GHCR, written by `docker login --password-stdin` when the
  token changes.

## What never happens

- No secret in the environment of a container, a compose file, a unit file, a command line or a log line. The
  helpers pass values to `curl` in a config on stdin (`-K -`); restic reads its repository and password from
  `*_FILE` variables, and the R2 key is only in the environment of root's restic process (readable by root alone).
- No `.env` file with a secret anywhere (`*.env` is git-ignored; release files hold digests only).
- No secret in instance metadata or in cloud-init.
