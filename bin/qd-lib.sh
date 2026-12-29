# shellcheck shell=bash disable=SC2034  # variables here are read by the helpers that source this file
# Shared by the qd-* host helpers (sourced, never run). Paths, the app table, the deploy window and paging.
# The ideas (one gate, one lock, a page with fixed words) come from trading-lab-research@96b66c09 deploy/oci/bin;
# no code is copied.
#
# Paths are fixed on the host: whatever QD_ROOT, QD_INFRA, QD_RUN, QD_PAGING and the two wait times say in the
# caller's environment is ignored. (The armed marker, the deploy record and the paging file hang off these paths, so
# a value from the environment could hide the marker or silence a page.) The tests alone point them at a temp dir, by
# setting QD_TEST_PATHS=1 as well; no helper and no unit sets it, sudo does not pass it on, and a library that sits
# where the host runs it from (/usr/local/sbin, /srv/quantdesk/infra/bin) ignores it too.
qd_lib_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" 2>/dev/null && pwd -P)"
if [[ "${QD_TEST_PATHS:-}" != 1 || "$qd_lib_dir" == /usr/local/sbin || "$qd_lib_dir" == /srv/quantdesk/infra/bin ]]; then
  unset QD_ROOT QD_INFRA QD_RUN QD_PAGING QD_HEALTH_WAIT_S QD_START_CHECK_S QD_HEAD_READ_S QD_DUMP_S QD_STEPDOWN_S QD_PULL_S QD_JOB_WAIT_S
fi
unset qd_lib_dir
QD_ROOT="${QD_ROOT:-/srv/quantdesk}"
QD_INFRA="${QD_INFRA:-$QD_ROOT/infra}"
QD_RUN="${QD_RUN:-/run/quantdesk}"
QD_PAGING="${QD_PAGING:-/etc/quantdesk/paging}"
QD_RELEASES="$QD_ROOT/releases"
QD_DEPLOY_LOG="$QD_ROOT/deploy"
QD_ARMED="$QD_ROOT/execution/armed"          # written by execution while a session is armed (docs/architecture.md)
QD_REGISTRY="ghcr.io/algorythmos-ai"
QD_HEALTH_WAIT_S="${QD_HEALTH_WAIT_S:-180}"
# The api schema step-down (qd_api_*): with two health waits these stay inside QD_WINDOW_LEAD_MIN.
QD_HEAD_READ_S="${QD_HEAD_READ_S:-30}"       # reading the migrations an api image carries
QD_DUMP_S="${QD_DUMP_S:-300}"                # the pg_dump before a step-down
QD_PULL_S="${QD_PULL_S:-600}"                # one image pull; then the gates are checked again before any change
QD_STEPDOWN_S="${QD_STEPDOWN_S:-120}"        # the step-down itself (it waits at most 10 s for its table lock)
QD_JOB_WAIT_S="${QD_JOB_WAIT_S:-330}"        # a failed api deploy waits this long for api jobs (audit-anchor runs up to 300 s)
QD_DUMPS_KEEP=5                              # pre-step-down dumps kept on the host, newest first
QD_DISK_MIN_GB=15                            # GiB, despite the name: qd-disk-check pages under this much free space on the disk of QD_ROOT

# app | compose project | service started by `up` ("-" = jobs only) | image repository | gate:
#   yes = refused in the deploy window (QD_WINDOW_*); job = refused while one of its job containers runs; no
# The api is gated because market-data posts its heartbeat to it every minute of the window; the console and research
# serve no other service.
QD_APPS="
api|qd-platform|api|quantdesk-api|yes
console|qd-platform|console|quantdesk-console|no
execution|qd-execution|execution|quantdesk-execution|yes
market-data|qd-market-data|market-data|quantdesk-market-data|yes
gap-hunter|qd-gap-hunter|-|quantdesk-gap-hunter|job
options-clone|qd-options-clone|-|quantdesk-options-clone|job
research|qd-research|-|quantdesk-research|no
"

QD_START_CHECK_S="${QD_START_CHECK_S:-60}"   # the start check of a jobs-only app (qd_apply)

# The deploy window, the one place it is written: Mon..Fri from QD_WINDOW_OPEN_HM up to, not including,
# QD_WINDOW_CLOSE_HM, America/New_York (market-data records 04:00-20:00). While it is open: no deploy or rollback of a
# gated app, no `qd-deploy base`, no `qd-install-units`. QD_WINDOW_TEXT is what the helpers print.
QD_WINDOW_OPEN_HM=0400
QD_WINDOW_CLOSE_HM=2000
# Refused from this many minutes before the window opens as well: a pull and the health wait (QD_HEALTH_WAIT_S) that
# start at 03:59 would end inside it.
QD_WINDOW_LEAD_MIN=15
QD_WINDOW_TEXT="Mon-Fri 04:00-20:00 America/New_York"
# Set by the helpers from `--override-window <REASON_CODE>`; empty means no override was asked for.
QD_OVERRIDE=""
QD_OVERRIDE_RECORDED=""                       # set once qd_window_gate has recorded and paged the override

# A closed or dead terminal (a dropped SSH or Cloud Shell session) must not stop a run half-way: logging never fails.
qd_die() { echo "${QD_PROG:-qd}: $*" >&2 || true; exit 2; }
qd_log() { echo "${QD_PROG:-qd}: $*" >&2 || true; }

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

# The arguments after `docker` that address a project: compose -p <project> -f <file> [--env-file <release env>]...,
# one per line.
qd_compose_args() {
  printf '%s\n' compose -p "$1" -f "$(qd_compose_file "$1")"
  qd_env_args "$1"
}

# Docker reads and small changes on the paths a deploy or rollback finishes (signals ignored there): bounded, so a
# stalled daemon ends the run through its failure path instead of holding it for ever.
QD_DOCKER_QUICK_S=60
qd_docker_quick() { timeout -k 5 "$QD_DOCKER_QUICK_S" docker "$@" </dev/null; }
qd_compose_quick() {   # qd_compose_quick <project> <compose args...>
  local project="$1"; shift
  local -a args=()
  local a
  while IFS= read -r a; do args+=("$a"); done < <(qd_compose_args "$project")
  qd_docker_quick "${args[@]}" "$@"
}

qd_compose() {   # qd_compose <project> <compose args...>
  local project="$1"; shift
  local -a args=()
  local a
  while IFS= read -r a; do args+=("$a"); done < <(qd_compose_args "$project")
  docker "${args[@]}" "$@"
}

