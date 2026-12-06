# quantdesk-execution: re-review of the fix range `a1a98ec..a649ea3`

- Repo: `../quantdesk-execution`, branch `feat/foundation`. Range `a1a98ec..a649ea3` has 10 commits, 58 files and +2738/−342 lines. Core pin `20e56707`; the installed core equals `git archive 20e56707` (checked with `diff -r`).
- **Gate results.**
  - `make ci; echo exit=$?` at `a649ea3`: **exit=0** (ruff, mypy on 72 files, 154 tests, contract lock, core pin, doubles, hosts).
  - The same at `62d565f` (see the incident below), in a detached worktree: **exit=0**, 154 passed.
  - `scripts/red_green.py` at `a649ea3`: **101 of 101 ok** (8 min), and `src` was clean afterwards.
- **Method.**
  - I read the whole diff.
  - I ran 13 probe tests against the real gateway and rig: P1–P8 and P10–P11 in a temporary test file, then P9b, P12 and P13 in a detached worktree.
  - I broke 27 guards by hand, one at a time, running the full suite each time.
  - Every probe and mutation was removed or restored, and `git status` is clean.
- **Limits of the probes.**
  - Rig timings are a simulated clock.
  - The rig uses `confirm_polls=4`; production uses 20.
  - The rig has no `RateBudget`, so call counts are demand, not what the budget would let through.
  - The broker double refuses any sell larger than the position (403), so it cannot show a short being opened.
- I did not trust the author's status table. Every row below says how it was established.

> **Incident: one of my probe edits was committed by the author.**
> - I mutated the shared working tree for the guard breaks. During that time, the author's concurrent commit `5013099` ("docs: expiry sweep times …") picked up my temporary edit `option_dne_before_close = 30 min` in `risk/limits.py`. That edit is my break "E9 DNE at 15:30".
> - The author noticed and reverted it 39 s later in `62d565f` ("restore the DNE time at close − 65 min (a stray edit rode in the last commit)").
> - The net `src` change from `a649ea3` to `62d565f` is docstrings only. `limits.py` reads 65 min again, and CI is green at `62d565f`.
> - **Coordinator: check whether `5013099` was pushed or deployed anywhere on its own.**
> - After the incident I ran every further probe in a detached worktree. Lesson for future reviews: never mutate a checkout that another session commits from.

## 1. Per-finding table (E1–E32)

How each row was established:

- **R**: reproduced with a probe.
- **T**: the named test was read, and the red/green script's break turned it red. Every T row is covered by the 101/101 run.
- **B**: by reading only.
- **M**: my own break of the guard; GREEN means the guard is untested.

