# Backups and restore

## What runs by itself

| Unit | When (New York) | What |
|---|---|---|
| `qd-backup` | every day 19:30 | restic snapshot of `/srv/quantdesk` (tag `files`; postgres's live directory excluded) and a `pg_dump -Fc` of the read model streamed in (tag `pg`), to R2 bucket `qd-backups` |
| `qd-restore-test` | Saturday 12:00 | `restic check --read-data-subset=5%`; restore the latest `files` snapshot to a temp dir and check every `*.jsonl` journal is a byte-for-byte prefix of the live file; `pg_restore --list` of the latest dump |
| `qd-anchor` | every 15 min, 09:00–16:45 Mon–Fri | the digest of every journal to a new write-once object in R2 bucket `qd-anchors` |

Each pings its healthchecks.io check; a failure pages through `qd-alert@`.

## R2 setup (owner, once; a new Cloudflare account or at least new buckets and tokens, never production's)

- Buckets: `qd-backups` (bucket lock on prefixes `data/` and `snapshots/`, 30 days), `qd-anchors` (bucket lock on
  the whole bucket, 400 days).
- One API token per bucket (Object Read & Write, that bucket only) → Secret Manager `qd-host-r2-backup-*`,
  `qd-host-r2-anchor-*`; the endpoint `https://<ACCOUNT_ID>.r2.cloudflarestorage.com` → `qd-host-r2-endpoint`;
  `s3:https://<ACCOUNT_ID>.r2.cloudflarestorage.com/qd-backups` → `qd-host-restic-repository`; a long random
  restic password → `qd-host-restic-password` **and the owner's password manager**.
- Initialise once on the host: `sudo bash -c '. /usr/local/sbin/qd-lib.sh; qd_restic_env; restic init'`.
- Pruning is not done on the host (the lock would refuse it anyway): monthly, from the owner's machine,
  `restic forget --keep-within 60d --prune`; "unable to remove" for locked objects is expected.

## Restore (owner)

All restores go to a temp directory first; nothing is restored over a live journal.

```bash
sudo bash -c '. /usr/local/sbin/qd-lib.sh; qd_restic_env; restic snapshots --host quantdesk-host'
sudo bash -c '. /usr/local/sbin/qd-lib.sh; qd_restic_env; restic restore <SNAPSHOT_ID> --target /var/tmp/qd-restore'
```

**Rebuilt host** (gcp/project-bootstrap.md "Rebuild"): before `qd-install-units` starts anything, restore
`/srv/quantdesk/<app>` from the latest `files` snapshot (`--target /` with `--include /srv/quantdesk`), check each
journal's chain with core's verifier, then restore the database:
```bash
sudo bash -c '. /usr/local/sbin/qd-lib.sh; qd_restic_env; restic dump --tag pg latest postgres/quantdesk.dump' > /var/tmp/quantdesk.dump
sudo docker exec -i $(sudo docker compose -p qd-platform ps -q postgres) pg_restore -U qd_admin -d quantdesk --clean --if-exists < /var/tmp/quantdesk.dump
```
The read model can also be rebuilt from the journals (they are the truth; Postgres is only a read model).

**A journal that is not a prefix of its backup** (restore test failure) or that contradicts an anchor means
history was rewritten: stop, keep everything as it is, compare the live file, the snapshots and the anchors, and
treat it as an incident ([incident.md](incident.md)) before the next arming.