# qd_config_ok <project> [<app> [going-back]]: can the project's services be created as its files stand now? Asked
# before anything is stopped or changed: one line compose cannot read makes it refuse, when the old container may be gone
# already. A release file holds back the whole project. The quiet hours hold back the apps that are handed them and, by
# `depends_on` (which `up --no-deps` follows for these files), the console and cloudflared: so `console` and `base` are
# refused too, or a failed switch would end with the running console stopped. It starts nothing and asks
# no daemon. For an app that is handed the quiet hours, the host reads that line too: compose cleans quotes, a comment
# or a second line away, so the app would hold hours that the host does not. That alone never holds back a rollback
# (going-back): it is the way out of a bad release, and other quiet hours are the smaller harm. Prints what is wrong and
# fails; the text of a file is never printed. An answer that does not come in time is no refusal: the change then goes
# on as it did without this check.
QD_QUIET_APPS="api execution market-data"     # the apps whose containers are handed QD_QUIET_FILE
qd_config_ok() {
  local project="$1" app="${2:-}" back="${3:-}" err rc=0 f bad="" var
  err=$(qd_compose_quick "$project" config -q 2>&1 >/dev/null) || rc=$?
  if (( rc == 124 || rc == 137 )); then
    qd_log "compose did not say in time whether it can read the configuration of $project; going on"
  elif (( rc != 0 )); then
    for f in "$QD_QUIET_FILE" "$QD_ROOT/owner/execution/account.env" "$QD_RELEASES"/*.env "$(qd_compose_file "$project")"; do
      if [[ "$err" == *"$f"* ]]; then bad="$f"; break; fi
    done
    if [[ "$bad" == "$QD_QUIET_FILE" ]]; then
      qd_log "refused: compose cannot read $bad (the owner's quiet hours), so in $project no service that is handed it, or depends on one that is, can be created. What runs is left alone. Take the setting away with sudo rm -r $bad, then write it again (docs/runbooks/quiet-hours.md, B)."
    elif [[ "$bad" == "$QD_RELEASES"/*.env ]]; then
      var=$(qd_image_var "$(basename "$bad" .env)")
      qd_log "refused: compose cannot read $bad, so no service of $project can be created. What runs is left alone. The file holds one line, $var=<image>@sha256:<digest>. The image that runs is in: sudo docker ps --no-trunc --format '{{.Names}} {{.Image}}'; or in the last line of the deploy record for this app with action deploy or rollback and result ok, its field to: sudo jq -r 'select(.app == \"$(basename "$bad" .env)\" and (.action == \"deploy\" or .action == \"rollback\") and .result == \"ok\") | .to' $QD_DEPLOY_LOG/deploys.jsonl | tail -n 1. Write the line again: printf '%s\\n' '$var=<that image>' | sudo tee $bad"
    elif [[ -n "$bad" ]]; then
      qd_log "refused: compose cannot read $bad, so no service of $project can be created. What runs is left alone."
    else
      qd_log "refused: compose cannot read the configuration of $project, and does not name a file. What runs is left alone. It says why with: sudo docker compose -p $project -f $(qd_compose_file "$project") config -q"
    fi
    return 1
  fi
  if [[ -n "$app" && " $QD_QUIET_APPS " == *" $app "* && "$(qd_quiet_state)" == unusable ]]; then
    if [[ "$back" == going-back ]]; then
      qd_log "the host cannot use the line in $QD_QUIET_FILE, and $app is handed what compose makes of it, so the two may keep different quiet hours; going on. Afterwards write it again (docs/runbooks/quiet-hours.md, B)."
      return 0
    fi
    qd_log "refused: the host cannot use the line in $QD_QUIET_FILE, but $app would be handed what compose makes of it, so the two could keep different quiet hours. What runs is left alone. Take the setting away with sudo rm -r $QD_QUIET_FILE, then write it again (docs/runbooks/quiet-hours.md, B)."
    return 1
  fi
  return 0
}

# Inside the deploy window, or in the QD_WINDOW_LEAD_MIN minutes before it opens? Holidays count as window days (the host does not hold the calendar; the cautious side).
# Fails CLOSED: if the time cannot be read, or is not New York's (a host without the zone data answers in UTC), the
# answer is "inside".
qd_in_window() {
  local now dow hm
  now=$(TZ=America/New_York date '+%u %H%M %Z' 2>/dev/null) || return 0
  [[ "$now" =~ ^([1-7])\ ([0-2][0-9][0-5][0-9])\ E[SD]T$ ]] || return 0
  dow="${BASH_REMATCH[1]}"; hm="${BASH_REMATCH[2]}"
  (( dow >= 6 )) && return 1
  local now_min=$(( 10#${hm:0:2} * 60 + 10#${hm:2:2} ))
  local open_min=$(( 10#${QD_WINDOW_OPEN_HM:0:2} * 60 + 10#${QD_WINDOW_OPEN_HM:2:2} - QD_WINDOW_LEAD_MIN ))
  local close_min=$(( 10#${QD_WINDOW_CLOSE_HM:0:2} * 60 + 10#${QD_WINDOW_CLOSE_HM:2:2} ))
  (( now_min >= open_min && now_min < close_min )) && return 0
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

# KiB as GiB with one decimal (1 GiB = 1024 * 1024 KiB), for a screen.
qd_kb_as_gb() { awk -v k="$1" 'BEGIN {printf "%.1f", k / 1048576}'; }

# ---- the owner's quiet hours, and danger (docs/runbooks/quiet-hours.md) ---------------------------------------------
# In the quiet hours every page still goes out, on the same channels and under the same word, but without sound. The one
# exception is danger: the order service is down AND a trade is open, or it cannot be told whether one is.
QD_QUIET_FILE="$QD_ROOT/owner/quiet-hours.env"      # one line, written by the owner; the apps get the same file
QD_PAGE_DANGER=no                                   # set by the caller of a page, for that page; never from outside
QD_LIFE_S=60                                        # an order service that wrote no health for longer is not alive (its own rule)

# qd_quiet_state: prints quiet or sounds (inside or outside the owner's quiet hours), none (no file) or unusable. The
# file's one line is QD_QUIET_HOURS=HH:MM-HH:MM Area/City: from the first time up to, not including, the second, on the
# clock of that zone, over midnight when the first is the later. The apps take the same line by the same rule
# (quantdesk-api quiet.py): a zone with a slash that the machine knows, more than 0 and at most 12 hours from start to
# end (longer is the day: they were swapped). Anything else, a link, two lines or no time, is unusable. Never fails.
qd_quiet_state() {
  if [[ ! -e "$QD_QUIET_FILE" && ! -L "$QD_QUIET_FILE" ]]; then echo none; return 0; fi
  if ! _qd_quiet_read; then echo unusable; fi
  return 0
}
_qd_quiet_read() {
  local line now from to span LC_ALL=C
  [[ -f "$QD_QUIET_FILE" && ! -L "$QD_QUIET_FILE" ]] || return 1
  line=$(grep '^QD_QUIET_HOURS=' "$QD_QUIET_FILE" 2>/dev/null) || return 1       # two lines never match below
  [[ "$line" =~ ^QD_QUIET_HOURS=([01][0-9]|2[0-3]):([0-5][0-9])-([01][0-9]|2[0-3]):([0-5][0-9])\ ([A-Za-z_]+(/[A-Za-z0-9_+-]+)+)$ ]] || return 1
  from=$(( 10#${BASH_REMATCH[1]}${BASH_REMATCH[2]} )); to=$(( 10#${BASH_REMATCH[3]}${BASH_REMATCH[4]} ))
  span=$(( ((10#${BASH_REMATCH[3]} - 10#${BASH_REMATCH[1]}) * 60 + 10#${BASH_REMATCH[4]} - 10#${BASH_REMATCH[2]} + 1440) % 1440 ))
  [[ -f "/usr/share/zoneinfo/${BASH_REMATCH[5]}" ]] || return 1                  # date takes an unknown zone for UTC
  now=$(TZ="${BASH_REMATCH[5]}" date '+%H%M' 2>/dev/null) || return 1
  [[ "$now" =~ ^[0-2][0-9][0-5][0-9]$ ]] || return 1
  now=$(( 10#$now ))
  (( span > 0 && span <= 720 )) || return 1
  if (( (from < to && now >= from && now < to) || (from > to && (now >= from || now < to)) )); then echo quiet
  else echo sounds; fi
}
# qd_quiet_now: only "quiet" quietens; every other word rings.
qd_quiet_now() { [[ "$(qd_quiet_state)" == quiet ]]; }
# qd_quiet_text: the same for qd-status, without the hours or the zone.
qd_quiet_text() {
  case "$(qd_quiet_state)" in
    quiet) echo "set; now: quiet" ;;
    sounds) echo "set; now: with sound" ;;
    none) echo "none: every page rings" ;;
    *) echo "NOT USABLE: every page of the host rings" ;;
  esac
}

# qd_trade_state: prints open, flat or unknown, from what the order service last wrote on the data volume. Reads only.
#   open      its flat view (execution/flat-view.json, counts of the broker's last good read) shows a position or a
#             working order, however old the view is
#   flat      the view shows neither, and the journal (execution/journal/execution.jsonl) shows no order step later than
#             30 s before the view's read of the broker (as_of). Every order is journalled before it is sent, and nothing
#             else sends orders, so flat has no age limit: a service that has been down for two days was flat and still is
#   unknown   everything else: a file missing, a link, torn or of another form, a time ahead of the clock, an order step
#             since the view, or a journal of which the first line read (of its last 200) is later than that limit: what
#             stood before it was not seen, whether the journal is long or was made new
qd_trade_state() {
  local view="$QD_ROOT/execution/flat-view.json" journal="$QD_ROOT/execution/journal/execution.jsonl" now got=""
  now=$(date +%s 2>/dev/null) || now=""
  if [[ ! "$now" =~ ^[0-9]{9,11}$ || ! -f "$view" || -L "$view" ]]; then echo unknown; return 0; fi
  # shellcheck disable=SC2016
  got=$(timeout 5 head -c 65536 "$view" 2>/dev/null | timeout 5 jq -rs --argjson now "$now" "$QD_JQ_TIME"'
    (if length == 1 then .[0] else error("not one document") end) |
    def count: type == "number" and . >= 0 and . == floor;
    if type == "object" and .schema == "quantdesk-execution/flat-view@1" and (.positions | count) and (.working_orders | count)
    then (.as_of | qd_epoch) as $t
      | if .positions > 0 or .working_orders > 0 then "open"
        elif $t == null or $t - $now > 5 then "unknown" else "flat \($t)" end
    else "unknown" end' 2>/dev/null) || got=""
  if [[ "$got" == open ]]; then echo open; return 0; fi
  if [[ ! "$got" =~ ^flat\ [0-9]{9,11}$ || ! -f "$journal" || -L "$journal" ]]; then echo unknown; return 0; fi
  # shellcheck disable=SC2016
  got=$(timeout 5 tail -n 200 "$journal" 2>/dev/null | timeout 5 jq -Rrs --argjson since "$(( ${got#flat } - 30 ))" "$QD_JQ_TIME"'
    split("\n") as $l
    | [$l[:-1][] | (try fromjson catch null) | if type == "object"
        then {step: (.schema != "quantdesk/control@1" and .schema != "quantdesk/intent@1"), t: ((.ts // .created_at) | qd_epoch)}
        else {step: true, t: null} end] as $r
    | if ($r | length) == 0 or $l[-1] != "" or any($r[]; .step and (.t == null or .t > $since)) then "unknown"
      elif ([$r[].t | values] | length == 0 or .[0] > $since) then "unknown"
      else "flat" end' 2>/dev/null) || got=""
  if [[ "$got" == flat ]]; then echo flat; else echo unknown; fi
  return 0
}

# qd_life_age: prints how many seconds ago the order service last wrote its health (execution/health.json, after every
# poll of the broker, every few seconds), or nothing when that cannot be read or is stamped ahead of the clock.
qd_life_age() {
  local f="$QD_ROOT/execution/health.json" now
  now=$(date +%s 2>/dev/null) || return 0
  [[ "$now" =~ ^[0-9]{9,11}$ && -f "$f" && ! -L "$f" ]] || return 0
  # shellcheck disable=SC2016
  timeout 5 head -c 1048576 "$f" 2>/dev/null | timeout 5 jq -rs --argjson now "$now" "$QD_JQ_TIME"'
    (if length == 1 then .[0] else error("not one document") end) | (.ts | qd_epoch) as $t | if $t == null or $t - $now > 5 then empty else [$now - $t, 0] | max end' 2>/dev/null || true
}
# qd_life_checks: two words from the same document: does the order service see the broker (ok, bad), and does it say that
# its pages go out (ok; bad: one was lost, a word that then stays for the day; off: it has no pager). "none" for what the
# document does not hold.
qd_life_checks() {
  local f="$QD_ROOT/execution/health.json" got=""
  if [[ -f "$f" && ! -L "$f" ]]; then
    # shellcheck disable=SC2016
    got=$(timeout 5 head -c 1048576 "$f" 2>/dev/null | timeout 5 jq -rs '
      (if length == 1 then .[0] else error("not one document") end) | (.checks | arrays) as $c
      | def word($n): [$c[] | objects | select(.name == $n)]
          | if length != 1 then "none" elif .[0].status == "ok" then "ok"
            elif .[0].code == "PAGER_UNAVAILABLE" then "off" else "bad" end;
      word("broker_view") + " " + word("pager")' 2>/dev/null) || got=""
  fi
  [[ "$got" =~ ^[a-z]+\ [a-z]+$ ]] || got="none none"
  echo "$got"
}
# qd_life_name: the name of the process that writes that document (its own lease's holder: a new one at each start).
qd_life_name() {
  local f="$QD_ROOT/execution/health-lease.json" got=""
  [[ -f "$f" && ! -L "$f" ]] || return 0
  got=$(timeout 5 head -c 65536 "$f" 2>/dev/null | timeout 5 jq -r '.holder | strings' 2>/dev/null) || got=""
  if [[ "$got" =~ ^[A-Za-z0-9._-]{1,64}$ ]]; then echo "$got"; fi
  return 0
}
# qd_life_lost: when the order service last lost an urgent page (none of its channels took it within a minute), as
# seconds, while no channel took one since: from its own note (page-lost.json) and its pager's memory of what went out
# (alerts/state.json). Prints nothing when one went out since; "unknown" when the note cannot be read.
qd_life_lost() {
  local lost="" note="$QD_ROOT/execution/page-lost.json" memory="$QD_ROOT/execution/alerts/state.json" out=no
  if [[ -f "$note" && ! -L "$note" ]]; then
    lost=$(timeout 5 head -c 65536 "$note" 2>/dev/null | timeout 5 jq -r "$QD_JQ_TIME"'.lost_at | qd_epoch | values' 2>/dev/null) || lost=""
  fi
  if [[ ! "$lost" =~ ^[0-9]{9,11}$ ]]; then echo unknown; return 0; fi
  if [[ -f "$memory" && ! -L "$memory" ]]; then
    # shellcheck disable=SC2016
    out=$(timeout 5 head -c 1048576 "$memory" 2>/dev/null | timeout 5 jq -r --argjson lost "$lost" "$QD_JQ_TIME"'
      if any(.[] | objects | select(.via == "sent") | .since | qd_epoch | values; . > $lost) then "yes" else "no" end' 2>/dev/null) || out=no
  fi
  if [[ "$out" != yes ]]; then echo "$lost"; fi
  return 0
}
# qd_proxy_answers: does the egress proxy answer at all? One short request of the host's own, without a key. The host is
# none of the proxy's clients, so a refusal (403) is an answer: it shows a proxy that lives, not that it lets anyone out.
qd_proxy_answers() {
  local code
  code=$(curl -s -o /dev/null --max-time 5 -x http://172.30.0.2:3128 -w '%{http_connect}' https://hc-ping.com/ 2>/dev/null </dev/null) || true
  [[ "$code" =~ ^[1-5][0-9][0-9]$ ]]
}

# qd_down_word <app>: what a page saying that <app> is down puts in QD_PAGE_DANGER. Only the order service's can be danger.
qd_down_word() { if [[ "$1" == execution ]]; then echo order-service-down; else echo no; fi; }

# qd_page_is_danger: may this page make a sound in the quiet hours?
qd_page_is_danger() { [[ "$QD_PAGE_DANGER" == order-service-down && "$(qd_trade_state)" != flat ]]; }

# qd_page <title> <body> [priority] [channels]. Pages the owner (docs/runbooks/telegram-paging.md): Telegram for every
# priority, and Pushover too for 5 (emergency: it rings until acknowledged, every 60 s for 50 minutes) and 4 (high).
# 3 and below go to Telegram only. [channels] is "telegram pushover" (the default) or one of the two: qd_page_sure sends a
# retry only on the channel that did not take the page.
# Fixed words only: a page leaves the host (both services keep it and show it on a locked phone), so it never carries a
# symbol, price, account number or host name. Credentials go to curl in a config on stdin (-K -), never on a command
# line. Plain text; priority 5 URGENT, 4 ALERT, 3 NOTICE, 1-2 INFO and silent. At most 5 seconds a channel.
# In the owner's quiet hours a page that is not danger is sent without sound: Pushover at its priority -1, Telegram with
# disable_notification. Nothing else about it changes, and a setting that cannot be read never quietens a page.
# Never fails its caller. It sets, for a caller that must know whether the page left:
#   QD_PAGE_SENT_TELEGRAM, QD_PAGE_SENT_PUSHOVER   yes (accepted), no (tried and not accepted) or off (not configured,
#                                                  not asked for, or not used at this priority)
#   QD_PAGE_SENT                                   yes when at least one channel accepted the page, otherwise no
# Pushover is off unless both QD_PUSHOVER_APP_TOKEN and QD_PUSHOVER_USER_KEY hold 30 letters and digits: an empty
# value, the render's absent marker or a malformed one turns Pushover off and never stops the Telegram page.
QD_ABSENT="__qd_absent__"
qd_page() {
  local title="$1" body="$2" prio="${3:-4}" channels="${4:-telegram pushover}" label silent=false quiet=no
  QD_PAGE_SENT=no; QD_PAGE_SENT_TELEGRAM=off; QD_PAGE_SENT_PUSHOVER=off
  case "$prio" in 5) label=URGENT ;; 4) label=ALERT ;; 3) label=NOTICE ;; *) label=INFO; silent=true ;; esac
  if qd_quiet_now && ! qd_page_is_danger; then quiet=yes; silent=true; fi
  # Pushover first: on priority 5 it is the channel that rings through the phone's silent and focus modes.
  if [[ " $channels " == *" pushover "* && ( "$prio" == 5 || "$prio" == 4 ) ]]; then
    _qd_page_pushover "$title" "$body" "$prio" "$label" "$quiet"
  fi
  if [[ " $channels " == *" telegram "* ]]; then
    _qd_page_telegram "$title" "$body" "$label" "$silent"
  fi
  if [[ "$QD_PAGE_SENT_TELEGRAM" == yes || "$QD_PAGE_SENT_PUSHOVER" == yes ]]; then QD_PAGE_SENT=yes; fi
  return 0
}

# _qd_page_telegram <title> <body> <label> <silent>: sets QD_PAGE_SENT_TELEGRAM. Never fails.
_qd_page_telegram() {
  local title="$1" body="$2" label="$3" silent="$4" token="" chat="" out=""
  if [[ -r "$QD_PAGING" ]]; then
    token=$(sed -n 's/^QD_TELEGRAM_BOT_TOKEN=//p' "$QD_PAGING" 2>/dev/null | head -1) || token=""
    chat=$(sed -n 's/^QD_TELEGRAM_CHAT_ID=//p' "$QD_PAGING" 2>/dev/null | head -1) || chat=""
  fi
  if [[ ! "$token" =~ ^[0-9]{1,20}:[A-Za-z0-9_-]{20,128}$ || ! "$chat" =~ ^-?[0-9]{1,20}$ ]]; then
    qd_log "no usable Telegram bot token and chat id configured; page not sent on Telegram: $title"
    QD_PAGE_SENT_TELEGRAM=off
    return 0
  fi
  out=$(printf 'url = "https://api.telegram.org/bot%s/sendMessage"\ndata-urlencode = "chat_id=%s"\n' "$token" "$chat" \
    | curl -fsS --max-time 5 -K - --data-urlencode "text=QuantDesk $label: $title"$'\n'"$body" \
        --data-urlencode "disable_notification=$silent" 2>/dev/null) || out=""
  if [[ "$out" == *'"ok":true'* ]]; then
    QD_PAGE_SENT_TELEGRAM=yes
  else
    QD_PAGE_SENT_TELEGRAM=no
    qd_log "Telegram unreachable or refused; page not sent on Telegram: $title"
  fi
  return 0
}

# _qd_page_pushover <title> <body> <priority 4|5> <label> <quiet yes|no>: sets QD_PAGE_SENT_PUSHOVER. Never fails. The app token and
# user key travel in the form body, from the config on stdin. Accepted only on Pushover's JSON "status":1. Pushover's
# limits: a title of at most 250 characters and a message of at most 1024 (cut here; pages are plain ASCII words).
_qd_page_pushover() {
  local title="$1" body="$2" prio="$3" label="$4" quiet="$5" app="" user="" out="" ptitle message
  local -a extra=()
  if [[ "$(qd_pushover_state)" != ok ]]; then
    qd_log "Pushover not configured; page not sent on Pushover: $title"
    QD_PAGE_SENT_PUSHOVER=off
    return 0
  fi
  app=$(_qd_paging_value QD_PUSHOVER_APP_TOKEN); user=$(_qd_paging_value QD_PUSHOVER_USER_KEY)
  ptitle="QuantDesk $label: $title"; ptitle="${ptitle:0:250}"
  message="$body"; [[ -n "$message" ]] || message="$title"; message="${message:0:1024}"
  if [[ "$quiet" == yes ]]; then extra=(--data-urlencode "priority=-1")
  elif [[ "$prio" == 5 ]]; then extra=(--data-urlencode "priority=2" --data-urlencode "retry=60" --data-urlencode "expire=3000")
  else extra=(--data-urlencode "priority=1"); fi
  out=$(printf 'url = "https://api.pushover.net/1/messages.json"\ndata-urlencode = "token=%s"\ndata-urlencode = "user=%s"\n' "$app" "$user" \
    | curl -sS --max-time 5 --proto =https -K - --data-urlencode "title=$ptitle" --data-urlencode "message=$message" \
        "${extra[@]}" 2>/dev/null) || out=""
  if [[ "$out" =~ \"status\":1[,}] ]]; then
    QD_PAGE_SENT_PUSHOVER=yes
  else
    QD_PAGE_SENT_PUSHOVER=no
    qd_log "Pushover unreachable or refused; page not sent on Pushover: $title"
  fi
  return 0
}

# _qd_paging_value <NAME>: the first value of NAME= in the paging file, or nothing. For the helpers here only: a value
# is never printed by a command a person runs.
_qd_paging_value() {
  [[ -r "$QD_PAGING" ]] || return 0
  sed -n "s/^$1=//p" "$QD_PAGING" 2>/dev/null | head -1 || true
}

# qd_pushover_state: prints ok (both values hold 30 letters and digits), absent (the render's absent marker in either:
# the secret has no version), missing (a value or the paging file is not there) or malformed (anything else, such as a
# wrong length or a trailing carriage return). Only ok pages on Pushover. Prints no value. Never fails.
qd_pushover_state() {
  local app user
  app=$(_qd_paging_value QD_PUSHOVER_APP_TOKEN); user=$(_qd_paging_value QD_PUSHOVER_USER_KEY)
  if [[ "$app" =~ ^[A-Za-z0-9]{30}$ && "$user" =~ ^[A-Za-z0-9]{30}$ ]]; then echo ok
  elif [[ "$app" == "$QD_ABSENT" || "$user" == "$QD_ABSENT" ]]; then echo absent
  elif [[ -z "$app" || -z "$user" ]]; then echo missing
  else echo malformed; fi
  return 0
}

# qd_page_sure <title> <body> <priority> [channels]: qd_page with a retry on each channel apart (D-031 rule 3), for a
# page with nothing behind it to send it again (qd-deploy, qd-rollback; qd-alert, which keeps its own hourly stamps).
# A channel that did not take the page is tried twice more on that channel alone, 3 s and then 10 s later; a channel
# that took it is not paged again, and one that is off is not tried again. Then D-031 rule 4: qd_page_name_failed.
# Sets the three QD_PAGE_SENT variables for the whole, as qd_page does. At most 2 x 5 s a try, 13 s of waits and one
# 5 s notice: 48 s. Never fails its caller.
qd_page_sure() {
  local title="$1" body="$2" prio="${3:-4}" left="${4:-telegram pushover}" i ch r next tg=off po=off
  for i in 0 3 10; do
    [[ -n "${left// /}" ]] || break
    if (( i > 0 )); then sleep "$i"; fi
    qd_page "$title" "$body" "$prio" "${left# }"
    next=""
    for ch in $left; do
      case "$ch" in
        telegram) r="${QD_PAGE_SENT_TELEGRAM:-off}"; tg="$r" ;;
        pushover) r="${QD_PAGE_SENT_PUSHOVER:-off}"; po="$r" ;;
        *) r=off ;;
      esac
      if [[ "$r" == no ]]; then next="$next $ch"; fi
    done
    left="$next"
  done
  QD_PAGE_SENT_TELEGRAM="$tg"; QD_PAGE_SENT_PUSHOVER="$po"; QD_PAGE_SENT=no
  if [[ "$tg" == yes || "$po" == yes ]]; then QD_PAGE_SENT=yes; fi
  if [[ -n "${left// /}" ]]; then
    qd_log "page not sent on${left} after 3 tries; it is not counted as sent there: $title"
  fi
  qd_page_name_failed "$title"
  return 0
}

# qd_page_name_failed <title>: D-031 rule 4. After a page that one channel took and the other did not (yes and no in
# QD_PAGE_SENT_TELEGRAM and QD_PAGE_SENT_PUSHOVER; off, not configured, is not a failure: qd-status shows it), an ALERT
# on the channel that took it names the one that did not, at most once a New York day per failed channel. The day's
# stamp ($QD_RUN/alert/channel-failed.<channel>.<date>) is written only once the notice was accepted. The notice
# carries the failed page's title, fixed words like every page. Leaves the three QD_PAGE_SENT variables as they were.
# At most 5 s. Never fails its caller.
qd_page_name_failed() {
  local title="$1" tg="${QD_PAGE_SENT_TELEGRAM:-off}" po="${QD_PAGE_SENT_PUSHOVER:-off}" sent="${QD_PAGE_SENT:-no}"
  local failed name working day stamp ok=no
  if [[ "$tg" == yes && "$po" == no ]]; then failed=Pushover; name=pushover; working=telegram
  elif [[ "$po" == yes && "$tg" == no ]]; then failed=Telegram; name=telegram; working=pushover
  else return 0; fi
  day=$(TZ=America/New_York date +%F 2>/dev/null) || day=""
  [[ "$day" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]] || day=unknown-day
  stamp="$QD_RUN/alert/channel-failed.$name.$day"
  if [[ -e "$stamp" ]]; then
    qd_log "$failed did not accept a page; already named today: $title"
    return 0
  fi
  qd_page "$failed did not accept a page" \
    "$failed did not take the page \"$title\"; this channel did. Until $failed works again, pages may reach the owner on this channel only. Check the $failed service, then sudo qd-status on the host." \
    4 "$working"
  case "$working" in telegram) ok="${QD_PAGE_SENT_TELEGRAM:-no}" ;; pushover) ok="${QD_PAGE_SENT_PUSHOVER:-no}" ;; esac
  if [[ "$ok" == yes ]]; then
    install -d -m 0700 "$QD_RUN/alert" 2>/dev/null || true
    rm -f "$QD_RUN/alert/channel-failed.$name."* 2>/dev/null || true
    touch "$stamp" 2>/dev/null || true
  else
    qd_log "$failed did not accept a page, and the notice naming it was not sent either: $title"
  fi
  QD_PAGE_SENT_TELEGRAM="$tg"; QD_PAGE_SENT_PUSHOVER="$po"; QD_PAGE_SENT="$sent"
  return 0
}

# qd_hc <slug> [fail|start]: healthchecks.io dead-man ping (monitoring/healthchecks.md). The ping key goes to curl
# on stdin. Never blocks (5 s) and never fails its caller. Sets QD_HC_SENT: yes only when healthchecks.io took it.
QD_HC_SENT=no
qd_hc() {
  local slug="$1" kind="${2:-}" key=""
  QD_HC_SENT=no
  [[ -r "$QD_PAGING" ]] && key=$(sed -n 's/^QD_HC_PING_KEY=//p' "$QD_PAGING" | head -1)
  [[ "$key" =~ ^[A-Za-z0-9_-]{8,64}$ ]] || return 0
  # shellcheck disable=SC2034  # read by qd-clone-turnup
  if printf 'url = "https://hc-ping.com/%s/%s%s"\n' "$key" "$slug" "${kind:+/$kind}" \
    | curl -fsS --max-time 5 -K - -d "exit ${kind:-ok}" >/dev/null 2>&1; then QD_HC_SENT=yes; fi
  return 0
}

# ---- the registry (qd-deploy, qd-deploy-notify) -------------------------------------------------------------------
# Read-only calls to ghcr.io. The read token and the bearer go to curl on stdin (-K -), never on a command line.
QD_GHCR_ACCEPT='Accept: application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json, application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json'

# qd_ghcr_bearer <repo>: prints a pull token for the repository, or nothing and fails (no read token, no user file,
# or the registry did not answer). The GitHub account that owns the read token is in ghcr-user, next to the paging
# file (not a secret).
qd_ghcr_bearer() {
  local token_file="$QD_RUN/secrets/host/ghcr_read_token" user bearer
  user=$(cat "$(dirname "$QD_PAGING")/ghcr-user" 2>/dev/null || true)
  [[ -r "$token_file" && -n "$user" ]] || return 1
  bearer=$(printf 'user = "%s:%s"\nurl = "https://ghcr.io/token?scope=repository:%s:pull"\n' "$user" "$(cat "$token_file")" "$1" \
    | curl -fsS --max-time 10 -K - | jq -r '.token // empty') || bearer=""
  [[ -n "$bearer" ]] || return 1
  printf '%s\n' "$bearer"
}

# qd_ghcr_head <bearer> <repo> <tag>: prints the digest the tag names. 0 found; 1 no such tag (404); 2 registry trouble.
qd_ghcr_head() {
  local out code digest
  out=$(printf 'header = "Authorization: Bearer %s"\nurl = "https://ghcr.io/v2/%s/manifests/%s"\n' "$1" "$2" "$3" \
    | curl -sSI --max-time 10 -K - -H "$QD_GHCR_ACCEPT" -w '%{http_code}') || return 2
  code=$(printf '%s\n' "$out" | tail -1 | tr -d '\r')
  digest=$(printf '%s\n' "$out" | tr -d '\r' | sed -n 's/^[Dd]ocker-[Cc]ontent-[Dd]igest: *//p' | head -1)
  case "$code" in
    200) qd_valid_digest "$digest" || return 2; printf '%s\n' "$digest" ;;
    404) return 1 ;;
    *) return 2 ;;
  esac
}

