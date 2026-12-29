"""10. New since the second run, a test each: a Stop whose file cannot be written, an attempt on record that cannot be
read or lies ahead, two runs of the host's script at once, a confirmation that lands late, and the night after a night
that did not arm. The tests that need the host's real script are named `test_host_...`."""

from __future__ import annotations

import datetime as dt
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from quantdesk_core.clock import ET

from joined_tests import steps as s
from joined_tests.harness import ITEMS, LOCK, REF, Joined, NamedLimit
from joined_tests.test_7_never import STAGES, reach
from joined_tests.test_8_host import told
from joined_tests.test_b_final import host_kill_and_clear
from quantdesk_execution.auto_arm import marker as marker_file
from tests.unit.test_standing_wrong_edits import write

needs_host = pytest.mark.skipif(not os.environ.get("JOIN_INFRA"), reason="no infra folder was given to run.py")


@pytest.fixture
def host(join: Callable[..., Joined], tmp_path: Path) -> Any:
    from joined_tests.host import HostNight

    h = HostNight(join, tmp_path)
    h.granted()
    return h


# ---- a Stop whose file cannot be written --------------------------------------------------------------------------------
def said_so(j: Joined, r: Any, *, armed: bool = True) -> None:
    want = ["KILL_WRITE_FAILED", "NO_KILL_IN_FORCE", "STANDING_YES_ENDED", *(["ARMING_ENDED"] if armed else [])]
    assert r.status_code == 500 and r.json()["codes"] == want, r.text
    (row,) = j.rows("disarm")
    assert row["cause"] == "KILL_WRITE_FAILED" and j.rows("kill") == []


@pytest.mark.parametrize("stage", STAGES)
def test_a_stop_that_cannot_be_written_disarms_and_the_order_service_hears_it(j: Joined, stage: str) -> None:
    """There is no kill file, so the order service can only hear it from the api: at its next poll."""
    reach(j, stage)
    said_so(j, s.stop_not_written(j))
    j.tick()
    rec = j.see("the next poll", probe=True)
    s.off(rec)
    assert rec["api"]["granted"] is False and rec["api"]["switch"] == "off" and rec["api"]["kill"] is None, rec["api"]
    j.walk(j.xs_at(16, 0, 10), step=600)
    j.next_day()
    j.decide()
    j.walk(j.xs_at(9, 48))
    ask = j.request()
    assert ask.result == "refused" and "GRANT_STOPPED" in ask.codes, ask  # no later night runs without a new yes
    j.tick()
    s.did_not_arm(s.ten(j, "the next day, 10:00"), attempted=True)


def test_a_stop_whose_file_is_there_and_was_not_synced(j: Joined) -> None:
    """Both sides see the kill, and the api disarms as well."""
    s.confirmed(j)
    r = s.stop_not_synced(j)
    assert r.status_code == 500, r.text
    assert r.json()["codes"] == ["KILL_WRITE_FAILED", "KILL_3_IN_FORCE", "STANDING_YES_ENDED", "ARMING_ENDED"], r.text
    j.tick()
    rec = j.see("the next poll", probe=True)
    s.off(rec)
    assert rec["api"]["kill"] == 3 and rec["api"]["granted"] is False and rec["xs"]["marker"] is not None, rec


@needs_host
def test_host_a_stop_that_cannot_be_written(host: Any) -> None:
    host.j.morning(9, 40)
    said: list[Any] = []
    host.at(9, 55, 0, lambda: said.append(s.stop_not_written(host.j)), "a Stop that cannot be written")
    host.night()
    said_so(host.j, said[0])
    doc = host.outcome()
    assert doc["outcome"] == "did_not_arm" and doc["reasons"] == ["let_go"], doc
    assert len(host.result.telegram) == 1 and host.result.telegram[0].count("let go") == 1, host.result.telegram
    s.off(host.j.see("after the script ended", probe=True))


