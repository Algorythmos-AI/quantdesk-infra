"""5. The rules agreed after the first joined run, each held against both real halves. Each test names its rule."""

from __future__ import annotations

import datetime as dt
import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from joined_tests import steps as s
from joined_tests.harness import REF, Joined
from quantdesk_execution.auto_arm import marker as marker_file
from quantdesk_execution.auto_arm.chain import REPORT_WAITS_S

SUSPENDED = "/ingest/auto_suspended"


def switch(j: Joined) -> dict[str, Any]:
    out: dict[str, Any] = j.api_state()["auto"]["switch"]
    return out


def report(j: Joined, taken: bool = True, codes: tuple[str, ...] = ()) -> Any:
    """A take report for tonight's arming, signed and sent by the order service's real client."""
    from quantdesk_execution.auto_arm import take

    rec = j.rows("arm")[-1]["record"]
    doc = take.report_doc(REF, j.day.isoformat(), rec["issued_at"], taken, codes, j.xs_clock.t)
    return j.r.gate.report_take(doc)


# ---- a late or withdrawn take is never answered 200 -------------------------------------------------------
def test_v4_1_a_take_reported_at_the_deadline_is_answered_422(j: Joined) -> None:
    s.issued(j)
    j.jump(j.xs_at(9, 59))
    assert report(j) == (422, ("NOT_TAKEN_BY_DEADLINE",))
    assert j.rows("arm_taken") == []


def test_v4_1_a_take_of_an_arming_withdrawn_before_the_deadline_is_answered_422(j: Joined) -> None:
    s.issued(j)
    assert report(j, taken=False, codes=("KILL_IN_FORCE",))[0] == 200
    j.jump(j.xs_clock.t + dt.timedelta(seconds=5))
    assert report(j) == (422, ("ARMING_WITHDRAWN",))


# ---- withdrawing needs no code -----------------------------------------------------------------------------
@pytest.mark.parametrize("granted", [True, False], ids=["granted", "nothing_granted"])
@pytest.mark.parametrize("body", [{"account_ref": REF}, {}], ids=["account_named", "no_account"])
def test_v4_9_the_owner_revokes_without_a_code(j: Joined, granted: bool, body: dict[str, str]) -> None:
    if granted:
        s.granted(j)
    r = j.w.client.post("/control/standing_revoke", json=body, headers=j.w.owner())
    assert r.status_code == 200 and r.json()["was_granted"] is granted, r.text
    assert j.api_state()["auto"]["granted"] is False


# ---- the marker told to the api, and the owner's switch --------------------------------------------
def test_v4_11_the_report_leaves_at_the_start_and_every_60_s(j: Joined) -> None:
    first = j.posts(SUSPENDED)
    assert [e["status"] for e in first] == [200] and first[0]["poll"] == 1, first  # with the very first poll
    assert first[0]["sent"] == {"schema": "quantdesk/auto_suspended@1", "account_ref": REF, "suspended": False,
                                "reason_code": None, "since": None, "ts": first[0]["sent"]["ts"]}  # fmt: skip
    s.granted(j)
    j.morning(9, 40)
    n = len(j.posts(SUSPENDED))
    j.walk(j.xs_at(9, 50), step=2)
    assert len(j.posts(SUSPENDED)) - n == 10, [e["xs_time"] for e in j.posts(SUSPENDED)[n:]]
    assert switch(j)["state"] == "on"


def test_v4_10_the_switch_says_off_on_and_suspended(j: Joined) -> None:
    said = {"before": switch(j)}
    s.granted(j)
    s.to_window(j)
    said["granted"] = switch(j)
    j.faults.append(s.lose("POST", "/ingest/disarm"))  # else the api ends the grant itself, and the word is `off`
    n = len(j.posts(SUSPENDED))
    j.fault()
    j.tick()  # a change of the marker is told at the very next poll, not a minute later
    said["suspended"] = switch(j)
    j.notes["switch"] = said
    assert len(j.posts(SUSPENDED)) == n + 1
    assert [said[k]["state"] for k in said] == ["off", "on", "suspended"], said
    assert said["suspended"]["reason_code"] == "CLOCK_SKEW" and said["suspended"]["since"] is not None
    j.faults.clear()
    j.walk(j.xs_at(9, 50), step=2)
    assert j.grant().status_code == 200  # the owner switches it on again: the order service clears, and says so
    j.walk(j.xs_at(9, 51), step=2)
    assert marker_file.read(j.r.data).present is False and switch(j)["state"] == "on"