| id | fixed? | how | the original sequence now | one new way around the fix | my own break (M) |
|---|---|---|---|---|---|
| E1 | **yes** | T, R | `_book_sell_legs` follows every exit, flatten and protect leg to its end. In the E1 test (unconfirmed exit cancel, then 6 fill late), `held` drops to 4 and a stop of 4 rests. | The stop is sized as `min(held, max(pos − others, qty_available))`. When the broker's `qty_available` is the larger number, the less conservative one wins, and a 403 then counts toward give-up. | "stop sized to t.held" and "qty_available ignored": both **GREEN** (sizing untested) |
| E2 | **partly** | T, B | Page keys are `code:<NY date>`, `_paged` is cleared daily, and `_condition` codes are resolved. | Event pages that the OMS sends directly (`PROTECT_MISSING`, `PROTECT_FAILED_CLOSING`, `FLATTEN_DEFERRED`, `UNPROTECTED_NO_ROOM` …) are never resolved, and core latches by key. So a second trade's `PROTECT_FAILED_CLOSING` at 14:00, after a first one at 10:00, is **silent**. Also, core's `Pager` swallows `PageLostError` in its daemon thread. | "page key without the date": **GREEN**. The date key that is the actual fix has no test. |
| E3 | **partly** | T, R | One read each of account, orders and positions per poll, the clock every 30 s, per-order lookups from the snapshot, ABSENT legs once a minute (≤5 lookups/min), and 429s are never retried at once. | (1) **Relays spend the gateway's routine budget** (P5: 40 relays leave `used()==40`), so the docs' "40 on top of 120" is false. (2) The 7-position flatten demand overwhelms the 120 (P8; §2 f). (3) The 30 s stale view lets kill 3 sell what may be gone (P3; §2 d). | "snapshot age unbounded", "budget priority unlimited", "resolver cap removed": all **GREEN** |
| E4 | **partly** | T, R | One lagging read no longer cancels the OTO leg. | **P11: two consecutive lagging position reads (about 4 s) still cancel the live OTO leg**, record `POSITION_SHORTFALL`, and disarm. The suggested "never cancel a stop its own trade's fills cover" was not built. The live lag is unknown (owner fact 8). | — |
| E5 | **partly** | T, R | A 429 on a send is now UNKNOWN and resolved by id. The E5 option case is protected. | **P9b: a placed entry answered 403 (any undocumented 4xx) while `get_by_client_id` still lags** → leg REFUSED, trade `aborted`, the order fills → `UNKNOWN_ORDER`/`UNKNOWN_POSITION` → disarm, and the fill is never managed. For an option that means no stop. Reconcile still never cancels a working order whose leg is REFUSED or aborted. The engine was told **202 accepted** for that aborted trade. | "no lookup after a 4xx" **GREEN**. "Lookup accepts other terms" **GREEN**: a duplicate with different terms would be booked as evidence (an H3 hole on this path). |
| E6 | **yes, with an unapproved fallback** | T, R | Pages at once. Waits on a positive halt. After 5 min or at close − 5, closes on the broker's mark with collared limits; no market order without a quote. | **P10: halt state `unknown` with a quote (market-data's halt feed down, `HALT_FEED_NOT_COVERED`)** → after 5 min, three collared limits, **then a market sell**, because `force` lets `exit()` past the halt check. **P2**: market-data down → 9 collared sells into what may be a halt, with the stop cancelled and re-rested 9 times in 3 polls. §2 b. | "page removed" RED (tested). The rig cannot express `unknown` (`Quotes.quote` maps halted → "halted"), so the unknown branch has no test. |
| E7 | yes | T | The gateway wires `opening_minute` in its constructor, so every gateway has it. | — | — |
| E8 | **yes, over-broad** | T, B | Entitlement is polled every poll and disarms. | `entitlement_ok()` returns False on **unreadable** (any httpx error). One timed-out `/entitlement` read, or a market-data restart, disarms the session **for the day**. The plan says *lost* entitlement disarms. | "unreadable = ok": **GREEN** |
| E9 | yes | T, M | Expiry cut-offs are close − 90 / 75 / 65 min and follow half days. The gateway sends DNE itself, and the job is the backstop (11:55, 14:55). | The DNE endpoint is still unconfirmed for live (fact 16). `expiry_sweep`'s docstring said 15:12 until `5013099`. | DNE 65→30 RED. Flat 75→30 RED. |
| E10 | yes | T, B | Option prices are on a nickel grid under $3 and a dime grid from $3 (valid on both grids), never at market, and give-up retries once a minute. | The coarser grid moves cheap option stops by up to $0.049. A $0.33 stop becomes $0.30, which is 9% of premium. Rounding is toward more loss on stops. | "options at market" RED. "give-up loop unbounded" **GREEN**. |
| E11 | **partly** | T, B | Each process has its own holder (host.pid.random), and a takeover gets a new token. Close-only mode: exits, stops and cancels go out while the store is unreachable, until the local TTL ends. | `QD_HOLDER` overrides `holder_id()` (`config.py:92`; not set in quantdesk-infra today), and the SQL keeps the token for the same holder. That brings E11(a) back. The overlap window is in §2 c. | "close-only window never ends": **GREEN** |
| E12 | yes | T, B | No journal → `JOURNAL_MISSING`, and arming is refused. `init` creates the journal once. A torn or broken chain starts the gateway close-only (`healthy=False`, `try_recover` refuses). | — | "torn journal still healthy": **GREEN** |
| E13 | **yes, with an unapproved fallback** | T, R | A stop-limit seen crossed for 10 s is replaced by a collared close. | **P4: the bid dips under the stop, with no trade there (wide spread)** → after 10 s the stop-limit is cancelled → three collared limits → **a market sell**. §2 e. | "crossed on a halted quote too": **GREEN** |
| E14 | **built; likely ineffective and unapproved** | T, R, B | The evening read of OPEXC/OPASN/OPEXP/OPTRD, a durable `deliveries.json`, the delivery counted as known, and next-session closing. | **P1:** a never-armed gateway on Monday 09:31 sent three limits for 100 shares, **then a market sell**. The docstring says "never sold at market". The read uses `date=today` at 16:45, while non-trade activities are typically dated the next day. The double ignores the date, so the test cannot show this. §2 a. | "short delivery auto-closed" **GREEN**. "closed in the opening minute" **GREEN**. |
| E15 | yes | T | Named tests exist for G1, G3–G6, G8 and G10–G15, and each is in the red/green list. | — | — |
| E16 | yes | T | A late parent fill adopts its OTO leg as the trade's stop. | `read_id` in `_late_entry_fills` is not guarded. A transport error goes to the per-trade `TRADE_SYNC_FAILED` page. | "adoption without can_fill": **GREEN** |
| E17 | yes | T | `pre_arm_codes` uses `_calendar_ok()`. | — | — |
| E18 | yes (untested) | B, M | Disarms are kept in `disarms.json`, and a restored arming re-runs `pre_arm_codes`. | — | "disarm file never written": **GREEN** (G5 covers the journal path only) |
| E19 | yes (untested) | B, M | OTO and standalone stop-limit limits are both rounded down. | — | both rounding breaks **GREEN** |
| E20 | yes (untested) | B, M | `qty_available` is used, as the larger of the two (see E1). | — | **GREEN** |
| E21 | yes (untested) | B, M, R | One `get_by_client_id` after any 4xx. | P9b: a lagging lookup defeats it. | **GREEN** |
| E22 | yes | T | `kind: cancel` withdraws only the working entry; `cancel_refused` is journalled. | The `t.engine != intent.engine` check is untested. | **GREEN** |
| E23 | yes (untested) | B, M | `correlated_loss_usd` = $50. | The synthetic engine `"execution"` (E14 deliveries) books realised P&L, so a delivery closed at a loss counts as a second "engine" for `CORRELATED_LOSS` and for `ENGINE_LOSS`. | **GREEN** |
| E24 | **skipped** | B | See §4. | — | — |
| E25 | yes (untested) | B, M | `trust_env=False` and an explicit proxy on the live-key client and the websocket. | — | **GREEN** |
| E26 | yes (untested) | B, M | `SET statement_timeout = 2000` on each acquire. | It is set on `acquire` only. `current()` (used by `assert_held` and `assert_may_reduce` before every send) runs on the same connection after it, so it is covered once the first acquire has run. | **GREEN** |
| E27 | yes | B | Day-keyed pages. | — | — |
| E28 | yes | B | The POST body is read before any refusal. No flake was seen in roughly 30 full-suite runs. | — | — |
| E29 | yes | R | The venv core equals the pin, and `make ci` is green. | — | — |
| E30 | yes | B | The doubles check also reads class names and imports. | — | — |
| E31 | partly | B | Core moved to `20e56707` (R1/ledger.create, `KillFiles.lower`, `PageLostError`). | `PageLostError` is swallowed by `Pager._drain` (see E2). | — |
| E32 | unchanged | B | The earlier OK list still holds, except as noted above. | — | — |

