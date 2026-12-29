# The disarmed rehearsal: the owner's evening command

quantdesk-research QD-EXP-0003 scores each full New York session from Monday 2026-12-21: does the Options Clone,
running with execution not armed, reach a would-be entry on every entry the paper desk took? The scoring runs only
while the record is `ACCEPTED`, with the figures in its front matter.

## Each evening, after the session

1. Copy the paper desk's decision file of the session to the host. Keep its name, `<YYYY-MM-DD>.jsonl`. Its lines
   carry no date, so the command takes the file only under that name.
2. Run:

   ```
   sudo qd-rehearsal /path/to/<YYYY-MM-DD>.jsonl [YYYY-MM-DD]
   ```

   The date defaults to today in New York. The command stages these inputs under research's data folder:
   - the paper desk's file;
   - the clone's decision file and journal;
   - four fields of execution's arm and disarm records;
   - market-data's exchange calendar;
   - a manifest of their line counts.

   It then runs research's `rehearsal` and prints the verdict.

| Exit | Meaning | What to do |
|---|---|---|
| 0 | pass | nothing |
| 1 | fail: a paper-desk entry has no would-be entry and no registered explanation | read the session result in `/srv/quantdesk/research/research/reports/rehearsal/options_clone/<date>.json` |
| 3 | insufficient (the reason is printed) | the streak starts again; nothing else |
| 7 | closed: QD-EXP-0003 is superseded by the armed paper-account record; its closing report is written | nothing more is scored under it |
| 6 | not a full session by the exchange calendar (a half day, a holiday) | nothing; it is not scored |
| 2 | refused: the record is not ACCEPTED, the day is already scored or out of order, the experiment has ended, a day in the span has no archived calendar (see below), the session is not over (before 16:30 New York on its day, or, on its own day, no `session_end` in the clone's journal; a past day with none is staged and scored `insufficient` (`clone_not_ended`)), or the command's own checks failed | read the message |
| 4 | error: an input is missing or does not match the manifest, the calendar cannot be trusted, the archived calendars disagree (see below), or an earlier session has no result | score the session the message names first, then run this one again |

Sessions are scored in order, once each. A later evening is refused while an earlier full session has no result.
The command prints PASS, FAIL, INSUFFICIENT or CLOSED only when research's result file holds that verdict; anything
else prints `ERROR: exit <n>, no verdict`. A PASS says beside it what the scorer does not judge: how long an exit was held.

### Run every evening: the calendar cannot be had later

market-data serves the exchange calendar only from ten days before its UTC date (it refreshes every six hours) and
refuses anything earlier. Each evening stages a window from nine days before today's UTC date to a week after the
session, and research keeps every window in an archive. What that does and does not catch up:

- An evening run on a UTC date at most **nine days after the session's date** still gets a window that holds its
  own session (the session of Monday 21 December: run by Wednesday 30 December, UTC). From the tenth UTC day on, the
  window starts after the session.
- Later than that, the session is decided only if the archive already covers it. That is true only when an evening
  within the **seven days before it** ran, because each window reaches a week past its own session.
- A Saturday or a Sunday that nothing covers is closed.
- A session that already has a result is settled: it needs no window, and a later window that says otherwise of it
  is logged, never judged again.
- An evening archives its window only after its result is written (or the day is not a session): an evening that
  fails archives nothing.
- A weekday that nothing covers cannot be decided any more. Research refuses (exit 2) and names it; see
  "When a session's calendar can no longer be had" below.

## When the paper desk's file of a full session does not exist

If the desk did not run, or the file is lost, record it:

```
sudo qd-rehearsal --no-paper-file <YYYY-MM-DD>
```

This writes your user and the UTC time into the staging manifest. Research scores the session `insufficient`
(`lab_missing`), so the streak starts again and later sessions can be scored. The command refuses this in two
cases:
- the exchange calendar does not call that day a full session;
- a paper-desk file for that day is already staged.

There is no undo: a result is written once.

## When a session's calendar can no longer be had

Research names a day (exit 2: "no staged calendar covers <day>") when no archived window covers it and market-data
no longer serves it. Nothing can recover that calendar, and research never guesses one. Record it:

```
sudo qd-rehearsal --calendar-unavailable <YYYY-MM-DD>
```

It is refused unless:
- the day is a weekday;
- market-data answers 503 with the code `CALENDAR_NOT_COVERED` for the day, and serves today's window, which starts
  after it. Any other 503 (nothing loaded, not serving, rate-limited) is passing: the command says "retry later";
- research's archive can be read (an unreadable window: run `--calendar-conflict` first);
- none of research's archived windows covers it.

It writes your user and the UTC time. Research counts the day as a full session scored `insufficient`
(`calendar_unavailable`). The streak starts again, and the day counts toward the 20-session limit even if it was in
fact a holiday, because that is the fail-closed side. Then run the next evening; research may name the next
uncovered weekday, one at a time.

## When research says the archived calendars disagree

From then on, every evening exits 4 with "the archived calendars disagree". This is what happens after a change to
the calendar that was announced later (an unscheduled closure), or when an archived window was damaged. On the
evening it happens, record it:

```
sudo qd-rehearsal --calendar-conflict <YYYY-MM-DD>
```

Give the day research names in the message (the disputed day), or the evening's own day when a window cannot be
read. It stages that evening's fresh calendar alone, and research then:
- moves to `calendars/quarantine/` (never deleted) every archived window that cannot be read or disagrees with the
  fresh one on a day with no result;
- when the fresh one no longer covers the day (you are late) and the archived windows disagree on it, or none that
  can be read is left to cover it, moves nothing more: neither side can be chosen, and the day's `insufficient`
  result settles it (those windows still hold the other days of their span);
- keeps the fresh window;
- records the day `insufficient` (`calendar_conflict`), or "not a full session" (exit 6) if the fresh calendar says
  so.

It is refused when nothing conflicts. Results already written are never changed.

## The armed paper sessions (QD-EXP-0004, from 28 December 2026 QD-EXP-0005): your figures stay private

A session up to 27 December belongs to QD-EXP-0004, one from Monday 28 December on to QD-EXP-0005; the command names the
record by the day. While QD-EXP-0005 is not accepted, research refuses such a session: `ERROR: exit 2, no verdict`, no
result written, and it is never scored under QD-EXP-0004 instead. Once the record is accepted and the research release that
holds it runs, run the command for that day again.

The arming figures and the paper balance are yours, so no repository holds them. Before you accept the record:

1. Write them into `/srv/quantdesk/policy/paper-figures.json`, owned by root with mode 0600. Infra
   `docs/design/paper-account.md` section 11 lists the fields.
2. Write the file's `sha256sum` into the record.

Only this evening command reads the file, and it runs as root under `sudo`. It hashes the file and compares every
arming of the session with it, field by field. It then stages for research only two things:

- the hash;
- one equal or not-equal answer per field and arming.

It never stages a figure. Research's check R6 fails when the hash differs from the record's, because that means the
figures changed.

The file must hold a random `nonce` (64 hex digits, `openssl rand -hex 32`), so the public hash cannot be guessed from
round figures. Its shape (field names only; you type the values):

```json
{
  "nonce": "<64 hex digits>",
  "arm": {
    "budgets": [{"engine": "options_clone", "usd": <number>}],
    "per_trade_max_loss_usd": <number>,
    "per_day_max_loss_usd": <number>,
    "per_week_max_loss_usd": <number>,
    "max_positions": <integer>,
    "max_gross_usd": <number>
  },
  "paper_balance_usd": <number>
}
```

`budgets` may also be written as `{"options_clone": <number>}`; numbers compare by value (7 equals 7.0). Each field
of `arm` is compared with the same field of every arm record in execution's journal. Without the file the manifest says `missing`; without a nonce, `unreadable`. Either way R6 is
`UNKNOWN`.

The evening command also tolerates a torn last line in execution's or the clone's journal (a write cut short): it
skips that line and says so. A line that is not JSON anywhere else stops the evening, and nothing is staged.

## What a night the system armed by itself adds

You do nothing different on such a night. The command stages these as well, and research judges the night from them:

| Staged file | Field | What it holds |
|---|---|---|
| `execution-evidence.json` | `auto_first_night` | the order service's mark of the first automatic night: `state` and `ts`. `null` when there is no mark yet. `"unreadable"` when there is one that cannot be read, or when its folder cannot be looked into |
| `execution-evidence.json` | `auto_night` | the order service's record of its newest automatic arming: `ny_date`, `status`, `issued_at` and `capped` (whether that night was held to one entry and one contract). `capped` is `null` when the record does not say. The whole is `null` when there is no record, and `"unreadable"` when there is one that cannot be read. **The next automatic arming writes over it: stage a session before the next one is armed** |
| `execution-evidence.json` | `eod.not_flat` | `true` when the end-of-day run says the night did not end flat, `false` when its code is `OK`, `null` when the run does not say |
| `execution-evidence.json` | `eod.eod_previous_ran_at` | the time of the newest end-of-day run of an earlier day, a half day's included. `null` when there is none or its file cannot be read |
| `execution-orders.jsonl` | `qty` | the number of contracts an entry was sent for, on its `sent` row. `null` when it cannot be read, and on every other row |
| `api-audit.jsonl` | `account_ref` | whose the row is, as a token made for this run only, never the account's label. `null` on a row the api writes with no account, such as a kill |

The first four are staged every evening. The audit rows of a night you armed by hand have the same six fields as before.

More to know when you read the staged files:

- **An earlier night's arm.** The api can record a withdrawal after the night it belongs to. When a withdrawal or a
  take report names an automatic arm made before this session's span, that arm is staged too, with its grant and
  whatever ended that grant since. Your own arms from before the span are not.
- **Pages sent without sound.** They are staged as the ordinary page of the same code. If both kinds were sent for one
  code and day, and one of them reached no channel, every row of that code and day says `accepted: false`. One page
  that arrived never hides one that was lost.
- **A page whose condition ended.** The pager then forgets which channel took it. For an urgent page (priority 5) the
  page ledger still proves that it was sent, and the row says `accepted: true`. Without that proof it says
  `accepted: null`, not known, for that page only. For a page research judges the night by (a disarm, a latch, a missing
  stop) the whole folder is then `unreadable`: the night is not known, and never reads as a lost page.
- **An action the command does not know.** It is staged by its name, or as `null` when the name has an odd form, and
  research then does not judge the night. Six known actions say nothing about the arming and are left out:
  `arm_refused`, `grant_refused`, `kill_clear_refused`, `step_up_used`, `step_up_failed` and `close_delivery`.
- **The earlier arm's grant.** It is staged with that arm, although research judges only the arm of the session's own
  day by its grant.
- **A refusal for an account the api does not know.** Its row has no account, so research reads the night as one with
  rows of another account and does not judge it.
- **A second account.** Any staged row of another account since the grant, such as its own grant, disarm or arm, has the
  same effect, on every such night.
- **A night you armed by hand.** Withdrawals, take reports and unknown actions are not staged, so research's rules about
  them do not apply to it.
- **A withdrawal written after the close.** It belongs to the next session, and is staged with that one.

A mark that cannot be read does not stop the evening, but research then does not judge the night. The command prints
a line that says so. An account label of an unexpected shape does stop it, and nothing is staged.
