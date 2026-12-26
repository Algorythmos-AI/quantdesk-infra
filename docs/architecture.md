# QuantDesk architecture

The blueprint of the live desk, condensed from the approved plan (revision 4, 2026-11-29, sections 1 to 11) and
made concrete for the host this repository builds. Where this file and a running host disagree, the host is
wrong: change it through this repository.

This repository is proprietary (see LICENSE). Its visibility is the owner's decision: it is temporarily public while
the desk is built, so nothing PRIVATE or RESTRICTED (host details, account facts, balances, key ids, course-derived
text) may be committed. Host details in `docs/` are placeholders: `<VM_NAME>` for the VM, `<ZONE>` and `<REGION>`
for its location, and `<app address>` for a container's fixed address on its Docker network (ports are kept). The
values are in the owner's notes. No account number, key, token or password appears here or anywhere in the
repository: secrets are names only ([secrets.md](secrets.md)).

## 1. What QuantDesk is, and what it is not

- **A live-money desk on Alpaca.** It trades only the login's one live account. The paper accounts of the paper
  production are never touched, and their ids are on a denylist in execution.
- **No dummies.** Nothing that runs has a shadow mode, paper profile, simulator, fixture switch or dry-run flag.
  Test doubles live only under `tests/` (here: `tests/stubs/`), and the app images are checked to contain none.
- **`trading-lab-research` stays the lab.** It is paper-only and unchanged by this work. Lessons and experiments
  are proposed there and run there by the owner. QuantDesk shares only the Alpaca login (rate limits, and one
  paper key pair used for market data only), the cloud routines' additive second send target, and read-only
  access to production's backups.
- **Separation of duties (D-030).** The owner alone opens and funds the account, holds and enters every key,
  sets every dollar limit and arms every session. Agents build; they never see a key, reach the host or the GCP
  project, arm trading or place an order.

**Honest limits.** No strategy has yet passed its pre-registered gates; the platform being professional does not
make a strategy profitable. No system is provably bug-free: what is built here makes defects rare, caught early
and bounded in cost (section 9). The gateway first meets a real broker with real money on day one, at 1 share or
1 contract, under owner-set dollar limits.

## 2. Repositories

