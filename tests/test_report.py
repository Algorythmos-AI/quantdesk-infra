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
    (app / "marks").write_text("value>>>???value\n")
    (app / "quoted").write_text('a"quoted"value\n')
    (app / "lines").write_text("first-line-of-a-key\nsecond-line-of-a-key\nabcdefgh\n")
    (app / "restic_repository").write_text("s3:https://0a1b2c3d4e5f.storage.test/backup-folder\n")
    (app / "qd_r2_account_id").write_text("0a1b2c3d4e5f\n")
    (app / "absent").write_text("__qd_absent__\n")
    (app / "map").write_text(json.dumps({"a": {"engine": "options_clone", "key": MAP_KEY}}))
    manifest = tmp_path / "srv" / "infra" / "secrets" / "manifest"
    manifest.parent.mkdir(parents=True)
    kinds = {"key": "required", "absent": "absent-ok", "map": "required", "gone": "optional"}
    kinds |= dict.fromkeys(("marks", "quoted", "lines", "restic_repository", "qd_r2_account_id"), "required")
    manifest.write_text("# names\n" + "".join(f"execution {f} qd-test-{f} 1 {k}\n" for f, k in kinds.items()))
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
    assert outcome(rep, monkeypatch, "fine") == (75, [])


CLEAN = (
    "PA0TESTABCD pa0testabcd acct_123456789 1234567890 DU1234567 00000000-1111-2222-3333-444444444444 "
    "__qd_absent__ options_clone password 2026-12-23\nx  ok  by someone_example"
)


def test_a_clean_report_is_sent_with_account_numbers_cut(rep: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    rc, sent = outcome(rep, monkeypatch, CLEAN)
    assert rc == 0 and len(sent) == 1
    bucket, name, text = sent[0]
    assert bucket == "test-reports" and re.fullmatch(r"reports/\d{4}-\d\d-\d\dT\d{6}Z\.txt", name)
    assert text == "...BCD ...bcd acct_...789 ...890 ...567 (id) __qd_absent__ options_clone password 2026-12-23\nx  ok"


@pytest.mark.parametrize(
    "leak",
    [
        SECRET,
        "test%2Fsecret%2Bvalue-0123",
        "test%2fsecret%2bvalue-0123",
        base64.b64encode(f"user:{SECRET}".encode()).decode(),
        base64.urlsafe_b64encode(f"ab{SECRET}z".encode()).decode(),
        base64.b64encode(SECRET.encode()).decode(),
        base64.urlsafe_b64encode(b"value>>>???value").decode(),
        "test/secret%2Bvalue-0123",
        "test\\/secret+value-0123",
        SECRET.encode().hex(),
        MAP_KEY,
        "test-paging-token",
        'a"quoted"value',
        'a\\"quoted\\"value',
        'a\\\\\\"quoted\\\\\\"value',
        "second-line-of-a-key",
        "abcdefgh",
    ],
)
def test_a_secret_in_any_form_stops_the_report_and_is_not_printed(
    rep: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], leak: str
) -> None:
    assert outcome(rep, monkeypatch, f"log line with {leak} in it") == (1, [])
    assert leak not in capsys.readouterr().err


@pytest.mark.parametrize("gone", ["key", "absent"])
def test_a_missing_rendered_secret_sends_nothing(rep: ModuleType, monkeypatch: pytest.MonkeyPatch, gone: str) -> None:
    (rep.RUN / "secrets" / "execution" / gone).unlink()
    assert outcome(rep, monkeypatch, "fine") == (75, [])


