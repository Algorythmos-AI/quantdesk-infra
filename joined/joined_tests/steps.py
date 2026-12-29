"""The night's steps, shared by the joined tests. Each is what one party does; none looks inside the other half."""

from __future__ import annotations

import datetime as dt
import os
from typing import Any

import httpx
import pytest

from joined_tests.harness import Joined

TAKE = "/ingest/arm_taken"


def newer(there: bool, what: str) -> None:
    """A test of something a head may not have yet. On the heads of a round that names it, its absence is a failure and
    never a silent skip; `JOIN_OLDER=1` skips it, for a look at an older head."""
    if not there:
        (pytest.skip if os.environ.get("JOIN_OLDER") else pytest.fail)(f"this head has no {what}")


# ---- a Stop that fails ------------------------------------------------------------------------------------------------
STOP = {"scope": "root", "state": 3}


def stop_not_written(j: Joined, **over: Any) -> Any:
    """The owner presses Stop while the kill folder takes no new file (its mode, a real one, for this one request)."""
    folder = j.r.control
    mode = folder.stat().st_mode
    folder.chmod(0o555)
    try:
        r = j.w.control("kill", {**STOP, **over})
    finally:
        folder.chmod(mode)
    j.sample()
    return r


def stop_not_synced(j: Joined, **over: Any) -> Any:
    """The api's own fault (`test_standing_order.not_synced`), for this one request: the kill file stands in the folder,
    and the api still answers 500."""
    from tests.unit.test_standing_order import not_synced

    with pytest.MonkeyPatch.context() as mp:
        not_synced(mp)
        r = j.w.control("kill", {**STOP, **over})
    j.stamp_kill_folder()
    j.sample()
    return r


def stop_with(j: Joined, *faults: Any, **over: Any) -> Any:
    """Stop, under faults of the api's own tests, for this one request."""
    with pytest.MonkeyPatch.context() as mp:
        for f in faults:
            f(mp)
        r = j.w.control("kill", {**STOP, **over})
    j.sample()
    return r


def granted(j: Joined) -> None:
    g = j.grant()
    assert g.status_code == 200, g.text


def to_window(j: Joined, *, decide: bool = True, **decision: Any) -> None:
    """09:40 root decides (green unless `decision` says otherwise), then the clock walks to 09:48."""
    j.morning(9, 40)
    if decide:
        j.decide(**decision)
    j.walk(j.xs_at(9, 48))


def issued(j: Joined) -> None:
    """The owner's yes, a green decision and the host's one request, answered 200. Nothing polled since."""
    granted(j)
    to_window(j)
    ask = j.request()
    assert (ask.result, ask.status) == ("requested", 200), ask


def taken(j: Joined) -> None:
    issued(j)
    j.tick()
    assert j.r.gw.armed() and j.r.gw.arming is not None and j.r.gw.arming.actor == "auto.standing", j.r.gw.arm_refused


def confirmed(j: Joined) -> None:
    taken(j)
    j.tick(8)
    assert j.confirm() is True
    j.tick()
    assert j.r.chain._confirmed is True


def ten(j: Joined, label: str = "10:00") -> dict[str, Any]:
    """Walk through the 09:59 deadline to 10:00 (the host tries its confirm step on the way, as its unit does), then
    look at both sides and send one real entry intent."""
    while j.xs_clock.t < j.xs_at(10, 0):
        j.confirm()
        j.tick(min(5.0, (j.xs_at(10, 0) - j.xs_clock.t).total_seconds()))
    return j.see(label, probe=True)


def off(rec: dict[str, Any]) -> None:
    """Not armed anywhere, and the entry that was tried was refused."""
    assert rec["api"]["armed"] is False, rec["api"]
    assert rec["xs"]["armed"] is False, rec["xs"]
    assert rec["xs"].get("entry", {"status": "refused"})["status"] == "refused", rec["xs"]


def on(rec: dict[str, Any]) -> None:
    """Armed on both sides with the automatic arming, the night `taken`, and the entry that was tried accepted."""
    assert rec["api"]["armed"] is True and rec["api"]["actor"] == "auto.standing", rec["api"]
    assert rec["api"]["outcome"] == "taken" and rec["api"]["night"]["taken"] is True, rec["api"]
    assert rec["xs"]["armed"] is True and rec["xs"]["holds"] == "auto.standing", rec["xs"]
    assert rec["xs"].get("entry", {"status": "accepted"})["status"] == "accepted", rec["xs"]


def did_not_arm(rec: dict[str, Any], *, attempted: bool) -> None:
    off(rec)
    assert rec["api"]["outcome"] == "did_not_arm", rec["api"]
    assert rec["api"]["night"]["attempted"] is attempted and rec["api"]["night"]["judged"] is True, rec["api"]


def on_or_clock_limit(rec: dict[str, Any], *, apart: float) -> None:
    """The night armed on both sides. THE NAMED LIMIT: one server, one clock; services whose clocks differ are
    not catered for, but for an api up to 5 s ahead of the order service. With clocks `apart` a night that ends armed
    on NEITHER side is that limit (reported as `xfailed`, not as a pass); a night that ends armed on one side is a
    failure whatever the clocks, and so is any night with one clock."""
    assert rec["agree"], (rec["api"], rec["xs"])
    if apart and not rec["xs"]["armed"]:
        off(rec)
        pytest.xfail(f"NAMED LIMIT: clocks {apart:+g} s apart; the night armed on neither side")
    on(rec)


def taken_and_let_go(rec: dict[str, Any]) -> None:
    """RULE CHANGED: a night whose take was noted and that the order service let go afterwards stays `taken`,
    with `night.armed` false (before: `did_not_arm`). `did_not_arm` is left for `AUTO_UNCONFIRMED` and no noted take."""
    off(rec)
    night = rec["api"]["night"]
    assert (rec["api"]["outcome"], night["taken"], night["armed"]) == ("taken", True, False), rec["api"]


def resent(sends: list[dict[str, Any]], waits: tuple[float, ...], *, step: float) -> None:
    """RULE CHANGED (order service 31fd836, `REPORT_WAITS_S`; every 5 s before): one
    report without an answer is sent again after 5, 10 and 30 s and then every 60 s. Each gap is its wait, or up to one `step` of the walk more, never less and never longer."""
    at = [dt.datetime.strptime(e["xs_time"], "%H:%M:%S") for e in sends]
    gaps = [(b - a).total_seconds() for a, b in zip(at, at[1:], strict=False)]
    want = [waits[min(k, len(waits) - 1)] for k in range(len(gaps))]
    assert all(w <= g < w + step for g, w in zip(gaps, want, strict=True)), (gaps, want)


def lose(method: str, path: str, how: str | int = "request") -> Any:
    """A fault on the wire for the gateway's key: `request` (never arrives), `answer` (arrives, the answer is lost),
    or a fixed http status that is answered instead of the api."""

    def fault(key_id: str, q: httpx.Request) -> Any:
        if key_id != "gateway-1" or q.method != method or q.url.path != path:
            return None
        if how == "request":
            return httpx.ConnectError("down")
        if how == "answer":
            return "lose_answer"
        return httpx.Response(int(how), json={"error": "INJECTED", "codes": ["INJECTED"]})

    return fault
