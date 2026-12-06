# Readiness audit, 2026-12-05: the Options Clone on the road to live money

Auditor's read of all nine `quantdesk-*` repositories at `origin/integration` on 2026-12-05 (execution `e5db120`,
options-clone `c433ec6`, market-data `5e82bc6`, api `1c03795`, console `0343479`, core `8ee0758`, research
`a9063be`, infra `0c167fe`), against the approved plan rev 4 (kept with the owner; sections 4, 7, 8, 9 and the
readiness checklist), plan rev 5 (`plan-rev5-clone-first.md`) and this folder. Read-only on every repository; this
file is the only write. Nothing was deployed, armed, sent or browsed.

Owner decisions that bind this audit: the Options Clone goes live first and alone, Gap Hunter in the next phase;
starting capital US$500; the same Alpaca login, with the …Y7I pair for data only; agents never hold keys or arm.

**Evidence classes.** `code` = read at `origin/integration` (`repo/path:line`); `gh` = read from GitHub's API today;
`owner` = attested by the owner in `p1-record.md` and not re-checkable by an agent. Verdicts: **done**, **partial**,
**not started**, **wrong** (the repository or a document says something false, or a rule is broken).

## Headline

**Not ready to arm. The code is close for the clone; the evidence is not.**

- The gateway implements almost every plan §4 bullet. Four of them have code but no named test, and one has no code.
- The clone's live-money review is closed in code (#3, #5 merged).
- The things that stand between today and a first contract are mostly owner items, plus three code items:
  - **Owner items:** ~~Level 2~~ (granted, see the addendum), the C8 dollar numbers, `accounts.json`, the live key, P4 experiments, Alpaca support answers.
  - **Code items:**
    - a stale vendored execution jobs file that drops `deliveries-read`;
    - the console has no `kill_clear` or `close_delivery` button;
    - research reports have no path to the api.

---

## 1. Plan §4, the execution gateway: code and named test per bullet

All paths are in `quantdesk-execution`. The test list is `docs/tests.md`; the red/green record is `docs/red-green.md`.

