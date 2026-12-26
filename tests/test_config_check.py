"""qd_config_ok (bin/qd-lib.sh) with the real `docker compose config -q` on the shipped compose files: what a bad line
in the owner's quiet hours does to a whole project, and that a host with none of the new files is refused nothing.
Compose only parses here: no daemon is asked and nothing is started. The gates around it are in test_deploy.sh, on
doubles."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
DOCKER = shutil.which("docker")
COMPOSE = DOCKER and subprocess.run([DOCKER, "compose", "version"], capture_output=True, check=False).returncode == 0
real = pytest.mark.skipif(not COMPOSE, reason="docker compose is not installed here (make ci needs it anyway)")
LINE = "QD_QUIET_HOURS=22:00-07:00 Europe/London"
APPS = {"api": "qd-platform", "console": "qd-platform", "execution": "qd-execution", "market-data": "qd-market-data"}
APPS |= {"options-clone": "qd-options-clone", "gap-hunter": "qd-gap-hunter", "research": "qd-research"}
BROKEN = {
    "an open quote": 'QD_QUIET_HOURS="22:00-07:00 Europe/London\n',
    "an open single quote": "QD_QUIET_HOURS='22:00-07:00 Europe/London\n",
    "a line broken after the hours": "QD_QUIET_HOURS=22:00-07:00\nEurope/London\n",
    "${": LINE + "${\n",
    "a folder": None,
}
CLEANED = {
    "quotes": 'QD_QUIET_HOURS="22:00-07:00 Europe/London"\n',
    "a comment": LINE + " # night\n",
    "export": f"export {LINE}\n",
    "a blank at the end": LINE + " \n",
    "CRLF": LINE + "\r\n",
    "two lines": f"{LINE}\n{LINE}\n",
}


class Host:
    def __init__(self, tmp: Path) -> None:
        self.srv, self.tmp = tmp / "srv", tmp
        self.compose = self.srv / "infra" / "compose"
        self.compose.mkdir(parents=True)
        for f in (ROOT / "compose").glob("*.yaml"):
            (self.compose / f.name).write_text(f.read_text().replace("/srv/quantdesk", str(self.srv)))
        self.bin = tmp / "bin"
        self.bin.mkdir()
        asks = f"[[ \" $* \" == *' config -q '* ]] && exec '{DOCKER}' \"$@\""
        for name, text in {
            "docker": f"#!/usr/bin/env bash\n{asks}\necho \"$*\" >> '{tmp}/other'; exit 99\n",
            "timeout": (ROOT / "tests" / "stubs" / "timeout").read_text(),
        }.items():
            (self.bin / name).write_text(text)
            (self.bin / name).chmod(0o755)

    def setting(self, text: str | None) -> Path:
        f = self.srv / "owner" / "quiet-hours.env"
        f.parent.mkdir(exist_ok=True)
        if text is None:
            f.mkdir()
        else:
            f.write_bytes(text.encode())
        return f

    def ok(self, project: str, app: str = "") -> tuple[int, str]:
        r = subprocess.run(
            ["bash", "-c", f'set -euo pipefail; . "{ROOT}/bin/qd-lib.sh"; qd_config_ok {project} {app}'],
            capture_output=True,
            text=True,
            timeout=110,
            env={
                **{k: v for k, v in os.environ.items() if not k.startswith(("QD_", "COMPOSE_"))},
                "PATH": f"{self.bin}:{os.environ['PATH']}",
                "QD_TEST_PATHS": "1",
                "QD_ROOT": str(self.srv),
                "QD_RUN": str(self.tmp / "run"),
            },
        )
        assert not (self.tmp / "other").exists(), "it only asks compose to read"
        return r.returncode, r.stdout + r.stderr


@pytest.fixture
def h(tmp_path: Path) -> Host:
    return Host(tmp_path)


@real
@pytest.mark.parametrize("app", APPS)
def test_a_host_with_no_quiet_file_no_new_secret_and_no_auto_arm_folder_is_refused_nothing(h: Host, app: str) -> None:
    assert sorted(p.name for p in h.srv.iterdir()) == ["infra"]
    assert h.ok(APPS[app], app) == (0, "")
    if app == "api":
        assert h.ok("qd-platform") == (0, ""), "qd-deploy base"


@real
@pytest.mark.parametrize("app", ["execution", "api", "market-data"])
def test_a_good_line_is_refused_nothing(h: Host, app: str) -> None:
    h.setting(LINE + "\n")
    assert h.ok(APPS[app], app) == (0, "")


@real
@pytest.mark.parametrize("project", ["qd-execution", "qd-platform", "qd-market-data"])
@pytest.mark.parametrize("what", BROKEN)
def test_one_bad_line_makes_compose_refuse_the_whole_project_and_the_file_is_named(
    h: Host, what: str, project: str
) -> None:
    f = h.setting(BROKEN[what])
    rc, out = h.ok(project)
    assert rc == 1 and f"compose cannot read {f} " in out and f"sudo rm -r {f}" in out and "22:00" not in out
    assert "no service that is handed it, or depends on one that is, can be created" in out


HELD = {"postgres": False, "egress-proxy": False, "cloudflared": True, "console": True, "api": True}


@real
@pytest.mark.parametrize("service", HELD)
def test_which_service_a_bad_line_holds_back(h: Host, service: str) -> None:
    """What qd-up counts on, and why `qd-deploy console` and `base` are refused though neither is handed the file: `up
    --no-deps` still reads the env files of a service's `depends_on` (cloudflared, console, api). The address is no
    daemon's, so a start that gets past the files ends there."""
    f = h.setting(BROKEN["an open quote"])
    args = [str(DOCKER), "compose", "-p", "qd-platform", "-f", str(h.compose / "qd-platform.yaml"), "up", "-d"]
    env = {k: v for k, v in os.environ.items() if not k.startswith(("COMPOSE_", "DOCKER_"))}
    r = subprocess.run(
        [*args, "--no-deps", "--pull", "never", service],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
        stdin=subprocess.DEVNULL,
        env={**env, "DOCKER_HOST": f"unix://{h.tmp}/no-daemon.sock"},
    )
    assert r.returncode != 0 and (str(f) in r.stderr) is HELD[service], r.stderr


