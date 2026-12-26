"""The host commands are run by path (`sudo /srv/quantdesk/infra/bin/qd-install-units`, the units' ExecStart lines),
so each must carry its executable bit in git. qd-lib.sh is sourced, never run. qd-install-units enables every timer
file of systemd/ by name, so each timer must be installable and start a service that exists."""

from __future__ import annotations

import importlib.machinery
import importlib.util
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
SOURCED = {"bin/qd-lib.sh", "secrets/manifest"}


STUBS = ROOT / "tests" / "stubs"
DOCKER_DOUBLE = """#!/usr/bin/env bash
# Records every call to $STUB_DOCKER_LOG. `compose ... ps -q <service>` prints cid-<service> unless the service is in
# STUB_ABSENT; `compose ... up ... <service>` fails for one in STUB_UP_HELD with STUB_CONFIG_FAIL's text (it is held
# back by the file); `inspect ... cid-<service>` prints the state STUB_STATES names for it ("api=running/healthy
# console=running/unhealthy"); `compose ... up ... <service>` fails for a service in STUB_UP_FAIL; `exec ... pg_restore`
# reads the head of the dump on stdin only (as pg_restore --list does: it stops once it has the table of contents) and
# prints STUB_PG_LIST ("\\n" separated), or fails with STUB_PG_FAIL=1. `network inspect` prints STUB_NET_IPS
# ("a.b.c.d/24 ..."); STUB_CONFIG_FAIL="<project> <text>": compose cannot read that project, and says the text; `run`
# prints STUB_RUN_OUT; `restart` fails with STUB_RESTART_FAIL=1.
echo "docker $*" >> "${STUB_DOCKER_LOG:-/dev/null}"
svc="${@: -1}"
case " $* " in
  *" config -q "*)
    bad="${STUB_CONFIG_FAIL:-}"
    if [[ -n "$bad" && " $* " == *" -p ${bad%% *} "* ]]; then echo "${bad#* }" >&2; exit 1; fi ;;
  *" pg_restore "*) head -c 100 >/dev/null; [[ "${STUB_PG_FAIL:-}" == 1 ]] && exit 1; printf '%b' "${STUB_PG_LIST:-}" ;;
  *" network inspect "*) printf '%s' "${STUB_NET_IPS:-}" ;;
  *" run "*) printf '%s' "${STUB_RUN_OUT:-}" ;;
  *" restart "*) [[ "${STUB_RESTART_FAIL:-}" == 1 ]] && exit 1 ;;
  *" ps -q "*) [[ " ${STUB_ABSENT:-} " == *" $svc "* ]] || echo "cid-$svc" ;;
  *" inspect "*) for kv in ${STUB_STATES:-}; do [[ "cid-${kv%%=*}" == "$svc" ]] && echo "${kv#*=}"; done ;;
  *" up "*)
    if [[ " ${STUB_UP_HELD:-} " == *" $svc "* ]]; then echo "${STUB_CONFIG_FAIL#* }" >&2; exit 1; fi
    if [[ " ${STUB_UP_FAIL:-} " == *" $svc "* ]]; then echo "container $svc is unhealthy" >&2; exit 1; fi ;;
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
    """Run a host helper against the curl double (tests/stubs) and a docker double; return (exit, pings, argv).
    Other doubles a test put in tmp_path/bin come first on PATH too. The helper's output is kept in tmp_path/out."""
    bindir = tmp_path / "bin"
    bindir.mkdir(exist_ok=True)
    (bindir / "docker").write_text(DOCKER_DOUBLE)
    (bindir / "docker").chmod(0o755)
    paging = tmp_path / "paging"
    paging.write_text("QD_HC_PING_KEY=fake-ping-key-for-tests\n")
    pages = tmp_path / "pages"
    for f in (pages, Path(f"{pages}.argv"), Path(f"{pages}.pushover"), Path(f"{pages}.hosts")):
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
    (tmp_path / "stdout").write_text(r.stdout)
    (tmp_path / "out").write_text(r.stdout + r.stderr)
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


@pytest.mark.parametrize(
    ("env", "want"),
    [
        ({"SERVICE_RESULT": "success", "EXIT_CODE": "exited", "EXIT_STATUS": "0"}, 'qd-some-job"'),
        # exit 3 is the unit's SuccessExitStatus: systemd says "success", the ping still says /fail
        ({"SERVICE_RESULT": "success", "EXIT_CODE": "exited", "EXIT_STATUS": "3"}, 'qd-some-job/fail"'),
        ({"SERVICE_RESULT": "exit-code", "EXIT_CODE": "exited", "EXIT_STATUS": "1"}, 'qd-some-job/fail"'),
        ({"SERVICE_RESULT": "signal", "EXIT_CODE": "killed", "EXIT_STATUS": "KILL"}, 'qd-some-job/fail"'),
        ({"SERVICE_RESULT": "success"}, 'qd-some-job/fail"'),  # no exit status: never a success
        ({}, 'qd-some-job/fail"'),
    ],
)
def test_hc_ping_exit_mode_is_a_success_only_for_exit_0(tmp_path: Path, env: dict[str, str], want: str) -> None:
    rc, pings, argv = run_host(tmp_path, ["qd-hc-ping", "qd-some-job", "exit"], **env)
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


@pytest.mark.parametrize("unit", ["qd-options-clone-session.service", "qd-options-clone-exits.service"])
def test_a_bot_session_that_failed_for_good_is_urgent_and_one_that_restarts_is_not(tmp_path: Path, unit: str) -> None:
    """21 and 22 Dec 2026: the session failed before the open and its page was an ALERT, which does not ring through."""
    crashed = {"SERVICE_RESULT": "exit-code", "EXIT_CODE": "exited", "EXIT_STATUS": "1"}
    tg, po = alert2(tmp_path, "--stopped", unit, "2", "3", "124", **crashed)
    assert len(tg) == len(po) == 1 and "ALERT" in tg[0] and po[0].endswith("priority=1 retry= expire=")
    tg, po = alert2(tmp_path, unit)
    assert "QuantDesk URGENT: " in tg[-1] and po[-1].endswith("priority=2 retry=60 expire=3000")


@pytest.mark.parametrize("unit", ["qd-options-clone-forward-score.service", "qd-backup.service"])
def test_a_job_that_does_not_trade_stays_an_alert(tmp_path: Path, unit: str) -> None:
    _, po = alert2(tmp_path, unit)
    assert po[0].endswith("priority=1 retry= expire=")


def test_alert_a_page_telegram_did_not_take_is_tried_again_and_not_counted_as_sent(tmp_path: Path) -> None:
    """A lost page must not hold back the next one for an hour: a once-a-day unit fails once."""
    unit = "qd-execution-expiry-sweep.service"
    refused = alert(tmp_path, unit, STUB_TG_ANSWER='{"ok":false}')
    assert refused.count("qd-execution-expiry-sweep failed") == 3, "three tries"
    # The hourly stamp is per channel now (<unit>.telegram, <unit>.pushover): a channel that failed keeps its retries.
    assert not (tmp_path / "run" / "alert" / f"{unit}.telegram").exists(), "no stamp for a page that was not sent"
    # Telegram is back: the next failure pages at once, then the hour's hold applies.
    assert "qd-execution-expiry-sweep failed" in alert(tmp_path, unit)
    assert alert(tmp_path, unit) == ""


