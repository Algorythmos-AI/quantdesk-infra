# D-034: a short list of repairs an agent may ask for, each approved on the owner's phone

- **Date:** none yet. **Decided by:** nobody yet: this is the owner's to accept, change or refuse. One point is decided:
  on 23 December 2026 (Sydney) the owner chose that **he approves every repair**, each one.
- **Status:** proposed. Nothing of it is built, and nothing may be built before the owner's written yes.

## Context

With the host report on ([host-report.md](../runbooks/host-report.md)) an agent can see the host and repair nothing. The
owner asked for a way to approve a small, safe repair from his phone, with no login on the host for the agent.

**It meets another draft.** D-033 (pull request #176, not merged) lets an agent do some repairs on its own, after a
stage in which it only suggests. This record is that stage, designed: the owner approves every repair. Where the two differ,
this one is the stricter. On who approves a repair the owner chose this record; the other rows are still open:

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

| Name | What the host runs | Why it is safe | "Done" means |
|---|---|---|---|
| `restart-console` | a plain restart of the console's container as it is: no new release, no changed settings | it holds no position, order or timer. `qd-kill` on the host works without it | the console is healthy within 180 seconds |
| `rerun-jwks-refresh` | `qd-api-jwks-refresh.service` once more, only when its last run failed | it renews a cached sign-in file, and keeps the last good one when it fails | that run ended with success |
| `report-now` | `qd-report.service` | it changes nothing on the host | a report was sent, not only started |

Anything else is said as "failed" or "not known", never "done".

The list is code, in this repository. A request carries a name and nothing else: no argument, no command, no free text.
A new name needs a pull request with two independent reviews and the owner's merge. That alone is no wall, because an
agent works under the owner's GitHub login. The wall is the install: a new name works only after the owner's own
`sudo qd-install-units`, which prints the list and stops for his yes when it changed.

**Never on the list:** execution, market-data, the clone's session or any engine; a deploy or rollback; a secret; a
limit; an owner file; a kill or its clearing; arming or disarming; an order; deleting data; every other scheduled job
(for example `eod-reconcile`, `expiry-sweep`, `deliveries-read`, `audit-anchor`, `tape-prune`, `qd-backup`, the clone's
jobs), because it trades, writes a record, or feeds a check that arming rests on.

### How one request goes

1. **Ask.** The agent adds one small file to a second private bucket, with an account that can only create files there.
2. **Fetch.** The host looks once a minute. It takes the oldest valid request, and drops the rest, any it has seen, and
   any older than 5 minutes by the bucket's own time. What is dropped goes to the log, not to the phone.
3. **Refuse early**, when any of these is true or cannot be read:
   - the armed marker is there (execution keeps it while it still manages a trade, also after a disarm);
   - the deploy window: Mon-Fri 04:00-20:00 New York, and the 15 minutes before it;
   - a deploy or rollback runs; a kill file is set; the host's clock is not synchronised; the switch is off;
   - three requests were already shown in this New York day.
4. **Show.** The host sends one message from a **bot of its own**: the repair in the host's words, a number it made up,
   the time it ends, and "Do not approve while you are closing something by hand."
5. **Approve.** The owner **replies to that message** with a 6-digit code from the **authenticator on his phone**, from
   the entry **named after that repair**. The host listens without a pause while a request is open.
6. **Check again and run.** All of step 3 is read again under the deploy lock, just before the repair. `report-now` does
   not keep the lock while it runs, so it never blocks the owner's own rollback.
7. **Say what happened** to the owner, in the host's log of repairs, and in the next report. A repair is never tried a
   second time by itself.

There is never more than one open request. It ends after 15 minutes, works once, and ends when the host restarts.

### What makes a code good

- **One entry, with its own secret, for each repair.** A code for one repair cannot approve another, whatever a message
  on the screen says.
- Its 30 seconds began after the message was sent, are not in the future by the host's clock, and are at most 90 seconds
  old when the host reads it.
- Every code the host reads is spent. A late one is refused and may be tried again with a new code. Three wrong ones end
  the request and the day.
- **Kept on disk, and written before the repair starts:** the day's counts, the last code used, the requests seen, the
  last message read. When that cannot be read or written, there is no repair.

### Why the approval is not GitHub, the console or a button

| Way | Why not |
|---|---|
| A comment or a merge on GitHub | an agent works under the owner's own GitHub login: it could approve itself |
| A button in Telegram or in the console | both can be open on the Mac where the agent runs |
| The code that arms the desk | one code must never do two things, and a code typed for a repair would then be worth an arming |
| **A code from an authenticator on the phone alone** | the agent has no way to make one: **this one** |

It holds only while all of these are true. If one was ever untrue, a new secret is made:

- The secret is made and entered **on a device where no agent runs, never on the Mac**: no QR code, no Cloud Shell there.
- The authenticator is on the phone **alone**: no password manager or passwords app that the Mac shares, no iPhone
  mirroring.
- The owner's Google account is not signed in on the Mac, in `gcloud` or in a browser: it could read the secret.

### The switch

Off by default. It runs only while `/etc/quantdesk/repairs-on` exists. `sudo rm` of that file stops it, an open request
included; a repair that already started is finished. No agent can create the file.

## What can still go wrong

- **An agent on the Mac reads or steers the owner's Telegram**, and through it the bot. It can hide, forge or repeat a
  message, and see a code. At most it gets the repair whose entry the owner used, once, while that one is open.
- **An agent asks again and again** until the owner approves out of habit. Three requests a day, then silence.
- **The console does not come back.** The owner then has no screen to disarm, to clear one engine's kill or to close
  delivered stock. The host cannot know of every open position, so the message warns and the owner judges.
- **The host is taken over.** Then this list no longer matters: whoever holds root needs no approval.
- **The way in is new.** Today no agent can make the host do anything. This opens one narrow door. That is the real cost,
  and the reason to want a clear need first.

## Consequences

- A second bucket, two narrow rights in the cloud project, a second bot, a secret for each repair, one service and one
  script that runs as root. Two independent security reviews before the first merge.
- `AGENTS.md` gets a third exception, and `host-report.md` no longer says that nothing comes back in.
- The new secrets are marked `absent-ok`: with a plain `required`, a missing one would stop every other secret from being
  written, with this switched off. The new unit's log stays out of the report.
- **What it does not give.** While the desk is armed, and on a weekday from 03:45 to 20:00 New York, every repair is
  refused. A console that hangs during a session still needs the owner: `qd-kill` on the host, or the Alpaca app.
- **What the list saves today is small.** The report comes every 10 minutes and the sign-in file is renewed every hour,
  both by themselves. `restart-console` is the one real gain, on evenings and weekends.

## Recommendation of the drafter

Accept the shape, and **do not build it yet**. Run the report and the daily check for four weeks and count how often the
owner had to type a command that this list would have covered. Twice or more: build `restart-console` alone, with one
authenticator entry. Fewer: leave the door closed.

## Supersedes

Nothing. If accepted it **amends** D-030's rule that agents never restart a unit, for the names on the list and only with
the owner's code. The owner alone still arms, trades, sets limits and holds keys.
