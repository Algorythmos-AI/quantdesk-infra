#!/usr/bin/env bash
# no-skip.sh <log of a CI run>: fails when a check was left out: a line "SKIP ..." of make ci, or "SKIPPED ..." of
# pytest -rs. Two reasons are known, and both need another repository's private source, which a runner does not have:
# the code lists read again from the services' source (the pinned list is still checked), and the rehearsal's queries on
# the api's own schema. A log without a pytest result is a failure too: nothing was looked at.
set -euo pipefail
log="${1:?usage: no-skip.sh <log>}"
grep -qE '^[0-9]+ passed' "$log" || { echo "no-skip: no result of pytest in the log"; exit 1; }
known='^SKIPPED \[[0-9]+\] (tests/test_auto_arm\.py:[0-9]+: no source of quantdesk-[a-z]+ beside this checkout: only the pinned list was checked|tests/test_rehearsal_postgres\.py:[0-9]+: set QD_API_REPO to a quantdesk-api checkout \(needs Docker\))$'
left=$(grep '^SKIP' "$log" | grep -vE "$known" || true)
[[ -z "$left" ]] || { echo "no-skip: left out:"; echo "$left"; exit 1; }
echo "no-skip: nothing was left out but these:"
grep '^SKIP' "$log" || echo "(none)"
