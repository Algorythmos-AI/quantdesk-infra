# shellcheck shell=bash disable=SC2034  # variables here are read by the helpers that source this file
# Shared by the qd-* host helpers (sourced, never run). Paths, the app table, the session gate and paging.
# The ideas (one gate, one lock, a page with fixed words) come from trading-lab-research@96b66c09 deploy/oci/bin;
# no code is copied.
#
# Paths are fixed on the host. QD_ROOT, QD_INFRA, QD_RUN and QD_PAGING may be set to other directories (the tests
# point them at a temp dir); they change where files are, never what the helpers do.

QD_ROOT="${QD_ROOT:-/srv/quantdesk}"
QD_INFRA="${QD_INFRA:-$QD_ROOT/infra}"
QD_RUN="${QD_RUN:-/run/quantdesk}"
QD_PAGING="${QD_PAGING:-/etc/quantdesk/paging}"
QD_RELEASES="$QD_ROOT/releases"
QD_DEPLOY_LOG="$QD_ROOT/deploy"
QD_ARMED="$QD_ROOT/execution/armed"          # written by execution while a session is armed (docs/architecture.md)
QD_REGISTRY="ghcr.io/algorythmos-ai"
QD_HEALTH_WAIT_S="${QD_HEALTH_WAIT_S:-180}"
QD_DISK_MIN_GB=15                            # qd-disk-check pages under this much free space on the disk of QD_ROOT

# app | compose project | service started by `up` ("-" = jobs only) | image repository | gate:
#   yes = refused in session (Mon-Fri 09:00-16:30 NY); job = refused while one of its job containers runs; no
QD_APPS="
api|qd-platform|api|quantdesk-api|no
console|qd-platform|console|quantdesk-console|no
execution|qd-execution|execution|quantdesk-execution|yes
market-data|qd-market-data|market-data|quantdesk-market-data|yes
gap-hunter|qd-gap-hunter|-|quantdesk-gap-hunter|job
options-clone|qd-options-clone|-|quantdesk-options-clone|job
research|qd-research|-|quantdesk-research|no
"

qd_die() { echo "${QD_PROG:-qd}: $*" >&2; exit 2; }
qd_log() { echo "${QD_PROG:-qd}: $*" >&2; }

# qd_app_field <app> <1..5>: prints the field, or fails for an unknown app.
qd_app_field() {
  local line
  line=$(printf '%s\n' "$QD_APPS" | grep -E "^$1\|" || true)
  [[ -n "$line" ]] || return 1
  printf '%s\n' "$line" | cut -d'|' -f"$2"
}

qd_app_names() { printf '%s\n' "$QD_APPS" | sed -n 's/^\([a-z-]*\)|.*/\1/p'; }

qd_valid_app() { [[ "$1" =~ ^[a-z][a-z-]{1,30}$ ]] && qd_app_field "$1" 1 >/dev/null; }

qd_valid_digest() { [[ "$1" =~ ^sha256:[0-9a-f]{64}$ ]]; }

# The variable that holds an app's image reference in releases/<app>.env, e.g. QD_IMAGE_MARKET_DATA.
qd_image_var() { local u; u=$(printf '%s' "$1" | tr 'a-z-' 'A-Z_'); printf 'QD_IMAGE_%s\n' "$u"; }

qd_compose_file() { printf '%s/compose/%s.yaml\n' "$QD_INFRA" "$1"; }

# Every existing release env of a project, as --env-file arguments (qd-platform has two apps).
qd_env_args() {
  local project="$1" app
  for app in $(qd_app_names); do
    [[ "$(qd_app_field "$app" 2)" == "$project" ]] || continue
    [[ -f "$QD_RELEASES/$app.env" ]] && printf -- '--env-file\n%s\n' "$QD_RELEASES/$app.env"
  done
  return 0
}

qd_compose() {   # qd_compose <project> <compose args...>
  local project="$1"; shift
  local -a envs=()
  local a
  while IFS= read -r a; do envs+=("$a"); done < <(qd_env_args "$project")
  docker compose -p "$project" -f "$(qd_compose_file "$project")" ${envs[@]+"${envs[@]}"} "$@"
}

