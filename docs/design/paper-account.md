# Design: QuantDesk on the owner's own Alpaca paper account

- **Status:** **accepted by the owner, 2026-12-19** (about 01:10 UTC, in the lead's session), with every recommended
  answer (section 16). Revised the same day after an independent audit of `bb578ad` (blockers B1-B3, high H4-H6 and
  the medium items; section 21 lists each and where it is answered). Nothing here is built yet. The decision is filed as
  [D-032](../decisions/D-032-paper-account.md) here and as the D-032 row of the handbook's `docs/decisions.md`.
- **Owner decision this follows (2026-12-19):** QuantDesk's real stack trades the owner's **own new** Alpaca paper
  account, armed, from **Wed 23 Dec 2026** (New York; Q10), and treats paper money as live money. Later the owner swaps
  in the live key. Monday 21 stays a disarmed rehearsal. These changes ship as a **separate release after this
  weekend's live-path releases**, deployed Monday 20:00 New York or later. No flag and no mode switch in the order path.
  Nothing is imported from the lab.
- **Amended by the owner, 22 Dec 2026 New York (23 Dec Sydney).** This design is left as written. Three points of it
  no longer hold, by the amendment at the end of [D-032](../decisions/D-032-paper-account.md): the paper account is
  an **existing** one (the account ending JU0, formerly the Trading Lab's stock bot account), not a new one, so
  section 11 step 1 and the deny-list wording do not apply to it; its balance is **not** reset to the planned live
  funding (section 11 step 2 and Q2 are dropped); and Wed 23 Dec is armed only if every gate of
  [../handover/deploy-paper-2026-12-22.md](../handover/deploy-paper-2026-12-22.md) passes, otherwise that session runs
  disarmed and the first armed session is Mon 28 Dec.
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
| account facts check: multiplier "1", shorting off, options level >= 2 | true, at `guard.py:221-230` (`account_fact_codes`), limits at `risk/limits.py:15-17` | becomes "equal to `Limits.account_options_level`" (6.4a, B3) |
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

**Decided (Q1): a distinct ref, `paper-main`, for the paper period; `live-main` at the swap.**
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

(The alternative, `live-main` throughout, was declined.)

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

Rule 1 and the README lines are amended as section 17 says. `config.py:3-4` docstring: "`Environment` has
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

### 6.2 Account verification, in every process that can send (B1)

**The gate lives in the broker adapter, not in the serve loop.** `AlpacaBroker._send` (`broker/alpaca.py:453`) is
the one path of every POST and DELETE the gateway makes: `place` (`:469`), `cancel` (`:487`) and do-not-exercise
(`:495`). It refuses with `ACCOUNT_UNVERIFIED` (raised before the budget is taken and before any request, so nothing
is sent and nothing needs resolving) until **this process** has verified the account. The flag lives on the adapter
instance, is set only by `verify_account()` below, and is never copied, persisted or inherited from another process.
A test proves no other module can reach the trading routes (the existing `test_broker_isolation.py`, rule 12).

This covers every sender, not only `serve`: the do-not-exercise sweep runs both in serve (`_dne_now`,
`gateway.py:1580`) and in the `expiry-sweep` job (`jobs.expiry_sweep`, `jobs.py:286-312`, via `gw.dne_sweep`,
`gateway.py:1621`), which sends DNE for every expiring option the key's account holds. Without the gate in
`_send`, a job on an unverified or wrong account could send DNE instructions.

`verify_account()`: `GET /v2/account` with the env's key on the env's host, at most 3 tries in about 30 s; the
number is checked with `policy.violations(ref, number)`.

| Result | Action |
|---|---|
| read, `policy.violations(ref, number)` empty | `account_verified = True`; continue |
| read, any violation (mismatch, denylisted, wrong prefix) | **refuse to start**: log, URGENT page with the codes (never the number), exit `REFUSED`. Compose restarts it; it refuses again. A key that opens another account must send nothing at all, exits included: the positions it would act on are not this desk's. |
| not readable (timeout, 5xx, 401/403; a key used on the other environment's host is expected to be refused with 401 or 403, unverified) | **start unverified**: entries off with `ACCOUNT_UNVERIFIED`, arming refused with the same code, and the sender refuses **every** send until a poll's own account read passes the same check. The first passing read sets `account_verified`; a failing one exits `REFUSED` as above. |

The unverified state adds no delay to exits once the broker answers (the check rides the poll's existing account
read), and while the broker cannot be read nothing could be sent anyway. It is still a new gate in front of exits:
see PR 0 in section 12 and its text in section 20 (Q5: accepted).

**Jobs.** Every job (`build(job=True)`) does steps 1-6. A job that can send (at `52d178e` only `expiry-sweep`: no other job in `jobs.py` reaches `place`, `cancel` or DNE;
any future job
that calls `place`, `cancel` or DNE) calls `verify_account()` first and exits `REFUSED` with the codes on a violation
or on an unreadable account (a job has no later poll to retry on; the serve process's own DNE path at `:1580` still
runs). Read-only jobs (`arm-window-check`, `eod-reconcile`, `deliveries-read`, `account-fields`, `pager-check`,
`health`) need no verification because the adapter refuses their sends anyway, and they report `ACCOUNT_*` codes
from `policy.violations` as today.

### 6.3 Snapshot

`env: self.env.value` in every snapshot, schema `quantdesk/snapshot@2`. The `built` log line gains `env` (not a
secret). Pages carry the env word while on paper (Q9: every page text starts `PAPER:`; core's pager takes the word from the
gateway, which takes it from the policy); never the number or a symbol.

### 6.4 What does not change

Guard, sizing, the account-facts check F5 (**never relaxed by env**; one change below, the same in both envs), margin, latches, kills, OMS, protect, reconcile, expiry and DNE, the outbox, the dead-man ping. No module
outside the wiring compares against an environment value.

### 6.4a F5 becomes exact (B3), the same for live and paper

Today F5 requires options level `>= 2` (`risk/limits.py:17`, `risk/guard.py:224`). If the paper account is at a
higher level than live (unverified: what level a new paper account starts at is not documented in
`docs/alpaca-facts.md`), a second sell-stop on the same contracts could open a short option there that live, at
level 2, would refuse. A level other than planned is a different account, so F5 becomes **equal**: both
`options_approved_level` and `options_trading_level` must equal `Limits.account_options_level` (today's
`account_min_options_level`, renamed, value 2, the go-live checklist's Level 2), with multiplier `"1"` and shorting off
as today. The figure stays in execution's `Limits`; no core or policy change. Anything else refuses arming and entries with `ACCOUNT_FACTS_MISMATCH`. It is a change to an
entry gate: it is part of `QD-DEC-0005` (section 20, item 7) and of execution PR 7.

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
- During the paper period both hosts are allowed (Q8): the key only authenticates on its own host, and the account
  check refuses a wrong account.
- **At the swap, `paper-api.alpaca.markets` is removed from squid** (section 13 step 4). This narrows Q8's answer,
  which was about the paper period: once live, the proxy is again an independent layer that only the live host passes,
  as before D-032. **Flagged for the owner** to confirm.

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

- `docs/architecture.md:16-18`, `:135`, `:170`: wording per section 17; the policy row shows the new shape.
- `docs/secrets.md:34-35`, `:82`, `:95-96`; manifest header `:5-8`; checker docstring `:4-11`.
- New `docs/runbooks/paper-account.md`: the owner's pre-flight (section 11) and the swap (section 13).
- `docs/decisions/D-032-paper-account.md` once the owner accepts the record.

## 8. The api

- `api.json` gains required top-level `"env": "live" | "paper"` (core `parse_environment`; no default; missing or
  bad → `StartupError`). One account at a time: `account_refs` holds **exactly one** ref (Q11: decided; more than one refuses
  to start, `StartupError`).
- `ArmRequest` gains required `env` (what the owner's dialog showed). The arm handler refuses `ENV_MISMATCH` (422,
  audited refusal like the others) when `req.env != cfg.env`.
- `control.py:283`: `"env": cfg.env.value` — never a literal, never a default.
- Ingest (H5): for **one release** the api accepts both `quantdesk/snapshot@1` and `@2` (`ingest.py:65` becomes a
  set; each validated against its own schema: core v0.4.0 keeps the current file, frozen, as
  `contracts/snapshot_v1.schema.json` beside the new `snapshot.schema.json` (`@2`), both in the lock, so api and
  console vendor both verbatim). `@1` rows are stored and served with no
  `env`, which readers show as "Environment unknown". The next api release drops `@1`. This removes the deploy-window
  gap in which the old execution's snapshots would be refused.
- Re-vendor core v0.4.0 contracts and pin.
- No other api code reads `env`; an isolation test like 6.5 (no comparison with an env value outside `config.py` and
  the arm handler).

Three owner-written sources must agree before anything is sent: the policy (execution), `api.json` (the api), and what
the owner saw in the dialog (from the snapshot). Execution's `ENV_MISMATCH` is the last word.

## 9. The console

- Re-vendor, `pnpm contracts:write`; `src/gen/snapshot.ts` gains `env` and `src/gen/control.ts:46` (`env: "live"`)
  becomes the `live | paper` union. `src/lib/schemas.ts:12-20` registers both snapshot schemas for one release and adds
  a top-level check: a snapshot whose `env` is absent or not one of the two words is "Environment unknown".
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
**Decided (Q2), an owner action:** if Alpaca lets the owner set the paper account's balance (a reset with a chosen amount;
unverified here), set it to the live funding recorded in the go-live checklist; then every sizing term behaves as live.
No code changes either way: `equity_fraction` is the same number in both environments.

## 11. Owner pre-flight for the paper account (runbook, before the first paper arming)

1. Open the new paper account under the owner's login; it is not a lab account and not the account of market-data's
   data key. Read its number in the Alpaca dashboard (it must start with `PA`).
2. Q2: set the paper balance to the planned live funding (owner action). **A balance reset may give the account a new
   number: read the number again after any reset** and use that one in step 5.
3. **Copy live's whole account configuration (B3).** In `/v2/account/configurations` (the dashboard's account
   settings) the paper account must equal what the live account has, or is planned to have, field by field:
   `max_options_trading_level` (the live level), `no_shorting` (true), `max_margin_multiplier` ("1"), `pdt_check`,
   `dtbp_check` (and any other field the live account sets). Then `GET /v2/account` must show `multiplier` "1",
   `shorting_enabled` false and both options levels **equal** to the live level, or arming refuses
   `ACCOUNT_FACTS_MISMATCH` once 6.4a ships. The owner writes the two configurations side by side in his private
   notes and ticks this before the first arming and after any reset.
4. Create the key pair; put it in Secret Manager as `qd-execution-alpaca-paper-key-id` / `-secret-key`. Leave the live
   pair with no enabled version.
5. In the deploy window (section 12): write `accounts.json` (`env: paper`, the one ref and number, the deny list),
   `api.json` (`env: paper`, `account_refs`), the compose `QD_ACCOUNT_REF` value, and options-clone's `account.yaml`.
6. Copy the current `accounts.json` and `api.json` aside for a rollback (section 12a). `sudo qd-proxy-check`
   (before execution starts), `sudo qd-render-secrets`, then deploy.
7. Before accepting `QD-EXP-0004`: write the arming figures (the fields of section 10's arming row, under `arm`),
   the paper balance (`paper_balance_usd`) and a random `nonce` (32 bytes as 64 hex digits, `openssl rand -hex 32`,
   so the public hash cannot be brute-forced from round dollar figures) into
   `/srv/quantdesk/policy/paper-figures.json` (root-owned, 0600, never in a repository), and write its `sha256sum`
   into the record's `paper_figures_sha256` (the record is not scored while it is `null`). The figures stay out of every repository and out of
   research: only the evening command (root) reads the file, and it stages the hash and per-field booleans, never a
   figure (section 19.2).
8. Disarmed check: the console shows `PAPER` on every page; execution's health is ok; no `ACCOUNT_*`, `BROKER_KEY_*`
   or `ENV_*` code anywhere.

## 12. Release and deploy order

The paper release ships **after** this weekend's live-path releases (core v0.3.1 and the execution, api, console,
market-data releases already planned). Deploy Monday 20:00 New York or later, disarmed.

PRs, in dependency order (size: S < 1 day of review, M, L):

| # | Repo | PR | Size | Needs |
|---|---|---|---|---|
| 0 | research | `QD-DEC-0005` (section 20): the account gate on every send, `ACCOUNT_NOT_PAPER`, the exact F5 options level | S | owner accepts |
| 0b | research | `QD-EXP-0004`: the pre-registered armed-paper record (section 19.4), written by the research worker; accepted before Wed 23's session | S | owner accepts |
| 1 | handbook / infra | D-032 filed (infra `docs/decisions/D-032-paper-account.md`, handbook log row) | S | owner merges |
| 2 | core | `feat(config,safety,contracts)`: `Environment.PAPER`, paper hosts, `read_broker_keys`, policy `env` + exactly one account + deny non-empty, `ACCOUNT_NOT_PAPER`, control env enum, snapshot `@2` with required `env` and the frozen `snapshot_v1.schema.json` beside it, lock; AGENTS rule 1, README | M-L | two reviews (rule 6) |
| 3 | core | tag `v0.4.0` on `integration`; release PR to `main` | S | owner merges |
| 4 | api | core v0.4.0 + re-vendor; `api.json` `env`; arm `env` from config and request check; ingest accepts `@1` and `@2` (H5); isolation test; AGENTS rule 1 | M | 3 |
| 5 | console | re-vendor + gen; env badge; arm dialog by env; request `env`; `schemas.ts` both snapshot schemas + top-level env check; e2e with mock `@2` (paper, live) and `@1` (Environment unknown); visual snapshots; AGENTS rules 1 and 4 | M | 3, 4 (request shape) |
| 6 | research | re-vendor the snapshot **and control** schema copies (`src/quantdesk_research/schemas/core/`); label rows by `account_ref`/`env` so paper never feeds a live evidence gate | S | 3 |
| 7a | execution | core v0.4.0 + re-vendor; wiring 6.1; `QD_ACCOUNT_REF` required; the send gate in `_send` and `verify_account()` in serve and every sending job (6.2, B1); F5 options level equal to the policy (6.4a, B3); `JOURNAL_ACCOUNT_MISMATCH`; snapshot `env`; isolation test; `check_no_paper_host` word rule; `red_green.py` entries; AGENTS rule 1, README; mutation gate | L | 0, 3; freeze lift |
| 7b | execution | the report's inputs (19.0, H4): `protected` / `protect_missing` / `rerested` order events, an end-of-day result file every run, a page ledger; red/green; mutation gate | M | 7a |
| 8 | options-clone | `account_ref` from the owner file `/data/owner/account.yaml`, required; out of the baked YAML | S | none |
| 9 | infra | squid, `qd-proxy-check`, `tests/proxy`; manifest (4 lines `absent-ok`); checker and its tests; render test; stack/fullstack composes; compose mounts, `QD_ACCOUNT_REF`, options-clone owner folder; docs; runbooks (pre-flight, first start, rollback 12a, swap); AGENTS rule 1 | M | 7a (secret names), 8 |
| 10 | gap-hunter | `account_ref` settable (and required) in the owner overlay | S | before it is unparked |
| 11 | all | release PRs `integration` → `main` | S each | owner merges |
| 12 | api, console | drop snapshot `@1` (next release, after execution sends `@2`) | S | 7a deployed |
| 13 | infra | at the swap: remove `paper-api.alpaca.markets` from squid and `qd-proxy-check` | S | the swap |

Deploy, one disarmed window, in this order (the policy and `api.json` edits are part of the step that reads them,
because the old binaries refuse the new keys):

1. Infra checkout (proxy config, manifest, compose); `qd-proxy-check`; `qd-render-secrets`.
2. Owner edits `api.json` (`env`, `account_refs`); deploy api, then console. The api still accepts the old
   execution's `@1` snapshots (H5); the console shows "Environment unknown" until step 3.
3. **First paper start: move live-main's execution state aside (B2).** The journal path is fixed
   (`/srv/quantdesk/execution/journal/execution.jsonl`), `init` refuses when a journal exists
   (`__main__.py:118-127`), and the new `JOURNAL_ACCOUNT_MISMATCH` refuses a `live-main` journal under `paper-main`.
   The host may already hold a `live-main` journal from the rehearsals. On the host, as the owner:
   1. Check first, and stop if either is not empty: the console and `sudo qd-status` show no open position and no
      working order for `live-main`; the live account in the Alpaca dashboard shows no position and no open order.
   2. `sudo qd-kill 1` (it writes `/srv/quantdesk/control/ROOT`, outside the folder moved below, so the kill
      survives the move). Stop the job timers and the gateway:
      `sudo systemctl stop 'qd-execution-*.timer'` (unit names from `bin/qd-render-units`), then
      `sudo docker compose -p qd-execution -f /srv/quantdesk/infra/compose/qd-execution.yaml down`.
   3. `sudo mv /srv/quantdesk/execution /srv/quantdesk/execution.live-main.$(date -u +%Y%m%dT%H%MZ)` and
      `sudo install -d -o 10020 -g 10020 -m 0750 /srv/quantdesk/execution` (the old folder stays, and stays in the
      backups; nothing is deleted).
   4. Write `accounts.json` (`env: paper`, the one ref and number, the deny list).
   5. Initialise the `paper-main` journal with the digest about to be deployed, then deploy (the order and command
      of `docs/runbooks/owner-p1-checklist.md` "Journals first"):
      ```bash
      sudo env QD_IMAGE_EXECUTION=ghcr.io/algorythmos-ai/quantdesk-execution@sha256:<DIGEST> \
        docker compose -p qd-execution -f /srv/quantdesk/infra/compose/qd-execution.yaml \
        run --rm --no-deps --name qd-execution-init job init
      sudo qd-deploy execution sha256:<DIGEST>
      sudo systemctl start 'qd-execution-*.timer'
      ```
      `qd-kill clear` only after section 11 step 8 passes.
4. Owner writes `/srv/quantdesk/owner/options-clone/account.yaml`; deploy options-clone.
5. Section 11 step 8.

If anything fails, the rollback is section 12a.

**Critical path (hours of work and review, one worker per repo):** PR 0 written (1) → core PR 2 built and tested
(4) → CI and two reviews (3) → tag and release (1) → execution 7a built with red/green (8) → `make ci` and mutation
(2-3) → two reviews (3) → 7b (4) → mutation and review (3) → release PRs and owner merges (2) → deploy window with
section 12 step 3 (2): **about 33 hours**. Execution is serial behind its weekend queue (#42, #43, `sell_to_close`, the
stale-calendar refusal: about 8-10 hours of mutation runs), so the realistic elapsed time is **about 41-45 hours**
from now (Sat 2026-12-19 about 01:40 UTC), which still lands inside Monday's deploy window (from Tue 01:00 UTC). api,
console, research and options-clone run in parallel and are not on the path; infra PR 9 needs 7a's secret names and
runs beside 7b. If 7b slips, Wed 23 may still arm
with R1, R3, R4 and R5 reporting `UNKNOWN`; the owner decides. The first
armed paper session is **Wed 23** (Q10: decided). Its preconditions: every PR above released and deployed, section 11
done, `QD-DEC-0005` and `QD-EXP-0004` accepted, Tuesday's disarmed run clean.

## 12a. Rollback of the paper release (H6)

The old binaries refuse the new files: an old execution refuses to **start** on a policy with `env`
(`AccountPolicy.from_file`, core `safety.py:130`, reached from `runtime.py:239` and `__main__.py:146`), and an old
api refuses `env` in `api.json` (`_Strict`). So a rollback restores the files **with** the images, in this order,
disarmed:

1. If the new execution still runs and can trade, flatten on it first (the owner's kill 3), so nothing is left open.
   Then `sudo qd-kill 1`; disarm if armed. **Any paper position still open stays only on the stops resting at the
   broker until the owner closes it in the Alpaca dashboard or rolls forward**: the old image has neither the paper
   host nor the paper key, so no QuantDesk exit, flatten or DNE reaches it.
2. Stop execution and its job timers; stop options-clone's timers.
3. Restore `accounts.json` and `api.json` from the owner's copies taken before the deploy (the two-key policy and the
   api file without `env`), and the compose `QD_ACCOUNT_REF` value.
4. Infra's previous checkout (proxy, manifest, compose), then `sudo qd-render-secrets`, so the old image finds the
   live key files and not the absent marker.
5. Always move the `paper-main` folder aside and put the `live-main` folder back (`mv /srv/quantdesk/execution
   /srv/quantdesk/execution.paper-main.<UTC time>`, then `mv` the dated `live-main` folder back): the old image has no
   journal-account check and would append to the paper journal.
6. `sudo qd-rollback execution`, then `sudo qd-rollback api` (it steps the schema down itself if needed), then
   `sudo qd-rollback console`.
7. Check health, `qd-status`, the console; `qd-kill clear` only when the broker view and the journal agree.

The owner keeps a copy of both files from before the deploy (section 11 step 6 makes the copies).

## 13. The swap to live later (exact, fail-closed)

Preconditions: the paper desk disarmed; no position and no working order on the paper account (broker view and the
console agree); the day's end-of-day reconcile clean; no kill or latch pending a decision.

1. `qd-kill 1` (no entries) so nothing can start while the pieces move.
2. Stop execution and its jobs, options-clone (and gap-hunter if running).
3. Move `/srv/quantdesk/execution` aside whole to a dated folder (journal, trades, latches, deliveries, markers); keep
   its backup. Nothing is deleted.
4. Secret Manager: disable every version of the paper pair; add the live pair. Infra: the release that removes `paper-api.alpaca.markets` from `squid.conf` (and from `qd-proxy-check`'s allowed
   list, turning it into a denied check) is checked out; `sudo qd-proxy-check` shows execution denied the paper host.
5. `accounts.json`: `env: live`, `allow: {"live-main": "<live number>"}`,
   `deny` += the QuantDesk paper account.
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
- **Release #37's open condition is not settled by paper.** Execution #37 was released to `main` on the condition that a
  second sell-stop is refused on the **live** account (or `position_intent` ships) before it is deployed. A refusal, or
  an acceptance, on the paper account says nothing about the live account's options level and routing: that condition
  stays open until it is checked on live.
- **Market-data's relays read paper.** Market-data gets the calendar, the clock, assets and option contracts through
  execution's relay on the trading host (`compose/qd-execution.yaml:3`, `:27`), so on paper they come from
  `paper-api.alpaca.markets`. Calendar and clock are expected to match; asset flags (tradable, shortable, easy to
  borrow) and option-contract lists may differ from live. Market data itself (quotes, trades, SIP, OPRA) comes from the
  data hosts with market-data's own key and is the same.
- **What it does prove:** the deployed stack end to end with real market data (the data streams are the same in both),
  arming, the guard, sizing within the owner's figures, the outbox, the trade-update stream, protection resting at the
  broker, reconcile, kills, pages, the console, and the owner's own operating routine.

Paper sessions are rehearsal evidence. They do **not** count toward P5's clean sessions or any `QD-` evidence gate
(Q7: decided).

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
- `test_b3_f5_options_level_must_equal_policy` (level 3 refuses; level 2 passes; level 1 refuses).
- `test_b1_send_refused_until_verified` (place, cancel, DNE each refused by `_send` before any request),
  `test_b1_expiry_sweep_verifies_first` (an unreadable or wrong account: the job exits `REFUSED`, no DNE sent),
  `test_b1_verified_flag_is_per_process`.
- `test_h4_protected_events_written`, `test_h4_eod_result_written_every_run`, `test_h4_page_ledger_line_per_page`.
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

## 16. The owner's answers (2026-12-19, accepted with every recommendation)

| # | Question | Answer |
|---|---|---|
| Q1 | `account_ref` | `paper-main` for paper; `live-main` again at the swap |
| Q2 | paper balance | owner action: set to the planned live funding |
| Q3 | account facts | owner action: the paper account's whole configuration equal to live's (section 11 step 3, B3); F5 is never relaxed and its options level becomes exact (6.4a) |
| Q4 | snapshot | `quantdesk/snapshot@2` with required `env`; minutes of "Environment unknown" in the deploy window accepted |
| Q5 | unverified account | accepted: every send, exits included, is held until the account is verified; `QD-DEC-0005` first (section 20) |
| Q6 | deny list | owner action: the lab's paper accounts and market-data's key account; the numbers live only in his private config on the host, never in a repository |
| Q7 | evidence | paper sessions do **not** count toward P5 or any evidence gate |
| Q8 | proxy | the live trading host stays allowed beside the paper host |
| Q9 | pages | pages carry `PAPER` |
| Q10 | first armed paper session | **Wed 23 Dec 2026** |
| Q11 | `api.json` | exactly one `account_ref` |
| Q12 | where D-032 is filed | both: infra `docs/decisions/D-032-paper-account.md` and the handbook log row |
| Q13 | "paper profile" wording | changed by D-032 in every rule 1 (section 17) |

## 17. Wording D-032 amends (moved from the draft record)

Quoted at the commits named; the proposed text replaces the quoted lines. Each repo's change lands in that repo's
own PR (section 12). D-032 is filed (2026-12-19), so these edits may now be made.

### 17.1 Handbook (`algorythmos-handbook@cb7a361`)

- `docs/decisions.md:37` (D-030): **not edited**; the log is append-only. D-032 amends it by its own row, and
  says how each clause now reads:
  - "The `quantdesk-*` repos are built for the owner's one live Alpaca brokerage account": still true of what they are
    built for; under D-032 they may run, one account at a time, on the one paper account the owner opened for them
    until the live key is in.
  - "Only the owner opens and funds the account, holds and enters keys, sets every dollar limit and arms a session":
    unchanged; "the account" now covers both accounts and "keys" both key pairs.
  - "Lessons and experiments run in the paper platform, never on the live account": unchanged. QuantDesk's paper
    account is neither the paper platform nor a place for lab experiments; it runs the desk as it will run live.
  - "`trading-lab-research` stays paper-only under its own AGENTS.md rule 1": unchanged.
- `docs/trading-platforms.md:19-20`
  - Now: "All of it is **paper trading only**. No repo here holds a way to reach a real-money account, with one
    exception recorded in D-030: the `quantdesk-*` repos, described in the QuantDesk section below."
  - Proposed: "All of it is **paper trading only**. No repo here holds a way to reach a real-money account, with one
    exception recorded in D-030 and D-032: the `quantdesk-*` repos, described in the QuantDesk section below."
- `docs/trading-platforms.md:60` heading: "## QuantDesk: the live desk (D-029, D-030)" → "## QuantDesk: the live desk
  (D-029, D-030, D-032)".
- `docs/trading-platforms.md:62-63`
  - Now: "... It is the owner's live-money desk on one Alpaca brokerage account, built next to the paper platform and
    never inside it."
  - Proposed: "... It is the owner's live-money desk on one Alpaca brokerage account, built next to the paper platform
    and never inside it. Until the live key is in, it may trade one paper account the owner opened for it (D-032):
    the same stack and rules, one account at a time, never a lab account."
- `docs/trading-platforms.md:78-79`
  - Now: "2. The paper platform is the lab. Every experiment, drill and lesson runs there on its paper accounts;
    nothing is tested on the live account."
  - Proposed: "2. The paper platform is the lab. Every experiment, drill and lesson runs there on its paper accounts;
    nothing is tested on the live account. QuantDesk's own paper account (D-032) is not a lab account: it runs the
    desk as it will run live, and no lab experiment runs on it."
- `docs/trading-platforms.md:80`
  - Now: "3. The two share the owner's Alpaca login and nothing else: no host, no secrets file, no dashboard, no state."
  - Proposed: unchanged, plus: "QuantDesk's paper account is under that login with its own key pair; the lab's
    accounts are on QuantDesk's deny list."

### 17.2 Rule 1 in each repo's AGENTS.md (the "paper profile" ban)

The shared change: the words "paper profile" are replaced by a definition, so the ban stays and the owner's paper
account is not mistaken for one. **Every repo makes the same two edits, verbatim:** delete "paper profile, " (or
"paper profile,") from the rule-1 list, and append this sentence to rule 1 unchanged:

> "No setting, flag or default selects an environment. The owner's account policy may name `env: paper` for the one
> paper account he opened for QuantDesk (D-032); core derives from it only the trading hosts, the key-pair file names
> and the account-prefix direction, and no code in the order path branches on it (the page prefix, the api's
> `ENV_MISMATCH` check and the console's label may)."

| Repo @ commit | Lines | Now (list in rule 1) |
|---|---|---|
| core @ `3285dcd` | `AGENTS.md:18-20` | "Nothing that ships may contain a shadow mode, paper profile, simulator, fixture switch or dry-run flag." |
| execution @ `52d178e` | `AGENTS.md:18-20` | same as core |
| api @ `dd6c7d4` | `AGENTS.md:19-22` | "... a shadow mode, paper profile, simulator, fixture switch or dry-run flag." |
| market-data @ `2032d5e` | `AGENTS.md:19-21` | same as core (market-data is unchanged by D-032; the wording changes so the rule reads the same everywhere) |
| gap-hunter @ `e277c70` | `AGENTS.md:18-20` | same as core |
| options-clone @ `fc8bd27` | `AGENTS.md:8-10` | "No shadow mode, paper profile, simulator, fixture switch or dry-run flag in `src/`." |
| research @ `968bff0` | `AGENTS.md:8-10` | same as options-clone |
| infra @ `14b1886` | `AGENTS.md:23-24` | "Nothing that ships (scripts installed on the host, compose files, units) has a shadow mode, paper profile, simulator, fixture switch or dry-run flag." |
| console @ `c87f45a` | `AGENTS.md:19-21` | console's list has no "paper profile"; add the sentence for the env badge only |

Core's rule 1 after the two edits, as an example:

> "1. **Real money, no dummies.** Nothing that ships may contain a shadow mode, simulator, fixture switch or dry-run
> flag. No setting, flag or default selects an environment: the owner's account policy may name `env: paper` for the
> one paper account he opened for QuantDesk (D-032); core derives from it only the trading hosts, the key-pair file
> names and the account-prefix direction, and no code in the order path branches on it (the page prefix, the api's
> `ENV_MISMATCH` check and the console's label may). Test doubles live only under `tests/`;
> `scripts/check_no_test_doubles.py` fails the build on any shipped file or folder named `*fake*`, `*stub*`,
> `*shadow*`, `*sim*` or `tests`."

### 17.3 Console rule 4 ("No paper wording")

- `quantdesk-console@c87f45a AGENTS.md:26-28`, last sentence now: "No \"paper\" wording and no production decision ids
  in code."
- Proposed: "No \"paper\" wording and no production decision ids in code, except the environment label (`PAPER`) that
  the console shows from the snapshot's `env` (D-032), in the banner and the arm dialog only."
- `AGENTS.md:3` ("This is the dashboard of a live-money trading platform.") stays.

### 17.4 Core and execution README lines and docstrings

- core `README.md:14`: "`Environment` (only `live`), `base_url_for` (the one place for hosts, M1), ..." →
  "`Environment` (`live`, or `paper` for the owner's own paper account, D-032; chosen only by the account policy),
  `base_url_for` (the one place for hosts, M1), ..."
- core `README.md:74`: "It never contains a paper profile, a simulator, a shadow mode, a dry-run flag or a fixture
  switch." → "It never contains a simulator, a shadow mode, a dry-run flag, a fixture switch, or any setting that
  selects an environment: only the owner's account policy names `live` or `paper` (D-032)."
- core `src/quantdesk_core/config.py:3-4` docstring: "`Environment` has exactly one value, `live`. There is no paper
  profile, ..." → "`Environment` is `live` or `paper` (D-032), named only in the owner's account policy; the two differ
  only in trading hosts, key-pair file names and the account-prefix direction. No simulator, no dry-run switch."
- execution `README.md:3-4`: "**the only service that holds the live trading key**" → "**the only service that holds a
  broker trading key** (the live pair, or the owner's paper pair under D-032, never both)".
- execution `README.md:8-10`: "There is no shadow mode, no paper profile, no simulator and no dry run. The only
  environment is `quantdesk_core.config.Environment.LIVE`; this package holds no broker host of its own." → "There is
  no shadow mode, no simulator and no dry run. The environment (`live`, or `paper` for the owner's own paper account,
  D-032) comes only from the owner's account policy; this package holds no broker host of its own and no code here
  branches on the environment."
- execution `README.md:76-77`: "trade anything but the one live account the owner's arming names; a paper account, a
  denylisted account or an account the policy does not map is refused before every order;" → "trade anything but the
  one account the owner's policy names (live, or under D-032 his own paper account); an account of the wrong kind
  for the policy's `env`, a denylisted account or an account the policy does not map is refused at start and before
  every order;"
- execution `src/quantdesk_execution/config.py:3-5` docstring: "the live key pair ... The environment is LIVE: core
  defines no other, and this package has no setting that could select one" → "the key pair of the policy's `env`
  (core `read_broker_keys`) ... The environment comes only from the owner's account policy; this package has no
  setting that could select one."
- execution `AGENTS.md:3`: "the only holder of the live trading key" → "the only holder of a broker trading key".

### 17.5 Infra architecture and secrets

- `docs/architecture.md:16-17`: "**A live-money desk on Alpaca.** It trades only the login's one live account. The
  paper accounts of the paper production are never touched, and their ids are on a denylist in execution." →
  "**A live-money desk on Alpaca.** It trades one account at a time: the login's live account, or, until the live key
  is in, the paper account the owner opened for QuantDesk (D-032). The paper accounts of the paper production are
  never touched, and their ids are on a denylist in execution."
- `docs/architecture.md:18`: "Nothing that runs has a shadow mode, paper profile, simulator, fixture switch or dry-run
  flag." → "Nothing that runs has a shadow mode, simulator, fixture switch or dry-run flag, and no setting selects an
  environment: only the owner's account policy names `live` or `paper` (D-032)."
- `docs/architecture.md:135` (execution egress): add `paper-api.alpaca.markets (D-032)`.
- `docs/architecture.md:170` (account policy row): the new shape `{"env", "allow" (exactly one), "deny" (non-empty)}`.
- `docs/secrets.md:34-35`, `:82`, `:95-96` and `secrets/manifest:5-8`: the broker pairs are `absent-ok`; core's
  `BROKER_KEY_ABSENT` / `BROKER_KEY_AMBIGUOUS` keep execution down without a usable pair, and with two.
- `ci/check-secrets-manifest.py:4-11` docstring: as above.
- `AGENTS.md:8`: "opens and funds the live account" → "opens and funds the live account and QuantDesk's paper account
  (D-032)".

### 17.6 D-030's wording in each AGENTS.md "Owner-only" list

Each `quantdesk-*` AGENTS.md "Owner-only (D-030)" section stays as is, with its heading changed to "Owner-only
(D-030, D-032)" (infra: "Owner only (D-030, D-032)"). Headings at: core `:5`, execution `:5`, api `:5`, console `:5`,
gap-hunter `:5`, infra `:6`, market-data `:6`, research `:33`, options-clone `:37`. "Opens and funds the brokerage
account" covers both accounts.

### 17.7 Not in a repository

`~/Code/quantdesk/reviews/weekend-worker-rules.md` ("Never ... ship a ... paper profile") is the lead's private note;
the lead updates it with the same definition now that D-032 is filed.

## 18. There is no trailing stop, and D-032 does not add one

Checked with `git grep -n -i trail` at the commits in the header:

- **options-clone `fc8bd27`:** no match in `src/`, `config/` or `contracts/` (the only hits are a test helper's
  docstring and the D-016 rule). The clone exits on its own rules with collared limit sells; its protective stop
  rests at the broker and is not moved by a trailing rule.
- **execution `52d178e`:** no trailing order type and no trailing logic in `src/`. The only hits are `docs/alpaca-facts.md:24`
  (Alpaca's wash-trade rule exempts trailing stops) and `tests/unit/test_oms_ported.py:143-173`, where a ported test
  labels a `protect` stop move `reason="TRAIL"` to exercise the gateway's generic stop move (cancel, confirm, rest;
  `STOP_MOVE_DEFERRED`). The gateway moves a stop only when an engine asks with a `protect` intent.
- **core `3285dcd`:** the intent's order `type` is one of `limit`, `stop_limit`, `stop`, `market`
  (`contracts/intent.schema.json:84-90`): there is no `trailing_stop` type in the contract.
- **gap-hunter `e277c70` (parked, not part of the paper desk):** its own exit rule moves the stop under each completed
  five-minute low (`src/quantdesk_gap_hunter/decision.py:1599`, `:1009`), sent as ordinary `protect` stop moves. That is
  an engine rule, not a broker trailing order, and it does not run on paper while Gap Hunter is parked.

So "trailing stop" on the paper desk means nothing today. Adding one (a broker `trailing_stop` order, a new contract
type, or a trailing rule in the clone) changes a trading rule: it needs its own `QD-` record, golden replays and the
two reviews, and it is **outside D-032**. Paper may not be used to try one out.

## 19. The daily paper robustness report

What the owner reads after every paper session, to judge the desk as he would judge it live. It is built by the
research worker in quantdesk-research (beside `QD-EXP-0003`'s rehearsal converter, research PR #23) and reads **copies**
of the day's files from the backups: research has no network and never opens a live file. Every check answers
`PASS`, `FAIL` or `UNKNOWN`; a missing or unreadable input is `UNKNOWN`, never `PASS`.

### 19.0 The inputs execution must add first (H4, PR 7b)

Today four checks would read things that do not exist. Execution adds, and until it does those checks report
`UNKNOWN`, never `PASS`:

- **`protected`, `protect_missing`, `rerested` order events** (already in core's `order_event` enum, written by nobody
  at `52d178e`): `protected` when the gateway first sees a protect leg in `RESTING` (`broker/statuses.py:47`) for a
  trade's whole held quantity, with the poll's time; `protect_missing` where it notes `PROTECT_MISSING`
  (`oms/manager.py:462`); `rerested` when a missing stop rests again. Each carries the trade's `intent_id` and the
  stop's ids. These also journal the polls' protection view, which R1 needs.
  Core's `order_event@1` already has every field they need (`intent_id`, `client_order_id`, `broker_order_id`,
  `broker_status`, `reason_code`, `ts`): no contract change.
- **An end-of-day result file every run** (`<data>/eod/<date>.json`: ran at, fills compared, mismatches, the count of
  open broker orders whose client order id the journal does not hold (orphans), code), not
  only `reconcile_block.json` on a mismatch (`reconcile/eod.py:5`, `:22`).
- **A page ledger** (`<data>/pages.jsonl`): one line per page the gateway or a job sent (time, code, priority, which
  channel accepted it, or lost), never a symbol, price or number. Execution pages directly through core's pager, so
  the api's relay never sees its pages.

### 19.1 What it reads

- **Execution's journal** (`/srv/quantdesk/execution/journal/execution.jsonl`, hash-chained; the chain is verified
  first, a broken chain makes every check `UNKNOWN`). Each line is a contract document:
  - `quantdesk/intent@1`: `intent_id`, `engine`, `kind` (`entry`, `protect`, `exit`, `flatten`, `cancel`), the order's
    `type` and prices, `created_at`;
  - `quantdesk/order_event@1`: `event` (`intent_received`, `sent`, `broker_response`, `fill`, `partial_fill`,
    `cancel_requested`, `cancel_confirmed`, `cancel_refused`, `rejected`, `pending_unresolved`, `resolved`),
    `client_order_id`, `broker_order_id`, `broker_status`, `qty_filled`, `avg_price`, `reason_code`, `raw` (the
    broker's answer), `ts`;
  - `quantdesk/control@1`: `disarm` (with `reason_code`) and `lease`.
  The client order id names its leg (`client_order_id(intent, kind, seq)`, core `ids.py:140`: `entry`, `protect`,
  `exit`, `flatten`), so every event is tied to a trade and a leg.
  Note: the contract also defines `protected`, `protect_missing` and `rerested`, but execution at `52d178e` writes none
  of them (`git grep`); the report must not wait for them.
- **Execution's trade store** (`/srv/quantdesk/execution/trades`): per-trade `notes` (`oms/manager.py:120`), e.g.
  `PROTECT_MISSING` (`:462`), `FLATTEN_LADDER_EXHAUSTED`, `FLATTEN_ON_BROKER_MARK`, `STOP_RESIZE_DEFERRED`.
- **Latches** (`/srv/quantdesk/execution/latches`), `reconcile_block.json` (`reconcile/eod.py:22`), `pager-check.json`
  (the 09:05 check).
- **The api's records** (from its database backup): the day's snapshots (`working_orders`, `env` must be `paper`),
  order events, audit rows (arm, disarm, kills), and the alert relay's records of pages sent and which channel took them.

### 19.2 The checks

| # | Check | Reads | Fails when |
|---|---|---|---|
| R1 | **Every fill had a stop resting at the broker within the gateway's own deadline.** | each entry `fill`/`partial_fill`; the trade's `protected` event (19.0); the protect leg's `broker_response` with a status in `RESTING` (`new`, `accepted`, `pending_new`, `accepted_for_bidding`, `partially_filled`; `broker/statuses.py:47`). An OTO leg that is `held` is **not** protection (`statuses.py:11`); latches | no working stop for the filled quantity, or the first working stop later than the gateway's bound: `unprotected_polls_latch` (2) fresh polls (`risk/limits.py:32`, `gateway.py:1439-1483`); or the `unprotected` latch tripped; or a `PROTECT_MISSING` note with no working re-rest by the next poll. The report prints the seconds from fill to resting stop for every trade. |
| R2 | **Every exit was a collared limit.** | each `exit` and `flatten` leg's `sent` and `broker_response.raw` (`type`, `limit_price`) | an exit or flatten order is not `limit`. One exception is listed, never passed silently: a **stock** flatten after the collar ladder is used up, which the gateway may send as `market` when the halt state is known (`oms/manager.py:1149-1163`); options are never market. The report shows each such order as `REVIEW`. |
| R3 | **No orphan or duplicate orders.** | every `sent`, `broker_response`, `pending_unresolved`/`resolved`, `cancel_*`; the gateway's own open-orders read (an orphan count added to the end-of-day result file, 19.0) | a `client_order_id` sent twice; a `sent` with neither a `broker_response` nor a `resolved` by the session's end; two working stops for one trade at once; any broker order the gateway did not send (the snapshot cannot show one: its `working_order.client_order_id` accepts only `^qd-`, so orphans come only from the end-of-day file); a working order left after the flat-by time with no open trade. |
| R4 | **End-of-day reconcile clean.** | the end-of-day result file (19.0); `reconcile_block.json`; `disarm` records | no result file for the date (the job did not run: `UNKNOWN` before 7b, `FAIL` after), mismatches > 0, the block file exists, or a `disarm` with `RECONCILE_MISMATCH`. |
| R5 | **Expected pages were received.** | `pager-check.json`; execution's page ledger (19.0) and the api relay's records (engines and the api); latches, kills, disarms and `protect_missing` events of the day | the 09:05 check did not pass on both channels; a latch, kill, disarm or missing-protection event of the day has no page accepted by a channel; a page lacks the `PAPER` word. Whether the phone rang is the owner's tick, entered in the report by hand. |
| R6 | **The desk was on paper and armed as the owner set it.** | snapshots' `env`; audit `arm` rows; the owner's private `/srv/quantdesk/policy/paper-figures.json` (root-owned, owner-written, never in a repository). The file holds a random 32-byte `nonce` beside the figures. Its only reader is the owner's evening command (`sudo qd-rehearsal`, as root): it hashes the file and compares every arm record in execution's journal for the session with it field by field, and stages for research only the hash and one boolean per field and arm record (equal or not), never a figure | any snapshot with `env` other than `paper`; a staged boolean that says an arming's field differs from the file; the staged hash differs from the one `QD-EXP-0004` records (`FAIL`: the figures changed). The file missing or unreadable is `UNKNOWN`. The report names the field, never a figure. |

### 19.3 What it reports, and to whom

One page per session, `PASS`/`FAIL`/`UNKNOWN`/`REVIEW` per check, the per-trade table behind R1 and R2, and the counts
the lab comparison needs (trades, stops hit, exits by reason, P&L per trade), marked **paper, rehearsal evidence
only** (Q7). A `FAIL` on R1 or R3 means the owner disarms before the next session until the cause is known.

### 19.4 `QD-EXP-0004`: the pre-registered armed-paper record (required before Wed 23)

Written by the research worker in quantdesk-research (`registry/records/experiments/QD-EXP-0004.md`, from
`registry/templates/experiment.md`; `QD-EXP-0003` is the disarmed rehearsal, research PR #22), status `PROPOSED` until
the owner accepts it, and accepted **before** the first armed paper session. It fixes in advance: the sessions it
covers (from Wed 23 until the swap); the engine(s) armed; that the arming figures and the paper balance are the
owner's live-sized figures, kept in his private `paper-figures.json` and named in the record only by its sha256 (no
dollar figure or account number in any repository); the report's checks R1-R6 as the pass mark of each session; the
stop rule (any `FAIL` on R1 or R3: disarm until resolved); what is compared with the lab, entries and exits in both
directions: an entry or exit difference no accepted `QD-DEC` code explains **fails the session** (the owner,
2026-12-19), while P&L is reported and never changes a verdict;
and that it is not evidence for P5 or any `QD-` gate (D-032 item 10). It links `QD-DEC-0005`.

## 20. PR 0: the `QD-DEC-0005` text (for the research worker)

Renumbered 2026-12-19: this record was drafted here as `QD-DEC-0004`; that id went to the lost-page record
(quantdesk-research #25, `page_lost_fail_closed`), so the account gate is `QD-DEC-0005` (quantdesk-research #26).
Proposed file `registry/records/decisions/QD-DEC-0005.md`:

```markdown
---
id: QD-DEC-0005
title: execution verifies the broker account at start and sends nothing until it does
status: PROPOSED
date: "2026-12-19"
---

## Context

D-032 lets QuantDesk trade the owner's own paper account before the live key. The environment now comes from the
owner's account policy, so a wrong key, a wrong host or a wrong account is possible in a way it was not when only one
environment existed. Execution checks the account at arming, at 09:20 and before every entry, but never at start, and
exits, stops and flattens are sent without any account check.

## Decision

1. At start, before the lease and the trade stream, execution reads the broker account with the policy's key on the
   policy's host (at most 3 tries in about 30 s).
2. A read whose account number violates the policy (`ACCOUNT_MISMATCH`, `ACCOUNT_DENYLISTED`, `ACCOUNT_IS_PAPER`,
   `ACCOUNT_NOT_PAPER`, `ACCOUNT_REF_NOT_ALLOWED`) refuses to start, pages URGENT with the codes, and sends nothing.
3. Until **the process that sends** has verified the account, the broker adapter refuses **every** send: entries,
   exits, stops, cancels, flattens and **do-not-exercise instructions**, from `serve` or from any job
   (`ACCOUNT_UNVERIFIED`). A serve that cannot read the account at start stays up unverified (entries off, arming
   refused) until a poll's own read passes; a job that sends (the expiry sweep) verifies first and exits refused if it
   cannot. A failing read refuses as in 2.
4. Under `env: paper` an account number without the paper prefix is `ACCOUNT_NOT_PAPER`, refused at arming, at 09:20,
   before every entry and at start.
5. The journal header's `account_ref` must equal the policy's (`JOURNAL_ACCOUNT_MISMATCH`, no start).
6. F5 requires both of the account's options levels to **equal** execution's `Limits.account_options_level` (2)
   (today: at least 2), so a paper or live account with a higher level than planned refuses arming and entries
   (`ACCOUNT_FACTS_MISMATCH`).
7. No trading number, dollar limit, sizing rule, stop rule or exit rule changes.

## Consequences

- While the broker cannot be read after a restart, nothing is sent; the broker-resting stops keep protecting open
  positions, as they do in any broker outage. Once the broker answers, the check rides the poll's existing read and
  adds no delay to exits.
- A key that opens another account can never send an order, an exit included.
- Measured by the daily paper robustness report (infra `docs/design/paper-account.md` section 19) and by named
  red/green tests in core and execution.
```

## 21. Audit of `bb578ad`, and where each finding is answered

| Finding | Answer |
|---|---|
| B1 DNE gets around the gate | the gate is in `AlpacaBroker._send`; every sending job verifies first (6.2); `QD-DEC-0005` item 3 |
| B2 the first paper start fails on the live-main journal | section 12 step 3: check flat, move `/srv/quantdesk/execution` aside, `init` for `paper-main` |
| B3 paper must copy live's account configuration | section 11 step 3 (owner check, every field); F5 exact (6.4a, PR 7a, `QD-DEC-0005` item 6); release #37's condition not settled by paper (14) |
| H4 report inputs do not exist | 19.0 (PR 7b); R1, R3, R4, R5 corrected; `UNKNOWN` until they exist |
| H5 snapshot strict both ways | the api accepts `@1` and `@2` for one release (8); console schemas and `gen/control.ts`; research's control copy (PR 6) |
| H6 rollback | section 12a; the owner copies both files before the deploy (11 step 6) |
| rule-1 wording | "no code in the order path branches on env" (17.2) |
| squid at the swap | section 7.1 and 13 step 4; narrows Q8 to the paper period; flagged for the owner |
| market-data's relays | section 14 |
| re-read the number after a reset | section 11 step 2 |

