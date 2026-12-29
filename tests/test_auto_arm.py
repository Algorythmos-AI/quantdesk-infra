"""bin/qd-arm-decide and bin/qd-auto-arm: the host side of the night's automatic arming.

qd-arm-decide writes one dated decision. Green needs every item true, measured now; an item that is false, stale,
missing or unreadable is red, and the file names it. qd-auto-arm is the one unit: decide, look once more, start the arm
request once inside its window, confirm, then one outcome read from the api after its deadline, one message when the
night did not arm, and the dead-man ping. Everything on the other side of an interface (the requester's container,
the files execution does not write yet, the api's state) is a double here; none of it ships."""

from __future__ import annotations

import ast
import contextlib
import datetime as dt
import fcntl
import hashlib
import json
import os
import re
import shutil
import socket
import stat
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import IO, Any
from zoneinfo import ZoneInfo

import pytest
import yaml
from test_host_commands import ROOT, STUBS

NY = ZoneInfo("America/New_York")
DAY, PREV = "2026-12-28", "2026-12-24"  # a Monday; Friday the 25th had no session, Thursday was a half day
HOLIDAY_FILE_DAY = "2026-12-25"  # the reconcile job writes a file on a holiday too
CLOSED = "2027-01-01"
SESSIONS = [f"2026-12-{d}" for d in (21, 22, 23, 24, 28, 29, 30, 31)] + [f"2027-01-0{d}" for d in (4, 5, 6, 7, 8)]
HALF = {"2026-12-24"}
LAST_FULL = "2026-12-23"  # the full session before DAY: the 24th was a half day
SLUG = "qd-auto-arm-outcome"
KEY = "fake-ping-key-for-tests"
PAGING = (
    f"QD_HC_PING_KEY={KEY}\n"
    "QD_TELEGRAM_BOT_TOKEN=4242:fake-token-for-tests-only_x\n"
    "QD_TELEGRAM_CHAT_ID=-1007\n"
    f"QD_PUSHOVER_APP_TOKEN={'a' * 30}\nQD_PUSHOVER_USER_KEY={'u' * 30}\n"
)
APPS = {
    "api": ("QD_IMAGE_API", "quantdesk-api", "cid-api"),
    "execution": ("QD_IMAGE_EXECUTION", "quantdesk-execution", "cid-execution"),
    "market-data": ("QD_IMAGE_MARKET_DATA", "quantdesk-market-data", "cid-market-data"),
    "options-clone": ("QD_IMAGE_OPTIONS_CLONE", "quantdesk-options-clone", "qd-options-clone-session"),
}
SESSION_UNIT = "qd-options-clone-session.service"
CHECK_UNIT = "qd-execution-arm-window-check.service"
FIGURES = {
    "budgets": [{"engine": "options_clone", "usd": 3}],
    "per_trade_max_loss_usd": 1,
    "per_day_max_loss_usd": 2.0,  # 2.0 and 2 are one value, with one spelling
    "per_week_max_loss_usd": 4,
    "max_positions": 1,
    "max_gross_usd": 5,
}
FIGURES_SHA = hashlib.sha256(
    json.dumps({**FIGURES, "per_day_max_loss_usd": 2}, sort_keys=True, separators=(",", ":")).encode()
).hexdigest()
ITEMS = (
    "session_today",
    "previous_reconcile_ok",
    "last_score_ok",
    "no_reconcile_block",
    "no_latch",
    "no_kill",
    "no_off_file",
    "not_suspended",
    "pager_passed_today",
    "gateway_ready",
    "reconcile_clean",
    "bot_running",
    "arm_window_check_passed",
    "pipeline_check_passed",
    "account_flat",
    "no_working_order",
    "figures_match",
    "images_approved",
    "deploy_lock_free",
    "disk_ok",
    "clock_ok",
)
PLANTED = ("ZZZQ", "123.45", "PA3ZZZ000042", "ZZZQ261231C00500000")  # a symbol, a price, an account, a contract

DATE = """#!/usr/bin/env bash
# Test double: a clock the test sets ($STUB_STATE/clock, epoch seconds) and the sleep double moves.
if [[ "$*" == "+%F %H%M%S %Z %s" && "${TZ:-}" == America/New_York ]]; then
  t=$(cat "$STUB_STATE/clock" 2>/dev/null); [[ "$t" =~ ^[0-9]+$ ]] || exit 1
  n=$(/bin/date -d "@$t" '+%Y-%m-%d %H%M%S %Z' 2>/dev/null) || n=$(/bin/date -r "$t" '+%Y-%m-%d %H%M%S %Z') || exit 1
  zone=$(cat "$STUB_STATE/zone" 2>/dev/null) || zone=""
  echo "${n% *} ${zone:-${n##* }} $t"
  exit 0
fi
if [[ "$*" == "+%H%M" ]]; then  # the quiet hours: the same clock, in the zone the program asks for
  t=$(cat "$STUB_STATE/clock"); /bin/date -d "@$t" "$1" 2>/dev/null || exec /bin/date -r "$t" "$1"; exit
fi
exec "$STUB_SHARED/date" "$@"
"""
SLEEP = """#!/usr/bin/env bash
# Test double: no waiting. The clock moves on by the seconds asked for (and by $STUB_STATE/oversleep more), the files a
# running service keeps writing ($STUB_STATE/live) are stamped again, and $STUB_STATE/on-sleep runs (at
# every wait until it succeeds).
S="$STUB_STATE"; echo "$1" >> "$S/slept"
t=$(( $(cat "$S/clock") + ${1%.*} + $(cat "$S/oversleep" 2>/dev/null || echo 0) )); echo "$t" > "$S/clock"
if [[ -x "$S/on-sleep" ]]; then if "$S/on-sleep"; then rm -f "$S/on-sleep"; fi; fi
exec python3 -c 'import datetime as d, json, pathlib, sys
stamp = d.datetime.fromtimestamp(int(sys.argv[1]) - 2, d.timezone.utc).isoformat()
for line in pathlib.Path(sys.argv[2]).read_text().split():
    try:
        p = pathlib.Path(line)
        doc = json.loads(p.read_text())
        if isinstance(doc["ts"], str):
            doc["ts"] = stamp
            if isinstance(doc.get("as_of"), str):
                doc["as_of"] = stamp
            p.write_text(json.dumps(doc))
    except Exception:
        pass' "$t" "$S/live"
"""
DOCKER = """#!/usr/bin/env bash
# Test double. Running services and their images come from files. A `compose run` is one of the other side's commands:
# it is counted, the clock at its start is kept, the clock moves on by takes.<job> seconds, and it prints a file and
# exits rc.<job>. The file is out.<job>, or the one for the night's phase when there is one: `late` from the api's
# deadline on (out.<job>.late.<nth late call>, then out.<job>.late), `sent` once the request was started (the same with
# sent). @NOW@ in it becomes the clock. kill.<job>: the host goes down while this container runs.
S="$STUB_STATE"; echo "docker $*" >> "$S/docker.log"
case "$1" in
  rm) exit 0 ;;
  inspect) name="${*: -1}"; [[ -f "$S/image.$name" ]] || exit 1; cat "$S/image.$name"; exit 0 ;;
  compose)
    shift; sub=""
    while (( $# )); do case "$1" in -p|-f|--env-file) shift 2 ;; *) sub="$1"; shift; break ;; esac; done
    case "$sub" in
      ps) svc="${*: -1}"; [[ -e "$S/running.$svc" ]] && echo "cid-$svc"; exit 0 ;;
      run)
        name=""; args="$*"
        while (( $# )); do [[ "$1" == --name ]] && name="${2:-}"; shift; done
        job="${name#qd-execution-}"; now=$(cat "$S/clock")
        n=$(( $(cat "$S/calls.$job" 2>/dev/null || echo 0) + 1 )); echo "$n" > "$S/calls.$job"
        echo "$now" >> "$S/at.$job"; echo "$args" >> "$S/argv.$job"
        if [[ -e "$S/kill.$job" ]]; then
          p=$PPID; found=""
          while [[ "$p" =~ ^[0-9]+$ && "$p" -gt 1 ]]; do
            ps -o command= -p "$p" | grep -q 'bin/qd-auto-arm' && found="$p $found"
            p=$(ps -o ppid= -p "$p" | tr -d ' ')
          done
          [[ -n "$found" ]] && kill -9 $found
          exit 137
        fi
        [[ -f "$S/takes.$job" ]] && echo $(( now + $(cat "$S/takes.$job") )) > "$S/clock"
        phase=""
        if [[ "$now" -ge "$(cat "$S/deadline")" ]]; then phase=late
        elif [[ -s "$S/calls.auto-arm-request" ]]; then phase=sent; fi
        f="$S/out.$job"
        if [[ -n "$phase" ]]; then
          k=$(( $(cat "$S/calls.$job.$phase" 2>/dev/null || echo 0) + 1 )); echo "$k" > "$S/calls.$job.$phase"
          for c in "$S/out.$job.$phase.$k" "$S/out.$job.$phase"; do [[ -f "$c" ]] && { f="$c"; break; }; done
        fi
        if [[ -f "$f" ]]; then
          stamp=$(/bin/date -u -d "@$now" '+%Y-%m-%dT%H:%M:%S+00:00' 2>/dev/null) \
            || stamp=$(/bin/date -u -r "$now" '+%Y-%m-%dT%H:%M:%S+00:00')
          sed "s/@NOW@/$stamp/" "$f"
        fi
        exit "$(cat "$S/rc.$job" 2>/dev/null || echo 0)" ;;
    esac ;;
esac
exit 0
"""
SYSTEMCTL = """#!/usr/bin/env bash
# Test double: is-active answers from $STUB_STATE/active (one unit a line); show prints $STUB_STATE/show.<unit>.
S="$STUB_STATE"; echo "systemctl $*" >> "$S/systemctl.log"
case "${1:-}" in
  is-active)
    shift; [[ "${1:-}" == --quiet ]] && shift
    for u in "$@"; do grep -qxF "$u" "$S/active" 2>/dev/null && exit 0; done
    exit 3 ;;
  show)
    [[ -e "$S/show.fail" ]] && exit 1
    shift; for a in "$@"; do [[ "$a" == *.service ]] && { cat "$S/show.$a" 2>/dev/null; exit 0; }; done ;;
esac
exit 0
"""
CHRONYC = """#!/usr/bin/env bash
# Test double: `chronyc -n tracking` prints $STUB_STATE/chrony; no file, no answer.
[[ -f "$STUB_STATE/chrony" ]] || exit 1
cat "$STUB_STATE/chrony"
"""
CURL = """#!/usr/bin/env bash
# Test double: market-data's /health. It prints $STUB_STATE/md.body (@NOW@ is the clock less md.age seconds), then the
# code of md.code as curl's -w does. md.rc: curl's own failure, nothing printed. md.hangs: it never answers, so the
# clock moves on by the limit the caller gave (an hour without one). Its /streams the same way, from st.*: @SERVED@,
# @SIP@ and @OPRA@ are the clock less st.age, st.sip and st.opra seconds, with a fraction of a second as the service
# writes it. Everything else is the shared double's.
if [[ " $* " == *" http://172.30.0.21:8081/streams "* ]]; then
  S="$STUB_STATE"; now=$(cat "$S/clock"); echo "$now" >> "$S/at.md-streams"
  if [[ -e "$S/st.hangs" ]]; then
    limit=3600; while (( $# )); do [[ "$1" == --max-time ]] && limit="$2"; shift; done
    echo $(( now + limit )) > "$S/clock"; echo "$limit" > "$S/st.limit"; exit 28
  fi
  [[ -e "$S/st.rc" ]] && exit "$(cat "$S/st.rc")"
  body=$(cat "$S/st.body")
  for x in SERVED:age SIP:sip OPRA:opra; do
    t=$(( now - $(cat "$S/st.${x#*:}") ))
    stamp=$(/bin/date -u -d "@$t" '+%Y-%m-%dT%H:%M:%S.250000+00:00' 2>/dev/null) \\
      || stamp=$(/bin/date -u -r "$t" '+%Y-%m-%dT%H:%M:%S.250000+00:00')
    body="${body//@${x%%:*}@/$stamp}"
  done
  printf '%s\n%s' "$body" "$(cat "$S/st.code")"
  exit 0
fi
if [[ " $* " == *" http://172.30.0.21:8081/health "* ]]; then
  S="$STUB_STATE"; now=$(cat "$S/clock"); echo "$now" >> "$S/at.md-health"
  if [[ -e "$S/md.hangs" ]]; then
    limit=3600; while (( $# )); do [[ "$1" == --max-time ]] && limit="$2"; shift; done
    echo $(( now + limit )) > "$S/clock"; echo "$limit" > "$S/md.limit"; exit 28
  fi
  [[ -e "$S/md.rc" ]] && exit "$(cat "$S/md.rc")"
  t=$(( now - $(cat "$S/md.age") ))
  stamp=$(/bin/date -u -d "@$t" '+%Y-%m-%dT%H:%M:%S+00:00' 2>/dev/null) \\
    || stamp=$(/bin/date -u -r "$t" '+%Y-%m-%dT%H:%M:%S+00:00')
  sed "s/@NOW@/$stamp/g" "$S/md.body"; printf '\n%s' "$(cat "$S/md.code")"
  exit 0
fi
exec "$STUB_SHARED/curl" "$@"
"""
FLOCK = """#!/usr/bin/env bash
# Test double (macOS has no flock): `flock -n <descriptor>` takes a real lock. STUB_LOCKED=1: a deploy holds its lock,
# which the decision asks for on descriptor 8.
[[ "${STUB_LOCKED:-}" == 1 && "${*: -1}" == 8 ]] && exit 1
exec python3 -c 'import fcntl, sys
try:
    fcntl.flock(int(sys.argv[1]), fcntl.LOCK_EX | fcntl.LOCK_NB)
except OSError:
    sys.exit(1)' "${*: -1}"
"""
STAT = """#!/usr/bin/env bash
# Test double: `stat -c '%u %a' <path>` as on the host, where the helpers run as root and what they make is root's: the
# owner is 0, or the one the test names in $STUB_STATE/owner.<file name>; the mode is the file's own.
[[ "$1" == -c && "$2" == "%u %a" && $# -eq 3 ]] || exit 1
mode=$(/usr/bin/stat -c %a "$3" 2>/dev/null) || mode=$(/usr/bin/stat -f %Lp "$3") || exit 1
echo "$(cat "$STUB_STATE/owner.$(basename "$3")" 2>/dev/null || echo 0) $mode"
"""
SPY = """#!/usr/bin/env bash
# Test double: the fail-open helper must never be asked; if it is, it says a session day is closed and leaves a mark.
echo called >> "$STUB_STATE/session-today.called"
echo closed
"""


def epoch(day: str, hms: str) -> int:
    return int(dt.datetime.fromisoformat(f"{day}T{hms}").replace(tzinfo=NY).timestamp())


def ny_iso(day: str, hms: str) -> str:
    """With New York's own offset of that day, summer or winter."""
    return dt.datetime.fromisoformat(f"{day}T{hms}").replace(tzinfo=NY).isoformat()


def iso(t: float) -> str:
    """As core's storage form: UTC, +00:00."""
    return dt.datetime.fromtimestamp(t, dt.UTC).isoformat()


def chrony_time(t: float) -> str:
    """As chronyc prints a reference time: always UTC, a two-digit day."""
    return dt.datetime.fromtimestamp(t, dt.UTC).strftime("%a %b %d %H:%M:%S %Y")


def calendar_answer(day: str, sessions: list[str] | None = None, code: int = 200) -> str:
    d = dt.date.fromisoformat(day)
    start, end = (d - dt.timedelta(days=7)).isoformat(), (d + dt.timedelta(days=7)).isoformat()
    rows = []
    for s in SESSIONS if sessions is None else sessions:
        if start <= s <= end:
            close = "13:00:00" if s in HALF else "16:00:00"
            rows.append({"date": s, "open": ny_iso(s, "09:30:00"), "close": ny_iso(s, close), "half_day": s in HALF})
    body = {"covers": {"start": start, "end": end}, "sessions": rows, "start": start, "end": end}
    return f"{json.dumps(body)}\n{code}"


SCORES = "research/research/reports/armed/options_clone"  # where research writes them (bin/qd-rehearsal's $result)
ACCOUNT = "owner/execution/account.env"  # the env_file of execution's compose services


class Result:
    def __init__(self, w: World, rc: int, out: str) -> None:
        self.w, self.rc, self.out = w, rc, out
        pages = w.pages.read_text()
        self.telegram = [p for p in pages.splitlines() if p.startswith("QuantDesk ")]
        self.pushover = Path(f"{w.pages}.pushover").read_text().splitlines()
        self.ok = pages.count(f'hc-ping.com/{KEY}/{SLUG}"')
        self.fail = pages.count(f'hc-ping.com/{KEY}/{SLUG}/fail"')
        self.hosts = Path(f"{w.pages}.hosts").read_text().split()

    @property
    def stdout(self) -> str:
        return (self.w.tmp / "stdout").read_text().strip()


class World:
    """A host on which every item is green at the time the test sets, and the doubles for what is not the host's.
    Pages and pings pile up over the runs of one world: a second run's counts include the first's."""

    def __init__(self, tmp: Path, day: str = DAY, at: str = "09:40:00", prev: str = PREV) -> None:
        self.tmp, self.day, self.prev = tmp, day, prev
        self.programs = ROOT / "bin"
        tmp.mkdir(exist_ok=True)
        self.srv, self.run_dir, self.etc = tmp / "srv", tmp / "run", tmp / "etc"
        self.stub, self.bin, self.pages = tmp / "stub", tmp / "bin", tmp / "pages"
        for d in (self.srv, self.run_dir, self.etc, self.stub, self.bin):
            d.mkdir()
        doubles = {"date": DATE, "sleep": SLEEP, "docker": DOCKER, "systemctl": SYSTEMCTL, "chronyc": CHRONYC}
        doubles.update(flock=FLOCK, curl=CURL, stat=STAT)
        for name, text in {**doubles, "qd-session-today": SPY}.items():
            (self.bin / name).write_text(text)
            (self.bin / name).chmod(0o755)
        for f in (self.pages, Path(f"{self.pages}.argv"), Path(f"{self.pages}.pushover"), Path(f"{self.pages}.hosts")):
            f.write_text("")
        (self.etc / "paging").write_text(PAGING)
        (self.etc / "auto-arm").write_text(f"QD_AUTO_ARM_CHECK={SLUG}\n")
        (self.stub / "deadline").write_text(str(epoch(day, "09:59:00")))
        live = ("execution/health.json", "execution/health-lease.json", "execution/flat-view.json")
        (self.stub / "live").write_text("".join(f"{self.srv / rel}\n" for rel in live))
        self.env: dict[str, str] = {
            "STUB_DF": f"{50 * 1048576} {100 * 1048576}",
            "STUB_CURL_ANSWER": calendar_answer(day),
            "STUB_TG_ANSWER": '{"ok":true,"result":{}}',
        }
        self.clock(at)
        self.green()

    # ---- the clock
    def clock(self, hms: str, day: str | None = None) -> None:
        (self.stub / "clock").write_text(str(epoch(day or self.day, hms)))

    @property
    def now(self) -> int:
        return int((self.stub / "clock").read_text())

    # ---- every input, green
    def put(self, rel: str, doc: Any) -> Path:
        p = self.srv / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(doc if isinstance(doc, str) else json.dumps(doc))
        return p

    def edit(self, rel: str, **over: Any) -> None:
        p = self.srv / rel
        p.write_text(json.dumps({**json.loads(p.read_text()), **over}))

    def health(self, age: float = 2, status: str = "ok", **checks: str) -> None:
        ts = iso(self.now - age)
        names = "journal broker_view reconcile lease stream calendar calendar_fresh broker_clock pager".split()
        rows = [{"name": n, "status": checks.get(n, "ok"), "code": None, "observed_at": ts} for n in names]
        doc = {"schema": "quantdesk/health@1", "service": "execution", "status": status, "checks": rows, "ts": ts}
        self.put("execution/health.json", doc)
        self.put("execution/health-lease.json", {"ts": ts, "status": "ok", "holder": "h-1", "token": 7})

    def market_data(
        self,
        age: int = 0,
        code: int | None = None,
        text: str | None = None,
        checks: list[Any] | None = None,
        **over: str,
    ) -> None:
        """What market-data's /health answers (its service.py health()): the other checks do not count here."""
        names = "entitlement stream_sip stream_opra halts budget calendar tape tape_encoders tape_headroom".split()
        rows: list[Any] = [
            {"name": n, "status": over.get(n, "ok"), "code": None, "observed_at": "@NOW@"} for n in names
        ]
        rows = rows if checks is None else checks
        found = {r["status"] for r in rows if r["name"] != "calendar"}
        status = "down" if "down" in found else "degraded" if "degraded" in found else "ok"
        doc = {
            "schema": "quantdesk/health@1",
            "service": "market-data",
            "status": status,
            "checks": rows,
            "ts": "@NOW@",
        }
        (self.stub / "md.body").write_text(json.dumps(doc) if text is None else text)
        (self.stub / "md.code").write_text(str(code or (503 if status == "down" else 200)))
        (self.stub / "md.age").write_text(str(age))

    def streams(self, age: int = 0, code: int = 200, text: str | None = None, **over: Any) -> None:
        """What market-data's /streams answers (its service.py streams_view, streams.py status). `sip` and `opra`: how
        many seconds ago that stream's last message came, or, when not a number, what stands there in its place."""
        doc: dict[str, Any] = {"p2": {"roots": 10, "contracts_held": 400, "failed_roots": 0}, "served_at": "@SERVED@"}
        for n in ("sip", "opra"):
            was = over.get(n, 0)
            seconds = isinstance(was, int) and not isinstance(was, bool)
            (self.stub / f"st.{n}").write_text(str(was if seconds else 0))
            row = {"state": "live", "connects": 1, "last_error": None, "quotes_subscribed": 10}
            doc[n] = {**row, "last_message_at": f"@{n.upper()}@"} if seconds else was
        (self.stub / "st.body").write_text(json.dumps(doc) if text is None else text)
        (self.stub / "st.code").write_text(str(code))
        (self.stub / "st.age").write_text(str(age))

    def state(self, phase: str = "", k: int = 0, text: str | None = None, **over: Any) -> None:
        """What the requester's container prints of the api's state: the standing yes and tonight. With no phase it
        answers every read that has no answer of its own; `sent` answers from the request on, `late` from 09:59 on."""
        night = {
            "ny_date": self.day,
            "attempted": False,
            "refused": False,
            "armed": False,
            "taken": False,
            "judged": False,
        }
        doc = {
            "schema": "quantdesk/auto-arm-state@1",
            "ny_date": self.day,
            "ts": "@NOW@",
            "granted": True,
            "granted_at": iso(epoch("2026-12-21", "18:00:00")),  # the standing yes, given a week ago
            "grant_figures_sha256": FIGURES_SHA,
            "switch": {"state": "on" if over.get("granted", True) is True else "off", "ended_by": None},
            **over,
            "night": {**night, **over.get("night", {})},
        }
        name = "out.auto-arm-state" + (f".{phase}" if phase else "") + (f".{k}" if k else "")
        (self.stub / name).write_text(json.dumps(doc) + "\n" if text is None else text)

    def answer(self, result: str, status: int | None = None, *codes: str) -> None:
        """What the requester's container prints of its one request."""
        doc = {"result": result, "ny_date": self.day, "status": status, "codes": list(codes)}
        (self.stub / "out.auto-arm-request").write_text(json.dumps(doc) + "\n")

    def check_unit(self, result: str = "success", status: int = 0, at: str | None = "09:20:41", day: str = "") -> None:
        when = f"@{epoch(day or self.day, at)}" if at else ""
        (self.stub / f"show.{CHECK_UNIT}").write_text(
            f"Result={result}\nExecMainCode=1\nExecMainStatus={status}\nExecMainExitTimestamp={when}\n"
        )

    def score(self, day: str, verdict: Any = "pass", /, **over: Any) -> Path:
        """The result research writes of one full session (its rehearsal/armed_job.py), once."""
        armed = {"not_armed": "none", "insufficient": "partial"}.get(verdict, "armed")
        doc: dict[str, Any] = {"experiment": "QD-EXP-0005", "day": day, "armed": armed, "verdict": verdict}
        if verdict == "closed":
            doc = {"experiment": "QD-EXP-0005", "day": day, "experiment_state": "closed", "verdict": "closed"}
        elif verdict != "not_armed":
            doc["checks"] = {f"R{n}": "PASS" for n in range(1, 7)}
            doc["runs"] = [{"chain": "chain 1", "kind": "exit", "bar": "10:30", "status": "explained", "attributed": 0}]
        return self.put(f"{SCORES}/{day}.json", json.dumps({**doc, **over}, sort_keys=True, indent=1) + "\n")

    def exec_journal(self, *rows: dict[str, Any]) -> Path:
        """Execution's journal, begun long before the days the calendar shows, with no arming but those given."""
        lease = {"schema": "quantdesk/control@1", "type": "lease", "account_ref": "paper-main", "holder": "execution"}
        first = {**lease, "token": 1, "expires_at": "2026-11-02T14:31:00+00:00", "ts": "2026-11-02T14:30:00+00:00"}
        return self.put("execution/journal/execution.jsonl", "".join(json.dumps(x) + "\n" for x in (first, *rows)))

    def green(self) -> None:
        d, now, prev = self.day, self.now, self.prev
        full = [s for s in SESSIONS if s < d and s not in HALF]
        for s in {*full[-1:], prev} - HALF:  # a half day is never scored
            self.score(s)
        eod = {"date": prev, "ran_at": iso(epoch(prev, "16:45:10")), "compared": 4, "mismatches": 0, "orphans": 0}
        self.put(f"execution/eod/{prev}.json", {**eod, "code": "OK"})
        pager = {"schema": "quantdesk-execution/pager-check@1", "ny_date": d, "ts": iso(epoch(d, "09:05:07"))}
        self.exec_journal()
        self.put("execution/pager-check.json", {**pager, "channels": {"pushover": "accepted", "telegram": "accepted"}})
        self.health()
        self.market_data()
        self.streams()
        # ts: when the file was written; as_of: the last good read of the broker behind it (the reconcile's as_of)
        flat = {"schema": "quantdesk-execution/flat-view@1", "ts": iso(now - 3), "as_of": iso(now - 3)}
        self.put("execution/flat-view.json", {**flat, "positions": 0, "working_orders": 0})
        (self.srv / "execution" / "latches").mkdir(exist_ok=True)
        self.put("control/.lock", "")
        armed = {"ts": iso(epoch(d, "09:25:09")), "event": "armed", "session": d, "armed": False, "names": ["ZZZQ"]}
        self.put("options-clone/journal/options_clone.jsonl", json.dumps({**armed, "half_day": d in HALF}) + "\n")
        (self.srv / "options-clone" / "state").mkdir(parents=True, exist_ok=True)
        pipe = {"slot": "pre-open", "session": d, "checked_at": iso(epoch(d, "08:56:30")), "fails": 0, "warns": 1}
        checks = [{"id": "radar.close", "detail": "ZZZQ 123.45"}]
        self.put(f"options-clone/var/pipeline-check/{d}-pre-open.json", {**pipe, "unreachable": [], "checks": checks})
        self.put(ACCOUNT, "QD_ACCOUNT_REF=paper-main\n")
        self.put("policy/paper-figures.json", {"nonce": "ab" * 32, "arm": FIGURES})
        for app, (var, repo, container) in APPS.items():
            ref = f"ghcr.io/algorythmos-ai/{repo}@sha256:{hashlib.sha256(app.encode()).hexdigest()}"
            self.put(f"releases/{app}.env", f"{var}={ref}\n")
            (self.stub / f"image.{container}").write_text(ref + "\n")
            if container.startswith("cid-"):
                (self.stub / f"running.{app}").write_text("")
        (self.stub / "active").write_text(SESSION_UNIT + "\n")
        self.check_unit()
        (self.stub / "chrony").write_text(
            "Reference ID    : A9FEA97B (169.254.169.123)\nStratum         : 4\n"
            f"Ref time (UTC)  : {chrony_time(self.now - 600)}\n"
            "System time     : 0.000012345 seconds fast of NTP time\nUpdate interval : 1030.2 seconds\n"
            "Leap status     : Normal\n"
        )
        self.state()
        self.answer("requested", 200)

    # ---- running a helper
    def run(self, script: str, *args: str, **env: str) -> Result:
        settings = {
            "QD_TEST_PATHS": "1",  # the library takes its paths from the environment for the tests only
            "QD_ROOT": str(self.srv),
            "QD_RUN": str(self.run_dir),
            "QD_PAGING": str(self.etc / "paging"),
            "STUB_PAGES": str(self.pages),
            "STUB_LOG": str(self.tmp / "stub.log"),
            "STUB_STATE": str(self.stub),
            "STUB_SHARED": str(STUBS),
            **self.env,
            **env,
        }
        argv = [
            "bash",
            "-c",
            'PATH="$1:$PATH"; shift; exec env "$@"',
            "_",
            f"{self.bin}:{STUBS}",
            *(f"{k}={v}" for k, v in settings.items()),
            str(self.programs / script),
            *args,
        ]
        r = subprocess.run(argv, capture_output=True, text=True, timeout=120)
        (self.tmp / "stdout").write_text(r.stdout)
        with (self.tmp / "out").open("a") as fh:
            fh.write(r.stdout + r.stderr)
        return Result(self, r.returncode, r.stdout + r.stderr)

    def decide(self, **env: str) -> Result:
        return self.run("qd-arm-decide", **env)

    def night(self, **env: str) -> Result:
        return self.run("qd-auto-arm", **env)

    # ---- what the helpers left
    @property
    def decisions(self) -> Path:
        return self.srv / "auto-arm" / "decisions"

    @property
    def marks(self) -> Path:
        return self.srv / "auto-arm" / "state"

    @property
    def decision_path(self) -> Path:
        return self.decisions / f"{self.day}.json"

    @property
    def confirm_path(self) -> Path:
        return self.decisions / f"{self.day}.confirm.json"

    def decision(self) -> dict[str, Any]:
        doc = json.loads(self.decision_path.read_text())
        assert isinstance(doc, dict)
        return doc

    def outcome(self) -> dict[str, Any]:
        doc = json.loads((self.marks / f"{self.day}.outcome").read_text())
        assert isinstance(doc, dict)
        return doc

    def calls(self, job: str) -> int:
        p = self.stub / f"calls.{job}"
        return int(p.read_text()) if p.exists() else 0

    def started_at(self, job: str) -> list[str]:
        p = self.stub / f"at.{job}"
        if not p.exists():
            return []
        return [dt.datetime.fromtimestamp(int(t), NY).strftime("%H:%M:%S") for t in p.read_text().split()]

    def on_sleep(self, script: str) -> None:
        """What happens on the host during the unit's first wait, or during the first one at which it succeeds."""
        hook = self.stub / "on-sleep"
        hook.write_text(f"#!/usr/bin/env bash\n{script}\n")
        hook.chmod(0o755)

    def reboot(self) -> None:
        """/run is a tmpfs: it is empty after a reboot. The data disk keeps what was written to it."""
        shutil.rmtree(self.run_dir)
        self.run_dir.mkdir()


