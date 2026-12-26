"""One whole morning of the new bot, with a signal at 10:26 on which it buys, over ONE old plan file of an earlier day."""
import contextlib
import io
import sys
import tempfile
from pathlib import Path

from quantdesk_options_clone.plan import OptionPlan, PlanStore
from tests.ported.world import DAY, World, at, run_until


def plan(day, state, **kw):
    return OptionPlan(f"{day}-O-1", day, "SPY", "SPY261211C00580000", "call", "retest", "PDH", 579.5, 575.0, None, 1.53, 1.5, 1.0, "10:30",
                      **{**dict(state=state, seq=1, fill=1.5, filled_at=f"{day}T15:30:00+00:00", entry_id=f"qd-options_clone-{day.replace(chr(45), str())}-0000000000000001", stop_price=1.05,
                                entry_sent_at=f"{day}T15:29:58+00:00"), **kw})  # fmt: skip


T, F = "2026-12-01", "2026-11-25"  # the day before (the same week), and a day of the week before
OUT = dict(exit_fill=0.5, exit_reason="stop")
HAND = [[f"{T}T16:00:00+00:00", "lot-taken-by-hand"]]
CASES = {
    "no old plan": None,
    "closed at a loss yesterday": plan(T, "closed", recorded=True, exit_at=f"{T}T16:00:00+00:00", **OUT),
    "unresolved yesterday, recorded": plan(T, "unresolved", recorded=True),
    "unresolved yesterday, not recorded": plan(T, "unresolved"),
    "unresolved yesterday, sold by hand then": plan(T, "unresolved", recorded=True, notes=HAND),
    "closed at a loss the week before": plan(F, "closed", recorded=True, exit_at=f"{F}T16:00:00+00:00", **OUT),
    "unresolved the week before": plan(F, "unresolved", recorded=True),
    "control: sold by hand TODAY": plan(T, "unresolved", recorded=True, notes=[[at("09:00").isoformat(), "lot-taken-by-hand"]]),
    "entering, the order service knows nothing": plan(T, "entering", fill=None, filled_at=""),
    "open, the order service knows nothing": plan(T, "open", own_qty=1),
    "exiting, the order service knows nothing": plan(T, "exiting", own_qty=1),
}  # fmt: skip
for name, p in CASES.items():
    w = World(Path(tempfile.mkdtemp()))
    if p is not None:
        PlanStore(w.state / "plans").save(p)
        store = PlanStore(w.state / "plans")
        assert len(store.load_all()) == 1 and not store.damaged, f"HARNESS: {name} is no readable plan"
    log = io.StringIO()
    try:
        with contextlib.redirect_stdout(log):
            r = w.make()
            w.m.now = at("09:25")
            ok = r.arm()
            count = tuple(round(x, 2) for x in r.pnl_view())
            off = sorted(r.all_off())
            run_until(r, w.m, w.b, at("10:27"))
        last = w.decisions()[-1] if w.decisions() else {}
        old = [x.state for x in r.plans if x.date != DAY.isoformat()]
        print(f"{name}: starts={ok} off={off} counted today/week/from peak={count} streak={r.losing_streak()[0]} "
              f"BUYS={len(w.b.buys())} last decision={last.get('action')} old plan then={old} pages={sorted(w.pages)}")  # fmt: skip
    except Exception as e:  # noqa: BLE001
        print(f"{name}: RAISED {type(e).__name__}: {e}")
sys.exit(0)
