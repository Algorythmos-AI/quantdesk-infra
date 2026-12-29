"""3. The clocks apart by 5 s, 30 s and 90 s, each way, around 09:59 and around the decision's times.

Three clocks: the order service's (the rig's), the api's and the host's. `skew` > 0: that clock is AHEAD of the order
service's. In the first two groups the host shares the api's clock (the request, the decision and the confirmation
are stamped on it); in the last three the api shares the order service's and the host alone is apart.

RULE CHANGED: "services whose clocks differ are not catered for". So where these tests asked for an
armed night, a night armed on neither side is now that named limit (`steps.on_or_clock_limit`); the two sides must
still agree, and the state that must never happen must still not happen. An api 5 s ahead must arm."""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from typing import Any

import pytest

from joined_tests import steps as s
from joined_tests.harness import Joined

SKEWS = [-90, -30, -5, 5, 30, 90]


def past_ten(j: Joined, label: str = "past 10:00 on every clock", *, probe: bool = True) -> dict[str, Any]:
    """Second by second (the host trying its confirm step each second) until every clock is past 10:00:05."""
    end = max(j.xs_at(10, 0, 5), j.api_at(10, 0, 5), j.host_at(10, 0, 5))
    while j.xs_clock.t < end:
        j.confirm()
        near = abs((j.xs_clock.t - j.xs_at(9, 59)).total_seconds()) < 200
        j.tick(1.0 if near else min(10.0, (end - j.xs_clock.t).total_seconds()))
    return j.see(label, probe=probe)


def night(j: Joined, ask_at: dt.datetime, *, redecide: bool = False) -> Any:
    """The owner's yes; 09:40 on the host's clock root decides; at the instant `ask_at` the host asks."""
    s.granted(j)
    j.morning(9, 38)
    j.walk(j.host_at(9, 40))
    j.decide()
    j.walk(ask_at)
    if redecide:
        j.decide()
    return j.request()


# ---- the whole morning, the api and the host apart from the order service ------------------------------------------
@pytest.mark.parametrize("skew", SKEWS)
def test_good_morning_with_the_api_and_host_clock_apart(join: Callable[..., Joined], skew: int) -> None:
    j = join(api_skew=skew)
    ask = night(j, j.host_at(9, 50))
    assert ask.result == "requested", ask
    j.tick()
    first = j.see(f"first poll after the issue, api {skew:+d} s")
    first["note"] = f"take reports: {[(e['sent']['taken'], e['sent']['codes'], e.get('status'), (e.get('answer') or {}).get('error')) for e in j.posts(s.TAKE)]}"
    end = past_ten(j)
    s.on_or_clock_limit(end, apart=0 if skew == 5 else skew)


# ---- around 09:59: the take lands near the deadline ----------------------------------------------------------------
CASES = ["before_both_deadlines", "too_late_to_confirm", "between_the_two_deadlines", "after_both_deadlines"]


@pytest.mark.parametrize("case", CASES)
@pytest.mark.parametrize("skew", SKEWS)
def test_take_lands_near_0959_with_the_clocks_apart(join: Callable[..., Joined], skew: int, case: str) -> None:
    """The order service cannot read the api from before the issue until an instant near 09:59, then takes at once.
    Before both deadlines the night should arm, when the host still looks (RULE, `bin/qd-auto-arm` d10cd64: its last
    look that may confirm is 09:58:30, so a take four seconds before 09:59 is never confirmed); between them (one clock past 09:59, the other not) and after both,
    both sides end not armed."""
    j = join(api_skew=skew)
    first, last = sorted((j.xs_at(9, 59), j.api_at(9, 59)))
    when = {
        "before_both_deadlines": first - dt.timedelta(seconds=45),
        "too_late_to_confirm": first - dt.timedelta(seconds=4),
        "between_the_two_deadlines": first + (last - first) / 2,
        "after_both_deadlines": last + dt.timedelta(seconds=2),
    }[case].replace(microsecond=0)
    ask = night(j, j.host_at(9, 50))
    assert ask.result == "requested", ask
    j.faults.append(s.lose("GET", "/control/state"))
    j.walk(when - dt.timedelta(seconds=1), step=5)
    j.faults.clear()
    j.tick(1)  # the poll that reads the arming, at `when`
    took = j.see(f"{case}: the poll at xs {j.xs_clock.t.strftime('%H:%M:%S')} / api {j.api_clock.t.astimezone(j.xs_clock.t.tzinfo).strftime('%H:%M:%S')}")
    took["note"] = f"take reports: {[(e['sent']['taken'], e['sent']['codes'], e.get('status'), (e.get('answer') or {}).get('status') or (e.get('answer') or {}).get('error')) for e in j.posts(s.TAKE)]}"
    end = past_ten(j)
    assert end["agree"], (end["api"], end["xs"])
    if case == "before_both_deadlines":
        s.on_or_clock_limit(end, apart=0 if skew == 5 else skew)
    elif case == "too_late_to_confirm" and end["xs"]["armed"]:  # the host's clock behind the order service's
        assert skew < 0
        s.on(end)
    else:
        s.off(end)


