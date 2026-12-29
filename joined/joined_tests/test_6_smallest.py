"""6. The smallest input of the disagreements the wider tests found, one second at a time."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from joined_tests import steps as s
from joined_tests.harness import REF, Joined


@pytest.mark.parametrize("wait", [0.5, 2.0], ids=["polled_half_a_second_later", "polled_two_seconds_later"])
@pytest.mark.parametrize("skew", [1, 2, 3])
def test_the_api_a_little_ahead_of_the_order_service(join: Callable[..., Joined], skew: int, wait: float) -> None:
    """The arming's `issued_at` is the api's second; the order service judges it once, on its own clock. RULE CHANGED:
    up to 5 s ahead it waits for the arming's second and does not use the night's try. So a poll before that
    second may find it not armed, but then nothing was refused or told, and the first poll after it takes it."""
    j = join(api_skew=skew)
    s.issued(j)
    j.tick(wait)
    early = j.see(f"polled {wait} s after the issue, the api {skew} s ahead")
    if wait < skew:
        assert early["xs"]["arm_refused"] == [] and j.posts(s.TAKE) == [], early["xs"]
        j.tick(skew - wait)
    rec = j.see(f"{max(wait, skew)} s after the issue")
    assert rec["xs"]["armed"] is True and rec["api"]["armed"] is True, rec["xs"]


@pytest.mark.parametrize("ahead", [1, 2])
def test_the_order_service_a_little_ahead_and_the_take_at_its_0959(join: Callable[..., Joined], ahead: int) -> None:
    """The order service reads the arming for the first time at its own 09:59:00, the api's clock still before it."""
    j = join(api_skew=-ahead)
    s.granted(j)
    j.morning(9, 40)
    j.decide()
    j.walk(j.xs_at(9, 50))
    assert j.request().result == "requested"
    j.jump(j.xs_at(9, 59))
    j.tick(0)
    j.see("taken at the order service's 09:59:00")
    end = s.ten(j)
    assert end["agree"], (end["api"], end["xs"])


# ---- one clock, no fault on the wire: the two sides end the night apart ---------------------------------------------
def unconfirmed(j: Joined, to: tuple[int, int]) -> None:
    """Taken and noted by the api; the host never writes the confirmation (its step failed); the clock walks on."""
    s.taken(j)
    assert j.posts(s.TAKE)[-1]["status"] == 200
    j.walk(j.xs_at(*to), step=5)


def test_no_confirmation_is_ever_written(j: Joined) -> None:
    unconfirmed(j, (10, 0))
    rec = j.see("10:00 no confirmation was written", probe=True)
    j.walk(j.xs_at(15, 59), step=300)
    late = j.see("15:59")
    assert rec["xs"]["armed"] is False and rec["xs"]["entry"]["status"] == "refused", rec["xs"]
    assert rec["agree"] and late["agree"], (rec["api"], late["api"])


def test_the_owner_arms_by_hand_after_an_unconfirmed_night(j: Joined) -> None:
    """The order service let go at 09:59. Can the owner arm by hand at 10:05?"""
    unconfirmed(j, (10, 5))
    r = owner_arms(j)
    j.notes["owner arms"] = [r.status_code, r.json().get("codes")]
    if r.status_code != 200:  # what the owner has to do first
        j.notes["owner disarms"] = j.owner_disarm().status_code
        j.tick()
        again = owner_arms(j)
        j.notes["owner arms again"] = [again.status_code, again.json().get("codes")]
        j.tick()
        j.see("10:05 after a disarm and a second try", probe=True)
    assert r.status_code == 200, r.text


def owner_arms(j: Joined) -> Any:
    return j.w.arm(account_ref=REF, env="paper", expires_at=j.xs_at(16, 0).isoformat())


def test_a_restart_after_an_unconfirmed_night_takes_nothing(j: Joined) -> None:
    """The api still serves the arming the order service dropped: a new process reads it again."""
    unconfirmed(j, (10, 10))
    j.restart_xs()
    j.tick()
    j.tick()
    rec = j.see("10:10:04 the new process polled twice", probe=True)
    s.off(rec)