# ---- an attempt on record that cannot be read, or that lies ahead -------------------------------------------------------
# RULE CHANGED (the host's 0ec6ec4 for one dated for a later day, its fa75ec4 for one that cannot be read): it is told as
# that alone, with what the owner does, and without the reason and the codes, which said the contrary beside it. The codes
# stay in the outcome file. (Before: both messages had their code and "until a new yes is given".)
SPOILT = {
    "ATTEMPT_UNREADABLE": ({"ny_date": None}, ": an arm request on record cannot be read, so tonight is not armed. Give a new yes in the app"),
    "ATTEMPT_AHEAD": ({"ny_date": "2026-12-24"}, ": an arm request dated for a later day is on record, so tonight is not armed. "
                      "See that the server's clock is right, then give a new yes in the app"),
}  # fmt: skip


@needs_host
@pytest.mark.parametrize("code", SPOILT)
def test_host_a_spoilt_attempt_shuts_the_night_until_a_new_yes(host: Any, code: str) -> None:
    """INVENTED ROW: the api itself writes no such attempt; it is put into its audit chain, after the owner's yes."""
    row, words = SPOILT[code]
    j = host.j
    write(j.w, "auto_attempt", row, "auto.standing", REF)
    j.morning(9, 40)
    host.night()
    doc = host.outcome()
    asks = [a for a in host.asked if a["verb"] == "request"]
    host.j.notes["asked"] = asks
    assert doc["outcome"] == "did_not_arm", doc
    (told,) = host.result.telegram
    assert words in told and "ATTEMPT" not in told, (told, doc)
    assert code in doc["request_codes"] and [a["said"][-1]["status"] for a in asks] == [409], (doc, asks)
    end = j.see("after the script ended", probe=True)
    s.off(end)
    assert j.rows("arm") == [] and j.posts(s.TAKE) == []
    # the owner's new yes, that evening: the next night runs
    j.walk(j.xs_at(17, 0), step=600)
    host.granted()
    host.next_day()
    host.night()
    assert host.outcome()["outcome"] == "armed_confirmed", host.outcome()
    s.on(j.see("the next night, after the script ended", probe=True))


@pytest.mark.parametrize("code", SPOILT)
def test_a_spoilt_attempt_without_a_new_yes_the_next_night_is_shut_too(j: Joined, code: str) -> None:
    """And nobody arms by accident: the same yes stands, every night is refused with the same code."""
    s.granted(j)
    write(j.w, "auto_attempt", SPOILT[code][0], "auto.standing", REF)
    s.to_window(j)
    for night in ("the first night", "the second night"):
        ask = j.request()
        assert (ask.result, ask.status) == ("refused", 409) and code in ask.codes, (night, ask)
        j.tick()
        s.off(s.ten(j, night))
        if night == "the first night":
            j.walk(j.xs_at(16, 0, 10), step=600)
            j.next_day()
            j.decide()
            j.walk(j.xs_at(9, 48))
    assert j.rows("arm") == []


# ---- two runs of the host's script at once ------------------------------------------------------------------------------
GAVE_WAY = "another run holds the night's lock: nothing is done here"


def one_night(h: Any) -> None:
    """One request, one arming, one take, one confirmation, one ping, no message."""
    assert [a["verb"] for a in h.asked].count("request") == 1, h.asked
    assert len(h.j.posts("/control/auto_arm")) == 1 and len(h.j.rows("arm")) == 1
    assert h.outcome()["outcome"] == "armed_confirmed", h.outcome()
    assert (['automatic arming: armed |' in x for x in h.result.telegram], h.result.ok, h.result.fail) == ([True] if LOCK else [], 1, 0), h.result.telegram
    s.on(h.j.see("after both runs ended", probe=True))


@needs_host
def test_host_two_runs_started_together(host: Any) -> None:
    host.j.morning(9, 40)
    host.night(at_once=2)
    logs = [f.read_text() for _, f in host.runs]
    assert sorted(GAVE_WAY in x for x in logs) == [False, True], logs
    assert [p.returncode for p, _ in host.runs] == [0, 0]
    one_night(host)


