"""11. The final round: what a Stop that fails says, word for word; an arm, a yes and a Clear that a Stop overtook; a report
that is given up and answered late, on the source's own send threads; and a night in which the order service loses its
database. (A failed Stop while the order service cannot read the api stands in `test_7_never.py`, with the Disarm's.)

The database that is lost here is the order service's own (its lease store, a double that raises at once). The api's
database, the real Postgres of these tests, stays up."""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from joined_tests import steps as s
from joined_tests.harness import API_ONLY, POLL_S, REAL_S, REF, Hold, Joined
from joined_tests.test_7_never import reach
from quantdesk_api import control
from quantdesk_execution import api_client, runtime
from quantdesk_execution.auto_arm import chain as chain_module
from quantdesk_execution.auto_arm import marker as marker_file
from tests.unit import test_standing as api_t
from tests.unit import test_standing_order as api_order

DISARM = "/ingest/disarm"


# ---- a) what a Stop that fails says, and does -----------------------------------------------------------------------------
# The codes are typed from the api's README ("A kill that cannot be written"), not taken from its tests.
YES, ARMING = "STANDING_YES_ENDED", "ARMING_ENDED"


def nothing(j: Joined) -> None:
    j.morning(9, 40)


def a_yes(j: Joined) -> None:
    s.granted(j)
    j.morning(9, 40)


def own_arming(j: Joined) -> None:
    j.morning(10, 30)
    assert j.owner_arms().status_code == 200
    j.tick()
    assert j.r.gw.armed()


BEFORE = {"nothing": (nothing, []), "a_yes": (a_yes, [YES]), "issued": (s.issued, [YES, ARMING]),
          "confirmed": (s.confirmed, [YES, ARMING]), "own_arming": (own_arming, [ARMING])}  # fmt: skip


def no_lock(j: Joined, **over: Any) -> Any:
    s.newer(hasattr(api_order, "no_lock"), "kill folder without a lock (api 14cfabb)")
    return s.stop_with(j, api_order.no_lock, **over)


HOW = {"not_written": (s.stop_not_written, "NO_KILL_IN_FORCE"), "no_lock": (no_lock, "NO_KILL_IN_FORCE"),
       "not_synced": (s.stop_not_synced, "KILL_3_IN_FORCE")}  # fmt: skip


@pytest.mark.parametrize("before", BEFORE)
@pytest.mark.parametrize("how", HOW)
def test_a_stop_that_fails_says_what_ended_and_writes_the_disarm_whatever_was_armed(j: Joined, how: str, before: str) -> None:
    first, ended = BEFORE[before]
    first(j)
    j.jump(j.xs_clock.t + dt.timedelta(seconds=1))
    stop, there = HOW[how]
    r = stop(j)
    assert (r.status_code, r.json()["error"], r.json()["codes"]) == (
        500, "KILL_WRITE_FAILED", ["KILL_WRITE_FAILED", there, *ended]), r.text  # fmt: skip
    (row,) = j.rows("disarm")  # with nothing armed too: for what is still on its way
    assert row["cause"] == "KILL_WRITE_FAILED" and row["record"]["account_ref"] == REF and j.rows("kill") == []
    j.tick()
    rec = j.see("the next poll", probe=True)
    s.off(rec)
    assert rec["api"]["granted"] is False and rec["api"]["kill"] == (3 if how == "not_synced" else None), rec["api"]


def test_a_stop_of_one_engine_that_fails_ends_the_whole_desk(j: Joined) -> None:
    s.confirmed(j)
    r = s.stop_not_written(j, scope="engine", engine=j.r.engines[0], state=1)
    assert r.status_code == 500 and r.json()["codes"] == ["KILL_WRITE_FAILED", "NO_KILL_IN_FORCE", YES, ARMING], r.text
    j.tick()
    s.off(j.see("the next poll", probe=True))


