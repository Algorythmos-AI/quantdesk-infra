"""The nights the frozen release must end as "did not arm", each through the host's real script (`qd-auto-arm`, `qd-arm-decide`),
the real requester, api and order service: no yes was ever given, the owner's scope words were not added, live data is
missing, and the marker of a drill's kill still stands after its Clear with no new yes.

Each test first shows that its fault is really there; that the same night arms without it is `test_host_the_good_night`."""

from __future__ import annotations

import datetime as dt
import json
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from joined_tests import steps as s
from joined_tests.harness import ITEMS, LOCK, Joined
from joined_tests.test_4_days import after_the_yes
from joined_tests.test_8_host import told
from joined_tests.test_b_final import host_kill_and_clear
from quantdesk_execution.auto_arm import marker as marker_file
from tests.unit import test_standing as api_t

pytestmark = pytest.mark.skipif(not os.environ.get("JOIN_INFRA"), reason="no infra folder was given to run.py")


@pytest.fixture
def h(join: Callable[..., Joined], tmp_path: Path) -> Any:
    from joined_tests.host import HostNight

    return HostNight(join, tmp_path)


def red_only(h: Any, *items: str) -> None:
    """The day's decision is red on exactly these items: its own list `red` names them and no other, and its `items` hold the
    twenty names and no other, each true but these."""
    d = h.decision()
    assert d["green"] is False and sorted(d["red"]) == sorted(items), d
    assert set(d["items"]) == set(ITEMS) and len(set(ITEMS)) == (21 if LOCK else 20), d
    assert {k: v for k, v in d["items"].items() if v is not True} == dict.fromkeys(items, False), d


def never_armed(h: Any, *, attempted: bool = False, codes: tuple[str, ...] = ("NOT_ARMED",)) -> None:
    """Nothing armed on either side at 10:00 and at 10:20, and a real entry is refused for want of an arming."""
    j = h.j
    j.walk(max(j.xs_at(10, 0, 5), j.xs_clock.t), step=2)
    s.did_not_arm(j.see("10:00", probe=True), attempted=attempted)
    h.advance(1200)
    end = j.see("20 minutes later", probe=True)
    s.did_not_arm(end, attempted=attempted)
    assert end["agree"] and set(codes) <= set(end["xs"]["entry"]["codes"]), end
    assert [r for r in j.rows("arm") if r["actor"] == "auto.standing"] == [] or attempted, "an automatic arming was made"


# ---- no yes ------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("figures", ["figures_file_there", "no_figures_file"])
def test_no_night_no_yes_was_ever_given(h: Any, figures: str) -> None:
    j = h.j
    if figures == "figures_file_there":
        j.figures = {k: v for k, v in api_t.grant_body(j.w).items() if k in api_t.FIGURES}
        h._figures()
    else:  # the host's double puts a figures file of its own there: without this line the fault never happened
        (h.w.srv / "policy" / "paper-figures.json").unlink()
    j.morning(9, 40)
    assert j.rows("standing_grant") == [] and j.api_state()["auto"]["granted"] is False
    h.night()
    red_only(h, "figures_match")
    told(h, "did_not_arm", "figures_match", request=None)
    want = "no standing yes" if figures == "figures_file_there" else "figures file not readable"
    assert want in h.result.telegram[0], h.result.telegram
    assert "request" not in [a["verb"] for a in h.asked], h.asked
    never_armed(h)


# ---- no scopes -----------------------------------------------------------------------------------------------------------
def scopes(j: Joined, change: Callable[[dict[str, Any]], object]) -> None:
    doc = json.loads(j.w.runtime.scopes_path.read_text())
    change(doc["keys"])
    j.w.runtime.scopes_path.write_text(json.dumps(doc))
    j.restart_api()


def none_added(keys: dict[str, Any]) -> None:
    """The file as it is before the owner's step: no nightly key, and neither new word for the order service's."""
    del keys["auto-arm"]
    keys["gateway-1"]["ingest"] = [x for x in keys["gateway-1"]["ingest"] if x not in ("arm_taken", "auto_suspended")]


def test_no_night_no_scope_was_added(h: Any) -> None:
    """The requester's key has no scope at all: the host cannot read the api's state, so its decision is red."""
    j = h.j
    h.granted()
    scopes(j, none_added)
    j.morning(9, 40)
    assert j.job.last_auto() is None
    h.night()
    red_only(h, "figures_match")
    h.j.notes["message"] = h.result.telegram
    assert {a["verb"] for a in h.asked} == {"state"} and all(a["rc"] != 0 or not a["said"] for a in h.asked), h.asked
    told(h, "did_not_arm", "figures_match", request=None)
    never_armed(h)


def test_no_night_the_nightly_key_may_read_but_not_ask(h: Any) -> None:
    j = h.j
    h.granted()
    scopes(j, lambda keys: keys["auto-arm"].update(control=[]))
    j.morning(9, 40)
    h.night()
    assert h.decision().get("green") is True, h.decision()
    asked = [a for a in h.asked if a["verb"] == "request"]
    assert len(asked) == 1 and asked[0]["said"][-1]["status"] == 403, asked
    assert h.outcome()["outcome"] == "did_not_arm" and len(h.result.telegram) == 1, h.outcome()
    never_armed(h)


