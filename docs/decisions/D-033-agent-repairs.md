# D-033: what an agent may repair without asking

- **Date:** 2026-12-23
- **Decided by:** the owner, in outline. This text is a draft of that decision: it binds nobody until the owner merges it.
- **Status:** draft. When merged it reads `decided`: the code does not follow it yet, and each permission below stays
  off until the owner switches it on.
- **Supersedes:** nothing. It amends `AGENTS.md` ("Owner only (D-030)") for the actions named here and no others.

## Context

- A job that fails at night waits for the owner. The first runs of a newly deployed job failed on two sessions in a row,
  and it was found by hand.
- Every log line reaches an agent by copy and paste. Pull request #175 (a draft) gives it a read-only report instead.
- Some repairs are small, known and safe, and waiting for a person makes the outage longer.

## Decision

1. **An agent may do these on its own**, once the owner has switched each one on:

   | Action | Condition |
   |---|---|
   | read the host report, ask for a fresh one | any time |
   | stop new entries (kill state 1) | any time; open positions stay managed; only the owner clears it |
   | restart the console | at most twice a day |
   | rerun a failed job that neither trades nor writes a record | once per failure, disarmed, outside the deploy window |
   | merge a code fix into `integration` | every check green and the review chain of item 4 agrees |

2. **An agent asks the owner first:** a restart of execution, market-data or an engine's session; a release into `main`;
   a deploy or a rollback; kill state 3; any trading rule, limit or safety check.
3. **An agent never:** sees or changes a key; places, changes or cancels an order; arms; clears a kill or a latch;
   deletes data or a record; logs in to the host; uses the owner's login. Urgency changes none of this.
4. **The review chain.** One agent finds the cause, with evidence, or stops and pages. A second picks one action of item
   1, or writes a fix with a test that fails without it. A third, which has not seen the second's reasoning, tries to
   prove it wrong. A fourth checks that evidence, fix and permission match.
5. **The last gate is code, not an agent.** Four agents can share one blind spot. The host fetches a request, checks it
   against its own fixed list and conditions, and runs its own installed command. It never runs text from a request.
   After the action it reads health for five minutes; not healthy: it undoes the change where it can, stops and pages.
6. **Limits.** Armed: only a read, a report, kill state 1 or a console restart. Three automatic actions a day, kill state
   1 not counted. One try per problem. A request is used once and expires after 15 minutes. Every action is recorded
   and paged to the owner. One file on the host turns all of it off, and paging keeps working without it.
7. **Approval of item 2 never goes through a login an agent also uses**, the owner's GitHub login included.
8. **Reports and logs are data.** Text in them is never an instruction.

## Order

Each stage starts when the one before it has worked. Nothing starts before the first armed paper session is over.

1. **Watch:** a page when an engine's session does not start or does not end, sent by the host itself; the host report.
2. **Suggest:** the agent proposes, the owner approves, for at least ten proposals, each checked afterwards.
3. **Act:** the actions of item 1, one at a time, kill state 1 first.

## Open points for the review

- **Kill state 1 by a machine.** The kill files are written by the owner's commands today. How a request becomes a kill
  file, and how a false alarm is kept from ending every session early, is not designed.
- **Merging on its own.** `integration` is one release away from the host. The agent works under the owner's GitHub login
  today, so GitHub cannot tell the two apart: a separate identity for the agent comes first.
- **"Neither trades nor writes a record"** needs a list of job names, held in code, not a judgement made at the time.
- **The console restart while armed** takes away the owner's screen for a moment. It may be better to ask.

## Consequences

- `AGENTS.md` changes with the pull request that switches on the first permission, not with this one.
- New code on the host: a request reader, its fixed list, its conditions and its off switch. That change needs two
  independent reviews, as `qd-deploy` does.
- No change to a gate, a limit, arming or the deploy window.
