# P0 stack run: images build, `docker compose up` on a laptop

Date: 2026-11-29, about 11:47 to 12:20 Sydney time. Docker ran under colima 4 CPU / 6 GB / vz / virtiofs, aarch64, so every image is linux/arm64.
Mode: real builds and a real compose bring-up. Nothing was simulated.

## Verdict

**P0 "images build and compose up works on a laptop" is NOT met as shipped.**

- **What passes as shipped.** All 8 images build (api only with a laptop workaround, see D2). Every image check passes. The proxy allowlist holds. postgres, the proxy, api and console come up healthy. The console renders `/` against the api. Engines are isolated as designed.
- **Blocker, D1.** Every `QD_PROXY_URL` in the compose files is an IP literal (`http://<egress-proxy address>:3128`), and core refuses it. As a result execution and market-data crash-loop at start (`ValueError: not an internal service name`).
- **With workaround W1** (`QD_PROXY_URL=http://egress-proxy:3128`), both services start and settle into their unarmed / refuse-to-serve states.

## What was tested

Builds used `git archive` exports of each clone's committed HEAD, never a working tree. Core came from `git -C quantdesk-core archive 20e56707` (= CORE_SHA). Nothing was written into any clone.

**Moving target.** Other sessions committed to these repos during the run, so it happened twice:

- **Run 1** (discarded after the first defect): execution a649ea3, market-data 1cb606f, gap-hunter 744fec6, options-clone 59abba5, research d2169be, api db78e8c, console 6bfd1fd, infra f6280fd. It hit the same D1 crash.
- **Run 2** (everything below): core 20e56707, execution 62d565f, market-data 36c84f7, gap-hunter dd021bf, options-clone 157bdd4, research 832853d, api 648bb96, console 6bfd1fd, infra 9f161f2.

When the run ended, options-clone (387964b), api (f2a0fee) and infra (f977e7e) had moved on again. core and execution had uncommitted edits by another session; core touched `config.py`, which may be the D1 fix. None of that is tested here.

**Laptop environment notes (not repo defects):**
- The Mac's docker CLI has no buildx plugin, so `--progress=plain` and `--build-context` are unavailable on the host. Builds ran with `colima ssh -- docker buildx build --load` (buildx v0.34.1 in the VM).
- Colima was stopped by a SIGINT at 12:04:23 from an unknown source, in the middle of bring-up. I restarted it and restarted the run from postgres.
- `tests/proxy/run.sh` (infra) exited 0, but its containers and networks were still up afterwards. I removed them by hand. `trap ... down` is at `tests/proxy/run.sh:7`; why it did not take effect was not established.

## 1. Builds (run 2)

Each build ran on its own from its repo Dockerfile, and the build cache was pruned in the VM after each one. Free disk went 7 GB → 4.8 GB (floor 3 GB, never reached).

| Image | Result | Build time | Size (disk / content) | Core provided as |
|---|---|---|---|---|
| core | ok | 20 s (40 s cold) | 229 MB / 49.5 MB | n/a |
| execution | ok | 20 s | 253 MB / 55.2 MB | `_core/` in context |
| market-data | ok | 19 s | 242 MB / 52.4 MB | `.core/` in context |
| gap-hunter | ok | 38 s | 436 MB / 93.0 MB | `--build-context core=` |
| options-clone | ok | 17 s | 242 MB / 52.4 MB | `--build-context core=` |
| research | ok | 7 s | 228 MB / 48.9 MB | not needed |
| console | ok | 52 s | 285 MB / 70.8 MB | not needed |
| api | ok **with workaround** | 41 s | 324 MB / 70.7 MB | scratch `Dockerfile.local`: `COPY --from=core` + `pip wheel /core` in place of the GitHub fetch (D2) |

gap-hunter is larger because it brings numpy and pandas (183 MB layer), plus 200 KB of wheels left in `/tmp` (D6).

