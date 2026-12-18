#!/usr/bin/env python3
"""secrets/manifest agrees with the compose projects and keeps the two key rules.

* the live trading key (alpaca_live_*) is rendered for execution only;
* the market-data key pair (qd_data_*) is rendered for market-data only;
* every compose secret file /run/quantdesk/secrets/<app>/<file> has a manifest line, and every manifest line
  (except host ones) is used by a compose file;
* the uid a file is rendered for is the uid the consuming container runs as;
* the last column is required, optional or absent-ok. absent-ok (rendered as a fixed marker while Secret Manager has
  no value) is for the Pushover pair only, whose readers take the marker as "not configured"; the live trading key
  stays optional (its missing file is what keeps execution from starting before go-live) and Telegram stays required.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
PATH = re.compile(r"^/run/quantdesk/secrets/([a-z-]+)/([a-z0-9_]+)$")
REQUIREDNESS = ("required", "optional", "absent-ok")
PUSHOVER_FILES = ("qd_pushover_app_token", "qd_pushover_user_key", "pushover_app_token", "pushover_user_key")


def main(root: Path = ROOT) -> int:
    errs: list[str] = []
    rows: dict[tuple[str, str], int] = {}
    for line in (root / "secrets" / "manifest").read_text().splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        app, file, sm, uid, req = line.split()
        rows[(app, file)] = int(uid)
        if req not in REQUIREDNESS:
            errs.append(f"{app}/{file}: '{req}' is not one of {', '.join(REQUIREDNESS)}")
        if req == "absent-ok" and (file not in PUSHOVER_FILES or not sm.startswith("qd-pushover-")):
            errs.append(f"{app}/{file}: absent-ok is for the Pushover pair only (its readers take the marker as off)")
        if ("alpaca_live" in file or "alpaca-live" in sm) and req != "optional":
            errs.append(f"{app}/{file}: the live trading key must stay optional, not {req}")
        if "telegram" in file and req != "required":
            errs.append(f"{app}/{file}: Telegram must stay required, not {req}")
        if "alpaca_live" in file or "alpaca-live" in sm:
            if app != "execution":
                errs.append(f"the live trading key is rendered for {app}: only execution may have it")
        if file.startswith("qd_data_") or sm.startswith("qd-market-data-alpaca-"):
            if app != "market-data":
                errs.append(f"the market-data key pair is rendered for {app}: only market-data may have it")
    used: set[tuple[str, str]] = set()
    for f in sorted((root / "compose").glob("qd-*.yaml")):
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
