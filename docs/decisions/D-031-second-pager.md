# D-031: Pushover joins Telegram for URGENT and ALERT pages

- **Date:** 2026-12-18
- **Decided by:** the owner
- **Status:** decided. The code does not follow it yet: until the pull requests below are released, every page still
  goes to Telegram only, as [../runbooks/telegram-paging.md](../runbooks/telegram-paging.md) describes.
- **Supersedes:** the owner's decision of 2026-12-05, "Telegram replaces ntfy, no fallback" (recorded in
  `telegram-paging.md`, with no decision id).

## Context

- One channel carries every page. Since 2026-12-05 every QuantDesk page, URGENT included, goes to one Telegram chat.
  If Telegram's API, the bot or the chat fails, nothing reaches the owner.
- Telegram cannot break through iPhone silent mode or the Sleep focus. An URGENT page at night is heard only if
  Telegram is allowed in every Focus mode, and even then not with the ringer off.
- The first open decision of [../runbooks/alert-tiers.md](../runbooks/alert-tiers.md) asked whether URGENT should get
  a channel that passes Do Not Disturb. This record answers it.

## Decision

1. **Pushover is added beside Telegram.** Telegram stays for every page.
2. **Routing by priority** (one table, in core's pager and in the host's `qd_page`):

   | Priority | Word | Telegram | Pushover |
   |---|---|---|---|
   | 5 | URGENT | yes | emergency priority (2), `retry` 60 s, `expire` 3000 s (50 repeats, Pushover's cap) |
   | 4 | ALERT | yes | high priority (1) |
   | 3 and below | NOTICE, INFO | yes | no |

3. **Delivery.** A priority-5 page is delivered if either channel accepted it. Each channel has its own spool and its
   own dedupe, so a retry never pages twice on the channel that already took a page, and a failed channel keeps
   retrying while the other one has delivered.
4. **A failed channel is named.** When one channel fails and the other works, a page goes on the working channel that
   names the failed one ("Pushover did not accept a page" or "Telegram did not accept a page"), at most once a New
   York day per failed channel.
5. **The morning pager check.** Monday to Friday at 09:05 New York, a job sends one quiet test per channel (Telegram
   silent; Pushover's validate call and a priority -1 message). Arming refuses with `PAGER_UNVERIFIED` unless **both**
   channels accepted that morning's test. A pager problem is a no-arm day.
6. **What the test proves.** The morning test proves that each provider accepted a request from the desk, not that the
   phone rang. The owner's monthly live drill (an emergency page sent on purpose and heard), and a drill after any
   phone or iOS change, proves that.
7. **Pushover's secrets are optional.** When one is missing, the host writes a fixed "absent" marker in its place, so
   a missing Pushover secret can never stop a container from starting. The apps read the marker as "Pushover not
   configured": Telegram carries every page, and arming refuses (`PAGER_UNVERIFIED`). Telegram's secrets stay
   required, as today.
8. **Host maintenance.** A deploy or `qd-install-units` stops the URGENT dead-man pings for a while, which would ring
   the emergency channel. Every deploy runbook gains a step: pause the URGENT checks in healthchecks.io before, resume
   them after, only while disarmed and flat. No code pauses them.
9. **Rejected.** ntfy stays rejected: it cannot break through silent mode on iPhone. A phone call service costs more
   and needs a number and new egress for no gain over Pushover's emergency priority. Pushover from the host only would
   not carry the apps' own URGENT pages. A daily emergency-priority test would ring every night.

## Consequences

- **Egress.** `api.pushover.net`, and no other Pushover host, joins the paging destinations of the sources that page
  today (api, execution, market-data and their jobs). The engines still have no egress and page through the api.
- **Secrets.** Two new Pushover secrets (an application token and a user key), created by the owner in Secret Manager
  before the secrets pull request is deployed. Names only in this repository, as for every secret.
- **Quota.** Pushover's free quota is 10,000 messages a month. The quiet tests use about 22 a month, plus pages.
- **Cost of the arming rule.** No arming on a morning when either provider's API is down. That is a no-trade day, not
  a loss.
- **Pull requests, in order** (each can be released alone, except the pager check and its job entry, released
  together):
  1. this record (infra);
  2. core: a Pushover channel beside Telegram, with per-channel spool and dedupe (two reviews);
  3. infra egress: `api.pushover.net` on the proxy allowlist for the paging sources, with `make proxy-test` extended
     (two reviews);
  4. infra secrets: the Pushover pair in the manifest, the compose mounts and the host's paging file, with the absent
     marker (two reviews);
  5. api: the new core; the relay pages both channels and says which took a page;
  6. market-data: the new core and the Pushover secrets;
  7. execution: the new core, the 09:05 pager check and the `PAGER_UNVERIFIED` arming refusal, released with infra's
     job entry for the check;
  8. infra docs: the paging and alert-tier runbooks rewritten for two channels, once the code is in.