# qd_main_digest <app>: prints the digest the app's `:main` tag names now (the released build: main takes releases
# only). 0 found; 1 the app has no `:main` image (no release yet); 2 the registry could not be asked.
qd_main_digest() {
  local repo bearer
  repo="algorythmos-ai/$(qd_app_field "$1" 4)"
  bearer=$(qd_ghcr_bearer "$repo") || return 2
  qd_ghcr_head "$bearer" "$repo" main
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
# running the expected image. A jobs-only app has no service to wait for: its `job` service is started once on the
# new image with `--help` (every engine's entry point answers it and exits 0), under the same hardening, mounts and
# secrets as a real job, and must exit 0 within QD_START_CHECK_S. That proves the image is pulled and that a container
# of it starts with its mounts and secrets and reaches the entry point, before the next timer depends on it. It does
# not prove every job's own imports (an entry point may import a job's modules only when that job runs). It reads no
# market data and sends nothing. The container's name is outside the qd-<app>- prefix of real jobs.
qd_apply() {
  local app="$1" ref="$2" project service cid running
  project=$(qd_app_field "$app" 2); service=$(qd_app_field "$app" 3)
  if [[ "$service" == "-" ]]; then
    qd_compose_quick "$project" config -q || return 1
    qd_docker_quick rm -f "qd-startcheck-$app" >/dev/null 2>&1 || true
    local -a args=()
    local a
    while IFS= read -r a; do args+=("$a"); done < <(qd_compose_args "$project")
    if ! timeout -k 10 "$QD_START_CHECK_S" docker "${args[@]}" run --rm --no-deps --name "qd-startcheck-$app" job --help \
        </dev/null >/dev/null; then
      qd_docker_quick rm -f "qd-startcheck-$app" >/dev/null 2>&1 || true
      qd_log "$app failed its start check (job --help did not exit 0 within ${QD_START_CHECK_S}s)"
      return 1
    fi
    return 0
  fi
  local -a up_args=()
  local u
  while IFS= read -r u; do up_args+=("$u"); done < <(qd_compose_args "$project")
  # Bounded beyond compose's own health wait, so a stuck daemon cannot hold a deploy (which ignores Ctrl-C) for ever.
  timeout -k 10 "$((QD_HEALTH_WAIT_S + 120))" docker "${up_args[@]}" up -d --no-deps --wait --wait-timeout "$QD_HEALTH_WAIT_S" \
    "$service" </dev/null || return 1
  cid=$(qd_compose_quick "$project" ps -q "$service" | head -1)
  [[ -n "$cid" ]] || return 1
  running=$(qd_docker_quick inspect --format '{{.Config.Image}}' "$cid") || return 1
  [[ "$running" == "$ref" ]] || { qd_log "$app runs $running, expected $ref"; return 1; }
}

qd_stop_service() {
  local app="$1" project service
  project=$(qd_app_field "$app" 2); service=$(qd_app_field "$app" 3)
  [[ "$service" == "-" ]] && return 0
  local -a stop_args=()
  local a
  while IFS= read -r a; do stop_args+=("$a"); done < <(qd_compose_args "$project")
  timeout -k 10 120 docker "${stop_args[@]}" stop "$service" </dev/null || true
}

# qd_record <app> <action> <result> <from> <to> [note]: one JSON file per event plus one line in deploys.jsonl. The
# note (a path or a fixed word, never a secret) is added as "note" only when given.
qd_record() {
  local app="$1" action="$2" result="$3" from="$4" to="$5" note="${6:-}" ts line
  ts=$(qd_now_utc)
  install -d -m 0755 "$QD_DEPLOY_LOG" || return 1
  line=$(jq -cn --arg ts "$ts" --arg app "$app" --arg action "$action" --arg result "$result" \
    --arg from "$from" --arg to "$to" --arg by "${SUDO_USER:-root}" --arg note "$note" \
    '{ts:$ts, app:$app, action:$action, result:$result, from:$from, to:$to, by:$by}
     + (if $note == "" then {} else {note:$note} end)') || return 1
  printf '%s\n' "$line" > "$QD_DEPLOY_LOG/${ts//:/}-$app-$action.json" || return 1
  printf '%s\n' "$line" >> "$QD_DEPLOY_LOG/deploys.jsonl" || return 1
}

# qd_record_ready <what>: a command that must leave <what> in the deploy record is refused when the record has no folder,
# before anything else is asked or done.
qd_record_ready() {
  install -d -m 0755 "$QD_DEPLOY_LOG" && return 0
  qd_log "refused: $1 could not be written to the deploy record; nothing changed"
  return 1
}

# The deploy window, in two steps, so nothing is recorded or paged for a command that is then refused for another
# reason (already running, not the :main digest, no previous release, a bad jobs file).
#   qd_window_check <subject>   early: 0 when <subject> (an app, base, units) may be changed now: outside the window,
#                               or inside it with --override-window <REASON_CODE>. Changes and sends nothing.
#   qd_window_gate <subject>    right before the first change: the same check again, and for an override it writes
#                               the reason to the deploy record, then pages (fixed words: the reason stays on the host).
#                               An override that cannot be recorded is refused. The page is best effort, as every page
#                               is: an emergency is not blocked by a pager that is down.
# The override opens the window only: the armed marker, the running-job rule and the deploy lock are never overridden.
qd_window_check() {
  local subject="$1"
  qd_in_window || return 0
  [[ -n "$QD_OVERRIDE" ]] && return 0
  qd_log "refused: $subject is not changed inside the deploy window ($QD_WINDOW_TEXT) or in the $QD_WINDOW_LEAD_MIN minutes before it opens. For an emergency only: --override-window <REASON_CODE> (recorded and paged)."
  return 1
}

qd_window_gate() {
  local subject="$1"
  qd_in_window || return 0          # the clock is read once here: the answer cannot change between two reads
  [[ -n "$QD_OVERRIDE_RECORDED" ]] && return 0   # recorded and paged once per run
  if [[ -z "$QD_OVERRIDE" ]]; then
    qd_log "refused: $subject is not changed inside the deploy window ($QD_WINDOW_TEXT) or in the $QD_WINDOW_LEAD_MIN minutes before it opens. For an emergency only: --override-window <REASON_CODE> (recorded and paged)."
    return 1
  fi
  if ! qd_record "$subject" window-override "$QD_OVERRIDE" "" ""; then
    qd_log "refused: the override for $subject could not be written to the deploy record; nothing changed"
    return 1
  fi
  qd_log "OVERRIDE: $subject is changed inside the deploy window ($QD_WINDOW_TEXT); reason $QD_OVERRIDE; recorded, paging now"
  qd_page "deploy window overridden" "The owner ran ${QD_PROG:-a helper} for $subject inside the deploy window with the override flag. The reason is in the deploy record on the host." 4
  QD_OVERRIDE_RECORDED=1
  return 0
}

# Is <app> one the deploy window applies to?
qd_window_app() { [[ "$(qd_app_field "$1" 5)" == yes ]]; }

# The gates every deploy and rollback passes. Prints why and fails when closed.
qd_gate() {
  local app="$1" gated
  if [[ -e "$QD_ARMED" ]]; then
    qd_log "refused: trading is armed ($QD_ARMED exists). Disarm first; nothing is deployed while armed."
    return 1
  fi
  gated=$(qd_app_field "$app" 5)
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
  if [[ "$gated" == yes ]]; then
    qd_window_check "$app" || return 1
  fi
  if [[ "$app" == api ]]; then
    # The api's own jobs (anchor, digest, jwks-refresh: qd-job names them qd-api-<job>) read the schema a deploy or a
    # rollback may change. Wait for them; fail closed if Docker cannot be asked.
    local api_jobs
    api_jobs=$(docker ps -q --filter "name=^qd-api-" 2>/dev/null) || { qd_log "refused: cannot list running jobs"; return 1; }
    if [[ -n "$api_jobs" ]]; then
      qd_log "refused: an api job is running (sudo qd-status); try again when it ends."
      return 1
    fi
  fi
}

# qd_pull <ref>: docker pull with a time limit, so a slow registry cannot carry a change into the window.
# --foreground keeps the pull in the terminal's process group, so Ctrl-C still stops it (and with it the command).
qd_pull() {
  local rc=0
  timeout --foreground -k 10 "$QD_PULL_S" docker pull --quiet "$1" >/dev/null || rc=$?
  (( rc == 124 || rc == 137 )) && qd_log "the pull of $1 ran past ${QD_PULL_S} s"
  return "$rc"
}

# qd_regate <app>: the gates again, right before the first change, after a pull or a read that may have taken
# minutes: arming, the window (an override recorded earlier still stands) and running jobs. Fails when one closed.
qd_regate() {
  qd_log "checking the gates again before the change"
  qd_gate "$1" || return 1
  # The window may have opened meanwhile: an override given while it was closed is recorded and paged now.
  if qd_window_app "$1"; then qd_window_gate "$1" || return 1; fi
}

# qd_compose_pull <project> <service...>: the services' pinned images not already on the host (a registry outage does
# not stop a restart on local images), under the same time limit as qd_pull.
qd_compose_pull() {
  local project="$1"; shift
  local -a args=()
  local a rc=0
  while IFS= read -r a; do args+=("$a"); done < <(qd_compose_args "$project")
  timeout --foreground -k 10 "$QD_PULL_S" docker "${args[@]}" pull --quiet --policy missing "$@" >/dev/null || rc=$?
  (( rc == 124 || rc == 137 )) && qd_log "the pull of the $project images ran past ${QD_PULL_S} s"
  return "$rc"
}

# qd_units_inactive <unit>...: prints each unit that is not active, one a line, and fails if it printed any. One
# `systemctl is-active` per unit: given several, systemctl answers 0 when any one of them is active.
qd_units_inactive() {
  local u rc=0
  for u in "$@"; do
    systemctl is-active --quiet "$u" || { printf '%s\n' "$u"; rc=1; }
  done
  return "$rc"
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

# ---- the api schema across releases (qd-rollback, qd-deploy) ------------------------------------------------------
# An api image starts only on a schema it knows (quantdesk-api: DB_AHEAD_OF_IMAGE). Going back to an older image
# therefore needs the newer image to step the schema down first (`python -m quantdesk_api downgrade <rev>`, which
# refuses any step that would drop rows); going forward needs nothing (serve migrates up).

# qd_api_revs <ref>: two lines read from the image alone (no network, no secrets, no pull): its newest migration(s),
# then every migration it knows.
qd_api_revs() {
  timeout --foreground -k 5 "$QD_HEAD_READ_S" docker run --rm --pull never --network none --entrypoint python "$1" -I -c \
    'from alembic.script import ScriptDirectory; from quantdesk_api import migrate; d = ScriptDirectory.from_config(migrate._config()); print(" ".join(d.get_heads())); print(" ".join(s.revision for s in d.walk_revisions()))' \
    </dev/null 2>/dev/null | tail -2
}

# qd_api_schema_plan <running ref> <target ref>: what moving the api from the running image to the target needs.
# Prints "same", "up" (the target knows the running head: its serve migrates up), or "down <head>" (the running image
# knows the target's head: step down to it first). Fails when a head cannot be read, an image has two heads, or
# neither image knows the other's head.
qd_api_schema_plan() {
  local a b rh rk th tk re='^[0-9A-Za-z_]{1,32}$'
  a=$(qd_api_revs "$1" || true); b=$(qd_api_revs "$2" || true)
  rh=$(sed -n 1p <<<"$a"); rk=" $(sed -n 2p <<<"$a") "
  th=$(sed -n 1p <<<"$b"); tk=" $(sed -n 2p <<<"$b") "
  if [[ ! "$rh" =~ $re || ! "$th" =~ $re ]]; then
    qd_log "cannot read one newest migration from both api images (running '${rh:-none}', target '${th:-none}')"
    return 1
  fi
  if [[ "$rh" == "$th" ]]; then echo same
  elif [[ "$rk" == *" $th "* ]]; then echo "down $th"
  elif [[ "$tk" == *" $rh "* ]]; then echo up
  else qd_log "the api images' migrations are unrelated (running $rh, target $th)"; return 1
  fi
}

# qd_api_dump: a custom-format pg_dump of the read model into backups/pre-step-down (0700), the newest
# QD_DUMPS_KEEP kept. Prints its path; fails (and leaves nothing) when it cannot be written or is empty.
qd_api_dump() {
  local dir="$QD_ROOT/backups/pre-step-down" f pg
  f="$dir/api-$(qd_now_utc | tr -d ':').dump"
  install -d -m 0700 "$dir" || return 1
  pg=$(qd_compose_quick qd-platform ps -q postgres 2>/dev/null | head -1 || true)
  [[ -n "$pg" ]] || { qd_log "postgres is not running: no dump"; return 1; }
  if ! (umask 077; timeout --foreground -k 10 "$QD_DUMP_S" docker exec "$pg" pg_dump -U qd_admin -d quantdesk -Fc >"$f.part" </dev/null) \
      || [[ ! -s "$f.part" ]]; then
    rm -f "$f.part"; return 1
  fi
  mv -f "$f.part" "$f"
  echo "$f"
}

# qd_api_dump_prune: keeps the newest QD_DUMPS_KEEP dumps. Called only after a step-down ran, so refused runs (whose
# dump is removed) never push out the dump of an earlier real step-down.
qd_api_dump_prune() {
  # shellcheck disable=SC2012  # names are fixed: api-<UTC stamp>.dump
  ls -1t "$QD_ROOT/backups/pre-step-down"/api-*.dump 2>/dev/null | tail -n +"$((QD_DUMPS_KEEP + 1))" \
    | while IFS= read -r old; do rm -f -- "$old"; done || true
}

# qd_detached <command> [args...]: run an external command in a session of its own where setsid exists (the host), so
# a signal sent to the terminal's process group (Ctrl-C, a hangup) does not reach it; elsewhere, run it as it is.
qd_detached() {
  if command -v setsid >/dev/null 2>&1; then setsid --wait "$@"; else command "$@"; fi
}

# The switch log of qd-deploy and qd-rollback. Checked before anything changes, so a log that cannot be written refuses
# with nothing changed.
qd_switch_log_ok() {
  { install -d -m 0755 "$QD_DEPLOY_LOG" && : >>"$QD_DEPLOY_LOG/switch.log"; } 2>/dev/null
}

# qd_finish_from_here <first line>: from the first change on, a deploy or rollback finishes whatever happens to the
# session that started it (a dropped SSH or Cloud Shell session, Ctrl-C). An undo started by an interrupt would have
# to step the api schema down from inside a trap and would undo a run that was about to pass; finishing needs no
# recovery of its own. So INT, TERM, HUP, QUIT and TSTP are ignored from here (only SIGKILL from another shell stops
# it: rollback-drill.md), and every command started later inherits that; docker and timeout, which listen for those
# signals again, run in a session of their own (qd_detached), out of reach of the terminal; and the output goes to
# the switch log, the terminal staying on fd 3 for qd_say. A run that then ends other than through qd_done (an
# unexpected failure under set -e: a full disk while a release file is written) is recorded `aborted` and paged
# URGENT on its way out. Calling it again does nothing. Fails, with nothing changed, when the log cannot be written.
#   qd_finish_from_here <app> <deploy|rollback> <first line> [<from ref> <to ref>]
qd_finish_from_here() {
  [[ -n "${_qd_finishing:-}" ]] && return 0
  qd_switch_log_ok || return 1
  _qd_app="$1" _qd_action="$2" _qd_from="${4:-}" _qd_to="${5:-}"; shift 2
  # PIPE: a terminal line into a pipe whose reader is gone must not end the run; TTIN/TTOU: nor a background read or
  # write to the terminal.
  trap '' INT TERM HUP QUIT TSTP PIPE TTIN TTOU
  trap _qd_on_exit EXIT
  # shellcheck disable=SC2317,SC2329  # used by the functions above from here on (older shellcheck: SC2317)
  docker() { qd_detached docker "$@"; }
  # shellcheck disable=SC2317,SC2329
  timeout() { qd_detached timeout "$@"; }
  { exec 3>&1; } 2>/dev/null || exec 3>&-   # a closed stdout must not end the run (set -e); qd_say then fails
  # Writes to a terminal that may be gone run in a subshell: a failed builtin echo leaves its text in bash's buffer,
  # and it came out with a later write (seen: in the page's token read, so the page was refused).
  ( echo "$QD_PROG: $1; it finishes even if this session ends. Progress: $QD_DEPLOY_LOG/switch.log" ) 2>/dev/null || true
  exec >>"$QD_DEPLOY_LOG/switch.log" 2>&1
  _qd_finishing=1
}

_qd_finishing="" _qd_done=""

# qd_say <text>: a line for whoever started the run, if they can still read it (fails when they cannot).
qd_say() { ( echo "$QD_PROG: $*" >&3 ) 2>/dev/null; }   # a subshell: see qd_finish_from_here

# qd_done <exit code>: the end of a run after qd_finish_from_here that recorded and paged its own outcome.
qd_done() { _qd_done=1; exit "$1"; }

# shellcheck disable=SC2317,SC2329  # the EXIT trap of qd_finish_from_here
_qd_on_exit() {
  local rc=$?
  [[ -n "${_qd_done:-}" ]] && return 0
  set +e
  qd_log "$(qd_now_utc) the $_qd_action of $_qd_app stopped part-way: an unexpected failure (exit $rc)"
  local schema=""
  [[ "$_qd_app" == api ]] && schema=" The api schema may already be stepped down; a dump from just before is in /srv/quantdesk/backups/pre-step-down (rollback-drill.md, api section)."
  qd_record "$_qd_app" "$_qd_action" aborted "$_qd_from" "$_qd_to" "exit $rc"
  QD_PAGE_DANGER="$(qd_down_word "$_qd_app")" qd_page "$_qd_app: $_qd_action stopped part-way" "qd-$_qd_action stopped on an unexpected failure (exit $rc) after its first change: $_qd_app may be stopped, and its release files may name either image. Run sudo qd-status and read /srv/quantdesk/deploy/switch.log (rollback-drill.md).$schema If anything is open at the broker, follow kill-and-flatten.md." 5
  qd_say "the $_qd_action of $_qd_app stopped part-way: an unexpected failure (exit $rc; details in $QD_DEPLOY_LOG/switch.log)"
  return 0
}

# qd_wait_api_jobs: wait up to QD_JOB_WAIT_S for the api's own jobs to end (the step-down shares their service and
# address). 0 when none runs; 1 when one still runs; 2 when Docker cannot be asked.
qd_wait_api_jobs() {
  local waited=0 running
  while :; do
    running=$(qd_docker_quick ps -q --filter "name=^qd-api-" 2>/dev/null) || return 2
    [[ -z "$running" ]] && return 0
    (( waited >= QD_JOB_WAIT_S )) && return 1
    sleep 5; waited=$((waited + 5))
  done
}

# qd_api_step_down <head>: with the api stopped, the image releases/api.env names now runs `downgrade <head>`, as a
# one-off of compose service `job` (the api image with the api's database secret and settings, restart "no", no
# healthcheck). 0 done; 1 failed (the api is left stopped: the caller restarts what it needs). Run qd_api_dump first.
qd_api_step_down() {
  local -a args=()
  local a
  local jobs stopped
  # Checked again right here: an api job (jwks-refresh is hourly) may have started since the caller looked.
  if ! jobs=$(qd_docker_quick ps -q --filter "name=^qd-api-" 2>/dev/null) || [[ -n "$jobs" ]]; then
    qd_log "an api job is running, or Docker cannot say: no step-down"
    return 1
  fi
  qd_stop_service api
  if ! stopped=$(qd_compose_quick qd-platform ps -q api 2>/dev/null) || [[ -n "$stopped" ]]; then
    qd_log "the api did not stop; no step-down"
    return 1
  fi
  while IFS= read -r a; do args+=("$a"); done < <(qd_compose_args qd-platform)
  qd_docker_quick rm -f qd-stepdown-api >/dev/null 2>&1 || true
  if ! timeout -k 10 "$QD_STEPDOWN_S" docker "${args[@]}" run --rm --no-deps --name qd-stepdown-api job downgrade "$1" \
      </dev/null; then
    qd_docker_quick rm -f qd-stepdown-api >/dev/null 2>&1 || true
    qd_log "the schema step-down to $1 failed"
    return 1
  fi
  qd_log "schema stepped down to $1"
}

# ---- the night's automatic arming (qd-arm-decide, qd-auto-arm) ----------------------------------------------------
# The decision's items, in the order they are written. Green is every one of them true, exactly; an item that was not
# measured is red. One list for the step that writes the decision and the unit that reads it back.
QD_ARM_ITEMS="session_today previous_reconcile_ok last_score_ok no_reconcile_block no_latch no_kill no_off_file not_suspended pager_passed_today gateway_ready reconcile_clean bot_running arm_window_check_passed pipeline_check_passed account_flat no_working_order figures_match images_approved deploy_lock_free disk_ok clock_ok"
# Every code the api, core and the order service can refuse an arming with; tests/fixtures/arm-codes.json says where each
# comes from. Only these are ever shown or stored: a symbol or an account number has the shape of a code too.
QD_ARM_CODES="ACCOUNT_DENYLISTED ACCOUNT_IS_PAPER ACCOUNT_MISMATCH ACCOUNT_NOT_PAPER ACCOUNT_POLICY_INVALID ACCOUNT_POLICY_UNREADABLE ACCOUNT_REF_NOT_ALLOWED ACCOUNT_UNREADABLE AHEAD_OF_CLOCK ALREADY_ARMED ALREADY_ATTEMPTED ARM_AFTER_1630_ET ARM_EXPIRED ARM_INVALID ARM_NOT_SAME_NY_DAY ARM_NOT_STARTED ARM_REFUSED ARM_TAKE_REPORT_FAILED ARM_TAKE_REPORT_REFUSED ARM_TOO_LONG ARM_ZERO_LIMIT ATTEMPT_AHEAD ATTEMPT_UNREADABLE AUDIT_BROKEN AUDIT_UNAVAILABLE AUTO_ACTOR_UNKNOWN AUTO_ENV_NOT_ALLOWED AUTO_FIGURES_DIFFER AUTO_FIRST_NIGHT_ONE_ENTRY AUTO_ISSUED_BEFORE_STOP AUTO_ISSUED_BEFORE_YES AUTO_MARK_UNREADABLE AUTO_MARK_UNWRITABLE AUTO_NIGHT_NOT_CLEAN AUTO_NIGHT_UNREADABLE AUTO_NIGHT_UNWRITABLE AUTO_NOT_GRANTED AUTO_NOT_PAPER AUTO_NOT_SERVING AUTO_NOT_TODAY AUTO_NOT_WIRED AUTO_PAST_DEADLINE AUTO_RESTART AUTO_SECOND_TODAY AUTO_STATE_UNREADABLE AUTO_SUSPENDED AUTO_SUSPEND_UNWRITTEN AUTO_TAKE_UNREPORTED AUTO_UNCONFIRMED AUTO_UNREADABLE AUTO_WINDOW BAD_DATE BAD_RANGE BUDGET_ABOVE_CEILING CALENDAR_NOT_COVERED CALENDAR_UNAVAILABLE CLOCK_NAIVE CLOCK_SKEW CONTRACT_MISMATCH DECISION_ACCOUNT_DIFFERS DECISION_FIGURES_DIFFER DECISION_NOT_TODAY DECISION_RED DECISION_SESSION_DIFFERS DECISION_STALE DISARMED DUPLICATE_ENGINE ENTITLEMENT_LOST ENV_MISMATCH EXPIRES_IN_PAST FALLBACK_JOURNAL_MISSING FIGURES_CHANGED GRANT_INVALID GRANT_REFUSED GRANT_STOPPED GROSS_ABOVE_CEILING INTERNAL INVALID JOURNAL_FAILURE JOURNAL_UNREADABLE KEYS_UNAVAILABLE KEY_SCOPE KILL KILL_CHANGED KILL_CLEAR_FAILED KILL_CLEAR_REFUSED KILL_IN_FORCE KILL_NOT_LOWER KILL_NOT_NAMED KILL_SINCE_GRANT KILL_SINCE_ISSUE KILL_SINCE_LAST_POLL KILL_UNREADABLE KILL_WOULD_LOWER KILL_WRITE_FAILED LATCH LEASE_NOT_HELD LIVE_FLAG_INVALID MACHINE_KEY_REFUSED MARKET_DATA_UNREACHABLE NIGHT_NOT_ENDED NIGHT_UNREADABLE NOT_ARMED NOT_FLAT NOT_SEEN_TO_ITS_END NOT_TAKEN_BY_DEADLINE NO_DECISION NO_GRANT NO_READINESS NO_SESSION_TODAY NO_SNAPSHOT OWNER OWNER_DISARMED PAGE_LOSS_NOT_KNOWN PAGE_LOST PER_DAY_LOSS_ABOVE_CEILING PER_TRADE_LOSS_ABOVE_CEILING PER_WEEK_LOSS_ABOVE_CEILING POSITIONS_ABOVE_CEILING POSITIONS_UNREADABLE PROTECT_MISSING READINESS_INVALID RECONCILE_MISMATCH RECONCILE_NOT_CLEAN RECORD_INVALID RESULT_UNKNOWN SCOPES_UNAVAILABLE SETTINGS_CHANGED STEP_UP_INVALID STEP_UP_LOCKED STEP_UP_MISSING STEP_UP_REFUSED STEP_UP_REUSED STEP_UP_SPENT STEP_UP_UNAVAILABLE STOP_NOT_BEFORE_EXIT STOP_SINCE_REQUEST SUSPENDED TAKE_REFUSED TOO_LARGE TOTAL_BUDGET_ABOVE_CEILING UNAUTHORIZED UNKNOWN_ACCOUNT_REF UNKNOWN_ENGINE UPSTREAM_SHAPE"
QD_ARM_DIR="$QD_ROOT/auto-arm"
QD_ARM_DECISIONS="$QD_ARM_DIR/decisions"     # root's; 0755 and files 0644: other accounts read it, none writes it
QD_ARM_STATE="$QD_ARM_DIR/state"             # root's alone (0700): the once-a-night marks. On the data disk, not in
                                             # QD_RUN: that is a tmpfs, and a reboot must not forget a request made
QD_ARM_SUSPENDED="$QD_ARM_DIR/suspended"     # root's own marker: a session with no reconcile result at all (qd-arm-decide)
QD_ARM_FRESH_S=60                            # a live document older than this is stale (the gateway's own rule)
QD_ARM_AHEAD_S=5                             # ... and one stamped further ahead of the clock than this is not believed

# qd_arm_alone: one run at a time. Takes the night's one lock for this process, on descriptor 7, held until it ends;
# taken before anything is read or removed. The holder writes its process id and its name into the lock file: qd-arm-decide, when
# qd-auto-arm itself started it, finds its parent's id and that name there and shares the descriptor it inherited;
# nothing else ever shares it, and qd-arm-decide started by hand during a night does not get the lock. Returns 1 when
# another run holds the lock, 2 when the lock cannot be made (then there is no night either). What a run starts and may outlive it (a sleep, a container's client) is started with
# 7>&-, so that a run that was killed leaves no lock behind.
qd_arm_alone() {
  local lock="$QD_RUN/auto-arm.lock"
  if [[ "$QD_PROG" == qd-arm-decide && -f "$lock" && ! -L "$lock" \
        && "$(sed -n 1,2p "$lock" 2>/dev/null)" == "$PPID"$'\n'qd-auto-arm ]] && { : >&7; } 2>/dev/null; then
    flock -n 7 && return 0
    return 1
  fi
  install -d -m 0755 "$QD_RUN" 2>/dev/null || return 2
  [[ ! -L "$lock" ]] && ( : >> "$lock" ) 2>/dev/null || return 2
  exec 7>>"$lock"
  flock -n 7 || return 1
  printf '%s\n%s\n' "$$" "$QD_PROG" > "$lock" 2>/dev/null || return 2
}
# qd_arm_night_runs: is the run that holds the lock the night's own (qd-auto-arm, and alive)? That one makes the night's
# outcome. Any other holder (a decision made by hand, or what a killed run left behind) makes none.
qd_arm_night_runs() {
  local pid="" prog=""
  { read -r pid; read -r prog; } 2>/dev/null < "$QD_RUN/auto-arm.lock" || true
  [[ "$prog" == qd-auto-arm && "$pid" =~ ^[1-9][0-9]*$ ]] && kill -0 "$pid" 2>/dev/null
}

# jq: qd_epoch reads an ISO-8601 time with an offset (Z or +hh:mm), fractions dropped, as seconds; null for anything
# else (a time without an offset is not a time). qd_nyday is the New York date of such seconds: run jq with
# TZ=America/New_York for it.
# shellcheck disable=SC2016  # jq's own $m and $b
QD_JQ_TIME='
def qd_epoch:
  if type != "string" then null
  else (capture("^(?<d>[0-9]{4}-[0-9]{2}-[0-9]{2})T(?<t>[0-9]{2}:[0-9]{2}:[0-9]{2})(\\.[0-9]{1,9})?(?<z>Z|[+-][0-9]{2}:[0-9]{2})$") // null) as $m
    | if $m == null then null
      else (try ($m.d + "T" + $m.t + "Z" | fromdateiso8601) catch null) as $b
        | if $b == null then null
          elif $m.z == "Z" then $b
          else $b - ((if $m.z[0:1] == "-" then -1 else 1 end) * (($m.z[1:3] | tonumber) * 3600 + ($m.z[4:6] | tonumber) * 60))
          end
      end
  end;
def qd_nyday: strflocaltime("%Y-%m-%d");
'

# qd_ny_now: New York's date and time, read now, in one call. Sets QD_NY_DAY (YYYY-MM-DD), QD_NY_SOD (seconds since
# New York's midnight) and QD_NY_EPOCH. Fails, and sets nothing usable, when the time cannot be read or is not New
# York's (a host without the zone data answers in UTC).
qd_ny_now() {
  local now
  QD_NY_DAY=""; QD_NY_SOD=""; QD_NY_EPOCH=""
  now=$(TZ=America/New_York date '+%F %H%M%S %Z %s' 2>/dev/null) || return 1
  [[ "$now" =~ ^([0-9]{4}-[0-9]{2}-[0-9]{2})\ ([0-2][0-9])([0-5][0-9])([0-5][0-9])\ E[SD]T\ ([0-9]{9,11})$ ]] || return 1
  QD_NY_DAY="${BASH_REMATCH[1]}"
  QD_NY_SOD=$(( 10#${BASH_REMATCH[2]} * 3600 + 10#${BASH_REMATCH[3]} * 60 + 10#${BASH_REMATCH[4]} ))
  QD_NY_EPOCH="${BASH_REMATCH[5]}"
}

# qd_json_one <file, or - for the input> <jq program> [jq options...]: runs the program, raw, in New York's zone and
# bounded, on the ONE JSON document of the file. A file with none, or with a second one after it, fails: no reader takes
# the first of two. A key given twice in one object is not seen (jq keeps the last): our own services write these files.
qd_json_one() {
  local file="$1" program="$2"
  shift 2
  program='(if length == 1 then .[0] else error("not one document") end) | '"$program"
  if [[ "$file" == - ]]; then TZ=America/New_York timeout -k 2 10 jq -rs "$@" "$program" 2>/dev/null
  else TZ=America/New_York timeout -k 2 10 jq -rs "$@" "$program" "$file" 2>/dev/null; fi
}

QD_DAY_RE='^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
QD_ARM_CALENDAR_URL=http://172.30.0.21:8081/calendar     # market-data's fixed address (compose/qd-market-data.yaml)
# qd_arm_calendar <day>: prints {"word": closed|half|full|unknown|silent, "close": ..., "prev": ...}. closed, half and full
# only from a whole, valid answer: the asked range echoed, covers reaching today, every row dated, rows BEFORE today
# (and after it, for closed: a calendar whose rows stop short of today shows no row today as well). half and full
# need exactly one row today, with a boolean half_day and a close that is a time with an offset, on today's New York
# date and not later than 16:00 New York (the api ends the arming at that close and refuses any other); close_at is
# that close in seconds. full needs a close at 16:00 exactly: a row that says "no half day" and closes earlier disagrees
# with itself, and is unknown. When only today's own row is bad, "unknown" comes with "prev": the rest of the answer is
# good, and the session before today is known. It never comes with a close or with the lists below. 12 s: market-data
# asks execution for the broker's time first, and gives it 10 s.
# For closed, half and full also "days", every session of the answer, "full", those that were not half days, and "since",
# the first day the answer covers: null, all three, when a row does not say which it was.
qd_arm_calendar() {
  local day="$1" range from to out
  range=$(jq -nr --arg d "$day" '$d | strptime("%Y-%m-%d") | mktime | (. - 604800, . + 604800)
                                 | strftime("%Y-%m-%d")' 2>/dev/null) || { echo '{"word":"unknown"}'; return; }
  from=$(sed -n 1p <<<"$range"); to=$(sed -n 2p <<<"$range")
  [[ "$from" =~ $QD_DAY_RE && "$to" =~ $QD_DAY_RE ]] || { echo '{"word":"unknown"}'; return; }
  out=$(curl -s --max-time 12 -w '\n%{http_code}' "$QD_ARM_CALENDAR_URL?start=$from&end=$to" 2>/dev/null </dev/null) \
    || { echo '{"word":"silent"}'; return; }
  [[ "${out##*$'\n'}" == 200 ]] || { echo '{"word":"silent"}'; return; }
  # shellcheck disable=SC2016  # jq's own variables
  printf '%s' "${out%$'\n'*}" | qd_json_one - "$QD_JQ_TIME"'
    def isdate: type == "string" and test("^[0-9]{4}-[0-9]{2}-[0-9]{2}$");
    if type == "object" and .start == $s and .end == $e
       and (.covers | type) == "object" and (.covers.start | isdate) and (.covers.end | isdate)
       and .covers.start <= $d and $d <= .covers.end
       and (.sessions | type) == "array" and all(.sessions[]; type == "object" and (.date | isdate))
    then .sessions as $all | .covers.start as $since
      | [.sessions[] | select(.date == $d)] as $today
      | ([.sessions[] | select(.date < $d) | .date] | max) as $prev
      | (if $prev == null then {word: "unknown"}
        elif ($today | length) == 0 then
          (if any(.sessions[]; .date > $d) then {word: "closed"} else {word: "unknown"} end)
        elif ($today | length) == 1 and ($today[0].half_day | type) == "boolean" then
          ($today[0].close | qd_epoch) as $at
          | (if $at != null then $at | strflocaltime("%H%M%S") else null end) as $hms
          | if $at != null and ($at | qd_nyday) == $d
               and (if $today[0].half_day then $hms <= "160000" else $hms == "160000" end)
            then {word: (if $today[0].half_day then "half" else "full" end), close: $today[0].close, close_at: $at,
                  prev: $prev}
            else {word: "unknown"} end
        else {word: "unknown"} end)
      | if .word == "unknown" and $prev != null and ($today | length) > 0 then . + {prev: $prev} else . end
      | if .word != "unknown" and all($all[]; (.half_day | type) == "boolean")
        then . + {days: [$all[].date], full: [$all[] | select(.half_day | not) | .date], since: ([$s, $since] | max)}
        else . end
    else {word: "unknown"} end' -c --arg d "$day" --arg s "$from" --arg e "$to" || echo '{"word":"unknown"}'
}

# ---- the score lock: the last armed session's result, and the owner's approval of one night after it.
# Research writes one result a full session, once (its rehearsal/armed_job.py; the evening's qd-rehearsal runs it), with
# one of five verdicts. The folder is research's own: a link is refused at every level below $QD_ROOT, never followed.
QD_ARM_SCORES="$QD_ROOT/research/research/reports/armed/options_clone"
QD_ARM_SCORE_RECORDS="QD-EXP-0004 QD-EXP-0005"   # the records whose verdicts are known here; another's is not readable
QD_ARM_SCORE_MAX=1000000                         # bytes; a larger file is not read
QD_ARM_SCORES_BACK=60                            # results looked through, newest first
QD_ARM_APPROVALS="$QD_ARM_DIR/approvals"         # root's alone (0700): the owner's records, one a night
QD_ARM_APPROVAL_DAYS=4                           # an approval is given at most this many days before its night: the longest
                                                 # stretch from one session to the next

# qd_arm_scores_seen: ok, missing (not made yet) or unreadable, for the folder of the results.
qd_arm_scores_seen() {
  local d="$QD_ROOT" part
  for part in research research reports armed options_clone; do
    d="$d/$part"
    [[ ! -L "$d" ]] || { echo unreadable; return 0; }
    [[ -e "$d" ]] || { echo missing; return 0; }
    [[ -d "$d" && -r "$d" && -x "$d" ]] || { echo unreadable; return 0; }
  done
  echo ok
}

# qd_arm_score <session>: prints "<pass|fail|insufficient|not_armed|closed> <sha256 of the file>", "missing" or
# "unreadable". A word of the file is never copied. A verdict counts only in a document that is that session's, of a
# record known here, and that does not contradict itself: a pass was armed all through, with every check R1 to R6 PASS and
# nothing unexplained; not_armed had no arming. The bytes that were judged are the bytes that were hashed.
qd_arm_score() {
  local f="$QD_ARM_SCORES/$1.json" size was now word
  if [[ -L "$f" ]]; then echo unreadable; return 0; fi
  [[ -e "$f" ]] || { echo missing; return 0; }
  [[ -f "$f" && -r "$f" ]] || { echo unreadable; return 0; }
  size=$(wc -c < "$f" 2>/dev/null | tr -d ' ') || size=""
  if [[ ! "$size" =~ ^[0-9]{1,7}$ ]] || (( size > QD_ARM_SCORE_MAX )); then echo unreadable; return 0; fi
  was=$(timeout -k 2 10 sha256sum < "$f" 2>/dev/null) || was=""
  # shellcheck disable=SC2016  # jq's own variables
  word=$(qd_json_one "$f" '
    ($records | split(" ")) as $known
    | if type != "object" or .day != $d or (.experiment | IN($known[]) | not) then "unreadable"
      elif .verdict == "closed" then "closed"
      elif has("experiment_state") then "unreadable"
      elif .verdict == "not_armed" and .armed == "none" then "not_armed"
      elif .verdict == "fail" or .verdict == "insufficient" then .verdict
      elif .verdict == "pass" and .armed == "armed" and (has("disarm") or has("insufficient") | not)
           and (.checks | type) == "object" and ([.checks["R1", "R2", "R3", "R4", "R5", "R6"]] | all(. == "PASS"))
           and (.runs | type) == "array" and all(.runs[]; type == "object" and .status == "explained") then "pass"
      else "unreadable" end' --arg d "$1" --arg records "$QD_ARM_SCORE_RECORDS") || word=unreadable
  now=$(timeout -k 2 10 sha256sum < "$f" 2>/dev/null) || now=""
  was="${was%% *}" now="${now%% *}"
  [[ "$was" =~ ^[0-9a-f]{64}$ && "$was" == "$now" ]] || word=unreadable
  case "$word" in
    pass|fail|insufficient|not_armed|closed) echo "$word $was" ;;
    *) echo unreadable ;;
  esac
}

# qd_arm_half_day <half day>: did an arming of execution's touch that New York day? A half day is never scored, so an
# armed one has nobody's verdict. Prints quiet, armed or unreadable, from execution's own journal, the authority on it
# (qd-rehearsal reads the same rows): an `arm` record of any env, from issued_at to expires_at. One whose times cannot be
# read may be that day's: armed. The whole journal must be whole, and begin before that day. 20 s at most.
qd_arm_half_day() {
  local dir="$QD_ROOT/execution/journal" got
  local f="$dir/execution.jsonl"
  if [[ -L "$QD_ROOT/execution" || -L "$dir" || -L "$f" || ! -f "$f" || ! -r "$f" ]]; then echo unreadable; return 0; fi
  # shellcheck disable=SC2016  # jq's own variables
  got=$(TZ=America/New_York timeout -k 2 20 jq -Rnr --arg d "$1" "$QD_JQ_TIME"'
    reduce (inputs | (fromjson? // null)) as $r ({n: 0, bad: false, armed: false};
      .n += 1
      | if ($r | type) != "object" then .bad = true else . end
      | if .n == 1 and .bad == false then
          (($r.ts | qd_epoch) as $t | if $t == null or ($t | qd_nyday) >= $d then .bad = true else . end) else . end
      | if .bad == false and $r.schema == "quantdesk/control@1" and $r.type == "arm" then
          ($r.issued_at | qd_epoch) as $from | ($r.expires_at | qd_epoch) as $to
          | if $from == null or $to == null or (($from | qd_nyday) <= $d and ($to | qd_nyday) >= $d) then .armed = true
            else . end
        else . end)
    | if .n == 0 or .bad then "unreadable" elif .armed then "armed" else "quiet" end' "$f" 2>/dev/null) || got=unreadable
  case "$got" in quiet|armed) echo "$got" ;; *) echo unreadable ;; esac
}

# qd_arm_last_score <night> <qd_arm_calendar's answer>: which result that night rests on. Prints "<word> <session, or ->
# <sha256, or ->":
#   pass, fail, insufficient, closed   the newest session before the night that is not `not_armed`
#   not_scored    a full session with no result comes first: nobody knows how it went
#   half_day_armed  a half day that execution was armed on comes first: it is never scored, so nobody judged it
#   unreadable    a result that is not whole, or of a day with no session, comes first, or a half day of which execution's
#                 journal does not say whether it was armed, or the folder or (session "calendar") the calendar cannot be read
#   too_old       a pass from before the days the calendar covers: whether a session since then has no result cannot be seen
#   never_scored  no armed session has a result
# not_armed is walked past: it neither blocks nor clears what is before it. `closed` is not: the closing report stands in
# the place of that day's one result and is written before the day is looked at, so the session may have been armed. A half
# day that was not armed is walked past; a result filed under one is judged all the same. Before the days the calendar
# covers nothing can be checked, and nothing there is green.
qd_arm_last_score() {
  local night="$1" since full days found names="" f d got word sha n=0
  full=$(jq -r --arg n "$night" '.full | if type == "array" then ([.[] | select(. < $n)] | join(" ")) else error("no days") end' \
    <<<"$2" 2>/dev/null) || { echo "unreadable calendar -"; return 0; }
  days=$(jq -r --arg n "$night" '[.days[] | select(. < $n)] | join(" ")' <<<"$2" 2>/dev/null) \
    || { echo "unreadable calendar -"; return 0; }
  since=$(jq -r '.since // ""' <<<"$2" 2>/dev/null) || since=""
  [[ "$since" =~ $QD_DAY_RE ]] || { echo "unreadable calendar -"; return 0; }
  found=$(qd_arm_scores_seen)
  [[ "$found" != unreadable ]] || { echo "unreadable - -"; return 0; }
  if [[ "$found" == ok ]]; then
    for f in "$QD_ARM_SCORES"/*.json; do
      [[ -e "$f" || -L "$f" ]] || continue
      d="${f##*/}"; d="${d%.json}"
      [[ "$d" =~ $QD_DAY_RE && "$d" < "$night" ]] && names+=" $d"
    done
  fi
  [[ -n "$names" ]] || { echo "never_scored - -"; return 0; }
  # shellcheck disable=SC2086  # dates, one word each
  while read -r d; do
    (( ++n <= QD_ARM_SCORES_BACK )) || break
    if [[ ! "$d" < "$since" && " $days " != *" $d "* ]]; then echo "unreadable $d -"; return 0; fi
    got=$(qd_arm_score "$d")
    read -r word sha <<<"$got" || true
    case "$word" in
      not_armed) continue ;;
      missing)
        [[ " $full " != *" $d "* ]] || { echo "not_scored $d -"; return 0; }
        case "$(qd_arm_half_day "$d")" in
          quiet) continue ;;
          armed) echo "half_day_armed $d -"; return 0 ;;
          *) echo "unreadable $d -"; return 0 ;;
        esac ;;
      pass) [[ ! "$d" < "$since" ]] || word=too_old
            echo "$word $d $sha"; return 0 ;;
      fail|insufficient|closed) echo "$word $d $sha"; return 0 ;;
      *) echo "unreadable $d -"; return 0 ;;
    esac
  done < <(printf '%s\n' $days $names | sort -ru)
  echo "never_scored - -"
}

