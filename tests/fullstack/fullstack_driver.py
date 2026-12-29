#!/usr/bin/env python3
"""The scenario driver of `make fullstack-test` (run by tests/fullstack/run.sh, after the stack is healthy).

Every scenario is a named function that ends by asserting a safe end state. Each runs on its own: a failure is
recorded and the next scenario still runs, and a scenario that breaks something restores it in `finally`. The driver
speaks to the api only from inside the stack (`docker compose exec` into the probe client on qd-internal); nothing is
published on the runner. Pages are read from the api's page spool: the stack has no egress, so every page the api
raises is spooled, and the spool is the page sink. Since core v0.3.0 the spool is one folder per channel
(`spool/<channel>/*.json`, core alerts.py `_spool`), with core 0.2.0's flat `spool/*.json` still counted. Core's
`spool_count()` counts the configured channels' folders; the driver cannot see the api's channel list, so it counts
every folder present except those whose name starts with a dot (`.p5`, the overdue-page markers, which are not
pages). With the stack's channels the two counts are the same.

Stdlib only. Exit 0 only when no built scenario failed AND at least `BUILT_EXPECTED` scenarios are built: a row that
quietly goes back to NOT BUILT fails the job. Every run prints "built N of M" (and the table) to stdout and, when set,
to $GITHUB_STEP_SUMMARY, so a green check is never read as the whole matrix.
"""

from __future__ import annotations

import base64
import datetime as dt
import hashlib
import hmac
import json
import os
import re
import struct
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
REPLAY_WINDOW_S = (
    300  # quantdesk-api security.REPLAY_WINDOW_S: a signature more than this far off the api's clock is refused
)
JOURNALS = ("control-fallback.jsonl", "audit-anchors.jsonl")  # what /readyz's `journals` check looks for
API_BACK_WITHIN_S = 90  # an api that was stopped must answer /readyz 200 again within this many seconds of its start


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


# ---- the owner: a throwaway Access identity and step-up -----------------------------------------------------------
# The stack's JWKS holds one RSA key that run.sh generated for this run; the driver signs the owner's Access JWT with
# its private half through openssl (stdlib has no RSA). The api checks it exactly as it checks Cloudflare's (RS256,
# audience, issuer https://<team_domain>, exp/iat, email == owner_email).
OWNER_KID = "fullstack-owner"


def b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def jwks_for_modulus(modulus_hex: str, kid: str = OWNER_KID) -> dict[str, Any]:
    """A JWKS with one RS256 key, from `openssl rsa -noout -modulus` output (with or without "Modulus=")."""
    n = bytes.fromhex(modulus_hex.strip().removeprefix("Modulus="))
    return {"keys": [{"kty": "RSA", "kid": kid, "alg": "RS256", "use": "sig", "n": b64url(n), "e": "AQAB"}]}


def jwt_signing_input(access: dict[str, Any], at: int, kid: str = OWNER_KID) -> bytes:
    header = {"alg": "RS256", "kid": kid, "typ": "JWT"}
    claims = {
        "aud": [access["audience"]],
        "iss": f"https://{access['team_domain']}",
        "email": access["owner_email"],
        "iat": at,
        "exp": at + 300,
    }
    enc = [b64url(json.dumps(x, separators=(",", ":")).encode("utf-8")) for x in (header, claims)]
    return ".".join(enc).encode("ascii")


def owner_jwt(access: dict[str, Any], key_pem: Path, at: int) -> str:
    signing_input = jwt_signing_input(access, at)
    r = subprocess.run(
        ["openssl", "dgst", "-sha256", "-sign", str(key_pem)], input=signing_input, capture_output=True, check=True
    )
    return signing_input.decode("ascii") + "." + b64url(r.stdout)


