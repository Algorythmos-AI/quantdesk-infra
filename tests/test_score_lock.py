"""The score lock: the night does not arm by itself after a session that was not scored `pass`, unless the owner has
approved that one night by name (bin/qd-arm-after-score); and the one quiet message on a night that did arm.

The item is last_score_ok of bin/qd-arm-decide. The result files are research's (rehearsal/armed_job.py): written once,
one a full session, with one of five verdicts."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import shutil
import stat
from pathlib import Path
from typing import Any

import pytest
from test_auto_arm import (
    ARMED,
    ARMED_TOLD,
    CAL_BAD,
    CLOSED,
    DAY,
    DID_NOT_ARM,
    ITEMS,
    OFF,
    RED,
    SCORES,
    SESSIONS,
    Result,
    World,
    calendar_answer,
    epoch,
    green_night,
    iso,
    reds,
    told_armed,
)
from test_host_commands import ROOT

LAST = "2026-12-23"  # the full session before DAY: the 24th was a half day, the 25th had none
NEXT = "2026-12-29"
APPROVE = "qd-arm-after-score"
APPROVALS = "auto-arm/approvals"


@pytest.fixture
def w(tmp_path: Path) -> World:
    return World(tmp_path)


def looked(w: World) -> dict[str, Any]:
    """The item's evidence after one decision; the item agrees with the exit, and nothing else is red."""
    r = w.decide()
    doc = w.decision()
    assert reds(doc) in ([], ["last_score_ok"]), r.out
    assert r.rc == (3 if reds(doc) else 0) and doc["green"] is (not reds(doc))
    ev = doc["evidence"]["last_score_ok"]
    assert isinstance(ev, dict)
    return {**ev, "ok": doc["items"]["last_score_ok"]}


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


# ---- the last armed session's score


def test_a_pass_of_the_last_full_session_is_green_and_named(w: World) -> None:
    got = looked(w)
    assert (got["ok"], got["value"], got["of"]) == (True, "pass", LAST), "the half day of the 24th is never scored"
    assert got["age_s"] == 0 and got["source"]


@pytest.mark.parametrize("verdict", ["fail", "insufficient", "closed"])
def test_any_other_verdict_is_red_and_named(w: World, verdict: str) -> None:
    """`closed` is the closing report of a superseded experiment. It takes the place of that day's one result and is
    written before anything of the day is looked at: it says nothing of whether the session was armed or how it went."""
    w.score(LAST, verdict)
    got = looked(w)
    assert (got["ok"], got["value"], got["of"]) == (False, verdict, LAST)


@pytest.mark.parametrize("verdict", ["fail", "insufficient", "closed", "pass"])
def test_not_armed_is_walked_past_and_launders_nothing(w: World, verdict: str) -> None:
    w.score(LAST, "not_armed")
    w.score("2026-12-22", "not_armed")
    w.score("2026-12-21", verdict)
    got = looked(w)
    assert (got["ok"], got["value"], got["of"]) == (verdict == "pass", verdict, "2026-12-21")


def test_a_full_session_with_no_result_is_red_whatever_is_before_it(w: World) -> None:
    (w.srv / SCORES / f"{LAST}.json").unlink()
    w.score("2026-12-22", "pass")
    got = looked(w)
    assert (got["ok"], got["value"], got["of"]) == (False, "not_scored", LAST)


def test_a_gap_behind_a_night_that_was_not_armed_is_red(w: World) -> None:
    w.score(LAST, "not_armed")
    w.score("2026-12-21", "pass")
    got = looked(w)
    assert (got["ok"], got["value"], got["of"]) == (False, "not_scored", "2026-12-22")


@pytest.mark.parametrize("case", ["no-folder", "empty-folder", "never-armed"])
def test_no_armed_session_ever_scored_is_red(w: World, case: str) -> None:
    (w.srv / SCORES / f"{LAST}.json").unlink()
    if case == "no-folder":
        (w.srv / SCORES).rmdir()
    if case == "never-armed":
        for day in (LAST, "2026-12-22", "2026-12-21"):
            w.score(day, "not_armed")
    got = looked(w)
    assert (got["ok"], got["value"]) == (False, "never_scored")


@pytest.mark.parametrize(
    ("verdict", "value"), [("pass", "too_old"), ("fail", "fail"), ("insufficient", "insufficient")]
)
def test_behind_the_calendars_week_a_fail_still_stands_and_a_pass_is_too_old(
    w: World, verdict: str, value: str
) -> None:
    """The calendar is read for seven days back. Before that, a session with no result cannot be seen to be missing."""
    for day in (LAST, "2026-12-22", "2026-12-21"):
        w.score(day, "not_armed")
    w.score("2026-12-18", "not_armed")
    w.score("2026-12-17", verdict)
    got = looked(w)
    assert (got["ok"], got["value"], got["of"]) == (False, value, "2026-12-17")


def _raw(text: str) -> Any:
    return lambda w: w.put(f"{SCORES}/{LAST}.json", text)


def _over(verdict: Any = "pass", **over: Any) -> Any:
    return lambda w: w.score(LAST, verdict, **over)


