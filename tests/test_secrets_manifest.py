"""ci/check-secrets-manifest.py: the manifest's last column; the Pushover pair's and broker key pairs' absent-ok rows.

absent-ok (rendered as a fixed marker while Secret Manager has no value) is for the Pushover pair and the two broker
key pairs only (D-032, docs/design/paper-account.md 7.2). Both broker pairs, live and paper, are absent-ok and rendered
for execution only: core's read_broker_keys refuses with neither pair (BROKER_KEY_ABSENT) and with both
(BROKER_KEY_AMBIGUOUS). Telegram stays required."""

from __future__ import annotations

import importlib.machinery
import importlib.util
import shutil
from pathlib import Path
from types import ModuleType

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]


def checker() -> ModuleType:
    path = ROOT / "ci" / "check-secrets-manifest.py"
    loader = importlib.machinery.SourceFileLoader("check_secrets_manifest", str(path))
    spec = importlib.util.spec_from_loader("check_secrets_manifest", loader)
    assert spec is not None
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def copy_repo(tmp_path: Path) -> Path:
    for d in ("secrets", "compose"):
        shutil.copytree(ROOT / d, tmp_path / d)
    return tmp_path


def rows(root: Path) -> list[list[str]]:
    lines = (root / "secrets" / "manifest").read_text().splitlines()
    return [ln.split() for ln in lines if ln.strip() and not ln.startswith("#")]


def set_req(root: Path, app: str, file: str, req: str) -> None:
    path = root / "secrets" / "manifest"
    out = []
    for ln in path.read_text().splitlines():
        parts = ln.split()
        if not ln.startswith("#") and len(parts) == 5 and parts[0] == app and parts[1] == file:
            ln = " ".join([*parts[:4], req])
        out.append(ln)
    path.write_text("\n".join(out) + "\n")


def test_the_repository_manifest_passes() -> None:
    assert checker().main() == 0


def test_the_pushover_pair_is_absent_ok_for_each_paging_app_and_the_host() -> None:
    got = {(r[0], r[1], r[2], r[4]) for r in rows(ROOT) if "pushover" in r[1]}
    want = {
        (app, f"qd_pushover_{kind}", f"qd-pushover-{kind.replace('_', '-')}", "absent-ok")
        for app in ("execution", "market-data", "api")
        for kind in ("app_token", "user_key")
    } | {
        (
            "host",
            f"pushover_{kind}",
            f"qd-pushover-{kind.replace('_', '-')}",
            "absent-ok",
        )
        for kind in ("app_token", "user_key")
    }
    assert got == want


def test_both_broker_key_pairs_are_absent_ok_for_execution_only() -> None:
    got = {(r[0], r[1], r[2], r[3], r[4]) for r in rows(ROOT) if "alpaca_live" in r[1] or "alpaca_paper" in r[1]}
    want = {
        (
            "execution",
            f"qd_alpaca_{env}_{part}",
            f"qd-execution-alpaca-{env}-{part.replace('_', '-')}",
            "10020",
            "absent-ok",
        )
        for env in ("live", "paper")
        for part in ("key_id", "secret_key")
    }
    assert got == want


def test_execution_mounts_both_broker_key_pairs_in_both_services() -> None:
    doc = yaml.safe_load((ROOT / "compose" / "qd-execution.yaml").read_text())
    files = {f"qd_alpaca_{env}_{part}" for env in ("live", "paper") for part in ("key_id", "secret_key")}
    for f in files:
        assert doc["secrets"][f]["file"] == f"/run/quantdesk/secrets/execution/{f}"
    for name in ("execution", "job"):
        mounted = {s["source"] if isinstance(s, dict) else s for s in doc["services"][name]["secrets"]}
        assert files <= mounted, name


@pytest.mark.parametrize(
    ("app", "file", "req", "says"),
    [
        ("api", "qd_api_db_password", "absent-ok", "absent-ok is for the Pushover pair and the broker key pairs only"),
        ("execution", "qd_alpaca_live_key_id", "optional", "a broker key file must be absent-ok"),
        ("execution", "qd_alpaca_live_key_id", "required", "a broker key file must be absent-ok"),
        ("execution", "qd_alpaca_paper_key_id", "optional", "a broker key file must be absent-ok"),
        ("execution", "qd_alpaca_paper_secret_key", "required", "a broker key file must be absent-ok"),
        ("api", "qd_telegram_bot_token", "absent-ok", "Telegram must stay required"),
        ("host", "telegram_chat_id", "optional", "Telegram must stay required"),
        ("api", "qd_pushover_user_key", "maybe", "is not one of required, optional, absent-ok"),
    ],
)
def test_a_wrong_last_column_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], app: str, file: str, req: str, says: str
) -> None:
    root = copy_repo(tmp_path)
    set_req(root, app, file, req)
    assert checker().main(root) == 1
    assert says in capsys.readouterr().err


def test_a_pushover_mount_without_its_manifest_line_fails(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = copy_repo(tmp_path)
    path = root / "secrets" / "manifest"
    path.write_text(
        "".join(ln + "\n" for ln in path.read_text().splitlines() if "market-data    qd_pushover" not in ln)
    )
    assert checker().main(root) == 1
    assert "market-data/qd_pushover_app_token has no manifest line" in capsys.readouterr().err


@pytest.mark.parametrize("env", ["live", "paper"])
def test_a_broker_key_rendered_for_another_app_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], env: str
) -> None:
    root = copy_repo(tmp_path)
    path = root / "secrets" / "manifest"
    line = f"market-data qd_alpaca_{env}_key_id qd-execution-alpaca-{env}-key-id 10021 absent-ok\n"
    path.write_text(path.read_text() + line)
    assert checker().main(root) == 1
    assert f"the {env} trading key is rendered for market-data: only execution may have it" in capsys.readouterr().err


def test_a_paper_key_under_a_live_secret_name_fails(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = copy_repo(tmp_path)
    path = root / "secrets" / "manifest"
    path.write_text(path.read_text().replace("qd-execution-alpaca-paper-key-id", "qd-execution-alpaca-live-key-id", 1))
    assert checker().main(root) == 1
    assert "execution/qd_alpaca_paper_key_id: its Secret Manager name must be qd-execution-alpaca-paper-key-id" in (
        capsys.readouterr().err
    )
