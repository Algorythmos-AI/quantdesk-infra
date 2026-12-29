"""docs/runbooks/daily-check.md: the prompt judges lines that this repository prints, so each one must still exist."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
DOC = (ROOT / "docs" / "runbooks" / "daily-check.md").read_text()
PROMPT = DOC.split("```text\n")[1].split("```")[0]
STATUS = (ROOT / "bin" / "qd-status").read_text()
REPORT = (ROOT / "bin" / "qd-report").read_text()


STATUS_WORDS = (
    "== failed units;data disk;LOW;telegram;pushover;configured;did not accept a page;rendered;kill:;armed:;UNREADABLE;"
    "NOT KNOWN;postgres egress-proxy cloudflared"
).split(";")


@pytest.mark.parametrize("line", STATUS_WORDS)
def test_the_status_lines_it_looks_for_are_printed(line: str) -> None:
    assert line in STATUS
    assert all(word in PROMPT for word in line.split())


def test_the_report_s_own_words_for_what_it_could_not_read() -> None:
    for word in ("UNREADABLE", "NOT READ", "cut"):
        assert word in PROMPT and word in REPORT


def test_every_job_it_names_is_scheduled_and_has_ended_by_then() -> None:
    at = {}
    for f in (ROOT / "jobs").glob("*.yaml"):
        for job in yaml.safe_load(f.read_text())["jobs"]:
            at[f"qd-{f.stem}-{job['name']}"] = job["calendar"]
    named = set(re.findall(r"qd-(?:options-clone|execution|api)-[a-z-]+[a-z]", PROMPT))
    assert len(named) == 5
    for name in named:
        assert name in at, name
    for name, latest in (
        ("qd-execution-pager-check", "09:05"),
        ("qd-execution-arm-window-check", "09:20"),
        ("qd-execution-eod-reconcile", "16:45"),
        ("qd-api-audit-anchor", "16:50"),
    ):
        assert at[name].endswith(latest), "the run's time in the runbook rests on this"


def test_it_reads_and_does_nothing_else() -> None:
    commands = [x.strip() for x in PROMPT.splitlines() if x.startswith("  ") and ("gcloud" in x or "date" in x)][:3]
    assert commands[0].startswith("TZ=America/New_York date ")
    assert all(re.match(r"gcloud --configuration=qd-reader storage (ls|cat) ", c) for c in commands[1:])
    assert DOC.count("gs://") == DOC.count("gs://<BUCKET>/"), "no real bucket name in a public repository"


def test_every_field_and_event_it_reads_can_leave_the_host() -> None:
    fields = re.search(r"FIELDS = frozenset\((.*?)\.split", REPORT, re.S)
    assert fields is not None
    judged = {"flat", "flat_at_check", "event", "codes", "code"}
    assert judged <= set(re.findall(r"\w+", fields[1])), "a field it judges by"
    assert "earlier: " in REPORT and '"earlier:"' in PROMPT
    assert "those of this checkout" in REPORT and "those of the checkout" in PROMPT


def test_a_day_is_flat_only_when_both_lines_say_so() -> None:
    """The bot asks the broker at the end of every session: a missing check is never normal again."""
    evening = PROMPT.split("   EVENING:")[1].split("A closed day:")[0]
    for name in ("`verify_flat` with `flat` true", "`session_end` with `flat_at_check` true", "`verify_flat_error`"):
        assert name in evening
    assert "that is normal" not in evening
    assert "`armed`, `verify_flat` and `session_end` must be\n   there: a missing one is never good." in PROMPT


def test_it_says_that_the_status_only_report_is_not_enough_for_it() -> None:
    """It judges journals, logs and reports made every 10 minutes. The host sends none of them."""
    page = " ".join((ROOT / "docs" / "runbooks" / "daily-check.md").read_text().split())
    assert "OnCalendar=*:03/10" not in (ROOT / "systemd" / "qd-report.timer").read_text()
    assert "**Do not schedule it.** It needs the full host report, every 10 minutes" in page


def test_a_report_from_before_the_last_checks_is_refused() -> None:
    """The full report was made at :03, :13 and so on: an older one passes the 20-minute rule but not the jobs."""
    assert "before 09:21 New York in the MORNING, or before 16:51 New York in the EVENING" in PROMPT