def _moved(rel: str) -> Any:
    """The folder is a link to the real one, with everything in it."""

    def go(w: World) -> None:
        p = w.srv / rel
        real = w.tmp / "real"
        p.rename(real)
        p.symlink_to(real)

    return go


def _file_link(w: World) -> None:
    p = w.srv / SCORES / f"{LAST}.json"
    real = p.rename(w.tmp / "real.json")
    p.symlink_to(real)


def _dangling(w: World) -> None:
    p = w.srv / SCORES / f"{LAST}.json"
    p.unlink()
    p.symlink_to(w.tmp / "gone")


def _folder(w: World) -> None:
    p = w.srv / SCORES / f"{LAST}.json"
    p.unlink()
    p.mkdir()


def _locked(w: World) -> None:
    (w.srv / SCORES / f"{LAST}.json").chmod(0)


def _folder_locked(w: World) -> None:
    (w.srv / SCORES).chmod(0o300)


CHECKS = {f"R{n}": "PASS" for n in range(1, 7)}
UNREADABLE: dict[str, Any] = {
    "empty": _raw(""),
    "not-json": _raw("{"),
    "a-list": _raw('["pass"]'),
    "a-word": _raw('"pass"'),
    "two-documents": _raw(json.dumps({"verdict": "pass"}) + "\n" + json.dumps({"verdict": "pass"})),
    "too-large": _over(notes=["x" * 1_100_000]),
    "of-another-day": _over(day="2026-12-22"),
    "no-day": _over(day=None),
    "an-experiment-it-does-not-know": _over(experiment="QD-EXP-0003"),
    "no-experiment": _over(experiment=None),
    "a-word-it-does-not-know": _over(verdict="ZZZQ"),
    "in-capitals": _over(verdict="PASS"),
    "verdict-not-text": _over(verdict=True),
    "no-verdict": _over(verdict=None),
    "a-pass-not-armed-all-through": _over(armed="partial"),
    "a-pass-with-a-failed-check": _over(checks={**CHECKS, "R4": "FAIL"}),
    "a-pass-with-a-check-missing": _over(checks={k: v for k, v in CHECKS.items() if k != "R6"}),
    "a-pass-with-no-checks": _over(checks=None),
    "a-pass-with-an-unexplained-run": _over(runs=[{"status": "unexplained"}]),
    "a-pass-with-a-fault": _over(disarm="fault"),
    "not-armed-and-armed": _over("not_armed", armed="armed"),
    "not-armed-of-a-closed-record": _over("not_armed", experiment_state="closed"),
    "a-link-to-a-pass": _file_link,
    "a-link-to-nothing": _dangling,
    "a-folder": _folder,
    "may-not-be-read": _locked,
    "the-folder-may-not-be-listed": _folder_locked,
    "its-folder-is-a-link": _moved(SCORES),
    "the-folder-above-is-a-link": _moved("research/research/reports/armed"),
    "the-reports-folder-is-a-link": _moved("research/research/reports"),
    "researchs-folder-is-a-link": _moved("research/research"),
}


@pytest.mark.parametrize("case", UNREADABLE)
def test_a_result_that_is_not_whole_or_not_what_it_says_is_red_and_never_walked_past(w: World, case: str) -> None:
    w.score("2026-12-22", "pass")
    UNREADABLE[case](w)
    r = w.decide()
    doc = w.decision()
    ev = doc["evidence"]["last_score_ok"]
    if case == "the-folder-may-not-be-listed":
        (w.srv / SCORES).chmod(0o700)
    assert r.rc == 3 and reds(doc) == ["last_score_ok"] and ev["value"] == "unreadable", r.out
    assert "ZZZQ" not in w.decision_path.read_text() + r.out, "nothing of the file is copied"


def test_a_result_that_changes_while_it_is_judged_is_red(w: World) -> None:
    """The bytes that were judged are the bytes that were hashed: the file is another one after the first sum."""
    f = w.srv / SCORES / f"{LAST}.json"
    real = shutil.which("sha256sum")
    double = w.bin / "sha256sum"
    double.write_text(f"#!/usr/bin/env bash\n'{real}' \"$@\"\nprintf ' ' >> '{f}'\n")
    double.chmod(0o755)
    got = looked(w)
    assert (got["ok"], got["value"]) == (False, "unreadable")


def _arm(day: str = "2026-12-24", at: str = "09:48:10", until: str = "13:00:00", **over: Any) -> dict[str, Any]:
    rec = {"schema": "quantdesk/control@1", "type": "arm", "account_ref": "paper-main", "env": "paper"}
    return {**rec, "issued_at": iso(epoch(day, at)), "expires_at": iso(epoch(day, until)), **over}


