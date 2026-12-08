"""Unit tests of the fullstack driver itself (no Docker): signing, documents, and the run-all contract."""

from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import json
from typing import Any

import fullstack_driver as d


def test_sign_matches_the_api_scheme() -> None:
    # hmac-sha256 over "<ts>." + body, hex, prefixed "sha256=" (quantdesk-core publish.sign)
    body, key, ts = b'{"a":1}', "k" * 32, 1_765_000_000
    want = "sha256=" + hmac.new(key.encode(), b"1765000000." + body, hashlib.sha256).hexdigest()
    assert d.sign(body, key, ts) == want
    h = d.signed_headers(body, "fullstack-probe", key, ts)
    assert h["x-qd-timestamp"] == "1765000000"
    assert h["x-qd-key-id"] == "fullstack-probe"
    assert h["x-qd-signature"] == want


def test_health_doc_is_a_health_at_1_heartbeat() -> None:
    now = dt.datetime(2026, 12, 9, 15, 0, 1, 234000, tzinfo=dt.UTC)
    doc = json.loads(d.health_doc(now))
    assert doc == {
        "schema": "quantdesk/health@1",
        "service": "market-data",
        "version": "0.0.1",
        "status": "ok",
        "checks": [],
        "ts": "2026-12-09T15:00:01.234Z",
    }


def test_alert_doc_has_exactly_the_relay_fields() -> None:
    doc = json.loads(d.alert_doc(dt.datetime(2026, 12, 9, tzinfo=dt.UTC), "k1"))
    assert sorted(doc) == ["at", "key", "message", "priority", "title"]
    assert 1 <= doc["priority"] <= 5


class _NoStack:
    pass


def test_one_failure_does_not_hide_the_next() -> None:
    seen: list[str] = []

    def boom(_: Any) -> list[str]:
        seen.append("boom")
        raise d.ScenarioFailed("broken on purpose")

    def fine(_: Any) -> list[str]:
        seen.append("fine")
        return ["ok"]

    results = d.run_all(_NoStack(), [("a", boom), ("b", None), ("c", fine)])  # type: ignore[arg-type]
    assert [(r.name, r.outcome) for r in results] == [("a", "FAIL"), ("b", "NOT BUILT"), ("c", "PASS")]
    assert seen == ["boom", "fine"]
    assert "broken on purpose" in results[0].detail[0]


def test_every_scenario_of_the_matrix_is_listed_once_in_order() -> None:
    names = [n for n, _ in d.SCENARIOS]
    assert names[0] == "s00_stack_baseline"
    assert [n[:3] for n in names[1:]] == [f"s{i:02d}" for i in range(1, 11)]
    assert len(set(names)) == len(names)


def test_summary_is_a_markdown_table() -> None:
    text = d.summary([d.Result("x", "PASS", ["a|b"], 1.4)])
    assert text.splitlines()[2] == "| x | PASS | 1 | a/b |"