@pytest.fixture
def w(tmp_path: Path) -> World:
    return World(tmp_path)


def reds(doc: dict[str, Any]) -> list[str]:
    return [k for k, v in doc["items"].items() if v is not True]


# =====================================================================================================================
# the decision step
# =====================================================================================================================


def test_every_item_true_is_green_and_the_file_says_so(w: World) -> None:
    r = w.decide()
    assert (r.rc, r.stdout) == (0, "green"), r.out
    doc = w.decision()
    assert doc["schema"] == "quantdesk-infra/arm-decision@1"
    assert doc["ny_date"] == DAY and doc["green"] is True and doc["red"] == []
    assert tuple(doc["items"]) == ITEMS and all(v is True for v in doc["items"].values())
    assert (doc["session_kind"], doc["session_close"]) == ("full", f"{DAY}T16:00:00-05:00"), "from the calendar"
    assert "session" not in doc
    assert doc["figures_sha256"] == FIGURES_SHA
    assert doc["ts"] == iso(w.now), "an aware time, now"


def test_the_decision_names_the_account_the_order_service_is_given(w: World) -> None:
    """The one label of execution's owner file, which its compose services are given; the api refuses a decision whose
    label is not the request's. The items stay the ones the api asks for."""
    w.put(ACCOUNT, "# the paper period\n\nQD_ACCOUNT_REF=other-label\n")
    assert w.decide().rc == 0
    assert w.decision()["account_ref"] == "other-label" and list(w.decision()["items"]) == list(ITEMS)


NO_ACCOUNT: dict[str, tuple[str | None, str]] = {
    "no-file": (None, "missing"),
    "empty-file": ("", "missing"),
    "another-line-only": ("OTHER=paper-main\n", "missing"),
    "commented-out": ("#QD_ACCOUNT_REF=paper-main\n", "missing"),
    "empty-value": ("QD_ACCOUNT_REF=\n", "unreadable"),
    "blank-value": ("QD_ACCOUNT_REF=  \n", "unreadable"),
    "two-values": ("QD_ACCOUNT_REF=paper-main\nQD_ACCOUNT_REF=live-main\n", "unreadable"),
    "the-same-twice": ("QD_ACCOUNT_REF=paper-main\nQD_ACCOUNT_REF=paper-main\n", "unreadable"),
    "one-plain-one-exported": ("QD_ACCOUNT_REF=paper-main\nexport QD_ACCOUNT_REF=live-main\n", "unreadable"),
    "two-words": ("QD_ACCOUNT_REF=paper-main live-main\n", "unreadable"),
    "a-number-not-a-label": ("QD_ACCOUNT_REF=pa-0000\n", "unreadable"),
}


@pytest.mark.parametrize("case", NO_ACCOUNT)
def test_no_one_account_label_is_red_as_not_ready_and_the_log_says_why(w: World, case: str) -> None:
    text, why = NO_ACCOUNT[case]
    if text is None:
        (w.srv / ACCOUNT).unlink()
    else:
        w.put(ACCOUNT, text)
    r = w.decide()
    doc = w.decision()
    assert r.rc == 3 and reds(doc) == ["gateway_ready"] == doc["red"] and len(doc["items"]) == 21
    assert doc["account_ref"] is None and doc["evidence"]["gateway_ready"]["value"] == f"account_{why}"
    assert f"owner/execution/account.env: the account label is {why}" in r.out
    assert "pa-0000" not in r.out + json.dumps(doc), "what is there instead is not copied"


def test_an_account_file_that_is_a_link_is_not_followed(w: World) -> None:
    real = w.put("elsewhere", "QD_ACCOUNT_REF=paper-main\n")
    (w.srv / ACCOUNT).unlink()
    (w.srv / ACCOUNT).symlink_to(real)
    assert w.decide().rc == 3 and w.decision()["account_ref"] is None


def test_a_gateway_that_is_not_ready_keeps_its_own_word_beside_a_missing_label(w: World) -> None:
    (w.srv / ACCOUNT).unlink()
    w.health(status="down")
    r = w.decide()
    assert w.decision()["evidence"]["gateway_ready"]["value"] == "down" and "the account label is missing" in r.out


def test_every_item_is_in_the_file_with_its_value_its_source_and_its_age(w: World) -> None:
    w.decide()
    ev = w.decision()["evidence"]
    assert tuple(ev) == ITEMS
    for name, e in ev.items():
        assert set(e) >= {"value", "source", "age_s"}, name
        assert isinstance(e["value"], str) and re.fullmatch(r"[a-z_]{2,24}", e["value"]), (name, e)
        assert isinstance(e["source"], str) and e["source"], name
        assert isinstance(e["age_s"], int) and e["age_s"] >= 0, (name, e)
    assert ev["pager_passed_today"]["age_s"] == epoch(DAY, "09:40:00") - epoch(DAY, "09:05:07")
    assert ev["gateway_ready"]["age_s"] == 2 and ev["account_flat"]["age_s"] == 3
    assert ev["previous_reconcile_ok"]["of"] == PREV, "the previous session, by name"
    assert ev["disk_ok"]["free_gib"] == 50 and ev["clock_ok"]["offset_ms"] == 0


def test_the_folder_is_roots_and_readable_but_no_other_account_can_write_it(w: World) -> None:
    w.decide()
    assert stat.S_IMODE(w.decisions.stat().st_mode) == 0o755 and stat.S_IMODE(w.decision_path.stat().st_mode) == 0o644
    assert [p.name for p in w.decisions.iterdir()] == [f"{DAY}.json"], "one dated file, and no temporary file left"
    assert stat.S_IMODE((w.srv / "auto-arm").stat().st_mode) == 0o755


Change = Callable[[World], Any]


def _rm(rel: str) -> Change:
    return lambda w: (w.srv / rel).unlink()


def _text(rel: str, text: str) -> Change:
    return lambda w: w.put(rel, text)


def _edit(rel: str, **over: Any) -> Change:
    return lambda w: w.edit(rel, **over)


def _not_a_folder(rel: str) -> Change:
    def go(w: World) -> None:
        p = w.srv / rel
        if p.is_dir():
            shutil.rmtree(p)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("not a folder")

    return go


def _link(rel: str) -> Change:
    def go(w: World) -> None:
        p = w.srv / rel
        if p.exists():
            p.unlink()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.symlink_to(w.tmp / "elsewhere")

    return go


def _env(**env: str) -> Change:
    return lambda w: w.env.update(env)


def _stub(name: str, text: str | None) -> Change:
    def go(w: World) -> None:
        if text is None:
            (w.stub / name).unlink()
        else:
            (w.stub / name).write_text(text)

    return go


def _journal(*lines: dict[str, Any]) -> Change:
    return lambda w: w.put("options-clone/journal/options_clone.jsonl", "".join(json.dumps(x) + "\n" for x in lines))


def _pager(**over: Any) -> Change:
    return _edit("execution/pager-check.json", **over)


def _channels(**ch: str) -> dict[str, Any]:
    return {"channels": {"pushover": "accepted", "telegram": "accepted", **ch}}


def _chrony(offset: str = "0.000012345", leap: str = "Normal", ago: float = 600, ref: str | None = None) -> Change:
    def change(w: World) -> None:
        when = chrony_time(w.now - ago) if ref is None else ref
        text = (
            f"Ref time (UTC)  : {when}\nSystem time     : {offset} seconds slow of NTP time\nLeap status     : {leap}\n"
        )
        (w.stub / "chrony").write_text(text)

    return change


def _second_document(rel: str, **over: Any) -> Change:
    """The good document, and another one after it."""

    def change(w: World) -> None:
        text = (w.srv / rel).read_text()
        w.put(rel, text + "\n" + json.dumps({**json.loads(text), **over}))

    return change


def _armed_line(**over: Any) -> Change:
    return _journal({"ts": iso(epoch(DAY, "09:25:09")), "event": "armed", "session": DAY, **over})


def _two_states(w: World) -> None:
    p = w.stub / "out.auto-arm-state"
    p.write_text(p.read_text().strip() + p.read_text())


def _no_figures_no_state(w: World) -> None:
    (w.srv / FIG).unlink()
    (w.stub / "out.auto-arm-state").write_text("")


def _md(w: World, name: str, text: str) -> None:
    (w.stub / f"md.{name}").write_text(text)


EOD = f"execution/eod/{PREV}.json"
PIPE = f"options-clone/var/pipeline-check/{DAY}-pre-open.json"
T_1000 = f"{DAY}T10:00:00-05:00"  # twenty minutes ahead of the decision's clock
HEALTH, LEASE, FLAT = "execution/health.json", "execution/health-lease.json", "execution/flat-view.json"
BLOCK, LATCHES, MARKER = "execution/reconcile_block.json", "execution/latches", "execution/auto-arm-suspended"
# execution's own list of its latches, pinned at the commit named in the file (the tests at "the latches' names" below)
LATCH_NAMES = json.loads((ROOT / "tests" / "fixtures" / "latch-names.json").read_text())
HOST_MARKER = "auto-arm/suspended"  # root's own marker: the one stop only the host can see
T_MARKED = iso(epoch(PREV, "09:40:00"))  # written at the previous session's decision; the standing yes is older
T_YES_AFTER = iso(epoch(PREV, "20:15:00"))  # the owner switching on again, after it
PAGER, FIG = "execution/pager-check.json", "policy/paper-figures.json"
JOURNAL = "options-clone/journal/options_clone.jsonl"
TAG_REF = "ghcr.io/algorythmos-ai/quantdesk-api:main"
OTHER_REF = "ghcr.io/algorythmos-ai/quantdesk-execution@sha256:" + "0" * 64
ODD_SHOW = "Result=success\nExecMainStatus=0\nExecMainExitTimestamp=Mon 2026-12-28 14:20:41 UTC\n"
T_0856_PREV = iso(epoch(PREV, "08:56:30"))

# (the item that must turn red, the value the file must give it, what was changed): one item false, stale, missing or
# unreadable at a time; every other item stays true.
RED: dict[str, tuple[str, str, Change]] = {
    # the last armed session's score (test_score_lock.py has the rest of them)
    "score-fail": ("last_score_ok", "fail", lambda w: w.score(LAST_FULL, "fail")),
    "score-missing": ("last_score_ok", "never_scored", _rm(f"{SCORES}/{LAST_FULL}.json")),
    "score-unreadable": ("last_score_ok", "unreadable", lambda w: w.put(f"{SCORES}/{LAST_FULL}.json", "{")),
    # the previous session's reconcile
    "eod-missing": ("previous_reconcile_ok", "missing", _rm(EOD)),
    "eod-mismatch": ("previous_reconcile_ok", "not_ok", _edit(EOD, code="RECONCILE_MISMATCH")),
    "eod-failed": ("previous_reconcile_ok", "not_ok", _edit(EOD, code="EOD_RECONCILE_FAILED")),
    "eod-ok-in-lower-case": ("previous_reconcile_ok", "not_ok", _edit(EOD, code="ok")),
    "eod-broker-unreadable": ("previous_reconcile_ok", "not_ok", _edit(EOD, code="EOD_RECONCILE_BROKER_UNREADABLE")),
    "eod-not-flat": ("previous_reconcile_ok", "not_ok", _edit(EOD, code="EOD_NOT_FLAT")),
    "eod-positions-unreadable": ("previous_reconcile_ok", "not_ok", _edit(EOD, code="EOD_POSITIONS_UNREADABLE")),
    "eod-a-code-not-known-here": ("previous_reconcile_ok", "not_ok", _edit(EOD, code="SOMETHING_NEW")),
    "eod-without-a-code": ("previous_reconcile_ok", "unreadable", _edit(EOD, code=None)),
    "eod-of-another-day": ("previous_reconcile_ok", "unreadable", _edit(EOD, date="2026-12-23")),
    "eod-not-json": ("previous_reconcile_ok", "unreadable", _text(EOD, '{"code": "OK"')),
    "eod-empty": ("previous_reconcile_ok", "unreadable", _text(EOD, "")),
    "eod-a-list": ("previous_reconcile_ok", "unreadable", _text(EOD, '["OK"]')),
    "eod-a-link": ("previous_reconcile_ok", "unreadable", _link(EOD)),
    "eod-no-run-time": ("previous_reconcile_ok", "unreadable", _edit(EOD, ran_at=None)),
    "eod-run-before-its-day": ("previous_reconcile_ok", "before_close", _edit(EOD, ran_at="2026-12-23T21:45:00+00:00")),
    "eod-run-by-hand-at-11": ("previous_reconcile_ok", "before_close", _edit(EOD, ran_at=f"{PREV}T11:00:00-05:00")),
    "eod-a-second-document": ("previous_reconcile_ok", "unreadable", _second_document(EOD, code="RECONCILE_MISMATCH")),
    # block, latch, kill, off-file, suspended
    "latch-a-second-document": (
        "no_latch",
        "unreadable",
        _text(f"{LATCHES}/day", f'{{"key":"{PREV}"}}{{"key":"{DAY}"}}'),
    ),
    "block": ("no_reconcile_block", "present", _text(BLOCK, '{"code":"X"}')),
    "block-a-dangling-link": ("no_reconcile_block", "present", _link(BLOCK)),
    "latch-unprotected": ("no_latch", "in_force", _text(f"{LATCHES}/unprotected", '{"key":"x","code":"U"}')),
    "latch-stop-slippage": ("no_latch", "in_force", _text(f"{LATCHES}/stop_slippage", '{"key":"x"}')),
    "latch-day": ("no_latch", "in_force", _text(f"{LATCHES}/day", json.dumps({"key": DAY}))),
    "latch-week": ("no_latch", "in_force", _text(f"{LATCHES}/week", '{"key":"2026-W53"}')),
    "latch-correlated": ("no_latch", "in_force", _text(f"{LATCHES}/correlated", json.dumps({"key": DAY}))),
    "latch-engine": ("no_latch", "in_force", _text(f"{LATCHES}/engine_options_clone", json.dumps({"key": DAY}))),
    "latch-unreadable": ("no_latch", "unreadable", _text(f"{LATCHES}/day", "{")),
    "latch-without-a-key": ("no_latch", "unreadable", _text(f"{LATCHES}/week", "{}")),
    "latch-a-link": ("no_latch", "unreadable", _link(f"{LATCHES}/unprotected")),
    "latch-folder-not-a-folder": ("no_latch", "unreadable", _not_a_folder(LATCHES)),
    "latch-folder-no-one-may-read": ("no_latch", "unreadable", lambda w: (w.srv / LATCHES).chmod(0)),
    # each standing latch of execution's list, of an earlier day: no day ends one
    **{
        f"latch-standing-{name}": ("no_latch", "in_force", _text(f"{LATCHES}/{name}", json.dumps({"key": PREV})))
        for name in LATCH_NAMES["standing"]
    },
    "latch-standing-unreadable": ("no_latch", "unreadable", _text(f"{LATCHES}/exit_not_flat", "{")),
    # a name the host does not know stands, whatever is in it
    "latch-unknown": ("no_latch", "in_force", _text(f"{LATCHES}/something_new", json.dumps({"key": PREV}))),
    "latch-unknown-empty": ("no_latch", "in_force", _text(f"{LATCHES}/something_new", "")),
    "latch-unknown-json": ("no_latch", "in_force", _text(f"{LATCHES}/other.json", "{}")),
    "latch-unknown-like-the-books": ("no_latch", "in_force", _text(f"{LATCHES}/days.json.old", "{}")),
    "latch-unknown-two-known-names": ("no_latch", "in_force", _text(f"{LATCHES}/day correlated", "{}")),
    "latch-unknown-folder": ("no_latch", "in_force", lambda w: (w.srv / LATCHES / "engines").mkdir()),
    "latch-unknown-dangling-link": ("no_latch", "in_force", _link(f"{LATCHES}/something_new")),
    "kill-root": ("no_kill", "in_force", _text("control/ROOT", '{"type":"kill","state":1}')),
    "kill-engine": ("no_kill", "in_force", _text("control/options_clone", '{"type":"kill","state":2}')),
    "kill-stray-file": ("no_kill", "in_force", _text("control/stop", "")),
    "kill-hidden-file": ("no_kill", "in_force", _text("control/.ROOT", "")),  # only the lock file is no kill
    "kill-folder-missing": ("no_kill", "unreadable", lambda w: shutil.rmtree(w.srv / "control")),
    "kill-folder-not-a-folder": ("no_kill", "unreadable", _not_a_folder("control")),
    "off-file": ("no_off_file", "present", _text("options-clone/state/entries_off", "")),
    "off-file-folder-missing": ("no_off_file", "unreadable", lambda w: shutil.rmtree(w.srv / "options-clone/state")),
    "suspended": ("not_suspended", "present", _text(MARKER, '{"code":"LATCH"}')),
    "suspended-empty-marker": ("not_suspended", "present", _text(MARKER, "")),
    "suspended-a-dangling-link": ("not_suspended", "unreadable", _link(MARKER)),
    "suspended-is-a-folder": ("not_suspended", "unreadable", lambda w: (w.srv / MARKER).mkdir()),
    "host-suspended": ("not_suspended", "present", _text(HOST_MARKER, json.dumps({"code": "X", "ts": T_MARKED}))),
    "host-suspended-empty-marker": ("not_suspended", "unreadable", _text(HOST_MARKER, "")),
    "host-suspended-not-json": ("not_suspended", "unreadable", _text(HOST_MARKER, "suspended")),
    "host-suspended-without-a-time": ("not_suspended", "unreadable", _text(HOST_MARKER, '{"code":"X"}')),
    "host-suspended-a-dangling-link": ("not_suspended", "unreadable", _link(HOST_MARKER)),
    "host-suspended-is-a-folder": ("not_suspended", "unreadable", lambda w: (w.srv / HOST_MARKER).mkdir(parents=True)),
    # the pager check
    "pager-missing": ("pager_passed_today", "missing", _rm(PAGER)),
    "pager-yesterday": ("pager_passed_today", "stale", _pager(ny_date=PREV, ts=iso(epoch(PREV, "09:05:07")))),
    "pager-date-today-time-yesterday": ("pager_passed_today", "stale", _pager(ts=iso(epoch(PREV, "09:05:07")))),
    "pager-from-the-future": ("pager_passed_today", "stale", _pager(ts=iso(epoch(DAY, "09:40:06")))),
    "pager-pushover-refused": ("pager_passed_today", "failed", _pager(**_channels(pushover="refused"))),
    "pager-telegram-unreachable": ("pager_passed_today", "failed", _pager(**_channels(telegram="unreachable"))),
    "pager-not-configured": ("pager_passed_today", "failed", _pager(**_channels(pushover="not_configured"))),
    "pager-one-channel-only": ("pager_passed_today", "failed", _pager(channels={"telegram": "accepted"})),
    "pager-a-third-channel": ("pager_passed_today", "failed", _pager(**_channels(relay="accepted"))),
    "pager-another-schema": ("pager_passed_today", "unreadable", _pager(schema="x")),
    "pager-not-json": ("pager_passed_today", "unreadable", _text(PAGER, "accepted")),
    "pager-time-without-offset": ("pager_passed_today", "unreadable", _pager(ts=f"{DAY}T14:05:07")),
    "pager-a-second-document": (
        "pager_passed_today",
        "unreadable",
        _second_document(PAGER, **_channels(telegram="refused")),
    ),
    # the serving gateway
    "health-a-second-document": ("gateway_ready", "unreadable", _second_document(HEALTH, status="down")),
    "health-lease-a-second-document": ("gateway_ready", "unreadable", _second_document(LEASE, token=None)),
    "health-lease-not-json": ("gateway_ready", "unreadable", _text(LEASE, "{")),
    "account-label-missing": ("gateway_ready", "account_missing", _rm(ACCOUNT)),
    "account-label-named-twice": ("gateway_ready", "account_unreadable", _text(ACCOUNT, "QD_ACCOUNT_REF=a-b\n" * 2)),
    "health-missing": ("gateway_ready", "missing", _rm(HEALTH)),
    "health-stale": ("gateway_ready", "stale", lambda w: w.health(age=61)),
    "health-from-the-future": ("gateway_ready", "stale", lambda w: w.health(age=-6)),
    "health-down": ("gateway_ready", "down", lambda w: w.health(status="down")),
    "health-degraded": ("gateway_ready", "degraded", lambda w: w.health(status="degraded", stream="degraded")),
    "health-ok-with-a-check-not-ok": ("gateway_ready", "degraded", lambda w: w.health(lease="degraded")),
    "health-not-json": ("gateway_ready", "unreadable", _text(HEALTH, "ok")),
    "health-lease-missing": ("gateway_ready", "missing", _rm(LEASE)),
    "health-lease-stale": ("gateway_ready", "stale", _edit(LEASE, ts=iso(epoch(DAY, "09:38:00")))),
    "health-lease-not-held": ("gateway_ready", "degraded", _edit(LEASE, token=None)),
    "data-stream-down": ("gateway_ready", "down", lambda w: w.market_data(stream_sip="down")),
    "data-calendar-old": ("gateway_ready", "degraded", lambda w: w.market_data(calendar="degraded")),
    "data-no-answer": ("gateway_ready", "silent", lambda w: _md(w, "rc", "7")),
    "data-check-missing": ("gateway_ready", "missing", lambda w: w.market_data(checks=[])),
    "data-old": ("gateway_ready", "stale", lambda w: w.market_data(age=61)),
    "data-not-json": ("gateway_ready", "unreadable", lambda w: w.market_data(text="ok")),
    # the bot, read again now
    "bot-no-line-today": ("bot_running", "not_reported", _journal({"event": "journal_created"})),
    "bot-yesterdays-line": ("bot_running", "not_reported", _journal({"event": "armed", "session": PREV})),
    "bot-line-without-a-time": ("bot_running", "unreadable", _armed_line(ts=None)),
    "bot-line-of-yesterdays-time": ("bot_running", "stale", _armed_line(ts=iso(epoch(PREV, "09:25:09")))),
    "bot-line-from-the-future": ("bot_running", "stale", _armed_line(ts=iso(epoch(DAY, "09:40:06")))),
    "bot-journal-missing": ("bot_running", "unreadable", _rm(JOURNAL)),
    "bot-journal-a-link": ("bot_running", "unreadable", _link(JOURNAL)),
    "bot-reported-in-then-stopped": ("bot_running", "stopped", _stub("active", "")),
    "bot-exits-only-unit": ("bot_running", "stopped", _stub("active", "qd-options-clone-exits.service\n")),
    # the pre-open checks: failed is red, and not run is red
    "window-check-failed": ("arm_window_check_passed", "failed", lambda w: w.check_unit("exit-code", 3)),
    "window-check-exit-3-called-success": ("arm_window_check_passed", "failed", lambda w: w.check_unit("success", 3)),
    "window-check-timed-out": ("arm_window_check_passed", "failed", lambda w: w.check_unit("timeout", 0)),
    "window-check-never-ran": ("arm_window_check_passed", "not_run", lambda w: w.check_unit("success", 0, None)),
    "window-check-ran-yesterday": ("arm_window_check_passed", "not_run", lambda w: w.check_unit(day=PREV)),
    "window-check-ran-before-0915": ("arm_window_check_passed", "too_early", lambda w: w.check_unit(at="09:14:59")),
    "window-check-skipped": ("arm_window_check_passed", "not_run", lambda w: w.check_unit("exec-condition", 0, None)),
    "window-check-no-answer": ("arm_window_check_passed", "unreadable", _stub(f"show.{CHECK_UNIT}", "")),
    "window-check-systemd-fails": ("arm_window_check_passed", "unreadable", _stub("show.fail", "")),
    "window-check-odd-time": ("arm_window_check_passed", "unreadable", _stub(f"show.{CHECK_UNIT}", ODD_SHOW)),
    "pipeline-check-not-run": ("pipeline_check_passed", "not_run", _rm(PIPE)),
    "pipeline-check-run-yesterday": ("pipeline_check_passed", "not_run", _edit(PIPE, checked_at=T_0856_PREV)),
    "pipeline-check-failed": ("pipeline_check_passed", "failed", _edit(PIPE, fails=2)),
    "pipeline-check-of-a-time-to-come": ("pipeline_check_passed", "unreadable", _edit(PIPE, checked_at=T_1000)),
    "pipeline-check-of-another-session": ("pipeline_check_passed", "unreadable", _edit(PIPE, session=PREV)),
    "pipeline-check-after-close-slot": ("pipeline_check_passed", "unreadable", _edit(PIPE, slot="after-close")),
    "pipeline-check-not-json": ("pipeline_check_passed", "unreadable", _text(PIPE, "{")),
    "pipeline-check-fails-not-a-number": ("pipeline_check_passed", "unreadable", _edit(PIPE, fails="0")),
    "pipeline-check-a-second-document": ("pipeline_check_passed", "unreadable", _second_document(PIPE, fails=3)),
    # flat, and no working order
    "flat-view-a-second-document": (
        "account_flat",
        "unreadable",
        _second_document(FLAT, positions=1, working_orders=2),
    ),
    "flat-view-missing": ("account_flat", "missing", _rm(FLAT)),
    "flat-view-stale": ("account_flat", "stale", _edit(FLAT, ts=iso(epoch(DAY, "09:38:59")))),
    "flat-view-not-json": ("account_flat", "unreadable", _text(FLAT, "0 0")),
    "flat-view-of-an-old-broker-read": ("account_flat", "stale", lambda w: w.edit(FLAT, as_of=iso(w.now - 61))),
    "flat-view-of-a-read-in-the-future": ("account_flat", "stale", lambda w: w.edit(FLAT, as_of=iso(w.now + 6))),
    "flat-view-without-its-read-time": ("account_flat", "unreadable", _edit(FLAT, as_of=None)),
    "flat-view-read-time-without-offset": ("account_flat", "unreadable", _edit(FLAT, as_of=f"{DAY}T14:39:57")),
    "a-position": ("account_flat", "not_flat", _edit(FLAT, positions=1)),
    "positions-unknown": ("account_flat", "unreadable", _edit(FLAT, positions=None)),
    "positions-as-text": ("account_flat", "unreadable", _edit(FLAT, positions="0")),
    "a-working-order": ("no_working_order", "working", _edit(FLAT, working_orders=2)),
    "working-orders-unknown": ("no_working_order", "unreadable", _edit(FLAT, working_orders=None)),
    # the figures and the standing yes
    "figures-file-missing": ("figures_match", "unreadable", _rm(FIG)),
    "figures-file-a-link": ("figures_match", "unreadable", _link(FIG)),
    "figures-not-json": ("figures_match", "unreadable", _text(FIG, "{")),
    "figures-changed": ("figures_match", "differ", _edit(FIG, arm={**FIGURES, "max_positions": 2})),
    "figures-field-missing": ("figures_match", "unreadable", _edit(FIG, arm={"max_positions": 1})),
    "grant-hash-differs": ("figures_match", "differ", lambda w: w.state(grant_figures_sha256="f" * 64)),
    "no-standing-yes": ("figures_match", "no_grant", lambda w: w.state(granted=False, grant_figures_sha256=None)),
    "state-not-read": ("figures_match", "unreadable", _stub("out.auto-arm-state", "")),
    "state-read-fails": ("figures_match", "unreadable", _stub("rc.auto-arm-state", "1")),
    "state-not-json": ("figures_match", "unreadable", _stub("out.auto-arm-state", "granted\n")),
    "state-of-another-day": ("figures_match", "unreadable", lambda w: w.state(ny_date=PREV)),
    "state-stale": ("figures_match", "unreadable", lambda w: w.state(ts=iso(epoch(DAY, "09:38:00")))),
    "state-hash-malformed": ("figures_match", "unreadable", lambda w: w.state(grant_figures_sha256="abc")),
    "state-two-documents-on-its-line": ("figures_match", "unreadable", _two_states),
    "figures-and-state-not-read": ("figures_match", "unreadable", _no_figures_no_state),
    "state-granted-not-a-boolean": ("figures_match", "unreadable", lambda w: w.state(granted="yes")),
    # the images
    "image-differs": ("images_approved", "differ", _stub("image.cid-execution", OTHER_REF + "\n")),
    "image-by-tag": ("images_approved", "differ", _stub("image.cid-api", TAG_REF + "\n")),
    "service-not-running": ("images_approved", "not_running", _stub("running.market-data", None)),
    "bot-container-gone": ("images_approved", "not_running", _stub("image.qd-options-clone-session", None)),
    "release-file-missing": ("images_approved", "unreadable", _rm("releases/api.env")),
    "release-not-pinned": ("images_approved", "unreadable", _text("releases/api.env", f"QD_IMAGE_API={TAG_REF}\n")),
    # the deploy lock, the disk, the clock
    "deploy-running": ("deploy_lock_free", "held", _env(STUB_LOCKED="1")),
    "disk-low": ("disk_ok", "low", _env(STUB_DF=f"{15 * 1048576 - 1} {100 * 1048576}")),
    "disk-unreadable": ("disk_ok", "unreadable", _env(STUB_DF_FAIL="1")),
    "disk-garbage": ("disk_ok", "unreadable", _env(STUB_DF_GARBAGE="1")),
    "clock-off": ("clock_ok", "off", _chrony("0.100100000")),
    "clock-unsynchronised": ("clock_ok", "unsynchronised", _chrony("0.000000001", "Not synchronised")),
    "clock-last-update-old": ("clock_ok", "old", _chrony(ago=7201)),
    "clock-never-updated": ("clock_ok", "old", _chrony(ref="Thu Jan 01 00:00:00 1970")),
    "clock-no-reference-time": (
        "clock_ok",
        "unreadable",
        _stub("chrony", "System time     : 0.000012345 seconds slow of NTP time\nLeap status     : Normal\n"),
    ),
    "clock-reference-time-ahead": ("clock_ok", "unreadable", _chrony(ago=-6)),
    "clock-reference-time-in-another-shape": ("clock_ok", "unreadable", _chrony(ref=f"{DAY} 14:30:00")),
    "clock-no-answer": ("clock_ok", "unreadable", _stub("chrony", None)),
    "clock-no-offset": ("clock_ok", "unreadable", _stub("chrony", "Leap status     : Normal\n")),
}
# several items read one fact. Flat, no working order and reconcile clean are the gateway's view of the broker: none
# of them holds without a fresh readiness document whose broker_view check is ok.
VIEW = ("reconcile_clean", "account_flat", "no_working_order")
ALSO: dict[str, tuple[str, ...]] = {
    "eod-missing": ("not_suspended",),  # no reconcile result at all suspends: the host's own marker is written
    "health-missing": VIEW,
    "health-stale": VIEW,
    "health-from-the-future": VIEW,
    "health-not-json": VIEW,
    "flat-view-missing": ("no_working_order",),
    "flat-view-stale": ("no_working_order",),
    "flat-view-not-json": ("no_working_order",),
    "flat-view-a-second-document": ("no_working_order",),
    "health-a-second-document": VIEW,
    "flat-view-of-an-old-broker-read": ("no_working_order",),
    "flat-view-of-a-read-in-the-future": ("no_working_order",),
    "flat-view-without-its-read-time": ("no_working_order",),
    "flat-view-read-time-without-offset": ("no_working_order",),
}