HALF_DAY: dict[str, tuple[Any, str]] = {
    "armed-that-morning": (lambda w: w.exec_journal(_arm()), "half_day_armed"),
    "armed-the-day-before-and-into-it": (
        lambda w: w.exec_journal(_arm("2026-12-23", expires_at=iso(epoch("2026-12-24", "10:00:00")))),
        "half_day_armed",
    ),
    "armed-with-no-time-to-read": (lambda w: w.exec_journal(_arm(issued_at=None)), "half_day_armed"),
    "armed-with-no-end-to-read": (lambda w: w.exec_journal(_arm(expires_at="soon")), "half_day_armed"),
    "no-journal": (lambda w: w.exec_journal().unlink(), "unreadable"),
    "an-empty-journal": (lambda w: w.exec_journal().write_text(""), "unreadable"),
    "a-journal-begun-that-day": (
        lambda w: w.exec_journal().write_text(json.dumps({"ts": iso(epoch("2026-12-24", "09:00:00"))}) + "\n"),
        "unreadable",
    ),
    "a-line-that-is-no-json": (lambda w: _torn(w, "{\n{}\n"), "unreadable"),
    "a-torn-end": (lambda w: _torn(w, '{"schema": "quantdesk/con'), "unreadable"),
    "a-link": (lambda w: _journal_link(w), "unreadable"),
}


def _torn(w: World, more: str) -> None:
    with w.exec_journal().open("a") as f:
        f.write(more)


def _journal_link(w: World) -> None:
    p = w.exec_journal()
    p.symlink_to(p.rename(w.tmp / "journal"))


@pytest.mark.parametrize("case", HALF_DAY)
def test_a_half_day_that_was_armed_or_may_have_been_is_never_walked_past(w: World, case: str) -> None:
    """The 23rd passed. The 24th, a half day, is never scored: nobody judged what an arming of it did."""
    change, value = HALF_DAY[case]
    change(w)
    got = looked(w)
    assert (got["ok"], got["value"], got["of"]) == (False, value, "2026-12-24")
    for word in ("pass", "fail", value):
        assert approve(w, DAY, "2026-12-24", word).rc == 2 and not record(w).exists(), "there is no result to name"


@pytest.mark.parametrize("day", ["2026-12-22", "2026-12-28"])
def test_an_arming_of_another_day_says_nothing_of_the_half_day(w: World, day: str) -> None:
    w.exec_journal(_arm(day, until="16:00:00"))
    assert looked(w)["ok"] is True


def test_an_armed_half_day_is_told_in_plain_words(w: World) -> None:
    w.exec_journal(_arm())
    assert f"{DAY}: a half day that was armed has no score. Details" in w.night().telegram[0]


def test_after_a_half_day_the_system_left_alone_the_next_session_may_arm(tmp_path: Path) -> None:
    """The 23rd passed; the 24th, a half day, ended with no arming; Monday rests on the 23rd."""
    half = World(tmp_path / "half", day="2026-12-24", prev=LAST)
    green_night(half)
    half.night()
    assert half.outcome()["outcome"] == "did_not_arm" and half.calls("auto-arm-request") == 0
    nxt = World(tmp_path / "next")
    shutil.copytree(half.srv / "auto-arm", nxt.srv / "auto-arm")
    green_night(nxt)
    r = nxt.night()
    got = nxt.decision()["evidence"]["last_score_ok"]
    assert (got["value"], got["of"]) == ("pass", LAST), r.out
    assert nxt.outcome()["outcome"] == "armed_confirmed" and nxt.calls("auto-arm-request") == 1


def test_an_approval_on_the_disk_does_not_make_a_half_day_arm(tmp_path: Path) -> None:
    """A whole record, root's, for that very night and that very result: it turns its one item green and no other."""
    w = World(tmp_path, day="2026-12-24", prev=LAST)
    doc = {"schema": "quantdesk-infra/arm-approval@1", "night": "2026-12-24", "session": LAST, "verdict": "fail"}
    doc.update(result_sha256=sha(w.score(LAST, "fail")), approved_at=iso(epoch("2026-12-24", "08:00:00")))
    w.put(f"{APPROVALS}/2026-12-24.json", doc).chmod(0o600)
    record(w, "2026-12-24").parent.chmod(0o700)
    green_night(w)
    r = w.night()
    got = w.decision()
    assert got["evidence"]["last_score_ok"]["value"] == "approved", r.out
    assert reds(got) == ["session_today"] and got["evidence"]["session_today"]["value"] == "half_day"
    assert w.outcome()["outcome"] == "did_not_arm" and w.calls("auto-arm-request") == 0


@pytest.mark.parametrize("asked_on", ["2026-12-23", "2026-12-24"])
@pytest.mark.parametrize("named", [(), (LAST, "fail")], ids=["the-night-alone", "the-whole-command"])
def test_a_half_day_cannot_be_approved(tmp_path: Path, asked_on: str, named: tuple[str, ...]) -> None:
    w = World(tmp_path, day="2026-12-24", prev=LAST)
    w.score(LAST, "fail")
    w.env["STUB_CURL_ANSWER"] = calendar_answer(asked_on)
    r = approve(w, "2026-12-24", *named, day=asked_on)
    assert r.rc == 2 and "2026-12-24 is a half day" in r.out and "sudo qd-arm-after-score" not in r.out, r.out
    assert not (w.srv / APPROVALS).exists() and not log(w)


