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