**Untested guards from my own breaks (all GREEN):** E2 date key, E3 ×3, E8, E10 give-up bound, E11 window, E12 torn journal, E13 halted-quote exclusion, E14 ×2, E16, E18, E19 ×2, E20 ×2, E21, E22, E23, E25, E26, E5 terms check. That is 22 of the 27 guards I broke. RED: E6 page, E9 ×2, E10 market. The plan's acceptance rule ("every … item has a named test that failed before and passes after") is met for the headline items, but most of the defensive detail the fix pass added is unpinned.

## 2. The six behaviours the fix pass added without the owner's approval

**(a) E14: selling a long exercise delivery after the next opening minute.**

- **What it does:**
  - It acts at 09:31 or later in the next session.
  - It acts **whether or not the session is armed**, with no kill or disarm check and no owner acknowledgement.
  - It books the delivery as a trade of a synthetic engine `"execution"` with a stop at 0.9 × average.
  - It runs three collared limits, then **a market sell** (P1).
- **Is it safe?**
  - Not as built. Selling 100 × N shares at market at 09:31 after a weekend gap is exactly the worst fill of the week.
  - The `deliveries.py` docstring promises the opposite.
  - The owner has no off switch, because `"execution"` is not an engine the api can kill.
  - Its realised P&L feeds the correlated and engine latches.
  - If a real engine holds the same symbol, the synthetic trade's flatten collides with that engine's resting stop (the exit guard refuses, then `protect()` rests a second stop).
  - It probably also never fires: the read is `date=<today>` at 16:45, while non-trade activities typically post the next day (review fact 10). The test passes only because the double ignores the date.