def test_v4_10_the_switch_is_not_known_when_the_order_service_is_silent_for_180_s(j: Joined) -> None:
    s.granted(j)
    j.morning(9, 0)
    assert switch(j)["state"] == "on"
    at = j.xs_clock.t
    j.jump(at + dt.timedelta(seconds=180))
    assert switch(j)["state"] == "on"
    j.jump(at + dt.timedelta(seconds=181))
    assert switch(j)["state"] == "not_known"
    j.tick()
    assert switch(j)["state"] == "on"


def test_v4_10_the_switch_after_an_api_restart(j: Joined) -> None:
    """The report is held in the api's memory: `not_known` until the next one, a minute at most, and never `on`."""
    s.granted(j)
    j.morning(9, 0)
    j.restart_api()
    began = j.xs_clock.t
    assert switch(j)["state"] == "not_known"
    while switch(j)["state"] == "not_known":
        j.tick()
        assert (j.xs_clock.t - began).total_seconds() <= 62
    j.notes["not_known_for_s"] = (j.xs_clock.t - began).total_seconds()
    assert switch(j)["state"] == "on"


def test_v4_10_the_switch_without_the_gateway_keys_new_scope(j: Joined) -> None:
    """The owner did not add the scope word: the report is refused, the switch says not known, the night arms."""
    doc = json.loads(j.w.runtime.scopes_path.read_text())
    doc["keys"]["gateway-1"]["ingest"].remove("auto_suspended")
    j.w.runtime.scopes_path.write_text(json.dumps(doc))
    j.restart_api()
    s.confirmed(j)
    assert j.posts(SUSPENDED)[-1]["status"] == 403 and switch(j)["state"] == "not_known"
    s.on(s.ten(j))


# ---- do the figures match ----------------------------------------------------------------------
def test_v4_12_figures_match_follows_the_newest_readable_decision(j: Joined) -> None:
    def said() -> tuple[Any, bool]:
        a = j.api_state()["auto"]
        return a["figures_match"], a["figures_checked_at"] is not None

    assert said() == (None, False)  # no yes
    s.granted(j)
    assert said() == (None, False)  # a yes, and no decision yet
    j.morning(9, 40)
    j.decide(green=False, red=["disk_ok"])  # a red one says it too
    assert said() == (True, True)
    j.decide(figures_sha256="ef" * 32)
    assert said() == (False, True)
    j.decide(figures_sha256=None)
    assert said() == (None, True)
    auto = j.api_state()["auto"]
    assert auto["grant_figures"] == j.figures and auto["grant_figures_sha256"] == j.sha


# ---- the arming's figures against the yes's, compared at the take ------------------------------------------------
def rewrite_auto(j: Joined, **over: Any) -> Callable[[str, httpx.Request], Any]:
    """INJECTED on the wire to the order service: `auto` of the api's state with other fields."""

    def fault(key: str, q: httpx.Request) -> Any:
        if key != "gateway-1" or q.method != "GET" or q.url.path != "/control/state":
            return None
        st = j.api_state()
        st["auto"].update({k: v(st["auto"][k]) if callable(v) else v for k, v in over.items()})
        return httpx.Response(200, json=st)

    return fault


@pytest.mark.parametrize("name", ["per_trade_max_loss_usd", "max_gross_usd", "budgets", "missing", "none"])
def test_1635_an_arming_larger_than_the_yes_is_refused(j: Joined, name: str) -> None:
    """The real api issues from the yes's own figures, so this cannot come from it: the difference is injected."""

    def smaller(f: dict[str, Any]) -> Any:
        if name == "none":
            return None
        if name == "missing":
            return {k: v for k, v in f.items() if k != "max_positions"}
        if name == "budgets":
            return {**f, "budgets": [{**b, "usd": b["usd"] - 1} for b in f["budgets"]]}
        return {**f, name: f[name] - 1}

    s.issued(j)
    j.faults.append(rewrite_auto(j, grant_figures=smaller))
    j.tick()
    rec = j.see("the poll after the issue")
    assert "AUTO_FIGURES_DIFFER" in rec["xs"]["arm_refused"], rec["xs"]
    s.off(rec)
    s.did_not_arm(s.ten(j), attempted=True)


@pytest.mark.parametrize("granted", [False, None, "true", 1])
def test_1635_granted_must_be_exactly_true(j: Joined, granted: Any) -> None:
    s.issued(j)
    j.faults.append(rewrite_auto(j, granted=granted))
    j.tick()
    rec = j.see("the poll after the issue")
    assert "AUTO_NOT_GRANTED" in rec["xs"]["arm_refused"], rec["xs"]
    s.off(rec)


