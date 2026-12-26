"""The new bot's own morning start, a later day, on each journal an older version wrote (the journal alone, no plan file).
usage: bot_journals.py <pytest folder of the writer>"""
import contextlib
import io
import shutil
import sys
import tempfile
from collections import Counter
from pathlib import Path

from quantdesk_core import ledger
from tests.rig import Rig

import datetime as dt

DAY = dt.date(2026, 12, 4)
with contextlib.redirect_stdout(io.StringIO()):
    e = Rig(Path(tempfile.mkdtemp()), "09:25", DAY)
    went = e.r.arm()
print("control, an empty journal:", went, sorted(e.r.off), sorted(map(str, e.pages.keys())))
seen, rows = Counter(), 0
for f in sorted(Path(sys.argv[1]).rglob("options_clone.jsonl")):
    t = Path(tempfile.mkdtemp())
    (t / "journal").mkdir()
    shutil.copy(f, t / "journal" / f.name)
    before, breaks = f.read_bytes(), len(ledger.verify_chain(f))
    rows += len(before.splitlines())
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            g = Rig(t, "09:25", DAY)
            ok = g.r.arm()
        now = (t / "journal" / f.name).read_bytes()
        what = f"starts={ok} off={sorted(g.r.off)} pages={sorted(map(str, g.pages.keys()))} old rows kept={now.startswith(before)} breaks before={breaks} after={len(ledger.verify_chain(t / 'journal' / f.name))}"
    except Exception as e:  # noqa: BLE001
        what = f"RAISED {type(e).__name__}: {e} breaks before={breaks}"
    seen[what] += 1
print("journals", sum(seen.values()), "rows", rows)
for k, v in seen.most_common():
    print("   ", v, k)
