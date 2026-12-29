"""The joined run's own rules: no network but this machine's own Postgres container (the api's guard, with its `postgres`
marker on every test), one JSON record per test under `results/` (what each side did), written whether the test passed
or failed, and one check behind every test: the order service never armed while the api or the owner's switch says off,
for longer than one poll plus one report."""

from __future__ import annotations

import json
import os
import re
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url

from quantdesk_api.migrate import upgrade
from tests.conftest import (  # noqa: F401 — the api's own fixtures, used as they are
    _no_network,
    postgres_url,
    sqlite_engine,
    world,
)

from joined_tests.harness import DAY, Joined, NamedLimit

SQLITE = os.environ.get("JOIN_DB") == "sqlite"
RESULTS = Path(os.environ.get("JOIN_RESULTS") or Path(__file__).parent / "results" / "by-hand")


def pytest_configure(config: pytest.Config) -> None:
    """Both halves must come from the two folders `run.py` was given: never from an installed or another copy."""
    import doubles.rig
    import quantdesk_api
    import quantdesk_execution

    import tests.conftest

    for module, name in ((quantdesk_api, "JOIN_API"), (tests.conftest, "JOIN_API"),
                         (quantdesk_execution, "JOIN_EXECUTION"), (doubles.rig, "JOIN_EXECUTION")):  # fmt: skip
        want = os.environ.get(name)
        if want and not Path(str(module.__file__)).resolve().is_relative_to(Path(want)):
            raise pytest.UsageError(f"{module.__name__} was read from {module.__file__}, not from {want}")


@pytest.hookimpl(trylast=True)  # after `-k` has taken its tests out
def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """The api's guard lets a test marked `postgres` reach this machine only. `JOIN_SHARD=i/n`: this process's share."""
    if not SQLITE:
        for item in items:
            item.add_marker(pytest.mark.postgres)
    shard, found = os.environ.get("JOIN_SHARD") or "0/1", len(items)
    i, n = (int(x) for x in shard.split("/"))
    items[:] = [x for k, x in enumerate(items) if k % n == i]
    if not config.option.collectonly:  # what this process was asked for: a test with no record is then missed
        RESULTS.mkdir(parents=True, exist_ok=True)
        doc = {"shard": shard, "all": found, "asked": [x.nodeid for x in items]}
        (RESULTS / f"asked-{i}.json").write_text(json.dumps(doc, indent=1), encoding="utf-8")


def pytest_runtest_setup(item: pytest.Item) -> None:
    """The machine may be shared: no test begins while its load is over `JOIN_MAX_LOAD` (60)."""
    limit = float(os.environ.get("JOIN_MAX_LOAD") or 60)
    while os.getloadavg()[0] > limit:
        time.sleep(5)


@pytest.fixture(scope="session")
def migrated(request: pytest.FixtureRequest) -> Iterator[str]:
    """A Postgres server in a container (the api's own fixture) and one database in it at `alembic upgrade head`."""
    url = make_url(request.getfixturevalue("postgres_url"))
    eng = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with eng.connect() as c:
        c.execute(text("CREATE DATABASE joined_template"))
    first = create_engine(url.set(database="joined_template"))
    upgrade(first)
    first.dispose()
    yield url.render_as_string(hide_password=False)
    eng.dispose()


@pytest.fixture
def engine(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[Engine]:
    """The api's real database layer: a fresh Postgres database for every test, copied from the migrated one."""
    if SQLITE:
        eng = sqlite_engine(tmp_path / "qd.db")
        upgrade(eng)
        yield eng
        eng.dispose()
        return
    url = make_url(request.getfixturevalue("migrated"))
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text("DROP DATABASE IF EXISTS joined WITH (FORCE)"))
        c.execute(text("CREATE DATABASE joined TEMPLATE joined_template"))
    eng = create_engine(url.set(database="joined"))
    yield eng
    eng.dispose()
    admin.dispose()


@pytest.hookimpl(hookwrapper=True)
def pytest_pyfunc_call(pyfuncitem: pytest.Function) -> Iterator[None]:
    """After the test's own assertions: the state that must never happen, over the whole of the test. Also behind an
    expected failure, a named limit's too: only the limit's own stretch was taken off, by name."""
    outcome = yield
    never = [x for j in pyfuncitem.stash.get(_MADE, []) for x in j.never()]
    excinfo = outcome.excinfo  # type: ignore[attr-defined]
    if never and (excinfo is None or issubclass(excinfo[0], (pytest.xfail.Exception, NamedLimit))):  # else the test's own failure
        outcome.force_exception(AssertionError(f"NEVER-STATE: {never}"))  # type: ignore[attr-defined]


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo[None]) -> Iterator[None]:
    outcome = yield
    rep = outcome.get_result()  # type: ignore[attr-defined]
    if rep.when == "call":
        item.stash[_REPORT] = rep


_REPORT: pytest.StashKey[Any] = pytest.StashKey()
_MADE: pytest.StashKey[list[Joined]] = pytest.StashKey()


def _why(rep: Any) -> str:
    crash = getattr(rep.longrepr, "reprcrash", None)
    where = str(rep.longrepr).splitlines()[-1]
    return where if crash is None else f"{where} {' '.join(str(crash.message).split())[:300]}"


@pytest.fixture
def join(world: Any, tmp_path: Path, request: pytest.FixtureRequest) -> Iterator[Callable[..., Joined]]:  # noqa: F811
    """A factory for the joined world (a test picks the day and the clocks). Its record is written at teardown."""
    made: list[Joined] = []
    request.node.stash[_MADE] = made

    def make(**kw: Any) -> Joined:
        j = Joined(world, kw.pop("tmp", tmp_path), **kw)
        made.append(j)
        return j

    yield make
    rep = request.node.stash.get(_REPORT, None)
    doc: dict[str, Any] = {
        "test": request.node.nodeid,
        "outcome": getattr(rep, "outcome", "no call"),
        "xfail": hasattr(rep, "wasxfail"),
        "expected": getattr(rep, "wasxfail", None),
        "failure": _why(rep) if rep is not None and rep.failed else None,
        "seconds": round(getattr(rep, "duration", 0.0), 1),
        "database": "sqlite" if SQLITE else "postgres",
    }
    if made:
        doc.update(made[0].summary())
    RESULTS.mkdir(parents=True, exist_ok=True)
    name = re.sub(r"[^A-Za-z0-9_.-]+", "_", request.node.nodeid.split("::", 1)[-1])[:150]
    (RESULTS / f"{name}.json").write_text(json.dumps(doc, indent=1, default=str), encoding="utf-8")


@pytest.fixture
def j(join: Callable[..., Joined]) -> Joined:
    """Tuesday 1 Dec 2026, one shared clock."""
    return join(day=DAY)
