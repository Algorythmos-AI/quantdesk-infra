# Draft decision record: D-032, QuantDesk trades the owner's own paper account before the live key

- **Status of this file:** a draft for the owner, written from his decision of 2026-12-19. It is filed only by the
  owner: as a row in the handbook's `docs/decisions.md`, as `docs/decisions/D-032-paper-account.md` here, or both
  (design question Q12). The design is [paper-account.md](paper-account.md).
- **Id:** **D-032, provisional.** The handbook log (`algorythmos-handbook@cb7a361 docs/decisions.md`) ends at D-030;
  D-031 is taken by "Pushover joins Telegram" (infra `docs/decisions/D-031-second-pager.md`, 2026-12-18). If another
  record takes D-032 before this one is filed, renumber this one; nothing in code may name the id.
- Public: no account number, no figure of the owner's, no host address.

## 1. Handbook log row (`docs/decisions.md`, appended after D-030)

| ID | Date | Decision | By | Why | Consequences |
|---|---|---|---|---|---|
| D-032 | 2026-12-19 | **D-030 amended: QuantDesk may trade the owner's own Alpaca paper account** before the live key, as the same stack with the same rules. The owner's account policy names the environment (`live` or `paper`) and exactly one account; it alone selects the trading hosts, the key-pair file names and the direction of the account-prefix check, and nothing else in the order path reads it. No flag, no mode switch, no simulator, no shadow mode. The lab's paper accounts, and the account behind market-data's data key, stay denied. One account at a time. The swap to live is the owner's, by a written fail-closed procedure. D-030's owner-only list is unchanged. | Owner | The live account waits some weeks; the owner wants the whole desk run end to end, armed, on money he treats as live, and compared with the lab, without building anything that would not run live. | `quantdesk-core` v0.4.0 (`Environment.PAPER`, policy `env`, snapshot `@2`), then api, console, research, execution, options-clone and infra changes ([quantdesk-infra `docs/design/paper-account.md`](https://github.com/Algorythmos-AI/quantdesk-infra/blob/integration/docs/design/paper-account.md)). Rule 1 of every `quantdesk-*` AGENTS.md and `docs/trading-platforms.md` are reworded (below). Paper sessions are rehearsal evidence. |

## 2. Long form (infra `docs/decisions/D-032-paper-account.md`)

### D-032: QuantDesk trades the owner's own paper account before the live key

- **Date:** 2026-12-19
- **Decided by:** the owner
- **Status:** decided. The code does not follow it yet.
- **Supersedes:** nothing. **Amends:** D-030 (as D-029 amends D-026), and the "no paper profile" wording of each
  `quantdesk-*` repo's rule 1.

#### Context

- D-030 built QuantDesk for the owner's one live Alpaca account. The live account will not trade for some weeks.
- The owner wants the deployed desk exercised end to end now, armed, on an account he treats as live money, with the
  same engines, gateway, limits, kills, pages and console, and its results compared with the lab's.
- The lab (`trading-lab-research`) stays the lab: its accounts, code and rules are not used. Every QuantDesk repo bans
  a "paper profile" (rule 1), and core holds only live hosts, so a decision is needed before any code changes.

#### Decision

1. **Account.** QuantDesk may trade one Alpaca paper account that the owner opens for it under his login. It is not a
   lab account and not the account behind market-data's data key.
2. **One account at a time.** The owner's account policy file names `env` (`live` or `paper`), exactly one
   `account_ref` and its number, and a non-empty deny list. Under `paper` the number must carry the broker's paper
   prefix (`ACCOUNT_NOT_PAPER` otherwise); under `live` it must not (`ACCOUNT_IS_PAPER`, unchanged). The execution
   container may hold one usable key pair, never two.
3. **What `env` may change, and nothing else.** Core derives from `env`: the two trading hosts, the key-pair file
   names, and the prefix direction. Arming carries `env`; it must equal the policy's (`ENV_MISMATCH`), the api's
   own config and the owner's dialog. The snapshot carries `env` so every screen can show it. No other code in the
   order path reads `env`; a test in each service proves it.
4. **No flag, no mode switch, no simulator, no shadow mode.** No environment variable, option, image setting or default
   selects `env`; it lives only in owner-written files. Orders go to the broker; nothing is simulated or held back.
5. **Shown everywhere.** The console shows `PAPER` or `LIVE` with an icon and a word on every page and in the arm
   dialog, from the snapshot; when it cannot know, it says "Environment unknown" and never shows live.
6. **The lab stays apart.** Nothing is imported from the lab; anything copied follows each repo's port rule at
   `trading-lab-research@96b66c09`. The lab's paper accounts stay on the deny list.
7. **Owner-only, as D-030.** The owner opens and funds both accounts, holds and enters both key pairs, sets every
   dollar figure (on paper at the figures he would use live), arms each session, and performs the swap to live by
   the written procedure (design section 13). Agents never see a key, reach the host, arm, or place an order.
8. **Evidence.** Paper sessions are rehearsal evidence. They do not count toward P5's clean sessions or any `QD-`
   evidence gate unless the owner records otherwise.

#### Consequences

- Core v0.4.0: `Environment.PAPER`, paper trading hosts, `read_broker_keys`, the stricter policy file, control `env`
  enum, snapshot `quantdesk/snapshot@2` with required `env`. Readers (api, console, research) re-vendor before
  execution sends `@2`.
- New secret names `qd-execution-alpaca-paper-key-id` / `-secret-key`; both broker pairs become `absent-ok` so
  disabling one in Secret Manager removes it from the container.
- The egress proxy allows `paper-api.alpaca.markets` for execution only.
- A `QD-` record in quantdesk-research precedes the execution change (a start-up account check that can hold every
  send until the account is read).
- Costs: one more environment value to keep right (mitigated by three-way agreement and refusals); paper does not
  prove fills, stop behaviour, DNE, or sizing on a balance unlike the live one (design section 14).

## 3. Exact wording this record amends

Quoted at the commits named; the proposed text replaces the quoted lines. Each repo's change lands in that repo's
own PR (design section 12), after the owner files D-032.

### 3.1 Handbook (`algorythmos-handbook@cb7a361`)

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

### 3.2 Rule 1 in each repo's AGENTS.md (the "paper profile" ban)

The shared change: the words "paper profile" are replaced by a definition, so the ban stays and the owner's paper
account is not mistaken for one. **Every repo makes the same two edits, verbatim:** delete "paper profile, " (or
"paper profile,") from the rule-1 list, and append this sentence to rule 1 unchanged:

> "No setting, flag or default selects an environment. The owner's account policy may name `env: paper` for the one
> paper account he opened for QuantDesk (D-032); core derives from it only the trading hosts, the key-pair file names
> and the account-prefix direction, and no other code branches on it."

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
> names and the account-prefix direction, and no other code branches on it. Test doubles live only under `tests/`;
> `scripts/check_no_test_doubles.py` fails the build on any shipped file or folder named `*fake*`, `*stub*`,
> `*shadow*`, `*sim*` or `tests`."

### 3.3 Console rule 4 ("No paper wording")

- `quantdesk-console@c87f45a AGENTS.md:26-28`, last sentence now: "No \"paper\" wording and no production decision ids
  in code."
- Proposed: "No \"paper\" wording and no production decision ids in code, except the environment label (`PAPER`) that
  the console shows from the snapshot's `env` (D-032), in the banner and the arm dialog only."
- `AGENTS.md:3` ("This is the dashboard of a live-money trading platform.") stays.

### 3.4 Core and execution README lines and docstrings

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

### 3.5 Infra architecture and secrets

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

### 3.6 D-030's wording in each AGENTS.md "Owner-only" list

Each `quantdesk-*` AGENTS.md "Owner-only (D-030)" section stays as is, with its heading changed to "Owner-only
(D-030, D-032)" (infra: "Owner only (D-030, D-032)"). Headings at: core `:5`, execution `:5`, api `:5`, console `:5`,
gap-hunter `:5`, infra `:6`, market-data `:6`, research `:33`, options-clone `:37`. "Opens and funds the brokerage
account" covers both accounts.

### 3.7 Not in a repository

`~/Code/quantdesk/reviews/weekend-worker-rules.md` ("Never ... ship a ... paper profile") is the lead's private note;
the lead updates it with the same definition once D-032 is filed.

## 4. What the record must keep (checked against the draft)

- No flag or mode switch in shipped code: decision items 3 and 4; design sections 5.1, 6.5, 8.
- No simulator: decision item 4.
- The lab's accounts denied: decision items 1, 2 and 6; policy `deny` non-empty.
- One account at a time: decision item 2; `read_broker_keys` refuses two usable pairs; policy `allow` holds one entry.
