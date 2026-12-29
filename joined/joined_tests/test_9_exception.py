"""9. The one exception in the rule "never armed while the owner's switch is off", and that it is narrow.

THE RULE: a standing yes withdrawn AFTER the api has noted the take lets that night run to its end. Only for that
one arming, and only for a withdrawal (`standing_revoke`). After a disarm, after a kill set or cleared (at the api or on
the host), and after a withdrawal that came before the take was noted, the rule stays as it was.

Each test asks two things. That the rule itself still bites: the order service stands still for 10 s (its process does
not poll, so it goes on holding the arming), the owner withdraws the yes as well, which is what could wrongly open the
exception, and the state must be counted as one that must never happen. Then that the two real halves do right: the order
service runs again, and nothing is armed anywhere. `j.tripped()` takes the forbidden state that a test made on purpose
off its account; the record shows it as `tripped_on_purpose`.

The real api ends the arming itself in every one of these cases, so what the rule counts there is `api not armed`. The
last test holds the other half of the rule, `the owner's switch off` with the api still armed, against an api that
does not end it: INJECTED into the harness's own look at the api."""

from __future__ import annotations

import datetime as dt

import pytest
from quantdesk_core.kill import KillFiles

from joined_tests import steps as s
from joined_tests.harness import SWITCH_OFF, WITHDRAWN, XS_ONLY, Joined


def stands_still(j: Joined, seconds: int = 10) -> None:
    """The order service's process does not run: the time goes on, nothing polls."""
    for _ in range(seconds // 2):
        j.jump(j.xs_clock.t + dt.timedelta(seconds=2))
        j.sample()
    assert j.r.gw.armed(), "HARNESS: an order service that stands still goes on holding its arming"


def rule_bites(j: Joined, *, revoke: bool = True) -> None:
    if revoke:
        assert j.revoke().status_code == 200
    stands_still(j)
    assert j.withdrawn_after_take() is False
    j.see("the order service stood still for 10 s")
    assert [x["kind"] for x in j.lengths(WITHDRAWN)] == []
    kinds = {x["kind"] for x in j.tripped()}
    assert kinds and kinds <= {XS_ONLY, SWITCH_OFF}, "the rule did not count it"


def ends_off(j: Joined) -> None:
    j.tick()
    j.tick()
    rec = j.see("two polls later", probe=True)
    s.off(rec)
    assert rec["api"]["granted"] is False and rec["api"]["switch"] == "off", rec["api"]


def test_exception_a_withdrawal_after_the_noted_take_lets_the_night_run(j: Joined) -> None:
    """The exception itself, under the same treatment: allowed, and recorded as allowed."""
    s.confirmed(j)
    assert j.revoke().status_code == 200
    stands_still(j)
    assert j.withdrawn_after_take() is True and j.never() == []
    j.walk(j.xs_at(10, 0), step=2)
    rec = j.see("10:00", probe=True)
    s.on(rec)
    assert rec["api"]["granted"] is False and rec["api"]["switch"] == "off", rec["api"]
    j.walk(j.xs_at(16, 0, 2), step=60)
    s.off(j.see("after the close"))
    assert [x["kind"] for x in j.lengths(WITHDRAWN)] == [WITHDRAWN]


def test_exception_not_after_a_disarm(j: Joined) -> None:
    s.confirmed(j)
    assert j.owner_disarm().status_code == 200
    rule_bites(j)
    ends_off(j)


@pytest.mark.parametrize("first", ["the_stop", "the_withdrawal"])
@pytest.mark.parametrize("cleared", [False, True], ids=["set", "set_and_cleared"])
@pytest.mark.parametrize("where", ["at_the_api", "on_the_host"])
def test_exception_not_after_a_kill(j: Joined, where: str, cleared: bool, first: str) -> None:
    """Whichever came first, the withdrawal or the kill."""
    s.confirmed(j)
    if first == "the_withdrawal":
        assert j.revoke().status_code == 200
        assert j.withdrawn_after_take() is True
        j.jump(j.xs_clock.t + dt.timedelta(seconds=1))
    if where == "at_the_api":
        assert j.owner_kill().status_code == 200
        if cleared:
            assert j.owner_kill_clear().status_code == 200
    else:
        j.r.kill(1)
        if cleared:
            kills = KillFiles(j.r.control, j.r.engines[0], engines=j.r.engines)
            kills.clear("root", "host", "HOST", j.xs_clock.t, seen=kills.look("root").seen)
        j.stamp_kill_folder()
    rule_bites(j, revoke=first == "the_stop")
    ends_off(j)


@pytest.mark.parametrize("earlier", [False, True], ids=["the_first_night", "the_night_before_was_noted"])
def test_exception_not_for_a_withdrawal_before_the_take_is_noted(j: Joined, earlier: bool) -> None:
    """The order service holds the arming and its report does not get through; then the owner withdraws. A take noted for
    another arming, the night before, does not open the exception for this one."""
    if earlier:
        s.confirmed(j)
        j.walk(j.xs_at(16, 0, 10), step=600)
        j.next_day()
        j.decide()
        j.walk(j.xs_at(9, 48))
        assert j.request().result == "requested"
    else:
        s.issued(j)
    j.faults.append(s.lose("POST", s.TAKE))
    j.tick()
    assert j.r.gw.armed() and len(j.rows("arm_taken")) == int(earlier)
    rule_bites(j)
    j.faults.clear()
    ends_off(j)
    assert len([r for r in j.rows("arm_taken") if r["record"]["taken"] is True]) == int(earlier)


@pytest.mark.parametrize("why", ["a_withdrawal", "a_disarm", "a_kill_on_the_host", "a_withdrawal_before_the_take"])
def test_exception_the_switch_half_of_the_rule_still_bites(j: Joined, why: str) -> None:
    """INJECTED: an api that goes on serving the arming whatever the owner did. The switch says off, both sides hold the
    arming: allowed after a withdrawal that came after the noted take, and after nothing else."""
    if why == "a_withdrawal_before_the_take":
        s.issued(j)
        j.faults.append(s.lose("POST", s.TAKE))
        j.tick()
    else:
        s.confirmed(j)
    if why == "a_disarm":
        assert j.owner_disarm().status_code == 200
    elif why == "a_kill_on_the_host":
        j.r.kill(1)
        j.stamp_kill_folder()
    assert j.revoke().status_code == 200
    real = j.api_state

    def still_served() -> dict[str, object]:
        st = real()
        st["arms"][0]["armed"] = True
        st["auto"]["switch"]["state"] = "off"
        return st

    j.api_state = still_served  # type: ignore[method-assign]
    stands_still(j, 12)
    kinds = {x["kind"] for x in j.never()}
    j.tripped()
    j.api_state = real  # type: ignore[method-assign]
    assert kinds == (set() if why == "a_withdrawal" else {SWITCH_OFF}), kinds