# ---- a refusal is always heard, up to the close -----------------------------------------------------------------
@pytest.mark.parametrize("hour", [(9, 58), (10, 30), (15, 55)], ids=lambda h: f"{h[0]:02d}{h[1]:02d}")
def test_1539_a_refusal_is_heard_until_the_close_and_does_not_block_the_owner(j: Joined, hour: tuple[int, int]) -> None:
    s.confirmed(j)
    j.walk(j.xs_at(*hour), step=30)
    j.walk(j.xs_clock.t + dt.timedelta(seconds=10), step=2)
    j.restart_xs()
    j.tick()
    last = j.posts(s.TAKE)[-1]
    assert last["sent"]["taken"] is False and last["sent"]["codes"] == ["AUTO_RESTART"] and last["status"] == 200, last
    rec = j.see("two seconds after the restart")
    assert rec["agree"] and not rec["api"]["armed"] and rec["api"]["granted"] is True, rec["api"]
    assert j.rows("disarm") == [], "a refusal is no disarm: the yes stands"
    r = j.owner_arms()
    assert r.status_code == 200, r.text
    j.tick()
    j.tick()
    mine = j.see("the owner armed by hand")
    assert mine["api"]["actor"] == "owner" and mine["xs"]["holds"] == "owner", (mine["api"], mine["xs"]["arm_refused"])


def test_1539_a_refusal_the_api_does_not_answer_is_sent_again_until_it_does(j: Joined) -> None:
    """RULE CHANGED (order service 31fd836, `REPORT_WAITS_S`): after 5, 10 and 30 s and then every minute; every 5 s
    before."""
    s.confirmed(j)
    j.walk(j.xs_at(11, 0), step=60)
    j.walk(j.xs_at(11, 0, 10), step=2)
    j.faults.append(s.lose("POST", s.TAKE, 503))
    n = len(j.posts(s.TAKE))
    j.restart_xs()
    j.walk(j.xs_at(11, 1, 10), step=1)
    during = j.posts(s.TAKE)[n:]
    assert len(during) == 4 and all(e["sent"]["taken"] is False for e in during), [e["xs_time"] for e in during]
    s.resent(during, REPORT_WAITS_S, step=1)
    split = j.see("a minute of 503")
    assert split["xs"]["armed"] is False  # the order service is the one that is not armed
    j.faults.clear()
    j.walk(j.xs_at(11, 0, 10) + dt.timedelta(seconds=j.report_due_s(4, REPORT_WAITS_S)), step=1)
    after = j.posts(s.TAKE)[n + len(during):]
    assert [e["status"] for e in after] == [200], after
    assert j.see("the api answers again")["agree"]


# ---- the order service's own start, and the arming's second ---------------------------------------------------------
@pytest.mark.parametrize("ahead", [1, 3, 5])
def test_1539_issued_up_to_5_s_ahead_waits_for_its_second(join: Callable[..., Joined], ahead: int) -> None:
    j = join(api_skew=ahead)
    s.issued(j)
    for _ in range(ahead + 1):
        j.tick(1)
    rec = j.see(f"{ahead + 1} s after the issue")
    s.on(rec)
    assert [e["sent"]["taken"] for e in j.posts(s.TAKE)] == [True]


def test_1539_nothing_is_taken_at_or_after_0959(j: Joined) -> None:
    """A take the api would still serve a second before: read for the first time at the order service's 09:59:00."""
    j2 = j
    s.issued(j2)
    j2.faults.append(s.lose("GET", "/control/state"))
    j2.walk(j2.xs_at(9, 58, 58), step=5)
    served = j2.api_state()  # the state as it was served in the last second
    j2.faults[:] = [lambda key, q: httpx.Response(200, json=served) if q.method == "GET" and key == "gateway-1" else None]
    j2.tick(2)
    rec = j2.see("09:59:00 a state served a second before is read")
    assert "AUTO_PAST_DEADLINE" in rec["xs"]["arm_refused"], rec["xs"]
    j2.faults.clear()
    j2.tick()
    s.did_not_arm(j2.see("09:59:02", probe=True), attempted=True)