@needs_host
@pytest.mark.parametrize("args", [(), ("stopped",)], ids=["a_second_night", "its_own_stopped"])
@pytest.mark.parametrize("at", [(9, 43, 0), (9, 48, 20), (9, 59, 10)], ids=["it_waits", "it_confirms", "it_waits_for_the_outcome"])
def test_host_a_second_run_while_the_first_is_at_work(host: Any, at: tuple[int, int, int], args: tuple[str, ...]) -> None:
    host.j.morning(9, 40)
    host.at(*at, lambda: host.start_and_wait(*args), "a second run")
    host.night()
    (second, log) = host.runs[1]
    assert second.returncode == 0 and GAVE_WAY in log.read_text(), log.read_text()
    one_night(host)


@needs_host
@pytest.mark.parametrize("at", [(9, 43, 0), (9, 48, 20), (9, 59, 10)], ids=["before_the_request", "before_the_confirmation", "after_it"])
def test_host_a_run_that_is_killed_and_started_again(host: Any, at: tuple[int, int, int]) -> None:
    """The lock goes with the process: the next run goes on, and never asks twice."""
    host.j.morning(9, 40)
    host.at(*at, host.crash_and_start, "the run is killed and started again")
    host.night()
    assert [p.returncode for p, _ in host.runs] == [-9, 0], [f.read_text() for _, f in host.runs]
    one_night(host)


# ---- a confirmation that lands late --------------------------------------------------------------------------------------
@pytest.mark.parametrize("seen", [(9, 58, 58), (9, 59, 0), (9, 59, 20)], ids=["seen_095858", "seen_095900", "seen_095920"])
def test_a_confirmation_counts_by_when_it_is_first_seen(j: Joined, seen: tuple[int, int, int]) -> None:
    """The file is written with 09:58:30 in it, and lands in the folder two seconds before the poll that first sees it."""
    s.taken(j)
    j.walk(j.xs_at(9, 58, 30), step=2)
    ts = j.host_clock.t.isoformat()
    at = j.xs_at(*seen)
    j.walk(at - dt.timedelta(seconds=2), step=2)
    j.confirm(blind=True, ts=ts)
    j.tick()
    rec = j.see(f"{at:%H:%M:%S} the poll that sees it")
    in_time = at < j.xs_at(9, 59)
    assert rec["xs"]["armed"] is in_time, rec["xs"]
    j.walk(j.xs_at(10, 0), step=2)
    end = j.see("10:00", probe=True)
    if in_time:
        s.on(end)
    else:
        s.off(end)
        assert end["xs"]["marker"] is None and end["api"]["granted"] is True, "no stop: later nights go on"


def noted_at_the_last_moment(h: Any) -> None:
    """The api takes no report until 09:58, so the host's last look, 09:58:05, is the first that says `taken`."""
    h.j.morning(9, 40)
    h.at(9, 48, 4, lambda: h.j.faults.append(s.lose("POST", s.TAKE)), "the take report is lost from here")
    h.at(9, 57, 0, h.j.faults.clear, "the wire is whole again")


def between(h: Any, a: tuple[int, int], b: tuple[int, int]) -> bool:
    now = h.j.xs_clock.t
    return h.j.xs_at(9, *a) <= now < h.j.xs_at(9, *b)


@needs_host
@pytest.mark.parametrize("slow", ["to_start", "to_end"])
def test_host_the_answer_that_would_confirm_comes_after_0959(host: Any, slow: str) -> None:
    """The container of the last look, 09:58:05, takes 56 s. To start: the api is asked at 09:59:01, when the order service
    has let the arming go, and says so. To end: the api said `taken` in time, and the host hears it at 09:59:01."""
    noted_at_the_last_moment(host)

    def secs(verb: str) -> float:
        return 56.0 if verb == "state" and between(host, (58, 0), (59, 0)) else 0.0

    setattr(host, "start_s" if slow == "to_start" else "end_s", secs)
    host.night()
    late(host, *(("not_taken", "not taken by 09:59") if slow == "to_start" else ()))


