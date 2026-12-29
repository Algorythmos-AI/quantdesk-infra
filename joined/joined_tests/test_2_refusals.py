"""2. Each refusal, one at a time, both real halves on one clock. Every test ends at 10:00 New York with one look at
both sides and one real entry intent, and asserts what the rules say: nothing armed anywhere, or the arming in
force on both sides."""

from __future__ import annotations

import datetime as dt
import json
import shutil
from typing import Any

import pytest
from quantdesk_core.kill import KillFiles

from joined_tests import steps as s
from joined_tests.harness import ITEMS, Joined
from quantdesk_execution.auto_arm import marker as marker_file
from quantdesk_execution.auto_arm.chain import REPORT_WAITS_S
from unit import auto_arm_rig as xs_rig

OTHER_SHA = "ef" * 32


def refused_ask(j: Joined, *want: str, status: int = 422) -> Any:
    ask = j.request()
    assert ask.result == "refused" and ask.status == status, ask
    for code in want:
        assert code in ask.codes, ask
    return ask


# ---- the grant ---------------------------------------------------------------------------------------------------
def test_no_grant(j: Joined) -> None:
    j.sha = "cd" * 32  # the hash the host holds for the owner's file; the api holds no grant at all
    s.to_window(j)
    refused_ask(j, "NO_GRANT")
    j.tick()
    assert j.posts(s.TAKE) == []  # the order service was never served an arming
    s.did_not_arm(s.ten(j), attempted=True)


def test_grant_revoked_before_the_ask(j: Joined) -> None:
    s.granted(j)
    j.jump(j.xs_clock.t + dt.timedelta(minutes=5))
    assert j.revoke().status_code == 200
    s.to_window(j)
    refused_ask(j, "NO_GRANT")
    j.tick()
    rec = s.ten(j)
    s.did_not_arm(rec, attempted=True)
    assert rec["api"]["granted"] is False


# ---- the decision ------------------------------------------------------------------------------------------------
def test_decision_missing_the_requester_sends_nothing(j: Joined) -> None:
    s.granted(j)
    s.to_window(j, decide=False)
    ask = j.request()
    assert ask.result == "no_decision" and ask.status is None, ask
    assert j.posts("/control/auto_arm") == []
    s.did_not_arm(s.ten(j), attempted=False)


def test_decision_missing_the_api_refuses_a_request_that_reaches_it(j: Joined) -> None:
    s.granted(j)
    s.to_window(j, decide=False)
    r = j.ask_direct()
    assert r.status_code == 422 and "NO_DECISION" in r.json()["codes"], r.text
    j.tick()
    s.did_not_arm(s.ten(j), attempted=True)


RED = {
    "green_false": {"green": False, "red": ["account_flat"],
                    "items": {**dict.fromkeys(ITEMS, True), "account_flat": "position"}},
    "one_item_not_true_but_green": {"items": {**dict.fromkeys(ITEMS, True), "clock_ok": "skew"}},
    "nineteen_items": {"items": dict.fromkeys(ITEMS[:-1], True)},
    "no_session_fields": {"session_kind": ..., "session_close": ...},
    "nested_session_object": {"session_kind": ..., "session_close": ...,
                              "session": {"kind": "full", "close": "2026-12-01T16:00:00-05:00"}},
}  # fmt: skip


@pytest.mark.parametrize("how", RED)
def test_decision_red(j: Joined, how: str) -> None:
    s.granted(j)
    s.to_window(j, **RED[how])
    refused_ask(j, "DECISION_RED")
    j.tick()
    s.did_not_arm(s.ten(j), attempted=True)


def test_decision_for_another_date_the_requester_sends_nothing(j: Joined) -> None:
    """Today's file holds yesterday's date."""
    s.granted(j)
    s.to_window(j, ny_date="2026-11-30")
    ask = j.request()
    assert ask.result == "no_decision", ask
    s.did_not_arm(s.ten(j), attempted=False)


