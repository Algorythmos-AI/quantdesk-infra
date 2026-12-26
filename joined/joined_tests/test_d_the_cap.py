"""One entry a night, also after a clean first night: the cap of the automatic nights, through the host's real script, the
real requester, api and order service, over two session days and one standing yes.

Night 1 is the first automatic night: one option contract bought, protected and sold, then the order service's own
end-of-day job, which itself writes that the first night passed. Night 2 is armed again by the host's script, with no new
yes. Every answer is written down before anything is asserted, so the same scene can be read on an order service that has
no such cap (`CAP` is False there): on that one `the_cap_holds` must fail at the second purchase, or the scene shows nothing.

Played by the test, none of it by hand on the two halves' own state: the clock, the broker and its fills, the quotes, the
engine's intents, and the start of the end-of-day job and of a new order-service process after it."""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from joined_tests.harness import DAY, Joined
from quantdesk_execution import jobs
from quantdesk_execution.auto_arm import first_night
from quantdesk_execution.auto_arm import night as night_file

pytestmark = pytest.mark.skipif(not os.environ.get("JOIN_INFRA"), reason="no infra folder was given to run.py")

CAP = hasattr(first_night, "lifted")  # this order service knows the owner's file, so it has the cap
WORD = "AUTO_FIRST_NIGHT_ONE_ENTRY"  # typed here: auto_arm/first_night.py and chain.py
CAP_FILE = "auto-arm-cap"
ENGINE = "options_clone"
FIRST, A, B, C, D = (f"{x}261218C00020000" for x in ("KLM", "NPQ", "RST", "UVW", "XYZ"))  # invented contracts
LAPSE = 35  # polls, 70 s: an entry that nobody filled is taken back after its 60 s


@pytest.fixture
def h(join: Callable[..., Joined], tmp_path: Path) -> Any:
    from joined_tests.host import HostNight

    return HostNight(join, tmp_path)


# ---- the engine and the market -----------------------------------------------------------------------------------------
def ticks(j: Joined, n: int) -> None:
    for _ in range(n):
        j.tick()


def buy(j: Joined, occ: str, qty: int = 1) -> tuple[dict[str, Any], dict[str, Any]]:
    """One purchase asked for by the engine, and everything that can be seen of the answer. Two contracts fit every figure
    of the yes, so nothing but the cap can cut or refuse them."""
    r = j.r
    r.beat()
    r.quotes.set(occ, "0.095", "0.105")
    doc = r.intent(engine=ENGINE, option=True, occ=occ, symbol=occ[:3], qty=qty, limit=0.10, stop=0.05, max_loss=1000)
    sent = len(r.b.placed)
    res = r.submit(doc)
    new = [r.b.rec(cid) for cid in r.b.placed[sent:]]
    return doc, {
        "asked": qty, "status": res.status, "codes": list(res.codes), "qty": (res.detail or {}).get("qty"),
        "sent_to_the_broker": [[x.side, x.symbol, x.qty] for x in new],
        "trade_file": (r.data / "trades" / f"{doc['intent_id']}.json").exists(),
        "held_then": {s: r.b.held_qty(s) for s in (FIRST, A, B, C, D) if r.b.held_qty(s)},
    }  # fmt: skip


def fill(j: Joined, doc: dict[str, Any]) -> None:
    """The broker fills the purchase, and the order service has three polls to see it and to protect it."""
    j.r.b.fill(j.r.trade(doc).entry_cid, "0.10")
    ticks(j, 3)


def sell(j: Joined, doc: dict[str, Any], occ: str) -> dict[str, Any]:
    """The engine's own exit. The broker fills the sale while the order service waits for it."""
    r = j.r
    stops = [[x.type, x.qty] for x in r.b.resting_stops(occ)]
    r.beat()
    r.quotes.set(occ, "0.095", "0.105")
    r.fill_sells_when_sleeping(occ, "limit", "0.10")
    qty = r.b.held_qty(occ)
    res = r.submit(r.intent("exit", engine=ENGINE, option=True, occ=occ, symbol=occ[:3], qty=qty, limit=0.10, stop=None, reason="TARGET"))
    ticks(j, 4)
    rows = [(x.get("event"), str(x.get("client_order_id") or "")) for x in r.journal.records()
            if x.get("schema") == "quantdesk/order_event@1" and x.get("intent_id") == doc["intent_id"]]  # fmt: skip
    return {
        "held_before": qty, "stops_before": stops, "status": res.status, "codes": list(res.codes),
        "held_after": r.b.held_qty(occ), "working_after": len(r.b.working(occ)),
        "still_open": [t.trade_id for t in r.oms.active() if t.symbol == occ], "journal": rows,
    }  # fmt: skip