# The session gate: Mon..Fri 09:00-16:30 America/New_York. Holidays are treated as sessions (the host does not
# hold the calendar; the cautious side). Fails CLOSED: if the time cannot be read, we say "in session".
qd_in_session() {
  local now dow hm
  now=$(TZ=America/New_York date '+%u %H%M' 2>/dev/null) || return 0
  [[ "$now" =~ ^([1-7])\ ([0-2][0-9][0-5][0-9])$ ]] || return 0
  dow="${BASH_REMATCH[1]}"; hm="${BASH_REMATCH[2]}"
  (( dow >= 6 )) && return 1
  (( 10#$hm >= 900 && 10#$hm < 1630 )) && return 0
  return 1
}

qd_now_utc() { date -u '+%Y-%m-%dT%H:%M:%SZ'; }

# Free and total space, in KiB, of the filesystem that holds QD_ROOT (journals, the tape, postgres): "<free> <total>".
# Prints nothing and fails when df cannot be read or answers anything but two numbers.
qd_disk_kb() {
  local out
  out=$(df -Pk "$QD_ROOT" 2>/dev/null | awk 'NR == 2 && $2 ~ /^[0-9]+$/ && $4 ~ /^[0-9]+$/ {print $4, $2}') || return 1
  [[ "$out" =~ ^[0-9]+\ [0-9]+$ ]] || return 1
  printf '%s\n' "$out"
}

# KiB as GB with one decimal (1 GB = 1024 * 1024 KiB), for a screen.
qd_kb_as_gb() { awk -v k="$1" 'BEGIN {printf "%.1f", k / 1048576}'; }

# qd_page <title> <body> [priority]. Pages the owner's Telegram chat through the bot (docs/runbooks/telegram-paging.md).
# Fixed words only: a page leaves the host (Telegram keeps it and shows it on a locked phone), so it never carries a
# symbol, price, account number or host name. The bot token and chat id go to curl on stdin (-K -), never on a
# command line. Plain text; priority 5 URGENT, 4 ALERT, 3 NOTICE, 1-2 INFO and silent. At most 5 seconds; never
# fails its caller.
qd_page() {
  local title="$1" body="$2" prio="${3:-4}" token="" chat="" label silent=false out=""
  if [[ -r "$QD_PAGING" ]]; then
    token=$(sed -n 's/^QD_TELEGRAM_BOT_TOKEN=//p' "$QD_PAGING" | head -1)
    chat=$(sed -n 's/^QD_TELEGRAM_CHAT_ID=//p' "$QD_PAGING" | head -1)
  fi
  if [[ ! "$token" =~ ^[0-9]{1,20}:[A-Za-z0-9_-]{20,128}$ || ! "$chat" =~ ^-?[0-9]{1,20}$ ]]; then
    qd_log "no usable Telegram bot token and chat id configured; page not sent: $title"
    return 0
  fi
  case "$prio" in 5) label=URGENT ;; 4) label=ALERT ;; 3) label=NOTICE ;; *) label=INFO; silent=true ;; esac
  out=$(printf 'url = "https://api.telegram.org/bot%s/sendMessage"\ndata-urlencode = "chat_id=%s"\n' "$token" "$chat" \
    | curl -fsS --max-time 5 -K - --data-urlencode "text=QuantDesk $label: $title"$'\n'"$body" \
        --data-urlencode "disable_notification=$silent" 2>/dev/null) || out=""
  [[ "$out" == *'"ok":true'* ]] || qd_log "Telegram unreachable or refused; page not sent: $title"
  return 0
}

# qd_hc <slug> [fail|start]: healthchecks.io dead-man ping (monitoring/healthchecks.md). The ping key goes to curl
# on stdin. Never blocks (5 s) and never fails its caller.
qd_hc() {
  local slug="$1" kind="${2:-}" key=""
  [[ -r "$QD_PAGING" ]] && key=$(sed -n 's/^QD_HC_PING_KEY=//p' "$QD_PAGING" | head -1)
  [[ "$key" =~ ^[A-Za-z0-9_-]{8,64}$ ]] || return 0
  printf 'url = "https://hc-ping.com/%s/%s%s"\n' "$key" "$slug" "${kind:+/$kind}" \
    | curl -fsS --max-time 5 -K - -d "exit ${kind:-ok}" >/dev/null 2>&1 || true
  return 0
}

# ---- deploy helpers (qd-deploy, qd-rollback) ---------------------------------------------------------------------

# The image reference an app's release file names now, or nothing.
qd_current_ref() {
  local f="$QD_RELEASES/$1.env" var
  var=$(qd_image_var "$1")
  [[ -r "$f" ]] && sed -n "s/^$var=//p" "$f" | head -1
  return 0
}

qd_previous_ref() {
  local f="$QD_RELEASES/$1.env.previous" var
  var=$(qd_image_var "$1")
  [[ -r "$f" ]] && sed -n "s/^$var=//p" "$f" | head -1
  return 0
}

# Write releases/<app>.env atomically; the file it replaces becomes releases/<app>.env.previous.
qd_write_release() {
  local app="$1" ref="$2" var tmp
  var=$(qd_image_var "$app")
  install -d -m 0755 "$QD_RELEASES"
  tmp=$(mktemp "$QD_RELEASES/.$app.env.XXXXXX")
  printf '%s=%s\n' "$var" "$ref" > "$tmp"
  chmod 0644 "$tmp"
  # Keep the pair as it was, so a failed switch can put back exactly both files (qd_restore_release).
  rm -f "$QD_RELEASES/.$app.env.stash" "$QD_RELEASES/.$app.env.previous.stash"
  [[ -f "$QD_RELEASES/$app.env" ]] && cp -p "$QD_RELEASES/$app.env" "$QD_RELEASES/.$app.env.stash"
  [[ -f "$QD_RELEASES/$app.env.previous" ]] && cp -p "$QD_RELEASES/$app.env.previous" "$QD_RELEASES/.$app.env.previous.stash"
  [[ -f "$QD_RELEASES/$app.env" ]] && cp -p "$QD_RELEASES/$app.env" "$QD_RELEASES/$app.env.previous"
  mv -f "$tmp" "$QD_RELEASES/$app.env"
}