## 2. Image checks: the CI image job's own commands

| Image | Check | Result |
|---|---|---|
| core | `check_no_test_doubles.py` on site-packages; `import tests` fails; default CMD | pass; pass; rc 0, contracts_check ok, sha 24e9e5c9… |
| execution | doubles; no `tests`; `serve` without secrets exits 3 | pass; pass; rc=3 (CI expects 3) |
| market-data | doubles; no `tests` | pass; pass |
| gap-hunter | doubles; no `tests`; `health` | pass; pass; rc 0 |
| api | doubles; no `tests`; `contracts.assert_bundle()` | pass; pass; 24e9e5c9… |
| options-clone | `scripts/check_image.sh` | `image check: ok` |
| research | `scripts/check_image.sh` | `image check: ok` |
| console | `check-no-test-doubles.mjs /app`; no `/app/test(s)` | pass; pass |

Trivy and syft were not run (CI-only, and disk is short).

## 3. Bring-up

**What the bring-up used:**
- **Compose files:** the infra compose files at 9f161f2, unchanged.
- **Override per project.** Each project got one override file that:
  - pointed every top-level secret at placeholder files in a temp dir;
  - replaced the `/srv/quantdesk/*` binds with temp dirs;
  - gave postgres a named volume;
  - set `QD_IMAGE_*` to the local tags.
- **Secrets:** random strings. The Alpaca keys were visibly fake: `AKPLACEHOLDER0NOTAKEY0`, `PKPLACEHOLDER0NOTAKEY0`, `PLACEHOLDER-NOT-A-REAL-SECRET-…`. The engine and ingest keys were random hex and consistent across `qd_engine_keys`, `qd_ingest_keys` and the `qd_publish_key`s.
- **Config files:**
  - `accounts.json`: `{"allow":{"live-main":"PLACEHOLDER000001"},"deny":[…2 fake…]}`
  - `api.json`: the example, with a placeholder Access team and audience.
  - `scopes.json`: the example.
  - JWKS: a throwaway RSA public key.
  - gap-hunter overlay: `decision_record: ""`.
- **Not started:** cloudflared.
- **Networks:** created as in `bin/qd-networks`, with fixed subnets.
- **Laptop safety choice: `qd-egress` was also `--internal`.** Placeholder keys therefore could never reach Alpaca, and no page reached ntfy.sh or hc-ping. With this choice an allowed CONNECT shows as a proxy 503 (DNS fails upstream) and a denied one as 403. The allowlist was also proven with internet by infra's `tests/proxy/run.sh`, using no app and no key: all 23 lines `ok`, including `market-data -> api.alpaca.markets:443` denied and `market-data -> data.alpaca.markets:443` allowed (proxy answered 200).

**Hardening was confirmed** on every running container: read-only root, `cap_drop [ALL]`, the fixed uid, `cgroup_parent quantdesk.slice`, and `no-new-privileges`.

| Service | As shipped | With W1 | Healthcheck says |
|---|---|---|---|
| postgres | healthy | n/a | `pg_isready` ok |
| egress-proxy | healthy | n/a | `squid -k check` ok |
| api | healthy | healthy | `/livez` 200; console Operations: api checks OK |
| console | healthy | n/a | `/api/livez` 200 |
| execution | **crash loop**: 7 restarts in 15 s, stopped (D1) | running | see below |
| market-data | **crash loop**: 8 restarts in 20 s, stopped (D1) | healthy | its own `/health` 503 (see below), which its healthcheck counts as alive |
| gap-hunter, options-clone | jobs-only at 9f161f2: nothing for `up` to start | n/a | n/a |
| research | jobs-only, `network_mode: none` | n/a | n/a |