# qd_arm_root_only <path>: is it root's, with no right to write for anybody else?
qd_arm_root_only() {
  local got
  got=$(stat -c '%u %a' "$1" 2>/dev/null) || return 1
  [[ "$got" =~ ^0\ [0-7]*[0-7][0145][0145]$ ]]
}

# qd_arm_approved <night> <session> <verdict> <sha256>: does the owner's record allow this one night after exactly this
# result? Prints yes, none (there is no record) or void: a record that is not whole, not root's, of another night, of
# another result, given ahead of the clock or more than QD_ARM_APPROVAL_DAYS days before the night. Reads QD_NY_EPOCH.
# It ends by itself: no other night reads it, and that night's one request is all it can lead to.
qd_arm_approved() {
  local f="$QD_ARM_APPROVALS/$1.json" got
  if [[ -L "$QD_ARM_DIR" || -L "$QD_ARM_APPROVALS" || -L "$f" ]]; then echo void; return 0; fi
  [[ -e "$f" ]] || { echo none; return 0; }
  if [[ ! -f "$f" ]] || ! qd_arm_root_only "$QD_ARM_APPROVALS" || ! qd_arm_root_only "$f"; then echo void; return 0; fi
  # shellcheck disable=SC2016  # jq's own variables
  got=$(qd_json_one "$f" "$QD_JQ_TIME"'
    def day_number: strptime("%Y-%m-%d") | mktime / 86400;
    if type == "object" and .schema == "quantdesk-infra/arm-approval@1" and .night == $n and .session == $s
       and .verdict == $v and .result_sha256 == $h then
      (.approved_at | qd_epoch) as $t
      | $t != null and ($t - $now) <= $ahead and (($n | day_number) - ($t | qd_nyday | day_number) | . >= 0 and . <= $days)
    else false end' --arg n "$1" --arg s "$2" --arg v "$3" --arg h "$4" --argjson now "$QD_NY_EPOCH" \
    --argjson ahead "$QD_ARM_AHEAD_S" --argjson days "$QD_ARM_APPROVAL_DAYS") || got=false
  if [[ "$got" == true ]]; then echo yes; else echo void; fi
}
# qd_arm_verdict_of <word>: the verdict as it stands in the result file; nothing for a word that names no result.
qd_arm_verdict_of() {
  case "$1" in fail|insufficient|closed) echo "$1" ;; pass|too_old) echo pass ;; esac
}

