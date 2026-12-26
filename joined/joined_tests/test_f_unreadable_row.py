"""A positions answer with one row that does not say how much is held, at the host's decision: the account is not known to
be flat, so the night must not arm, and the owner is told why in plain words.

The broker's answer goes through the order service's own reader (`AlpacaBroker.positions`). The control sends a whole,
empty answer the same way, and that night arms."""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from joined_tests import steps as s
from joined_tests.harness import Joined
from joined_tests.test_8_host import told
from joined_tests.test_c_no_night import never_armed
from quantdesk_execution.broker.alpaca import AlpacaBroker

pytestmark = pytest.mark.skipif(not os.environ.get("JOIN_INFRA"), reason="no infra folder was given to run.py")

ROWS: dict[str, Any] = {
    "no_quantity": {"symbol": "ABC", "side": "long", "asset_class": "us_equity", "avg_entry_price": "10"},
    "a_word_for_a_quantity": {"symbol": "ABC", "side": "long", "asset_class": "us_equity", "qty": "n/a"},
    "not_a_row": "ABC",
}
PLAIN = ("flat view old", "flat view missing", "flat view not readable", "flat not known")


@pytest.fixture
def h(join: Callable[..., Joined], tmp_path: Path) -> Any:
    from joined_tests.host import HostNight

    return HostNight(join, tmp_path)


def answers(h: Any, raw: list[Any]) -> None:
    """From now on the broker's /v2/positions says `raw`, read by the order service's own reader."""
    reader = SimpleNamespace(_read=lambda *_a, **_k: raw)
    broker = h.j.r.b
    broker.positions = lambda *_a, **_k: AlpacaBroker.positions(reader)  # type: ignore[arg-type]
    broker.closing_reads = lambda: (broker.open_orders(), broker.positions())
    assert broker.positions().malformed == len(raw), "the fault is there"


def evening(h: Any) -> None:
    h.granted()
    h.j.morning(9, 35)


def test_unreadable_row_control_a_whole_empty_answer_arms(h: Any) -> None:
    evening(h)
    answers(h, [])
    h.j.walk(h.j.xs_at(9, 40, 0), step=2)
    h.night()
    told(h, "armed_confirmed")
    s.on(h.j.see("after the script ended", probe=True))


@pytest.mark.parametrize("when", ["before_the_first_look", "between_the_looks"])
@pytest.mark.parametrize("row", ROWS)
def test_no_night_a_positions_row_cannot_be_read(h: Any, row: str, when: str) -> None:
    evening(h)
    if when == "before_the_first_look":
        answers(h, [ROWS[row]])
        h.j.walk(h.j.xs_at(9, 40, 0), step=2)
    else:
        h.j.walk(h.j.xs_at(9, 40, 0), step=2)
        h.at(9, 45, 0, lambda: answers(h, [ROWS[row]]), "a positions row that cannot be read")
    h.night()
    d, doc = h.decision(), h.outcome()
    assert d["green"] is False and "account_flat" in d["red"], d
    assert set(d["red"]) <= {"account_flat", "no_working_order"}, d
    told(h, "did_not_arm", *doc["reasons"], request=None)
    assert "account_flat" in doc["reasons"] and set(doc["reasons"]) <= {"account_flat", "no_working_order"}, doc
    assert any(x in h.result.telegram[0] for x in PLAIN), h.result.telegram
    assert "request" not in [a["verb"] for a in h.asked], h.asked
    never_armed(h)