def test_a_stop_that_fails_and_writes_no_row_either_says_so_and_both_sides_stay_armed(j: Joined) -> None:
    """Neither the kill file nor the disarm can be written. Nothing has ended, the answer says that, and the two sides still
    agree. The owner's Disarm, once the database takes rows again, ends it on both."""
    s.confirmed(j)
    r = s.stop_with(j, api_order.read_only, api_order.no_row)
    assert r.status_code == 500 and r.json()["codes"] == [
        "KILL_WRITE_FAILED", "NO_KILL_IN_FORCE", "STANDING_YES_NOT_ENDED", "ARMING_NOT_ENDED"], r.text  # fmt: skip
    assert "Disarm" in str(r.json()["errors"])
    j.tick()
    rec = j.see("the next poll")
    assert rec["agree"] and rec["xs"]["armed"] and rec["api"]["granted"] is True, rec
    assert j.owner_disarm().status_code == 200
    j.tick()
    s.off(j.see("a poll after the Disarm", probe=True))


# ---- a) an arm, a yes and a Clear that a Stop overtook ----------------------------------------------------------------------
SINCE = "STOP_SINCE_REQUEST"


def overtaken(j: Joined, send: Callable[[], Any], meanwhile: Callable[[], Any], *, spent: bool = False) -> Any:
    """`send`'s request is held inside the api after its first look, before its code is spent (`spent`: right after);
    `meanwhile` is done and answered, and the order service polls; then the request goes on. The api's own way to hold it."""
    s.newer(hasattr(api_order, "held_up"), "look for a Stop since the request (api 14cfabb, 1aa39df)")

    def then(_w: Any) -> None:
        j.jump(j.xs_clock.t + dt.timedelta(seconds=1))  # the kill folder's time is on this clock: never the same second
        out = meanwhile()
        assert out is None or out.status_code in (200, 500), out.text
        j.tick(1)

    hold = api_order.after_the_commit if spent else api_order.held_up
    r = hold(j.w, lambda _w: send(), then)
    j.sample()
    return r


def host_kill(j: Joined, state: int = 1) -> None:
    j.r.kill(state)
    j.stamp_kill_folder()


def host_kill_and_clear(j: Joined) -> None:
    from quantdesk_core.kill import KillFiles

    host_kill(j)
    KillFiles(j.r.control, j.r.engines[0], engines=j.r.engines).clear("root", "host", "HOST", j.xs_clock.t)
    j.stamp_kill_folder()


STOPS: dict[str, Callable[[Joined], Any]] = {
    "disarm": lambda j: j.owner_disarm(), "kill": lambda j: j.owner_kill(), "stop_not_written": s.stop_not_written,
    "stop_not_synced": s.stop_not_synced, "host_kill": host_kill, "host_kill_and_clear": host_kill_and_clear,
}  # fmt: skip
NO_KILL_LEFT = ("disarm", "stop_not_written", "host_kill_and_clear")


def refused(r: Any, error: str, *also: str) -> None:
    assert (r.status_code, r.json()["error"], r.json()["codes"]) == (422, error, [SINCE, *also]), r.text


@pytest.mark.parametrize("how", STOPS)
def test_an_arm_that_a_stop_overtook_arms_neither_side(j: Joined, how: str) -> None:
    j.morning(10, 30)
    spent = api_t.counter(j.w)
    refused(overtaken(j, j.owner_arms, lambda: STOPS[how](j)), "ARM_REFUSED")
    assert api_t.counter(j.w) == spent and j.rows("arm") == []
    j.tick()
    s.off(j.see("a poll after the refusal", probe=True))
    r = j.owner_arms()  # still wanted: asked again
    j.tick()
    if how in NO_KILL_LEFT:
        assert r.status_code == 200, r.text
        rec = j.see("asked again, a poll later", probe=True)
        assert rec["agree"] and rec["xs"]["armed"], rec
    else:
        assert r.json()["codes"] == ["KILL_IN_FORCE"], r.text
        s.off(j.see("asked again under the kill", probe=True))