# ---- the off switches: what stops automatic arming by being there. Read by the decision, and by qd-auto-arm again right
# before the request and right before the confirmation. Each prints a word; unreadable is never taken for "not there".
# qd_arm_seen <path>: prints present, absent, or unreadable when its folder cannot be looked into. A link is present.
qd_arm_seen() {
  local d
  d=$(dirname "$1")
  if [[ -L "$d" || ! -d "$d" || ! -r "$d" || ! -x "$d" ]]; then echo unreadable
  elif [[ -e "$1" || -L "$1" ]]; then echo present
  else echo absent; fi
}

# qd_arm_kill: none, in_force (anything in the kill folder but its lock file) or unreadable (no folder is no "none").
qd_arm_kill() {
  local d="$QD_ROOT/control" stray
  if [[ -L "$d" || ! -d "$d" || ! -r "$d" || ! -x "$d" ]]; then echo unreadable
  elif ! stray=$(find "$d" -mindepth 1 -maxdepth 1 ! -name .lock -print -quit 2>/dev/null); then echo unreadable
  elif [[ -n "$stray" ]]; then echo in_force
  else echo none; fi
}

# The names in execution's latch folder, and what each is there: a dated latch ends with its week or its day, a standing
# one only when the owner takes the file away, a book is no latch. The one list; the tests hold it to execution's own
# (risk/latches.py, pinned in tests/fixtures/latch-names.json). engine_<name> ends with its day: any name but
# engine_silent, which is in the list. EVERY OTHER NAME STANDS: a latch this list does not know yet still stops arming.
QD_ARM_LATCHES="week:week day:day correlated:day unprotected:standing stop_slippage:standing engine_silent:standing exit_not_flat:standing sell_refused:standing held_past_close:standing blind_exits:standing database_lost:standing days.json:book stop_slips.json:book"

