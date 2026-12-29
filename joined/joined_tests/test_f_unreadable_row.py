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


LIMIT = (
    "NAMED LIMIT (lead, 26 Dec 2026): a positions row that turns unreadable after the host's 09:47 look does not stop the "
    "night. The decision rests on a whole, fresh answer of 09:47 that said nothing is held. Between that look and the take "
    "nothing of ours can buy, since nothing is armed, and a position made by hand is excluded by the owner's hand rules. "
    "The host does not read the account again before the request, and the order service does not refuse the take for it."
)


@pytest.mark.parametrize("row", ROWS)
def test_named_limit_a_row_that_turns_unreadable_after_the_last_look_arms(h: Any, row: str) -> None:
    j = h.j
    evening(h)
    j.walk(j.xs_at(9, 40, 0), step=2)
    j.notes["named limit"] = LIMIT
    h.at(9, 47, 30, lambda: answers(h, [ROWS[row]]), "a positions row that cannot be read, after the last look")
    h.night()
    assert h.decision()["green"] is True, h.decision()
    told(h, "armed_confirmed")
    assert j.r.b.positions().malformed == 1, "the row was still there at the take and at the end"
    s.on(j.see("after the script ended"))


HELD_THEN_NOTHING = [
    {"symbol": "ABC", "side": "long", "asset_class": "us_equity", "qty": "5", "avg_entry_price": "10"},
    {"symbol": "ABC", "side": "long", "asset_class": "us_equity", "qty": "0", "avg_entry_price": "10"},
]


def twice(h: Any) -> None:
    """One symbol in two rows, each readable, the held one first: kept by symbol, the second hides the first."""
    reader = SimpleNamespace(_read=lambda *_a, **_k: HELD_THEN_NOTHING)
    broker = h.j.r.b
    broker.positions = lambda *_a, **_k: AlpacaBroker.positions(reader)  # type: ignore[arg-type]
    broker.closing_reads = lambda: (broker.open_orders(), broker.positions())
    rows = broker.positions()
    assert rows.malformed == 0 and [(p.symbol, p.qty) for p in rows] == [("ABC", 5), ("ABC", 0)], "the fault is there"


def order_row(h: Any) -> None:
    """The broker's list of open orders holds one row that is no order at all."""
    reader = SimpleNamespace(_read=lambda *_a, **_k: ["ABC"])
    broker = h.j.r.b
    broker.open_orders = lambda: AlpacaBroker._paged_orders(reader, {"status": "open"})  # type: ignore[arg-type]
    broker.closing_reads = lambda: (broker.open_orders(), broker.positions())
    rows = broker.open_orders()
    assert rows.malformed == 1 and list(rows) == [], "the fault is there"


@pytest.mark.parametrize("fault", [order_row, twice], ids=["an_open_order_row_cannot_be_read", "one_symbol_twice"])
def test_no_night_the_answer_is_not_whole(h: Any, fault: Callable[[Any], None]) -> None:
    evening(h)
    fault(h)
    h.j.walk(h.j.xs_at(9, 40, 0), step=2)
    h.night()
    d, doc = h.decision(), h.outcome()
    assert d["green"] is False and set(d["red"]) == {"account_flat", "no_working_order"}, d
    told(h, "did_not_arm", *doc["reasons"], request=None)
    assert set(doc["reasons"]) == {"account_flat", "no_working_order"}, doc
    assert any(x in h.result.telegram[0] for x in PLAIN), h.result.telegram
    assert "request" not in [a["verb"] for a in h.asked], h.asked
    never_armed(h)