def went_through(out: dict[str, Any], qty: int = 1) -> None:
    """The exit sold everything, and the order service had seen the stop resting before it sent the sale."""
    assert out["status"] == "accepted" and out["held_before"] == qty, out
    assert out["stops_before"] == [["stop", qty]], out
    assert (out["held_after"], out["working_after"], out["still_open"]) == (0, 0, []), out
    events = [e for e, _ in out["journal"]]
    sale = [n for n, (e, cid) in enumerate(out["journal"]) if e == "sent" and "-x" in cid]
    assert sale and "protected" in events and events.index("protected") < sale[0], out


# ---- the nights --------------------------------------------------------------------------------------------------------
def armed_by_the_host(h: Any, day: str) -> None:
    """The host's script, from its decision to its end; then five past ten, both sides armed by it."""
    j = h.j
    h.night()
    out = h.outcome()
    assert out.get("outcome") == "armed_confirmed" and out["ny_date"] == day, (out, h.decision(), h.result.out[-600:])
    j.walk(j.xs_at(10, 5), step=2)
    seen = j.see(f"{day} 10:05")  # no probe: it would be the night's one entry
    assert seen["agree"] and seen["xs"]["armed"] and seen["xs"]["holds"] == "auto.standing" and seen["xs"]["confirmed"], seen
    assert (seen["xs"]["marker"], seen["xs"]["disarmed"]) == (None, []), seen


def cap_files(h: Any) -> list[str]:
    return [str(p.relative_to(h.w.srv)) for p in h.w.srv.rglob(CAP_FILE)]


def the_first_night(h: Any) -> None:
    """The first automatic night, from the yes to the order service's own word that it was clean. Nothing here writes that
    word: a night that is still pending, or not clean, ends the test."""
    j, r = h.j, h.j.r
    assert j.grant(per_trade_max_loss_usd=20).status_code == 200  # the test api's own ceiling: two contracts fit
    h._figures()
    assert first_night.state(r.data) == "pending"
    j.morning(9, 40)
    armed_by_the_host(h, DAY.isoformat())
    j.notes["the first night"] = kept = {"host": j.notes["host"]}
    doc, kept["bought"] = buy(j, FIRST)
    assert (kept["bought"]["status"], kept["bought"]["qty"]) == ("accepted", 1), kept
    fill(j, doc)
    kept["sold"] = sell(j, doc, FIRST)
    went_through(kept["sold"])
    j.walk(j.xs_at(15, 40), step=60)
    j.walk(j.xs_at(16, 0, 10), step=2)
    j.see("the first night, after the close")
    # the end-of-day job, a process of its own on the same disk, at its time
    j.jump(j.xs_at(16, 45, 10))
    r.build(job=True)
    kept["job_exit_code"] = jobs.eod_reconcile(r.gw, r.b, r.data)
    n = night_file.read(r.data)
    kept["judged"] = [f for e, f in r.logs if e == "auto_night"]
    kept["record"] = {"status": n.status, "ny_date": n.ny_date, "suspended": n.suspended, "seen_out": n.seen_out,
                      "owner_disarmed": n.owner_disarmed, "codes": list(n.codes), "capped": getattr(n, "capped", "no such word")}  # fmt: skip
    mark = r.data / first_night.FILE
    kept["mark"] = json.loads(mark.read_text()) if mark.exists() else None
    kept["result"] = json.loads((r.data / "eod" / f"{DAY.isoformat()}.json").read_text())
    kept["pages"] = list(r.pages)
    kept["page_records"] = sorted(p.name for p in r.data.iterdir() if p.name.startswith(("pages", "page-lost", "alerts")))
    assert kept["job_exit_code"] == 0 and kept["result"]["code"] == "OK", kept
    assert [(x["judged"], x["clean"], x["traded"], x["reasons"]) for x in kept["judged"]] == [(True, True, True, [])], kept
    assert "held" not in kept["judged"][0], kept
    assert kept["mark"] is not None and (kept["mark"]["state"], kept["mark"]["ny_date"]) == ("passed", DAY.isoformat()), kept
    assert [x["action"] for x in j.rows("disarm", "kill", "auto_withdrawn")] == [], "a stop on the api's own record"


def the_next_day(h: Any) -> None:
    """A new order-service process, then 09:40 of the next session day. The host reads the end-of-day result that the job
    wrote, not the double's."""
    j = h.j
    j.restart_xs()
    result = h.w.srv / "execution" / "eod" / f"{DAY.isoformat()}.json"
    own = result.read_bytes()
    h.next_day()
    result.write_bytes(own)
    assert first_night.state(j.r.data) == "passed"


