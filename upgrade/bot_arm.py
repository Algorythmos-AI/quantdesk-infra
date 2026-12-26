"""The new bot's own morning start (`Runner.arm`, on its own test rig) over each finished plan an older version wrote, a
later day. It must be the same as over an empty folder. Run from the new version's checkout. usage: bot_arm.py <corpus>"""
import datetime as dt
import json
import sys
import tempfile
from collections import Counter
from pathlib import Path

from tests import doubles as d
from tests.rig import Rig

DONE = ("closed", "cancelled", "rejected", "unresolved")
day = d.DAY + dt.timedelta(days=1)
while day.weekday() > 4:
    day += dt.timedelta(days=1)


def start(files):
    t = Path(tempfile.mkdtemp())
    (t / "state/plans").mkdir(parents=True)
    for f in files:
        (t / "state/plans" / f.name).write_bytes(f.read_bytes())
    g = Rig(t, "09:25", day)
    ok = g.r.arm()
    return ok, tuple(sorted(g.r.off)), tuple(sorted(str(k) for k in g.pages.keys()))


empty = start([])
print("empty folder:", empty)
seen = Counter()
for c in sorted(p for p in Path(sys.argv[1]).iterdir() if p.is_dir()):
    f = next(c.glob("plan_*.json"))
    raw = json.loads(f.read_text())
    if raw["state"] in DONE and raw["date"] < day.isoformat():
        got = start([f])
        seen["the same as empty" if got == empty else f"DIFFERENT: {raw['state']} recorded={raw.get('recorded')} {got}"] += 1
for k, v in seen.most_common(12):
    print("   ", v, k)
t = Path(tempfile.mkdtemp()) / f"plan_{d.DAY}-O-1.json"
t.write_text("{}")
print("control, a damaged file:", start([t]))
