#!/usr/bin/env bash
# bin/qd-backup against the restic, docker and curl doubles (tests/stubs). The file snapshot leaves out postgres's live
# data, infra's .git, and every market-data tape session the archive job holds a verified receipt for, in this bucket,
# for the manifest as it is now. Every other session (no receipt, unverified, another bucket, a changed manifest, a
# name that is not a date) stays in the snapshot.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
fails=0
check() { local n="$1"; shift; if "$@"; then echo "ok   $n"; else echo "FAIL $n"; sed 's/^/     | /' "$T/out"; fails=$((fails+1)); fi; }
setup() {
  T=$(mktemp -d)
  export QD_TEST_PATHS=1 QD_ROOT="$T/srv" QD_RUN="$T/run" QD_PAGING="$T/paging" STUB_PAGES="$T/pages" \
    STUB_LOG="$T/log" STUB_STATE="$T/state" PATH="$HERE/stubs:$PATH"
  unset STUB_RESTIC_FAIL QD_MD_TAPE_BUCKET
  mkdir -p "$QD_ROOT/market-data/tape/receipts" "$QD_RUN/secrets/host" "$STUB_STATE"
  for f in restic_repository restic_password r2_backup_key_id r2_backup_secret; do echo x > "$QD_RUN/secrets/host/$f"; done
  printf 'QD_HC_PING_KEY=fake-ping-key-for-tests\n' > "$QD_PAGING"
  : > "$STUB_PAGES"; : > "$STUB_PAGES.argv"; : > "$STUB_LOG"
}
# session <date> [receipt: ok|unverified|otherbucket|stale|none]
session() {
  local s="$1" kind="${2:-ok}" tape="$QD_ROOT/market-data/tape" sha
  mkdir -p "$tape/$s"; echo "{\"session\":\"$s\"}" > "$tape/$s/manifest.json"; echo part > "$tape/$s/sip-0001.jsonl.gz"
  sha=$(sha256sum "$tape/$s/manifest.json" | awk '{print $1}')
  case "$kind" in
    ok)          printf '{"verified":true,"bucket":"qd-md-tape","manifest_sha256":"%s"}\n' "$sha" ;;
    unverified)  printf '{"verified":false,"bucket":"qd-md-tape","manifest_sha256":"%s"}\n' "$sha" ;;
    otherbucket) printf '{"verified":true,"bucket":"other","manifest_sha256":"%s"}\n' "$sha" ;;
    stale)       printf '{"verified":true,"bucket":"qd-md-tape","manifest_sha256":"%s"}\n' "0000" ;;
    garbage)     printf 'not json\n' ;;
    none)        return 0 ;;
  esac > "$tape/receipts/$s.json"
}
# shellcheck disable=SC2317,SC2329  # called through check
excluded() { local p; for p in "$@"; do sed -n '/^--- exclude-file$/,/^--- end$/p' "$STUB_LOG" | grep -qxF -- "$p" || return 1; done; }
# shellcheck disable=SC2317,SC2329  # called through check
kept() { local p; for p in "$@"; do excluded "$p" && return 1; done; return 0; }
backup() { "$HERE/../bin/qd-backup" >"$T/out" 2>&1; rc=$?; }

setup
session 2026-12-04 ok; session 2026-12-05 unverified; session 2026-12-07 otherbucket; session 2026-12-08 stale
session 2026-12-09 none; session 2026-12-10 garbage
mkdir -p "$QD_ROOT/market-data/tape/2026-12-11"   # today's session: unsealed, no manifest, no receipt
backup
tape="$QD_ROOT/market-data/tape"
check "exit 0" test "$rc" = 0
check "postgres data and infra .git are still left out" excluded "$QD_ROOT/postgres/data" "$QD_ROOT/infra/.git"
check "a session with a verified receipt for this bucket is left out" excluded "$tape/2026-12-04"
for s in 2026-12-05 2026-12-07 2026-12-08 2026-12-09 2026-12-10 2026-12-11; do
  check "session $s (no good receipt) stays in the snapshot" kept "$tape/$s"
