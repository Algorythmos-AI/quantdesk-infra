"""Throwaway values for every secret file the two compose files name; made here, never printed."""
import json, os, pathlib, secrets, sys, yaml
owner = {"postgres": 70, "api": 10010, "console": 10030, "execution": 10020, "cloudflared": 65532}
pw = {"api": secrets.token_hex(16), "execution": secrets.token_hex(16)}
for f in ("qd-platform", "qd-execution"):
    for s in yaml.safe_load(open(f"{sys.argv[1]}/compose/{f}.yaml"))["secrets"].values():
        p = pathlib.Path(s["file"]); n = p.name
        v = secrets.token_hex(20)
        if n in ("api_db_password", "qd_api_db_password"): v = pw["api"]
        elif n == "qd_execution_db_password": v = pw["execution"]
        elif n == "qd_telegram_bot_token": v = "1" + str(secrets.randbelow(10**8)).zfill(8) + ":" + secrets.token_hex(20)
        elif n == "qd_telegram_chat_id": v = "1" + str(secrets.randbelow(10**9)).zfill(9)
        elif "pushover" in n or "live" in n: v = "__qd_absent__\n"
        elif n == "qd_engine_keys": v = json.dumps({"standin": {"engine": "options_clone", "key": secrets.token_hex(32)}})
        elif n == "qd_ingest_keys": v = json.dumps({"standin": secrets.token_hex(32)})
        p.parent.mkdir(parents=True, exist_ok=True); p.write_text(v)
        u = owner[p.parent.name]; os.chown(p, u, u); p.chmod(0o400)
