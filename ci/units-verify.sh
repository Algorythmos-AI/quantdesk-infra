#!/usr/bin/env bash
# systemd-analyze verify of every static unit and of the units rendered from the test jobs file. Needs Linux with
# systemd-analyze and passwordless sudo (CI); elsewhere it prints SKIP. The helpers are linked into /usr/local/sbin
# for the check (verify wants each ExecStart to exist) and unlinked afterwards.
set -euo pipefail
cd "$(dirname "$0")/.."
PY="${PY:-python3}"
if ! command -v systemd-analyze >/dev/null || ! sudo -n true 2>/dev/null; then
  echo "SKIP units-verify: needs systemd-analyze and sudo (Linux)"
  exit 0
fi
work=$(mktemp -d)
helpers=(bin/qd-* secrets/qd-render-secrets secrets/qd-sm-read)
unlink_helpers() {
  local b
  for b in "${helpers[@]}"; do sudo unlink "/usr/local/sbin/$(basename "$b")" 2>/dev/null || true; done
}
trap unlink_helpers EXIT
cp systemd/*.slice systemd/*.service systemd/*.timer "$work"/
# The test jobs file, and options-clone's vendored one: its session unit is the one with a restart rule and a ping.
"$PY" bin/qd-render-units --out "$work" tests/fixtures/jobs-valid.yaml jobs/parked/options-clone.yaml >/dev/null
# Execution's vendored file, on its own (its eod-reconcile shares a name with the test file's): arm-window-check is
# the unit with an ExecCondition (qd-session-today).
"$PY" bin/qd-render-units --out "$work" jobs/parked/execution.yaml >/dev/null
for b in "${helpers[@]}"; do sudo ln -sf "$PWD/$b" /usr/local/sbin/; done
out=$(cd "$work" && { systemd-analyze verify --man=no ./*.service ./*.timer ./*.slice 2>&1 || true; } | { grep -v 'docker.service' || true; })
if [[ -n "$out" ]]; then echo "$out"; exit 1; fi
echo "units-verify: $(find "$work" -type f | wc -l | tr -d ' ') units clean"
