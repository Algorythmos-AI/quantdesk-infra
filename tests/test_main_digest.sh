#!/usr/bin/env bash
# bin/qd-main-digest against the curl double's registry (tests/stubs/curl, $STUB_GHCR): stdout is the digest the
# app's `:main` tag names, alone, or nothing; the commit comes from a commit tag that names the same digest. Each case
# runs in a fresh temp QD_ROOT. The registry's tag list (GET /v2/<repo>/tags/list) is answered by a small wrapper in
# front of the shared double, from the tag files the shared double already reads.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
BIN="$HERE/../bin"
fails=0
M="sha256:$(printf 'b%.0s' {1..64})"    # the digest main names
N="sha256:$(printf 'c%.0s' {1..64})"    # another build
C1="$(printf '1%.0s' {1..40})"          # the release's merge commit
C2="$(printf '2%.0s' {1..40})"          # another commit

setup() {
  T=$(mktemp -d)
  export QD_TEST_PATHS=1 QD_ROOT="$T/srv" QD_RUN="$T/run" QD_PAGING="$T/etc/paging" STUB_PAGES="$T/pages" STUB_GHCR="$T/ghcr" \
         STUB_LOG="$T/docker.log" STUB_STATE="$T" PATH="$T/bin:$HERE/stubs:$PATH"
  unset STUB_GHCR_FAIL STUB_TAGS_FAIL
  mkdir -p "$QD_ROOT/releases" "$QD_RUN/secrets/host" "$T/etc" "$STUB_GHCR" "$T/bin"
  printf 'QD_TELEGRAM_BOT_TOKEN=4242:fake-token-for-tests-only_x\nQD_TELEGRAM_CHAT_ID=-1007\n' > "$QD_PAGING"
  printf 'ghcr-reader\n' > "$T/etc/ghcr-user"
  printf 'fake-ghcr-read-token-for-tests\n' > "$QD_RUN/secrets/host/ghcr_read_token"
  : > "$STUB_PAGES"; : > "$STUB_PAGES.argv"; : > "$STUB_PAGES.ghcr"
  cat > "$T/bin/curl" <<'SH'
#!/usr/bin/env bash
# The tag list, from $STUB_GHCR/tags/<repo>/*; everything else goes to the shared double with the same stdin.
cfg=$(cat)
url=$(printf '%s\n' "$cfg" | sed -n 's/^url = "\(.*\)"$/\1/p' | head -1)
if [[ "$url" == https://ghcr.io/v2/*/tags/list* ]]; then
  printf '%s\n' "$*" >> "$STUB_PAGES.argv"
  printf '%s\n' "${cfg//$'\n'/ }" >> "$STUB_PAGES.ghcr"
  [[ "${STUB_TAGS_FAIL:-}" == 1 ]] && exit 22
  repo="${url#https://ghcr.io/v2/}"; repo="${repo%/tags/list*}"
  tags=$(cd "$STUB_GHCR/tags/$repo" 2>/dev/null && ls | jq -R . | jq -sc .) || tags='[]'
  printf '{"name":"%s","tags":%s}' "$repo" "${tags:-[]}"
  exit 0
fi
printf '%s\n' "$cfg" | "$STUB_SHARED_CURL" "$@"
SH
  chmod +x "$T/bin/curl"
  export STUB_SHARED_CURL="$HERE/stubs/curl"
}
# run <args...>: stdout to $T/out, stderr to $T/err; echoes the exit status.
run() { "$BIN/qd-main-digest" "$@" >"$T/out" 2>"$T/err"; echo $?; }
check() {   # name condition...
  local name="$1"; shift
  if "$@"; then echo "ok   $name"; else echo "FAIL $name"; sed 's/^/     out | /' "$T/out"; sed 's/^/     err | /' "$T/err"; fails=$((fails+1)); fi
}
# tag <app> <tag> <digest>: the tag names the digest (a manifest file makes it resolvable).
tag() {
  local repo="algorythmos-ai/quantdesk-$1"
  mkdir -p "$STUB_GHCR/tags/$repo" "$STUB_GHCR/manifests"
  printf '%s\n' "$3" > "$STUB_GHCR/tags/$repo/$2"
  printf '{"mediaType":"application/vnd.oci.image.index.v1+json","manifests":[]}\n' > "$STUB_GHCR/manifests/$3"
}

# Misuse is refused before the registry is asked.
setup; rc=$(run)
check "no app: exit 2, nothing on stdout, usage names the apps" bash -c "test $rc = 2 && ! test -s '$T/out' && grep -q 'usage: sudo qd-main-digest <app>' '$T/err' && grep -q market-data '$T/err'"
setup; rc=$(run nosuchapp)
check "an unknown app: exit 2, nothing on stdout" bash -c "test $rc = 2 && ! test -s '$T/out' && grep -q 'unknown app' '$T/err'"
check "an unknown app: the registry is never asked" bash -c "! test -s '$STUB_PAGES.ghcr'"
setup; rc=$(run 'api;id')
check "an app name with shell characters: exit 2, nothing on stdout" bash -c "test $rc = 2 && ! test -s '$T/out'"
setup; rc=$(run api console)
check "two apps: exit 2, nothing on stdout" bash -c "test $rc = 2 && ! test -s '$T/out'"

# Nothing to print: non-zero, stdout empty, the reason on stderr.
setup; tag api main "$M"; export STUB_GHCR_FAIL=1; rc=$(run api)
check "the registry answers 500: exit 1, no digest on stdout" bash -c "test $rc = 1 && ! test -s '$T/out' && grep -q 'registry' '$T/err'"
unset STUB_GHCR_FAIL
setup; tag api main "$M"; rm -f "$QD_RUN/secrets/host/ghcr_read_token"; rc=$(run api)
check "no GHCR read token: exit 1, no digest on stdout" bash -c "test $rc = 1 && ! test -s '$T/out'"
setup; tag api main "$M"; rm -f "$T/etc/ghcr-user"; rc=$(run api)
check "no GHCR user file: exit 1, no digest on stdout" bash -c "test $rc = 1 && ! test -s '$T/out'"
setup; tag api integration "$N"; rc=$(run api)
check "no :main tag (no release yet): exit 1, no digest, says so" bash -c "test $rc = 1 && ! test -s '$T/out' && grep -q 'no release' '$T/err'"

# Found: stdout is the digest alone, one line, fit for `sudo qd-deploy <app> "$(sudo qd-main-digest <app>)"`.
setup; tag api main "$M"; tag api "sha-$C2" "$N"; tag api "sha-$C1" "$M"; tag api integration "$N"; rc=$(run api)
check "found: exit 0" test "$rc" = 0
check "found: stdout is exactly the digest and a newline" bash -c "test \"\$(cat '$T/out')\" = '$M' && test \$(wc -l < '$T/out') -eq 1"
check "found: the digest is the :main tag's" grep -q 'manifests/main' "$STUB_PAGES.ghcr"
check "found: stderr names the commit whose tag names the same digest" grep -q "commit $C1 (tag sha-$C1 names the same digest)" "$T/err"
check "found: the other commit is not named" bash -c "! grep -q '$C2' '$T/err'"
check "found: stderr shows the qd-deploy line" grep -q "sudo qd-deploy api $M" "$T/err"
check "found: the GHCR token and the bearer never reach a command line" \
  bash -c "! grep -qE 'fake-ghcr-read|stub-bearer|ghcr-reader' '$STUB_PAGES.argv'"
check "found: the GHCR token goes to curl on stdin" grep -q 'user = "ghcr-reader:fake-ghcr-read-token-for-tests"' "$STUB_PAGES.ghcr"
check "found: the tag list is read with the bearer on stdin" grep -q 'Authorization: Bearer stub-bearer-token-for-tests.*tags/list' "$STUB_PAGES.ghcr"
check "found: only commit-shaped tags are compared (main and integration are not asked again)" \
  bash -c "test \$(grep -c 'manifests/main' '$STUB_PAGES.ghcr') -eq 1 && ! grep -q 'manifests/integration' '$STUB_PAGES.ghcr'"

# options-clone and research tag a build by the bare commit.
setup; tag options-clone main "$M"; tag options-clone "$C1" "$M"; rc=$(run options-clone)
check "a bare commit tag (options-clone): the commit is named" \
  bash -c "test $rc = 0 && test \"\$(cat '$T/out')\" = '$M' && grep -q 'commit $C1 (tag $C1 names the same digest)' '$T/err'"

# The commit is extra: when it cannot be found, the digest is still printed and the exit is 0.
setup; tag api main "$M"; tag api "sha-$C2" "$N"; rc=$(run api)
check "no commit tag names the digest: exit 0, digest printed, commit not known" \
  bash -c "test $rc = 0 && test \"\$(cat '$T/out')\" = '$M' && grep -q 'commit not known' '$T/err'"
setup; tag api main "$M"; tag api "sha-$C1" "$M"; export STUB_TAGS_FAIL=1; rc=$(run api)
check "the tag list cannot be read: exit 0, digest printed, commit not known" \
  bash -c "test $rc = 0 && test \"\$(cat '$T/out')\" = '$M' && grep -q 'commit not known' '$T/err'"
unset STUB_TAGS_FAIL

exit "$fails"
