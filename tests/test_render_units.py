"""bin/qd-render-units: the rendered units, and the refusals that keep jobs.yaml from becoming arbitrary root
commands. jobs.schema.json is checked to agree with the renderer on every case."""

from __future__ import annotations

import copy
import importlib.machinery
import importlib.util
import json
from pathlib import Path
from typing import Any

import jsonschema
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
_loader = importlib.machinery.SourceFileLoader("qd_render_units", str(ROOT / "bin" / "qd-render-units"))
_spec = importlib.util.spec_from_loader("qd_render_units", _loader)
assert _spec is not None
ru = importlib.util.module_from_spec(_spec)
_loader.exec_module(ru)

SCHEMA = json.loads((ROOT / "jobs.schema.json").read_text())
VALID = ROOT / "tests" / "fixtures" / "jobs-valid.yaml"


def base_job() -> dict[str, Any]:
    return {
        "name": "premarket",
        "calendar": "Mon..Fri 07:30",
        "project": "gap-hunter",
        "service": "job",
        "timeout_s": 600,
        "memory_max": "512M",
    }


def both_accept(doc: Any) -> tuple[bool, bool]:
    try:
        ru.validate(doc, "t")
        renderer = True
    except ru.Invalid:
        renderer = False
    schema = jsonschema.Draft202012Validator(SCHEMA).is_valid(doc)
    return renderer, schema


def test_valid_file_renders_a_timer_and_a_service_per_job(tmp_path: Path) -> None:
    assert ru.main(["--out", str(tmp_path), str(VALID)]) == 0
    names = sorted(p.name for p in tmp_path.iterdir())
    assert names == [
        "qd-execution-eod-reconcile.service",
        "qd-execution-eod-reconcile.timer",
        "qd-gap-hunter-premarket.service",
        "qd-gap-hunter-premarket.timer",
    ]


def test_timer_fires_in_new_york_without_catch_up(tmp_path: Path) -> None:
    ru.main(["--out", str(tmp_path), str(VALID)])
    t = (tmp_path / "qd-gap-hunter-premarket.timer").read_text()
    assert "OnCalendar=Mon..Fri 07:30 America/New_York\n" in t
    assert "Persistent=false" in t and "AccuracySec=1s" in t
    assert "Unit=qd-gap-hunter-premarket.service" in t


def test_service_limits_act_on_the_container(tmp_path: Path) -> None:
    ru.main(["--out", str(tmp_path), str(VALID)])
    s = (tmp_path / "qd-gap-hunter-premarket.service").read_text()
    assert "ExecStart=/usr/local/sbin/qd-job gap-hunter premarket job premarket --session=today\n" in s
    assert "Environment=QD_JOB_MEMORY_MAX=768M" in s  # the job service's mem_limit
    assert "RuntimeMaxSec=5400" in s
    assert "ExecStopPost=-/usr/bin/docker rm -f qd-gap-hunter-premarket" in s  # a timeout leaves no container
    assert "ExecStartPre=-/usr/bin/docker rm -f qd-gap-hunter-premarket" in s
    assert "OnFailure=qd-alert@%n.service" in s
    assert "Slice=quantdesk.slice" in s


def test_valid_example_passes_the_schema() -> None:
    doc = yaml.safe_load(VALID.read_text())
    assert both_accept(doc) == (True, True)


