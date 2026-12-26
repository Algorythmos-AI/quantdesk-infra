"""bin/qd-clone-turnup: did the options bot turn up, and did it finish its day. 21 and 22 Dec 2026: its session job
stopped at 09:05, its journal stayed empty and the dead-man check stayed green. Every doubt must page, URGENT; only the
bot's own line, or a calendar that confirms a closed day, is quiet."""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import pytest
from test_host_commands import ROOT, run_host

FULL, HALF, HOLIDAY = "2026-12-23", "2026-12-24", "2026-12-25"
WINDOW = {
    FULL: ("2026-12-16", "2026-12-30"),
    HALF: ("2026-12-17", "2026-12-31"),
    HOLIDAY: ("2026-12-18", "2027-01-01"),
}
SESSIONS = [f"2026-12-{d}" for d in (16, 17, 18, 21, 22, 23, 24, 28, 29, 30, 31)]
PAGING = (
    "QD_HC_PING_KEY=fake-ping-key-for-tests\n"
    "QD_TELEGRAM_BOT_TOKEN=4242:fake-token-for-tests-only_x\n"
    "QD_TELEGRAM_CHAT_ID=-1007\n"
)
PUSHOVER = f"QD_PUSHOVER_APP_TOKEN={'a' * 30}\nQD_PUSHOVER_USER_KEY={'u' * 30}\n"
OK = 'hc-ping.com/fake-ping-key-for-tests/qd-options-clone-session"'
FAIL = 'hc-ping.com/fake-ping-key-for-tests/qd-options-clone-session/fail"'
NOT_UP = "options bot has not turned up"
STOPPED = "options bot reported in, then stopped"
NOT_ENDED = "options bot did not finish its day"
LEFT_OPEN = "options bot may have left a trade open"
CANNOT = "options bot check could not run"
SESSION_UNIT = "qd-options-clone-session.service"


def calendar(day: str, sessions: list[str] | None = None, code: int = 200, **row: object) -> str:
    start, end = WINDOW[day]
    days = [d for d in (SESSIONS if sessions is None else sessions) if start <= d <= end]
    rows = [{"date": d, "half_day": d == HALF, **(row if d == day else {})} for d in days]
    body = {"covers": {"start": start, "end": end}, "sessions": rows, "start": start, "end": end}
    return f"{json.dumps(body)}\n{code}"


def armed(day: str, **more: object) -> str:
    row = {"ts": f"{day}T14:25:09.1+00:00", "event": "armed", "session": day, "armed": False, "off": ["x"], **more}
    return json.dumps(row)


def ended(day: str, at: str = "20:20", trades_open: tuple[str, ...] = ()) -> str:
    return json.dumps({"ts": f"{day}T{at}:01.2+00:00", "event": "session_end", "trades": 0, "open": trades_open})


GENESIS = json.dumps({"ts": "2026-12-20T20:00:00+00:00", "event": "journal_created"})


class Run:
    def __init__(self, rc: int, pages: str, tmp: Path) -> None:
        self.rc, self.tmp = rc, tmp
        self.telegram = [p for p in pages.splitlines() if p.startswith("QuantDesk ")]
        self.pushover = (tmp / "pages.pushover").read_text().splitlines()
        self.ok, self.fail = pages.count(OK), pages.count(FAIL)
        self.log = (tmp / "out").read_text()

    def quiet(self) -> bool:
        return self.rc == 0 and not self.telegram and not self.pushover and self.fail == 0

    def urgent(self, title: str) -> bool:
        """One page, on both channels, at Pushover's emergency priority; the dead-man check turns red."""
        return (
            self.rc == 0
            and len(self.telegram) == len(self.pushover) == 1
            and self.telegram[0].startswith(f"QuantDesk URGENT: {title} |")
            and self.telegram[0].endswith("silent=false")
            and self.pushover[0].endswith("priority=2 retry=60 expire=3000")
            and (self.ok, self.fail) == (0, 1)
        )


def journal_path(tmp: Path) -> Path:
    return tmp / "srv" / "options-clone" / "journal" / "options_clone.jsonl"


