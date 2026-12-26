"""The owner's and a machine's calls to the control service on the stand-in server, signed as in the full-stack test."""
import datetime as dt
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, "/root/fullstack")
import fullstack_driver as f  # noqa: E402

API, S = "http://172.30.0.11:8000", Path("/run/quantdesk/secrets")
IMAGES = {}
if Path("/root/images.txt").exists():
    IMAGES = dict(reversed(x.split(" ", 1)) for x in Path("/root/images.txt").read_text().splitlines())


def call(method, path, body=None, headers=None):
    r = urllib.request.Request(API + path, data=body, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(r, timeout=10) as a:
            return a.status, json.loads(a.read() or b"null")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:300]


def machine(path, key="console"):
    keys = json.loads((S / "api/qd_ingest_keys").read_text())
    h = f.signed_headers(f"GET {path}".encode(), key, keys[key], int(time.time()))
    return call("GET", path, None, h)


def token():
    access = json.loads(Path("/srv/quantdesk/api/config/api.json").read_text())["access"]
    return {"cf-access-jwt-assertion": f.owner_jwt(access, Path("/root/owner.pem"), int(time.time()))}


def owner(path, doc, step=False):
    h = {"content-type": "application/json", **token()}
    if step:
        time.sleep(31)  # a code is good once
        h["x-qd-step-up"] = f.totp_code((S / "api/qd_totp_secret").read_text(), time.time())
    return call("POST", path, json.dumps(doc).encode(), h)


def state_line():
    code, d = machine("/control/state")
    if code != 200:
        return f"machine read {code} {d}"
    v = call("GET", "/audit/verify", None, token())
    return {"armed": [(a["armed"], (a["record"] or {}).get("type"), a["seq"]) for a in d["arms"]], "kill": d["kill"]["root"].get("state"),
            "auto": (d.get("auto") or {}).get("switch") if isinstance(d.get("auto"), dict) else "no such word", "audit": v[0], "chain": v[1].get("ok") if isinstance(v[1], dict) else v[1]}


if __name__ == "__main__":
    if sys.argv[1] in ("arm", "disarm"):
        end = (dt.datetime.now(dt.UTC) + dt.timedelta(hours=4)).isoformat()
        doc = {"account_ref": "live-main"} if sys.argv[1] == "disarm" else {
            "account_ref": "live-main", "env": "paper", "budgets": [{"engine": "options_clone", "usd": 500}], "per_trade_max_loss_usd": 100,
            "per_day_max_loss_usd": 200, "per_week_max_loss_usd": 400, "max_positions": 2, "max_gross_usd": 500, "expires_at": end}
        print(sys.argv[1], *owner("/control/" + sys.argv[1], doc, sys.argv[1] == "arm"))
    if sys.argv[1] == "record":  # the arming as the order service is served it
        a = next(x for x in machine("/control/state")[1]["arms"] if x["armed"])
        print(json.dumps(a["record"]))
        sys.exit()
    if sys.argv[1] == "past":  # a few acts of the owner on the old control service
        end = (dt.datetime.now(dt.UTC) + dt.timedelta(hours=1)).isoformat()
        arm = {"account_ref": "live-main", "env": "paper", "budgets": [{"engine": "options_clone", "usd": 500}],
               "per_trade_max_loss_usd": 100, "per_day_max_loss_usd": 200, "per_week_max_loss_usd": 400, "max_positions": 2,
               "max_gross_usd": 500, "expires_at": end}
        for what in (("/control/arm", arm, True), ("/control/disarm", {"account_ref": "live-main"}, False),
                     ("/control/kill", {"state": 1, "scope": "root"}, False),
                     ("/control/kill_clear", {"scope": "root", "reason_code": "DRILL"}, True)):
            code, d = owner(*what)
            print(what[0], code, "" if code == 200 else d)
            assert code == 200
            time.sleep(1)
    print(state_line())