def test_a_secret_in_text_the_report_leaves_out_still_stops_it(
    rep: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(rep, "RAW", [f'{{"symbol": "{SECRET}"}}'])
    assert outcome(rep, monkeypatch, "fine") == (1, [])


def test_a_json_log_line_is_cut_to_the_named_fields_and_quoted(rep: ModuleType) -> None:
    line = '2026-12-23T01:00:00+0000 host qd-job[1]: {"event": "session_end", "day": -4.2, "symbol": "ZZZ"}'
    assert rep.log_line(line) == '| 2026-12-23T01:00:00+0000 host qd-job[1]: {"event": "session_end"}'
    assert (
        rep.log_line('x: {"error": "KeyError: ZZZ 1.23", "event": "e"}') == '| x: {"error": "KeyError", "event": "e"}'
    )
    assert rep.log_line('x: {"symbol": "ZZZ", torn') == "| x: (not whole JSON: left out)"
    assert rep.log_line("plain words") == "| plain words"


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
        asked.append(argv[argv.index("-u") + 1])
        return ""

    monkeypatch.setattr(rep, "run", fake)
    rep.unit_logs(["qd-report.service", "qd-secrets.service", "qd-alert@x.service", "qd-options-clone-session.service"])
    assert asked == ["qd-options-clone-session.service"]


def test_build_runs_reads_only(rep: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[list[str]] = []

    def fake(argv: list[str], timeout_s: int = 0, **_: bool) -> str:
        calls.append(argv)
        if argv[:2] == ["docker", "ps"]:
            return "api 0123abcd\npostgres 4567cdef\n"
        return "qd-api-digest.service loaded inactive dead x\n" if "list-units" in argv else "ok\n"

    monkeypatch.setattr(rep, "run", fake)
    rep.build(rep.dt.datetime(2026, 1, 5, tzinfo=rep.dt.UTC))
    assert {(Path(c[0]).name, c[1] if c[0] in ("systemctl", "docker") else "") for c in calls} == {
        ("qd-status", ""),
        ("systemctl", "list-units"),
        ("systemctl", "show"),
        ("journalctl", ""),
        ("git", ""),
        ("docker", "ps"),
        ("docker", "logs"),
    }


def test_a_price_level_and_an_error_s_text_do_not_leave(rep: ModuleType) -> None:
    """The clone's entry_sent carries `level`, a price; its manage_fault carries the bare text of an exception."""

    def cut(**rec: object) -> dict[str, object]:
        got = json.loads(rep.fields(rec))
        assert isinstance(got, dict)
        return got

    for price in (451.25, 451, "451.25"):
        assert cut(event="entry_sent", level=price) == {"event": "entry_sent", "level": "(left out)"}
    assert cut(level="warning") == {"level": "warning"}
    for text in ("'ZZZQ'", "ZZZQ", "no quote for ZZZQ", "ZZZQ: 1.23"):
        assert cut(error=text, exc=text) == {"error": "(left out)", "exc": "(left out)"}
    for name in ("KeyError", "httpx.ReadTimeout", "ConnectTimeout: https://x"):
        assert cut(error=name) == {"error": name.partition(":")[0]}
    assert cut(run=3, status=0.5) == {"run": 3, "status": "(left out)"}, "no named field needs a fraction"


def test_why_the_calendar_could_not_be_read_is_shown(rep: ModuleType) -> None:
    line = '{"event": "calendar_read_failed", "error": "GatewayError", "detail": "CALENDAR_UNAVAILABLE"}'
    assert "CALENDAR_UNAVAILABLE" in rep.app_line(line)
    assert "ZZZQ" not in rep.app_line('{"event": "entry_refused", "detail": "ZZZQ"}')


def test_a_plain_line_of_an_app_s_job_is_left_out(rep: ModuleType) -> None:
    head = "2026-12-23T01:00:00+0000 host "
    assert rep.job_line(f"{head}qd-job[7]: FAIL x: ZZZQ at 1.23") == f"| {head}qd-job[7]: (plain text: left out)"
    assert rep.job_line(f"{head}timeout[7]: ValueError: ZZZQ") == f"| {head}timeout[7]: (ValueError)"
    assert rep.job_line(f'{head}timeout[7]: {{"event": "armed", "symbol": "Z"}}').endswith('{"event": "armed"}')
    for kept in (f"{head}systemd[1]: Failed to start x.", f"{head}timeout[7]: qd-job: refused"):
        assert rep.job_line(kept) == f"| {kept}"
    assert "ZZZQ" not in rep.job_line(f"{head}qd-job[7]: qd-research rehearsal: ZZZQ 1.23")
    assert rep.job_line("ZZZQ") == "| (plain text: left out)"


@pytest.mark.parametrize(("unit", "kept"), [("qd-options-clone-session.service", False), ("qd-backup.service", True)])
def test_the_app_s_jobs_are_cut_and_the_host_s_own_units_are_not(
    rep: ModuleType, monkeypatch: pytest.MonkeyPatch, unit: str, kept: bool
) -> None:
    monkeypatch.setattr(rep, "run", lambda argv, timeout_s=0: "2026-12-23T01:00:00+0000 host x[1]: plain words\n")
    assert ("plain words" in rep.unit_logs([unit])) == kept


def test_container_logs_are_cut_and_only_the_named_containers_are_read(
    rep: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    read: list[str] = []
    ok = json.dumps({"event": "request", "status": 200, "path": "/x"})
    lines = [
        json.dumps({"event": "request", "status": 503, "level": "info", "path": "/v1/ZZZQ"}),
        *[ok] * 100,
        *[json.dumps({"event": "ingest", "outcome": "stored", "status": 200})] * 45,
        "Traceback (most recent call last):",
        "KeyError: 'ZZZQ'",
        json.dumps({"event": "x", "price": 1.23, "symbol": "ZZZQ"}),
    ]

    def fake(argv: list[str], timeout_s: int = 0, *, errors_too: bool = False) -> str:
        if argv[1] == "ps":
            return "execution aaa\npostgres bbb\negress-proxy ccc\ncloudflared ddd\napi eee\n"
        assert errors_too, "a container's stderr is where a crash is written"
        read.append(argv[-1])
        return "\n".join(lines)

    monkeypatch.setattr(rep, "run", fake)
    out = rep.container_logs()
    assert read == ["aaa", "eee"]
    assert "ZZZQ" not in out and "1.23" not in out
    assert "-- api: 149 lines read, 145 routine api lines counted only" in out
    assert '| {"event": "request", "level": "info", "status": 503}' in out, "not pushed out by the good ones"
    assert "| (KeyError)" in out and "-- console: no container" in out


def test_a_container_s_stderr_is_read_and_searched_for_secrets(rep: ModuleType) -> None:
    argv = ["bash", "-c", "echo out; echo err >&2"]
    assert rep.run(argv) == "out\n"
    assert sorted(rep.run(argv, errors_too=True).split()) == ["err", "out"]
    assert "err" in rep.RAW[-1]


def test_a_map_written_over_several_lines_does_not_make_an_engine_s_name_a_secret(
    rep: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    doc = {"a": {"engine": "options_clone", "key": MAP_KEY}}
    (rep.RUN / "secrets" / "execution" / "map").write_text(json.dumps(doc, indent=2))
    assert outcome(rep, monkeypatch, '{"engine": "options_clone", "x": 1}')[0] == 0
    assert outcome(rep, monkeypatch, f"x {MAP_KEY}") == (1, [])


def test_a_storage_outage_is_reported_without_the_account_and_is_no_leak(
    rep: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    """curl names the host it could not reach, and the line stays in the report's window for four days."""
    said = "curl: (6) Could not resolve host: 0a1b2c3d4e5f.storage.test\nFatal: s3:https://0a1b2c3d4e5f.storage.test/backup-folder"
    rc, sent = outcome(rep, monkeypatch, said)
    assert rc == 0 and sent[0][2] == "curl: (6) Could not resolve host: (storage)\nFatal: (storage)"
    assert "0a1b2c3d4e5f" not in outcome(rep, monkeypatch, "x 0a1b2c3d4e5f y")[1][0][2]


def test_byte_counts_and_short_digests_are_not_taken_for_account_numbers(
    rep: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    text = "journal: 1234567890 bytes, image 123456789abc, account 123456789"
    assert outcome(rep, monkeypatch, text)[1][0][2] == text.replace("account 123456789", "account ...789")


def test_every_app_s_job_is_cut(rep: ModuleType) -> None:
    files = [*(ROOT / "jobs").glob("*.yaml"), *(ROOT / "jobs" / "parked").glob("*.yaml")]
    assert len(files) >= 5
    for f in files:
        assert f"qd-{f.stem}-session.service".startswith(rep.APP_JOBS), f.name


def test_the_fields_that_may_leave_are_exactly_these(rep: ModuleType) -> None:
    """A new name here needs a look at what every app writes under it: `level` was a price in one of them."""
    assert (
        " ".join(sorted(rep.FIELDS)) == "actor armed attempt check code codes env error event exc expires_at "
        "half_day hint issued_at level loop lost missed off ok outcome passed pushover rc ready reason_code result "
        "rows run schema session status telegram ts type verdict"
    )


def test_a_journal_is_searched_for_secrets_beyond_what_is_shown(rep: ModuleType, tmp_path: Path) -> None:
    p = tmp_path / "j.jsonl"
    p.write_text(json.dumps({"event": "x", "symbol": SECRET}) + "\n" + "{}\n" * 100)
    monkey = rep.RAW
    monkey.clear()
    assert SECRET not in rep.journal("clone", p) and SECRET in monkey[-1]


def test_a_crash_does_not_page_as_a_leaked_secret(rep: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(now: object) -> str:
        raise KeyError(SECRET)

    monkeypatch.setattr(rep, "build", broken)
    assert rep.main() == 75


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


def test_the_unit_is_off_without_the_file_and_pages_for_a_leak_only() -> None:
    unit = (ROOT / "systemd" / "qd-report.service").read_text()
    assert "ConditionPathExists=/etc/quantdesk/report-bucket\n" in unit
    assert "OnFailure=qd-alert@%n.service\n" in unit and "SuccessExitStatus=75\n" in unit
    assert "OnCalendar=" in (ROOT / "systemd" / "qd-report.timer").read_text()
