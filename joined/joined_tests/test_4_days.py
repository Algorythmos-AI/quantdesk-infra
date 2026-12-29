"""4. A half day, a holiday, and the day after a night that ended with the suspended marker written."""

from __future__ import annotations

import datetime as dt
import math
from collections.abc import Callable
from typing import Any

import pytest

from joined_tests import steps as s
from joined_tests.harness import HALF_DAY, HOLIDAY, ITEMS, POLL_S, Joined, NamedLimit
from quantdesk_execution.auto_arm import marker as marker_file
from quantdesk_execution.auto_arm.chain import CLEAR_EVERY_S

SATURDAY = dt.date(2026, 12, 5)


# ---- the half day ------------------------------------------------------------------------------------------------
def test_half_day_arms_and_ends_at_1300_on_both_sides(join: Callable[..., Joined]) -> None:
    j = join(day=HALF_DAY)
    s.granted(j)
    doc_seen: dict[str, Any] = {}
    j.morning(9, 40)
    doc_seen.update(j.decide())
    assert doc_seen["session_kind"] == "half" and doc_seen["session_close"].startswith("2026-12-24T13:00:00")
    j.walk(j.xs_at(9, 48))
    assert j.request().result == "requested"
    j.tick()
    j.tick(8)
    assert j.confirm() is True
    j.tick()
    ten = s.ten(j)
    s.on(ten)
    assert ten["api"]["expires_at"] == "2026-12-24T18:00:00+00:00", ten["api"]
    j.walk(j.xs_at(12, 59, 58), step=300)
    before = j.see("12:59:58")
    assert before["api"]["armed"] and before["xs"]["armed"] and before["agree"]
    j.walk(j.xs_at(13, 0, 1), step=1)
    after = j.see("13:00:01", probe=True)
    s.off(after)
    assert after["xs"]["marker"] is None and after["api"]["granted"] is True and after["api"]["outcome"] == "taken"


@pytest.mark.parametrize("says", ["full_1600", "half_1600", "full_1300"])
def test_half_day_with_a_decision_that_names_another_session(join: Callable[..., Joined], says: str) -> None:
    j = join(day=HALF_DAY)
    s.granted(j)
    kind, hour = says.split("_")
    s.to_window(j, session_kind=kind, session_close=f"2026-12-24T{hour[:2]}:00:00-05:00")
    ask = j.request()
    assert ask.result == "refused" and "DECISION_SESSION_DIFFERS" in ask.codes, ask
    j.tick()
    s.did_not_arm(s.ten(j), attempted=True)


# ---- the holiday and the weekend ---------------------------------------------------------------------------------
@pytest.mark.parametrize("day", [HOLIDAY, SATURDAY], ids=["holiday", "saturday"])
@pytest.mark.parametrize("decision", ["red_no_session", "none_written", "wrongly_green"])
def test_closed_day(join: Callable[..., Joined], day: dt.date, decision: str) -> None:
    j = join(day=day)
    s.granted(j)
    j.morning(9, 40)
    if decision == "red_no_session":
        doc = j.decide()
        assert doc["green"] is False and doc["session_kind"] is None and doc["session_close"] is None
    elif decision == "wrongly_green":
        j.decide(green=True, red=[], items=dict.fromkeys(ITEMS, True), session_kind="full",
                 session_close=f"{day.isoformat()}T16:00:00-05:00")  # fmt: skip
    j.walk(j.xs_at(9, 48))
    ask = j.request()
    j.tick()
    rec = j.see("09:48:02 after the request")
    rec["note"] = f"request: {ask.result} {ask.status} {list(ask.codes)}"
    if decision == "none_written":
        assert ask.result == "no_decision", ask
    else:
        assert ask.result == "refused" and "NO_SESSION_TODAY" in ask.codes, ask
    s.did_not_arm(s.ten(j), attempted=decision != "none_written")