# ---- around the decision's times: the host's clock alone is apart ----------------------------------------------------
@pytest.mark.parametrize("edge", ["first_second_of_the_window", "last_second_of_the_window"])
@pytest.mark.parametrize("skew", SKEWS)
def test_request_at_the_edge_of_the_window_on_the_hosts_clock(join: Callable[..., Joined], skew: int, edge: str) -> None:
    """The requester sends at 09:48:00 or at 09:54:59 by the host's clock; the api judges the window by its own.
    A request outside the api's window is refused and does not use the night's one attempt (`quantdesk_api/standing.py`):
    can the night still arm?"""
    j = join(host_skew=skew)
    at = j.host_at(9, 48) if edge == "first_second_of_the_window" else j.host_at(9, 54, 59)
    ask = night(j, at)
    j.tick()
    rec = j.see(f"after the request at host {edge}")
    rec["note"] = f"request: {ask.result} {ask.status} {list(ask.codes)}"
    if ask.result != "requested":  # the host tries again 30 s later, as a unit that was told `not an attempt` would
        j.tick(30)
        again = j.request()
        rec["note"] += f"; again 30 s later: {again.result} {again.status} {list(again.codes)}"
        j.tick()
    end = past_ten(j)
    s.on_or_clock_limit(end, apart=skew)


@pytest.mark.parametrize("skew", SKEWS)
def test_decision_looked_at_once_more_just_before_the_request(join: Callable[..., Joined], skew: int) -> None:
    """Root writes the decision again (`look once more`) in the second it asks: its `ts` is the host's now."""
    j = join(host_skew=skew)
    ask = night(j, j.host_at(9, 50), redecide=True)
    j.tick()
    rec = j.see("after the request")
    rec["note"] = f"request: {ask.result} {ask.status} {list(ask.codes)}"
    end = past_ten(j)
    s.on_or_clock_limit(end, apart=skew)


@pytest.mark.parametrize("skew", SKEWS)
def test_decision_fourteen_minutes_fifty_old_on_the_hosts_clock(join: Callable[..., Joined], skew: int) -> None:
    """Decided 09:40:00, asked 09:54:50, both by the host's clock: inside 15 minutes there."""
    j = join(host_skew=skew)
    ask = night(j, j.host_at(9, 54, 50))
    j.tick()
    rec = j.see("after the request")
    rec["note"] = f"request: {ask.result} {ask.status} {list(ask.codes)}"
    end = past_ten(j)
    s.on_or_clock_limit(end, apart=skew)


@pytest.mark.parametrize("skew", SKEWS)
def test_confirmation_stamped_on_a_host_clock_apart(join: Callable[..., Joined], skew: int) -> None:
    """The confirmation's `ts` is the host's; the order service reads it against its own clock."""
    j = join(host_skew=skew)
    ask = night(j, j.host_at(9, 50))
    assert ask.result == "requested", ask
    j.tick()
    wrote = j.confirm()
    j.tick()
    _doc, res = j.enter()
    rec = j.see("two seconds after the confirmation was written")
    rec["note"] = f"confirmation written: {wrote}; entry {res.status} {list(res.codes)}"
    end = past_ten(j, probe=res.status != "accepted")  # an entry accepted above was the first night's only one
    s.on_or_clock_limit(end, apart=skew)


@pytest.mark.parametrize("skew", SKEWS)
def test_confirmation_written_at_095858_on_the_hosts_clock(join: Callable[..., Joined], skew: int) -> None:
    """The host's last second or two for the confirmation, on its own clock; the order service judges both the
    confirmation's `ts` and 09:59 by its own."""
    j = join(host_skew=skew)
    ask = night(j, j.host_at(9, 50))
    assert ask.result == "requested", ask
    j.tick()
    j.walk(j.host_at(9, 58, 58), step=5)
    wrote = j.confirm(last=dt.time(9, 59))  # a host that is slower than its own last look (09:58:30)
    rec = j.see("the confirmation written at host 09:58:58")
    rec["note"] = f"confirmation written: {wrote}"
    end = max(j.xs_at(10, 0, 5), j.host_at(10, 0, 5))
    while j.xs_clock.t < end:
        j.tick(1)
    final = j.see("past 10:00 on every clock", probe=True)
    s.on_or_clock_limit(final, apart=skew)
