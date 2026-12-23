# D-034: repairs on the host: the owner does each one himself, and nothing new is built for it now

- **Date:** none yet. **Decided by:** nobody yet: this is the owner's to accept, change or refuse. One point is decided:
  on 23 December 2026 (Sydney) the owner chose that **he approves every repair**, each one.
- **Status:** proposed. Nothing of it is built, and nothing may be built before the owner's written yes.

## Context

With the host report on ([host-report.md](../runbooks/host-report.md)) an agent can see the host and repair nothing. The
owner asked for a way to approve a small, safe repair from his phone. The first draft of this record proposed one: an
agent asks through a bucket, a second bot shows the request, and the owner answers with a code from an authenticator.

An independent review on 24 December 2026 found that draft to be a worse risk than the fault it mends:

- **It teaches the owner to type six digits into a chat.** One tired evening he types the code that arms the desk. An
  agent that can read the chat then holds it.
- **It opens the first way in.** Today nothing an agent does can make the host act.
- **Its gain is small.** Of its three repairs, two happen by themselves (the report comes every 10 minutes, the sign-in
  file is renewed every hour). The third, a console restart, would be refused while armed and on weekdays from 03:45 to
  20:00 New York.

## Decision (proposed)

1. **An agent may suggest a repair, never run or trigger one.** It names the runbook and the section, says why, and says
   what the owner should see afterwards.
2. **The owner runs it himself**, with the command that is already written down. Doing it is his approval: there is no
   code, no button and no second channel. To restart the console: [reboot.md](../runbooks/reboot.md), section 5.
3. **The next host report shows the result**, so nothing is pasted back.
4. **The owner counts.** Each suggestion he followed is one line in the weekly review, for four weeks from the day the
   report is on.
5. **Two or more** of them on evenings or weekends, with the desk disarmed, for the same repair: a new record may propose
   that one repair, under the rules below. Fewer: the door stays closed.

**Never suggested as a repair:** arming or disarming, a kill or its clearing, an order, a limit, an owner file, deleting
data, a restart of execution, of market-data or of the clone's session. For those the runbooks speak, not an agent.

## If one is ever built: the least it must do

Kept here so that a later draft does not start from nothing. Each line answers an attack that was tried on the first one.

| Rule | The attack it answers |
|---|---|
| One repair, one name, no argument and no free text | an agent asks for something else in the same words |
| The approval never goes through a chat, and never looks like the arming code | the arming code typed in the wrong place |
| The approval cannot be made on a machine where an agent works, nor with the owner's GitHub login | an agent approves itself |
| Only the owner's own account, answering that one request, counts; an old or repeated answer does not | a forged or replayed answer |
| Refused while the armed marker is there (execution keeps it while a trade is open, also after a disarm), in the deploy window, during a deploy, with a kill set, with an unsynchronised clock; read again under the deploy lock just before it runs | a repair in the middle of a trade |
| It holds the deploy lock for at most 4 minutes | the owner's own rollback is refused because of it |
| Written to disk before the request is shown and again before it runs; after a restart an unfinished one is "not known" and never resumed | one request run twice |
| Any change to what it runs is shown whole at the install, and the install stops for the owner's yes. `qd-install-units` does not do this today | the name stays, and what it does changes |
| Its secrets exist, with their rights, before the manifest that names them reaches the host. A missing right refuses every secret ([secrets.md](../secrets.md)), and the marker for "no value" never counts as a key | the new thing, switched off, stops the desk |
| "Done" is read from the thing itself, not from a unit that started | a false "done" |

## What can still go wrong

- **The owner is asleep or away.** Then nobody repairs. That is so today, and it is the price of his choice. What trades
  does not depend on the console: stops stand at the broker, and `qd-kill` on the host works without it.
- **An agent suggests the wrong thing.** The runbook's own checks and the owner stand in between.

## The other draft

D-033 (pull request #176) would have let an agent do some repairs alone. It was closed on 23 December 2026 on the owner's
word. Its other subjects, who may merge and how agents review each other, are not decided here.

## Supersedes

Nothing. D-030 stands unchanged: agents never restart a unit, reach the host, arm, or place an order.

## Consequences

None in code. If accepted: one sentence in `host-report.md`, one line in the weekly review, and this status line.
