"""1. The good morning, end to end, both real halves on one clock."""

from __future__ import annotations

import json

from joined_tests.harness import REF, Joined


def test_the_good_morning(j: Joined) -> None:
    # the eve: the owner's standing yes
    g = j.grant()
    assert g.status_code == 200, g.text
    eve = j.see("eve: granted")
    assert eve["api"]["granted"] is True and not eve["api"]["armed"] and not eve["xs"]["armed"]

    # 09:40: root decides (green); 09:48: the host asks
    j.morning(9, 40)
    j.decide()
    j.walk(j.xs_at(9, 48))
    ask = j.request()
    assert (ask.result, ask.status) == ("requested", 200), ask
    issued = j.see("09:48 issued, before the order service polled")
    assert issued["api"]["armed"] is True and issued["api"]["actor"] == "auto.standing"
    assert issued["api"]["night"]["attempted"] and issued["api"]["outcome"] == "pending"

    # the order service takes it and reports the take; the api notes it
    j.tick()
    taken = j.see("09:48:02 taken and reported")
    assert taken["xs"]["armed"] is True and taken["xs"]["holds"] == "auto.standing", taken["xs"]
    (report,) = j.posts("/ingest/arm_taken")
    assert report["status"] == 200 and report["answer"]["status"] == "stored", report
    assert report["sent"]["taken"] is True and report["sent"]["codes"] == [] and report["sent"]["account_ref"] == REF
    assert taken["api"]["night"]["taken"] is True and taken["api"]["outcome"] == "taken" and taken["agree"]

    # before the confirmation no entry passes
    _doc, early = j.enter()
    assert early.status == "refused" and "AUTO_UNCONFIRMED" in early.codes, early.codes

    # the confirm step: the host sees the api serve it as taken, and writes the file
    j.tick(8)
    assert j.confirm() is True
    j.tick()
    assert j.r.chain._confirmed is True

    # the first automatic night: one contract, one trade, then no new entries
    doc, first = j.enter(qty=3)
    assert first.status == "accepted", first.codes
    assert j.r.trade(doc).qty == 1, j.r.trade(doc).qty
    _doc, second = j.enter(qty=1)
    assert second.status == "refused" and "AUTO_FIRST_NIGHT_ONE_ENTRY" in second.codes, second.codes

    # the api's state afterwards, through the deadline and to the close
    j.walk(j.xs_at(10, 0), step=20)
    ten = j.see("10:00")
    assert ten["api"]["armed"] and ten["xs"]["armed"] and ten["agree"]
    assert ten["api"]["night"] == {"ny_date": "2026-12-01", "attempted": True, "refused": False, "armed": True,
                                   "taken": True, "judged": True}  # fmt: skip
    assert ten["api"]["outcome"] == "taken" and ten["api"]["granted"] is True
    assert [r["action"] for r in j.rows("auto_withdrawn", "disarm")] == []
    j.walk(j.xs_at(16, 0, 1), step=600)
    closed = j.see("16:00:01 after the close")
    assert not closed["api"]["armed"] and not closed["xs"]["armed"] and closed["agree"]
    assert closed["xs"]["marker"] is None and closed["api"]["granted"] is True
    print(json.dumps(j.summary()["posts"], indent=1, default=str))
