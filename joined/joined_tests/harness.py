"""The two real halves of automatic paper arming in one process.

    api side            quantdesk-api: the real app behind its in-process test client, its real database layer on
                        Postgres (alembic head; `JOIN_DB=sqlite` for a quick look), the real standing grant, decision reading, auto-arm, take report and
                        `/control/state`. Built by the api's own test world (`tests/conftest.py`, `test_standing.setup`).
    order-service side  quantdesk-execution with the gateway hooks: the real gateway, chain, journal, OMS and the
                        real `ApiClient` (real signing), on the repo's own broker double and clock (`doubles/rig.py`,
                        `unit/auto_arm_rig.py`). Wired as `runtime.build` wires it: arm_source = api.arm_record,
                        auto_state = at_hand = api.last_auto (the poll's own read), and report_disarm, report_take and
                        report_suspended each on a client of its own. `started()` once, as `serve` calls it. One
                        difference, as in that repo's own rig: a report that the service sends from a thread is
                        sent, and answered, before the poll ends. What the answer means is decided by the next
                        poll, as there.
    the host            In most tests the test plays it: it writes the decision file and the confirm file by the rules
                        of `bin/qd-auto-arm`, and asks with the order-service repo's real requester. In
                        `test_8_host.py` it is the real script (`host.py`).

Nothing between the halves is translated: the transport hands the order service's signed request to the api's test
client byte for byte (only the `x-qd-*` and content-type headers are kept, as the api's own joined test does) and
hands the api's status and body back. Faults (a lost request, a lost answer, a fixed status) are injected by name.

Clocks: the rig's clock is the order service's. The api's clock and the host's are that clock plus a skew (seconds;
positive: ahead of the order service). One shared clock is skew 0 for both.

Folders shared as on the host: the kill folder (the api's control dir is the gateway's kill root) and the decisions
folder (read by the api, the requester and the order service's chain).

What is watched all the time (`sample`): after every poll, and after every act of the owner or the host, whether each
side is armed and what the owner's switch says. A stretch in which they differ is a `span`, with its length. THE STATE
THAT MUST NEVER HAPPEN: the order service armed while the api or the owner's switch says off, for longer than one poll
plus one report (`never`): 2 s (`__main__.py`, the poll) + 5 s (`REPORT_S`), or the walk's own step + 5 s where a test
polls less often than the service does. Every test fails on it, whatever else it asserts (`conftest.py`).

THE BOUND IS WHAT IT WAS, 7 s. The order service now waits 5, 10, 30 and then 60 s between two sends of one report
(`chain.REPORT_WAITS_S`), but it learns of an `off` by READING the api at every poll: no report of its own is due in this
state, so none of the longer waits belongs in it. `REPORT_S` is therefore a number of this harness, not the source's: a
longer wait there never makes the rule looser here. The longer waits count only in the other direction, where the api
waits for a report (`report_due_s`, used by the tests that lose one).

THE ONE EXCEPTION: a standing yes withdrawn (`standing_revoke`) AFTER the api noted the take lets
that night run to its end. `withdrawn_after_take` says when it holds, from the api's own rows and the kill folder; such a
stretch is still recorded, as `WITHDRAWN`, and is no `never`.

A NAMED LIMIT is no exception to the rule. The rule counts it as a state that must never happen, and the one test whose
subject it is takes that one stretch off its account by name (`named_limit`, on the record as `named_limits`), after
asserting what must hold all the same. Beside each stands a STRICT expected failure for the limit alone: it fails with
`NamedLimit` and with nothing else, so a limit that is gone turns it red, and so does any other failure in it.

The lease store stands behind the source's own limit (`runtime.lease_store`) where the order service has it. Its limit is
real time, like the api client's, and is set to `REAL_S` for the same reason: a busy machine must not look like a lost database.
The quiet hours are INVENTED (`QUIET`) and lie over the session: which page would ring is kept beside it (`JoinedRig.rang`).
"""

from __future__ import annotations

import os
import dataclasses
import datetime as dt
import inspect
import itertools
import json
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
from pydantic import SecretStr
from quantdesk_core.clock import ET
from quantdesk_core.config import Environment
from quantdesk_core.safety import AccountPolicy, DisarmReason

from doubles.rig import Clock as RigClock
from quantdesk_execution import auto_arm, disarm_report, jobs, runtime
from quantdesk_execution.api_client import ApiClient
from quantdesk_execution.auto_arm import first_night, flat_view, requester
from quantdesk_execution.auto_arm import marker as marker_file
from quantdesk_execution.auto_arm import chain as chain_module
from quantdesk_execution.auto_arm import night as night_file
from tests.conftest import World
from tests.unit import test_standing as api_t
from tests.unit.test_d032 import _on as api_new_app
from unit import auto_arm_rig as xs_rig
from unit.test_d032_env import LAB, PAPER_NUMBER

