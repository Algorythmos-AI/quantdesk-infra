#!/usr/bin/env bash
# bin/qd-deploy-notify against the curl double's registry (tests/stubs/curl, $STUB_GHCR): the notice goes out only
# when main's image was built after the one the host runs; no release, an older release, the same digest, or a
# registry that cannot answer are silent and exit 0. Each case runs in a fresh temp QD_ROOT.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
BIN="$HERE/../bin"
fails=0
A="sha256:$(printf 'a%.0s' {1..64})"    # the digest the host runs
M="sha256:$(printf 'b%.0s' {1..64})"    # the digest main names
N="sha256:$(printf 'c%.0s' {1..64})"
REG=ghcr.io/algorythmos-ai

setup() {
  T=$(mktemp -d)
  export QD_TEST_PATHS=1 QD_ROOT="$T/srv" QD_RUN="$T/run" QD_PAGING="$T/etc/paging" STUB_PAGES="$T/pages" STUB_GHCR="$T/ghcr" \
         STUB_LOG="$T/docker.log" STUB_STATE="$T" PATH="$HERE/stubs:$PATH"
  unset STUB_GHCR_FAIL
  mkdir -p "$QD_ROOT/releases" "$QD_RUN/secrets/host" "$T/etc" "$STUB_GHCR"
  printf 'QD_TELEGRAM_BOT_TOKEN=4242:fake-token-for-tests-only_x\nQD_TELEGRAM_CHAT_ID=-1007\n' > "$QD_PAGING"
  printf 'ghcr-reader\n' > "$T/etc/ghcr-user"
  printf 'fake-ghcr-read-token-for-tests\n' > "$QD_RUN/secrets/host/ghcr_read_token"
  : > "$STUB_PAGES"; : > "$STUB_PAGES.argv"; : > "$STUB_PAGES.ghcr"
}
run() { "$@" >"$T/out" 2>&1; echo $?; }
check() {   # name condition...
  local name="$1"; shift
  if "$@"; then echo "ok   $name"; else echo "FAIL $name"; sed 's/^/     | /' "$T/out"; fails=$((fails+1)); fi
}
hexof() { printf '%s' "$1" | shasum -a 256 | cut -c1-64; }
# image <app> <tag|-> <index digest> <created>: an OCI index (attestation manifest first, then linux/amd64) whose
# config carries the build time; `-` registers no tag (a digest the host runs that no tag names any more).
image() {
  local repo="algorythmos-ai/quantdesk-$1" tag="$2" d="$3" created="$4" plat att cfg
  plat="sha256:$(hexof "$d plat")"; att="sha256:$(hexof "$d att")"; cfg="sha256:$(hexof "$d cfg")"
  mkdir -p "$STUB_GHCR/tags/$repo" "$STUB_GHCR/manifests" "$STUB_GHCR/blobs"
  [[ "$tag" == - ]] || printf '%s\n' "$d" > "$STUB_GHCR/tags/$repo/$tag"
  printf '{"mediaType":"application/vnd.oci.image.index.v1+json","manifests":[{"digest":"%s","platform":{"architecture":"unknown","os":"unknown"},"annotations":{"vnd.docker.reference.type":"attestation-manifest"}},{"digest":"%s","platform":{"architecture":"amd64","os":"linux"}}]}\n' \
    "$att" "$plat" > "$STUB_GHCR/manifests/$d"
  printf '{"config":{"digest":"%s"},"layers":[]}\n' "$cfg" > "$STUB_GHCR/manifests/$plat"
  printf '{"created":"%s","architecture":"amd64","os":"linux"}\n' "$created" > "$STUB_GHCR/blobs/$cfg"
}
# bare_image <app> <tag> <digest> <created>: a single manifest, no index.
bare_image() {
  local repo="algorythmos-ai/quantdesk-$1" cfg
  cfg="sha256:$(hexof "$3 cfg")"
  mkdir -p "$STUB_GHCR/tags/$repo" "$STUB_GHCR/manifests" "$STUB_GHCR/blobs"
  printf '%s\n' "$3" > "$STUB_GHCR/tags/$repo/$2"
  printf '{"config":{"digest":"%s"},"layers":[]}\n' "$cfg" > "$STUB_GHCR/manifests/$3"
  printf '{"created":"%s"}\n' "$4" > "$STUB_GHCR/blobs/$cfg"
}
host_runs() { printf 'QD_IMAGE_%s=%s/quantdesk-%s@%s\n' "$(printf '%s' "$1" | tr 'a-z-' 'A-Z_')" "$REG" "$1" "$2" > "$QD_ROOT/releases/$1.env"; }

