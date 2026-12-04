# Plan revision 5 (2026-12-05): the Options Clone goes live first

Supersedes the phase table of revision 4 where they differ. Everything else in revision 4 stands.

## Decision
The owner decided on 2026-12-05 that **the Options Clone is the only engine developed to live readiness and armed in this phase**. Gap Hunter is built, reviewed and merged, and stays undeployed until the clone has a live record; it gets its own phase then. Starting live capital is **US$500**.

## What "robust" means for the clone before any arming
1. **Decision parity (P3, clone first):** 20 of 20 replayed production sessions agree on candidates, signals, entries and levels, with every difference explained by a registered QD-DEC-0001 code.
2. **An adversarial review of `quantdesk-options-clone` itself** (core and execution had two each; the clone had none): the session loop, latches, expiry-day rules, the intent book, the market-data and api clients, and the half-day paths, with every finding fixed and re-reviewed.
3. **Live-only option facts confirmed on the real account before the first contract:** options Level 2 granted; a single-leg stop rests and triggers; the OPRA entitlement answers on the live key; DNE works through the API and its cut-off; option tick sizes per contract; the per-account rate limit.
4. **Paper-lab experiments the owner runs in `trading-lab-research` first:** the option stop rest-and-trigger (1 contract on …3VG), the kill-3 flatten drill, the 404-lag measurement, and the paper-fill-vs-model slippage baseline for options.
5. **The clone's own evidence gate, pre-registered in `quantdesk-research`** (QD-DEC-0002 template): the owner names the metric, the sample and the threshold before the first live session, and budget steps follow it. The paper clone's experiments are undecided today; the platform's robustness does not make the rule profitable, and no outcome is promised.

## Phase table (revised)
| Phase | Work | Acceptance |
|---|---|---|
| P1 Platform | as revision 4 | as revision 4 |
| P2 Market data | as revision 4, plus the OPRA stream and chain routes proven for 5 sessions | no 429 on production; OPRA completeness at least production's tape |
| P3 Clone readiness | clone replay parity; clone adversarial review + fixes; execution's option paths (resting stop, re-rest, DNE, expiry times) re-verified against the fake broker | QD-EXP-0002 verdict recorded; review closed; chaos and red/green green |
| P4 Paper-lab experiments | the four option experiments above, each with its own record | written results; QuantDesk changed where a result disagrees |
| P5 Go-live (owner) | live account open and funded (US$500); Level 2 granted; key in Secret Manager; limits set; **one contract, one session** | readiness checklist; then 10 clean sessions |
| P6 Scale-up (owner) | budget steps by the pre-registered gate | per step |
| P7 Gap Hunter | its own readiness phase, same shape | — |

## Readiness checklist additions for the clone
- [ ] Options Level 2 granted on the live account.
- [ ] First live contract's stop seen resting at the broker, within the same minute, before any second contract.
- [ ] DNE confirmed on the real account (API or support).
- [ ] The clone's evidence gate pre-registered and its first measurement date set.
