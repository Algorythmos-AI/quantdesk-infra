# QuantDesk P0 handover — 2026-11-29 (updated after the first merges)

Approved plan: `~/.claude/plans/pasted-content-id-e23a-act-as-cuddly-puzzle-of-920068b3-f748-4563-b932-5e028e17221a.md` (rev 4).
Production (`trading-lab-research`, `trading-lab-host`, Vercel, the paper accounts) was not touched by anything in this work.

## State

| Repo | Status | Notes |
|---|---|---|
| algorythmos-handbook | **merged** (#9) | catalog `planned` ×9, D-029, D-030; follow-up PR marks five repos `active` |
| quantdesk-core | **merged** (merge commit), tag **v0.1.0** = `bf506f0` | 414 tests; adversarial review + independent re-review, every item closed |
| quantdesk-infra | **merged** | 25 proxy cases, 34 units render, stack brought up end to end with placeholder secrets |
| quantdesk-market-data | **merged** | 232 tests |
| quantdesk-api | **merged** | 160 tests |
| quantdesk-research | **merged** | 102 tests; QD-DEC-0001 registers 11 execution + 17 decision differences |
| quantdesk-execution | PR #1 open, CI green | `6f20c22`; 201 tests; 146/146 guards red→green; review + re-review, all items closed; `mutation` green |
| quantdesk-gap-hunter | PR #1 open | adapting to the final engine contract |
| quantdesk-options-clone | PR #1 open | adapting to the final engine contract |
| quantdesk-console | PR #1 open, CI green | 51 unit + 92 Playwright |

Repos are **temporarily public** (owner, 2026-11-29) for free Actions; the catalog records it. Back to private within days, before any key exists.
Every consumer pins core at `bf506f0` (= tag `v0.1.0`); contracts bundle digest `24e9e5c9…`.
Cross-repo contracts and every integration decision: `WAVE2.md`. Reviews: `reviews/` (core, execution, re-reviews, drift audit, stack run). Blueprint: `quantdesk-infra/docs/architecture.md`.

## Owner actions, in order

1. Merge the last four PRs when I say they are ready (execution → gap-hunter, options-clone → console), squash is fine for these.
2. Merge handbook follow-up PR (five repos `active`); a second follow-up marks the other four after their merges.
3. Rulesets on all nine repos (owner only): require CI on `integration` and `main`; two reviews on core and execution; no force-push; `main` takes only release PRs from `integration`.
4. Confirm the GHCR packages created by the `integration` pushes are **private** (my token lacks `read:packages`).
5. In 2–3 days: flip all nine repos back to private; then set the repo secret `QD_CORE_READ_TOKEN` (read-only PAT on quantdesk-core) on the consumers, or CI will fail at the core checkout.
6. Owner decisions still open: the radar `report_url` pattern naming an AI-tool host in the copied ingest schema; step-up only on arm (kill/disarm are one call); a second trusted contact with Alpaca-app access.
7. **P1 host** — `quantdesk-infra/docs/runbooks/owner-p1-checklist.md`: new GCP project, VM, Secret Manager (names in `docs/secrets.md`), Cloudflare tunnel + Access, R2 buckets, healthchecks project, GHCR pull token, `/data/policy/accounts.json`, `/data/config/{api.json,scopes.json,jwks}`, the TOTP seed, the one-time journal `init` per app, the Gap Hunter owner files (`shares_outstanding.json`, catalyst phrases, `overlay.yaml`), the cloud routines' second send target, a read-only R2 token on production backups.
8. **Alpaca support questions** (before P5): Australian eligibility and options Level 2; the "US residents" heading in the Terms; AUD funding costs; whether DNE works through the API on live and its cut-off; the real per-account rate limit; OTO leg behaviour after a partial fill then cancel; whether an OTO parent may be a stop-limit; `statuses`/`lulds` stream channels on Algo Trader Plus; option tick sizes per contract; the activity date basis for exercise/assignment. Plus Australian tax and legal advice.
9. **Paper-lab experiments** (plan §10) in trading-lab-research, each with its own record.

## Known gaps that remain in code (named, not hidden)

- Option stop prices use the $0.05/$0.10 grid; no per-contract tick from the chain.
- A short delivery from an assigned put is paged, never closed automatically; a long delivery is closed only on the owner's `close_delivery` control.
- A deposit made after arming masks the day latch until the end-of-day cash-flow read.
- Gap Hunter needs the owner's two files before any pool exists; its reversal-rule loop is not ported; the clone's heartbeat starts at arm (09:25).
- Console: `kill_clear` UI not built; the Access JWT is verified at the edge and by the api, only presence-checked in the console.
- Nothing has run against a real host or Alpaca; golden replays against production journals (P3) have not been run.
- Live-account facts the owner must confirm before arming are listed in `reviews/execution-review.md` (12 items).