def late(h: Any, reason: str = "confirm_too_late", words: str = "taken, but too late to confirm") -> None:
    assert h.confirmation() == {}, "no confirmation is left in the folder"
    doc = h.outcome()
    assert (doc["outcome"], doc["reasons"], doc["confirmed"]) == ("did_not_arm", [reason], False), doc
    (told,) = h.result.telegram
    assert words in told, told
    end = h.j.see("after the script ended", probe=True)
    s.off(end)
    assert end["api"]["granted"] is True and end["xs"]["marker"] is None, end


def stall(h: Any, when: str, seconds: int) -> None:
    from joined_tests.host import MV

    (h.w.bin / "mv").write_text(MV)
    (h.w.bin / "mv").chmod(0o755)
    (h.w.stub / "stall-mv").write_text(f"{when} {seconds}\n")


@needs_host
def test_host_stalls_before_the_confirmation_is_in_place(host: Any) -> None:
    """It lands at 09:59:05: the order service let the arming go at 09:59:00, and the host takes the file away."""
    noted_at_the_last_moment(host)
    stall(host, "before", 60)
    host.night()
    late(host)


@needs_host
def test_host_stalls_right_after_the_confirmation_is_in_place(host: Any) -> None:
    """It lands at 09:58:05 and the order service sees it in time; the host looks at its clock again at 09:59:05, calls it
    late and takes it away. The night is in force on a confirmation the host no longer stands by. What must hold: both
    halves agree, and the host claims neither an armed night nor one that did not arm."""
    noted_at_the_last_moment(host)
    stall(host, "after", 60)
    host.night()
    end = host.j.see("after the script ended", probe=True)
    doc = host.outcome()
    host.j.notes["what the host says"] = [doc, host.result.telegram]
    assert end["agree"], (end["api"], end["xs"])
    if end["xs"]["armed"]:
        assert (doc["outcome"], doc["reasons"]) == ("not_established", ["not_confirmed"]), doc
        assert end["xs"]["entry"] == {"status": "refused", "codes": ["AUTO_UNCONFIRMED"]}, end["xs"]  # nothing trades
        host.j.walk(host.j.xs_at(15, 59), step=300)
        later = host.j.see("15:59", probe=True)
        host.j.notes["15:59"] = [later["xs"]["armed"], later["api"]["armed"], later["xs"]["entry"]]
        assert later["agree"] and later["xs"]["entry"]["status"] == "refused", later
    else:
        assert doc["outcome"] == "did_not_arm", doc
    assert len(host.result.telegram) == 1


@needs_host
def test_host_stalls_until_the_answer_it_would_confirm_on_is_old(host: Any) -> None:
    """The rule: the api's answer must still be at most 60 s old when the confirmation is written. The host asks at
    09:48:35, is told `taken`, and stands still for 61 s with the file half made, long before 09:59. It writes no
    confirmation, the order service lets the arming go at 09:59, and the owner is told why."""
    s.newer("confirm_answer_old" in (host.infra.ROOT / "bin" / "qd-auto-arm").read_text(), "limit on the age of the answer it confirms on")
    (host.w.bin / "chmod").write_text(
        '#!/usr/bin/env bash\n/bin/chmod "$@"; rc=$?\n[[ "$*" == *.confirm.json.tmp ]] && sleep 61\nexit "$rc"\n')  # fmt: skip
    (host.w.bin / "chmod").chmod(0o755)
    host.j.morning(9, 40)
    host.night()
    late(host, "confirm_answer_old", "taken, but the control service's answer was too old to confirm on")


# ---- the night after a night that did not arm --------------------------------------------------------------------------
def red(j: Joined) -> None:
    j.decide(green=False, red=["disk_ok"], items={**dict.fromkeys(ITEMS, True), "disk_ok": "low"})
    assert j.request().result == "refused"


def no_decision(j: Joined) -> None:
    assert j.request().result == "no_decision"


