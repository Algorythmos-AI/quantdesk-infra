"""ci/check-secrets-manifest.py: the manifest's last column, and the Pushover pair's absent-ok rows.

absent-ok (rendered as a fixed marker while Secret Manager has no value) is for the Pushover pair only. The live
trading key stays optional (its missing file is what keeps execution from starting before go-live), and Telegram
stays required."""

from __future__ import annotations

import importlib.machinery
import importlib.util
import shutil
from pathlib import Path
from types import ModuleType

import pytest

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


def test_the_live_key_is_still_optional() -> None:
    live = [r for r in rows(ROOT) if "alpaca_live" in r[1]]
    assert live and all(r[4] == "optional" for r in live)


@pytest.mark.parametrize(
    ("app", "file", "req", "says"),
    [
        ("api", "qd_api_db_password", "absent-ok", "absent-ok is for the Pushover pair only"),
        ("execution", "qd_alpaca_live_key_id", "absent-ok", "the live trading key must stay optional"),
        ("execution", "qd_alpaca_live_key_id", "required", "the live trading key must stay optional"),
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
