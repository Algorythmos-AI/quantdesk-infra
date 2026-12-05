# P1 record: the platform brought up (owner evidence)

The log of [owner-p1-checklist.md](owner-p1-checklist.md) being carried out. This repository is public, so the
record holds **dates, statuses, commits, digests, counts and exit codes only**: never a project id, an address, an
email, a token, an account number or a host name. The owner keeps the raw pastes in their own notes.

Started 2026-11-29 (Sydney). **P1 done 2026-12-05: every checklist row and the four acceptance checks pass.** Each row is ticked only against output the owner pasted after running the step.

## Inputs fixed for P1

Nothing has been released to `main` yet (every `quantdesk-*` `main` is the initial commit and publishes no image),
so P1 runs from the `integration` commits that passed CI on 2026-11-29. From the first Release PR on, `main` only.

| Repository | `integration` commit | Image digest (CI "image" job, pushed manifest) | CI run |
|---|---|---|---|
| quantdesk-infra | `cae6042` (plus this record's PRs) | n/a | [#3](https://github.com/Algorythmos-AI/quantdesk-infra/pull/3) |
| quantdesk-api | `1c03795181f46b6ffd1e6d149ff4c86d6713ec0f` (after the Telegram change; was `0e6d0b8`) | `sha256:ee01ca1ca56ae94e2942b9cfcda8d18ef8cd8e2e024d3c86f78a223d6a69a7b2` | [47455393770](https://github.com/Algorythmos-AI/quantdesk-api/actions/runs/47455393770) |
| quantdesk-console | `0343479419c3c6767a76ad65e5737ca801dc7991` | `sha256:45fc08860b7a132f36b4982d27cbe8c893b1b3deae9dbe1c9309e140786b943c` | [46219656094](https://github.com/Algorythmos-AI/quantdesk-console/actions/runs/46219656094) |
| quantdesk-market-data | `5e82bc68f0d6ecd6d67f72355157a382fb08ef77` (after the Telegram change; was `85cbd0b`) | `sha256:f848ee67470623f950fa39138c877a7ef6df9ca4c1f01a3e657fcaa951ee2973` | [47455425865](https://github.com/Algorythmos-AI/quantdesk-market-data/actions/runs/47455425865) |

The digests were read from each run's `image` job ("Digest in the job summary" step, the pushed manifest, not the
local build digest). Cross-check them against the run's summary page before deploying.

Base images are pinned by digest in `compose/qd-platform.yaml` (postgres 16.16-alpine3.24, ubuntu/squid 7.2,
cloudflared 2026.11.2) and start with `qd-deploy base`.

## Checklist

| # | Step | Status | Evidence (owner's paste, reduced to SAFE facts) | Date |
|---|---|---|---|---|
| 1 | GCP project, IAM, network, VM (bootstrap §0–3, 5–7) | **done** | run 2026-12-05 in the owner's Cloud Shell (owner's request, scripts written to a file and logged). Billing linked to the organisation's existing billing account (open, AUD; link printed `True`); APIs compute, secretmanager, iap, billingbudgets, oslogin enabled; budget "quantdesk monthly" AUD 95 filtered to this project, alerts 50/90/100 %; default compute service account had no Editor role and is disabled; the four `default-allow-*` firewall rules deleted, `allow-ssh-from-iap` (35.235.240.0/20, tcp:22) is the only rule; IAM: one human `roles/owner` plus Google's own service agents. VM `quantdesk-host` (us-east1-b, e2-standard-2, ubuntu-2404-lts-amd64, 60 GB pd-balanced) from `gcp/vm/cloud-init.yaml` at infra `a1384ef`: RUNNING, service account `qd-host-secrets` with scope cloud-platform, secure boot + vTPM + integrity monitoring true, metadata keys `block-project-ssh-keys`, `enable-oslogin`, `user-data`, deletion protection true, ephemeral external address (Cloud NAT decision still pending). Snapshot schedule `qd-daily` (14 days, 23:30 UTC) attached to the boot disk | 2026-12-05 |
| 1c | `cloud-init status` done; Docker disabled; `/srv/quantdesk/*` present | **done (after one fix and a rebuild)** | first boot at infra `a1384ef` failed: the host `cloudflared` apt pin (2026.11.2) was no longer served, so apt refused the whole package list and Docker was never installed (defect 10; fixed in `20812a5`). The VM, still empty, was rebuilt from `20812a5` with the same flags (deletion protection back on, `qd-daily` re-attached). Second boot, checked over IAP with a QuantDesk-only Cloud Shell key (OS Login, the owner's account): `cloud-init status` done, errors none; `/var/lib/quantdesk-bootstrap-done` present; docker `disabled`; docker-ce 5:29.10.1, containerd.io 2.4.2-4, docker-compose-plugin 5.8.1 installed and held; restic, jq installed; no host cloudflared; the 13 `/srv/quantdesk/*` folders present with their owners | 2026-12-05 |
| 2.1 | ntfy topic → `qd-ntfy-topic` | **done; saved by the owner** | 32 hex characters generated on the owner's machine straight into the clipboard (never printed); the owner pastes it into the password manager, the healthchecks ntfy integration and the phone's ntfy subscription | 2026-11-29 |
| 2.2 | healthchecks.io project; 7 checks created, paused | **done (checks, ping key, Telegram integration)** | a new healthchecks.io account (not production's, whose Hobbyist plan was at 19 of 20 checks); project renamed `quantdesk`; the 7 checks of `monitoring/healthchecks.md` created with their slugs, schedules (2 Simple 1 min, 5 Cron) and graces, time zone America/New_York, all 7 paused; the default email integration is attached to each. Ping key created (the page that shows it was not read); On 2026-12-05 the owner chose Telegram over ntfy for these alerts: healthchecks.io's Telegram integration (HealthchecksBot, linked from the owner's phone) is attached to all 7 checks and its test message arrived; the ntfy integration was removed (it had been saved with the entry's name instead of the topic); the sign-up's default check was deleted. Integrations now: email and Telegram, 7 of 7 each. Left for the owner: delete the sign-up's default check, copy the ping key from Settings → API Access into the password manager as `qd-hc-ping-key` | 2026-11-29 |
| 2.3 | R2 `qd-backups` (30 d lock), `qd-anchors` (400 d lock), tokens, restic repo and password | **done; values saved by the owner** | buckets created in the owner's existing Cloudflare account (new buckets, never production's; the doc allows this), Standard class, location hint Eastern North America (the host is in us-east1): `qd-backups` with lock rules `qd-backups-data-30d` (prefix `data/`, 30 days) and `qd-backups-snapshots-30d` (prefix `snapshots/`, 30 days); `qd-anchors` with `qd-anchors-all-400d` (whole bucket, 400 days). Account API tokens `qd-host-backup` (bucket `qd-backups` only) and `qd-host-anchor` (`qd-anchors` only), Object Read & Write, no TTL, no IP filter, both Active in the token list; each was created as the last action in its own tab and the page showing the values was never read. Left for the owner: copy each key id and secret into the password manager (`qd-host-r2-backup-key-id`/`-secret`, `qd-host-r2-anchor-key-id`/`-secret`), the endpoint and restic repository strings, and generate the restic password (`openssl rand -base64 32 \| pbcopy`) | 2026-11-29 |
| 2.4 | GHCR classic token `read:packages` → `qd-host-ghcr-read-token` | **done; saved by the owner** | classic token, scope `read:packages` only, expiry 90 days (2027-02-27; renewal due 2027-02-20 in `secret-rotation.md`), generated as the last action in its tab after the owner confirmed access themselves; the value was not read. The owner copies it into the password manager; the account name goes in `/etc/quantdesk/ghcr-user` at step 4 | 2026-11-29 |
| 2.5 | Cloudflare tunnel `quantdesk-console`, public hostname → `console:3000`, Access app (owner only, short session), AUD tag noted | **done; token saved by the owner, AUD read at step 5** | Zero Trust Free set up on the existing Cloudflare account (no payment). Access application `quantdesk-console` (self-hosted) with policy `quantdesk-owner-only` (include: the owner's main address only; login by one-time PIN), session **6 h** (the dashboard has no 8 h preset); created before the hostname was routed. Tunnel `quantdesk-console` created as the last action in its own tab (token page not read); published route `console.<company domain>` → `http://console:3000`, DNS CNAME created by Cloudflare. Tunnel health notification to the owner's email, for this tunnel only. The tunnel token was put on the owner's clipboard by the page's own Copy button and trimmed locally with nothing printed, saved by the owner, then the clipboard was cleared. Tunnel status Inactive with 1 route (expected until the host's `cloudflared` container runs at step 5). The AUD tag is copied from the application (Additional settings) when `api.json` is written. The team domain for `access.jwks_url` is in the owner's notes | 2026-11-29 |
| 2.6 | TOTP seed → `qd-api-totp-secret`, added to the authenticator | pending | | |
| 2.7 | R2 `qd-md-tape` bucket and token → `qd-market-data-r2-*`, `qd-r2-account-id` | **done; values saved by the owner** | `qd-md-tape` created, Standard class, location hint Eastern North America, no lock (none specified). Account API token `qd-market-data-tape` (`qd-md-tape` only, Object Read & Write) Active; value page not read. The owner copies key id, secret and the account id into the password manager | 2026-11-29 |
| 2.8 | Signing keys and the two maps (5 keys, `qd-execution-engine-keys`, `qd-api-ingest-keys`) | pending | | |
| 2.9 | `/srv/quantdesk/policy/accounts.json` | deferred to P5 by the checklist (no live account yet; no placeholder value is ever written) | | |
| 2b | GitHub: Actions billing; `QD_CORE_READ_TOKEN` (needed once core is private) | pending | | |
| 4s | Bootstrap §4: every required secret name has a version (live-key pair excluded) | **done: 28 of 28 required** | 2026-12-05, run by the owner in Cloud Shell (the agent was refused secret writes by its permission system). Generated in the shell, never displayed: the three database passwords, five signing keys and the two key maps (`gap-hunter-1` in neither map, Options Clone first). Pasted by the owner from the password manager through an editor file that the store script destroyed (`shred -u`): the healthchecks ping key, the R2 account id and the three R2 key pairs, the endpoint, the restic repository and password, the tunnel token and the GHCR token. Byte counts all as expected (e.g. ping key 22, tunnel token 184, R2 secrets 64, restic repository 79). Then, the same day: the Telegram bot (created by the owner with @BotFather; its test page arrived) and its chat id, `ok (46)` and `ok (10)`; the TOTP seed generated in Cloud Shell, stored, shown once and added to the owner's authenticator, then the screen and scrollback wiped (32); the shared Alpaca data pair copied from the paper production's Mac `.env` through the clipboard (26 and 44, the same lengths as the source). A metadata check (no value read) shows an enabled version for every one of the 28 required names. An earlier `qd-ntfy-topic` secret is no longer required and can be deleted | 2026-12-05 |
| 3 | Infra checkout at the `integration` commit on the host | **done** | `/srv/quantdesk/infra` cloned over HTTPS without a credential (the repository is public) and checked out at `20812a5` (detached), working tree clean | 2026-12-05 |
| 4 | `qd-install-units`; firewall chains; `qd-secrets` rendered; networks; metadata block (both fail) | **done** | re-run 2026-12-05 from `ba8ef22` (after defect 11): `qd-install-units` exit 0, 21 timers listed (no Gap Hunter timer: its jobs file is parked); `qd-firewall --check` shows QD-CONTAINERS with the metadata DROP and the egress rules; Docker networks `qd-internal`, `qd-engines`, `qd-egress` present; metadata block: the `qd` user fails (curl 7) and a container on the default bridge times out (curl 28), both as required. `qd-secrets` first refused (defect 12); after the owner created the two live-key secrets empty with the VM's binding it rendered (exit 0): files for api 6, execution 6, market-data 9, host 11, postgres 3, console, cloudflared, gap-hunter and options-clone 1 each; `/etc/quantdesk/paging` root 0600 | 2026-12-05 |
| 5a | `api.json` (with `jwks_url`), `scopes.json` in place, owned 10010, 0600 | **done** | fetched from quantdesk-api `1c03795` and edited with jq (no hand edit): Access team domain, the application's AUD (64 characters), the owner's address, `jwks_url`, `engines` = `options_clone` only, ceilings left at 0, `expected_services` execution and market-data (owner decision); `scopes.json` without `gap-hunter-1`; both 10010:10010 0600 | 2026-12-05 |
| 5b | `restic init`; `qd-deploy base` healthy | **done** | restic repository initialised in `qd-backups`; `qd-deploy base`: postgres, egress-proxy, cloudflared healthy (exit 0) | 2026-12-05 |
| 5c | api `serve --init` (2 journals), `qd-deploy api`, `/readyz` ready, JWKS fetched | **done** | journals `audit-anchors.jsonl` (140 bytes) and `control-fallback.jsonl` (141); `qd-deploy api sha256:ee01ca1c…` exit 0, running/healthy; `/readyz` = ready with database, migrations and journals true; `jwks-refresh` exit 0, `access-jwks.json` written | 2026-12-05 |
| 5d | `qd-deploy console` healthy | **done** | `qd-deploy console sha256:45fc0886…` exit 0, running/healthy; `qd-status`: api and console healthy, base services healthy, four deploys ok | 2026-12-05 |
| A1 | Console behind Access (private window, `curl -sI` → 302, forged header → 302) | **pass** | `curl -sI` → 302 to the team's Access login; forged `Cf-Access-Jwt-Assertion` → 302 on `/` and `/api/health`; in a private window the owner's address with an emailed one-time PIN opens the console, and another identity (the Cloudflare-account login) is refused ("That account does not have access"). One-time PIN had to be added as a login method (defect 13) | 2026-12-05 |
| A2 | `qd-backup` then `qd-restore-test` ends "repository checked" | **pass** | `qd-backup`: files and the database dump in the repository; `qd-restore-test`: "repository checked; 3 journal(s) are prefixes of the live files; dump lists 24 table(s)", 170 files restored | 2026-12-05 |
| A3 | `qd-drill` unpaused, pinged once, page received after 3 min, paused again | **pass** | pinged once from the host with its own key at 01:24:40 UTC (`qd_hc qd-drill`, exit 0; a ping unpauses a paused check); HealthchecksBot's Telegram page "The check qd-drill is DOWN" arrived about 2 minutes later (1 ping, body "exit ok"); the owner pauses the check again | 2026-12-05 |
| A4 | `qd-proxy-check` exit 0 (5 lines `ok`) before market-data is deployed | **pass** | before market-data: `ok denied market-data -> api.alpaca.markets (403)`, `ok allowed market-data -> data.alpaca.markets (200)` and `-> stream.data.alpaca.markets (200)`, `ok allowed execution -> api.alpaca.markets (200)`, `ok denied execution -> data.alpaca.markets (403)`; exit 0 | 2026-12-05 |
| 5e | `qd-deploy market-data` (outside both sessions); `/health` 503 with codes is the P1 state | **done** | `qd-deploy market-data sha256:f848ee67…` exit 0 (Friday evening New York), running/healthy; `/health` HTTP 200 `degraded`: entitlement, SIP and OPRA streams, halts, budget and tape ok, calendar `CALENDAR_UNREACHABLE` (execution's relay; P2 need 1) | 2026-12-05 |

Step 2 status at the end of 2026-11-29: every value that can exist before GCP billing is linked has been created and
saved by the owner in their password manager, one entry per Secret Manager name (14 entries: the ntfy topic, the
ping key, six R2 key entries, the R2 account id, endpoint and restic repository, the restic password, the GHCR token,
the tunnel token). Waiting on billing: 2.6 (TOTP seed) and 2.8 (signing keys), which are generated in Cloud Shell at
the moment they are written, and 4s (all values into Secret Manager).

## Deviation from D-030, recorded

On 2026-11-29 the owner asked the agent to run step 1 itself, in the owner's own signed-in Chrome session (Cloud
Shell on the organisation's account), rather than paste commands. The owner confirmed the deviation in writing after
the conflict with `AGENTS.md` ("agents never call any API of the QuantDesk project") was put to them. Scope of the
deviation: bootstrap sections 0–3 and 5–7 only; no secret value was seen or typed (section 4 stays the owner's);
nothing in any other project was opened or touched. The agent did not keep any credential: Cloud Shell's
authorisation is the owner's browser session.

Later the same day the owner extended the deviation to the non-secret parts of step 2 ("you do non-secret parts"):
the agent created the healthchecks.io project and checks and the three R2 buckets with their lock rules in the
owner's signed-in browser. Everything that is a secret or produces one (the ping key, the ntfy topic and
integration, the R2 API tokens, the restic password, the GHCR token, the tunnel, the Access application, the TOTP
seed, the signing keys) stays the owner's, and no token page was opened.

Later still the owner asked the agent to create the tokens too and "copy the value in the clipboard". Done blind: the
agent filled each token form (name, permission, bucket, expiry) and made the Create click the last action in a tab
of its own, took no screenshot and read no page after it, so no value entered any transcript or note; the owner
copies each value from the page with its own Copy button. Locally generated values (the ntfy topic, the restic
password) go from `openssl` straight into the clipboard with nothing printed. The owner did the GitHub access
confirmation, and does the Zero Trust onboarding, the TOTP seed and the signing keys (Cloud Shell, once billing
is linked, under a fresh yes).

## Owner decisions taken during P1

| Decision | Choice | Date |
|---|---|---|
| `expected_services` in `api.json` during P1 (keep `execution` listed and take the daily digest page, or `market-data` alone until P5) | **both listed**: the owner accepts a daily "execution down" digest page until P5 | 2026-12-05 |
| Second Access application for the api's ingest path (cloud routines' second target) now or later | pending | |
| Cloud NAT instead of the ephemeral external address (bootstrap §3) | pending | |
| Project id: `quantdesk-prod` with a random 4-hex suffix (the bare id was taken); budget alert 60 USD | taken | 2026-11-29 |
| healthchecks.io: production's account is on the Hobbyist plan at 19 of 20 checks, so the seven QuantDesk checks did not fit. A new account on a second address of the owner's (the address is in the owner's notes, not here) rather than a plan upgrade; it matches `monitoring/healthchecks.md` ("never the paper production's") | taken | 2026-11-29 |
| Cloudflare R2: the owner's existing account with new `qd-*` buckets and new tokens, not a second Cloudflare account (`backup-restore.md` allows "at least new buckets and tokens"); location hint Eastern North America for all three, since the host is in us-east1 | taken | 2026-11-29 |
| Console hostname on the company domain; Access policy allows the owner's main address only (one-time PIN), session 6 h (shortest preset above the checklist's "short") | taken | 2026-11-29 |
| Paging: Telegram instead of ntfy. Done now for healthchecks.io's dead-man alerts (no code); the host's and apps' own pages still use ntfy until the cross-repo change to a Telegram bot lands (separate task) | taken | 2026-12-05 |
| Engine order: the Options Clone goes live in this phase (deploy order after the platform and market-data: execution, then options-clone); Gap Hunter is built and stays undeployed until the next phase (jobs file parked, no journal init, `gap-hunter-1` in neither key map nor the api scopes). Alpaca options Level 2 approval becomes a hard prerequisite for P5 | taken | 2026-12-05 |
| Starting live capital US$500 (consequences for arming in `go-live-checklist.md`, "Dollar limits: owner decisions so far"); nothing is armed or funded in P1 | taken | 2026-12-05 |
| Live account read by the owner in the Alpaca dashboard: options Level 2 granted, Algo Trader Plus active, no positions or orders, cash US$10.55 (not yet funded). Owner then set short selling **off** and the maximum margin multiplier to **1x**. Recorded in `go-live-checklist.md` and ticked in the console's `readiness.json` (`options_level_2` done, `dollar_limits` partial) | taken | 2026-12-05 |
| The Alpaca dashboard's overview page prints the live API key id in its page text (the secret is not shown). Agents do not open that page again; the owner **regenerates the live key pair** when the execution key is created at P5, so the id that was on screen is never the one in Secret Manager | taken | 2026-12-05 |
| Billing: the planned separate QuantDesk billing account was not visible to the organisation's account at link time; the owner chose to link the project to the existing organisation billing account instead (open again since 2026-12-01, with one other project linked, so the five-project quota no longer binds). The AUD 95 budget is filtered to this project, so QuantDesk's spend is still tracked on its own | taken | 2026-12-05 |
| Billing: the organisation's billing account is at its five-project quota; the owner chose a quota increase over unlinking a project. The request was submitted on Google's billing-quota form (5 more projects, paid services, the new project named); Google answers by email in about 2 business days | taken; answer pending | 2026-11-29 |

## Checklist defects found and fixed

Fixed in the first P1 pull request (same branch as this record):

1. Secrets ordering: step 1 sent the owner through bootstrap §4 before step 2 had produced any value. The loop now
   runs after step 2, and the record says `qd-render-secrets` refuses to render until every required name exists.
2. GHCR: ghcr.io does not accept a fine-grained token for pulls; the step now asks for a classic token with
   `read:packages` only, with an expiry.
3. `main` versus `integration`: step 3 and step 5 assumed a release on `main`; nothing is released yet. A P1 note
   says where the commit and digests come from until the first Release PR.
4. The api's journals: no step created them. `serve --init` is the only command that does and it then serves, so the
   checklist runs it under a `timeout -s INT` before the first `qd-deploy api`, and checks `/readyz`.
5. JWKS: the api example config has no `access.jwks_url`; without it the api never fetches the Access keys and refuses
   every owner request. The step adds it and fetches once with the `jwks-refresh` job.
6. How the example configs reach a host without an api checkout.
7. Acceptance 4 must run before `qd-deploy market-data` (the check refuses once the address is in use).
8. Acceptance 1 adds a forged-header curl: the console only presence-checks `Cf-Access-Jwt-Assertion`, so the edge
   must be shown to be the gate.
9. Market-data: no journal to initialise; its calendar is execution's relay, so it serves nothing until P5. (The
   "serves nothing" part was wrong for the build deployed in P1; see "Premise correction" under "What P2 needs".)

10. First boot: `gcp/vm/cloud-init.yaml` pinned the host `cloudflared` package to an exact apt version, which Cloudflare's
    repository drops at each release; apt then refused the whole package list and Docker was never installed. The host
    package was unused (the tunnel runs as the pinned container), so it is removed (second P1 pull request on 2026-12-05).

11. Step 4: `bin/qd-install-units` was committed without its executable bit (mode 644; every other host command is
    755), so `sudo /srv/quantdesk/infra/bin/qd-install-units` failed with "Permission denied" and nothing was installed.
    Fixed by setting the bit, with a test that every `bin/` and `secrets/` command is executable in git.

12. Step 4: `qd-secrets` refused ("could not read qd-execution-alpaca-live-key-id; nothing changed"). The two optional
    live-key secrets did not exist; the VM's account is granted per secret, so Secret Manager answered 403 (no access)
    rather than 404 (missing), and the renderer refuses on anything but 200 or 404. Bootstrap §4 now creates both as
    empty secrets (no version, no placeholder) with the VM's binding, so they read as MISSING until P5.

13. Acceptance 1: the Access application offered only the "Cloudflare" login method (created with Zero Trust), so the
    owner's address could not sign in. One-time PIN was added under Integrations → Identity providers; the checklist's
    step 2.5 should say to add it when the Access application is created.

Found, not fixable here:

- The task's wording "the dead-man page fires when the api is stopped" cannot be proven: no check is pinged by the
  api's liveness (`monitoring/healthchecks.md`, "Wanted"). Acceptance 3 proves the page path with `qd-drill`.
- quantdesk-api's README says a deploy waits on `/readyz`; infra's `qd-deploy` waits on the image's HEALTHCHECK
  (`/livez`). Doc drift in quantdesk-api.
- quantdesk-api has no `init` command of its own; `serve --init` serves after creating the journals (hence the
  timeout above). A dedicated `init` would remove the workaround.

## What P2 needs (market data on the host, 5 sessions)

Carried out in [p2-record.md](p2-record.md). The list as written at the end of P1, amended on 2026-12-05:

1. ~~**A calendar source without execution.**~~ **Not needed for P2.** market-data `ec1c2d2` (quantdesk-market-data
   PR #3) runs with the calendar degraded: the entitlement probes, both streams, the tape, the archive job, the
   heartbeat and the pings all run on a fixed 04:00–20:00 New York recording window, and every engine-facing data
   route answers `503 CALENDAR_UNAVAILABLE` until a validated calendar loads (execution's relay, P5). What P2 cannot
   prove without a calendar is carried to P5: `/calendar`, `/option/chain` and `/option/quote` answering, and
   `/option/contracts` (execution's relay).
2. ~~**Checks that something pings.**~~ **Done**: `qd-market-data-probe` and `qd-market-data-archive` are pinged by
   market-data's jobs from `ec1c2d2`; `qd-market-data-live` by the host unit `qd-md-live` every 5 minutes (market-data's
   own `liveness-ping` job is not rendered, [p2-record.md](p2-record.md) defect 2)
   ([../../monitoring/healthchecks.md](../../monitoring/healthchecks.md)); the checks are created in P2.
3. **The entitlement probe** at 06:30 New York (`qd-market-data-entitlement-probe.timer`) must page and exit 1 on a
   non-200 from SIP or OPRA: watch the first weekday run.
4. **Production's logs** checked for 429s for the 5 sessions (the shared login; `docs/runbooks/shared-login.md`),
   and QuantDesk's REST budget left at 1,000 calls a minute.
5. **The tape** lands in `qd-md-tape` after the 17:00 archive job; completeness compared with production's recorder.
6. **Token expiry.** The GHCR classic token expires 2027-02-27: renew it by 2027-02-20 ([secret-rotation.md](secret-rotation.md), "Due dates").
7. **The health heartbeat** from market-data reaches the api (`market-data-1`, scope `health`), so the console shows
   market-data **`degraded`** (the calendar check `down`, every other check `ok`), not `NEVER_REPORTED`. `degraded`
   is the correct reading until a calendar loads in P5; `ok` is not expected before then.

### Premise correction (2026-12-05)

Row 5e, defect 9 and item 1 above said that without a calendar market-data "serves nothing" and that `/health` 503 is
the expected P1 state. Both were wrong for the build P1 deployed, and the second is wrong for every build:

- At market-data `5e82bc6` (deployed in row 5e) the only gate on the data routes (`/quote`, `/option/quote`,
  `/option/chain`, `/snapshots`, `/bars`, `/halt`, `/news`, `/corporate_actions`) was the entitlement; a missing
  calendar did **not** make them answer 503. Only `/calendar` itself answered 503, and `/option/contracts` and `/assets`
  did so because execution's relay is absent, not because of the calendar. The `/bars` gap check was skipped with a
  note while `quality.ok` stayed true. (Found by the readiness audit of 2026-12-05, quantdesk-infra PR #27, section 5.)
- From market-data `ec1c2d2` (PR #3, merged 2026-12-05) the missing calendar is a gate: every engine-facing data route
  and `POST /arrival` answer `503 CALENDAR_UNAVAILABLE` after the entitlement check, fail-closed, and nothing else
  changes in the degraded state. P2 deploys this build ([p2-record.md](p2-record.md)).
- `/health` is HTTP 200 `degraded` (the `calendar` check `down`, a `recording_window` check `degraded`) in both builds;
  503 means a check other than the calendar is `down`. Owner checklist 5b now says so.