# ---- Pushover beside Telegram (priority 5 and 4) ---------------------------------------------------------------------
# Test values only, built at run time: 30 letters each, the shape qd_page accepts.
PO_APP = "a" * 30
PO_USER = "u" * 30
PUSHOVER = f"QD_PUSHOVER_APP_TOKEN={PO_APP}\nQD_PUSHOVER_USER_KEY={PO_USER}\n"
ABSENT = "__qd_absent__"
NO_SLEEP = '#!/usr/bin/env bash\necho "sleep $*" >> "$STUB_PAGES.sleeps"\n'
PO_DOWN = '{"status":0,"errors":["application token is invalid"]}'


def records(tmp_path: Path, kind: str) -> list[str]:
    f = tmp_path / f"pages.{kind}"
    return f.read_text().splitlines() if f.exists() else []


def alert2(tmp_path: Path, *args: str, paging: str = TELEGRAM + PUSHOVER, **env: str) -> tuple[list[str], list[str]]:
    """qd-alert with both channels in the paging file; sleep is a double. Returns (Telegram pages, Pushover pages)."""
    (tmp_path / "bin").mkdir(exist_ok=True)
    (tmp_path / "bin" / "sleep").write_text(NO_SLEEP)
    (tmp_path / "bin" / "sleep").chmod(0o755)
    (tmp_path / "paging-2").write_text(paging)
    rc, pages, _ = run_host(tmp_path, ["qd-alert", *args], QD_PAGING=str(tmp_path / "paging-2"), **env)
    assert rc == 0, "qd-alert never fails its caller"
    return pages.splitlines(), records(tmp_path, "pushover")


def no_credential_anywhere(tmp_path: Path) -> None:
    for name in ("pages.argv", "pages.pushover", "pages.hosts", "out"):
        text = (tmp_path / name).read_text() if (tmp_path / name).exists() else ""
        assert PO_APP not in text and PO_USER not in text, f"a Pushover credential in {name}"


def test_alert_telegram_down_pushover_up_is_sent_and_telegram_keeps_its_retries(tmp_path: Path) -> None:
    unit = "qd-execution-gateway.service"
    stamps = tmp_path / "run" / "alert"
    tg, po = alert2(tmp_path, unit, STUB_TG_ANSWER='{"ok":false}')
    assert len(tg) == 3, "Telegram tried three times"
    assert len(po) == 2, "Pushover took the page at once, then the notice that names Telegram (D-031 rule 4)"
    assert po[0].startswith("QuantDesk URGENT: qd-execution-gateway failed | systemd reports")
    assert po[0].endswith("priority=2 retry=60 expire=3000")
    assert po[1].startswith("QuantDesk ALERT: Telegram did not accept a page | ")
    assert po[1].endswith("priority=1 retry= expire=")
    assert (stamps / f"{unit}.pushover").exists() and not (stamps / f"{unit}.telegram").exists()
    no_credential_anywhere(tmp_path)
    # The unit fails again within the hour and Telegram is back: Telegram is paged, Pushover is held for the hour.
    tg, po = alert2(tmp_path, unit)
    assert len(tg) == 1 and po == []
    assert (stamps / f"{unit}.telegram").exists()
    tg, po = alert2(tmp_path, unit)
    assert tg == [] and po == [], "both channels paged within the hour"


def test_alert_pushover_down_telegram_up_keeps_retrying_pushover(tmp_path: Path) -> None:
    unit = "qd-execution-gateway.service"
    tg, po = alert2(tmp_path, unit, STUB_PO_ANSWER=PO_DOWN)
    assert len(tg) == 2 and len(po) == 3, "the page and the notice on Telegram; Pushover tried three times"
    assert tg[1].startswith("QuantDesk ALERT: Pushover did not accept a page | ")
    assert "not sent on pushover after 3 tries" in (tmp_path / "out").read_text()
    tg, po = alert2(tmp_path, unit)
    assert tg == [] and len(po) == 1, "the failed channel is paged on the next failure, the other one is held"


def test_alert_both_channels_down_are_each_retried_and_neither_stamped(tmp_path: Path) -> None:
    unit = "qd-anchor.service"
    tg, po = alert2(tmp_path, unit, STUB_TG_ANSWER='{"ok":false}', STUB_PO_ANSWER=PO_DOWN)
    assert len(tg) == 3 and len(po) == 3
    assert records(tmp_path, "sleeps") == ["sleep 3", "sleep 10"]
    assert not list((tmp_path / "run" / "alert").iterdir()), "nothing counted as sent"
    assert "not sent on telegram pushover after 3 tries" in (tmp_path / "out").read_text()
    no_credential_anywhere(tmp_path)


@pytest.mark.parametrize(
    "pushover",
    [
        f"QD_PUSHOVER_APP_TOKEN={ABSENT}\nQD_PUSHOVER_USER_KEY={ABSENT}\n",
        f"QD_PUSHOVER_APP_TOKEN={PO_APP}\nQD_PUSHOVER_USER_KEY={ABSENT}\n",
        f"QD_PUSHOVER_APP_TOKEN={PO_APP}\nQD_PUSHOVER_USER_KEY=\n",
        f"QD_PUSHOVER_APP_TOKEN={PO_APP[:29]}\nQD_PUSHOVER_USER_KEY={PO_USER}\n",
        "",
    ],
    ids=["both-absent", "one-absent", "one-empty", "malformed", "no-lines"],
)
def test_alert_pushover_not_configured_pages_telegram_alone_as_before(tmp_path: Path, pushover: str) -> None:
    unit = "qd-execution-gateway.service"
    tg, po = alert2(tmp_path, unit, paging=TELEGRAM + pushover)
    assert len(tg) == 1 and po == []
    assert records(tmp_path, "hosts") == ["api.telegram.org"], "no call to Pushover at all"
    assert records(tmp_path, "sleeps") == [], "an unconfigured channel is not tried again"
    assert (tmp_path / "run" / "alert" / f"{unit}.telegram").exists()
    assert "Pushover not configured" in (tmp_path / "out").read_text()


def page_lib(tmp_path: Path, paging: str | None, *args: str, **env: str) -> tuple[int, str]:
    """qd_page from qd-lib.sh in a `set -euo pipefail` caller; prints the three result variables after it."""
    p = tmp_path / "paging-lib"
    if paging is None:
        p.unlink(missing_ok=True)
    else:
        p.write_text(paging)
    pages = tmp_path / "pages"
    for f in (pages, Path(f"{pages}.argv"), Path(f"{pages}.pushover"), Path(f"{pages}.hosts")):
        f.write_text("")
    r = subprocess.run(
        [
            "bash",
            "-c",
            'set -euo pipefail; PATH="$1:$PATH"; . "$2"; shift 2; qd_page "$@"; '
            'echo "sent=$QD_PAGE_SENT telegram=$QD_PAGE_SENT_TELEGRAM pushover=$QD_PAGE_SENT_PUSHOVER"',
            "_",
            str(STUBS),
            str(ROOT / "bin" / "qd-lib.sh"),
            *args,
        ],
        capture_output=True,
        text=True,
        timeout=30,
        env={
            "PATH": "/usr/bin:/bin",
            "QD_TEST_PATHS": "1",
            "QD_RUN": str(tmp_path / "run"),
            "QD_PAGING": str(p),
            "STUB_PAGES": str(pages),
            **env,
        },
    )
    (tmp_path / "out").write_text(r.stdout + r.stderr)
    return r.returncode, r.stdout


