"""A few days of an order service's own files, written by the OLD order service itself (its real gateway, journal, trade
store, latches and end-of-day job, on its own repo's broker double). Invented data. usage: past.py <folder>

Tue 22 Dec: armed by hand, one option trade opened and closed, the arming ends by its time. Wed 23 Dec: not armed.
Thu 24 Dec (half day): armed by hand, disarmed by the owner before the close. The end-of-day job ran each day."""
import datetime as dt
import json
import sys
from pathlib import Path

from quantdesk_core.clock import ET
from quantdesk_core.config import Environment
from quantdesk_core.safety import AccountPolicy

from doubles.rig import Rig
from quantdesk_execution import jobs, runtime

root = Path(sys.argv[1])
occ = "ABC261224C00020000"


def at(day, h, m):
    return dt.datetime(2026, 12, day, h, m, tzinfo=ET)


r = Rig(root, now=at(22, 9, 31), engines=("options_clone",))
r.b.account_number = "PA0000000042"
r.policy = AccountPolicy(env=Environment.PAPER, account_ref="live-main", account_number="PA0000000042",
                         deny=frozenset({"PA3VG00001"}))
r.build()
r.verify_pager()
ledger = runtime.Pages(None, lambda c: c, lambda *a, **k: None, Environment.PAPER, ledger=r.data / "pages.jsonl", now=r.clock)
r.page = lambda code: (r.pages.append(code), ledger.page(code))[0]
r.build()


def to(when, step=60):
    while r.clock.t < when:
        r.clock.t = min(when, r.clock.t + dt.timedelta(seconds=step))
        r.beat()
        r.gw.poll()


def eod(day):
    to(at(day, 16, 45), 600)
    r.build(job=True)
    code = jobs.eod_reconcile(r.gw, r.b, r.data)
    assert code == jobs.OK, code
    r.build()


r.arm(env="paper", expires_at=at(22, 16, 0).isoformat())
assert r.gw.armed(), r.gw.arm_refused
to(at(22, 9, 50))
r.quotes.set(occ, "1.99", "2.01")
d = r.intent(engine="options_clone", option=True, occ=occ, qty=1, limit=2.0, stop=1.5, max_loss=300)
a = r.submit(d)
assert a.status == "accepted", a.codes
t = r.trade(d)
r.b.fill(t.entry_cid, "2.00")
for _ in range(5):
    r.clock.sleep(2); r.beat(); r.gw.poll()
assert t.held == 1 and t.stop_broker_id, (t.held, t.state)
to(at(22, 10, 20), 30)
r.quotes.set(occ, "2.40", "2.42")
r.fill_sells_when_sleeping(occ)
x = r.submit(r.intent("exit", engine="options_clone", option=True, occ=occ, qty=1, limit=2.40, reason="TARGET"))
print("exit", x.status, x.codes)
for _ in range(20):
    r.clock.sleep(2); r.beat(); r.quotes.set(occ, "2.40", "2.42"); r.gw.poll()
assert t.held == 0, (t.held, t.state)
r.clock.on_sleep.clear()
eod(22)
assert not r.gw.armed()
r.arm_record = None
to(at(23, 9, 35), 1800)
eod(23)
to(at(24, 9, 35), 1800)
r.arm(env="paper", expires_at=at(24, 12, 55).isoformat())
assert r.gw.armed(), r.gw.arm_refused
to(at(24, 11, 55))
r.arm_record = None  # the owner pressed Disarm: the control service says not armed
r.gw.poll()
assert not r.gw.armed()
eod(24)
rows = [json.loads(line) for line in (r.data / "journal" / "execution.jsonl").read_text().splitlines()]
print("rows", len(rows), "disarms", [(x["ts"], x["reason_code"]) for x in rows if x.get("type") == "disarm"])
print("pages", sorted(set(r.pages)))
print(sorted(str(p.relative_to(r.data)) for p in r.data.rglob("*") if p.is_file()))
print(json.loads(next((r.data / "trades").glob("*.json")).read_text()))