@pytest.mark.parametrize("case", RED)
def test_one_item_false_stale_missing_or_unreadable_is_red_and_named(w: World, case: str) -> None:
    item, value, change = RED[case]
    change(w)
    r = w.decide()
    assert (r.rc, r.stdout) == (3, "red"), r.out
    doc = w.decision()
    assert doc["green"] is False and doc["items"][item] is False
    assert set(reds(doc)) == {item, *ALSO.get(case, ())}, "this item, and no other"
    assert doc["red"] == reds(doc)
    assert doc["evidence"][item]["value"] == value
    assert tuple(doc["items"]) == ITEMS, "a red file still names every item"


def test_a_last_session_that_did_not_end_ok_is_red_with_no_block_file_and_a_clean_gateway(w: World) -> None:
    """No block file is not the same as a clean last night: the 16:45 job that could not read the broker's positions
    writes no block. Two items, two facts: reconcile_clean is the gateway's running flag, previous_reconcile_ok the
    result file of the last trading session, and only the word OK there is OK."""
    w.edit(EOD, code="EOD_POSITIONS_UNREADABLE")
    assert not (w.srv / BLOCK).exists()
    r = w.night()
    doc = w.decision()
    assert doc["green"] is False and doc["red"] == ["previous_reconcile_ok"]
    assert doc["items"]["reconcile_clean"] is True and doc["items"]["no_reconcile_block"] is True
    assert w.calls("auto-arm-request") == 0 and w.outcome()["reasons"] == ["previous_reconcile_ok"]
    assert len(r.telegram) == 1 and "previous session's reconcile not OK" in r.telegram[0]
    assert "EOD_POSITIONS_UNREADABLE" not in w.decision_path.read_text() + r.telegram[0], (
        "the code itself is not copied"
    )


def test_reconcile_unclean_in_a_fresh_health_document_is_its_own_red(w: World) -> None:
    w.health(status="degraded", reconcile="degraded")
    assert w.decide().rc == 3
    doc = w.decision()
    assert reds(doc) == ["gateway_ready", "reconcile_clean"]
    assert doc["evidence"]["reconcile_clean"]["value"] == "unclean"


@pytest.mark.parametrize("stamped", [1, 60, 600], ids=["stamped-now", "unread-for-60-s", "unread-for-10-minutes"])
def test_an_old_flat_view_of_a_broker_that_cannot_be_read_is_never_green(w: World, stamped: int) -> None:
    """A gateway that cannot read the broker keeps its last positions and orders and stamps what it serves with the
    current time: an old "flat" reads as flat. Its readiness check broker_view is what it cannot fake. With that check
    not ok, nothing the gateway says of the account counts, whatever time the flat view carries."""
    w.health(status="degraded", broker_view="degraded")  # written now, as the serve loop writes it after every poll
    w.edit(FLAT, ts=iso(w.now - 1), as_of=iso(w.now - stamped), positions=0, working_orders=0)
    r = w.decide()
    assert (r.rc, r.stdout) == (3, "red"), r.out
    doc = w.decision()
    assert reds(doc) == ["gateway_ready", "reconcile_clean", "account_flat", "no_working_order"]
    assert doc["evidence"]["reconcile_clean"]["value"] == "view_stale"
    flat = "stale" if stamped > 60 else "view_stale"
    assert doc["evidence"]["account_flat"]["value"] == doc["evidence"]["no_working_order"]["value"] == flat


@pytest.mark.parametrize(
    "change",
    [
        lambda w: w.health(status="ok", broker_view="degraded"),
        lambda w: w.health(broker_view="unknown"),
        lambda w: w.edit(
            HEALTH, checks=[c for c in json.loads((w.srv / HEALTH).read_text())["checks"] if c["name"] != "broker_view"]
        ),
        lambda w: w.edit(
            HEALTH,
            checks=[*json.loads((w.srv / HEALTH).read_text())["checks"], {"name": "broker_view", "status": "ok"}],
        ),
    ],
    ids=["status-ok-all-the-same", "an-unknown-word", "no-such-check", "the-check-twice"],
)
def test_the_view_counts_only_on_exactly_one_broker_view_check_that_is_ok(w: World, change: Change) -> None:
    change(w)
    assert w.decide().rc == 3
    doc = w.decision()
    assert all(doc["items"][i] is False for i in VIEW), doc["red"]
    assert all(doc["evidence"][i]["value"] == "view_stale" for i in VIEW)


def test_a_flat_view_older_than_the_readiness_check_admits_is_not_believed_either(w: World) -> None:
    """The two sources disagree: broker_view says fresh, the flat view's own broker read is ten minutes old."""
    w.edit(FLAT, as_of=iso(w.now - 600))
    assert w.decide().rc == 3 and reds(w.decision()) == ["account_flat", "no_working_order"]


def test_a_gateway_that_loses_the_broker_before_the_second_look_is_not_requested_on(w: World) -> None:
    """Green at 09:40; the broker stops answering; at 09:47 the view is old and still says flat."""
    live = (w.stub / "live").read_text().replace(f"{w.srv / HEALTH}\n", "")
    stale = json.loads((w.srv / HEALTH).read_text())
    for check in stale["checks"]:
        if check["name"] == "broker_view":
            check.update(status="degraded", code="BROKER_VIEW_STALE")
    stale.update(status="degraded", ts=iso(epoch(DAY, "09:46:58")))
    (w.stub / "next-health").write_text(json.dumps(stale))
    w.on_sleep(f"cp '{w.stub}/next-health' '{w.srv / HEALTH}'; printf %s '{live}' > '{w.stub}/live'")
    green_night(w)
    r = w.night()
    assert w.calls("auto-arm-request") == 0 and w.outcome()["outcome"] == "did_not_arm"
    assert w.outcome()["reasons"] == ["gateway_ready", "reconcile_clean", "account_flat", "no_working_order"]
    assert len(r.telegram) == 1 and (r.rc, r.ok, r.fail) == (0, 1, 0)


@pytest.mark.parametrize("age", [0, 59, 60, -5])
def test_readiness_up_to_a_minute_old_is_fresh(w: World, age: int) -> None:
    w.health(age=age)
    w.edit(FLAT, ts=iso(w.now - age), as_of=iso(w.now - age))
    assert w.decide().rc == 0 and w.decision()["evidence"]["gateway_ready"]["age_s"] == max(age, 0)
    assert w.decision()["evidence"]["account_flat"]["age_s"] == max(age, 0), "the age of the broker read"


def test_a_latch_whose_day_or_week_is_over_is_not_in_force(w: World) -> None:
    w.put(f"{LATCHES}/day", json.dumps({"key": PREV, "code": "DAY"}))
    w.put(f"{LATCHES}/week", json.dumps({"key": "2026-W52"}))
    w.put(f"{LATCHES}/correlated", json.dumps({"key": PREV}))
    w.put(f"{LATCHES}/engine_options_clone", json.dumps({"key": PREV}))
    for book in LATCH_NAMES["books"]:  # the latches' own bookkeeping, not a latch
        w.put(f"{LATCHES}/{book}", "[]")
    # execution writes a file here as `.<name>.tmp` and renames it: one a crash left is no latch to execution either
    w.put(f"{LATCHES}/.exit_not_flat.tmp", json.dumps({"key": DAY}))
    assert w.decide().rc == 0
    assert w.decision()["session_kind"] == "full", "the session's kind, whatever latches are over"
    green_night(w)
    w.night()
    assert w.outcome()["outcome"] == "armed_confirmed"


def test_no_latch_folder_yet_is_no_latch(w: World) -> None:
    """Execution makes the folder with its first latch, and reads a folder that is not there as no latch."""
    (w.srv / LATCHES).rmdir()
    assert w.decide().rc == 0 and w.decision()["evidence"]["no_latch"]["value"] == "none"


@pytest.mark.parametrize("how", ["missing", "not-readable", "a-link"])
def test_no_latch_folder_is_red_when_executions_own_folder_is_not_there_to_read(w: World, how: str) -> None:
    data = w.srv / "execution"
    (w.srv / LATCHES).rmdir()
    if how == "not-readable":
        data.chmod(0)
    else:
        data.rename(w.srv / "elsewhere")
        if how == "a-link":
            data.symlink_to(w.srv / "elsewhere")
    try:
        assert w.decide().rc == 3
    finally:
        if how == "not-readable":
            data.chmod(0o755)
    assert w.decision()["evidence"]["no_latch"]["value"] == "unreadable"


@pytest.mark.parametrize("name", [*LATCH_NAMES["standing"], "something_new"])
def test_the_decision_names_the_standing_latch_also_beside_a_dated_one(w: World, name: str) -> None:
    w.put(f"{LATCHES}/day", json.dumps({"key": DAY}))
    w.put(f"{LATCHES}/{name}", json.dumps({"key": PREV}))
    assert w.decide().rc == 3
    e = w.decision()["evidence"]["no_latch"]
    assert (e["value"], e["from"]) == ("in_force", name if name in LATCH_NAMES["standing"] else "unknown")
    assert e.get("name") == (None if name in LATCH_NAMES["standing"] else name)


def test_the_name_of_an_unknown_latch_is_written_down_in_safe_characters_only(w: World) -> None:
    w.put(f'{LATCHES}/a "b"\n$(c)' + "d" * 60, "")
    assert w.decide().rc == 3
    assert w.decision()["evidence"]["no_latch"]["name"] == "a__b____c_" + "d" * 30


def test_the_hosts_latch_names_are_executions() -> None:
    """The one list in bin/qd-lib.sh against the pinned one. To renew it when execution's risk/latches.py changes: run
    the next test with QD_TEST_SRC_EXECUTION=<its checkout>, copy the names and the commit into
    tests/fixtures/latch-names.json, the names into QD_ARM_LATCHES, and give a new one its words in bin/qd-auto-arm."""
    lib = (ROOT / "bin" / "qd-lib.sh").read_text()
    found = re.search(r'^QD_ARM_LATCHES="([^"]*)"$', lib, re.M)
    assert found
    want = [("week", "week"), ("day", "day"), ("correlated", "day")]
    assert [k for k, _ in want] == LATCH_NAMES["kinds"]
    want += [(n, "standing") for n in LATCH_NAMES["standing"]] + [(n, "book") for n in LATCH_NAMES["books"]]
    assert [tuple(x.split(":")) for x in found[1].split()] == want
    assert re.fullmatch(r"[0-9a-f]{7,40}", LATCH_NAMES["commit"])


def test_the_pinned_latch_names_are_those_of_executions_source_beside_this_checkout() -> None:
    text = (source_of("quantdesk-execution") / "src" / "quantdesk_execution" / "risk" / "latches.py").read_text()
    found = {
        n.target.id: ast.literal_eval(n.value)
        for n in ast.parse(text).body
        if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id in ("KINDS", "STANDING")
        if n.value is not None
    }
    assert (list(found["KINDS"]), list(found["STANDING"])) == (LATCH_NAMES["kinds"], LATCH_NAMES["standing"])
    assert sorted(set(re.findall(r'self\.root / "([^"]+)"', text))) == LATCH_NAMES["books"]
    assert 'path.with_name(f".{path.name}.tmp")' in text, "what is written there before a rename begins with a dot"
    assert "path.parent.mkdir(parents=True, exist_ok=True)" in text, "the folder is made with its first file"


def test_the_disk_limit_itself_is_enough(w: World) -> None:
    w.env["STUB_DF"] = f"{15 * 1048576} {100 * 1048576}"
    assert w.decide().rc == 0 and w.decision()["evidence"]["disk_ok"]["free_gib"] == 15


def test_the_clock_at_its_limit_is_in_tolerance(w: World) -> None:
    _chrony("0.100000000")(w)
    assert w.decide().rc == 0 and w.decision()["evidence"]["clock_ok"]["offset_ms"] == 100


@pytest.mark.parametrize("ago", [0, 7200, -5])
def test_chronys_last_update_up_to_two_hours_old_is_enough(w: World, ago: float) -> None:
    _chrony(ago=ago)(w)
    assert w.decide().rc == 0 and w.decision()["evidence"]["clock_ok"]["last_update_age_s"] == max(ago, 0)


@pytest.mark.parametrize("day", ["01", " 1", "1"])
def test_the_reference_time_is_read_with_the_day_in_two_digits_or_one(tmp_path: Path, day: str) -> None:
    w = World(tmp_path, day="2026-12-01", prev="2026-11-30")
    nights = [w.prev, w.day, "2026-12-02"]
    _chrony(ref=f"Tue Dec {day} 14:30:00 2026")(w)
    assert w.decide(STUB_CURL_ANSWER=calendar_answer(w.day, nights)).rc == 0


def test_the_arm_window_check_counts_from_0915_on(w: World) -> None:
    w.check_unit(at="09:15:00")
    assert w.decide().rc == 0


def test_the_deploy_lock_is_asked_for_not_looked_for(w: World) -> None:
    """The lock file is there after the first deploy, for ever; only flock can say whether a deploy holds it."""
    w.run_dir.joinpath("deploy.lock").write_text("")
    assert w.decide().rc == 0, "a lock file that exists and is free is green"
    assert w.decide(STUB_LOCKED="1").rc == 3


# ---- the host's own marker: no reconcile result at all for the previous session


def host_marker(w: World) -> dict[str, Any]:
    doc = json.loads((w.srv / HOST_MARKER).read_text())
    assert isinstance(doc, dict)
    return doc


def test_no_reconcile_result_at_all_writes_the_hosts_marker(w: World) -> None:
    """Only the host can see this stop. Without a marker the night after next would arm again: by then "the previous
    session" is another day, with a reconcile of its own."""
    (w.srv / EOD).unlink()
    assert w.decide().rc == 3
    assert host_marker(w) == {"code": "NO_RECONCILE_RESULT", "ts": iso(w.now), "of": PREV}
    assert stat.S_IMODE((w.srv / HOST_MARKER).stat().st_mode) == 0o644
    assert sorted(p.name for p in (w.srv / "auto-arm").iterdir()) == ["decisions", "requester", "suspended"], (
        "no temporary file"
    )
    ev = w.decision()["evidence"]["not_suspended"]
    assert (ev["value"], ev["execution"], ev["host"]) == ("present", "absent", "present")


@pytest.mark.parametrize("case", ["eod-mismatch", "eod-failed", "eod-not-json", "eod-of-another-day", "eod-a-link"])
def test_a_reconcile_result_that_is_there_and_bad_writes_no_marker(w: World, case: str) -> None:
    """A mismatch is execution's stop, with execution's marker. The host's marker is for the missing result alone."""
    RED[case][2](w)
    assert w.decide().rc == 3 and not (w.srv / HOST_MARKER).exists()
    assert reds(w.decision()) == ["previous_reconcile_ok"]


def test_a_green_night_and_a_closed_day_write_no_marker(tmp_path: Path) -> None:
    w = World(tmp_path)
    assert w.decide().rc == 0 and not (w.srv / HOST_MARKER).exists()
    closed = World(tmp_path / "closed", day=CLOSED, prev="2026-12-31")
    (closed.srv / "execution/eod/2026-12-31.json").unlink()
    assert closed.decide().rc == 4 and not (closed.srv / "auto-arm").exists()


def next_session(w: World) -> World:
    """The world one session on: the marker of the day before is still there, and that day reconciled OK."""
    nxt = World(w.tmp / "next", day="2026-12-29", prev=DAY)
    shutil.copytree(w.srv / "auto-arm", nxt.srv / "auto-arm")
    return nxt


def test_the_marker_keeps_the_next_nights_red_until_the_owner_switches_on_again(w: World) -> None:
    (w.srv / EOD).unlink()
    w.decide()
    nxt = next_session(w)
    assert nxt.decide().rc == 3, "the standing yes is older than the marker"
    assert reds(nxt.decision()) == ["not_suspended"] and host_marker(nxt)["of"] == PREV
    ev = nxt.decision()["evidence"]["not_suspended"]
    assert (ev["value"], ev["execution"], ev["host"]) == ("present", "absent", "present")
    assert host_marker(nxt)["ts"] == iso(w.now), "and the marker is left as it was written"


def test_a_new_standing_yes_later_than_the_marker_ends_it(w: World) -> None:
    (w.srv / EOD).unlink()
    w.decide()
    nxt = next_session(w)
    nxt.state(granted_at=iso(w.now + 1))
    assert nxt.decide().rc == 0, nxt.decision()["red"]
    assert not (nxt.srv / HOST_MARKER).exists(), "removed by that rule, in the decision step"
    assert nxt.decision()["evidence"]["not_suspended"]["host"] == "over"


@pytest.mark.parametrize(
    "over",
    [
        {"granted_at": T_MARKED},
        {"granted_at": iso(epoch(PREV, "09:39:59"))},
        {"granted_at": T_YES_AFTER, "granted": False},
        {"granted_at": None},
        {"granted_at": "2026-12-24T20:15:00"},
        {"granted_at": T_YES_AFTER, "ny_date": PREV},
        {"granted_at": T_YES_AFTER, "ts": iso(epoch(DAY, "09:38:00"))},
    ],
    ids=["the-same-second", "earlier", "not-granted", "no-time", "time-without-offset", "another-day", "a-stale-state"],
)
def test_nothing_but_a_later_standing_yes_read_now_ends_the_marker(w: World, over: Night) -> None:
    w.put(HOST_MARKER, json.dumps({"code": "NO_RECONCILE_RESULT", "ts": T_MARKED, "of": "2026-12-23"}))
    w.state(**over)
    assert w.decide().rc == 3
    assert w.decision()["items"]["not_suspended"] is False and (w.srv / HOST_MARKER).exists()


def test_the_api_not_read_leaves_the_marker(w: World) -> None:
    w.put(HOST_MARKER, json.dumps({"code": "NO_RECONCILE_RESULT", "ts": T_MARKED, "of": "2026-12-23"}))
    (w.stub / "out.auto-arm-state").write_text("")
    assert w.decide().rc == 3 and (w.srv / HOST_MARKER).exists()
    assert reds(w.decision()) == ["not_suspended", "figures_match"]


@pytest.mark.parametrize("text", ["", "suspended", "{", '{"code":"X"}', '{"ts":"2026-12-24T09:40:00"}', '{"ts":7}'])
def test_a_marker_that_cannot_be_read_is_never_ended_by_a_new_yes(w: World, text: str) -> None:
    """It stays, and it stays red: the owner removes it with his one command on the host."""
    w.put(HOST_MARKER, text)
    w.state(granted_at=iso(w.now - 60))
    assert w.decide().rc == 3
    assert w.decision()["evidence"]["not_suspended"]["value"] == "unreadable"
    assert (w.srv / HOST_MARKER).read_text() == text


def test_a_marker_that_is_over_ends_the_hosts_marker_alone(w: World) -> None:
    """Execution's marker is execution's to remove, by the same rule. Here it is read: present is red."""
    w.put(HOST_MARKER, json.dumps({"code": "NO_RECONCILE_RESULT", "ts": T_MARKED, "of": "2026-12-23"}))
    w.put(MARKER, json.dumps({"code": "LATCH", "ts": T_MARKED}))
    w.state(granted_at=T_YES_AFTER)
    assert w.decide().rc == 3 and reds(w.decision()) == ["not_suspended"]
    assert (w.srv / MARKER).exists() and not (w.srv / HOST_MARKER).exists()
    ev = w.decision()["evidence"]["not_suspended"]
    assert (ev["value"], ev["execution"], ev["host"]) == ("present", "present", "over")


def test_a_second_look_the_same_morning_does_not_undo_a_new_yes(w: World) -> None:
    """The result is still missing at a second look, after the owner switched on again: the marker is not written
    anew with a later time. The night stays red on the missing result; tomorrow is the owner's."""
    (w.srv / EOD).unlink()
    w.decide()
    first = host_marker(w)
    w.clock("09:45:00")
    w.green()
    (w.srv / EOD).unlink()
    w.state(granted_at=iso(epoch(DAY, "09:43:00")))
    assert w.decide().rc == 3
    assert reds(w.decision()) == ["previous_reconcile_ok"], "the marker is over; the missing result is not"
    assert host_marker(w) == first


def test_a_missing_result_of_a_later_session_is_a_new_marker(w: World) -> None:
    w.put(HOST_MARKER, json.dumps({"code": "NO_RECONCILE_RESULT", "ts": T_MARKED, "of": "2026-12-23"}))
    w.state(granted_at=T_YES_AFTER)
    (w.srv / EOD).unlink()
    assert w.decide().rc == 3
    assert host_marker(w) == {"code": "NO_RECONCILE_RESULT", "ts": iso(w.now), "of": PREV}
    assert w.decision()["items"]["not_suspended"] is False, "newer than the standing yes"


def test_a_marker_that_cannot_be_written_is_red(w: World) -> None:
    (w.srv / EOD).unlink()
    (w.srv / HOST_MARKER).mkdir(parents=True)
    assert w.decide().rc == 3
    assert w.decision()["evidence"]["not_suspended"]["value"] == "unreadable"


def marker_over(marker: str, state: str) -> bool:
    """qd_arm_marker_over, the one comparison, asked alone."""
    script = '. "$1"; qd_arm_marker_over "$2" "$3"'
    lib = str(ROOT / "bin" / "qd-lib.sh")
    r = subprocess.run(["bash", "-c", script, "_", lib, marker, state], capture_output=True, text=True, timeout=30)
    assert r.returncode in (0, 1) and r.stdout == "", r.stderr
    return r.returncode == 0


def _yes(at: Any, granted: Any = True) -> str:
    return json.dumps({"granted": granted, "granted_at": at})


OVER = {
    "a-second-later": ('{"ts":"2026-12-24T14:40:00+00:00"}', _yes("2026-12-24T14:40:01+00:00"), True),
    "later-in-another-offset": ('{"ts":"2026-12-24T09:40:00-05:00"}', _yes("2026-12-24T14:40:01Z"), True),
    "later-with-a-fraction": ('{"ts":"2026-12-24T14:40:00.900000+00:00"}', _yes("2026-12-24T14:40:01.100+00:00"), True),
    "days-later": ('{"code":"X","ts":"2026-12-24T14:40:00+00:00"}', _yes("2026-12-27T23:00:00+00:00"), True),
    "the-same-second": ('{"ts":"2026-12-24T14:40:00+00:00"}', _yes("2026-12-24T14:40:00+00:00"), False),
    "the-same-second-by-fractions": (
        '{"ts":"2026-12-24T14:40:00.1+00:00"}',
        _yes("2026-12-24T14:40:00.9+00:00"),
        False,
    ),
    "earlier": ('{"ts":"2026-12-24T14:40:00+00:00"}', _yes("2026-12-24T14:39:59+00:00"), False),
    "earlier-by-its-offset": ('{"ts":"2026-12-24T14:40:00+00:00"}', _yes("2026-12-24T14:41:00+05:00"), False),
    "not-granted": ('{"ts":"2026-12-24T14:40:00+00:00"}', _yes("2026-12-27T23:00:00+00:00", False), False),
    "granted-as-text": ('{"ts":"2026-12-24T14:40:00+00:00"}', _yes("2026-12-27T23:00:00+00:00", "true"), False),
    "granted-as-a-number": ('{"ts":"2026-12-24T14:40:00+00:00"}', _yes("2026-12-27T23:00:00+00:00", 1), False),
    "no-granted-at": ('{"ts":"2026-12-24T14:40:00+00:00"}', '{"granted": true}', False),
    "granted-at-null": ('{"ts":"2026-12-24T14:40:00+00:00"}', _yes(None), False),
    "granted-at-a-number": ('{"ts":"2026-12-24T14:40:00+00:00"}', _yes(1798400000), False),
    "granted-at-without-offset": ('{"ts":"2026-12-24T14:40:00+00:00"}', _yes("2026-12-27T23:00:00"), False),
    "granted-at-a-date": ('{"ts":"2026-12-24T14:40:00+00:00"}', _yes("2026-12-27"), False),
    "marker-empty": ("", _yes("2026-12-27T23:00:00+00:00"), False),
    "marker-not-json": ("suspended", _yes("2026-12-27T23:00:00+00:00"), False),
    "marker-a-list": ('["2026-12-24T14:40:00+00:00"]', _yes("2026-12-27T23:00:00+00:00"), False),
    "marker-without-a-time": ('{"code":"X"}', _yes("2026-12-27T23:00:00+00:00"), False),
    "marker-time-null": ('{"ts":null}', _yes("2026-12-27T23:00:00+00:00"), False),
    "marker-time-a-number": ('{"ts":0}', _yes("2026-12-27T23:00:00+00:00"), False),
    "marker-time-without-offset": ('{"ts":"2026-12-24T14:40:00"}', _yes("2026-12-27T23:00:00+00:00"), False),
    "marker-two-documents": ('{"ts":"2026-12-24T14:40:00+00:00"} {}', _yes("2026-12-27T23:00:00+00:00"), False),
    "state-empty": ('{"ts":"2026-12-24T14:40:00+00:00"}', "", False),
    "state-not-json": ('{"ts":"2026-12-24T14:40:00+00:00"}', "granted", False),
    "state-a-list": ('{"ts":"2026-12-24T14:40:00+00:00"}', "[true]", False),
}


@pytest.mark.parametrize("case", OVER)
def test_a_marker_is_over_only_when_a_standing_yes_was_given_later_than_it(case: str) -> None:
    marker, state, over = OVER[case]
    assert marker_over(marker, state) is over


def test_no_host_command_clears_a_marker() -> None:
    """Not qd-kill clear, not any other helper: execution removes its own marker, and the decision step the host's,
    each by the one rule. The owner's one command for a marker that cannot be read is in the runbook."""
    for script in sorted((ROOT / "bin").glob("qd-*")):
        text = script.read_text()
        if script.name == "qd-arm-decide":
            assert "QD_ARM_SUSPENDED" in text and "qd_arm_marker_over" in text
            continue
        if script.name == "qd-lib.sh":  # its one reader, for the decision and for the looks after it: it only looks
            reader = text[text.index("qd_arm_their_marker() {") :]
            reader = reader[: reader.index("\n}\n")]
            assert reader.count("auto-arm-suspended") == 1
            assert not re.search(r"\b(rm|mv|cp|touch|truncate|install|tee|ln)\b|>", reader)
            text = text.replace(reader, "")
        assert "auto-arm-suspended" not in text and "auto-arm/suspended" not in text, script.name
        if script.name != "qd-lib.sh":  # the library gives the host's marker its name and holds the one rule
            assert "QD_ARM_SUSPENDED" not in text and "qd_arm_marker_over" not in text, script.name
    kill = (ROOT / "bin" / "qd-kill").read_text()
    assert "auto-arm" not in kill and "suspended" not in kill
    decide = (ROOT / "bin" / "qd-arm-decide").read_text()
    assert "auto-arm-suspended" in decide, "execution's marker is read there"
    code = [x for x in decide.splitlines() if not x.lstrip().startswith("#")]
    removals = [x for x in code if re.search(r"\brm\b|\bunlink\b|\bmv\b|>\s*\"", x) and "EXEC" in x]
    assert removals == [], "and nothing there removes or rewrites a file of execution's"
    runbook = (ROOT / "docs" / "runbooks" / "auto-arm.md").read_text()
    assert "sudo rm /srv/quantdesk/auto-arm/suspended" in runbook


# ---- the calendar: the session, its kind and close, and the previous session


def test_a_closed_day_writes_no_decision(tmp_path: Path) -> None:
    w = World(tmp_path, day=CLOSED, prev="2026-12-31")
    r = w.decide()
    assert (r.rc, r.stdout) == (4, "closed"), r.out
    assert not w.decisions.exists() and w.calls("auto-arm-state") == 0


def test_a_day_the_calendar_now_calls_closed_keeps_no_earlier_decision(tmp_path: Path) -> None:
    w = World(tmp_path, day=CLOSED, prev="2026-12-31")
    w.put(f"auto-arm/decisions/{CLOSED}.json", '{"green": true}')
    assert w.decide().rc == 4 and not w.decision_path.exists()


HALF_DAY, BEFORE_HALF = "2026-12-24", "2026-12-23"


def test_a_half_day_is_never_green_and_says_so_with_its_own_word(tmp_path: Path) -> None:
    """Every other item is green and the standing yes is given: a half day is a session, and is left to the owner."""
    w = World(tmp_path, day=HALF_DAY, prev=BEFORE_HALF)
    r = w.decide()
    assert (r.rc, r.stdout) == (3, "red"), r.out
    doc = w.decision()
    assert doc["green"] is False and reds(doc) == ["session_today"] == doc["red"]
    assert doc["evidence"]["session_today"]["value"] == "half_day"
    assert doc["session_kind"] is None and doc["session_close"] is None, "as for every session that is not armed"
    assert doc["evidence"]["previous_reconcile_ok"]["of"] == BEFORE_HALF, "the rest is measured as on any day"


def test_a_full_day_is_green_with_its_kind_and_close(w: World) -> None:
    r = w.decide()
    assert (r.rc, r.stdout) == (0, "green"), r.out
    doc = w.decision()
    assert doc["evidence"]["session_today"]["value"] == "full"
    assert (doc["session_kind"], doc["session_close"]) == ("full", f"{DAY}T16:00:00-05:00")


@pytest.mark.parametrize("close", ["2027-07-07T16:00:00-04:00", "2027-07-07T20:00:00+00:00"], ids=["new-york", "utc"])
def test_a_full_day_in_summer_time_is_green(tmp_path: Path, close: str) -> None:
    """16:00 New York is four hours behind UTC in summer, five in winter: the same full session."""
    w = World(tmp_path, day="2027-07-07", prev="2027-07-06")
    answer = calendar_answer(w.day, ["2027-07-06", "2027-07-07", "2027-07-08"])
    assert "2027-07-07T16:00:00-04:00" in answer
    r = w.decide(STUB_CURL_ANSWER=answer.replace("2027-07-07T16:00:00-04:00", close))
    assert (r.rc, r.stdout) == (0, "green"), r.out
    doc = w.decision()
    assert doc["evidence"]["session_today"]["value"] == "full"
    assert (doc["session_kind"], doc["session_close"]) == ("full", close)


def test_the_close_is_a_time_with_an_offset_today_and_is_written_as_the_calendar_gave_it(w: World) -> None:
    """The api ends the arming at this close, and refuses one that is not today, past, or later than 16:00 New York.
    A close given in UTC is today's 16:00 all the same."""
    r = w.decide(**_today(f'"close": "{DAY}T21:00:00+00:00", "half_day": false'))
    assert r.rc == 0, r.out
    doc = w.decision()
    assert (doc["session_kind"], doc["session_close"]) == ("full", f"{DAY}T21:00:00+00:00")
    assert set(doc) == {
        *("schema", "ny_date", "ts", "green", "red", "session_kind", "session_close"),
        *("account_ref", "figures_sha256", "items", "evidence"),
    }, "flat fields, and no other"


