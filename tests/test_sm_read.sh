#!/usr/bin/env bash
# secrets/qd-sm-read against a curl double for the metadata server and Secret Manager's
# `versions/latest:access`. Runs anywhere (no root): the double answers by the secret name in the url.
#   * `latest` is the most recently CREATED version (Secret Manager's REST reference), so a newest version that is
#     disabled or destroyed is not skipped: access answers HTTP 400 with error.status FAILED_PRECONDITION and a
#     message naming the state (google.rpc.Code FAILED_PRECONDITION maps to 400). That is MISSING.
#   * No version at all: 404, MISSING. Every other answer, any other 400 included: ERROR.
# The values below are test strings, not credentials.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
fails=0
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT
mkdir -p "$T/bin"
cat > "$T/bin/curl" <<'SH'
#!/usr/bin/env bash
# The metadata server: a project id and a token. Secret Manager: the answer for the secret named in the url.
out=""; url="${*: -1}"; header_on_stdin=false
while (( $# )); do case "$1" in -o) out="$2"; shift 2 ;; -H) [[ "$2" == @- ]] && header_on_stdin=true; shift 2 ;; *) shift ;; esac; done
$header_on_stdin && cat >/dev/null   # the bearer header, read as curl reads it
case "$url" in
  */project/project-id) printf 'qd-test-project'; exit 0 ;;
  */service-accounts/default/token) printf '{"access_token":"test-token-not-real"}'; exit 0 ;;
esac
name="${url#*/secrets/}"; name="${name%%/versions/*}"
fp() { printf '{"error":{"code":400,"message":"Secret Version [projects/1/secrets/%s/versions/%s] is in %s state.","status":"FAILED_PRECONDITION"}}' "$name" "$1" "$2"; }
case "$name" in
  qd-test-ok)        body='{"name":"x","payload":{"data":"dGVzdA=="}}'; code=200 ;;
  qd-test-none)      body='{"error":{"code":404,"message":"Secret [projects/1/secrets/qd-test-none] not found or has no versions.","status":"NOT_FOUND"}}'; code=404 ;;
  qd-test-disabled)  body=$(fp 3 DISABLED); code=400 ;;
  qd-test-destroyed) body=$(fp 2 DESTROYED); code=400 ;;
  qd-test-bad400)    body='{"error":{"code":400,"message":"Invalid resource field value in the request.","status":"INVALID_ARGUMENT"}}'; code=400 ;;
  qd-test-fp-other)  body='{"error":{"code":400,"message":"Precondition check failed.","status":"FAILED_PRECONDITION"}}'; code=400 ;;
  qd-test-fp-text)   body='The version is in DISABLED state.'; code=400 ;;
  qd-test-denied)    body='{"error":{"code":403,"message":"Permission denied","status":"PERMISSION_DENIED"}}'; code=403 ;;
  qd-test-5xx)       body='{"error":{"code":503,"message":"The service is currently unavailable.","status":"UNAVAILABLE"}}'; code=503 ;;
  *) body='{}'; code=500 ;;
esac
[[ -n "$out" ]] && printf '%s' "$body" > "$out"
printf '%s' "$code"
SH
chmod +x "$T/bin/curl"

answers=$(printf '%s\n' qd-test-ok qd-test-none qd-test-disabled qd-test-destroyed qd-test-bad400 qd-test-fp-other \
  qd-test-fp-text qd-test-denied qd-test-5xx | PATH="$T/bin:$PATH" "$HERE/../secrets/qd-sm-read" 2>"$T/err"); rc=$?
check() { local n="$1"; shift; if "$@"; then echo "ok   $n"; else echo "FAIL $n"; printf '%s\n' "$answers" | sed 's/^/     | /'; fails=$((fails+1)); fi; }
# shellcheck disable=SC2317,SC2329  # called through check
line() { printf '%s\n' "$answers" | grep -x "$1" >/dev/null; }

check "exit 0 with one line per name" bash -c "test $rc = 0 && test \$(printf '%s\n' \"\$0\" | wc -l) -eq 9" "$answers"
check "200: OK and the payload" line "qd-test-ok OK dGVzdA=="
check "404 (no version yet): MISSING" line "qd-test-none MISSING"
check "400 FAILED_PRECONDITION, newest version DISABLED: MISSING" line "qd-test-disabled MISSING"
check "400 FAILED_PRECONDITION, newest version DESTROYED: MISSING" line "qd-test-destroyed MISSING"
check "a generic 400 (INVALID_ARGUMENT): ERROR" line "qd-test-bad400 ERROR"
check "400 FAILED_PRECONDITION naming no version state: ERROR" line "qd-test-fp-other ERROR"
check "400 whose body is not Secret Manager's JSON: ERROR" line "qd-test-fp-text ERROR"
check "403: ERROR" line "qd-test-denied ERROR"
check "503: ERROR" line "qd-test-5xx ERROR"
check "no token and no value on stdout or stderr" bash -c "! grep -q 'test-token-not-real' '$T/err' && ! printf '%s' \"\$0\" | grep -q 'test-token-not-real\|^test$'" "$answers"
exit "$fails"
