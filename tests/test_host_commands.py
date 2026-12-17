"""The host commands are run by path (`sudo /srv/quantdesk/infra/bin/qd-install-units`, the units' ExecStart lines),
so each must carry its executable bit in git. qd-lib.sh is sourced, never run. qd-install-units enables every timer
file of systemd/ by name, so each timer must be installable and start a service that exists."""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SOURCED = {"bin/qd-lib.sh", "secrets/manifest"}


STUBS = ROOT / "tests" / "stubs"
DOCKER_DOUBLE = """#!/usr/bin/env bash
# Records every call to $STUB_DOCKER_LOG. `compose ... ps -q <service>` prints cid-<service> unless the service is in
# STUB_ABSENT; `inspect ... cid-<service>` prints the state STUB_STATES names for it ("api=running/healthy
# console=running/unhealthy"); `compose ... up ... <service>` fails for a service in STUB_UP_FAIL.
echo "docker $*" >> "${STUB_DOCKER_LOG:-/dev/null}"
svc="${@: -1}"
case " $* " in
  *" ps -q "*) [[ " ${STUB_ABSENT:-} " == *" $svc "* ]] || echo "cid-$svc" ;;
  *" inspect "*) for kv in ${STUB_STATES:-}; do [[ "cid-${kv%%=*}" == "$svc" ]] && echo "${kv#*=}"; done ;;
  *" up "*) [[ " ${STUB_UP_FAIL:-} " == *" $svc "* ]] && exit 1 ;;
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
        "QD_TEST_PATHS": "1",  # the library takes its paths from the environment for the tests only
        "QD_ROOT": str(tmp_path / "srv"),
        "QD_RUN": str(tmp_path / "run"),
        "QD_PAGING": str(paging),
        "STUB_PAGES": str(pages),
        "STUB_DOCKER_LOG": str(tmp_path / "docker.log"),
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


BAD_STATES = ["running/unhealthy", "exited/unhealthy", "restarting/starting", "running/no-check"]


@pytest.mark.parametrize("service", sorted(LIVE))
@pytest.mark.parametrize("state", BAD_STATES)
def test_stack_live_reports_a_service_on_its_second_bad_read(tmp_path: Path, service: str, state: str) -> None:
    states = healthy(**{service: state})
    rc, pings, _ = run_host(tmp_path, ["qd-stack-live"], STUB_STATES=states)
    assert rc == 0, "one bad read never fails the unit"
    assert LIVE[service] not in pings, "one bad read sends neither a success nor a /fail"
    assert pings.count("hc-ping.com") == 3, "the healthy services still ping"
    rc, pings, _ = run_host(tmp_path, ["qd-stack-live"], STUB_STATES=states)
    assert rc == 1
    assert pings.count(f'{LIVE[service]}/fail"') == 1
    for other in set(LIVE) - {service}:
        assert pings.count(f'{LIVE[other]}"') == 1


def test_stack_live_forgets_a_bad_read_once_the_service_is_healthy(tmp_path: Path) -> None:
    bad = healthy(postgres="running/unhealthy")
    assert run_host(tmp_path, ["qd-stack-live"], STUB_STATES=bad)[0] == 0
    rc, pings, _ = run_host(tmp_path, ["qd-stack-live"], STUB_STATES=healthy())
    assert rc == 0 and pings.count('qd-postgres-live"') == 1
    rc, pings, _ = run_host(tmp_path, ["qd-stack-live"], STUB_STATES=bad)
    assert rc == 0 and "qd-postgres-live" not in pings, "bad, healthy, bad is not two in a row"


def test_stack_live_reports_a_service_with_no_container_on_the_second_read(tmp_path: Path) -> None:
    for want_rc, want_fail in ((0, 0), (1, 1)):
        rc, pings, _ = run_host(tmp_path, ["qd-stack-live"], STUB_STATES=healthy(), STUB_ABSENT="cloudflared")
        assert rc == want_rc and pings.count('qd-tunnel-live/fail"') == want_fail


def test_stack_live_sends_nothing_for_a_service_that_is_starting(tmp_path: Path) -> None:
    rc, pings, _ = run_host(tmp_path, ["qd-stack-live"], STUB_STATES=healthy(api="running/starting"))
    assert rc == 0
    assert "qd-api-live" not in pings and pings.count("hc-ping.com") == 3


def test_stack_live_reads_nothing_while_a_deploy_holds_the_lock(tmp_path: Path) -> None:
    """Everything is down mid-deploy: no read, no ping, no remembered bad read, exit 0."""
    down = " ".join(f"{s}=exited/unhealthy" for s in LIVE)
    for _ in range(2):
        rc, pings, _ = run_host(tmp_path, ["qd-stack-live"], STUB_STATES=down, STUB_LOCKED="1")
        assert rc == 0 and pings == ""
    assert not (tmp_path / "docker.log").exists(), "Docker is not asked while a deploy runs"
    assert not list((tmp_path / "run").glob("stack-live/*.bad"))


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


def test_alert_a_page_telegram_did_not_take_is_tried_again_and_not_counted_as_sent(tmp_path: Path) -> None:
    """A lost page must not hold back the next one for an hour: a once-a-day unit fails once."""
    unit = "qd-execution-expiry-sweep.service"
    refused = alert(tmp_path, unit, STUB_TG_ANSWER='{"ok":false}')
    assert refused.count("qd-execution-expiry-sweep failed") == 3, "three tries"
    assert not (tmp_path / "run" / "alert" / unit).exists(), "no stamp for a page that was not sent"
    # Telegram is back: the next failure pages at once, then the hour's hold applies.
    assert "qd-execution-expiry-sweep failed" in alert(tmp_path, unit)
    assert alert(tmp_path, unit) == ""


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


def test_alert_stopped_does_not_promise_a_restart(tmp_path: Path) -> None:
    """A `systemctl stop` can end the run with a failure and is never started again: the page says both cases."""
    crashed = {"SERVICE_RESULT": "exit-code", "EXIT_CODE": "exited", "EXIT_STATUS": "143"}
    page = alert(tmp_path, "--stopped", "qd-options-clone-session.service", "2", "3", **crashed)
    assert "If the owner stopped it (systemctl stop), nothing more happens" in page
    assert "at most 3 starts a session" in page and "10 minutes" not in page


def secrets_after(tmp_path: Path, result: str) -> str:
    (tmp_path / "paging-tg").write_text(TELEGRAM)
    rc, pages, _ = run_host(
        tmp_path, ["qd-secrets-after"], QD_PAGING=str(tmp_path / "paging-tg"), SERVICE_RESULT=result
    )
    assert rc == 0, "qd-secrets-after never fails its unit"
    return pages


def test_secrets_after_pages_once_when_a_render_succeeds_after_a_failed_one(tmp_path: Path) -> None:
    assert secrets_after(tmp_path, "success") == "", "a normal run is silent"
    assert secrets_after(tmp_path, "exit-code") == "" and secrets_after(tmp_path, "timeout") == ""
    assert (tmp_path / "run" / "secrets-render-failed").exists()
    page = secrets_after(tmp_path, "success")
    assert "secrets rendered after a failed try" in page and "sudo qd-up" in page
    assert not (tmp_path / "run" / "secrets-render-failed").exists()
    assert secrets_after(tmp_path, "success") == "", "paged once"
    unit = (ROOT / "systemd" / "qd-secrets.service").read_text()
    assert "ExecStopPost=-/usr/local/sbin/qd-secrets-after" in unit


def up(tmp_path: Path, **env: str) -> tuple[int, list[str]]:
    releases = tmp_path / "srv" / "releases"
    releases.mkdir(parents=True, exist_ok=True)
    for app in ("api", "console", "market-data"):  # execution has no release here
        (releases / f"{app}.env").write_text(
            f"QD_IMAGE_{app.upper().replace('-', '_')}=ghcr.io/x/{app}@sha256:{'a' * 64}\n"
        )
    (tmp_path / "srv" / "execution").mkdir(parents=True, exist_ok=True)
    rc, _, _ = run_host(tmp_path, ["qd-up"], **env)
    log = tmp_path / "docker.log"
    return rc, [ln for ln in (log.read_text().splitlines() if log.exists() else []) if " up " in ln]


def test_up_starts_only_what_is_not_running(tmp_path: Path) -> None:
    rc, ups = up(tmp_path, STUB_ABSENT="postgres api market-data")
    assert rc == 0
    assert [ln.split()[-1] for ln in ups] == ["postgres", "api", "market-data"], "base first, then the apps"
    assert all(" --no-deps " in ln and " --wait " in ln for ln in ups)
    assert all(" pull" not in ln for ln in (tmp_path / "docker.log").read_text().splitlines())
    record = (tmp_path / "srv" / "deploy" / "deploys.jsonl").read_text()
    assert record.count('"action":"start"') == 3 and '"app":"base"' in record


def test_up_leaves_everything_alone_when_all_of_it_runs(tmp_path: Path) -> None:
    rc, ups = up(tmp_path)
    assert rc == 0 and ups == []
    assert not (tmp_path / "srv" / "deploy").exists()


def test_up_skips_an_app_without_a_release_and_reports_one_that_stays_down(tmp_path: Path) -> None:
    rc, ups = up(tmp_path, STUB_ABSENT="execution console", STUB_UP_FAIL="console")
    assert rc == 1
    assert [ln.split()[-1] for ln in ups] == ["console"], "execution has no release: nothing to start"
    assert '"result":"failed"' in (tmp_path / "srv" / "deploy" / "deploys.jsonl").read_text()


def test_up_refuses_while_armed_and_while_a_deploy_runs(tmp_path: Path) -> None:
    rc, ups = up(tmp_path, STUB_ABSENT="api", STUB_LOCKED="1")
    assert rc == 2 and ups == []
    (tmp_path / "srv" / "execution" / "armed").write_text("")
    rc, ups = up(tmp_path, STUB_ABSENT="api")
    assert rc == 2 and ups == []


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


# bin/qd-session-today: the ExecCondition of qd-execution-arm-window-check. systemd skips the job (not a failure, so
# OnFailure does not page) on exit 1 to 254, and runs it on 0. Only a positive "no session today" may skip it; any
# other answer runs the check as before, so a broken calendar never silences it.
TODAY = "2026-12-25"
COVERS = {"start": "2026-12-01", "end": "2027-02-26"}


def calendar_answer(sessions: list[dict[str, object]], code: int = 200, covers: object = None) -> str:
    """market-data's /calendar body (calendar_source.py view(), service.py calendar_view()) plus curl's -w code."""
    body = {
        "covers": COVERS if covers is None else covers,
        "fetched_at": "2026-12-25T09:00:00+00:00",
        "sessions": sessions,
        "days": [{"date": s.get("date"), "open": "09:30", "close": "16:00"} for s in sessions],
        "start": TODAY,
        "end": TODAY,
        "as_of": "2026-12-25T14:20:00+00:00",
    }
    return f"{json.dumps(body)}\n{code}"


def session_row(day: str, half_day: bool = False) -> dict[str, object]:
    close = "13:00" if half_day else "16:00"
    return {"date": day, "open": f"{day}T09:30:00-05:00", "close": f"{day}T{close}:00-05:00", "half_day": half_day}


def session_today(tmp_path: Path, **env: str) -> tuple[int, str]:
    rc, _, argv = run_host(tmp_path, ["qd-session-today"], **{"STUB_TODAY": TODAY, **env})
    return rc, argv


def test_session_today_skips_the_check_on_a_full_holiday(tmp_path: Path) -> None:
    rc, argv = session_today(tmp_path, STUB_CURL_ANSWER=calendar_answer([]))
    assert rc == 1, "200, covered, no session row for today: skip"
    assert f"http://172.30.0.21:8081/calendar?start={TODAY}&end={TODAY}" in argv, "today in New York, both ends"
    assert "--max-time 5" in argv


@pytest.mark.parametrize("half_day", [False, True], ids=["normal-day", "half-day"])
def test_session_today_runs_the_check_on_a_day_with_a_session(tmp_path: Path, half_day: bool) -> None:
    rc, _ = session_today(tmp_path, STUB_CURL_ANSWER=calendar_answer([session_row(TODAY, half_day)]))
    assert rc == 0


@pytest.mark.parametrize("curl_exit", ["28", "7", "6"], ids=["timed-out", "refused", "no-host"])
def test_session_today_runs_the_check_when_the_calendar_cannot_be_reached(tmp_path: Path, curl_exit: str) -> None:
    rc, _ = session_today(tmp_path, STUB_CURL_ANSWER="\n000", STUB_CURL_EXIT=curl_exit)
    assert rc == 0


@pytest.mark.parametrize("code", [503, 400, 404, 500, 204])
def test_session_today_runs_the_check_on_any_answer_but_200(tmp_path: Path, code: int) -> None:
    rc, _ = session_today(tmp_path, STUB_CURL_ANSWER=calendar_answer([], code=code))
    assert rc == 0


MALFORMED = {
    "empty": "\n200",
    "not-json": "<html>closed</html>\n200",
    "truncated": calendar_answer([])[:40] + "\n200",
    "a-list": "[]\n200",
    "no-sessions": json.dumps({"covers": COVERS}) + "\n200",
    "sessions-not-a-list": json.dumps({"covers": COVERS, "sessions": {}}) + "\n200",
    "a-session-row-without-a-date": calendar_answer([{"open": "x"}]),
    "no-covers": json.dumps({"sessions": []}) + "\n200",
    "covers-without-end": calendar_answer([], covers={"start": "2026-12-01"}),
    "covers-not-dates": calendar_answer([], covers={"start": 1, "end": 2}),
    "covers-ends-before-today": calendar_answer([], covers={"start": "2026-12-01", "end": "2026-12-24"}),
    "covers-starts-after-today": calendar_answer([], covers={"start": "2026-12-26", "end": "2027-02-26"}),
}


@pytest.mark.parametrize("answer", list(MALFORMED.values()), ids=list(MALFORMED))
def test_session_today_runs_the_check_on_a_body_it_cannot_read(tmp_path: Path, answer: str) -> None:
    rc, _ = session_today(tmp_path, STUB_CURL_ANSWER=answer)
    assert rc == 0


def test_session_today_runs_the_check_when_the_date_or_jq_fails(tmp_path: Path) -> None:
    assert session_today(tmp_path, STUB_CURL_ANSWER=calendar_answer([]), STUB_DATE_FAIL="1")[0] == 0
    bindir = tmp_path / "bin"
    bindir.mkdir(exist_ok=True)
    (bindir / "jq").write_text("#!/usr/bin/env bash\nexit 5\n")
    (bindir / "jq").chmod(0o755)
    assert session_today(tmp_path, STUB_CURL_ANSWER=calendar_answer([]))[0] == 0


def test_session_today_is_installed_with_the_other_helpers() -> None:
    assert os.access(ROOT / "bin" / "qd-session-today", os.X_OK)
    assert "install -m 0755 bin/qd-* " in (ROOT / "bin" / "qd-install-units").read_text()