def the_second_night(h: Any) -> None:
    """Armed again by the host's script on the same yes."""
    j = h.j
    the_next_day(h)
    armed_by_the_host(h, "2026-12-02")
    assert len(j.rows("standing_grant")) == 1, "a second yes"
    assert [x["actor"] for x in j.rows("arm")] == ["auto.standing"] * 2, j.rows("arm")
    j.notes["set"] = "with the cap" if CAP else "without the cap"
    j.notes["capped"] = getattr(night_file.read(j.r.data), "capped", "no such word")


# ---- the scene ---------------------------------------------------------------------------------------------------------
def the_cap_holds(got: dict[str, Any]) -> None:
    """What the cap promises on a later night. The refusal's codes are the cap's word ALONE: the guard's own codes would stand
    beside it, so no other rule would have refused the purchase."""
    for name in ("b_second_purchase", "c_two_contracts", "e_after_the_exit"):
        x = got[name]
        assert (x["status"], x["codes"]) == ("refused", [WORD]), (name, x)
        assert x["sent_to_the_broker"] == [] and not x["trade_file"], (name, x)


def test_cap_the_second_automatic_night_takes_one_purchase(h: Any) -> None:
    the_first_night(h)
    the_second_night(h)
    j = h.j
    got: dict[str, Any] = {}
    j.notes["answers"] = got
    doc, got["a_first_purchase"] = buy(j, A)
    assert (got["a_first_purchase"]["status"], got["a_first_purchase"]["qty"]) == ("accepted", 1), got
    fill(j, doc)
    got["a_held"] = j.r.b.held_qty(A)
    _, got["b_second_purchase"] = buy(j, B)
    _, got["c_two_contracts"] = buy(j, C, qty=2)
    ticks(j, LAPSE)  # where these were taken, nobody fills them and they are taken back
    got["d_exit"] = sell(j, doc, A)
    _, got["e_after_the_exit"] = buy(j, D)
    ticks(j, LAPSE)
    got["held_at_the_end"] = {s: j.r.b.held_qty(s) for s in (FIRST, A, B, C, D)}
    got["cap_files"] = cap_files(h)
    end = j.see("the second night, at the end")
    assert got["a_held"] == 1 and got["cap_files"] == [], got
    went_through(got["d_exit"])
    assert end["agree"] and end["xs"]["armed"] and set(got["held_at_the_end"].values()) == {0}, (end, got)
    if CAP:
        the_cap_holds(got)
        return
    # the control: the same expectations must fail here, at the second purchase, and the cap's word is nowhere
    with pytest.raises(AssertionError, match="b_second_purchase"):
        the_cap_holds(got)
    b = got["b_second_purchase"]
    assert b["status"] == "accepted" or b["codes"], got
    assert all(WORD not in x["codes"] for x in got.values() if isinstance(x, dict) and "codes" in x), got


@pytest.mark.parametrize("file", ["no_file", "off_before_the_night"])
def test_cap_two_contracts_asked_for_first_on_the_second_night(h: Any, file: str) -> None:
    """The night's first purchase asks for two. The cap refuses nothing here: it cuts the two to one. With the owner's file
    there before the night, two are bought and a second purchase is taken."""
    the_first_night(h)
    lifted = file == "off_before_the_night"
    if lifted:
        folder = h.w.srv / "execution" / "policy"
        folder.mkdir(exist_ok=True)
        (folder / CAP_FILE).write_text("off\n")
    the_second_night(h)
    j = h.j
    got: dict[str, Any] = {"cap_files": cap_files(h)}
    j.notes["answers"] = got
    doc, got["two_contracts_first"] = buy(j, A, qty=2)
    if got["two_contracts_first"]["status"] == "accepted":
        fill(j, doc)
    held = j.r.b.held_qty(A)
    _, got["second_purchase"] = buy(j, B)
    ticks(j, LAPSE)
    got["exit"] = sell(j, doc, A)
    ticks(j, 2)
    two, second = got["two_contracts_first"], got["second_purchase"]
    assert got["cap_files"] == (["execution/policy/auto-arm-cap"] if lifted else []), got
    want = 1 if CAP and not lifted else 2
    assert (two["status"], two["codes"], two["qty"], held) == ("accepted", [], want, want), got
    assert two["sent_to_the_broker"] == [["buy", A, want]], got
    went_through(got["exit"], want)
    if CAP and not lifted:
        assert (second["status"], second["codes"], second["sent_to_the_broker"]) == ("refused", [WORD], []), got
    else:
        assert (second["status"], second["codes"], second["qty"]) == ("accepted", [], 1), got
    assert j.r.b.held_qty(A) == j.r.b.held_qty(B) == 0, got