- **Cost:** one full market-order slippage on the largest position of the month, or nothing at all because the read finds nothing.
- **Conservative alternative:**
  - Make the evening read look back several days (`after=` the last expiry), or read again at 09:20 arm-window time.
  - Record the delivery and page at priority 5.
  - Rest a protective stop only.
  - Close only on an explicit owner control record (an `ack_delivery` intent, or the console), with collared limits and never market.
  - Never act while disarmed, other than resting the stop.

**(b) E6: flattening on the broker's mark after 5 min or at close − 5 when the halt state is unknown or there is no quote.**

- **What happens if the symbol really is halted while market-data is down?**
  - The gateway cannot tell, so after 5 minutes it sends collared limits from the position's `current_price` (the pre-halt print).
  - For each collar it first **cancels the resting stop**, waits 10 s, cancels the limit, and re-rests the stop. In P2 that was 9 limits and 9 stop cancel/re-rest cycles in 3 polls.
  - The position is unprotected for about 10 s of every 12 s.
- **The market-order case (worse):**
  - When market-data is up but its halt feed is not (`unknown` with a bid), the same path ends in **a market sell** (P10).
  - Queued into a halt, a market sell executes in the reopening auction at any price.
  - That breaks the plan's "a market order … never into a halt".
- **Is it safe?**
  - The no-quote branch is bounded, because it uses limits only. The `unknown`-with-quote branch is not.
- **Cost:** a reopening-auction fill on a LULD or news halt, which could be many percent through the collar, on the whole position.
- **Conservative alternative:**
  - Never send a market order unless `halt_state == "trading"`.
  - When the state is unknown or there is no quote, rest (or keep) the stop and send at most one collared limit. Do not cancel the stop first: rest the limit only while `qty_available` allows it, or accept that the stop stays.
  - Page priority 5 and wait for the owner after the bound, rather than looping.

**(c) E11 close-only mode: exits, stops and cancels while the lease store is unreachable. Can two gateways both do this?**

