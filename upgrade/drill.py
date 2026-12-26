"""drill.py <start> <database stopped> <database started> <label>: what went out and what was written during the drill."""
import datetime as dt, json, sys
from pathlib import Path
X = Path("/srv/quantdesk/execution")
at = lambda s: dt.datetime.fromisoformat(s[:26].rstrip("Z") + "+00:00" if s.endswith("Z") else s).timestamp()
t0, off, on = float(sys.argv[1]), at(sys.argv[2]), at(sys.argv[3])
rows = lambda p: [json.loads(x) for x in p.read_text().splitlines() if x] if p.exists() else []
print(f"  database away {on - off:.0f} s; times below are seconds after it stopped")
led = [(round(at(r["ts"]) - off), r["event"], r["code"], r.get("outcome")) for r in rows(X / "pages.jsonl") if at(r["ts"]) >= t0]
print("  order service's page ledger:", led or "NOTHING")
out = [(round(at(r["ts"]) - off), r["client"], r["host"], r.get("text", "")[:120].replace(chr(10), " ")) for r in rows(Path("/root/standin/log/outside.jsonl")) if r.get("kind") == "page" and at(r["ts"]) >= t0]
print("  left the server:", out or "NOTHING")
j = [r for r in rows(X / "journal/execution.jsonl") if "ts" in r and at(r["ts"]) >= t0]
kinds = {}
for r in j:
    k = f"{r.get('type')}/{r.get('reason_code') or r.get('code') or ''}"; kinds[k] = kinds.get(k, 0) + 1
print("  journal:", kinds or "nothing"); print("  lost lines:", sum(e[1] == "lost" for e in led))
h = json.loads((X / "health.json").read_text()); print("  health now:", h["ts"], h["status"], [f"{c['name']} {c['code']}" for c in h["checks"] if c["code"]])