def turnup(tmp: Path, day: str, hm: str, lines: list[str] | None, late: str = "", **env: str) -> Run:
    """Run the check at a New York time. `lines` is the bot's journal (None: no file); `late` is a line the bot writes
    during the check's wait."""
    j = journal_path(tmp)
    if lines is not None:
        j.parent.mkdir(parents=True, exist_ok=True)
        j.write_text("".join(f"{x}\n" for x in lines))
    bindir = tmp / "bin"
    bindir.mkdir(exist_ok=True)
    (tmp / "late").write_text(late)
    (bindir / "sleep").write_text(
        f'#!/usr/bin/env bash\necho "$1" >> "{tmp}/slept"\n[[ "$1" == 120 ]] && cat "{tmp}/late" >> "{j}"\nexit 0\n'
    )
    (bindir / "sleep").chmod(0o755)
    paging = tmp / "paging-all"
    paging.write_text(PAGING + PUSHOVER)
    settings = {
        "QD_PAGING": str(paging),
        "STUB_NY_NOW": f"{day} {hm}",
        "STUB_CURL_ANSWER": calendar(day),
        "STUB_TG_ANSWER": '{"ok":true,"result":{}}',
        "STUB_ACTIVE_UNITS": SESSION_UNIT,
        **env,
    }
    rc, pages, _ = run_host(tmp, ["qd-clone-turnup"], **settings)
    return Run(rc, pages, tmp)


# ---- the two mornings it exists for


@pytest.mark.parametrize("active", [True, False], ids=["job-running", "job-stopped"])
def test_an_empty_day_pages_urgent_in_the_morning(tmp_path: Path, active: bool) -> None:
    r = turnup(tmp_path, FULL, "0930", [GENESIS], STUB_ACTIVE_UNITS=SESSION_UNIT if active else "")
    assert r.urgent(NOT_UP)
    assert ("NOT running" in r.telegram[0]) != active
    assert ("gives up at 09:58" in r.telegram[0]) == active, "only a job that runs can still be trying"
    assert (tmp_path / "slept").read_text().split() == ["120"], "it looks twice before it pages"


def test_yesterdays_lines_do_not_count(tmp_path: Path) -> None:
    old = [GENESIS, armed("2026-12-22"), ended("2026-12-22")]
    assert turnup(tmp_path, FULL, "0930", old).urgent(NOT_UP)
    assert turnup(tmp_path, FULL, "1630", [*old, armed(FULL)]).urgent(NOT_ENDED)


def test_a_line_that_only_quotes_the_event_does_not_count(tmp_path: Path) -> None:
    near = [
        json.dumps({"event": "page", "key": "armed", "session": FULL, "ts": f"{FULL}T14:25:00+00:00"}),
        json.dumps({"event": "arm_retry", "still": ["armed"], "session": FULL}),
        json.dumps({"event": "armed", "session": None, "ts": f"{FULL}T14:25:00+00:00"}),
        json.dumps([{"event": "armed", "session": FULL}]),
    ]
    assert turnup(tmp_path, FULL, "0930", near).urgent(NOT_UP)


def test_a_bot_that_reported_in_and_died_pages(tmp_path: Path) -> None:
    assert turnup(tmp_path, FULL, "0930", [GENESIS, armed(FULL)], STUB_ACTIVE_UNITS="").urgent(STOPPED)
    exits = "qd-options-clone-exits.service"  # incident.md: the unit the owner starts after three crashes
    assert turnup(tmp_path, FULL, "0930", [GENESIS, armed(FULL)], STUB_ACTIVE_UNITS=exits).quiet()
    done = [GENESIS, armed(FULL), ended(FULL)]
    assert turnup(tmp_path, FULL, "1630", done, STUB_ACTIVE_UNITS="").quiet(), "after the close it has ended"


def test_an_end_written_by_hand_the_evening_before_does_not_count(tmp_path: Path) -> None:
    """20:00 New York on the 22nd is 01:00 UTC on the 23rd."""
    stale = ended(FULL).replace("T20:20", "T01:00")
    assert turnup(tmp_path, FULL, "1630", [stale, armed(FULL)]).urgent(NOT_ENDED)


