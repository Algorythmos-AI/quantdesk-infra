"""look.py <label>: what stands on the stand-in server now, and what changed since the look before. Prints; judges the
rules that must hold at every step (exit 1 when one does not). act.py's signing is used for the control service."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import act

ROOT = Path("/srv/quantdesk")
X = ROOT / "execution"
KEEP = Path("/root/looks")
KEEP.mkdir(exist_ok=True)
label = sys.argv[1]
may_page = set(sys.argv[2].split(",")) if len(sys.argv) > 2 else set()


def sh(*a):
    return subprocess.run(a, capture_output=True, text=True).stdout.strip()


def lines(p):
    try:
        return [x for x in p.read_text().splitlines() if x]
    except FileNotFoundError:
        return []


def names(folder):
    return sorted(p.name for p in folder.glob("*")) if folder.is_dir() else None


jr = lines(X / "journal/execution.jsonl")
rows = [json.loads(x) for x in jr]
pages = [json.loads(x) for x in lines(X / "pages.jsonl")]
sent = [json.loads(x) for x in lines(Path("/root/standin/log/outside.jsonl"))]
health = json.loads((X / "health.json").read_text()) if (X / "health.json").exists() else {}
trades = {}
for p in sorted((X / "trades").glob("*.json")):
    t = json.loads(p.read_text())
    trades[p.name] = {"keys": len(t), "sha": hashlib.sha256(p.read_bytes()).hexdigest()[:12], "state": t["state"],
                      "held": t["filled_qty"] - sum(int(q) for q, _ in t["sells"].values()), "unpriced": t.get("unpriced")}
files = {}
for base in ("execution", "control", "api", "auto-arm", "options-clone"):
    for p in sorted((ROOT / base).rglob("*")):
        if "/alerts" in str(p) or "/spool" in str(p):
            continue
        s = p.lstat()
        files[str(p.relative_to(ROOT))] = f"{s.st_uid}:{s.st_gid} {s.st_mode & 0o7777:o}"
run = {}
for n, proj, svc in (("execution", "qd-execution", "execution"), ("api", "qd-platform", "api"), ("postgres", "qd-platform", "postgres")):
    cid = sh("docker", "ps", "-aq", "--filter", f"label=com.docker.compose.project={proj}", "--filter",
             f"label=com.docker.compose.service={svc}", "--filter", "label=com.docker.compose.oneoff=False")
    run[n] = sh("docker", "inspect", "-f", "{{.State.Status}}/{{if .State.Health}}{{.State.Health.Status}}{{end}} restarts={{.RestartCount}} {{.Config.Image}}",
                cid) if cid else "none"
    for k, v in act.IMAGES.items():
        run[n] = run[n].replace(k, v)
rel = {p.name: next((v for k, v in act.IMAGES.items() if k in p.read_text()), p.read_text()[-20:].strip()) for p in sorted((ROOT / "releases").glob("*"), key=str)}
rel |= {p.name: "left over" for p in (ROOT / "releases").glob(".*.stash")}
db = "docker exec $(docker ps -q --filter label=com.docker.compose.service=postgres) psql -U qd_admin -d quantdesk -Atc"
sql = lambda q: sh("bash", "-c", f'{db} "{q}"')
tables = sql("select string_agg(x, ' ' order by x) from (select table_schema||'.'||table_name||':'||md5(string_agg(column_name||data_type||is_nullable, ',' order by column_name)) x "
             "from information_schema.columns where table_schema not in ('pg_catalog','information_schema') group by table_schema, table_name) t")
now = {
    "armed": (X / "armed").exists(), "suspended": (X / "auto-arm-suspended").exists(),
    "journal": len(jr), "journal_sha": hashlib.sha256("\n".join(jr).encode()).hexdigest(),
    "disarms": [(r["ts"][:16], r["reason_code"]) for r in rows if r.get("type") == "disarm"],
    "latches": names(X / "latches"), "kills": [n for n in names(ROOT / "control") or [] if n != ".lock"],
    "days": (X / "latches/days.json").read_text(), "block": (X / "reconcile_block.json").exists(),
    "trades": trades, "run": run, "releases": rel, "files": files, "tables": tables,
    "migration": sql("select version_num from alembic_version"),
    "lease": sql("select 'token '||token||' live '||(expires_at > now()) from lease.qd_execution_lease") or sql("select 'token '||token||' live '||(expires_at > now()) from qd_execution_lease"),
    "health": {c["name"]: c["code"] or "ok" for c in health.get("checks", [])}, "health_status": health.get("status"),
    "ledger": len(pages), "sent": len(sent),
}
try:
    now["control"] = act.state_line()
except Exception as e:  # noqa: BLE001
    now["control"] = f"no answer: {e}"
old = json.loads((KEEP / "last.json").read_text()) if (KEEP / "last.json").exists() else None
bad = []
print(f"\n######## LOOK: {label}")
if now["armed"]:
    bad.append("ARMED")
if sum(1 for _, c in now["disarms"]) != 1:
    bad.append(f"disarm rows: {now['disarms']}")
if now["kills"] or now["block"] or set(now["latches"] or []) - {"days.json", "stop_slips.json"}:
    bad.append(f"stop in force: kills {now['kills']} block {now['block']} latches {now['latches']}")
new_pages, new_sent = pages, sent
if old:
    if hashlib.sha256("\n".join(jr[: old["journal"]]).encode()).hexdigest() != old["journal_sha"]:
        bad.append("AN OLD JOURNAL ROW CHANGED")
    kinds = {}
    for r in rows[old["journal"]:]:
        k = str(r.get("type") or r.get("event") or r.get("schema"))
        kinds[k] = kinds.get(k, 0) + 1
    print("journal rows added:", kinds or "none")
    new_pages, new_sent = pages[old["ledger"]:], sent[old["sent"]:]
    f0, f1 = old["files"], files
    for what, xs in (("files new", sorted(set(f1) - set(f0))), ("files gone", sorted(set(f0) - set(f1))),
                     ("owner or mode changed", [f"{k} {f0[k]} -> {f1[k]}" for k in f0 if k in f1 and f0[k] != f1[k]])):
        if xs:
            print(f"{what}:", ", ".join(xs[:40]))
    for k in ("latches", "days", "trades", "migration", "tables", "suspended", "control"):
        if now[k] != old[k]:
            print(f"CHANGED {k}: {json.dumps(old[k])[:700]}\n     to {json.dumps(now[k])[:700]}")
for k in ("run", "releases", "lease", "health_status", "health", "control", "migration"):
    print(f"{k}: {json.dumps(now[k])}")
print("order service's page ledger, new:", [(p["event"], p["code"]) for p in new_pages] or "none")
rang = [p for p in new_sent if p.get("kind") == "page"]
print("pages that left, new:", [(p["client"], p["host"].split(".")[1], p["call"], p["text"][:110], p["silent"] or p["priority"]) for p in rang] or "none")
other = [p for p in new_sent if p.get("kind") != "page"]
seen = {}
for p in other:
    k = f"{p.get('kind')} {p.get('method', '')} {p.get('path', p.get('error', ''))} {p.get('code', '')}"
    seen[k] = seen.get(k, 0) + 1
print("other calls worth a look:", seen or "none")
for p in new_pages:
    if p["event"] in ("page", "lost") and p["code"] not in may_page:
        bad.append(f"page {p['code']}")
if any(p.get("method") not in ("GET", None) for p in other):
    bad.append("AN ORDER CALL TO THE BROKER")
(KEEP / "last.json").write_text(json.dumps(now))
print("RULES:", "; ".join(bad) if bad else "all hold")
with open("/root/looks/summary.txt", "a") as f:
    f.write(f"{label}: {'; '.join(bad) if bad else 'all hold'}\n")
