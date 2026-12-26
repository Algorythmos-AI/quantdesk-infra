"""One version of the bot reads what another one wrote. usage: bot_read.py <corpus> <pytest folder of the writer> <out>
Per plan: is it read, and does every field both know hold the value that is in the file? Then the plan is saved again by
this version into <out>. Per latch folder and journal: what this version says of it, for the two sides to be compared."""
import dataclasses
import datetime as dt
import json
import sys
from collections import Counter
from pathlib import Path

from quantdesk_core import ledger

from quantdesk_options_clone.journal import Journal
from quantdesk_options_clone.limits import Latches
from quantdesk_options_clone.plan import OptionPlan, PlanStore

corpus, tests, out = (Path(x) for x in sys.argv[1:4])
known = {f.name for f in dataclasses.fields(OptionPlan)}
n, bad, states = 0, [], Counter()
for d in sorted(p for p in corpus.iterdir() if p.is_dir()):
    f = next(d.glob("plan_*.json"))
    raw, n = json.loads(f.read_text()), n + 1
    store = PlanStore(d)
    try:
        got = store.load_all()
        why = "" if len(got) == 1 else f"not read (damaged {getattr(store, 'damaged', '?')})"
    except Exception as e:  # noqa: BLE001
        got, why = [], f"raised {type(e).__name__}: {e}"
    if not why:
        now = json.loads(json.dumps(dataclasses.asdict(got[0]), default=str))
        why = " ".join(k for k in raw if k in known and now[k] != raw[k])
        states[raw["state"]] += 1
        PlanStore(out / d.name).save(got[0])
    if why:
        bad.append((f.name, raw.get("state"), why))
print(f"plans {n}, states {dict(states)}, not the same: {len(bad)}")
for x, c in Counter((s, w) for _, s, w in bad).most_common(12):
    print("   ", c, x)
said = {}
for f in sorted(tests.rglob("options_clone.jsonl")):
    j = Journal(f)
    try:
        said[f"journal {f.relative_to(tests)}"] = [len(ledger.verify_chain(f)), sorted(j.booked_trades()), len(j.page_keys() or [])]
    except Exception as e:  # noqa: BLE001
        said[f"journal {f.relative_to(tests)}"] = f"raised {type(e).__name__}"
for d in sorted(p for p in tests.rglob("latches") if p.is_dir()):
    said[f"latches {d.relative_to(tests)}"] = [Latches(d).active(dt.date(2026, 12, x)) for x in (1, 2, 3, 24, 28)]
out.mkdir(parents=True, exist_ok=True)
(out / "said.json").write_text(json.dumps(said, indent=1, sort_keys=True))
print(f"journals and latch folders read: {len(said)}")
