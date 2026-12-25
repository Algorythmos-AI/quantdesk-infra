"""Quiet hours of the host's pages, and the outside check for a dead server (docs/runbooks/quiet-hours.md).

In the owner's quiet hours a page goes out without sound on both channels, except danger: the order service is down
and a trade is open, or it cannot be told. A setting that is missing or cannot be read never quietens anything."""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import shutil
import subprocess
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
STUBS = ROOT / "tests" / "stubs"
KEY = "fake-ping-key-for-tests"
SLUG = "qd-trade-open"
PAGING = (
    f"QD_HC_PING_KEY={KEY}\nQD_TELEGRAM_BOT_TOKEN=4242:fake-token-for-tests-only_x\nQD_TELEGRAM_CHAT_ID=-1007\n"
    f"QD_PUSHOVER_APP_TOKEN={'a' * 30}\nQD_PUSHOVER_USER_KEY={'u' * 30}\n"
)
DATE = """#!/usr/bin/env bash
# Test double: the real date command, at the time in $STUB_CLOCK (epoch seconds).
if [[ "${STUB_NO_TIME:-}" == 1 ]]; then exit 1; fi
t=$(cat "$STUB_CLOCK")
/bin/date -d "@$t" "$@" 2>/dev/null || exec /bin/date -r "$t" "$@"
"""
NIGHT = "22:00-07:00 Europe/London"
SILENT, LOUD = "priority=-1 retry= expire=", "priority=2 retry=60 expire=3000"


def at(zone: str, local: str, fold: int = 0) -> int:
    return int(dt.datetime.fromisoformat(local).replace(tzinfo=ZoneInfo(zone), fold=fold).timestamp())


def iso(t: float) -> str:
    return dt.datetime.fromtimestamp(t, dt.UTC).isoformat()