def test_decision_for_another_date_the_api_refuses_a_request_that_reaches_it(j: Joined) -> None:
    s.granted(j)
    s.to_window(j, ny_date="2026-11-30")
    r = j.ask_direct()
    assert r.status_code == 422 and "DECISION_NOT_TODAY" in r.json()["codes"], r.text
    j.tick()
    s.did_not_arm(s.ten(j), attempted=True)


def test_only_yesterdays_decision_file_is_there(j: Joined) -> None:
    s.granted(j)
    s.to_window(j, _file="2026-11-30.json", ny_date="2026-11-30")
    assert j.request().result == "no_decision"
    r = j.ask_direct()
    assert r.status_code == 422 and "NO_DECISION" in r.json()["codes"], r.text
    s.did_not_arm(s.ten(j), attempted=True)


def test_request_for_another_account(j: Joined) -> None:
    """The requester is run for an account that is not this api's. Refused, and by the rules not the night's
    attempt; what the night then comes to is recorded."""
    from quantdesk_execution.auto_arm import requester

    s.granted(j)
    s.to_window(j)
    got = requester.request(j.job, "paper-other", j.decisions, j.state_dir, j.host_clock.t)
    assert got.result == "refused" and "UNKNOWN_ACCOUNT_REF" in got.codes, got
    j.tick()
    rec = j.see("09:48 after the refused request")
    assert rec["api"]["night"]["attempted"] is False
    s.off(rec)
    s.did_not_arm(s.ten(j), attempted=False)


@pytest.mark.parametrize("ref", ["paper-other", None, ..., 7], ids=["another", "null", "left_out", "a_number"])
def test_decision_that_does_not_name_this_account(j: Joined, ref: Any) -> None:
    """RULE CHANGED: the decision carries `account_ref`; missing or another's is `DECISION_ACCOUNT_DIFFERS`.
    (Before, the file carried no account and this test only asked that both sides agree.)"""
    s.granted(j)
    s.to_window(j, account_ref=ref)
    refused_ask(j, "DECISION_ACCOUNT_DIFFERS")
    j.tick()
    s.did_not_arm(s.ten(j), attempted=True)


@pytest.mark.parametrize("close", ["2026-12-01T16:00:01-05:00", "2026-12-01T16:30:00-05:00", "2026-12-02T16:00:00-05:00",
                                   "2026-12-01T09:47:00-05:00", "16:00", "2026-12-01T16:00:00"])  # fmt: skip
def test_decision_with_a_late_or_unusable_session_close(j: Joined, close: str) -> None:
    s.granted(j)
    s.to_window(j, session_close=close)
    refused_ask(j, "DECISION_RED")
    j.tick()
    s.did_not_arm(s.ten(j), attempted=True)


def test_decision_whose_session_differs_from_the_apis_calendar(j: Joined) -> None:
    s.granted(j)
    s.to_window(j, session_kind="half", session_close="2026-12-01T13:00:00-05:00")
    refused_ask(j, "DECISION_SESSION_DIFFERS")
    j.tick()
    s.did_not_arm(s.ten(j), attempted=True)


def test_decision_figures_hash_differs_from_the_grants(j: Joined) -> None:
    s.granted(j)
    s.to_window(j, figures_sha256=OTHER_SHA)
    refused_ask(j, "DECISION_FIGURES_DIFFER")
    j.tick()
    s.did_not_arm(s.ten(j), attempted=True)


def test_decision_stale_sixteen_minutes_old(j: Joined) -> None:
    s.granted(j)
    j.morning(9, 38)
    j.decide()
    j.walk(j.xs_at(9, 54, 30))
    refused_ask(j, "DECISION_STALE")
    j.tick()
    s.did_not_arm(s.ten(j), attempted=True)


# ---- a second ask ------------------------------------------------------------------------------------------------
def test_second_ask_the_same_day_changes_nothing(j: Joined) -> None:
    s.confirmed(j)
    again = j.request()
    assert again.result == "already_sent", again  # the requester's own mark
    direct = j.ask_direct()
    assert direct.status_code == 409 and direct.json()["error"] == "ALREADY_ATTEMPTED", direct.text
    shutil.rmtree(j.state_dir)  # the requester's state folder lost: its mark is gone
    j.state_dir.mkdir()
    refused_ask(j, "ALREADY_ATTEMPTED", status=409)
    j.tick()
    assert len(j.rows("arm")) == 1 and len(j.posts(s.TAKE)) == 1
    s.on(s.ten(j))


