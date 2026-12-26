# Weekly review (owner)

Once a week, outside a session (Saturday or Sunday, or a weekday after 20:00 New York), disarmed. About 30 minutes.
Everything here reads; nothing deploys, rotates or restarts. A finding becomes a pull request, a dated row in the
places named below, or an entry in the phase record, never a change made by hand on the host.

Keep the result in the owner's own notes: the date, each box, and what was found. Never a secret value, a host
address or an account number.

## 1. Pages and incidents of the week

- [ ] Every URGENT page of the week has a write-up ([incident-writeup.md](incident-writeup.md)) or a line saying why
      none was needed.
- [ ] Every page received is in [alert-tiers.md](alert-tiers.md) with the tier it arrived at. A page that is not, or
      that arrived at another tier, is a pull request to that table (and to [incident.md](incident.md) if URGENT).
- [ ] The deploy record: `tail -n 50 /srv/quantdesk/deploy/deploys.jsonl` on the host. Every `window-override` and
      `allow-non-main` line is explained in a write-up.
- [ ] healthchecks.io: no check paused except `qd-drill`; no check left failing.

## 2. Images and dependencies (CVE review)

CI scans each image when it is built (Trivy, HIGH and CRITICAL, in each app's `ci.yml`), and this repository's
`make ci` scans its own files. A vulnerability published after the build is seen only by scanning again, so this
step scans what the host runs now.

- [ ] On the host: `sudo qd-status`, and write down the RUNNING digest of each deployed app.
- [ ] On the Mac (never on the host), for each of those digests, with the Trivy image pinned in `Makefile`
      (`TRIVY_IMAGE`):
      ```bash
      docker run --rm "$TRIVY_IMAGE" image --severity HIGH,CRITICAL --ignore-unfixed \
        ghcr.io/algorythmos-ai/quantdesk-<app>@sha256:<digest>
      ```
      These commands are a starting point, not yet run against the host's digests: Trivy in a container does not
      use the Mac's `docker login`, so while the packages are private it needs registry credentials of its own
      (read-only, never on a command line). Record in the owner's notes what worked the first time.
- [ ] The same for the three third-party images, by the digests pinned in `compose/qd-platform.yaml` (postgres,
      cloudflared, squid).
- [ ] Each app's locked dependencies, from a clean clone of its `integration`:
      `docker run --rm -v "$PWD:/src:ro" "$TRIVY_IMAGE" fs --scanners vuln --severity HIGH,CRITICAL /src`
      (it reads `requirements*.txt` and `package-lock.json`).
- [ ] Every consumer of quantdesk-core pins the same core commit (`core.pin` or `CORE_SHA`), and it is core's
      current release.
- [ ] Docker on the host: Docker's packages are held back from the automatic security updates
      (`gcp/vm/cloud-init.yaml`), so read Docker's release notes for a security release since the last review.
- [ ] The host's own security updates ran on Saturday: `journalctl -u apt-daily-upgrade --since '8 days ago'`.

For each HIGH or CRITICAL finding with a fix: a pull request in the owning repository (a lock bump, a base image
digest), released and deployed the normal way, outside the window and disarmed. A finding with no fix yet: a line in
the owner's notes with its id, the image, and the date to look again. Nothing is patched in a running container.

## 3. Secret rotation dates

Names only; the values are in Secret Manager and the owner's password manager. The schedule is in
[secret-rotation.md](secret-rotation.md), and its "Due dates" table holds the issue and renew-by dates. Each week:

- [ ] Read the "Due dates" table. Anything due within 30 days goes on the calendar now, with the steps of
      [secret-rotation.md](secret-rotation.md), "How a rotation works".
- [ ] Every name below has a row in "Due dates" (an issue date, or "not yet issued"). A name without one is a pull
      request that adds it, with the date only. A name whose rule says "no rule recorded" needs the owner's rule in
      [secret-rotation.md](secret-rotation.md) first.

| Secret Manager name | Rule ([secret-rotation.md](secret-rotation.md)) |
|---|---|
| `qd-host-ghcr-read-token` | before GitHub expires it |
| `qd-execution-alpaca-live-key-id`, `qd-execution-alpaca-live-secret-key` | every 90 days, from go-live |
| `qd-market-data-alpaca-key-id`, `qd-market-data-alpaca-secret-key` | never while lent ([shared-login.md](shared-login.md)) |
| `qd-cloudflared-tunnel-token` | yearly |
| `qd-market-data-r2-key-id`, `qd-market-data-r2-secret-key`, the `qd-host-r2-*` names | yearly |
| `qd-r2-account-id` | no rule recorded (an id, not a credential) |
| `qd-db-admin-password`, `qd-db-api-password`, `qd-db-execution-password` | yearly |
| `qd-execution-publish-key`, `qd-execution-auto-arm-key`, `qd-market-data-publish-key`, `qd-gap-hunter-publish-key`, `qd-options-clone-publish-key`, `qd-console-key`, `qd-execution-engine-keys`, `qd-api-ingest-keys` | yearly |
| `qd-api-totp-secret` | no rule recorded |
| `qd-hc-ping-key`, `qd-telegram-bot-token`, `qd-telegram-chat-id` | when exposed |
| the remaining `qd-host-*` names (the restic repository and password, the R2 endpoint) | no rule recorded |

- [ ] The Alpaca live key's 90-day date is on the calendar from the day it was issued.
- [ ] Nothing in the week's logs, pages, issues or pull requests carried a value (a page or log line with a token
      shape is an exposure: [secret-rotation.md](secret-rotation.md), "Suspected exposure").

## 4. Drills that come due

- [ ] [rollback-drill.md](rollback-drill.md) after any change to `qd-deploy`, `qd-rollback` or `qd-lib.sh` that
      reached the host this week.
- [ ] One page of each tier received in the last month ([alert-tiers.md](alert-tiers.md), "Checking the tiers reach the
      phone"); if not, raise one now.
- [ ] `qd-restore-test` passed on Saturday (its healthchecks.io check is green).
