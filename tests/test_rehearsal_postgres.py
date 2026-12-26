"""qd-rehearsal's audit query on a real Postgres, over rows the api itself wrote.

tests/test_rehearsal.sh runs that query on sqlite (tests/fixtures/audit_sql.py), which finds no mistake that only
Postgres refuses, over rows it makes up. Here the table is made by the api's own migrations and every row by the api's
own code, in a throwaway Postgres container. The command runs as it does in the evening: its own `docker exec ... psql`
goes to that container, and the same query then runs on sqlite over the same rows. Both must print the same, row for
row, and the staged file must hold it.

It needs Docker and a checkout of quantdesk-api, whose Python has that package's test requirements and testcontainers.
Without QD_API_REPO, testcontainers or a Docker that answers, it is skipped (`make test` in CI skips it):

    cd <quantdesk-infra>
    QD_API_REPO=<quantdesk-api> PYTHONDONTWRITEBYTECODE=1 TESTCONTAINERS_RYUK_DISABLED=true \\
      <the api's python> -m pytest -q -p no:cacheprovider tests/test_rehearsal_postgres.py

The checkout is only read. The one container it starts is stopped and removed at the end, and no other is touched.
Every value here is a test value: the password is made for the run, and nothing leaves this machine."""

# The api's own modules are found when the test runs (QD_API_REPO), not when this repository is linted.
# mypy: disable-error-code="import-not-found, attr-defined, no-untyped-call"

from __future__ import annotations

import datetime as dt
import json
import os
import secrets
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest

HERE = Path(__file__).resolve().parent
API = os.environ.get("QD_API_REPO", "")
DOCKER = shutil.which("docker")
if not API:
    pytest.skip("set QD_API_REPO to a quantdesk-api checkout (needs Docker)", allow_module_level=True)
postgres = pytest.importorskip("testcontainers.postgres")
if DOCKER is None or subprocess.run([DOCKER, "info"], capture_output=True, check=False).returncode != 0:
    pytest.skip("no Docker that answers", allow_module_level=True)

sys.path[:0] = [API, str(Path(API) / "src")]  # its `tests` is a package, so it wins over this folder's name
from quantdesk_api import audit  # noqa: E402
from quantdesk_api.migrate import upgrade  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from tests.unit import test_standing as t  # noqa: E402

from tests import conftest as api_tests  # noqa: E402

world = api_tests.world  # the api's own fixture: a whole api over the `engine` below

ET = ZoneInfo("America/New_York")
DAY = "2026-12-21"  # a Monday, the session tests/test_rehearsal.sh stages; its span starts at Friday's close
THU, FRI, MON = (dt.datetime(2026, 12, d, 9, 48, tzinfo=ET) for d in (17, 18, 21))

# The harness of tests/test_rehearsal.sh (its `setup` and `run`), with a docker that sends the audit query to $QD_CID.
RUN = r"""
eval "$(sed -n '1,/^run() /p' "$0")" > /dev/null
setup
mkdir "$T/bin"
cat > "$T/bin/docker" <<'EOF'
#!/usr/bin/env bash
if [[ "$1" == exec && "$*" == *"FROM audit"* ]]; then
  printf '%s' "${*: -1}" > "$QD_OUT/query.sql"; shift 2
  "$QD_DOCKER" exec "$QD_CID" "$@" 2> "$QD_OUT/postgres.err" | tee "$QD_OUT/postgres.jsonl"; exit "${PIPESTATUS[0]}"
fi
exec "$QD_STUBS/docker" "$@"
EOF
chmod +x "$T/bin/docker"
PATH="$T/bin:$PATH" run "$LAB" "$D"
cp "$T/out" "$QD_OUT/said"
[[ ! -e "$STAGE/api-audit.jsonl" ]] || cp "$STAGE/api-audit.jsonl" "$QD_OUT/staged.jsonl"
rm -rf "$T"
exit "$rc"
"""


