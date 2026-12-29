"""8. The whole night with the host's real script (`bin/qd-auto-arm`), the real api and the real order service, second by
second on one fast clock. What the script leaves on disk and tells the owner is held against what the two halves hold."""

from __future__ import annotations

import datetime as dt
import os
from collections.abc import Callable
from pathlib import Path

import pytest

from joined_tests import steps as s
from joined_tests.harness import DAY, HALF_DAY, HOLIDAY, LOCK, Joined

pytestmark = pytest.mark.skipif(not os.environ.get("JOIN_INFRA"), reason="no infra folder was given to run.py")


@pytest.fixture
def host(join: Callable[..., Joined], tmp_path: Path) -> Callable[..., "HostNight"]:  # noqa: F821, UP037
    from joined_tests.host import HostNight

    def make(day: dt.date = DAY):  # type: ignore[no-untyped-def]
        h = HostNight(join, tmp_path, day)
        h.granted()
        h.j.morning(9, 40)
        return h

    return make


def told(h, outcome: str, *reasons: str, request: str | None = "requested") -> dict:  # type: ignore[no-untyped-def, type-arg]
    """The script's own record of the night, and that a message went out exactly when the night did not arm."""
    doc = h.outcome()
    assert (doc["outcome"], doc["reasons"], doc["request"]) == (outcome, list(reasons), request), (doc, h.decision())
    want = {"did_not_arm": ["automatic arming: did not arm |"], "armed_confirmed": ["automatic arming: armed |"] if LOCK else []}.get(outcome, [])
    assert len(h.result.telegram) == len(want) and all(w in x for w, x in zip(want, h.result.telegram)), h.result.telegram
    return doc


# ---- the night that arms -------------------------------------------------------------------------------------------
@pytest.mark.parametrize("day", [DAY, HALF_DAY], ids=["full_day", "half_day"])
def test_host_the_good_night(host, day: dt.date) -> None:  # type: ignore[no-untyped-def]
    h = host(day)
    r = h.night()
    assert h.decision().get("green") is True, h.decision()
    assert h.decision()["figures_sha256"] == h.j.sha, "the host's hash of the owner's file is the api's of the yes"
    assert [(a["verb"], a["at"]) for a in h.asked] == [
        ("state", "09:40:00"), ("state", "09:47:00"), ("request", "09:48:05"), ("state", "09:48:35"), ("state", "09:59:30")]  # fmt: skip
    doc = told(h, "armed_confirmed")
    assert doc["confirmed"] is True and (r.rc, r.ok, r.fail) == (0, 1, 0)
    assert h.confirmation()["figures_sha256"] == h.j.sha
    s.on(h.j.see("after the script ended", probe=True))


# ---- the nights that must not arm --------------------------------------------------------------------------------------
def test_host_a_red_item_of_its_own(host) -> None:  # type: ignore[no-untyped-def]
    h = host()
    h.w.env["STUB_DF"] = f"{1 * 1048576} {100 * 1048576}"
    h.night()
    told(h, "did_not_arm", "disk_ok", request=None)
    assert [a["verb"] for a in h.asked] == ["state"], h.asked  # nothing was requested
    h.advance(1200)
    s.did_not_arm(h.j.see("10:00 and later", probe=True), attempted=False)


def test_host_the_order_services_marker_is_red(host) -> None:  # type: ignore[no-untyped-def]
    """The order service stopped itself at 09:40 and its report was lost: only its marker file says so."""
    h = host()
    h.j.faults.append(s.lose("POST", "/ingest/disarm"))
    h.j.fault()
    h.night()
    told(h, "did_not_arm", "not_suspended", request=None)
    h.advance(1200)
    s.did_not_arm(h.j.see("10:00 and later", probe=True), attempted=False)


def test_host_the_owner_revokes_after_the_second_look(host) -> None:  # type: ignore[no-untyped-def]
    h = host()
    h.at(9, 47, 30, h.j.revoke, "the owner revokes")
    h.night()
    doc = told(h, "did_not_arm", "request_refused", request="refused")
    assert "NO_GRANT" in doc["request_codes"] and "NO_GRANT" in h.result.telegram[0], (doc, h.result.telegram)
    s.did_not_arm(h.j.see("after the script ended", probe=True), attempted=True)


def reads_market_data(h) -> bool:  # type: ignore[no-untyped-def]
    """Whether this host's decision asks market-data's /health. Its own tests then bring the double (`World.market_data`:
    entitlement, stream_sip, stream_opra, halts and calendar all ok unless a test says otherwise), and every green night
    of this file is a night with live data."""
    reads = "8081/health" in (h.infra.ROOT / "bin" / "qd-arm-decide").read_text() + (h.infra.ROOT / "bin" / "qd-lib.sh").read_text()
    assert not reads or hasattr(h.w, "market_data"), "the host reads market-data's /health and its tests have no double for it"
    return reads


@pytest.mark.parametrize(("stream", "at"), [("stream_sip", (9, 39, 0)), ("stream_opra", (9, 46, 0)), ("stream_sip", (9, 47, 30))],
                         ids=["before_0940", "before_0947", "before_the_request"])  # fmt: skip
def test_host_a_market_data_stream_is_down(host, stream: str, at: tuple[int, int, int]) -> None:  # type: ignore[no-untyped-def]
    """The rule: live market data is part of `gateway_ready`, read at 09:40, at 09:47 and right before the request. A
    stream that is down at any of them: no request, armed on neither side, and the owner is told that it was the data."""
    h = host()
    s.newer(reads_market_data(h), "look at market-data's /health")

    def down() -> None:
        h.w.market_data(**{stream: "down"})

    if at < (9, 40, 0):
        down()
    else:
        h.at(*at, down, f"{stream} goes down")
    h.night()
    late = at > (9, 47, 0)
    told(h, "did_not_arm", *(["stopped_before_request"] if late else []), "gateway_ready", request=None)
    assert "live market data not ready" in h.result.telegram[0], h.result.telegram
    assert "request" not in [a["verb"] for a in h.asked], h.asked
    h.advance(1200)
    s.did_not_arm(h.j.see("10:00 and later", probe=True), attempted=False)