**execution with W1:**
- Before the journal existed: unhealthy, with health doc `down` / `JOURNAL_FAILURE`.
- After a one-time `run --rm job init` in the temp data dir: **healthy**, status `degraded`, with BROKER_VIEW_STALE, RECONCILE_UNCLEAN, LEASE_NOT_HELD, STREAM_DOWN_POLLING and CALENDAR_NOT_COVERED. This is the unarmed / refuse state.
- It paged ENTITLEMENT_LOST and BROKER_VIEW_STALE locally; offline, so nothing was sent.

**market-data with W1:** `/health` 503, `down`: ENTITLEMENT_NOT_VERIFIED, STREAM_NOT_UP (sip and opra), CALENDAR_HTTP_503, HALT_FEED_NOT_COVERED. This is its refuse-to-serve state. Its health heartbeat to the api is refused with 403 (D3).

## 4. Verifications

| # | Check | Result | Evidence |
|---|---|---|---|
| V1 | postgres init roles | **pass** | `select string_agg(rolname…) like 'qd_%'` → `qd_admin,qd_api,qd_execution`; `lease:qd_execution`, `readmodel:qd_api` (qd_research was removed by infra 9f161f2) |
| V2 | api migrates, `/livez` answers | **pass** | `public.alembic_version` = `0002`, 12 tables owned by qd_api; `GET /livez` 200 `{"status":"ok"}` |
| V3 | console `/api/livez` and `/` against the api | **pass** | `/api/livez` 200. `/` without the Access header returns 401 `Not through Access` (by design: `src/proxy.ts`). With the header it returns 200 (21 KB): "Arming, live-main Not armed … Root kill Off". The api logged signed `GET /control/state` 200 and `/health` 200 from the console key. `/operations` shows: api OK, execution Down JOURNAL_FAILURE, market-data Down NEVER_REPORTED |
| V4 | engine reaches `execution:8000/health` and `api:8000/livez`, not qd-internal | **pass** | from `qd-gap-hunter` and `qd-options-clone` `run --rm job` (qd-engines only):<br>• `execution:8000/health` → HTTP 503 (reachable)<br>• `api:8000/livez` → 200<br>• `market-data:8081/health` → 503 (reachable)<br>• `<postgres address>:5432`, `<egress-proxy address>:3128`, `<api address>:8000`, `1.1.1.1:443` → `OSError 101 Network is unreachable`<br>• `postgres`, `egress-proxy` → name resolution failure |
| V5 | proxy: market-data denied `api.alpaca.markets`, allowed `data.alpaca.markets` | **pass** (in-stack, offline egress) | raw CONNECT, no TLS, no key, from the market-data container (src `<market-data address>`):<br>• `api.alpaca.markets` 403<br>• `paper-api` 403<br>• `example.com` 403<br>• `data.alpaca.markets` 503 (tunnel allowed, upstream offline)<br>• `stream.data` 503<br>• `ntfy.sh` 503<br><br>Positive control from execution: `api.alpaca.markets` 503 (allowed), `data.alpaca.markets` 403, `example.com` 403.<br><br>The proxy log shows `TCP_DENIED` with `"src":"<market-data address>"`. With internet, `tests/proxy/run.sh` shows denied 403 / allowed 200. |
| V6 | `qd-render-units` renders every `jobs/*.yaml` | **pass** | `qd-render-units: 34 units written`; 17 services and 17 timers, `OnCalendar=… America/New_York`. Every vendored `jobs/<app>.yaml` matches the repo's `jobs.yaml` at the tested head (0 diff lines) |
| V7 | `docker compose -p qd-<x> run --rm job <args> --help` for each job | **pass** | all 17 started the image with their real args:<br>• gap-hunter, market-data, options-clone and research print argparse help<br>• execution and api print their usage line (rc 2: these CLIs take no `--help`)<br><br>No job was run for real. api's jobs live in project `qd-platform` (qd-job maps it) |

## 5. Defects