setup; rm -f "$QD_RUN/secrets/host/ghcr_read_token"; rc=$(run "$BIN/qd-deploy-notify")
check "no GHCR read token: exit 1, nothing asked, no page" test "$rc" = 1 -a ! -s "$STUB_PAGES.argv" -a ! -s "$STUB_PAGES"

setup; rm -f "$T/etc/ghcr-user"; rc=$(run "$BIN/qd-deploy-notify")
check "no GHCR user file (next to the paging file): exit 1" test "$rc" = 1
setup; printf '\n' > "$T/etc/ghcr-user"; rc=$(run "$BIN/qd-deploy-notify")
check "a GHCR user file with no name in it: exit 1, nothing checked" bash -c "test $rc = 1 && grep -q 'nothing checked' '$T/out'"

setup; image api main "$M" 2026-12-08T22:00:00Z; rc=$(run "$BIN/qd-deploy-notify")
check "nothing deployed on the host: exit 0, the registry is never asked, no page" test "$rc" = 0 -a ! -s "$STUB_PAGES.argv" -a ! -s "$STUB_PAGES"

# State 1: no release yet. The host runs an integration build; there is no :main tag.
setup; host_runs api "$A"; image api integration "$A" 2026-12-05T23:20:00.123456789Z; rc=$(run "$BIN/qd-deploy-notify")
check "no release yet (no :main tag): exit 0 and no page" test "$rc" = 0 -a ! -s "$STUB_PAGES"
check "no release yet: says so in the log" grep -q "api: no release yet" "$T/out"
check "no release yet: the :main tag was asked for" grep -q 'manifests/main' "$STUB_PAGES.ghcr"
check "no release yet: nothing else was fetched (one token, one HEAD)" test "$(wc -l < "$STUB_PAGES.ghcr" | tr -d ' ')" = 2
check "the GHCR token and the bearer never reach a command line" \
  bash -c "! grep -qE 'fake-ghcr-read|stub-bearer|ghcr-reader' '$STUB_PAGES.argv'"
check "the GHCR token goes to curl on stdin" grep -q 'user = "ghcr-reader:fake-ghcr-read-token-for-tests"' "$STUB_PAGES.ghcr"

# The host runs main's digest.
setup; host_runs api "$M"; image api main "$M" 2026-12-08T22:00:00Z; image api integration "$N" 2026-12-09T22:00:00Z
rc=$(run "$BIN/qd-deploy-notify")
check "the host runs the release: exit 0, no page, nothing logged for api" bash -c "test $rc = 0 && ! test -s '$STUB_PAGES' && ! grep -q 'api:' '$T/out'"

# State 2: release older than the host. main was built Monday; the host runs an integration build from Tuesday.
setup; host_runs api "$A"; image api main "$M" 2026-12-07T22:00:00Z; image api integration "$A" 2026-12-08T22:00:00Z
rc=$(run "$BIN/qd-deploy-notify")
check "release older than the host: exit 0 and no page" test "$rc" = 0 -a ! -s "$STUB_PAGES"
check "release older than the host: logged as a later (integration) build" grep -q "api: the host runs an image built after the release" "$T/out"

# Still state 2 when the host's build is no longer any tag's tip (integration moved on).
setup; host_runs api "$A"; image api main "$M" 2026-12-07T22:00:00Z; image api - "$A" 2026-12-08T22:00:00Z; image api integration "$N" 2026-12-09T22:00:00Z
rc=$(run "$BIN/qd-deploy-notify")
check "release older than an untagged host build: still silent" test "$rc" = 0 -a ! -s "$STUB_PAGES"