REF = "live-main"  # the order-service rig's one label (doubles/rig.py:246, auto_arm_rig.py:59); the api is given it
DAY = dt.date(2026, 12, 1)  # a Tuesday, a full session
HALF_DAY = dt.date(2026, 12, 24)  # a Thursday, closes 13:00 New York in both repos' test calendars
HOLIDAY = dt.date(2026, 12, 25)  # closed in both repos' test calendars
DECISION_SCHEMA = "quantdesk-infra/arm-decision@1"  # `bin/qd-arm-decide`
CONFIRM_SCHEMA = "quantdesk-infra/arm-confirm@1"
LOCK = {"1": True, "0": False}[os.environ["JOIN_LOCK"]]  # is the score lock in these versions? said by who starts the run
ITEMS = ("session_today", "previous_reconcile_ok", *(("last_score_ok",) if LOCK else ()), "no_reconcile_block", "no_latch", "no_kill", "no_off_file",
         "not_suspended", "pager_passed_today", "gateway_ready", "reconcile_clean", "bot_running",
         "arm_window_check_passed", "pipeline_check_passed", "account_flat", "no_working_order", "figures_match",
         "images_approved", "deploy_lock_free", "disk_ok", "clock_ok")  # the twenty of `bin/qd-arm-decide`, typed here
CONFIRM_LAST = dt.time(9, 58, 30)  # bin/qd-auto-arm: the last look that may confirm
REPORT_S = 5.0  # the bound's one report: the first wait before a report is sent again; see above, never the longer ones
POLL_S = 2.0  # quantdesk_execution/__main__.py: the serving process polls every 2 s
REAL_S = 60.0  # the api client's limit for one call is REAL time (3 s): a busy machine must not look like a lost answer
XS_ONLY, SWITCH_OFF, API_ONLY, WITHDRAWN = (
    "order service armed, api not armed", "order service armed, the owner's switch off", "api armed, order service not",
    "allowed: the yes withdrawn after the noted take, the night runs on",
)  # fmt: skip


QUIET = "09:00-17:00 America/New_York"  # invented quiet hours, over the whole session: the pages of a night fall in them
SYMBOLS = [c * 3 for c in "ABCDEFGH"] + ["".join(x) for x in itertools.permutations("ABCDEFGH", 3)]  # one for each probe
SEND_THREADS = (chain_module.THREAD, disarm_report.THREAD)


class NamedLimit(AssertionError):
    """A named limit is still there. Raised only by the strict expected failure that stands for it."""


class Hold:
    """One request kept back on its way: `before` the api reads it, or after the api answered it. The thread that sent
    it stands at `park` until the test lets it go."""

    def __init__(self, *, before: bool, outlasts: bool = True) -> None:
        self.outlasts = outlasts  # the report's thread waits for it past the poll; False: its client gives up at once
        self.before, self.let_go, self.there = before, threading.Event(), threading.Event()
        self.thread: threading.Thread | None = None
        self.sender: threading.Thread | None = None  # the report's own thread, when the send is to outlast the poll

    def park(self, sender: threading.Thread | None) -> None:
        """`sender`: the report's own thread, waiting for this one (the api client makes each call on a thread)."""
        self.thread, self.sender = threading.current_thread(), sender
        self.there.set()
        if not self.let_go.wait(5 * REAL_S):
            raise AssertionError("HARNESS: a held request was never let go")

    def release(self) -> None:
        """Let it go, and wait until its threads have ended: its answer is then as late as it will be."""
        assert self.thread is not None, "HARNESS: nothing was held"
        self.let_go.set()
        for t in (self.thread, self.sender):
            if t is not None:
                t.join(REAL_S)
                assert not t.is_alive(), "HARNESS: the held send never ended"


class LinkedClock:
    """A clock `skew` seconds ahead of `base` (the order service's). Shaped like the api's test clock."""

    def __init__(self, base: RigClock, skew: float = 0.0) -> None:
        self.base, self.skew = base, dt.timedelta(seconds=skew)

    @property
    def t(self) -> dt.datetime:
        return (self.base.t + self.skew).astimezone(dt.UTC)

    @t.setter
    def t(self, value: dt.datetime) -> None:
        self.base.t = (value - self.skew).astimezone(ET)

    def __call__(self) -> dt.datetime:
        return self.t

    def advance(self, seconds: float) -> None:
        self.base.t += dt.timedelta(seconds=seconds)

    @property
    def ts(self) -> int:
        return int(self.t.timestamp())


