#!/usr/bin/env python3
"""Run the joined harness on two or three checkouts, in one command:

    python3 run.py <quantdesk-api folder> <quantdesk-execution folder> [<quantdesk-infra folder>]
                   [--jobs N] [--part I/N] [--sqlite] [--python PY] [--out DIR] [pytest arguments]
    python3 run.py --total DIR

The folders are read only here (no bytecode, no pytest cache is written into them). The order-service folder must have
the gateway hooks. With the infra folder the host's real script `bin/qd-auto-arm` runs too (`test_8_host.py`); without
it those tests are skipped and the run says so. PY needs both repos' pinned requirements (default: `JOIN_PYTHON`, else
the Python this runs on). The database is Postgres in a container on this machine (Docker must run; one container per
job, removed at the end); `--sqlite` is for a quick look only. `--part I/N`: this machine's share of N (I from 0).
`--total DIR`: no run, only the summary of all the records brought together in DIR. Records go to DIR (default:
results/<api commit>_<order-service commit>/): one JSON per test, `run*.txt` and `summary.txt`.
Exit code: 0 only if every test asked for has a record, none failed and every pytest ended by itself (1: a finding to
read, not a broken harness).
The records of an earlier run in DIR are replaced: give a partial run its own --out."""

from __future__ import annotations

import argparse
import collections
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
PYTHON = Path(os.environ.get("JOIN_PYTHON") or sys.executable)


def git(folder: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True).stdout.strip()


def head(folder: Path) -> tuple[str, str]:
    top = git(folder, "rev-parse", "--show-toplevel")
    if not top or Path(top).resolve() != folder:  # a plain copy of files, or a folder inside some other repository
        return folder.name, f"{folder}: no git repository of its own, commit not known"
    dirty = git(folder, "status", "--short")
    sha = git(folder, "rev-parse", "--short", "HEAD")
    what = f"{folder}: {git(folder, 'log', '-1', '--format=%h %s')}"
    return sha + ("-dirty" if dirty else ""), what + (f"\n  uncommitted:\n  {dirty}" if dirty else "")


def result(d: dict[str, Any]) -> str:
    return "xfailed" if d["xfail"] and d["outcome"] == "skipped" else "xpassed" if d["xfail"] else str(d["outcome"])


def missing(out: Path, docs: list[dict[str, Any]], *, whole: bool) -> list[str]:
    """What was asked for and has no record. `whole`: all the parts of one run lie in `out`."""
    asked = [json.loads(p.read_text()) for p in sorted(out.glob("asked-*.json"))]
    have, want = {d["test"] for d in docs}, [x for a in asked for x in a["asked"]]
    gone = [f"no record of {x}" for x in want if x not in have]
    if whole:
        parts = [a["shard"] for a in asked]
        n = int(parts[0].split("/")[1]) if parts else 0
        gone += [f"no part {i}/{n}" for i in range(n) if f"{i}/{n}" not in parts]
        gone += [f"{len(set(want))} tests asked for of {a['all']} found" for a in asked[:1] if len(set(want)) != a["all"]]
    return gone if asked else ["nobody said which tests were asked for"]


