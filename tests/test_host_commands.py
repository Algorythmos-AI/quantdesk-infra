"""The host commands are run by path (`sudo /srv/quantdesk/infra/bin/qd-install-units`, the units' ExecStart lines),
so each must carry its executable bit in git. qd-lib.sh is sourced, never run. qd-install-units enables every timer
file of systemd/ by name, so each timer must be installable and start a service that exists."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SOURCED = {"bin/qd-lib.sh", "secrets/manifest"}


STUBS = ROOT / "tests" / "stubs"
DOCKER_DOUBLE = """#!/usr/bin/env bash
# `compose ... ps -q <service>` prints cid-<service> unless the service is in STUB_ABSENT; `inspect ... cid-<service>`
# prints the state STUB_STATES names for it ("api=running/healthy console=running/unhealthy").
svc="${@: -1}"
case " $* " in
  *" ps -q "*) [[ " ${STUB_ABSENT:-} " == *" $svc "* ]] || echo "cid-$svc" ;;
  *" inspect "*) for kv in ${STUB_STATES:-}; do [[ "cid-${kv%%=*}" == "$svc" ]] && echo "${kv#*=}"; done ;;
esac
exit 0
"""
LIVE = {
    "api": "qd-api-live",
    "console": "qd-console-live",
    "postgres": "qd-postgres-live",
    "cloudflared": "qd-tunnel-live",
}


def run_host(tmp_path: Path, cmd: list[str], **env: str) -> tuple[int, str, str]:
    """Run a host helper against the curl double (tests/stubs) and a docker double; return (exit, pings, argv)."""
    bindir = tmp_path / "bin"
    bindir.mkdir(exist_ok=True)
    (bindir / "docker").write_text(DOCKER_DOUBLE)
    (bindir / "docker").chmod(0o755)
    paging = tmp_path / "paging"
    paging.write_text("QD_HC_PING_KEY=fake-ping-key-for-tests\n")
    pages = tmp_path / "pages"
    for f in (pages, Path(f"{pages}.argv")):
        f.write_text("")
    # The doubles go in front of PATH and the variables in through env(1), so the caller's environment is kept.
    settings = {
        "QD_ROOT": str(tmp_path / "srv"),
        "QD_RUN": str(tmp_path / "run"),
        "QD_PAGING": str(paging),
        "STUB_PAGES": str(pages),
        **env,
    }
    argv = [
        "bash",
        "-c",
        'PATH="$1:$PATH"; shift; exec env "$@"',
        "_",
        f"{bindir}:{STUBS}",
        *(f"{k}={v}" for k, v in settings.items()),
        str(ROOT / "bin" / cmd[0]),
        *cmd[1:],
    ]
    r = subprocess.run(argv, capture_output=True, text=True, timeout=60)
    return r.returncode, pages.read_text(), Path(f"{pages}.argv").read_text()


def healthy(**other: str) -> str:
    return " ".join(f"{s}={other.get(s, 'running/healthy')}" for s in LIVE)


def test_stack_live_pings_each_healthy_service(tmp_path: Path) -> None:
    rc, pings, argv = run_host(tmp_path, ["qd-stack-live"], STUB_STATES=healthy())
    assert rc == 0
    for slug in LIVE.values():
        assert pings.count(f'hc-ping.com/fake-ping-key-for-tests/{slug}"') == 1
    assert "/fail" not in pings
    assert "fake-ping-key" not in argv, "the ping key must never be on a command line"


@pytest.mark.parametrize("service", sorted(LIVE))
@pytest.mark.parametrize("state", ["running/unhealthy", "exited/unhealthy", "restarting/starting", "running/no-check"])
def test_stack_live_fails_the_check_of_a_service_that_is_not_healthy(tmp_path: Path, service: str, state: str) -> None:
    rc, pings, _ = run_host(tmp_path, ["qd-stack-live"], STUB_STATES=healthy(**{service: state}))
    assert rc == 1
    assert pings.count(f'{LIVE[service]}/fail"') == 1
    for other in set(LIVE) - {service}:
        assert pings.count(f'{LIVE[other]}"') == 1, "the healthy services still ping"


def test_stack_live_fails_the_check_of_a_service_with_no_container(tmp_path: Path) -> None:
    rc, pings, _ = run_host(tmp_path, ["qd-stack-live"], STUB_STATES=healthy(), STUB_ABSENT="cloudflared")
    assert rc == 1 and pings.count('qd-tunnel-live/fail"') == 1


def test_stack_live_sends_nothing_for_a_service_that_is_starting(tmp_path: Path) -> None:
    rc, pings, _ = run_host(tmp_path, ["qd-stack-live"], STUB_STATES=healthy(api="running/starting"))
    assert rc == 0
    assert "qd-api-live" not in pings and pings.count("hc-ping.com") == 3


def test_stack_live_has_a_unit_a_timer_and_a_row_per_check() -> None:
    assert "ExecStart=/usr/local/sbin/qd-stack-live" in (ROOT / "systemd" / "qd-stack-live.service").read_text()
    assert "OnFailure=qd-alert@%n.service" in (ROOT / "systemd" / "qd-stack-live.service").read_text()
    assert "OnUnitActiveSec=5min" in (ROOT / "systemd" / "qd-stack-live.timer").read_text()
    doc = (ROOT / "monitoring" / "healthchecks.md").read_text()
    for slug in LIVE.values():
        assert f"| `{slug}` |" in doc


@pytest.mark.parametrize(
    ("args", "result", "want"),
    [
        (["qd-some-job"], "", 'qd-some-job"'),
        (["qd-some-job", "result"], "success", 'qd-some-job"'),
        (["qd-some-job", "result"], "exit-code", 'qd-some-job/fail"'),
        (["qd-some-job", "result"], "timeout", 'qd-some-job/fail"'),
        (["qd-some-job", "result"], "", 'qd-some-job/fail"'),
    ],
)
def test_hc_ping_sends_the_units_result(tmp_path: Path, args: list[str], result: str, want: str) -> None:
    rc, pings, argv = run_host(tmp_path, ["qd-hc-ping", *args], SERVICE_RESULT=result)
    assert rc == 0
    assert pings.count("hc-ping.com") == 1 and want in pings
    assert "fake-ping-key" not in argv


@pytest.mark.parametrize("args", [[], ["not-a-qd-slug"], ["qd-UPPER"], ["qd-x/../y"], ["qd-some-job", "other"]])
def test_hc_ping_never_fails_its_unit_and_pings_nothing_it_does_not_know(tmp_path: Path, args: list[str]) -> None:
    rc, pings, _ = run_host(tmp_path, ["qd-hc-ping", *args])
    assert rc == 0 and pings == ""


TELEGRAM = "QD_TELEGRAM_BOT_TOKEN=4242:fake-token-for-tests-only_x\nQD_TELEGRAM_CHAT_ID=-1007\n"


def alert(tmp_path: Path, *args: str, **env: str) -> str:
    (tmp_path / "paging-tg").write_text(TELEGRAM)
    rc, pages, _ = run_host(tmp_path, ["qd-alert", *args], QD_PAGING=str(tmp_path / "paging-tg"), **env)
    assert rc == 0, "qd-alert never fails its caller"
    return pages


def test_alert_pages_a_failed_run_that_is_started_again(tmp_path: Path) -> None:
    unit = "qd-options-clone-session.service"
    crashed = {"SERVICE_RESULT": "exit-code", "EXIT_CODE": "exited", "EXIT_STATUS": "1"}
    killed = {"SERVICE_RESULT": "signal", "EXIT_CODE": "killed", "EXIT_STATUS": "KILL"}
    assert "qd-options-clone-session stopped early" in alert(tmp_path, "--stopped", unit, "2", "3", **crashed)
    # within the hour: no second "stopped" page, but the page for the final failure still goes out
    assert alert(tmp_path, "--stopped", unit, "2", "3", **killed) == ""
    assert "qd-options-clone-session failed" in alert(tmp_path, unit)


@pytest.mark.parametrize(
    "env",
    [
        {"SERVICE_RESULT": "success", "EXIT_CODE": "exited", "EXIT_STATUS": "0"},
        {"SERVICE_RESULT": "exit-code", "EXIT_CODE": "exited", "EXIT_STATUS": "2"},
        {"SERVICE_RESULT": "exit-code", "EXIT_CODE": "exited", "EXIT_STATUS": "3"},
        {},
    ],
)
def test_alert_stopped_is_silent_for_a_clean_stop_and_for_the_codes_never_restarted(
    tmp_path: Path, env: dict[str, str]
) -> None:
    assert alert(tmp_path, "--stopped", "qd-options-clone-session.service", "2", "3", **env) == ""


def test_docker_starts_after_the_secrets_render_without_requiring_it() -> None:
    conf = (ROOT / "systemd" / "docker.service.d" / "qd-secrets.conf").read_text()
    lines = [ln for ln in conf.splitlines() if ln and not ln.startswith("#")]
    assert lines == ["[Unit]", "Wants=qd-secrets.service", "After=qd-secrets.service"]
    secrets = (ROOT / "systemd" / "qd-secrets.service").read_text()
    order = [ln for ln in secrets.splitlines() if ln.startswith(("After=", "Requires=", "Wants=", "BindsTo="))]
    assert not [ln for ln in order if "docker" in ln], "qd-secrets must not wait for Docker: that would be a cycle"
    render = (ROOT / "secrets" / "qd-render-secrets").read_text()
    assert render.index("systemctl is-active --quiet docker.service") < render.index("docker login ghcr.io")


def test_install_units_enables_every_static_timer() -> None:
    text = (ROOT / "bin" / "qd-install-units").read_text()
    assert "static_timers=(systemd/*.timer)" in text and 'systemctl enable --now "${static_timers[@]##*/}"' in text
    assert "install -m 0644 systemd/docker.service.d/*.conf" in text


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