BAD: list[tuple[str, str, Any]] = [
    ("name", "name", "Premarket"),
    ("name with a space", "name", "pre market"),
    ("service with a shell separator", "service", "job;id"),
    ("service with a newline", "service", "job\nExecStart=/bin/sh"),
    ("calendar with a newline", "calendar", "Mon..Fri 07:30\nExecStartPre=/bin/sh"),
    ("calendar with its own zone", "calendar", "Mon..Fri 07:30 UTC"),
    ("calendar with a New York zone", "calendar", "Mon..Fri 07:30 America/New_York"),
    ("calendar with shell characters", "calendar", "Mon..Fri 07:30;$(id)"),
    ("calendar joining whole times with a comma", "calendar", "Mon..Fri 11:55,14:55"),
    ("unknown project", "project", "broker"),
    ("timeout too short", "timeout_s", 5),
    ("timeout too long", "timeout_s", 86400),
    ("timeout as text", "timeout_s", "600"),
    ("timeout as a boolean", "timeout_s", True),
    ("memory in bytes", "memory_max", "536870912"),
    ("memory lower-case unit", "memory_max", "512m"),
    ("memory zero", "memory_max", "0M"),
    ("args with a space", "args", ["a b"]),
    ("args with a dollar", "args", ["$(id)"]),
    ("args not a list", "args", "premarket"),
    ("description with a newline", "description", "x\nExecStart=/bin/sh"),
]


@pytest.mark.parametrize(("why", "key", "value"), BAD, ids=[b[0] for b in BAD])
def test_bad_field_is_refused_by_renderer_and_schema(why: str, key: str, value: Any) -> None:
    job = base_job()
    job[key] = value
    assert both_accept({"jobs": [job]}) == (False, False), why


@pytest.mark.parametrize("missing", ["name", "calendar", "project", "service", "timeout_s", "memory_max"])
def test_missing_field_is_refused(missing: str) -> None:
    job = base_job()
    del job[missing]
    assert both_accept({"jobs": [job]}) == (False, False)


def test_unknown_field_is_refused() -> None:
    job = base_job() | {"user": "root"}
    assert both_accept({"jobs": [job]}) == (False, False)


@pytest.mark.parametrize("doc", [[], {"jobs": []}, {"jobs": [base_job()], "extra": 1}, "jobs", None])
def test_wrong_shape_is_refused(doc: Any) -> None:
    assert both_accept(doc) == (False, False)


def test_a_bad_file_writes_nothing(tmp_path: Path) -> None:
    good = yaml.safe_load(VALID.read_text())
    bad = copy.deepcopy(good)
    bad["jobs"][1]["service"] = "x;y"
    f = tmp_path / "jobs.yaml"
    f.write_text(yaml.safe_dump(bad))
    out = tmp_path / "out"
    assert ru.main(["--out", str(out), str(f)]) == 2
    assert not out.exists()


def test_job_units_have_no_start_rate_limit() -> None:
    """Restart=no, so there is no loop to bound, and systemd counts timer starts against the limit: an hourly or a
    five-minute job was refused from its fourth start in 6 h (production's renderer exempts interval jobs for this)."""
    text = ru.service(ru.validate({"jobs": [base_job()]}, "t")[0])
    assert "StartLimitIntervalSec=0" in text
    assert "StartLimitBurst" not in text
    assert "Restart=no" in text
    assert "qd-hc-ping" not in text and "--stopped" not in text


def named_job(project: str, name: str) -> str:
    return str(ru.service(ru.validate({"jobs": [{**base_job(), "project": project, "name": name}]}, "t")[0]))


def test_only_the_listed_session_job_is_started_again_after_a_failure() -> None:
    """One daily start, so the bounded limit never refuses the timer; the two "do not run" exit codes are final; each
    failed run pages at once, because OnFailure waits for the last restart."""
    assert set(ru.RESTART) == {("options-clone", "session")}
    text = named_job("options-clone", "session")
    for line in (
        "Restart=on-failure",
        "RestartSec=10",
        "RestartPreventExitStatus=2 3 124",  # 124: the run reached its time limit; it is over, not restarted
        "StartLimitIntervalSec=28800",  # longer than a session: 3 starts a session, not 3 per 10 minutes
        "StartLimitBurst=3",
        "OnFailure=qd-alert@%n.service",
        "ExecStopPost=-/usr/local/sbin/qd-alert --stopped %n 2 3 124",
    ):
        assert line in text.splitlines(), line
    assert "Restart=no" not in text and "StartLimitIntervalSec=0" not in text
    assert "137" not in text  # an OOM kill or `docker kill` (137) is a crash: restarted, and paged as stopped early
    # [Unit] holds the limit, [Service] the restart rule
    unit, svc = text.split("[Service]")
    assert "StartLimitBurst=3" in unit and "Restart=on-failure" in svc
    for project, name in (("gap-hunter", "gap-hunter-session"), ("execution", "expiry-sweep"), ("api", "session")):
        assert "Restart=no" in named_job(project, name)


