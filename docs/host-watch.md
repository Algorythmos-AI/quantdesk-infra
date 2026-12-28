# Host watch: how the server is watched, and who may do what

One page for the whole: what tells the owner that something is wrong, what lets an agent look, and what stays in the
owner's hands. The details are in the pages it links to.

**State on 24 December 2026.** The two alerts may go on the host today, before the first armed paper session, by the
owner's hand. The host report comes with them switched off, and nobody has scheduled the daily check: both wait until that
session is over. What is really there: `systemctl list-timers 'qd-*'` on the host shows `qd-clone-turnup.timer` or not.

```mermaid
flowchart LR
  subgraph host["The server"]
    turnup["Turn-up check<br/>is the bot there, did it finish?"]
    failure["Failure alert<br/>a job ended badly"]
    report["Host report<br/>every 10 minutes, read only"]
  end
  phone["The owner's phone"]
  hc["Dead-man check<br/>outside the server"]
  bucket[("Private bucket")]
  agent["Checking agent<br/>on the owner's Mac"]
  owner["The owner decides<br/>and runs it"]

  turnup -- "URGENT page" --> phone
  failure -- "URGENT page" --> phone
  turnup -- "well / not well" --> hc
  hc -- "red, or no word" --> phone
  report -- "one way, out" --> bucket
  bucket -- "read only" --> agent
  agent -- "what is wrong, in plain words" --> owner
  phone --> owner
  owner -- "runbook command" --> host
```

**No arrow goes from an agent to the server.** That is the design, not a gap.

## The parts

| Part | What it does | State | Details |
|---|---|---|---|
| Turn-up check | reads what the options bot itself wrote, at 09:30, 13:30 and 16:30 New York, and pages when it is absent, died, or ended with a trade open | on the host once `qd-install-units` has run | [alert-tiers.md](runbooks/alert-tiers.md) |
| Failure alert | a failed bot session pages URGENT, which rings through a silent phone | on the host once `qd-install-units` has run | [alert-tiers.md](runbooks/alert-tiers.md) |
| Host report | at 09:00, 11:30, 16:00 and 18:30 Sydney: the screen of `qd-status`, no log and no journal; checked line by line and searched for every key, then sent to a private bucket | off until the owner turns it on. The full report, with logs, stays off: its leaks are open | [host-report.md](runbooks/host-report.md) |
| Daily check | an agent reads the newest report before the open and in the evening, and says what is wrong | off: it needs the full report | [daily-check.md](runbooks/daily-check.md) |
| Repairs | an agent suggests one from a runbook; the owner runs it | proposed, record D-034; nothing is built | its own pull request |

**Pages are the safety net. The report and the daily check are not:** they save the owner copying log lines, and they
fail silently when the Mac sleeps.

## Who may do what

| | An agent | The owner |
|---|---|---|
| Read the report, find the cause, propose a fix by pull request | yes | |
| Merge into `integration` | only on the owner's yes, each time | yes |
| Merge into `main`, install, deploy | never | yes |
| Run a command on the server or in the cloud project | never | yes |
| Arm, disarm, kill, place or cancel an order, change a limit, delete data | never | yes |
| See or hold a key | never | yes |

What holds each "never":

- **The server: a wall.** The reading account can only read one bucket, and the host takes nothing from it.
- **`main`: a rule, not a wall.** GitHub asks for a pull request and green checks, but for no approval, and an agent works
  under the owner's login. What limits the harm: a merge installs nothing. The owner's install does.
- **The broker and the cloud: a wall only without connectors.** An agent whose app is connected to the broker or to the
  cloud project can act there, whatever this page says. Disconnect them before an armed day.

## What happens when something breaks

| What breaks | Who notices, and when |
|---|---|
| The bot's job ends badly | the failure alert, at once |
| The bot never starts, or hangs before it reports in | the turn-up check, about 09:32 |
| The bot reported in and then died without a failure (a reboot) | the turn-up check at 13:30, or at 16:30; sooner by the api's heartbeat when the desk is armed |
| The bot ends its day with a trade open | its own page, and the turn-up check at 16:30 (13:30 on a half day) |
| The whole server is down | the dead-man checks, from outside |
| Pushover is down | the dead-man check turns red with every page, and has its own way to the phone |
| The report holds a key | nothing is sent, and it pages |

### What nobody notices yet

Written down so that nobody trusts the picture more than it deserves:

- **Both pager channels refused while the desk is disarmed.** The 09:05 pager check fails, but its page has no way out.
  It needs a dead-man check of its own (owner, healthchecks.io).
- **An exit that is decided and not sent.** The bot says it is exiting, no sell reaches the broker, and nothing pages
  until the bot gives up. While a trade is open, watch it in the Alpaca app.
- **A bot that is up and may not trade.** Not every cause pages. The evening daily check reads it (`off`).
- **A calendar that wrongly says "closed".** The bot stays away and the turn-up check is quiet. The silent "market closed
  today" notice is the only sign.
- **The report stops coming.** Nobody is paged; the daily check says "NOT CHECKED", up to a weekend later.
- **Market data that is old while its health answers "well".** The report shows its log lines, no page does.
- **A bot that was started again and never reports in a second time** passes the 09:30 check on its first line; it pages
  by itself, at a lower tier, when it gives up at 09:58.
- **The Mac sleeps.** No daily check, and no word that there was none.

## Why it lives in this repository

It was weighed against a repository of its own. It stays here because:

1. **One way onto the server.** These scripts are installed as root by `qd-install-units` from one checkout. A second
   repository would need a second root installer, which is more to attack and one more thing to get out of step.
2. **They change together.** The daily check judges words that `qd-status` and `qd-report` print, and times from
   `jobs/*.yaml`. A test fails when one moves without the other, and only one commit can hold them all.
3. **Nothing in it is private.** The bucket's name and the cloud project are never written here.

It would move if there were a second server, a second person, or something private to keep; then the prompt goes first,
because it alone does not need root.

## Turning it on (owner)

In this order, disarmed, after 20:00 New York (12:00 the next day in Sydney until 13 March 2027). Steps 3 and 4 only after
the first armed session, each on its own evening:

1. **Before the install**, `sudo qd-status` must show Pushover `configured`, and the dead-man check
   `qd-options-clone-session` must have Pushover attached ([healthchecks.md](../monitoring/healthchecks.md)): without them
   no page can wake the owner. Then merge, release to `main`, and `qd-install-units`. The same evening that check gets its
   new schedule and, if it was paused, one `sudo qd-hc-ping qd-options-clone-session` turns it green.
2. Watch one full trading day of the turn-up check.
3. The host report, status-only: [host-report.md](runbooks/host-report.md).
   Read the first report yourself before any agent does.
4. The daily check stays off: it needs the full report ([daily-check.md](runbooks/daily-check.md)).

Each part can be turned off alone, and none of them is needed for a stop at the broker or for `qd-kill`.