def summary(out: Path, *, whole: bool = False) -> tuple[str, bool]:
    """The text, and whether all is well."""
    docs = [json.loads(p.read_text()) for p in sorted(out.glob("test_*.json"))]
    count = collections.Counter(map(result, docs))
    gone = missing(out, docs, whole=whole)
    well = not gone and bool(docs) and set(count) <= {"passed", "xfailed", "skipped"}
    lines = [f"records: {len(docs)}  " + "  ".join(f"{k}: {v}" for k, v in sorted(count.items()))]
    lines += [f"MISSING: {x}" for x in gone]
    slow = sorted(docs, key=lambda d: -(d.get("seconds") or 0))[:5]
    lines.append(f"seconds in the tests' own calls: {sum(d.get('seconds') or 0 for d in docs):.0f}; the longest: "
                 + ", ".join(f"{d['test'].split('::')[-1]} {d.get('seconds') or 0:.0f}" for d in slow))  # fmt: skip
    lines += [f"FAILED  {d['test'].split('::')[-1]}: {d['failure']}" for d in docs if result(d) in ("failed", "xpassed", "no call")]
    skipped = [d["test"].split("::")[-1] for d in docs if d["outcome"] == "skipped" and not d["xfail"]]
    lines.append(f"skipped: {', '.join(skipped) or 'none'}")
    never = [d for d in docs if d.get("never")]
    lines.append(f"\nTHE STATE THAT MUST NEVER HAPPEN (order service armed, api or switch off): in {len(never)} tests")
    lines += [f"    {d['test'].split('::')[-1]}: {x['kind']} {x['seconds']} s, {x['from']} to {x['to']}"
              f"{'' if x['ended'] else ' (still so at the end of the test)'}" for d in never for x in d["never"]]  # fmt: skip
    on_purpose = [d["test"].split("::")[-1] for d in docs if d.get("tripped_on_purpose")]
    lines.append(f"    (and made on purpose, by the tests of the rule itself: {', '.join(on_purpose) or 'none'})")
    limits = [(d, x) for d in docs for x in d.get("named_limits") or []]
    lines.append(f"\nTHE SAME STATE AS A NAMED LIMIT, taken off by name, no entry got through: {len(limits)} stretches")
    lines += [f"    {d['test'].split('::')[-1]} ({'expected to fail' if d['xfail'] else d['outcome']}):"
              f" {x['seconds']} s, {x['from']} to {x['to']}: {x['limit']}" for d, x in limits]  # fmt: skip
    rest = [(d, x) for d in docs for x in d.get("splits") or [] if x not in (d.get("never") or [])]
    ran_on = [(d, x) for d, x in rest if x["kind"].startswith("allowed")]
    lines.append(f"\nALLOWED, the yes withdrawn after the noted take and the night runs on: {len(ran_on)} stretches")
    lines += [f"    {d['test'].split('::')[-1]}: {x['seconds']} s, {x['from']} to {x['to']}" for d, x in ran_on]
    other = [(d, x) for d, x in rest if not x["kind"].startswith("allowed")]
    lines.append(f"\nTHE API ARMED, THE ORDER SERVICE NOT, longer than one poll plus one report: {len(other)} stretches")
    lines += [f"    {d['test'].split('::')[-1]} ({d['outcome']}): {x['seconds']} s, {x['from']} to {x['to']}"
              f"{'' if x['ended'] else ' (still so at the end of the test)'}" for d, x in other]  # fmt: skip
    for d in docs:
        points = d.get("checkpoints") or []
        split = [c for c in points if not c["agree"]]
        if d["outcome"] == "passed" and not split:
            continue
        lines.append(f"\n{d['outcome'].upper()}{' (expected: ' + str(d.get('expected')) + ')' if d['xfail'] else ''}  {d['test'].split('/')[-1]}")
        if d["failure"]:
            lines.append(f"    {d['failure']}")
        for c in points if d["outcome"] != "passed" else split:
            entry = c["xs"].get("entry")
            lines.append(
                f"    {c['label']}: order service armed={c['xs']['armed']} night={c['xs']['night']}"
                f" refused={c['xs']['arm_refused']} | api armed={c['api']['armed']} outcome={c['api']['outcome']}"
                f" | agree={c['agree']} entry={entry} | {c.get('note', '')}"
            )
    return "\n".join(lines) + "\n", well


