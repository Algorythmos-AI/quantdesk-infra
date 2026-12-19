# Design: QuantDesk on the owner's own Alpaca paper account

- **Status:** draft for the owner. Nothing here is built. The decision it needs is drafted in
  [paper-account-decision-draft.md](paper-account-decision-draft.md) (provisional id **D-032**).
- **Owner decision this follows (2026-12-19):** QuantDesk's real stack trades the owner's **own new** Alpaca paper
  account, armed, from Tue 22 or Wed 23 Dec 2026 (New York), and treats paper money as live money. Later the owner swaps
  in the live key. Monday 21 stays a disarmed rehearsal. These changes ship as a **separate release after this
  weekend's live-path releases**, deployed Monday 20:00 New York or later. No flag and no mode switch in the order path.
  Nothing is imported from the lab.
- **Read against:** core `3285dcd`, execution `52d178e`, api `dd6c7d4`, console `c87f45a`, infra `14b1886`,
  options-clone `fc8bd27`, gap-hunter `e277c70`, research `968bff0` (all `origin/integration`, 2026-12-19), handbook
  `cb7a361` (`origin/main`). Every `file:line` below is at those commits.
- **Public repository.** No account number, no figure of the owner's, no host address, no secret value appears here.
  Every dollar limit is the owner's. Nothing here was checked against a broker: Alpaca behaviour marked "unverified"
  is the owner's to confirm.

## 1. The idea in one paragraph

The environment is a fact of **the account the owner chose**, written once, by the owner, in the account policy file
execution already reads. From that one word (`live` or `paper`) core derives three things and only three: the two
trading hosts, the two secret file names of the key pair, and the direction of the account-number prefix check. The
order path (guard, sizing, OMS, protect, reconcile, latches, kills) never reads the word: it behaves byte for byte as
it does live. Every other component learns the word from the policy (execution), from its own owner-written config
(the api, which must agree), or from the signed snapshot (the console, research). Any disagreement, absence or doubt
refuses: there is no default environment anywhere.

What this is not: not a simulator (the broker fills), not a shadow mode (orders really go out), not a flag (no
environment variable, no command-line option, no setting in an image can select it), not the lab (the lab's accounts
stay denied), and not two accounts at once (the policy holds exactly one).

## 2. Verified starting point (the feasibility study, checked)

| Claim | Verdict | Where |
|---|---|---|
| core `Environment` has only `LIVE` | true | core `src/quantdesk_core/config.py:42-50` |
| `HOSTS` holds only live hosts | true | core `config.py:64-76` |
| `PAPER_PREFIX = "PA"`, `ACCOUNT_IS_PAPER`, `ENV_MISMATCH` | true | core `safety.py:41`, `:153-154`, `:248-249` |
| control `arm.env` is `{"const": "live"}` | true | core `contracts/control.schema.json:22` |
| the snapshot has no `env` | true | core `contracts/snapshot.schema.json:8` (`required`), closed object |
| execution hard-wires `Environment.LIVE` | true | execution `runtime.py:214`, `__main__.py:171-173`, `gateway.py:811`, `:1931` |
| account facts check: multiplier "1", shorting off, options level >= 2 | true, at `guard.py:221-230` (`account_fact_codes`), limits at `risk/limits.py:15-17` | |
| `check_no_paper_host.py` runs in CI | true (`make hosts`, scans `src docs README.md`) | execution `Makefile:41`, `scripts/check_no_paper_host.py` |
| api writes `env: "live"` | true | api `control.py:283` |
| console arm dialog says real money | true: "You are arming real-money trading on {account_ref}" | console `src/components/client/control-bar.tsx:453` |
| squid allows only `api.alpaca.markets` for execution | true | infra `egress-proxy/squid.conf:21`, `:40` |
| live secret names `qd-execution-alpaca-live-key-id` / `-secret-key` | true | infra `secrets/manifest:18-19` |

Facts the study did not list and the design depends on:

- **No start-up account check exists.** The policy is checked at arming and at 09:20 (`gateway.py:763`,
  `common_arm_codes`) and before every entry (`assert_armed` via `guard.py:123`), never when the process starts.
- **The policy file is strict.** `AccountPolicy.from_file` refuses any key but `allow` and `deny`
  (core `safety.py:136-142`). An `env` key added to the file before the new execution runs **stops the old one from
  arming**; the file edit and the deploy are one step (section 12).
- **The api config is strict too** (`_Strict` models, `config.py:42`), so `api.json` gains `env` in the same step as
  the api deploy.
- **The live key pair is `optional`**, and `optional` leaves an existing file in place when Secret Manager has no
  value (`qd-render-secrets:101`, `:119`). A compose secret whose file is missing stops the project
  (`docs/secrets.md:82`). Both facts shape section 7.
- **`account_ref` is baked in**: execution defaults `QD_ACCOUNT_REF` to `live-main` (`config.py:91`); options-clone has
  it in `config/options_clone.yaml:16` (image), gap-hunter in `config/gap_hunter.yaml:6`; the api lists it in
  `api.json` `account_refs`. The journal header (`outbox/journal.py:115-123`) and the lease bind to it.