- **The sequence:**
  - A loses Postgres. B, on another host, can still reach it.
  - B can take the row only once `expires_at <= now()` (TTL 120 s from A's last acquire statement).
  - A's local window is `monotonic() + 120 s`, taken *after* the round-trip returned, with no margin. So A's window outlasts the row by A's statement latency plus transit, up to the 2 s statement timeout.
  - In that window both may send risk-reducing orders.
- **How bad is the overlap?** B has its own `/data`, so it knows none of A's trades. It would not exit them; it would see `UNKNOWN_POSITION` and disarm itself. The real overlap is therefore small: by reading, at most about 2 s, and only for orders B itself originates.
- **The holder escape hatch:** a shared `QD_HOLDER` brings the old same-token hazard back. Today the variable is not set by infra, and the env override should be removed.
- **Is it safe?** Acceptable once a margin is added.
- **Cheap fix:** set `_held_until = mono_before_acquire + ttl − 10 s`, and drop the `QD_HOLDER` override (or refuse a holder without the pid).
- **What close-only does not solve:** after the window ends, nothing can be sent at all. That is the original E11(b) after 2 minutes, and it should be stated in the runbook.

**(d) Kill, protect and session-end acting on a view up to 30 s old (E3).**

- **What is fresh and what is stale:** per-order state is mostly fresh (priority `read_id` on changed orders, and stream updates). Positions and the open-orders list can be 30 s old.
- **Worst case:**
  - The owner closes the position by hand in the Alpaca app. That is the documented manual fallback, and it is most likely exactly when the gateway's reads are failing.
  - Routine reads are refused (a 429 cool-down or the budget).
  - Kill 3 or session end then runs.
  - `exit()` checks `pos.qty >= held` against the stale view, cancels the (already cancelled) stop, and **sends sell 10 against a real position of 0**.
- **What P3 showed:**
  - The gateway sent 4 such sells in one poll.
  - The double refused them only because it models no shorting.
  - On a margin account with a shortable symbol, Alpaca can accept a sell from flat as a short sale (to confirm; it is not modelled).
  - The resulting 403s also drove the trade to `PROTECT_GIVEN_UP` in that poll, so it keeps trying once a minute.
- **The same staleness also affects:**
  - `protect()` sizing (`room`);
  - E4's excess-sell decision (it uses only a fresh view, which is fine);
  - kill 2's cancel list (it misses orders placed in the window; entries are refused on a stale view, so it is mostly fine).
- **Is it safe?** Not for sells.
- **Conservative alternative:** use the stale snapshot only to *keep or re-rest stops*. Before any sell (exit, flatten, kill 3, session end), make one priority read of `GET /v2/positions/{symbol}` and size from it. If that read fails, do not sell; page.

**(e) E13: replacing a triggered stop-limit with a collared marketable limit after 10 s.**

- **What "crossed" means:** the code's "crossed" is `bid <= stop` from market-data, not evidence that the broker's stop triggered. Alpaca stops trigger on trades.
- **What P4 showed:**
  - A wide spread with the bid 5 cents under the stop and no trade there was enough.
  - After 10 s the gateway cancelled the stop-limit (the position is unprotected from then on), sent three collared limits, and then **a market sell**.
- **Is it safe?** It defeats the purpose of choosing a stop-limit, which is a cap on slippage. It turns every spread wobble into a software stop with a market fallback, and it can fire on options too, where bids are often wide (collars only, no market).
- **Cost:**
  - Premature exits on spread noise.
  - Market fills in the fast markets where the stop-limit's limit mattered most.
  - Each such exit costs a full round trip.
- **Conservative alternative:**
  - Require evidence of a trigger: a trade print at or under the stop, or the order's own status or type change, over a window of at least 30–60 s.
  - Then replace it with a *plain stop* (for stocks) or a re-priced stop-limit, never a market order.
  - Or drop stop-limits for stocks and say in the docs that the stock loss bound is an assumption (the original review's other option).

**(f) The 120 + 40 calls/min budget on a 7-position day.**

The docs' arithmetic is wrong in two ways:

1. **There is no "+40".** `AlpacaBroker.relay` calls `_read`, which spends the same `RateBudget` routine share (P5). So the account sees at most 120/min from this process, with routine use (poll reads plus relays) capped at 100.
2. **Each job is a separate process with its own budget.** `eod-reconcile`, `expiry-sweep` at 11:55 and 14:55, and `arm-window-check` each get a fresh 120. The account-wide total is therefore not bounded by this design.

The arithmetic:

- **Steady state, stream up:** the poll every 2 s makes 3 reads, so 90/min, plus the clock (2/min), for **92/min of the 100 routine**.
  - Any relay traffic (market-data loading option contracts pre-open) starves the poll's own reads.
  - A refused read makes `_view()` None, and the poll then runs on the stale snapshot (see d).
- **Stream down:** the poll runs every 1 s, so 180 reads/min of demand against 100. About 45% of polls get no view, before any relay.
- **Event demand — a 7-position session-end flatten where the limits do not fill (a fast market):**
  - P8 counted **761 calls in one poll** (644 `get`, 56 `place`, 56 `cancel`), with production's sell timeout (10 s) and the rig's `confirm_polls=4`. With production's 20 there would be more `get`s.
  - That single poll held the gateway lock for **280 s** of simulated clock.
  - A single unfilled sell's wait loop alone reads every 0.5 s, which is 120/min: the whole budget.
- **What happens when the budget runs out:**
  - Under the real budget, sends past 120/min are refused locally (`RateLimited`).
  - **P12:** after the stop was cancelled, a refused sell and a refused re-rest left the position **with no stop**, and the engine was told 202 "accepted".
  - In real exhaustion that gap lasts until the window frees, up to about a minute, for each of several positions.
- **When it is fine:** in liquid conditions (fills on the first read) a 7-position flatten needs about 40–60 calls.
- **Conservative alternative:**
  - Count relays and jobs inside one shared budget: a file or Postgres token bucket per account.
  - Read sells' progress from the stream and the per-poll snapshot instead of 0.5 s `get` loops: back off to 1–2 s, and cap the wait reads per sell.
  - Never cancel a stop unless the sell and the re-rest are both within budget (reserve 2 sends per open position).
  - Run `confirm_terminal` at 0.5–1 s steps.

## 3. Engine client mismatches (`docs/engine-api.md` at `a649ea3` vs gap-hunter `intents.py`/`clients.py`/`view.py`/`decision.py` and options-clone `intents.py`/`intent_book.py`)

Paths, methods, header names (`x-qd-timestamp`, `x-qd-key-id`, `x-qd-signature`, from core), GET signing (`GET <path>`, no query used), port 8000, key ids (`gap-hunter-1`, `options-clone-1`), engine names, and heartbeat cadence (5 s, against the ≤10 s rule) **all match**. The mismatches:

| # | severity | what | evidence |
|---|---|---|---|
| M1 | **blocker** | `GET /v1/intents/{id}` for any **non-entry** intent (exit, flatten, protect, cancel) always returns `state: "received"`, `legs: []`. The gateway files every sell leg under the *entry's* trade id (`<entry_id>-x0`). The doc says non-entry intents show `received`/`sent` with outbox legs. | P6 |
| M2 | **blocker** (clone) | The clone reads an exit's outcome by the exit's own id. `parse_status` maps it to `pending` for ever, so after `exit_resend_s` (30 s) it sends a **new** exit at a wider collar for the unreduced `own_qty`, each time. The gateway answers `NO_TRADE` once closed. The clone then marks the plan "lot taken by hand"/`unresolved` (when `held_qty` is 0), or keeps re-sending. | B (`intent_book.exit_now`) + P6 |
| M3 | **blocker** (gap-hunter) | `_sold`/`_stop_fill` look up `(exit_iid, "x"/"f")` and `(entry_iid, "p")`. Exits are under `(entry_iid, "x")`, which gap-hunter never reads. The OTO stop leg is not an outbox leg (no client order id), so a broker stop fill never appears. Sold quantity and exit prices are invisible to the engine. | B + P6 |
| M4 | major | The clone's `protect` means "re-rest the stop at the same level". The gateway's `protect` means "raise only", so it answers 422 **`STOP_NOT_RAISED`** (P7). The protect intent then reads `pending` for ever (M1), so the clone believes a stop rests that it never got. | P7, B |
| M5 | major | A refused intent re-posted (the engines re-post the identical document after a timeout or restart) is answered **200 `duplicate`**. Gap-hunter's `Ack.took` and the clone both read that as accepted. The GET shows `received`, no legs and no refusal code. An entry refused with `KILL_1` whose 422 was lost becomes "accepted" on the retry. | P13 |
| M6 | major | 401: the server sends code `REPLAYED` for a replay and `UNAUTHENTICATED` otherwise. The doc lists only `UNAUTHENTICATED`. Gap-hunter treats 401 as unknown (re-sign later); **the clone treats 401 (and 403) as a final refusal** of the intent. | B |
| M7 | minor | 400 bodies are `NOT_JSON`/`NOT_AN_OBJECT` as well as `INTENT_INVALID`. 413 `BODY_TOO_LARGE`, a POST to a non-`/v1` path (405) and a cancel's 422 `CANCEL_NOT_SENT` are undocumented. | B |
| M8 | minor | The clone sends `reason_code: DNE_EXPIRY` expecting the gateway to send DNE. Nothing in the gateway keys on it, though the gateway sends DNE itself at close − 65. | B |
| M9 | minor | Gap-hunter maps leg state `absent` to CANCELLED. The doc says an absent entry reopens on a late fill. | B |
| M10 | minor | The doc's disarm-reason list omits `ENTITLEMENT_LOST` (E8). It lists `BROKER_VIEW_STALE` as a refusal, but entries use `view_fresh` (10 s), while the snapshot rule is 30 s. | B |
| M11 | minor | The doc's relay line "40 a minute, on top of the gateway's own 120" is false (P5). | P5 |
| M12 | minor | An exit can also be refused with `NOT_OPEN`, `INTENT_NOT_TODAY`, `ACCOUNT_REF_MISMATCH` or an exception code, not only `NO_TRADE`/`BROKER_UNREADABLE`/`LEASE_*`. An exit accepted during budget exhaustion is 202 with nothing working (P12). | B, P12 |
| M13 | note | The clone stringifies `kill_state` (an int in the doc), and gap-hunter keeps it as an int. Both work only because neither compares it with the other type. | B |

**Conservative fix for M1–M5:**

- Make `GET /v1/intents/{id}` for a non-entry intent return the legs that intent produced. Key the outbox legs by the *requesting* intent id as well as the trade id, or keep a map from intent id to leg cids.
- Include the OTO stop leg, by broker id.
- Return the original refusal (status and codes) on a re-post of a refused intent.
- Define `protect` as "ensure a stop at ≥ this level" (accept equal).

## 4. E24 (skipped): a cheaper fix

The day latch is `equity − last_equity`. A deposit masks a loss, and `eod_reconcile` writes the same figure into the week latch.

The cheaper fix costs two reads a day:

1. **At arm:** read `GET /v2/account/activities?activity_types=CSD,CSW&date=<today>`. Store `base = last_equity + net_flows_before_arm`, and use `day_pnl = equity − base`.
2. **At EOD (the 16:45 job):** read the same activities again and record `equity − last_equity − net_flows_today` for the week latch.

This fully repairs the week latch, and repairs the day latch for any deposit or withdrawal made before arming. A deposit made **after** arming still masks the day latch until EOD. The runbook should say not to move cash during an armed session, or the gateway can re-read CSD/CSW at most every 30 min (48 calls a day). The date basis of `date=` is the same open question as fact 10.

## 5. Verdict

**The fix pass is real work.** E1, E7, E9, E10, E12, E15, E16, E17 and E22 are genuinely fixed, and the headline tests are red/green-proven (101/101). CI is green at the pin.

**It is not yet safe to arm.**

- **Four of the added behaviours introduce market orders or sells the owner never approved, in exactly the conditions where they hurt most:**
  - (a) unarmed market sells of exercise deliveries;
  - (b) a market sell when the halt state is only unknown;
  - (d) sells sized from a 30 s old position view;
  - (e) spread noise converting stop-limits into market exits.
- **The budget (f) is mis-specified.** Relays and jobs are not inside it, so its own refusals can leave a position without a stop.
- **E4 and E5 are only partly closed** (P11, P9b).
- **The engine contract has three blockers** (M1–M3): neither engine can see its own exits.
- **Most new defensive guards have no test:** 22 of the 27 I broke stayed green.

**Before integration**, fix or gate (a), (b), (d), (e) and (f), plus M1–M5, and add tests for the GREEN list in §1.

**Owner decisions needed:**

- whether any automatic close of a delivery is wanted at all;
- whether a market order is ever acceptable under an `unknown` halt state;
- stop-limit versus plain stop for stocks.

The original review's live-account facts 1–12 remain open. Fact 10, the activity date basis, now also decides whether E14 works.