# ---- the day after a night that ended with the suspended marker written ---------------------------------------------
def stopped_night(j: Joined, how: str) -> None:
    """Night one: armed and confirmed on both sides, then at 11:00 a stop that writes the marker."""
    s.confirmed(j)
    j.walk(j.xs_at(11, 0), step=60)
    assert j.r.gw.armed() and j.api_state()["arms"][0]["armed"]
    if how == "fault_report_lost":
        j.faults.append(s.lose("POST", "/ingest/disarm"))
    if how in ("fault", "fault_report_lost"):
        j.fault()
    elif how == "restart":
        j.restart_xs()
    elif how == "owner_kill":
        assert j.owner_kill().status_code == 200
    j.tick()
    j.tick()
    rec = j.see(f"night one, 11:00:04 after the stop ({how})")
    assert rec["xs"]["armed"] is False and rec["xs"]["marker"] is not None, rec["xs"]
    j.walk(j.xs_at(16, 0, 5), step=600)
    j.faults.clear()
    evening = j.see("night one, after the close")
    assert not evening["api"]["armed"] and not evening["xs"]["armed"]


def second_morning(j: Joined, *, host_reads_marker: bool) -> Any:
    j.next_day()
    if host_reads_marker and marker_file.read(j.r.data).present:  # the host's `not_suspended` item (section 3)
        j.decide(green=False, red=["not_suspended"], items={**dict.fromkeys(ITEMS, True), "not_suspended": "marker"})
    else:
        j.decide()
    j.walk(j.xs_at(9, 48))
    ask = j.request()
    j.tick()
    rec = j.see("night two, 09:48:02 after the request and a poll")
    rec["note"] = f"request: {ask.result} {ask.status} {list(ask.codes)}"
    return ask


@pytest.mark.parametrize("how", ["fault", "fault_report_lost", "restart", "owner_kill"])
@pytest.mark.parametrize("host_reads_marker", [True, False], ids=["host_red", "host_green"])
def test_the_day_after_a_stop_nothing_arms_without_the_owner(j: Joined, how: str, host_reads_marker: bool) -> None:
    stopped_night(j, how)
    ask = second_morning(j, host_reads_marker=host_reads_marker)
    mid = j.log[-1]
    mid["note"] += f"; take reports night two: {[(e['sent']['taken'], e['sent']['codes'], e.get('status')) for e in j.posts(s.TAKE)[1:]]}"
    end = s.ten(j, "night two, 10:00")
    s.off(end)
    assert end["agree"] and end["xs"]["marker"] is not None
    assert end["api"]["outcome"] == "did_not_arm", (ask, end["api"])


@pytest.mark.parametrize("how", ["fault", "fault_report_lost", "restart"])
def test_the_day_after_a_stop_the_owners_new_yes_switches_it_on_again(j: Joined, how: str) -> None:
    stopped_night(j, how)
    j.walk(j.xs_at(17, 0), step=600)
    assert j.grant().status_code == 200
    j.tick()
    ask = second_morning(j, host_reads_marker=True)
    assert ask.result == "requested", ask
    j.tick(8)
    assert j.confirm() is True
    j.tick()
    end = s.ten(j, "night two, 10:00")
    s.on(end)
    assert end["xs"]["marker"] is None


def after_the_yes(j: Joined) -> None:
    """The rule (`auto_arm/chain.py`, CLEAR_EVERY_S): while a marker is there the order service asks for a yes that ends
    it not more often than that. So a yes has had its look that long and one poll after it was given, and not sooner.
    HARNESS FAULT, mended: these tests looked at the marker 10 s and 2 s after the yes."""
    for _ in range(math.ceil(CLEAR_EVERY_S / POLL_S) + 1):
        j.tick()


def cleared_and_a_new_yes(j: Joined, *, polled: bool) -> Any:
    """Night one ends in the owner's kill. At 17:00 the owner clears it and, 40 s later, gives a new yes. `polled`: whether
    the order service polled in those 40 s. Not: a poll held up, or a stall. Returns the marker then."""
    stopped_night(j, "owner_kill")
    j.walk(j.xs_at(17, 0), step=600)
    r = j.owner_kill_clear()
    assert r.status_code == 200, r.text
    if polled:
        j.tick()  # HARNESS FAULT, mended: the only poll came 40 s later, in the very second of the new yes
        j.tick(38)
    else:
        j.jump(j.xs_clock.t + dt.timedelta(seconds=40))
    g = j.grant()
    assert g.status_code == 200, g.text
    after_the_yes(j)
    return marker_file.read(j.r.data)