- **`order_event` carries `account_ref` and no `env`.** Anything that tells paper rows from live rows after the fact
  (research TCA, drift) can only do it by `account_ref` or by time (section 4).
- **Core's own test forbids a paper host anywhere in its source**, `config.py` included:
  `tests/unit/test_config.py:44-48`.
- **Research vendors its own copy of the snapshot schema** (`src/quantdesk_research/schemas/core/snapshot.schema.json`):
  it is a reader too.
- **The live account's sizing is bound by equity** (go-live checklist, "The sizing rule binds"); a fresh paper account's
  equity is orders of magnitude larger (section 10).

## 3. The account policy file (owner-written, execution-only mount)

Path unchanged: `/srv/quantdesk/policy/accounts.json` (`/data/policy/accounts.json` in execution, read-only,
root:10020 0640). New shape, exactly these three keys:

```json
{"env": "paper", "allow": {"<account_ref>": "<ACCOUNT_NUMBER>"}, "deny": ["<ACCOUNT_NUMBER>", "..."]}
```

Rules, all in core `AccountPolicy.from_file` / `__post_init__`, each a refusal with `ACCOUNT_POLICY_INVALID` and a
fixed detail word (never the number):

1. `env` is exactly `"live"` or `"paper"` (`parse_environment`); missing, blank or any other value refuses.
2. `allow` holds **exactly one** entry: one `account_ref` (core's `$defs/account_ref` pattern) mapped to one number.
3. `deny` holds **at least one** number. Under `paper` it lists every paper account of the lab and the account behind
   market-data's data key; under `live` it also lists QuantDesk's own paper account once the swap is done. (Under
   `paper` the prefix no longer keeps the lab out; only the exact match and `deny` do.)
4. Every number has the existing shape (`[A-Z0-9]{6,20}` after upper-casing); the allowed number is not denied.
5. **Prefix direction by env:** under `paper` the allowed number starts with `PAPER_PREFIX`; under `live` it does not.

Core's dataclass becomes `AccountPolicy(env: Environment, account_ref: str, account_number: str, deny: frozenset[str])`.
`violations(account_ref, number)` returns, in this order and fail-closed as today:

| Code | When |
|---|---|
| `ACCOUNT_UNREADABLE` | the broker's number is not a string of the right shape |
| `ACCOUNT_DENYLISTED` | the number is in `deny` |
| `ACCOUNT_IS_PAPER` | env `live` and the number starts with `PA` (unchanged meaning) |
| `ACCOUNT_NOT_PAPER` | **new:** env `paper` and the number does not start with `PA` |
| `ACCOUNT_REF_NOT_ALLOWED` | the ref is not the policy's one ref |
| `ACCOUNT_MISMATCH` | the number is not the policy's one number |

`arming_violations(record, now, number, env, policy)` keeps its signature; its environment line becomes:
`ENV_MISMATCH` unless `env` is an `Environment`, `env is policy.env`, and `record.env is env`.

## 4. `account_ref` and keeping paper state out of live state

**Recommendation (owner question Q1): a distinct ref, `paper-main`, for the paper period; `live-main` at the swap.**
Why: the journal, the lease, the api's snapshot, audit and order-event rows, and research's TCA all key on
`account_ref`, and `order_event` has no `env`. One ref for both accounts would mix paper fills into live history.

To make the swap a configuration change and not a release, the ref stops being baked into images:

- **execution:** `QD_ACCOUNT_REF` becomes required (no `live-main` default; AGENTS rule 8 already forbids a default
  account). At start it must equal the policy's one ref, else refuse `ACCOUNT_REF_NOT_ALLOWED`.
- **options-clone:** its hygiene test bans `os.environ`/`getenv` in source (`tests/test_hygiene.py:26`), so it does
  not read an environment variable. It reads `account_ref` from a new owner file, `/data/owner/account.yaml`
  (`{"account_ref": "<ref>"}`, required, core's pattern), mounted read-only from
  `/srv/quantdesk/owner/options-clone/`; the `account_ref` line leaves the baked `config/options_clone.yaml:16`.
- **gap-hunter:** its owner overlay (`QD_GAP_HUNTER_CONFIG`, already mounted) may set `account_ref`: one key added to
  the overlay's allowed keys (`config.py:142-159`), and it becomes required there. Gap Hunter is parked: this lands
  before it is unparked, not before Tuesday.
- **infra compose:** sets `QD_ACCOUNT_REF` for execution (serve and job) and mounts options-clone's owner folder.
- **A disagreement already refuses:** execution answers an intent whose `account_ref` is not its own with
  `ACCOUNT_REF_MISMATCH` (`gateway.py:1676`), and the api refuses an arming for a ref not in `account_refs`.
- **api.json:** `account_refs` lists the one ref (owner file).
- **State at the swap:** execution's `/srv/quantdesk/execution` (journal, trades, latches, deliveries, markers) is moved
  aside whole and a new journal is `init`-ed for the live account (section 13). The api keeps the paper rows under
  `paper-main`; nothing is deleted.

If the owner keeps `live-main` instead, everything below still holds; only section 4's bullets go, and research must
separate paper rows by the swap's timestamp, recorded in the D-032 status line.

## 5. Core (one minor release, v0.4.0)

`v0.3.1` is the weekend's release; this is the next one, **v0.4.0**, because the snapshot change is breaking
(contracts README: "A breaking change bumps the document's `schema` const").

### 5.1 `config.py`

```python
class Environment(enum.StrEnum):
    LIVE = "live"
    PAPER = "paper"

def parse_environment(value: object) -> Environment:  # exactly "live" or "paper"; anything else ConfigError("ENV_UNKNOWN")

HOSTS = {  # read-only at both levels, as today
    Environment.LIVE: {...unchanged, five hosts...},
    Environment.PAPER: {Host.TRADING: "https://paper-api.alpaca.markets",
                        Host.TRADING_STREAM: "wss://paper-api.alpaca.markets/stream"},
}
# base_url_for(env, host): ConfigError("HOST_NOT_IN_ENV") for a host the env does not list. The data hosts exist only
# under LIVE: market-data keeps calling base_url_for(Environment.LIVE, Host.DATA...) and is unchanged.

ABSENT_MARKER: Final = "__qd_absent__"   # moved here from pushover.py, which imports it
BROKER_KEY_FILES: Final = MappingProxyType({
    Environment.LIVE:  ("qd_alpaca_live_key_id",  "qd_alpaca_live_secret_key"),
    Environment.PAPER: ("qd_alpaca_paper_key_id", "qd_alpaca_paper_secret_key"),
})

def read_broker_keys(env: Environment, secrets_dir: Path = SECRETS_DIR) -> tuple[SecretStr, SecretStr]:
    """The env's key pair. Refuses (ConfigError) with:
      BROKER_KEY_ABSENT    a file of the env's pair is missing, empty, or holds exactly the marker;
      BROKER_KEY_AMBIGUOUS a file of ANY other env's pair holds a value (missing or the marker is fine).
    One account at a time: the container may hold one usable key pair, never two."""
```

The paper host string comes from the lab's paper lock (`trading-lab-research@96b66c09 src/wt/core/safety.py:27`,
`PAPER_HOST`, read through the contents API at that commit) as a fact, not copied code; the stream path follows the live one. The first armed paper session proves
the stream URL. Execution's `docs/alpaca-facts.md` lists it as unverified **by name only** ("core's
`Host.TRADING_STREAM` under `Environment.PAPER`"), never the host string, which `make hosts` bans in `docs/`.

### 5.2 `safety.py`

As section 3. Docstring lines 8-10 change from "shaped like a broker paper account" to the env-directed prefix rule.

### 5.3 Contracts

- `control.schema.json:22`: `"env": {"enum": ["live", "paper"]}`. Additive for readers; the const stays `@1`.
- `snapshot.schema.json`: const `quantdesk/snapshot@2`; `"env": {"enum": ["live", "paper"]}` added to `properties` and
  to `required`. Breaking: an `@1` document fails `@2` and the reverse.
- `contracts/README.md`: the snapshot row says `@2` adds required `env`; the readers are api, console and research.
- `contracts.lock.json` rewritten in the same commit (`make contracts-write`).

### 5.4 Core AGENTS.md, README, docstrings

Rule 1 and the README lines are amended as the decision draft says. `config.py:3-4` docstring: "`Environment` has
two values, `live` and `paper`, chosen only by the owner's account policy; they differ only in hosts, key-file names
and the account-prefix direction."

## 6. Execution

### 6.1 Start-up wiring (`runtime.build`, `__main__`)

Order, before anything else is built:

1. `policy = AccountPolicy.from_file(p.account_policy)`; `env = policy.env`.
2. `settings.account_ref` (now required) must equal `policy.account_ref` → else refuse `ACCOUNT_REF_NOT_ALLOWED`.
3. `key_id, secret = read_broker_keys(env)`; `ExecutionSecrets` loses its two `qd_alpaca_live_*` fields.
4. `AlpacaBroker(key_id, secret, env, ...)`; `TradeUpdatesStream(key_id, secret, env, ...)` (`__main__.py:171-173`).
5. `Gateway(..., env=env)`; `gateway.py:811` and `:1931` use `self.env`.
6. The journal header's `account_ref` (written at `outbox/journal.py:123`) must equal `policy.account_ref`, else
   refuse `JOURNAL_ACCOUNT_MISMATCH` (new: today nothing compares them).

A refusal in 1-3 or 6 logs `refused_to_start` with the codes and exits `REFUSED` (3), as a missing secret does today.

### 6.2 Start-up cross-check (serve only, before the lease and the stream)

`GET /v2/account` with the env's key on the env's host, at most 3 tries in about 30 s.

| Result | Action |
|---|---|
| read, `policy.violations(ref, number)` empty | `account_verified = True`; continue |
| read, any violation (mismatch, denylisted, wrong prefix) | **refuse to start**: log, URGENT page with the codes (never the number), exit `REFUSED`. Compose restarts it; it refuses again. A key that opens another account must send nothing at all, exits included: the positions it would act on are not this desk's. |
| not readable (timeout, 5xx, 401/403; a key used on the other environment's host is expected to be refused with 401 or 403, unverified) | **start unverified**: entries off with `ACCOUNT_UNVERIFIED`, arming refused with the same code, and the sender refuses **every** send until a poll's own account read passes the same check. The first passing read sets `account_verified`; a failing one exits `REFUSED` as above. |

The unverified state adds no delay to exits once the broker answers (the check rides the poll's existing account
read), and while the broker cannot be read nothing could be sent anyway. It is still a new gate in front of exits:
see PR 0 in section 12 and Q5.

Scheduled jobs (`build(job=True)`) do steps 1-6 and never send; they do not run the cross-check but every job that
reads the account reports `ACCOUNT_*` codes from `policy.violations` as today.

### 6.3 Snapshot

`env: self.env.value` in every snapshot, schema `quantdesk/snapshot@2`. The `built` log line gains `env` (not a
secret). Pages may carry the env word (owner question Q9); never the number.

### 6.4 What does not change

Guard, sizing, the account-facts check F5 (multiplier "1", shorting off, options level >= 2: **never relaxed by
env**), margin, latches, kills, OMS, protect, reconcile, expiry and DNE, the outbox, the dead-man ping. No module
outside the wiring compares against an environment value.

### 6.5 Checks that keep it that way

- **Isolation test** (`tests/unit/test_env_isolation.py`): an AST scan of `src/quantdesk_execution` proves that
  `Environment` and the policy's `env` are named only in `runtime.py`, `__main__.py`, `broker/alpaca.py`,
  `broker/stream.py`, `gateway.py` (passing `self.env` to core) and `risk/guard.py` (passing `ctx.env` to core); that
  no module compares anything with `Environment.PAPER`, `Environment.LIVE` or a `"paper"`/`"live"` literal; and that
  `oms/`, `protect/`, `reconcile/`, `risk/sizing.py`, `risk/limits.py`, `risk/margin.py` do not import `Environment`.
- **`check_no_paper_host.py` stays as it is** (execution holds no host; core does) and gains one rule: the word
  `paper` (any case) appears in `src/` only on a file's first line (the ported-from provenance lines of
  `broker/alpaca.py`, `broker/cancel_only.py` and `risk/guard.py`). `__init__.py:5` ("no paper profile") is reworded
  in the same PR to the D-032 sentence without the word.
  `docs/` and `README.md` keep the host ban; the README may say "paper" (D-032 wording) but never the host.
- The M1 test `tests/unit/test_m_items.py:76` (`AlpacaBroker(KEY, KEY, "paper", ...)` refused) changes to: a string
  `"paper"` is still refused (not an `Environment`); `Environment.PAPER` builds the paper host.

## 7. Infra

### 7.1 Egress

- `egress-proxy/squid.conf:21`: `acl d_trading dstdomain -n api.alpaca.markets paper-api.alpaca.markets`, execution
  only (rule `:40` unchanged). The comment at `:20` names both. No other client gains it.
- `bin/qd-proxy-check`: add `market-data -> paper-api.alpaca.markets` **denied** and
  `execution -> paper-api.alpaca.markets` **allowed**.
- `tests/proxy/run.sh`: add `execution -> paper-api.alpaca.markets:443` allowed (market-data denied already at `:28`),
  and `api -> paper-api.alpaca.markets` denied.
- Both hosts stay allowed through the swap: the key itself only authenticates on its own host, and the start-up check
  refuses a wrong account. (Owner question Q8 if he wants the live host removed while on paper.)

### 7.2 Secrets

`secrets/manifest`, both pairs for execution only, uid 10020, both **`absent-ok`**:

```
execution      qd_alpaca_live_key_id     qd-execution-alpaca-live-key-id      10020  absent-ok
execution      qd_alpaca_live_secret_key qd-execution-alpaca-live-secret-key  10020  absent-ok
execution      qd_alpaca_paper_key_id    qd-execution-alpaca-paper-key-id     10020  absent-ok
execution      qd_alpaca_paper_secret_key qd-execution-alpaca-paper-secret-key 10020  absent-ok
```

The live **names** are untouched; the live **kind** changes from `optional` to `absent-ok`, for two reasons:

1. Compose mounts both pairs (section 7.3); with `optional` a pair the owner has not created leaves no file and the
   project cannot start, so paper could not run until a live key exists.
2. At the swap the owner disables the paper versions. With `optional` the old rendered file **stays**
   (`qd-render-secrets:101`); with `absent-ok` the render writes the marker, and core's `read_broker_keys` then sees
   exactly one usable pair.

What kept execution down before go-live (the missing file) is now core's `BROKER_KEY_ABSENT`: with neither pair
present execution still refuses to start. `ci/check-secrets-manifest.py` changes: `absent-ok` is allowed on the
Pushover files **and** the four broker key files; the broker key files must be `absent-ok` and rendered for execution
only (`alpaca_live` and `alpaca_paper` both); Telegram stays required. `ci/check-no-prod-secret-names.py` needs no
change (new names).

### 7.3 Compose

`compose/qd-execution.yaml`: both services (`execution` and the job service) mount all four key files
(`:46-47`, `:93-94` plus two lines each; top-level `secrets:` at `:120-121` plus two). Both set
`QD_ACCOUNT_REF`. `compose/qd-options-clone.yaml` mounts `/srv/quantdesk/owner/options-clone:/data/owner:ro`.
The stack and fullstack test composes and `tests/test_render_secrets.sh` / `tests/test_secrets_manifest.py` (which
name `alpaca_live` today) gain the paper pair and the `absent-ok` kind.

### 7.4 Docs and runbooks

- `docs/architecture.md:16-18`, `:135`, `:170`: wording per the decision draft; the policy row shows the new shape.
- `docs/secrets.md:34-35`, `:82`, `:95-96`; manifest header `:5-8`; checker docstring `:4-11`.
- New `docs/runbooks/paper-account.md`: the owner's pre-flight (section 11) and the swap (section 13).
- `docs/decisions/D-032-paper-account.md` once the owner accepts the record.

## 8. The api

- `api.json` gains required top-level `"env": "live" | "paper"` (core `parse_environment`; no default; missing or
  bad → `StartupError`). One account at a time: `account_refs` should hold one ref (owner question Q11 whether to
  enforce exactly one).
- `ArmRequest` gains required `env` (what the owner's dialog showed). The arm handler refuses `ENV_MISMATCH` (422,
  audited refusal like the others) when `req.env != cfg.env`.
- `control.py:283`: `"env": cfg.env.value` — never a literal, never a default.
- Ingest: `SCHEMA_OF["snapshot"] = "quantdesk/snapshot@2"` (`ingest.py:65`); an `@1` snapshot is refused with the
  existing invalid path.
- Re-vendor core v0.4.0 contracts and pin.
- No other api code reads `env`; an isolation test like 6.5 (no comparison with an env value outside `config.py` and
  the arm handler).

Three owner-written sources must agree before anything is sent: the policy (execution), `api.json` (the api), and what
the owner saw in the dialog (from the snapshot). Execution's `ENV_MISMATCH` is the last word.

## 9. The console

- Re-vendor, `pnpm contracts:write`; `src/gen/snapshot.ts` gains `env`.
- **Env badge on every page**, in `desk-banner.tsx` (rendered by `layout.tsx`), per account, from that account's
  latest snapshot: icon **and** word, never colour alone (rule 7):
  - `PAPER` with its own icon and colour;
  - `LIVE` with its own icon;
  - `Environment unknown` when there is no snapshot, it fails validation (an old `@1` row does), or `env` is missing.
    Never shown as live.
  - A late snapshot shows its word **and** the late marker ("PAPER, late"), as every late figure does.
- **Arm dialog** (`control-bar.tsx`): after an account is picked, the dialog shows that account's env from a fresh
  snapshot. `ArmReview` (`:453`) reads, by env: paper — "You are arming **PAPER** trading on {ref}: the broker's paper
  account. Treat every figure as real money."; live — the current real-money sentence; unknown or late — no review, the
  send is not offered, and the dialog says why. The request body carries `env`. The form still has no default dollar
  figure.
- The control result shows the api's `ENV_MISMATCH` refusal like every other refusal (rule 8).
- Pages, logs and charts: unchanged (no account number, no symbol in charts).
- Visual snapshots re-made from CI's `visual` artifact (paper, live, unknown banner; the three dialog states).

## 10. The 0.25 × equity cap on paper, and the limits the owner must set

`Limits.equity_fraction = 0.25` (`risk/limits.py:13`) caps one entry at a quarter of **equity read fresh**. Sizing
takes the least of the engine budget left, equity × 0.25, buying power (options buying power for options), the
per-trade loss, and gross left (`guard.py:165-180`, `risk/sizing.py`). On the live account the equity term **binds**
(go-live checklist, "The sizing rule binds"). On a fresh paper account with the broker's default balance it is far
above any live-sized trade, and so are buying power and the margin checks: **on paper they never
refuse what live would refuse**. The binding limits on paper are then only the owner's arming figures. To resemble
live, the owner sets these fields of every paper arming at the figures he would use live (names only; the figures
are his):

| Where | Fields |
|---|---|
| arming record (`control.schema.json` `arm`) | `budgets[].usd` per engine, `per_trade_max_loss_usd`, `per_day_max_loss_usd`, `per_week_max_loss_usd`, `max_positions`, `max_gross_usd`, `expires_at` |
| `api.json` `ceilings` | `per_engine_budget_usd`, `total_budget_usd`, `per_trade_max_loss_usd`, `per_day_max_loss_usd`, `per_week_max_loss_usd`, `max_positions`, `max_gross_usd`, `max_arm_hours` |

Not covered by those fields and therefore **not** like live on a large paper balance: the equity × 0.25 term, buying
power, the intraday-margin checks (`risk/margin.py`), and the concentration cap only through `max_gross_usd`.
**Recommendation (Q2):** if Alpaca lets the owner set the paper account's balance (a reset with a chosen amount;
unverified here), set it to the live funding recorded in the go-live checklist; then every sizing term behaves as live.
No code changes either way: `equity_fraction` is the same number in both environments.

