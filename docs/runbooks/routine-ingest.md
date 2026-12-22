# Routine ingest: the cloud routines' second target (owner steps)

The owner's cloud routines (scheduled tasks in the owner's hosted workspace) send their radar and options editions, and the journal, to
the api's `POST /ingest/{doc}` as a second target. This runbook sets up the path. The owner does every step. An agent
never sees, types or stores any value named here, never reaches the host or the GCP project, and never changes
Cloudflare.

Placeholders: `<INGEST_HOSTNAME>` is the new public hostname for ingest (not the console's), and `<CONSOLE_HOSTNAME>`
is the console's. Nothing real goes into this file.

## What the code does today (read from the repositories, not assumed)

| Piece | Fact | Where |
|---|---|---|
| Route | `POST /ingest/radar`, `/ingest/options`, `/ingest/journal` on the api container, port 8000 (uvicorn on 0.0.0.0:8000; the compose file publishes nothing) | quantdesk-api `app.py`, `__main__.py`, `Dockerfile` |
| Who reaches it | Compose service `api` on `qd-internal` (172.30.0.11). `cloudflared` is on `qd-internal` too (172.30.0.13), and `qd-firewall` filters only `qd-egress` and the metadata server, so the tunnel reaches `http://api:8000` as the console does | `compose/qd-platform.yaml`, `bin/qd-firewall` |
| In front of it today | Nothing. The tunnel has one public hostname, `<CONSOLE_HOSTNAME>` → `http://console:3000`. The api has no public hostname yet. That hostname is what this runbook adds | `owner-p1-checklist.md` step 2.5 |
| Auth on `/ingest/*` | Core's HMAC only: `x-qd-key-id`, `x-qd-timestamp` (ten digits, unix seconds) and `x-qd-signature` (`sha256=` and hex HMAC-SHA256 over `<ts>.` plus the body bytes; the key is the hex string's own bytes). The window is ±300 s, and the same key, time and signature is refused a second time (replay guard). Every authentication failure is the same 401 | quantdesk-api `security.py`; quantdesk-core `publish.py` |
| Access on `/ingest/*` | The api does not read `Cf-Access-Jwt-Assertion` on machine routes. A request that Access lets through with a service token (which adds that header) is not refused for it. The Access audience in `api.json` is for the owner's own token only: **`api.json` needs no change** | `security.py` (`machine_auth`), `cfaccess.py` |
| Order of checks | Size cap (3,500,000 bytes, else 413 `TOO_LARGE`), then the signature and replay window, then the scopes file and the key's entry in it (503 `SCOPES_UNAVAILABLE`, 403 `KEY_SCOPE`), then JSON, then whether the key's scope lists this document (403 `KEY_SCOPE`), then the contract (422 `INVALID`), then the clock (more than 600 s ahead: 422 `AHEAD_OF_CLOCK`), then the ordering and the write. Results: 200 `stored` (also when it supersedes a document dated ahead), `duplicate`; 409 `older`, `conflict`, `frozen` (options). A 409 counts as delivered | quantdesk-api `security.py`, `ingest.py`, `ordering.py` |
| The key map | Secret Manager `qd-api-ingest-keys` is a JSON object `{"<key id>": "<key>"}`. It is rendered to `/run/quantdesk/secrets/api/qd_ingest_keys` (uid 10010, 0400) by `qd-render-secrets`, at boot and every 15 minutes (`qd-secrets.timer`). The api mounts that **one file** (a compose file secret is a bind mount of the file), and a render replaces the file. **So a new version reaches the running api only when the api container restarts.** | `secrets/manifest`, `secrets/qd-render-secrets`, `compose/qd-platform.yaml` |
| Scopes | `/srv/quantdesk/api/config/scopes.json`, seen in the container as `/data/config/scopes.json`. The whole **directory** is mounted, and the api reads the file again whenever it changes: **no restart is needed**. The `routine` entry is `{"ingest": ["radar", "options", "journal"]}` (quantdesk-api `config/scopes.example.json`). If the file is broken, **every** machine call gets 503 at once, including execution's snapshots | quantdesk-api `scopes.py`, `filecache.py` |

None of this needs any application code. What is missing is all in the owner's hands: the hostname, the Access
application and service token, the `routine` key in the map (unless it is already there), the api restart, and the
cloud environment's values.

## Timing rules

- **Disarmed.** `sudo qd-status` shows `armed:        no`. The api is the control plane, and a restart drops its
  streams for a few seconds.
