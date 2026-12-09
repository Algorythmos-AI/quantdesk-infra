# Service-level objectives

Four objectives, each with an owner (the app that measures it), a measurement, and a page. They are about the
desk behaving correctly, not about uptime for its own sake. A breach is an incident ([../docs/runbooks/incident.md](../docs/runbooks/incident.md)).

| SLO | Objective | Measured by | How | Page | And |
|---|---|---|---|---|---|
| Decision to order | p99 < 1 s | execution, from its journal | for each order: `order_sent_at` (execution's journal line for the request) minus the intent's `decided_at` (set by the engine, carried in the intent). Both UTC from the host's chrony-synced clock. p99 over each session and over a rolling 30 minutes, in the api read model | rolling p99 ≥ 1 s for 30 min, or the session's p99 ≥ 1 s | shown on the console's execution-quality page |
| Data freshness | < 2 s | market-data | age of the newest quote/trade per subscribed stream at the moment it is served (event time vs. receive time vs. now), sampled every second in session; the engines' blocking quote-age checks (stocks ≤ 2 s, options ≤ 5 s) are a separate, per-decision gate | any stream over 2 s for 10 s in session | stale data stops entries by itself (core's quote checks); `qd-market-data-alive` stops being pinged |
| Reconcile mismatches | 0 | execution (end-of-day job) | journal vs. Alpaca's account activities and fills, per order and per fill, after the close | any mismatch | the next arming is blocked until the owner records the cause (incident.md) |
| Journal write failures | 0 | execution and each engine | a counter of failed or un-fsynced journal appends, published with the heartbeat | any failure | entries stop at once (H4); exits keep being managed |

Host-side objectives that support them (paged by the units in `systemd/`):
- clock offset < 100 ms (`qd-clock-check`; execution disarms at 2 s);
- the journals anchored every 15 minutes in session (`qd-anchor`);
- nightly backup and the Saturday restore test (`qd-backup`, `qd-restore-test`);
- at least 15 GiB free on the data disk (`QD_DISK_MIN_GB`, in GiB), read every 15 minutes (`qd-disk-check`).

**Where the numbers live.** Apps publish their measurements to the api (contracts in `quantdesk-core/contracts`);
the api keeps them in the read model and pages through Telegram (execution and market-data may also page directly;
the engines page through the api's `/internal/alerts` relay). This
repository fixes the objectives and the paging path; the measuring code lives in the apps.
