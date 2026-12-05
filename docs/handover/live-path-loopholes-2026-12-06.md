# Live-path loopholes, 2026-12-06 (execution at f3e0196, `integration`)

## Summary
1. 1x / cash-only: no code assumes 2x, `daytrading_buying_power` or `regt_buying_power`. Options are sized and margin-checked on `options_buying_power` (risk/guard.py:170, risk/margin.py:47). `cash`, `multiplier`, `shorting_enabled` and the options level are never read. `MARGIN_DEFICIT` makes sense at 1x: with long options only, equity is at or above the maintenance margin, so it cannot refuse every entry or let through one the account cannot pay for.
2. Unsettled funds: sizing uses the broker's own `options_buying_power`, so the code adds nothing on top. Whether that figure at 1x counts the T+1 proceeds of an option sale is a question for Alpaca. A broker 403 on an entry is neither paged nor counted (F4).
3. Expiry: the clone picks 0DTE when one is listed (`expiry: nearest`, within 7 days). Execution enforces no openings at 14:30, flat at 14:45 and DNE at 14:55. The clone also sends `DNE_EXPIRY` on every forced close (gateway.py:1045). Exits can still wait forever on an `unknown` halt state (F1), and the DNE sweep does not retry if the clone is down (F3).
4. The stop rest sizes from `pos.qty` less our own resting sells (oms/manager.py:369), so a lagging `qty_available` does not block it. A broker refusal is bounded: after 4 refusals on consecutive 1-2 s polls (about 4-8 s, no backoff) the gateway pages and closes, once a minute. That close can crash the poll on a zero bid (F2).
5. Kill 3 sends a collared limit per trade (no `DELETE /positions`) and never a market order for an option. A partial flatten is followed by `_resume_exit`, with a stop rested on the remainder. F1 and F2 can still block it.

## Findings (ranked by money at risk)

### F1. Flatten waits forever on an `unknown` halt state while a quote exists, though kill-states.md promises a 5-minute bound
- **Severity:** loses-money
- **Evidence:**
  - oms/manager.py:708-720: with a quote present, it returns False every poll; the broker-mark close at 721-733 runs only when there is no quote.
  - quotes.py:51 counts `unknown` as halted.
  - market-data halts.py:162,171,179 reports `unknown` on any halt-feed gap.
  - docs/kill-states.md:29-32 promises the 5-minute bound.
  - Execution's `exit()` halt hold is already recorded (C10); this finding is the flatten bound only.
- **Scenario:** the SIP halt feed drops at 14:40 on expiry day while OPRA quotes keep flowing. The expiry, kill-3 and session-end flattens all wait. The 14:55 DNE then makes an ITM 0DTE contract expire worthless. A non-expiry contract is held overnight once its DAY stop lapses.
- **Fix:**
  - quantdesk-execution, oms/manager.py `flatten`: apply the E6 bound to `halt_state == "unknown"` with a quote. After 5 minutes, or at close - 5, send collared limits off the bid; keep waiting on a positive `halted`. Add a test.
  - Owner decision: the doc or the code is the rule (re-review section 2(b)).

### F3. The DNE sweep runs once and never retries a failed positions read
- **Severity:** loses-money
- **Evidence:**
  - gateway.py:698 sets `_dne_done` before the sweep.
  - gateway.py:731-735: on a read failure it pages and returns `[]`.
  - The backstop is jobs.py:161-174 at infra jobs/execution.yaml:16 (14:55). It is the same single call, and it exits OK on an empty sweep.
  - The clone's per-attempt `DNE_EXPIRY` (gateway.py:1045) covers this only while the clone is running; its unit is `Restart=no`.
- **Scenario:** the clone is down, and Alpaca blips or returns a 429 at 14:55-14:56. Both sweeps fail and nothing retries before the 15:00 DNE cut-off. An ITM 0DTE contract auto-exercises into 100 shares that US$500 at 1x cannot fund.
- **Fix:**
  - quantdesk-execution, gateway.py `_expiry_rules`: set `_dne_done` only once every expiring position has a DNE accepted. Retry each poll until close - 61 min, then page `DNE_INCOMPLETE`.
  - jobs.py: exit non-zero on an empty sweep after a read failure.
  - Alpaca support answer: the cut-off for API DNE instructions.

### F2. A zero bid raises `ValueError` in flatten and aborts the whole poll
- **Severity:** blocks-trading
- **Evidence:**
  - protect/orders.py:40-42 and broker/ticks.py:37 (raises on a price <= 0), called at oms/manager.py:739, 524 and 730.
  - quotes.py:42-47 and market-data service.py:322 pass `bid: 0` through.
  - Nothing catches it in `kill.apply`, `_session_rules` or `_expiry_rules` (gateway.py:513-515, kill/controller.py:102). It is logged as `poll_failed` (`__main__.py:125`) and not paged.
- **Scenario:** a held 0DTE contract goes no-bid, and kill 3 or a flatten reaches it. Every poll then raises: later trades are not flattened, and reconcile, latches and the health file are skipped. The DNE is skipped only when kill 3 or the 15:50 session rule raises; at 14:45 the sweep has already run.
- **Fix:**
  - quantdesk-execution, oms/manager.py: treat `bid <= 0` like no quote (page `FLATTEN_NO_BID`, no sell).
  - Give the trade loops in `kill.apply`, `_session_rules` and `_expiry_rules` the same per-trade try and page as gateway.py:509-512.
  - Related: a bid under US$0.05 rounds to a 0.05 limit (ticks.py:41-42) that never fills. The cost is small, and the same check covers it.

### F4. Broker refusals of an entry (403, 422) are never paged or counted
- **Severity:** blocks-trading
- **Evidence:**
  - oms/sender.py:78-93 resolves a 4xx entry, and gateway.py:986-993 returns `BROKER_REJECTED_<status>` to the engine.
  - No page or counter for it was found in sender.py, outbox/resolver.py, gateway.py or the latches. The rejected branch at gateway.py:208 only replays the journal.
- **Scenario:** the options level is lowered, or the 1x `options_buying_power` lags unsettled proceeds. Every entry of the session is then refused at the broker, and the owner sees it only in the evening report.
- **Fix:**
  - quantdesk-execution, gateway.py `_entry_outcome`: page the first `BROKER_REJECTED_*` of the day, and disarm after 2 in one session.
  - Alpaca support answer: at 1x, does `options_buying_power` include unsettled option-sale proceeds?

### F5. Account facts the account must keep are not checked at arming or per order
- **Severity:** blocks-trading
- **Evidence:**
  - broker/alpaca.py:266-281 and types.py:65-81 do not parse `multiplier`, `shorting_enabled` or the options level fields.
  - core safety.py:233-251 checks only the record, the clock, the env and the account number.
  - The options-level part was in options-clone-review "facts" item 2. Multiplier and shorting are new.
- **Scenario:** a later dashboard change turns shorting on or raises the multiplier, and the gateway trades on without noticing. The account's long-only backstop is then gone, for an exercised put or an oversell. A level downgrade shows up only as the refusals of F4.
- **Fix:**
  - quantdesk-execution, broker/alpaca.py `account` and risk/guard.py `entry`: parse the fields and refuse with `ACCOUNT_FACTS_CHANGED` (page and disarm) unless `multiplier == 1`, `shorting_enabled` is false and the options level >= 2.
  - Owner decision: the expected values live in the arming record (core) or in the gateway config.
