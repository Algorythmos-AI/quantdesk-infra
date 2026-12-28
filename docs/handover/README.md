# QuantDesk P0 handover — 2026-11-29 (final: foundation merged)

**As of 2026-12-28 the current state is [state-2026-12-28.md](state-2026-12-28.md)**; start there. The newest session report is
[session-2026-12-28.md](session-2026-12-28.md). This page is a
historical record of P0, and [readiness-audit-2026-12-05.md](readiness-audit-2026-12-05.md) is the state it replaced.
Superseded below: P1 is done (2026-12-05, [../runbooks/p1-record.md](../runbooks/p1-record.md)); options Level 2 is
granted on the live account ([../runbooks/go-live-checklist.md](../runbooks/go-live-checklist.md)); the console's
`kill_clear` control shipped in quantdesk-console `459d204`.

Approved plan rev 4 (kept with the owner). Production (`trading-lab-research`, `trading-lab-host`, Vercel, the paper accounts) was not touched.

## State: every foundation PR is merged; `integration` CI is green in all nine repos

| Repo | `integration` | Evidence |
|---|---|---|
| quantdesk-core | `b68cd54`, tag **v0.1.0** = `bf506f0` (merge commit) | 414 tests; adversarial review + independent re-review, every item closed |
| quantdesk-execution | `fd827c2` | 201 tests; 146/146 guards red→green; review + re-review closed; `mutation` green (superseded: that run checked 0 mutants, see the audit of 2026-12-06) |
| quantdesk-market-data | `85cbd0b` | 232 tests |
| quantdesk-gap-hunter | `83931ba` | 153 tests, on execution's final contract |
| quantdesk-options-clone | `ceb2139` | 383 tests, on execution's final contract |
| quantdesk-research | `2ff4ec5` | 102 tests; QD-DEC-0001: 11 execution + 17 decision differences |
| quantdesk-api | `0e6d0b8` | 160 tests |
| quantdesk-console | `0343479` | 51 unit + 92 Playwright |
| quantdesk-infra | `e25c348` | 25 proxy cases, 34 units, stack brought up end to end; `docs/handover/` holds the review record |
| algorythmos-handbook | #9, #10, #11 merged | nine repos catalogued `active`, D-029, D-030 |

Repos are **temporarily public** (owner decision 2026-11-29) for free Actions; the catalog says so. Images are pushed to GHCR on every `integration` merge.
Execution's first two `integration` runs failed with GitHub "Internal server error" (correlation ids b0fbf53e…, d71a62de…), not a workflow fault; re-runs passed.

## Phase order (owner decision, 2026-12-05)

- **The Options Clone is the first engine to trade live.** Gap Hunter is built, reviewed and merged, but it is not deployed, scheduled or armed in this phase; it follows in the next phase after the clone has its live record.
- Starting live capital is **US$500**: under US$2,000 Alpaca gives 1x buying power and no shorting; day-one sizing is 1 contract; dollar latches are small (a 2% day latch is US$10).
- Consequence: Alpaca **options Level 2 approval on the live account is a hard prerequisite** for P5; ~~ask support early~~ (superseded: granted 2026-12-05). If it is refused, the phase order is the owner's to revisit.
- Deploy order on the host: platform (postgres, egress-proxy, api, console) → market-data → execution → options-clone. Gap Hunter's image is pinned only; no timer, no journal init, no engine key this phase.
- Before the first contract the clone had an adversarial live-money review: `options-clone-review.md` (15 findings, 7 of 14 hand-broken guards with no red test, the live-account facts to confirm). Its fix PRs are quantdesk-options-clone#3 and #5 (the one commit #3's merge missed); the per-finding status table is appended to the review.

## Owner actions, in order

1. **Rulesets** on all nine repos (owner only): require `ci` on `integration` and `main`; two reviews on core and execution; no force-push; `main` takes only release PRs from `integration`.
2. Confirm the GHCR packages are **private** (my token lacks `read:packages`).
3. In 2–3 days: flip all nine repos back to private, then set the repo secret `QD_CORE_READ_TOKEN` (read-only PAT on quantdesk-core) on the consumers, or CI fails at the core checkout.
4. Open owner decisions: the radar `report_url` pattern naming an AI-tool host in the copied ingest schema; step-up only on arm (kill/disarm are one call); a second trusted contact with Alpaca-app access.
5. **P1 host** (superseded: done 2026-12-05, `p1-record.md`) — `quantdesk-infra/docs/runbooks/owner-p1-checklist.md`: GCP project, VM, Secret Manager (names in `docs/secrets.md`), Cloudflare tunnel + Access, R2 buckets, healthchecks project, GHCR pull token, `/data/policy/accounts.json`, `/data/config/{api.json,scopes.json,jwks}`, TOTP seed, one-time journal `init` per app before its first deploy, Gap Hunter owner files, the cloud routines' second send target, a read-only R2 token on production backups.
6. **Alpaca support** (before P5): Australian eligibility and options Level 2; the "US residents" heading in the Terms; AUD funding costs; DNE through the API on live and its cut-off; the real per-account rate limit; OTO leg behaviour after a partial fill then cancel; whether an OTO parent may be a stop-limit; `statuses`/`lulds` channels on Algo Trader Plus; option tick sizes per contract; the activity date basis for exercise/assignment. Plus Australian tax and legal advice.
7. **Paper-lab experiments** (plan §10) in trading-lab-research, each with its own record.
8. Next engineering phases: P2 market data on the host, P3 golden replays against production journals, then the live readiness checklist.

## Known gaps that remain in code (named, not hidden)

- Option stop prices use the $0.05/$0.10 grid; no per-contract tick from the chain.
- A short delivery from an assigned put is paged, never closed automatically; a long delivery is closed only on the owner's `close_delivery` control.
- A deposit made after arming masks the day latch until the end-of-day cash-flow read.
- Gap Hunter needs the owner's two files before any pool exists; its reversal-rule loop is not ported; the clone's heartbeat starts at arm (09:25); an `absent` entry that fills after the engine gave up shows as an unknown position (entries off, page).
- Console: ~~`kill_clear` UI not built~~ (superseded: shipped in console `459d204`); the Access JWT is verified at the edge and by the api, presence-checked in the console.
- ~~Nothing has run against a real host or Alpaca~~ (superseded: P1 done 2026-12-05); golden replays (P3) not yet run: the extraction procedure and converter exist, the backups lack bars, quotes and chains, see `p3-result.md`; the 12 live-account facts in `reviews/execution-review.md` are unconfirmed.
