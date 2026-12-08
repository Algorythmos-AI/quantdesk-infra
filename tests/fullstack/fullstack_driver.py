#!/usr/bin/env python3
"""The scenario driver of `make fullstack-test` (run by tests/fullstack/run.sh, after the stack is healthy).

Every scenario is a named function that ends by asserting a safe end state. Each runs on its own: a failure is
recorded and the next scenario still runs, and a scenario that breaks something restores it in `finally`. The driver
speaks to the api only from inside the stack (`docker compose exec` into the probe client on qd-internal); nothing is
published on the runner. Pages are read from the api's page spool: the stack has no egress, so every page the api
raises is spooled, and the spool is the page sink.

Stdlib only. Exit 0 when no built scenario failed; the summary also goes to $GITHUB_STEP_SUMMARY when set.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import json
import os
import subprocess
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

API = "http://api:8000"
PROBE_KEY_ID = "fullstack-probe"
HERE = Path(__file__).resolve().parent


class ScenarioFailed(AssertionError):
    """A check inside a scenario did not hold."""


# ---- signing ------------------------------------------------------------------------------------------------------
# Ported from quantdesk-core@35c20998 src/quantdesk_core/publish.py (sign, signed_headers); changes: stdlib only, a
# plain str key instead of SecretStr, no key-id validation.
def sign(body: bytes, key: str, ts: int) -> str:
    return "sha256=" + hmac.new(key.encode("utf-8"), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()


def signed_headers(body: bytes, key_id: str, key: str, ts: int) -> dict[str, str]:
    return {
        "content-type": "application/json",
        "x-qd-timestamp": str(ts),
        "x-qd-key-id": key_id,
        "x-qd-signature": sign(body, key, ts),
    }


# ---- documents ----------------------------------------------------------------------------------------------------
def utc_iso(now: dt.datetime) -> str:
    return now.astimezone(dt.UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def health_doc(now: dt.datetime, service: str = "market-data") -> bytes:
    """A minimal quantdesk/health@1 document, as a service's heartbeat would post it."""
    doc = {
        "schema": "quantdesk/health@1",
        "service": service,
        "version": "0.0.1",
        "status": "ok",
        "checks": [],
        "ts": utc_iso(now),
    }
    return json.dumps(doc, separators=(",", ":")).encode("utf-8")


def alert_doc(now: dt.datetime, key: str) -> bytes:
    """What core's relay client posts to /internal/alerts."""
    doc = {"key": key, "priority": 3, "title": "fullstack test", "message": "page sink check", "at": utc_iso(now)}
    return json.dumps(doc, sort_keys=True, separators=(",", ":")).encode("utf-8")


# ---- the stack ----------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Reply:
    status: int  # 0 when the request never got an answer
    body: str

    def json(self) -> Any:
        try:
            return json.loads(self.body)
        except ValueError:
            return None


class Stack:
    """docker compose for this project, and HTTP through the probe client."""

    def __init__(self, project: str, work: Path) -> None:
        self.project = project
        self.work = work
        self.key = (work / "secrets" / "fullstack_probe_key").read_text(encoding="utf-8").strip()
        self._last_ts = 0

    def compose(self, *args: str, stdin: bytes | None = None, check: bool = True) -> subprocess.CompletedProcess[bytes]:
        cmd = [
            "docker",
            "compose",
            "-p",
            self.project,
            "-f",
            str(HERE / ".." / ".." / "compose" / "qd-platform.yaml"),
            "-f",
            str(HERE / "compose.yaml"),
            *args,
        ]
        return subprocess.run(cmd, input=stdin, capture_output=True, check=check, timeout=120)

    def http(self, method: str, path: str, body: bytes | None = None, headers: dict[str, str] | None = None) -> Reply:
        args = ["exec", "-T", "probe", "curl", "-sS", "--max-time", "10", "-X", method, "-w", "\n%{http_code}"]
        for k, v in (headers or {}).items():
            args += ["-H", f"{k}: {v}"]
        if body is not None:
            args += ["--data-binary", "@-"]
        args.append(API + path)
        r = self.compose(*args, stdin=body or b"", check=False)
        out = r.stdout.decode("utf-8", "replace")
        text, _, code = out.rpartition("\n")
        return Reply(int(code) if code.strip().isdigit() else 0, text)

    def signed_post(self, path: str, body: bytes) -> Reply:
        ts = max(int(time.time()), self._last_ts + 1)  # never the same second twice: the api refuses a replay
        self._last_ts = ts
        return self.http("POST", path, body, signed_headers(body, PROBE_KEY_ID, self.key, ts))

    def spooled_pages(self) -> int:
        code = "import pathlib; print(len(list(pathlib.Path('/data/alerts/spool').glob('*.json'))))"
        r = self.compose("exec", "-T", "api", "python", "-I", "-c", code, check=False)
        out = r.stdout.decode().strip()
        return int(out) if out.isdigit() else -1

    def health_of(self, service: str) -> str:
        cid = self.compose("ps", "-q", service).stdout.decode().strip()
        if not cid:
            return "absent"
        r = subprocess.run(
            ["docker", "inspect", "-f", "{{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{end}}", cid],
            capture_output=True,
            check=False,
            timeout=30,
        )
        return r.stdout.decode().strip()


def wait_for(what: str, probe: Callable[[], bool], timeout_s: float, every_s: float = 2.0) -> None:
    deadline = time.monotonic() + timeout_s
    while True:
        if probe():
            return
        if time.monotonic() > deadline:
            raise ScenarioFailed(f"{what}: not within {timeout_s:.0f} s")
        time.sleep(every_s)


def check(cond: bool, what: str) -> None:
    if not cond:
        raise ScenarioFailed(what)