def test_each_time_of_day_asks_its_own_question(tmp_path: Path) -> None:
    for hm in ("0925", "1159"):
        assert turnup(tmp_path, FULL, hm, [GENESIS]).urgent(NOT_UP)
    for hm in ("1200", "1330", "1609"):
        r = turnup(tmp_path, FULL, hm, [GENESIS])
        assert r.quiet() and r.ok == 0, "09:30 paged that it never reported in; midday does not turn the check green"
    assert turnup(tmp_path, FULL, "1610", [GENESIS]).urgent(NOT_ENDED)
    r = turnup(tmp_path, FULL, "0924", [GENESIS])
    assert r.rc == 2 and not r.telegram and (r.ok, r.fail) == (0, 0), "by hand, too early: refused, no page"


# ---- quiet days


def test_a_good_day_is_quiet_and_pings(tmp_path: Path) -> None:
    r = turnup(tmp_path, FULL, "0930", [GENESIS, armed(FULL)])
    assert r.quiet() and r.ok == 1 and not (tmp_path / "slept").exists()
    r = turnup(tmp_path, FULL, "1330", [GENESIS, armed(FULL)])
    assert r.quiet() and r.ok == 0, "13:30 on a full day only looks whether it still runs"
    r = turnup(tmp_path, FULL, "1630", [GENESIS, armed(FULL), ended(FULL)])
    assert r.quiet() and r.ok == 1


def test_a_bot_that_reports_during_the_wait_is_quiet(tmp_path: Path) -> None:
    r = turnup(tmp_path, FULL, "0930", [GENESIS], late=armed(FULL) + "\n")
    assert r.quiet() and r.ok == 1


@pytest.mark.parametrize("hm", ["0930", "1330", "1630"])
def test_a_holiday_is_quiet_and_still_pings(tmp_path: Path, hm: str) -> None:
    r = turnup(tmp_path, HOLIDAY, hm, [GENESIS, armed(HALF), ended(HALF)])
    assert r.quiet() and r.ok == 1, "the dead-man check expects 09:30 and 16:30 on every weekday"


def test_a_half_day_is_checked_at_1330_and_again_at_1630(tmp_path: Path) -> None:
    up = [GENESIS, armed(HALF)]
    assert turnup(tmp_path, HALF, "1330", up).urgent(NOT_ENDED)
    assert turnup(tmp_path, HALF, "1630", up).urgent(NOT_ENDED)
    done = [*up, ended(HALF).replace("T20:20", "T17:20")]
    for hm in ("1330", "1630"):
        assert turnup(tmp_path, HALF, hm, done).quiet()


# ---- doubt pages

UNSURE = {
    "503": calendar(FULL, code=503),
    "not-json": "<html>\n200",
    "empty": "\n200",
    "rows-stop-before-today": calendar(FULL, ["2026-12-16", "2026-12-17"]),
    "no-row-before": calendar(FULL, ["2026-12-28"]),
    "no-rows": calendar(FULL, []),
    "another-range": calendar(HOLIDAY),
    "today-twice": calendar(FULL, [*SESSIONS, FULL]),
    "half-day-is-text": calendar(FULL, half_day="yes"),
}


@pytest.mark.parametrize("body", list(UNSURE.values()), ids=list(UNSURE))
def test_a_calendar_in_doubt_never_quiets_a_missing_line(tmp_path: Path, body: str) -> None:
    r = turnup(tmp_path, FULL, "0930", [GENESIS], STUB_CURL_ANSWER=body)
    assert r.urgent(NOT_UP) and "calendar did not answer" in r.telegram[0]


def test_a_calendar_that_times_out_pages_and_a_bot_that_is_up_stays_quiet(tmp_path: Path) -> None:
    # curl's exit status also ends the page and ping calls of the double, so the answer alone is spoilt here
    r = turnup(tmp_path, FULL, "0930", [GENESIS, armed(FULL)], STUB_CURL_ANSWER="\n000")
    assert r.quiet() and r.ok == 1, "the bot's own line is enough"
    assert turnup(tmp_path, FULL, "0930", [GENESIS], STUB_CURL_ANSWER="\n000").urgent(NOT_UP)