@pytest.mark.parametrize("night", [DAY, NEXT])
def test_nothing_is_approved_on_a_day_whose_own_row_is_bad(w: World, night: str) -> None:
    w.score(LAST, "fail")
    w.env.update(CAL_BAD["today-a-full-day-closing-at-1300"])
    r = approve(w, night, LAST, "fail", day=DAY)
    assert r.rc == 2 and "the market calendar cannot be read" in r.out, r.out
    assert not (w.srv / APPROVALS).exists() and not log(w)


@pytest.mark.parametrize("day", ["2026-12-27", "2026-12-25"])
@pytest.mark.parametrize("verdict", ["pass", "not_armed", "fail"])
def test_a_result_of_a_day_with_no_session_is_red_and_hides_nothing(w: World, day: str, verdict: str) -> None:
    """A Sunday and a holiday: research writes none there, so nobody knows what this file is."""
    w.score(LAST, "fail")
    w.score(day, verdict)
    got = looked(w)
    assert (got["ok"], got["value"], got["of"]) == (False, "unreadable", day)


def test_a_result_under_a_day_the_calendar_calls_no_full_session_is_judged_all_the_same(w: World) -> None:
    w.score("2026-12-24", "fail")
    assert looked(w)["of"] == "2026-12-24"


@pytest.mark.parametrize(("older", "value"), [(55, "fail"), (56, "never_scored")])
def test_sixty_sessions_are_looked_through_and_what_is_behind_them_is_never_green(
    w: World, older: int, value: str
) -> None:
    """The four days of the calendar's week, `older` more, then the fail: the 60th is read, the 61st is not."""
    for day in (LAST, "2026-12-22", "2026-12-21"):
        w.score(day, "not_armed")
    first = dt.date(2026, 12, 20)
    for n in range(older):
        w.score((first - dt.timedelta(days=n)).isoformat(), "not_armed")
    w.score((first - dt.timedelta(days=older)).isoformat(), "fail")
    got = looked(w)
    assert (got["ok"], got["value"]) == (False, value)


def test_a_result_of_today_says_nothing_of_the_sessions_before(w: World) -> None:
    w.score(DAY, "pass")
    w.score(LAST, "fail")
    got = looked(w)
    assert (got["value"], got["of"]) == ("fail", LAST)


def test_without_the_calendar_the_item_is_red_too(w: World) -> None:
    r = w.decide(STUB_CURL_ANSWER="{}\n503")
    got = w.decision()["evidence"]["last_score_ok"]
    assert r.rc == 3 and "last_score_ok" in reds(w.decision())
    assert (got["value"], got["from"]) == ("unreadable", "calendar")


def test_a_calendar_that_does_not_say_which_past_days_were_half_is_not_believed(w: World) -> None:
    body, code = calendar_answer(DAY).rsplit("\n", 1)
    doc = json.loads(body)
    next(s for s in doc["sessions"] if s["date"] == LAST)["half_day"] = "no"
    r = w.decide(STUB_CURL_ANSWER=f"{json.dumps(doc)}\n{code}")
    assert r.rc == 3 and reds(w.decision()) == ["last_score_ok"]
    assert w.decision()["evidence"]["last_score_ok"]["from"] == "calendar"


def test_a_calendar_that_begins_later_than_it_was_asked_moves_the_edge(w: World) -> None:
    """Only the days it covers can be seen to have had no session."""
    body, code = calendar_answer(DAY, [s for s in SESSIONS if s >= "2026-12-24"]).rsplit("\n", 1)
    doc = json.loads(body)
    doc["covers"]["start"] = "2026-12-24"
    w.env["STUB_CURL_ANSWER"] = f"{json.dumps(doc)}\n{code}"
    got = looked(w)
    assert (got["ok"], got["value"], got["of"]) == (False, "too_old", LAST)


# ---- the owner's approval of one night


def approve(w: World, *args: str, at: str = "08:00:00", day: str = DAY) -> Result:
    was = (w.stub / "clock").read_text()
    w.clock(at, day)
    r = w.run(APPROVE, *args, SUDO_USER="the-owner")
    (w.stub / "clock").write_text(was)
    return r


def record(w: World, night: str = DAY) -> Path:
    return w.srv / APPROVALS / f"{night}.json"


def log(w: World) -> list[dict[str, Any]]:
    p = w.srv / "deploy" / "deploys.jsonl"
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


@pytest.mark.parametrize("verdict", ["fail", "insufficient", "closed"])
def test_an_approval_by_name_turns_this_one_item_green_for_that_night(w: World, verdict: str) -> None:
    result = w.score(LAST, verdict)
    r = approve(w, DAY, LAST, verdict)
    assert r.rc == 0, r.out
    assert json.loads(record(w).read_text()) == {
        "schema": "quantdesk-infra/arm-approval@1",
        "night": DAY,
        "session": LAST,
        "verdict": verdict,
        "result_sha256": sha(result),
        "approved_at": iso(epoch(DAY, "08:00:00")),
    }
    assert stat.S_IMODE(record(w).stat().st_mode) == 0o600
    assert stat.S_IMODE(record(w).parent.stat().st_mode) == 0o700
    (line,) = log(w)
    assert (line["app"], line["action"], line["result"]) == ("auto-arm", "arm-after-score", "approved")
    assert (line["from"], line["to"], line["by"]) == (f"{LAST} {verdict}", DAY, "the-owner")
    assert sha(result) in line["note"]
    got = looked(w)
    assert (got["ok"], got["value"], got["verdict"], got["of"]) == (True, "approved", verdict, LAST)


