"""Unit tests of the fullstack driver itself (no Docker): signing, documents, and the run-all contract."""

from __future__ import annotations

import base64
import datetime as dt
import hashlib
import hmac
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import fullstack_driver as d
import pytest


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

    results = d.run_all(_NoStack(), [("a", boom), ("b", d.NotBuilt("needs x")), ("c", fine)])  # type: ignore[arg-type]
    assert [(r.name, r.outcome) for r in results] == [("a", "FAIL"), ("b", "NOT BUILT"), ("c", "PASS")]
    assert seen == ["boom", "fine"]
    assert "broken on purpose" in results[0].detail[0]
    assert results[1].detail == ["needs x"]


def test_every_scenario_of_the_matrix_is_listed_once_in_order() -> None:
    names = [n for n, _ in d.SCENARIOS]
    assert names[0] == "s00_stack_baseline"
    assert sorted(n[:3] for n in names) == [f"s{i:02d}" for i in range(len(names))]
    assert names[-1] == "s08_api_down"  # it needs the audit rows s12 writes
    assert len(set(names)) == len(names)


def test_the_pinned_built_count_is_the_matrix() -> None:
    # Building a row means raising BUILT_EXPECTED with it; a row going back to NOT BUILT fails the job (and this).
    assert d.built_count(d.SCENARIOS) == d.BUILT_EXPECTED
    for _, fn in d.SCENARIOS:
        assert isinstance(fn, d.NotBuilt) == (not callable(fn))
        if isinstance(fn, d.NotBuilt):
            assert fn.why.startswith("needs ")


def test_fewer_built_rows_than_pinned_fail_even_when_all_pass() -> None:
    ok = [d.Result("a", "PASS"), d.Result("b", "PASS"), d.Result("c", "NOT BUILT", ["needs x"])]
    assert d.verdict(ok, expected=2) == 0
    assert d.verdict(ok, expected=3) == 1
    assert d.verdict([d.Result("a", "FAIL"), d.Result("b", "PASS")], expected=1) == 1
    assert d.built_line(ok, 2) == "built 2 of 3 (pinned at 2); 2 passed, 0 failed"
    assert "FAIL: fewer rows built than the pinned 3" in d.built_line(ok, 3)


def test_summary_is_a_markdown_table_under_the_built_line() -> None:
    text = d.summary([d.Result("x", "PASS", ["a|b"], 1.4)], expected=1)
    lines = text.splitlines()
    assert lines[0] == "**built 1 of 1 (pinned at 1); 1 passed, 0 failed**"
    assert lines[4] == "| x | PASS | 1 | a/b |"


def test_inspect_parses_state_health_and_restart_count() -> None:
    assert d.Inspect.parse("running|healthy|0\n") == d.Inspect("running", "healthy", 0)
    assert d.Inspect.parse("exited||2") == d.Inspect("exited", "", 2)
    assert d.Inspect.parse("garbage").restart_count == -1


def test_explicit_ts_signing_does_not_move_the_default_second(tmp_path: Path) -> None:
    (tmp_path / "secrets").mkdir()
    (tmp_path / "secrets" / "fullstack_probe_key").write_text("k" * 64)
    st = d.Stack("p", tmp_path)
    h = st.post_headers(b"{}", ts=1)
    assert h["x-qd-timestamp"] == "1"
    assert st._last_ts == 0
    a = int(st.post_headers(b"{}")["x-qd-timestamp"])
    b = int(st.post_headers(b"{}")["x-qd-timestamp"])
    assert b == a + 1


def test_totp_matches_rfc_6238() -> None:
    # RFC 6238 appendix B, SHA-1, secret "12345678901234567890", 8 digits; our 6 digits are the last 6
    secret = base64.b32encode(b"12345678901234567890").decode()
    assert d.totp_code(secret, 59, digits=8) == "94287082"
    assert d.totp_code(secret, 1111111109, digits=8) == "07081804"
    assert d.totp_code(secret, 1111111109) == "081804"


def test_the_owner_jwt_carries_what_the_api_checks() -> None:
    access = {"audience": "a" * 32, "team_domain": "t.cloudflareaccess.com", "owner_email": "o@example.invalid"}
    head, claims = (
        json.loads(base64.urlsafe_b64decode(p + b"==")) for p in d.jwt_signing_input(access, 100).split(b".")
    )
    assert head == {"alg": "RS256", "kid": d.OWNER_KID, "typ": "JWT"}
    assert claims == {
        "aud": ["a" * 32],
        "iss": "https://t.cloudflareaccess.com",
        "email": "o@example.invalid",
        "iat": 100,
        "exp": 400,
    }


def test_jwks_for_modulus() -> None:
    jwks = d.jwks_for_modulus("Modulus=00FF10\n")
    assert jwks == {
        "keys": [{"kty": "RSA", "kid": d.OWNER_KID, "alg": "RS256", "use": "sig", "n": "AP8Q", "e": "AQAB"}]
    }


@pytest.mark.skipif(shutil.which("openssl") is None, reason="openssl is not installed")
def test_owner_jwt_signature_verifies_with_openssl(tmp_path: Path) -> None:
    key = tmp_path / "k.pem"
    subprocess.run(["openssl", "genrsa", "-out", str(key), "2048"], check=True, capture_output=True)
    access = {"audience": "a" * 32, "team_domain": "t.cloudflareaccess.com", "owner_email": "o@example.invalid"}
    token = d.owner_jwt(access, key, 100)
    signing_input, _, sig = token.rpartition(".")
    (tmp_path / "sig").write_bytes(base64.urlsafe_b64decode(sig + "=" * (-len(sig) % 4)))
    pub = subprocess.run(["openssl", "rsa", "-in", str(key), "-pubout"], check=True, capture_output=True).stdout
    (tmp_path / "pub.pem").write_bytes(pub)
    r = subprocess.run(
        ["openssl", "dgst", "-sha256", "-verify", str(tmp_path / "pub.pem"), "-signature", str(tmp_path / "sig")],
        input=signing_input.encode(),
        capture_output=True,
        check=False,
    )
    assert r.returncode == 0, r.stdout + r.stderr