## 11. Owner pre-flight for the paper account (runbook, before the first paper arming)

1. Open the new paper account under the owner's login; it is not a lab account and not the account of market-data's
   data key. Read its number in the Alpaca dashboard (it must start with `PA`).
2. Account configuration, as done for live (go-live checklist rows of 2026-12-05): short selling **off**, maximum
   margin multiplier **1x**; options trading level **2 or more**. Then `GET /v2/account` must show `multiplier` "1",
   `shorting_enabled` false and both options levels >= 2, or arming refuses `ACCOUNT_FACTS_MISMATCH` (Q3).
3. Optional, Q2: set the paper balance to the live funding.
4. Create the key pair; put it in Secret Manager as `qd-execution-alpaca-paper-key-id` / `-secret-key`. Leave the live
   pair with no enabled version.
5. In the deploy window (section 12): write `accounts.json` (`env: paper`, the one ref and number, the deny list),
   `api.json` (`env: paper`, `account_refs`), the compose `QD_ACCOUNT_REF` value, and options-clone's `account.yaml`.
6. `sudo qd-proxy-check` (before execution starts), `sudo qd-render-secrets`, then deploy.
7. Disarmed check: the console shows `PAPER` on every page; execution's health is ok; no `ACCOUNT_*`, `BROKER_KEY_*`
   or `ENV_*` code anywhere.