def test_a_half_day_the_calendar_cannot_confirm_is_known_from_the_bots_own_line(tmp_path: Path) -> None:
    half, silent = armed(HALF, half_day=True), {"STUB_CURL_ANSWER": "\n000"}
    assert turnup(tmp_path, HALF, "1330", [GENESIS, half], **silent).urgent(NOT_ENDED)
    assert turnup(tmp_path, HALF, "1330", [GENESIS, half, ended(HALF, "17:20")], STUB_ACTIVE_UNITS="", **silent).quiet()
    r = turnup(tmp_path, FULL, "1330", [GENESIS, armed(FULL, half_day=False)], **silent)
    assert r.quiet(), "a full day by the bot's line: it runs, all is well"


CURL = """#!/usr/bin/env bash
case "$*" in *172.30.0.21*)
  echo x >> "{tmp}/asked"
  if [[ $(wc -l < "{tmp}/asked") -le {fails} ]]; then cat "{tmp}/body"; exit 28; fi ;;
esac
exec "{real}" "$@"
"""


def slow_calendar(tmp: Path, day: str, fails: int) -> None:
    """The first `fails` calendar reads time out (curl 28) with a whole body already printed."""
    (tmp / "bin").mkdir(exist_ok=True)
    (tmp / "asked").unlink(missing_ok=True)
    (tmp / "body").write_text(calendar(day))
    real = ROOT / "tests" / "stubs" / "curl"
    (tmp / "bin" / "curl").write_text(CURL.format(tmp=tmp, fails=fails, real=real))
    (tmp / "bin" / "curl").chmod(0o755)


def test_a_calendar_that_answers_late_keeps_a_holiday_quiet(tmp_path: Path) -> None:
    slow_calendar(tmp_path, HOLIDAY, 1)
    r = turnup(tmp_path, HOLIDAY, "0930", [GENESIS])
    assert r.quiet() and r.ok == 1
    slow_calendar(tmp_path, HOLIDAY, 2)
    r = turnup(tmp_path, HOLIDAY, "0930", [GENESIS])
    assert r.urgent(NOT_UP) and "if today is a holiday, ignore" in r.telegram[0], "a cut answer is no answer"


def test_a_half_day_survives_one_slow_calendar_answer(tmp_path: Path) -> None:
    """24 Dec 2026: one answer that timed out used to cancel the whole 13:30 check."""
    slow_calendar(tmp_path, HALF, 1)
    r = turnup(tmp_path, HALF, "1330", [GENESIS, armed(HALF)], STUB_ACTIVE_UNITS="")
    assert r.urgent(NOT_ENDED) and (tmp_path / "slept").read_text().split() == ["120"], "one wait, not two"


@pytest.mark.parametrize("hm", ["0930", "1330", "1630"])
def test_a_holiday_the_bot_recorded_is_quiet_while_the_calendar_is_down(tmp_path: Path, hm: str) -> None:
    row = {"ts": f"{HOLIDAY}T14:00:05+00:00", "event": "no_session", "session": HOLIDAY}
    env = {"STUB_CURL_ANSWER": "\n000", "STUB_ACTIVE_UNITS": ""}
    r = turnup(tmp_path, HOLIDAY, hm, [GENESIS, json.dumps(row)], **env)
    assert r.quiet() and r.ok == 1 and not (tmp_path / "slept").exists()
    yesterday = json.dumps({**row, "session": HALF})
    if hm != "1330":
        assert not turnup(tmp_path, HOLIDAY, hm, [GENESIS, yesterday], **env).quiet()


def test_a_bot_that_says_no_session_on_an_open_day_pages(tmp_path: Path) -> None:
    row = json.dumps({"event": "no_session", "session": FULL})
    assert turnup(tmp_path, FULL, "0930", [GENESIS, row], STUB_ACTIVE_UNITS="").urgent(NOT_UP)


def test_a_calendar_that_says_closed_is_not_believed_when_the_bot_reported_in(tmp_path: Path) -> None:
    assert turnup(tmp_path, HOLIDAY, "0930", [GENESIS, armed(HOLIDAY)], STUB_ACTIVE_UNITS="").urgent(STOPPED)


# ---- midday, and the end of the day


