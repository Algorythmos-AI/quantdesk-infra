"""bin/qd-report and bin/qd-report-send: what may leave the host, what stops it, and that it is off by default.
Every value here is a test string, not a credential."""

from __future__ import annotations

import base64
import importlib.machinery
import importlib.util
import json
import os
import re
import subprocess
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]
SECRET = "test/secret+value-0123"  # noqa: S105 - a test string
MAP_KEY = "test-key-inside-a-json-map"


@pytest.fixture
def rep(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    loader = importlib.machinery.SourceFileLoader("qd_report", str(ROOT / "bin" / "qd-report"))
    spec = importlib.util.spec_from_loader("qd_report", loader)
    assert spec is not None
    m = importlib.util.module_from_spec(spec)
    loader.exec_module(m)
    for name, p in (("ROOT", "srv"), ("RUN", "run"), ("PAGING", "paging"), ("SWITCH", "switch")):
        monkeypatch.setattr(m, name, tmp_path / p)
    app = tmp_path / "run" / "secrets" / "execution"
    app.mkdir(parents=True)
    (app / "key").write_text(SECRET + "\n")
    (app / "absent").write_text("__qd_absent__\n")
    (app / "map").write_text(json.dumps({"a": {"key": MAP_KEY}}))
    (tmp_path / "paging").write_text("QD_TOKEN='test-paging-token'\nQD_SHORT=abc\n")
    (tmp_path / "switch").write_text("test-reports\n")
    monkeypatch.setattr(m.os, "geteuid", lambda: 0)
    return m


def outcome(rep: ModuleType, monkeypatch: pytest.MonkeyPatch, text: str) -> tuple[int, list[tuple[str, str, str]]]:
    sent: list[tuple[str, str, str]] = []
    monkeypatch.setattr(rep, "build", lambda now: text)
    monkeypatch.setattr(rep, "send", lambda b, n, t: sent.append((b, n, t)))
    return rep.main(), sent


def test_off_without_the_owner_s_file(rep: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    rep.SWITCH.unlink()
    assert outcome(rep, monkeypatch, "anything") == (0, [])


@pytest.mark.parametrize("bad", ["", "a b", "gs://x-reports", "../x", "UPPER-case", "x\ny"])
def test_a_bad_bucket_name_sends_nothing(rep: ModuleType, monkeypatch: pytest.MonkeyPatch, bad: str) -> None:
    rep.SWITCH.write_text(bad)
    assert outcome(rep, monkeypatch, "fine") == (1, [])


def test_a_clean_report_is_sent_with_account_numbers_cut(rep: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    rc, sent = outcome(rep, monkeypatch, "accounts PA0TESTABCD and 123456789, marker __qd_absent__, at 2026-12-23")
    assert rc == 0 and len(sent) == 1
    bucket, name, text = sent[0]
    assert bucket == "test-reports" and re.fullmatch(r"reports/\d{4}-\d\d-\d\dT\d{6}Z\.txt", name)
    assert text == "accounts ...BCD and ...789, marker __qd_absent__, at 2026-12-23"


@pytest.mark.parametrize(
    "leak",
    [
        SECRET,
        "test%2Fsecret%2Bvalue-0123",
        base64.b64encode(SECRET.encode()).decode(),
        MAP_KEY,
        "test-paging-token",
    ],
)
def test_a_secret_in_any_form_stops_the_report_and_is_not_printed(
    rep: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], leak: str
) -> None:
    assert outcome(rep, monkeypatch, f"log line with {leak} in it") == (1, [])
    assert leak not in capsys.readouterr().err


def test_no_rendered_secret_to_check_against_sends_nothing(rep: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    for f in (rep.RUN / "secrets" / "execution").iterdir():
        f.unlink()
    assert outcome(rep, monkeypatch, "fine") == (1, [])


def test_a_secret_past_the_size_limit_still_stops_the_report(rep: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    assert outcome(rep, monkeypatch, "x" * (rep.MAX_BYTES + 5) + SECRET) == (1, [])


def test_a_journal_line_gives_only_the_named_fields(rep: ModuleType, tmp_path: Path) -> None:
    p = tmp_path / "j.jsonl"
    rec = {"ts": "t", "event": "armed", "off": ["feeds"], "armed": {"x": 1}, "symbol": "ZZZ", "price": 1.23, "day": -9}
    p.write_text(json.dumps(rec) + "\n[1]\ntorn")
    head, line, *rest = rep.journal("clone", p).splitlines()
    assert head.startswith(f"-- clone: {p.stat().st_size} bytes, last written ")
    assert json.loads(line) == {"ts": "t", "event": "armed", "off": ["feeds"], "armed": "(left out)"}
    assert rest == ["(a line that is not a JSON object)"] * 2
    assert "UNREADABLE" in rep.journal("clone", tmp_path / "none")


def test_no_log_of_the_units_that_handle_secrets(rep: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[str] = []

    def fake(argv: list[str], timeout_s: int = 0) -> str:
        asked.append(argv[-1])
        return ""

    monkeypatch.setattr(rep, "run", fake)
    rep.unit_logs(["qd-secrets.service", "qd-alert@x.service", "qd-options-clone-session.service"])
    assert asked == ["qd-options-clone-session.service"]


def test_build_runs_reads_only(rep: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[list[str]] = []

    def fake(argv: list[str], timeout_s: int = 0) -> str:
        calls.append(argv)
        return "qd-api-digest.service loaded inactive dead x\n" if "list-units" in argv else "ok\n"

    monkeypatch.setattr(rep, "run", fake)
    rep.build(rep.dt.datetime(2026, 1, 5, tzinfo=rep.dt.UTC))
    assert {(Path(c[0]).name, c[1] if c[0] == "systemctl" else "") for c in calls} == {
        ("qd-status", ""),
        ("systemctl", "list-units"),
        ("systemctl", "show"),
        ("journalctl", ""),
    }


CURL = """#!/usr/bin/env bash
printf '%s\\n' "$*" >> "$LOG"
case "$*" in *169.254.169.254*) printf '{"access_token":"test-token-not-real"}'; exit 0 ;; esac
for a in "$@"; do case "$a" in @/dev/fd/*) cat "${a#@}" > "$LOG.header" ;; @*) cat "${a#@}" > "$LOG.body" ;; esac; done
printf '%s' "$CODE"
"""


def upload(tmp_path: Path, code: str, bucket: str = "test-reports") -> subprocess.CompletedProcess[str]:
    (tmp_path / "curl").write_text(CURL)
    (tmp_path / "curl").chmod(0o755)
    env = {**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}", "LOG": str(tmp_path / "log"), "CODE": code}
    argv = [str(ROOT / "bin" / "qd-report-send"), bucket, "reports/2026-01-05T120000Z.txt"]
    return subprocess.run(argv, input="hello", capture_output=True, text=True, env=env, check=False)


def test_send_creates_a_new_object_and_keeps_the_token_off_the_command_line(tmp_path: Path) -> None:
    p = upload(tmp_path, "200")
    assert p.returncode == 0, p.stderr
    argv = (tmp_path / "log").read_text()
    assert "/b/test-reports/o?uploadType=media&ifGenerationMatch=0&name=reports%2F2026-01-05T120000Z.txt" in argv
    assert "test-token-not-real" not in argv + p.stdout + p.stderr
    assert (tmp_path / "log.header").read_text() == "Authorization: Bearer test-token-not-real\n"
    assert (tmp_path / "log.body").read_text() == "hello"


def test_send_fails_on_a_refusal_and_on_a_bad_bucket(tmp_path: Path) -> None:
    assert upload(tmp_path, "403").returncode == 1
    assert upload(tmp_path, "200", "x/../y").returncode == 2


def test_the_unit_is_off_without_the_file_and_never_pages() -> None:
    unit = (ROOT / "systemd" / "qd-report.service").read_text()
    assert "ConditionPathExists=/etc/quantdesk/report-bucket\n" in unit and "OnFailure" not in unit
    assert "OnCalendar=" in (ROOT / "systemd" / "qd-report.timer").read_text()
