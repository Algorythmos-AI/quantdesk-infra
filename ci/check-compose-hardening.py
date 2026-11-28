#!/usr/bin/env python3
"""Every service of every compose project keeps the hardening the architecture promises (docs/architecture.md).

Fails on: no read_only root, capabilities not all dropped, no no-new-privileges, cgroup_parent other than
quantdesk.slice, no memory limit, no pids limit, a logging driver other than local with rotation, no
healthcheck, host networking or a host PID/IPC namespace, privileged mode, a Docker socket mount, added
capabilities or devices, an image not pinned by digest (infra-owned) or not from GHCR quantdesk-* (app), an engine
on any network but qd-engines, a published port, and a secret given as an environment variable.
Reads the resolved model from `docker compose config --format json` when Docker is available, else the YAML.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
ENGINES = {"gap-hunter", "options-clone"}
DIGEST = re.compile(r"^[a-z0-9./_-]+(:[A-Za-z0-9._-]+)?@sha256:[0-9a-f]{64}$")
APP_IMAGE = re.compile(r"^\$\{QD_IMAGE_[A-Z_]+:-ghcr\.io/algorythmos-ai/quantdesk-[a-z-]+:not-deployed\}$")
SECRET_WORDS = re.compile(r"(SECRET|PASSWORD|TOKEN|API_KEY|PRIVATE)", re.I)


def raw(path: Path) -> dict[str, Any]:
    doc = yaml.safe_load(path.read_text())
    if not isinstance(doc, dict):
        raise SystemExit(f"{path.name}: not a mapping")
    return doc


def resolved(path: Path) -> dict[str, Any] | None:
    if shutil.which("docker") is None:
        return None
    r = subprocess.run(
        ["docker", "compose", "-f", str(path), "--profile", "jobs", "config", "--format", "json"],
        capture_output=True,
        text=True,
    )
    if r.returncode != 0:
        print(r.stderr, file=sys.stderr)
        raise SystemExit(f"{path.name}: docker compose config failed")
    out = json.loads(r.stdout)
    if not isinstance(out, dict):
        raise SystemExit(f"{path.name}: docker compose config gave no mapping")
    return out


def check(path: Path) -> list[str]:
    errs: list[str] = []
    model = resolved(path) or raw(path)
    images = {name: svc.get("image", "") for name, svc in raw(path)["services"].items()}
    for name, svc in model["services"].items():

        def bad(msg: str, where: str = f"{path.name}:{name}") -> None:
            errs.append(f"{where}: {msg}")

        if svc.get("read_only") is not True:
            bad("read_only root filesystem missing")
        if [c.upper() for c in svc.get("cap_drop", [])] != ["ALL"]:
            bad("cap_drop must be [ALL]")
        if svc.get("cap_add"):
            bad("cap_add is not allowed")
        if not any("no-new-privileges" in s for s in svc.get("security_opt", [])):
            bad("security_opt no-new-privileges missing")
        if svc.get("cgroup_parent") != "quantdesk.slice":
            bad("cgroup_parent must be quantdesk.slice")
        if not (svc.get("mem_limit") or svc.get("deploy", {}).get("resources", {}).get("limits", {}).get("memory")):
            bad("memory limit missing")
        if not svc.get("pids_limit"):
            bad("pids_limit missing")
        log = svc.get("logging", {})
        if log.get("driver") != "local" or "max-size" not in log.get("options", {}):
            bad("logging must be driver local with max-size")
        if "healthcheck" not in svc and "jobs" not in svc.get("profiles", []):
            bad("healthcheck missing")
        if svc.get("privileged"):
            bad("privileged is not allowed")
        for ns in ("network_mode", "pid", "ipc", "userns_mode", "uts"):
            if str(svc.get(ns, "")).startswith("host"):
                bad(f"{ns}: host is not allowed")
        if svc.get("devices"):
            bad("devices are not allowed")
        if svc.get("ports"):
            bad("published ports are not allowed (inbound is the tunnel only)")
        if not svc.get("user"):
            bad("user (a fixed non-root uid) missing")
        for v in svc.get("volumes", []):
            src = v.get("source", "") if isinstance(v, dict) else str(v).split(":")[0]
            if "docker.sock" in src:
                bad("the Docker socket must never be mounted")
        img = images.get(name, "")
        if not (DIGEST.match(img) or APP_IMAGE.match(img)):
            bad(f"image {img!r} is neither digest-pinned nor a quantdesk release variable")
        nets = svc.get("networks") or {}
        if name in ENGINES and set(nets) != {"qd-engines"}:
            bad("an engine may join qd-engines only (no egress)")
        env = svc.get("environment") or {}
        for k in env if isinstance(env, dict) else [e.split("=")[0] for e in env]:
            if SECRET_WORDS.search(k) and not k.endswith("_FILE"):
                bad(f"environment {k} looks like a secret; secrets are file mounts")
    for net, spec in (model.get("networks") or {}).items():
        if not spec.get("external"):
            errs.append(f"{path.name}: network {net} must be external (created by qd-networks)")
    return errs


def main() -> int:
    files = sorted((ROOT / "compose").glob("qd-*.yaml"))
    if len(files) != 6:
        print(f"expected 6 compose projects, found {len(files)}", file=sys.stderr)
        return 1
    errs = [e for f in files for e in check(f)]
    for e in errs:
        print(e, file=sys.stderr)
    print(f"compose hardening: {len(files)} projects, {len(errs)} problem(s)")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