def test_the_approval_itself_arms_nothing_and_starts_nothing(w: World) -> None:
    w.score(LAST, "fail")
    r = approve(w, DAY, LAST, "fail")
    assert r.rc == 0 and not (w.stub / "docker.log").exists() and not (w.stub / "systemctl.log").exists()
    assert not w.decisions.exists() and not w.marks.exists() and not r.telegram


def test_with_only_the_night_it_writes_nothing_and_says_what_to_read_first(w: World) -> None:
    result = w.score(LAST, "fail")
    r = approve(w, DAY)
    assert r.rc == 3 and not record(w).exists() and not log(w)
    assert str(result) in r.out and "Read that night first" in r.out
    assert f"sudo qd-arm-after-score {DAY} {LAST} fail" in r.out, "the whole command, to be typed after reading"


def test_every_other_red_item_stays_red_under_an_approval(w: World) -> None:
    w.score(LAST, "fail")
    assert approve(w, DAY, LAST, "fail").rc == 0
    RED["block"][2](w)
    assert w.decide().rc == 3 and reds(w.decision()) == ["no_reconcile_block"]


REFUSED_ASKS: dict[str, tuple[str, ...]] = {
    "none": (),
    "four": (DAY, LAST, "fail", "x"),
    "two": (DAY, LAST),
    "not-a-date": ("today", LAST, "fail"),
    "a-path": ("../../x", LAST, "fail"),
    "no-such-date": ("2026-02-30", LAST, "fail"),
    "another-session": (DAY, "2026-12-22", "fail"),
    "another-verdict": (DAY, LAST, "insufficient"),
    "a-pass-that-is-none": (DAY, LAST, "pass"),
    "yesterday": ("2026-12-24", "2026-12-23", "fail"),
    "no-session-that-day": ("2026-12-27", LAST, "fail"),
    "five-days-ahead": ("2027-01-02", LAST, "fail"),
}


@pytest.mark.parametrize("case", REFUSED_ASKS)
def test_an_approval_that_does_not_name_the_night_and_the_result_is_refused(w: World, case: str) -> None:
    w.score(LAST, "fail")
    r = approve(w, *REFUSED_ASKS[case])
    assert r.rc == 2 and not (w.srv / APPROVALS).exists() and not log(w), r.out


@pytest.mark.parametrize(
    ("night", "sessions", "why"),
    [
        ("2026-12-25", SESSIONS, "has no session on 2026-12-25"),
        ("2026-12-29", ["2026-12-23", "2026-12-24", "2026-12-29"], "to 4 days ahead"),
        ("2026-12-23", SESSIONS, "is not from today"),
        ("2026-12-28", SESSIONS, ""),
    ],
)
def test_only_a_session_at_most_four_days_ahead_can_be_approved(
    w: World, night: str, sessions: list[str], why: str
) -> None:
    """On the 24th, with every session before the night scored, so that nothing else refuses it."""
    w.score(LAST, "fail")
    w.env["STUB_CURL_ANSWER"] = calendar_answer("2026-12-24", sessions)
    r = approve(w, night, LAST, "fail", at="12:00:00", day="2026-12-24")
    assert (r.rc == 0, record(w, night).exists()) == (why == "", why == "") and why in r.out, r.out


@pytest.mark.parametrize("case", ["pass", "not-scored", "never-scored", "unreadable", "no-calendar"])
def test_nothing_to_approve_or_nothing_to_name_is_refused(w: World, case: str) -> None:
    env = {}
    if case == "not-scored":
        (w.srv / SCORES / f"{LAST}.json").rename(w.srv / SCORES / "2026-12-22.json")
    if case == "never-scored":
        (w.srv / SCORES / f"{LAST}.json").unlink()
    if case == "unreadable":
        w.put(f"{SCORES}/{LAST}.json", "{")
    if case == "no-calendar":
        w.score(LAST, "fail")
        env = {"STUB_CURL_ANSWER": "{}\n503"}
    w.clock("08:00:00")
    for word in ("pass", "fail", "not_scored", "never_scored", "unreadable"):
        r = w.run(APPROVE, DAY, LAST, word, **env)
        assert r.rc == 2 and not (w.srv / APPROVALS).exists() and not log(w), r.out


def test_a_session_still_to_be_scored_is_not_approved_away(w: World) -> None:
    """On Monday, for Tuesday: Monday has no result yet, so there is nothing that night rests on."""
    w.score(LAST, "fail")
    r = approve(w, NEXT, LAST, "fail")
    assert r.rc == 2 and not record(w, NEXT).exists() and "no score yet" in r.out


