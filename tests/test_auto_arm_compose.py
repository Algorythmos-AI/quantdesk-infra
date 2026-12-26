"""compose/qd-execution.yaml's `auto-arm`: the requester's container, and the decisions folder as its three readers
mount it.

qd-auto-arm starts it (`qd-job execution auto-arm-request auto-arm request`); nothing else does: it is behind the
`jobs` profile, is never restarted, and with no argument its program only prints its usage. It holds one key of its
own, reaches the api and nothing outside, and writes one folder of its own. The program is in the order service's
image and guards its own window and its own once-a-night mark; this file pins what the host gives it."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
DECISIONS = "/srv/quantdesk/auto-arm/decisions"
KEY = "qd_auto_arm_key"


def projects() -> dict[str, dict[str, Any]]:
    return {f.stem: yaml.safe_load(f.read_text()) for f in sorted((ROOT / "compose").glob("qd-*.yaml"))}


def service(project: str, name: str) -> dict[str, Any]:
    svc: dict[str, Any] = projects()[project]["services"][name]
    return svc


def requester() -> dict[str, Any]:
    return service("qd-execution", "auto-arm")


def test_nothing_but_a_run_by_name_starts_the_requester() -> None:
    svc = requester()
    assert svc["profiles"] == ["jobs"], "`up` never starts it, and the hardening check reads the jobs profile"
    assert svc["restart"] == "no", "not after a restart of Docker either"
    assert "depends_on" not in svc and svc["healthcheck"] == {"disable": True}
    for name, doc in projects().items():
        for other, s in doc["services"].items():
            assert "auto-arm" not in (s.get("depends_on") or {}), f"{name}:{other}"


def test_it_runs_the_requester_and_with_no_argument_asks_for_nothing() -> None:
    """The entrypoint names the program and not what to do: a run without `request` or `state` prints the usage."""
    svc = requester()
    assert svc["entrypoint"] == ["python", "-I", "-m", "quantdesk_execution.auto_arm"]
    assert "command" not in svc
    assert svc["image"] == service("qd-execution", "execution")["image"], "the release the owner deployed"


def test_it_is_hardened_like_its_neighbours() -> None:
    svc, job = requester(), service("qd-execution", "job")
    for k in ("cgroup_parent", "read_only", "cap_drop", "security_opt", "init", "logging", "tmpfs", "user"):
        assert svc[k] == job[k], k
    assert svc["mem_limit"] and svc["cpus"] and svc["pids_limit"]


def test_it_holds_its_own_key_and_no_other_and_no_other_container_holds_it() -> None:
    assert requester()["secrets"] == [{"source": KEY, "target": KEY}]
    for name, doc in projects().items():
        for other, s in doc["services"].items():
            held = {x["source"] if isinstance(x, dict) else x for x in s.get("secrets") or []}
            assert (KEY in held) == ((name, other) == ("qd-execution", "auto-arm")), f"{name}:{other}"
    lines = [x.split() for x in (ROOT / "secrets" / "manifest").read_text().splitlines() if KEY in x]
    assert lines == [["execution", KEY, "qd-execution-auto-arm-key", "10020", "optional"]], (
        "optional: while it has no version no file is written, only this container cannot start, the render goes on"
    )


def test_its_environment_is_fixed_here_and_names_no_way_out() -> None:
    """Every name the program reads is set here, so the owner's env file cannot redirect it; the account ref alone
    comes from that file. No proxy, no database, no kill folder."""
    svc = requester()
    assert svc["environment"] == {
        "TZ": "UTC",
        "QD_API_URL": "http://api:8000",
        "QD_AUTO_ARM_KEY_ID": "auto-arm",
        "QD_AUTO_ARM_DECISIONS": "/decisions",
        "QD_AUTO_ARM_STATE": "/state",
    }


def test_it_reads_the_decisions_and_writes_one_folder_of_its_own() -> None:
    assert requester()["volumes"] == [f"{DECISIONS}:/decisions:ro", "/srv/quantdesk/auto-arm/requester:/state"]


def test_its_address_is_its_own_and_no_proxy_rule_names_it() -> None:
    """With no fixed address Docker could give it one the proxy lets out. Not on the engines' network."""
    nets = requester()["networks"]
    assert set(nets) == {"qd-internal"}
    address = nets["qd-internal"]["ipv4_address"]
    used = [
        (s.get("networks") or {}).get("qd-internal", {}).get("ipv4_address")
        for doc in projects().values()
        for s in doc["services"].values()
        if isinstance(s.get("networks"), dict)
    ]
    assert used.count(address) == 1
    for rel in ("egress-proxy/squid.conf", "bin/qd-firewall", "bin/qd-egress-reset"):
        assert not re.search(re.escape(address) + r"\b", (ROOT / rel).read_text()), rel


def test_the_three_readers_mount_the_decisions_read_only_and_nobody_else_does() -> None:
    """The api judges the decision itself; the order service waits for the confirmation. Each is told where."""
    want = {
        ("qd-execution", "auto-arm"): "/decisions",
        ("qd-execution", "execution"): "/decisions",
        ("qd-platform", "api"): "/auto-arm/decisions",
    }
    got = {}
    for name, doc in projects().items():
        for svc, s in doc["services"].items():
            for v in s.get("volumes") or []:
                source, target, *mode = str(v).split(":")
                if source.startswith("/srv/quantdesk/auto-arm") and not source.endswith("/requester"):
                    assert source == DECISIONS and mode == ["ro"], f"{name}:{svc}: {v}"
                    got[(name, svc)] = target
                assert source not in ("/srv", "/srv/quantdesk"), f"{name}:{svc} mounts everything"
    assert got == want
    assert service("qd-execution", "execution")["environment"]["QD_AUTO_ARM_DECISIONS"] == "/decisions"
    assert service("qd-platform", "api")["environment"]["QD_API_ARM_DECISIONS"] == "/auto-arm/decisions"