@pytest.mark.parametrize(
    ("prio", "want"),
    [("5", "priority=2 retry=60 expire=3000"), ("4", "priority=1 retry= expire="), ("3", None), ("2", None)],
)
def test_page_goes_to_pushover_for_5_and_4_only(tmp_path: Path, prio: str, want: str | None) -> None:
    rc, out = page_lib(tmp_path, TELEGRAM + PUSHOVER, "t", "b", prio)
    po = records(tmp_path, "pushover")
    assert rc == 0 and len((tmp_path / "pages").read_text().splitlines()) == 1, "Telegram at every priority"
    if want is None:
        assert po == [] and "api.pushover.net" not in records(tmp_path, "hosts")
        assert out.strip() == "sent=yes telegram=yes pushover=off"
    else:
        assert po == [f"QuantDesk {'URGENT' if prio == '5' else 'ALERT'}: t | b | {want}"]
        assert out.strip() == "sent=yes telegram=yes pushover=yes"
    no_credential_anywhere(tmp_path)


def test_page_sent_means_at_least_one_channel(tmp_path: Path) -> None:
    rc, out = page_lib(tmp_path, TELEGRAM + PUSHOVER, "t", "b", "5", STUB_TG_ANSWER='{"ok":false}')
    assert rc == 0 and out.strip() == "sent=yes telegram=no pushover=yes"
    rc, out = page_lib(
        tmp_path, TELEGRAM + PUSHOVER, "t", "b", "5", STUB_TG_ANSWER='{"ok":false}', STUB_PO_ANSWER=PO_DOWN
    )
    assert rc == 0 and out.strip() == "sent=no telegram=no pushover=no"
    # Pushover alone (no usable Telegram pair): the page still leaves.
    rc, out = page_lib(tmp_path, PUSHOVER, "t", "b", "4")
    assert rc == 0 and out.strip() == "sent=yes telegram=off pushover=yes"


@pytest.mark.parametrize(
    "answer",
    ['{"status":0}', '{"status":10,"request":"x"}', '{"errors":["status":1]}', '<html>"status":1</html>'],
)
def test_page_pushover_is_accepted_only_on_status_1(tmp_path: Path, answer: str) -> None:
    rc, out = page_lib(tmp_path, TELEGRAM + PUSHOVER, "t", "b", "5", STUB_PO_ANSWER=answer)
    assert rc == 0 and out.strip() == "sent=yes telegram=yes pushover=no"


@pytest.mark.parametrize(
    ("paging", "env"),
    [
        (TELEGRAM + PUSHOVER, {"STUB_PO_EXIT": "28"}),
        (TELEGRAM + PUSHOVER, {"STUB_CURL_EXIT": "7", "STUB_PO_EXIT": "7"}),
        (TELEGRAM + f"QD_PUSHOVER_APP_TOKEN={ABSENT}\nQD_PUSHOVER_USER_KEY={ABSENT}\n", {}),
        (TELEGRAM + f"QD_PUSHOVER_APP_TOKEN={PO_APP}\n", {}),
        (None, {}),
    ],
    ids=["pushover-timeout", "both-unreachable", "absent", "half-present", "no-paging-file"],
)
def test_page_never_fails_a_strict_caller(tmp_path: Path, paging: str | None, env: dict[str, str]) -> None:
    for prio in ("5", "4", "3"):
        rc, out = page_lib(tmp_path, paging, "t", "b", prio, **env)
        assert rc == 0 and out.startswith("sent="), f"priority {prio}: {out}"
        no_credential_anywhere(tmp_path)


def test_page_keeps_to_pushovers_limits_and_never_sends_an_empty_message(tmp_path: Path) -> None:
    rc, _ = page_lib(tmp_path, TELEGRAM + PUSHOVER, "T" * 400, "B" * 2000, "4")
    title, message, _ = records(tmp_path, "pushover")[0].split(" | ")
    assert rc == 0 and len(title) == 250 and len(message) == 1024
    rc, _ = page_lib(tmp_path, TELEGRAM + PUSHOVER, "only a title", "", "4")
    assert records(tmp_path, "pushover")[0].startswith("QuantDesk ALERT: only a title | only a title | ")


def test_page_credentials_reach_curl_only_on_stdin(tmp_path: Path) -> None:
    """The stub keeps every command line whole: neither Pushover value is on one, nor in the helper's output."""
    rc, _ = page_lib(
        tmp_path, TELEGRAM + PUSHOVER, "t", "b", "5", STUB_TG_ANSWER='{"ok":false}', STUB_PO_ANSWER=PO_DOWN
    )
    assert rc == 0 and records(tmp_path, "hosts") == ["api.pushover.net", "api.telegram.org"], (
        "Pushover first, then Telegram"
    )
    no_credential_anywhere(tmp_path)
    lib = (ROOT / "bin" / "qd-lib.sh").read_text()
    assert 'data-urlencode = "token=%s"' in lib and 'data-urlencode = "user=%s"' in lib


def page_sure(tmp_path: Path, paging: str, *args: str, **env: str) -> tuple[int, str]:
    """qd_page_sure from qd-lib.sh in a `set -euo pipefail` caller, with sleep as a double (see page_lib)."""
    bindir = tmp_path / "bin"
    bindir.mkdir(exist_ok=True)
    (bindir / "sleep").write_text(NO_SLEEP)
    (bindir / "sleep").chmod(0o755)
    p = tmp_path / "paging-lib"
    p.write_text(paging)
    pages = tmp_path / "pages"
    for f in (pages, Path(f"{pages}.argv"), Path(f"{pages}.pushover"), Path(f"{pages}.hosts")):
        f.write_text("")
    r = subprocess.run(
        [
            "bash",
            "-c",
            'set -euo pipefail; PATH="$1:$PATH"; . "$2"; shift 2; qd_page_sure "$@"; '
            'echo "sent=$QD_PAGE_SENT telegram=$QD_PAGE_SENT_TELEGRAM pushover=$QD_PAGE_SENT_PUSHOVER"',
            "_",
            f"{bindir}:{STUBS}",
            str(ROOT / "bin" / "qd-lib.sh"),
            *args,
        ],
        capture_output=True,
        text=True,
        timeout=60,
        env={
            "PATH": "/usr/bin:/bin",
            "QD_TEST_PATHS": "1",
            "QD_RUN": str(tmp_path / "run"),
            "QD_PAGING": str(p),
            "STUB_PAGES": str(pages),
            **env,
        },
    )
    (tmp_path / "out").write_text(r.stdout + r.stderr)
    return r.returncode, r.stdout


def test_page_sure_retries_pushover_alone_and_names_it_once_a_day(tmp_path: Path) -> None:
    """D-031 rules 3 and 4 for a one-shot page (qd-deploy, qd-rollback): Pushover did not take an URGENT page that
    Telegram took. Pushover is tried twice more on its own, the result is the whole, and Telegram carries one notice."""
    rc, out = page_sure(tmp_path, TELEGRAM + PUSHOVER, "api is down", "b", "5", STUB_PO_ANSWER=PO_DOWN)
    assert rc == 0 and out.strip() == "sent=yes telegram=yes pushover=no"
    tg = (tmp_path / "pages").read_text().splitlines()
    assert len(records(tmp_path, "pushover")) == 3 and records(tmp_path, "sleeps") == ["sleep 3", "sleep 10"]
    assert [t.split(" | ")[0] for t in tg] == [
        "QuantDesk URGENT: api is down",
        "QuantDesk ALERT: Pushover did not accept a page",
    ]
    assert '"api is down"' in tg[1]
    assert len(list((tmp_path / "run" / "alert").glob("channel-failed.pushover.*"))) == 1
    no_credential_anywhere(tmp_path)
    # The same New York day: the page is retried again, but the failed channel is not named twice.
    rc, out = page_sure(tmp_path, TELEGRAM + PUSHOVER, "api is down", "b", "5", STUB_PO_ANSWER=PO_DOWN)
    assert rc == 0 and out.strip() == "sent=yes telegram=yes pushover=no"
    assert len((tmp_path / "pages").read_text().splitlines()) == 1, "no second notice today"
    assert "already named today" in (tmp_path / "out").read_text()