@pytest.mark.parametrize(("at", "ok"), [("09:39:59", True), ("09:40:00", False), ("17:00:00", False)])
def test_for_tonight_it_must_come_before_the_first_look(w: World, at: str, ok: bool) -> None:
    w.score(LAST, "fail")
    assert (approve(w, DAY, LAST, "fail", at=at).rc == 0) is ok
    assert record(w).exists() is ok


def test_a_decision_already_made_by_hand_is_final_and_the_command_says_so(w: World) -> None:
    w.score(LAST, "fail")
    w.clock("08:00:00")
    w.health()
    w.decide()
    r = approve(w, DAY, LAST, "fail", at="08:30:00")
    assert r.rc == 2 and "final" in r.out and not record(w).exists()


def test_a_pass_that_is_too_old_can_be_approved_by_its_own_word(w: World) -> None:
    for day in (LAST, "2026-12-22", "2026-12-21"):
        w.score(day, "not_armed")
    w.score("2026-12-17", "pass")
    assert approve(w, DAY, "2026-12-17", "pass").rc == 0
    assert looked(w)["value"] == "approved"


def test_an_approval_counts_for_its_own_night_only(w: World) -> None:
    """Tuesday's look at Monday's approval: nothing, also when nothing was armed in between."""
    w.score(LAST, "fail")
    assert approve(w, DAY, LAST, "fail").rc == 0
    nxt = World(w.tmp / "next", day=NEXT, prev=DAY)
    nxt.score(LAST, "fail")
    nxt.score(DAY, "not_armed")
    (nxt.srv / "auto-arm").mkdir()
    (nxt.srv / APPROVALS).mkdir(mode=0o700)
    for name in (DAY, NEXT):  # under its own name, and moved to the next night's
        (nxt.srv / APPROVALS / f"{name}.json").write_bytes(record(w).read_bytes())
        (nxt.srv / APPROVALS / f"{name}.json").chmod(0o600)
    got = looked(nxt)
    assert (got["ok"], got["value"], got["from"]) == (False, "fail", "approval_void")


def test_a_result_written_after_the_approval_ends_it(w: World) -> None:
    w.score("2026-12-22", "fail")
    w.score(LAST, "not_armed")
    assert approve(w, DAY, "2026-12-22", "fail").rc == 0
    w.score(LAST, "fail")  # another session's result is the one the night rests on now
    assert (looked(w)["value"], looked(w)["ok"]) == ("fail", False)


def test_a_result_that_is_no_longer_the_one_approved_ends_it(w: World) -> None:
    w.score(LAST, "fail")
    assert approve(w, DAY, LAST, "fail").rc == 0
    w.score(LAST, "fail", notes=["another"])
    assert (looked(w)["ok"], looked(w)["from"]) == (False, "approval_void")


def test_a_result_that_cannot_be_read_is_not_approved_by_a_record_that_names_nothing(w: World) -> None:
    """Root's own record, whole but for an empty verdict and no hash, for a session with no readable result."""
    w.score(LAST, "fail")
    assert approve(w, DAY, LAST, "fail").rc == 0
    _rec(verdict="", result_sha256="-")(w)
    w.put(f"{SCORES}/{LAST}.json", "{")
    assert (looked(w)["ok"], looked(w)["value"]) == (False, "unreadable")


def _rec(**over: Any) -> Any:
    def go(w: World) -> None:
        p = record(w)
        p.write_text(json.dumps({**json.loads(p.read_text()), **over}))

    return go


def _rec_link(w: World) -> None:
    real = record(w).rename(w.tmp / "approval")
    record(w).symlink_to(real)


def _rec_folder_link(w: World) -> None:
    real = (w.srv / APPROVALS).rename(w.tmp / "approvals")
    (w.srv / APPROVALS).symlink_to(real)


BAD_RECORDS: dict[str, Any] = {
    "empty": lambda w: record(w).write_text(""),
    "not-json": lambda w: record(w).write_text("{"),
    "two-documents": lambda w: record(w).write_text(record(w).read_text() * 2),
    "another-schema": _rec(schema="quantdesk-infra/arm-approval@2"),
    "another-night": _rec(night=NEXT),
    "another-session": _rec(session="2026-12-22"),
    "another-verdict": _rec(verdict="insufficient"),
    "another-hash": _rec(result_sha256="0" * 64),
    "no-hash": _rec(result_sha256=None),
    "no-time": _rec(approved_at=None),
    "from-the-future": _rec(approved_at=iso(epoch(DAY, "09:41:00"))),
    "five-days-old": _rec(approved_at=iso(epoch("2026-12-23", "23:59:59"))),
    "a-link": _rec_link,
    "its-folder-a-link": _rec_folder_link,
    "written-by-others": lambda w: record(w).chmod(0o666),
    "written-by-its-group": lambda w: record(w).chmod(0o620),
    "folder-open-to-others": lambda w: record(w).parent.chmod(0o777),
    "not-roots": lambda w: (w.stub / f"owner.{DAY}.json").write_text("10040"),
    "folder-not-roots": lambda w: (w.stub / "owner.approvals").write_text("10040"),
}