@pytest.mark.parametrize(
    ("at", "day", "prev", "word"),
    [
        ("15:59:59", DAY, PREV, "full"),
        ("16:00:00", DAY, PREV, "over"),
        ("12:59:59", HALF_DAY, BEFORE_HALF, "half_day"),
        ("13:00:00", HALF_DAY, BEFORE_HALF, "over"),
    ],
)
def test_a_session_that_is_over_is_red(tmp_path: Path, at: str, day: str, prev: str, word: str) -> None:
    """From the close on (13:00 on a half day) there is no session left to arm: red, with no kind and no close."""
    w = World(tmp_path, day=day, at=at, prev=prev)
    r = w.decide()
    assert r.rc == (0 if word == "full" else 3), r.out
    doc = w.decision()
    assert doc["evidence"]["session_today"]["value"] == word
    if word == "full":
        assert doc["session_close"] is not None
    else:
        assert reds(doc) == ["session_today"]
        assert doc["session_kind"] is None and doc["session_close"] is None


TODAY_ROW = f'"close": "{DAY}T16:00:00-05:00", "half_day": false'


def _today(row: str) -> dict[str, str]:
    return {"STUB_CURL_ANSWER": calendar_answer(DAY).replace(TODAY_ROW, row)}


def _covers(start: str, end: str) -> dict[str, str]:
    """The calendar says for which days it speaks, and today is not one of them: no row today is then no closed day."""
    body = json.loads(calendar_answer(DAY, [s for s in SESSIONS if s != DAY]).removesuffix("\n200"))
    return {"STUB_CURL_ANSWER": json.dumps({**body, "covers": {"start": start, "end": end}}) + "\n200"}


CAL_BAD = {
    "covers-ending-before-today": _covers("2026-12-01", "2026-12-27"),
    "covers-beginning-after-today": _covers("2026-12-29", "2027-01-31"),
    "no-answer": {"STUB_CURL_EXIT": "28"},
    "http-503": {"STUB_CURL_ANSWER": calendar_answer(DAY, code=503)},
    "not-json": {"STUB_CURL_ANSWER": "<html>\n200"},
    "another-range": {"STUB_CURL_ANSWER": calendar_answer("2026-12-21")},
    "no-row-today-and-none-after": {"STUB_CURL_ANSWER": calendar_answer(DAY, [s for s in SESSIONS if s < DAY])},
    "no-row-today-and-none-before": {"STUB_CURL_ANSWER": calendar_answer(DAY, [s for s in SESSIONS if s > DAY])},
    "no-row-before-today": {"STUB_CURL_ANSWER": calendar_answer(DAY, [s for s in SESSIONS if s >= DAY])},
    "two-rows-today": {"STUB_CURL_ANSWER": calendar_answer(DAY, [*SESSIONS, DAY])},
    "today-without-a-close": _today('"close": null, "half_day": false'),
    "today-closing-another-day": _today('"close": "2026-12-29T16:00:00-05:00", "half_day": false'),
    "today-half-day-not-a-boolean": _today(f'"close": "{DAY}T16:00:00-05:00", "half_day": "no"'),
    "today-a-full-day-closing-at-1300": _today(f'"close": "{DAY}T13:00:00-05:00", "half_day": false'),
    "today-a-full-day-closing-a-second-early": _today(f'"close": "{DAY}T15:59:59-05:00", "half_day": false'),
    "today-close-without-an-offset": _today(f'"close": "{DAY}T16:00:00", "half_day": false'),
    "today-closing-after-1600": _today(f'"close": "{DAY}T16:00:01-05:00", "half_day": false'),
    "today-closing-after-1600-given-in-utc": _today(f'"close": "{DAY}T23:30:00+00:00", "half_day": false'),
    "today-closing-on-another-new-york-day": _today('"close": "2026-12-29T02:00:00+00:00", "half_day": false'),
    "today-a-half-day-without-a-close": _today('"close": null, "half_day": true'),
}
# Only today's own row is bad, and the rest of the answer is good: the session before today is known all the same.
ROW_BAD = [c for c in CAL_BAD if c.startswith("today-") or c == "two-rows-today"]
ANSWER_BAD = [c for c in CAL_BAD if c not in ROW_BAD]


@pytest.mark.parametrize("case", CAL_BAD)
def test_a_calendar_that_cannot_be_read_is_red_never_closed_and_never_open(w: World, case: str) -> None:
    assert TODAY_ROW in calendar_answer(DAY)
    r = w.decide(**CAL_BAD[case])
    assert (r.rc, r.stdout) == (3, "red"), r.out
    doc = w.decision()
    assert doc["items"]["session_today"] is False and doc["evidence"]["session_today"]["value"] == "unreadable"
    assert doc["session_kind"] is None and doc["session_close"] is None, "no session kind or close is made up"
    before = doc["evidence"]["previous_reconcile_ok"]
    if case in ROW_BAD:
        assert (before["value"], before["of"]) == ("ok", PREV), "the previous session is looked at as on any day"
    else:
        assert doc["items"]["previous_reconcile_ok"] is False, "nor a previous session"
        assert before["value"] == "unreadable" and "of" not in before
    assert reds(doc)[0] == "session_today" and "last_score_ok" in reds(doc)


def test_a_day_whose_row_disagrees_with_itself_requests_nothing(w: World) -> None:
    """No half day by its flag, and a close at 13:00: which of the two is right is not known."""
    green_night(w)
    r = w.night(**CAL_BAD["today-a-full-day-closing-at-1300"])
    assert r.rc == 0 and w.outcome()["outcome"] == "did_not_arm", r.out
    assert w.outcome()["reasons"][0] == "session_today"
    assert len(r.telegram) == 1 and f"{DAY}: market calendar not readable; " in r.telegram[0]
    assert w.calls("auto-arm-request") == 0 and not w.confirm_path.exists()


@pytest.mark.parametrize("there", [True, False], ids=["result-there", "result-missing"])
def test_what_the_owner_reads_when_only_todays_row_is_bad(w: World, there: bool) -> None:
    """The previous session's result is named only when something is wrong with it, and then by what is."""
    green_night(w)
    if not there:
        (w.srv / EOD).unlink()
    r = w.night(**CAL_BAD["today-a-full-day-closing-at-1300"])
    assert r.rc == 0 and w.outcome()["outcome"] == "did_not_arm", r.out
    assert len(r.telegram) == 1 and w.calls("auto-arm-request") == 0
    said = r.telegram[0]
    assert f"{DAY}: market calendar not readable; " in said
    assert "the last session's score not known: market calendar not readable" in said
    assert "previous session's reconcile result not readable" not in said
    assert ("previous session's reconcile" in said) is not there
    assert ("previous session's reconcile result missing" in said) is not there


@pytest.mark.parametrize("close", ["13:00:00", "14:30:00", "16:00:00"])
def test_a_day_marked_as_a_half_day_is_one_whatever_its_close(w: World, close: str) -> None:
    r = w.decide(**_today(f'"close": "{DAY}T{close}-05:00", "half_day": true'))
    assert r.rc == 3 and reds(w.decision()) == ["session_today"], r.out
    assert w.decision()["evidence"]["session_today"]["value"] == "half_day"


@pytest.mark.parametrize("case", ROW_BAD)
def test_a_missing_result_before_a_day_with_a_bad_row_keeps_the_next_night_red(w: World, case: str) -> None:
    (w.srv / EOD).unlink()
    assert w.decide(**CAL_BAD[case]).rc == 3, "red on the day itself"
    nxt = next_session(w)
    assert nxt.decide().rc == 3, "and on the next session"
    assert reds(nxt.decision()) == ["not_suspended"]
    assert host_marker(w) == {"code": "NO_RECONCILE_RESULT", "ts": iso(w.now), "of": PREV}
    doc = w.decision()
    assert doc["evidence"]["session_today"]["value"] == "unreadable"
    assert doc["evidence"]["previous_reconcile_ok"]["value"] == "missing"
    assert doc["session_kind"] is None and doc["session_close"] is None


@pytest.mark.parametrize("case", ["two-rows-today", "today-a-full-day-closing-at-1300"])
def test_a_bad_row_with_the_result_there_is_red_for_that_day_alone(w: World, case: str) -> None:
    assert w.decide(**CAL_BAD[case]).rc == 3
    assert reds(w.decision()) == ["session_today", "last_score_ok"] and not (w.srv / HOST_MARKER).exists()
    assert next_session(w).decide().rc == 0


@pytest.mark.parametrize("case", ANSWER_BAD)
def test_an_answer_that_is_bad_as_a_whole_names_no_session(w: World, case: str) -> None:
    (w.srv / EOD).unlink()
    assert w.decide(**CAL_BAD[case]).rc == 3 and not (w.srv / HOST_MARKER).exists()
    assert "of" not in w.decision()["evidence"]["previous_reconcile_ok"]


@pytest.mark.parametrize("there", [True, False], ids=["result-there", "result-missing"])
def test_a_half_day_looks_at_the_session_before_it_as_any_day(tmp_path: Path, there: bool) -> None:
    w = World(tmp_path, day=HALF_DAY, prev=BEFORE_HALF)
    if not there:
        (w.srv / f"execution/eod/{BEFORE_HALF}.json").unlink()
    assert w.decide().rc == 3
    doc = w.decision()
    assert doc["evidence"]["session_today"]["value"] == "half_day"
    assert reds(doc) == ["session_today"] + ([] if there else ["previous_reconcile_ok", "not_suspended"])
    assert (w.srv / HOST_MARKER).exists() is not there


@pytest.mark.parametrize("there", [True, False], ids=["result-there", "result-missing"])
@pytest.mark.parametrize("yes", ["older", "newer"])
def test_a_bad_row_and_a_marker_of_another_session(w: World, yes: str, there: bool) -> None:
    """With the previous session's result there it stays as it is, in force or over. A result that is missing gets its
    own marker in its place, as on any day."""
    old = json.dumps({"code": "NO_RECONCILE_RESULT", "ts": T_MARKED, "of": "2026-12-23"})
    w.put(HOST_MARKER, old)
    if yes == "newer":
        w.state(granted_at=T_YES_AFTER)
    if not there:
        (w.srv / EOD).unlink()
    assert w.decide(**CAL_BAD["today-a-full-day-closing-at-1300"]).rc == 3
    if not there:
        assert host_marker(w) == {"code": "NO_RECONCILE_RESULT", "ts": iso(w.now), "of": PREV}
    else:
        assert (w.srv / HOST_MARKER).read_text() == old
    assert w.decision()["items"]["not_suspended"] is (yes == "newer" and there)
    nxt = next_session(w)
    if yes == "newer":
        nxt.state(granted_at=T_YES_AFTER)
    assert nxt.decide().rc == (0 if yes == "newer" and there else 3)


@pytest.mark.parametrize(
    "odd",
    [{"granted": False, "granted_at": T_YES_AFTER}, {"granted": True, "granted_at": None}],
    ids=["not-granted-with-a-time", "granted-without-a-time"],
)
def test_a_bad_row_and_a_yes_that_is_not_shown_whole_keep_the_next_night_red(w: World, odd: Night) -> None:
    """The older marker ends with that yes as soon as it is shown whole. The missing result has a marker of its own."""
    w.put(HOST_MARKER, json.dumps({"code": "NO_RECONCILE_RESULT", "ts": T_MARKED, "of": "2026-12-23"}))
    w.state(**odd)
    (w.srv / EOD).unlink()
    assert w.decide(**CAL_BAD["today-a-full-day-closing-at-1300"]).rc == 3, "red on the day itself"
    nxt = next_session(w)
    nxt.state(granted_at=T_YES_AFTER)
    assert nxt.decide().rc == 3, "and on the next session"
    assert reds(nxt.decision()) == ["not_suspended"]
    assert host_marker(w) == {"code": "NO_RECONCILE_RESULT", "ts": iso(w.now), "of": PREV}


def test_a_bad_row_and_a_state_that_cannot_be_read_get_the_new_marker(w: World) -> None:
    """Whether the old marker is over is then not known, so it is not relied on."""
    w.put(HOST_MARKER, json.dumps({"code": "NO_RECONCILE_RESULT", "ts": T_MARKED, "of": "2026-12-23"}))
    w.state(text="{}")
    (w.srv / EOD).unlink()
    assert w.decide(**CAL_BAD["today-a-full-day-closing-at-1300"]).rc == 3
    assert host_marker(w) == {"code": "NO_RECONCILE_RESULT", "ts": iso(w.now), "of": PREV}


def test_the_helper_that_fails_open_is_never_what_decides(w: World) -> None:
    """qd-session-today lets a job run on every error: right for a check, wrong for an arming."""
    assert w.decide(STUB_CURL_EXIT="28").rc == 3
    assert not (w.stub / "session-today.called").exists()
    for script in ("qd-arm-decide", "qd-auto-arm"):
        code = [x for x in (ROOT / "bin" / script).read_text().splitlines() if not x.lstrip().startswith("#")]
        assert not any("qd-session-today" in x for x in code), script


def test_the_previous_session_comes_from_the_calendar_not_from_the_newest_file(w: World) -> None:
    """Monday after a holiday: Friday's file is there (the job runs on holidays too) and says OK. Thursday's is the
    one that counts."""
    friday = {"date": HOLIDAY_FILE_DAY, "ran_at": iso(epoch(HOLIDAY_FILE_DAY, "16:45:00")), "code": "OK"}
    w.put(f"execution/eod/{HOLIDAY_FILE_DAY}.json", friday)
    (w.srv / EOD).unlink()
    assert w.decide().rc == 3
    doc = w.decision()
    assert reds(doc) == ["previous_reconcile_ok", "not_suspended"]
    assert doc["evidence"]["previous_reconcile_ok"]["of"] == PREV


AUTUMN, SPRING = (
    "2026-11-01",
    "2027-03-14",
)  # the clocks change: New York is UTC-5 at 16:00 on the first, UTC-4 on the second


@pytest.mark.parametrize(
    ("day", "prev", "ran_at", "good"),
    [
        # a full day before it
        ("2026-12-29", "2026-12-28", "2026-12-28T15:59:59-05:00", False),
        ("2026-12-29", "2026-12-28", "2026-12-28T20:59:59.999999+00:00", False),
        ("2026-12-29", "2026-12-28", "2026-12-28T16:00:00-05:00", True),
        ("2026-12-29", "2026-12-28", "2026-12-28T00:10:00-05:00", False),
        # a half day before it: its session is over at 13:00, and the job still runs at 16:45
        (DAY, PREV, f"{PREV}T13:30:00-05:00", False),
        (DAY, PREV, f"{PREV}T15:59:59-05:00", False),
        (DAY, PREV, f"{PREV}T16:00:00-05:00", True),
        # written after midnight for the day before, and days later
        ("2026-12-29", "2026-12-28", "2026-12-29T00:10:00-05:00", True),
        (DAY, PREV, "2026-12-26T09:00:00-05:00", True),
        # the days the clocks change (Sundays: no real session, the arithmetic is what is tested)
        ("2026-11-02", AUTUMN, "2026-11-01T20:59:59+00:00", False),
        ("2026-11-02", AUTUMN, "2026-11-01T21:00:00+00:00", True),
        ("2027-03-15", SPRING, "2027-03-14T19:59:59+00:00", False),
        ("2027-03-15", SPRING, "2027-03-14T20:00:00+00:00", True),
    ],
)
def test_the_reconcile_counts_only_when_it_ran_after_the_close_of_its_day(
    tmp_path: Path, day: str, prev: str, ran_at: str, good: bool
) -> None:
    """At or after 16:00 New York on the session's own date, or later: an OK of a run by hand before that says nothing
    about the day, and stands when the 16:45 run never wrote."""
    w = World(tmp_path, day=day, prev=prev)
    after = (dt.date.fromisoformat(day) + dt.timedelta(days=1)).isoformat()
    w.env["STUB_CURL_ANSWER"] = calendar_answer(day, [prev, day, after])
    w.edit(f"execution/eod/{prev}.json", ran_at=ran_at)
    r = w.decide()
    doc = w.decision()
    assert doc["evidence"]["previous_reconcile_ok"]["of"] == prev, r.out
    assert doc["items"]["previous_reconcile_ok"] is good and not (w.srv / HOST_MARKER).exists()
    assert doc["evidence"]["previous_reconcile_ok"]["value"] == ("ok" if good else "before_close")


def test_the_reconcile_job_runs_after_that_hour_on_every_weekday_half_days_too() -> None:
    jobs = yaml.safe_load((ROOT / "jobs" / "execution.yaml").read_text())["jobs"]
    (job,) = [j for j in jobs if j["name"] == "eod-reconcile"]
    assert job["calendar"] == "Mon..Fri 16:45", "one time for every weekday, with no other for a half day"


def test_a_bad_newest_file_of_a_day_without_a_session_does_not_matter(w: World) -> None:
    w.put(f"execution/eod/{HOLIDAY_FILE_DAY}.json", {"date": HOLIDAY_FILE_DAY, "code": "EOD_RECONCILE_FAILED"})
    assert w.decide().rc == 0


def test_the_time_or_the_zone_unreadable_writes_nothing_and_is_not_green(w: World) -> None:
    (w.stub / "clock").write_text("fail")
    r = w.decide()
    assert r.rc not in (0, 3, 4) and r.stdout == "" and not w.decision_path.exists()
    w.clock("09:40:00")
    (w.stub / "zone").write_text("UTC")  # a host without the zone data answers in UTC
    r = w.decide()
    assert r.rc not in (0, 3, 4) and r.stdout == "" and not w.decision_path.exists()


# ---- what the file may hold


def test_nothing_read_from_another_services_file_is_copied_into_the_decision(w: World) -> None:
    """No secret, account number, symbol or price: only this step's own words, whole numbers, dates and the hash."""
    w.put(HOST_MARKER, json.dumps({"code": "ZZZQ", "ts": T_MARKED, "of": "PA3ZZZ000042", "note": "123.45"}))
    w.edit(EOD, code="ZZZQ", note="PA3ZZZ000042", compared="123.45")
    w.edit(PAGER, channels={"pushover": "ZZZQ", "telegram": "123.45"})
    w.health(status="ZZZQ261231C00500000", reconcile="PA3ZZZ000042")
    w.edit(FLAT, positions="ZZZQ", working_orders=123.45)
    w.edit(PIPE, fails="ZZZQ 123.45")
    w.put(f"{LATCHES}/day", json.dumps({"key": "ZZZQ", "code": "PA3ZZZ000042"}))
    w.put("control/ROOT", json.dumps({"reason_code": "ZZZQ", "actor": "PA3ZZZ000042"}))
    w.put(MARKER, "ZZZQ 123.45 PA3ZZZ000042")
    w.state(grant_figures_sha256="ZZZQ", granted_at="PA3ZZZ000042", night={"note": "123.45"})
    show = "Result=ZZZQ\nExecMainStatus=PA3ZZZ000042\nExecMainExitTimestamp=123.45\n"
    (w.stub / f"show.{CHECK_UNIT}").write_text(show)
    (w.stub / "chrony").write_text("System time     : ZZZQ seconds\nLeap status     : PA3ZZZ000042\n")
    r = w.decide()
    assert r.rc == 3
    text = w.decision_path.read_text()
    for planted in (*PLANTED, KEY, "fake-token"):
        assert planted not in text and planted not in r.out, planted
    assert socket.gethostname() not in text and str(w.srv) not in text


def test_the_figures_themselves_never_leave_the_owners_file(w: World) -> None:
    r = w.decide()
    text = w.decision_path.read_text()
    assert "budgets" not in text and "nonce" not in text and "ab" * 32 not in text
    assert w.decision()["figures_sha256"] == FIGURES_SHA, "the hash alone, of the six figures in one spelling"
    assert "budgets" not in r.out and "ab" * 32 not in r.out
    assert FIGURES_SHA not in (w.stub / "docker.log").read_text(), "and nothing of them goes to a container"


def test_a_red_night_with_no_readable_figures_carries_no_hash(w: World) -> None:
    (w.srv / FIG).unlink()
    w.decide()
    assert w.decision()["figures_sha256"] is None


def test_a_second_run_replaces_the_days_file_whole(w: World) -> None:
    w.put(BLOCK, "{}")
    assert w.decide().rc == 3
    (w.srv / BLOCK).unlink()
    w.clock("09:41:00")
    w.green()
    assert w.decide().rc == 0
    assert [p.name for p in w.decisions.iterdir()] == [f"{DAY}.json"]
    assert w.decision()["green"] is True and w.decision()["ts"] == iso(w.now)


def test_a_decision_that_cannot_be_written_is_not_green(w: World) -> None:
    (w.srv / "auto-arm").write_text("in the way")
    r = w.decide()
    assert r.rc not in (0, 3, 4) and r.stdout == ""


def test_the_decision_takes_no_argument_and_has_no_switch(w: World) -> None:
    for arg in ("--dry-run", "--force", "green", "--date=2026-12-28"):
        r = w.run("qd-arm-decide", arg)
        assert r.rc == 2 and not w.decision_path.exists(), arg


# =====================================================================================================================
# the unit: one night
# =====================================================================================================================

ARMED = {"attempted": True, "armed": True, "taken": True, "judged": True}
WITHDRAWN = {"attempted": True, "armed": False, "taken": False, "judged": True}
REFUSED = {"attempted": True, "refused": True, "armed": False, "taken": False, "judged": True}
ARMED_TOLD = "QuantDesk INFO: automatic arming: armed | "
DID_NOT_ARM = "QuantDesk NOTICE: automatic arming: did not arm |"
NOT_KNOWN = "QuantDesk NOTICE: automatic arming: not known |"
NOT_READ = "the control service could not be read after 09:59"
Night = dict[str, Any]


def told_armed(r: Result) -> bool:
    """The one message of a night that armed: quiet, on Telegram alone, and nothing beside it."""
    return len(r.telegram) == 1 and r.telegram[0].startswith(ARMED_TOLD) and r.telegram[0].endswith("silent=true")


def green_night(w: World, late: Night | None = None, sent: Night | None = None) -> None:
    """The api's state as the requester's container prints it: at the decision, from the request on, and after 09:59.
    Before 09:59 the api has not judged its deadline yet."""
    late = ARMED if late is None else late
    w.state()
    w.state("sent", night={**late, "judged": False} if sent is None else sent)
    w.state("late", night=late)


def test_a_green_night_arms_once_and_is_confirmed_from_the_api_after_its_deadline(w: World) -> None:
    green_night(w)
    r = w.night()
    assert r.rc == 0, r.out
    assert w.started_at("auto-arm-request") == ["09:48:05"], "one start, no earlier than the api's window"
    assert w.started_at("auto-arm-state") == ["09:40:00", "09:47:00", "09:48:35", "09:59:30"]
    doc = w.outcome()
    assert doc["schema"] == "quantdesk-infra/arm-outcome@1" and doc["ny_date"] == DAY
    assert (doc["outcome"], doc["reasons"], doc["confirmed"]) == ("armed_confirmed", [], True)
    assert (doc["request"], doc["message"], doc["ping"]) == ("requested", "none", "ok")
    assert (r.ok, r.fail) == (1, 0) and told_armed(r) and not r.pushover, "one quiet message, and no other"
    assert w.decision()["green"] is True and w.decision()["ts"] == iso(epoch(DAY, "09:47:00"))


def test_the_requester_is_the_separate_container_and_gets_no_secret_or_figure(w: World) -> None:
    green_night(w)
    w.night()
    argv = {j: (w.stub / f"argv.{j}").read_text().splitlines() for j in ("auto-arm-request", "auto-arm-state")}
    assert argv["auto-arm-request"] == ["--rm --no-deps --name qd-execution-auto-arm-request auto-arm request"]
    assert set(argv["auto-arm-state"]) == {"--rm --no-deps --name qd-execution-auto-arm-state auto-arm state"}
    log = (w.stub / "docker.log").read_text()
    assert FIGURES_SHA not in log and KEY not in log and "paper-figures" not in log and "fake-token" not in log


def test_the_requesters_folders_are_there_before_its_container_starts(w: World) -> None:
    """A folder Docker has to make is root's, and the requester could not write its own mark there."""
    w.decide()
    own = w.srv / "auto-arm" / "requester"
    assert own.is_dir() and stat.S_IMODE(own.stat().st_mode) == 0o700
    assert f"chown 10020:10020 {own}" in (w.tmp / "stub.log").read_text().splitlines()
    assert (
        stat.S_IMODE(w.decisions.stat().st_mode) == 0o755 and stat.S_IMODE(w.decisions.parent.stat().st_mode) == 0o755
    )


def test_no_request_without_the_requesters_own_folder(w: World) -> None:
    w.put("auto-arm/requester", "")  # a file in the way
    green_night(w)
    r = w.night()
    assert w.calls("auto-arm-request") == 0 and w.outcome()["outcome"] == "did_not_arm" and len(r.telegram) == 1


def test_a_state_read_left_hanging_does_not_hold_the_requesters_address(w: World) -> None:
    """Both runs have the one fixed address: what a cut-off read left behind goes before the one request starts. A read
    never removes a request that may be under way (qd-arm-decide by hand)."""
    green_night(w)
    w.night()
    log = (w.stub / "docker.log").read_text().splitlines()
    (at,) = [i for i, x in enumerate(log) if x.endswith("auto-arm request")]
    before = log[at - 1]
    assert before == "docker rm -f qd-execution-auto-arm-state qd-execution-auto-arm-request"
    assert sum("rm -f" in x and "auto-arm-request" in x for x in log) == 1


def test_the_night_is_measured_again_right_before_the_request(w: World) -> None:
    """Green at 09:40 is eight minutes old at 09:48. A block that appears in between is seen: no request."""
    w.on_sleep(f"echo '{{}}' > '{w.srv / BLOCK}'")
    green_night(w)
    r = w.night()
    assert w.calls("auto-arm-request") == 0 and w.outcome()["reasons"] == ["no_reconcile_block"]
    assert w.decision()["green"] is False and w.decision()["ts"] == iso(epoch(DAY, "09:47:00"))
    assert len(r.telegram) == 1 and (r.rc, r.ok, r.fail) == (0, 1, 0)


@pytest.mark.parametrize(
    ("start", "request_at"),
    [
        ("09:40:00", "09:48:05"),
        ("09:46:30", "09:48:05"),
        ("09:48:04", "09:48:05"),
        ("09:48:05", "09:48:05"),
        ("09:50:00", "09:50:00"),
        ("09:54:00", "09:54:00"),
    ],
)
def test_the_request_starts_inside_its_window_only(w: World, start: str, request_at: str) -> None:
    w.clock(start)
    w.green()
    green_night(w)
    assert w.night().rc == 0
    assert w.started_at("auto-arm-request") == [request_at]
    assert w.outcome()["outcome"] == "armed_confirmed"


@pytest.mark.parametrize("start", ["09:54:01", "09:55:00", "09:55:01", "09:58:00", "10:30:00", "15:59:00", "23:10:00"])
def test_a_start_after_the_window_never_arms(w: World, start: str) -> None:
    w.clock(start)
    w.green()
    green_night(w)
    r = w.night()
    assert w.calls("auto-arm-request") == 0 and not w.confirm_path.exists()
    assert w.outcome()["outcome"] == "did_not_arm" and w.outcome()["reasons"] == ["window_passed"]
    assert len(r.telegram) == 1 and r.telegram[0].startswith(DID_NOT_ARM)
    assert (r.rc, r.ok, r.fail) == (0, 1, 0)


def test_a_wait_that_ends_past_the_window_does_not_start_the_request(w: World) -> None:
    """The time is read again after every wait, right before the start."""
    (w.stub / "oversleep").write_text("900")
    green_night(w)
    r = w.night()
    assert w.calls("auto-arm-request") == 0 and w.outcome()["reasons"] == ["window_passed"]
    assert len(r.telegram) == 1


def test_a_decision_grown_old_while_the_unit_waited_is_not_requested_on(w: World) -> None:
    """The request rides on a decision about a minute old. The last wait ends five and a half minutes late (a stalled
    host), still inside the window: the decision of 09:47 is not measured-now any more."""
    w.on_sleep(f"echo 330 > '{w.stub}/oversleep'")  # from the second wait on
    green_night(w)
    r = w.night()
    assert w.calls("auto-arm-request") == 0 and w.outcome()["reasons"] == ["decision_stale"]
    assert len(r.telegram) == 1 and "decision too old" in r.telegram[0] and (r.rc, r.ok, r.fail) == (0, 1, 0)


def test_a_decision_that_takes_too_long_does_not_start_the_request(w: World) -> None:
    w.clock("09:53:30")
    w.green()
    green_night(w)
    (w.stub / "takes.auto-arm-state").write_text("31")  # the decision's own read of the api ends at 09:54:01
    w.night()
    assert w.calls("auto-arm-request") == 0 and w.outcome()["reasons"] == ["window_passed"]


@pytest.mark.parametrize("start", ["03:00:00", "09:30:00", "09:39:59"])
def test_a_start_before_its_slot_does_nothing_and_leaves_nothing(w: World, start: str) -> None:
    w.clock(start)
    r = w.night()
    assert r.rc == 0 and (r.ok, r.fail) == (0, 0) and not r.telegram
    assert not (w.srv / "auto-arm").exists() and w.calls("auto-arm-request") == 0 and w.calls("auto-arm-state") == 0
    assert not (w.stub / "slept").exists(), "it does not wait for its slot: the timer starts it"


@pytest.mark.parametrize(
    "case", ["block", "pager-pushover-refused", "window-check-never-ran", "no-standing-yes", "kill-root", "suspended"]
)
def test_a_red_night_sends_no_request_and_one_message(w: World, case: str) -> None:
    item, _, change = RED[case]
    change(w)
    r = w.night()
    assert r.rc == 0, r.out
    assert w.calls("auto-arm-request") == 0 and not w.confirm_path.exists()
    assert w.outcome()["outcome"] == "did_not_arm" and w.outcome()["reasons"] == [item]
    assert len(r.telegram) == 1 and r.telegram[0].startswith(DID_NOT_ARM)
    assert r.telegram[0].endswith("silent=false"), "normal priority: it shows on the phone, with its sound"
    assert not r.pushover, "and it does not ring through: Pushover carries only the two waking priorities"
    assert (r.ok, r.fail) == (1, 0), "told: the outside check is satisfied"
    assert not (w.stub / "slept").exists(), "a red night is told at once, not at 09:59"


