#!/usr/bin/env python3
"""secrets/manifest agrees with the compose projects and keeps the two key rules.

* the live trading key (alpaca_live_*) is rendered for execution only;
* the market-data key pair (alpaca_data_*) is rendered for market-data only;
* every compose secret file /run/quantdesk/secrets/<app>/<file> has a manifest line, and every manifest line
  (except host ones) is used by a compose file;
* the uid a file is rendered for is the uid the consuming container runs as.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
PATH = re.compile(r"^/run/quantdesk/secrets/([a-z-]+)/([a-z0-9_]+)$")


def main() -> int:
    errs: list[str] = []
    rows: dict[tuple[str, str], int] = {}
    for line in (ROOT / "secrets" / "manifest").read_text().splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        app, file, sm, uid, _req = line.split()
        rows[(app, file)] = int(uid)
        if "alpaca_live" in file or "alpaca-live" in sm:
            if app != "execution":
                errs.append(f"the live trading key is rendered for {app}: only execution may have it")
        if "alpaca_data" in file or "alpaca-key" in sm or "alpaca-secret" in sm:
            if app != "market-data":
                errs.append(f"the market-data key pair is rendered for {app}: only market-data may have it")
    used: set[tuple[str, str]] = set()
    for f in sorted((ROOT / "compose").glob("qd-*.yaml")):
        doc = yaml.safe_load(f.read_text())
        files = {k: v["file"] for k, v in (doc.get("secrets") or {}).items()}
        for key, p in files.items():
            m = PATH.match(p)
            if not m:
                errs.append(f"{f.name}: secret {key} is not under /run/quantdesk/secrets/<app>/")
                continue
            used.add((m[1], m[2]))
            if (m[1], m[2]) not in rows:
                errs.append(f"{f.name}: {m[1]}/{m[2]} has no manifest line")
        for name, svc in doc["services"].items():
            svc_uid = int(str(svc["user"]).split(":")[0])
            for s in svc.get("secrets") or []:
                src = s["source"] if isinstance(s, dict) else s
                m = PATH.match(files.get(src, ""))
                if m and rows.get((m[1], m[2])) != svc_uid:
                    errs.append(
                        f"{f.name}:{name}: {m[1]}/{m[2]} is rendered for uid {rows.get((m[1], m[2]))}, "
                        f"the container runs as {svc_uid}"
                    )
    for app, file in rows:
        if app != "host" and (app, file) not in used:
            errs.append(f"manifest line {app}/{file} is not used by any compose file")
    for e in errs:
        print(e, file=sys.stderr)
    print(f"secrets manifest: {len(rows)} lines, {len(errs)} problem(s)")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