def now() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


# ---- scenarios ----------------------------------------------------------------------------------------------------
def s00_stack_baseline(st: Stack) -> list[str]:
    """The stack is up and doing its job before anything is broken: the api is live and ready, takes a signed
    heartbeat, refuses an unsigned one, and a relayed page lands in the page sink."""
    notes: list[str] = []
    r = st.http("GET", "/livez")
    check(r.status == 200, f"/livez answered {r.status}")
    r = st.http("GET", "/readyz")
    check(r.status == 200 and (r.json() or {}).get("status") == "ready", f"/readyz answered {r.status} {r.body[:200]}")
    notes.append("api live and ready")

    body = health_doc(now())
    r = st.http("POST", "/ingest/health", body, {"content-type": "application/json"})
    check(r.status == 401, f"an unsigned heartbeat answered {r.status}, not 401")
    r = st.signed_post("/ingest/health", health_doc(now()))
    check(200 <= r.status < 300, f"a signed heartbeat answered {r.status} {r.body[:200]}")
    notes.append(f"signed heartbeat {r.status}, unsigned 401")

    before = st.spooled_pages()
    r = st.signed_post("/internal/alerts", alert_doc(now(), f"fullstack-sink-{int(time.time())}"))
    check(r.status == 200, f"/internal/alerts answered {r.status} {r.body[:200]}")
    check((r.json() or {}).get("status") == "spooled", f"the relayed page was not spooled: {r.body[:200]}")
    after = st.spooled_pages()
    check(after == before + 1, f"page sink holds {after} pages, expected {before + 1}")
    notes.append("relayed page captured by the sink")
    return notes


def s09_postgres_down(st: Stack) -> list[str]:
    """Postgres stops: the api fails closed (not live, not ready, refuses writes) without crashing, and recovers by
    itself when Postgres returns. (The execution half of this scenario is not built.)"""
    notes: list[str] = []
    st.compose("stop", "postgres")
    try:
        wait_for("/livez answers 503", lambda: st.http("GET", "/livez").status == 503, 30)
        r = st.http("GET", "/readyz")
        checks = (r.json() or {}).get("checks", {})
        check(r.status == 503 and checks.get("database") is False, f"/readyz answered {r.status} {r.body[:200]}")
        notes.append("livez 503, readyz 503 (database false)")
        r = st.signed_post("/ingest/health", health_doc(now()))
        check(r.status >= 500, f"a signed write with Postgres down answered {r.status}, not a 5xx refusal")
        notes.append(f"signed write refused {r.status}")
        check(st.health_of("api").startswith("running"), f"the api is not running: {st.health_of('api')}")
        notes.append("api process still running")
    finally:
        st.compose("start", "postgres", check=False)
    wait_for("postgres healthy again", lambda: st.health_of("postgres") == "running healthy", 120, 3)
    wait_for("/readyz 200 again", lambda: st.http("GET", "/readyz").status == 200, 90)
    r = st.signed_post("/ingest/health", health_doc(now()))
    check(200 <= r.status < 300, f"a signed write after recovery answered {r.status} {r.body[:200]}")
    notes.append("recovered without a restart: readyz 200, signed write accepted")
    return notes


Scenario = Callable[[Stack], list[str]]

# The matrix, in order. `None` is a scenario this job does not build yet.
SCENARIOS: Sequence[tuple[str, Scenario | None]] = (
    ("s00_stack_baseline", s00_stack_baseline),
    ("s01_scripted_trade", None),
    ("s02_broker_429_burst", None),
    ("s03_broker_timeout_on_send", None),
    ("s04_trade_stream_down", None),
    ("s05_market_data_down", None),
    ("s06_market_data_403", None),
    ("s07_calendar_unreachable_at_start", None),
    ("s08_api_down", None),
    ("s09_postgres_down", s09_postgres_down),
    ("s10_kill_restart_clock_skew", None),
)


@dataclass
class Result:
    name: str
    outcome: str  # PASS, FAIL or NOT BUILT
    detail: list[str] = field(default_factory=list)
    seconds: float = 0.0


def run_all(st: Stack, scenarios: Sequence[tuple[str, Scenario | None]]) -> list[Result]:
    results: list[Result] = []
    for name, fn in scenarios:
        if fn is None:
            results.append(Result(name, "NOT BUILT"))
            print(f"NOT BUILT {name}", flush=True)
            continue
        t0 = time.monotonic()
        try:
            notes = fn(st)
            res = Result(name, "PASS", notes)
        except Exception as e:  # one scenario's failure never hides the next
            res = Result(name, "FAIL", [f"{type(e).__name__}: {e}"])
        res.seconds = time.monotonic() - t0
        results.append(res)
        print(f"{res.outcome} {name} ({res.seconds:.0f} s): {'; '.join(res.detail)}", flush=True)
    return results


def summary(results: Sequence[Result]) -> str:
    lines = ["| scenario | result | seconds | detail |", "|---|---|---|---|"]
    for r in results:
        detail = "; ".join(r.detail).replace("|", "/")
        lines.append(f"| {r.name} | {r.outcome} | {r.seconds:.0f} | {detail} |")
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    del argv
    st = Stack(os.environ["QD_FULLSTACK_PROJECT"], Path(os.environ["QD_FULLSTACK_WORK"]))
    results = run_all(st, SCENARIOS)
    text = summary(results)
    out = os.environ.get("GITHUB_STEP_SUMMARY")
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write("### fullstack scenarios\n\n" + text)
    failed = [r.name for r in results if r.outcome == "FAIL"]
    print(f"fullstack: {len(failed)} failed, {sum(r.outcome == 'PASS' for r in results)} passed", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