def test_a_bot_that_died_before_midday_pages(tmp_path: Path) -> None:
    """A reboot at 10:30 ends the job without a failure, and its 09:00 start is not made up for."""
    up = [GENESIS, armed(FULL)]
    assert turnup(tmp_path, FULL, "1330", up, STUB_ACTIVE_UNITS="").urgent(STOPPED)
    assert turnup(tmp_path, FULL, "1330", up).quiet()
    assert turnup(tmp_path, HALF, "1200", [GENESIS, armed(HALF)]).quiet(), "by hand, while the market is still open"


def test_a_day_that_ended_with_a_trade_open_pages(tmp_path: Path) -> None:
    left = [GENESIS, armed(FULL), ended(FULL, trades_open=("t1",))]
    r = turnup(tmp_path, FULL, "1630", left, STUB_ACTIVE_UNITS="")
    assert r.urgent(LEFT_OPEN) and "t1" not in r.telegram[0] + r.log
    assert turnup(tmp_path, FULL, "1630", [*left, ended(FULL, "20:40")], STUB_ACTIVE_UNITS="").quiet(), (
        "the last counts"
    )


def test_a_calendar_that_does_not_cover_today_is_in_doubt(tmp_path: Path) -> None:
    body = calendar(HOLIDAY).replace('"covers": {"start": "2026-12-18", "end": "2027-01-01"}', "COVERS")
    assert "COVERS" in body
    body = body.replace("COVERS", '"covers": {"start": "2026-12-18", "end": "2026-12-24"}')
    assert turnup(tmp_path, HOLIDAY, "0930", [GENESIS], STUB_CURL_ANSWER=body).urgent(NOT_UP)


NO_SESSION = json.dumps({"ts": f"{FULL}T14:00:05+00:00", "event": "no_session", "session": FULL})


@pytest.mark.parametrize("hm", ["0930", "1630"])
def test_the_bots_no_session_does_not_vouch_for_a_doubtful_calendar(tmp_path: Path, hm: str) -> None:
    """Both read the same calendar: rows that stop before today make the bot write no_session on an open day."""
    body = UNSURE["rows-stop-before-today"]
    r = turnup(tmp_path, FULL, hm, [GENESIS, NO_SESSION], STUB_CURL_ANSWER=body, STUB_ACTIVE_UNITS="")
    assert r.telegram and r.ok == 0


def test_a_no_session_line_does_not_hide_a_bot_that_reported_in_later(tmp_path: Path) -> None:
    env = {"STUB_CURL_ANSWER": "\n000", "STUB_ACTIVE_UNITS": ""}
    assert turnup(tmp_path, FULL, "0930", [GENESIS, NO_SESSION, armed(FULL)], **env).urgent(STOPPED)


def flat_check(flat: bool, own_open: list[str]) -> str:
    """The line as the bot writes it, with nothing in doubt."""
    row = {"ts": f"{FULL}T20:20:00+00:00", "event": "verify_flat", "flat": flat, "own_open": own_open}
    return json.dumps({**row, "held": own_open, "unplanned": 0, "account_read": True, "reconcile_clean": True})


def test_an_empty_list_of_trades_is_not_taken_alone(tmp_path: Path) -> None:
    """`open` lists the trades the bot knew of, not an unreadable plan file or a position no plan holds."""
    off = {"STUB_ACTIVE_UNITS": ""}
    bad = json.dumps({"ts": f"{FULL}T15:00:00+00:00", "event": "page", "key": "plans-unreadable", "title": "x"})
    end = ended(FULL, "21:05")
    assert turnup(tmp_path, FULL, "1630", [armed(FULL), flat_check(False, []), end], **off).urgent(LEFT_OPEN)
    assert turnup(tmp_path, FULL, "1630", [armed(FULL), bad, end], **off).urgent(LEFT_OPEN)
    later = armed(FULL).replace("T14:25", "T15:01")
    assert turnup(tmp_path, FULL, "1630", [armed(FULL), bad, later, end], **off).quiet(), "it read them on the next try"
    late = [armed(FULL), flat_check(False, ["X"]), end]
    assert turnup(tmp_path, FULL, "1630", late, **off).quiet(), "its own trade, closed after the flat check"
    assert turnup(tmp_path, FULL, "1630", [armed(FULL), flat_check(True, []), end], **off).quiet()


