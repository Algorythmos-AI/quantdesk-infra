# quantdesk-core: re-review of the fix commits (R1–R30 follow-up)

- Repo: `../quantdesk-core`, branch `feat/foundation`.
- Range reviewed: `14eaca4a..20e56707`. The four commits are `114be8f` (ledger, R1), `092708f` (kill, R2 and R3), `7083b7c` (contracts, R8, R9 and R19) and `20e5670` (ops and safety, R4–R7, R11–R13, R22 and minors).
- Method, applied to each required finding:
  - I read the diff.
  - I re-ran the review's original failing input.
  - I tried at least one new way around the fix.
  - I broke the guard by hand and checked that the named test went red, then reverted it with `git checkout`.
- I ran every consumer's test suite against this core (the shared venv's installed copy is byte-identical to `src/`). I also grepped every call site in the other eight repos.
- I did not trust the author's status table. Every probe was reverted. `git status --short` is clean in all nine repos, and nothing was fixed or committed.
- Other agents committed in the consumer repos while I worked. I re-checked the cross-repo findings at these heads: api `648bb96`, execution `62d565f`, infra `9f161f2`, market-data `36c84f7`, options-clone `157bdd4`.
- **`make ci; echo exit=$?` gives `exit=0`**, run twice: ruff, ruff format, mypy --strict (32 files), 375 tests, contract lock, no-test-doubles.
- All account strings below are made up.

## Required findings