done
check "the receipts folder stays in the snapshot" bash -c "! grep -q 'receipts' '$STUB_LOG'"
check "the snapshot is of the whole root, through the exclude file" grep -q "restic backup --quiet --host quantdesk-host --tag files --exclude-file .* $QD_ROOT\$" "$STUB_LOG"
check "the log counts the sessions left out" grep -q 'tape: 1 archived session(s) left out' "$T/out"
check "the database dump still runs" grep -q 'restic backup .*--tag pg --stdin' "$STUB_LOG"
check "one success ping" bash -c "grep -q 'qd-backup\"' '$STUB_PAGES' && ! grep -q '/fail' '$STUB_PAGES'"
check "the exclude file is removed at exit" bash -c "test -s '$STUB_LOG.exclude-path' && test ! -e \"\$(cat '$STUB_LOG.exclude-path')\""
rm -rf "$T"

setup; session 2026-12-04 ok; echo '{"session":"2026-12-04","dropped_rows":3}' > "$QD_ROOT/market-data/tape/2026-12-04/manifest.json"
session 2026-12-05 ok; rm "$QD_ROOT/market-data/tape/2026-12-05/manifest.json"
session 2026-12-07 none; echo '[true]' > "$QD_ROOT/market-data/tape/receipts/2026-12-07.json"
session 2026-12-08 ok; chmod 000 "$QD_ROOT/market-data/tape/2026-12-08/manifest.json"
session 2026-12-09 ok; backup
tape="$QD_ROOT/market-data/tape"
check "a manifest changed after its receipt: the session stays in" kept "$tape/2026-12-04"
check "a receipt whose manifest is gone: the session stays in" kept "$tape/2026-12-05"
check "a receipt that is not an object: the session stays in" kept "$tape/2026-12-07"
check "an unreadable manifest: the session stays in and the backup still succeeds" \
  bash -c "test $rc = 0 && ! grep -q '/fail' '$STUB_PAGES'"
if [[ "$(/usr/bin/id -u)" != 0 ]]; then   # root reads a mode-000 file: the case only exists for other users
  check "an unreadable manifest: the session stays in" kept "$tape/2026-12-08"
fi
check "...while a good session beside them is still left out" excluded "$tape/2026-12-09"
chmod 644 "$tape/2026-12-08/manifest.json"; rm -rf "$T"

check "the default tape bucket is the one compose gives market-data" \
  bash -c "grep -q '^tape_bucket=\"\${QD_MD_TAPE_BUCKET:-qd-md-tape}\"' '$HERE/../bin/qd-backup' && test \"\$(grep -c 'QD_MD_TAPE_BUCKET: qd-md-tape ' '$HERE/../compose/qd-market-data.yaml')\" -ge 1 && ! grep -E 'QD_MD_TAPE_BUCKET: ' '$HERE/../compose/qd-market-data.yaml' | grep -vq 'qd-md-tape '"
check "the tape root is the market-data data folder's tape (compose mounts /srv/quantdesk/market-data at /data)" \
  grep -q -- '- /srv/quantdesk/market-data:/data' "$HERE/../compose/qd-market-data.yaml"

setup; QD_MD_TAPE_BUCKET=other; export QD_MD_TAPE_BUCKET; session 2026-12-07 otherbucket; session 2026-12-04 ok; backup
check "the bucket comes from QD_MD_TAPE_BUCKET when set" excluded "$QD_ROOT/market-data/tape/2026-12-07"
check "...and a receipt for the default bucket then does not count" kept "$QD_ROOT/market-data/tape/2026-12-04"
rm -rf "$T"

setup; rm -rf "$QD_ROOT/market-data"; backup
check "no tape folder at all: exit 0, nothing extra left out" bash -c "test $rc = 0 && grep -q 'tape: 0 archived' '$T/out'"
rm -rf "$T"

setup; mkdir -p "$QD_ROOT/market-data/tape/receipts/x"; echo '{}' > "$QD_ROOT/market-data/tape/receipts/*.json"; backup
check "a receipt whose name is not a date is ignored" bash -c "test $rc = 0 && grep -q 'tape: 0 archived' '$T/out'"
rm -rf "$T"

setup; session 2026-12-04 ok; export STUB_RESTIC_FAIL=1; backup
check "a failed file snapshot: exit non-zero and a /fail ping" bash -c "test $rc != 0 && grep -q 'qd-backup/fail\"' '$STUB_PAGES'"
rm -rf "$T"
exit "$fails"
