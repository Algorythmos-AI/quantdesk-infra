"""The host commands are run by path (`sudo /srv/quantdesk/infra/bin/qd-install-units`, the units' ExecStart lines),
so each must carry its executable bit in git. qd-lib.sh is sourced, never run. qd-install-units enables every timer
file of systemd/ by name, so each timer must be installable and start a service that exists."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCED = {"bin/qd-lib.sh", "secrets/manifest"}


def test_every_host_command_is_executable_in_git() -> None:
    out = subprocess.run(
        ["git", "ls-files", "-s", "bin", "secrets"], cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout
    not_executable = [
        line.split("\t", 1)[1]
        for line in out.splitlines()
        if line.split("\t", 1)[1] not in SOURCED and not line.startswith("100755")
    ]
    assert not not_executable, f"committed without the executable bit: {not_executable}"


def test_every_static_timer_is_installable_and_starts_a_service_that_exists() -> None:
    timers = sorted((ROOT / "systemd").glob("*.timer"))
    assert timers, "systemd/ holds no timer"
    for t in timers:
        text = t.read_text()
        assert "[Install]\nWantedBy=timers.target" in text, f"{t.name}: not enabled by `systemctl enable`"
        unit = re.search(r"^Unit=(\S+)$", text, re.M)
        assert unit is not None, f"{t.name}: no Unit= line"
        service = ROOT / "systemd" / unit.group(1)
        assert service.is_file(), f"{t.name}: starts {unit.group(1)}, which systemd/ does not hold"
        helper = re.search(r"^ExecStart=/usr/local/sbin/(\S+)", service.read_text(), re.M)
        assert helper is not None, f"{service.name}: no helper in ExecStart"
        assert (ROOT / "bin" / helper.group(1)).is_file() or (ROOT / "secrets" / helper.group(1)).is_file()


def test_install_units_enables_the_timers_of_systemd_by_glob() -> None:
    text = (ROOT / "bin" / "qd-install-units").read_text()
    assert "static_timers=(systemd/*.timer)" in text
    assert 'systemctl enable --now "${static_timers[@]##*/}"' in text