def test_second_ask_after_a_refused_first(j: Joined) -> None:
    s.granted(j)
    s.to_window(j, green=False, red=["disk_ok"], items={**dict.fromkeys(ITEMS, True), "disk_ok": "full"})
    refused_ask(j, "DECISION_RED")
    j.tick(30)
    j.decide()  # now green
    assert j.request().result == "already_sent"
    r = j.ask_direct()
    assert r.status_code == 409, r.text
    j.tick()
    s.did_not_arm(s.ten(j), attempted=True)


# ---- a kill, a disarm or the marker before the take ----------------------------------------------------------------
def never_served(j: Joined) -> None:
    """RULE CHANGED: an arming whose take is not noted is no longer served once a kill is in force. So the
    order service does not refuse it with `KILL_IN_FORCE` (as before): it never sees it, sends no report, and its
    night's try is not used; it writes its marker for the kill all the same. The api records the end at 09:59."""
    j.tick()
    rec = j.see("09:48:02 after the first poll")
    s.off(rec)
    assert rec["api"]["night"]["attempted"] and rec["xs"]["arm_refused"] == [] and j.posts(s.TAKE) == [], rec["xs"]
    assert rec["xs"]["marker"] == "KILL", rec["xs"]
    end = s.ten(j)
    s.did_not_arm(end, attempted=True)
    assert end["xs"]["marker"] == "KILL" and end["api"]["granted"] is False and j.posts(s.TAKE) == []
    assert [r["codes"] for r in j.rows("auto_withdrawn")] == [["NOT_TAKEN_BY_DEADLINE"]]


def test_kill_by_the_owner_through_the_api_between_issue_and_take(j: Joined) -> None:
    s.issued(j)
    assert j.owner_kill().status_code == 200
    never_served(j)


def test_kill_on_the_host_between_issue_and_take(j: Joined) -> None:
    """`qd-kill` on the host: a kill file in the shared folder, no row at the api."""
    s.issued(j)
    j.r.kill(1)
    j.stamp_kill_folder()
    never_served(j)


def test_kill_set_and_cleared_on_the_host_between_issue_and_take(j: Joined) -> None:
    """No file is left: only the folder's time of last change says it happened."""
    s.issued(j)
    j.r.kill(1)
    kills = KillFiles(j.r.control, j.r.engines[0], engines=j.r.engines)
    kills.clear("root", "host", "HOST", j.xs_clock.t, seen=kills.look("root").seen)
    xs_rig.touch(j.r)
    j.tick()
    rec = j.see("09:48:02 after the first poll")
    assert not rec["xs"]["armed"], rec["xs"]
    s.off(rec)
    end = s.ten(j)
    s.did_not_arm(end, attempted=True)
    assert end["xs"]["marker"] is not None and end["api"]["granted"] is False


def test_disarm_by_the_owner_through_the_api_between_issue_and_take(j: Joined) -> None:
    s.issued(j)
    assert j.owner_disarm().status_code == 200
    j.tick()
    rec = j.see("09:48:02 after the first poll")
    s.off(rec)
    assert j.posts(s.TAKE) == []  # the order service was never served the arming
    end = s.ten(j)
    s.did_not_arm(end, attempted=True)
    assert end["xs"]["marker"] is None and end["api"]["granted"] is False  # the owner's disarm stops the grant


