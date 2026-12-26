"""Two nights asked for on 26 December. 1: a disarm, a disarm file that is damaged, a restart, and then the next automatic
arming through the real api: refused. 2: the owner's Disarm in the same moment as the night's request: the night stays
off, whichever of the two the api takes first."""

from __future__ import annotations

import datetime as dt
import threading
import zlib
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from sqlalchemy import text

from joined_tests import steps as s
from joined_tests.harness import REF, Joined
from joined_tests.test_7_never import reach, the_night_after_is_closed
from quantdesk_execution.auto_arm import marker as marker_file
from tests.unit.test_standing_order import waiting

DAMAGE = {"empty": "", "torn": "{", "null": "null", "gone": None}


@pytest.mark.parametrize("damage", DAMAGE)
@pytest.mark.parametrize("how", ["owner", "fault", "fault_the_api_never_hears"])
def test_after_a_disarm_a_damaged_file_and_a_restart_the_next_night_is_refused(j: Joined, how: str, damage: str) -> None:
    """`fault_the_api_never_hears`: every report of the stop is lost, also on the night after, so the api still holds
    the yes and issues; the order service alone must refuse it, with its damaged file."""
    reach(j, "after_ten")
    if how == "fault_the_api_never_hears":
        j.faults.append(
            lambda key, q: httpx.ConnectError("down")
            if q.method == "POST" and q.url.path in ("/ingest/disarm", "/ingest/auto_suspended")
            else None
        )
    if how == "owner":
        assert j.owner_disarm().status_code == 200
    else:
        j.fault()
    j.tick()
    j.tick()
    assert not j.r.gw.armed()
    file = j.r.data / "disarms.json"
    j.notes["the file before the damage"] = file.read_text(encoding="utf-8") if file.exists() else None
    if DAMAGE[damage] is None:
        file.unlink(missing_ok=True)
    else:
        file.write_text(str(DAMAGE[damage]), encoding="utf-8")
    j.restart_xs()
    for _ in range(3):
        j.tick()
    s.off(j.see("after the restart", probe=True))
    j.walk(j.xs_at(16, 0, 10), step=600)
    j.next_day()
    j.decide()
    j.walk(j.xs_at(9, 48))
    ask = j.request()
    j.notes["the night after, the request"] = [ask.result, ask.status, list(ask.codes)]
    j.tick()
    rec = j.see("the night after, the poll after the request", probe=True)
    if how == "fault_the_api_never_hears":
        assert ask.result == "requested", ask
        assert "AUTO_SUSPENDED" in rec["xs"]["arm_refused"], rec["xs"]
    else:
        assert ask.result == "refused" and "GRANT_STOPPED" in ask.codes, ask
    if how != "owner":
        assert marker_file.read(j.r.data).present, "the order service's own marker is gone"
    assert rec["xs"]["armed"] is False and rec["xs"]["entry"]["status"] == "refused", rec["xs"]
    s.did_not_arm(s.ten(j, "the night after, 10:00"), attempted=True)


def in_turn(j: Joined, *sent: tuple[str, Callable[[], Any]]) -> dict[str, Any]:
    """Both requests wait for the api's one lock in this order, and then it is given back: a real race on Postgres."""
    if j.w.engine.dialect.name != "postgresql":
        pytest.skip("two writers at once are Postgres's")
    got: dict[str, Any] = {}

    def one(name: str, send: Callable[[], Any]) -> threading.Thread:
        return threading.Thread(target=lambda: got.update({name: send()}))

    threads = [one(*x) for x in sent]
    with j.w.engine.connect() as c:
        c.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": zlib.crc32(b"audit") - 2**31})
        try:
            for n, th in enumerate(threads, 1):
                th.start()
                waiting(j.w, n)
        finally:
            c.rollback()
    for th in threads:
        th.join(60)
    assert len(got) == len(sent), got
    return got


@pytest.mark.parametrize("first", ["disarm", "request"])
def test_the_owner_disarms_while_the_night_is_being_asked_for(j: Joined, first: str) -> None:
    s.granted(j)
    s.to_window(j)
    both: list[tuple[str, Callable[[], Any]]] = [
        ("disarm", lambda: j.w.control("disarm", {"account_ref": REF})), ("request", j.request)]  # fmt: skip
    got = in_turn(j, *(both if first == "disarm" else both[::-1]))
    j.sample()
    ask = got["request"]
    j.notes["answers"] = [got["disarm"].status_code, ask.result, ask.status, list(ask.codes)]
    assert got["disarm"].status_code == 200, got["disarm"].text
    if first == "disarm":
        assert ask.result == "refused" and "GRANT_STOPPED" in ask.codes, ask
    else:
        assert (ask.result, ask.status) == ("requested", 200), ask
    j.tick()
    s.off(j.see("the first poll after both", probe=True))
    assert j.posts(s.TAKE) == [], "the order service was served an arming"
    s.did_not_arm(s.ten(j), attempted=True)
    j.walk(j.xs_clock.t + dt.timedelta(minutes=30), step=30)
    s.off(j.see("half an hour later", probe=True))
    the_night_after_is_closed(j)