class JoinedRig(xs_rig.AutoRig):
    """The order service's own `AutoRig`, with the folders it shares with the api (and with the host), the real
    `ApiClient` where the rig has doubles, and the chain wired as `runtime.build` wires it. Everything else is the
    rig's."""

    gate: ApiClient | None = None  # the polls' client
    gate_take: ApiClient | None = None  # the three reports, each on a client of its own (`runtime.build`)
    gate_disarm: ApiClient | None = None
    gate_suspended: ApiClient | None = None
    on_threads: bool = False  # the reports of the take and of a disarm leave as in the service, on threads of their own

    def __init__(self, tmp: Path, *, clock: RigClock, control: Path, decisions: Path, data: Path | None = None) -> None:
        self._shared_control, self._shared_clock, self._shared_data = control, clock, data
        self.decisions = decisions
        self.auto = {}  # the rig's double of the api's `auto`: never read
        self.take_reports = []
        self.rang: list[tuple[str, bool]] = []  # each page, and whether it would ring in the quiet hours
        self.quiet: Any = None
        self.holds: list[Hold] = []
        self.sending: dict[str, threading.Thread] = {}  # by path: the thread that sent the newest report there
        super().__init__(tmp, now=clock.t)

    def build(self, job: bool = False) -> None:
        self.control = self._shared_control
        if self._shared_data is not None:
            self.data = self._shared_data
        if self.clock is not self._shared_clock:  # `Rig.__init__` made its own: every part is built on the shared one
            self._swap_clock()
        super(xs_rig.AutoRig, self).build(job)  # the gateway, without `AutoRig`'s own chain
        self._as_in_the_service()
        wiring: dict[str, Any] = {
            "data_dir": self.data,
            "trades_dir": self.data / "trades",
            "decisions_dir": self.decisions,
            "kill_root": self.control,
            "engines": self.engines,
            "account_ref": REF,
            "latches": self.gw.latches,
            "now": self.clock,
            "auto_state": self._last_auto,
            "at_hand": self._last_auto,
            "report_take": self._api_take,
            "report_suspended": self._api_suspended,
            "page": self.page,
            "log": self._log,
            "serving": not job,
            "spawn": chain_module.send_thread if self.on_threads else self._inside_the_poll,
        }
        takes = set(inspect.signature(auto_arm.Chain.__init__).parameters) - {"self", "wired"}
        assert takes == set(wiring), f"HARNESS: the chain is built with other parts now: {takes ^ set(wiring)}"
        self.chain = auto_arm.Chain(**wiring)
        self.gw.auto = self.chain  # `runtime.build` hands it to the gateway's constructor
        self.gw.disarm_told.spawn = disarm_report.send_thread if self.on_threads else self._inside_the_poll
        self.flat = flat_view.Writer(self.gw, self.data, self._log)
        if self._shared_data is not None:  # `serve`'s trade stream says it is connected (`__main__.py`: on_state)
            self.gw.on_stream_state(True)

    def _as_in_the_service(self) -> None:
        """What `runtime.build` puts around the lease store and the pages, where this order service has it."""
        if hasattr(runtime, "lease_store"):
            self.lease.store = runtime.lease_store(self.lease_store, limit_s=REAL_S)
        if hasattr(runtime, "QuietPages"):
            from quantdesk_execution.quiet import QuietHours

            self.quiet = runtime.QuietPages(QuietHours.parse(QUIET), self.clock)
            self.quiet.on = True  # what `install` leaves behind once both channels carry the rule; there are none here
            self.gw.rings_now, self.quiet.may_hold = self.quiet.rings_now, self.gw.may_hold

    def page(self, code: str) -> None:
        super().page(code)
        if self.quiet is not None:
            self.rang.append((code, self.quiet.danger(code)))
            self.quiet.suffix(code)  # as `runtime.Pages.page`: the rule remembers what it marked

    @staticmethod
    def _inside_the_poll(run: Callable[[], None]) -> None:
        run()

    def use_threads(self) -> None:
        """From here on, and in every later process: the source's own `send_thread` for both reports."""
        self.on_threads = True
        self.chain.spawn, self.gw.disarm_told.spawn = chain_module.send_thread, disarm_report.send_thread

    def _swap_clock(self) -> None:
        old, new = self.clock, self._shared_clock
        self.clock = new
        for part in (self.b, self.quotes, self.lease_store):
            for name, value in list(vars(part).items()):
                if value is old:
                    setattr(part, name, new)

    def _arm_source(self) -> Any:
        if self.arm_down:
            raise ConnectionError("api unreachable")
        return self.gate.arm_record(REF) if self.gate is not None else None

    def _report(self, rec: Any) -> Any:
        self.disarm_reports.append(dict(rec))
        self.sending["/ingest/disarm"] = threading.current_thread()
        return self.gate_disarm.report_disarm(rec) if self.gate_disarm is not None else (None, ())

    def _last_auto(self) -> object:
        return self.gate.last_auto() if self.gate is not None else None

    def _api_take(self, doc: Any) -> object:
        self.take_reports.append(dict(doc))
        self.sending["/ingest/arm_taken"] = threading.current_thread()
        return self.gate_take.report_take(doc) if self.gate_take is not None else (None, ())

    def _api_suspended(self, doc: Any) -> object:
        return self.gate_suspended.report_suspended(doc) if self.gate_suspended is not None else (None, ())

    def reports_done(self) -> None:
        """The marker's report leaves on a thread of its own: wait for its answer, so nothing overlaps the test."""
        flying = self.chain.switch._flying if self.chain.switch is not None else None
        assert flying is None or flying.done.wait(REAL_S), "HARNESS: the marker's report never ended"
        # a send on its own thread is over before the poll's end is looked at, but for one that a test holds
        end = time.monotonic() + REAL_S
        while any(t.name in SEND_THREADS and t.is_alive() and not self._held(t) for t in threading.enumerate()):
            assert time.monotonic() < end, "HARNESS: a report's send never ended"
            time.sleep(0.002)

    def _held(self, t: threading.Thread) -> bool:
        """A send that is to outlast the poll. One whose client gives up first is waited for: it ends by itself."""
        return any(h.sender is t and h.there.is_set() and not h.let_go.is_set() for h in self.holds)