def test_page_sure_a_notice_that_did_not_leave_is_not_stamped(tmp_path: Path) -> None:
    """The day's stamp means the owner was told: a notice Telegram refused leaves none, so the next page names it."""
    refuse = {"STUB_PO_ANSWER": PO_DOWN, "STUB_TG_REFUSE_TEXT": "did not accept a page"}
    rc, out = page_sure(tmp_path, TELEGRAM + PUSHOVER, "api is down", "b", "5", **refuse)
    assert rc == 0 and out.strip() == "sent=yes telegram=yes pushover=no", "the page's own result, not the notice's"
    assert not list((tmp_path / "run").glob("alert/channel-failed.*"))
    assert "the notice naming it was not sent either" in (tmp_path / "out").read_text()
    rc, out = page_sure(tmp_path, TELEGRAM + PUSHOVER, "api is down", "b", "5", STUB_PO_ANSWER=PO_DOWN)
    tg = (tmp_path / "pages").read_text().splitlines()
    assert len(tg) == 2 and "Pushover did not accept a page" in tg[1]
    assert len(list((tmp_path / "run").glob("alert/channel-failed.pushover.*"))) == 1


def test_page_sure_telegram_down_is_named_on_pushover(tmp_path: Path) -> None:
    rc, out = page_sure(tmp_path, TELEGRAM + PUSHOVER, "t", "b", "4", STUB_TG_ANSWER='{"ok":false}')
    assert rc == 0 and out.strip() == "sent=yes telegram=no pushover=yes"
    po = records(tmp_path, "pushover")
    assert po[0].startswith("QuantDesk ALERT: t | b | priority=1")
    assert po[1].startswith("QuantDesk ALERT: Telegram did not accept a page | ") and len(po) == 2
    assert len((tmp_path / "pages").read_text().splitlines()) == 3, "Telegram tried three times, never the notice"


@pytest.mark.parametrize(
    ("paging", "env", "want"),
    [
        (TELEGRAM + PUSHOVER, {}, "sent=yes telegram=yes pushover=yes"),
        (
            TELEGRAM + f"QD_PUSHOVER_APP_TOKEN={ABSENT}\nQD_PUSHOVER_USER_KEY={ABSENT}\n",
            {},
            "sent=yes telegram=yes pushover=off",
        ),
        (
            TELEGRAM + PUSHOVER,
            {"STUB_TG_ANSWER": '{"ok":false}', "STUB_PO_ANSWER": PO_DOWN},
            "sent=no telegram=no pushover=no",
        ),
    ],
    ids=["both-take-it", "pushover-off", "both-down"],
)
def test_page_sure_names_nothing_unless_one_channel_took_it_and_the_other_failed(
    tmp_path: Path, paging: str, env: dict[str, str], want: str
) -> None:
    rc, out = page_sure(tmp_path, paging, "t", "b", "5", **env)
    assert rc == 0 and out.strip() == want
    every = (tmp_path / "pages").read_text() + "\n".join(records(tmp_path, "pushover"))
    assert "did not accept a page" not in every
    assert not list((tmp_path / "run").glob("alert/channel-failed.*"))
    if want.startswith("sent=yes"):
        assert records(tmp_path, "sleeps") == [], "a page a channel took, or an off channel, is not tried again"


def test_one_shot_pages_at_4_and_5_are_retried_per_channel() -> None:
    """qd-deploy, qd-rollback, qd-kill and qd-secrets-after page once, with no timer to send again: every priority-4
    and -5 page there goes through qd_page_sure. Priority 3 and below stay on qd_page (Telegram only, best effort).
    A page continued over several lines is read as one."""
    for name in ("qd-deploy", "qd-rollback", "qd-kill", "qd-secrets-after"):
        text = (ROOT / "bin" / name).read_text().replace("\\\n", " ")
        found = 0
        for line in text.splitlines():
            m = re.search(r"\bqd_page(_sure)? .* ([0-9])( ;;)?$", line)
            if m:
                found += 1
                assert (m.group(1) == "_sure") == (m.group(2) in "45"), f"{name}: {line.strip()[:80]}"
        assert found, f"{name}: no page found; the pattern no longer matches the script"


@pytest.mark.parametrize(
    ("pushover", "state"),
    [
        (PUSHOVER, "ok"),
        (f"QD_PUSHOVER_APP_TOKEN={ABSENT}\nQD_PUSHOVER_USER_KEY={PO_USER}\n", "absent"),
        (f"QD_PUSHOVER_APP_TOKEN={PO_APP}\n", "missing"),
        (f"QD_PUSHOVER_APP_TOKEN={PO_APP}\r\nQD_PUSHOVER_USER_KEY={PO_USER}\n", "malformed"),
        (f"QD_PUSHOVER_APP_TOKEN={PO_APP[:29]}\nQD_PUSHOVER_USER_KEY={PO_USER}\n", "malformed"),
    ],
    ids=["ok", "absent", "missing", "carriage-return", "short"],
)
def test_status_shows_whether_pushover_pages_and_never_a_value(tmp_path: Path, pushover: str, state: str) -> None:
    (tmp_path / "paging-st").write_text(TELEGRAM + pushover)
    (tmp_path / "run" / "alert").mkdir(parents=True)
    (tmp_path / "run" / "alert" / "channel-failed.pushover.2026-12-19").touch()
    run_host(tmp_path, ["qd-status"], QD_PAGING=str(tmp_path / "paging-st"))
    text = (tmp_path / "out").read_text()
    section = text[text.index("== paging") :].split("\n\n")[0]
    assert "telegram   configured" in section
    want = {
        "ok": "pushover   configured",
        "absent": "has no version",
        "missing": "no Pushover pair",
        "malformed": "MALFORMED",
    }[state]
    assert want in section, section
    assert "named      pushover did not accept a page on 2026-12-19" in section
    assert PO_APP[:29] not in text and PO_USER not in text and "fake-token-for-tests" not in text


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


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads a 0000 file")
def test_status_without_sudo_does_not_call_paging_off(tmp_path: Path) -> None:
    """The paging file is root's (0600). Read without sudo, qd-status cannot know what it holds: it says so and
    neither calls Telegram not configured nor Pushover off."""
    paging = tmp_path / "paging-st"
    paging.write_text(TELEGRAM + PUSHOVER)
    paging.chmod(0)
    try:
        run_host(tmp_path, ["qd-status"], QD_PAGING=str(paging))
    finally:
        paging.chmod(0o600)
    text = (tmp_path / "out").read_text()
    section = text[text.index("== paging") :].split("\n\n")[0]
    assert "telegram   NOT KNOWN" in section and "pushover   NOT KNOWN" in section and "run sudo qd-status" in section
    assert "NOT CONFIGURED" not in section and "OFF" not in section


def test_status_with_no_paging_file_still_says_not_configured(tmp_path: Path) -> None:
    run_host(tmp_path, ["qd-status"], QD_PAGING=str(tmp_path / "no-such-paging"))
    text = (tmp_path / "out").read_text()
    section = text[text.index("== paging") :].split("\n\n")[0]
    assert "telegram   NOT CONFIGURED" in section and "pushover   OFF" in section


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


