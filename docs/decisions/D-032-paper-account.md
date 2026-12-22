# D-032: QuantDesk trades the owner's own paper account before the live key

- **Date:** 2026-12-19
- **Decided by:** the owner (accepted in the lead's session, about 01:10 UTC, with every recommended answer of the
  design's open questions)
- **Amended:** 22 Dec 2026 New York, by the owner (the section at the end: an armed Wed 23 Dec behind gates, an
  existing account as `paper-main`, no balance reset).
- **Status:** decided. The code does not follow it yet: until the pull requests in
  [../design/paper-account.md](../design/paper-account.md) section 12 are released and deployed, QuantDesk knows only
  the live environment and cannot reach a paper account.
- **Supersedes:** nothing. **Amends:** D-030 (as D-029 amends D-026), and the "paper profile" wording of rule 1 in every
  `quantdesk-*` repository's `AGENTS.md`. Filed in the organisation's log as the D-032 row of
  `algorythmos-handbook` `docs/decisions.md`.

## Context

- D-030 built QuantDesk for the owner's one live Alpaca account. The live account will not trade for some weeks.
- The owner wants the deployed desk run end to end now, armed, on an account he treats as live money: the same
  engines, gateway, limits, protective stops, kills, pages and console, with its results compared with the lab's.
- The lab (`trading-lab-research`) stays the lab: its accounts, code and rules are not used. Every QuantDesk repository
  banned a "paper profile" (rule 1), and core held only live hosts, so a decision was needed before any code changed.

## Decision

1. **Account.** QuantDesk may trade one Alpaca paper account that the owner opened for it under his login. It is not a
   lab account and not the account behind market-data's data key.
2. **One account at a time.** The owner's account policy file names `env` (`live` or `paper`), exactly one
   `account_ref` and its number, and a non-empty deny list. Under `paper` the number must carry the broker's paper
   prefix (`ACCOUNT_NOT_PAPER` otherwise); under `live` it must not (`ACCOUNT_IS_PAPER`, unchanged). The execution
   container may hold one usable key pair, never two. The api's config lists exactly one `account_ref`.
3. **What `env` may change, and nothing else.** Core derives from `env` the two trading hosts, the key-pair file names
   and the prefix direction. Arming carries `env`; it must equal the policy's, the api's own config and the owner's
   dialog (`ENV_MISMATCH`). The snapshot carries `env` (`quantdesk/snapshot@2`, required). No code in the order path
   branches on `env` (the page prefix, the api's `ENV_MISMATCH` check and the console's label may); a test in each
   service proves it.
4. **No flag, no mode switch, no simulator, no shadow mode.** No environment variable, option, image setting or default
   selects `env`; it lives only in owner-written files. Orders go to the broker; nothing is simulated or held back.
5. **Shown everywhere.** The console shows `PAPER` or `LIVE` with an icon and a word on every page and in the arm
   dialog, from the snapshot; when it cannot know, it says "Environment unknown" and never shows live. Pages carry the
   word `PAPER` while the desk is on paper (never an account number or a symbol).
6. **Verified before anything is sent.** The broker adapter refuses every send (orders, cancels and do-not-exercise
   instructions, from the server or any job) until that process has checked the broker's account against the policy.
   A proven mismatch refuses to start; an account it cannot read yet holds **every** send, exits included, until a
   read passes. The account-facts check requires the options level to **equal** the planned level (2), not at least it. A `QD-` record in quantdesk-research is written and accepted before that change is built.
7. **The lab stays apart.** Nothing is imported from the lab; anything copied follows each repo's port rule at
   `trading-lab-research@96b66c09`. The lab's paper accounts stay on the deny list. Deny-list numbers live only in the
   owner's private config on the host, never in a repository.
8. **Refs.** The paper account is `paper-main`; the live account is `live-main` again at the swap, so no paper row is
   ever filed under the live ref.
9. **Owner-only, as D-030.** The owner opens and funds both accounts, holds and enters both key pairs, sets every
   dollar figure (on paper at the figures he would use live, and the paper balance at the planned live funding), sets
   the paper account's whole configuration equal to the live account's (options level, shorting, margin multiplier,
   PDT and day-trade buying-power checks), arms each session, and performs the swap to
   live by the written procedure (design section 13). Agents never see a key, reach the host, arm, or place an order.
10. **Evidence.** Paper sessions are rehearsal evidence. They do **not** count toward P5's clean sessions or any `QD-`
    evidence gate. Armed paper sessions start on **Wed 23 Dec 2026** (New York), after a pre-registered record
    (`QD-EXP-0004`) is accepted; Monday 21 stays a disarmed rehearsal.
11. **Proxy.** During the paper period the egress proxy allows `paper-api.alpaca.markets` for execution only, beside
    the live trading host, which stays allowed. At the swap to live the paper host is removed again (to be confirmed
    by the owner; design sections 7.1 and 13).

## Consequences

- Core v0.4.0: `Environment.PAPER`, paper trading hosts, `read_broker_keys`, the stricter policy file, the control
  `env` enum, snapshot `@2`. Readers (api, console, research) re-vendor before execution sends `@2`; the api accepts
  snapshot `@1` and `@2` for one release, so the deploy window shows "Environment unknown" only until execution
  restarts. A rollback restores the old policy and `api.json` with the old images (design section 12a).
- New secret names `qd-execution-alpaca-paper-key-id` / `-secret-key`; both broker pairs become `absent-ok`, so
  disabling one in Secret Manager removes it from the container.
- Rule 1 of every `quantdesk-*` AGENTS.md drops "paper profile" and gains one fixed sentence; console rule 4 allows
  the environment label; core and execution READMEs, `docs/architecture.md`, `docs/secrets.md` and the handbook's
  `docs/trading-platforms.md` are reworded (design section 17).
- Costs: one more owner-written value to keep right (mitigated by three-way agreement and refusals); a new gate in
  front of exits while the account is unverified; paper does not prove fills, stop behaviour, DNE, or the broker's own
  rules on the live account (design section 14).
- Not changed: every trading rule. In particular QuantDesk has no trailing stop (design section 18); adding one is a
  trading-rule change that needs its own `QD-` record and is outside this decision.

## Amendment, 22 Dec 2026 New York (23 Dec Sydney): the owner's decisions

Decided by the owner. The text above is left as it was written on 19 Dec; where it differs from the three points
below, these stand. The runbook that follows them is
[../handover/deploy-paper-2026-12-22.md](../handover/deploy-paper-2026-12-22.md).

1. **Wed 23 Dec 2026 (New York) is armed on the paper account if every gate of that runbook passes** ("Arming on
   Wed 23 Dec: the gates"). If any gate is not met, that session runs disarmed and the first armed session is
   Mon 28 Dec. This keeps item 10's date and replaces the interim plan of 22 Dec, under which Wednesday was to be a
   disarmed first day.
2. **`paper-main` is an existing paper account, not a new one** (amends items 1 and 7): the account ending JU0,
   formerly the Trading Lab's stock bot account. No account is opened. That bot is paused, only QuantDesk may trade
   in the account, and the owner regenerates its key pair so that no other tool holds it. In the policy file it is
   the one allowed account and is therefore not on the deny list; every other lab account, the live account and
   the account behind market-data's data key stay denied. Nothing of the lab's code or rules is used, as before.
3. **Its balance is not reset to the planned live funding** (amends item 9). The owner's arming figures limit the
   risk instead. The rest of item 9 stands: the owner sets every dollar figure and the account's configuration,
   holds and enters the keys, and arms each session.

Not changed: every other item, and every trading rule. No account number, balance or dollar figure is written in
this repository.