class Host:
    def __init__(self, tmp: Path) -> None:
        self.tmp, self.srv = tmp, tmp / "srv"
        self.exec = self.srv / "execution"
        (self.exec / "journal").mkdir(parents=True)
        (self.srv / "owner").mkdir()
        (self.srv / "infra").mkdir()
        self.bin = tmp / "bin"
        self.bin.mkdir()
        for name, text in {"date": DATE, "sleep": "#!/usr/bin/env bash\nexit 0\n"}.items():
            (self.bin / name).write_text(text)
            (self.bin / name).chmod(0o755)
        self.pages = tmp / "pages"
        for s in ("", ".pushover", ".argv", ".hosts"):
            Path(f"{self.pages}{s}").write_text("")
        (tmp / "paging").write_text(PAGING)
        self.setting = self.srv / "owner" / "quiet-hours.env"
        self.now = at("Europe/London", "2026-12-28T23:30:00")
        self.env: dict[str, str] = {}
        self.out = ""

    @property
    def now(self) -> int:
        return int((self.tmp / "clock").read_text())

    @now.setter
    def now(self, t: int) -> None:
        (self.tmp / "clock").write_text(str(t))

    def quiet(self, value: str = NIGHT) -> None:
        self.setting.write_text(f"QD_QUIET_HOURS={value}\n")

    def alive(self, age: int = 2) -> None:
        (self.exec / "health.json").write_text(json.dumps({"schema": "quantdesk/health@1", "ts": iso(self.now - age)}))

    def view(self, positions: Any = 0, working: Any = 0, age: int = 2, **over: Any) -> None:
        t = iso(self.now - age)
        doc = {"schema": "quantdesk-execution/flat-view@1", "ts": t, "as_of": t}
        doc = {**doc, "positions": positions, "working_orders": working, **over}
        (self.exec / "flat-view.json").write_text(json.dumps(doc))

    def journal(self, *rows: tuple[str, int]) -> None:
        """Rows of (schema, seconds ago), each with the time field of its contract: an intent has `created_at`, the
        others `ts`. The first line of every journal is an old control record: older than any view here."""
        lines = [{"schema": "quantdesk/control@1", "ts": iso(self.now - 900_000)}]
        for s, ago in rows:
            lines.append({"schema": f"quantdesk/{s}@1", "created_at" if s == "intent" else "ts": iso(self.now - ago)})
        (self.exec / "journal" / "execution.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines))

    def life(self, holder: str) -> None:
        """The lease file beside health.json: a new process writes a new holder (jobs.py, `write_health`)."""
        (self.exec / "health-lease.json").write_text(
            json.dumps({"ts": iso(self.now), "status": "ok", "holder": holder, "token": 1})
        )

    def health(self, broker: str = "ok", pager: str = "ok", age: int = 0, code: str = "PAGE_LOST") -> None:
        """health.json as the order service writes it (gateway.py, health_doc), three of its checks."""
        t = iso(self.now - age)
        codes = {"broker_view": "BROKER_VIEW_STALE", "pager": code}
        now = {"journal": "ok", "broker_view": broker, "pager": pager}
        checks = [
            {"name": n, "status": s, "code": None if s == "ok" else codes[n], "observed_at": t} for n, s in now.items()
        ]
        doc = {"schema": "quantdesk/health@1", "service": "execution", "status": "degraded", "checks": checks, "ts": t}
        (self.exec / "health.json").write_text(json.dumps(doc))

    def lost(self, ago: int) -> None:
        """The order service noted that a page of priority 5 went out on no channel (gateway.py, `_page_lost`)."""
        t = dt.datetime.fromtimestamp(self.now - ago, dt.UTC)
        doc = {"code": "PAGE_LOST", "ny_date": "2026-12-28", "lost_at": t.strftime("%Y-%m-%dT%H:%M:%S.254101+00:00")}
        (self.exec / "page-lost.json").write_text(json.dumps(doc))

    def sent(self, ago: int, via: str = "sent") -> None:
        """The pager's own memory of a page a channel took, or only spooled (core, alerts.py, `_latch`)."""
        (self.exec / "alerts").mkdir(exist_ok=True)
        latch = {"firing": True, "since": iso(self.now - ago), "via": via}
        (self.exec / "alerts" / "state.json").write_text(json.dumps({"telegram|broker_view_stale:d@1": latch}))

    def flat(self) -> None:
        self.view()
        self.journal(("order_event", 7200))

    def run(self, *cmd: str) -> int:
        r = subprocess.run(
            ["bash", *cmd],
            capture_output=True,
            text=True,
            timeout=60,
            env={
                "PATH": f"{self.bin}:{STUBS}:{os.environ['PATH']}",
                "QD_TEST_PATHS": "1",
                "QD_ROOT": str(self.srv),
                "QD_RUN": str(self.tmp / "run"),
                "QD_PAGING": str(self.tmp / "paging"),
                "STUB_PAGES": str(self.pages),
                "STUB_CLOCK": str(self.tmp / "clock"),
                **self.env,
            },
        )
        self.out = r.stdout + r.stderr
        return r.returncode

    def lib(self, script: str) -> int:
        return self.run("-c", f'set -euo pipefail; . "{ROOT}/bin/qd-lib.sh"; {script}')

    def watch(self, seconds: int = 0) -> list[str]:
        """One run of qd-trade-watch, `seconds` later; the words it sent the outside check."""
        self.now += seconds
        before = len(self.words())
        assert self.run(str(ROOT / "bin" / "qd-trade-watch")) == 0, self.out
        return self.words()[before:]

    def words(self) -> list[str]:
        got = re.findall(rf"hc-ping\.com/{KEY}/{SLUG}(/[a-z]+)?\"", self.pages.read_text())
        return [w.lstrip("/") or "done" for w in got]

    @property
    def telegram(self) -> list[str]:
        return [p for p in self.pages.read_text().splitlines() if p.startswith("QuantDesk ")]

    @property
    def pushover(self) -> list[str]:
        return Path(f"{self.pages}.pushover").read_text().splitlines()

    def rang(self) -> bool:
        """The one page of priority 5, on both channels: did it make a sound? Both must agree."""
        (tg,), (po,) = self.telegram, self.pushover
        assert (tg.endswith("silent=false"), po.endswith(LOUD)) in ((True, True), (False, False)), (tg, po)
        assert po.endswith((LOUD, SILENT))
        return po.endswith(LOUD)


@pytest.fixture
def h(tmp_path: Path) -> Host:
    return Host(tmp_path)


# ---- the hours


@pytest.mark.parametrize(
    ("value", "zone", "local", "fold", "quiet"),
    [
        (NIGHT, "Europe/London", "2026-12-28T21:59:59", 0, False),
        (NIGHT, "Europe/London", "2026-12-28T22:00:00", 0, True),
        (NIGHT, "Europe/London", "2026-12-29T00:00:00", 0, True),
        (NIGHT, "Europe/London", "2026-12-29T06:59:59", 0, True),
        (NIGHT, "Europe/London", "2026-12-29T07:00:00", 0, False),
        # hours that do not pass midnight
        ("01:00-06:30 Europe/London", "Europe/London", "2026-12-29T00:59:59", 0, False),
        ("01:00-06:30 Europe/London", "Europe/London", "2026-12-29T01:00:00", 0, True),
        ("01:00-06:30 Europe/London", "Europe/London", "2026-12-29T06:29:59", 0, True),
        ("01:00-06:30 Europe/London", "Europe/London", "2026-12-29T06:30:00", 0, False),
        # the night the clocks go forward: both edges hold in local time; a start in the lost hour begins after it
        (NIGHT, "Europe/London", "2027-03-27T21:59:59", 0, False),
        (NIGHT, "Europe/London", "2027-03-27T22:00:00", 0, True),
        (NIGHT, "Europe/London", "2027-03-28T06:59:59", 0, True),
        (NIGHT, "Europe/London", "2027-03-28T07:00:00", 0, False),
        ("01:30-07:00 Europe/London", "Europe/London", "2027-03-28T00:59:59", 0, False),
        ("01:30-07:00 Europe/London", "Europe/London", "2027-03-28T02:00:00", 0, True),
        # the night they go back: the repeated hour is quiet both times
        (NIGHT, "Europe/London", "2026-10-24T21:59:59", 0, False),
        (NIGHT, "Europe/London", "2026-10-24T22:00:00", 0, True),
        (NIGHT, "Europe/London", "2026-10-25T01:30:00", 0, True),
        (NIGHT, "Europe/London", "2026-10-25T01:30:00", 1, True),
        (NIGHT, "Europe/London", "2026-10-25T06:59:59", 0, True),
        (NIGHT, "Europe/London", "2026-10-25T07:00:00", 0, False),
        # another zone, on its own two days
        ("22:00-07:00 America/New_York", "America/New_York", "2027-03-14T06:59:59", 0, True),
        ("22:00-07:00 America/New_York", "America/New_York", "2027-03-14T07:00:00", 0, False),
        ("22:00-07:00 America/New_York", "America/New_York", "2026-11-01T06:59:59", 0, True),
        ("22:00-07:00 America/New_York", "America/New_York", "2026-11-01T07:00:00", 0, False),
    ],
)
def test_the_hours_hold_at_both_edges_in_the_owners_own_time(
    h: Host, value: str, zone: str, local: str, fold: int, quiet: bool
) -> None:
    h.quiet(value)
    h.now = at(zone, local, fold)
    assert h.lib("qd_page t b 5") == 0, h.out
    assert h.rang() is not quiet


@pytest.mark.parametrize(
    "text",
    [
        None,
        "",
        "QD_QUIET_HOURS=\n",
        "QD_QUIET_HOURS=22:00-07:00\n",
        "QD_QUIET_HOURS=22:00-07:00 Europe/Nowhere\n",
        "QD_QUIET_HOURS=22:00-07:00 ../../etc/passwd\n",
        "QD_QUIET_HOURS=22:00-24:00 Europe/London\n",
        "QD_QUIET_HOURS=22-07 Europe/London\n",
        "QD_QUIET_HOURS=22:00-22:00 Europe/London\n",
        "QD_QUIET_HOURS=22:00-07:00 Europe/London\r\n",
        'QD_QUIET_HOURS="22:00-07:00 Europe/London"\n',
        "#QD_QUIET_HOURS=22:00-07:00 Europe/London\n",
        f"QD_QUIET_HOURS={NIGHT}\nQD_QUIET_HOURS={NIGHT}\n",
    ],
)
def test_a_setting_that_is_missing_or_cannot_be_read_rings(h: Host, text: str | None) -> None:
    if text is not None:
        h.setting.write_bytes(text.encode())
    assert h.lib("qd_page t b 5") == 0 and h.rang(), h.out


# The apps' own table of good and bad settings (quantdesk-api, tests/unit/test_quiet_pages.py at 1c4a928): one rule on
# all sides, so a line that quietens the host quietens the apps, and one that does not, does not. Its two entries that
# only an environment can hold (no value at all, and a value that ends with a line end) are the tests above.
USABLE = [
    "22:00-07:00 Europe/Berlin",
    "21:00-09:00 Europe/Berlin",  # twelve hours, over midnight
    "08:00-20:00 Europe/Berlin",  # and inside one day
    "00:00-12:00 Europe/Berlin",
    "22:00-07:00 America/New_York",
    "22:00-07:00 America/Argentina/Buenos_Aires",
    "22:00-07:00 America/Port-au-Prince",
    "22:00-07:00 Etc/UTC",
]
NOT_USABLE = [
    "",
    "22-07 Europe/Berlin",
    "22:00-07:00",
    "22:00-07:00 ",
    " 22:00-07:00 Europe/Berlin",
    "22:00-07:00  Europe/Berlin",
    "24:00-07:00 Europe/Berlin",
    "22:60-07:00 Europe/Berlin",
    "22:00-07:00 Europe/Nowhere",
    "22:00-07:00 Europe",
    "22:00-07:00 ../Berlin",
    "22:00-22:00 Europe/Berlin",
    "22:00-07:00 UTC",  # a zone that is no Area/City
    "22:00-07:00 EST",
    "22:00-07:00 Factory",
    "22:00-07:00 Europe/",
    "22:00-07:00 /Berlin",
    "07:00-22:00 Europe/Berlin",  # start and end swapped: the day, not the night
    "21:00-09:01 Europe/Berlin",  # longer than twelve hours
    "08:00-20:01 Europe/Berlin",
    "\u0662\u0662:00-07:00 Europe/Berlin",
]


@pytest.mark.parametrize("value", USABLE)
def test_a_setting_the_apps_take_is_one_here_too(h: Host, value: str) -> None:
    h.quiet(value)
    assert h.lib("qd_quiet_text") == 0 and h.out.strip() in ("set; now: quiet", "set; now: with sound")


@pytest.mark.parametrize("lang", ["C", "en_US.UTF-8"])
@pytest.mark.parametrize("value", NOT_USABLE)
def test_a_setting_the_apps_do_not_take_rings_here_too_and_the_status_says_it(h: Host, value: str, lang: str) -> None:
    h.env["LC_ALL"] = lang
    h.quiet(value)
    assert h.lib("qd_quiet_text; qd_page t b 5") == 0 and h.rang(), h.out
    assert h.out.splitlines()[0] == "NOT USABLE: every page of the host rings"


def test_a_setting_that_is_a_link_or_a_clock_that_cannot_be_read_rings(h: Host, tmp_path: Path) -> None:
    h.quiet()
    h.env["STUB_NO_TIME"] = "1"
    assert h.lib("qd_page t b 5") == 0 and h.rang(), h.out
    h.env.clear()
    for f in (h.pages, Path(f"{h.pages}.pushover")):
        f.write_text("")
    h.setting.rename(tmp_path / "elsewhere")
    h.setting.symlink_to(tmp_path / "elsewhere")
    assert h.lib("qd_page t b 5") == 0 and h.rang(), h.out


@pytest.mark.parametrize(("prio", "word"), [(5, "URGENT"), (4, "ALERT"), (3, "NOTICE"), (2, "INFO")])
def test_in_the_quiet_hours_every_priority_is_sent_and_none_sounds(h: Host, prio: int, word: str) -> None:
    """Sent as before, on the same channels and under the same word: only the sound is gone."""
    h.quiet()
    assert h.lib(f'qd_page t b {prio}; echo "$QD_PAGE_SENT"') == 0 and "yes" in h.out
    (tg,) = h.telegram
    assert tg.startswith(f"QuantDesk {word}: t | b |") and tg.endswith("silent=true")
    assert h.pushover == ([f"QuantDesk {word}: t | b | {SILENT}"] if prio >= 4 else [])


def test_a_page_with_retries_and_the_notice_of_a_failed_channel_are_quiet_too(h: Host) -> None:
    h.quiet()
    h.env["STUB_PO_ANSWER"] = '{"status":0}'
    assert h.lib("qd_page_sure t b 5") == 0
    assert len(h.pushover) == 3 and all(p.endswith(SILENT) for p in h.pushover)
    assert len(h.telegram) == 2 and all(p.endswith("silent=true") for p in h.telegram)


@pytest.mark.parametrize(
    ("text", "local", "want"),
    [
        (None, "2026-12-28T23:30:00", "none: every page rings"),
        ("QD_QUIET_HOURS=nonsense\n", "2026-12-28T23:30:00", "NOT USABLE: every page of the host rings"),
        (f"QD_QUIET_HOURS={NIGHT}\n", "2026-12-28T23:30:00", "set; now: quiet"),
        (f"QD_QUIET_HOURS={NIGHT}\n", "2026-12-28T12:00:00", "set; now: with sound"),
    ],
)
def test_the_status_tells_a_setting_that_is_not_understood_from_a_loud_hour(
    h: Host, text: str | None, local: str, want: str
) -> None:
    """By day a wrong line and a right one page alike, so the owner needs the word; never the hours or the zone."""
    if text is not None:
        h.setting.write_text(text)
    h.now = at("Europe/London", local)
    assert h.lib("qd_quiet_text") == 0 and h.out.strip() == want
    assert 'echo "quiet hours  $(qd_quiet_text)"' in (ROOT / "bin" / "qd-status").read_text()


# ---- danger


def test_a_flat_view_with_a_second_document_in_it_is_not_known(h: Host) -> None:
    h.flat()
    assert h.lib("qd_trade_state") == 0 and h.out.strip() == "flat"
    f = h.exec / "flat-view.json"
    f.write_text(f.read_text() * 2)
    assert h.lib("qd_trade_state") == 0 and h.out.strip() == "unknown"


def test_a_life_sign_with_a_second_document_in_it_is_none(h: Host) -> None:
    h.alive()
    assert h.lib("qd_life_age") == 0 and h.out.strip() == "2"
    f = h.exec / "health.json"
    f.write_text(f.read_text() * 2)
    assert h.lib("qd_life_age || true") == 0 and h.out.strip() == ""


# the numbers the owner is told in monitoring/healthchecks.md: when each way of dying is heard
def test_a_silent_order_service_is_paged_by_the_host_within_330_seconds_and_the_checks_clock_stops_being_fed(
    h: Host,
) -> None:
    h.view(positions=1)
    h.alive(0)
    assert h.watch() == ["done", "start"]
    fed, paged = 0, None
    for t in range(30, 361, 30):
        if h.watch(30) == ["start"]:
            fed = t
        if h.telegram and paged is None:
            paged = t
    assert fed == 60 and paged == 300, "the last 'started' 60 s after the last life sign: the check rings 300 s later"


def test_an_order_service_that_dies_between_an_entry_and_the_next_look_starts_the_clock(h: Host) -> None:
    h.flat()
    h.alive(0)
    assert h.watch() == ["done"]
    h.journal(("order_event", 0))  # journalled, sent, dead before it wrote another life sign or view
    assert h.watch(30) == ["start"]
    assert h.watch(300) == [] and len(h.telegram) == 1


def _nothing(h: Host) -> None:
    pass


def _position(h: Host) -> None:
    h.view(positions=1)


def _order(h: Host) -> None:
    h.view(working=1)


def _old_position(h: Host) -> None:
    h.view(positions=1, age=86_400)


def _no_view(h: Host) -> None:
    (h.exec / "flat-view.json").unlink()


def _torn_view(h: Host) -> None:
    (h.exec / "flat-view.json").write_text('{"schema": "quantdesk-exec')


def _text_view(h: Host) -> None:
    h.view(positions="0")


def _other_view(h: Host) -> None:
    h.view(schema="quantdesk-execution/flat-view@2")


def _future_view(h: Host) -> None:
    h.view(age=-6)


def _timeless_view(h: Host) -> None:
    h.view(as_of=None)


def _no_journal(h: Host) -> None:
    (h.exec / "journal" / "execution.jsonl").unlink()


def _empty_journal(h: Host) -> None:
    (h.exec / "journal" / "execution.jsonl").write_text("")


def _torn_journal(h: Host) -> None:
    with (h.exec / "journal" / "execution.jsonl").open("a") as f:
        f.write('{"schema": "quantdesk/order_ev')


def _order_since(h: Host) -> None:
    h.view(age=400)
    h.journal(("order_event", 399))


def _order_just_before(h: Host) -> None:
    """The orders are read just before the positions: a send at that moment is in neither."""
    h.view(age=400)
    h.journal(("order_event", 429))


def _order_without_a_time(h: Host) -> None:
    with (h.exec / "journal" / "execution.jsonl").open("a") as f:
        f.write('{"schema": "quantdesk/order_event@1"}\n')


def _only_new_lines(h: Host) -> None:
    """The last lines read are all later than the view: what stands before them was not looked at."""
    h.view(age=4000)
    h.journal(("order_event", 3990), *[("control", 3000)] * 200)


def _new_journal(h: Host) -> None:
    """A journal made new after the view: what was sent since the view stood in the old one."""
    h.view(age=4000)
    rows = [{"schema": "quantdesk/control@1", "ts": iso(h.now - 3000)}] * 3
    (h.exec / "journal" / "execution.jsonl").write_text("".join(json.dumps(x) + "\n" for x in rows))


def _cut_journal(h: Host) -> None:
    """One line, later than the view: 199 others are not needed to know nothing about before."""
    h.view(age=4000)
    line = {"schema": "quantdesk/control@1", "ts": iso(h.now - 3969)}
    (h.exec / "journal" / "execution.jsonl").write_text(json.dumps(line) + "\n")


UNSAFE: tuple[Callable[[Host], None], ...] = (
    _position,
    _order,
    _old_position,
    _no_view,
    _torn_view,
    _text_view,
    _other_view,
    _future_view,
)
UNSAFE += (
    _timeless_view,
    _no_journal,
    _empty_journal,
    _torn_journal,
    _order_since,
    _order_just_before,
    _only_new_lines,
)
UNSAFE += (_order_without_a_time, _new_journal, _cut_journal)


def _flat_for_days(h: Host) -> None:
    """The order service wrote nothing for two days, and its journal shows no order since: still flat."""
    h.view(age=172_800)
    h.journal(("order_event", 180_000), ("control", 100), ("intent", 90))


def _journal_from_the_views_own_time(h: Host) -> None:
    """The first line read is as old as the limit: nothing before it can have been missed."""
    h.view(age=4000)
    line = {"schema": "quantdesk/control@1", "ts": iso(h.now - 4030)}
    (h.exec / "journal" / "execution.jsonl").write_text(json.dumps(line) + "\n")


def _order_long_before(h: Host) -> None:
    h.view(age=400)
    h.journal(("order_event", 431))


@pytest.mark.parametrize("change", UNSAFE)
def test_the_order_service_down_with_a_trade_open_or_not_known_rings(h: Host, change: Callable[[Host], None]) -> None:
    h.quiet()
    h.flat()
    change(h)
    assert h.lib("QD_PAGE_DANGER=order-service-down qd_page_sure t b 5") == 0 and h.rang(), h.out


@pytest.mark.parametrize("change", [_nothing, _flat_for_days, _order_long_before, _journal_from_the_views_own_time])
def test_the_order_service_down_while_flat_does_not_ring(h: Host, change: Callable[[Host], None]) -> None:
    h.quiet()
    h.flat()
    change(h)
    assert h.lib("QD_PAGE_DANGER=order-service-down qd_page_sure t b 5") == 0 and not h.rang(), h.out


def test_any_other_page_is_quiet_even_with_a_trade_open(h: Host) -> None:
    h.quiet()
    _position(h)
    assert h.lib("qd_page t b 5") == 0 and not h.rang()


def test_the_word_from_the_callers_environment_is_ignored(h: Host) -> None:
    h.quiet()
    _position(h)
    h.env["QD_PAGE_DANGER"] = "order-service-down"
    assert h.lib("qd_page t b 5") == 0 and not h.rang()


@pytest.mark.parametrize("unit", ["qd-execution-eod-reconcile.service", "qd-options-clone-session.service"])
def test_a_failed_job_is_told_quietly_and_loudly_outside_the_hours(h: Host, unit: str) -> None:
    h.quiet()
    _position(h)
    assert h.run(str(ROOT / "bin" / "qd-alert"), unit) == 0 and not h.rang()
    for f in (h.pages, Path(f"{h.pages}.pushover")):
        f.write_text("")
    h.now = at("Europe/London", "2026-12-29T12:00:00")
    assert h.run(str(ROOT / "bin" / "qd-alert"), "x" + unit) == 0
    assert h.telegram[0].endswith("silent=false")


def test_every_page_that_the_order_service_is_down_says_so_to_the_pager() -> None:
    """qd-deploy, qd-rollback and a run that stopped part-way: the pages that name an app as down carry the word."""
    deploy, rollback, lib = (ROOT / "bin" / f for f in ("qd-deploy", "qd-rollback", "qd-lib.sh"))
    word = 'QD_PAGE_DANGER="$(qd_down_word "$app")" qd_page_sure "'
    for f, titles in {
        deploy: ("$app is down: deploy and rollback both failed", "first deploy of $app failed"),
        rollback: ("$app is down: rollback failed",),
    }.items():
        for t in titles:
            assert word + t in f.read_text(), t
    assert 'QD_PAGE_DANGER="$(qd_down_word "$_qd_app")" qd_page "$_qd_app: ' in lib.read_text()


@pytest.mark.parametrize(("app", "word"), [("execution", "order-service-down"), ("api", "no"), ("console", "no")])
def test_only_the_order_service_down_can_be_danger(h: Host, app: str, word: str) -> None:
    assert h.lib(f"qd_down_word {app}") == 0 and h.out.strip() == word


# ---- the outside check


def test_started_again_and_again_while_a_trade_is_open_and_done_once_flat(h: Host) -> None:
    h.alive()
    h.flat()
    assert h.watch() == ["done"]
    assert h.watch(30) == [], "flat: once is enough"
    h.now += 30
    h.alive()
    _position(h)
    assert h.watch() == ["start"]
    for _ in range(3):
        h.now += 30
        h.alive()
        assert h.watch() == ["start"], "at least every minute"
    h.flat()
    assert h.watch() == ["done"]
    assert not h.telegram and not h.pushover


def test_flat_is_said_again_once_an_hour(h: Host) -> None:
    h.alive()
    h.flat()
    assert h.watch() == ["done"]
    h.now += 3599
    assert h.watch() == []
    assert h.watch(1) == ["done"]


def test_an_order_that_may_fill_counts_as_a_trade_and_so_does_not_knowing(h: Host) -> None:
    h.alive()
    h.flat()
    _order(h)
    assert h.watch()[-1] == "start"
    h.now += 30
    h.alive()
    _no_view(h)
    assert h.watch() == ["start"]


@pytest.mark.parametrize(("age", "said"), [(60, ["start"]), (61, [])])
def test_a_dead_order_service_with_a_trade_open_is_silence(h: Host, age: int, said: list[str]) -> None:
    h.flat()
    _position(h)
    h.alive()
    h.watch()
    h.alive(age - 30)
    assert h.watch(30) == said


def test_a_dead_order_service_while_flat_rings_nobody(h: Host) -> None:
    h.alive()
    h.flat()
    h.watch()
    for _ in range(20):
        assert "start" not in h.watch(600)
    assert not h.telegram and not h.pushover


def test_flat_as_its_last_word_ends_the_watch_even_when_the_service_died_right_after(h: Host) -> None:
    h.alive()
    h.flat()
    _position(h)
    h.watch()
    h.now += 200
    h.flat()
    assert h.watch() == ["done"], "the last thing it wrote is flat: the outside check must not ring"


def test_a_service_that_died_before_its_new_trade_was_seen_starts_the_clock_once(h: Host) -> None:
    """Flat at the last look, then an order went out and the service died within the same half minute."""
    h.alive()
    h.flat()
    assert h.watch() == ["done"]
    h.journal(("order_event", -10))
    assert h.watch(100) == ["start"]
    assert h.watch(30) == [] and h.watch(30) == [], "never again: the silence is the signal"


def test_after_a_gap_the_check_is_first_brought_back_or_it_would_never_ring_again(h: Host) -> None:
    """healthchecks.io: a start does not bring a check back that is down, and one that is down never rings again."""
    h.flat()
    _position(h)
    h.alive()
    assert h.watch() == ["done", "start"], "nothing on record: a new host, or the first run"
    h.now += 150
    h.alive()
    assert h.watch() == ["start"]
    h.now += 151
    h.alive()
    assert h.watch() == ["done", "start"]


def test_a_ping_that_did_not_arrive_is_not_counted(h: Host) -> None:
    h.alive()
    h.flat()
    h.env["STUB_CURL_EXIT"] = "22"
    assert h.watch() == ["done"] and h.watch(30) == ["done"]
    h.env.clear()
    assert h.watch(30) == ["done"] and h.watch(30) == []
    h.journal(("order_event", -10))
    h.env["STUB_CURL_EXIT"] = "22"
    assert h.watch(100) == ["start"]
    h.env.clear()
    assert h.watch(30) == ["start"] and h.watch(30) == []


@pytest.mark.parametrize(("age", "pages"), [(299, 0), (300, 1)])
def test_the_host_rings_itself_after_five_minutes_without_a_life_sign(h: Host, age: int, pages: int) -> None:
    h.quiet()
    h.flat()
    _position(h)
    h.alive(age)
    h.watch()
    assert len(h.telegram) == len(h.pushover) == pages
    if pages:
        assert h.rang() and "order service is down" in h.telegram[0]
        h.watch(30)
        assert len(h.pushover) == 1, "once an hour: Pushover repeats it by itself until it is acknowledged"
        h.alive()
        h.watch(30)
        h.alive(300)
        h.watch(30)
        assert len(h.pushover) == 2, "it came back and went again: a new page"


def test_a_missing_health_file_with_a_trade_open_rings_and_one_while_flat_does_not(h: Host) -> None:
    h.quiet()
    h.flat()
    h.watch()
    assert not h.telegram
    _position(h)
    h.watch(30)
    assert h.rang()


def _torn(h: Host) -> None:
    (h.exec / "health.json").write_text("{")


def _no_sign(h: Host) -> None:
    (h.exec / "health.json").unlink(missing_ok=True)


def _ahead(h: Host) -> None:
    h.alive(-60)


@pytest.mark.parametrize("bad", [_torn, _no_sign, _ahead])
def test_one_look_without_a_readable_life_sign_pages_nobody_and_the_second_does(
    h: Host, bad: Callable[[Host], None]
) -> None:
    """A clock step, or a look at the wrong moment: the order service lived 30 seconds before."""
    _started(h)
    for _ in range(2):
        h.now += 30
        bad(h)
        assert h.watch() == [] and not h.telegram and not h.pushover
        h.now += 30
        h.health()
        assert h.watch() == ["start"], "seen alive in between: the next bad look is a first one again"
    for looks in (0, 1):
        h.now += 30
        bad(h)
        assert h.watch() == [] and len(h.telegram) == looks
    assert h.rang() and "missing or cannot be read" in h.telegram[0] and "5 minutes" not in h.telegram[0]


def test_a_look_long_ago_is_not_the_look_before(h: Host) -> None:
    _started(h)
    h.now += 30
    _no_sign(h)
    h.watch()
    h.watch(7200)
    assert not h.telegram, "the server was off in between"
    h.watch(30)
    assert h.rang()


def test_when_the_first_look_cannot_be_written_down_the_page_does_not_wait(h: Host) -> None:
    _started(h)
    (h.srv / "trade-watch" / "blank.tmp").mkdir()
    h.now += 30
    _no_sign(h)
    h.watch()
    assert h.rang()


# ---- an order service that lives and cannot speak: it sees no broker, and its alarms do not leave. Measured on the
# real order service with a trade open and its proxy dead (gone, or answering 503): `broker_view` turns after 9 to 10 s,
# the page about it is raised after 30 s, and `pager` turns when that page was lost, after 90 s. `pager` then stays
# turned for the day, whatever comes back. When the proxy dies after the broker's page was sent, `pager` turns only when
# the next urgent page is lost: that one is raised when the trade stream was down for 5 minutes, and lost a minute later


def _speechless(h: Host, minutes: float, **kw: Any) -> list[tuple[int, list[str]]]:
    """The watch twice a minute with the order service alive; per look, its words when there were any."""
    out = []
    for i in range(int(minutes * 2)):
        h.now += 30
        h.health("degraded", **kw)
        if w := h.watch():
            out.append(((i + 1) * 30, w))
    return out


def _started(h: Host) -> None:
    h.quiet()
    h.flat()
    _position(h)
    h.health()
    assert h.watch() == ["done", "start"]


def test_a_dead_proxy_with_a_trade_open_rings_from_the_host_after_five_minutes_and_starts_no_more(h: Host) -> None:
    _started(h)
    h.env["STUB_PROXY"] = "000"
    assert _speechless(h, 5) == [] and not h.telegram, "no 'started' from the first look on"
    assert _speechless(h, 0.5) == [] and h.rang() and "cannot be heard" in h.telegram[0]
    _speechless(h, 3)
    assert len(h.pushover) == 1, "once an hour: Pushover repeats it by itself"


def test_a_proxy_that_answers_and_lets_nothing_out_is_heard_from_the_lost_page(h: Host) -> None:
    """The proxy still answers the host. The page of second 30 is lost at second 90: five minutes from when it was
    raised, not from when the loss was seen."""
    _started(h)
    assert _speechless(h, 1) == [(30, ["start"]), (60, ["start"])]
    h.now += 30
    h.lost(0)
    h.health("degraded", "degraded")
    assert h.watch() == []
    for t in range(120, 301, 30):
        h.now += 30
        h.lost(0 if t % 60 else 30)  # each later page that is lost moves the time in the file
        h.health("degraded", "degraded")
        assert h.watch() == [] and not h.telegram, t
    assert _speechless(h, 0.5, pager="degraded") == [] and h.rang()


def test_a_broker_outage_alone_never_rings_from_the_host(h: Host) -> None:
    _started(h)
    assert [w for _, w in _speechless(h, 10)] == [["start"]] * 20
    assert not h.telegram and not h.pushover


@pytest.mark.parametrize("after", ["the loss was yesterday's pages", "a page went out since"])
def test_a_broker_outage_with_the_pager_still_marked_from_an_earlier_loss_does_not_ring(h: Host, after: str) -> None:
    """`pager` stays turned for the rest of the day, though the alarms leave again."""
    _started(h)
    h.lost(600)
    if after == "a page went out since":
        h.health("degraded")
        h.watch(30)
        h.lost(0)
        h.now += 30
        h.sent(10)
    assert [w for _, w in _speechless(h, 10, pager="degraded")] == [["start"]] * 20 and not h.telegram


def test_a_page_that_only_waits_in_the_spool_did_not_go_out(h: Host) -> None:
    _started(h)
    _speechless(h, 1)
    h.lost(0)
    h.sent(-1, via="spooled")
    assert _speechless(h, 6, pager="degraded") == [] and h.rang()


def test_the_pager_alone_never_rings_from_the_host(h: Host) -> None:
    _started(h)
    h.lost(0)
    h.env["STUB_PROXY"] = "000"
    for _ in range(14):
        h.now += 30
        h.health("ok", "degraded")
        assert h.watch() == ["start"]
    assert not h.telegram and not Path(f"{h.pages}.proxy").exists(), "the way out is not even looked at"


def test_no_pager_at_all_and_no_broker_cannot_speak(h: Host) -> None:
    _started(h)
    for _ in range(11):
        h.now += 30
        h.health("degraded", "degraded", code="PAGER_UNAVAILABLE")
        assert h.watch() == []
    assert h.rang()


def test_both_back_again_and_the_check_is_fed_again(h: Host) -> None:
    _started(h)
    h.env["STUB_PROXY"] = "000"
    assert _speechless(h, 5) == []
    h.env.clear()
    h.now += 30
    h.health("ok", "degraded")
    assert h.watch() == ["done", "start"], "the check may be down by now: brought back first"
    h.env["STUB_PROXY"] = "000"
    assert _speechless(h, 5) == [] and not h.telegram, "a new five minutes"
    _speechless(h, 0.5)
    assert h.rang()
    h.env.clear()
    h.now += 30
    h.health()
    h.watch()
    h.env["STUB_PROXY"] = "000"
    _speechless(h, 5.5)
    assert len(h.pushover) == 2, "it came back and went again: a new page"


def test_an_order_service_that_cannot_speak_while_flat_rings_nobody(h: Host) -> None:
    h.flat()
    h.env["STUB_PROXY"] = "000"
    h.lost(0)
    for _ in range(14):
        h.now += 30
        h.view()
        h.health("degraded", "degraded")
        assert "start" not in h.watch()
    assert not h.telegram and not h.pushover


def test_five_minutes_without_a_word_count_through_a_missing_life_sign(h: Host) -> None:
    _started(h)
    h.env["STUB_PROXY"] = "000"
    _speechless(h, 2)
    for _ in range(6):
        assert h.watch(30) == [] and not h.telegram
    h.watch(30)
    assert h.rang(), "silent for 210 s, without a word for 300 s"


def test_after_a_gap_in_the_watch_the_five_minutes_start_again(h: Host) -> None:
    _started(h)
    h.env["STUB_PROXY"] = "000"
    _speechless(h, 1)
    h.now += 7200
    assert _speechless(h, 5) == [] and not h.telegram
    _speechless(h, 1)
    assert h.rang()


def test_the_look_at_the_way_out_is_one_short_request_of_the_hosts_own(h: Host) -> None:
    _started(h)
    _speechless(h, 0.5)
    (look,) = Path(f"{h.pages}.proxy").read_text().splitlines()
    assert "--max-time 5 " in look and look.split()[-1] == "https://hc-ping.com/" and KEY not in look


# ---- an order service that starts again and again: each life long enough for one life sign


@pytest.mark.parametrize(("every", "rings"), [(60, 180), (90, 270), (180, 540), (270, 810)])
def test_a_restart_loop_with_a_life_sign_in_each_life_rings_at_the_third_start(h: Host, every: int, rings: int) -> None:
    _started(h)
    h.life("execution.c0.1.aaaaaa")
    h.watch()
    first = None
    for t in range(30, rings + 61, 30):
        h.now += 30
        k = t // every
        h.health(age=t - k * every)
        h.life(f"execution.c0.1.{k:06x}" if k else "execution.c0.1.aaaaaa")
        words = h.watch()
        if h.telegram and first is None:
            first = t
        assert first is None or words == [], "no 'started' for a loop"
    assert first == rings and h.rang() and "again and again" in h.telegram[0]


def test_a_deploy_that_failed_and_came_back_is_no_loop(h: Host) -> None:
    _started(h)
    for k in ("a", "b", "c"):  # the old one, the new one that failed, the old image again
        h.life(f"execution.{k}")
        for _ in range(4):
            h.now += 30
            h.health()
            assert "start" in h.watch()
    assert not h.telegram


def test_three_starts_over_a_longer_time_are_no_loop(h: Host) -> None:
    _started(h)
    for k in range(6):
        h.life(f"execution.{k}")
        for _ in range(12):
            h.now += 30
            h.health()
            h.watch()
    assert not h.telegram


def test_a_loop_that_ended_is_fed_again(h: Host) -> None:
    _started(h)
    for k in range(5):
        h.life(f"execution.{k}")
        h.now += 60
        h.health()
        h.watch()
    assert h.rang()
    seen = []
    for _ in range(24):
        h.now += 30
        h.health()
        seen.append(h.watch())
    assert seen[-1] == ["start"] and ["done", "start"] in seen


def test_the_page_is_tried_again_until_a_channel_takes_it(h: Host) -> None:
    h.flat()
    _position(h)
    h.alive(300)
    h.env.update(STUB_CURL_EXIT="28", STUB_CURL_ANSWER="x", STUB_PO_ANSWER='{"status":0}')
    h.watch()
    tries = len(h.pushover)
    h.env.clear()
    h.watch(30)
    assert len(h.pushover) == tries + 1 and h.pushover[-1].endswith(LOUD)
    h.watch(30)
    assert len(h.pushover) == tries + 1


def test_the_watch_only_reads_the_order_services_folder(h: Host) -> None:
    h.alive()
    h.flat()
    before = {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in h.exec.rglob("*") if p.is_file()}
    h.watch()
    assert {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in h.exec.rglob("*") if p.is_file()} == before
    text = "\n".join(x for x in (ROOT / "bin" / "qd-trade-watch").read_text().splitlines() if not x.startswith("#"))
    assert not re.search(r"\b(docker|qd_compose|qd-job|qd_lock|flock)\b", text), "nothing here can hold up an order"


def test_the_look_at_the_way_out_asks_the_address_the_proxy_has() -> None:
    said = re.search(r"-x http://([0-9.]+):3128 ", (ROOT / "bin" / "qd-lib.sh").read_text())
    platform = yaml.safe_load((ROOT / "compose" / "qd-platform.yaml").read_text())
    assert said and said.group(1) == platform["services"]["egress-proxy"]["networks"]["qd-internal"]["ipv4_address"]


def test_the_unit_runs_twice_a_minute_all_week_and_is_harmless_without_its_program() -> None:
    timer = (ROOT / "systemd" / "qd-trade-watch.timer").read_text().splitlines()
    service = (ROOT / "systemd" / "qd-trade-watch.service").read_text().splitlines()
    assert "OnCalendar=*:*:00/30" in timer and "Unit=qd-trade-watch.service" in timer
    assert "ConditionPathExists=/srv/quantdesk/infra/bin/qd-trade-watch" in service
    assert "ExecStart=/usr/local/sbin/qd-trade-watch" in service and "OnFailure=qd-alert@%n.service" in service
    assert os.access(ROOT / "bin" / "qd-trade-watch", os.X_OK)


def _functions_the_watch_uses() -> set[str]:
    text = (ROOT / "bin" / "qd-trade-watch").read_text()
    code = "\n".join(x for x in text.splitlines() if not x.lstrip().startswith("#"))
    lib = set(re.findall(r"^(qd_[a-z_]+)\(\)", (ROOT / "bin" / "qd-lib.sh").read_text(), re.M))
    return {f for f in re.findall(r"\bqd_[a-z_]+\b", code) if f in lib} - {"qd_die", "qd_log"}


@pytest.mark.parametrize("gone", ["qd_trade_state", "qd_life_age", "qd_life_checks", "qd_proxy_answers"])
def test_beside_a_library_without_its_functions_the_watch_refuses_and_sends_nothing(
    h: Host, tmp_path: Path, gone: str
) -> None:
    """The new program with an older release's qd-lib.sh: after an undo and before the next install. It would take
    every answer it cannot have for "the order service is down"."""
    old = tmp_path / "older"
    old.mkdir()
    shutil.copy(ROOT / "bin" / "qd-trade-watch", old)
    (old / "qd-lib.sh").write_text(f'. "{ROOT}/bin/qd-lib.sh"\nunset -f {gone}\n')
    _position(h)
    h.health()
    assert h.run(str(old / "qd-trade-watch")) == 2 and "another release" in h.out and gone in h.out
    assert not h.words() and not h.telegram and not h.pushover and not (h.srv / "trade-watch").exists()


def test_the_watch_asks_for_every_function_it_uses_before_it_does_anything() -> None:
    asked = re.search(r"^for f in ([a-z_ \\\n]+); do$", (ROOT / "bin" / "qd-trade-watch").read_text(), re.M)
    assert asked and set(asked[1].replace("\\", " ").split()) == _functions_the_watch_uses()


def test_the_clock_went_back_and_the_last_word_is_not_believed(h: Host) -> None:
    """The last word is from later than now: whether the check is up is not known, so "done" goes first."""
    _started(h)
    h.now -= 3600
    h.health()
    assert h.watch() == ["done", "start"]
    h.flat()
    assert h.watch() == ["done"] and h.watch(30) == []
    h.now -= 3600
    h.flat()
    assert h.watch() == ["done"], "flat too is said again at once, not an hour after a time that is still to come"


def test_a_danger_that_lasts_is_paged_again_after_an_hour_and_not_before(h: Host) -> None:
    h.flat()
    _position(h)
    h.alive(300)
    h.watch()
    assert len(h.pushover) == len(h.telegram) == 1
    stamps = sorted((h.tmp / "run" / "alert").glob("order-service-down.*"))
    assert len(stamps) == 2
    for minutes, pages in ((58, 1), (62, 2)):
        for f in stamps:
            os.utime(f, (time.time() - minutes * 60,) * 2)  # find reads the machine's own clock
        h.watch(30)
        assert len(h.pushover) == len(h.telegram) == pages


def test_the_check_can_be_started_by_hand_for_the_owners_test(h: Host) -> None:
    assert h.run(str(ROOT / "bin" / "qd-hc-ping"), SLUG, "start") == 0
    assert h.words() == ["start"]


# ---- the apps get the same file


def test_every_service_that_pages_gets_the_owners_one_file_and_no_other_does() -> None:
    want = {("qd-execution", "execution"), ("qd-execution", "job"), ("qd-platform", "api"), ("qd-platform", "job")}
    want |= {("qd-market-data", "market-data"), ("qd-market-data", "job")}
    got = set()
    for f in sorted((ROOT / "compose").glob("*.yaml")):
        for name, svc in yaml.safe_load(f.read_text())["services"].items():
            for e in svc.get("env_file") or []:
                if e["path"] == "/srv/quantdesk/owner/quiet-hours.env":
                    assert e["required"] is False, "without the file the app starts, and rings"
                    got.add((f.stem, name))
        assert "QD_QUIET_HOURS:" not in f.read_text(), "no default and no second place"
    assert got == want