def test_up_names_the_file_compose_cannot_read_and_starts_the_other_projects(tmp_path: Path) -> None:
    """After a reboot a line of the owner's quiet hours that compose cannot read holds back the services that are handed
    it. What the start said was only "did not become healthy"."""
    f = tmp_path / "srv" / "owner" / "quiet-hours.env"
    f.parent.mkdir(parents=True)
    f.write_text("QD_QUIET_HOURS=x")
    bad = f"qd-platform failed to read {f}: line 1: SECRET-TEXT"
    rc, ups = up(tmp_path, STUB_ABSENT="api market-data", STUB_CONFIG_FAIL=bad, STUB_UP_HELD="api")
    said = (tmp_path / "out").read_text()
    assert rc == 1 and [ln.split()[-1] for ln in ups] == ["api", "market-data"]
    assert f"compose cannot read {f}" in said and f"sudo rm -r {f}" in said and "did not become healthy" not in said
    assert "SECRET-TEXT" not in said
    record = (tmp_path / "srv" / "deploy" / "deploys.jsonl").read_text()
    assert record.count('"result":"failed"') == 1 and record.count('"result":"ok"') == 1


def test_up_starts_the_database_and_the_proxy_with_a_line_only_the_api_is_handed(tmp_path: Path) -> None:
    """`config -q` fails for the whole project, `up` only for a service that is handed the file or depends on one that
    is (test_config_check.py asks compose itself). Without the proxy the order service has no way to the broker."""
    f = tmp_path / "srv" / "owner" / "quiet-hours.env"
    bad = f"qd-platform failed to read {f}: x"
    absent = "postgres egress-proxy cloudflared api console"
    rc, ups = up(tmp_path, STUB_ABSENT=absent, STUB_CONFIG_FAIL=bad, STUB_UP_HELD="cloudflared api console")
    assert rc == 1 and [ln.split()[-1] for ln in ups] == "postgres egress-proxy cloudflared api console".split()
    lines = (tmp_path / "srv" / "deploy" / "deploys.jsonl").read_text().splitlines()
    assert [json.loads(ln)["result"] for ln in lines] == ["ok", "ok", "failed", "failed", "failed"]
    assert (tmp_path / "out").read_text().count(f"compose cannot read {f}") == 3


def test_up_does_not_put_an_unhealthy_service_on_the_file_alone(tmp_path: Path) -> None:
    """The line is bad and the proxy fails for a reason of its own: both are said, with compose's own words."""
    f = tmp_path / "srv" / "owner" / "quiet-hours.env"
    bad = f"qd-platform failed to read {f}: x"
    rc, _ = up(tmp_path, STUB_ABSENT="egress-proxy", STUB_CONFIG_FAIL=bad, STUB_UP_FAIL="egress-proxy")
    said = (tmp_path / "out").read_text()
    assert rc == 1 and "egress-proxy did not become healthy" in said and "container egress-proxy is unhealthy" in said


def test_up_asks_nothing_about_the_files_when_the_start_went_well(tmp_path: Path) -> None:
    rc, _ = up(tmp_path, STUB_ABSENT="postgres api")
    assert rc == 0 and " config -q" not in (tmp_path / "docker.log").read_text()


def test_up_starts_a_service_with_a_line_only_the_host_cannot_use(tmp_path: Path) -> None:
    """A service that is down is worse than one that keeps other quiet hours than the host."""
    f = tmp_path / "srv" / "owner" / "quiet-hours.env"
    f.parent.mkdir(parents=True)
    f.write_text('QD_QUIET_HOURS="22:00-07:00 Europe/London"\n')
    rc, ups = up(tmp_path, STUB_ABSENT="api")
    assert rc == 0 and [ln.split()[-1] for ln in ups] == ["api"]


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


# bin/qd-session-today and the ExecCondition of qd-execution-arm-window-check. systemd skips a unit whose ExecCondition
# exits 1 to 254 and does not mark it failed (OnFailure does not page); it runs the unit on 0. So the condition must
# skip only on a positive "closed all day" answer, and every error (a calendar fault, a missing or broken helper) must
# end in "run". Each case below goes through the condition exactly as the renderer writes it.
_rl = importlib.machinery.SourceFileLoader("qd_render_units_h", str(ROOT / "bin" / "qd-render-units"))
_rs = importlib.util.spec_from_loader("qd_render_units_h", _rl)
assert _rs is not None
_ru = importlib.util.module_from_spec(_rs)
_rl.exec_module(_ru)

HELPER = "/usr/local/sbin/qd-session-today"
TODAY, ASK_START, ASK_END = "2026-12-25", "2026-12-18", "2027-01-01"  # today-7 .. today+7
BEFORE = ["2026-12-18", "2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24"]
AFTER = ["2026-12-28", "2026-12-29", "2026-12-30", "2026-12-31"]
TG = (
    "QD_HC_PING_KEY=fake-ping-key-for-tests\n"
    "QD_TELEGRAM_BOT_TOKEN=4242:fake-token-for-tests-only_x\n"
    "QD_TELEGRAM_CHAT_ID=-1007\n"
)


def condition_argv(helper: str, app: str = "execution", name: str = "arm-window-check") -> list[str]:
    """The rendered ExecCondition= of a conditioned job, as systemd runs it: `$$` is a literal `$`, then the words."""
    job = next(j for j in yaml.safe_load((ROOT / "jobs" / f"{app}.yaml").read_text())["jobs"] if j["name"] == name)
    line = next(
        x for x in _ru.service(_ru.validate({"jobs": [job]}, "t")[0]).splitlines() if x.startswith("ExecCondition=")
    )
    return [w.replace(HELPER, helper) for w in shlex.split(line.removeprefix("ExecCondition=").replace("$$", "$"))]


HALF_DAYS = {"2026-12-24"}


def row(day: str) -> dict[str, object]:
    half = day in HALF_DAYS
    close = "13:00" if half else "16:00"
    return {"date": day, "open": f"{day}T09:30:00-05:00", "close": f"{day}T{close}:00-05:00", "half_day": half}


def answer(days: list[str], code: int = 200, start: str = ASK_START, end: str = ASK_END, covers: object = None) -> str:
    """market-data's /calendar body (calendar_source.py view(), service.py calendar_view()) plus curl's -w code."""
    body = {
        "covers": {"start": start, "end": end} if covers is None else covers,
        "fetched_at": "2026-12-25T09:00:00+00:00",
        "sessions": [row(d) for d in days],
        "days": [{"date": d, "open": "09:30", "close": "16:00"} for d in days],
        "start": start,
        "end": end,
        "as_of": "2026-12-25T14:20:00+00:00",
    }
    return f"{json.dumps(body)}\n{code}"


def decide(
    tmp_path: Path,
    helper: str = str(ROOT / "bin" / "qd-session-today"),
    job: tuple[str, str] = ("execution", "arm-window-check"),
    **env: str,
) -> tuple[str, str, str]:
    """Run the unit's condition against the doubles: ("run" | "skip" | "fail", the pages, curl's argv)."""
    rc, pages, argv = run_host(tmp_path, condition_argv(helper, *job), **{"STUB_TODAY": TODAY, **env})
    return ("run" if rc == 0 else "skip" if 1 <= rc <= 254 else "fail"), pages, argv


HOLIDAY = answer(BEFORE + AFTER)


def test_a_genuine_holiday_skips_the_check_and_says_so(tmp_path: Path) -> None:
    paging = tmp_path / "tg"
    paging.write_text(TG)
    verdict, pages, argv = decide(
        tmp_path, STUB_CURL_ANSWER=HOLIDAY, QD_PAGING=str(paging), STUB_TG_ANSWER='{"ok":true,"result":{}}'
    )
    assert verdict == "skip"
    assert f"http://172.30.0.21:8081/calendar?start={ASK_START}&end={ASK_END}" in argv
    assert "--max-time 5" in argv
    notices = [p for p in pages.splitlines() if "arm-window-check skipped" in p]
    assert len(notices) == 1 and notices[0].endswith("silent=true"), "one silent INFO notice per skip"