| id | verdict | evidence (original input → now) | new way around / residual | guard broken → named test |
|---|---|---|---|---|
| R1 | **verified fixed** | `verify_chain(missing)` gives `["missing"]` and a 0-byte file gives `["empty"]`. `anchor`/`assert_chain` raise `LedgerChainError`. `append` on a missing file raises `LedgerWriteError` and never recreates it. `create` refuses an existing (even empty) file. `verify_anchor(p, "0:GENESIS")` and `"01:…"` / `"١:…"` give False. Across a restart, `create` → `append` → re-open → `append` chains correctly and the old anchor still verifies. | Deleting the journal and calling `create` again gives an intact chain (`[]`). Only `verify_anchor` with an off-host anchor catches that (it gives False). The core part is done; using the anchor at arming is the consumers' job. **Consumer regression:** api `audit.chained_write` creates the journal when it is missing (the pattern R1 forbids, though on api's fallback audit file, not an outbox). **Consumer regression:** options-clone `review.build` calls `ledger.anchor` without a guard. On a missing or torn journal it now crashes with `LedgerChainError` instead of reporting `chain_ok: false`. | `verify missing→[]` → `test_r1_missing_journal_is_broken_and_anchor_refuses` RED. `empty→[]` → `test_r1_zero_byte_…` RED. `r+b`→`a+b` → `test_r1_append_never_recreates_a_lost_journal` RED. Removing `assert_chain` from `anchor` → RED. |
| R2 | **verified fixed** (one untested guard) | `set(3)` then `set(1)` raises `KILL_WOULD_LOWER`, and `read()` stays 3. `lower` needs a reason (`KILL_CLEAR_NEEDS_REASON`) and refuses a non-lowering call (`KILL_NOT_LOWER`). `lower` replaces the file in one rename. | `set(1)` over a corrupt 3 overwrites it, but the corrupt file already read as 1, so this is not a downgrade in effect. `clear` needs only a reason, by design. **The folder lock has no red test:** running `set` and `lower` without `_locked()` stays GREEN. The new `.lock` also breaks cross-uid writers (N3). The host fallback `qd-kill 1` writes ROOT without the lock and can still lower a 3 (infra). `lower` renames first and only then returns the records for the caller to journal. A crash in between leaves a lowering with no journal record: this is R27's ordering problem, now in the dangerous direction. | `current > 99` → `test_r2_set_never_lowers_a_kill` RED. Unlink-then-write in `lower` → `test_r2_lower_needs_a_reason_and_replaces_in_one_rename` RED. No lock → GREEN (no test). |
| R3 | **partly fixed** | `touch KILL` gives `state=1, unreadable=True`. So do `root`, `Root`, `kill.txt`, a sub-folder, a symlink and `ROOT.cleared-…`. | **New way around:** any lower-case name that matches `ENGINE_RE` is taken for another engine's file and skipped. A touched `kill`, `stop`, `halt` or `killswitch` reads as **no kill** (`state=None`). `.kill` is ignored (dot files). **Cross-repo regression (N4):** `qd-kill clear` moves ROOT to `ROOT.cleared-<ts>` in the same folder, and that file now reads as a permanent state-1 kill. | `_stray()` disabled → `test_r3_an_unexpected_file_reads_as_state_1_unreadable[KILL]` RED. |
| R4 | **verified fixed** (new issue in the same commit, N2) | `"01764421800"`, `"0764421800"`, leading or trailing space, `+`, `"\n"`, Arabic-Indic digits and `"²"` all give `""`. The api keys its replay cache on `(kid, int(ts), sig)` (`security.py:_guard_replay`) and passes the same lower-cased dict to `verify`, so duplicate headers cannot split the two. | No new spelling found. | `TS_RE` → `\d{1,12}` → `test_r4_verify_accepts_only_a_ten_digit_ascii_timestamp[01764421800]` RED. |
| R5 | **verified fixed** | Non-ASCII, upper-case or newline-suffixed signatures, a non-str header value, bytes keys, `headers=None`, a non-SecretStr key and an upper-case key id all give `""`, never an exception. | The regexes and the outer `try` cover each other: breaking either alone stays GREEN. | Breaking both (no `try` plus any-sig) → `test_r5_verify_refuses_malformed_signatures_without_raising` RED. No `try` plus `\d{10}` → `test_r4_…[١٧٦…]` RED. |
| R6 | **fixed, with a residual** | `basicConfig(DEBUG)`, then a heartbeat and a notify: no ping key and no topic in any log line. The topic now travels in the ntfy JSON body. `repr(HealthChecks)` hides the key. | healthchecks.io takes the key only in the URL path, so the guard is just a logger level. If a service later sets `httpx` to INFO (dictConfig, or `setLevel`), the key is logged again (verified). The level is also set only when core builds the client; an injected client is not quietened. | No `quiet_http_logs()` → `test_r6_no_key_or_topic_in_any_log_line` RED. Level reset to NOTSET → RED. |
| R7 | **verified fixed** (deploy breaks, N1) | With `SSL_CERT_FILE` and `HTTPS_PROXY` set, `http_client` has `trust_env=False`, `follow_redirects=False` and no mounts. The proxy is explicit and validated. | `Publisher.from_secrets` has no `proxy=` (no consumer uses core's `Publisher` today). `internal_proxy_url` refuses the proxy value infra actually deploys (N1). | `trust_env=True` → `test_r7_default_clients_…` RED. |
| R8 | **verified fixed** | `symbol "AAPL\n"`, `"AAPL "`, full-width `ＡＡＰＬ`, `created_at` in Arabic-Indic digits, `engine "gap_hunter\n"`, an id plus `"\n"`, and arm `actor "owner\n"` are all refused. `node scripts/ajv_parity.mjs <ajv 8.20.0>` gives 3699/3699. **My own 15,876 hostile cases** (every pattern × samples × `\n \r       ﻿ \0 ٠ \t \v \f   　`, as prefix, suffix and infix): Python and ajv agree on all 15,876. The `.`-based `account_ref` lookahead is safe because the class after it is ASCII. | The ASCII/`\Z` validator layer is defence in depth with no test of its own: swapping in plain `Draft202012Validator` stays GREEN, because the schemas no longer use `\d` or `$`. `patternProperties` and `propertyNames` are not overridden, but no schema uses them (grep count 0 in every file). | Schema `symbol` back to `…$` → `test_r8_patterns_use_ascii_digits_and_a_strict_end` and `test_r8_pattern_parity_file_matches_this_validator` RED. The same plus the plain validator also turns `test_r8_a_trailing_newline_…[over0]` RED. |
| R9 | **verified fixed** | The original entry (`tif gtc, ttl_s null`) is refused. `ioc`, `fok`, `opg` and `cls` are refused for entries, and so are `ttl_s` 0, 601, 30.5 and `true`. `day` with 1..600 is accepted. `gtc` is allowed only for `protect`; `exit` and `flatten` with `gtc` are refused. | `protect` + `limit` + `gtc` is accepted (overnight protection; consistent with the commit text). `ttl_s: 30.0` is accepted, as ajv does too. | Entry `tif`/`ttl_s` rule removed → `test_r9_entry_needs_tif_day_and_a_ttl_of_1_to_600[order1, order2]` RED. Both day rules removed → `[order0]` RED. |
| R11 | **partly fixed** | Dead ntfy plus an unwritable spool: `fire(p5)` raises `PageLostError` every time and is never latched. `fire(p4)` gives False and is retried. A spooled page latches. | **N5:** `Pager._drain` runs `fn(*args)` under `contextlib.suppress(Exception)`. A lost priority-5 page sent through `Pager` (execution `runtime.page`, market-data entitlement and stream pages, gap-hunter) is dropped silently: `Pager.fire` returns None and `dropped` stays 0. The fail-closed signal never reaches the engines. The review's latch lifetime (re-page priority 5 every N minutes) was not added: a spooled-then-latched key stays silent until `resolve`. | Latch before delivery → `test_r11_unspoolable_priority_5_page_raises_and_is_not_latched` RED. `>= 99` → the same test RED. |
| R12 | **fixed, with a residual** | `134744072`, `0x7f000001`, `localhost`, `metadata`, `[::1]`, `api.` and a bad port are refused. | `ip6-localhost` and `ip6-loopback` are accepted (Debian-based images and Docker's generated `/etc/hosts` usually map both to `::1`; not checked on the host), and so is `host-gateway`. The review asked for an allowlist (`{"api"}`); a reserved-name denylist is weaker. The same rule now refuses infra's numeric proxy (N1). | Reserved set emptied → `test_r12_relay_host_is_one_service_label[http://localhost:8000/x]` RED. |
| R13 | **partly fixed** | Fixed: `"acct 123-456-789"` → `acct (id)`; `"9876-5432"` → `(id)`; `"SPY 600C"` → `(sym) (n)`; `"ntfy.sh/mytopic"` and `"hc-ping.com/…/slug"` → `(host)`; `"450R"` and `"450.00R"` → `(n)R`. | **Still pass unchanged (original review inputs):** `"filled 450 x 10"`, `"1,234 shares"`, `"aapl filled"`, and `spy` in `"spy 600 call"` (→ `spy (n)`). More leaks: `"bought 25 tsla"`, `"spy puts"`, `"qqq 0dte"`, `"nvda: stop hit"`, `"410 limit"`, `"sl 590 tp 620"`, `"ES 6000"` → `(sym) 6000`, `"pos 3 aapl 410"`, `"acct ending 4321"`. The author's `R13_CASES` dropped those inputs, and its `spy 600 call` case checks only upper-case `SPY`. "Drop bare integers of 3+ digits unless via `count()`" was not done. | Removing `_SEP_DIGITS`, `_HOST` or `_LOWER_TICKER` each turns `test_r13_scrubber_strips_the_review_cases[…]` RED. |
| R22 | **fixed (day-bound, not session-bound)** | The original input (issued 15:00 ET, expires 14:00 ET the next day) is refused. 16:30:00.5, 16:31 and a cross-midnight arming are refused. 16:30 is accepted. | It is not bound to the session's close. A half day (2026-11-27, 13:00 close) arms to 16:30, and a Saturday arming is accepted. Budgets summing to 1e8 with `max_gross_usd: 1` are still accepted (optional in the review). | Date check off → `test_arming_record_rejects_bad_documents[over8]` RED. 16:30 → 23:59 → `test_r22_…[…16:31…]` RED. |

## The eight guards that had no red test

| # | guard (now) | mutation | result |
|---|---|---|---|
| 1 | `append` line fsync (`ledger.py:165`) | removed | RED `test_h4_append_fsyncs_the_line_before_returning` |
| 2 | folder fsync (now in `create`, `ledger.py:141`; `append` no longer creates) | removed | RED `test_h4_create_fsyncs_the_line_and_the_folder` |
| 3 | `append` `flock(LOCK_EX)` (`ledger.py:156`) | removed | RED `test_h4_append_holds_an_exclusive_lock` |
| 4 | torn tail that is complete JSON (`ledger.py:213`) | `if False` | RED `test_h4_torn_tail_with_a_complete_json_line_is_a_break` |
| 5 | `-0.0` → `0` (`ids._norm`, now folded into `is_integer`) | keep `-0.0` a float | RED `test_canonical_json_one_spelling_per_value` |
| 6 | `KillFiles` file fsync, and separately the folder fsync | each removed | RED `test_set_fsyncs_the_file_and_the_folder` (both) |
| 7 | `Publisher` refuses redirects | `http_client(follow_redirects=True)`; separately, Publisher building its own client with redirects on | RED `test_r7_default_clients_…` and `test_r7_default_client_ignores_the_environment_and_refuses_redirects` |
| 8 | `Alerts` refuses redirects | Alerts building its own client with redirects on | RED `test_r7_default_clients_ignore_the_environment_and_refuse_redirects` |

All eight now have a red test. Guards still without one: the kill folder lock (R2), the ASCII/`\Z` validator layer (R8, defence in depth), and either half of the R5 double layer on its own.

## New issues introduced by the fixes

| id | severity | where | what breaks | evidence | suggested fix |
|---|---|---|---|---|---|
| N1 | **blocker (integration)** | `config.internal_proxy_url` (R7/R12) vs `quantdesk-infra/compose/*.yaml` | Every compose file sets `QD_PROXY_URL: http://<egress-proxy address>:3128`. Core refuses numeric hosts (`ValueError: not an internal service name`). Observed with that value at the current heads:<br>• execution's `AlpacaBroker(..., proxy=...)` raises `ValueError` (it calls core's `internal_proxy_url`), so the gateway cannot be built;<br>• api's `__main__._pagers` and `alerts_relay._alerts` (with `alerts_factory` None, as in production) raise `ValueError`;<br>• market-data's `__main__._pager` raises `ValueError`.<br>By reading:<br>• execution's Pager and HealthChecks are caught by `except Exception` and are silently None;<br>• api catches only `ConfigError`, so its anchor and digest jobs crash and the relay endpoint fails every engine page;<br>• market-data catches only `FailClosedError`, so it stops at start.<br>gap-hunter and options-clone never read the variable.<br>Consumer tests pass only because they use `http://egress-proxy:3128`. | `internal_proxy_url("http://<egress-proxy address>:3128")`, `Alerts(..., proxy=…)` and `HealthChecks(..., proxy=…)` all raise `ValueError`. | Pick one: infra uses `http://egress-proxy:3128`, or core accepts the fixed qd-internal address. Add a test in infra or core that runs the compose value through `internal_proxy_url`. Callers should catch `ValueError` too. |
| N2 | major (latent: no consumer uses core's `Publisher` today) | `publish.Publisher.headers` (`ts = max(clock, last+1)`) | The +1 applies across different bodies, not just re-tries. At a sustained rate above one send per second the timestamp runs ahead of the clock. After about 300 s every send gets 401, which is in `FINAL_STATUSES`, so it is never retried. | Two different bodies per second: the first refusal comes at send 603, at 301.5 s, 301 s ahead. A burst of 302 sends in one second: the 302nd is refused. | Bump only on a re-send of the same body (as `_post_relay` does per message), or cap `ts - clock` at a few seconds. |
| N3 | major | `KillFiles._locked` opens `<root>/.lock` with `open("a")` | api (10010:10010) and execution (10020:10020) both write `/control` (folder 10010:10020, 0775). Whichever writer creates `.lock` first owns it at 0644, and the other then cannot open it for append. The result is `KILL_WRITE_FAILED`: the owner's console kill, or execution's automatic kill, is not written. Before the fix no lock file was needed. | Simulated with a `.lock` the writer cannot write: `set(3)` raises `KILL_WRITE_FAILED`, and `read()` gives no kill. | Open the lock `O_RDONLY | O_CREAT` (flock works on a read-only fd), or create it 0664 in a setgid folder. Add a test with a read-only `.lock`. |
| N4 | major (cross-repo, fails closed) | `kill._stray` (R3) vs `quantdesk-infra/bin/qd-kill clear` | `qd-kill clear` keeps evidence as `ROOT.cleared-<ts>` in the kill folder, and that now reads as state 1, unreadable, for every reader, permanently. A host clear never clears: no entries until someone deletes the evidence file by hand. | `touch ROOT.cleared-20261130T150000+0000` gives `KillReading(1, 'root', unreadable=True)`. | Have `qd-kill clear` move the file to a dot name or out of the folder. |
| N5 | major | `alerts.Pager._drain` (R11) | `PageLostError` is suppressed in the pager thread, so the engines that page only through `Pager` (execution, market-data, gap-hunter) never fail closed on a lost priority-5 page, which is R11's stated purpose. | Dead ntfy plus an unspoolable root: `Pager.fire(...,5)` returns None, `dropped == 0`, and nothing is raised or counted. | Count lost pages (`lost += 1`) and expose a `lost` flag or callback that the engine's entry gate checks. Add a test. |
| N6 | minor | `kill._stray` (R3) | A touched lower-case `kill`, `stop`, `halt` or `killswitch` is taken for an engine file and ignored (fails open). | `touch kill` gives `state=None`. | Read every engine-named file. One that does not parse as a kill record for that engine is a stray (unreadable, state 1). |
| N7 | minor | options-clone `review.py:36`; api `audit.chained_write` | `anchor` now raises on a missing or broken journal. The review crashes instead of writing `chain_ok: false`. The api's fallback writer silently re-creates a missing journal. | `review.build(<missing>)` and `review.build(<torn>)` raise `LedgerChainError`. | Guard `anchor` with `if not breaks`. Have the api page instead of re-creating its fallback file. |

## Cross-repo checks

- **Consumer suites against this core** (run at the heads when I started: api `db78e8c`, execution `a649ea3`, gap-hunter `744fec6`, market-data `1cb606f`, options-clone `59abba5`, research `d2169be`, console `6bfd1fd`): green in api, execution, gap-hunter, market-data, options-clone and research (pytest), and in the console (vitest 51/51, `pnpm contracts:check` OK). The six vendored `contracts/` folders (api, console, execution, gap-hunter, market-data, options-clone; research has none) match core byte for byte. api's and console's `VENDORED_FROM` name `20e56707`.
- **Fixtures against the new schemas:**
  - The console's `test/fixtures/data.ts` is validated by `test/unit/contracts.test.ts` with Ajv2020 (unicode regexps) against the vendored schemas.
  - I also dumped the fixtures and ran them through core's Python validator: 34 order_event, edition and arm documents, plus a snapshot holding both engine states. None was refused.
  - `quantdesk-api/test` does not exist. The api's tests are in `quantdesk-api/tests/` and validate through core (`test_contracts_vendor.py`, `test_control.py`, `test_misc.py`), and they pass. The only data file there is `tests/data/jobs.schema.json`.
  - With pattern parity verified (above), the two validators agree on these documents.
- **Keyword-only and proxy call sites** (`Alerts(`, `HealthChecks(`, `Publisher(`):

  | repo | call site | proxy |
  |---|---|---|
  | api | `__main__` Alerts and HealthChecks | `proxy=` passed |
  | api | `alerts_relay` Alerts | `proxy=` passed |
  | execution | `runtime` `Alerts.from_secrets` | `proxy=` passed |
  | execution | `jobs` `HealthChecks.from_secrets` | `proxy=` passed |
  | market-data | `__main__` `Alerts.from_secrets` | `proxy=` passed |
  | gap-hunter | `for_relay_from_secrets` | internal relay, none needed |
  | options-clone | `for_relay` | internal relay, none needed |
  | research | (no core client) | |

  - Every egress site passes `proxy=`, but the value it passes is refused (N1).
  - No consumer constructs core's `Publisher`. market-data's `HealthPublisher` is its own class over `signed_headers`.
  - `HealthChecks(..., client=)` is keyword-only. The only two `HealthChecks(` call sites (api `__main__` and execution `jobs` via `from_secrets`) pass their arguments by keyword or in their positional slots, and none passes `client` by position.
- **Signature changes:**
  - `https_origin(` (now refuses a path) has no consumer call sites.
  - `SkewMonitor(` in options-clone (`max_s` capped at 2.0 by its own config, `max_age_s = 120`) and in execution (defaults) are within the new bounds.
  - `signed_headers` with a non-ten-digit `ts` now raises. Consumer suites pass, because they use real-looking clocks.
- **Outside core, not caused by this range (FYI):** several consumer `httpx` clients (market-data rest, r2 and calendar; options-clone apiclient and marketdata; gap-hunter clients and intents) keep the default `trust_env=True`. R7 covers core only.
- **D-016:** all four commits are authored and committed by `skalaliya <skalaliya@gmail.com>`, with no AI-tool mention. The only hits are the flagged radar `report_url` pattern and its parity cases, as before.

## Verdict

**Not ready.** The core-side fixes are real for R1, R2, R4, R5, R7, R8, R9 and R22, and every one of the eight missing red tests now exists and goes red. R3, R11 and R13 are only partly fixed. Four new issues need fixing before the gateway pins this commit:

- **N1 (blocker):** core's proxy validator refuses the proxy address infra deploys, so execution, api pages and market-data fail on the host.
- **N3:** the new `.lock` makes the second kill writer (api or execution) fail.
- **N4:** `qd-kill clear` now leaves a permanent kill.
- **N5:** `Pager` swallows the R11 fail-closed signal.

Also needed:

- R13: the review's own integer-price and lower-case-ticker inputs still reach the public topic.
- N6: a touched lower-case `kill` is still ignored.
- N2 (Publisher drift): fix it before anyone uses `Publisher`.
- A red test for the kill folder lock.

Each of these is a small change. With them done, and the infra proxy value reconciled, I would expect to approve.