def no_request(j: Joined) -> None:
    j.decide()


def nobody_polls(j: Joined) -> None:
    j.decide()
    assert j.request().result == "requested"
    j.jump(j.xs_at(10, 0, 5))


def not_noted(j: Joined) -> None:
    j.decide()
    j.faults.append(s.lose("POST", s.TAKE))
    assert j.request().result == "requested"


def not_confirmed(j: Joined) -> None:
    j.decide()
    assert j.request().result == "requested"
    j.walk(j.xs_at(9, 59, 10), step=2)


@pytest.mark.parametrize("why", [red, no_decision, no_request, nobody_polls, not_noted, not_confirmed], ids=lambda f: f.__name__)
def test_the_night_after_a_night_that_did_not_arm(j: Joined, why: Callable[[Joined], None]) -> None:
    """The same yes stands: nothing of the first night keeps the second from arming, and the second is still the first
    automatic night (one contract, one entry)."""
    s.granted(j)
    j.morning(9, 40)
    j.walk(j.xs_at(9, 48))
    why(j)
    j.walk(max(j.xs_at(10, 0, 10), j.xs_clock.t), step=2)
    j.faults.clear()
    first = j.see("the first night, 10:00:10", probe=True)
    s.off(first)
    assert first["api"]["outcome"] == "did_not_arm" and first["api"]["granted"] is True, first["api"]
    assert first["xs"]["marker"] is None, first["xs"]
    j.walk(j.xs_at(16, 0, 10), step=600)
    j.next_day()
    j.decide()
    j.walk(j.xs_at(9, 48))
    ask = j.request()
    assert ask.result == "requested", ask
    end = s.ten(j, "the second night, 10:00")
    s.on(end)
    assert end["xs"]["entry"]["qty"] == 1, end["xs"]
    _doc, again = j.enter(qty=1)
    assert again.status == "refused" and "AUTO_FIRST_NIGHT_ONE_ENTRY" in again.codes, again.codes


@needs_host
@pytest.mark.parametrize("why", ["red", "not_taken"])
def test_host_the_night_after_a_night_that_did_not_arm(host: Any, why: str) -> None:
    j = host.j
    j.morning(9, 40)
    if why == "red":
        host.w.env["STUB_DF"] = f"{1 * 1048576} {100 * 1048576}"
    else:
        host.at(9, 48, 4, lambda: setattr(host, "down", True), "the order service goes down")
    host.night()
    first = host.outcome()
    assert first["outcome"] == "did_not_arm" and len(host.result.telegram) == 1, first
    host.down = False
    host.w.env["STUB_DF"] = f"{50 * 1048576} {100 * 1048576}"
    j.notes["the first night"] = first
    j.walk(max(j.xs_at(16, 0, 10), j.xs_clock.t), step=600)
    host.next_day()
    host.night()
    second = host.outcome()
    assert second["outcome"] == "armed_confirmed" and second["ny_date"] == "2026-12-02", (second, host.decision())
    assert len(host.result.telegram) == (2 if LOCK else 1), host.result.telegram  # with the score lock an armed night says so, once
    s.on(j.see(f"{j.xs_clock.t.astimezone(ET):%a %H:%M:%S} the second night, after the script ended", probe=True))


# ---- the first yes ever, and all of it while no order service runs ----------------------------------------------------
def stop_and_clear(j: Joined) -> None:
    """Both at the api, 30 s apart: a row each."""
    assert j.owner_kill().status_code == 200
    j.jump(j.xs_clock.t + dt.timedelta(seconds=30))
    assert j.owner_kill_clear().status_code == 200