| Id | Severity | Repo, file:line | Defect |
|---|---|---|---|
| D1 | **blocker** | quantdesk-infra @9f161f2 `compose/qd-execution.yaml:39,81`, `compose/qd-market-data.yaml:39,80`, `compose/qd-platform.yaml:82,120`, `compose/qd-gap-hunter.yaml:29`, `compose/qd-options-clone.yaml:29`; versus quantdesk-core @20e56707 `src/quantdesk_core/config.py:101,105` | `QD_PROXY_URL: http://<egress-proxy address>:3128` is an IP literal. Core's `internal_proxy_url` requires a DNS label, so `AlpacaBroker` (execution) and `Alerts.from_secrets` (market-data) raise `ValueError: not an internal service name` at start, and both crash-loop under `restart: unless-stopped`.<br><br>The api starts, but its relay and pager clients build the same way, so they will fail when used.<br><br>Fix one side: name the proxy (`http://egress-proxy:3128`), or relax core. W1 = the first option, which worked. |
| D2 | high (local build) | quantdesk-api @648bb96 `Dockerfile:16-20` | Core is fetched from GitHub with a `gh_token` BuildKit secret. The image cannot be built from a pinned local core checkout, unlike the other five consumers (named context, `_core/` or `.core/`). Building it on a laptop needs a token, and no agent may hold one. Suggest `COPY --from=core` as in gap-hunter. |
| D3 | high | quantdesk-market-data @36c84f7 `src/quantdesk_market_data/service.py:78` versus quantdesk-api @648bb96 `config/scopes.example.json:23` (and `api.example.json` `expected_services`) | market-data reports `"service": "quantdesk-market-data"`, but the api scopes and expected services name `market-data`. `/ingest/health` therefore returns 403 `KEY_SCOPE` (`ingest.py:330`), market-data logs `health heartbeat not delivered http_403`, and the console shows market-data `Down NEVER_REPORTED` forever. |
| D4 | medium | quantdesk-api @648bb96 `src/quantdesk_api/ingest.py:330` | The 403 KEY_SCOPE is not logged with a code or key id (only the bare request line). This made D3 hard to see. |
| D5 | medium (observation) | quantdesk-execution @62d565f | With the broker unreachable, execution opened 268 CONNECTs to `api.alpaca.markets` in 170 s (about 95/min). Against the real host with a bad or revoked key, that is a sustained hammer on the login. Consider backoff. |
| D6 | low | quantdesk-gap-hunter @dd021bf `Dockerfile:21-23` | `/tmp/wheels` (both wheels) and `/tmp/requirements.txt` are left in the final image. execution, api and core `rm -rf` them. |
| D7 | low | quantdesk-execution | Its healthcheck exits 1 until the owner's one-time `init` creates the journal. A fresh host's `up --wait` / `qd-deploy` will therefore roll back until that step is done. It is documented in infra's owner checklist; make sure the deploy order says so. |
| D8 | low | quantdesk-market-data @36c84f7 `requirements.txt:2,7` | The header records a session-local scratchpad path (`<session scratchpad>`). It is not reproducible and leaks a local path. |
| D9 | low | quantdesk-infra @9f161f2 `bin/qd-render-units:8` | The docstring says `docker compose -p qd-<project>`, but `qd-job` maps project `api` to `qd-platform`. |
| D10 | info | quantdesk-api | No `/readyz` (404). Only `/livez`, plus the authenticated `/health`. |

## 6. Teardown

- All six projects were taken down with `down -v --remove-orphans`. The `qd-internal`, `qd-engines` and `qd-egress` networks and the `qd-platform_pgdata` volume are removed.
- The temp tree `~/Code/quantdesk/.stack-run` is deleted: placeholder secrets, accounts.json, api config, exports and overrides.
- The `qd-local/*:p0` images are removed and the build cache pruned.
- The unrelated biteperk images, volumes and networks are untouched.
- **Left behind:** colima is running and the docker context is switched to `colima`.
- **Clones:** I made no commits and wrote no files into any clone. Their state at the end (core and execution dirty, three heads moved) is the work of other sessions.