@pytest.mark.parametrize("how", [*STOPS, "revoke"])
def test_a_yes_that_a_stop_overtook_opens_no_night(j: Joined, how: str) -> None:
    """Pressed in the evening, held up, and overtaken: the night that follows is closed, and a yes given again opens the
    next one, but for a kill that still stands."""
    spent = api_t.counter(j.w)
    refused(overtaken(j, j.grant, lambda: j.revoke() if how == "revoke" else STOPS[how](j)), "GRANT_REFUSED")
    assert api_t.counter(j.w) == spent and j.rows("standing_grant") == []
    j.sha = "ab" * 32  # the host has figures of its own; no yes carries them
    j.morning(9, 40)
    j.decide()
    j.walk(j.xs_at(9, 48))
    ask = j.request()
    assert ask.result == "refused", ask
    j.tick()
    s.did_not_arm(s.ten(j), attempted=True)
    j.walk(j.xs_at(17, 0), step=600)
    if how not in NO_KILL_LEFT and how != "revoke":
        assert j.grant().json()["codes"] == ["KILL_IN_FORCE"]
        return
    s.granted(j)
    j.tick()
    j.next_day()
    j.decide()
    j.walk(j.xs_at(9, 48))
    assert j.request().result == "requested"
    j.tick()
    s.on(s.ten(j, "the next night, 10:00"))


@pytest.mark.parametrize("what", ["arm", "yes", "clear"])
def test_the_same_request_held_up_with_no_stop_in_between_is_accepted(j: Joined, what: str) -> None:
    """The control for the three: it is the Stop that refuses them, not the wait."""
    if what == "yes":
        assert overtaken(j, j.grant, lambda: None).status_code == 200
        s.to_window(j)
        assert j.request().result == "requested"
        j.tick()
        s.on(s.ten(j))
        return
    j.morning(10, 30)
    if what == "clear":
        assert j.owner_kill().status_code == 200
        j.tick()
        assert overtaken(j, j.owner_kill_clear, lambda: None).status_code == 200
        j.tick(31)  # the next code
        assert j.owner_arms().status_code == 200
    else:
        assert overtaken(j, j.owner_arms, lambda: None).status_code == 200
    j.tick()
    rec = j.see("a poll later", probe=True)
    assert rec["agree"] and rec["xs"]["armed"] and rec["xs"]["entry"]["status"] == "accepted", rec


def lower_stop(j: Joined) -> None:
    """A Stop with less than what is in force: refused, and the owner's last word all the same. It writes no row and no
    file; its mark is the kill folder's time, which is looked for here, before the harness puts its own time there."""
    before = j.r.control.stat().st_mtime_ns
    r = j.w.control("kill", {**s.STOP, "state": 1})
    assert (r.status_code, r.json()["codes"]) == (409, ["KILL_WOULD_LOWER"]), r.text
    assert j.r.control.stat().st_mtime_ns != before, "a refused lower Stop left no mark"


# the Stop, and the kill it leaves over the older kill 1 (over 2 for the lower Stop)
CLEAR_STOPS: dict[str, tuple[Callable[[Joined], Any], int]] = {
    "a_higher_kill": (lambda j: j.w.control("kill", s.STOP), 3),
    "the_same_kill_again": (lambda j: j.w.control("kill", {**s.STOP, "state": 1}), 1),
    "stop_not_written": (s.stop_not_written, 1), "disarm": (lambda j: j.owner_disarm(), 1),
    "host_kill": (lambda j: host_kill(j, 3), 3), "a_lower_stop": (lower_stop, 2),
}  # fmt: skip