def test_the_order_services_own_disarm_before_the_take_reported(j: Joined) -> None:
    s.granted(j)
    s.to_window(j)
    j.fault()  # 09:48, before the request: the order service stops itself
    assert j.posts("/ingest/disarm") == []
    # CHANGED IN THE SOURCE ONLY (31fd836, `disarm_report.py`; no ruling found): told by the next poll, not at once
    j.tick()
    assert [e["status"] for e in j.posts("/ingest/disarm")] == [200]
    ask = j.request()
    j.tick()
    rec = j.see("09:48:04 after the request and a poll")
    rec["note"] = f"request: {ask.result} {ask.status} {list(ask.codes)}"
    assert ask.result == "refused" and "GRANT_STOPPED" in ask.codes, ask
    s.off(rec)
    end = s.ten(j)
    s.did_not_arm(end, attempted=True)
    assert end["xs"]["marker"] == "CLOCK_SKEW" and end["api"]["granted"] is False


def test_the_order_services_own_disarm_and_the_request_between_two_polls(j: Joined) -> None:
    """The stop comes after one poll and the request before the next: the api has not heard of it and issues."""
    s.granted(j)
    s.to_window(j)
    j.fault()
    ask = j.request()
    assert ask.result == "requested", ask
    j.tick()
    s.off(j.see("09:48:02 the poll that tells the stop"))
    s.did_not_arm(s.ten(j), attempted=True)


def test_the_order_services_own_disarm_before_the_take_report_lost(j: Joined) -> None:
    """The api never hears of the stop and issues; the order service alone must refuse, and say so."""
    s.granted(j)
    s.to_window(j)
    j.faults.append(s.lose("POST", "/ingest/disarm"))
    j.fault()
    ask = j.request()
    assert ask.result == "requested", ask
    j.tick()
    rec = j.see("09:48:02 after the first poll")
    assert "AUTO_SUSPENDED" in rec["xs"]["arm_refused"], rec["xs"]
    (report,) = j.posts(s.TAKE)
    assert report["sent"]["taken"] is False and "AUTO_SUSPENDED" in report["sent"]["codes"] and report["status"] == 200
    s.off(rec)
    end = s.ten(j)
    s.did_not_arm(end, attempted=True)
    assert end["xs"]["marker"] == "CLOCK_SKEW"


@pytest.mark.parametrize("how", ["empty", "garbage", "no_ts"])
def test_suspended_marker_that_cannot_be_cleared_present_before_the_take(j: Joined, how: str) -> None:
    s.granted(j)
    body = {"empty": "", "garbage": "{", "no_ts": json.dumps({"code": "LATCH_DAY"})}[how]
    (j.r.data / marker_file.FILE).write_text(body)
    s.to_window(j)
    assert j.request().result == "requested"
    j.tick()
    rec = j.see("09:48:02 after the first poll")
    assert "AUTO_SUSPENDED" in rec["xs"]["arm_refused"], rec["xs"]
    s.off(rec)
    s.did_not_arm(s.ten(j), attempted=True)


@pytest.mark.parametrize("polled", [True, False], ids=["polled_before_the_yes", "yes_before_the_first_poll"])
def test_suspended_marker_older_than_the_grant(j: Joined, polled: bool) -> None:
    """A stop the afternoon before, then the owner's new yes: `switched on again`. RULE CHANGED (a named limit:
    "a yes given while the order service is down or cannot read the api must be given again"): with no
    read of the api between the stop and the yes the marker stays, and the night is refused `AUTO_SUSPENDED`."""
    marker_file.write(j.r.data, "CLOCK_SKEW", j.xs_clock.t - dt.timedelta(hours=1))
    if polled:
        j.tick()
        j.tick()
        s.confirmed(j)
        rec = s.ten(j)
        s.on(rec)
        assert rec["xs"]["marker"] is None
        return
    s.issued(j)
    j.tick()
    assert "AUTO_SUSPENDED" in j.see("the first poll after the issue")["xs"]["arm_refused"]
    rec = s.ten(j)
    s.did_not_arm(rec, attempted=True)
    assert rec["xs"]["marker"] == "CLOCK_SKEW" and rec["api"]["granted"] is True