| Repo | Owns |
|---|---|
| `quantdesk-core` | Safety and arming checks, types, ids, the hash-chained ledger, the NY clock and broker-checked calendar, config, alert and healthcheck clients, `contracts/` (JSON Schemas, the source of truth). Pinned by hash in every consumer. |
| `quantdesk-execution` | The only holder of the live trading key. Order gateway and OMS (section 4). One writer per account. |
| `quantdesk-market-data` | The only holder of the data credentials and of the login's two streams (SIP, OPRA); REST, halts and LULD, calendar, quality checks, the rate budget. |
| `quantdesk-gap-hunter`, `quantdesk-options-clone` | Decision logic only, **jobs-only** (each run is a timer-started job that exits). They emit intents; they hold no credential but their own signing key. |
| `quantdesk-research` | Golden replays, TCA, P&L attribution, live-vs-paper drift, the `QD-` registry and the evidence gates. RESTRICTED. Never places orders. |
| `quantdesk-api` | FastAPI control plane: ingest (including the routines' second target), the Postgres read model, SSE, owner controls with an audit log, health aggregation. |
| `quantdesk-console` | The Next.js live desk (section 7). |
| `quantdesk-infra` | This repository: compose projects, host bootstrap, the egress proxy, deploy and rollback, backups, monitoring, runbooks, this blueprint. |

## 3. The host

| | |
|---|---|
| Name | `<VM_NAME>`, in a GCP project of its own that only the owner can reach ([../gcp/project-bootstrap.md](../gcp/project-bootstrap.md)) |
| Machine | e2-standard-4 (4 vCPU, 16 GB) since 2026-12-10, resized from the e2-standard-2 (2 vCPU, 8 GB) it started on, after the P2 sessions measured market-data at one full core and the host at load ~2; `<ZONE>` |
| Disk | 60 GB pd-balanced boot disk, daily snapshot schedule `qd-daily` (14 days) |
| OS | Ubuntu 24.04 LTS, shielded VM (secure boot, vTPM, integrity monitoring), `TZ=UTC` |
| Inbound | none: SSH only through IAP (35.235.240.0/20), OS Login; the console only through the Cloudflare Tunnel (outbound) |
| Cloud identity | one dedicated service account, `qd-host-secrets`, with `secretmanager.secretAccessor` on each named secret and nothing else (while the owner has the host report on, also `storage.objectCreator` on its one bucket: [runbooks/host-report.md](runbooks/host-report.md)); no default service account |
| Time | chrony from the metadata server's NTP; `qd-clock-check` pages over 100 ms; execution disarms at 2 s |
| Memory | zram swap (RAM only), so tmpfs secrets never reach the disk; `quantdesk.slice` caps every container and job at 13 GB in all (MemoryHigh 12 GB) |
| Updates | security only, Saturdays, never an automatic reboot; Docker and cloudflared pinned and held |

First boot is `gcp/vm/cloud-init.yaml`. It leaves **Docker stopped**: Docker starts only after the owner runs
`sudo qd-install-units`, which installs the firewall first and makes `docker.service` require it. Every run
restarts Docker and every container (market-data streams drop), so it is refused inside the deploy window
(Mon-Fri 04:00-20:00 New York).

### Users and uids (a contract with every Dockerfile)

| Who | uid:gid | Where |
|---|---|---|
| `qd` | (host user) | operator account, member of `docker`. **The docker group is root-equivalent**: a container started with host networking or the Docker socket bypasses every rule below. Only the owner logs in as `qd` or root. CI refuses any compose file with `network_mode: host`, `privileged`, added capabilities or a Docker socket mount. |
| `qd-secrets` | (host system user) | the only non-root uid allowed to the metadata server; runs the Secret Manager reads |
| postgres | 70:70 | the image's own user (alpine) |
| egress-proxy | 13:13 | the image's `proxy` user |
| cloudflared | 65532:65532 | the image's `nonroot` |
| api | 10010:10010 | |
| console | 10011:10011 | |
| execution | 10020:10020 | |
| market-data | 10021:10021 | |
| gap-hunter | 10030:10030 | |
| options-clone | 10031:10031 | |
| research | 10040:10040 | |

Compose runs each container as that uid (`user:`), so an image's own `USER` is overridden. Each app's state lives
in `/srv/quantdesk/<app>` (mounted at `/data`), owned by its uid, created at first boot.

## 4. Runtime: one compose project per app

```
 Cloudflare Access ─ Tunnel (outbound, TCP 7844) ─ cloudflared ─ console ─ api ─ postgres (read model only)
 gap-hunter ─┐ intents (deterministic ids)              ┌─ egress-proxy ─ api.alpaca.markets (trading, trade_updates)
 options-clone ┴──────────► execution ──────────────────┘
        ▲ bars / quotes / halts / LULD      ▲ account, positions, fills
 market-data ─ egress-proxy ─ data.alpaca.markets, stream.data.alpaca.markets (the data-only key pair)
 cloud routines ─(2nd target, through the tunnel)─► api       research (batch jobs, no network) ─ /data only
```

| Project | Services | Deployed by | Refused in the deploy window |
|---|---|---|---|
| `qd-platform` | postgres, api (+ `job`), console, cloudflared, egress-proxy | `qd-deploy api|console <digest>`; `qd-deploy base` for the three infra-owned images, pinned by digest in the compose file | base and api: yes; console: no |
| `qd-execution` | execution | `qd-deploy execution <digest>` | yes |
| `qd-market-data` | market-data (+ `job`) | `qd-deploy market-data <digest>` | yes |
| `qd-gap-hunter` | `job` only (premarket, session) | `qd-deploy gap-hunter <digest>`: pull, pin and one start check; the next job uses it | refused while one of its jobs runs |
| `qd-options-clone` | `job` only (radar-select, pipeline checks, session, review) | `qd-deploy options-clone <digest>`: pull, pin and one start check | refused while one of its jobs runs |
| `qd-research` | `job` only, `network_mode: none` | `qd-deploy research <digest>` | no |

Every service, without exception (checked by `ci/check-compose-hardening.py`):
`cgroup_parent: quantdesk.slice`; `read_only: true` with explicit tmpfs; `cap_drop: [ALL]`; `no-new-privileges`;
a fixed non-root `user`; memory, CPU and pids limits; `logging: local` with rotation (10 MB × 5); a healthcheck
(the image's own `HEALTHCHECK` test for the app images, explicit for the infra images); no published port; secrets
as file mounts only (`/run/secrets/<name>`); long-running services `restart: unless-stopped`. The `job` services
sit behind the `jobs` profile, so `up` never starts them; their memory limit is the job's `memory_max`. So does
execution's one-shot `auto-arm`, which only `qd-auto-arm` starts.

### Networks

`qd-networks` creates three bridges with fixed subnets (squid.conf and the firewall name source addresses):

| Network | Subnet | Internal | Members (address) |
|---|---|---|---|
| `qd-internal` | `<qd-internal subnet>` | yes | fixed addresses: egress-proxy, postgres, api, console, cloudflared, api job, execution, market-data, market-data job, execution job, execution's `auto-arm` (in no proxy rule) |
| `qd-engines` | `<qd-engines subnet>` | yes | fixed addresses: api, execution, market-data; engine jobs and execution's job take any free address |
| `qd-egress` | `<qd-egress subnet>` | no | fixed addresses: egress-proxy, cloudflared |

The plan's two internal networks cannot let anything out, so the proxy needs a third, routed network; only the
proxy and cloudflared join it. **The engines are on `qd-engines` only: they have no route to the internet and
cannot reach the proxy.** Two jobs of the same app cannot run at once where a job has a fixed address (the second
fails to start and pages).

### Egress

- **The proxy** (Squid, `egress-proxy/squid.conf`) is the only way out for every container but cloudflared. It
  tells clients apart by source address (no container has `NET_RAW` or `NET_ADMIN`, so none can forge one), allows
  only `CONNECT` to port 443 by exact host name, and denies and logs everything else:

  | Client | Allowed |
  |---|---|
  | execution (and its job) | `api.alpaca.markets` (REST and the trade_updates stream); `paper-api.alpaca.markets` (D-032: during the paper period only, removed at the swap to live); `api.telegram.org`, `api.pushover.net`, `hc-ping.com` |
  | market-data (and its job) | `data.alpaca.markets`, `stream.data.alpaca.markets`; `<account>.r2.cloudflarestorage.com` (the tape); `api.telegram.org`, `api.pushover.net`, `hc-ping.com` |
  | research | nothing: it has no network |
  | api (and its job) | `api.telegram.org`, `api.pushover.net`, `hc-ping.com` (its own pages and the engines' relayed ones); `<team>.cloudflareaccess.com` (the Access JWKS) |
  | cloudflared | `api.cloudflare.com` (update checks; it runs with `--no-autoupdate`) |
  | anyone else | nothing |

  `make proxy-test` runs the shipped squid.conf with clients at the real source addresses and proves that
  market-data cannot reach the trading host, with positive controls (execution can), an IP literal, a non-443
  port and plain HTTP all denied, no route round the proxy, and the denial logged. On the host,
  `sudo qd-proxy-check` repeats the trading and data lines against the real network before market-data and execution
  are deployed. `make proxy-test` also proves that every paging source (api, execution, market-data and their job
  containers) reaches the three paging hosts and no Pushover host but `api.pushover.net`, and that an unknown
  container reaches none of them; the host check does not repeat that. `api.pushover.net` is on the list for the
  second paging channel (owner decision D-031); nothing sends to it until the apps and the host carry that change.
- **cloudflared's tunnel** does not go through an HTTP proxy. `qd-firewall` lets cloudflared's address leave only
  to Cloudflare's published tunnel ranges (198.41.192.0/24, 198.41.200.0/24) on TCP 7844 (`--protocol http2`).
- **`qd-firewall`** (systemd `qd-firewall.service`, before Docker and again after every Docker start) owns two
  chains and touches none of Docker's. `QD-CONTAINERS`, jumped to from `DOCKER-USER`: the metadata server
  (169.254.169.254) is dropped and logged for every container, **with no exception** (the secrets agent is not a
  container), except DNS on port 53 for the proxy and cloudflared, because on GCE that address is also the resolver; from `qd-egress` only the two flows above. `QD-HOST`, from `OUTPUT`: the metadata server's HTTP port
  is open to root (the guest agent) and `qd-secrets` only. The rules persist by being re-applied by the unit, never
  by `iptables-save`, which would also save Docker's dynamic chains.
- **Host processes** (backup, anchor, paging, deploy pulls) are not behind the proxy; they run as root from
  units in this repository.

## 5. Contracts this repository fixes for the app repositories

| What | Contract |
|---|---|
| Image | `ghcr.io/algorythmos-ai/quantdesk-<app>`, deployed by digest; the tag `main` is the released build, and `qd-deploy-notify` orders it against the host's image by the `created` time in the image config |
| User | the uid in the table above |
| Health | the image's `HEALTHCHECK`; `qd-deploy` waits for it (`docker compose up --wait`) and rolls back if it fails |
| State | `/data` (= `/srv/quantdesk/<app>`); journals are append-only `*.jsonl` files under it (anchored and backed up) |
| Kill files | core's kill module (`quantdesk_core.kill`): `QD_CONTROL_DIR=/control` (= `/srv/quantdesk/control`, owned 10010:10020, mode 0775); `/control/ROOT` covers every engine, `/control/<engine>` one engine; each is a `quantdesk/control@1` record of `type: kill` with `state` 1, 2 or 3. Read-write for the api (owner controls) and execution (its own kill writer, e.g. a lost engine heartbeat); read-only for market-data and the engines (research does not mount it). An unreadable file, or a missing folder, counts as state 1. Host fallback: `sudo qd-kill 1|2|3`; `qd-kill clear` keeps the cleared record in `/srv/quantdesk/control-audit`, never in the kill folder. Core's clients reach the proxy by name, `QD_PROXY_URL=http://egress-proxy:3128` (core refuses numeric proxy hosts); `HTTPS_PROXY` stays numeric for other libraries |
| Account policy | `/data/policy/accounts.json` in execution (= `/srv/quantdesk/policy/accounts.json`, read-only mount; owner-written, root:10020 0640, never in this repository). Shape (core's `AccountPolicy.from_file`): exactly `{"allow": {"<account_ref>": "<ACCOUNT_NUMBER>"}, "deny": ["<ACCOUNT_NUMBER>", ...]}`: `allow` maps the arming record's `account_ref` to the one live account; `deny` lists the paper production's accounts. Missing, unreadable, a number both allowed and denied, or one account under two refs: execution refuses to arm |
| Engine API | execution on `http://execution:8000` over qd-engines (quantdesk-execution `docs/engine-api.md`): `POST /v1/intents`, `POST /v1/heartbeat` (at least every 10 s; 30 s of silence → kill 1 for that engine), `GET /v1/intents/{id}`, `GET /v1/state/{engine}`, `GET /v1/reconcile/{engine}`; HMAC with the engine's own `qd_publish_key`, verified against execution's `qd_engine_keys`. Execution listens on :8000 on both of its networks |
| Env names | execution reads `QD_DATA` (/data) and `QD_CONTROL` (/control); its policy path stays at the default `<QD_DATA>/policy/accounts.json`. The api reads `QD_CONTROL_DIR`. gap-hunter reads `QD_ALERT_RELAY_URL` and `QD_GAP_HUNTER_CONFIG`; options-clone takes its relay URL from its own config. Names nobody reads are not set |
| Quiet hours | `/srv/quantdesk/owner/quiet-hours.env` (root, 0644), one line `QD_QUIET_HOURS=HH:MM-HH:MM Area/City`, read by the host at every page and given as an environment file (not required) to every service that pages: execution, api, market-data and their `job` services. Missing = every page rings; a line that is not exactly this rings on the host, and what it does to the apps, and to a deploy, is in the runbook ([runbooks/quiet-hours.md](runbooks/quiet-hours.md)) |
| Gap Hunter owner files | `/srv/quantdesk/owner/gap-hunter` (root:10030, 0750) mounted read-only at `/data/owner`: `overlay.yaml` (named by `QD_GAP_HUNTER_CONFIG`; may set only `decision_record` and `paths.{catalyst_rules,shares_file,entries_off_file}`), `shares_outstanding.json` (`{"SYMBOL": shares}`), `catalyst_rules.yaml` (the owner's phrase list, RESTRICTED, never committed). The engine's own state stays in `/data/gap_hunter` (read-write), so the overlay points the two owner files at `/data/owner/...`. An empty `decision_record` means no entries, exits only |
| Journal init | each journal is created once before first use (core's `ledger.create`; an append refuses a missing file): execution `init`, gap-hunter `init-journal`, options-clone `init-journal`, run as one-off jobs (owner-p1-checklist.md) |
| Relays to market-data | **execution** serves `GET /calendar?start&end`, `GET /clock`, `GET /option/contracts/<root>` and `GET /assets` on :8000 (read-only relays of the live trading API; no key leaves it). **market-data** reads them over qd-internal: `QD_MD_CALENDAR_URL=http://execution:8000/calendar`, `QD_MD_CONTRACTS_URL=http://execution:8000/option/contracts/{root}` (a template; `{root}` is literal), `QD_MD_ASSETS_URL=http://execution:8000/assets`, `QD_MD_CALENDAR_INTERNAL_HOSTS=execution`. It never reaches the trading host. No weekday fallback anywhere |
| Alerts from the engines | the engines have no egress: they POST to `http://api:8000/internal/alerts` on `qd-engines` (`QD_ALERT_RELAY_URL`); api validates the body with core's sanitiser and forwards to Telegram. execution, market-data and api page Telegram and ping healthchecks directly through the proxy ([runbooks/telegram-paging.md](runbooks/telegram-paging.md)) |
| api config | `/data/config` (= `/srv/quantdesk/api/config`): `api.json`, `scopes.json` (examples in quantdesk-api `config/`) and the Access JWKS file, which the api's hourly `jwks` job refreshes (its proxy allowlist includes `<team>.cloudflareaccess.com`) |
| api desk reads | `GET /readiness` serves the owner's `/data/config/readiness.json` (`QD_API_READINESS`; absent = 404 `NO_READINESS`); `GET /calendar` relays market-data's `/calendar` over qd-internal (`QD_API_CALENDAR_URL=http://market-data:8081/calendar`, plain http, no credential, no proxy; market-data's 503 passed through); `GET /deliveries` and `GET /decisions` read the api's own tables. The console key needs the read scopes `readiness`, `calendar`, `deliveries`, `decisions` in `scopes.json` ([runbooks/desk-feed.md](runbooks/desk-feed.md)) |
| api database | role `qd_api` owns schema `readmodel` and may create tables in `public` (it migrates on `serve`). There is no research role: research reads no database |
| Armed marker | execution writes `/data/armed` (= `/srv/quantdesk/execution/armed`) while a session is armed and removes it on disarm; every deploy and unit install refuses while it exists |
| Secrets | files under `/run/secrets/`, names as in [secrets.md](secrets.md); read at start (a rotation needs a restart) |
| Egress | `HTTPS_PROXY=http://<egress-proxy address>:3128` is set for the clients that have an allowlist; streams must use it too |
| Jobs | `jobs.yaml` per [../jobs.schema.json](../jobs.schema.json) (`jobs:` list of `name`, `calendar` (New York, no zone), `project`, `service`, `timeout_s`, `memory_max`, optional `args`, `description`), vendored here as `jobs/<app>.yaml` by pull request and rendered by `qd-render-units`. A unit's extra rules (a dead-man ping, a restart, an ExecCondition) are the renderer's constants, never jobs.yaml fields: execution's `arm-window-check` and options-clone's `pipeline-check-pre-open` are skipped (not failed, so not paged) only when `qd-session-today` prints `closed`: market-data's calendar has no session today and sessions before and after it. Any error, or a missing helper, runs the check |
| Ports | api 8000, execution 8000, market-data 8081 (its `docs/api.md`), console 3000, inside the networks only (nothing is published on the host). Checked across projects: market-data reaches `execution:8000` on qd-internal; an engine reaches `api:8000` and `execution:8000` on qd-engines and cannot reach a qd-internal address |

## 6. The execution gateway (owned by quantdesk-execution; summary)

- **Arming:** off unless the owner arms one session. The record holds the account number, environment, per-engine
  dollar budgets, per-trade and per-day limits and an expiry at the session's end, and is re-checked before every
  order. A latch, a journal failure, a reconcile mismatch, clock skew over 2 s, lost data entitlement or a
  contract-hash mismatch disarms. Disarmed means close and cancel only. The live flag parses fail-closed.
- **Order lifecycle:** intent `qd-<engine>-<date>-<hash>` → fsynced outbox → send → raw response journaled →
  trade_updates stream plus polling resolve it. A 404 after a timeout stays pending until settled (C1). Duplicate
  ids have their terms compared (H3). Reads retry with bounds; sends never retry.
- **Always protected at the broker:** stock entries as OTO with a stop leg; a partial fill cancels the remainder,
  waits for the confirmation, then rests a standalone stop under a timer (H1). Options get a resting single-leg
  stop, verified every poll and re-rested (#716); if it cannot rest, page and close. Unknown positions are never
  adopted (C5).
- **Money:** size is the least of the engine budget, equity × a fraction and buying power, read fresh (C6). Dollar
  latches per trade, day and week; account caps, concentration, a correlated-loss stop, an order-rate limit and a
  price collar.
- **Kill states (C4):** 1 no entries; 2 cancel all working orders; 3 flatten (cancel, confirm, collared marketable
  limits; a market order only as a last resort and never into a halt). The root kill covers every engine; caps
  never block exits. Intraday only: flat by the close minus 10 minutes.
- **Market structure:** SIP and OPRA only, named explicitly; blocking quote-age, spread and collar checks; halts,
  LULD and market-wide breakers (kill 1); expiry-day rules; the calendar checked against the broker.
- **Evidence and leases:** every intent, request, response, fill, arm, disarm and kill is a chained journal line;
  if it cannot be written, entries stop (H4). One lease per account in Postgres with a fencing token (H2).

## 7. Market data and the shared login

QuantDesk takes the login's one SIP and one OPRA stream (production uses none; if production ever adds one they
collide). The REST budget starts at 1,000 calls a minute (10% of the login) because production treats a 429 as a
final refusal; any 429 halves it and pages. Details and the rules for the lent key pair:
[runbooks/shared-login.md](runbooks/shared-login.md).

## 8. Deploys and change control

- **Pull-based.** `sudo qd-deploy <app> sha256:<digest>` pulls `ghcr.io/algorythmos-ai/quantdesk-<app>@<digest>`,
  writes `releases/<app>.env` (the previous file kept as `.previous`), runs `docker compose up -d --wait`, checks
  the running image, and **rolls back by itself** to the previous digest if the health check fails, then pages.
  A jobs-only app has no service to wait for: its `job` service is started once on the new image with `--help` and
  must exit 0 within 60 seconds (the start check: the image is pulled and a container of it starts with its mounts
  and secrets; it does not run a job), with the same rollback. With nothing to roll back to, it stops the service
  (a jobs-only app is left without a release, so its jobs refuse to start) and pages. Every outcome is a JSON record in `/srv/quantdesk/deploy/` and a line in `deploys.jsonl`.
- **The digest is the release.** `qd-deploy` asks the registry which digest the app's `:main` tag names and refuses
  any other, and refuses when it cannot ask or the app has no `:main` image yet. `--allow-non-main` is the owner's
  explicit word for another build (an `integration` build, an older release); it is written to the deploy record.
  `sudo qd-main-digest <app>` (read-only) prints that same `:main` digest, and on stderr the commit whose commit tag
  names it, so the owner can read it on any day, not only from `qd-deploy-notify`'s weekday notice.
- **Refusals:** any app while the armed marker exists; the jobs-only engines while one of their jobs runs;
  execution, market-data, api and `base` inside the deploy window and in the 15 minutes before it opens (Mon–Fri 04:00–20:00 New York, one constant in
  `bin/qd-lib.sh`; holidays count as window days; an unreadable clock counts as inside); a second deploy while one
  runs. The api is in the list because market-data posts its heartbeat to it every minute of the window. console
  and research are not gated.
- **The emergency override.** `--override-window <REASON_CODE>` on `qd-deploy`, `qd-rollback` and
  `qd-install-units` opens the window for that one command. It prints that it did, writes a `window-override` line
  with the reason to the deploy record, and pages the owner. It never overrides the armed marker, a running job or
  the deploy lock.
- `sudo qd-rollback <app>` swaps the two release files through the same gates. `sudo qd-status` shows it all.
- `qd-deploy-notify` (weekdays 17:15 New York) tells the owner when a release is waiting. For each app the host has
  deployed it reads the digest of the `:main` image (the released build) and, when that differs from the host's,
  orders the two images by build time (the `created` field of each image config, read from GHCR). A silent INFO page
  naming the `qd-deploy` command goes out only when main's image was built after the one the host runs. No `:main`
  tag yet (no release of that app), the host on the release, or the host on a later build (an `integration` build
  under the release flow, as every deploy before an app's first release is) are quiet, with a log line; what the
  registry cannot answer is skipped, never paged. **Nothing deploys automatically.** Changes to core and execution
  need two independent reviews and the owner's merge.
- Units and helpers change only by `sudo qd-install-units` from the infra checkout, disarmed and outside the deploy
  window: it restarts Docker and every container (market-data's streams drop), so it refuses Mon–Fri 04:00–20:00
  New York like a deploy of base.

## 9. State, backups and evidence

- Journals are append-only, fsynced and hash-chained, under `/srv/quantdesk/<app>`. Postgres is only a read model.
- **Nightly 19:30 New York** (`qd-backup`): restic snapshot of `/srv/quantdesk` (postgres's live directory
  excluded) and a `pg_dump` streamed into the same repository, on the QuantDesk R2 bucket `qd-backups`.
- **Saturday 12:00** (`qd-restore-test`): `restic check` (5% of the data read), a restore of the latest snapshot in
  which every journal must be a byte-for-byte prefix of the live file, and `pg_restore --list` of the latest dump.
- **Every 15 minutes in session** (`qd-anchor`): the digest of every journal (lines, bytes, sha256, last-line
  sha256) to a new write-once object in `qd-anchors` (`If-None-Match: *` plus the bucket's retention lock).
- **End of day:** the broker reconciliation (execution's job) compares the journal with Alpaca's activities and
  fills; any difference pages and blocks the next arming.

## 10. Secrets

GCP Secret Manager, written only by the owner. `qd-render-secrets` (root; network reads as `qd-secrets` with the
VM's scoped identity) renders each app's secrets to `/run/quantdesk/secrets/<app>/<name>`, 0400 and owned by the
app's uid, on tmpfs, at boot and every 15 minutes; a failed read changes nothing. The live key is rendered only for
execution; the market-data pair only for market-data (CI enforces both). Every credential is new; production's are
never reused. Which app gets which secret: [secrets.md](secrets.md). Rotation: [runbooks/secret-rotation.md](runbooks/secret-rotation.md).

## 11. Monitoring and SLOs

- Container healthchecks; the api's aggregated `/health`.
- **Off-host dead-man checks** on healthchecks.io ([../monitoring/healthchecks.md](../monitoring/healthchecks.md)):
  the gateway going silent pages within 2 minutes.
- `qd-alert@` pages on any unit failure (once an hour per unit), with fixed words: never a host name, symbol,
  price or account number (pages leave the host for Telegram).
- SLOs, each paging ([../monitoring/slos.md](../monitoring/slos.md)): decision-to-order p99 under 1 s; data
  freshness under 2 s; reconcile mismatches 0; journal write failures 0.

## 12. Phases (from the plan)

| Phase | Work | Acceptance |
|---|---|---|
| P0 Foundation | 9 repos, foundation PRs, core and execution v0.1 | CI green; a named test per C/H/M item and PR rule; images without test doubles; compose up on a laptop |
| P1 Platform | Owner: project, VM, Docker, Secret Manager, tunnel and Access, R2, healthchecks, GHCR, chrony. api, console, postgres and the proxy live | console behind Access; restore test passes; the dead-man page fires; the proxy blocks the trading host from market-data. Steps: [runbooks/owner-p1-checklist.md](runbooks/owner-p1-checklist.md) |
| P2 Market data | streams, REST, quality checks, recorder | 5 sessions with entitlement verified, completeness at least production's, no 429 in production's logs |
| P3 Engines and gateway | port both engines, finish execution, golden replays, chaos tests | decision parity, mutation ≥ 80% on execution, every chaos test, two adversarial reviews |
| P4 Owner-run paper experiments | in `trading-lab-research` | each has a written result |
| P5 Go-live (owner) | day one: one engine, 1 share or 1 contract, one session | [runbooks/go-live-checklist.md](runbooks/go-live-checklist.md), then 10 clean sessions |
| P6 Scale-up (owner) | owner-set steps after a written review | a pre-registered evidence gate per step |

## 13. Gaps that remain (named, not solved)

- **One person on call.** Broker-side stops, intraday only, and the Alpaca-app runbook; a trusted second contact
  with app access is recommended (owner's call).
- **One broker, one host.** Flat every night; the host is rebuilt from this repository.
- **Thin strategy evidence.** Scale by pre-registered gates, never by feel.
- **No independent risk function.** Hard limits that only a written change can raise.
- **No smart routing or algos.** Acceptable at small size; revisit if TCA shows impact.
- **The docker group is root.** See "Users and uids"; mitigated by who can log in, not by a technical control.
