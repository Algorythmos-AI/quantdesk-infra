"""The host's real script, `bin/qd-auto-arm`, run for one night against the two real halves on their one fast clock.

Real here: `qd-auto-arm`, `qd-arm-decide`, `qd-job` and `qd-lib.sh`, unchanged, from the infra folder; the requester
(`quantdesk_execution.auto_arm.requester.main`, the program its container runs) with its own key against the real api;
one tree of real folders under `QD_ROOT`: `control` is the kill folder of the api and the order service,
`auto-arm/decisions` is what the api and the order service read, `execution` is the order service's data folder, so its
marker, latches, block, pager check, health documents and flat view are the ones the real gateway wrote.

Doubles, all of them the infra repo's own (`tests/test_auto_arm.py`, class `World`, and `tests/stubs`): market-data's
calendar answer, the previous session's reconcile result, the bot's files, systemd, chrony, the disk, the images, the
pager and the ping. The clock: its `date` double reads one file, which this module alone writes from the joined clock.

Two commands call back here, through a FIFO: `sleep N` (N seconds pass on the joined clock, the order service polls
every 2 s, and whatever the test planned happens at its time) and `docker compose run ... auto-arm request|state` (the
real requester answers). Every other docker command goes to the infra repo's own double."""

from __future__ import annotations

import datetime as dt
import errno
import json
import os
import select
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from quantdesk_core.clock import ET

from joined_tests.harness import DAY, POLL_S, REF, Joined
from quantdesk_execution.auto_arm import requester
from tests.unit import test_standing as api_t

SLEEP = """#!/usr/bin/env bash
# Test double: the joined clock moves on by the seconds asked for, with the order service polling.
a="$STUB_STATE/ans.$$"; mkfifo "$a" && echo "sleep $$ $1" > "$STUB_STATE/req" && read -r rc < "$a"; rm -f "$a"
exit "${rc:-1}"
"""
DOCKER = """#!/usr/bin/env bash
# Test double: the requester's two commands are answered by the real requester; the rest by the infra repo's double.
S="$STUB_STATE"
case "$*" in
  compose*" run "*" auto-arm request"|compose*" run "*" auto-arm state")
    echo "docker $*" >> "$S/docker.log"
    a="$S/ans.$$"; mkfifo "$a" || exit 125
    echo "requester $$ ${*: -1}" > "$S/req"
    { read -r rc; cat; } < "$a"
    rm -f "$a"; exit "${rc:-1}" ;;
esac
exec "$S/docker.infra" "$@"
"""
MV = """#!/usr/bin/env bash
# Test double: the real mv. Around the night's confirmation the host stands still for a while, as the test says in
# $STUB_STATE/stall-mv: "before <seconds>" or "after <seconds>".
[[ "${*: -1}" == *.confirm.json ]] || exec /bin/mv "$@"
read -r when secs < "$STUB_STATE/stall-mv"
[[ "$when" == before ]] && sleep "$secs"
/bin/mv "$@"; rc=$?
[[ "$when" == after ]] && sleep "$secs"
exit "$rc"
"""