# qd_arm_latch <day>: prints "none", "unreadable", or "in_force" and then, for one that stands, its name, or "unknown"
# and the file's name (cut to 40 characters, any but A-Za-z0-9.- as _). Several in force: a known standing one is named
# first. Execution makes the folder with the first file it writes there (`durable_write`), so no folder is no latch, but
# only while execution's own folder is there to read. Its half-written files begin with a dot: no latch to it, nor here.
qd_arm_latch() {
  local d="$QD_ROOT/execution/latches" day="$1" week f n x kind one latch=none name=""
  if [[ -L "$d" ]]; then echo unreadable; return 0; fi
  if [[ ! -e "$d" ]]; then
    if [[ "$(qd_arm_seen "$d")" == absent ]]; then echo none; else echo unreadable; fi
    return 0
  fi
  if [[ ! -d "$d" || ! -r "$d" || ! -x "$d" ]]; then echo unreadable; return 0; fi
  week=$(jq -nr --arg d "$day" '$d | strptime("%Y-%m-%d") | mktime | strftime("%G-W%V")' 2>/dev/null) || week=""
  [[ "$week" =~ ^[0-9]{4}-W[0-9]{2}$ ]] || latch=unreadable
  for f in "$d"/*; do
    [[ -e "$f" || -L "$f" ]] || continue
    n="${f##*/}" kind=""
    for x in $QD_ARM_LATCHES; do [[ "$n" != "${x%%:*}" ]] || kind="${x#*:}"; done
    [[ -n "$kind" || "$n" != engine_* ]] || kind=day
    [[ "$kind" != book ]] || continue
    if [[ -z "$kind" ]]; then
      latch=in_force
      [[ -n "$name" ]] || name="unknown $(printf '%s' "$n" | LC_ALL=C tr -c 'A-Za-z0-9.-' '_' | cut -c1-40)"
      continue
    fi
    one=unreadable
    if [[ ! -L "$f" && -f "$f" ]]; then
      # shellcheck disable=SC2016  # jq's own variables
      one=$(qd_json_one "$f" 'if type == "object" and has("key") then
          (.key | tostring) as $key
          | if $k == "standing" or ($k == "week" and $key == $w) or ($k == "day" and $key == $d) then "in_force"
            else "over" end
        else "unreadable" end' --arg k "$kind" --arg d "$day" --arg w "$week") || one=unreadable
    fi
    case "$one" in
      over) ;;
      in_force)
        latch=in_force
        if [[ "$kind" == standing && ( -z "$name" || "$name" == unknown* ) ]]; then name="$n"; fi ;;
      *) [[ "$latch" == in_force ]] || latch=unreadable ;;
    esac
  done
  echo "$latch${name:+ $name}"
}

