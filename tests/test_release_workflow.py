"""`.github/workflows/release.yml`: the two release checks, run as the runner runs them (each step's `run:` text in
bash, with the step's environment). `release-source` is tried on every kind of head; `release-merge` on a real merge
commit, a squash and a fast-forward in a temporary git repository."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "release.yml"
DOC: dict[Any, Any] = yaml.safe_load(WORKFLOW.read_text())
JOBS: dict[str, Any] = DOC["jobs"]
REPO = "example-org/example-repo"


def script(job: str) -> str:
    runs = [s["run"] for s in JOBS[job]["steps"] if "run" in s]
    assert len(runs) == 1, f"{job}: one run step expected"
    return str(runs[0])


def run(job: str, env: dict[str, str], cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    # GitHub runs a step as `bash -e {0}`.
    return subprocess.run(
        ["bash", "-e", "-c", script(job)],
        env={"PATH": os.environ["PATH"], "HOME": os.environ.get("HOME", "/"), **env},
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


def source(base: str, head: str, head_repo: str = REPO) -> subprocess.CompletedProcess[str]:
    return run("release-source", {"BASE": base, "HEAD": head, "HEAD_REPO": head_repo, "REPO": REPO})


@pytest.mark.parametrize("head", ["integration", "hotfix/expired-token", "hotfix/a/b"])
def test_main_takes_integration_and_hotfix_heads(head: str) -> None:
    r = source("main", head)
    assert r.returncode == 0, r.stdout
    assert f"ok: {head} -> main" in r.stdout


@pytest.mark.parametrize(
    "head", ["feat/x", "fix/hotfix/x", "hotfix", "hotfix/", "integration-2", "release/1", "main", "Integration", ""]
)
def test_main_refuses_every_other_head(head: str) -> None:
    r = source("main", head)
    assert r.returncode == 1, r.stdout
    assert "::error::main takes pull requests from integration (a release) or hotfix/* only" in r.stdout


@pytest.mark.parametrize("head", ["integration", "hotfix/x"])
def test_main_refuses_a_fork_whatever_its_branch_is_called(head: str) -> None:
    r = source("main", head, head_repo="someone-else/example-repo")
    assert r.returncode == 1
    assert "from this repository only" in r.stdout


@pytest.mark.parametrize("base", ["integration", "feat/x", "hotfix/x"])
def test_other_bases_have_no_source_rule(base: str) -> None:
    r = source(base, "anything/at-all", head_repo="someone-else/example-repo")
    assert r.returncode == 0
    assert "no source rule" in r.stdout


def git(cwd: Path, *args: str) -> str:
    env = {
        "PATH": os.environ["PATH"],
        "HOME": str(cwd),
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_SYSTEM": os.devnull,
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.invalid",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.invalid",
    }
    return subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """main with one commit; integration one commit ahead of it."""
    git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / "a").write_text("1\n")
    git(tmp_path, "add", "a")
    git(tmp_path, "commit", "-q", "-m", "first")
    git(tmp_path, "checkout", "-q", "-b", "integration")
    (tmp_path / "b").write_text("2\n")
    git(tmp_path, "add", "b")
    git(tmp_path, "commit", "-q", "-m", "work")
    git(tmp_path, "checkout", "-q", "main")
    return tmp_path


def merge_check(repo: Path) -> subprocess.CompletedProcess[str]:
    return run("release-merge", {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}, cwd=repo)


def test_a_merge_commit_on_main_passes(repo: Path) -> None:
    git(repo, "merge", "-q", "--no-ff", "-m", "Release", "integration")
    r = merge_check(repo)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "is a merge commit (2 parents)" in r.stdout


def test_a_squashed_release_fails_and_says_why(repo: Path) -> None:
    git(repo, "merge", "-q", "--squash", "integration")
    git(repo, "commit", "-q", "-m", "Release (squashed)")
    r = merge_check(repo)
    assert r.returncode == 1
    assert "::error::" in r.stdout
    assert "has 1 parent(s)" in r.stdout
    assert "squashed or rebased" in r.stdout
    assert "back-merge" in r.stdout  # the repair is named


def test_a_fast_forward_fails_too(repo: Path) -> None:
    git(repo, "merge", "-q", "--ff-only", "integration")
    assert merge_check(repo).returncode == 1


def test_a_shallow_checkout_of_a_merge_commit_still_passes(
    repo: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """The runner's checkout is shallow; the parents are read from the commit object, not walked."""
    git(repo, "merge", "-q", "--no-ff", "-m", "Release", "integration")
    clone = tmp_path_factory.mktemp("shallow")
    git(clone, "clone", "-q", "--depth", "1", f"file://{repo}", "c")
    r = merge_check(clone / "c")
    assert r.returncode == 0, r.stdout + r.stderr


def test_each_job_runs_only_for_its_event_and_keeps_its_name() -> None:
    assert JOBS["release-source"]["name"] == "release-source"  # the ruleset names it
    assert JOBS["release-source"]["if"] == "github.event_name == 'pull_request'"
    assert JOBS["release-merge"]["if"] == "github.event_name == 'push'"
    on = DOC[True]  # YAML reads the bare key `on` as a boolean
    assert on["push"] == {"branches": ["main"]}
    assert "paths" not in on["pull_request"] and "branches" not in on["pull_request"]


def test_the_file_is_the_same_for_every_repository() -> None:
    text = WORKFLOW.read_text()
    code = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
    assert "quantdesk" not in code.lower()
    assert "permissions:\n  contents: read\n" in text
