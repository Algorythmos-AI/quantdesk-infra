"""The harness itself: both halves import and start in one process, on one clock."""

from __future__ import annotations

from joined_tests.harness import Joined


def test_both_halves_start_and_agree_that_nothing_is_armed(j: Joined) -> None:
    rec = j.see("the eve, before any grant")
    assert rec["api"]["armed"] is False and rec["xs"]["armed"] is False and rec["agree"]
    assert rec["api"]["granted"] is False
    assert all(e.get("status") == 200 for e in j.wire), j.wire