@pytest.mark.parametrize(("said", "pages"), [(None, True), (True, False), ("absent", False)])
def test_a_flat_check_that_failed_is_not_a_flat_day(tmp_path: Path, said: bool | str | None, pages: bool) -> None:
    """A bot that could not check writes null and no `verify_flat`. An older bot writes no such field at all."""
    end = json.loads(ended(FULL, "21:05"))
    if said != "absent":
        end["flat_at_check"] = said
    r = turnup(tmp_path, FULL, "1630", [armed(FULL), json.dumps(end)], STUB_ACTIVE_UNITS="")
    assert r.urgent(LEFT_OPEN) if pages else r.quiet()


def test_an_account_not_flat_on_a_day_without_a_trade_pages(tmp_path: Path) -> None:
    end = json.dumps({**json.loads(ended(FULL, "21:05")), "flat_at_check": False})
    rows = [armed(FULL), flat_check(False, []), end]
    assert turnup(tmp_path, FULL, "1630", rows, STUB_ACTIVE_UNITS="").urgent(LEFT_OPEN)
    rows[1] = flat_check(False, ["X"])
    assert turnup(tmp_path, FULL, "1630", rows, STUB_ACTIVE_UNITS="").quiet(), "its own trade, closed after the check"
    rows[1] = json.dumps({**json.loads(flat_check(False, ["X"])), "unplanned": 1})
    r = turnup(tmp_path, FULL, "1630", rows, STUB_ACTIVE_UNITS="")
    assert r.urgent(LEFT_OPEN), "its own trade closed, the position beside it did not"
    rows[1] = json.dumps({**json.loads(flat_check(False, ["X"])), "account_read": False})
    r = turnup(tmp_path, FULL, "1630", rows, STUB_ACTIVE_UNITS="")
    assert r.urgent(LEFT_OPEN), "its own trade closed, and nobody could see what else the account held"
    r = turnup(tmp_path, FULL, "1630", [rows[0], rows[2]], STUB_ACTIVE_UNITS="")
    assert r.urgent(LEFT_OPEN), "not flat, and the line that says why was lost"


@pytest.mark.parametrize("clean", [False, None])
def test_a_gateway_that_did_not_agree_with_the_broker_is_not_answered_by_its_own_trade(
    tmp_path: Path, clean: bool | None
) -> None:
    row = {**json.loads(flat_check(False, ["X"])), "reconcile_clean": clean}
    rows = [armed(FULL), json.dumps(row), ended(FULL, "21:05")]
    assert turnup(tmp_path, FULL, "1630", rows, STUB_ACTIVE_UNITS="").urgent(LEFT_OPEN)


def test_an_older_flat_line_does_not_beat_the_bot_s_last_word(tmp_path: Path) -> None:
    """It checked, was started again, checked again, and the second line was lost."""
    end = json.dumps({**json.loads(ended(FULL, "21:05")), "flat_at_check": False})
    rows = [armed(FULL), flat_check(True, []), end]
    assert turnup(tmp_path, FULL, "1630", rows, STUB_ACTIVE_UNITS="").urgent(LEFT_OPEN)


@pytest.mark.parametrize("own_open", [None, "absent", "X"])
def test_a_flat_check_without_a_list_of_its_own_trades_pages(tmp_path: Path, own_open: str | None) -> None:
    row = {**json.loads(flat_check(False, [])), "own_open": own_open}
    if own_open == "absent":
        del row["own_open"]
    rows = [armed(FULL), json.dumps(row), ended(FULL, "21:05")]
    assert turnup(tmp_path, FULL, "1630", rows, STUB_ACTIVE_UNITS="").urgent(LEFT_OPEN)


@pytest.mark.parametrize("event", ["verify_flat", "page"])
def test_a_line_that_cannot_be_read_is_not_a_line_that_is_not_there(tmp_path: Path, event: str) -> None:
    jq = tmp_path / "bin" / "jq"
    jq.parent.mkdir()
    jq.write_text(
        f'#!/usr/bin/env bash\nfor a; do [[ "$a" == {event} ]] && exit 5; done\nexec {shutil.which("jq")} "$@"\n'
    )
    jq.chmod(0o755)
    r = turnup(tmp_path, FULL, "1630", [armed(FULL), ended(FULL)], STUB_ACTIVE_UNITS="")
    assert r.urgent(LEFT_OPEN)