def test_the_pre_open_pipeline_check_is_skipped_on_a_holiday_and_its_notice_names_it(tmp_path: Path) -> None:
    """Audit of 21 Dec 2026: on 25 Dec and 1 Jan the 08:55 pre-open check looked for the next session's radar,
    built only that morning, and paged. It now has the same condition; its notice names it, not the 09:20 check."""
    paging = tmp_path / "tg"
    paging.write_text(TG)
    job = ("options-clone", "pipeline-check-pre-open")
    verdict, pages, _ = decide(
        tmp_path, job=job, STUB_CURL_ANSWER=HOLIDAY, QD_PAGING=str(paging), STUB_TG_ANSWER='{"ok":true,"result":{}}'
    )
    assert verdict == "skip"
    notices = [p for p in pages.splitlines() if "skipped: market closed today" in p]
    assert len(notices) == 1 and "pipeline-check-pre-open skipped" in notices[0]
    assert "arm" not in notices[0], "the pre-open notice says nothing about arming"
    assert decide(tmp_path, job=job, STUB_CURL_ANSWER=answer([*BEFORE, TODAY, *AFTER]))[0] == "run"
    assert decide(tmp_path, job=job, STUB_CURL_ANSWER=HOLIDAY, STUB_CURL_EXIT="28")[0] == "run"


@pytest.mark.parametrize("half_day", [False, True], ids=["normal-day", "half-day"])
def test_a_day_with_a_session_runs_the_check(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, half_day: bool) -> None:
    if half_day:
        monkeypatch.setattr(sys.modules[__name__], "HALF_DAYS", HALF_DAYS | {TODAY})
    verdict, pages, _ = decide(tmp_path, STUB_CURL_ANSWER=answer([*BEFORE, TODAY, *AFTER]))
    assert ('"half_day": true' in answer([TODAY])) == half_day
    assert verdict == "run" and "arm-window-check skipped" not in pages


RUNS = {
    "truncated-rows-end-before-today": answer(BEFORE[:3]),  # covers is the asked range, not what the rows reach
    "no-row-before-today": answer(AFTER),
    "no-row-after-today": answer(BEFORE),
    "no-rows-at-all": answer([]),
    "trailing-garbage": HOLIDAY.replace("\n200", " xyz\n200"),
    "two-documents": HOLIDAY.replace("\n200", " {}\n200"),
    "start-not-echoed": answer(BEFORE + AFTER, start=TODAY),
    "end-not-echoed": answer(BEFORE + AFTER, end=TODAY),
    "today-outside-covers": answer(BEFORE + AFTER, covers={"start": ASK_START, "end": "2026-12-24"}),
    "covers-not-dates": answer(BEFORE + AFTER, covers={"start": 1, "end": 2}),
    "status-503": answer(BEFORE + AFTER, code=503),
    "status-404": answer(BEFORE + AFTER, code=404),
    "status-204": answer(BEFORE + AFTER, code=204),
    "empty": "\n200",
    "not-json": "<html>closed</html>\n200",
    "a-list": "[]\n200",
    "a-row-without-a-date": HOLIDAY.replace('{"date": "2026-12-21", ', "{"),
}


@pytest.mark.parametrize("body", list(RUNS.values()), ids=list(RUNS))
def test_any_answer_but_a_confirmed_closed_day_runs_the_check(tmp_path: Path, body: str) -> None:
    assert decide(tmp_path, STUB_CURL_ANSWER=body)[0] == "run"


@pytest.mark.parametrize("curl_exit", ["28", "7", "6"], ids=["timed-out", "refused", "no-host"])
def test_an_unreachable_calendar_runs_the_check(tmp_path: Path, curl_exit: str) -> None:
    assert decide(tmp_path, STUB_CURL_ANSWER=HOLIDAY, STUB_CURL_EXIT=curl_exit)[0] == "run"


def test_a_failing_date_or_jq_runs_the_check(tmp_path: Path) -> None:
    assert decide(tmp_path, STUB_CURL_ANSWER=HOLIDAY, STUB_DATE_FAIL="1")[0] == "run"
    bindir = tmp_path / "bin"
    bindir.mkdir(exist_ok=True)
    (bindir / "jq").write_text("#!/usr/bin/env bash\nexit 5\n")
    (bindir / "jq").chmod(0o755)
    assert decide(tmp_path, STUB_CURL_ANSWER=HOLIDAY)[0] == "run"


BROKEN: dict[str, tuple[str, int] | None] = {
    "missing": None,  # systemd alone: 203
    "not-executable": ("#!/usr/bin/env bash\necho closed\n", 0o644),  # 126
    "syntax-error": ("#!/usr/bin/env bash\nif then fi\necho closed\n", 0o755),  # 2
    "crashes-with-1": ("#!/usr/bin/env bash\nexit 1\n", 0o755),
    "says-more-than-closed": ("#!/usr/bin/env bash\necho closed; echo closed\n", 0o755),
}


@pytest.mark.parametrize("broken", list(BROKEN.values()), ids=list(BROKEN))
def test_a_missing_or_broken_helper_runs_the_check(tmp_path: Path, broken: tuple[str, int] | None) -> None:
    helper = tmp_path / "qd-session-today"
    if broken is not None:
        helper.write_text(broken[0])
        helper.chmod(broken[1])
    assert decide(tmp_path, helper=str(helper), STUB_CURL_ANSWER=HOLIDAY)[0] == "run"


def test_a_helper_that_says_closed_skips(tmp_path: Path) -> None:
    helper = tmp_path / "qd-session-today"
    helper.write_text("#!/usr/bin/env bash\necho 'noise to the journal' >&2\necho closed\n")
    helper.chmod(0o755)
    assert decide(tmp_path, helper=str(helper))[0] == "skip"


def test_session_today_is_installed_with_the_other_helpers() -> None:
    assert os.access(ROOT / "bin" / "qd-session-today", os.X_OK)
    assert "install -m 0755 bin/qd-* " in (ROOT / "bin" / "qd-install-units").read_text()


RESTIC_DOUBLE = """#!/usr/bin/env bash
# restic for qd-restore-test: `restore ... --target <dir>` copies each file STUB_RESTORE names (absolute paths) to
# <dir><path>, as a restore of the host's paths does; `dump` writes 2 MB and, like the real one, dies of SIGPIPE (141)
# when its reader stops early; STUB_DUMP_FAIL=1 makes it fail. Every other call succeeds.
set -uo pipefail
case "$1" in
  restore)
    target=""; prev=""
    for a in "$@"; do [[ "$prev" == --target ]] && target="$a"; prev="$a"; done
    for f in ${STUB_RESTORE:-}; do mkdir -p "$target$(dirname "$f")"; cp "$f" "$target$f"; done ;;
  dump)
    [[ "${STUB_DUMP_FAIL:-}" == 1 ]] && exit 1
    # STUB_DUMP_MODES: the mode of the file the dump goes to and of its folder (Linux /proc, macOS F_GETPATH).
    [[ -n "${STUB_DUMP_MODES:-}" && ! -t 1 ]] && python3 -c '
import fcntl, os, stat, sys
try:
    path = os.readlink("/proc/self/fd/1")
except OSError:
    path = fcntl.fcntl(1, 50, bytes(1024)).split(b"\\0", 1)[0].decode()
mode = stat.S_IMODE(os.fstat(1).st_mode)
folder = stat.S_IMODE(os.stat(os.path.dirname(path)).st_mode)
open(sys.argv[1], "w").write(f"{mode:o} {folder:o} {path}\\n")
' "$STUB_DUMP_MODES"
    head -c 2000000 /dev/zero; exit $? ;;
esac
exit 0
"""
STAT_DOUBLE = """#!/usr/bin/env bash
# GNU `stat -c %s <file>` where the system stat lacks it (macOS); otherwise the system stat.
if [[ "$1 $2" == "-c %s" ]] && ! /usr/bin/stat -c %s / >/dev/null 2>&1; then wc -c < "$3" | tr -d ' '; exit; fi
exec /usr/bin/stat "$@"
"""
TWO_TABLES = "; 1 TABLE public trades owner\\n; 2 TABLE public audit owner\\n; 3 INDEX public i owner\\n"