class HostNight:
    """The host, and the joined world on its folders. `plan` is what happens at which time while the script runs."""

    def __init__(self, join: Callable[..., Joined], tmp: Path, day: dt.date = DAY) -> None:
        import test_auto_arm as infra  # the infra folder's own tests, for its doubles

        self.infra = infra
        prev = max(d for d in (day - dt.timedelta(days=n) for n in range(1, 8)) if self._open(d))
        self.w = infra.World(tmp / "host", day=day.isoformat(), at="09:40:00", prev=prev.isoformat())
        (self.w.srv / "execution/journal/execution.jsonl").unlink(missing_ok=True)  # made up; the order service here is real
        self.w.exec_journal = lambda *_rows: None  # and its own journal stays
        self._calendar(day)
        (self.w.bin / "docker").rename(self.w.stub / "docker.infra")
        for name, text in {"docker": DOCKER, "sleep": SLEEP}.items():
            (self.w.bin / name).write_text(text)
            (self.w.bin / name).chmod(0o755)
        self.w.put(infra.ACCOUNT, f"QD_ACCOUNT_REF={REF}\n")
        self.j = join(day=day, tmp=tmp, srv=self.w.srv)
        self.plan: list[tuple[dt.datetime, str, Callable[[], object]]] = []
        self._cut = False  # the wait being served ends now: the run that asked for it is gone
        self.down = False  # no order-service process: the clock moves, nothing polls
        self.asked: list[dict[str, Any]] = []  # each command of the requester: when, its exit code and what it printed
        self.result: Any = None
        self.runs: list[tuple[subprocess.Popen[bytes], Path]] = []  # every run of the script started tonight, and its log
        self.start_s: Callable[[str], float] = lambda _verb: 0.0  # how long the requester's container takes to start,
        self.end_s: Callable[[str], float] = lambda _verb: 0.0  # and to end, after the api answered it
        self._req = self.w.stub / "req"
        os.mkfifo(self._req)

    @staticmethod
    def _open(d: dt.date) -> bool:
        return d.weekday() < 5 and d not in api_t.CLOSED

    def _calendar(self, day: dt.date) -> None:
        around = [day + dt.timedelta(days=n) for n in range(-7, 8)]
        self.w.env["STUB_CURL_ANSWER"] = self.infra.calendar_answer(
            day.isoformat(), [d.isoformat() for d in around if self._open(d)])  # fmt: skip

    # ---- the evening before ------------------------------------------------------------------------------------
    def granted(self) -> None:
        """The owner's yes, and the owner's private figures file with the same six figures (its hash is the host's)."""
        r = self.j.grant()
        assert r.status_code == 200, r.text
        self._figures()

    def _figures(self) -> None:
        self.w.put("policy/paper-figures.json", {"nonce": "ab" * 32, "arm": self.j.figures})

    def next_day(self) -> None:
        """09:40 of the next session day: what is not the host's own is green again (the infra repo's `World.green`), and
        everything the host, the api and the order service left on disk stays as it is."""
        w, before = self.w, self.j.day
        day = next(d for d in (before + dt.timedelta(days=n) for n in range(1, 8)) if self._open(d))
        w.day, w.prev = day.isoformat(), before.isoformat()
        self._calendar(day)
        (w.stub / "deadline").write_text(str(self.infra.epoch(w.day, "09:59:00")))
        w.clock("09:40:00")
        w.green()
        w.put(self.infra.ACCOUNT, f"QD_ACCOUNT_REF={REF}\n")
        self._figures()
        self.j.next_day((day - before).days)

    def at(self, hh: int, mm: int, ss: int, what: Callable[[], object], label: str = "") -> None:
        """`what` happens at hh:mm:ss, between two polls."""
        self.plan.append((self.j.xs_at(hh, mm, ss), label or getattr(what, "__name__", "act"), what))
        self.plan.sort(key=lambda x: x[0])

    # ---- the clock ----------------------------------------------------------------------------------------------
    def _write_clock(self) -> None:
        tmp = self.w.stub / ".clock"
        tmp.write_text(str(int(self.j.host_clock.t.timestamp())))
        tmp.rename(self.w.stub / "clock")

    def advance(self, seconds: float) -> None:
        j = self.j
        to = j.xs_clock.t + dt.timedelta(seconds=seconds)
        self._cut = False
        while j.xs_clock.t < to and not self._cut:
            until = min([to, *(t for t, _, _ in self.plan if t > j.xs_clock.t)])
            step = min(POLL_S, (until - j.xs_clock.t).total_seconds())
            if self.down:
                j.jump(j.xs_clock.t + dt.timedelta(seconds=step))
                j.sample()
            else:
                j.tick(step)
            while self.plan and self.plan[0][0] <= j.xs_clock.t:
                _, label, what = self.plan.pop(0)
                self._write_clock()  # what it starts on the host reads this time
                what()
                j.sample()
                j.see(f"{j.xs_clock.t.astimezone(ET):%H:%M:%S} just after: {label}")
        self._write_clock()

    # ---- the script -----------------------------------------------------------------------------------------------
    def _answer(self, pid: str, text: str) -> None:
        """Into the caller's FIFO; a caller that is gone gets nothing."""
        end = time.monotonic() + 10
        while time.monotonic() < end:
            try:
                fd = os.open(self.w.stub / f"ans.{pid}", os.O_WRONLY | os.O_NONBLOCK)
            except OSError as e:
                if e.errno not in (errno.ENXIO, errno.ENOENT):
                    raise
                time.sleep(0.005)
                continue
            os.set_blocking(fd, True)
            with os.fdopen(fd, "w") as fh:
                fh.write(text)
            return
        raise AssertionError(f"HARNESS: nobody read the answer for {pid}")

    def _requester(self, verb: str) -> str:
        j, out = self.j, []
        environ = {"QD_ACCOUNT_REF": REF, "QD_AUTO_ARM_DECISIONS": str(j.decisions),
                   "QD_AUTO_ARM_STATE": str(self.w.srv / "auto-arm" / "requester")}  # fmt: skip
        self.advance(self.start_s(verb))
        rc = requester.main([verb], environ, client=lambda _e: j.job, now=j.host_clock, out=out.append)
        self.asked.append({"verb": verb, "at": f"{j.xs_clock.t.astimezone(ET):%H:%M:%S}", "rc": rc,
                           "said": [json.loads(x) for x in out]})  # fmt: skip
        j.sample()
        self.advance(self.end_s(verb))
        return "".join(f"{x}\n" for x in [rc, *out])

    def start(self, *args: str) -> subprocess.Popen[bytes]:
        """One more run of `qd-auto-arm`, beside whatever runs. `night` answers its commands."""
        w, infra = self.w, self.infra
        settings = {
            "QD_TEST_PATHS": "1", "QD_ROOT": str(w.srv), "QD_RUN": str(w.run_dir), "QD_PAGING": str(w.etc / "paging"),
            "STUB_PAGES": str(w.pages), "STUB_LOG": str(w.tmp / "stub.log"), "STUB_STATE": str(w.stub),
            "STUB_SHARED": str(infra.STUBS), **w.env,
        }  # fmt: skip  # as `World.run`
        argv = ["bash", "-c", 'PATH="$1:$PATH"; shift; exec env "$@"', "_", f"{w.bin}:{infra.STUBS}",
                *(f"{k}={v}" for k, v in settings.items()), str(infra.ROOT / "bin" / "qd-auto-arm"), *args]  # fmt: skip
        log = w.tmp / f"out.{w.day}.{len(self.runs)}"
        with log.open("wb") as fh:
            p = subprocess.Popen(argv, stdout=fh, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        self.runs.append((p, log))
        return p

    def start_and_wait(self, *args: str) -> None:
        """Another run while the night's own waits: it is given a minute of real time to end by itself. If it does not,
        it goes on beside the first."""
        try:
            self.start(*args).wait(60)
        except subprocess.TimeoutExpired:
            pass

    def crash_and_start(self) -> None:
        """The run is killed as it stands (SIGKILL), and the unit is started again, at this very time: the wait that the
        killed run was in ends with it."""
        self._cut = True
        p = self.runs[-1][0]
        p.kill()
        p.wait()
        self.start()

    def night(self, *args: str, at_once: int = 1) -> Any:
        """Run `qd-auto-arm` from the joined clock's present until every run of it has ended (`at_once`: so many started
        together). Returns the infra repo's `Result` of the first one."""
        self._write_clock()
        w, infra = self.w, self.infra
        fd = os.open(self._req, os.O_RDWR | os.O_NONBLOCK)
        held = b""
        self.runs = []
        try:
            for _ in range(at_once):
                self.start(*args)
            end = time.monotonic() + 900
            while any(p.poll() is None for p, _ in self.runs):
                assert time.monotonic() < end, "HARNESS: the host script did not end in 15 minutes of real time"
                if not select.select([fd], [], [], 0.05)[0]:
                    continue
                held += os.read(fd, 65536)
                while b"\n" in held:
                    line, held = held.split(b"\n", 1)
                    verb, pid, arg = line.decode().split()
                    if verb == "sleep":
                        self.advance(float(arg))
                        self._answer(pid, "0\n")
                    else:
                        self._answer(pid, self._requester(arg))
        finally:
            os.close(fd)
            for p, _ in self.runs:
                if p.poll() is None:
                    p.kill()
                    p.wait()
        p, log = self.runs[0]
        self.result = infra.Result(w, p.returncode, log.read_text())
        j = self.j
        j.notes["host"] = {"rc": p.returncode, "log": self.result.out.splitlines()[-40:], "outcome": self.outcome(),
                           "other_runs": [[q.returncode, f.read_text().splitlines()[-5:]] for q, f in self.runs[1:]],
                           "requester": self.asked, "messages": self.result.telegram, "pings": [self.result.ok, self.result.fail],
                           "decision": self.decision()}  # fmt: skip
        return self.result

    # ---- what the host left ---------------------------------------------------------------------------------------
    def _read(self, p: Path) -> dict[str, Any]:
        doc: dict[str, Any] = json.loads(p.read_text()) if p.exists() else {}
        return doc

    def outcome(self) -> dict[str, Any]:
        return self._read(self.w.marks / f"{self.w.day}.outcome")

    def decision(self) -> dict[str, Any]:
        doc = self._read(self.w.decision_path)
        evidence = doc.get("evidence", {})
        return {**{k: v for k, v in doc.items() if k != "evidence"}, "evidence": {k: evidence.get(k) for k in doc.get("red", [])}}

    def confirmation(self) -> dict[str, Any]:
        return self._read(self.w.confirm_path)


assert sys.platform != "win32"
