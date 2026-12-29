"""7. The state that must never happen: the order service armed while the api or the owner's switch says off, for longer
than one poll plus one report. Every way to say off, at every stage of the night, polled every 2 s as the service does.
The check itself runs behind every test of this folder (`conftest.py`); here each input is tried on its own."""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from joined_tests import steps as s
from joined_tests.harness import API_ONLY, POLL_S, XS_ONLY, Joined, NamedLimit
from quantdesk_execution.auto_arm.chain import REPORT_WAITS_S
from quantdesk_execution.disarm_report import WAITS_S as DISARM_WAITS_S

ACTS = ["revoke", "disarm", "kill"]
STAGES = ["issued", "taken", "confirmed", "after_ten"]


def reach(j: Joined, stage: str) -> None:
    if stage == "after_ten":
        s.confirmed(j)
        j.walk(j.xs_at(10, 30), step=30)
        j.tick()
    else:
        {"issued": s.issued, "taken": s.taken, "confirmed": s.confirmed}[stage](j)


def act(j: Joined, how: str) -> None:
    r = {"revoke": j.revoke, "disarm": j.owner_disarm, "kill": j.owner_kill}[how]()
    assert r.status_code == 200, r.text


@pytest.mark.parametrize("stage", STAGES)
@pytest.mark.parametrize("how", ACTS)
def test_the_owner_says_off(j: Joined, how: str, stage: str) -> None:
    """Nothing on the wire is lost. A kill and a disarm stop tonight at any stage; a revoke stops tonight until
    the take is noted, and after that later nights only."""
    reach(j, stage)
    act(j, how)
    for _ in range(15):
        j.tick()
    rec = j.see(f"30 s after the owner's {how}, {stage}", probe=True)
    j.notes["split"] = j.lengths()
    assert rec["agree"], (rec["api"], rec["xs"])
    if how != "revoke" or stage == "issued":
        s.off(rec)


def test_a_revoke_during_the_session_and_how_long_the_order_service_stays_armed(j: Joined) -> None:
    """After a noted take a revoke ends later nights only. Followed to the close: for all that time the owner's
    switch says `off` and the order service takes entries."""
    reach(j, "after_ten")
    act(j, "revoke")
    j.walk(j.xs_at(11, 30), step=30)
    j.notes["an hour later"] = j.see("an hour after the revoke", probe=True)["xs"]["entry"]
    j.walk(j.xs_at(16, 0, 10), step=30)
    j.see("after the close")
    j.notes["split"] = j.lengths()


# ---- while the order service cannot read the api -----------------------------------------------------------------------------
# THE NAMED LIMIT: a disarm that the order service cannot read takes effect at its next good read,
# with no entry meanwhile. What must hold is asserted as ever, and the limit itself, the order service's own
# `armed` until that read, is a strict expected failure beside it. A Stop that cannot be written leaves no file, so the order
# service hears of it as it hears of a Disarm: the same limit. A kill, and a Stop whose file is there and was only not
# synced, are read from the kill folder by both sides: no limit.
UNREAD = "NAMED LIMIT: the order service holds its arming until its next good read of the api"
QUIET_OFF = {"disarm": lambda j: j.owner_disarm(), "stop_not_written": s.stop_not_written}  # told by the api alone
limit_unread = pytest.mark.xfail(strict=True, raises=NamedLimit, reason=UNREAD)


def cannot_read(j: Joined) -> None:
    j.faults.append(lambda key, q: httpx.ConnectError("down") if key == "gateway-1" else None)