def eve_of(day: dt.date) -> dt.datetime:
    """10:00 New York on the weekday before `day`: the owner's daytime call."""
    d = day - dt.timedelta(days=1)
    while d.weekday() >= 5:
        d -= dt.timedelta(days=1)
    return dt.datetime.combine(d, dt.time(10, 0), tzinfo=ET)


class Joined:
    def __init__(
        self,
        world: World,
        tmp: Path,
        *,
        day: dt.date = DAY,
        api_skew: float = 0.0,
        host_skew: float | None = None,
        srv: Path | None = None,
    ) -> None:
        """`srv`: the host's data folder (`QD_ROOT`), when the real host script runs too: the kill folder, the
        decisions and the order service's data are then its `control`, `auto-arm/decisions` and `execution`."""
        self.tmp, self.day, self.srv = tmp, day, srv
        self.polls, self.in_poll = 0, False
        self.samples = 0
        self.spans: list[dict[str, Any]] = []  # every stretch in which the two sides differed
        self._open_spans: dict[str, dict[str, Any]] = {}
        self._last_sample: dt.datetime | None = None
        self._kill_at_take: tuple[str, tuple[Any, ...]] | None = None  # the arming held, and the kill folder then
        self.trips: list[dict[str, Any]] = []  # never-states that a test of the rule itself made on purpose
        self.limits: list[dict[str, Any]] = []  # never-states that are a named limit, by its name
        self.wire: list[dict[str, Any]] = []  # every request the order service or the requester sent, and its answer
        self.faults: list[Callable[[str, httpx.Request], Any]] = []
        self.notes: dict[str, Any] = {}  # what a test wants on its record beside the checkpoints
        self.log: list[dict[str, Any]] = []  # the checkpoints of this test (`see`)
        self.asks: list[Any] = []
        self.sha = "0" * 64
        self._probe = 0
        eve = eve_of(day)

        # ---- the api, on a clock linked to the order service's --------------------------------------------------
        self.xs_clock = RigClock(eve)
        self.api_clock = LinkedClock(self.xs_clock, api_skew)
        self.host_clock = LinkedClock(self.xs_clock, api_skew if host_skew is None else host_skew)
        if srv is not None:
            object.__setattr__(world.runtime, "control_dir", srv / "control")
        self.w = api_t.setup(dataclasses.replace(world, clock=self.api_clock), "paper", REF)  # type: ignore[arg-type]
        if srv is not None:
            (srv / "auto-arm" / "decisions").mkdir(parents=True, exist_ok=True)
            object.__setattr__(self.w.runtime, "decisions_dir", srv / "auto-arm" / "decisions")
        self.xs_clock.t = eve  # (`setup` put the clock on its own fixed eve)
        api_t.touch(self.w, eve - dt.timedelta(days=1))  # the kill folder last changed the day before the grant
        self.decisions = self.w.runtime.decisions_dir
        self.state_dir = tmp / "host-state"  # the requester's own folder (`QD_AUTO_ARM_STATE`)
        self.state_dir.mkdir()

        # ---- the order service: its rig, as `auto_arm_rig.rig` builds it, on the shared folders -----------------
        r = JoinedRig(tmp / "x", clock=self.xs_clock, control=self.w.runtime.control_dir, decisions=self.decisions,
                      data=srv / "execution" if srv is not None else None)  # fmt: skip
        self.r = r
        r.b.account_number = PAPER_NUMBER
        r.policy = AccountPolicy(
            env=Environment("paper"), account_ref=REF, account_number=PAPER_NUMBER, deny=frozenset({LAB})
        )
        self._gates()
        r.build()
        r.verify_pager()
        r.chain.started()  # `serve` calls it once, under the process lock
        r.beat()
        self.poll()
        self.poll()
        r.pages.clear()
        self.job = self.client("auto-arm", self.host_clock)  # the requester's own key (`QD_AUTO_ARM_KEY_ID`)
        api_t.market(self.w)

    def _gates(self) -> None:
        """The order-service process's four api clients: the polls', and one for each report."""
        for name in ("gate", "gate_take", "gate_disarm", "gate_suspended"):
            setattr(self.r, name, self.client("gateway-1", self.xs_clock))

    # ---- the wire ----------------------------------------------------------------------------------------------
    def client(self, key_id: str, clock: Callable[[], dt.datetime]) -> ApiClient:
        def go(q: httpx.Request) -> httpx.Response:
            entry: dict[str, Any] = {"key": key_id, "method": q.method, "path": q.url.path,
                                     "poll": self.polls if self.in_poll else None,
                                     "xs_time": self.xs_clock.t.astimezone(ET).strftime("%H:%M:%S")}  # fmt: skip
            if q.method == "POST":
                try:
                    entry["sent"] = json.loads(q.content)
                except ValueError:
                    entry["sent"] = None
            self.wire.append(entry)
            lose_answer, held = False, None
            for fault in list(self.faults):
                out = fault(key_id, q)
                if out == "lose_answer":
                    lose_answer = True
                elif isinstance(out, Hold):
                    held = out
                    entry["fault"] = "held_back" if out.before else "answer_held"
                    self.r.holds.append(out)
                    if out.before:
                        out.park(self._waiting_for(out, q.url.path))
                elif isinstance(out, Exception):
                    entry["fault"] = type(out).__name__
                    raise out
                elif isinstance(out, httpx.Response):
                    entry["fault"], entry["status"] = "fixed_answer", out.status_code
                    return out
            keep = {k: v for k, v in q.headers.items() if k.startswith("x-qd") or k == "content-type"}
            a = self.w.client.request(q.method, q.url.path, content=q.content, headers=keep)
            entry["status"] = a.status_code
            if q.method == "POST" or a.status_code != 200:
                try:
                    entry["answer"] = a.json()
                except ValueError:
                    entry["answer"] = None
            if held is not None and not held.before:
                held.park(self._waiting_for(held, q.url.path))
            if lose_answer:
                entry["fault"] = "answer_lost"
                raise httpx.ReadTimeout("the answer was lost")
            return httpx.Response(a.status_code, content=a.content)

        return ApiClient(
            "http://api",
            key_id,
            SecretStr(self.w.keys[key_id]),
            transport=httpx.MockTransport(go),
            clock=lambda: clock().timestamp(),
            total_s=REAL_S,
        )

    def _waiting_for(self, hold: Hold, path: str) -> threading.Thread | None:
        return self.r.sending.get(path) if hold.outlasts else None

    def posts(self, path: str) -> list[dict[str, Any]]:
        return [e for e in self.wire if e["method"] == "POST" and e["path"] == path]

    # ---- time --------------------------------------------------------------------------------------------------
    # Every instant is on the session day `self.day`, never on the day a clock shows at the call (a test names its
    # instants while the clocks still stand on the eve).
    def xs_at(self, hh: int, mm: int, ss: int = 0) -> dt.datetime:
        return dt.datetime.combine(self.day, dt.time(hh, mm, ss), tzinfo=ET)

    def api_at(self, hh: int, mm: int, ss: int = 0) -> dt.datetime:
        """The order-service instant at which the API's clock reads hh:mm:ss New York today."""
        return dt.datetime.combine(self.day, dt.time(hh, mm, ss), tzinfo=ET) - self.api_clock.skew

    def host_at(self, hh: int, mm: int, ss: int = 0) -> dt.datetime:
        return dt.datetime.combine(self.day, dt.time(hh, mm, ss), tzinfo=ET) - self.host_clock.skew

    def jump(self, to: dt.datetime) -> None:
        """Move every clock to the order-service instant `to`, with no poll on the way."""
        assert to >= self.xs_clock.t, "time does not run backwards"
        self.xs_clock.t = to.astimezone(ET)

    def tick(self, s: float = 2.0) -> None:
        """`s` seconds pass; the engines beat and the gateway polls once (it polls every 2 s: __main__.py:34)."""
        xs_rig.later(self.r, s)
        self.r.beat()
        self.poll()

    def poll(self) -> None:
        """One poll of the serving process, as `__main__.serve` makes it; then both sides are looked at."""
        self.polls += 1
        self.in_poll = True
        try:
            self.r.gw.poll()
            self.r.reports_done()
        finally:
            self.in_poll = False
        if self.srv is not None:
            jobs.write_health(self.r.gw, self.r.data / "health.json", "joined")
            self.r.flat.write()
        self.sample()

    # ---- both sides, all the time -------------------------------------------------------------------------------
    def sample(self) -> None:
        """Each side as it is at this instant, and the spans in which they differ."""
        st = self.api_state()
        now, gw = self.xs_clock.t, self.r.gw
        xs, api = gw.armed(), st["arms"][0]["armed"] is True
        automatic = xs and gw.arming is not None and gw.arming.actor.startswith("auto.")
        off = automatic and api and st["auto"]["switch"]["state"] == "off"
        if automatic:
            issued = gw.arming.issued_at.isoformat()
            if self._kill_at_take is None or self._kill_at_take[0] != issued:
                self._kill_at_take = issued, self.kill_trace()
        allowed = off and self.withdrawn_after_take()
        gap = (now - self._last_sample).total_seconds() if self._last_sample is not None else 0.0
        self._last_sample = now
        self.samples += 1
        for kind, on in ((XS_ONLY, xs and not api), (SWITCH_OFF, off and not allowed), (API_ONLY, api and not xs),
                         (WITHDRAWN, allowed)):  # fmt: skip
            span = self._open_spans.get(kind)
            if span is None and on:
                self._open_spans[kind] = span = {"kind": kind, "from": now, "to": now, "gap": 0.0, "ended": False}
                self.spans.append(span)
            elif span is not None:
                span["to"], span["gap"] = now, max(span["gap"], gap)
                if not on:
                    span["ended"] = True
                    del self._open_spans[kind]

    def kill_trace(self) -> tuple[Any, ...]:
        """The kill folder as anybody can see it: its time of last change and what is in it."""
        d = self.r.control
        return d.stat().st_mtime_ns, tuple(sorted((p.name, p.read_text()) for p in d.iterdir() if p.is_file()))

    def withdrawn_after_take(self) -> bool:
        """THE EXCEPTION: the switch is off only because the owner withdrew the standing yes after the api noted the take
        of the very arming the order service holds. Not after a disarm, not after a kill set or cleared, at the api (its
        row) or on the host (the kill folder is not as it was at the take), and not for a withdrawal that came first."""
        held = self.r.gw.arming
        if held is None or self._kill_at_take is None or self._kill_at_take[1] != self.kill_trace():
            return False
        rows = self.rows("arm", "arm_taken", "standing_revoke", "disarm", "kill", "kill_clear")
        at = dt.datetime.fromisoformat
        arm = [r["seq"] for r in rows if r["action"] == "arm" and at(r["record"]["issued_at"]) == held.issued_at]
        noted = [r["seq"] for r in rows if r["action"] == "arm_taken" and r["arm_seq"] in arm and r["record"]["taken"] is True]
        if len(arm) != 1 or not noted or any(r["seq"] > arm[0] and r["action"] in ("disarm", "kill", "kill_clear") for r in rows):
            return False
        revoked = [r["seq"] for r in rows if r["action"] == "standing_revoke" and r["seq"] > arm[0]]
        return bool(revoked) and min(revoked) > noted[0]

    def tripped(self) -> list[dict[str, Any]]:
        """For a test of the rule itself: the never-states so far, taken off the test's account and put on its record."""
        out = self.never()
        self.trips += out
        self.spans = [x for x in self.spans if x["kind"] not in (XS_ONLY, SWITCH_OFF)]
        for kind in (XS_ONLY, SWITCH_OFF):
            self._open_spans.pop(kind, None)
        return out

    def named_limit(self, name: str, *, since: dt.datetime, at_most_s: float) -> list[dict[str, Any]]:
        """The one stretch that is the named limit `name`, taken off this test's account: the order service's own `armed`
        from the owner's act at `since` until its next good read, `at_most_s` at the longest, and over. Anything else
        that must never happen stays, and fails the test. Empty when the limit did not show."""
        mine = [x for x in self.never() if x["kind"] == XS_ONLY]
        for x in mine:
            assert x["from"] == since.strftime("%a %H:%M:%S") and x["ended"] and x["seconds"] <= at_most_s, (x, since, at_most_s)
        if mine:
            self.spans = [x for x in self.spans if x["kind"] != XS_ONLY]
            self.limits += [{"limit": name, **x} for x in mine]
        return mine

    @staticmethod
    def report_due_s(lost: int, waits: tuple[float, ...]) -> float:
        """How long the api may wait for a report whose first `lost` sends got no answer: the waits between them, and
        one poll for each send."""
        return sum(waits[min(k, len(waits) - 1)] for k in range(lost)) + (lost + 1) * POLL_S

    def lengths(self, *kinds: str) -> list[dict[str, Any]]:
        """The spans of `kinds` (all when none is named) that lasted longer than one poll plus one report."""
        out = []
        for x in self.spans:
            s = (x["to"] - x["from"]).total_seconds()
            if (not kinds or x["kind"] in kinds) and s > max(POLL_S, x["gap"]) + REPORT_S:
                out.append({"kind": x["kind"], "seconds": round(s, 1), "from": x["from"].strftime("%a %H:%M:%S"),
                            "to": x["to"].strftime("%a %H:%M:%S"), "ended": x["ended"]})  # fmt: skip
        return out

    def never(self) -> list[dict[str, Any]]:
        """The state that must never happen, when it did."""
        return self.lengths(XS_ONLY, SWITCH_OFF)

    def walk(self, to: dt.datetime, step: float = 10.0) -> None:
        """Walk to the order-service instant `to`, polling every `step` seconds and once on arrival."""
        assert to >= self.xs_clock.t, "time does not run backwards"
        while self.xs_clock.t < to:
            self.tick(min(step, (to - self.xs_clock.t).total_seconds()))

    def morning(self, hh: int = 9, mm: int = 40, ss: int = 0) -> None:
        """The session day at hh:mm:ss on the order service's clock: the pager check passed, two polls done (as the
        order service's own `next_night` does), and market-data's calendar served to the api for the day."""
        to = dt.datetime.combine(self.day, dt.time(hh, mm, ss), tzinfo=ET)
        self.jump(to)
        self.r.verify_pager()
        self.r.beat()
        self.poll()
        self.poll()
        self.r.pages.clear()
        api_t.market(self.w)

    def next_day(self, days: int = 1, hh: int = 9, mm: int = 40) -> None:
        self.day = self.day + dt.timedelta(days=days)
        self.morning(hh, mm)

    # ---- the owner ---------------------------------------------------------------------------------------------
    def grant(self, **over: Any) -> Any:
        r = api_t.grant(self.w, account_ref=REF, **over)
        if r.status_code == 200:
            self.sha = r.json()["record"]["figures_sha256"]
            self.figures = {k: r.json()["record"][k] for k in api_t.FIGURES}
        self.sample()
        return r

    def revoke(self) -> Any:
        """The owner's withdrawal: the signed-in owner, no code."""
        r = self.w.client.post("/control/standing_revoke", json={"account_ref": REF}, headers=self.w.owner())
        self.sample()
        return r

    def owner_disarm(self) -> Any:
        r = self.w.control("disarm", {"account_ref": REF})
        self.sample()
        return r

    def owner_arms(self) -> Any:
        """The owner's own arming by hand, to the close."""
        r = self.w.arm(account_ref=REF, env="paper", expires_at=self.xs_at(16, 0).isoformat())
        self.sample()
        return r

    def owner_kill(self) -> Any:
        r = self.w.control("kill", {"scope": "root", "state": 1})
        self.stamp_kill_folder()
        self.sample()
        return r

    def owner_kill_clear(self) -> Any:
        r = self.w.control("kill_clear", {"scope": "root", "reason_code": "DRILL_DONE"})
        self.stamp_kill_folder()
        return r

    def stamp_kill_folder(self) -> None:
        """A write in the kill folder stamps it with the machine's real time, which is no time of the test's: put it on
        the api's clock, as both repos' own tests do (`touch`). Called right after a write, before any poll."""
        api_t.touch(self.w, self.api_clock.t)

    # ---- the host (played by the test) -----------------------------------------------------------------------------
    def decide(self, **over: Any) -> dict[str, Any]:
        """Root's decision for the host clock's New York day, all green, in the flat shape of `bin/qd-arm-decide`. A key whose
        value is `...` is left out."""
        now = self.host_clock.t
        day = now.astimezone(ET).date()
        open_today = day.weekday() < 5 and day not in api_t.CLOSED
        doc: dict[str, Any] = {
            "schema": DECISION_SCHEMA,
            "ny_date": day.isoformat(),
            "account_ref": REF,  # the api refuses a decision without it, or with another account's
            "ts": now.isoformat(),
            "green": open_today,
            "red": [] if open_today else ["session_today"],
            "items": {**dict.fromkeys(ITEMS, True), **({} if open_today else {"session_today": "closed"})},
            "figures_sha256": self.sha,
            "session_kind": ("half" if day in api_t.HALF_DAYS else "full") if open_today else None,
            "session_close": api_t.close_of(day).isoformat() if open_today else None,
        }
        doc.update(over)
        doc = {k: v for k, v in doc.items() if v is not ...}
        name = doc.pop("_file", f"{day.isoformat()}.json")
        (self.decisions / name).write_text(json.dumps(doc), encoding="utf-8")
        return doc

    def request(self) -> Any:
        """The host's one request, sent by the order-service repo's real requester on the host's clock."""
        got = requester.request(self.job, REF, self.decisions, self.state_dir, self.host_clock.t)
        self.asks.append(got)
        self.sample()
        return got

    def ask_direct(self, **over: Any) -> Any:
        """`POST /control/auto_arm` signed with the requester's key, without the requester's own guards."""
        day = self.api_clock.t.astimezone(ET).date().isoformat()
        body = {"account_ref": REF, "ny_date": day, "figures_sha256": self.sha, **over}
        return self.w.post("/control/auto_arm", body, "auto-arm")

    def confirm(self, *, blind: bool = False, last: dt.time = CONFIRM_LAST, **over: Any) -> bool:
        """The host's confirm step, by the conditions of `bin/qd-auto-arm` (d10cd64): not after 09:58:30, the state
        read with the real requester, and only when the api says granted, the decision's own hash, attempted, not
        refused, armed and taken. False: nothing was written. `blind` writes it without asking the api (a host that
        does not follow the rule); `last` moves the last look (a host that is slow)."""
        now = self.host_clock.t
        ny = now.astimezone(ET)
        if not blind:
            if ny.time() > last:
                return False
            doc = requester.state(self.job, self.host_clock)
            night = (doc or {}).get("night") or {}
            if doc is None or doc["granted"] is not True or doc["grant_figures_sha256"] != self.sha:
                return False
            if (night.get("attempted"), night.get("refused"), night.get("armed"), night.get("taken")) != (True, False, True, True):
                return False
        out = {"schema": CONFIRM_SCHEMA, "ny_date": ny.date().isoformat(),
               "ts": now.strftime("%Y-%m-%dT%H:%M:%S+00:00"), "figures_sha256": self.sha, **over}  # fmt: skip
        (self.decisions / f"{ny.date().isoformat()}.confirm.json").write_text(json.dumps(out), encoding="utf-8")
        return True

    # ---- the order service ---------------------------------------------------------------------------------------
    def restart_xs(self) -> None:
        """A new order-service process on the same disk and broker: a new gateway, chain and api client."""
        self._gates()
        self.r.restart()
        self.r.chain.started()
        self.r.beat()
        self.sample()

    def restart_api(self) -> None:
        """A new api process over the same database, files and keys."""
        self.w = api_new_app(self.w, "paper", [REF])
        api_t.market(self.w)

    def fault(self) -> None:
        """A stop of the order service's own (the rig's stand-in for any fault: a clock skew disarm)."""
        self.r.gw.disarm(DisarmReason.CLOCK_SKEW)

    def enter(self, qty: int = 3) -> Any:
        """One entry intent from an engine, sized inside the grant's invented figures. A new symbol every time (a
        refused intent sent again is answered with its refusal)."""
        self._probe += 1
        symbol = SYMBOLS[self._probe - 1]
        self.r.beat()
        self.r.quotes.set(symbol, "9.99", "10.01")
        doc = self.r.intent(symbol=symbol, qty=qty, limit=10.0, stop=9.5, max_loss=5, reason=f"PROBE{self._probe}")
        res = self.r.submit(doc)
        return doc, res

    # ---- what each side says -------------------------------------------------------------------------------------
    def api_state(self) -> dict[str, Any]:
        r = self.w.get("/control/state", "console")
        assert r.status_code == 200, r.text
        out: dict[str, Any] = r.json()
        return out

    def rows(self, *actions: str) -> list[dict[str, Any]]:
        return [{"seq": r.seq, "action": r.action, "actor": r.actor, **api_t.payload(r)} for r in api_t.rows(self.w, *actions)]

    def see(self, label: str, *, probe: bool = False) -> dict[str, Any]:
        """One checkpoint: armed or not at the order service, what the api shows, whether they agree, and who would
        let an entry through. `probe` sends a real entry intent to the gateway (do it last: an accepted one trades)."""
        st = self.api_state()
        arm, auto = st["arms"][0], st["auto"]
        gw = self.r.gw
        n, m = night_file.read(self.r.data), marker_file.read(self.r.data)
        xs: dict[str, Any] = {
            "armed": gw.armed(),
            "holds": gw.arming.actor if gw.arming is not None else None,
            "arm_refused": list(gw.arm_refused),
            "disarmed": sorted(gw.disarmed),
            "night": n.status,
            "night_codes": list(n.codes),
            "confirmed": n.confirmed,
            "marker": (m.code or "unreadable") if m.present else None,
            "first_night": first_night.state(self.r.data),
        }
        if probe:
            doc, res = self.enter()
            xs["entry"] = {"status": res.status, "codes": list(res.codes)}
            if res.status == "accepted":
                xs["entry"]["qty"] = self.r.trade(doc).qty
        api = {
            "armed": arm["armed"],
            "actor": (arm["record"] or {}).get("actor"),
            "expires_at": (arm["record"] or {}).get("expires_at"),
            "granted": auto["granted"],
            "night": auto["night"],
            "outcome": auto["outcome"],
            "switch": auto["switch"]["state"],
            "kill": st["kill"]["root"]["state"],
        }
        agree = api["armed"] == xs["armed"]
        entry_ok = xs.get("entry", {}).get("status") == "accepted" if probe else None
        if agree:
            through = "order service" if entry_ok else "nobody" if probe else "not probed"
        elif xs["armed"]:
            through = "ORDER SERVICE (the api shows no arming)"
        else:
            through = "nobody (the api shows an arming the order service does not hold)"
        rec = {
            "label": label,
            "xs_time": self.xs_clock.t.astimezone(ET).strftime("%Y-%m-%d %H:%M:%S"),
            "api_time": self.api_clock.t.astimezone(ET).strftime("%H:%M:%S"),
            "xs": xs,
            "api": api,
            "agree": agree,
            "entry_through": through,
        }
        self.log.append(rec)
        return rec

    def summary(self) -> dict[str, Any]:
        posts = [e for e in self.wire if e["method"] == "POST"]
        return {
            "checkpoints": self.log,
            "polls": self.polls,
            "samples": self.samples,
            "never": self.never(),
            "tripped_on_purpose": self.trips,
            "named_limits": self.limits,
            "splits": self.lengths(),
            "notes": self.notes,
            "asks": [dataclasses.asdict(a) if dataclasses.is_dataclass(a) else a for a in self.asks],
            "posts": posts,
            "gets": {"n": sum(1 for e in self.wire if e["method"] == "GET"),
                     "not_200": [e for e in self.wire if e["method"] == "GET" and e.get("status") != 200]},  # fmt: skip
            "pages": list(self.r.pages),
            "rang": self.r.rang,
            "audit": [
                {k: v for k, v in row.items() if k in ("seq", "action", "actor", "codes", "ny_date")}
                for row in self.rows("standing_grant", "standing_revoke", "auto_attempt", "auto_refused", "arm",
                                     "arm_taken", "auto_withdrawn", "disarm", "kill", "kill_clear")
            ],  # fmt: skip
        }