@pytest.fixture(scope="module")
def container() -> Iterator[Any]:
    box = postgres.PostgresContainer(
        "postgres:16", username="qd_admin", password=secrets.token_hex(16), dbname="quantdesk", driver="psycopg"
    )
    with box as pg:
        yield pg


@pytest.fixture
def engine(container: Any) -> Iterator[Any]:
    eng = create_engine(container.get_connection_url())
    with eng.begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE"))
        c.execute(text("CREATE SCHEMA public"))
    upgrade(eng)
    yield eng
    eng.dispose()


Rows = list[dict[str, Any]]


@pytest.fixture
def evening(container: Any, engine: Any, tmp_path: Path) -> Callable[[], Rows]:
    """Run the command over what the table holds now: the rows Postgres printed, after comparing them with sqlite's and
    with the staged file."""

    def run() -> Rows:
        with engine.connect() as c:
            table = [dict(r) for r in c.execute(text("SELECT * FROM audit ORDER BY seq")).mappings()]
        held = tmp_path / "table.jsonl"
        held.write_text("".join(json.dumps({**r, "payload": json.loads(r["payload"])}) + "\n" for r in table))
        env = {
            **os.environ,
            "QD_OUT": str(tmp_path),
            "QD_DOCKER": str(DOCKER),
            "QD_CID": container.get_wrapped_container().id,
            "QD_STUBS": str(HERE / "stubs"),
        }
        r = subprocess.run(["bash", "-c", RUN, str(HERE / "test_rehearsal.sh")], env=env, check=False)
        said = (tmp_path / "said").read_text() + (tmp_path / "postgres.err").read_text()
        assert r.returncode == 0, said
        double = [sys.executable, "-I", str(HERE / "fixtures" / "audit_sql.py"), str(held)]
        lite = subprocess.run(
            [*double, (tmp_path / "query.sql").read_text()], capture_output=True, text=True, check=False
        )
        assert lite.returncode == 0, lite.stderr
        real = _lines((tmp_path / "postgres.jsonl").read_text())
        assert real == _lines(lite.stdout)
        staged = _lines((tmp_path / "staged.jsonl").read_text())
        labels = {x["account_ref"]: y["account_ref"] for x, y in zip(real, staged, strict=True) if "account_ref" in x}
        assert len(set(labels.values())) == len(labels) and labels.get(None) is None
        assert not (set(labels) - {None}) & set(labels.values())  # a token, never the label
        assert staged == [{**x, "account_ref": labels[x["account_ref"]]} if "account_ref" in x else x for x in real]
        return real

    return run


def _lines(s: str) -> Rows:
    return [json.loads(x) for x in s.splitlines()]


def actions(rows: Rows) -> list[tuple[str | None, str]]:
    return [(r["action"], r["actor_kind"]) for r in rows]


def paper(world: Any, when: dt.datetime) -> Any:
    """The api as the paper account's, the owner's yes given at 10:00 New York on `when`'s day."""
    w = t.setup(world)
    eve = when.replace(hour=10, minute=0)
    t.touch(w, eve - dt.timedelta(days=1))
    t.at(w, eve)
    r = t.grant(w)
    assert r.status_code == 200, r.text
    w.scopes["sha"] = r.json()["record"]["figures_sha256"]
    return w


def armed_at(w: Any, when: dt.datetime) -> dict[str, Any]:
    t.at(w, when)
    t.ready(w)
    out: dict[str, Any] = t.arm_tonight(w)
    return out


def ok(r: Any) -> None:
    assert r.status_code == 200, r.text


def append(w: Any, action: str, ref: str | None = t.REF) -> None:
    """A row of an action the api has no call for, through its one way to write a row."""
    with w.state.session_factory() as s:
        audit.append(s, now=w.clock.t, actor="owner", action=action, payload={"via": "access"}, account_ref=ref)
        s.commit()


NIGHT = [("standing_grant", "owner"), ("auto_attempt", "auto"), ("arm", "auto"), ("arm_taken", "execution")]