def test_suspended_marker_newer_than_the_grant_present_before_the_take(j: Joined) -> None:
    s.granted(j)
    j.morning(9, 40)
    marker_file.write(j.r.data, "LATCH_DAY", j.xs_clock.t)  # left by a stop the api never heard of
    j.decide()
    j.walk(j.xs_at(9, 48))
    assert j.request().result == "requested"
    j.tick()
    rec = j.see("09:48:02 after the first poll")
    assert "AUTO_SUSPENDED" in rec["xs"]["arm_refused"], rec["xs"]
    s.off(rec)
    s.did_not_arm(s.ten(j), attempted=True)


# ---- the take report ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("how", ["request", 500, 502, 503, 408, 429])
def test_take_report_never_reaches_the_api(j: Joined, how: Any) -> None:
    """Unanswered (the request is lost), or answered by something in between with a 5xx or a `later`."""
    j.faults.append(s.lose("POST", s.TAKE, how))
    s.taken(j)
    j.tick(8)
    assert j.confirm() is False  # the api does not show it as taken: root writes no confirmation
    early = j.see("09:48:10 taken, unreported")
    _doc, res = j.enter()
    assert res.status == "refused", res.codes
    early["note"] = f"entry refused {list(res.codes)}"
    assert early["agree"]
    end = s.ten(j)
    takes = [e for e in j.posts(s.TAKE) if e["sent"]["taken"] is True]
    s.resent(takes, REPORT_WAITS_S, step=8)
    assert len(takes) == 14 and takes[-1]["xs_time"] < "09:59:00", "a take is told only until 09:59"
    assert "ARM_TAKE_REPORT_FAILED" in j.r.pages
    s.did_not_arm(end, attempted=True)
    assert end["xs"]["marker"] is None and end["api"]["granted"] is True and j.rows("disarm") == []


def test_take_report_reaches_the_api_and_every_answer_is_lost(j: Joined) -> None:
    j.faults.append(s.lose("POST", s.TAKE, "answer"))
    s.taken(j)
    j.tick(8)
    wrote = j.confirm()
    early = j.see("09:48:10 taken; the api noted it; the order service has no answer")
    early["note"] = f"confirmation written: {wrote}"
    end = s.ten(j)
    assert end["agree"], (end["api"], end["xs"])
    s.off(end)


def test_take_report_answer_lost_once_then_delivered(j: Joined) -> None:
    j.faults.append(s.lose("POST", s.TAKE, "answer"))
    s.taken(j)
    j.faults.clear()
    j.tick(8)
    assert j.confirm() is True
    j.tick()
    assert [e["answer"]["status"] for e in j.posts(s.TAKE) if "answer" in e][-1] in ("duplicate", "stored")
    s.on(s.ten(j))


def test_take_report_answered_5xx_three_times_then_delivered(j: Joined) -> None:
    j.faults.append(s.lose("POST", s.TAKE, 503))
    s.taken(j)
    j.tick(5)
    j.tick(5)
    j.faults.clear()
    j.tick(5)
    assert j.confirm() is True
    j.tick()
    s.on(s.ten(j))


def test_take_report_answered_403_the_gateway_key_has_no_arm_taken_scope(j: Joined) -> None:
    """The real api's own 4xx: the scope is the owner's step and it was not done."""
    doc = json.loads(j.w.runtime.scopes_path.read_text())
    doc["keys"]["gateway-1"]["ingest"].remove("arm_taken")
    j.w.runtime.scopes_path.write_text(json.dumps(doc))
    j.restart_api()
    s.issued(j)
    j.tick()
    (report,) = j.posts(s.TAKE)
    assert report["status"] == 403, report
    j.tick()
    rec = j.see("09:48:04 after the refused report")
    assert not rec["xs"]["armed"] and "ARM_TAKE_REPORT_REFUSED" in j.r.pages, (rec["xs"], j.r.pages)
    end = s.ten(j)
    s.did_not_arm(end, attempted=True)
    assert end["xs"]["marker"] is None and j.rows("disarm") == []


