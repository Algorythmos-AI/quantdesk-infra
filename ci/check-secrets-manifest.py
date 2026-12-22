#!/usr/bin/env python3
"""secrets/manifest agrees with the compose projects and keeps the two key rules.

* both broker key pairs, the live one (alpaca_live_*) and the paper one (alpaca_paper_*, D-032), are rendered for
  execution only, each under its own Secret Manager name, and both are absent-ok (core's read_broker_keys refuses with
  neither pair present, BROKER_KEY_ABSENT, and with both, BROKER_KEY_AMBIGUOUS);
* the market-data key pair (qd_data_*) is rendered for market-data only;
* every compose secret file /run/quantdesk/secrets/<app>/<file> has a manifest line, and every manifest line
  (except host ones) is used by a compose file;
* the uid a file is rendered for is the uid the consuming container runs as;
* the last column is required, optional or absent-ok. absent-ok (rendered as a fixed marker while Secret Manager has
  no value) is for the Pushover pair and the two broker key pairs only, whose readers take the marker as "not
  configured" (docs/design/paper-account.md 7.2); Telegram stays required.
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
# The broker key files and their one Secret Manager name each (core's BROKER_KEY_FILES).
BROKER_KEYS = {
    f"qd_alpaca_{env}_{part}": f"qd-execution-alpaca-{env}-{part.replace('_', '-')}"
    for env in ("live", "paper")
    for part in ("key_id", "secret_key")
}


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
        pushover = file in PUSHOVER_FILES and sm.startswith("qd-pushover-")
        broker = file in BROKER_KEYS and sm == BROKER_KEYS[file]
        if req == "absent-ok" and not (pushover or broker):
            errs.append(
                f"{app}/{file}: absent-ok is for the Pushover pair and the broker key pairs only "
                "(their readers take the marker as off)"
            )
        if file in BROKER_KEYS and sm != BROKER_KEYS[file]:
            errs.append(f"{app}/{file}: its Secret Manager name must be {BROKER_KEYS[file]}, not {sm}")
        if (file in BROKER_KEYS or "alpaca-live" in sm or "alpaca-paper" in sm) and req != "absent-ok":
            errs.append(f"{app}/{file}: a broker key file must be absent-ok, not {req}")
        if "telegram" in file and req != "required":
            errs.append(f"{app}/{file}: Telegram must stay required, not {req}")
        for env in ("live", "paper"):
            if (f"alpaca_{env}" in file or f"alpaca-{env}" in sm) and app != "execution":
                errs.append(f"the {env} trading key is rendered for {app}: only execution may have it")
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