@pytest.mark.parametrize("spent", [False, True])
@pytest.mark.parametrize("how", CLEAR_STOPS)
def test_a_clear_that_a_stop_overtook_leaves_the_kill_on_both_sides(j: Joined, how: str, spent: bool) -> None:
    """Under an older kill the owner sends a Clear. After it the kill that the Stop left stands, for the api and for the
    order service; the next Clear, of a kill the owner has now seen, opens both. RULE CHANGED (api 3d63f28): a Clear whose
    code was spent when the Stop came says so (`STEP_UP_SPENT`), and then too a Stop counts that failed, was refused as
    lower than what is in force, or was a Disarm (before: only one that wrote a kill)."""
    s.newer(hasattr(control, "CODE_SPENT"), "last look at the rows right before a Clear (api 3d63f28)")
    j.morning(10, 30)
    stop, left = CLEAR_STOPS[how]
    assert j.w.control("kill", {**s.STOP, "state": 2 if how == "a_lower_stop" else 1}).status_code == 200
    j.stamp_kill_folder()
    j.tick(31)

    def stamped() -> Any:
        r = stop(j)
        j.stamp_kill_folder()
        return r

    before = api_t.counter(j.w)
    also = ["STEP_UP_SPENT"] if spent else []
    refused(overtaken(j, j.owner_kill_clear, stamped, spent=spent), "KILL_CLEAR_REFUSED", *also)
    assert (api_t.counter(j.w) != before) is spent
    j.tick()
    assert j.api_state()["kill"]["root"]["state"] == left
    assert j.owner_arms().json()["codes"] == ["KILL_IN_FORCE"]
    rec = j.see("a poll after the refused Clear", probe=True)
    s.off(rec)
    assert any("KILL" in c for c in rec["xs"]["entry"]["codes"]), rec["xs"]
    j.tick(31)
    assert j.owner_kill_clear().status_code == 200
    j.tick(31)
    r = j.owner_arms()
    assert r.status_code == 200, r.text
    j.tick()
    rec = j.see("cleared again, armed by hand", probe=True)
    assert rec["agree"] and rec["xs"]["entry"]["status"] == "accepted", rec


# ---- c) a report that is given up and answered late, on the source's own threads ---------------------------------------------
# Two limits end a send that has no answer. The api client's own is 3 s of real time (`api_client.TOTAL_S`): the send is
# back with no answer before the service's next poll but one, and the report leaves again at the first poll 5 s after it
# left, 6 s with a poll every 2 s. The service's second net is `LEFT_S`, 10 s: it counts only where the client itself does
# not come back, which is made here by raising the client's limit. Late answers come after either.
GIVEN_UP = {"client_gave_up_at_3_s": 6, "poll_gave_up_at_10_s": 10}  # the second send leaves so long after the first


def held(j: Joined, path: str, *, before: bool, by: str) -> Hold:
    """The first report to `path` is held: before the api reads it, or with the api's answer on its way back."""
    hold, used = Hold(before=before, outlasts=by == "poll_gave_up_at_10_s"), []
    gate = {s.TAKE: j.r.gate_take, DISARM: j.r.gate_disarm}[path]
    gate.total_s = 10 * REAL_S if hold.outlasts else api_client.TOTAL_S

    def fault(key: str, q: httpx.Request) -> Any:
        if key != "gateway-1" or q.method != "POST" or q.url.path != path or used:
            return None
        used.append(True)
        return hold

    j.faults.append(fault)
    j.r.use_threads()
    return hold


def second_send(j: Joined, path: str, by: str) -> None:
    """The first send has been given up, and the report leaves again: when, `GIVEN_UP` says, and not a poll sooner."""
    assert (api_client.TOTAL_S, chain_module.REPORT_WAITS_S[0], chain_module.LEFT_S) == (3, 5, 10)
    for gate in (j.r.gate_take, j.r.gate_disarm):
        gate.total_s = REAL_S  # for the sends from here on; the first one's limit was read when it left
    first = j.posts(path)[0]["xs_time"]
    for _ in range(int(GIVEN_UP[by] / POLL_S) - 1):
        j.tick()
    assert len(j.posts(path)) == 1, "sent again before the first was given up"
    j.tick()
    assert len(j.posts(path)) == 2
    a, b = (dt.datetime.strptime(x, "%H:%M:%S") for x in (first, j.posts(path)[1]["xs_time"]))
    assert (b - a).total_seconds() == GIVEN_UP[by], (first, j.posts(path)[1]["xs_time"])
    sent = [e["sent"] for e in j.posts(path)]
    assert sent[0] == sent[1]


LATE = pytest.mark.parametrize("before", [True, False], ids=["it_reached_the_api_late", "its_answer_came_late"])
BY = pytest.mark.parametrize("by", GIVEN_UP)


