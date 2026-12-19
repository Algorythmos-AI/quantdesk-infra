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
| 2 | refused: the record is not ACCEPTED, the day is already scored or out of order, the experiment has ended, a day in the span has no archived calendar, the session is not over (before 16:30 New York on its day, or no `session_end` in the clone's journal), or the command's own checks failed | read the message |
| 4 | error: an input is missing or does not match the manifest, the calendar cannot be trusted, or an earlier session has no result | score the session the message names first, then run this one again |

Sessions are scored in order, once each. A later evening is refused while an earlier full session has no result.
The command prints PASS, FAIL, INSUFFICIENT or CLOSED only when research's result file holds that verdict; anything
else prints `ERROR: exit <n>, no verdict`.

market-data keeps only about ten days of calendar. Each evening stages its own window (ten days before to a week
after the session), and research keeps each one in an archive. Run every evening, or at least once every ten days.
If there is a gap, research cannot tell which days in it were sessions, and it refuses and names the day.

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