@pytest.mark.parametrize("case", BAD_RECORDS)
def test_an_approval_that_is_stale_unreadable_or_not_roots_turns_nothing_green(w: World, case: str) -> None:
    w.score(LAST, "fail")
    assert approve(w, DAY, LAST, "fail").rc == 0 and looked(w)["ok"] is True
    BAD_RECORDS[case](w)
    got = looked(w)
    assert (got["ok"], got["value"], got["from"]) == (False, "fail", "approval_void")


def test_four_days_before_is_not_stale(w: World) -> None:
    w.score(LAST, "fail")
    assert approve(w, DAY, LAST, "fail").rc == 0
    _rec(approved_at=iso(epoch("2026-12-24", "00:00:01")))(w)
    assert looked(w)["ok"] is True


@pytest.mark.parametrize("value", ["not_scored", "unreadable", "never_scored"])
def test_an_approval_never_covers_a_session_without_a_readable_result(w: World, value: str) -> None:
    w.score(LAST, "fail")
    assert approve(w, DAY, LAST, "fail").rc == 0
    p = w.srv / SCORES / f"{LAST}.json"
    if value == "not_scored":
        p.rename(w.srv / SCORES / "2026-12-22.json")
    elif value == "unreadable":
        p.write_text("{")
    else:
        p.unlink()
    got = looked(w)
    assert (got["ok"], got["value"]) == (False, value)


def test_asked_twice_the_record_stays_as_it_was_first_made(w: World) -> None:
    w.score(LAST, "fail")
    assert approve(w, DAY, LAST, "fail").rc == 0
    first = record(w).read_text()
    r = approve(w, DAY, LAST, "fail", at="09:00:00")
    assert r.rc == 0 and "already approved" in r.out and record(w).read_text() == first and len(log(w)) == 1


def test_an_approval_that_no_longer_counts_can_be_given_again(w: World) -> None:
    w.score(LAST, "fail")
    assert approve(w, DAY, LAST, "fail").rc == 0
    w.score(LAST, "insufficient")
    assert approve(w, DAY, LAST, "insufficient").rc == 0 and looked(w)["value"] == "approved" and len(log(w)) == 2


def test_an_approval_that_cannot_be_logged_is_not_given(w: World) -> None:
    w.score(LAST, "fail")
    w.put("deploy", "not a folder")
    assert approve(w, DAY, LAST, "fail").rc == 2 and not record(w).exists()


def test_a_folder_for_the_records_that_is_a_link_is_refused(w: World) -> None:
    w.score(LAST, "fail")
    (w.srv / "auto-arm").mkdir()
    (w.tmp / "elsewhere").mkdir()
    (w.srv / APPROVALS).symlink_to(w.tmp / "elsewhere")
    assert approve(w, DAY, LAST, "fail").rc == 2 and not list((w.tmp / "elsewhere").iterdir())


def test_it_can_be_given_on_a_day_without_a_session_for_the_next_one(tmp_path: Path) -> None:
    w = World(tmp_path, day="2027-01-04", prev="2026-12-31")
    w.score("2026-12-31", "fail")
    w.env["STUB_CURL_ANSWER"] = calendar_answer(CLOSED)
    r = approve(w, "2027-01-04", "2026-12-31", "fail", at="12:00:00", day=CLOSED)
    assert r.rc == 0, r.out
    w.env["STUB_CURL_ANSWER"] = calendar_answer("2027-01-04")
    assert looked(w)["value"] == "approved"


# ---- the night: what the owner is told


TOLD: dict[str, tuple[Any, str]] = {
    "fail": (_over("fail"), "the last armed session's score was FAIL"),
    "insufficient": (_over("insufficient"), "the last armed session's score was INSUFFICIENT"),
    "closed": (_over("closed"), "the last session has a closing report in place of a score"),
    "not-scored": (
        lambda w: (w.srv / SCORES / f"{LAST}.json").rename(w.srv / SCORES / "2026-12-22.json"),
        "a full session has no score yet",
    ),
    "never-scored": (
        lambda w: (w.srv / SCORES / f"{LAST}.json").unlink(),
        "no armed session has ever been scored",
    ),
    "unreadable": (_raw("{"), "the last session's score is not readable"),
}


@pytest.mark.parametrize("case", TOLD)
def test_a_red_night_says_why_in_plain_words_and_requests_nothing(w: World, case: str) -> None:
    change, words = TOLD[case]
    green_night(w)
    change(w)
    r = w.night()
    assert w.outcome()["outcome"] == "did_not_arm" and w.outcome()["reasons"] == ["last_score_ok"]
    assert w.calls("auto-arm-request") == 0 and len(r.telegram) == 1
    assert r.telegram[0].startswith(DID_NOT_ARM) and f"{DAY}: {words}. Details" in r.telegram[0]


def test_a_pass_that_is_too_old_is_told_as_that(w: World) -> None:
    for day in (LAST, "2026-12-22", "2026-12-21"):
        w.score(day, "not_armed")
    w.score("2026-12-17", "pass")
    assert f"{DAY}: the last armed session's score is over a week old. Details" in w.night().telegram[0]