@BY
@LATE
def test_the_take_is_given_up_and_answered_late(j: Joined, before: bool, by: str) -> None:
    """The api notes the take once, says yes to the same take said again, and the late answer changes nothing."""
    s.issued(j)
    hold = held(j, s.TAKE, before=before, by=by)
    j.tick()
    assert hold.there.wait(60) and j.r.gw.armed()
    second_send(j, s.TAKE, by)
    j.tick()
    assert [e.get("status") for e in j.posts(s.TAKE)] == [None if before else 200, 200]
    j.see("the second send answered, the first still out")
    hold.release()
    assert [e.get("status") for e in j.posts(s.TAKE)] == [200, 200], j.posts(s.TAKE)
    j.tick()
    (row,) = j.rows("arm_taken")
    assert row["record"]["taken"] is True
    j.confirm()
    s.on(s.ten(j))
    j.walk(j.xs_at(10, 5), step=2)
    assert len(j.posts(s.TAKE)) == 2 and "ARM_TAKE_REPORT_REFUSED" not in j.r.pages, j.r.pages
    assert j.lengths(API_ONLY) == []


@BY
@LATE
def test_the_disarm_is_given_up_and_answered_late(j: Joined, before: bool, by: str) -> None:
    """The order service stops itself. The api hears of it from the second send, the owner arms by hand, and the first one,
    landing only then, ends nothing: the api takes it for the report it has."""
    reach(j, "after_ten")
    hold = held(j, DISARM, before=before, by=by)
    j.fault()
    j.tick()
    assert hold.there.wait(60)
    second_send(j, DISARM, by)
    j.tick()
    s.off(j.see("the second send answered, the first still out"))
    assert j.owner_arms().status_code == 200
    j.tick()
    assert j.r.gw.armed()
    hold.release()
    assert [e.get("status") for e in j.posts(DISARM)] == [200, 200], j.posts(DISARM)
    j.walk(j.xs_clock.t + dt.timedelta(seconds=120), step=2)
    rec = j.see("two minutes after the late one landed", probe=True)
    assert rec["agree"] and rec["xs"]["armed"] and rec["xs"]["holds"] == "owner", rec
    assert len(j.posts(DISARM)) == 2 and len(j.rows("disarm")) == 1
    over = [x["seconds"] for x in j.lengths(API_ONLY)]
    assert all(x <= chain_module.LEFT_S + 2 * POLL_S for x in over), over


# ---- d) the order service loses its database under an automatic arming -----------------------------------------------------
LATCH = "database_lost"


def database_lost(j: Joined, *, for_s: int) -> dict[str, Any]:
    """The lease store raises at every ask from now on, for `for_s` seconds. The order service must hold its latch 45 s
    after its last good renewal, and be off with it. Returns when the latch and the disarm came."""
    s.newer(hasattr(runtime, "lease_store") and LATCH in _standing(), "database rule")
    good = j.xs_clock.t  # the poll that has just been made renewed the lease
    assert j.r.gw.armed()
    j.r.lease_store.down = True
    came = None
    while (j.xs_clock.t - good).total_seconds() < for_s:
        j.tick()
        lost = (j.xs_clock.t - good).total_seconds()
        latched = LATCH in j.r.gw.latches.active(j.day)
        assert latched is not j.r.gw.armed(), "the latch and the disarm come together"
        if latched and came is None:
            came = lost
        if lost <= 6 or lost % 30 == 0:
            rec = j.see(f"{lost:.0f} s after the last good renewal", probe=True)
            assert rec["xs"]["entry"]["status"] == "refused", rec["xs"]
    assert came is not None and 45 <= came < 45 + POLL_S, came
    j.r.lease_store.down = False
    return {"latched after s": came, "pages": list(j.r.pages)}


def _standing() -> tuple[str, ...]:
    from quantdesk_execution.risk import latches

    return tuple(latches.STANDING)


