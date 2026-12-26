#!/usr/bin/env bash
# The joined arming tests on a clean Linux machine: the api, the order service and the host's script, each at a named
# commit, against a real Postgres. Invented data, no key, no broker, no server.
#
#     API_SHA=... EXECUTION_SHA=... INFRA_SHA=... CORE_SHA=... linux.sh <part, from 0> <parts>
#
# JOBS (3) processes run on this machine; each starts its own Postgres 16 in a container (the api's own test fixture).
# WORK (./joined-work) takes the checkouts and the venv, RECORDS (./records) one record per test, the logs and the
# summary. Exit code 0: every test asked for has a record and none failed. Anything else is to be read.
set -euo pipefail

part=${1:?part, from 0}; parts=${2:?how many parts}
here=$(cd "$(dirname "$0")" && pwd)
work=${WORK:-$PWD/joined-work}; records=${RECORDS:-$PWD/records}
org=https://github.com/Algorythmos-AI
export GIT_TERMINAL_PROMPT=0
die() { echo "STOPPED: $*" >&2; exit 2; }

for v in API_SHA EXECUTION_SHA INFRA_SHA CORE_SHA; do
  [[ "${!v:-}" =~ ^[0-9a-f]{40}$ ]] || die "$v must be a whole commit id (40 letters and digits), it is '${!v:-}'"
done
for c in git uv docker jq flock timeout python3; do command -v "$c" >/dev/null || die "$c is not on this machine"; done
docker info >/dev/null 2>&1 || die "docker does not answer"
(( $(id -u) != 0 )) || die "not as root: root writes into a folder that takes no new file, and those tests need the refusal"

rm -rf "$work"; mkdir -p "$work" "$records"
get() {  # the repository, the commit: by its id alone, so nothing newer can slip in
  git init -q "$work/$1"
  git -C "$work/$1" fetch -q --depth 1 "$org/quantdesk-$1.git" "$2" || die "quantdesk-$1 has no commit $2 on GitHub (is it pushed?)"
  git -C "$work/$1" checkout -q --detach FETCH_HEAD
  [[ "$(git -C "$work/$1" rev-parse HEAD)" == "$2" ]] || die "quantdesk-$1 is not at $2"
}
get api "$API_SHA"; get execution "$EXECUTION_SHA"; get infra "$INFRA_SHA"
for pin in "$work/api/CORE_SHA" "$work/execution/core.pin"; do
  [[ "$(tr -d '[:space:]' < "$pin")" == "$CORE_SHA" ]] || die "$pin says $(tr -d '[:space:]' < "$pin"), not CORE_SHA $CORE_SHA"
done

py=$work/venv/bin/python
uv venv -q "$work/venv" --python 3.12
uv pip install -q --python "$py" --require-hashes -r "$work/api/requirements-pg.txt"
uv pip install -q --python "$py" --no-deps "quantdesk-core @ git+$org/quantdesk-core@$CORE_SHA"
uv pip freeze --python "$py" > "$records/freeze.txt"
# One Python for both halves, installed from the api's lock: what the order service pins too must be the same version.
"$py" - "$work/execution/requirements.txt" <<'PY'
import importlib.metadata as m, re, sys
other = []
for name, want in re.findall(r"(?m)^([A-Za-z0-9_.-]+)(?:\[[^\]]*\])?==([^\s;\\]+)", open(sys.argv[1]).read()):
    try:
        have = m.version(name)
    except m.PackageNotFoundError:
        print(f"note: {name} {want} is pinned by the order service and not installed (nothing here imports it)")
        continue
    if have != want:
        other.append(f"{name}: installed {have}, the order service pins {want}")
sys.exit("STOPPED: " + "; ".join(other) if other else 0)
PY

docker pull -q postgres:16
cd "$here/joined_tests"
exec "$py" run.py "$work/api" "$work/execution" "$work/infra" --python "$py" --out "$records" --jobs "${JOBS:-3}" --part "$part/$parts" test_c_no_night.py test_f_unreadable_row.py