def test_a_void_approval_is_told_beside_the_score(w: World) -> None:
    w.score(LAST, "fail")
    approve(w, DAY, LAST, "fail")
    record(w).write_text("{")
    told = w.night().telegram[0]
    assert "the last armed session's score was FAIL (the approval on the server does not count for tonight)" in told


def test_a_night_that_armed_is_told_once_quietly_after_everything_else(w: World) -> None:
    green_night(w)
    r = w.night()
    assert w.outcome()["outcome"] == "armed_confirmed" and (r.rc, r.ok, r.fail) == (0, 1, 0)
    (told,) = r.telegram
    assert told.startswith(f"{ARMED_TOLD}{DAY}: armed by itself, under your standing yes.")
    assert "The last armed session's score was PASS." in told and "silent=true" in told and not r.pushover
    assert r.hosts == ["hc-ping.com", "api.telegram.org"], "after the ping"
    assert (w.marks / f"{DAY}.armed-message").read_text() == "accepted\n"


def test_a_night_armed_on_an_approval_says_so(w: World) -> None:
    w.score(LAST, "fail")
    approve(w, DAY, LAST, "fail")
    green_night(w)
    (told,) = w.night().telegram
    assert "The last armed session's score was FAIL; you approved this night by name." in told


def test_a_yes_withdrawn_after_the_take_is_in_the_message(w: World) -> None:
    green_night(w)
    w.state("late", night=ARMED, outcome="taken", granted=False, granted_at=None, switch=OFF)
    (told,) = w.night().telegram
    assert "the standing yes was withdrawn: tonight still runs, later nights do not" in told


@pytest.mark.parametrize("answer", ['{"ok":false}', ""])
def test_a_message_telegram_did_not_take_changes_nothing_of_the_night(w: World, answer: str) -> None:
    green_night(w)
    r = w.night(STUB_TG_ANSWER=answer, STUB_CURL_EXIT="0")
    assert w.outcome()["outcome"] == "armed_confirmed" and w.outcome()["confirmed"] is True
    assert (r.rc, r.ok, r.fail) == (0, 1, 0) and w.confirm_path.exists()


def test_the_message_is_never_sent_twice(w: World) -> None:
    green_night(w)
    w.night()
    (w.marks / f"{DAY}.outcome").unlink()  # as a run that was killed right before it was written leaves it
    r = w.night()
    assert w.outcome()["outcome"] == "armed_confirmed" and r.rc == 0 and len(r.telegram) == 1


def test_a_mark_that_cannot_be_written_sends_nothing_and_changes_nothing(w: World) -> None:
    green_night(w)
    w.marks.mkdir(parents=True, mode=0o700)
    (w.marks / f"{DAY}.armed-message").symlink_to(w.tmp / "nowhere" / "x")
    r = w.night()
    assert not r.telegram and r.rc == 0 and w.outcome()["outcome"] == "armed_confirmed"


def test_a_night_told_as_armed_that_turns_out_otherwise_is_still_told(w: World) -> None:
    """The outcome file is lost after the message left, and what is found then is another outcome. The mark of "armed"
    never stands for that message: he would go on believing the first, and the night would end as a success."""
    green_night(w)
    assert told_armed(w.night())
    (w.marks / f"{DAY}.outcome").unlink()
    green_night(w, late={"attempted": True, "judged": True})
    r = w.night()
    assert w.outcome()["outcome"] != "armed_confirmed", r.out
    assert len(r.telegram) == 2 and not r.telegram[1].startswith(ARMED_TOLD) and "NOTICE" in r.telegram[1], r.telegram


def test_nothing_is_told_as_armed_on_any_other_outcome(w: World) -> None:
    green_night(w, late={"attempted": True, "judged": True})
    r = w.night()
    assert w.outcome()["outcome"] == "did_not_arm" and len(r.telegram) == 1 and r.telegram[0].startswith(DID_NOT_ARM)


# ---- what ships


def test_the_path_is_the_one_the_evening_command_writes() -> None:
    text = (ROOT / "bin" / "qd-rehearsal").read_text()
    assert (
        'result="$data/reports/armed/options_clone/$day.json"' in text and 'data="$QD_ROOT/research/research"' in text
    )
    lib = (ROOT / "bin" / "qd-lib.sh").read_text()
    assert f'QD_ARM_SCORES="$QD_ROOT/{SCORES}"' in lib and "last_score_ok" in ITEMS


def test_the_runbook_tells_a_person_to_read_the_night_before_the_command() -> None:
    text = (ROOT / "docs" / "runbooks" / "auto-arm.md").read_text()
    part = text[text.index("## After a night that did not pass") :]
    assert part.index("Read that night") < part.index("sudo qd-arm-after-score")


def test_no_unit_or_job_or_other_helper_starts_the_approval() -> None:
    for d in ("systemd", "jobs", "compose", "bin"):
        for p in (ROOT / d).rglob("*"):
            if p.is_file() and p.name != APPROVE and "__pycache__" not in p.parts:
                code = [x for x in p.read_text().splitlines() if not x.lstrip().startswith("#")]
                assert not any(APPROVE in x for x in code), p
