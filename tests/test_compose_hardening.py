"""ci/check-compose-hardening.py passes the shipped projects and catches each broken rule in a bad file."""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("hardening", ROOT / "ci" / "check-compose-hardening.py")
assert _spec is not None and _spec.loader is not None
h = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(h)


def test_shipped_projects_pass() -> None:
    for f in sorted((ROOT / "compose").glob("qd-*.yaml")):
        assert h.check(f) == [], f.name


def test_bad_file_fails_on_every_rule() -> None:
    errs = "\n".join(h.check(ROOT / "tests" / "fixtures" / "compose-bad.yaml"))
    for needle in (
        "read_only",
        "cap_drop",
        "no-new-privileges",
        "cgroup_parent",
        "memory limit",
        "pids_limit",
        "logging",
        "healthcheck",
        "privileged",
        "network_mode: host",
        "published ports",
        "user",
        "Docker socket",
        "neither digest-pinned",
        "qd-engines only",
        "DB_PASSWORD",
        "must be external",
    ):
        assert needle in errs, needle


# The one-shot `job` services run `docker compose run --rm job <args>`. Three of them use an image whose HEALTHCHECK
# tests what only the long-running service provides (market-data's port, execution's health document, the api's
# /livez), so they disable it; the other three images check only themselves (config, contracts lock, an import).
JOB_HEALTHCHECK_DISABLED = {"qd-market-data.yaml", "qd-execution.yaml", "qd-platform.yaml"}
JOB_HEALTHCHECK_INHERITED = {"qd-gap-hunter.yaml", "qd-options-clone.yaml", "qd-research.yaml"}
# The one other one-shot: the automatic arming's requester, run by qd-auto-arm (tests/test_auto_arm_compose.py).
OTHER_ONE_SHOTS = {("qd-execution.yaml", "auto-arm")}


def test_job_services_do_not_run_the_image_healthcheck() -> None:
    files = sorted((ROOT / "compose").glob("qd-*.yaml"))
    assert {f.name for f in files} == JOB_HEALTHCHECK_DISABLED | JOB_HEALTHCHECK_INHERITED
    for f in files:
        services = h.raw(f)["services"]
        job = services["job"]
        assert "jobs" in job["profiles"], f.name
        if f.name in JOB_HEALTHCHECK_DISABLED:
            assert job.get("healthcheck") == {"disable": True}, f.name
        else:
            assert "healthcheck" not in job, f.name
        for name, svc in services.items():
            if name == "job":
                continue
            if (f.name, name) in OTHER_ONE_SHOTS:
                assert svc["profiles"] == ["jobs"] and svc["healthcheck"] == {"disable": True}, f"{f.name}:{name}"
                continue
            assert "jobs" not in svc.get("profiles", []), f"{f.name}:{name}"
            assert "disable" not in svc["healthcheck"], f"{f.name}:{name} keeps its healthcheck"


def test_the_market_data_job_service_takes_the_units_limits() -> None:
    """The unit sets QD_JOB_MEMORY_MAX and QD_JOB_TIMEOUT_S; `qd-job` runs `docker compose run` in that environment,
    so the job service interpolates both: the memory as its mem_limit, the time limit passed into the container (the
    tape archive sets its upload deadline from it; empty when the unit predates it, and the job then assumes 1800 s)."""
    md = h.raw(ROOT / "compose" / "qd-market-data.yaml")["services"]["job"]
    assert md["environment"]["QD_JOB_TIMEOUT_S"] == "${QD_JOB_TIMEOUT_S:-}"
    assert md["mem_limit"] == "${QD_JOB_MEMORY_MAX:-512m}"