def first_yes_ever(h: Any, *acts: Callable[[], object]) -> dict[str, Any]:
    """The order service has polled, has never read a yes, and goes down. `acts` follow 40 s apart. It is started again at
    09:00 of the session day. Returns what the api then says of the yes and the switch."""
    j = h.j
    assert j.rows("standing_grant") == [] and marker_file.known(j.r.data).granted_at is None, "a yes was read before"
    for act in acts:
        j.jump(j.xs_clock.t + dt.timedelta(seconds=40))
        act()
    assert marker_file.known(j.r.data).granted_at is None, "HARNESS: the order service was not down"
    j.jump(j.xs_at(9, 0))
    j.restart_xs()
    j.tick()
    j.tick()
    auto: dict[str, Any] = j.api_state()["auto"]
    j.notes["09:00, the order service is back"] = {
        "granted": auto["granted"], "switch": auto["switch"], "marker": marker_file.read(j.r.data).present}  # fmt: skip
    return auto


@needs_host
@pytest.mark.parametrize("where", ["at_the_api", "on_the_host"])
def test_host_the_first_yes_ever_ended_while_the_order_service_is_down(join: Callable[..., Joined], tmp_path: Path, where: str) -> None:
    """The first yes ever, then a kill set and cleared. The order service has no yes on file, so at its start it cannot tell
    that the kill folder changed after one, and it leaves no marker of that (its rule: not known, nothing is said). What
    ends the yes is the api: by the kill's row, or on the host, where there is no row, by the kill folder's time against
    the one kept with the yes. The night must not arm, nothing is requested, and the owner is told that no yes stands."""
    from joined_tests.host import HostNight

    h = HostNight(join, tmp_path)
    j = h.j
    ends = {"at_the_api": lambda: stop_and_clear(j), "on_the_host": lambda: host_kill_and_clear(j)}[where]
    auto = first_yes_ever(h, h.granted, ends)
    assert auto["granted"] is False and auto["switch"]["state"] == "off", auto
    if where == "at_the_api":  # on the host: the named limit below
        assert auto["switch"]["ended_by"]["action"] == "kill", auto["switch"]
    j.morning(9, 40)
    h.night()
    told(h, "did_not_arm", "figures_match", request=None)
    assert "no standing yes" in h.result.telegram[0], h.result.telegram
    assert "request" not in [a["verb"] for a in h.asked], h.asked
    h.advance(1200)
    end = j.see("10:00 and later", probe=True)
    s.did_not_arm(end, attempted=False)
    assert end["agree"], (end["api"], end["xs"])


@needs_host
def test_host_a_stop_a_clear_and_then_the_first_yes_ever_while_the_order_service_is_down(join: Callable[..., Joined], tmp_path: Path) -> None:
    """The same acts in the other order. With no yes on file the order service does not count the kill as one that came
    after a yes, and the night ARMS: rightly, since the owner gave this yes after the owner's own Stop and Clear, and
    nothing stopped it since. (With an earlier yes on file it is dropped, and must be given again: `test_a_stop_a_clear_
    and_a_yes_while_the_order_service_is_down`.) Asserted as it is, so that a change of this rule is seen."""
    from joined_tests.host import HostNight

    h = HostNight(join, tmp_path)
    j = h.j
    auto = first_yes_ever(h, lambda: stop_and_clear(j), h.granted)
    assert (auto["granted"], auto["switch"]["state"]) == (True, "on"), auto
    assert not marker_file.read(j.r.data).present
    j.morning(9, 40)
    h.night()
    told(h, "armed_confirmed")
    s.on(j.see("after the script ended", probe=True))


@pytest.mark.xfail(strict=True, raises=NamedLimit, reason="NAMED LIMIT of the api: a yes ended by a kill on the host is `off` with no reason")
def test_limit_a_yes_ended_by_a_kill_on_the_host_is_off_with_no_reason(j: Joined) -> None:
    """A kill set and cleared on the host leaves no row, so `ended_by` names nothing: the owner sees `off`, not why."""
    s.granted(j)
    j.tick()
    j.jump(j.xs_clock.t + dt.timedelta(seconds=40))
    host_kill_and_clear(j)
    auto = j.api_state()["auto"]
    assert auto["granted"] is False and auto["switch"]["state"] == "off", auto
    if auto["switch"]["ended_by"] is None:
        raise NamedLimit(auto["switch"])
