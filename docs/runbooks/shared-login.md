# The shared Alpaca login

QuantDesk and the paper production (`trading-lab-research`) use **the same Alpaca login**. Some limits belong to
the login, not to a key or an account, so the two systems share them. Read this before touching any key, stream
or request rate.

## What is shared, and what QuantDesk takes

| Limit (per login) | Production | QuantDesk |
|---|---|---|
| **One stream connection per endpoint per user**: one SIP stream, one OPRA stream | uses **no** streams (REST only) | takes **the one SIP and the one OPRA stream** (market-data only) |
| Market-data REST: 10,000 calls a minute (Algo Trader Plus) | its real rate, measured read-only before go-live | a token bucket that starts at **1,000 a minute** (10%), raised only in steps |
| Trading API: 200 calls a minute **per account** | its paper accounts | the live account only (its own budget) |

**If production ever opens a stream, the two collide**: the second connection to the same endpoint is refused or
drops the first. Any change in `trading-lab-research` that adds a stream must be checked against this page first,
and the owner decides which system keeps it.

## The data-only key pair (the …Y7I pair)

- QuantDesk's market-data uses a **copy** of the paper production's …Y7I key pair, for **market data only** (data
  entitlements are per login, so a paper key reads the same SIP and OPRA data).
- It is held only by market-data (`qd-market-data-alpaca-*`; [../secrets.md](../secrets.md)). Market-data's egress
  is limited by the proxy to the data hosts; `make proxy-test` and, on the host, `sudo qd-proxy-check` prove it
  cannot reach the trading host.
- **Never regenerate that pair while it is lent.** Regenerating it in the Alpaca dashboard revokes the old secret,
  and the paper production (which trades with it) stops at once. A new pair is copied to QuantDesk only when the
  owner rotates it for production's own reasons, and then both systems change together, outside both sessions.
- **Options trading level: 2 since 2026-12-22 about 20:21 UTC (it was 3), set by the owner's decision** in Alpaca's
  Configure page and read back after a reload; its key pair and other settings were not changed. It now matches the
  account ending JU0, so the repeat of the broker stop test (gate 1 of
  [../handover/deploy-paper-2026-12-22.md](../handover/deploy-paper-2026-12-22.md)) can run there from 09:45 New York
  on Wed 23 Dec. The test still reads the level itself: check that its line says level 2 before typing `yes`. The
  level limits option orders, not market data. Leave it at 2 until the owner says otherwise.
- QuantDesk never places an order on any paper account. The paper accounts' ids are on execution's denylist.

## 429s: production treats them as fatal

Production treats an HTTP 429 from Alpaca as a final refusal (a failed run), so **a 429 caused by QuantDesk can
break the paper production**. Therefore:

1. Before go-live, the owner measures production's real request rate, read-only (its logs).
2. QuantDesk's REST budget starts at 1,000 calls a minute and is raised in written steps, never past the login's
   limit minus production's measured peak and a margin.
3. **Any 429 halves QuantDesk's budget at once and pages.** A 429 seen in production's logs is a P2 acceptance
   failure ("no 429s in production's logs").
4. Production's logs are checked for 429s for 5 sessions after any budget change.