def test_the_unit_pings_for_the_jobs_that_cannot() -> None:
    # The session job pings nothing itself: a ping at its start stayed green on 21 and 22 Dec 2026 while the job stopped
    # at 09:05. qd-clone-turnup pings its check, from the bot's journal (tests/test_clone_turnup.py).
    assert "qd-hc-ping" not in named_job("options-clone", "session")
    for name, mode in (("expiry-sweep", "result"), ("eod-reconcile", "result"), ("pager-check", "exit")):
        lines = named_job("execution", name).splitlines()
        assert f"ExecStopPost=-/usr/local/sbin/qd-hc-ping qd-execution-{name} {mode}" in lines
        assert not [ln for ln in lines if ln.startswith("ExecStartPost=")]
        # the container is removed before the ping, so a slow ping never leaves it running
        assert lines.index(f"ExecStopPost=-/usr/bin/docker rm -f qd-execution-{name}") < lines.index(
            f"ExecStopPost=-/usr/local/sbin/qd-hc-ping qd-execution-{name} {mode}"
        )
    doc = (ROOT / "monitoring" / "healthchecks.md").read_text()
    for slug, _ in ru.PINGS.values():
        assert f"| `{slug}` |" in doc, f"{slug} has no row in monitoring/healthchecks.md"


def test_the_pinged_and_restarted_jobs_exist_in_the_vendored_files() -> None:
    names = set()
    for f in sorted((ROOT / "jobs").glob("*.yaml")) + sorted((ROOT / "jobs" / "parked").glob("*.yaml")):
        names |= {(j["project"], j["name"]) for j in yaml.safe_load(f.read_text())["jobs"]}
    assert set(ru.PINGS) | set(ru.RESTART) <= names