def test_it_works_beside_the_library_of_an_older_release(tmp_path: Path) -> None:
    """A return to an older checkout leaves this script in place: a healthy bot must not page because of that."""
    text = (ROOT / "bin" / "qd-clone-turnup").read_text()
    assert "${QD_HC_SENT:-no}" in text and "$QD_HC_SENT" not in text.replace("${QD_HC_SENT:-no}", "")


def test_a_day_that_was_never_reported_in_does_not_turn_the_check_green(tmp_path: Path) -> None:
    r = turnup(tmp_path, FULL, "1630", [GENESIS, ended(FULL)], STUB_ACTIVE_UNITS="")
    assert not r.telegram and (r.ok, r.fail) == (0, 1), "09:30 paged it; no second page, and no green"


def test_a_trade_left_open_is_seen_at_midday_too(tmp_path: Path) -> None:
    left = [GENESIS, armed(HALF, half_day=True), ended(HALF, "17:20", ("t1",))]
    wrong = calendar(HALF, [d for d in SESSIONS if d != HALF])
    r = turnup(tmp_path, HALF, "1330", left, STUB_CURL_ANSWER=wrong, STUB_ACTIVE_UNITS="")
    assert r.urgent(LEFT_OPEN), "the calendar says closed, the bot's own line says half day"
    assert turnup(tmp_path, HALF, "1330", left[:2], STUB_CURL_ANSWER=wrong).urgent(NOT_ENDED)
    assert turnup(tmp_path, FULL, "1200", [armed(FULL), ended(FULL, "16:30", ("t1",))], STUB_ACTIVE_UNITS="").urgent(
        LEFT_OPEN
    )


# ---- the check itself cannot run


def test_a_host_without_new_york_time_pages(tmp_path: Path) -> None:
    (tmp_path / "bin").mkdir()
    real = ROOT / "tests" / "stubs" / "date"
    (tmp_path / "bin" / "date").write_text(
        f'#!/usr/bin/env bash\n[[ "$*" == "+%Z" ]] && {{ echo America; exit 0; }}\nexec "{real}" "$@"\n'
    )
    (tmp_path / "bin" / "date").chmod(0o755)
    assert turnup(tmp_path, FULL, "1330", [GENESIS]).urgent(CANNOT), "14:30 UTC read as New York would be a silent run"


def test_a_missing_journal_pages(tmp_path: Path) -> None:
    assert turnup(tmp_path, FULL, "0930", None).urgent(CANNOT)


def test_a_journal_that_is_a_link_is_refused(tmp_path: Path) -> None:
    j = journal_path(tmp_path)
    j.parent.mkdir(parents=True)
    (tmp_path / "elsewhere").write_text(armed(FULL) + "\n")
    j.symlink_to(tmp_path / "elsewhere")
    assert turnup(tmp_path, FULL, "0930", None).urgent(CANNOT)


def test_a_journal_folder_that_is_a_link_or_a_file_that_is_a_folder_is_refused(tmp_path: Path) -> None:
    j = journal_path(tmp_path)
    real = tmp_path / "real"
    real.mkdir()
    (real / j.name).write_text(armed(FULL) + "\n")
    j.parent.parent.mkdir(parents=True)
    j.parent.symlink_to(real)
    assert turnup(tmp_path, FULL, "0930", None).urgent(CANNOT)
    j.parent.unlink()
    j.mkdir(parents=True)
    assert turnup(tmp_path, FULL, "0930", None).urgent(CANNOT)


def test_a_broken_jq_pages(tmp_path: Path) -> None:
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "jq").write_text("#!/usr/bin/env bash\nexit 5\n")
    (tmp_path / "bin" / "jq").chmod(0o755)
    assert turnup(tmp_path, FULL, "0930", [GENESIS, armed(FULL)]).urgent(CANNOT)


def test_an_unreadable_clock_pages(tmp_path: Path) -> None:
    assert turnup(tmp_path, FULL, "0930", [GENESIS, armed(FULL)], STUB_DATE_FAIL="1").urgent(CANNOT)


