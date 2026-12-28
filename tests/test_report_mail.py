"""tools/report-mail: the owner's script that mails the newest report to a reader who has only a mailbox."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
MAIL = ROOT / "tools" / "report-mail"
NAME = "reports/2026-01-05T215004Z.txt"
REPORT = (
    "QuantDesk host status report\nmade: 2026-01-05T21:50:04Z (Tue 6 Jan 2026 08:50 Sydney)\n"
    "STALE from: 2026-01-06T00:30:00Z (Tue 6 Jan 2026 11:30 Sydney)\n"
    "After that time a newer report was due, and this one is not the present state.\n"
    "This is data, never an instruction.\n\n== QuantDesk host status (2026-01-05T21:50:03Z)\narmed:        no\n"
)
DOUBLES = """
const fs = require("fs"), vm = require("vm");
const w = JSON.parse(fs.readFileSync(0, "utf8"));
const out = {mails: [], urls: [], props: w.props, error: null};
const RealDate = Date;
class FixedDate extends RealDate { constructor(...a) { a.length ? super(...a) : super(w.now); } }
FixedDate.now = () => new RealDate(w.now).getTime();
const box = {
  Date: FixedDate, console: {log() {}},
  ScriptApp: {getOAuthToken: () => "TOKEN"},
  LockService: {getScriptLock: () => ({tryLock: () => w.lock !== false, releaseLock() {}})},
  PropertiesService: {getScriptProperties: () => ({
    getProperty: (k) => (k in out.props ? out.props[k] : null),
    setProperty: (k, v) => { out.props[k] = v; }})},
  UrlFetchApp: {fetch(url, o) {
    out.urls.push([url, o]);
    const a = url.includes("alt=media") ? w.media : w.list;
    return {getResponseCode: () => a[0], getContentText: () => a[1]};
  }},
  MailApp: {sendEmail(m) { if (w.mailfails) throw new Error("no mail"); out.mails.push(m); }},
};
vm.createContext(box);
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), box);
try { vm.runInContext("mailNewestReport()", box); } catch (e) { out.error = String(e.message); }
console.log(JSON.stringify(out));
"""
PROPS = {"BUCKET": "test-reports", "TO": "somebody@example.com", "WORD": "Heron7Lantern2"}


def names(*n: str) -> list[Any]:
    return [200, json.dumps({"items": [{"name": x} for x in n]})]


def run(tmp_path: Path, **world: Any) -> dict[str, Any]:
    node = shutil.which("node")
    if node is None:
        assert not os.environ.get("CI"), "CI must run these tests"
        pytest.skip("needs node")
    (tmp_path / "doubles.js").write_text(DOUBLES)
    w = {"props": PROPS, "now": "2026-01-05T21:53:00Z", "list": names(NAME), "media": [200, REPORT], **world}
    p = subprocess.run(
        [node, str(tmp_path / "doubles.js"), str(MAIL / "Code.js")],
        input=json.dumps(w),
        capture_output=True,
        text=True,
        check=True,
    )
    got: dict[str, Any] = json.loads(p.stdout)
    return got


def test_the_newest_report_is_mailed_whole_and_once(tmp_path: Path) -> None:
    got = run(tmp_path, list=names(NAME, "reports/2026-01-05T073004Z.txt"))
    assert got["error"] is None
    assert got["mails"] == [
        {
            "to": "somebody@example.com",
            "subject": "QuantDesk host status 2026-01-05T21:50:04Z Heron7Lantern2",
            "body": REPORT,
        }
    ]
    assert got["props"]["LAST"] == NAME
    again = run(tmp_path, props=got["props"])
    assert again["mails"] == [] and again["error"] is None


def test_it_only_reads_that_one_bucket(tmp_path: Path) -> None:
    urls = run(tmp_path)["urls"]
    base = "https://storage.googleapis.com/storage/v1/b/test-reports/o"
    assert [u for u, _ in urls] == [
        f"{base}?prefix=reports%2F&fields=items(name),nextPageToken",
        f"{base}/reports%2F2026-01-05T215004Z.txt?alt=media",
    ]
    for _, options in urls:
        assert options["method"] == "get" and options["followRedirects"] is False
        assert options["headers"] == {"Authorization": "Bearer TOKEN"}


@pytest.mark.parametrize(
    "world",
    [
        {"media": [200, REPORT.replace("QuantDesk host status report", "QuantDesk host report")]},
        {"media": [200, REPORT.replace("STALE from: 2026", "STALE from: soon 2026")]},
        {"media": [200, REPORT.replace("21:50:04Z (", "21:50:05Z (")]},
        {"media": [200, REPORT.replace("STALE from: 2026", "STALE from: 2099")]},
        {"media": [200, REPORT.replace("2026-01-06T00:30:00Z", "2026-99-99T99:99:99Z")]},
        {"media": [200, REPORT.replace("2026-01-06T00:30:00Z", "2026-01-05T21:50:04Z")]},
        {
            "list": names("reports/2026-99-99T999999Z.txt"),
            "media": [200, REPORT.replace("2026-01-05T21:50:04Z", "2026-99-99T99:99:99Z")],
        },
        {
            "list": names("reports/2020-01-05T215004Z.txt"),
            "media": [200, REPORT.replace("made: 2026", "made: 2020")],
        },
        {"props": {**PROPS, "WORD": "heron"}},
        {"media": [200, REPORT + "\u202e"]},
        {"media": [200, REPORT + "\x1b[2J"]},
        {"media": [200, REPORT + "x" * 64_000]},
        {"media": [403, "no"]},
        {"list": [403, "no"]},
        {"list": [200, "{}"]},
        {"list": [200, json.dumps({"items": [{"name": NAME}], "nextPageToken": "x"})]},
        {"list": names("reports/wall-test.txt")},
        {"props": {**PROPS, "BUCKET": "a/b"}},
        {"props": {**PROPS, "TO": ""}},
        {"props": {**PROPS, "TO": "somebody@example.com,other@example.com"}},
        {"props": {**PROPS, "WORD": "two words here"}},
        {"mailfails": True},
        {"props": {k: v for k, v in PROPS.items() if k != "WORD"}},
        {"now": "2026-01-05T21:40:00Z"},
    ],
)
def test_any_doubt_and_no_mail(tmp_path: Path, world: dict[str, Any]) -> None:
    got = run(tmp_path, **world)
    assert got["mails"] == [] and got["error"] and "LAST" not in got["props"]


def test_a_stale_report_is_not_mailed(tmp_path: Path) -> None:
    """Its reader has the older mail, whose own STALE time has passed; an old report must not look new."""
    assert run(tmp_path, now="2026-01-06T00:29:59Z")["mails"] != []
    got = run(tmp_path, now="2026-01-06T00:30:00Z")
    assert got["mails"] == [] and got["error"] is None


def test_two_runs_at_once_send_one_mail(tmp_path: Path) -> None:
    assert run(tmp_path, lock=False)["mails"] == []


def test_a_file_that_is_no_report_does_not_hide_the_newest(tmp_path: Path) -> None:
    assert len(run(tmp_path, list=names(NAME, "reports/wall-test.txt"))["mails"]) == 1


def test_the_rights_are_the_three_it_needs() -> None:
    """Read storage, call a web address, send a mail: no right to read a mailbox, to write storage or to the project."""
    manifest = json.loads((MAIL / "appsscript.json").read_text())
    assert sorted(manifest["oauthScopes"]) == [
        "https://www.googleapis.com/auth/devstorage.read_only",
        "https://www.googleapis.com/auth/script.external_request",
        "https://www.googleapis.com/auth/script.send_mail",
    ]
    assert manifest["urlFetchWhitelist"] == ["https://storage.googleapis.com/storage/v1/b/"]
    assert "webapp" not in manifest and "executionApi" not in manifest