- **The api restart (step 7) only outside the deploy window and the 15 minutes before it opens**: not Mon-Fri
  03:45-20:00 New York. That is the deploy window of `qd-lib.sh` (`QD_WINDOW_*`) with its 15-minute lead, the
  stricter reading of `secret-rotation.md` ("How a rotation works", step 4). `qd-deploy` enforces it for a deploy;
  a plain restart is not gated by a script, so this runbook is the gate. On a weekday that means: done by 08:45 UTC
  (03:45 New York; 07:45 UTC in summer time), or after 01:00 UTC (20:00 New York).
- **No api job running** at the restart: `sudo docker ps --filter name=^qd-api- --format '{{.Names}}'` prints nothing.
- **Not at minutes :05-:10 of any hour.** The api's hourly `jwks-refresh` job runs at :07, and other host jobs fire
  around then.
- **Not while `qd-backup` runs**: it starts at 19:30 New York every day. `systemctl is-active qd-backup.service`
  must answer `inactive`. `activating` or `active`: wait. `failed`: the last backup failed; follow
  `backup-restore.md` first, and do this runbook after a good backup.
- **Never `qd-install-units`.** It restarts Docker and every container, and it broke the egress proxy on 20 Dec (#160).
  Nothing in this runbook needs it.
- Steps 2-4 (Cloudflare) and 8 (cloud environment) do not touch the host and can be done at any time. Only step 7
  is bound to the window.

If the 03:45 New York cutoff is missed: do not restart the api inside the window. The routines' first target is not
affected. The second target is refused with 401 until the restart (core's publisher counts a 401 as final), so the
editions of that day do not reach the api. Do step 7 after 20:00 New York.

## Steps

### 1. Read-only: what the host has now

On the host:
```bash
sudo qd-status | grep '^armed:'                                              # armed: no
sudo jq -r 'keys | join(" ")' /run/quantdesk/secrets/api/qd_ingest_keys        # key ids only, never values
sudo jq -c '.keys.routine' /srv/quantdesk/api/config/scopes.json
date -u -d "$(sudo docker inspect -f '{{.State.StartedAt}}' "$(sudo docker compose -p qd-platform ps -q api)")" +%FT%TZ
date -u -d "@$(sudo stat -c '%Y' /run/quantdesk/secrets/api/qd_ingest_keys)" +%FT%TZ
```
Read: `armed:        no`. Then the list of key ids, for example `console gateway-1 market-data-1 options-clone-1`.
The scope line is `{"ingest":["radar","options","journal"]}` or `null`. Last come two UTC times: when the api
started, and when the key file was last rendered.

- `routine` is **not** in the key ids: do steps 5-7.
- `routine` **is** there: the owner set it at P1 (`owner-p1-checklist.md` step 2.8, "routine key"). If you still
  have that exact value, skip step 5 and use it in steps 8 and 9. If you do not, do step 5: the new version
  replaces it.
  If the api's start time is **later** than the file's time, the running api already has the rendered map, and step
  7 is needed only if step 5 runs.
- The scope line is `null`, or lacks one of the three: do step 6.

### 2. The service token (Cloudflare Zero Trust)

Zero Trust → Access → Service credentials (older dashboards: Service auth) → Service Tokens → **Create Service
Token**. Name `qd-routine`, duration 1 year (put the renewal date on your calendar).

Read: the dashboard shows the **Client ID** and **Client Secret** once. Keep the page open until step 9 is done
(steps 8 and 9 both need them). Do not paste them anywhere else. If the page was closed: create a new token and
revoke this one.

### 3. The Access application (before the hostname exists)

Zero Trust → Access → Applications → **Add an application → Self-hosted**.
- Application domain: `<INGEST_HOSTNAME>`, **path empty**. The whole hostname is covered, so no path on it is
  ever outside Access.
- Policy: name `routine-service-token`, **Action: Service Auth**, Include → **Service Token** → `qd-routine`.
  Nothing else: no email rule and no "Allow" policy.
- Identity providers: none is needed (no person signs in here).

Read: the application is listed with one policy, and that policy's action is Service Auth.

Create this **before** step 4: then the hostname is never reachable without the token.

### 4. The tunnel's second public hostname

Zero Trust → Networks → Tunnels → `quantdesk-console` → **Public hostname** (newer dashboards: Published application
routes) → **Add**:

| Field | Value |
|---|---|
| Subdomain / Domain | the parts of `<INGEST_HOSTNAME>` |
| Path | `^/ingest/(radar\|options\|journal)$` |
| Service | Type `HTTP`, URL `api:8000` (that is, `http://api:8000`) |

The Path field holds `^/ingest/(radar|options|journal)$`: plain `|` between the three names. The backslashes in this
file's source are table escaping only; do not type them.

Leave the other settings at their defaults (no TLS options: the hop inside `qd-internal` is plain HTTP, as the
console's is). A request whose path does not match gets the tunnel's catch-all **404**, so `/control/*`, the reads,
`/metrics` and `/livez` are not reachable through this hostname even with the token.

Read: the tunnel lists two hostnames, the console's and this one with its path. The DNS record is created by the
dashboard (proxied). Step 9 proves the path rule.

### 5. The `routine` key: generate it once, add a new version of the map

Generate the key **on your own machine**, straight into the clipboard, in a `bash` shell (macOS opens zsh, whose
`read` differs; type `bash` first). It is never shown. Keep this terminal open for step 9:
```bash
k_rt=$(openssl rand -hex 32); printf '%s' "$k_rt" | pbcopy
```

Add it to the map **in Cloud Shell** (bash; the host's service account can only read secrets). The key reaches `jq`
through its environment (`$ENV.RT`), never as an argument, and `jq` refuses anything but 64 hex characters. The
other ids' keys stay inside the pipe. Nothing is echoed except key ids.
```bash
set -o pipefail
read -rs -p "routine key (paste): " k_rt; echo
gcloud secrets versions access latest --secret=qd-api-ingest-keys | jq -r 'keys | join(" ")'      # before
new=$(gcloud secrets versions access latest --secret=qd-api-ingest-keys | RT="$k_rt" jq -ce '
  if ($ENV.RT | test("^[0-9a-f]{64}$")) | not then error("routine key: not 64 hex")
  elif type == "object" and length > 0 and all(.[]; type == "string" and length > 0)
  then . + {routine: $ENV.RT} else error("map: not an object of non-empty strings") end') \
  && [[ -n "$new" ]] && printf '%s' "$new" | jq -r 'keys | join(" ")'                             # after
```
Read: two lists of ids. **After** equals **before** plus `routine` (or the same list, if `routine` was there
already). If there is no **after** line, or `jq` printed an error: `unset new k_rt` and stop. Nothing has changed yet.

Then write the version (the guard writes nothing unless `new` holds a map that has `routine`), and check it:
```bash
printf '%s' "$new" | jq -e 'type == "object" and (.routine | type == "string")' >/dev/null \
  && printf '%s' "$new" | gcloud secrets versions add qd-api-ingest-keys --data-file=-
unset new k_rt
gcloud secrets versions access latest --secret=qd-api-ingest-keys | jq -r 'keys | join(" ")'
gcloud secrets versions list qd-api-ingest-keys --limit=2      # note both version numbers, for rollback
```
Read: `Created version [N]`, and the same id list as **after**. Note `N` and the previous version `N-1`.

On failure: if `versions add` is refused (permission), nothing changed; sign in as the owner. Never disable or
destroy the newest version to undo one: add another version instead (rollback, below). A disabled newest version
refuses the whole render.

### 6. The `routine` scope (only if step 1 showed it missing)

Edit a copy, check it, and then put it in place in one move. The old file is kept.
```bash
d=/srv/quantdesk/api/config
sudo cp -p "$d/scopes.json" "$d/scopes.json.before-routine"
sudo jq '.keys.routine = {"ingest": ["radar", "options", "journal"]}' "$d/scopes.json" | sudo tee "$d/.scopes.new" >/dev/null
sudo jq -e '.keys | (.routine.ingest == ["radar","options","journal"]) and (keys | length) > 1' "$d/.scopes.new" \
  && sudo chown 10010:10010 "$d/.scopes.new" && sudo chmod 0600 "$d/.scopes.new" && sudo mv -f "$d/.scopes.new" "$d/scopes.json"
sudo jq -r '.keys | keys | join(" ")' "$d/scopes.json"
```
Read: `true`, then the same key ids as before plus `routine`. The api reads the new file on its next machine call;
no restart is needed.

On failure: if `jq -e` printed `false` or an error, `scopes.json` was not touched: `sudo rm -f "$d/.scopes.new"`.
If machine calls answer 503 `SCOPES_UNAVAILABLE` afterwards (`sudo docker compose -p qd-platform logs --since 5m api |
grep scopes_unavailable`), put the old file back at once:
`sudo mv -f "$d/scopes.json.before-routine" "$d/scopes.json"`.

### 7. Render, then restart the api (window rule above)

```bash
sudo qd-status | grep '^armed:'                             # armed:        no
date -u; TZ=America/New_York date                           # outside 03:45-20:00 NY Mon-Fri, not :05-:10
systemctl is-active qd-backup.service                       # inactive
sudo docker ps --filter name=^qd-api- --format '{{.Names}}'  # nothing: no api job running
sudo systemctl start qd-secrets.service
sudo journalctl -u qd-secrets.service --since -5min -o cat | grep 'qd-render-secrets'
sudo jq -e 'type == "object" and all(.[]; type == "string" and length > 0) and has("routine")' \
  /run/quantdesk/secrets/api/qd_ingest_keys >/dev/null && echo "map ok"
sudo docker restart "$(sudo docker compose -p qd-platform ps -q api)"
sleep 40; sudo docker inspect -f '{{.State.Health.Status}}' "$(sudo docker compose -p qd-platform ps -q api)"
```
Read: the render's line names `api/qd_ingest_keys` among the changed files. If the 15-minute timer rendered the
value already, the line says nothing changed, which is fine. Then `map ok`, which is the real check: the api refuses
a map that is not an object of non-empty strings. Then `healthy`. `docker restart` restarts the api container only.
It does not restart Docker or any other container, and it is not `qd-install-units`. The api reads the keys on the
first machine call. Execution's next snapshot, and the probe in step 9, prove that it took them.

On failure:
- The render failed (`qd-alert@qd-secrets.service` pages it): nothing changed in `/run`. Read the unit's journal and
  fix the cause first. The running api still has the old map. Do not restart it.
- No `map ok`: do **not** restart. Roll the key back (rollback 2), render again, and check again.
- After the restart, machine calls answer 503 `KEYS_UNAVAILABLE` (`sudo docker compose -p qd-platform logs --since
  5m api | grep keys_unavailable`): roll the key back at once (rollback 2), render, restart.
- The api is not `healthy` after 2 minutes: `sudo docker compose -p qd-platform logs --since 5m api`, and
  `incident.md`.

### 8. The cloud environment

Use a cloud environment that serves **only** these routines. Environment variables there can be read by anyone and
anything that uses the environment, including the routine's own agent session, so do not share it with other work.
The environment's **Network secrets** feature keeps a value out of the session (the proxy adds it as a header for the
hosts you list). It would suit the two Access headers, but not the HMAC key, which the sender must read to sign.
Moving the Access pair there needs a sender that does not require `QD_ACCESS_*`: a later change, not this runbook.

The routine's settings page → **Cloud environment** → the settings icon → **Edit cloud environment**:

- **Environment variables** (`.env` style, one per line; paste each value from the clipboard or from the Cloudflare
  page, then clear the clipboard: `pbcopy </dev/null`):
  ```
  QD_INGEST_URL=https://<INGEST_HOSTNAME>
  QD_ROUTINE_KEY_ID=routine
  QD_ROUTINE_KEY=<the key from step 5>
  QD_ACCESS_CLIENT_ID=<Client ID from step 2>
  QD_ACCESS_CLIENT_SECRET=<Client Secret from step 2>
  ```
  `QD_INGEST_URL` is the origin only. The sender adds `/ingest/<doc>`.
- **Network access**: `Limited`, and add `<INGEST_HOSTNAME>` under **Allowed domains** (or `Full`). Without it, the
  routine's request ends with `CONNECT tunnel failed, response 403` inside the environment.
- **Save changes.** A scheduled task picks the change up on its next run.

**No value ever goes into a routine's prompt**, a repository, a file in the environment, or a chat. Each scheduled
task that sends must use this environment: check its **Cloud environment** row (Edit → Advanced settings →
General).

Read: the environment lists the five names, and the network row shows the hostname.

### 9. Prove the path end to end (no real data)

Run this in the `bash` terminal of step 5, which still holds `k_rt` (in zsh, `read -p` fails). If step 5 was skipped
or that terminal was closed, the first line asks for the key at a hidden prompt. Paste the two Access values at
hidden prompts too. The probe uses only Python's standard library. A Python without its CA certificates fails TLS
with a traceback; on a python.org build, run its "Install Certificates" command once.
```bash
[[ -n "${k_rt:-}" ]] || { read -rs -p "routine key: " k_rt; echo; }
export QD_INGEST_URL=https://<INGEST_HOSTNAME> QD_ROUTINE_KEY_ID=routine QD_ROUTINE_KEY="$k_rt"
read -rs -p "Access client id: " QD_ACCESS_CLIENT_ID; echo
read -rs -p "Access client secret: " QD_ACCESS_CLIENT_SECRET; echo
export QD_ACCESS_CLIENT_ID QD_ACCESS_CLIENT_SECRET
cat > /tmp/qd-ingest-probe.py <<'PY'
"""qd-ingest-probe: one request to the routine ingest path. Prints the status and who answered, never a value."""
import hashlib, hmac, json, os, sys, time, urllib.error, urllib.parse, urllib.request

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

mode = sys.argv[1] if len(sys.argv) > 1 else "signed"     # signed | no-access | livez
e = os.environ
u = urllib.parse.urlsplit(e["QD_INGEST_URL"])
if u.scheme != "https" or not u.netloc:
    sys.exit("QD_INGEST_URL must be https://<host>")
base, body = f"https://{u.netloc}", b"{}"
h = {"content-type": "application/json", "user-agent": "qd-ingest-probe/1"}
if mode != "no-access":
    h["CF-Access-Client-Id"], h["CF-Access-Client-Secret"] = e["QD_ACCESS_CLIENT_ID"], e["QD_ACCESS_CLIENT_SECRET"]
if mode == "livez":
    req = urllib.request.Request(base + "/livez", headers=h, method="GET")
else:
    ts = str(int(time.time()))
    sig = hmac.new(e["QD_ROUTINE_KEY"].encode(), ts.encode() + b"." + body, hashlib.sha256).hexdigest()
    h.update({"x-qd-key-id": e["QD_ROUTINE_KEY_ID"], "x-qd-timestamp": ts, "x-qd-signature": "sha256=" + sig})
    req = urllib.request.Request(base + "/ingest/radar", data=body, headers=h, method="POST")
try:
    r = urllib.request.build_opener(NoRedirect).open(req, timeout=20)
except urllib.error.HTTPError as err:
    r = err
except (urllib.error.URLError, OSError) as err:
    sys.exit(f"{mode}: no answer ({type(getattr(err, 'reason', err)).__name__})")
status, hdrs = getattr(r, "status", None) or r.code, r.headers
src = "api" if hdrs.get("x-qd-request-id") else "edge"
code = "-"
if src == "api" and "json" in (hdrs.get("content-type") or ""):
    try:
        d = json.loads(r.read(65536))
        code = (d.get("error") or d.get("status") or "-") if isinstance(d, dict) else "-"
    except ValueError:
        pass
print(f"{mode}: HTTP {status} from={src} {code}")
PY
python3 /tmp/qd-ingest-probe.py signed
python3 /tmp/qd-ingest-probe.py no-access
python3 /tmp/qd-ingest-probe.py livez
```
Read, exactly:
```
signed: HTTP 422 from=api INVALID
no-access: HTTP 403 from=edge -        (or 302/401 from=edge: anything from=edge, never from=api)
livez: HTTP 404 from=edge -
```
`signed` proves all of it at once. Access let the token through, the tunnel routed `/ingest/radar` to `api:8000`, the
api knows the `routine` key, the signature verified, and the key's scope lists `radar`. The body `{}` is then refused
by the contract (`/schema: const`), so nothing is stored. `from=api` means the answer carries the api's
`x-qd-request-id`. `no-access` proves that Access guards the hostname. `livez` proves that the path rule keeps the
rest of the api off this hostname. Then clear the values (the probe file holds none, so keep it for a later check):
```bash
unset k_rt QD_ROUTINE_KEY QD_ACCESS_CLIENT_ID QD_ACCESS_CLIENT_SECRET; pbcopy </dev/null
```
On the host, the matching log lines (no values in them):
```bash
sudo docker compose -p qd-platform logs --since 10m api | grep -E '"event":"(auth|ingest)"' | grep -E 'routine|refused' | tail -5
```
Read: an `"outcome":"invalid"` line with `"key_id":"routine"` and `"doc":"radar"`.

| `signed` printed | Meaning | Fix |
|---|---|---|
| `422 from=api INVALID` | Everything works | - |
| `401 from=api UNAUTHORIZED` | The api refused the signature. The host log line `"event":"auth"` gives the `reason` | `unknown_key`: the api does not have `routine` (step 7 not done, or the render did not include it). `bad_signature`: the key in this shell differs from the map (a pasted newline or space; redo step 5 with one value). `stale_or_bad_time`: this machine's clock is off by more than 300 s. `replay`: two runs in the same second; run again |
| `403 from=api KEY_SCOPE` | The key is known, but the scope does not list `radar` | Step 6 |
| `503 from=api SCOPES_UNAVAILABLE` / `KEYS_UNAVAILABLE` | A broken `scopes.json` or key map. **Every machine caller is refused** | Step 6 "On failure", or rollback 2 at once |
| `403` / `401` `from=edge` | Access refused the token | Step 2's values (id and secret swapped or truncated), step 3's policy (action Service Auth, include the token) |
| `302 from=edge` | The policy is a login policy, not Service Auth | Step 3 |
| `404 from=edge` | The tunnel's path rule did not match `/ingest/radar` | Step 4's Path field, exactly as written |
| `502` / `503` / `530` `from=edge` | The tunnel cannot reach `api:8000`, or cloudflared is down | Step 4's service URL; `sudo qd-status`; `sudo docker compose -p qd-platform logs --since 10m cloudflared` |
| A Cloudflare block or challenge page (`from=edge`, `403`) with Access correct | A WAF, Bot Fight Mode or Browser Integrity Check rule caught the request | Security → Events for `<INGEST_HOSTNAME>`; allow this hostname's `/ingest/` path for requests that carry a valid service token |

If `livez` prints `200 from=api`, the path rule is missing: fix step 4 before anything else.

### 10. The first real push

After the routines' next run (radar at 11:12 UTC):
```bash
sudo docker compose -p qd-platform logs --since 30m api | grep '"event":"ingest"' | grep '"key_id":"routine"' | tail -3
```
Read: `"outcome":"stored"` or `"superseded-ahead"` (or `"duplicate"`, `"older"`, `"conflict"`, `"frozen"`, which the sender
also counts as delivered), `"doc":"radar"`. Nothing
there, while the routine reported a send: read the routine's own output for its status code. A connect error inside
the environment is the network allowlist (step 8), and an HTTP code is the table above.

## Rollback

In this order. Each step stands alone.

1. **Cut the path at Cloudflare first.** Tunnels → `quantdesk-console` → delete the `<INGEST_HOSTNAME>` public
   hostname. Then Access → Service Tokens → `qd-routine` → Revoke. Read, from any machine:
   `curl -s -o /dev/null -w '%{http_code}\n' -X POST https://<INGEST_HOSTNAME>/ingest/radar` prints `000` (the name
   no longer resolves) or a Cloudflare error, never a 4xx from the api. `python3 /tmp/qd-ingest-probe.py signed`, if
   kept, prints `no answer` or `from=edge`. Delete the Access application last.
2. **Remove the key: put the version before step 5 back**, as a new version (never disable or destroy the newest
   version: that refuses the whole render). `N-1` is the version step 5 noted. In Cloud Shell:
   ```bash
   set -o pipefail
   old=$(gcloud secrets versions access <N-1> --secret=qd-api-ingest-keys | jq -ce \
     'if type == "object" and length > 0 and all(.[]; type == "string" and length > 0) then . else error("bad map") end') \
     && [[ -n "$old" ]] && printf '%s' "$old" | jq -r 'keys | join(" ")' \
     && printf '%s' "$old" | gcloud secrets versions add qd-api-ingest-keys --data-file=-
   unset old
   ```
   Read: the id list of the old version (without `routine`, unless it was there before step 5), then
   `Created version [...]`. Nothing is written if the old version is not a good map: then take an older one.
   Then on the host, step 7's commands (render, the map check without `and has("routine")`, `docker restart`). Under the timing rules, except when the
   map is broken (503 `KEYS_UNAVAILABLE`): then at once, window or not, because a broken map refuses execution's
   snapshots and every engine's pages.
3. **Remove the scope** (optional, harmless to keep): `sudo mv -f /srv/quantdesk/api/config/scopes.json.before-routine
   /srv/quantdesk/api/config/scopes.json`, only if step 6 made that copy and nothing else changed the file since.
4. **The cloud environment:** delete the five variables, and remove `<INGEST_HOSTNAME>` from Allowed domains.