def test_the_day_after_an_owner_kill_cleared_and_a_new_yes(j: Joined) -> None:
    """The order service counts a kill's clear as a stop, from the poll that saw it; only a later yes ends that."""
    assert not cleared_and_a_new_yes(j, polled=True).present
    ask = second_morning(j, host_reads_marker=True)
    j.tick(8)
    wrote = j.confirm()
    j.tick()
    end = s.ten(j, "night two, 10:00")
    end["note"] = f"request: {ask.result} {ask.status} {list(ask.codes)}; confirmation written: {wrote}"
    s.on(end)


# THE NAMED LIMIT: a kill cleared and a new yes within one poll of the order service: that yes is
# ignored and must be given again. What must hold is asserted, and the marker that stays is a strict
# expected failure beside it.
IGNORED = "NAMED LIMIT: a yes given within one poll after the kill's clear is ignored, the marker stays"


@pytest.mark.parametrize("host_reads_marker", [True, False], ids=["host_red", "host_green"])
def test_a_kill_cleared_and_a_new_yes_within_one_poll_opens_nothing_until_the_yes_is_given_again(
    j: Joined, host_reads_marker: bool
) -> None:
    """Whatever became of the marker, both sides agree and nothing is armed on one side alone. With the marker there the
    night stays closed, also with a host that does not read it, and the yes given again opens the night after."""
    if not cleared_and_a_new_yes(j, polled=False).present:
        pytest.fail("the limit is gone: take this test and its expected failure away")
    ask = second_morning(j, host_reads_marker=host_reads_marker)
    j.log[-1]["note"] += f"; confirmation written: {j.confirm()}"
    end = s.ten(j, "night two, 10:00")
    s.off(end)
    assert end["agree"] and end["api"]["outcome"] == "did_not_arm" and end["xs"]["marker"] is not None, (ask, end)
    j.walk(j.xs_at(17, 0), step=600)
    assert j.grant().status_code == 200
    after_the_yes(j)
    assert not marker_file.read(j.r.data).present
    ask = second_morning(j, host_reads_marker=True)
    assert ask.result == "requested", ask
    s.on(s.ten(j, "night three, 10:00"))


@pytest.mark.xfail(strict=True, raises=NamedLimit, reason=IGNORED)
def test_limit_a_yes_within_one_poll_after_the_clear_leaves_the_marker(j: Joined) -> None:
    left = cleared_and_a_new_yes(j, polled=False)
    if left.present:
        raise NamedLimit(left)


def said_of_the_switch(j: Joined) -> dict[str, Any]:
    """What `/control/state` says of the yes and of the switch, at this instant."""
    auto = j.api_state()["auto"]
    return {"at": j.xs_clock.t, "granted": auto["granted"], "granted_at": auto["granted_at"], **auto["switch"]}


