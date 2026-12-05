# quantdesk-execution F1-F5 fix: independent review (2026-12-06)

Branch `fix/live-path-loopholes-2026-12-06` (working tree on `integration` f3e0196). Read-only review of the diff.

**Verdict: FIX FIRST**

## Findings

### 1. blocker: the F2 floor turns a no-bid close into a de facto market order, against the finding's own fix
- `src/quantdesk_execution/oms/manager.py:766-779`, `src/quantdesk_execution/protect/orders.py:42-46`
- Scenario: an OPRA quote is one-sided for a poll (bid 0, ask 2.05) during kill 3 or the session-end flatten. The stop is cancelled and a 0.05 sell limit rests. When bids return, that limit fills at whatever bid shows, so it is a market order in effect (E10). It repeats every poll: sell, 10 s timeout, cancel, re-rest the stop.
- The review asked for something else (live-path-loopholes F2): treat `bid <= 0` like no quote and page `FLATTEN_NO_BID`, with no sell.
- Fix: send bid <= 0 into the no-quote branch (the bound, then the broker's mark). Make `collared_sell_price` refuse a price (return None or raise a caught error) rather than return the floor.

### 2. blocker: the floor also reaches non-flatten sells silently
- `manager.py:526-530` (`exit()` with `limit=None`: the engine's exit intent with `limit_price: null`, `gateway.py:1091-1100`), and `gateway.py:637` (CLOSE_DELIVERY)
- Scenario: before this change, an engine exit on a zero bid raised `ValueError` and was refused. Now it sends a 0.05 option sell (or a 0.01 stock sell) with no note and no page. F2 was scoped to flattens.
- Fix: in `exit()`, when `px is None` and `q.bid <= 0`, note `EXIT_NO_BID` and return False. Add the same check before `gateway.py:637`.

### 3. blocker: the F1 bound starts at the trade's first deferral of any kind and is never cleared
- `manager.py:736-742`. The only writer is `manager.py:737`, and `oms/trades.py:61` is the field's only other occurrence.
- Scenario: a confirmed halt runs 10:00-10:20. At 10:20 market-data says `unknown` while the symbol is still halted. `late` is already true, so `FLATTEN_HALT_UNKNOWN_EXPIRED` fires and collared limits go out into the halt with no 5-minute wait. A stale `since` from an earlier episode (kill cleared, stock held overnight) does the same.
- A brief `trading` reading cannot reset the bound, because nothing ever resets it.
- Fix: add a separate `halt_unknown_since`, set at the first `unknown` reading and cleared on any `halted` or `trading` reading. Measure the bound from it. Add a halted-then-unknown test.

### 4. should-fix: a stock in an unknown halt state never finishes its flatten
- `manager.py:774-790`, with `manager.py:522-524`
- Scenario: after the 3 collars, the ladder switches to `market=True`. `exit()` refuses that every poll (`halt_state != "trading"`, `MARKET_REFUSED`), so the flatten never completes while the state stays unknown. The rewritten `test_rereview.py:135-141` pins "no market order" only through this older refusal.
- Fix: while `halt_unknown_ok`, stay on the last collar (as options already do) instead of moving to market.

### 5. should-fix: `flatten_isolated` hides the cause of a failure
- `manager.py:693-708`
- Scenario: a `LeaseError` (`LEASE_NOT_HELD`) or a `JournalError` is paged only as `FLATTEN_FAILED_Tn`. `LEASE_LOST` is paged only while armed (`gateway.py:541-542`), so under kill 3 after a disarm the owner never learns the lease was lost.
- What it does get right: the trade is retried on the next poll, and entries stay gated by the lease and journal health.
- Fix: page `getattr(e, "code", "FLATTEN_FAILED")` per trade, as the sync loop does (`gateway.py:519-523`).

### 6. nit: the zero-bid "paged once" check passes without testing the guard
- `tests/unit/test_live_path_loopholes.py:141-144`
- Scenario: poll 2 returns from `_resume_exit` (`manager.py:728-729`; `sell_timeout_s` is 10) before it reaches the zero-bid block. The notes guard is never exercised, so red_green's `if True:` mutation probably survives. A `ZERO_BID_CLOSE` note is also appended on every poll that does reach the block.
- Fix: poll at least 3 times before the count assertion, and write the note once. (Moot if finding 1 replaces this path.)

### 7. nit: F4 class falls back to the raw status, and counts reset on restart
- `src/quantdesk_execution/oms/sender.py:67`, `gateway.py:1034`
- Scenario: `reject_classes` lives only in memory. After a restart, or with a missing cid, the class is the raw status (`400`, `404`, `0`), which is outside the documented set (`docs/engine-api.md:141`). `FUNDS` becomes `403`, and `broker_rejected_entries` restarts at zero. A re-page after a restart is acceptable.
- Fix: map the fallback through the same rule (403 or 422, else `OTHER`), and document the count as "since process start".

### 8. nit: two small fail-open or fail-by-exception edges
- `gateway.py:753-755`: with no calendar, `dne_sweep` returns `[]`, which counts as done, so the job exits OK with no DNE sent. This predates the change but has the same shape as F3. Fix: return None.
- `src/quantdesk_execution/broker/alpaca.py:71`: `"²".isdigit()` is true, so `int()` raises inside `account()`. That still fails closed, but through an exception. Fix: use `isdecimal()` or try/except.

## Hunt list answers
1. **Weakened safety.**
   - A confirmed halt is still blocked on each reading: `halt_unknown_ok` lifts only `unknown` (`manager.py:515`). But see finding 3 for the halted-then-unknown transition.
   - A market order for an option: not found.
   - `halt_unknown_ok` leaking into a non-flatten path: not found. Only `_flatten` passes it, and `test_f1_an_engine_exit...` pins this.
   - The rewritten test still pins "no market order", but only through the older `exit()` check (finding 4).
   - Bound origin: wrong (finding 3).
2. **F2 isolation.** See finding 5. The trade is retried each poll. The page is once per trade through the notes, but the test does not prove it (finding 6).
3. **F3.**
   - Duplicate DNE from the gateway: not found. It is done after the first successful read, and retries follow only failed reads.
   - Stale view: not found. The sweep makes its own fresh `positions()` read.
   - `_dne_done` is set when the 2-minute bound runs out, so `DNE_SWEEP_FAILED` pages once.
   - Not checked: the broker read timeout against `LOCK_BUDGET_S` while the read fails every poll.
4. **F4.**
   - Misclassification: not found. A wash-trade 403 or an "options not allowed" 403 gives `403`. `FUNDS` needs the "buying power" text, and the broker's text reaches it (`alpaca.py:449-456`).
   - The reset uses the New York date (`gateway.py:245`).
   - After a restart it pages again, which is acceptable (finding 7).
5. **F5.**
   - The parser accepts `multiplier` as a string only and `shorting_enabled` as a bool only. Levels may be an int or a digit string (lenient); anything else is None, which counts as a mismatch.
   - `>=` is applied, so levels 3/3 pass.
   - Weakened tests from the fake-broker change: not found. No test, `src` or `scripts` code builds `Account` other than `alpaca.py:278` and the fake.
   - Alpaca's live field types are not asserted here: confirm them at the canary runbook's account-read step.
6. **Test honesty.**
   - Red on `integration`: `test_f1_flatten_unknown_halt_bounded_five_minutes` (no sells), `test_f2_zero_bid...` (`ValueError`), `test_f3_dne_sweep_retries...` (marked done after one failure), `test_f5_arming_is_refused...` (no check).
   - Regression pins that also pass on `integration`: `test_f1_a_confirmed_halt...` and `test_f1_an_engine_exit...`.
   - Passes trivially: the page-once part of the zero-bid test (finding 6).
7. **Docs and codes.**
   - `ACCOUNT_FACTS_MISMATCH` and `BROKER_REJECTED_ENTRY[_class]` are in the codes table.
   - `DNE_SWEEP_FAILED`, `ZERO_BID_CLOSE`, `FLATTEN_FAILED` and `FLATTEN_HALT_UNKNOWN_EXPIRED` are described in prose (`engine-api.md:109-110`, `kill-states.md:29-36`); there is no table for page and journal codes.
   - red_green has mutations for all of them.
   - Times (5 min, 2 min, 5 tries) match the code. `kill-states.md` item 8 does not say when the bound starts (finding 3), and the class list is incomplete (finding 7).

## Re-review (2026-12-06, same branch, uncommitted)

**Verdict: FIX FIRST** (new finding R1 brings back part of blocker 3 for options)

| # | Status | Evidence |
|---|---|---|
| 1 | closed | `oms/manager.py:745-748`: no bid counts as no quote, `FLATTEN_NO_BID` once. After the bound, a limit at the broker mark less 2% (`:788-792`) rests as an offer near value. Against an empty bid it is not marketable, so it does not bring blocker 1 back. |
| 2 | closed | `oms/manager.py:539-541` and `gateway.py:636`: `EXIT_NO_BID` |
| 3 | partly closed | `oms/manager.py:749-755`: `halt_unknown_since` is cleared by a confirmed halt or a `trading` reading. Not closed when the bid is zero: see R1. |
| 4 | closed | `oms/manager.py:797-813`: the widest collar is repriced each poll, `FLATTEN_LADDER_EXHAUSTED`, never a market order |
| 5 | closed | `oms/manager.py:713-721`: the exception's own code is paged |
| 6 | closed | `tests/unit/test_live_path_loopholes.py:128-141`: 4 polls with nothing working, so the guard is reached every poll |
| 7 | closed as documented | `docs/engine-api.md:235`. The fallback at `gateway.py:1037` still gives the raw status. Acceptable. |
| 8 | closed | `gateway.py:759-761` returns None; `broker/alpaca.py:72-76` uses `isascii` and try |

`note_once` keys on the trade's own notes (`oms/manager.py:437-444`), so it fires once per trade for the trade's whole life. That is fine.

### R1. blocker: a zero bid is turned into "no quote" before the halt check, so a confirmed halt counts as unknown
- `oms/manager.py:745-755`
- Scenario: during a confirmed halt, OPRA usually shows a 0 bid. Setting `q = None` there makes the halt count as unknown and starts `halt_unknown_since`. If the state then reads `unknown` with a bid, the bound has already run out, so collared limits go out at once while the symbol may still be halted. `exit()` re-reads the quote, but on that read the state is only `unknown`.
- Fix: clear `q` for no bid only when `q.halt_state != "halted"`; a confirmed halt with a zero bid waits as a halt. Add a test: halted with bid 0 for 6 minutes, then unknown with a bid, and no sell.

### R2. should-fix: a zero bid while the halt state is unknown never sells after the bound
- `oms/manager.py:792`
- Scenario: the broker-mark path calls `exit()` without `halt_unknown_ok`. The fresh quote is `unknown`, so `halted` is True, and every poll ends in `EXIT_DEFERRED_HALT`. This is F1's original expiry-day case for a no-bid contract, still waiting with no end.
- Fix: pass `halt_unknown_ok=True` on that path when the episode is unknown and not a confirmed halt.

**Final check: MERGEABLE.**
- R1 closed. At `oms/manager.py:745`, a zero bid is treated as no quote only when `halt_state != "halted"`, so a confirmed halt with no bid keeps its quote and clears `halt_unknown_since` (`:751-753`). Pinned by `test_live_path_loopholes.py:483`.
- R2 closed. The broker-mark close after the bound passes `halt_unknown_ok=True` (`oms/manager.py:804`). `exit()` lifts only `unknown` (`:530-533`), so a confirmed halt on its own re-read still refuses. Pinned by `test_live_path_loopholes.py:501`.