# Put back exactly the two files as they were before the last qd_write_release.
qd_restore_release() {
  local app="$1" r="$QD_RELEASES"
  if [[ -f "$r/.$app.env.stash" ]]; then mv -f "$r/.$app.env.stash" "$r/$app.env"; else rm -f "$r/$app.env"; fi
  if [[ -f "$r/.$app.env.previous.stash" ]]; then mv -f "$r/.$app.env.previous.stash" "$r/$app.env.previous"; else rm -f "$r/$app.env.previous"; fi
}

# The switch held: drop the stash.
qd_release_commit() { rm -f "$QD_RELEASES/.$1.env.stash" "$QD_RELEASES/.$1.env.previous.stash"; }

# Start the app's service on whatever its release file names and wait for its healthcheck. 0 = healthy and
# running the expected image.
qd_apply() {
  local app="$1" ref="$2" project service cid running
  project=$(qd_app_field "$app" 2); service=$(qd_app_field "$app" 3)
  if [[ "$service" == "-" ]]; then
    qd_compose "$project" config -q
    return
  fi
  qd_compose "$project" up -d --no-deps --wait --wait-timeout "$QD_HEALTH_WAIT_S" "$service" || return 1
  cid=$(qd_compose "$project" ps -q "$service" | head -1)
  [[ -n "$cid" ]] || return 1
  running=$(docker inspect --format '{{.Config.Image}}' "$cid") || return 1
  [[ "$running" == "$ref" ]] || { qd_log "$app runs $running, expected $ref"; return 1; }
}

qd_stop_service() {
  local app="$1" project service
  project=$(qd_app_field "$app" 2); service=$(qd_app_field "$app" 3)
  [[ "$service" == "-" ]] && return 0
  qd_compose "$project" stop "$service" || true
}

# qd_record <app> <action> <result> <from> <to>: one JSON file per event plus one line in deploys.jsonl.
qd_record() {
  local app="$1" action="$2" result="$3" from="$4" to="$5" ts line
  ts=$(qd_now_utc)
  install -d -m 0755 "$QD_DEPLOY_LOG"
  line=$(jq -cn --arg ts "$ts" --arg app "$app" --arg action "$action" --arg result "$result" \
    --arg from "$from" --arg to "$to" --arg by "${SUDO_USER:-root}" \
    '{ts:$ts, app:$app, action:$action, result:$result, from:$from, to:$to, by:$by}')
  printf '%s\n' "$line" > "$QD_DEPLOY_LOG/${ts//:/}-$app-$action.json"
  printf '%s\n' "$line" >> "$QD_DEPLOY_LOG/deploys.jsonl"
}

# The gates every deploy and rollback passes. Prints why and fails when closed.
qd_gate() {
  local app="$1" gated
  if [[ -e "$QD_ARMED" ]]; then
    qd_log "refused: trading is armed ($QD_ARMED exists). Disarm first; nothing is deployed while armed."
    return 1
  fi
  gated=$(qd_app_field "$app" 5)
  if [[ "$gated" == yes ]] && qd_in_session; then
    qd_log "refused: $app is not deployed in session (Mon-Fri 09:00-16:30 America/New_York)."
    return 1
  fi
  if [[ "$gated" == job ]]; then
    # Jobs-only engines: the new image takes effect at the next job. Refused while one runs (its container is named
    # qd-<app>-<job> by qd-job), and fail closed if Docker cannot be asked.
    local running
    running=$(docker ps -q --filter "name=^qd-$app-" 2>/dev/null) || { qd_log "refused: cannot list running jobs"; return 1; }
    if [[ -n "$running" ]]; then
      qd_log "refused: a $app job is running (sudo qd-status); deploy after it ends."
      return 1
    fi
  fi
}

# Take the host-wide deploy lock on fd 9; fails if another deploy holds it.
qd_lock() {
  install -d -m 0755 "$QD_RUN"
  exec 9>"$QD_RUN/deploy.lock"
  flock -n 9 || { qd_log "refused: another deploy or rollback is running"; return 1; }
}

# ---- restic (qd-backup, qd-restore-test) --------------------------------------------------------------------------
# restic reads the repository and password from files; the R2 key goes into this process's environment only.
qd_restic_env() {
  local s="$QD_RUN/secrets/host"
  export RESTIC_REPOSITORY_FILE="$s/restic_repository"
  export RESTIC_PASSWORD_FILE="$s/restic_password"
  AWS_ACCESS_KEY_ID=$(cat "$s/r2_backup_key_id")
  AWS_SECRET_ACCESS_KEY=$(cat "$s/r2_backup_secret")
  export AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY
  export AWS_DEFAULT_REGION=auto RESTIC_CACHE_DIR=/var/cache/restic
}
