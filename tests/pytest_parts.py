"""--part K/N: every Nth collected test, from the Kth: CI runs the long file in parts (.github/workflows/ci.yml). The
parts of one N hold every test once, whatever N is; a part that does not exist is an error, never an empty pass."""

from __future__ import annotations

import re

import pytest


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption("--part", default="1/1", metavar="K/N", help="run part K of N of the collected tests")


@pytest.hookimpl(trylast=True)
def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    said = str(config.getoption("--part"))
    m = re.fullmatch(r"([1-9][0-9]*)/([1-9][0-9]*)", said)
    if m is None or int(m[1]) > int(m[2]):
        raise pytest.UsageError(f"--part {said}: K/N with 1 <= K <= N")
    k, n = int(m[1]), int(m[2])
    config.hook.pytest_deselected(items=[x for i, x in enumerate(items) if i % n != k - 1])
    items[:] = items[k - 1 :: n]