| §4 bullet | Verdict | Code | Named test(s) | Note |
|---|---|---|---|---|
| Off unless the owner arms, one session; arming from the api | done | `gateway.py:360-392`, core `safety.arming_violations` | `test_the_arming_comes_from_the_api_and_an_owner_disarm_there_ends_it`, `test_an_unreachable_arming_source_turns_entries_off`, `test_g12_a_restored_arming_is_checked_again` | |
| Arming record: account, environment, budgets, limits, session expiry | done | core `safety.py:149-154`; api `control.py:206-229` refuses above the ceilings | core `test_assert_armed_refuses_a_denylisted_account_even_if_allowlisted_elsewhere`, `…_a_paper_shaped_account`; `test_r8_arming_actor_with_a_newline_is_refused` | api ceilings are 0 on the host (row 5a): arming is impossible until the owner sets them. That is safe, and it is an owner step |
| Account and environment re-checked **before every order** | partial | `risk/guard.py:110-116`, on a fresh account read at `gateway.py:852` | `test_c6_the_account_is_read_fresh_for_every_entry`, `test_pr665_the_account_is_checked_before_any_rollback_cancel` | No execution test changes the account between arm and entry. The denylist is tested only in core |
| Disarm on latch, journal failure, reconcile mismatch, contract hash | done | `gateway.py:185`, `:318-341` | `test_h4_a_journal_failure_refuses_entries_and_disarms`, `test_g15_a_contract_mismatch_disarms`, `test_pr717_a_broken_journal_chain_refuses_arming` | |
| Disarm on clock skew > 2 s | done | `gateway.py:439-441` | `test_chaos_a_clock_jump_disarms_and_exits_still_work` | |
| Disarm on lost data entitlement | **wrong (doc and plan)** | `gateway.py:232-248` turns entries **off**, not a disarm (re-review E8, deliberate) | `test_e8_three_failed_entitlement_reads_turn_entries_off_and_a_good_read_turns_them_on` | `docs/tests.md` still lists the old name `test_e8_lost_data_entitlement_disarms`, which does not exist. `gateway.py:10` and plan §4 still say "disarms" |
| Disarmed = close and cancel only; caps never block exits | done | `risk/guard.py:179` (`exit_codes`) | `test_pr712_caps_latches_kills_and_disarming_never_block_an_exit` | |
| Live flag fail-closed; paper accounts denied | done | core config; `config.py:4` | `test_pr715_a_live_flag_that_is_not_plainly_off_refuses_to_start`, `test_m1_no_paper_host_anywhere_in_source_or_docs` | |
| Intent id, fsynced outbox, raw response journalled | done | `oms/sender.py:1-12`, `outbox/store.py:3` | `test_chaos_a_crash_between_the_outbox_write_and_the_send_never_doubles_or_guesses` | |
| trade_updates stream plus polling | done | `broker/stream.py` | `test_h5_with_the_stream_down_fills_are_found_by_polling`, `test_stream_updates_resolve_legs_and_a_reconnect_re_reads_every_unresolved_leg` | |
| 404 after timeout stays pending (C1); duplicate terms compared (H3) | done | `outbox/resolver.py` | `test_c1_*` ×4, `test_h3_*` ×3 | |
| Reads retried bounded, sends never; statuses as given; tick, `qty_available`, paging, no redirects (M1–M6) | done, one gap | `broker/alpaca.py:188`, `broker/ticks.py` | `test_m2_*`, `test_m3_*`, `test_m6_*`, `test_g_e20_qty_available_bounds_a_sell` | Option ticks are on a fixed $0.05/$0.10 grid with no per-contract tick (known gap; Alpaca fact unverified) |
| Stocks: OTO, partial fill → cancel, confirm, standalone stop (C3, H1) | done | `protect/stocks.py` | `test_c3_*`, `test_h1_*`, `test_chaos_a_partial_fill_meets_the_wash_trade_403_…` | Not used by the clone |
| Options: resting single-leg stop after the fill, verified every poll, re-rested (#716) | done | `protect/orders.py:17`, `oms/manager.py:341-351` | `test_c2_an_option_fill_gets_a_resting_single_leg_stop`, `test_pr716_a_missing_protective_sell_is_rested_again` | Proven only against the broker double. The live "rests and triggers" fact is P4 experiment 1 (not done) |
| Options: cannot rest → page and close | done | `oms/manager.py:285,346-350` | `test_c2_an_option_stop_that_cannot_rest_pages_and_closes` | `protect_given_up` is not in the engine state body; the clone closes on its own 60 s timer instead |
| Software exits cancel and replace the stop (C2) | done | `oms/manager.py` | `test_port_an_exit_is_deferred_when_the_stop_cancel_cannot_be_confirmed` | |
| Premium capped: lose at most what was paid | done | `risk/sizing.py:8,50-57` | `test_c6_the_per_trade_loss_assumes_the_stop_gaps_through`, property `test_the_size_respects_every_limit` | At US$500 the binding cap is `equity_fraction` 0.25 (`risk/limits.py:13`): ask ≤ 1.25 (review C8) |
| Unknown positions never adopted (C5) | done | `reconcile/poll.py` | `test_c5_*` ×3 | |
| Size = least of budget, equity × fraction, buying power (C6) | done | `risk/guard.py:155-169` | `test_c6_size_is_the_least_of_budget_equity_fraction_and_buying_power`, property tests | |
| Per-day / per-week dollar latches, correlated-loss stop | done | `risk/latches.py:1-25`, `gateway.py:664` | `test_g_e23_the_internal_engine_never_trips_the_correlated_latch`, `test_e24_a_deposit_before_arming_does_not_mask_a_loss` | |
| Position-count cap | **partial: no test** | `risk/guard.py:152` (`MAX_POSITIONS`) | none: no test names or asserts `MAX_POSITIONS` | |
| Gross exposure cap | done | `risk/guard.py:168` (`gross_left`) | property `tests/property/test_sizing.py:36,51` | |
| Per-symbol concentration cap | **partial: no test** | `risk/guard.py:171-173` (`CONCENTRATION`) | none | |
| Maximum order rate | **partial: no test** | `risk/guard.py:146-147` (`ORDER_RATE`), `risk/limits.py:23` | none | |
| Fat-finger collar vs NBBO | done | `risk/guard.py:105-106` | `test_h7_the_fat_finger_collar_blocks_the_entry` | |
| Intraday-margin deficit refused before send | **not started** | no code mentions it; only `buying_power` / `options_buying_power` cap size (`risk/guard.py:165`) | none | Low exposure for long options at 1x buying power. Still, the bullet is unimplemented, and the plan says it is |
| PDT fields never read | done | | `test_m5_the_pdt_fields_are_never_read` | |
| Kill states 1/2/3; root kill covers every engine | done | `kill/controller.py` | `test_c4_*` ×5, `test_pr709_the_root_kill_stops_every_engine`, `test_chaos_a_halt_during_a_kill_3_flatten_…` | |
| Engine heartbeat lost → its entries cancelled | **partial: no test** | `kill/controller.py:55`, `risk/guard.py:127`, `risk/limits.py:32` (30 s) | none: no test lets a heartbeat lapse (`ENGINE_HEARTBEAT_LOST` appears in no test) | The clone's side is tested (`test_live_review.py`); the gateway's reaction is not |
| Gateway silent → off-host page in 2 min | done (owner) | `jobs.HC_SLUG`; infra `monitoring/healthchecks.md` | `test_pr636_the_health_file_is_what_the_off_host_watchdog_and_healthcheck_read` | `qd-execution` check exists, paused (owner) |
| Intraday only: flat by close − 10 min | done | `risk/limits.py` | `test_g10_every_trade_is_flat_by_the_close_minus_10_minutes` | |
| Feeds SIP/OPRA only; quote age; spread; future-dated | done | `quotes.py`, `risk/guard.py:90-106` | `test_pr718_pr720_*`, `test_h7_*`, `test_pr725_a_future_dated_quote_fails_closed` | |
| Halts: never exit into one; circuit breaker = kill 1 | done | `oms/manager.py:508` | `test_h6_*` ×3, `test_bb_no_market_order_while_the_halt_state_is_only_unknown` | |
| Expiry day (code: 14:30 no openings, 14:45 flat, 14:55 DNE) | done in code; **plan text stale** | `risk/limits.py:28`, `reconcile/expiry.py:3` | `test_e9_expiry_day_times_are_14_30_14_45_14_55_and_follow_a_half_day`, `test_h8_*` | Plan §4 still says 15:00 / 15:10 |
| `DNE_EXPIRY` sends do-not-exercise | **partial** | `gateway.py:1019`, exact match | `test_a4_an_exit_with_reason_dne_expiry_sends_do_not_exercise` | Review C4: a prefix match (`DNE_EXPIRY_R1`) is still not accepted. The clone now always sends the exact code, so this is inert today. DNE on the live account is unconfirmed |
| Calendar checked against the broker; broken macro row fails closed | done | `gateway.py` (`CALENDAR_NOT_COVERED`) | `test_m4_*`, `test_e17_arming_needs_the_calendar_to_cover_today` | |
| Chained journal; entries stop on write failure; chain verified at arm | done | `outbox/journal.py:1` | `test_h4_*`, `test_chaos_a_full_disk_stops_entries_keeps_exits_and_recovers_the_chain`, `test_g_e12_a_torn_journal_starts_close_only` | |
| One lease per account, fencing token, before every send (H2) | done | `oms/sender.py:5`, `lease/lease.py:134-163` | `test_h2_*`, `test_g11_arming_needs_the_lease`, `test_g1_a_gateway_fenced_out_cannot_cancel` | |
| Mutation score ≥ 80 % | open | execution `.github/workflows/mutation.yml` (`--min 80`); core `mutation.yml` | `mutation` | Audit 2026-12-06: until execution #9 and core #4 the mutants tree was not importable, so no run had ever scored a mutant (execution's 2026-12-05 run checked 0 of 4529 and showed green because `tee` hid the gate's exit code). Core's first real score is 65 % (1152/1771), below the gate; execution's first real run is in progress. P3's mutation criterion is not met |

**Where the fake broker flatters the result** (from the reviews, still true at `e5db120`):

- The rig confirms cancels in 4 polls; production waits up to 20.
- The rig has no `RateBudget`, so call counts are demand, not what the budget would allow.
- The broker double refuses any oversell with a 403, so it can never show a short opening.
- Option ticks: the double accepts the gateway's grid, while a live nickel-grid refusal path was only probed by hand (execution review E10).
- Every option-stop test proves "rests and is re-rested" against a broker that always accepts a single-leg option stop. Whether the live broker does is P4 experiment 1, not yet run.

None of this is misleading in the way the clone's old rig was (review C2, now fixed). It is the boundary of what a double can prove.

## 2. Plan §7, the console

Paths are in `quantdesk-console` unless marked. "Today" means the live host as recorded in `p1-record.md`:

- execution is not deployed;
- no engine runs;
- market-data reports `degraded` (calendar);
- no routine sends to the api.

| Item | Verdict | Evidence | Data today |
|---|---|---|---|
| Today page | partial | `src/app/page.tsx:10-33` | Snapshots answer 404 `NO_SNAPSHOT` (api `reads.py:70-71`): safety panel shows "Not known" |
| Gap Hunter page | done | `src/app/gap-hunter/page.tsx:7`, `src/components/engine-page.tsx:18-128` | empty (parked engine) |
| Options page (engine + focus/edition) | done | `src/app/options/page.tsx:8`, `src/components/options-desk.tsx:15-70` | empty. `/api/focus` 404 `NO_EDITION` (api `reads.py:35-37`): no routine posts |
| Trades (R curve, R bars, #708) | done | `src/app/trades/page.tsx:14-50`, `src/components/charts.tsx` | empty (no order events) |
| Calendar page | **not started** | no route (`src/components/client/nav-tabs.tsx:8-20`) | n/a |
| Research page | partial | `src/app/research/page.tsx:8-35` | "None sent yet": research has no sender (below) |
| Records page | **not started** | no route | n/a |
| Operations page | done | `src/app/operations/page.tsx:12-73` | yes: execution `NEVER_REPORTED`, market-data degraded |
| Risk page | **not started** | no route | n/a |
| Engineering page | done | `src/app/engineering/page.tsx:10-73` | yes (static) |
| Colour-first panels; denylist; strict schemas | done | `src/components/panels.tsx:12-50`; `src/lib/denylist.ts:4-42` applied at `src/lib/reads.ts:23`; `src/lib/schemas.ts:9-21` | |
| #707 safety tiles | done | `src/lib/safety.ts:59-178`; e2e `test/e2e/desk.spec.ts:3-30` | "Not known", never "all clear" (correct) |
| #642 now-state, freshness, timeline, R ladder | done | `src/components/engine-page.tsx:26-97`, `src/lib/freshness.ts:15-25` | empty |
| #631 progress strips | done | `src/lib/progress-strip.ts:31-62` | empty |
| #645 research arms | **not started** | nothing in `src/app/research/page.tsx` | n/a |
| #727 unreadable rows skipped and counted | done | `src/lib/reads.ts:58-80,115-125` | |
| #726 fail on any server error | done | `test/e2e/fixtures.ts:16-22`, `test/e2e/global-teardown.ts:8-15` | |
| #710 phone accessibility | done | `test/e2e/pages.spec.ts:3-26`, `playwright.config.ts:32` | |
| Live: armed or not + expiry | done | `src/app/live/page.tsx:44-58` | yes (not armed) |
| Live: budgets, latches, protected-at-broker badge, working orders | done | `src/app/live/page.tsx:17-30,104-166` | empty until execution publishes snapshots |
| Live: reconcile state | done | `src/app/live/page.tsx:36-37,77-88` | empty |
| Live: SLO status | **wrong (source)** | `src/app/live/page.tsx:168-183` | execution publishes all four SLOs as `None` (`quantdesk-execution/src/quantdesk_execution/gateway.py:1264-1269`): "Not reported" for ever |
| Owner controls kill 1/2/3, disarm, arm | done | `src/components/client/control-bar.tsx:139-143`; api `app.py:134-183` | usable |
| Arm needs step-up; kill/disarm one call | done (as decided) | `src/lib/control.ts:42`; api `control.py:3-5` | step-up only on arm (open owner decision in `README.md`) |
| Every action audited | done | api `control.py:5-6`; `/audit` | yes |
| `kill_clear` and `close_delivery` controls | **not started** | api has both (`app.py:155` for `close_delivery`); no button in `control-bar.tsx:139-143` | A kill set from the phone cannot be cleared from the phone. A delivered long cannot be closed from the console |
| SSE live updates | done | `src/app/api/stream/route.ts:7-25`, api `sse.py:57-60` | connects; no events yet |
| TCA | partial | `src/app/tca/page.tsx:7` (generic report table) | empty: no research sender |
| P&L attribution and drift, decision by decision | partial (summary only) | `src/app/drift/page.tsx:7` | empty |
| Host and data health | partial | `src/app/host/page.tsx:11-80` (rate budget only as a "halved" flag) | yes for market-data |
| Daily statement, fees, AUD view | **not started** | no page; api stores `journal` ingest (`ingest.py:54`) with no read route | n/a |
| Console verifies the Access JWT | presence only (by design) | `src/proxy.ts:11`; the api verifies it on control (`security.py:148-161`, `cfaccess.py:41-73`) | the edge is the gate (A1 pass) |

**Data the api does not receive today, and why:**

| Feed | Sender in code | Arrives today | Blocker |
|---|---|---|---|
| execution snapshots, order events, health | `quantdesk-execution/jobs.py:153-165`, `api_client.py:70-79` (`gateway-1`) | no | execution not deployed (P5) |
| routine editions (radar, options, journal) | api `POST /ingest/{doc}` (`app.py:111`), key id `routine` | no | the routine's second target and key are not wired (P1 record: "second Access application" pending) |
| research reports (TCA, drift, attribution, replay, gates) | **none**: research runs with `network_mode: none` (`compose/qd-research.yaml:1-3`) and writes files only | no, **even after go-live** | a sender or an ingest job must be built (quantdesk-research or quantdesk-infra) |
| market-data heartbeat | `quantdesk-market-data/heartbeat.py:57` | yes | none |

## 3. Plan §8 phases and the readiness checklist

| Item | Status | Evidence | Single next action | Owner |
|---|---|---|---|---|
| P0 Foundation | done, with gaps | CI green (README); rulesets (gh): one org ruleset `protect-default-branches` on all nine, **deletion and non-fast-forward on the default branch only** | Add required `ci`, two reviews on core and execution, and protection on `main` | owner (GitHub) |
| P1 Platform | done | `p1-record.md` A1–A4 pass (owner) | Close the stale rows (section 6) | infra (docs) |
| P2 Market data | **not started** | no session recorded; the P1 record's blocker is wrong (section 5) | Ping `/quote` and `/option/quote` from inside the network on the next weekday and log entitlement, streams, tape, 429s | owner (host) + quantdesk-market-data (pings) |
| P3 Engines and gateway | partial | clone review closed (#3, #5); QD-EXP-0002 **not run** (`p3-result.md`); QD-DEC-0001/0002/0003 and QD-EXP-0001/0002 all `status: PROPOSED` (code) | Accept or amend the PROPOSED records, then run QD-EXP-0002 on 2026-12-18 | owner (accept); then owner runs, research records |
| P4 Paper-lab experiments | **not started** | no record found by search in `trading-lab-research` `origin/integration` since 2026-11-28 | Register the first of the four (option stop rest-and-trigger, 1 contract on …3VG) | owner, in trading-lab-research |
| P5 Go-live | not started | no live account, key or `accounts.json` | Ask Alpaca support for Level 2 now | owner |
| P6 Scale-up | not started | QD-DEC-0002 gate template PROPOSED | Name metric, sample and threshold before the first live session | owner |
| Checklist: P0–P4 passed | no | rows above | as above | |
| Checklist: EOD reconcile dry run on the empty live account | not started | needs execution deployed with the live key | at P5, run `eod-reconcile` before arming | owner |
| Checklist: restore test passed | done (P1) | A2 (owner) | re-run on a host with real journals | owner |
| Checklist: off-host dead-man page | partial | `qd-drill` A3 pass (owner); `qd-execution` left unpinged never shown | after execution deploys, stop it outside a session and receive the page | owner |
| Checklist: Alpaca-app flatten runbook on the phone | not started (no record) | `kill-and-flatten.md` "Manual fallback" | save and walk through once, no order | owner |
| Checklist: evidence gate met | not started | QD-DEC-0002 PROPOSED | pre-register the clone's gate | owner |
| Checklist: dollar limits set | not started | api ceilings are 0 (row 5a); clone `config/risk.yaml` still 750/2250/3750 | decide the C8 numbers (section 4) | owner |
| Checklist: Alpaca support answers | not started | 12 facts open (`execution-review.md`, clone review "Live-account facts") | send the questions | owner |
| Checklist: tax and legal | not started | | owner's advisers | owner |
| Rev 5: Level 2 granted | **done** (addendum) | the owner's dashboard read, 2026-12-05 (`go-live-checklist.md`, decisions table) | none | owner |
| Rev 5: first stop seen resting at the broker within a minute | not started | | at P5, day one | owner |
| Rev 5: DNE confirmed on the real account | not started | Alpaca fact 16 verified in docs only | Alpaca support | owner |
| Rev 5: clone evidence gate pre-registered, date set | not started | | QD-DEC-0002 instance | owner + quantdesk-research |

## 4. The options-first path: what is not yet true

| Need | Status | Evidence | Next action | Owner |
|---|---|---|---|---|
| Options Level 2 on the live account | **done** (addendum) | the owner's dashboard read, 2026-12-05: Level 2 shown, Algo Trader Plus active | none; DNE on live stays with support | owner |
| C8 dollar numbers for US$500 | not started | clone `config/risk.yaml` O: `max_premium 1500`, `max_limit_price 15.00`, latches 750/2250/3750; `config/options_clone.yaml:86` `max_ask 15.00`; execution `risk/limits.py:13` `equity_fraction 0.25` (ask ≤ 1.25) | Write the arming numbers (budget, per-trade, per-day, per-week) and the api ceilings; decide whether `equity_fraction` stays | owner |
| Clone-side premium filter tied to the budget | not started | the clone reads no `left_usd` or equity (`git grep` finds none in `src`); every entry above 1.25 is a gateway `SIZE_ZERO` refusal that burns an order | A QD-DEC-0001 code, then a clone PR that reads the gateway's budget left and skips unaffordable contracts | owner (code) → quantdesk-options-clone |
| `accounts.json` (allow live, deny …Y7I, …3VG, …JU0) | deferred to P5 | P1 record 2.9 | write at P5 with the real number | owner |
| Engine key registered | done (owner) | P1 record 4s: `options-clone-1` in both key maps, `gap-hunter-1` in neither | none | |
| Live trading key in Secret Manager | not started | the two live-key secrets exist empty (P1 defect 12) | add versions at P5 | owner |
| Execution journal init and first deploy | not started | owner checklist 5b | at P5, `init` then `qd-deploy execution` | owner |
| Clone journal init, image pinned | not started | owner checklist 5b | `qd-deploy options-clone` + `init-journal` | owner |
| DNE through the API on live, and its cut-off | not started | execution `docs/alpaca-facts.md` fact 16 (docs only) | Alpaca support | owner |
| OPRA routes verified live | partial | `/health` shows OPRA stream ok (row 5e, owner). The clone calls `/option/chain/{root}`, `/option/quote/{occ}` and `/option/contracts/{root}` (clone `src/quantdesk_options_clone/marketdata.py:158,172,191`). The first two serve without a calendar; `/option/contracts` answers 503 `CONTRACTS_UNAVAILABLE` until execution's relay exists (market-data `relay.py:95-105`) | Exercise chain and quote in P2 now; `contracts` (the clone's OI read) can be proven only once execution is up | owner (host) |
| Routine second send target | not started | P1 decisions: "second Access application … pending"; api 404 `NO_EDITION` | Create the routine key (`routine` id in `qd-api-ingest-keys`) and the Access service token, then add the second target to the routine | owner |
| Without it: fallback names | known | clone pages `names-fallback` (review C12, fixed) and trades SPY and QQQ, whose premiums mostly exceed 1.25 | as above | |
| 20-session parity (QD-EXP-0002) | waiting | 10 comparable sessions on 12-05, 20 on **2026-12-18** (`p3-result.md`) | Restore backups and fetch SIP inputs before 12-18; marks helper merged (#4) | owner |
| P4 experiments: stop rest-and-trigger, kill-3 drill, 404-lag, slippage baseline | not started | none found | register each in trading-lab-research | owner |
| Infra unit `Restart=no` for the session job | open | `bin/qd-render-units:131` | Decide restart-on-failure for `options-clone session`, or accept it with the C7 heartbeat lapse as the signal | owner → quantdesk-infra |
| Off-host check that the clone's session started | not started | `monitoring/healthchecks.md` "Wanted" | api pings from the heartbeats it receives | quantdesk-api |

## 5. P2 blocker: the premise in the P1 record is wrong

The P1 record ("What P2 needs", item 1) says that without the calendar "every data route answers 503, so no session
can be verified". At market-data `origin/integration` (`5e82bc6`) that is not so:

| Part | Runs without the calendar? | Evidence (market-data) |
|---|---|---|
| Data routes (halt, quote, option quote, chain, snapshots, bars, news, corporate actions) | **yes**. The only gate is the entitlement | `service.py:200-201` → `entitlement.py:96-102`; each route calls it (`service.py:227,273,286,326,…,518`) |
| `/calendar` | no, 503 `CALENDAR_UNAVAILABLE` | `calendar_source.py:124-125`, `api.py:60-61` |
| `/option/contracts`, `/assets` | no, 503, but because execution's relay is absent, not the calendar | `relay.py:78-84,95-105` |
| `/bars` gap check | skipped, with a note only; `quality.ok` stays true | `service.py:554-558` |
| `/health` | HTTP 200 `degraded`; 503 only when a check is `down` | `service.py:630-634`, `api.py:184` |
| SIP and OPRA streams | yes, once the entitlement is proven | `service.py:116-138` |
| Entitlement probe (06:30) | yes; pages priority 5 and exits 1 on a non-200 | `__main__.py:64-89` |
| Tape recorder and 17:00 archive | yes (fixed 17:00 roll, no calendar) | `tape.py:35-47`, `archive.py:115-159` |
| REST budget 1,000/min, 429 halves and pages | yes | `budget.py:21,94-106`, `rest.py:91-94` |
| Heartbeat to the api | yes, every 60 s | `heartbeat.py:57` |

**What actually blocks P2:**

1. **Subscriptions follow demand.** SIP subscribes only `statuses` and `lulds`. OPRA subscribes nothing until a `/option/quote/{occ}` request arrives. With no engine running, the OPRA tape stays empty, so the "completeness at least production's tape" check has nothing to compare. P2 needs a demand driver.
2. **No off-host pings.** market-data pings no healthchecks.io check (`git grep hc-ping` finds prose only). Infra mounts the ping key into it unused (`compose/qd-market-data.yaml:52,97`).
3. **`/option/contracts` cannot be proven before execution.**

**The minimal change.** None is needed for the stream, entitlement, tape and 429-watch checks: they can run today.

For a repeatable demand driver that never touches a trading host, one small change in quantdesk-market-data is enough. A `p2-warm` job (or a config list `QD_MD_WARM_SYMBOLS`) asks its own `/quote` and `/option/quote` for the focus roots' near-the-money contracts during the session, so both streams and the tape carry real load. It talks only to market-data's own routes, which reach only `data.alpaca.markets` and `stream.data.alpaca.markets` (squid `egress-proxy/squid.conf:23,41`). Add the three wanted pings in the same PR (liveness, `probe`, `archive`).

A calendar of its own is not possible through the proxy: the data host has no `/v2/calendar` (`calendar_source.py:3-6`). An owner-supplied, read-only calendar file (`QD_MD_CALENDAR_FILE`, mutually exclusive with the relay URL, validated through core's `Calendar`) would make `/health` `ok` and `/calendar` serve before P5. It is optional for P2.

Hardening to consider at the same time: make a skipped gap check a quality code (so `quality.ok` is false) rather than a note. Today a cold-started market-data whose relay is down hands gap-unchecked bars to the clone as clean.

## 6. Hygiene drift since P0

| Item | Verdict | Evidence | Next action | Owner |
|---|---|---|---|---|
| Repositories public "for 2–3 days" from 2026-11-29 | **wrong (overdue)** | gh: all nine `PUBLIC` on 2026-12-05 | flip to private (CI then needs Actions billing and the token below) | owner |
| `QD_CORE_READ_TOKEN` | not set | gh: org secrets hold one other name only; no repo secrets on the nine | create before the flip | owner |
| GHCR package visibility | **unverifiable by the agent** | gh: 403, `read:packages` scope missing | owner checks each package is private | owner |
| Rulesets | partial | see P0 row | add required checks and reviews | owner |
| P1 record rows 2.6 (TOTP) and 2.8 (signing keys) say "pending" | **wrong (stale)** | row 4s says both were stored 2026-12-05 | mark done, pointing at 4s | infra docs |
| P1 record row 2b | open | `QD_CORE_READ_TOKEN` and Actions billing | as above | owner |
| P1 record row 2.2: "the default check was deleted" and "left: delete the default check" in the same cell | wrong (self-contradicting) | `p1-record.md` row 2.2 | keep one | infra docs |
| P1 record decision "apps still use ntfy until the Telegram change lands" | **wrong (stale)** | Telegram is in core (`telegram.py`), api, execution and market-data pins, and squid allows only `api.telegram.org` and `hc-ping.com` for paging (`egress-proxy/squid.conf:28`) | mark landed; delete the `qd-ntfy-topic` secret and the password-manager entry | owner + infra docs |
| P1 record "What P2 needs" item 1 and owner checklist 5b ("serves nothing", "/health 503 … is the expected P1 state") | **wrong** | section 5 | correct both | infra docs |
| Handover `README.md` and `options-clone-review.md`: "until #5 is merged" | **wrong (stale)** | #5 merged as `3100a84` on clone `integration` | update | infra docs |
| Clone README "CI on GitHub is billing-blocked" | wrong (stale) | `quantdesk-options-clone/README.md:62` | update | quantdesk-options-clone |
| Execution `docs/tests.md` names `test_e8_lost_data_entitlement_disarms` | wrong (renamed test) | the test is `test_e8_three_failed_entitlement_reads_turn_entries_off_…` (`tests/unit/test_review_fixes.py:176`) | fix the doc and `gateway.py:10` | quantdesk-execution |
| **Infra's vendored `jobs/execution.yaml` lacks `deliveries-read`** | **wrong** | execution `jobs.yaml` and `__main__.py:41,74` have the 07:00 `deliveries-read` job (E14); infra's copy (header "vendored at 62d565f") has `arm-window-check`, `expiry-sweep`, `eod-reconcile` only. No timer will be installed | re-vendor from execution `integration` | quantdesk-infra |
| 15:10/15:12 expiry times | mostly clean | execution and infra jobs use 11:55/14:55. `15:10` remains in the clone's normal-day flatten (correct, not an expiry time), plan §4 (stale) and `integration-decisions.md:33` (historical) | annotate the historical record | infra docs |
| `alpaca_live_*` names | consistent | the same names in execution config, infra compose, manifest and `secrets.md` | none | |
| `/control/KILL` | historical only | `integration-decisions.md:96` and the core review; core reads `ROOT` JSON | annotate as superseded | infra docs |
| Plan §6 "a separate … ntfy topic" | stale | Telegram since 2026-12-05 | note in rev 6 | owner |

## 7. The biggest live-money risk no document names

**No line of QuantDesk's order path will have touched a real broker before it handles real money.**

Execution is live-only by construction:

- `test_m1_no_paper_host_anywhere_in_source_or_docs`
- `test_m1_the_adapter_and_stream_take_their_hosts_from_core_live_only`
- core's single `Environment.LIVE`

Every send, protect, re-rest, cancel-confirm, DNE and kill-3 path is proven only against the broker double (section 1, "Where the fake broker flatters the result"). Two kinds of evidence do not close that gap:

- **The four P4 experiments run production's paper code, not QuantDesk's.** Their results transfer by analogy.
- **The readiness checklist's one live pre-check, the EOD reconcile dry run, only reads.**

So the first real `POST /v2/orders` that execution ever makes is the first live contract. Its first real stop is the protective sell on that contract. It is the same for the first real `do-not-exercise`, the first real wash-trade 403, and the first real option-tick refusal. These are the paths where execution review E10 showed a refusal cascading into market sells.

The documents name the unconfirmed facts one by one ("Nothing has run against a real host or Alpaca", the 12 facts). None of them names this structural gap, and no checklist item closes it.

**Suggested closure (owner decision):**

Before arming, do a one-session **owner-attended canary** on the funded live account:

1. One contract with a premium well under the cap, armed with per-day equal to that premium.
2. The owner watches the stop rest at the broker within the minute (already in rev 5).
3. Then a `kill 3` from the console while the position is open, to prove cancel-confirm-flatten on the real broker.
4. Then a `deliveries-read` and an `eod-reconcile` run.

Record it as a P5 pre-step in `go-live-checklist.md`. It costs one spread. It turns four "proven against a double" paths into observed ones before any unattended session.

**Second, smaller, also unnamed.** An exercised or assigned contract can leave the account holding stock that only the owner can close:

- With the `deliveries-read` timer missing on the host (section 6), the 07:00 read never runs. The delivered stock then shows up as an `UNKNOWN_POSITION`: a reconcile block, and no protective stop. (Execution's `reconcile/deliveries.py` gives a recorded delivery a stop at 90 % of cost; an unrecorded one gets none.)
- The only close path is `close_delivery`, which has no console button (section 2).

At US$500 one exercised call is many times the account. Alpaca's own expiry-day liquidation (fact 17) is the remaining backstop, and its terms for this account are not confirmed.

## The ten rows that matter most

1. **C8 numbers for US$500 are undecided.** The gateway sizes only contracts with an ask ≤ 1.25. The clone filters at 15.00 and does not know this. The latches say 750/2250/3750 and the api ceilings are 0. *Owner, then a QD-DEC-0001 code and a clone PR.*
2. **DNE on live and the 12 Alpaca facts are unasked.** Level 2, the hard prerequisite, was confirmed in the dashboard on 2026-12-05 (addendum). *Owner: Alpaca support now.*
3. **No QuantDesk order path has touched a real broker** (section 7). *Owner: an attended canary as a P5 pre-step.*
4. **Infra's execution jobs file drops `deliveries-read`.** Exercises and assignments go unread on the host. *quantdesk-infra re-vendor.*
5. **P2 is not blocked by the calendar.** The P1 record and owner checklist say otherwise. The real gaps are demand-driven subscriptions (the OPRA tape stays empty without load) and no off-host pings. *quantdesk-market-data warm job and pings; infra doc fix.*
6. **QD-EXP-0002 has not run and every research record is PROPOSED.** 20 sessions on 2026-12-18. *Owner accepts the records first.*
7. **P4 experiments: none registered.** *Owner, trading-lab-research.*
8. **Repos are still public on day 6; `QD_CORE_READ_TOKEN` is unset; rulesets lack required checks and reviews; GHCR visibility is unverified.** *Owner.*
9. **Console gaps:** no `kill_clear` or `close_delivery` button; the Calendar, Records and Risk pages are missing; research reports have no route to the api (TCA, drift and gates stay empty after go-live); the SLOs are always null from execution. *quantdesk-console, quantdesk-research or quantdesk-infra, quantdesk-execution.*
10. **Gateway guards with code but no test:** `MAX_POSITIONS`, `CONCENTRATION`, `ORDER_RATE`, `ENGINE_HEARTBEAT_LOST`. The intraday-margin bullet has no code at all. *quantdesk-execution: four red/green tests, and either implement the bullet or record it as out of scope for long options.*

## Addendum, 2026-12-05 evening: the live account

After this audit was written the owner opened the Alpaca dashboard (read by an agent in the owner's browser, read-only)
and then changed two settings. Recorded in `docs/runbooks/go-live-checklist.md` ("Dollar limits: owner decisions so
far") and `docs/runbooks/p1-record.md`; ticked in the console's `src/data/readiness.json`.

| Fact | Value | Effect on this audit |
|---|---|---|
| Options approval | **Level 2 granted** on the live account | Row "Rev 5: Level 2 granted" and section 4's first row are done. The hard prerequisite for P5 is met. |
| Data plan | Algo Trader Plus active on the login (SIP and OPRA) | Confirms the entitlement the market-data P2 sessions check. |
| Short selling | **off** (owner setting) | The gateway's long-only assumption is now also the account's. |
| Maximum margin multiplier | **1x** (owner setting) | Buying power stays cash-only when the equity passes US$2,000. |
| Funding | **funded: no** (US$500 deposit pending) | P5 still waits on the deposit. |
| Positions, orders | none | The reconcile dry run (checklist) can run against an empty account once execution holds the key. |
| Live API key id | visible in the dashboard overview's page text (secret not shown) | Owner regenerates the pair when creating the execution key at P5. |

Still open and the owner's: the deposit, the C8 dollar numbers, DNE on the live account, the remaining support
questions, `accounts.json`, the live key, P4 experiments, repo visibility and rulesets.