@pytest.mark.parametrize("status", [400, 401, 404, 409, 422])
def test_take_report_answered_4xx(j: Joined, status: int) -> None:
    j.faults.append(s.lose("POST", s.TAKE, status))
    s.issued(j)
    j.tick()
    j.tick()
    rec = j.see("09:48:04 after the refused report")
    assert not rec["xs"]["armed"], rec["xs"]
    # RULE CHANGED: the refused take is never sent again, and the order service, which lets the arming go,
    # says that once: a refusal of its own (answered here with the same 4xx, so it too is never sent again).
    sent = [(e["sent"]["taken"], e["sent"]["codes"]) for e in j.posts(s.TAKE)]
    assert sent == [(True, []), (False, ["ARM_TAKE_REPORT_REFUSED"])], sent
    end = s.ten(j)
    s.did_not_arm(end, attempted=True)
    assert end["xs"]["marker"] is None and len(j.posts(s.TAKE)) == 2


def test_take_report_answered_422_by_the_real_api_ts_ahead(j: Joined) -> None:
    """The real api's own 422 on a take report (`AHEAD_OF_CLOCK`): see also the clock tests."""
    s.issued(j)
    real = j.r.chain.now
    j.r.chain.now = lambda: real() + dt.timedelta(seconds=120)  # only the report's `ts` is touched
    j.tick()
    j.r.chain.now = real
    (report,) = j.posts(s.TAKE)
    assert report["status"] == 422 and report["answer"]["error"] == "AHEAD_OF_CLOCK", report
    j.tick()
    s.did_not_arm(s.ten(j), attempted=True)


# ---- nothing taken by 09:59 --------------------------------------------------------------------------------------
def test_nothing_taken_by_0959_the_order_service_cannot_read_the_api(j: Joined) -> None:
    s.granted(j)
    s.to_window(j)
    j.faults.append(s.lose("GET", "/control/state"))
    assert j.request().result == "requested"
    j.walk(j.xs_at(9, 58, 58), step=5)
    before = j.see("09:58:58")
    assert before["api"]["armed"] is True and before["xs"]["armed"] is False  # issued, served, not taken
    j.walk(j.xs_at(10, 0, 30), step=5)
    j.faults.clear()
    j.tick()
    j.tick()
    end = j.see("10:00:34 the order service reads the api again", probe=True)
    s.did_not_arm(end, attempted=True)
    assert j.posts(s.TAKE) == [] and end["xs"]["marker"] is None and end["api"]["granted"] is True
    assert [r["codes"] for r in j.rows("auto_withdrawn")] == [["NOT_TAKEN_BY_DEADLINE"]]


def test_nothing_taken_by_0959_the_order_service_is_down(j: Joined) -> None:
    """No order-service process at all from 09:47 to 10:01."""
    s.granted(j)
    s.to_window(j)
    assert j.request().result == "requested"
    j.jump(j.xs_at(10, 1))
    j.restart_xs()
    j.r.gw.poll()
    j.tick()
    end = j.see("10:01:02 a new order-service process", probe=True)
    s.did_not_arm(end, attempted=True)
    assert j.posts(s.TAKE) == [] and end["xs"]["marker"] is None


# ---- restarts ----------------------------------------------------------------------------------------------------
def test_restart_of_the_order_service_between_issue_and_take(j: Joined) -> None:
    """Nothing was in force when it restarted: the new process takes the arming. RULE CHANGED: before its first
    reconcile it waits, without using the night's try; so not at its first poll, but within three."""
    s.issued(j)
    j.restart_xs()
    j.tick()
    first = j.see("09:48:02 the new process polled")
    assert first["xs"]["arm_refused"] == [] and j.posts(s.TAKE) == [], first["xs"]
    j.tick()
    j.tick()
    rec = j.see("09:48:06 the new process polled three times")
    assert rec["xs"]["armed"] is True, rec["xs"]
    j.tick(8)
    assert j.confirm() is True
    j.tick()
    s.on(s.ten(j))


