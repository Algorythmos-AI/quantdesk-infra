# D-034: a short list of repairs an agent may ask for, each approved on the owner's phone

- **Date:** none yet. **Decided by:** nobody yet: this is the owner's to accept, change or refuse.
- **Status:** proposed. Nothing of it is built, and nothing may be built before the owner's written yes.

## Context

With the host report on ([host-report.md](../runbooks/host-report.md)) an agent can see the host and repair nothing. The
owner asked for a way to approve a small, safe repair from his phone, with no login on the host for the agent.

**It meets another draft.** D-033 (pull request #176, not merged) lets an agent do some repairs on its own, after a stage
in which it only suggests. This record is that stage, designed: the owner approves every repair. Where the two differ,
this one is the stricter, and the owner has to choose:

| | D-033 (draft) | This record |
|---|---|---|
| Who approves a repair | nobody, for the actions on its list | the owner, each one, on his phone |
| Stop new entries (kill state 1) | an agent may set it | not on the list |
| Console restart while armed | allowed | refused |
| Merge into `integration` | an agent may, on green checks and its reviews | not covered here |

## Decision (proposed)

An agent may **ask** for one repair of a fixed list. The host shows the owner what was asked, in the host's own words.
The owner approves that one request on his phone. The host runs it itself.

### The list

| Name | What the host runs | Why it is safe |
|---|---|---|
| `report-now` | `systemctl start qd-report.service` | reads only; it runs every 10 minutes anyway |
| `restart-console` | a restart of the console's container, with the release it already has | the console holds no position, no order and no timer. The host's own `qd-kill` does not need it |
| `rerun-jwks-refresh` | `systemctl start qd-api-jwks-refresh.service`, only when its last run failed | it renews a cached sign-in file, and keeps the last good one when it fails |

The list is code, in this repository. A request carries a name and nothing else: no argument, no command, no free text.
A new name is a pull request with two independent reviews and the owner's merge.

**Never on the list:** execution, market-data, the clone's session or any engine; a deploy or rollback; a secret; a
limit; an owner file; a kill or its clearing; arming or disarming; an order; deleting data; any job that trades or
writes a record (`eod-reconcile`, `expiry-sweep`, `audit-anchor`, `tape-archive`, `tape-prune`, `qd-backup`,
`qd-anchor`, the clone's jobs); `pager-check` and `arm-window-check`, which are arming gates.

### How one request goes

1. **Ask.** The agent adds one small file to a second private bucket, with an account that can only create files there.
2. **Fetch.** The host reads that bucket once a minute. It takes the oldest valid request and drops the rest, logged. It
   never lists what an agent wrote to the owner: an unknown name is dropped and shown as "an unknown repair".
3. **Refuse early.** While the desk is armed, inside the deploy window (Mon-Fri 04:00-20:00 New York, and the 15 minutes
   before it), while a deploy runs, when one of these cannot be read, or after three requests in a New York day.
4. **Show.** The host sends one message from a **bot of its own**: the repair in the host's words, a number it made up
   for this request, and the time it ends.
5. **Approve.** The owner answers that message with the 6-digit code of an **authenticator on his phone**. The host
   checks the sender, the number, the code and the time. The code must be from after the message was shown. Every code the
   host reads is spent, also a wrong, late or unasked one. Three wrong answers end the request and the day.
6. **Check again and run.** The refusals of step 3 are read again under the deploy lock, just before the repair.
7. **Say what happened.** Done, failed or refused goes to the owner, to the host's log of repairs, and into the next
   report. A repair is never tried a second time by itself.

A request ends 15 minutes after the host first saw it, works once, and there is never more than one open. A restart of
the host ends it.

### Why the approval is not GitHub, the console or a button

| Way | Why not |
|---|---|
| A comment or a merge on GitHub | an agent works under the owner's own GitHub login: it could approve itself |
| A button in Telegram or in the console | both can be open on the Mac where the agent runs |
| The code that arms the desk | one code must never do two things, and a code typed for a repair would then be worth an arming |
| **A code from an authenticator on the phone alone** | the agent has no way to make one: **this one** |

It holds only while the authenticator is on the phone **alone**: not synchronised to a password manager or a passwords
app on the Mac, and with no iPhone mirroring there. Its secret is new, used for nothing else, typed by the owner into
Secret Manager, and rendered for the host alone.

### The switch

Off by default. It runs only while `/etc/quantdesk/repairs-on` exists. `sudo rm` of that file stops it at once, an open
request included. No agent can create the file.

## What can still go wrong

- **An agent reads the owner's Telegram on the Mac.** It can see a code after the owner sent it. The host has only one
  open request, chosen before the code was typed, so the code can approve that request and no other.
- **An agent asks again and again** until the owner approves out of habit. Three requests a day, then silence.
- **The bot's token leaks.** Its holder can read or swallow an answer, so a repair does not run. Without the
  authenticator it cannot approve one.
- **The host is taken over.** Then this list no longer matters: whoever holds root needs no approval.
- **The way in is new.** Today nothing outside can make the host do anything. This opens one narrow door. That is the
  real cost, and the reason to want a clear need first.

## Consequences

- A second bucket, two narrow rights in the cloud project, a second bot, a new secret, one timer and one script that
  runs as root. Two independent security reviews before the first merge. `AGENTS.md` gets a third exception.
- **What it does not give.** While the desk is armed, and on a weekday from 03:45 to 20:00 New York, every repair is
  refused. A console that hangs during a session still needs the owner: `qd-kill` on the host, or the Alpaca app.
- **What the list saves today is small.** The report comes every 10 minutes and the sign-in file is renewed every hour,
  both by themselves. `restart-console` is the one real gain, on evenings and weekends.

## Recommendation of the drafter

Accept the shape, and **do not build it yet**. Run the report and the daily check for four weeks and count how often the
owner had to type a command that this list would have covered. Twice or more: build `restart-console` alone, first.
Fewer: leave the door closed.

## Supersedes

Nothing. It narrows no rule of D-030: the owner alone arms, trades, sets limits and holds keys.