## 12. Release and deploy order

The paper release ships **after** this weekend's live-path releases (core v0.3.1 and the execution, api, console,
market-data releases already planned). Deploy Monday 20:00 New York or later, disarmed.

PRs, in dependency order (size: S < 1 day of review, M, L):

| # | Repo | PR | Size | Needs |
|---|---|---|---|---|
| 0 | research | `QD-` record: the start-up account check and `ACCOUNT_UNVERIFIED` / `ACCOUNT_NOT_PAPER` gates (they can block entries, and the unverified state holds exits until the account is read) | S | owner accepts |
| 1 | handbook / infra | D-032 filed by the owner (this PR's draft) | S | owner |
| 2 | core | `feat(config,safety,contracts)`: `Environment.PAPER`, paper hosts, `read_broker_keys`, policy `env` + exactly one account + deny non-empty, `ACCOUNT_NOT_PAPER`, control env enum, snapshot `@2` with required `env`, lock; AGENTS rule 1, README | M-L | two reviews (rule 6) |
| 3 | core | tag `v0.4.0` on `integration`; release PR to `main` | S | owner merges |
| 4 | api | core v0.4.0 + re-vendor; `api.json` `env`; arm `env` from config and request check; ingest `@2`; isolation test; AGENTS rule 1 | M | 3 |
| 5 | console | re-vendor + gen; env badge; arm dialog by env; request `env`; e2e with mock `@2` (paper, live, missing); visual snapshots; AGENTS rules 1 and 4 | M | 3, 4 (request shape) |
| 6 | research | re-vendor the snapshot schema copy; label rows by `account_ref`/`env` so paper never feeds a live evidence gate | S | 3 |
| 7 | execution | core v0.4.0 + re-vendor; wiring 6.1; `QD_ACCOUNT_REF` required; start-up check 6.2; snapshot `env`; isolation test; `check_no_paper_host` word rule; `red_green.py` entries; AGENTS rule 1, README; mutation gate | L | 0, 3; freeze lift |
| 8 | options-clone | `account_ref` from the owner file `/data/owner/account.yaml`, required; out of the baked YAML | S | none |
| 9 | infra | squid, `qd-proxy-check`, `tests/proxy`; manifest (4 lines `absent-ok`); checker and its tests; render test; stack/fullstack composes; compose mounts, `QD_ACCOUNT_REF`, options-clone owner folder; docs; runbook; AGENTS rule 1 | M | 7 (secret names), 8 |
| 10 | gap-hunter | `account_ref` settable (and required) in the owner overlay | S | before it is unparked |
| 11 | all | release PRs `integration` → `main` | S each | owner merges |

Deploy, one disarmed window, in this order (the policy and `api.json` edits are part of the step that reads them,
because the old binaries refuse the new keys):

1. Infra checkout (proxy config, manifest, compose); `qd-proxy-check`; `qd-render-secrets`.
2. Owner edits `api.json` (`env`, `account_refs`); deploy api, then console. From here until step 3 the api refuses
   the old execution's `@1` snapshots: the console shows the account `Environment unknown` / late and the api's
   dead-man check may page. Expected; minutes.
3. Owner archives nothing yet (first paper start), writes `accounts.json` (`env: paper`), runs the journal `init` for
   the paper ref (a new ref has no journal), deploys execution.
4. Owner writes `/srv/quantdesk/owner/options-clone/account.yaml`; deploy options-clone.
5. Section 11 step 7.

**Schedule risk.** Item 7 alone is two reviews plus a mutation run (about two hours each) after core is tagged; Tue
22 is possible only if core is tagged by Sunday night New York. Wed 23 is the realistic first armed paper session (Q10).

## 13. The swap to live later (exact, fail-closed)

Preconditions: the paper desk disarmed; no position and no working order on the paper account (broker view and the
console agree); the day's end-of-day reconcile clean; no kill or latch pending a decision.

1. `qd-kill 1` (no entries) so nothing can start while the pieces move.
2. Stop execution and its jobs, options-clone (and gap-hunter if running).
3. Move `/srv/quantdesk/execution` aside whole to a dated folder (journal, trades, latches, deliveries, markers); keep
   its backup. Nothing is deleted.
4. Secret Manager: disable every version of the paper pair; add the live pair.
5. `accounts.json`: `env: live`, `allow: {"live-main": "<live number>"}`, `deny` += the QuantDesk paper account.
6. `api.json`: `env: live`, `account_refs: ["live-main"]`. Compose `QD_ACCOUNT_REF=live-main` for execution;
   `live-main` in options-clone's `account.yaml` and gap-hunter's overlay.
7. `qd-render-secrets` (the paper files become the marker); deploy api; `journal init` for `live-main`; start execution;
   start the engines.
8. Disarmed checks: the console shows `LIVE` on every page; the arm dialog shows the real-money sentence; health ok.
9. `qd-kill clear` with its reason code. Arm only per the go-live checklist.

Every way to get it wrong refuses:

| Mistake | Refusal |
|---|---|
| policy `env` missing, unknown, or the file still has only `allow`/`deny` | `ACCOUNT_POLICY_INVALID`, execution does not start |
| policy `allow` has two entries (paper and live) | `ACCOUNT_POLICY_INVALID` |
| `env: live` with a `PA` number, or `env: paper` with a non-`PA` number | `ACCOUNT_POLICY_INVALID` |
| `deny` empty | `ACCOUNT_POLICY_INVALID` |
| `QD_ACCOUNT_REF` unset, or not the policy's ref | `ACCOUNT_REF_NOT_ALLOWED`, no start |
| the env's key pair not rendered (marker) | `BROKER_KEY_ABSENT`, no start |
| paper versions not disabled: both pairs hold values | `BROKER_KEY_AMBIGUOUS`, no start |
| live key on the paper host or the reverse (env and key disagree) | the broker refuses the key (401/403 expected, unverified): `ACCOUNT_UNVERIFIED`, nothing sent, arming refused, paged |
| the key opens another account (the lab's, market-data's, the old paper one) | `ACCOUNT_MISMATCH` / `ACCOUNT_DENYLISTED` / prefix code: refuse to start, URGENT page |
| `api.json` env differs from the policy | execution refuses the arming: `ENV_MISMATCH` |
| the dialog's env (from the snapshot) differs from `api.json` | api 422 `ENV_MISMATCH` |
| no fresh snapshot, or an `@1` one | console `Environment unknown`; arming not offered |
| old journal left in place | **new check:** the journal header's `account_ref` is not the configured one: `JOURNAL_ACCOUNT_MISMATCH`, no start (no such check exists today: the header is written at `outbox/journal.py:123` and never compared) |

Each row is a red/green test in the repo that owns the refusal (section 15).

## 14. What paper does NOT prove

- **Fills.** The paper engine fills against the quote with no queue, no market impact and its own partial-fill rules;
  live fills, slippage and TCA will differ. Paper P&L is an upper bound on execution quality, not evidence of it.
- **Stops.** Whether and when a resting stop (stock or option) triggers and fills, and the stop-limit cases in
  `docs/alpaca-facts.md` "Unverified", may behave differently from live routing; `stop_slip` latches calibrated on paper
  do not carry over.
- **Do-not-exercise, exercise and assignment.** The paper account's handling of DNE instructions, auto-exercise and
  assignment deliveries is not proof of the live account's (go-live checklist already asks Alpaca support about DNE on
  the live account).