@pytest.mark.parametrize("at", [(9, 48), (9, 54, 30)], ids=["issued_0948", "issued_095430"])
def test_restart_under_a_new_name_while_the_old_lease_runs(j: Joined, at: tuple[int, ...]) -> None:
    """A new process has a holder name of its own, so the old one's lease (120 s) still runs: it waits for it,
    up to 150 s from its start, without using the night's try, and then takes the arming."""
    s.granted(j)
    j.morning(9, 40)
    j.decide()
    j.walk(j.xs_at(*at))
    assert j.request().result == "requested"
    j.r.holder = "execution.serve.second"
    j.restart_xs()
    j.walk(j.xs_clock.t + dt.timedelta(seconds=100), step=2)
    waiting = j.see("100 s after the restart")
    assert waiting["xs"]["armed"] is False and waiting["xs"]["arm_refused"] == [] and j.posts(s.TAKE) == [], waiting["xs"]
    j.walk(j.xs_clock.t + dt.timedelta(seconds=40), step=2)
    assert j.see("140 s after the restart")["xs"]["armed"] is True
    s.on(s.ten(j))


def test_restart_of_the_order_service_between_take_and_report(j: Joined) -> None:
    """Taken, the report not yet delivered, then a new process: it must not hold the arming (never restored), it
    writes the marker, and the api must not show an arming either."""
    j.faults.append(s.lose("POST", s.TAKE))
    s.taken(j)
    j.faults.clear()
    j.restart_xs()
    j.tick()
    rec = j.see("09:48:04 the new process polled")
    assert rec["xs"]["armed"] is False and rec["xs"]["marker"] == "AUTO_RESTART", rec["xs"]
    s.off(rec)
    end = s.ten(j)
    s.did_not_arm(end, attempted=True)


def test_restart_of_the_order_service_after_take_report_and_confirmation(j: Joined) -> None:
    s.confirmed(j)
    j.restart_xs()
    j.tick()
    rec = j.see("09:48:14 the new process polled")
    assert rec["xs"]["armed"] is False and rec["xs"]["marker"] == "AUTO_RESTART", rec["xs"]
    s.off(rec)
    s.taken_and_let_go(s.ten(j))


def test_restart_of_the_order_service_after_ten(j: Joined) -> None:
    s.confirmed(j)
    j.walk(j.xs_at(10, 30), step=30)
    j.restart_xs()
    j.tick()
    j.tick()
    rec = j.see("10:30:04 the new process polled", probe=True)
    assert rec["xs"]["armed"] is False and rec["xs"]["marker"] == "AUTO_RESTART", rec["xs"]
    s.taken_and_let_go(rec)


def test_restart_of_the_api_between_issue_and_take(j: Joined) -> None:
    s.issued(j)
    j.restart_api()
    j.tick()
    j.tick(8)
    assert j.confirm() is True
    j.tick()
    s.on(s.ten(j))


def test_restart_of_the_api_between_take_and_confirmation(j: Joined) -> None:
    s.taken(j)
    j.restart_api()
    j.tick(8)
    assert j.confirm() is True
    j.tick()
    s.on(s.ten(j))


def test_restart_of_the_api_after_the_confirmation_and_again_after_ten(j: Joined) -> None:
    s.confirmed(j)
    j.restart_api()
    j.tick()
    rec = s.ten(j)
    s.on(rec)
    j.restart_api()
    j.walk(j.xs_at(10, 5), step=30)
    after = j.see("10:05 after a second api restart")
    assert after["api"]["armed"] and after["xs"]["armed"] and after["api"]["outcome"] == "taken"


def test_api_down_while_the_order_service_holds_the_arming(j: Joined) -> None:
    """The api cannot be read from 09:50 to 10:02; then it is back with the same state."""
    s.confirmed(j)
    j.walk(j.xs_at(9, 50))
    j.faults.append(lambda key, q: __import__("httpx").ConnectError("down") if key == "gateway-1" else None)
    j.walk(j.xs_at(10, 2), step=5)
    _doc, res = j.enter()
    during = j.see("10:02 the api unreachable for 12 minutes")
    during["note"] = f"entry {res.status} {list(res.codes)}"
    assert res.status == "refused", res.codes
    j.faults.clear()
    j.tick()
    j.tick()
    rec = j.see("10:02:04 the api is back", probe=True)
    assert rec["agree"], rec
