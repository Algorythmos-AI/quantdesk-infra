# Wave 2 agent scopes (launched once CORE_SHA exists)

All read BRIEF.md and the plan first. All pin `quantdesk-core` at the sha in `../CORE_SHA`
(as a git dependency in requirements, hash-locked where uv allows; vendor `contracts/` with `contracts.lock.json`).

## quantdesk-execution (Opus) — the only holder of the live key
Port, read-only at 96b66c09: `src/wt/brokers/{base,alpaca_paper,alpaca_options_paper,alpaca_read,cancel_only}.py`,
`src/wt/oms/{manager,multi,options}.py`, `src/wt/risk/{pretrade,options_guard,virtual_account}.py`,
`src/wt/ops/{lease,locks}.py`, tests `tests/unit/test_broker_isolation.py`, `test_oms_*.py`, `test_pretrade*.py`.
Build (package `quantdesk_execution`):
- `broker/alpaca.py`: ONE adapter for stocks and options, base URL from core config (`live` only; the paper URL is not a
  value this package knows), `allow_redirects=False`, reads with bounded retries, sends never retried, statuses kept
  as Alpaca gives them with explicit terminal/replaced sets (M2), tick rounding, `qty_available`, paging (M3).
  `trade_updates` websocket client (wss://api.alpaca.markets/stream) resolving order events, with reconnect and a
  poll fallback.
- `outbox/`: fsynced append-only intent→sent→response→resolved records (core ledger); restart replays unresolved
  rows; `pending_unresolved` state for timeout+404 (C1): never "absent" on one 404; resolve via stream, `GET
  /v2/orders?status=all&after=…` filtered by client_order_id prefix, bounded window; duplicate `client_order_id`
  hits always compared on terms (H3).
- `protect/`: stocks: entry sent as OTO (`order_class: oto`, `stop_loss`) so a full fill is protected at the broker
  (C3); on `partially_filled`: cancel parent → wait for `canceled` confirmation → standalone stop for filled qty,
  bounded by a timer → collared limit close on timeout (H1). Options: after fill, rest single-leg stop/stop-limit,
  verify each poll, re-rest if missing, page+close if it cannot rest (C2, #716). Never adopt unknown positions (C5).
- `risk/`: arming (core), sizing = min(engine budget, equity×fraction, buying power) read fresh (C6), per-trade max
  loss assuming gap-through, day/week dollar latches from equity vs last_equity + realised, position/gross/
  concentration caps, correlated-loss stop, order-rate cap, fat-finger collar vs NBBO; caps never block exits (#712);
  entries require the guard (#713); exits need only positive qty within the position.
- `kill/`: states 1/2/3 (C4); 3 = cancel → confirm → collared marketable limits → market last resort, never into a
  halt; engine heartbeat lost → cancel that engine's entries; root kill covers all (#709).
- `lease/`: Postgres advisory/row lease with fencing token per account_ref, checked before every send (H2).
- `reconcile/`: at arm and every poll: positions and open orders vs outbox (buys and sells), unknown → entries off +
  page; end-of-day broker reconciliation vs `/v2/account/activities` (FILL) → mismatch blocks next arming; expiry-day
  rules (H8): no openings after 15:00 ET, flat 15:10, DNE on anything held.
- `intent_server`: a small HTTP/unix-socket server the engines post intents to (schema from core); validates, applies
  the guard, journals, enqueues. A `/health` endpoint.
- Tests: a deterministic fake broker ONLY under `tests/` modelling Alpaca statuses, the 404 lag, 10% partial fills,
  OTO legs inactive until full fill, wash-trade 403 for stop-sell while a buy works, halts, 429, stream drop;
  named tests for every C/H/M item and PR rule; hypothesis on the state machine and sizing; chaos tests (crash
  mid-order, clock jump, disk-full journal). Mutation testing job in CI (mutmut) with a threshold, not run locally.

## quantdesk-market-data (Sonnet)
Port read-only: `src/wt/data/{alpaca,feeds,universe,corporate_actions}.py`, `src/wt/lab/{recorder,probe,archive,
tiers}.py`, `src/wt/ops/econ_calendar.py`, `src/wt/options/chain.py` (parse_occ, future-quote refusal #725).
Build: SIP stocks stream + OPRA options stream clients (one connection each; reconnect with backoff; 406 handling
= page, never a second connection), `statuses`/`lulds` channels → halt state; REST with `feed=` always explicit, a
`PAUSED_FEEDS=("iex","indicative")` guard that raises before any request (no fallback, #718/#720); a token-bucket
REST budget starting at 1000/min with 429 → halve + page; data-quality: stale, crossed/locked, future-dated, bad
tick (SIP condition codes), gaps; broker calendar fetch + validation (core clock); corporate-action adjustment;
entitlement check at startup (SIP+OPRA 200 else page and refuse); an internal HTTP API for engines/execution
(`/quote`, `/bars`, `/halt`, `/calendar`, `/health`); the tape recorder to local disk + R2. Only data hosts in its
egress. Tests with recorded fixtures under `tests/`.

## quantdesk-api (Sonnet)
FastAPI + Postgres (SQLAlchemy 2, Alembic): `/ingest` HMAC-verified (core publish semantics; per-key scope; refuse
future-dated and out-of-order `as_of`, #723), tables for order events, snapshots, routine documents (radar/options/
journal), research reports; `/control` (kill 1/2/3, disarm; arm requires a step-up header the console supplies
from Cloudflare Access + a one-time code, every call audited to a chained table); `/sse` live stream; `/health`
aggregating every app; `/api/focus` serving the clone its focus names from the ingested routine documents. No
secrets in code; keys from files. Tests with a seeded Postgres (testcontainers or sqlite-compatible subset).

## quantdesk-gap-hunter and quantdesk-options-clone (Sonnet each)
Port the DECISION logic only (no broker calls remain): gap-hunter from `src/wt/live/runner_s.py`, `scan_s.py`,
`setups_live.py`, `src/wt/scanner/*`, `scripts/premarket_routine.py` (+ the four helpers from `runner_b.py`
inlined), `src/wt/risk/{stop_rule,execution_stops}.py`, config `config/risk.yaml` section S and
`config/gap_hunter*.yaml` if present; options-clone from `src/wt/live/runner_o.py`, `src/wt/options/{levels,
session,setups,regime,chain,clone_names,radar_select,select*,universe,pipeline_check}.py`, `config/options_clone.yaml`.
Replace every broker/OMS call with an intent (core schema) posted to execution's intent server; replace data calls
with market-data's API; replace `/api/focus` reads with quantdesk-api; replace `research/decisions/*.md` runtime
reads with a config flag naming the QD record; remove root-KILL file reads (execution owns kill) but keep a local
"entries off" file. Implement `quantdesk_research.replay.protocol.DecisionTrace` so golden replays can drive the
pure decision function. Keep behaviour identical otherwise; list every intentional difference in the PR body under
QD-DEC-0001 headings. Port the relevant unit tests (half day, holiday, restart recovery #673, protect-failed #635,
session-after-close #714, expiry-day).

## quantdesk-console (Sonnet)
Next.js (current LTS), TypeScript strict, Tailwind, shadcn, Playwright, vitest. Reads ONLY quantdesk-api (server
components + SSE). Pages: Live (armed/expiry, budgets, latches, positions with "protected at broker" badge,
working orders, reconcile, SLO), Today (safety tiles per #707: three states, never colour alone, never "all clear"
with a stale source), Gap Hunter and Options (now-state per #642, progress strips #631), Trades (R curve/R bars
#708), TCA, Drift, Research, Operations, Host, Engineering. Owner controls (kill 1/2/3, disarm) behind a step-up
component; arming UI present but requires the step-up and shows a confirm with the dollar figures. Phone a11y
(#710). Tests fail on any server error (#726). Keep `pnpm install` minimal (disk).

## Core interface notes (from the core agent, pin bee9247ec35bec6dbc9809bcd70e440ed2dfeb7d)
- `assert_armed(record, now, account_number, env, *, policy=AccountPolicy)`; policy maps `account_ref` → configured number.
- `session_for(date, calendar)` raises `CalendarError` outside the covered range, returns None on a closed day; `Calendar(rows, start, end)`; `is_expiry_day(expiry, today, calendar)`.
- Unreadable kill file / missing folder = state 1 with `unreadable=True` (never 2/3).
- `parse_live_flag` returns UNSET|OFF or raises; nothing turns trading on except arming.
- Contracts: every document has `schema` const `quantdesk/<name>@1`; arm has `issued_at`, max 24 h; `budgets` is `[{engine, usd}]`; control has `kill_clear`; order events carry `seq`, `raw` is a JSON string; intent `occ` required+nullable; an entry must be limit|stop_limit with `protection` set.
- Client order ids: `<intent_id>-<e|p|x|f><seq>` (≤58 chars). Secret file names `qd_ntfy_topic`, `qd_hc_ping_key`, `qd_publish_key`; publish headers `x-qd-timestamp`, `x-qd-key-id`, `x-qd-signature`.
- Shared venv `../.venv` exists; install your dev deps into it without downgrading core's pins (`uv pip install -r requirements-dev.txt` and re-run core's tests if a pin changed).
- GitHub Actions is billing-blocked: do not wait for CI; the local `make ci` is the gate. Say so in the PR body.

## Infra contracts (from the infra agent; docs/architecture.md §3 and §5 in quantdesk-infra)
- uids: api 10010, console 10011, execution 10020, market-data 10021, gap-hunter 10030, options-clone 10031, research 10040. Dockerfiles must run as that uid.
- Paths: state at `/data`; execution's armed marker `/data/armed`; root kill `/control/KILL` (read-only mount).
- Secrets: `/run/secrets/<name>`; names in quantdesk-infra `docs/secrets.md` (register any new name there via a PR note).
- Egress: `HTTPS_PROXY=http://<egress-proxy address>:3128`; engines have no egress at all; api listens 8000, console 3000.
- jobs.yaml shape (strict): top-level `jobs:` list; each entry `name`, `calendar` (New York systemd OnCalendar, NO zone suffix), `project`, `service`, `timeout_s` (int), `memory_max` (e.g. `1G`), optional `args`. Compose service for batch repos is named `job`. Output goes under `/data`, never `/out`.
- Each image's own HEALTHCHECK is what deploys wait on; GHCR tag `:main` is compared by the release notice.

## Integration decisions (2026-11-29, after market-data's report)
1. **Calendar source.** `/v2/calendar` and `/v2/clock` live on the trading host. market-data must not reach that host. Decision: **execution** serves `GET /calendar?start&end` and `GET /clock` on the internal network (read-only relay of the live trading API, no key leaves it); **market-data** reads it over `qd-internal` from `http://execution:8000` (plain http on the internal network is allowed for this one internal source; the https-only rule applies to external URLs). No weekday fallback anywhere.
2. **Secret file names.** The `qd_` prefix wins everywhere: infra renders `qd_data_key_id`, `qd_data_secret_key` (not `alpaca_data_*`), plus `qd_r2_account_id`, `qd_r2_key_id`, `qd_r2_secret_key` for market-data's tape and research's reports.
3. **Pages.** squid allows `ntfy.sh` and `hc-ping.com` for execution and market-data as well as api. The engines (no egress) page through api: api exposes `POST /internal/alerts` on `qd-engines`, validates the body with core's sanitiser, and forwards to ntfy; core's `alerts` gains an optional relay URL (`QD_ALERT_RELAY_URL`) used when set.
4. **Tape bucket.** squid allows `*.r2.cloudflarestorage.com` for market-data too; env `QD_MD_TAPE_BUCKET` set in compose.
5. **Private-repo checkout in CI** needs a `CORE_READ_TOKEN` (fine-grained PAT or GitHub App, read on quantdesk-core) as an org/repo secret: owner step, added to the P1 checklist.
6. **market-data API** is on port 8081 (`docs/api.md` in that repo); `usable: true` is the only "may enter" flag the engines may read.

## api contracts (from the api agent; PR quantdesk-api#1)
- Machine auth: core headers; **GETs sign the request line `GET /path?query`** (as production's /api/focus did); an identical POST in the same second is a replay (401) — re-sign retries at a later second.
- Arm delivery: execution reads the arming record from `GET /control/state` and reports its own disarms with `POST /ingest/disarm`. Kill: api writes core's `<control dir>/ROOT` JSON kill file (NOT a touched `/control/KILL`); infra's `qd-status` and runbooks follow core's format.
- Step-up (TOTP in `x-qd-step-up`) only on `/control/arm`; kill, disarm, kill_clear need the Access JWT only (one call in an emergency). Owner may tighten later.
- `/api/focus` → `{session, items:[{symbol, rank, bias}], as_of}`; `/api/edition/{date}`; `/snapshot/{engine}`, `/orders`, `/positions`, `/audit`, `/tca`, `/drift`, `/health`, `/sse` (cursor + resume), open `GET /livez`.
- Engines page through `POST /internal/alerts` on qd-engines (being added); secrets `qd_api_db_password`, `qd_ingest_keys`, `qd_ntfy_topic`, `qd_hc_ping_key`, `qd_totp_secret`; config `api.json`, `scopes.json`, JWKS under `/data/config`.

## Core moved to f8cd5a739316425bf45e1317c802f1e4a1bee7a6 (alerts relay added; contracts unchanged)
Relay body `{key, priority, title, message, at}`; set via `QD_ALERT_RELAY_URL=http://api:8000/internal/alerts` in the engines' compose services (infra). Consumers may stay on bee9247 for contracts; the review pass bumps pins.

## Core now 528ab2c4a567127880f88854baa0094d2f461d36: relay POSTs are HMAC-signed; `Alerts(...)` args after `server` are keyword-only; `Alerts.for_relay_from_secrets(root, url, key_id)`.

## Relays execution must serve on qd-internal (port 8000), read-only passthroughs of the live trading API
- `GET /calendar?start&end` (`/v2/calendar`), `GET /clock` (`/v2/clock`), `GET /option/contracts/{root}?…` (`/v2/options/contracts` body). market-data reads them at `QD_MD_CALENDAR_URL` / `QD_MD_CONTRACTS_URL` = `http://execution:8000/...`, never with a credential.
- Engines call execution: `POST /intents`, `GET /intents/{id}`, `GET /reconcile` (shapes proposed in quantdesk-options-clone/docs/gateway-contract.md; execution owns the final shape and the clone/gap-hunter clients adapt).
- Research's `report.schema.json` changed (excused counts): api re-vendors it.

## Core FINAL for P0: 14eaca4ada705ece30ad2f49ef23d0c062db22fb (contracts bundle digest ab39e507…). Intent `kind: cancel` + `target_intent_id`; event `cancel_refused`. Every consumer re-vendors contracts and re-pins this sha in the integration pass.

## Execution engine API is published (quantdesk-execution docs/engine-api.md) — integration pass decisions
- Engines: `http://execution:8000` on qd-engines; HMAC with the engine's own key (`qd_engine_keys` on execution: `{key_id: {engine, key}}`; each engine reads its key from `/run/secrets/qd_publish_key` and its key id from config); `POST /v1/intents` (202/200/409/422/400/401), `POST /v1/heartbeat` every ≤10 s (30 s silence → kill 1), `GET /v1/intents/{id}`, `GET /v1/state/{engine}`, `GET /v1/reconcile/{engine}`. Withdraw an entry via `ttl_s` until `kind: cancel` is wired (core has it as of 14eaca4; execution adds it in its review pass).
- Expiry day (Alpaca FAQ: DNE before 15:00 ET): options flat by **14:45 ET**, DNE sweep **14:55 ET**, no openings after 14:30 ET on expiring contracts. Research code `expiry_cutoff` is redefined accordingly.
- Leases: execution's own Postgres lease table is authoritative; api's `/lease/*` endpoints are removed.
- Secret names (final): `qd_alpaca_live_key_id`, `qd_alpaca_live_secret_key`, `qd_execution_db_password`, `qd_engine_keys`, `qd_publish_key` (every signer), `qd_console_key`, `qd_data_key_id`, `qd_data_secret_key`, `qd_api_db_password`, `qd_ingest_keys`, `qd_totp_secret`, `qd_ntfy_topic`, `qd_hc_ping_key`, `qd_r2_*`. Account policy file: `/data/policy/accounts.json` (owner-written).

## api conventions for execution (post-review pass)
- Put the full intent JSON in the `intent_received` order event's `raw` so api can price trades (`GET /trades`); publish snapshots, order events and health to api every 60 s (`/ingest/snapshot`, `/ingest/order_events`, `/ingest/health`) with key id `gateway-1`.
- api removed `/lease/*`; execution's lease table is authoritative.

## For execution's post-review pass (from infra)
- `jobs.yaml`: expiry sweep at **14:55 NY** (not 15:12).
- Relays on qd-internal (`/calendar`, `/clock`, `/option/contracts/{root}`, `/assets`) take **no signature** from market-data; keep them read-only and rate-capped. Market-data docs must say `/option/contracts/{root}` (execution's actual path).
- `/control` is mounted read-write for execution (its kill writer), read-only for engines.

## Core after review fixes: 20e56707ae8709ff3baa75767f5d7a3b1840b180 (bundle digest 24e9e5c9…) — FINAL re-pin target for every consumer
Breaking for consumers: `ledger.create(path, rec)` is required for a new journal (append refuses a missing/empty file; anchor raises); `KillFiles.set` never lowers (`KILL_WOULD_LOWER`) — lowering is `KillFiles.lower(state, scope, actor, reason_code, now)`; `Alerts.notify/fire` raise `PageLostError` on an undeliverable, unspoolable priority-5 page; `Alerts`, `HealthChecks`, `Publisher` take keyword-only args and an explicit `proxy="http://egress-proxy:3128"` (trust_env is off, so `HTTPS_PROXY` is ignored — infra must set `QD_PROXY_URL` and services must pass it); ntfy pages are JSON `{topic,title,message,priority}` to the server root; arming must expire on its NY issue date by 16:30 ET; entry intents need `tif: day` and `ttl_s` 1..600 (`gtc` only for `protect`); `verify` accepts only `[0-9]{10}` ts, `sha256=<64 hex>` sig, ASCII key id; `verify_intent_id(intent, session_date=)` is available.

## Core FINAL (after re-review fixes): bf506f010a17df7ca694f7f5625f42f531729a32 — contracts UNCHANGED (digest 24e9e5c9…), so re-pin the sha only.
Consumer API changes: `KillFiles(root, engine, *, engines=[...])` lists every engine that may have a file; `HealthChecks(..., transport=)` replaces `client=`; `Pager.check()` goes in the entry gate and `Pager.fire/resolve/close` may raise `PageLostError` (fail closed: entries off, keep managing exits); `Publisher.from_secrets(..., proxy=)`; `Publisher` signs at the clock second (re-sends +1). Infra fixed N1 (`QD_PROXY_URL=http://egress-proxy:3128`) and N4 (clear records outside /control).