def test_host_a_closed_day(host) -> None:  # type: ignore[no-untyped-def]
    h = host(HOLIDAY)
    r = h.night()
    told(h, "closed_day", request=None)
    assert (r.rc, r.ok, r.fail) == (0, 1, 0) and h.asked == [] and h.decision().get("ny_date") is None
    h.advance(1200)
    s.did_not_arm(h.j.see("10:00 and later", probe=True), attempted=False)


def test_host_the_order_service_is_down_from_the_request_on(host) -> None:  # type: ignore[no-untyped-def]
    h = host()
    h.at(9, 48, 4, lambda: setattr(h, "down", True), "the order service goes down")
    h.night()
    told(h, "did_not_arm", "not_taken")
    s.did_not_arm(h.j.see("after the script ended"), attempted=True)


# ---- a night taken and then let go: told to the owner as exactly that ------------------------------------------------------
def let_go(h) -> None:  # type: ignore[no-untyped-def]
    """The night was taken, confirmed, and is in force nowhere any more; the owner is told that and nothing else."""
    said = h.asked[-1]["said"][0]
    assert said.get("outcome") == "taken" and said["night"]["taken"] is True and said["night"]["armed"] is False, said
    doc = told(h, "did_not_arm", "let_go")
    assert doc["confirmed"] is True
    assert "taken, then let go before the check" in h.result.telegram[0], h.result.telegram
    assert "not taken" not in h.result.telegram[0]
    end = h.j.see("after the script ended", probe=True)
    s.off(end)
    assert end["api"]["outcome"] == "taken", end["api"]


@pytest.mark.parametrize("at", [(9, 55, 0), (9, 59, 10)], ids=["at_0955", "at_095910"])
@pytest.mark.parametrize("how", ["restart", "owner_disarm", "owner_kill", "fault"])
def test_host_taken_and_let_go(host, how: str, at: tuple[int, int, int]) -> None:  # type: ignore[no-untyped-def]
    h = host()
    h.at(*at, {"restart": h.j.restart_xs, "owner_disarm": h.j.owner_disarm, "owner_kill": h.j.owner_kill,
               "fault": h.j.fault}[how], how)  # fmt: skip
    h.night()
    let_go(h)


@pytest.mark.parametrize("how", ["fault", "restart"])
def test_host_let_go_and_the_api_does_not_hear_of_it(host, how: str) -> None:  # type: ignore[no-untyped-def]
    """The order service stops at 09:55. A fault's one disarm report is lost; or it restarts and the api takes none of
    its reports until 10:03. What does the script tell the owner of a night that is in force nowhere?"""
    h = host()

    def stop() -> None:
        h.j.faults += [s.lose("POST", "/ingest/disarm"), s.lose("POST", s.TAKE)]
        h.j.fault() if how == "fault" else h.j.restart_xs()

    h.at(9, 55, 0, stop, f"{how}, its report lost")
    if how == "fault":
        h.at(9, 55, 1, h.j.faults.clear, "the wire is whole again")
    h.night()
    end = h.j.see("after the script ended")
    assert end["xs"]["armed"] is False, end["xs"]
    assert h.outcome()["outcome"] != "armed_confirmed", (h.outcome(), end["api"])


def test_host_let_go_after_the_script_has_ended(host) -> None:  # type: ignore[no-untyped-def]
    """The script said `armed_confirmed` at 09:59:30; the order service restarts at 10:30. Both sides end not armed."""
    h = host()
    h.night()
    told(h, "armed_confirmed")
    h.j.walk(h.j.xs_at(10, 30), step=10)
    h.j.restart_xs()
    h.j.tick()
    h.j.tick()
    end = h.j.see("10:30:04 the new process polled twice", probe=True)
    s.off(end)
    assert end["api"]["outcome"] == "taken" and end["api"]["night"]["armed"] is False, end["api"]


# ---- the confirmation --------------------------------------------------------------------------------------------------
def test_host_cannot_read_the_state_while_it_should_confirm(host) -> None:  # type: ignore[no-untyped-def]
    """The requester's reads fail from 09:48:10 to 09:59:20: no confirmation, so the order service lets go at 09:59."""
    h = host()

    def down(key: str, q: object) -> object:
        import httpx

        return httpx.ConnectError("down") if key == "auto-arm" else None

    h.at(9, 48, 10, lambda: h.j.faults.append(down), "the requester cannot reach the api")
    h.at(9, 59, 20, h.j.faults.clear, "it can again")
    h.night()
    assert h.confirmation() == {}
    told(h, "did_not_arm", "not_taken")
    s.did_not_arm(h.j.see("after the script ended", probe=True), attempted=True)


def test_host_a_revoke_after_the_confirmation(host) -> None:  # type: ignore[no-untyped-def]
    """After a noted take a revoke ends later nights only. Both sides keep tonight's arming to the close."""
    h = host()
    h.at(9, 55, 0, h.j.revoke, "the owner revokes")
    h.night()
    end = h.j.see("after the script ended", probe=True)
    h.j.notes["told"] = h.outcome()
    s.on(end)
    doc = told(h, "armed_confirmed")
    assert doc["note"] == "the standing yes was withdrawn: tonight still runs, later nights do not", doc