# qd_arm_their_marker: execution's "automatic arming suspended": present (even empty), absent or unreadable.
qd_arm_their_marker() {
  local f="$QD_ROOT/execution/auto-arm-suspended"
  if [[ "$(qd_arm_seen "$f")" == unreadable || -L "$f" ]]; then echo unreadable
  elif [[ -f "$f" ]]; then echo present
  elif [[ -e "$f" ]]; then echo unreadable
  else echo absent; fi
}

# qd_arm_stops <day>: every off switch, read now. Prints "clear", or each one that is in force or cannot be read as
# <item>=<word>, a standing latch as no_latch=in_force:<its name> ("unknown" for one not in the list). The host's own
# marker needs the api's state to be over, which only the decision reads: a marker it found over, written no later than
# that decision, is still over (a new one has a later time).
qd_arm_stops() {
  local day="$1" out="" got x theirs host ours f="$QD_ARM_DECISIONS/$1.json"
  got=$(qd_arm_seen "$QD_ROOT/options-clone/state/entries_off"); [[ "$got" == absent ]] || out+=" no_off_file=$got"
  got=$(qd_arm_kill); [[ "$got" == none ]] || out+=" no_kill=$got"
  got=$(qd_arm_latch "$day"); read -r got x _ <<<"$got"
  [[ "$got" == none ]] || out+=" no_latch=${got:-unreadable}${x:+:$x}"
  got=$(qd_arm_seen "$QD_ROOT/execution/reconcile_block.json"); [[ "$got" == absent ]] || out+=" no_reconcile_block=$got"
  theirs=$(qd_arm_their_marker)
  if [[ -L "$QD_ARM_DIR" ]]; then ours=unreadable
  else ours=$(qd_arm_seen "$QD_ARM_SUSPENDED"); fi
  if [[ "$ours" == present ]]; then
    host=""
    if [[ -f "$QD_ARM_SUSPENDED" && ! -L "$QD_ARM_SUSPENDED" ]]; then
      host=$(qd_json_one "$QD_ARM_SUSPENDED" "$QD_JQ_TIME"'.ts | qd_epoch // "none"') || host=""
    fi
    # shellcheck disable=SC2016  # jq's own $t
    if [[ ! "$host" =~ ^[0-9]{1,12}$ ]]; then ours=unreadable
    elif [[ "$(qd_json_one "$f" "$QD_JQ_TIME"'.evidence.not_suspended.host == "over" and (.ts | qd_epoch) >= $t' \
        --argjson t "$host")" == true ]]; then ours=absent; fi
  fi
  if [[ "$theirs" == present || "$ours" == present ]]; then out+=" not_suspended=present"
  elif [[ "$theirs" != absent || "$ours" != absent ]]; then out+=" not_suspended=unreadable"; fi
  if [[ -z "$out" ]]; then echo clear; else echo "${out# }"; fi
}