# What the owner is told for an item: the words for what was MEASURED, by the value in the decision file (and, where one
# value has two sources, by which of them it is). In force, not flat, a working order, do not match: only when read.
MEASURED: dict[str, dict[str, str]] = {
    "session_today": {
        "unreadable": "market calendar not readable",
        "over": "today's session is over",
        "half_day": "half day: the system does not arm by itself",
    },
    "previous_reconcile_ok": {
        "not_ok": "previous session's reconcile not OK",
        "before_close": "previous session's reconcile not OK (it ran before the close)",
        "missing": "previous session's reconcile result missing",
        "unreadable": "previous session's reconcile result not readable",
    },
    "last_score_ok": {
        "fail": "the last armed session's score was FAIL",
        "fail approval_void": "the last armed session's score was FAIL"
        " (the approval on the server does not count for tonight)",
        "insufficient": "the last armed session's score was INSUFFICIENT",
        "closed": "the last session has a closing report in place of a score",
        "not_scored": "a full session has no score yet",
        "half_day_armed": "a half day that was armed has no score",
        "never_scored": "no armed session has ever been scored",
        "too_old": "the last armed session's score is over a week old",
        "unreadable": "the last session's score is not readable",
        "unreadable calendar": "the last session's score not known: market calendar not readable",
    },
    "no_reconcile_block": {"present": "reconcile block present", "unreadable": "reconcile block not readable"},
    "no_latch": {
        "in_force": "a loss latch in force",
        "in_force unprotected": "a latch in force: a position was not protected",
        "in_force stop_slippage": "a latch in force: stops filled too far away",
        "in_force engine_silent": "a latch in force: the bot was silent with a trade open",
        "in_force exit_not_flat": "a latch in force: an exit did not close its trade",
        "in_force sell_refused": "a latch in force: the broker refused a sell again and again",
        "in_force held_past_close": "a latch in force: a position was held past the close",
        "in_force blind_exits": "a latch in force: two trades sold without a price in one day",
        "in_force database_lost": "a latch in force: the database was lost",
        "in_force unknown": "a latch in force that this server has no name for",
        "unreadable": "loss latches not readable",
    },
    "no_kill": {"in_force": "kill switch in force", "unreadable": "kill folder not readable"},
    "no_off_file": {"present": "entries off-file present", "unreadable": "entries off-file not readable"},
    "not_suspended": {"present": "automatic arming suspended", "unreadable": "suspended marker not readable"},
    "pager_passed_today": {
        "failed": "pager check not passed today",
        "missing": "pager check result missing",
        "stale": "pager check result not of today",
        "unreadable": "pager check result not readable",
    },
    "gateway_ready": {
        "down": "gateway not ready",
        "degraded": "gateway not ready",
        "missing health": "gateway health file missing",
        "stale health": "gateway health file old",
        "unreadable health": "gateway health file not readable",
        "degraded lease": "gateway lease not held",
        "missing lease": "gateway lease file missing",
        "stale lease": "gateway lease file old",
        "unreadable lease": "gateway lease file not readable",
        "account_missing": "account label missing",
        "account_unreadable": "account label not readable",
        "down market_data": "live market data not ready",
        "degraded market_data": "live market data not ready",
        "silent market_data": "live market data not ready (no answer)",
        "stale market_data": "live market data not ready (its report is old)",
        "missing market_data": "live market data not ready (a check is missing)",
        "unreadable market_data": "live market data not ready (its report is not readable)",
        "stale market_stream": "no live market data is arriving",
        "silent market_stream": "no live market data is arriving",
    },
    "reconcile_clean": {
        "unclean": "reconcile not clean",
        "missing": "reconcile not known: health file missing",
        "stale": "reconcile not known: health file old",
        "unreadable": "reconcile not known: health file not readable",
        "view_stale": "reconcile not known: broker view old",
        "view_unproven": "reconcile not known: broker view not proven",
    },
    "bot_running": {
        "stopped": "bot not running",
        "not_reported": "bot has not reported today",
        "stale": "bot report not of today",
        "unreadable": "bot report not readable",
    },
    "arm_window_check_passed": {
        "failed": "arm-window check not passed",
        "not_run": "arm-window check not run today",
        "too_early": "arm-window check run too early today",
        "unreadable": "arm-window check not readable",
    },
    "pipeline_check_passed": {
        "failed": "pre-open pipeline check not passed",
        "not_run": "pre-open pipeline check not run today",
        "unreadable": "pre-open pipeline check not readable",
    },
    "account_flat": {
        "not_flat": "account not flat",
        "missing": "flat view missing",
        "stale": "flat view old",
        "unreadable": "flat view not readable",
        "view_stale": "flat not known: broker view old",
        "view_unproven": "flat not known: broker view not proven",
    },
    "no_working_order": {
        "working": "a working order",
        "missing": "working orders not known: flat view missing",
        "stale": "working orders not known: flat view old",
        "unreadable": "working orders not known: flat view not readable",
        "view_stale": "working orders not known: broker view old",
        "view_unproven": "working orders not known: broker view not proven",
    },
    "figures_match": {
        "differ": "figures and standing yes do not match",
        "no_grant": "no standing yes",
        "unreadable figures": "figures file not readable",
        "unreadable state": "the control service could not be read",
        "unreadable both": "figures file and control service not readable",
        "unreadable yes": "standing yes not readable",
    },
    "images_approved": {
        "differ": "running images not the approved ones",
        "not_running": "a service not running",
        "unreadable": "release files not readable",
    },
    "deploy_lock_free": {"held": "deploy lock held", "unreadable": "deploy lock not readable"},
    "disk_ok": {"low": "disk space low", "unreadable": "disk space not readable"},
    "clock_ok": {
        "off": "clock out of tolerance",
        "unsynchronised": "clock not synchronised",
        "old": "clock not updated for over two hours",
        "unreadable": "clock state not readable",
    },
}


def item_words(*asked: str) -> list[str]:
    """The shipped function alone, asked for `<item> <value> <from>`, one line each."""
    text = (ROOT / "bin" / "qd-auto-arm").read_text()
    body = text[text.index("item_words() {") :]
    script = body[: body.index("\n}\n") + 3] + 'while read -r a b c; do item_words "$a" "$b" "$c"; done'
    r = subprocess.run(
        ["bash", "-c", script], input="\n".join(asked) + "\n", capture_output=True, text=True, check=True
    )
    return r.stdout.splitlines()


def test_every_measured_value_has_its_own_words() -> None:
    assert list(MEASURED) == list(ITEMS)
    asked = [(f"{item} {value}", told) for item, values in MEASURED.items() for value, told in values.items()]
    assert item_words(*(a for a, _ in asked)) == [told for _, told in asked]


@pytest.mark.parametrize("value", ["not_measured", "invalid", "something_new", ""])
def test_a_value_with_no_words_of_its_own_is_said_as_not_known(value: str) -> None:
    told = item_words(*(f"{item} {value}" for item in ITEMS))
    assert len(set(told)) == len(ITEMS) and all(t.endswith(" not known") for t in told), told


CLAIMS = ("in force", "account not flat", "a working order", "do not match", "suspended", "present", "bot not running")


@pytest.mark.parametrize("case", RED)
def test_the_owner_is_told_what_was_measured(w: World, case: str) -> None:
    """Every case of the table through the whole night: each red item in the words of the value the decision holds."""
    item, value, change = RED[case]
    change(w)
    r = w.night()
    evidence = w.decision()["evidence"]
    want = []
    for red in w.outcome()["reasons"]:
        e = evidence[red]
        words = MEASURED[red]
        want.append(words.get(f"{e['value']} {e.get('from')}") or words[e["value"]])
    body = r.telegram[0].split(" | ", 2)[1]
    assert body == f"{DAY}: {'; '.join(want)}. Details: the day's decision and outcome files on the server."
    if value in ("missing", "stale", "unreadable", "not_run", "not_reported"):
        said = want[w.outcome()["reasons"].index(item)]
        assert not any(c in said for c in CLAIMS if c != "suspended" or said != "suspended marker not readable"), said


@pytest.mark.parametrize("when", ["request", "confirmation"])
def test_a_latch_set_after_the_last_look_is_named_in_the_message(w: World, when: str) -> None:
    script = 'echo \'{"key":"x"}\' > SRV/execution/latches/exit_not_flat; : > SRV/execution/latches/zz'
    (_before_request if when == "request" else _before_confirm)(script)(w)
    r = w.night()
    assert f"before the {when}; a latch in force: an exit did not close its trade. Details" in r.telegram[0]


def test_a_switch_that_cannot_be_read_before_the_request_is_not_called_in_force(w: World) -> None:
    _before_request("rm -r SRV/control")(w)
    r = w.night()
    assert "stopped right before the request; kill folder not readable. Details" in r.telegram[0]


def test_the_message_names_the_red_items_in_fixed_words_and_nothing_else(w: World) -> None:
    w.put(BLOCK, json.dumps({"code": "ZZZQ", "n": 123.45}))
    w.edit(FLAT, positions=1, note="PA3ZZZ000042")
    w.edit(EOD, code="ZZZQ261231C00500000")
    r = w.night()
    (line,) = r.telegram
    title, body, _ = line.split(" | ", 2)
    assert title == "QuantDesk NOTICE: automatic arming: did not arm"
    for words in ("previous session's reconcile", "reconcile block", "account not flat"):
        assert words in body, body
    assert DAY in body
    assert re.fullmatch(r"[A-Za-z0-9 ,.:;()'/-]+", body), "plain words"
    for planted in (*PLANTED, socket.gethostname(), "quantdesk-host", str(w.srv), "$", "sha256", FIGURES_SHA, "srv"):
        assert planted not in body and planted not in title
    assert not re.search(r"\d+\.\d+\.\d+\.\d+", body), "no address"
    assert len(body) <= 400


def test_every_red_item_has_its_own_fixed_words(w: World) -> None:
    """Every item red at once is still one message, and it fits."""
    cases = "eod-missing block latch-day kill-root off-file suspended pager-missing health-missing bot-no-line-today"
    cases += " window-check-failed pipeline-check-failed flat-view-missing figures-changed image-differs deploy-running"
    for case in (*cases.split(), "disk-low", "clock-off"):
        RED[case][2](w)
    r = w.night(STUB_CURL_ANSWER=calendar_answer(DAY, code=503))
    assert len(r.telegram) == 1 and w.outcome()["reasons"] == list(ITEMS)
    body = r.telegram[0].split(" | ", 2)[1]
    assert len(body) <= 1000 and not any(i in body for i in ITEMS), "words for a person, not item names"
    assert len(set(body.split(": ", 1)[1].split("; "))) == len(ITEMS)


def _late(at: str) -> Change:
    def change(w: World) -> None:
        w.clock(at)
        w.green()
        green_night(w)

    return change


def _night_of(late: Night) -> Change:
    return lambda w: green_night(w, late=late)


def _let_go(w: World) -> None:
    green_night(w)
    w.state("late", night={**ARMED, "armed": False}, outcome="taken")


def _then(*changes: Change) -> Change:
    def change(w: World) -> None:
        for c in changes:
            c(w)

    return change


def _decision_unreadable(w: World) -> None:
    w.decisions.mkdir(parents=True)
    w.decision_path.write_text("{")


def _mark_in_the_way(w: World) -> None:
    green_night(w)
    (w.marks / f"{DAY}.request").mkdir(parents=True)


def _before_request(script: str) -> Change:
    """One look at 09:46:10, then `script` on the host while the unit waits for 09:48:05."""

    def change(w: World) -> None:
        w.clock("09:46:10")
        w.green()
        green_night(w)
        w.on_sleep(script.replace("SRV", str(w.srv)))

    return change


def _before_confirm(script: str, late: Night | None = None) -> Change:
    """`script` on the host after the request and before the first look that would confirm. The order service lets an
    arming nobody confirmed go at 09:59; the api then serves it as not armed."""

    def change(w: World) -> None:
        w.clock("09:48:10")
        w.green()
        green_night(w, late=late or WITHDRAWN, sent={**ARMED, "judged": False})
        w.on_sleep(script.replace("SRV", str(w.srv)))

    return change


def _switched(switch: Night, granted: bool) -> Change:
    """Still served as armed and taken after 09:59, with a switch that says otherwise."""

    def change(w: World) -> None:
        green_night(w)
        w.state("late", night=ARMED, switch=switch, granted=granted)

    return change


def _clock_moves_at(w: World, program: str, hms: str) -> None:
    """The host stalls: the clock is at `hms` once `program` has worked on the confirmation file."""
    double = w.bin / program
    move = f"echo {epoch(DAY, hms)} > '{w.stub}/clock'"
    double.write_text(
        f'#!/usr/bin/env bash\n/bin/{program} "$@"; rc=$?\n[[ "$*" == *confirm.json* ]] && {move}\nexit $rc\n'
    )
    double.chmod(0o755)


def _confirm_in_the_way(w: World) -> None:
    green_night(w, late=WITHDRAWN, sent={**ARMED, "judged": False})
    w.put(f"auto-arm/decisions/{DAY}.confirm.json/x", "")


def _confirm_too_late(w: World) -> None:
    green_night(w, late=WITHDRAWN, sent={**ARMED, "judged": False})
    _clock_moves_at(w, "mv", "09:59:00")


def _confirm_answer_old(w: World) -> None:
    green_night(w, late=WITHDRAWN, sent={**ARMED, "judged": False})
    _clock_moves_at(w, "chmod", "09:49:36")


# Every reason a night can give for not arming, and the words the owner reads. The items, one case each, then the
# reasons that are not items.
ITEM_WORDS = {
    "calendar": ("session_today", "market calendar not readable"),
    "eod-mismatch": ("previous_reconcile_ok", "previous session's reconcile not OK"),
    "score-fail": ("last_score_ok", "the last armed session's score was FAIL"),
    "block": ("no_reconcile_block", "reconcile block present"),
    "latch-day": ("no_latch", "a loss latch in force"),
    "kill-root": ("no_kill", "kill switch in force"),
    "off-file": ("no_off_file", "entries off-file present"),
    "suspended": ("not_suspended", "automatic arming suspended"),
    "pager-telegram-unreachable": ("pager_passed_today", "pager check not passed today"),
    "health-down": ("gateway_ready", "gateway not ready"),
    "reconcile": ("reconcile_clean", "reconcile not clean"),
    "bot-reported-in-then-stopped": ("bot_running", "bot not running"),
    "window-check-failed": ("arm_window_check_passed", "arm-window check not passed"),
    "pipeline-check-failed": ("pipeline_check_passed", "pre-open pipeline check not passed"),
    "a-position": ("account_flat", "account not flat"),
    "a-working-order": ("no_working_order", "a working order"),
    "grant-hash-differs": ("figures_match", "figures and standing yes do not match"),
    "image-differs": ("images_approved", "running images not the approved ones"),
    "deploy-running": ("deploy_lock_free", "deploy lock held"),
    "disk-low": ("disk_ok", "disk space low"),
    "clock-off": ("clock_ok", "clock out of tolerance"),
}
KEPT: list[IO[str]] = []


def _lock_kept(w: World) -> None:
    """A decision made by hand holds the night's lock, and never lets go."""
    (w.run_dir / "auto-arm.lock").write_text(f"{os.getpid()}\nqd-arm-decide\n")
    KEPT.append((w.run_dir / "auto-arm.lock").open("a"))
    fcntl.flock(KEPT[-1], fcntl.LOCK_EX | fcntl.LOCK_NB)


OTHER_WORDS: dict[str, tuple[str, Change]] = {
    "window_passed": ("arming window passed", _late("09:54:01")),
    "not_taken": ("arming not taken by 09:59", _night_of(WITHDRAWN)),
    "let_go": ("taken, then let go before the check", _let_go),
    "request_refused": ("arm request refused", _night_of(REFUSED)),
    "not_requested": ("no arm request on record", _night_of({"judged": True})),
    "decision_unreadable": ("decision file not readable", _decision_unreadable),
    "decision_failed": ("decision could not be made", lambda w: w.put("auto-arm/decisions", "") and None),
    "decision_stale": (
        "decision too old",
        _then(green_night, lambda w: w.on_sleep(f"echo 330 > '{w.stub}/oversleep'")),
    ),
    "state_unwritable": ("the night's mark could not be written", _mark_in_the_way),
    "suspended_after_take": (
        "taken, then automatic arming was suspended",
        _switched({"state": "suspended", "ended_by": None}, True),
    ),
    "stopped_after_take": (
        "taken, then stopped by a safety stop",
        _switched({"state": "off", "ended_by": {"action": "x", "reason": None, "ts": "x"}}, False),
    ),
    "stopped_before_request": ("stopped right before the request", _before_request("echo x > SRV/control/ROOT")),
    "stopped_before_confirm": ("stopped before the confirmation", _before_confirm("echo x > SRV/control/ROOT")),
    "confirm_unwritable": ("taken, but the confirmation could not be written", _confirm_in_the_way),
    "confirm_too_late": ("taken, but too late to confirm", _confirm_too_late),
    "confirm_answer_old": ("taken, but the control service's answer was too old to confirm on", _confirm_answer_old),
    "decision_not_green": (
        "taken, but the decision no longer reads green",
        _before_confirm(f"echo x > SRV/auto-arm/decisions/{DAY}.json"),
    ),
    "lock_held": ("another command on the server held the night's lock", _lock_kept),
    "time_unreadable": ("time not readable", lambda w: w.on_sleep(f"echo UTC > '{w.stub}/zone'")),
}


def test_the_table_of_reasons_is_whole() -> None:
    text = (ROOT / "bin" / "qd-auto-arm").read_text()
    body = text[text.index("\nwords() {") : text.index("# tell <")]
    named = dict(re.findall(r'^ {4}([a-z_]+)\) echo "([^"]+)" ;;$', body, re.M))
    # the items' words are by what was measured (MEASURED); these three are of the message that says "not known"
    not_known = {
        "switch_not_known": "served as armed, but the switch is not known",
        "not_confirmed": "served as armed without the server's confirmation",
        "state_not_read": NOT_READ,
    }
    assert named == {**{r: t for r, (t, _) in OTHER_WORDS.items()}, **not_known}
    assert [i for i, _ in ITEM_WORDS.values()] == list(ITEMS)


@pytest.mark.parametrize("reason", [*ITEM_WORDS, *OTHER_WORDS])
def test_every_reason_is_one_message_at_normal_priority_in_plain_words_once_a_session(w: World, reason: str) -> None:
    if reason in OTHER_WORDS:
        words, change = OTHER_WORDS[reason]
        change(w)
        want = reason
    else:
        want, words = ITEM_WORDS[reason]
        if reason == "calendar":
            w.env["STUB_CURL_ANSWER"] = calendar_answer(DAY, code=503)
        elif reason == "reconcile":
            w.health(reconcile="degraded")
        else:
            RED[reason][2](w)
    r = w.night()
    assert w.outcome()["outcome"] == "did_not_arm" and want in w.outcome()["reasons"]
    (line,) = r.telegram
    title, body, _ = line.split(" | ", 2)
    assert title == "QuantDesk NOTICE: automatic arming: did not arm" and line.endswith("silent=false")
    assert words in body and not r.pushover, "normal priority: Telegram with its sound, never the waking channel"
    assert "_" not in body and not re.search(r"\d+\.\d", body)
    again = w.night()
    assert len(again.telegram) == 1 and not again.pushover, "once a session, whatever is started again"


def test_a_reconcile_run_before_the_close_is_told_like_any_other_red_item(w: World) -> None:
    w.edit(EOD, ran_at=f"{PREV}T11:00:00-05:00")
    r = w.night()
    assert w.outcome()["outcome"] == "did_not_arm" and w.outcome()["reasons"] == ["previous_reconcile_ok"]
    assert w.decision()["evidence"]["previous_reconcile_ok"]["value"] == "before_close"
    (line,) = r.telegram
    assert "previous session's reconcile not OK" in line and not r.pushover
    assert w.calls("auto-arm-request") == 0


def test_the_drill_on_a_day_without_a_session_says_closed_and_leaves_the_next_session_alone(tmp_path: Path) -> None:
    """docs/runbooks/auto-arm.md, "A drill": the decision by hand, then the unit, on a Saturday; then Monday's night."""
    w = World(tmp_path, day="2026-12-26", prev="2026-12-24")
    r = w.decide()
    assert (r.rc, r.stdout) == (4, "closed") and not r.telegram and not w.decisions.exists()
    r = w.night()
    assert (r.rc, r.telegram, r.pushover) == (0, [], []) and w.outcome()["outcome"] == "closed_day"
    assert w.outcome()["message"] == "none" and w.calls("auto-arm-request") == 0 and not (w.srv / HOST_MARKER).exists()
    left = sorted(p.name for p in w.marks.iterdir())
    assert left == ["2026-12-26.outcome"], "nothing that a later day reads"


def test_a_closed_day_is_an_outcome_with_no_decision_and_no_message(tmp_path: Path) -> None:
    w = World(tmp_path, day=CLOSED, prev="2026-12-31")
    r = w.night()
    assert r.rc == 0 and w.outcome()["outcome"] == "closed_day" and w.outcome()["reasons"] == []
    assert not w.decisions.exists() and not r.telegram and not r.pushover
    assert (r.ok, r.fail) == (1, 0) and w.calls("auto-arm-request") == 0 and w.calls("auto-arm-state") == 0


def test_a_half_day_ends_as_did_not_arm_with_one_message_that_says_why(tmp_path: Path) -> None:
    """The doubles answer as on a night that arms: nothing is requested. The day is not told as closed."""
    w = World(tmp_path, day=HALF_DAY, prev=BEFORE_HALF)
    green_night(w)
    r = w.night()
    assert r.rc == 0, r.out
    assert (w.outcome()["outcome"], w.outcome()["reasons"]) == ("did_not_arm", ["session_today"])
    (line,) = r.telegram
    assert line.startswith(DID_NOT_ARM) and line.endswith("silent=false") and not r.pushover
    assert f"{HALF_DAY}: half day: the system does not arm by itself. Details" in line
    assert w.calls("auto-arm-request") == 0 and not w.confirm_path.exists()
    assert (r.ok, r.fail) == (1, 0) and not (w.srv / HOST_MARKER).exists()
    again = w.night()
    assert len(again.telegram) == 1 and w.calls("auto-arm-request") == 0, "started again: the same end, nothing sent"


# ---- the confirmation: root's second check, written for execution before 09:59


def test_the_confirmation_is_roots_dated_file_written_once_the_arming_is_taken(w: World) -> None:
    green_night(w)
    w.night()
    doc = json.loads(w.confirm_path.read_text())
    assert doc == {
        "schema": "quantdesk-infra/arm-confirm@1",
        "ny_date": DAY,
        "ts": iso(epoch(DAY, "09:48:35")),
        "figures_sha256": FIGURES_SHA,
    }
    assert stat.S_IMODE(w.confirm_path.stat().st_mode) == 0o644
    assert sorted(p.name for p in w.decisions.iterdir()) == [f"{DAY}.confirm.json", f"{DAY}.json"]


def test_the_confirmation_waits_for_the_take(w: World) -> None:
    green_night(w)
    w.state("sent", 1, night={"attempted": True, "armed": True})  # answered, not yet taken
    w.state("sent", 2, text="")  # the api not read
    w.night()
    assert json.loads(w.confirm_path.read_text())["ts"] == iso(epoch(DAY, "09:49:35")), "the third look"
    assert w.outcome()["outcome"] == "armed_confirmed"


NOT_CONFIRMED: dict[str, Night] = {
    "never-taken": {"night": {"attempted": True, "armed": True}},
    "not-armed": {"night": {"attempted": True, "taken": True}},
    "no-attempt-on-record": {"night": {"armed": True, "taken": True}},
    "refused-and-armed": {"night": {**ARMED, "refused": True}},
    "taken-as-text": {"night": {**ARMED, "taken": "yes"}},
    "the-yes-withdrawn": {"night": ARMED, "granted": False},
    "other-figures": {"night": ARMED, "grant_figures_sha256": "f" * 64},
    "another-day": {"night": ARMED, "ny_date": PREV},
    "a-stale-answer": {"night": ARMED, "ts": iso(epoch(DAY, "09:40:00"))},
    "the-night-of-another-day": {"night": {**ARMED, "ny_date": PREV}},
    "a-night-without-a-day": {"night": {**ARMED, "ny_date": None}},
    "its-own-word-says-pending": {"night": ARMED, "outcome": "pending"},
    "its-own-word-says-did-not-arm": {"night": ARMED, "outcome": "did_not_arm"},
    "its-own-word-is-no-word": {"night": ARMED, "outcome": 7},
}


@pytest.mark.parametrize("case", NOT_CONFIRMED)
def test_no_confirmation_unless_the_api_serves_this_nights_arming_as_taken(w: World, case: str) -> None:
    """And an arming the api then serves as taken, without the confirmation, is not called confirmed: the unit fails."""
    green_night(w)
    w.state("sent", **NOT_CONFIRMED[case])
    r = w.night()
    assert not w.confirm_path.exists()
    assert w.started_at("auto-arm-state")[-2] <= "09:58:30", "the last look before the deadline"
    assert w.outcome()["outcome"] == "not_established" and w.outcome()["confirmed"] is False
    assert (r.rc, r.ok, r.fail) == (1, 0, 1) and told_not_known(
        r
    ) == "served as armed without the server's confirmation"


def told_not_known(r: Any) -> str:
    """The one message of a night that could not be established: its words, without the date and the last sentence."""
    assert len(r.telegram) == 1 and r.telegram[0].startswith(NOT_KNOWN) and "did not arm" not in r.telegram[0], (
        r.telegram
    )
    assert not r.pushover
    return str(r.telegram[0].split(f"{DAY}: ", 1)[1].split(". Details", 1)[0])


def test_no_confirmation_is_written_at_or_after_0959(w: World) -> None:
    w.clock("09:54:00")
    w.green()
    green_night(w)
    (w.stub / "takes.auto-arm-request").write_text("300")  # the requester's container answers at 09:59:00
    r = w.night()
    assert w.calls("auto-arm-request") == 1 and not w.confirm_path.exists()
    assert w.outcome()["outcome"] == "not_established" and (r.rc, r.ok, r.fail) == (1, 0, 1)


# ---- the off switches, read again right before the request and right before the confirmation

# what somebody does on the host -> the item and what was measured
SWITCHES: dict[str, tuple[str, str]] = {
    "off-file": ("no_off_file", "touch SRV/options-clone/state/entries_off"),
    "off-file-unreadable": ("no_off_file", "rm -r SRV/options-clone/state"),
    "kill": ("no_kill", "echo '{\"state\":1}' > SRV/control/ROOT"),
    "kill-unreadable": ("no_kill", "rm -r SRV/control"),
    "latch": ("no_latch", 'echo \'{"key":"x"}\' > SRV/execution/latches/unprotected'),
    "latch-unreadable": ("no_latch", "rm -r SRV/execution/latches; touch SRV/execution/latches"),
    "latch-exit-not-flat": ("no_latch", 'echo \'{"key":"x"}\' > SRV/execution/latches/exit_not_flat'),
    "latch-unknown": ("no_latch", ": > SRV/execution/latches/something_new"),
    "block": ("no_reconcile_block", "echo '{}' > SRV/execution/reconcile_block.json"),
    "execution-marker": ("not_suspended", "echo '{}' > SRV/execution/auto-arm-suspended"),
    "host-marker": ("not_suspended", f'echo \'{{"ts":"{DAY}T14:47:00+00:00"}}\' > SRV/auto-arm/suspended'),
    "host-marker-empty": ("not_suspended", ": > SRV/auto-arm/suspended"),
}


@pytest.mark.parametrize("case", SWITCHES)
def test_a_switch_set_after_the_last_look_stops_the_request(w: World, case: str) -> None:
    item, script = SWITCHES[case]
    _before_request(script)(w)
    r = w.night()
    assert w.calls("auto-arm-request") == 0 and not (w.marks / f"{DAY}.request").exists()
    assert w.outcome()["reasons"] == ["stopped_before_request", item] and len(r.telegram) == 1
    assert "stopped right before the request; " in r.telegram[0] and (r.rc, r.ok, r.fail) == (0, 1, 0)


@pytest.mark.parametrize("late", [WITHDRAWN, {**ARMED, "armed": False}], ids=["withdrawn", "let-go"])
@pytest.mark.parametrize("case", SWITCHES)
def test_a_switch_set_after_the_request_stops_the_confirmation(w: World, case: str, late: Night) -> None:
    item, script = SWITCHES[case]
    _before_confirm(script, late)(w)
    if late is not WITHDRAWN:
        w.state("late", night=late, outcome="taken")
    r = w.night()
    assert w.calls("auto-arm-request") == 1 and not w.confirm_path.exists()
    assert w.outcome()["reasons"] == ["stopped_before_confirm", item] and len(r.telegram) == 1
    assert "stopped before the confirmation; " in r.telegram[0] and "not taken" not in r.telegram[0]


def test_a_switch_that_stopped_the_confirmation_stays_the_reason_after_a_restart(w: World) -> None:
    """Taken away again a minute later, and the unit started again: the night was stopped, and says so."""
    _before_confirm("echo x > SRV/control/ROOT")(w)
    w.state("sent", 2, text="")
    w.night()
    for name in ("outcome", "message"):
        (w.marks / f"{DAY}.{name}").unlink()
    (w.srv / "control" / "ROOT").unlink()
    w.clock("09:50:00")
    w.green()
    r = w.night()
    assert not w.confirm_path.exists() and w.outcome()["reasons"] == ["stopped_before_confirm", "no_kill"]
    assert len(r.telegram) == 2, "this test took the message's mark away"


def test_an_arming_still_served_after_a_stop_is_never_called_confirmed(w: World) -> None:
    _before_confirm("echo x > SRV/control/ROOT", ARMED)(w)
    r = w.night()
    assert w.outcome()["outcome"] == "not_established" and (r.rc, r.ok, r.fail) == (1, 0, 1)
    assert told_not_known(r) == "served as armed without the server's confirmation"


def test_a_host_marker_that_is_over_does_not_stop_a_green_night(w: World) -> None:
    """Of the previous session, ended by a newer standing yes: it is kept on the disk that day, and stops nothing."""
    w.put(HOST_MARKER, json.dumps({"code": "NO_RECONCILE_RESULT", "ts": T_MARKED, "of": PREV}))
    green_night(w)
    for phase in ("", "sent", "late"):
        night = {"": {}, "sent": {**ARMED, "judged": False}, "late": ARMED}[phase]
        w.state(phase, granted_at=T_YES_AFTER, night=night)
    w.night()
    assert (w.srv / HOST_MARKER).exists() and w.decision()["evidence"]["not_suspended"]["host"] == "over"
    assert w.outcome()["outcome"] == "armed_confirmed"


# ---- the clock is read again once the confirmation is in place