- **Account facts and margin** on a balance that is not the live funding (section 10); fees and regulatory charges;
  corporate actions; halts as the live venue applies them; order rejections the live venue sends.
- **Rate limits and the shared login** are only partly exercised: the paper account has its own key.
- **What it does prove:** the deployed stack end to end with real market data (market-data is the same in both),
  arming, the guard, sizing within the owner's figures, the outbox, the trade-update stream, protection resting at the
  broker, reconcile, kills, pages, the console, and the owner's own operating routine.

Paper sessions are rehearsal evidence. Whether they count toward P5's clean sessions or any `QD-` evidence gate is
owner question Q7 (recommendation: no).

## 15. Tests each repo adds (red then green)

Each named test fails without its change (AGENTS rule 9) and gets a red/green entry where the repo keeps one.

**core**
- `test_d032_environment_has_live_and_paper_only` (and `parse_environment` refuses `Live`, `PAPER`, blank, `sandbox`).
- `test_d032_paper_hosts_are_trading_only` (`base_url_for(PAPER, DATA)` raises `HOST_NOT_IN_ENV`; LIVE hosts unchanged).
- `test_m1_...no_paper_host...` amended: `paper-api` may appear only in `config.py`.
- `test_d032_read_broker_keys_absent` / `_ambiguous` / `_marker_counts_as_absent` / `_other_pair_missing_is_fine`.
- `test_d032_policy_requires_env`, `_exactly_one_allow`, `_deny_non_empty`, `_prefix_direction_paper`,
  `_prefix_direction_live`, `_extra_key_refused`.