def test_no_night_the_order_service_may_not_report_its_take(h: Any) -> None:
    j = h.j
    h.granted()
    scopes(j, lambda keys: keys["gateway-1"]["ingest"].remove("arm_taken"))
    j.morning(9, 40)
    h.night()
    assert [e["status"] for e in j.posts(s.TAKE)][:1] == [403], j.posts(s.TAKE)
    assert h.outcome()["outcome"] == "did_not_arm" and len(h.result.telegram) == 1, h.outcome()
    never_armed(h, attempted=True)


def test_the_third_scope_word_alone_missing_does_not_stop_the_night(h: Any) -> None:
    """NOT a night that does not arm: without `auto_suspended` alone the night arms (the ruled behaviour, `test_v4_10`), and
    the host, which cannot learn the switch, tells the owner that it is not known."""
    j = h.j
    h.granted()
    scopes(j, lambda keys: keys["gateway-1"]["ingest"].remove("auto_suspended"))
    j.morning(9, 40)
    h.night()
    doc = h.outcome()
    assert (doc["outcome"], doc["reasons"]) == ("not_established", ["switch_not_known"]) and len(h.result.telegram) == 1, doc
    s.on(j.see("after the script ended", probe=True))


# ---- live data missing -----------------------------------------------------------------------------------------------
def without(name: str) -> Callable[[Any], None]:
    def put(h: Any) -> None:
        names = [n for n in "entitlement stream_sip stream_opra halts budget calendar".split() if n != name]
        h.w.market_data(checks=[{"name": n, "status": "ok", "code": None, "observed_at": "@NOW@"} for n in names])

    return put


DATA: dict[str, Callable[[Any], None]] = {
    "both_streams_down": lambda h: h.w.market_data(stream_sip="down", stream_opra="down"),
    "no_entitlement": lambda h: h.w.market_data(entitlement="down"),
    "halts_down": lambda h: h.w.market_data(halts="down"),
    "calendar_degraded": lambda h: h.w.market_data(calendar="degraded"),
    "the_option_stream_not_in_the_report": without("stream_opra"),
    "an_old_report": lambda h: h.w.market_data(age=61),
    "no_report": lambda h: h.w.market_data(text="", code=503),
    "the_service_does_not_answer": lambda h: (h.w.stub / "md.rc").write_text("7\n"),  # curl: could not connect
}


@pytest.mark.parametrize("fault", DATA)
def test_no_night_live_data_is_missing(h: Any, fault: str) -> None:
    j = h.j
    h.granted()
    j.morning(9, 40)
    DATA[fault](h)
    h.night()
    red_only(h, "gateway_ready")
    told(h, "did_not_arm", "gateway_ready", request=None)
    assert "live market data not ready" in h.result.telegram[0], h.result.telegram
    assert "request" not in [a["verb"] for a in h.asked], h.asked
    never_armed(h)


# ---- the marker of a drill ----------------------------------------------------------------------------------------------
def drill(j: Joined, where: str) -> None:
    """Stop and, a minute later, Clear, the order service polling all along; then ten quiet minutes."""
    if where == "at_the_api":
        assert j.owner_kill().status_code == 200
        for _ in range(3):
            j.tick()
        j.walk(j.xs_clock.t + dt.timedelta(seconds=60), step=2)
        assert j.owner_kill_clear().status_code == 200
    else:
        host_kill_and_clear(j)
    j.walk(j.xs_clock.t + dt.timedelta(seconds=600), step=10)


@pytest.mark.parametrize("where", ["at_the_api", "on_the_host"])
@pytest.mark.parametrize("yes", ["a_yes_before_the_drill", "no_yes_ever"])
def test_no_night_the_marker_of_a_drill_still_stands(h: Any, yes: str, where: str) -> None:
    j = h.j
    if yes == "a_yes_before_the_drill":
        h.granted()
        j.tick()
        j.tick()
    else:
        j.figures = {k: v for k, v in api_t.grant_body(j.w).items() if k in api_t.FIGURES}
        h._figures()
    drill(j, where)
    m = marker_file.read(j.r.data)
    j.notes["the marker after the drill"] = [m.present, m.code]
    assert m.present and m.code == "KILL", m
    assert j.api_state()["kill"]["root"]["state"] in (0, None), "the kill itself is cleared"
    j.morning(9, 40)
    h.night()
    red_only(h, "figures_match", "not_suspended")
    told(h, "did_not_arm", *h.outcome()["reasons"], request=None)
    assert set(h.outcome()["reasons"]) == {"figures_match", "not_suspended"}, h.outcome()
    assert marker_file.read(j.r.data).present, "the marker is still there"
    never_armed(h)


def test_no_night_the_drills_marker_alone_is_enough(h: Any) -> None:
    """The marker by itself: a yes given one second after the Clear counts at the api and not at the order service. The host's
    decision is red for the marker and for nothing else."""
    j = h.j
    h.granted()
    j.tick()
    assert j.owner_kill().status_code == 200
    for _ in range(3):
        j.tick()
    j.walk(j.xs_clock.t + dt.timedelta(seconds=60), step=2)
    assert j.owner_kill_clear().status_code == 200
    j.jump(j.xs_clock.t + dt.timedelta(seconds=40))  # a new code, and no poll in between
    assert j.grant().status_code == 200
    after_the_yes(j)
    assert marker_file.read(j.r.data).present and j.api_state()["auto"]["granted"] is True
    j.morning(9, 40)
    h.night()
    red_only(h, "not_suspended")
    told(h, "did_not_arm", "not_suspended", request=None)
    never_armed(h)