@pytest.mark.parametrize("program", ["chmod", "mv"])
@pytest.mark.parametrize(("at", "kept"), [("09:58:59", True), ("09:59:00", False), ("09:59:40", False)])
def test_a_confirmation_in_place_at_or_after_0959_is_taken_away(w: World, program: str, at: str, kept: bool) -> None:
    """The api answers at 09:58:20, so that its answer is still fresh: only the clock decides here."""
    w.clock("09:54:00")
    w.green()
    green_night(w, late=ARMED if kept else WITHDRAWN, sent={**ARMED, "judged": False})
    (w.stub / "takes.auto-arm-request").write_text("230")  # the requester's container answers at 09:57:50
    _clock_moves_at(w, program, at)
    r = w.night()
    assert w.started_at("auto-arm-state")[1] == "09:58:20"
    assert w.confirm_path.exists() == kept == w.outcome()["confirmed"]
    if kept:
        assert w.outcome()["outcome"] == "armed_confirmed"
    else:
        assert w.outcome()["reasons"] == ["confirm_too_late"] and len(r.telegram) == 1
    assert sorted(p.name for p in w.decisions.iterdir() if "confirm" in p.name) == [w.confirm_path.name] * kept


def test_a_stall_until_right_before_0959_on_an_old_answer_is_not_confirmed(w: World) -> None:
    """The same stall until 09:58:59, before the deadline, on an answer of 09:48:35: too old to confirm on."""
    green_night(w, late=WITHDRAWN, sent={**ARMED, "judged": False})
    _clock_moves_at(w, "chmod", "09:58:59")
    r = w.night()
    assert w.started_at("auto-arm-state")[2] == "09:48:35"
    assert w.outcome()["reasons"] == ["confirm_answer_old"] and len(r.telegram) == 1
    assert not w.outcome()["confirmed"] and not [p for p in w.decisions.iterdir() if "confirm" in p.name]


@pytest.mark.parametrize("program", ["chmod", "mv"])
@pytest.mark.parametrize(("at", "kept"), [("09:49:35", True), ("09:49:36", False), ("09:55:00", False)])
def test_the_apis_answer_must_still_be_at_most_a_minute_old_when_the_confirmation_is_written(
    w: World, program: str, at: str, kept: bool
) -> None:
    """The host stalls between the api's answer (09:48:35) and the write, or in it, and wakes well before 09:59."""
    green_night(w, late=ARMED if kept else WITHDRAWN, sent={**ARMED, "judged": False})
    _clock_moves_at(w, program, at)
    if program == "chmod":  # too old before the move: the file is never in place, not even for a moment
        (w.bin / "mv").write_text(
            f"#!/usr/bin/env bash\n[[ \"$*\" == *confirm.json* ]] && touch '{w.stub}/confirm.moved'\n"
            'exec /bin/mv "$@"\n'
        )
        (w.bin / "mv").chmod(0o755)
    r = w.night()
    assert w.started_at("auto-arm-state")[2] == "09:48:35"
    if program == "chmod":
        assert (w.stub / "confirm.moved").exists() == kept
    assert w.confirm_path.exists() == kept == w.outcome()["confirmed"]
    if not kept:
        assert w.outcome()["reasons"] == ["confirm_answer_old"] and len(r.telegram) == 1
    assert sorted(p.name for p in w.decisions.iterdir() if "confirm" in p.name) == [w.confirm_path.name] * kept


def test_an_old_answer_is_remembered_by_a_run_that_starts_again(w: World) -> None:
    _confirm_answer_old(w)
    (w.bin / "sync").write_text("#!/usr/bin/env bash\nexit 0\n")
    w.night()
    (w.marks / f"{DAY}.outcome").unlink()
    w.clock("09:52:00")
    w.night()
    assert not w.confirm_path.exists() and w.outcome()["reasons"] == ["confirm_answer_old"]


def test_a_late_confirmation_is_not_confirmed_even_when_the_api_still_serves_the_arming(w: World) -> None:
    green_night(w)
    _clock_moves_at(w, "mv", "09:59:00")
    r = w.night()
    assert w.outcome()["outcome"] == "not_established" and w.outcome()["confirmed"] is False and r.fail == 1


def test_the_time_lost_after_the_confirmation_takes_it_away(w: World) -> None:
    green_night(w, late=WITHDRAWN, sent={**ARMED, "judged": False})
    (w.bin / "mv").write_text(
        f'#!/usr/bin/env bash\n/bin/mv "$@"; [[ "$*" == *confirm.json* ]] && echo UTC > \'{w.stub}/zone\'\nexit 0\n'
    )
    (w.bin / "mv").chmod(0o755)
    r = w.night()
    assert not w.confirm_path.exists() and w.outcome()["outcome"] == "not_established" and r.fail == 1


@pytest.mark.parametrize("over", [{"outcome": "taken"}, {}], ids=["taken", "no-word"])
def test_the_apis_own_word_taken_or_left_out_does_not_stop_the_confirmation(w: World, over: Night) -> None:
    green_night(w)
    w.state("sent", night={**ARMED, "judged": False}, **over)
    w.night()
    assert w.confirm_path.exists() and w.outcome()["outcome"] == "armed_confirmed"


@pytest.mark.parametrize("night", [ARMED, WITHDRAWN, REFUSED], ids=["armed", "withdrawn", "refused"])
@pytest.mark.parametrize("day", [PREV, None, "2026-12-29"])
def test_a_night_of_another_day_establishes_nothing(w: World, night: Night, day: str | None) -> None:
    green_night(w, late={**night, "ny_date": day}, sent={**ARMED, "judged": False})
    w.night()
    assert w.outcome()["outcome"] == "not_established"


# ---- one document a file: a second one after the first makes it unreadable, wherever it is read back


@pytest.mark.parametrize(
    "what", ["decision", "state-at-the-confirmation", "state-at-the-outcome", "outcome", "confirmation"]
)
def test_a_second_document_makes_what_the_night_reads_back_unreadable(w: World, what: str) -> None:
    green_night(w)
    if what == "decision":
        assert w.decide().rc == 0
        w.decision_path.write_text(w.decision_path.read_text() * 2)
        w.night()
        assert w.outcome()["reasons"] == ["decision_unreadable"] and w.calls("auto-arm-request") == 0
    elif what.startswith("state"):
        p = w.stub / ("out.auto-arm-state.sent" if "confirmation" in what else "out.auto-arm-state.late")
        p.write_text(p.read_text().strip() + p.read_text())
        w.night()
        assert w.outcome()["outcome"] == "not_established"
        assert w.confirm_path.exists() == ("outcome" in what)
    elif what == "outcome":
        w.night()
        p = w.marks / f"{DAY}.outcome"
        p.write_text(p.read_text() * 2)
        assert w.run("qd-auto-arm", "stopped").fail == 1, "no outcome that can be read"
    else:
        w.night()
        (w.marks / f"{DAY}.outcome").unlink()
        w.confirm_path.write_text(w.confirm_path.read_text() * 2)
        w.clock("10:00:00")
        w.night()
        assert w.outcome()["outcome"] == "not_established"


# ---- the outcome is read from the api after its deadline, never taken from the request's answer


ANSWERS = "requested refused unclear already_sent outside_window no_decision mark_unreadable mark_unwritable".split()


@pytest.mark.parametrize("word", ANSWERS)
def test_whatever_the_requester_answered_an_arming_served_and_taken_after_0959_is_armed(w: World, word: str) -> None:
    green_night(w)
    w.answer(word, None, "SETTINGS_CHANGED", "ZZZQ 123.45")
    r = w.night()
    assert w.outcome()["outcome"] == "armed_confirmed" and (r.rc, r.ok, r.fail) == (0, 1, 0) and told_armed(r)
    assert w.calls("auto-arm-request") == 1 and "ZZZQ" not in json.dumps(w.outcome())
    assert w.outcome()["request_codes"] == ["SETTINGS_CHANGED"], "kept, and it decides nothing either"
    assert w.outcome()["request"] == word, "its own word is kept for the record, and decides nothing"


@pytest.mark.parametrize("text", ["", "requested", "{}", '["requested"]', '{"result":"ZZZQ"}', '{"result":7}', "{"])
def test_an_answer_that_is_not_the_requesters_is_unknown_and_decides_nothing(w: World, text: str) -> None:
    green_night(w)
    (w.stub / "out.auto-arm-request").write_text(text + "\n")
    r = w.night()
    assert w.outcome()["outcome"] == "armed_confirmed" and (r.rc, r.ok, r.fail) == (0, 1, 0)
    assert w.outcome()["request"] == "unknown" and w.calls("auto-arm-request") == 1


NOT_ON_RECORD: Night = {"judged": True}
MANY = "SETTINGS_CHANGED KILL_IN_FORCE DECISION_RED DECISION_STALE FIGURES_CHANGED NO_GRANT AUDIT_BROKEN".split()
CODES: dict[str, tuple[Any, str, list[str], int, bool]] = {
    "one": (["SETTINGS_CHANGED"], " (SETTINGS_CHANGED)", ["SETTINGS_CHANGED"], 0, False),
    "five": (MANY[:5], f" ({', '.join(MANY[:5])})", MANY[:5], 0, False),
    "seven": (MANY, f" ({', '.join(MANY[:5])}, 2 more)", MANY[:5], 2, False),
    "a-code-nobody-lists": (["SOMETHING_NEW"], " (other reason)", [], 0, True),
    "a-symbol": (["ZZZQ"], " (other reason)", [], 0, True),
    "an-account-number": (["PA3ZZZ000042"], " (other reason)", [], 0, True),
    "a-contract": (["ZZZQ261231C00500000"], " (other reason)", [], 0, True),
    "a-part-of-a-listed-code": (["SETTINGS"], " (other reason)", [], 0, True),
    "two-listed-codes-in-one": (["KILL_IN_FORCE SETTINGS_CHANGED"], " (other reason)", [], 0, True),
    "good-and-bad": (["KILL_IN_FORCE", "zzzq 123.45"], " (KILL_IN_FORCE, other reason)", ["KILL_IN_FORCE"], 0, True),
    "two-lines": (["KILL\nZZZQ 123.45"], " (other reason)", [], 0, True),
    "a-line-end": (["KILL_IN_FORCE\n"], " (other reason)", [], 0, True),
    "not-words": ([7, None, {"a": "ZZZQ"}], " (other reason)", [], 0, True),
    "not-a-list": ("KILL_IN_FORCE", " (other reason)", [], 0, True),
    "empty-text": ([""], " (other reason)", [], 0, True),
    "none": ([], "", [], 0, False),
    "null": (None, "", [], 0, False),
}


def _answered(w: World, codes: Any) -> None:
    doc = {"result": "refused", "ny_date": DAY, "status": 422, "codes": codes}
    (w.stub / "out.auto-arm-request").write_text(json.dumps(doc) + "\n")


@pytest.mark.parametrize("case", CODES)
def test_the_refusals_codes_are_told_logged_and_recorded_and_nothing_else_of_them_is_copied(
    w: World, case: str
) -> None:
    codes, told, kept, more, other = CODES[case]
    green_night(w, late=REFUSED)
    _answered(w, codes)
    r = w.night()
    (line,) = r.telegram
    assert f"arm request refused{told}. Details" in line and not r.pushover
    assert f"the requester answered: refused{told} (the outcome" in r.out
    doc = w.outcome()
    assert doc["reasons"] == ["request_refused"] and doc["request_codes"] == kept
    assert (doc["request_codes_more"], doc["request_codes_other"]) == (more, other)
    everything = r.out + line + "".join(p.read_text() for p in w.marks.iterdir())
    assert "ZZZQ" not in everything and "123.45" not in everything
    assert (r.rc, r.ok, r.fail) == (0, 1, 0) and len(w.night().telegram) == 1


def test_a_request_turned_away_without_using_the_attempt_is_told_with_its_codes(w: World) -> None:
    green_night(w, late=NOT_ON_RECORD)
    _answered(w, ["SETTINGS_CHANGED"])
    r = w.night()
    assert w.outcome()["reasons"] == ["not_requested"] and len(r.telegram) == 1
    assert "no arm request on record (SETTINGS_CHANGED). Details" in r.telegram[0]


def test_the_codes_are_not_put_to_another_reason(w: World) -> None:
    green_night(w, late=WITHDRAWN)
    _answered(w, ["SETTINGS_CHANGED"])
    r = w.night()
    assert w.outcome()["reasons"] == ["not_taken"] and "SETTINGS_CHANGED" not in r.telegram[0]


# Where each service names the codes it can refuse with. Every word of a code's shape in these files counts, less the
# few that are no code of a refusal: rather one too many known here than one that is not.
SHUT = {
    "ATTEMPT_UNREADABLE": "an arm request on record cannot be read, so tonight is not armed. Give a new yes in the app",
    "ATTEMPT_AHEAD": "an arm request dated for a later day is on record, so tonight is not armed. "
    "See that the server's clock is right, then give a new yes in the app",
}


@pytest.mark.parametrize("code", SHUT)
def test_a_night_shut_by_another_request_says_what_opens_it_again(w: World, code: str) -> None:
    """The api answers 409 with the code. It counts a request it cannot read as one of tonight (attempted, refused);
    one for a later day is not tonight's (not attempted)."""
    unreadable = code == "ATTEMPT_UNREADABLE"
    late = {**REFUSED, "attempted": unreadable, "refused": unreadable}
    green_night(w, late=late)
    w.state("late", night=late, attempt_code=code)
    _answered(w, ["ALREADY_ATTEMPTED", code])
    r = w.night()
    o = w.outcome()
    assert (o["outcome"], o["request_codes"]) == ("did_not_arm", ["ALREADY_ATTEMPTED", code])
    assert len(r.telegram) == 1 and f"{DAY}: {SHUT[code]}. Details" in r.telegram[0], "that alone"


@pytest.mark.parametrize("told", [None, "ATTEMPT_UNREADABLE", "ATTEMPT_AHEAD"])
def test_the_states_own_attempt_code_decides_nothing(w: World, told: str | None) -> None:
    green_night(w)
    w.state("late", night=ARMED, attempt_code=told)
    r = w.night()
    assert w.outcome()["outcome"] == "armed_confirmed" and told_armed(r)


CODE_SOURCES: dict[str, tuple[str, ...]] = {
    "quantdesk-api": tuple(
        f"src/quantdesk_api/{m}.py"
        for m in ("standing", "standing_yes", "control", "desk", "security", "app", "errors", "suspended")
    ),
    "quantdesk-core": ("src/quantdesk_core/safety.py",),
    "quantdesk-execution": ("src/quantdesk_execution/auto_arm/*.py",),
}
NO_CODE = {
    "GET",
    "PA",
    "REASON",
    "EFFECT_APPLIED",
    "DROP",
    "KILLS",
}  # an http verb, a prefix, a field, a record kind, a word
PINNED = json.loads((ROOT / "tests" / "fixtures" / "arm-codes.json").read_text())
# The api's words that are never sent to the host, so the host does not list them: each only comes back on the owner's
# own Stop (`/control/kill`), when its file could not be written. `ARMING` and `STANDING_YES` each begin a pair.
OWNERS_STOP = {
    "ARMING": "the beginning of the next two",
    "ARMING_ENDED": "what became of the arming at the owner's Stop",
    "ARMING_NOT_ENDED": "what became of the arming at the owner's Stop",
    "STANDING_YES": "the beginning of the next two",
    "STANDING_YES_ENDED": "what became of the standing yes at the owner's Stop",
    "STANDING_YES_NOT_ENDED": "what became of the standing yes at the owner's Stop",
    "NO_KILL_IN_FORCE": "which kill is in force after the owner's Stop failed",
    "KILL_1_IN_FORCE": "which kill is in force after the owner's Stop failed",
    "KILL_2_IN_FORCE": "which kill is in force after the owner's Stop failed",
    "KILL_3_IN_FORCE": "which kill is in force after the owner's Stop failed",
    "KILL_UNREADABLE": "which kill is in force after the owner's Stop failed; listed, as execution says it too",
}
# The same for a word the api only answers to what the owner asks for: the arm, the standing yes and the kill's Clear,
# when a stop came in between. Each of them has the owner at hand; the nightly request (`auto_arm`) has a machine's key.
# They are listed all the same: the list holds every code the api can refuse the owner's or the night's arming with.
OWNERS_ASK = {
    "STOP_SINCE_REQUEST": "the owner's own arm, yes or Clear was overtaken by a stop",
    "KILL_CLEAR_REFUSED": "the owner's own Clear was refused",
    "KILL_CLEAR_FAILED": "the owner's own Clear could not be written",
    "KILL_CHANGED": "another kill is there than the one the owner's own Clear named",
    "KILL_NOT_NAMED": "the owner's own Clear came from a page too old to name the kill it showed",
    "STEP_UP_SPENT": "second to the two above, or to a stop: the code from the owner's app was used up all the same",
}
OWNERS_ASK_USED_IN = {
    "control.arm",
    "control._clear_overtaken",
    "control._clear_overtaken_late",  # the same refusal once the code is spent
    "control.kill_clear",
    "standing.grant",
}
# Where the api makes them, and the functions that may use those places: the owner's own Stop, and the owner's own Clear
# that was refused because another kill is there (it says which). The test below holds that both serve the owner alone.
OWNERS_STOP_MADE_IN = {"kill_there", "_disarm_instead", "STILL_THERE"}
OWNERS_STOP_USED_IN = {"kill", "kill_clear"}


def codes_in(root: Path, patterns: tuple[str, ...]) -> set[str]:
    files = [f for p in patterns for f in sorted(root.glob(p))]
    assert len(files) >= len(patterns), f"{root}: a source file is gone; look where its codes went"
    found = {n.value for f in files for n in ast.walk(ast.parse(f.read_text())) if isinstance(n, ast.Constant)
             if isinstance(n.value, str) and re.fullmatch(r"[A-Z][A-Z0-9_]*[A-Z0-9]", n.value)}  # fmt: skip
    return {c for c in found if not c.startswith("QD_")} - NO_CODE


def codes_of(service: str, root: Path) -> set[str]:
    """The codes of `service` the host has to know."""
    left_out = set(OWNERS_STOP) if service == "quantdesk-api" else set()
    return codes_in(root, CODE_SOURCES[service]) - left_out


def source_of(service: str) -> Path:
    root = Path(os.environ.get(f"QD_TEST_SRC_{service.split('-')[1].upper()}", ROOT.parent / service))
    if not root.is_dir():
        pytest.skip(f"no source of {service} beside this checkout: only the pinned list was checked")
    return root


def known_codes() -> set[str]:
    lib = (ROOT / "bin" / "qd-lib.sh").read_text()
    return set(re.search(r'^QD_ARM_CODES="([^"]*)"$', lib, re.M)[1].split())  # type: ignore[index]


@pytest.mark.parametrize("service", CODE_SOURCES)
def test_the_host_knows_every_code_the_services_can_refuse_with(service: str) -> None:
    """Against the list pinned here from the service's source at the commit named beside it."""
    assert set(PINNED[service]["codes"]) - known_codes() == set()


@pytest.mark.parametrize("service", CODE_SOURCES)
def test_the_host_knows_every_code_in_the_services_source_beside_this_checkout(service: str) -> None:
    """The source itself, when it is there: QD_TEST_SRC_<SERVICE>, or the folder of its name beside this repository.
    This repository's CI has neither, so whoever changes a service's codes runs it (docs/runbooks/auto-arm.md)."""
    assert codes_of(service, source_of(service)) - known_codes() == set()


def test_the_words_of_the_owners_own_stop_are_not_listed_unless_another_service_says_them_too() -> None:
    others = {c for service, pin in PINNED.items() if service != "quantdesk-api" for c in pin["codes"]}
    assert set(OWNERS_STOP) & known_codes() == set(OWNERS_STOP) & others == {"KILL_UNREADABLE"}


def test_the_words_of_the_owners_own_stop_are_made_nowhere_else_in_the_api() -> None:
    """Should the api use one of them on another path, the host may be sent it: then it belongs in the list."""
    makes, uses = set(), set()
    for f in sorted((source_of("quantdesk-api") / "src" / "quantdesk_api").glob("*.py")):
        for top in ast.parse(f.read_text()).body:
            if isinstance(top, ast.Import | ast.ImportFrom):
                continue
            target = top.target if isinstance(top, ast.AnnAssign) else top
            name = getattr(target, "name", getattr(target, "id", f"{f.name}:{top.lineno}"))
            for n in ast.walk(top):
                if isinstance(n, ast.Constant) and n.value in OWNERS_STOP:
                    makes.add(name)
                elif (
                    getattr(n, "attr", getattr(n, "id", None)) in OWNERS_STOP_MADE_IN
                    and name not in OWNERS_STOP_MADE_IN
                ):
                    uses.add(name)
    assert makes == OWNERS_STOP_MADE_IN and uses == OWNERS_STOP_USED_IN


def test_the_words_for_the_owners_own_requests_are_listed_and_never_answer_the_nightly_one() -> None:
    """In the api's source: every function that says it is given the owner, and nothing but the owner's own routes and
    these functions themselves call it. An api that does not have the word yet passes."""
    assert set(OWNERS_ASK) <= known_codes()
    src = source_of("quantdesk-api") / "src" / "quantdesk_api"
    trees = {f.stem: ast.parse(f.read_text()).body for f in sorted(src.rglob("*.py"))}
    named = {
        t.target.id
        for body in trees.values()
        for t in body
        if isinstance(t, ast.AnnAssign) and isinstance(t.target, ast.Name)
        if isinstance(t.value, ast.Constant) and t.value.value in OWNERS_ASK
    }
    says, calls = {}, set()
    for module, body in trees.items():
        for top in body:
            if isinstance(top, ast.Import | ast.ImportFrom | ast.AnnAssign):
                continue
            name = f"{module}.{getattr(top, 'name', top.lineno)}"
            for n in ast.walk(top):
                word = getattr(n, "attr", getattr(n, "id", None))
                if word in named or (isinstance(n, ast.Constant) and n.value in OWNERS_ASK):
                    says[name] = top
                if isinstance(n, ast.Call) and ast.unparse(n.func).split(".")[-1] in ("arm", "grant", "kill_clear"):
                    calls.add(name)
    assert set(says) <= OWNERS_ASK_USED_IN and calls <= {"app.create_app"}
    for name, f in says.items():
        assert isinstance(f, ast.FunctionDef) and "owner" in [a.arg for a in f.args.args], name


def test_no_listed_code_can_be_a_symbol_or_a_number_and_none_is_listed_without_a_source() -> None:
    assert known_codes() == {c for s in PINNED.values() for c in s["codes"]}
    assert all(not re.search(r"\d{5}", c) for c in known_codes())


@pytest.mark.parametrize("second", ["kept", "spoiled"])
def test_the_codes_outlive_a_restart_and_are_checked_again_when_read(w: World, second: str) -> None:
    """The unit dies after the answer and before the outcome: the next start tells the codes from the night's mark."""
    green_night(w, late=REFUSED)
    _answered(w, ["SETTINGS_CHANGED"])
    w.night()
    for name in ("outcome", "message"):
        (w.marks / f"{DAY}.{name}").unlink()
    if second == "spoiled":
        mark = w.marks / f"{DAY}.request"
        mark.write_text(mark.read_text().replace("SETTINGS_CHANGED", "ZZZQ_NEW"))
    r = w.night()
    assert w.calls("auto-arm-request") == 1 and len(r.telegram) == 2, "this test took the message's mark away"
    told = "(SETTINGS_CHANGED)" if second == "kept" else "arm request refused. Details"
    assert told in r.telegram[1] and "ZZZQ" not in r.telegram[1] + json.dumps(w.outcome())


LET_GO = {**ARMED, "armed": False}


@pytest.mark.parametrize("confirmed", [True, False])
def test_an_arming_taken_and_let_go_before_the_check_did_not_arm_in_its_own_words(w: World, confirmed: bool) -> None:
    """A disarm, a kill, or the order service letting it go, between the take and 09:59."""
    green_night(w, late=LET_GO, sent={**(ARMED if confirmed else LET_GO), "judged": False})
    w.state("late", night=LET_GO, outcome="taken")
    r = w.night()
    assert w.outcome()["outcome"] == "did_not_arm" and w.outcome()["reasons"] == ["let_go"]
    assert w.confirm_path.exists() == confirmed == w.outcome()["confirmed"]
    assert w.started_at("auto-arm-state")[-1] == "09:59:30", "known at the first look, not waited for"
    assert len(r.telegram) == 1 and "taken, then let go before the check" in r.telegram[0] and not r.pushover
    assert (r.rc, r.ok, r.fail) == (0, 1, 0)


@pytest.mark.parametrize(
    ("late", "word", "reasons"),
    [
        (LET_GO, "did_not_arm", ["not_taken"]),
        ({**LET_GO, "refused": True}, "taken", None),
        ({**LET_GO, "attempted": False}, "taken", None),
        ({**LET_GO, "armed": 0}, "taken", None),
        ({**LET_GO, "taken": "yes"}, "taken", None),
    ],
)
def test_let_go_is_said_only_when_the_api_says_taken_and_every_flag_agrees(
    w: World, late: Night, word: str, reasons: list[str] | None
) -> None:
    green_night(w, late=late)
    w.state("late", night=late, outcome=word)
    r = w.night()
    if reasons is None:
        assert w.outcome()["outcome"] == "not_established" and told_not_known(r) == NOT_READ and r.rc == 1
    else:
        assert w.outcome()["reasons"] == reasons and len(r.telegram) == 1 and r.rc == 0


def test_a_request_answered_armed_whose_arming_is_withdrawn_did_not_arm(w: World) -> None:
    """The api withdraws an arming execution did not report taken by 09:59. One message; the 200 proved nothing."""
    green_night(w, late=WITHDRAWN, sent={"attempted": True, "armed": True})
    r = w.night()
    assert w.outcome()["request"] == "requested" and not w.confirm_path.exists()
    assert w.outcome()["outcome"] == "did_not_arm" and w.outcome()["reasons"] == ["not_taken"]
    assert len(r.telegram) == 1 and r.telegram[0].startswith(DID_NOT_ARM) and "not taken" in r.telegram[0]
    assert (r.rc, r.ok, r.fail) == (0, 1, 0)


def test_an_arming_confirmed_and_then_withdrawn_did_not_arm(w: World) -> None:
    green_night(w, late=WITHDRAWN, sent={**ARMED, "judged": False})
    r = w.night()
    assert w.confirm_path.exists() and w.outcome()["reasons"] == ["not_taken"]
    assert len(r.telegram) == 1 and (r.rc, r.ok, r.fail) == (0, 1, 0)


@pytest.mark.parametrize(
    ("late", "reason"),
    [
        (REFUSED, "request_refused"),
        ({"attempted": False, "judged": True}, "not_requested"),
        ({**ARMED, "taken": False}, "not_taken"),
        ({**ARMED, "armed": False}, "not_taken"),
        ({**ARMED, "taken": "yes"}, "not_taken"),
        ({**ARMED, "armed": 1}, "not_taken"),
        ({**ARMED, "refused": True}, "request_refused"),
    ],
)
def test_anything_but_served_and_taken_did_not_arm(w: World, late: Night, reason: str) -> None:
    green_night(w, late=late)
    r = w.night()
    assert w.outcome()["outcome"] == "did_not_arm" and w.outcome()["reasons"] == [reason]
    assert len(r.telegram) == 1 and (r.rc, r.ok, r.fail) == (0, 1, 0)


@pytest.mark.parametrize(
    ("late", "word", "outcome", "reasons"),
    [
        (ARMED, "taken", "armed_confirmed", []),
        (WITHDRAWN, "did_not_arm", "did_not_arm", ["not_taken"]),
        (REFUSED, "did_not_arm", "did_not_arm", ["request_refused"]),
    ],
)
def test_the_apis_own_word_for_the_night_agrees_with_its_flags(
    w: World, late: Night, word: str, outcome: str, reasons: list[str]
) -> None:
    green_night(w, late=late)
    w.state("late", night=late, outcome=word)
    r = w.night()
    assert (w.outcome()["outcome"], w.outcome()["reasons"]) == (outcome, reasons) and r.rc == 0


@pytest.mark.parametrize(
    ("late", "word"),
    [(ARMED, "did_not_arm"), (ARMED, "pending"), (WITHDRAWN, "taken"), (WITHDRAWN, "pending"), (ARMED, "ZZZQ")],
)
def test_flags_and_word_that_disagree_establish_nothing(w: World, late: Night, word: str) -> None:
    """The night's flags are what is read. Where the api also gives its one word and the two disagree, neither is
    believed: not armed-and-confirmed, and not "did not arm"."""
    green_night(w, late=late)
    w.state("late", night=late, outcome=word)
    r = w.night()
    assert w.outcome()["outcome"] == "not_established" and (r.rc, r.ok, r.fail) == (1, 0, 1)
    assert told_not_known(r) == NOT_READ and "ZZZQ" not in json.dumps(w.outcome()) + r.telegram[0]


def test_a_refused_request_is_not_asked_about_again_until_the_deadline(w: World) -> None:
    green_night(w, late=REFUSED)
    w.night()
    assert w.started_at("auto-arm-state") == ["09:40:00", "09:47:00", "09:48:35", "09:59:30"]


LATE_UNREADABLE = {
    "nothing": "",
    "a-word": "armed\n",
    "not-json": "{\n",
    "no-date": json.dumps({"schema": "quantdesk/auto-arm-state@1", "ts": "@NOW@", "night": ARMED}) + "\n",
    "another-schema": json.dumps({"schema": "x", "ny_date": DAY, "ts": "@NOW@", "granted": True, "night": ARMED})
    + "\n",
}


@pytest.mark.parametrize("case", LATE_UNREADABLE)
def test_an_outcome_that_cannot_be_read_is_not_claimed_either_way(w: World, case: str) -> None:
    """Not armed-and-confirmed, and not "did not arm": the unit fails, and the outside check is told /fail."""
    green_night(w)
    w.state("late", text=LATE_UNREADABLE[case])
    r = w.night()
    assert r.rc == 1 and (r.ok, r.fail) == (0, 1)
    assert w.outcome()["outcome"] == "not_established" and w.outcome()["reasons"] == ["state_not_read"]
    assert told_not_known(r) == NOT_READ, "one message, and it does not claim that the night did not arm"
    assert w.calls("auto-arm-request") == 1
    assert w.started_at("auto-arm-state")[-1] == "10:02:00", "it asks again for a while, then gives up"


@pytest.mark.parametrize(
    "over",
    [
        {"night": {**ARMED, "judged": False}},
        {"night": ARMED, "ny_date": PREV},
        {"night": ARMED, "ts": iso(epoch(DAY, "09:58:59"))},
        {"night": ARMED, "ts": iso(epoch(DAY, "09:59:40"))},
    ],
    ids=["deadline-not-judged", "another-day", "answered-before-the-deadline", "stamped-ahead"],
)
def test_an_api_that_has_not_judged_its_deadline_today_establishes_nothing(w: World, over: Night) -> None:
    green_night(w)
    w.state("late", 1, **over)
    w.state("late", night={**ARMED, "judged": False})
    r = w.night()
    assert r.rc == 1 and (r.ok, r.fail) == (0, 1) and w.outcome()["outcome"] == "not_established"
    assert w.started_at("auto-arm-state")[-1] == "10:02:00"