- `test_d032_violations_account_not_paper`, `test_d032_violations_account_is_paper_live_unchanged`.
- `test_d032_env_mismatch_record_vs_policy` (paper record, live policy; live record, paper policy; a string `"paper"`).
- `test_d032_control_env_enum`, `test_d032_snapshot_v2_requires_env`, `test_d032_snapshot_v1_refused_by_v2`.

**execution**
- `test_d032_env_comes_from_policy_only` (no environment variable or setting selects it).
- `test_d032_account_ref_required_and_equal_to_policy`.
- `test_d032_paper_policy_builds_paper_host_and_reads_paper_keys`; `test_d032_live_policy_unchanged_hosts`.
- `test_d032_startup_mismatch_refuses_to_start` (each violation code), `test_d032_startup_unreadable_starts_unverified`,
  `test_d032_unverified_refuses_every_send` (entry, exit, cancel, protect), `test_d032_first_good_read_verifies`.
- `test_d032_snapshot_carries_env`; `test_d032_env_isolation` (6.5); `test_d032_no_paper_word_in_src_but_provenance`.
- `test_d032_f5_not_relaxed_on_paper` (a paper account with multiplier "4" refuses `ACCOUNT_FACTS_MISMATCH`).
- `test_d032_old_journal_ref_refused`.