def main() -> int:
    if sys.argv[1:2] == ["--total"]:
        text, well = summary(Path(sys.argv[2]), whole=True)
        (Path(sys.argv[2]) / "summary.txt").write_text(text)
        print(text)
        return 0 if well else 1
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("api", type=Path, help="with --total: not given")
    ap.add_argument("execution", type=Path)
    ap.add_argument("infra", type=Path, nargs="?")
    ap.add_argument("--jobs", type=int, default=1)
    ap.add_argument("--part", default="0/1")
    ap.add_argument("--sqlite", action="store_true")
    ap.add_argument("--python", type=Path, default=PYTHON)
    ap.add_argument("--out", type=Path)
    a, rest = ap.parse_known_args()
    if a.infra is not None and not a.infra.is_dir():  # a pytest argument, not a folder
        rest, a.infra = [str(a.infra), *rest], None
    api, xs = a.api.resolve(), a.execution.resolve()
    infra = a.infra.resolve() if a.infra is not None else None
    for need in (api / "src/quantdesk_api/standing.py", api / "tests/unit/test_standing.py",
                 xs / "src/quantdesk_execution/auto_arm/chain.py", xs / "tests/unit/auto_arm_rig.py",
                 *([infra / "bin/qd-auto-arm", infra / "tests/test_auto_arm.py"] if infra else [])):  # fmt: skip
        if not need.is_file():
            sys.exit(f"not there: {need} (the api folder, then the order service's, then the infra folder)")
    if "auto_arm" not in (xs / "src/quantdesk_execution/gateway.py").read_text():
        sys.exit(f"{xs}: the gateway hooks are not applied (gateway.py never names auto_arm)")
    (api_id, api_says), (xs_id, xs_says) = head(api), head(xs)
    infra_says = head(infra)[1] if infra else "not given: the tests of the real host script are skipped"
    out = (a.out or HERE / "results" / f"{api_id}_{xs_id}").resolve()
    out.mkdir(parents=True, exist_ok=True)
    for old in [*out.glob("test_*.json"), *out.glob("run*.txt"), *out.glob("asked-*.json")]:  # this tool's own records of an earlier run
        old.unlink()
    says = f"api            {api_says}\norder service  {xs_says}\nhost           {infra_says}\nrecords        {out}\n"
    print(says, flush=True)
    folders = [api / "src", api, xs / "src", xs / "tests", *([infra / "tests"] if infra else [])]
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "JOIN_INFRA", "JOIN_DB")} | {
        "PYTHONDONTWRITEBYTECODE": "1", "JOIN_RESULTS": str(out), "JOIN_API": str(api), "JOIN_EXECUTION": str(xs),
        "QD_TEST_POSTGRES": "1", "TESTCONTAINERS_RYUK_DISABLED": "true"}  # fmt: skip
    env |= {"JOIN_INFRA": str(infra)} if infra else {}
    env |= {"JOIN_DB": "sqlite"} if a.sqlite else {}
    paths = " ".join(shlex.quote(str(p)) for p in folders)
    cmd = [str(a.python), "-m", "pytest", "-c", str(HERE / "pytest.ini"), "-o", f"pythonpath={paths}", *(rest or [str(HERE)])]
    runs = []
    part, parts = (int(x) for x in a.part.split("/"))
    shards = a.jobs * parts
    for i in range(part * a.jobs, (part + 1) * a.jobs):
        log = (out / ("run.txt" if shards == 1 else f"run{i}.txt")).open("w")
        log.write(f"{says}{shlex.join(cmd)}\n\n")
        log.flush()
        shard = {"JOIN_SHARD": f"{i}/{shards}"}
        runs.append((subprocess.Popen(cmd, cwd=HERE, env=env | shard, stdout=log, stderr=subprocess.STDOUT), log))
    codes = [p.wait() for p, _ in runs]
    for _, log in runs:
        log.close()
        print("\n".join(Path(log.name).read_text().splitlines()[-3:]))
    said, well = summary(out)
    text = f"{says}\n{said}"
    (out / "summary.txt").write_text(text)
    print("\n" + text)
    return 0 if well and not any(codes) else 1  # a killed pytest has a code below 0


if __name__ == "__main__":
    sys.exit(main())