def restore_test(tmp_path: Path, journals: bool = True, **env: str) -> tuple[int, str, str]:
    """qd-restore-test against restic, stat and docker doubles: one live journal, restored as a prefix of itself when
    `journals`; return (exit, pings, the helper's output)."""
    secrets = tmp_path / "run" / "secrets" / "host"
    secrets.mkdir(parents=True)
    for name in ("restic_repository", "restic_password", "r2_backup_key_id", "r2_backup_secret"):
        (secrets / name).write_text("x\n")
    live = tmp_path / "srv" / "execution" / "journal" / "trades.jsonl"
    live.parent.mkdir(parents=True)
    live.write_text('{"n":1}\n')
    settings = {"STUB_PG_LIST": TWO_TABLES, **({"STUB_RESTORE": str(live)} if journals else {}), **env}
    bindir = tmp_path / "bin"
    bindir.mkdir()
    for name, text in (("restic", RESTIC_DOUBLE), ("stat", STAT_DOUBLE)):
        (bindir / name).write_text(text)
        (bindir / name).chmod(0o755)
    rc, pings, _ = run_host(tmp_path, ["qd-restore-test"], **settings)
    return rc, pings, (tmp_path / "out").read_text()


def test_restore_test_passes_when_journals_are_prefixes_and_the_dump_lists_tables(tmp_path: Path) -> None:
    rc, pings, out = restore_test(tmp_path)
    assert rc == 0, out
    assert "1 journal(s) are prefixes of the live files; dump lists 2 table(s)" in out
    assert 'qd-restore-test"' in pings and "/fail" not in pings


@pytest.mark.parametrize(
    ("journals", "env", "said"),
    [
        (False, {}, "no journal was restored"),
        (True, {"STUB_PG_LIST": "; 3 INDEX public i owner\\n"}, "the dump lists no table"),
        (True, {"STUB_PG_LIST": ""}, "the dump lists no table"),
        (True, {"STUB_PG_FAIL": "1"}, "pg_restore cannot list the latest database dump"),
        (True, {"STUB_DUMP_FAIL": "1"}, "restic could not dump the latest database snapshot"),
    ],
    ids=["no-journal", "no-table", "empty-listing", "listing-failed", "dump-failed"],
)
def test_restore_test_fails_and_pings_fail_when_nothing_was_checked(
    tmp_path: Path, journals: bool, env: dict[str, str], said: str
) -> None:
    """A restore that checked no journal, or a dump that lists no table (or cannot be listed), proved nothing: the
    run fails (the unit's OnFailure pages) and pings /fail, never success."""
    rc, pings, out = restore_test(tmp_path, journals=journals, **env)
    assert rc != 0, out
    assert said in out
    assert "qd-restore-test/fail" in pings and 'qd-restore-test"' not in pings


def test_restore_test_keeps_the_dump_private_inside_its_own_folder(tmp_path: Path) -> None:
    """The dump is the whole database: written 0600 or tighter, in the restore's own 0700 folder, never beside it in
    the shared /var/tmp, whatever the umask the unit runs under (systemd's default is 0022)."""
    modes = tmp_path / "dump-modes"
    umask = os.umask(0o022)
    try:
        rc, _, out = restore_test(tmp_path, STUB_DUMP_MODES=str(modes))
    finally:
        os.umask(umask)
    assert rc == 0, out
    mode, folder, path = modes.read_text().split()
    assert int(mode, 8) & 0o077 == 0, f"the dump is {mode}: others can read the database"
    assert int(folder, 8) & 0o077 == 0, f"the dump's folder is {folder}: a shared folder"
    assert Path(path).name == "quantdesk.dump" and Path(path).parent.name.startswith("qd-restore.")
    assert not Path(path).exists(), "removed at exit"


def test_restore_test_never_pipes_the_dump_into_pg_restore(tmp_path: Path) -> None:
    """pg_restore --list stops reading after the table of contents: piped, a healthy dump's restic dies of SIGPIPE
    under pipefail. The doubles show it (the old form exits 141), the form the helper uses passes, and the helper
    holds no such pipe."""
    bindir = tmp_path / "bin"
    bindir.mkdir()
    for name, text in (("restic", RESTIC_DOUBLE), ("docker", DOCKER_DOUBLE)):
        (bindir / name).write_text(text)
        (bindir / name).chmod(0o755)
    dump = "restic dump --quiet --host quantdesk-host --tag pg latest postgres/quantdesk.dump"
    forms = {
        "pipe": f"{dump} | docker exec -i cid pg_restore --list",
        "file": f'{dump} > "$1/dump" && docker exec -i cid pg_restore --list < "$1/dump"',
    }
    rcs = {}
    for form, cmd in forms.items():
        r = subprocess.run(
            ["bash", "-c", f'set -o pipefail; PATH="$2:$PATH"; {cmd}', "_", str(tmp_path), str(bindir)],
            capture_output=True,
            text=True,
            timeout=30,
            env={"PATH": "/usr/bin:/bin", "STUB_PG_LIST": TWO_TABLES},
        )
        rcs[form] = r.returncode
    assert rcs == {"pipe": 141, "file": 0}
    text = (ROOT / "bin" / "qd-restore-test").read_text()
    assert '> "$dump"' in text and 'pg_restore --list < "$dump"' in text
    assert not re.search(r"\|\s*docker exec[^\n]*pg_restore", text)


def units_inactive(*units: str, active: str) -> tuple[int, str]:
    """qd_units_inactive from qd-lib.sh against the systemctl double (STUB_ACTIVE_UNITS)."""
    r = subprocess.run(
        [
            "bash",
            "-c",
            'PATH="$1:$PATH"; . "$2"; shift 2; qd_units_inactive "$@"',
            "_",
            str(STUBS),
            str(ROOT / "bin" / "qd-lib.sh"),
            *units,
        ],
        capture_output=True,
        text=True,
        timeout=30,
        env={"PATH": "/usr/bin:/bin", "STUB_ACTIVE_UNITS": active},
    )
    return r.returncode, r.stdout


def test_units_inactive_names_each_timer_that_is_not_active() -> None:
    rc, out = units_inactive("qd-backup.timer", "qd-api-jwks-refresh.timer", active="qd-backup.timer")
    assert rc == 1 and out.split() == ["qd-api-jwks-refresh.timer"]
    rc, out = units_inactive("qd-a.timer", "qd-b.timer", "qd-c.timer", active="qd-b.timer")
    assert rc == 1 and out.split() == ["qd-a.timer", "qd-c.timer"], "one unit per is-active: any active one is 0"


def test_units_inactive_is_silent_when_every_timer_is_active() -> None:
    rc, out = units_inactive(
        "qd-backup.timer", "qd-api-jwks-refresh.timer", active="qd-api-jwks-refresh.timer qd-backup.timer"
    )
    assert rc == 0 and out == ""