**api**
- `test_d032_config_env_required`, `test_d032_arm_record_env_from_config`, `test_d032_arm_request_env_mismatch_422`,
  `test_d032_ingest_refuses_snapshot_v1`, `test_d032_env_isolation`.

**console** (`test/unit`, `test/e2e` against the mock api)
- env badge: paper, live, missing, invalid (`@1`), late → word and icon each; unknown never renders `LIVE`.
- arm dialog: paper sentence; live sentence; unknown blocks the send; request body carries `env`; `ENV_MISMATCH`
  shown as a refusal with its audit line.

**infra**
- `check-secrets-manifest`: the broker pairs must be `absent-ok` and execution-only (a fixture rendering
  `qd_alpaca_paper_*` for market-data fails).
- `tests/test_render_secrets.sh`: a disabled paper pair renders the marker, never leaves the old value.
- `tests/proxy/run.sh`: execution reaches `paper-api.alpaca.markets`; market-data and api do not.
- compose check: execution's two services set the same `QD_ACCOUNT_REF`; options-clone mounts its owner folder.

**options-clone, gap-hunter**: `account_ref` from the owner's file (options-clone `account.yaml`, gap-hunter's
overlay), required, pattern-checked; none left in the baked YAML; a missing file refuses to run.

## 16. Open questions for the owner