# qd_arm_folders: the folders the requester's container mounts, made before it starts: a folder Docker has to make is
# root's, and the requester (uid 10020) could not write its once-a-night mark in it. The parent is root's, so nobody
# can put a link in the way. Fails when one cannot be made.
qd_arm_folders() {
  local own="$QD_ARM_DIR/requester"
  [[ ! -L "$QD_ARM_DIR" && ! -L "$QD_ARM_DECISIONS" && ! -L "$own" ]] || return 1
  install -d -m 0755 "$QD_ARM_DIR" "$QD_ARM_DECISIONS" 2>/dev/null || return 1
  install -d -m 0700 "$own" 2>/dev/null || return 1
  chown 10020:10020 "$own" 2>/dev/null
}

# qd_arm_state <folder of the helpers>: one read of the api's view of the standing yes and of tonight, made by the
# requester's container with its own key (root holds no api key). Prints the one JSON line it printed, or nothing and
# fails. The line is judged by its reader (fresh, today's, the fields it needs); nothing of it is believed here.
#   {"schema":"quantdesk/auto-arm-state@1","ny_date":"YYYY-MM-DD","ts":"<when the api answered>",
#    "granted":bool,"granted_at":"<when the standing yes was given>"|null,"grant_figures_sha256":"<64 hex>"|null,
#    "night":{"attempted":bool,"refused":bool,"armed":bool,"taken":bool,"judged":bool},
#    "outcome":"pending"|"taken"|"did_not_arm"}      (outcome may be left out; given, it must agree with night,
#    and only it tells an arming taken and let go again, armed false, from one never taken)
# (granted_at left out ends no marker: qd_arm_marker_over.)
qd_arm_state() {
  local out
  qd_arm_folders || return 1
  timeout -k 2 10 docker rm -f qd-execution-auto-arm-state >/dev/null 2>&1 </dev/null 7>&- || true
  out=$(timeout -k 5 60 "$1/qd-job" execution auto-arm-state auto-arm state 2>/dev/null </dev/null 7>&-) || return 1
  out=$(printf '%s\n' "$out" | sed -n '$p')
  if (( ${#out} > 2000 )); then
    qd_log "the requester's state document has ${#out} characters, more than the 2000 taken: not read" >&2
    return 1
  fi
  [[ "$out" == "{"*"}" ]] || return 1
  printf '%s\n' "$out"
}

# qd_arm_market_data: is live market data served now? Asks market-data's /health and prints "<word> <age in seconds, or
# -> <the checks that are not ok...>": "ready" only when the report is at most QD_ARM_FRESH_S old and has exactly one
# each of QD_ARM_DATA_CHECKS, every one of them ok. Otherwise the word of the first that is not: down, degraded, missing,
# unreadable (also one given twice, or a report that is not this one); or stale, or silent (no answer within 5 s).
# The report's other checks (request budget, tape, single routes) cost no night, so its own status is not asked for and
# HTTP 503 counts like 200: market-data answers 503, with the whole report in the body, when any check is down. Any other
# HTTP code is unreadable.
# A stream's "ok" there means only that its socket has not been seen to fail. So when the report is good, and only then,
# qd_arm_streams asks whether both streams have really sent something, and its answer is the answer (5 s more at most).
# market-data stamps `ts` when it is asked, so the age only catches a wrong clock or a stored copy, never old facts: the
# entitlement is probed about every 10 minutes, the calendar may be up to 24 hours old.
QD_ARM_DATA_URL=http://172.30.0.21:8081/health     # market-data's fixed address (compose/qd-market-data.yaml)
QD_ARM_STREAMS_URL=http://172.30.0.21:8081/streams
QD_ARM_DATA_CHECKS="entitlement stream_sip stream_opra halts calendar"     # halts: the halt feed is subscribed
qd_arm_market_data() {
  local out
  out=$(curl -s --max-time 5 -w '\n%{http_code}' "$QD_ARM_DATA_URL" 2>/dev/null </dev/null 7>&-) \
    || { echo "silent -"; return; }
  case "${out##*$'\n'}" in 200|503) ;; *) echo "unreadable -"; return ;; esac
  qd_ny_now || { echo "unreadable -"; return; }
  # shellcheck disable=SC2016  # jq's own variables
  out=$(printf '%s' "${out%$'\n'*}" | qd_json_one - "$QD_JQ_TIME"'
    if type == "object" and .schema == "quantdesk/health@1" and .service == "market-data" and (.checks | type) == "array"
    then
      (.ts | qd_epoch) as $t | .checks as $all
      | if $t == null then "unreadable -"
        elif ($now - $t) > $fresh or ($t - $now) > $ahead then "stale -"
        else
          [$names | split(" ")[] as $n | [$all[] | objects | select(.name == $n) | .status]
           | {n: $n, is: (if length == 0 then "missing" elif length > 1 then "unreadable"
                          elif .[0] == "ok" or .[0] == "degraded" or .[0] == "down" then .[0] else "unreadable" end)}
           | select(.is != "ok")] as $bad
          | "\(if ($bad | length) == 0 then "ready" else $bad[0].is end) \([$now - $t, 0] | max) \([$bad[].n] | join(" "))"
        end
    else "unreadable -" end' --arg names "$QD_ARM_DATA_CHECKS" --argjson now "$QD_NY_EPOCH" \
    --argjson fresh "$QD_ARM_FRESH_S" --argjson ahead "$QD_ARM_AHEAD_S") || out="unreadable -"
  if [[ "$out" == "ready "* ]]; then qd_arm_streams; else echo "${out:-unreadable -}"; fi
}

# qd_arm_streams: is live data arriving? Asks market-data's /streams and prints a line like qd_arm_market_data's. "ready"
# only when the answer is at most QD_ARM_FRESH_S old (served_at) and so is the last message of BOTH streams, sip and opra
# (last_message_at: set by data alone, never by a sign-in or a subscription; null until the first). Otherwise:
#   stale <age> <stream>_no_data    its last message is older than that
#   silent - <stream>_no_data       no message since market-data started
#   missing, unreadable <stream>    the stream, or the time, is not there; not a time, or one ahead of the host's clock
#   silent, unreadable, stale - streams     no answer within 5 s; not HTTP 200 or not this answer; served_at old or ahead
# The word is that of the first stream that is not good; the names are all of them. The clock is read after the answer.
# What it cannot show: WHICH data arrives. The SIP stream also carries every symbol's trading status and price bands, so
# a fresh sip does not prove quotes or trades. On opra there is nothing but quotes and trades of options.
qd_arm_streams() {
  local out
  out=$(curl -s --max-time 5 -w '\n%{http_code}' "$QD_ARM_STREAMS_URL" 2>/dev/null </dev/null 7>&-) \
    || { echo "silent - streams"; return; }
  [[ "${out##*$'\n'}" == 200 ]] || { echo "unreadable - streams"; return; }
  qd_ny_now || { echo "unreadable - streams"; return; }
  # shellcheck disable=SC2016  # jq's own variables
  out=$(printf '%s' "${out%$'\n'*}" | qd_json_one - "$QD_JQ_TIME"'
    if type != "object" then "unreadable - streams"
    else
      . as $doc | (.served_at | qd_epoch) as $t
      | if $t == null then "unreadable - streams"
        elif ($now - $t) > $fresh or ($t - $now) > $ahead then "stale - streams"
        else
          [("sip", "opra") as $n | $doc[$n]
           | if . == null then {n: $n, is: "missing"}
             elif type != "object" then {n: $n, is: "unreadable"}
             elif has("last_message_at") | not then {n: $n, is: "missing"}
             elif .last_message_at == null then {n: "\($n)_no_data", is: "silent"}
             else (.last_message_at | qd_epoch) as $m
               | if $m == null or ($m - $now) > $ahead then {n: $n, is: "unreadable"}
                 elif ($now - $m) > $fresh then {n: "\($n)_no_data", is: "stale", age: ($now - $m)}
                 else empty end
             end] as $bad
          | if ($bad | length) == 0 then "ready \([$now - $t, 0] | max)"
            else "\($bad[0].is) \($bad[0].age // "-") \([$bad[].n] | join(" "))" end
        end
    end' --argjson now "$QD_NY_EPOCH" --argjson fresh "$QD_ARM_FRESH_S" --argjson ahead "$QD_ARM_AHEAD_S") \
    || out="unreadable - streams"
  echo "${out:-unreadable - streams}"
}

# qd_arm_data_from <a line of qd_arm_market_data>: what its word is about, for the decision and the owner's message:
# market_stream when a stream sends no data, market_data for everything else.
qd_arm_data_from() {
  local bad
  read -r _ _ bad _ <<<"$1" || true
  case "$bad" in *_no_data) echo market_stream ;; *) echo market_data ;; esac
}

# qd_arm_marker_over <a suspended marker's text> <the api's state, as text>: the ONE rule by which a marker ends
# (execution ends its own marker by the same rule; qd-arm-decide ends the host's with this). True only when the state
# shows a standing yes (granted exactly true) whose granted_at is LATER than the marker's ts: both times with an
# offset, compared by the second, fractions dropped, so the same second is not later. Everything else is false, and a
# marker that is empty, not one JSON object or without a readable ts therefore never ends this way: the owner removes
# it by hand (docs/runbooks/auto-arm.md). It judges nothing else; that the state is today's and fresh is its caller's
# to check first. Prints nothing; returns 0 (over) or 1.
qd_arm_marker_over() {
  local marker state
  marker=$(printf '%s' "$1" | jq -sc 'if length == 1 and (.[0] | type) == "object" then .[0] else empty end' 2>/dev/null) || return 1
  state=$(printf '%s' "$2" | jq -sc 'if length == 1 and (.[0] | type) == "object" then .[0] else empty end' 2>/dev/null) || return 1
  [[ -n "$marker" && -n "$state" ]] || return 1
  # shellcheck disable=SC2016  # jq's own variables
  if jq -ne --argjson m "$marker" --argjson s "$state" "$QD_JQ_TIME"'
      ($m.ts | qd_epoch) as $marked | ($s.granted_at | qd_epoch) as $granted
      | $s.granted == true and $marked != null and $granted != null and $granted > $marked' >/dev/null 2>&1; then
    return 0
  fi
  return 1
}
