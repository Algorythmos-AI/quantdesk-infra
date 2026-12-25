"""Test double (tests/ only): answers qd-rehearsal's audit query from a made-up audit table, so that a test can see
which rows the query picks and not only its text.

    audit_sql.py <rows.jsonl> <query>

Each line of the file is one row of the api's `audit` table: seq, ts, actor, action, account_ref and payload (an object
here, stored as its JSON text as the api stores it). The query runs on sqlite, with the few Postgres forms it uses put
in sqlite's terms. That is not Postgres: a mistake that only Postgres refuses is found by
tests/test_rehearsal_postgres.py, not here. A form this file does not know is an error of sqlite, so the query then prints nothing and the test fails."""

import datetime as dt
import json
import re
import sqlite3
import sys

RAW = "\0json:"  # a value taken out of a payload as JSON, not as text


def _at(payload, path):
    v = json.loads(payload)
    for k in path.strip("{}").split(","):
        v = v.get(k) if isinstance(v, dict) else None
    return v


def _text(payload, path):
    v = _at(payload, path)
    return v if v is None or isinstance(v, str) else json.dumps(v)


def _raw(payload, path):
    v = _at(payload, path)
    return None if v is None else RAW + json.dumps(v)


def _time(s):
    t = dt.datetime.fromisoformat(s)
    if t.tzinfo is None:
        raise ValueError("a time with no offset")
    return (t - dt.datetime(1970, 1, 1, tzinfo=dt.UTC)) // dt.timedelta(microseconds=1)


def _object(*args):
    vals = [json.loads(v[len(RAW) :]) if isinstance(v, str) and v.startswith(RAW) else v for v in args[1::2]]
    return json.dumps(dict(zip(args[::2], vals, strict=True)))


def _matches(value, pattern):
    return None if value is None else re.search(re.sub(r"\$$", r"\\Z", pattern), value) is not None


FORMS = [
    (r"payload::json #>> ('\{[a-z_,]+\}')", r"j_text(payload, \1)"),
    (r"payload::json #> ('\{[a-z_,]+\}')", r"j_raw(payload, \1)"),
    (r"payload::json ->> '([a-z_]+)'", r"j_text(payload, '{\1}')"),
    (r"(\bts|'[^']*')::timestamptz", r"at_us(\1)"),
    (r"\bseq::text", "cast(seq AS text)"),
    (r"\baction ~ ('[^']*')", r"matches(action, \1)"),  # `$` is the very end there, not also before a last line break
    (r"(j_text\([^()]*\))\)::bigint", r"cast(\1 AS integer))"),
]


def main(rows, sql):
    db = sqlite3.connect(":memory:")
    for name, n, f in (
        ("j_text", 2, _text),
        ("j_raw", 2, _raw),
        ("at_us", 1, _time),
        ("matches", 2, _matches),
        ("json_build_object", -1, _object),
    ):
        db.create_function(name, n, f, deterministic=True)
    db.execute(
        "CREATE TABLE audit (seq INTEGER PRIMARY KEY, ts TEXT, actor TEXT, action TEXT, account_ref TEXT, payload TEXT)"
    )
    with open(rows, encoding="utf-8") as fh:
        for r in map(json.loads, fh):
            row = (r["seq"], r["ts"], r["actor"], r["action"], r.get("account_ref"), json.dumps(r["payload"]))
            db.execute("INSERT INTO audit VALUES (?,?,?,?,?,?)", row)
    for a, b in FORMS:
        sql = re.sub(a, b, sql)
    for (doc,) in db.execute(sql):
        print(doc)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