def test_an_api_that_judges_a_little_late_is_read_again(w: World) -> None:
    green_night(w)
    w.state("late", 1, night={**ARMED, "judged": False})
    r = w.night()
    assert w.started_at("auto-arm-state")[-2:] == ["09:59:30", "09:59:45"]
    assert w.outcome()["outcome"] == "armed_confirmed" and (r.rc, r.ok, r.fail) == (0, 1, 0)
    assert w.calls("auto-arm-request") == 1


# ---- confirmed is said only when the switch agrees, at the outcome step, that the arming is in force

STOP = {"action": "arm_auto_stop", "reason": "RESTART", "ts": iso(epoch(DAY, "09:55:00"))}
ON = {"state": "on", "ended_by": None}
OFF = {"state": "off", "ended_by": None}
THEIR_MARKER = "execution/auto-arm-suspended"


@pytest.mark.parametrize(
    ("over", "reason", "words"),
    [
        (
            {"switch": {"state": "suspended", "ended_by": None}},
            "suspended_after_take",
            "taken, then automatic arming was suspended",
        ),
        (
            {"switch": {"state": "suspended", "ended_by": STOP}, "granted": False},
            "suspended_after_take",
            "taken, then automatic arming was suspended",
        ),
        (
            {"switch": {"state": "off", "ended_by": STOP}, "granted": False},
            "stopped_after_take",
            "taken, then stopped by a safety stop",
        ),
        (
            {"switch": {"state": "off", "ended_by": {**STOP, "reason": None}}, "granted": False},
            "stopped_after_take",
            "taken, then stopped by a safety stop",
        ),
    ],
    ids=["suspended", "suspended-and-stopped", "stopped", "stopped-without-a-reason"],
)
def test_an_arming_the_switch_contradicts_is_not_called_confirmed(
    w: World, over: Night, reason: str, words: str
) -> None:
    """The order service let it go and its report was lost: the api still serves the arming as armed and taken."""
    green_night(w)
    w.state("late", night=ARMED, outcome="taken", **over)
    r = w.night()
    assert w.confirm_path.exists(), "confirmed at 09:48, in good order"
    assert (w.outcome()["outcome"], w.outcome()["reasons"]) == ("did_not_arm", [reason])
    assert len(r.telegram) == 1 and r.telegram[0].startswith(DID_NOT_ARM) and words in r.telegram[0]
    assert (r.rc, r.ok, r.fail) == (0, 1, 0) and "RESTART" not in r.telegram[0] + json.dumps(w.outcome())


@pytest.mark.parametrize("text", ["", "{}"], ids=["empty", "filled"])
@pytest.mark.parametrize("over", [{}, {"granted": False}], ids=["on", "withdrawn"])
def test_the_order_services_own_marker_counts_whatever_the_api_says(w: World, over: Night, text: str) -> None:
    green_night(w)
    w.state("sent", 2, night=ARMED, **over)
    w.state("late", night=ARMED, **over)
    marker = w.srv / THEIR_MARKER
    w.on_sleep(f'(( $(cat "{w.stub}/clock") >= {epoch(DAY, "09:55:00")} )) && printf %s \'{text}\' > "{marker}"')
    r = w.night()
    assert w.confirm_path.exists() and w.outcome()["reasons"] == ["suspended_after_take"] and len(r.telegram) == 1


def test_a_marker_that_cannot_be_looked_for_is_not_known(w: World) -> None:
    green_night(w)
    w.on_sleep(
        f'(( $(cat "{w.stub}/clock") >= {epoch(DAY, "09:55:00")} )) && ln -sfn /nowhere "{w.srv}/{THEIR_MARKER}"'
    )
    r = w.night()
    assert w.outcome()["outcome"] == "not_established" and w.outcome()["reasons"] == ["switch_not_known"]
    assert told_not_known(r) == "served as armed, but the switch is not known"


def test_a_yes_the_owner_withdrew_after_the_take_lets_tonight_run(w: World) -> None:
    green_night(w)
    w.state("late", night=ARMED, outcome="taken", granted=False, granted_at=None, switch=OFF)
    r = w.night()
    assert (w.outcome()["outcome"], w.outcome()["reasons"]) == ("armed_confirmed", [])
    assert w.outcome()["note"] == "the standing yes was withdrawn: tonight still runs, later nights do not"
    assert w.outcome()["note"] in r.out
    assert (r.rc, r.ok, r.fail) == (0, 1, 0) and told_armed(r)


def test_a_good_night_has_no_note(w: World) -> None:
    green_night(w)
    w.night()
    assert w.outcome()["outcome"] == "armed_confirmed" and w.outcome()["note"] is None


SWITCH_NOT_KNOWN: dict[str, Night] = {
    "not-known": {"switch": {"state": "not_known", "ended_by": None}},
    "null": {"switch": None},
    "null-and-not-granted": {"switch": None, "granted": False},
    "no-ended-by": {"switch": {"state": "off"}, "granted": False},
    "on-without-ended-by": {"switch": {"state": "on"}},
    "ended-by-is-text": {"switch": {"state": "off", "ended_by": "OWNER"}, "granted": False},
    "ended-by-is-false": {"switch": {"state": "off", "ended_by": False}, "granted": False},
    "on-and-ended": {"switch": {"state": "on", "ended_by": STOP}},
    "on-and-not-granted": {"switch": ON, "granted": False},
    "off-and-granted": {"switch": OFF},
    "granted-is-no-boolean": {"switch": OFF, "granted": None},
    "another-word": {"switch": {"state": "ON", "ended_by": None}},
    "text": {"switch": "on"},
    "list": {"switch": ["on"]},
}


@pytest.mark.parametrize("case", SWITCH_NOT_KNOWN)
def test_a_switch_that_is_not_known_is_asked_again_and_then_nothing_is_claimed(w: World, case: str) -> None:
    green_night(w)
    w.state("late", night=ARMED, outcome="taken", **SWITCH_NOT_KNOWN[case])
    r = w.night()
    assert w.started_at("auto-arm-state")[-1] == "10:02:00"
    assert w.outcome()["outcome"] == "not_established" and w.outcome()["reasons"] == ["switch_not_known"]
    assert told_not_known(r) == "served as armed, but the switch is not known" and (r.rc, r.ok, r.fail) == (1, 0, 1)


def test_an_older_requester_that_gives_no_switch_never_confirms(w: World) -> None:
    green_night(w)
    p = w.stub / "out.auto-arm-state.late"
    doc = json.loads(p.read_text())
    del doc["switch"]
    p.write_text(json.dumps(doc) + "\n")
    w.night()
    assert w.outcome()["reasons"] == ["switch_not_known"]


def test_a_switch_known_a_little_late_is_read_again(w: World) -> None:
    green_night(w)
    w.state("late", 1, night=ARMED, switch=None)
    w.night()
    assert w.outcome()["outcome"] == "armed_confirmed" and w.started_at("auto-arm-state")[-1] == "09:59:45"


@pytest.mark.parametrize(
    "switch", [ON, OFF, None, {"state": "suspended", "ended_by": None}, {"state": "off", "ended_by": STOP}]
)
@pytest.mark.parametrize(
    "late", [WITHDRAWN, REFUSED, {**ARMED, "armed": False}, {}], ids=["withdrawn", "refused", "let-go", "none"]
)
def test_no_switch_makes_up_for_a_night_that_is_not_armed_and_taken(w: World, late: Night, switch: Any) -> None:
    green_night(w)
    w.state("late", night={"judged": True, **late}, switch=switch)
    w.night()
    assert w.outcome()["outcome"] == "did_not_arm"
    assert w.outcome()["reasons"][0] in ("not_taken", "request_refused", "not_requested")


def test_a_suspension_the_decision_did_not_see_is_told_even_without_a_confirmation(w: World) -> None:
    green_night(w)
    w.state("sent", night={**ARMED, "taken": False, "judged": False})
    w.state("late", night=ARMED, switch={"state": "suspended", "ended_by": None})
    w.night()
    assert w.outcome()["reasons"] == ["suspended_after_take"] and not w.confirm_path.exists()


# ---- the requester's real document (tests/fixtures/auto-arm-state.json: printed by the order service's own state()
# at the commit named in it), with the longest codes and the longest stop it passes on

REAL = json.loads((ROOT / "tests" / "fixtures" / "auto-arm-state.json").read_text())


def real_state(w: World, which: str, **over: Any) -> None:
    doc = {**REAL[which], "ts": "@NOW@", "ny_date": w.day, **over}
    doc["night"] = {**REAL[which]["night"], "ny_date": w.day, **ARMED}
    (w.stub / "out.auto-arm-state.late").write_text(json.dumps(doc, sort_keys=True) + "\n")


@pytest.mark.parametrize(
    ("which", "over", "outcome", "reasons"),
    [
        ("longest", {"outcome": "taken"}, "not_established", ["switch_not_known"]),
        ("damaged_ended_by", {"outcome": "taken"}, "not_established", ["switch_not_known"]),
        ("withdrawn_by_the_owner", {"outcome": "taken"}, "armed_confirmed", []),
    ],
)
def test_the_real_document_is_read_whole(w: World, which: str, over: Night, outcome: str, reasons: list[str]) -> None:
    assert len(json.dumps(REAL[which])) < 1000, "far from the 2,000 characters the host takes"
    green_night(w)
    if which == "withdrawn_by_the_owner":
        over = {**over, "switch": {**REAL[which]["switch"], "state": "off"}}
    real_state(w, which, **over)
    r = w.night()
    assert (w.outcome()["outcome"], w.outcome()["reasons"]) == (outcome, reasons) and "characters" not in r.out


def test_the_longest_stop_of_the_real_document_is_a_stop_and_none_of_its_words_is_copied(w: World) -> None:
    green_night(w)
    real_state(w, "longest", outcome="taken", switch={**REAL["longest"]["switch"], "state": "off"})
    r = w.night()
    assert w.outcome()["reasons"] == ["stopped_after_take"]
    assert not re.search("x{8}|Y{8}", r.telegram[0] + json.dumps(w.outcome()) + r.out)


def test_keys_the_host_does_not_know_change_nothing(w: World) -> None:
    green_night(w)
    for phase, night in (("", {}), ("sent", {**ARMED, "judged": False}), ("late", ARMED)):
        w.state(
            phase,
            night={**night, "new": [1]},
            switch={**ON, "since": None, "new": {}},
            outcome="taken" if night else "pending",
            new="x",
        )
    w.night()
    assert w.outcome()["outcome"] == "armed_confirmed"


@pytest.mark.parametrize(("size", "read"), [(2000, True), (2001, False), (90000, False)])
def test_a_line_too_long_to_take_is_said_and_never_lost_without_a_word(w: World, size: int, read: bool) -> None:
    green_night(w)
    p = w.stub / "out.auto-arm-state.late"
    line = p.read_text().strip().replace("@NOW@", iso(epoch(DAY, "09:59:30")))
    p.write_text(line[:-1] + ',"new":"' + "x" * (size - len(line) - 9) + '"}\n')
    assert len(p.read_text().strip()) == size
    r = w.night()
    if read:
        assert w.outcome()["outcome"] == "armed_confirmed"
    else:
        assert w.outcome()["reasons"] == ["state_not_read"] and told_not_known(r) == NOT_READ
        assert f"{size} characters" in r.out


def test_a_refusal_with_every_code_at_once_is_kept_and_told(w: World) -> None:
    """The requester's answer has no limit of its own: the longest one there can be is read, five codes are shown."""
    green_night(w, late=REFUSED)
    every = sorted(known_codes())
    w.answer("refused", 409, *every)
    r = w.night()
    assert w.outcome()["request_codes"] == every[:5] and w.outcome()["request_codes_more"] == len(every) - 5
    assert f"{len(every) - 5} more" in r.telegram[0]


# ---- the message and the ping


@pytest.mark.parametrize(
    ("setting", "silent"),
    [
        ("09:00-18:00 America/New_York", True),
        ("22:00-07:00 America/New_York", False),
        ("18:00-09:00 America/New_York", False),  # longer than twelve hours: no quiet hours
        ("09:00-18:00", False),
    ],
)
@pytest.mark.parametrize("what", ["did not arm", "not known"])
def test_the_nights_message_makes_no_sound_in_the_owners_quiet_hours(
    w: World, what: str, setting: str, silent: bool
) -> None:
    """No night's outcome is danger: nothing of it is a trade that is open and cannot be protected."""
    w.put("owner/quiet-hours.env", f"QD_QUIET_HOURS={setting}\n")
    if what == "did not arm":
        w.put(BLOCK, "{}")
    else:
        green_night(w)
        w.state("late", text="")
    r = w.night()
    assert len(r.telegram) == 1 and what in r.telegram[0] and not r.pushover
    assert r.telegram[0].endswith(f"silent={str(silent).lower()}")


def test_a_message_the_pager_did_not_take_fails_the_ping_and_the_unit(w: World) -> None:
    RED["block"][2](w)
    r = w.night(STUB_TG_ANSWER='{"ok":false}')
    assert w.outcome()["outcome"] == "did_not_arm" and w.outcome()["message"] == "not_accepted"
    assert len(r.telegram) == 1, "one message, not a second try"
    assert (r.ok, r.fail) == (0, 1) and r.rc == 1, "the outside check alarms, and qd-alert@ pages the failed unit"


def test_no_pager_configured_is_a_message_not_accepted(w: World) -> None:
    RED["pager-missing"][2](w)
    (w.etc / "paging").write_text(f"QD_HC_PING_KEY={KEY}\n")
    r = w.night()
    assert not r.telegram and w.outcome()["message"] == "not_accepted" and (r.ok, r.fail, r.rc) == (0, 1, 1)


def test_a_ping_the_outside_service_did_not_take_fails_the_unit(w: World) -> None:
    green_night(w)
    (w.etc / "paging").write_text(PAGING.replace(f"QD_HC_PING_KEY={KEY}\n", ""))
    r = w.night()
    assert w.outcome()["outcome"] == "armed_confirmed" and w.outcome()["ping"] == "not_taken"
    assert r.rc == 1, "never silent: qd-alert@ pages the failed unit"


@pytest.mark.parametrize(
    "setting", [None, "", "QD_AUTO_ARM_CHECK=\n", "QD_AUTO_ARM_CHECK=Not A Slug\n", "QD_AUTO_ARM_CHECK=x\n"]
)
def test_the_checks_name_is_a_setting_and_without_it_the_unit_fails_loudly(w: World, setting: str | None) -> None:
    if setting is None:
        (w.etc / "auto-arm").unlink()
    else:
        (w.etc / "auto-arm").write_text(setting)
    green_night(w)
    r = w.night()
    assert r.rc == 1 and "hc-ping.com" not in w.pages.read_text(), "no ping to a check nobody named"
    assert w.outcome()["outcome"] == "armed_confirmed" and w.outcome()["ping"] == "not_set"


def test_installed_before_the_rest_is_there_it_tells_once_and_does_not_page(w: World) -> None:
    """No key and no program in the requester's container, no flat view, no standing yes and no outside check named
    yet: the night does not arm, the one message goes out, and the unit ends well (a failed unit pages)."""
    (w.etc / "auto-arm").unlink()
    (w.srv / FLAT).unlink()
    (w.stub / "out.auto-arm-state").unlink()
    (w.stub / "rc.auto-arm-state").write_text("1")
    r = w.night()
    assert r.rc == 0 and len(r.telegram) == 1 and not r.pushover and (r.ok, r.fail) == (0, 0), r.out
    assert w.outcome()["reasons"] == ["account_flat", "no_working_order", "figures_match"]
    assert w.outcome()["ping"] == "not_set_up" and w.calls("auto-arm-request") == 0
    assert w.night().rc == 0 and len(w.night().telegram) == 1, "started again: nothing more"
    assert w.run("qd-auto-arm", "stopped").rc == 0


def test_the_checks_name_is_not_taken_through_a_link(w: World) -> None:
    (w.etc / "auto-arm").rename(w.tmp / "elsewhere")
    (w.etc / "auto-arm").symlink_to(w.tmp / "elsewhere")
    green_night(w)
    r = w.night()
    assert r.rc == 1 and "hc-ping.com" not in w.pages.read_text() and w.outcome()["ping"] == "not_set"


def test_a_closed_day_before_the_outside_check_is_named_does_not_page(tmp_path: Path) -> None:
    w = World(tmp_path, day=CLOSED, prev="2026-12-31")
    (w.etc / "auto-arm").unlink()
    r = w.night()
    assert r.rc == 0 and w.outcome()["ping"] == "not_set_up" and not r.telegram and (r.ok, r.fail) == (0, 0)


@pytest.mark.parametrize("case", ["a-bad-name", "message-not-accepted"])
def test_a_check_named_badly_or_a_message_not_accepted_still_fails_the_unit(w: World, case: str) -> None:
    RED["block"][2](w)
    if case == "a-bad-name":
        (w.etc / "auto-arm").write_text("QD_AUTO_ARM_CHECK=x\n")
        r = w.night()
    else:
        (w.etc / "auto-arm").unlink()
        r = w.night(STUB_TG_ANSWER='{"ok":false}')
    assert r.rc == 1 and w.outcome()["ping"] == "not_set"


def test_the_ping_goes_to_the_check_the_setting_names(w: World) -> None:
    (w.etc / "auto-arm").write_text("# the outside check\nQD_AUTO_ARM_CHECK=qd-some-freed-check\n")
    green_night(w)
    assert w.night().rc == 0
    assert f'hc-ping.com/{KEY}/qd-some-freed-check"' in w.pages.read_text()
    assert KEY not in Path(f"{w.pages}.argv").read_text(), "the ping key never on a command line"


def test_messages_and_pings_go_nowhere_else(w: World) -> None:
    RED["block"][2](w)
    r = w.night()
    assert set(r.hosts) == {"api.telegram.org", "hc-ping.com"}, r.hosts


# ---- once a night, whatever is started again


def test_a_second_start_after_the_night_is_done_does_nothing_more(w: World) -> None:
    green_night(w)
    a = w.night()
    w.clock("10:05:00")
    b = w.night()
    assert w.calls("auto-arm-request") == 1 and w.calls("auto-arm-state") == 4
    assert (b.ok, b.fail) == (a.ok, a.fail) == (1, 0) and told_armed(b) and b.rc == 0


def test_a_second_start_after_a_red_night_sends_no_second_message_even_when_all_is_green_again(w: World) -> None:
    RED["block"][2](w)
    a = w.night()
    (w.srv / BLOCK).unlink()
    w.clock("09:45:00")
    w.green()
    green_night(w)
    b = w.night()
    assert len(a.telegram) == len(b.telegram) == 1 and (b.ok, b.fail) == (1, 0)
    assert w.calls("auto-arm-request") == 0 and w.outcome()["outcome"] == "did_not_arm"


def test_a_red_decision_is_final_for_the_night(w: World) -> None:
    """A unit that died after a red decision and before its message: started again with everything green, it still
    does not arm, and it does not measure the night again."""
    RED["block"][2](w)
    assert w.decide().rc == 3
    (w.srv / BLOCK).unlink()
    w.clock("09:45:00")
    w.green()
    green_night(w)
    r = w.night()
    assert w.calls("auto-arm-request") == 0 and w.outcome()["outcome"] == "did_not_arm"
    assert w.outcome()["reasons"] == ["no_reconcile_block"] and len(r.telegram) == 1
    assert w.decision()["ts"] == iso(epoch(DAY, "09:40:00")), "the red decision stands as written"


@pytest.mark.parametrize(
    "text",
    ['{"green": true, "items": {}}', "", "{", '{"green": true}', "[]"],
    ids=["no-items", "empty", "cut", "bare", "list"],
)
def test_a_decision_file_that_cannot_be_read_back_is_red(w: World, text: str) -> None:
    w.decide()
    w.decision_path.write_text(text)
    r = w.night()
    assert w.calls("auto-arm-request") == 0 and w.outcome()["outcome"] == "did_not_arm" and len(r.telegram) == 1
    assert w.outcome()["reasons"] == ["decision_unreadable"]


@pytest.mark.parametrize("value", [True, False])
def test_a_green_decision_with_an_item_this_release_does_not_know_is_not_green(w: World, value: bool) -> None:
    """Written by another release: what its item says is not known here."""
    assert w.decide().rc == 0
    doc = w.decision()
    w.decision_path.write_text(json.dumps({**doc, "items": {**doc["items"], "new_item": value}}))
    green_night(w)
    w.night()
    assert w.calls("auto-arm-request") == 0 and w.outcome()["reasons"] == ["decision_unreadable"]


@pytest.mark.parametrize(("rc", "reasons"), [(0, []), (3, ["decision_unreadable"]), (5, ["decision_failed"])])
def test_a_green_file_does_not_count_when_the_decision_itself_did_not_end_green(
    w: World, rc: int, reasons: list[str]
) -> None:
    """The step that decides is a double here: it leaves a good green file and ends as told."""
    w.clock("09:47:00")
    w.green()
    assert w.decide().rc == 0
    kept = w.tmp / "kept.json"
    w.decision_path.rename(kept)
    w.programs = w.tmp / "programs"
    shutil.copytree(ROOT / "bin", w.programs, symlinks=True)
    (w.programs / "qd-arm-decide").write_text(f"#!/usr/bin/env bash\ncp '{kept}' '{w.decision_path}'\nexit {rc}\n")
    green_night(w)
    r = w.night()
    assert w.decision()["green"] is True and w.outcome()["reasons"] == reasons, r.out
    assert w.calls("auto-arm-request") == (0 if reasons else 1)


def green_file_of_a_half_day(w: World) -> None:
    """Today's decision, whole and with every item true, for a session of the kind `half`."""
    w.clock("09:47:00")
    w.green()
    w.decide()
    doc = w.decision()
    assert doc["figures_sha256"] == FIGURES_SHA
    doc.update(green=True, red=[], session_kind="half", session_close=ny_iso(w.day, "13:00:00"))
    w.decision_path.write_text(json.dumps({**doc, "items": dict.fromkeys(ITEMS, True)}))
    green_night(w)


def test_a_green_file_of_a_half_day_requests_nothing(tmp_path: Path) -> None:
    """The step that decides is a double here. The night asks for a full session itself."""
    w = World(tmp_path, day=HALF_DAY, prev=BEFORE_HALF)
    green_file_of_a_half_day(w)
    kept = w.tmp / "kept.json"
    w.decision_path.rename(kept)
    w.programs = w.tmp / "programs"
    shutil.copytree(ROOT / "bin", w.programs, symlinks=True)
    (w.programs / "qd-arm-decide").write_text(f"#!/usr/bin/env bash\ncp '{kept}' '{w.decision_path}'\nexit 0\n")
    r = w.night()
    assert w.calls("auto-arm-request") == 0 and not w.confirm_path.exists(), r.out
    assert (w.outcome()["outcome"], w.outcome()["reasons"]) == ("did_not_arm", ["decision_unreadable"])
    assert len(r.telegram) == 1 and "decision file not readable" in r.telegram[0]


@pytest.mark.parametrize("let_go", [True, False], ids=["let-go-by-the-order-service", "still-served"])
def test_a_green_file_of_a_half_day_is_not_confirmed_after_the_request(tmp_path: Path, let_go: bool) -> None:
    """Started at 09:49 with the night's request on record: none is sent again, and root confirms nothing."""
    w = World(tmp_path, day=HALF_DAY, prev=BEFORE_HALF)
    green_file_of_a_half_day(w)
    w.marks.mkdir()
    (w.marks / f"{w.day}.request").write_text("requested\n")
    (w.stub / "calls.auto-arm-request").write_text("1")
    if let_go:
        w.state("late", night=WITHDRAWN)
    w.clock("09:49:00")
    r = w.night()
    assert w.calls("auto-arm-request") == 1 and not w.confirm_path.exists(), r.out
    assert w.outcome()["confirmed"] is False and len(r.telegram) == 1
    if let_go:
        assert w.outcome()["outcome"] == "did_not_arm" and (r.rc, r.ok, r.fail) == (0, 1, 0)
        assert f"{HALF_DAY}: taken, but the decision no longer reads green. Details" in r.telegram[0]
    else:
        assert w.outcome()["outcome"] == "not_established" and (r.rc, r.ok, r.fail) == (1, 0, 1)
        assert r.telegram[0].startswith(NOT_KNOWN)
        assert f"{HALF_DAY}: served as armed without the server's confirmation. Details" in r.telegram[0]


def test_the_requester_has_two_minutes_and_is_then_cut_off(w: World) -> None:
    """Its own patience with the api ends well before that; a shorter limit could cut the night's one request."""
    double = w.bin / "timeout"
    double.write_text(f'#!/usr/bin/env bash\necho "$*" >> "$STUB_STATE/limits"\nexec "{STUBS}/timeout" "$@"\n')
    double.chmod(0o755)
    green_night(w)
    w.night()
    limits = (w.stub / "limits").read_text().splitlines()
    (one,) = [x for x in limits if x.endswith("qd-job execution auto-arm-request auto-arm request")]
    assert one.startswith("-k 5 120 ")


def test_a_decision_of_another_day_under_todays_name_is_not_green(w: World) -> None:
    w.decide()
    w.decision_path.write_text(json.dumps({**w.decision(), "ny_date": PREV}))
    w.night()
    assert w.calls("auto-arm-request") == 0 and w.outcome()["reasons"] == ["decision_unreadable"]


def go_down_during_the_request(w: World) -> None:
    green_night(w)
    (w.stub / "kill.auto-arm-request").write_text("")
    r = w.night()
    assert r.rc != 0 and w.calls("auto-arm-request") == 1
    assert not (w.marks / f"{DAY}.outcome").exists(), "it died before any outcome"
    (w.stub / "kill.auto-arm-request").unlink()
    w.reboot()


@pytest.mark.parametrize("restart_at", ["09:48:20", "09:50:00", "09:54:00", "09:56:00", "09:58:30"])
def test_a_host_that_goes_down_during_the_request_never_requests_again(w: World, restart_at: str) -> None:
    go_down_during_the_request(w)
    w.clock(restart_at)
    w.green()
    r = w.night()
    assert w.calls("auto-arm-request") == 1, "the mark on the data disk outlives the reboot"
    assert w.started_at("auto-arm-state")[2:] == [restart_at, "09:59:30"], "no new decision; the outcome after 09:59"
    assert w.outcome()["outcome"] == "armed_confirmed" and (r.rc, r.ok, r.fail) == (0, 1, 0)


@pytest.mark.parametrize("restart_at", ["09:58:31", "09:59:10", "10:20:00", "15:00:00"])
def test_a_host_back_too_late_to_confirm_requests_nothing_and_claims_nothing(w: World, restart_at: str) -> None:
    go_down_during_the_request(w)
    w.clock(restart_at)
    w.green()
    r = w.night()
    assert w.calls("auto-arm-request") == 1 and not w.confirm_path.exists()
    assert w.outcome()["outcome"] == "not_established" and (r.rc, r.ok, r.fail) == (1, 0, 1)


def test_after_a_reboot_with_the_request_sent_a_withdrawn_arming_is_one_message(w: World) -> None:
    go_down_during_the_request(w)
    w.clock("10:20:00")
    w.state("late", night=WITHDRAWN)
    r = w.night()
    assert w.calls("auto-arm-request") == 1 and w.outcome()["reasons"] == ["not_taken"]
    assert len(r.telegram) == 1 and (r.rc, r.ok, r.fail) == (0, 1, 0)


def test_no_confirmation_once_the_decision_is_no_longer_green(w: World) -> None:
    """Started again after the request, with the day's decision measured again by hand and red: no confirmation."""
    go_down_during_the_request(w)
    w.clock("09:50:00")
    w.green()
    w.put(BLOCK, "{}")
    assert w.decide().rc == 3
    r = w.night()
    assert not w.confirm_path.exists() and w.calls("auto-arm-request") == 1
    assert w.outcome()["outcome"] == "not_established" and (r.rc, r.ok, r.fail) == (1, 0, 1)


def test_the_mark_is_on_the_data_disk_before_the_requester_starts(w: World) -> None:
    green_night(w)
    (w.stub / "kill.auto-arm-request").write_text("")
    w.night()
    mark = w.marks / f"{DAY}.request"
    assert mark.is_file() and stat.S_IMODE(w.marks.stat().st_mode) == 0o700
    assert not list(w.run_dir.rglob("*request*")), "nothing of it under /run"


def test_a_mark_that_cannot_be_written_starts_no_request(w: World) -> None:
    w.marks.mkdir(parents=True, mode=0o700)
    (w.marks / f"{DAY}.request").mkdir()  # in the way: the mark cannot be made
    green_night(w)
    r = w.night()
    assert w.calls("auto-arm-request") == 0, "no durable mark, no request"
    assert w.outcome()["reasons"] == ["state_unwritable"] and len(r.telegram) == 1


def test_a_reboot_between_the_decision_and_the_window_decides_again_and_arms_once(w: World) -> None:
    assert w.decide().rc == 0
    w.reboot()
    w.clock("09:44:00")
    w.green()
    green_night(w)
    r = w.night()
    assert w.started_at("auto-arm-request") == ["09:48:05"] and w.outcome()["outcome"] == "armed_confirmed"
    assert w.started_at("auto-arm-state")[:3] == ["09:40:00", "09:44:00", "09:47:00"], "measured again, not remembered"
    assert r.rc == 0


def test_a_reboot_after_the_window_with_nothing_sent_did_not_arm(w: World) -> None:
    assert w.decide().rc == 0
    w.reboot()
    w.clock("09:56:00")
    r = w.night()
    assert w.calls("auto-arm-request") == 0 and w.outcome()["reasons"] == ["window_passed"]
    assert len(r.telegram) == 1 and (r.rc, r.ok, r.fail) == (0, 1, 0)


def test_a_unit_that_died_while_sending_its_message_does_not_send_it_twice(w: World) -> None:
    RED["block"][2](w)
    assert w.decide().rc == 3
    w.marks.mkdir(parents=True, mode=0o700)
    (w.marks / f"{DAY}.message").write_text("sending\n")  # written before the message is handed to the pager
    r = w.night()
    assert not r.telegram, "it may have left already: never a second one"
    assert (r.ok, r.fail) == (0, 1) and r.rc == 1, "not known to be accepted: the outside check is told /fail"
    assert w.outcome()["outcome"] == "did_not_arm" and w.outcome()["message"] == "not_accepted"


def test_a_unit_that_died_after_its_message_was_accepted_sends_the_success_ping_and_no_message(w: World) -> None:
    RED["block"][2](w)
    assert w.decide().rc == 3
    w.marks.mkdir(parents=True, mode=0o700)
    (w.marks / f"{DAY}.message").write_text("accepted\n")
    r = w.night()
    assert not r.telegram and (r.rc, r.ok, r.fail) == (0, 1, 0) and w.outcome()["message"] == "accepted"


