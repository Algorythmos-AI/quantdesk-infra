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
else prints `ERROR: exit <n>, no verdict`.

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

## The armed paper sessions (QD-EXP-0004): your figures stay private

The arming figures and the paper balance are yours, so no repository holds them. Before you accept QD-EXP-0004:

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