- **Q1** `account_ref`: `paper-main` for paper and `live-main` at the swap (recommended; every contract takes the ref
  by core's pattern, never a const), or `live-main` throughout?
- **Q2** Can the paper balance be set to the live funding? If yes, do it (recommended).
- **Q3** Can the paper account be configured to multiplier 1x, shorting off, options level >= 2? If not, the desk
  refuses to arm on paper; the design does not relax F5 by env.
- **Q4** Snapshot `@2` (required `env`, minutes of "unknown" during the deploy) as designed, or an optional `env` in
  `@1` first (no gap, required later)?
- **Q5** The unverified state holds every send, exits included, until the account is read. Accept, with the `QD-`
  record (PR 0) and a freeze lift for execution?
- **Q6** `deny` must be non-empty: confirm the numbers to list (the lab's paper accounts and the account behind
  market-data's data key).
- **Q7** Do paper sessions count toward P5's clean sessions or any evidence gate? (Recommendation: no.)
- **Q8** Keep the live trading host allowed in the proxy while on paper (recommended, simpler swap), or allow only the
  current env's host and change the proxy at the swap?
- **Q9** Should pages carry the env word (`PAPER`)? (Recommended; no number, no symbol.)
- **Q10** First armed paper session Tue 22 or Wed 23? (Wed 23 realistic.)
- **Q11** Should `api.json` `account_refs` be limited to exactly one ref?
- **Q12** Where is D-032 filed: the handbook log row, infra's `docs/decisions/`, or both (as drafted)?
- **Q13** The weekend worker rules and every repo's rule 1 ban a "paper profile". This design is built so that it is
  not one (no flag, no branch in the order path), but the words must change before any PR here is opened: D-032 does
  that.