@real
@pytest.mark.parametrize("what", CLEANED)
def test_a_line_that_compose_cleans_reaches_the_container_and_is_refused_for_the_app(h: Host, what: str) -> None:
    f = h.setting(CLEANED[what])
    args = [str(DOCKER), "compose", "-p", "qd-execution", "-f", str(h.compose / "qd-execution.yaml"), "config"]
    got = subprocess.run(args, capture_output=True, text=True, check=True, timeout=60).stdout
    assert yaml.safe_load(got)["services"]["execution"]["environment"]["QD_QUIET_HOURS"] == "22:00-07:00 Europe/London"
    rc, out = h.ok("qd-execution", "execution")
    assert rc == 1 and f"the host cannot use the line in {f}" in out and "22:00" not in out
    assert h.ok("qd-platform") == (0, ""), "the base services are not handed it"


@real
@pytest.mark.parametrize("what", CLEANED)
def test_a_rollback_goes_on_with_a_line_that_only_the_host_cannot_use(h: Host, what: str) -> None:
    f = h.setting(CLEANED[what])
    rc, out = h.ok("qd-execution", "execution going-back")
    assert rc == 0 and f"the host cannot use the line in {f}" in out and "going on" in out and "22:00" not in out


@real
def test_a_rollback_is_still_refused_for_a_line_compose_cannot_read(h: Host) -> None:
    f = h.setting(BROKEN["an open quote"])
    rc, out = h.ok("qd-execution", "execution going-back")
    assert rc == 1 and f"compose cannot read {f} " in out


@real
def test_a_damaged_release_file_is_named_with_its_cure(h: Host) -> None:
    f = h.srv / "releases" / "market-data.env"
    f.parent.mkdir()
    f.write_text('QD_IMAGE_MARKET_DATA="ghcr.io/x/y@sha256:12\n')
    rc, out = h.ok("qd-market-data", "market-data")
    assert rc == 1 and f"compose cannot read {f}" in out and "sha256:12" not in out
    assert """(.action == "deploy" or .action == "rollback") and .result == "ok") | .to'""" in out
    assert "no service of qd-market-data can be created" in out
    assert "docker ps --no-trunc" in out and f"'QD_IMAGE_MARKET_DATA=<that image>' | sudo tee {f}" in out


def test_the_apps_that_are_handed_the_file_are_the_ones_the_host_checks_it_for() -> None:
    lib = (ROOT / "bin" / "qd-lib.sh").read_text()
    said = re.search(r'^QD_QUIET_APPS="([a-z -]+)"', lib, re.M)
    rows = re.findall(r"^([a-z-]+)\|(qd-[a-z-]+)\|([a-z-]+)\|", lib, re.M)
    want = set()
    for app, project, service in rows:
        svc = yaml.safe_load((ROOT / "compose" / f"{project}.yaml").read_text())["services"].get(service) or {}
        if any(e["path"].endswith("/quiet-hours.env") for e in svc.get("env_file") or []):
            want.add(app)
    assert said and set(said.group(1).split()) == want == {"api", "execution", "market-data"}
