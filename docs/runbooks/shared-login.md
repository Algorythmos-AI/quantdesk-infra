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