def test_yesterdays_marks_and_outcome_do_not_count_today(w: World) -> None:
    w.marks.mkdir(parents=True, mode=0o700)
    for suffix in ("request", "message"):
        (w.marks / f"{PREV}.{suffix}").write_text("accepted\n")
    (w.marks / f"{PREV}.outcome").write_text(json.dumps({"ny_date": PREV, "outcome": "armed_confirmed", "ping": "ok"}))
    w.put(f"auto-arm/decisions/{PREV}.confirm.json", "{}")
    green_night(w)
    r = w.night()
    assert w.calls("auto-arm-request") == 1 and w.outcome()["outcome"] == "armed_confirmed" and r.ok == 1
    assert json.loads(w.confirm_path.read_text())["ny_date"] == DAY


def test_an_outcome_file_of_another_day_under_todays_name_does_not_end_the_night(w: World) -> None:
    w.marks.mkdir(parents=True, mode=0o700)
    (w.marks / f"{DAY}.outcome").write_text(json.dumps({"ny_date": PREV, "outcome": "armed_confirmed"}))
    green_night(w)
    w.night()
    assert w.calls("auto-arm-request") == 1 and w.outcome()["ny_date"] == DAY


def test_the_time_unreadable_at_the_start_does_nothing_but_fail(w: World) -> None:
    (w.stub / "clock").write_text("fail")
    r = w.night()
    assert r.rc == 1 and w.calls("auto-arm-request") == 0 and (r.ok, r.fail) == (0, 1)
    assert not (w.srv / "auto-arm").exists()


def test_the_time_lost_while_waiting_starts_no_request(w: World) -> None:
    w.on_sleep(f"echo UTC > '{w.stub}/zone'")
    green_night(w)
    r = w.night()
    assert w.calls("auto-arm-request") == 0 and w.outcome()["reasons"] == ["time_unreadable"]
    assert len(r.telegram) == 1


# ---- live market data: no data, or stale data, does not arm

LIVE = ("entitlement", "stream_sip", "stream_opra", "halts", "calendar")


def md_rows(**over: str) -> list[dict[str, Any]]:
    names = (*LIVE, "budget", "tape", "tape_encoders", "tape_headroom")
    return [{"name": n, "status": over.get(n, "ok"), "code": None, "observed_at": "@NOW@"} for n in names]


def data_red(w: World, value: str, source: str = "market_data") -> None:
    r = w.decide()
    doc = w.decision()
    assert r.rc == 3 and reds(doc) == ["gateway_ready"] == doc["red"] and len(doc["items"]) == 21
    e = doc["evidence"]["gateway_ready"]
    assert (e["value"], e["from"]) == (value, source)


@pytest.mark.parametrize("name", LIVE)
@pytest.mark.parametrize("status", ["down", "degraded", "fine", None])
def test_each_live_check_must_be_ok(w: World, name: str, status: str | None) -> None:
    rows = [{**x, "status": status if x["name"] == name else "ok"} for x in md_rows()]
    w.market_data(checks=rows, code=503)
    data_red(w, status if status in ("down", "degraded") else "unreadable")


@pytest.mark.parametrize("name", LIVE)
def test_each_live_check_must_be_there_exactly_once(w: World, name: str) -> None:
    w.market_data(checks=[x for x in md_rows() if x["name"] != name])
    data_red(w, "missing")
    w.market_data(checks=[*md_rows(), {"name": name, "status": "ok"}])
    data_red(w, "unreadable")


OTHERS = {n: "down" for n in ("budget", "tape", "tape_encoders", "tape_headroom")}


def test_the_other_checks_cost_no_night_and_a_503_is_read(w: World) -> None:
    w.market_data(checks=[*md_rows(**OTHERS), {"name": "route_news", "status": "degraded"}])
    assert (w.stub / "md.code").read_text() == "503"
    assert w.decide().rc == 0 and w.decision()["evidence"]["gateway_ready"]["value"] == "ready"


BAD_DATA: dict[str, tuple[str, Change]] = {
    "503-with-no-body": ("unreadable", lambda w: w.market_data(text="", code=503)),
    "503-of-something-else": ("unreadable", lambda w: w.market_data(text='{"error":{"codes":["X"]}}', code=503)),
    "a-good-body-under-another-code": ("unreadable", lambda w: w.market_data(code=500)),
    "no-answer": ("silent", lambda w: _md(w, "rc", "7")),
    "61-seconds-old": ("stale", lambda w: w.market_data(age=61)),
    "6-seconds-ahead": ("stale", lambda w: w.market_data(age=-6)),
    "another-service": ("unreadable", lambda w: _md(w, "body", _body(w).replace("market-data", "execution"))),
    "another-schema": ("unreadable", lambda w: _md(w, "body", _body(w).replace("health@1", "health@2"))),
    "no-time": ("unreadable", lambda w: _md(w, "body", _body(w).replace('"ts": "@NOW@"', '"ts": null'))),
    "two-documents": ("unreadable", lambda w: _md(w, "body", _body(w) * 2)),
    "checks-not-a-list": (
        "unreadable",
        lambda w: w.market_data(text=json.dumps({**json.loads(_body(w)), "checks": 1})),
    ),
}


def _body(w: World) -> str:
    return (w.stub / "md.body").read_text()


@pytest.mark.parametrize("case", BAD_DATA)
def test_a_health_report_that_proves_nothing_is_red(w: World, case: str) -> None:
    value, change = BAD_DATA[case]
    change(w)
    data_red(w, value)


@pytest.mark.parametrize("age", [60, -5])
def test_the_edges_of_a_fresh_report_are_green(w: World, age: int) -> None:
    w.market_data(age=age)
    assert w.decide().rc == 0


def test_a_market_data_that_never_answers_costs_five_seconds_a_look(w: World) -> None:
    _md(w, "hangs", "")
    data_red(w, "silent")
    assert (w.stub / "md.limit").read_text().strip() == "5" and w.now == epoch(DAY, "09:40:05")


def test_the_gateways_own_reason_is_told_before_the_datas(w: World) -> None:
    w.market_data(stream_sip="down")
    w.health(status="down")
    r = w.decide()
    assert w.decision()["evidence"]["gateway_ready"]["from"] == "health" and "market-data: down (stream_sip)" in r.out


def test_the_data_is_read_at_both_looks_and_right_before_the_request(w: World) -> None:
    green_night(w)
    w.night()
    assert w.started_at("md-health") == ["09:40:00", "09:47:00", "09:48:05"]


def _stream_dies(w: World) -> str:
    dead = w.tmp / "dead"
    dead.write_text(
        _body(w).replace('"name": "stream_opra", "status": "ok"', '"name": "stream_opra", "status": "down"')
    )
    assert dead.read_text() != _body(w)
    return f"cp '{dead}' '{w.stub}/md.body'; echo 503 > '{w.stub}/md.code'"


def test_a_stream_that_dies_between_the_looks_stops_the_night_at_the_second(w: World) -> None:
    green_night(w)
    w.on_sleep(_stream_dies(w))
    r = w.night()
    assert w.outcome()["reasons"] == ["gateway_ready"] and w.calls("auto-arm-request") == 0
    assert w.started_at("md-health") == ["09:40:00", "09:47:00"]
    assert "did not arm" in r.telegram[0] and f"{DAY}: live market data not ready. Details" in r.telegram[0]


def test_a_stream_that_dies_after_the_last_look_stops_the_night_right_before_the_request(w: World) -> None:
    w.clock("09:46:10")
    w.green()
    green_night(w)
    w.on_sleep(_stream_dies(w))
    r = w.night()
    assert w.outcome()["outcome"] == "did_not_arm" and w.calls("auto-arm-request") == 0
    assert w.outcome()["reasons"] == ["stopped_before_request", "gateway_ready"]
    assert "stopped right before the request; live market data not ready. Details" in r.telegram[0]


def test_a_kill_switch_set_while_the_data_is_awaited_is_still_seen(w: World) -> None:
    w.clock("09:46:10")
    w.green()
    green_night(w)
    double = w.bin / "curl"
    kill = f"""[[ " $* " == *":8081/health "* && -s '{w.stub}/slept' ]] && echo x > '{w.srv}/control/ROOT'\n"""
    double.write_text(CURL.replace("#!/usr/bin/env bash\n", "#!/usr/bin/env bash\n" + kill, 1))
    w.night()
    assert w.outcome()["reasons"] == ["stopped_before_request", "no_kill"] and w.calls("auto-arm-request") == 0


# ---- a stream that is connected and sends nothing does not arm the night (the owner's answer to line o, 27 Dec)


def _st(w: World, name: str, text: str) -> None:
    (w.stub / f"st.{name}").write_text(text)


NEVER = {"state": "live", "last_message_at": None}  # connected, and no message since market-data started


@pytest.mark.parametrize("quiet", [("sip",), ("opra",), ("sip", "opra")])
@pytest.mark.parametrize(("was", "value"), [(61, "stale"), (3600, "stale"), (NEVER, "silent")])
def test_a_stream_that_sends_nothing_is_red(w: World, quiet: tuple[str, ...], was: Any, value: str) -> None:
    w.streams(**dict.fromkeys(quiet, was))
    data_red(w, value, "market_stream")
    age = w.decision()["evidence"]["gateway_ready"]["age_s"]
    assert age == (was if isinstance(was, int) else None)


@pytest.mark.parametrize("name", ["sip", "opra"])
@pytest.mark.parametrize("was", [0, 60, -5])
def test_the_edges_of_a_live_stream_are_green(w: World, name: str, was: int) -> None:
    seconds: dict[str, Any] = {name: was}
    w.streams(**seconds)
    assert w.decide().rc == 0 and w.decision()["evidence"]["gateway_ready"]["value"] == "ready"


BAD_STREAM: dict[str, tuple[str, Any]] = {
    "6-seconds-ahead": ("unreadable", -6),
    "no-such-stream": ("missing", None),
    "no-time-of-a-message": ("missing", {"state": "live"}),
    "not-an-object": ("unreadable", "live"),
    "a-list": ("unreadable", []),
    "a-time-without-a-zone": ("unreadable", {"last_message_at": f"{DAY}T14:40:00"}),
    "a-number-for-a-time": ("unreadable", {"last_message_at": epoch(DAY, "09:40:00")}),
    "an-empty-time": ("unreadable", {"last_message_at": ""}),
    "false-for-a-time": ("unreadable", {"last_message_at": False}),
}


@pytest.mark.parametrize("name", ["sip", "opra"])
@pytest.mark.parametrize("case", BAD_STREAM)
def test_a_stream_whose_last_message_is_not_known_is_red(w: World, name: str, case: str) -> None:
    value, was = BAD_STREAM[case]
    w.streams(**{name: was})
    data_red(w, value)


BAD_STREAMS: dict[str, tuple[str, Change]] = {
    "404": ("unreadable", lambda w: w.streams(code=404)),
    "503": ("unreadable", lambda w: w.streams(code=503)),
    "no-answer": ("silent", lambda w: _st(w, "rc", "7")),
    "not-json": ("unreadable", lambda w: w.streams(text="ok")),
    "cut-off": ("unreadable", lambda w: w.streams(text='{"sip": {"last_message_at": "@SIP@"}')),
    "empty": ("unreadable", lambda w: w.streams(text="")),
    "a-list": ("unreadable", lambda w: w.streams(text="[]")),
    "two-documents": ("unreadable", lambda w: _st(w, "body", (w.stub / "st.body").read_text() * 2)),
    "served-61-seconds-ago": ("stale", lambda w: w.streams(age=61)),
    "served-6-seconds-ahead": ("stale", lambda w: w.streams(age=-6)),
    "no-serving-time": (
        "unreadable",
        lambda w: _st(w, "body", (w.stub / "st.body").read_text().replace('"@SERVED@"', "null")),
    ),
}


@pytest.mark.parametrize("case", BAD_STREAMS)
def test_a_streams_answer_that_proves_nothing_is_red(w: World, case: str) -> None:
    value, change = BAD_STREAMS[case]
    change(w)
    data_red(w, value)


@pytest.mark.parametrize("age", [60, -5])
def test_the_edges_of_a_fresh_streams_answer_are_green(w: World, age: int) -> None:
    w.streams(age=age)
    assert w.decide().rc == 0


def test_streams_that_never_answer_cost_five_seconds_a_look(w: World) -> None:
    _st(w, "hangs", "")
    data_red(w, "silent")
    assert (w.stub / "st.limit").read_text().strip() == "5" and w.now == epoch(DAY, "09:40:05")


@pytest.mark.parametrize("name", LIVE)
def test_live_streams_do_not_make_up_for_a_red_report(w: World, name: str) -> None:
    w.market_data(checks=md_rows(**{name: "down"}), code=503)
    data_red(w, "down")
    assert not (w.stub / "at.md-streams").exists(), "not asked: the night is red already"


def test_the_log_names_the_quiet_stream(w: World) -> None:
    w.streams(opra=300)
    assert "market-data: stale (opra_no_data)" in w.decide().out


def test_the_streams_are_read_at_both_looks_and_right_before_the_request(w: World) -> None:
    green_night(w)
    w.night()
    assert w.calls("auto-arm-request") == 1 and w.outcome()["outcome"] == "armed_confirmed"
    assert w.started_at("md-streams") == ["09:40:00", "09:47:00", "09:48:05"]


def _falls_quiet(w: World, name: str) -> str:
    return f"echo 90 > '{w.stub}/st.{name}'"


@pytest.mark.parametrize("name", ["sip", "opra"])
def test_a_stream_that_falls_quiet_between_the_looks_stops_the_night_at_the_second(w: World, name: str) -> None:
    green_night(w)
    w.on_sleep(_falls_quiet(w, name))
    r = w.night()
    assert w.outcome()["reasons"] == ["gateway_ready"] and w.calls("auto-arm-request") == 0
    assert w.started_at("md-streams") == ["09:40:00", "09:47:00"]
    assert len(r.telegram) == 1 and f"{DAY}: no live market data is arriving. Details" in r.telegram[0]


@pytest.mark.parametrize("name", ["sip", "opra"])
def test_a_stream_that_falls_quiet_after_the_last_look_stops_the_night_before_the_request(w: World, name: str) -> None:
    w.clock("09:46:10")
    w.green()
    green_night(w)
    w.on_sleep(_falls_quiet(w, name))
    r = w.night()
    assert w.outcome()["outcome"] == "did_not_arm" and w.calls("auto-arm-request") == 0
    assert w.outcome()["reasons"] == ["stopped_before_request", "gateway_ready"]
    assert "stopped right before the request; no live market data is arriving. Details" in r.telegram[0]


def test_slow_answers_at_every_look_still_leave_time_for_the_night(w: World) -> None:
    """Each of the two calls takes almost its whole 5 s at each of the three looks; the night arms all the same."""
    green_night(w)
    double = w.bin / "curl"
    slow = """if [[ " $* " == *" http://172.30.0.21:8081/"[hs]* ]]; then
  echo $(( $(cat "$STUB_STATE/clock") + 4 )) > "$STUB_STATE/clock"
fi
"""
    double.write_text(CURL.replace("#!/usr/bin/env bash\n", "#!/usr/bin/env bash\n" + slow, 1))
    w.night()
    assert w.outcome()["outcome"] == "armed_confirmed" and w.calls("auto-arm-request") == 1


# ---- one run at a time: one lock over the whole run, taken before anything is read or removed


@contextlib.contextmanager
def another_run(w: World) -> Iterator[None]:
    """Another run of the night holds its lock, with its process id and its name in it."""
    with held(w, "qd-auto-arm"):
        yield


@contextlib.contextmanager
def held(w: World, prog: str, pid: int | None = None) -> Iterator[IO[str]]:
    """The holder is a live process of its own. Never this test's: that is the parent of the night it starts, and a
    parent's id in the lock means "share it" (qd_arm_alone), which no holder on the host is to the night."""
    lock = w.run_dir / "auto-arm.lock"
    with subprocess.Popen(["/bin/sleep", "600"]) as holder:
        try:
            lock.write_text(f"{pid or holder.pid}\n{prog}\n")
            with lock.open("a") as fh:
                fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
                yield fh
        finally:
            holder.kill()


def everything(w: World) -> dict[str, bytes]:
    return {str(p.relative_to(w.srv)): p.read_bytes() for p in sorted(w.srv.rglob("*")) if p.is_file()}


@pytest.mark.parametrize("at", ["09:30:00", "09:40:00", "09:50:00", "10:20:00"])
def test_a_second_run_does_nothing_at_all_and_its_last_word_does_not_fail_the_first(w: World, at: str) -> None:
    green_night(w)
    assert w.decide().rc == 0
    before, calls = everything(w), w.calls("auto-arm-state")
    w.clock(at)
    with another_run(w):
        r = w.night()
        assert r.rc == 0 and everything(w) == before and w.calls("auto-arm-state") == calls
        r = w.run("qd-auto-arm", "stopped")
        assert r.rc == 0 and everything(w) == before
    assert (r.ok, r.fail) == (0, 0) and not r.telegram and not r.pushover and not r.hosts
    assert w.calls("auto-arm-request") == 0


def test_only_the_nights_own_decision_shares_a_lock_that_names_the_parent(w: World) -> None:
    """The night waits for a holder whose id is its own parent's (this test's): it takes the lock for itself when it is
    let go, with its own name in it, and its decision then finds the night's name and shares it."""
    green_night(w)
    gone = w.tmp / "gone"
    w.on_sleep(f"touch '{gone}' && /bin/sleep 1")
    with held(w, "qd-arm-decide", os.getpid()) as fh:

        def let_go() -> None:
            while not gone.exists():
                time.sleep(0.05)
            fcntl.flock(fh, fcntl.LOCK_UN)

        t = threading.Thread(target=let_go)
        t.start()
        w.night()
        gone.touch()
        t.join()
    assert w.outcome()["outcome"] == "armed_confirmed"
    assert (w.run_dir / "auto-arm.lock").read_text().splitlines()[1:] == ["qd-auto-arm"]


def test_the_last_word_of_a_run_that_died_is_a_failure_once_no_run_holds_the_lock(w: World) -> None:
    with another_run(w):
        assert w.run("qd-auto-arm", "stopped").fail == 0
    assert w.run("qd-auto-arm", "stopped").fail == 1


def test_a_run_started_by_hand_while_the_night_waits_leaves_the_night_as_it_is(w: World) -> None:
    """The whole program twice, not a stand-in for the lock: the second starts in the first one's first wait."""
    green_night(w)
    unit, out = ROOT / "bin" / "qd-auto-arm", w.tmp / "second"
    w.on_sleep(f"rm -f \"$0\"; '{unit}' > '{out}' 2>&1; echo \"rc $?\" >> '{out}'; '{unit}' stopped >> '{out}' 2>&1")
    r = w.night()
    assert "rc 0" in out.read_text() and w.calls("auto-arm-request") == 1
    assert w.started_at("auto-arm-state")[:2] == ["09:40:00", "09:47:00"], "measured by the first run alone"
    assert w.outcome()["outcome"] == "armed_confirmed" and (r.rc, r.ok, r.fail) == (0, 1, 0) and told_armed(r)


def test_a_decision_made_by_hand_during_a_run_removes_and_writes_nothing(w: World) -> None:
    assert w.decide().rc == 0
    before = everything(w)
    with another_run(w):
        r = w.decide()
    assert r.rc not in (0, 3, 4) and r.stdout == "" and everything(w) == before


DEAD = 2**22 + 7  # above any process id


@pytest.mark.parametrize(("prog", "pid"), [("qd-arm-decide", None), ("qd-auto-arm", DEAD)])
@pytest.mark.parametrize("until", ["09:40:05", "09:44:55"])
def test_a_lock_held_at_the_start_by_a_command_that_is_not_the_night_is_waited_for(
    w: World, prog: str, pid: int | None, until: str
) -> None:
    """A decision made by hand that is still measuring at 09:40, or what a killed run left behind."""
    green_night(w)
    gone = w.tmp / "gone"
    w.on_sleep(f"(( $(cat '{w.stub}/clock') >= {epoch(DAY, until)} )) && touch '{gone}' && /bin/sleep 1")
    with held(w, prog, pid) as fh:
        stop = threading.Event()

        def let_go() -> None:
            while not gone.exists() and not stop.wait(0.05):
                pass
            fcntl.flock(fh, fcntl.LOCK_UN)

        t = threading.Thread(target=let_go)
        t.start()
        try:
            r = w.night()
        finally:
            stop.set()
            t.join()
    assert w.outcome()["outcome"] == "armed_confirmed" and (r.rc, r.ok, r.fail) == (0, 1, 0) and told_armed(r)
    looks = w.started_at("auto-arm-state")[:2]
    assert looks[0] >= until and looks[1] == "09:47:00" and w.calls("auto-arm-request") == 1
    assert (w.run_dir / "auto-arm.lock").read_text().splitlines()[1:] == ["qd-auto-arm"], (
        "the night's own name is in it"
    )


@pytest.mark.parametrize(
    ("at", "ends"), [("09:40:00", "09:45"), ("09:44:30", "09:45"), ("09:50:00", "09:51"), ("10:20:00", "10:21")]
)
def test_a_lock_that_stays_held_gives_the_night_an_outcome_and_its_one_message(w: World, at: str, ends: str) -> None:
    green_night(w)
    w.clock(at)
    with held(w, "qd-arm-decide"):
        r = w.night()
        assert w.outcome()["outcome"] == "did_not_arm" and w.outcome()["reasons"] == ["lock_held"]
        assert len(r.telegram) == 1 and "held the night's lock" in r.telegram[0] and not r.pushover
        assert (r.rc, r.ok, r.fail) == (0, 1, 0)
        assert dt.datetime.fromisoformat(w.outcome()["ts"]).astimezone(NY).strftime("%H:%M") == ends
        again = w.run("qd-auto-arm", "stopped")
        assert (again.rc, again.ok, again.fail) == (0, 1, 0), "the outcome is there: the first run's ping and no other"
    assert w.calls("auto-arm-request") == 0 and w.calls("auto-arm-state") == 0


def test_a_lock_held_after_the_request_was_made_is_not_known_never_did_not_arm(w: World) -> None:
    green_night(w)
    (w.stub / "kill.auto-arm-request").write_text("")
    w.night()
    w.clock("09:50:00")
    with held(w, "qd-arm-decide"):
        r = w.night()
    assert (w.outcome()["outcome"], w.outcome()["reasons"]) == ("not_established", ["lock_held"])
    assert (r.rc, r.fail, len(r.telegram)) == (1, 1, 1) and w.calls("auto-arm-request") == 1


def test_a_run_before_the_nights_time_does_not_wait_for_a_lock(w: World) -> None:
    w.clock("09:30:00")
    with held(w, "qd-arm-decide"):
        r = w.night()
    assert r.rc == 0 and w.now < epoch(DAY, "09:31:00") and not (w.srv / "auto-arm").exists()


def test_the_last_word_of_a_run_that_died_is_said_while_another_command_holds_the_lock(w: World) -> None:
    with held(w, "qd-auto-arm", DEAD):
        r = w.run("qd-auto-arm", "stopped")
    assert (r.rc, r.fail) == (0, 1)


def test_no_lock_no_night(w: World) -> None:
    green_night(w)
    (w.run_dir / "auto-arm.lock").mkdir()
    r = w.night()
    assert (r.rc, r.ok, r.fail) == (1, 0, 1) and w.calls("auto-arm-request") == 0
    assert not (w.srv / "auto-arm").exists() and w.decide().rc not in (0, 3, 4)


# ---- the unit's last word when its run ended some other way


def test_a_run_that_ended_without_an_outcome_is_told_to_the_outside_check_as_a_failure(w: World) -> None:
    green_night(w)
    (w.stub / "kill.auto-arm-request").write_text("")
    w.night()
    w.clock("09:48:30")
    r = w.run("qd-auto-arm", "stopped")
    assert (r.rc, r.ok, r.fail) == (0, 0, 1)
    assert w.calls("auto-arm-request") == 1 and w.calls("auto-arm-state") == 2, "the last word starts nothing"


def test_the_last_word_adds_nothing_to_a_night_that_was_told(w: World) -> None:
    green_night(w)
    w.night()
    r = w.run("qd-auto-arm", "stopped")
    assert (r.rc, r.ok, r.fail) == (0, 1, 0), "the one success ping of the run, no second ping"


def test_the_last_word_before_the_slot_says_nothing(w: World) -> None:
    w.clock("09:30:00")
    r = w.run("qd-auto-arm", "stopped")
    assert (r.rc, r.ok, r.fail) == (0, 0, 0)


def test_the_unit_takes_no_other_argument_and_has_no_switch(w: World) -> None:
    for args in (["--dry-run"], ["--force"], ["arm"], ["--now"], ["request"], ["stopped", "x"]):
        r = w.run("qd-auto-arm", *args)
        assert r.rc == 2 and w.calls("auto-arm-request") == 0 and not (w.srv / "auto-arm").exists(), args


# =====================================================================================================================
# what ships: the two helpers and the one unit
# =====================================================================================================================


def test_nothing_that_ships_has_a_dry_run_a_test_switch_or_a_setting_from_the_environment() -> None:
    """Hard rule 1. Every QD_ name the three helpers read is set by the library, which ignores the environment on the
    host; the one setting is a file beside the paging file."""
    lib = (ROOT / "bin" / "qd-lib.sh").read_text()
    for script in ("qd-arm-decide", "qd-auto-arm", "qd-arm-after-score"):
        text = (ROOT / "bin" / script).read_text()
        code = "\n".join(x for x in text.splitlines() if not x.lstrip().startswith("#"))
        assert not re.search(r"dry.?run|simulat|shadow|QD_TEST|STUB_|fixture|--force|--skip", code, re.I), script
        assert not re.search(r"\$\{[A-Z][A-Z0-9_]*:[-=]", code), f"{script}: a default for a name from the environment"
        for name in sorted(set(re.findall(r"\$\{?(QD_[A-Z0-9_]+)", code))):
            assert re.search(rf"\b{name}=", lib), f"{script} reads {name}, which the library does not set"
        assert os.access(ROOT / "bin" / script, os.X_OK)
    assert 'QD_ARM_ITEMS="' + " ".join(ITEMS) + '"' in lib


def units() -> tuple[str, str]:
    return (
        (ROOT / "systemd" / "qd-auto-arm.service").read_text(),
        (ROOT / "systemd" / "qd-auto-arm.timer").read_text(),
    )


def test_one_unit_runs_every_step_and_one_timer_starts_it() -> None:
    service, timer = units()
    lines = service.splitlines()
    assert "ExecStart=/usr/local/sbin/qd-auto-arm" in lines and "Type=oneshot" in lines
    assert sum(1 for x in lines if x.startswith("ExecStart=")) == 1, "the steps are one program, in order"
    assert "OnCalendar=Mon..Fri 09:40:00 America/New_York" in timer.splitlines()
    assert "Unit=qd-auto-arm.service" in timer.splitlines() and "AccuracySec=1s" in timer.splitlines()
    assert sorted(p.name for p in (ROOT / "systemd").glob("*arm*")) == ["qd-auto-arm.service", "qd-auto-arm.timer"]


def test_the_unit_is_skipped_when_the_checkout_does_not_have_the_program() -> None:
    """An older checkout installed over this one leaves the unit, its timer and the program in place beside an older
    library. The program in the checkout is what is gone then, with the compose service: a condition that does not hold
    skips the unit, which is no failure and pages nothing. The installed copy proves nothing."""
    service, _ = units()
    found = [x for x in service.split("[Service]")[0].splitlines() if x.startswith("Condition")]
    lib = (ROOT / "bin" / "qd-lib.sh").read_text()
    assert 'QD_ROOT="${QD_ROOT:-/srv/quantdesk}"' in lib and 'QD_INFRA="${QD_INFRA:-$QD_ROOT/infra}"' in lib
    assert found == ["ConditionPathExists=/srv/quantdesk/infra/bin/qd-auto-arm"]
    assert (ROOT / "bin" / "qd-auto-arm").is_file()


def test_no_job_file_gives_the_decision_the_request_or_the_confirmation_a_timer_of_its_own() -> None:
    for f in sorted((ROOT / "jobs").glob("*.yaml")):
        for job in yaml.safe_load(f.read_text())["jobs"]:
            assert "auto-arm" not in job["name"] and not any("auto-arm" in a for a in job.get("args", [])), (f, job)


def test_a_start_missed_while_the_host_was_down_is_not_made_up_for() -> None:
    """Persistent=false, as every timer of the session: after a reboot past 09:40 the unit does not run, and the
    outside check alarms on the silence. (Started by hand after the window, it tells the owner it did not arm.)"""
    service, timer = units()
    assert "Persistent=false" in timer.splitlines() and "WantedBy=timers.target" in timer.splitlines()
    assert "Restart=" not in service and "WantedBy" not in service, "nothing starts it again by itself"


def test_the_unit_pages_when_it_fails_and_tells_the_outside_check_however_it_ended() -> None:
    service, _ = units()
    lines = service.splitlines()
    assert "OnFailure=qd-alert@%n.service" in lines
    assert "ExecStopPost=-/usr/local/sbin/qd-auto-arm stopped" in lines
    (limit,) = [int(x.split("=")[1]) for x in lines if x.startswith("TimeoutStartSec=")]
    assert 22 * 60 + 30 < limit <= 30 * 60, "09:40 to the last outcome read at 10:02, the message and the ping"


def test_the_unit_waits_for_the_turn_up_check_and_for_docker() -> None:
    service, _ = units()
    (after,) = [x for x in service.splitlines() if x.startswith("After=")]
    for unit in ("qd-clone-turnup.service", "docker.service", "time-sync.target", "qd-secrets.service"):
        assert unit in after.split("=", 1)[1].split()


def test_the_installer_takes_the_unit_as_it_takes_every_static_unit() -> None:
    """bin/qd-install-units copies systemd/*.service and *.timer and enables every timer file there: it needs no line
    for this one."""
    text = (ROOT / "bin" / "qd-install-units").read_text()
    assert "install -m 0644 systemd/*.slice systemd/*.service systemd/*.timer /etc/systemd/system/" in text
    assert "static_timers=(systemd/*.timer)" in text and "qd-auto-arm" not in text and "qd-arm-decide" not in text
    assert "install -m 0755 bin/qd-* " in text


def test_the_pager_checks_exit_3_is_still_quiet_at_0905_and_is_red_here(w: World) -> None:
    """The 09:05 unit takes exit 3 as success (it must not ring at 01:05 Sydney). Here the same failed check is red."""
    argv = [sys.executable, str(ROOT / "bin" / "qd-render-units"), "--out", str(w.tmp / "units")]
    jobs = str(ROOT / "jobs" / "execution.yaml")
    rendered = subprocess.run([*argv, jobs], capture_output=True, text=True, check=False)
    assert rendered.returncode == 0, rendered.stderr
    assert "SuccessExitStatus=3" in (w.tmp / "units" / "qd-execution-pager-check.service").read_text().splitlines()
    w.edit(PAGER, channels={"pushover": "unreachable", "telegram": "accepted"})
    r = w.night()
    assert w.outcome()["reasons"] == ["pager_passed_today"] and len(r.telegram) == 1