TIMERS_CHECK = "# ---- the timers check:"


def install_units_timers_check(rendered: list[str], active: str) -> tuple[int, str]:
    """Run qd-install-units' own timers check (from its marker line to the end) with qd-lib.sh and the systemctl
    double: the rest of the script needs root and the host's paths, so it does not run here."""
    text = (ROOT / "bin" / "qd-install-units").read_text()
    section = text[text.index(TIMERS_CHECK) :]
    script = (
        'set -euo pipefail; PATH="$1:$PATH"; . "$2"; QD_PROG=qd-install-units; cd "$3"\n'
        "static_timers=(systemd/*.timer)\n"
        'rendered_timers=(); for t in "${@:4}"; do rendered_timers+=("$t"); done\n' + section
    )
    r = subprocess.run(
        ["bash", "-c", script, "_", str(STUBS), str(ROOT / "bin" / "qd-lib.sh"), str(ROOT), *rendered],
        capture_output=True,
        text=True,
        timeout=30,
        env={"PATH": "/usr/bin:/bin", "STUB_ACTIVE_UNITS": active},
    )
    return r.returncode, r.stdout + r.stderr


STATIC_TIMERS = " ".join(sorted(t.name for t in (ROOT / "systemd").glob("*.timer")))


def test_install_units_names_a_timer_that_is_not_active_and_exits_1() -> None:
    rendered = ["qd-api-jwks-refresh.timer", "qd-market-data-tape-prune.timer"]
    rc, out = install_units_timers_check(rendered, active=f"{STATIC_TIMERS} qd-api-jwks-refresh.timer")
    assert rc == 1, out
    assert "these timers are not active (systemctl status <timer>): qd-market-data-tape-prune.timer" in out
    rc, out = install_units_timers_check([], active=STATIC_TIMERS.replace("qd-backup.timer", ""))
    assert rc == 1 and "not active (systemctl status <timer>): qd-backup.timer" in out, "a static timer too"


def test_install_units_timers_check_passes_when_every_timer_is_active() -> None:
    rendered = ["qd-api-jwks-refresh.timer"]
    rc, out = install_units_timers_check(rendered, active=f"{STATIC_TIMERS} qd-api-jwks-refresh.timer")
    assert rc == 0 and out == ""
    rc, out = install_units_timers_check([], active=STATIC_TIMERS)
    assert rc == 0 and out == "", "no rendered timer"


def test_install_units_checks_the_timers_last_with_every_one_it_enabled() -> None:
    """Where the check sits is read: after the fingerprint and list-timers, over the static and rendered timers."""
    text = (ROOT / "bin" / "qd-install-units").read_text()
    check = text.index(TIMERS_CHECK)
    assert text.index("/etc/quantdesk/installed.sha256") < check and text.index("systemctl list-timers") < check
    assert 'rendered_timers+=("$t")' in text[:check]
    assert 'qd_units_inactive "${static_timers[@]##*/}" ${rendered_timers[@]+"${rendered_timers[@]}"}' in text[check:]


# ---- qd-egress-reset: after Docker's daemon restarts, the way out is reset and proven (21 Dec 2026) ------------------
EGRESS = {"QD_EGRESS_WAIT_S": "2", "QD_EGRESS_TRIES": "1"}


def egress_reset(tmp_path: Path, **env: str) -> tuple[int, str, list[str]]:
    rc, _, _ = run_host(tmp_path, ["qd-egress-reset"], **{**EGRESS, **env})
    log = tmp_path / "docker.log"
    return rc, (tmp_path / "out").read_text(), log.read_text().splitlines() if log.exists() else []


def test_egress_reset_restarts_the_proxy_and_cloudflared_and_proves_a_tunnel(tmp_path: Path) -> None:
    rc, out, calls = egress_reset(
        tmp_path, STUB_STATES="egress-proxy=running/healthy cloudflared=running/healthy", STUB_RUN_OUT="200"
    )
    assert rc == 0, out
    assert [c.split()[-1] for c in calls if c.startswith("docker restart ")] == ["cid-egress-proxy", "cid-cloudflared"]
    probe = next(c for c in calls if c.startswith("docker run "))
    assert "--network qd-internal --ip 172.30.0.14 " in probe and "-x http://172.30.0.2:3128" in probe
    assert probe.split()[-1] == "https://api.telegram.org/" and "--cap-drop ALL" in probe
    assert "tunnel opened (200)" in out


@pytest.mark.parametrize("answer", ["503", "403", ""])
def test_egress_reset_fails_when_the_proxy_does_not_open_the_tunnel(tmp_path: Path, answer: str) -> None:
    rc, out, _ = egress_reset(
        tmp_path, STUB_STATES="egress-proxy=running/healthy cloudflared=running/healthy", STUB_RUN_OUT=answer
    )
    assert rc == 1
    assert f"answered '{answer or 'nothing'}' (want 200)" in out


def test_egress_reset_fails_for_a_container_that_is_missing_or_not_healthy(tmp_path: Path) -> None:
    rc, out, calls = egress_reset(
        tmp_path, STUB_ABSENT="cloudflared", STUB_STATES="egress-proxy=running/starting", STUB_RUN_OUT="200"
    )
    assert rc == 1
    assert "cloudflared is not running" in out and "egress-proxy restarted but reads running/starting" in out
    assert not [c for c in calls if c.startswith("docker restart ") and c.endswith("cid-cloudflared")]


def test_egress_reset_never_probes_from_an_address_in_use(tmp_path: Path) -> None:
    rc, out, calls = egress_reset(
        tmp_path,
        STUB_STATES="egress-proxy=running/healthy cloudflared=running/healthy",
        STUB_NET_IPS="172.30.0.11/24 172.30.0.14/24 ",
        STUB_RUN_OUT="200",
    )
    assert rc == 1 and "172.30.0.14 is in use" in out
    assert not [c for c in calls if c.startswith("docker run ")]


def test_install_units_resets_the_way_out_after_docker_restarts_and_says_so() -> None:
    text = (ROOT / "bin" / "qd-install-units").read_text()
    restart = text.index("systemctl restart docker.service")
    reset = text.index("/usr/local/sbin/qd-egress-reset")
    assert restart < reset < text.index(TIMERS_CHECK), "after the daemon restart, before the final checks"
    assert text.index("docker_was_up=yes") < restart, "only when containers ran before the restart"
    proxy = (ROOT / "egress-proxy" / "squid.conf").read_text()
    assert re.search(r"^acl c_api\s+src .*172\.30\.0\.14/32", proxy, re.M), "the probe's address must be api's"
    assert re.search(r"^acl d_paging\s+dstdomain -n api\.telegram\.org", proxy, re.M)
    assert "http_access allow c_api        d_paging" in proxy


def test_install_units_exits_1_when_the_way_out_is_not_proven() -> None:
    text = (ROOT / "bin" / "qd-install-units").read_text()
    section = text[text.index(TIMERS_CHECK) :]
    script = (
        'set -euo pipefail; PATH="$1:$PATH"; . "$2"; QD_PROG=qd-install-units; cd "$3"\n'
        "static_timers=(systemd/*.timer); rendered_timers=(); egress=failed\n" + section
    )
    r = subprocess.run(
        ["bash", "-c", script, "_", str(STUBS), str(ROOT / "bin" / "qd-lib.sh"), str(ROOT)],
        capture_output=True,
        text=True,
        timeout=30,
        env={"PATH": "/usr/bin:/bin", "STUB_ACTIVE_UNITS": STATIC_TIMERS},
    )
    assert r.returncode == 1 and "the way out is not proven" in r.stderr