def test_the_same_job_twice_is_refused(tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert ru.main(["--out", str(out), str(VALID), str(VALID)]) == 2


PROJECT_FILE = {"api": "qd-platform", "console": "qd-platform"}


def test_every_vendored_jobs_file_renders_and_names_a_real_job_service(tmp_path: Path) -> None:
    files = sorted((ROOT / "jobs").glob("*.yaml")) + sorted((ROOT / "jobs" / "parked").glob("*.yaml"))
    assert files, "jobs/ holds no vendored jobs.yaml"
    assert ru.main(["--out", str(tmp_path), *map(str, files)]) == 0
    for f in files:
        for job in yaml.safe_load(f.read_text())["jobs"]:
            project = job["project"]
            compose = yaml.safe_load(
                (ROOT / "compose" / f"{PROJECT_FILE.get(project, 'qd-' + project)}.yaml").read_text()
            )
            svc = compose["services"].get(job["service"])
            assert svc is not None, f"{f.name}: {job['name']} runs service {job['service']!r}, absent from compose"
            assert "jobs" in svc.get("profiles", []), f"{f.name}: {job['service']} is not a profile-only job service"
            assert (tmp_path / f"qd-{project}-{job['name']}.timer").exists()


def test_a_restartable_job_ends_at_its_time_limit_and_is_not_started_again() -> None:
    """systemd restarts a unit that RuntimeMaxSec ended (Restart=on-failure counts a timeout): the session's own limit
    is `timeout`, whose exit is never restarted, and RuntimeMaxSec is only a later backstop."""
    t = base_job()["timeout_s"]
    lines = named_job("options-clone", "session").splitlines()
    start = next(x for x in lines if x.startswith("ExecStart="))
    assert start.startswith(f"ExecStart=/usr/bin/timeout -k 60 {t} /usr/local/sbin/qd-job options-clone session ")
    assert f"RuntimeMaxSec={t + 300}" in lines
    plain = named_job("execution", "expiry-sweep").splitlines()
    assert f"RuntimeMaxSec={t}" in plain and not any(x.startswith("ExecStart=/usr/bin/timeout") for x in plain)


def test_the_unit_hands_the_job_its_time_limit() -> None:
    """A job that keeps its own deadline (market-data's tape-archive) reads the unit's limit as QD_JOB_TIMEOUT_S: the
    job's timeout_s, which is RuntimeMaxSec for a plain job and `timeout`'s limit for a restartable one."""
    for project, name in (("gap-hunter", "premarket"), ("market-data", "tape-archive"), ("options-clone", "session")):
        job = ru.validate({"jobs": [{**base_job(), "project": project, "name": name, "timeout_s": 7200}]}, "t")[0]
        lines = ru.service(job).splitlines()
        assert "Environment=QD_JOB_TIMEOUT_S=7200" in lines, (project, name)
        kill = int(next(x for x in lines if x.startswith("RuntimeMaxSec=")).split("=")[1])
        assert 7200 <= kill, (project, name)  # the job's limit is the kill or below it, never after it


def test_the_vendored_market_data_tape_prune_renders_at_2230_new_york_and_pings_for_itself(tmp_path: Path) -> None:
    """market-data PRs #17 and #21: the deleting prune, at 22:30 (after the evening p2-report). The app pings
    qd-market-data-prune itself (it has egress), so the unit does not; liveness-ping stays out."""
    assert ru.main(["--out", str(tmp_path), str(ROOT / "jobs" / "market-data.yaml")]) == 0
    names = {p.name for p in tmp_path.iterdir()}
    assert "qd-market-data-tape-prune.timer" in names and "qd-market-data-tape-prune.service" in names
    assert not any("liveness" in n for n in names)
    timer_lines = (tmp_path / "qd-market-data-tape-prune.timer").read_text().splitlines()
    assert "OnCalendar=Mon..Fri 22:30 America/New_York" in timer_lines
    lines = (tmp_path / "qd-market-data-tape-prune.service").read_text().splitlines()
    assert "ExecStart=/usr/local/sbin/qd-job market-data tape-prune job prune --delete" in lines
    assert "RuntimeMaxSec=1800" in lines and "Environment=QD_JOB_MEMORY_MAX=256M" in lines
    assert "Restart=no" in lines and "OnFailure=qd-alert@%n.service" in lines
    assert not [ln for ln in lines if "qd-hc-ping" in ln]
    assert ("market-data", "tape-prune") not in ru.PINGS
    assert "| `qd-market-data-prune` |" in (ROOT / "monitoring" / "healthchecks.md").read_text()


@pytest.mark.parametrize(
    ("unit", "job"),
    [
        ("qd-execution-arm-window-check", "arm-window-check"),
        ("qd-options-clone-pipeline-check-pre-open", "pipeline-check-pre-open"),
    ],
)
def test_only_the_closed_day_jobs_are_skipped_on_a_day_with_no_session(tmp_path: Path, unit: str, job: str) -> None:
    """Audit C3: on a full market holiday the 09:20 arm-window-check finds NO_SESSION_TODAY, exits 3 and pages twice
    (execution's ARM_WINDOW_NOT_READY and qd-alert@). Audit of 21 Dec 2026: options-clone's 08:55 pre-open pipeline
    check looks for the next session's radar edition on a holiday and pages. Each one's ExecCondition skips it only
    when qd-session-today, given the job's name, prints `closed`; a skipped unit is not failed, so OnFailure does not
    page. No other job gets the condition. In a unit file `$$` is a literal `$`."""
    files = sorted((ROOT / "jobs").glob("*.yaml")) + sorted((ROOT / "jobs" / "parked").glob("*.yaml"))
    assert ru.main(["--out", str(tmp_path), *map(str, files)]) == 0
    with_condition = sorted(p.name for p in tmp_path.glob("*.service") if "ExecCondition=" in p.read_text())
    assert with_condition == [
        "qd-execution-arm-window-check.service",
        "qd-options-clone-pipeline-check-pre-open.service",
    ]
    lines = (tmp_path / f"{unit}.service").read_text().splitlines()
    cond = f"ExecCondition=/bin/sh -c 'test \"$$(/usr/local/sbin/qd-session-today {job})\" != closed'"
    assert lines.count(cond) == 1, "skip only when the helper says `closed`; any error or crash runs the check"
    assert lines.index(cond) < lines.index(f"ExecStartPre=-/usr/bin/docker rm -f {unit}")
    assert "OnFailure=qd-alert@%n.service" in lines, "a failure that is not a skip still pages"
    assert (ROOT / "bin" / "qd-session-today").is_file()


def test_the_pager_check_runs_at_09_05_new_york_every_weekday_and_pings_its_result(tmp_path: Path) -> None:
    """A9b: execution's 09:05 pager check, unparked with the arm-window check. Its unit pings
    `qd-execution-pager-check` by exit status (`/fail` on exit 3: a channel did not accept). It has no
    ExecCondition: healthchecks.io expects the ping every weekday (`5 9 * * 1-5`), holidays included."""
    jobs = ROOT / "jobs" / "execution.yaml"
    assert ru.main(["--out", str(tmp_path), str(jobs)]) == 0
    timer = (tmp_path / "qd-execution-pager-check.timer").read_text()
    assert "OnCalendar=Mon..Fri 09:05 America/New_York\n" in timer
    lines = (tmp_path / "qd-execution-pager-check.service").read_text().splitlines()
    assert any(x.startswith("ExecStart=") and x.endswith(" execution pager-check job pager-check") for x in lines)
    assert "ExecStopPost=-/usr/local/sbin/qd-hc-ping qd-execution-pager-check exit" in lines
    assert not [x for x in lines if x.startswith("ExecCondition=")]
    assert ru.PINGS[("execution", "pager-check")] == ("qd-execution-pager-check", "exit")
    assert not (ROOT / "jobs" / "parked" / "execution.yaml").exists()  # unparked with the arm-window check
    names = [j["name"] for j in yaml.safe_load(jobs.read_text())["jobs"]]
    assert {"pager-check", "arm-window-check"} <= set(names)


def test_a_failed_pager_check_is_a_warn_ping_never_an_urgent_unit_page() -> None:
    """Decision 4 of the safety plan: the 09:05 pager check never rings the owner (01:05 Sydney). Exit 3 ("ran, a
    channel did not accept") is a SuccessExitStatus, so the unit does not fail and OnFailure (qd-alert@, URGENT) does
    not fire; the "exit" ping still sends /fail (WARN), and execution refuses arming with PAGER_UNVERIFIED. Any other
    failure (exit 1: the verdict could not be written; a crash; a timeout) still fails the unit and pages."""
    lines = named_job("execution", "pager-check").splitlines()
    assert "SuccessExitStatus=3" in lines
    assert "OnFailure=qd-alert@%n.service" in lines  # a real fault still pages
    assert ru.CHECK_FAILED == {("execution", "pager-check"): (3,)}
    for name in ("expiry-sweep", "eod-reconcile", "arm-window-check"):  # nothing else gains a quiet failure
        assert not [x for x in named_job("execution", name).splitlines() if x.startswith("SuccessExitStatus=")]


def test_the_expiry_sweep_renders_at_11_55_and_14_55_new_york(tmp_path: Path) -> None:
    """On 20 Dec the host's timer read `Mon..Fri 11:55,14:55`, which systemd runs at 11:14:55 and 11:55:55 New York:
    the 14:55 do-not-exercise backstop never ran. The hours are listed in one field."""
    assert ru.main(["--out", str(tmp_path), str(ROOT / "jobs" / "execution.yaml")]) == 0
    timer = (tmp_path / "qd-execution-expiry-sweep.timer").read_text()
    assert "OnCalendar=Mon..Fri 11,14:55 America/New_York\n" in timer