def told(j: Joined) -> None:
    """The api has the disarm, of the latch, from the order service, and the marker with the latch's own name."""
    (row,) = j.rows("disarm")
    assert row["record"]["reason_code"] == "LATCH" and row["actor"] != "owner", row
    assert [e["status"] for e in j.posts(DISARM)] == [200]
    m = marker_file.read(j.r.data)
    assert m.present and m.code == "LATCH_DATABASE_LOST", m
    sent = [e["sent"] for e in j.posts("/ingest/auto_suspended")]
    assert sent and sent[-1]["suspended"] is True and sent[-1]["reason_code"] == "LATCH_DATABASE_LOST", sent[-1:]


@pytest.mark.parametrize("stage", ["confirmed", "after_ten"])
def test_the_database_is_lost_under_an_automatic_arming(j: Joined, stage: str) -> None:
    """The night itself: the latch, the disarm and the api told, with no trade open. The store comes back after three minutes
    and nothing is armed again by itself."""
    reach(j, stage)
    j.notes["lost"] = database_lost(j, for_s=180)
    told(j)
    assert "LATCH_DATABASE_LOST" in j.r.pages and "DATABASE_LOST_NO_TRADE" in j.r.pages, j.r.pages
    s.off(j.see("the store is back", probe=True))
    j.walk(j.xs_at(10, 45), step=2)
    s.off(j.see("10:45", probe=True))
    assert j.lengths(API_ONLY) == []


def test_the_database_is_lost_with_a_trade_open(j: Joined) -> None:
    """The same with a trade of the automatic arming: it is closed under the rule, and the night ends as without one."""
    reach(j, "after_ten")
    doc, res = j.enter()
    assert res.status == "accepted", res.codes
    t = j.r.trade(doc)
    j.r.b.fill(t.entry_cid, "10.00")
    j.tick()
    assert t.held == res.detail["qty"] > 0, (t.held, res)  # the gateway sizes it down to the grant's figures, and says so
    j.r.fill_sells_when_sleeping(doc["symbol"])
    j.notes["lost"] = database_lost(j, for_s=180)
    told(j)
    j.walk(j.xs_clock.t + dt.timedelta(seconds=60), step=2)
    assert t.held == 0 and t.exit_reason == "DATABASE_LOST", (t.held, t.exit_reason)
    s.off(j.see("the store is back", probe=True))


CLEARED = ["nothing", "the_latch_alone", "the_yes_alone", "the_latch_then_the_yes", "the_yes_then_the_latch"]


@pytest.mark.parametrize("host_reads", [True, False], ids=["host_red", "host_green"])
@pytest.mark.parametrize("done", CLEARED)
def test_the_night_after_a_lost_database_is_closed_until_the_owner_has_cleared_it(j: Joined, done: str, host_reads: bool) -> None:
    """The rule: the owner removes the latch's file, then gives a new yes. Either alone opens nothing, with a host that
    reads the marker and with one that does not. Nothing is written about the other order; both acts are the owner's own, so
    the night may run, and what is asked of it is that both sides then say the same."""
    reach(j, "after_ten")
    database_lost(j, for_s=60)
    j.walk(j.xs_at(17, 0), step=600)
    acts = [x for x in done.split("_") if x in ("latch", "yes")]
    for act in acts:
        if act == "latch":
            (j.r.data / "latches" / LATCH).unlink()
        else:
            assert j.grant().status_code == 200
        j.tick(60)
    j.walk(j.xs_at(17, 10), step=60)
    j.next_day()
    shut = marker_file.read(j.r.data).present or LATCH in j.r.gw.latches.active(j.day)
    j.decide(**({"green": False, "red": ["not_suspended"]} if host_reads and shut else {}))
    j.walk(j.xs_at(9, 48))
    ask = j.request()
    j.tick()
    end = s.ten(j, "the night after, 10:00")
    end["note"] = f"request: {ask.result} {ask.status} {list(ask.codes)}"
    if done == "the_latch_then_the_yes":
        s.on(end)
        return
    if done == "the_yes_then_the_latch":
        assert end["agree"], end
        (s.on if end["xs"]["marker"] is None else s.off)(end)
        return
    s.off(end)
    assert end["agree"] and end["api"]["outcome"] == "did_not_arm", end
