"""CI runs every test once, in parts, and the one required check stands for all of them (.github/workflows/ci.yml,
tests/conftest.py, ci/no-skip.sh)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
SPLIT = "tests/test_auto_arm.py"
JOBS: dict[str, Any] = yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text())["jobs"]


def steps(job: str) -> str:
    return "\n".join(s.get("run", "") for s in JOBS[job]["steps"])


def collected(*args: str) -> list[str]:
    r = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--collect-only", *args, SPLIT],
        cwd=ROOT, capture_output=True, text=True, timeout=120,
    )  # fmt: skip
    assert r.returncode == 0, r.stdout + r.stderr
    return [x for x in r.stdout.splitlines() if "::" in x]


def test_the_parts_together_are_every_test_of_the_file_once() -> None:
    parts = JOBS["arming"]["strategy"]["matrix"]["part"]
    assert parts == list(range(1, len(parts) + 1)) and len(parts) > 1
    got = [collected("--part", f"{k}/{len(parts)}") for k in parts]
    assert sorted(x for part in got for x in part) == sorted(collected())
    assert max(map(len, got)) - min(map(len, got)) <= 1


@pytest.mark.parametrize("part", ["0/3", "4/3", "1", "a/b", "1/0"])
def test_a_part_that_does_not_exist_is_refused_never_an_empty_pass(part: str) -> None:
    with pytest.raises(AssertionError, match="--part"):
        collected("--part", part)


def test_what_one_job_leaves_out_is_what_the_other_runs() -> None:
    assert f"make ci PY=python PYTEST_ARGS=--ignore={SPLIT}" in steps("checks")
    assert steps("checks").count("make ci") == 1, "once"
    assert f"--part ${{{{ matrix.part }}}}/${{{{ strategy.job-total }}}} {SPLIT}" in steps("arming")
    assert "$(PY) -m pytest -q -rs $(PYTEST_ARGS) tests\n" in (ROOT / "Makefile").read_text()


def test_the_required_check_is_red_unless_every_part_passed() -> None:
    """`test` is the name the branch rules ask for. A job that is skipped counts as passed there: it always runs."""
    gate = JOBS["test"]
    assert set(gate["needs"]) == set(JOBS) - {"test", "containers"} and gate["if"] == "always()"
    (step,) = gate["steps"]
    assert step["env"]["RESULTS"] == "${{ join(needs.*.result, ' ') }}"
    good = " ".join(["success"] * len(gate["needs"]))
    for results in (good, good.replace("success", "failure", 1), "success cancelled", "success skipped", "success", ""):
        rc = subprocess.run(["bash", "-e", "-c", step["run"]], env={"RESULTS": results}, timeout=20).returncode
        assert (rc == 0) == (results == good), results


@pytest.mark.parametrize("job", ["checks", "arming"])
def test_each_part_keeps_its_exit_code_and_its_log_is_looked_at(job: str) -> None:
    (run,) = [s for s in JOBS[job]["steps"] if "| tee" in s.get("run", "")]
    assert run["shell"] == "bash", "GitHub's named bash runs with pipefail: tee does not hide a failure"
    assert steps(job).rstrip().endswith('ci/no-skip.sh "$RUNNER_TEMP/ci.log"')


KNOWN = (
    "SKIPPED [3] tests/test_auto_arm.py:2538: no source of quantdesk-api beside this checkout: "
    "only the pinned list was checked",
    "SKIPPED [1] tests/test_rehearsal_postgres.py:42: set QD_API_REPO to a quantdesk-api checkout (needs Docker)",
)
OTHER = "SKIPPED [1] tests/test_config_check.py:9: docker compose is not installed here"


@pytest.mark.parametrize(
    ("lines", "ok"),
    [
        (["12 passed in 3s"], True),
        ([*KNOWN, "12 passed, 4 skipped in 3s"], True),
        (["SKIP actionlint: not installed", "12 passed in 3s"], False),
        ([*KNOWN, OTHER, "12 passed in 3s"], False),
        ([], False),
        (["nothing ran"], False),
    ],
)  # fmt: skip
def test_a_check_that_was_left_out_is_red_but_for_the_two_that_need_another_repository(
    tmp_path: Path, lines: list[str], ok: bool
) -> None:
    log = tmp_path / "ci.log"
    log.write_text("".join(f"{x}\n" for x in lines))
    r = subprocess.run([str(ROOT / "ci" / "no-skip.sh"), str(log)], capture_output=True, text=True, timeout=20)
    assert (r.returncode == 0) == ok, r.stdout + r.stderr
    assert subprocess.run([str(ROOT / "ci" / "no-skip.sh"), str(tmp_path / "none")], timeout=20).returncode != 0