def test_the_good_night(world: Any, evening: Callable[[], Rows]) -> None:
    w = paper(world, THU)
    arming = armed_at(w, MON)
    w.clock.advance(3)
    ok(t.take(w, arming, True))
    rows = evening()
    assert actions(rows) == NIGHT
    grant, _, arm, taken = rows
    assert arm["grant_seq"] == grant["seq"] and taken["arm_seq"] == arm["seq"] and taken["taken"] is True
    assert arm["env"] == grant["env"] == "paper" and arm["issued_at"] == arming["record"]["issued_at"]


def test_a_withdrawal_that_names_an_earlier_arm(world: Any, evening: Callable[[], Rows]) -> None:
    """Friday's arming, never taken, and nobody read the state since: Monday's request records its withdrawal."""
    w = paper(world, THU)
    friday = armed_at(w, FRI)
    arming = armed_at(w, MON)
    w.clock.advance(3)
    ok(t.take(w, arming, True))
    rows = evening()
    assert sorted(actions(rows)) == sorted([*NIGHT, ("arm", "auto"), ("auto_withdrawn", "auto")])
    (gone,) = [r for r in rows if r["action"] == "auto_withdrawn"]
    arms = [r["seq"] for r in rows if r["action"] == "arm"]
    assert arms == [friday["audit"]["seq"], arming["audit"]["seq"]] and gone["arm_seq"] == arms[0]


def test_a_night_stopped_by_the_owner(world: Any, evening: Callable[[], Rows]) -> None:
    """A kill and its clearing name no account; the step-up for the clearing is one of the actions left out."""
    w = paper(world, THU)
    arming = armed_at(w, MON)
    ok(t.take(w, arming, True))
    for step in (
        lambda: w.control("disarm", {"account_ref": t.REF}),
        lambda: w.control("kill", {"state": 1, "scope": "root"}),
        lambda: w.control("kill_clear", {"scope": "root", "reason_code": "OWNER"}),
        lambda: t.revoke(w),
    ):
        w.clock.advance(60)
        ok(step())
    rows = evening()
    ends = [(a, "owner") for a in ("disarm", "kill", "kill_clear", "standing_revoke")]
    assert actions(rows) == [*NIGHT, *ends]
    assert [r["account_ref"] for r in rows[-4:]] == [t.REF, None, None, t.REF]
    assert len(t.rows(w, "step_up_used")) > 0


def test_a_night_armed_by_hand(world: Any, evening: Callable[[], Rows]) -> None:
    w = paper(world, THU)
    t.at(w, MON)
    ok(w.arm(account_ref=t.REF, env="paper"))
    w.clock.advance(60)
    ok(w.control("disarm", {"account_ref": t.REF}))
    rows = evening()
    assert actions(rows) == [("arm", "owner"), ("disarm", "owner")]
    assert all(set(r) == {"action", "ts", "actor_kind", "reason", "issued_at", "env"} for r in rows)


def test_no_row_at_all(evening: Callable[[], Rows]) -> None:
    assert evening() == []


def test_actions_the_command_does_not_know(world: Any, evening: Callable[[], Rows]) -> None:
    """In the span and between the grant and its start, by name where the name has the api's form; the six known ones
    that say nothing here are left out."""
    odd = ["Grant_Paused", "grant paused", "grant_paused2", "grant_paus\u00e9", "grant_paused\n", ""]
    six = ["arm_refused", "step_up_failed", "step_up_used", "close_delivery", "grant_refused", "kill_clear_refused"]
    w = paper(world, THU)
    for action in ["grant_paused", *odd, *six]:
        append(w, action)
    arming = armed_at(w, MON)
    ok(t.take(w, arming, True))
    for action in ["auto_suspended", *odd, *six]:
        append(w, action, None)
    rows = evening()
    unread = [(None, "owner")] * len(odd)
    assert actions(rows) == [
        NIGHT[0],
        ("grant_paused", "owner"),
        *unread,
        *NIGHT[1:],
        ("auto_suspended", "owner"),
        *unread,
    ]