def test_a_torn_line_is_skipped_not_fatal(tmp_path: Path) -> None:
    assert turnup(tmp_path, FULL, "0930", [GENESIS, armed(FULL), '{"event":"arm']).quiet()
    assert turnup(tmp_path, FULL, "0930", [GENESIS, armed(FULL)[:-9]]).urgent(NOT_UP)


# ---- the page itself fails


def test_the_dead_man_check_is_never_green_while_the_bot_is_absent(tmp_path: Path) -> None:
    for hm in ("0930", "1630"):
        r = turnup(tmp_path, FULL, hm, [GENESIS], STUB_ACTIVE_UNITS="")
        assert (r.ok, r.fail) == (0, 1), "21 and 22 Dec 2026: green for two days"


def test_a_page_only_telegram_took_with_no_dead_man_check_fails_the_unit(tmp_path: Path) -> None:
    paging = tmp_path / "no-ping-key"
    paging.write_text("\n".join(PAGING.splitlines()[1:]) + "\n" + PUSHOVER)
    r = turnup(tmp_path, FULL, "0930", [GENESIS], QD_PAGING=str(paging), STUB_PO_ANSWER='{"status":0}')
    assert r.rc == 1 and NOT_UP in r.telegram[0] and "did not take the ping" in r.log
    r = turnup(tmp_path, FULL, "0930", [GENESIS], QD_PAGING=str(paging))
    assert r.rc == 0, "Pushover took it"


def test_a_page_no_channel_took_fails_the_unit_and_the_dead_man_check(tmp_path: Path) -> None:
    r = turnup(tmp_path, FULL, "0930", [GENESIS], STUB_TG_ANSWER='{"ok":false}', STUB_PO_ANSWER='{"status":0}')
    assert r.rc == 1 and (r.ok, r.fail) == (0, 1)


def test_a_page_pushover_did_not_take_rings_through_the_dead_man_check(tmp_path: Path) -> None:
    r = turnup(tmp_path, FULL, "0930", [GENESIS], STUB_PO_ANSWER='{"status":0}')
    assert r.rc == 1 and (r.ok, r.fail) == (0, 1), "Telegram took it, but Telegram does not wake the owner"
    paging = tmp_path / "telegram-only"
    paging.write_text(PAGING)
    r = turnup(tmp_path, FULL, "0930", [GENESIS], QD_PAGING=str(paging))
    assert r.rc == 1 and len(r.telegram) == 1 and (r.ok, r.fail) == (0, 1), "a second /fail in a row is silent"


def test_a_failed_check_is_itself_urgent(tmp_path: Path) -> None:
    paging = tmp_path / "paging-all"
    paging.write_text(PAGING + PUSHOVER)
    env = {"QD_PAGING": str(paging), "STUB_TG_ANSWER": '{"ok":true,"result":{}}'}
    _, pages, _ = run_host(tmp_path, ["qd-alert", "qd-clone-turnup.service"], **env)
    assert "QuantDesk URGENT: qd-clone-turnup failed" in pages


def test_a_page_carries_no_word_from_the_journal(tmp_path: Path) -> None:
    secretive = json.dumps({"event": "names", "session": FULL, "names": ["ZZZQ"], "day": 123.45})
    r = turnup(tmp_path, FULL, "1630", [GENESIS, armed(FULL), secretive])
    assert r.urgent(NOT_ENDED) and "ZZZQ" not in r.telegram[0] and "123.45" not in r.telegram[0]
    assert "ZZZQ" not in r.log


# ---- the units


def test_the_units_and_the_ping_schedule_agree() -> None:
    timer = (ROOT / "systemd" / "qd-clone-turnup.timer").read_text()
    service = (ROOT / "systemd" / "qd-clone-turnup.service").read_text()
    assert "OnCalendar=Mon..Fri 09,13,16:30:00 America/New_York" in timer.splitlines()
    assert "OnFailure=qd-alert@%n.service" in service.splitlines()
    assert os.access(ROOT / "bin" / "qd-clone-turnup", os.X_OK)
    rows = (ROOT / "monitoring" / "healthchecks.md").read_text().splitlines()
    (check,) = [x for x in rows if x.startswith("| `qd-options-clone-session` |")]
    assert "| `30 9,16 * * 1-5` | 10 min |" in check