def says_off_unread(j: Joined, off: Callable[[Joined], Any], secs: int, *, before: int = 0) -> list[dict[str, Any]]:
    """The api is unreachable for the order service; `before` seconds later the owner acts, and `secs` after that the api
    can be read again. From the first poll after the act no entry gets through, and with the first good read the arming is
    gone. Returns the limit's stretch."""
    cannot_read(j)
    if before:  # already from the first poll that cannot read the api, before the owner has done anything
        j.tick()
        rec = j.see("the first poll that cannot read the api, before the act", probe=True)
        assert rec["xs"]["entry"]["status"] == "refused", rec["xs"]
        j.walk(j.xs_clock.t + dt.timedelta(seconds=before - 2), step=2)
    at = j.xs_clock.t
    r = off(j)
    assert r.status_code in (200, 500), r.text
    for n in range(secs // 2):
        j.tick()
        if n < 3 or n % 15 == 0 or n == secs // 2 - 1:
            rec = j.see(f"{2 * (n + 1)} s after the act, the api still unreachable", probe=True)
            assert rec["xs"]["entry"]["status"] == "refused", rec["xs"]
    j.faults.clear()
    j.tick()
    s.off(j.see("the first good read", probe=True))
    j.notes["order service armed after the act, s"] = [
        (x["to"] - x["from"]).total_seconds() for x in j.spans if x["kind"] == XS_ONLY]  # fmt: skip
    return j.named_limit(UNREAD, since=at, at_most_s=secs + POLL_S)


def the_night_after_is_closed(j: Joined) -> None:
    j.walk(j.xs_at(16, 0, 10), step=600)
    assert not j.see("after the close")["xs"]["armed"]
    j.next_day()
    j.decide()
    j.walk(j.xs_at(9, 48))
    ask = j.request()
    assert ask.result == "refused" and "GRANT_STOPPED" in ask.codes, ask
    j.tick()
    s.did_not_arm(s.ten(j, "the night after, 10:00"), attempted=True)


@pytest.mark.parametrize("secs", [2, 4, 10, 30, 240])
@pytest.mark.parametrize("how", QUIET_OFF)
def test_the_api_answers_nothing_for_a_moment_after_the_owner_says_off(j: Joined, how: str, secs: int) -> None:
    """What must hold: no entry from the first poll after the act on, off at the first good read, and the night after
    stays closed. For 2 and 4 s there is no limit to name: the rule itself holds."""
    reach(j, "after_ten")
    shown = says_off_unread(j, QUIET_OFF[how], secs)
    assert secs > 4 or shown == [], shown
    the_night_after_is_closed(j)


@limit_unread
@pytest.mark.parametrize("secs", [10, 30, 240])
@pytest.mark.parametrize("how", QUIET_OFF)
def test_limit_the_order_service_stays_armed_until_its_next_good_read(j: Joined, how: str, secs: int) -> None:
    reach(j, "after_ten")
    shown = says_off_unread(j, QUIET_OFF[how], secs)
    if shown:
        raise NamedLimit(shown)


@pytest.mark.parametrize("how", ["revoke", "kill", "stop_not_synced", *QUIET_OFF])
def test_the_owner_says_off_while_the_order_service_cannot_read_the_api(j: Joined, how: str) -> None:
    """The api is unreachable for the order service for a minute already when the owner acts, and for four after it."""
    reach(j, "after_ten")
    if how in QUIET_OFF:
        says_off_unread(j, QUIET_OFF[how], 240, before=60)
        j.walk(j.xs_at(11, 30), step=10)
        s.off(j.see("an hour after the api is back", probe=True))
        return
    cannot_read(j)
    j.walk(j.xs_clock.t + dt.timedelta(seconds=60), step=2)
    if how == "stop_not_synced":
        assert s.stop_not_synced(j).status_code == 500
    else:
        act(j, how)
    j.tick()
    if how != "revoke":  # read from the kill folder at the next poll, with no api
        assert not j.r.gw.armed()
    j.walk(j.xs_clock.t + dt.timedelta(seconds=60), step=2)
    during = j.see("a minute after the act, the api still unreachable", probe=True)
    assert during["xs"]["entry"]["status"] == "refused", during["xs"]
    j.walk(j.xs_clock.t + dt.timedelta(seconds=180), step=2)
    j.faults.clear()
    j.walk(j.xs_at(11, 30), step=10)
    after = j.see("an hour after the api is back", probe=True)
    assert after["agree"], (after["api"], after["xs"])
    if how != "revoke":
        s.off(after)


# ---- the other direction: the order service stops itself, how long does the api show the arming -----------------------------
@pytest.mark.parametrize("report", ["delivered", "lost_once", "lost_for_a_minute"])
@pytest.mark.parametrize("how", ["fault", "restart"])
def test_the_order_service_stops_itself(j: Joined, how: str, report: str) -> None:
    """A fault is told as a disarm, a restart as a refusal of the take. The api shows an arming nobody holds until it
    hears: nobody trades on it, but the owner reads `armed` and cannot arm by hand. RULE CHANGED: the disarm
    report too is sent again until the api answers, after 5, 10 and 30 s and then every 60 s. Here, and only here, the
    long waits count: the api may show the arming for as long as a report is due, and not a poll longer."""
    reach(j, "after_ten")
    lost: list[str] = []

    def lose(key: str, q: httpx.Request) -> Any:
        if key != "gateway-1" or q.method != "POST" or q.url.path not in ("/ingest/disarm", s.TAKE):
            return None
        if report == "lost_once" and lost:
            return None
        lost.append(q.url.path)
        return httpx.ConnectError("down")

    if report != "delivered":
        j.faults.append(lose)
    j.fault() if how == "fault" else j.restart_xs()
    j.walk(j.xs_clock.t + dt.timedelta(seconds=60), step=2)
    j.faults.clear()
    j.walk(j.xs_clock.t + dt.timedelta(seconds=120), step=2)
    j.walk(j.xs_at(11, 30), step=30)
    rec = j.see("an hour later")
    by_hand = j.owner_arms()
    j.notes["the owner arms by hand"] = [by_hand.status_code, by_hand.json().get("codes")]
    j.notes["split"] = j.lengths()
    j.notes["disarm reports sent"] = [(e["xs_time"], e.get("status")) for e in j.posts("/ingest/disarm")]
    assert rec["xs"]["armed"] is False
    assert rec["agree"], (rec["api"], j.lengths())
    apart = max(((x["to"] - x["from"]).total_seconds() for x in j.spans if x["kind"] == API_ONLY), default=0.0)
    j.notes["the api showed the arming for"] = [apart, "allowed", j.report_due_s(len(lost), DISARM_WAITS_S)]
    assert len(lost) == {"delivered": 0, "lost_once": 1, "lost_for_a_minute": 4}[report], lost
    assert apart <= j.report_due_s(len(lost), DISARM_WAITS_S if how == "fault" else REPORT_WAITS_S)


@pytest.mark.parametrize("fault", ["kill_unreadable", "latch"])
def test_a_stop_seen_in_the_poll(join: Callable[..., Joined], fault: str) -> None:
    """An unreadable kill file and a latch disarm the automatic arming at the next poll, and the api is told."""
    j = join()
    reach(j, "after_ten")
    if fault == "kill_unreadable":
        (j.r.control / "ROOT").write_text("{")
        j.stamp_kill_folder()
    else:
        j.r.gw.latches.trip("day", j.day.isoformat(), "LATCH_DAY", j.xs_clock.t)
    j.tick()
    j.tick()
    rec = j.see("two polls after the stop", probe=True)
    s.off(rec)
    assert rec["xs"]["marker"] is not None, rec["xs"]
    assert rec["api"]["granted"] is False