# State 3: release newer than the host. The host runs Monday's integration build; main was built Tuesday.
setup; host_runs api "$A"; image api main "$M" 2026-12-08T22:00:00Z; image api integration "$A" 2026-12-07T22:00:00Z
rc=$(run "$BIN/qd-deploy-notify")
check "release newer than the host: exit 0 and one page" bash -c "test $rc = 0 && test \$(wc -l < '$STUB_PAGES') -eq 1"
check "release newer: the page is a silent INFO" grep -q "^QuantDesk INFO: release ready | .* silent=true$" "$STUB_PAGES"
check "release newer: the page names the qd-deploy command with main's digest" grep -q "sudo qd-deploy api $M" "$STUB_PAGES"
check "release newer: the page does not name the digest the host runs" bash -c "! grep -q '$A' '$STUB_PAGES'"
check "release newer: the page carries no host name" bash -c "! grep -q 'quantdesk-host' '$STUB_PAGES'"
check "release newer: the GHCR token and the bearer never reach a command line" \
  bash -c "! grep -qE 'fake-ghcr-read|stub-bearer|ghcr-reader' '$STUB_PAGES.argv'"
check "release newer: the bearer goes to curl on stdin" grep -q 'header = "Authorization: Bearer stub-bearer-token-for-tests"' "$STUB_PAGES.ghcr"
check "release newer: the platform manifest is read, never the attestation manifest" \
  bash -c "grep -q 'manifests/sha256:$(hexof "$M plat")' '$STUB_PAGES.ghcr' && ! grep -q '$(hexof "$M att")' '$STUB_PAGES.ghcr'"
check "release newer: the build time comes from the config blob" grep -q "blobs/sha256:$(hexof "$M cfg")" "$STUB_PAGES.ghcr"

# Two apps: only the one with a newer release is named.
setup; host_runs api "$A"; image api main "$M" 2026-12-08T22:00:00Z; image api integration "$A" 2026-12-07T22:00:00Z
host_runs console "$N"; image console main "$N" 2026-12-08T22:00:00Z
rc=$(run "$BIN/qd-deploy-notify")
check "two apps, one release waiting: one page naming api only" bash -c "test \$(wc -l < '$STUB_PAGES') -eq 1 && grep -q 'qd-deploy api' '$STUB_PAGES' && ! grep -q console '$STUB_PAGES'"

# A bare manifest (no index) is ordered the same way.
setup; host_runs api "$A"; bare_image api main "$M" 2026-12-08T22:00:00Z; bare_image api integration "$A" 2026-12-07T22:00:00Z
rc=$(run "$BIN/qd-deploy-notify")
check "bare manifests: release newer than the host pages" bash -c "test $rc = 0 && grep -q 'sudo qd-deploy api $M' '$STUB_PAGES'"

# What the registry cannot answer is skipped, logged, and never a page or a failure exit.
setup; host_runs api "$A"; image api main "$M" 2026-12-08T22:00:00Z; image api integration "$A" 2026-12-08T22:00:00Z
rc=$(run "$BIN/qd-deploy-notify")
check "same build time: skipped, exit 0, no page" bash -c "test $rc = 0 && ! test -s '$STUB_PAGES' && grep -q 'cannot order' '$T/out'"

setup; host_runs api "$A"; image api main "$M" 2026-12-08T22:00:00Z; image api integration "$A" 2026-12-07T22:00:00Z
rm -f "$STUB_GHCR/blobs/sha256:$(hexof "$A cfg")"; rc=$(run "$BIN/qd-deploy-notify")
check "the running image's build time is unreadable: skipped, exit 0, no page" bash -c "test $rc = 0 && ! test -s '$STUB_PAGES' && grep -q unreadable '$T/out'"

setup; host_runs api "$A"; image api main "$M" 2026-12-08T22:00:00Z; export STUB_GHCR_FAIL=1; rc=$(run "$BIN/qd-deploy-notify")
check "the registry answers 500: skipped, exit 0, no page" bash -c "test $rc = 0 && ! test -s '$STUB_PAGES' && grep -q 'did not answer' '$T/out'"
unset STUB_GHCR_FAIL

exit "$fails"