# ---- the take belongs to the very yes it was made under --------------------------------------------------------------
@pytest.mark.parametrize("act", ["revoke", "newer_yes", "kill", "disarm"])
def test_1602_the_owner_acts_between_the_read_and_the_report(j: Joined, act: str) -> None:
    """The act lands after the order service read the arming and before its report arrives: the report is refused
    (`ARMING_WITHDRAWN`), and the order service lets the arming go. RULE CHANGED (a named
    limit: "a refused take report acts one poll later"): at the next poll, not in the same one. Until
    then the arming is not confirmed, so no entry passes."""
    s.issued(j)
    done: list[int] = []

    def between(key: str, q: httpx.Request) -> None:
        if q.url.path != s.TAKE or done:
            return
        done.append(1)
        if act == "kill":
            assert j.w.control("kill", {"scope": "root", "state": 1}).status_code == 200
            j.stamp_kill_folder()
        elif act == "disarm":
            assert j.w.control("disarm", {"account_ref": REF}).status_code == 200
        elif act == "newer_yes":
            from tests.unit import test_standing as api_t

            assert api_t.grant(j.w, account_ref=REF).status_code == 200
        else:
            r = j.w.client.post("/control/standing_revoke", json={"account_ref": REF}, headers=j.w.owner())
            assert r.status_code == 200

    j.faults.append(between)
    j.tick()
    first = j.posts(s.TAKE)[0]
    assert (first["status"], first["answer"]["codes"]) == (422, ["ARMING_WITHDRAWN"]), first
    same = j.see("the end of that same poll", probe=True)
    assert same["api"]["armed"] is False and same["xs"]["entry"]["status"] == "refused", same
    j.faults.clear()
    j.tick()
    s.off(j.see("the next poll"))
    s.did_not_arm(s.ten(j), attempted=True)


# ---- a confirmation older than the arming -----------------------------------------------------------------------------
@pytest.mark.parametrize("before", [1, 0], ids=["a_second_before_the_issue", "the_same_second"])
def test_1635_a_confirmation_counts_only_when_written_after_the_arming_was_issued(j: Joined, before: int) -> None:
    s.taken(j)
    issued = dt.datetime.fromisoformat(j.rows("arm")[-1]["record"]["issued_at"])
    j.tick(8)
    j.confirm(blind=True, ts=(issued - dt.timedelta(seconds=before)).isoformat())
    j.tick()
    _doc, res = j.enter()
    j.notes["entry"] = [res.status, list(res.codes)]
    if before:
        assert res.status == "refused" and "AUTO_UNCONFIRMED" in res.codes, res.codes
    else:
        assert res.status == "accepted", res.codes


# ---- reports leave at the END of a poll ------------------------------------------------------------------------------------
@pytest.mark.parametrize("taken", [True, False], ids=["a_take", "a_refusal"])
def test_reports_are_the_last_thing_a_poll_does(j: Joined, taken: bool) -> None:
    """The protective work of the poll that judged the arming comes before its report, and the report before the
    marker's; the state read is the poll's first word with the api, and the poll makes no second one."""
    s.issued(j)
    if not taken:
        j.faults.append(rewrite_auto(j, granted=False))
    gw = j.r.gw
    for name in ("_dne_rules", "_calendar_conditions", "_pages_ok", "_reconcile", "_latches", "_resolve_cleared"):
        real = getattr(gw, name)

        def seen(*a: Any, _name: str = name, _real: Any = real, **k: Any) -> Any:
            j.wire.append({"method": "WORK", "path": _name, "poll": j.polls})
            return _real(*a, **k)

        setattr(gw, name, seen)
    at = len(j.wire)
    j.walk(j.xs_clock.t + dt.timedelta(seconds=62), step=2)
    j.notes["order"] = [f"{e['method']} {e['path']}" for e in j.wire[at:] if e["poll"] == j.wire[at]["poll"]]
    for n in {e["poll"] for e in j.wire[at:]}:
        poll = [(e["method"], e["path"]) for e in j.wire[at:] if e["poll"] == n]
        assert poll[0] == ("GET", "/control/state") and [m for m, _ in poll].count("GET") == 1, poll
        posts = [i for i, (m, _) in enumerate(poll) if m == "POST"]
        work = [i for i, (m, _) in enumerate(poll) if m == "WORK"]
        assert work and all(p > max(work) for p in posts), poll
    first = [e["path"] for e in j.wire[at:] if e["poll"] == j.wire[at]["poll"] and e["method"] == "POST"]
    assert first[0] == s.TAKE and j.posts(s.TAKE)[0]["sent"]["taken"] is taken, first