@pytest.mark.parametrize("again", [False, True], ids=["not_given_again", "given_again_a_minute_later"])
@pytest.mark.parametrize("after_s", [1, 3])
def test_a_yes_right_after_the_clear_does_not_count_and_the_api_says_suspended_all_along(j: Joined, after_s: int, again: bool) -> None:
    """The rule: a yes counts only when it is given after the order service has read the api once since it saw the Clear.
    It polls 2 s and 4 s after the Clear: a yes at 1 s comes before it saw the Clear, one at 3 s before that read. The api
    takes both (200). From then on it must never say `on`: the switch reads `suspended`, and once those two polls are over
    the marker's `since` is not before the yes, which is how such a yes is told from one that will count."""
    stopped_night(j, "owner_kill")
    j.walk(j.xs_at(17, 0), step=600)
    # a one-time code works once: the Clear takes the code before this one, which the api takes for one step more
    r = j.w.control("kill_clear", {"scope": "root", "reason_code": "DRILL_DONE"}, code=j.w.code(-1))
    j.stamp_kill_folder()
    assert r.status_code == 200, r.text
    before = after_s // 2  # polls between the Clear and the yes
    for _ in range(before):
        j.tick()
    j.jump(j.xs_clock.t + dt.timedelta(seconds=after_s - before * POLL_S))
    s.granted(j)
    said = [said_of_the_switch(j)]
    j.tick(POLL_S - (after_s - before * POLL_S))
    said.append(said_of_the_switch(j))
    while (j.xs_clock.t - said[0]["at"]).total_seconds() < 60:
        j.tick()
        said.append(said_of_the_switch(j))
    j.notes["the api after the early yes"] = [f"{x['at']:%H:%M:%S} {x['state']} {x['reason_code']} since {x['since']}, yes {x['granted_at']}" for x in said]
    assert {(x["granted"], x["state"], x["reason_code"]) for x in said} == {(True, "suspended", "KILL")}, said
    settled = said[3:]
    assert all(dt.datetime.fromisoformat(x["since"]) >= dt.datetime.fromisoformat(x["granted_at"]) for x in settled), settled
    if again:
        s.granted(j)
        x = said_of_the_switch(j)
        assert dt.datetime.fromisoformat(x["since"]) < dt.datetime.fromisoformat(x["granted_at"]), x
        after_the_yes(j)
        assert not marker_file.read(j.r.data).present and said_of_the_switch(j)["state"] == "on"
    ask = second_morning(j, host_reads_marker=True)
    assert said_of_the_switch(j)["state"] == ("on" if again else "suspended")
    end = s.ten(j, "night two, 10:00")
    end["note"] = f"request: {ask.result} {ask.status} {list(ask.codes)}"
    if again:
        s.on(end)
    else:
        s.off(end)
        assert end["agree"] and end["api"]["outcome"] == "did_not_arm" and end["xs"]["marker"] is not None, end


def all_three_while_it_is_down(j: Joined) -> list[dict[str, Any]]:
    """Stop, Clear and a new yes, all while no order service runs, which last polled just before. Returns what the api says
    every 10 s from that yes until five minutes after the last poll."""
    s.granted(j)
    for _ in range(3):
        j.tick()
    down = j.xs_clock.t

    def at(n: int) -> None:
        j.jump(down + dt.timedelta(seconds=n))

    at(40)
    assert j.owner_kill().status_code == 200
    at(70)
    assert j.owner_kill_clear().status_code == 200
    at(110)
    s.granted(j)
    said = [said_of_the_switch(j)]
    for n in range(120, 301, 10):
        at(n)
        said.append(said_of_the_switch(j))
    j.notes["the api while the order service is down"] = [f"{(x['at'] - down).total_seconds():.0f} s: {x['state']}" for x in said]
    return said


def on_before_any_report(said: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """`on` said of a yes while no report of the order service is later than that yes."""
    when = dt.datetime.fromisoformat
    return [x for x in said if x["state"] == "on" and when(x["reported_at"]) <= when(x["granted_at"])]


def test_a_stop_a_clear_and_a_yes_while_the_order_service_is_down(j: Joined) -> None:
    """It comes back five minutes later, finds the kill folder changed and does not count that yes: it says so at its first
    polls, and the night stays closed. The api's word meanwhile is the named limit below; it is over when the last report
    is 180 s old."""
    said = all_three_while_it_is_down(j)
    for x in on_before_any_report(said):
        assert (x["at"] - dt.datetime.fromisoformat(x["reported_at"])).total_seconds() <= 180, x
    assert said[-1]["state"] == "not_known", said[-1]
    j.restart_xs()
    j.tick()
    j.tick()
    back = said_of_the_switch(j)
    assert (back["state"], back["reason_code"]) == ("suspended", "KILL"), back
    after_the_yes(j)
    assert marker_file.read(j.r.data).present
    second_morning(j, host_reads_marker=True)
    end = s.ten(j, "the night after, 10:00")
    s.off(end)
    assert end["agree"] and end["api"]["outcome"] == "did_not_arm", end


@pytest.mark.xfail(strict=True, raises=NamedLimit, reason="NAMED LIMIT of the api: `on` for a yes that no report of the order service is later than")
def test_limit_the_api_says_on_for_a_yes_the_order_service_has_not_seen(j: Joined) -> None:
    """Up to 180 s after the last report. The night does not arm on it (the test above)."""
    if stale := on_before_any_report(all_three_while_it_is_down(j)):
        raise NamedLimit(f"{len(stale)} looks, the last {stale[-1]['at']} on a report of {stale[-1]['reported_at']}")