def totp_code(b32_secret: str, at: float, step_s: int = 30, digits: int = 6) -> str:
    """RFC 6238 (SHA-1), as quantdesk-api's totp.code_at computes it."""
    text = b32_secret.strip().replace(" ", "").upper()
    key = base64.b32decode(text + "=" * (-len(text) % 8))
    digest = hmac.new(key, struct.pack(">Q", int(at) // step_s), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(value % 10**digits).zfill(digits)


# ---- the stack ----------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Inspect:
    """`docker inspect` of one container: state, health and how often Docker's restart policy restarted it."""

    status: str
    health: str
    restart_count: int

    @staticmethod
    def parse(line: str) -> Inspect:
        parts = line.strip().split("|")
        if len(parts) != 3:
            return Inspect(line.strip() or "unknown", "", -1)
        count = parts[2].strip()
        return Inspect(parts[0].strip(), parts[1].strip(), int(count) if count.isdigit() else -1)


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

    def post_headers(self, body: bytes, ts: int | None = None) -> dict[str, str]:
        """Signed headers for a POST. With no `ts`: the clock, never the same second twice (the api refuses a replay).
        An explicit `ts` (a skewed one) is used as given and does not move the next default second."""
        if ts is None:
            ts = max(int(time.time()), self._last_ts + 1)
            self._last_ts = ts
        return signed_headers(body, PROBE_KEY_ID, self.key, ts)

    def signed_post(self, path: str, body: bytes, ts: int | None = None) -> Reply:
        return self.http("POST", path, body, self.post_headers(body, ts))

    def signed_get(self, path: str, ts: int | None = None) -> Reply:
        """A machine-key read: the signature covers the request line `GET <path>` (the api's `signed_bytes`). A GET is
        not replay-guarded, so the default second is simply the clock."""
        ts = int(time.time()) if ts is None else ts
        h = signed_headers(f"GET {path}".encode(), PROBE_KEY_ID, self.key, ts)
        del h["content-type"]
        return self.http("GET", path, None, h)

    def owner_post(
        self,
        path: str,
        doc: dict[str, Any],
        step_up: str | None = None,
        *,
        key_pem: Path | None = None,
        claims: dict[str, str] | None = None,
    ) -> Reply:
        """A control call as the owner: a fresh Access JWT, and the TOTP step-up when asked for. `key_pem` signs with
        another key and `claims` overrides access fields (audience, owner_email), for the refusal checks."""
        access = json.loads((self.work / "api" / "config" / "api.json").read_text(encoding="utf-8"))["access"]
        access = {**access, **(claims or {})}
        token = owner_jwt(access, key_pem or self.work / "secrets" / "access_owner_key.pem", int(time.time()))
        headers = {"content-type": "application/json", "cf-access-jwt-assertion": token}
        if step_up is not None:
            headers["x-qd-step-up"] = step_up
        return self.http("POST", path, json.dumps(doc).encode("utf-8"), headers)

    def step_up_code(self, at: float | None = None) -> str:
        secret = (self.work / "secrets" / "qd_totp_secret").read_text(encoding="utf-8")
        return totp_code(secret, time.time() if at is None else at)

    def wrong_step_up_code(self) -> str:
        """A six-digit code valid for none of the steps the api accepts now (its window is one step either side)."""
        t = time.time()
        valid = {self.step_up_code(t + k * 30) for k in (-2, -1, 0, 1, 2)}
        return next(c for c in ("000000", "111111", "222222", "333333", "444444", "555555") if c not in valid)

    def root_kill(self) -> Any:
        return self.control_state().get("kill", {}).get("root", {}).get("state")

    def service_health(self, service: str) -> dict[str, Any]:
        """The entry for `service` in the api's GET /health (a signed read), or a ScenarioFailed."""
        r = self.signed_get("/health")
        doc = r.json() if r.status == 200 else None
        if not isinstance(doc, dict):
            raise ScenarioFailed(f"GET /health answered {r.status} {r.body[:200]}")
        for entry in doc.get("services", []):
            if isinstance(entry, dict) and entry.get("service") == service:
                return entry
        raise ScenarioFailed(f"GET /health lists no {service}")

    def control_state(self) -> dict[str, Any]:
        r = self.signed_get("/control/state")
        doc = r.json() if r.status == 200 else None
        if not isinstance(doc, dict):
            raise ScenarioFailed(f"GET /control/state answered {r.status} {r.body[:200]}")
        return doc

    def kill_seen(self) -> dict[str, Any]:
        """The root kill as a page shows it now, which is what a clear must name."""
        f = (self.control_state().get("kill_files") or {}).get("root") or {}
        check(isinstance(f.get("id"), str), f"the control state names no root kill file: {f}")
        return {"state": f.get("state"), "id": f["id"]}

    def api_python(self, code: str) -> str:
        r = self.compose("exec", "-T", "api", "python", "-I", "-c", code, check=False)
        return r.stdout.decode().strip()

    # Every spooled page file: the flat 0.2.0 spool and each channel folder (core v0.3.0), never a dot-folder.
    SPOOL_FILES = (
        "import pathlib; s = pathlib.Path('/data/alerts/spool');"
        " f = sorted((p for p in [*s.glob('*.json'), *s.glob('*/*.json')]"
        " if not p.parent.name.startswith('.')), key=lambda p: p.name);"
    )

    def spooled_pages(self) -> int:
        out = self.api_python(self.SPOOL_FILES + " print(len(f))")
        return int(out) if out.isdigit() else -1

    def newest_page(self) -> dict[str, Any]:
        """The newest spooled page (core names spool files by time_ns, so the last in name order)."""
        code = self.SPOOL_FILES + " print(f[-1].read_text() if f else '{}')"
        try:
            doc = json.loads(self.api_python(code) or "{}")
        except ValueError:
            return {}
        return doc if isinstance(doc, dict) else {}

    def journal_sizes(self) -> dict[str, int]:
        """Bytes in the api's two journals, read from the work folder (the api's /data) on this side."""
        out: dict[str, int] = {}
        for name in JOURNALS:
            try:
                out[name] = (self.work / "api" / name).stat().st_size
            except OSError:
                out[name] = -1
        return out

    def inspect(self, service: str) -> Inspect:
        cid = self.compose("ps", "-a", "-q", service).stdout.decode().strip()
        if not cid:
            return Inspect("absent", "", -1)
        fmt = "{{.State.Status}}|{{if .State.Health}}{{.State.Health.Status}}{{end}}|{{.RestartCount}}"
        r = subprocess.run(["docker", "inspect", "-f", fmt, cid], capture_output=True, check=False, timeout=30)
        return Inspect.parse(r.stdout.decode())

    def health_of(self, service: str) -> str:
        i = self.inspect(service)
        return f"{i.status} {i.health}".strip()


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


MD = "market-data"  # api.json registers it with stale_after_s 5 (the api's minimum), so silence turns STALE fast


def s05_market_data_down(st: Stack) -> list[str]:
    """market-data stops sending heartbeats: GET /health shows it down/STALE (never ok because nothing was heard), the
    api's health digest job spools a priority-4 page that counts it as not ok, and one new heartbeat brings it back to
    ok. (The api itself pages on STALE only through the digest job; market-data's own side is not built.)"""
    notes: list[str] = []
    r = st.signed_post("/ingest/health", health_doc(now(), MD))
    check(200 <= r.status < 300, f"a signed heartbeat answered {r.status} {r.body[:200]}")
    e = st.service_health(MD)
    check(e.get("status") == "ok" and e.get("code") is None, f"{MD} right after a heartbeat: {e}")
    notes.append(f"{MD} ok after a heartbeat")

    def stale() -> bool:
        e = st.service_health(MD)
        return e.get("status") == "down" and e.get("code") == "STALE"

    wait_for(f"{MD} STALE on /health", stale, 30)
    notes.append(f"{MD} down/STALE once silent")

    before = st.spooled_pages()
    d = st.compose("exec", "-T", "api", "python", "-I", "-m", "quantdesk_api", "digest", check=False)
    check(d.returncode == 0, f"the digest job exited {d.returncode}")
    after = st.spooled_pages()
    check(after == before + 1, f"the digest spooled {after - before} pages, expected 1 (spool {before} -> {after})")
    page = st.newest_page()
    check(page.get("priority") == 4, f"the digest page has priority {page.get('priority')}, not 4 (desk not ok)")
    # quantdesk-api jobs.run_digest (api #23): "Health digest <NY date>: <status>; <n> services, <k> not ok: <name>
    # <code>, ...", then core's scrubber. Since #23 the name and the lower-case code survive the scrubber whole (before
    # it, the page read "(market-(sym))"), so the page names market-data and says why: stale.
    msg = str(page.get("message", ""))
    check(
        re.search(r": down; 1 services, 1 not ok: market-data stale\b", msg) is not None and "(sym)" not in msg,
        f"the digest page does not name {MD} as the one service not ok, with its code: {msg[:200]}",
    )
    notes.append("digest job spooled one priority-4 page: down, 1 of 1 services not ok: market-data stale")

    r = st.signed_post("/ingest/health", health_doc(now(), MD))
    check(200 <= r.status < 300, f"the recovery heartbeat answered {r.status} {r.body[:200]}")
    e = st.service_health(MD)
    check(e.get("status") == "ok" and e.get("code") is None, f"{MD} after the recovery heartbeat: {e}")
    notes.append(f"{MD} ok again after one heartbeat")
    return notes


def s08_api_down(st: Stack) -> list[str]:
    """The api container stops mid-run and starts again: while it is down nothing answers; it is ready again within
    API_BACK_WITHIN_S; the database state (a service's last heartbeat, the audit head, the replay guard), its journals
    and its page spool are all as they were; and it takes new signed writes."""
    notes: list[str] = []
    body = health_doc(now(), MD)
    headers = st.post_headers(body)
    r = st.http("POST", "/ingest/health", body, headers)
    check(200 <= r.status < 300, f"a signed heartbeat answered {r.status} {r.body[:200]}")
    signed_at = int(headers["x-qd-timestamp"])
    beat = st.service_health(MD).get("reported_at")
    check(beat is not None, f"{MD} has no stored heartbeat before the stop")
    seq = st.control_state().get("audit_head", {}).get("seq")
    check(isinstance(seq, int) and seq > 0, f"the audit chain is empty before the stop (head {seq}): run s08 after s12")
    # One page of its own first, so "the spool is unchanged" compares a non-empty spool, never 0 with 0.
    r = st.signed_post("/internal/alerts", alert_doc(now(), f"fullstack-s08-{int(time.time())}"))
    check((r.json() or {}).get("status") == "spooled", f"s08's own page was not spooled: {r.body[:200]}")
    spool = st.spooled_pages()
    journals = st.journal_sizes()
    check(spool >= 1 and all(n > 0 for n in journals.values()), f"before: spool {spool}, journals {journals}")

    st.compose("stop", "api")
    try:
        r = st.http("GET", "/livez")
        check(r.status == 0, f"a stopped api answered {r.status}")
        api = st.inspect("api")
        check(api.status == "exited", f"the api is {api.status} after stop, not exited")
        notes.append("stopped: no answer")
    finally:
        st.compose("start", "api", check=False)
    t0 = time.monotonic()
    wait_for("/readyz 200 after the api started", lambda: st.http("GET", "/readyz").status == 200, API_BACK_WITHIN_S)
    notes.append(f"ready again in {time.monotonic() - t0:.0f} s (bound {API_BACK_WITHIN_S} s)")

    check(st.service_health(MD).get("reported_at") == beat, f"{MD}'s stored heartbeat changed across the restart")
    check(st.control_state().get("audit_head", {}).get("seq") == seq, "the audit head moved across the restart")
    check(st.spooled_pages() == spool, f"the page spool held {spool} pages before, {st.spooled_pages()} after")
    check(st.journal_sizes() == journals, f"journals {journals} before, {st.journal_sizes()} after")
    notes.append(f"DB heartbeat, audit head seq {seq}, spool {spool} and journals unchanged")

    age = int(time.time()) - signed_at
    check(age < REPLAY_WINDOW_S - 20, f"the restart took too long ({age} s) to tell the replay guard from the window")
    r = st.http("POST", "/ingest/health", body, headers)
    check(r.status == 401, f"a pre-restart signed request sent again answered {r.status}, not 401 (replay guard lost)")
    r = st.signed_post("/ingest/health", health_doc(now(), MD))
    check(200 <= r.status < 300, f"a new signed write after the restart answered {r.status} {r.body[:200]}")
    notes.append(f"replay of a pre-restart request 401 ({age} s old), new signed write accepted")
    notes.append(f"RestartCount {st.inspect('api').restart_count}")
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
        api = st.inspect("api")
        check(api.status == "running", f"the api is not running: {api}")
        check(
            api.restart_count == 0,
            f"the api was restarted by Docker {api.restart_count} time(s): a crash, not a refusal",
        )
        notes.append("api process still running, RestartCount 0")
    finally:
        st.compose("start", "postgres", check=False)
    wait_for("postgres healthy again", lambda: st.health_of("postgres") == "running healthy", 120, 3)
    wait_for("/readyz 200 again", lambda: st.http("GET", "/readyz").status == 200, 90)
    r = st.signed_post("/ingest/health", health_doc(now()))
    check(200 <= r.status < 300, f"a signed write after recovery answered {r.status} {r.body[:200]}")
    notes.append("recovered without a restart: readyz 200, signed write accepted")
    return notes


def s11_signed_clock_skew(st: Stack) -> list[str]:
    """A machine key whose clock is off: a signature stamped more than REPLAY_WINDOW_S from the api's clock either way
    is refused with the uniform 401 UNAUTHORIZED, on a read and on a write; one inside the window is accepted. (The
    api's half of s10's clock skew; execution's 2 s disarm is not built.)"""
    notes: list[str] = []
    t = int(time.time())
    for off in (-(REPLAY_WINDOW_S + 100), REPLAY_WINDOW_S + 100):
        r = st.signed_get("/health", ts=t + off)
        check(r.status == 401 and (r.json() or {}).get("error") == "UNAUTHORIZED", f"GET at {off:+d} s: {r.status}")
        r = st.signed_post("/ingest/health", health_doc(now(), MD), ts=t + off)
        check(r.status == 401 and (r.json() or {}).get("error") == "UNAUTHORIZED", f"POST at {off:+d} s: {r.status}")
    notes.append(f"read and write at +/-{REPLAY_WINDOW_S + 100} s: 401 UNAUTHORIZED")
    t = int(time.time())
    for off in (-(REPLAY_WINDOW_S - 100), REPLAY_WINDOW_S - 100):
        r = st.signed_get("/health", ts=t + off)
        check(r.status == 200, f"GET at {off:+d} s answered {r.status} {r.body[:200]}")
        r = st.signed_post("/ingest/health", health_doc(now(), MD), ts=t + off)
        check(200 <= r.status < 300, f"POST at {off:+d} s answered {r.status} {r.body[:200]}")
    notes.append(f"read and write at +/-{REPLAY_WINDOW_S - 100} s: accepted")
    return notes


def s12_kill3_with_stale_view(st: Stack) -> list[str]:
    """The owner's root kill at state 3 while market-data's view is stale: the api takes it (200), writes the kill
    file (GET /control/state shows root state 3) and records it in the audit chain (a new head); a machine key on the
    same route is refused (403 MACHINE_KEY_REFUSED). Then the owner clears it with the TOTP step-up and the state is
    empty again. (Execution's reaction to the kill is s10, not built.)"""
    notes: list[str] = []

    def stale() -> bool:
        e = st.service_health(MD)
        return e.get("status") == "down" and e.get("code") == "STALE"

    wait_for(f"{MD} STALE before the kill", stale, 30)
    kill = {"scope": "root", "state": 3, "reason_code": "FULLSTACK_TEST"}
    r = st.signed_post("/control/kill", json.dumps(kill).encode("utf-8"))
    check(r.status == 403 and (r.json() or {}).get("error") == "MACHINE_KEY_REFUSED", f"machine key: {r.status}")
    notes.append("machine key on /control/kill 403 MACHINE_KEY_REFUSED")

    seq0 = st.control_state().get("audit_head", {}).get("seq") or 0
    r = st.owner_post("/control/kill", kill)
    check(r.status == 200, f"the owner's kill 3 answered {r.status} {r.body[:300]}")
    body = r.json() or {}
    audit_entry = body.get("audit") or {}
    check((body.get("record") or {}).get("state") == 3, f"the kill record is not state 3: {body.get('record')}")
    check(isinstance(audit_entry.get("seq"), int) and audit_entry["seq"] > seq0, f"no new audit row: {body}")
    cs = st.control_state()
    check(cs.get("kill", {}).get("root", {}).get("state") == 3, f"control state after the kill: {cs.get('kill')}")
    check(cs.get("audit_head", {}).get("seq") == audit_entry["seq"], "the audit head is not the kill's row")
    check(stale(), f"{MD} was not stale when the kill was taken")
    notes.append(f"kill 3 accepted with {MD} STALE: root state 3, audit row {audit_entry['seq']}")

    # Refusals, each with the api's exact answer (quantdesk-api cfaccess.verify_owner, control._verify_step_up,
    # control.kill_clear), and the kill still at 3 after each. Three step-up failures stay under the lockout (5 in 10
    # minutes, 429 STEP_UP_LOCKED).
    unnamed = {"scope": "root", "reason_code": "FULLSTACK_TEST"}
    clear = {**unnamed, "seen": st.kill_seen()}  # as the console sends it: the kill its page showed
    other_key = st.work / "secrets" / "access_other_key.pem"
    subprocess.run(["openssl", "genrsa", "-out", str(other_key), "2048"], capture_output=True, check=True)
    refusals: list[tuple[str, Callable[[], Reply], int, str, str | None]] = [
        (
            "no step-up code",
            lambda: st.owner_post("/control/kill_clear", clear),
            403,
            "STEP_UP_REFUSED",
            "STEP_UP_MISSING",
        ),
        (
            "a wrong step-up code",
            lambda: st.owner_post("/control/kill_clear", clear, st.wrong_step_up_code()),
            403,
            "STEP_UP_REFUSED",
            "STEP_UP_INVALID",
        ),
        (
            "a JWT signed by another key",
            lambda: st.owner_post("/control/kill_clear", clear, st.step_up_code(), key_pem=other_key),
            401,
            "UNAUTHORIZED",
            None,
        ),
        (
            "a JWT for another audience",
            lambda: st.owner_post("/control/kill_clear", clear, st.step_up_code(), claims={"audience": "f" * 32}),
            401,
            "UNAUTHORIZED",
            None,
        ),
        (
            "a JWT for another email",
            lambda: st.owner_post(
                "/control/kill_clear", clear, st.step_up_code(), claims={"owner_email": "other@example.invalid"}
            ),
            403,
            "NOT_OWNER",
            None,
        ),
        (
            "no word of which kill was seen",  # a console from before that rule; the code is good and is not used up
            lambda: st.owner_post("/control/kill_clear", unnamed, st.step_up_code()),
            422,
            "KILL_NOT_NAMED",
            None,
        ),
    ]
    for what, call, status, error, code in refusals:
        r = call()
        b = r.json() or {}
        check(r.status == status and b.get("error") == error, f"kill_clear with {what}: {r.status} {r.body[:200]}")
        if code is not None:
            check(code in (b.get("codes") or []), f"kill_clear with {what}: codes {b.get('codes')}, not {code}")
        check(st.root_kill() == 3, f"the root kill is {st.root_kill()} after kill_clear with {what}, not 3")
    notes.append("kill_clear refused, kill still 3: " + ", ".join(f"{w} {s} {c or e}" for w, _, s, e, c in refusals))

    used = st.step_up_code()
    r = st.owner_post("/control/kill_clear", clear, used)
    check(r.status == 200, f"kill_clear with the step-up answered {r.status} {r.body[:300]}")
    cs = st.control_state()
    check(cs.get("kill", {}).get("root", {}).get("state") is None, f"root kill after clear: {cs.get('kill')}")
    check((cs.get("audit_head", {}).get("seq") or 0) > audit_entry["seq"], "the clear left no audit row")
    notes.append("cleared with the TOTP step-up: root state none, audited")

    r = st.owner_post("/control/kill", kill)
    check(r.status == 200 and st.root_kill() == 3, f"the second kill 3 answered {r.status} {r.body[:200]}")
    r = st.owner_post("/control/kill_clear", {**unnamed, "seen": st.kill_seen()}, used)
    b = r.json() or {}
    check(
        r.status == 403 and b.get("error") == "STEP_UP_REFUSED" and "STEP_UP_REUSED" in (b.get("codes") or []),
        f"kill_clear with a reused code: {r.status} {r.body[:200]}",
    )
    check(st.root_kill() == 3, f"the root kill is {st.root_kill()} after a reused code, not 3")
    notes.append("a reused step-up code 403 STEP_UP_REUSED, kill still 3")

    wait_for("the next TOTP step", lambda: st.step_up_code() != used, 40, 1)
    fresh = st.step_up_code()
    r = st.owner_post("/control/kill_clear", clear, fresh)  # the page still shows the first kill 3
    b = r.json() or {}
    check(
        r.status == 422 and b.get("error") == "KILL_CLEAR_REFUSED" and "KILL_CHANGED" in (b.get("codes") or []),
        f"kill_clear of a kill that is no longer the one there: {r.status} {r.body[:200]}",
    )
    check(st.root_kill() == 3, f"the root kill is {st.root_kill()} after a clear of the older one, not 3")
    notes.append("a clear that names the first kill 3 leaves the second: 422 KILL_CHANGED, kill still 3")

    r = st.owner_post("/control/kill_clear", {**unnamed, "seen": st.kill_seen()}, fresh)
    check(r.status == 200 and st.root_kill() is None, f"kill_clear with a fresh code: {r.status} {r.body[:200]}")
    notes.append("looked again, the same fresh code clears it")
    return notes


Scenario = Callable[[Stack], list[str]]


@dataclass(frozen=True)
class NotBuilt:
    """A row of the matrix this job cannot exercise yet, and what it needs."""

    why: str


NEEDS_EXECUTION = "needs the execution service and a fake broker image"

# The matrix, in run order (by number, except s08, which needs the audit rows s12 writes).
SCENARIOS: Sequence[tuple[str, Scenario | NotBuilt]] = (
    ("s00_stack_baseline", s00_stack_baseline),
    ("s01_scripted_trade", NotBuilt(NEEDS_EXECUTION)),
    ("s02_broker_429_burst", NotBuilt(NEEDS_EXECUTION)),
    ("s03_broker_timeout_on_send", NotBuilt(NEEDS_EXECUTION)),
    ("s04_trade_stream_down", NotBuilt(NEEDS_EXECUTION)),
    ("s05_market_data_down", s05_market_data_down),
    ("s06_market_data_403", NotBuilt("needs the market-data service and a fake data vendor")),
    ("s07_calendar_unreachable_at_start", NotBuilt("needs the market-data service (the calendar) and execution")),
    ("s09_postgres_down", s09_postgres_down),
    ("s10_kill_restart_clock_skew", NotBuilt("needs execution: a kill held across its restart, its 2 s skew disarm")),
    ("s11_signed_clock_skew", s11_signed_clock_skew),
    ("s12_kill3_with_stale_view", s12_kill3_with_stale_view),
    ("s08_api_down", s08_api_down),  # last: it checks the audit chain s12 wrote survives a stop and start
)

# How many rows of SCENARIOS are built. The job fails when fewer are: raise it with every row you build, never lower it.
BUILT_EXPECTED = 6


def built_count(scenarios: Sequence[tuple[str, Scenario | NotBuilt]]) -> int:
    return sum(not isinstance(fn, NotBuilt) for _, fn in scenarios)


@dataclass
class Result:
    name: str
    outcome: str  # PASS, FAIL or NOT BUILT
    detail: list[str] = field(default_factory=list)
    seconds: float = 0.0


def run_all(st: Stack, scenarios: Sequence[tuple[str, Scenario | NotBuilt]]) -> list[Result]:
    results: list[Result] = []
    for name, fn in scenarios:
        if isinstance(fn, NotBuilt):
            results.append(Result(name, "NOT BUILT", [fn.why]))
            print(f"NOT BUILT {name}: {fn.why}", flush=True)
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


def built_line(results: Sequence[Result], expected: int) -> str:
    built = sum(r.outcome != "NOT BUILT" for r in results)
    passed = sum(r.outcome == "PASS" for r in results)
    line = f"built {built} of {len(results)} (pinned at {expected}); {passed} passed, {built - passed} failed"
    if built < expected:
        line += f"; FAIL: fewer rows built than the pinned {expected}"
    return line


def summary(results: Sequence[Result], expected: int = BUILT_EXPECTED) -> str:
    lines = [
        f"**{built_line(results, expected)}**",
        "",
        "| scenario | result | seconds | detail |",
        "|---|---|---|---|",
    ]
    for r in results:
        detail = "; ".join(r.detail).replace("|", "/")
        lines.append(f"| {r.name} | {r.outcome} | {r.seconds:.0f} | {detail} |")
    return "\n".join(lines) + "\n"


def verdict(results: Sequence[Result], expected: int = BUILT_EXPECTED) -> int:
    """0 only when nothing built failed and at least `expected` rows are built."""
    failed = any(r.outcome == "FAIL" for r in results)
    built = sum(r.outcome != "NOT BUILT" for r in results)
    return 1 if failed or built < expected else 0


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) == 2 and args[0] == "jwks":  # run.sh: the JWKS for the run's throwaway owner key
        print(json.dumps(jwks_for_modulus(args[1])))
        return 0
    st = Stack(os.environ["QD_FULLSTACK_PROJECT"], Path(os.environ["QD_FULLSTACK_WORK"]))
    results = run_all(st, SCENARIOS)
    text = summary(results)
    out = os.environ.get("GITHUB_STEP_SUMMARY")
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write("### fullstack scenarios\n\n" + text)
    print(f"fullstack: {built_line(results, BUILT_EXPECTED)}", flush=True)
    return verdict(results)


if __name__ == "__main__":
    sys.exit(main())
