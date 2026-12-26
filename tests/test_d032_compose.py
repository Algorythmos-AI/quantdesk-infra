"""D-032 (docs/design/paper-account.md sections 4 and 7.3): the account ref and the options-clone owner folder.

* Execution's services (serve, job and the automatic arming's requester) take QD_ACCOUNT_REF from one owner-written
  file outside the repository,
  /srv/quantdesk/owner/execution/account.env (one line, `QD_ACCOUNT_REF=paper-main` during the paper period,
  `QD_ACCOUNT_REF=live-main` after the swap): the swap is a configuration change, not a release, and the owner writes
  and restores the value (sections 11 step 5, 12a step 3, 13 step 6). No compose file names a ref, and none gives
  QD_ACCOUNT_REF a value or a default: execution has none (rule 8), so a missing file refuses to start with
  ACCOUNT_REF_NOT_ALLOWED. The file is not required by compose, so `down`, `config` and CI work without it.
* options-clone mounts its owner folder, /srv/quantdesk/owner/options-clone, read-only at /data/owner (account.yaml).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
OWNER_ENV = "/srv/quantdesk/owner/execution/account.env"
QUIET_ENV = "/srv/quantdesk/owner/quiet-hours.env"  # the owner's quiet hours, for every service that pages


def project(name: str) -> dict[str, Any]:
    doc: dict[str, Any] = yaml.safe_load((ROOT / "compose" / f"{name}.yaml").read_text())
    return doc


def env_files(svc: dict[str, Any]) -> list[dict[str, Any]]:
    raw = svc.get("env_file") or []
    raw = [raw] if isinstance(raw, (str, dict)) else raw
    return [{"path": e, "required": True} if isinstance(e, str) else e for e in raw]


def test_every_execution_service_reads_the_account_ref_from_the_owner_file() -> None:
    services = project("qd-execution")["services"]
    assert set(services) == {"execution", "job", "auto-arm"}
    for name in services:
        got = env_files(services[name])
        assert got[-1] == {"path": OWNER_ENV, "required": False}, (
            f"{name}: the last file wins, so the ref is this one's"
        )
        assert got[:-1] == ([] if name == "auto-arm" else [{"path": QUIET_ENV, "required": False}]), name


def test_no_compose_file_bakes_an_account_ref() -> None:
    for f in sorted((ROOT / "compose").glob("qd-*.yaml")):
        text = f.read_text()
        assert "paper-main" not in text and "live-main" not in text, f.name
        for name, svc in yaml.safe_load(text)["services"].items():
            env = svc.get("environment") or {}
            keys = env if isinstance(env, dict) else [e.split("=")[0] for e in env]
            assert "QD_ACCOUNT_REF" not in keys, f"{f.name}:{name}"


def test_only_execution_reads_the_account_file_and_only_services_that_page_the_quiet_hours() -> None:
    pages = {
        ("qd-platform", "api"),
        ("qd-platform", "job"),
        ("qd-market-data", "market-data"),
        ("qd-market-data", "job"),
    }
    for f in sorted((ROOT / "compose").glob("qd-*.yaml")):
        for name, svc in yaml.safe_load(f.read_text())["services"].items():
            if f.stem == "qd-execution" and name in ("execution", "job", "auto-arm"):
                continue
            want = [{"path": QUIET_ENV, "required": False}] if (f.stem, name) in pages else []
            assert env_files(svc) == want, f"{f.name}:{name}"


def test_options_clone_mounts_its_owner_folder_read_only() -> None:
    job = project("qd-options-clone")["services"]["job"]
    assert "/srv/quantdesk/owner/options-clone:/data/owner:ro" in job["volumes"]
