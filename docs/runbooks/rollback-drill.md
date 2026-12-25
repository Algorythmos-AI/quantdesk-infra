# Rollback drill (owner)

`qd-rollback` is the way back from a release that passed its health check and is still wrong. The drill proves, for
every deployed app, that the way back works before it is needed. The owner runs every command; nothing here arms,
places or changes an order.

`sudo qd-rollback <app>` returns the app to the digest in `releases/<app>.env.previous` and swaps the two release
files. Run twice, it goes forward again. It passes the same lock, armed refusal, running-job rule and deploy window as
`qd-deploy` (`--override-window <REASON_CODE>` for an emergency, recorded and paged; nothing overrides armed), but not
the `:main` check: the previous release is whatever ran before. It uses the copy of the previous image that Docker
still holds under exactly that digest, and pulls it only when there is none, so a rollback works while the registry
is down as long as the image was not pruned. The deploy record (`deploys.jsonl`) logs each change; `qd-rollback`
reads only the release files. That is the whole drill: there and
back, so the host ends on the release it started on.

## When

- After an app's second deploy (before that there is no previous release, and `qd-rollback` refuses).
- Again after any change to `qd-deploy`, `qd-rollback` or `qd-lib.sh`, and before the first arming
  ([go-live-checklist.md](go-live-checklist.md)).

## Before

- [ ] **Outside the window, disarmed, flat.** Saturday or Sunday, or a weekday before 04:00 or after 20:00 New York;
      `sudo qd-status` reads `armed: no`; no position and no working order at the broker.
- [ ] `sudo qd-status`: for the app, both RUNNING and PREVIOUS show a digest and they differ; no job of a jobs-only
      engine is running; no failed unit.
- [ ] Write down RUNNING and PREVIOUS for each app.

## The drill, one app at a time

Order: console, api, market-data, then (once they are deployed) research, the engines, and execution last.

```bash
sudo qd-rollback <app>        # 1. back: exit 0, "using the local copy ...", then "now runs <previous>"
sudo qd-status                # 2. RUNNING and PREVIOUS have swapped; the app is running/healthy
sudo qd-rollback <app>        # 3. forward again: exit 0
sudo qd-status                # 4. RUNNING and PREVIOUS are as written down before the drill
tail -n 3 /srv/quantdesk/deploy/deploys.jsonl    # 5. the last two rollback lines say ok (an api step-down adds a stepped-down line before the first)
```

Between steps 1 and 3, check the app does its work on the previous release:

| App | Check on the previous release |
|---|---|
| console | its pages load through the tunnel |
| api | the console's pages still load; market-data's next heartbeat is accepted (the console shows it fresh) |
| market-data | `/health` answers 200 from the host (`sudo systemctl start qd-md-live.service` exits 0) |
| research, gap-hunter, options-clone | jobs only: nothing is started; the release file names the previous digest and the next job would use it. Go forward again before any job's timer |
| execution | healthy, disarmed, `GET /calendar` answers; never armed during the drill |

### api across a migration

`qd-rollback api` first reads the migrations of both images from the images themselves (no network). What it does
next depends on which image knows the other's newest migration:

- **The same newest migration:** nothing more.
- **Going back to an image that does not know the current schema** (drill step 1 after a release that migrated):
  1. A `pg_dump` goes to `/srv/quantdesk/backups/pre-step-down/` (mode 0600; after a step-down the newest 5 are kept); the rollback is
     refused if it cannot be written.
  2. Arming, the window and running api jobs are checked again (a refusal here removes the dump).
  3. The api is stopped.
  4. The current image runs `downgrade <previous head>` as a one-off of compose service `job`.
  5. The previous image comes up.

  The deploy record gains a `stepped-down` line with the dump path. The dump is taken before the stop, so it misses
  writes made in the seconds between.
- **Going forward again** (drill step 3): nothing more. The newer image's `serve` migrates up at start.
- **Neither image knows the other's newest migration, or a migration list cannot be read:** refused with
  `schema-unknown` (exit 2). Nothing changed.

Other outcomes:
- A `downgrade` that refuses means some step between the two migrations would drop rows. Do not force it: go forward
  and fix it in a release.
- `dump-failed` (exit 2) changed nothing.
- `step-down-failed-restored` (exit 1, ALERT) means the current image is running again.
- `step-down-failed-stopped` (exit 1, URGENT) means the api is down: `sudo qd-up` starts it on the release it has (the
  current image, which migrates up). If that fails too, restore the dump named in the deploy record
  (`pg_restore --clean` into `quantdesk`, with the api stopped), then `sudo qd-up`. Do not deploy the same digest again:
  `qd-deploy` sees it in the release file and does nothing.
- `qd-deploy api` with `stepped-down` then `rollback-failed` (URGENT): the same as the line above.

A step-down keeps the api down for up to a few minutes. From its first change (the step-down, or the swap) `qd-rollback`
finishes even if the session that started it ends or Ctrl-C is pressed, as `qd-deploy` does; its progress is in
`/srv/quantdesk/deploy/switch.log`. Before that (the pull, the schema reads and the dump, which can take minutes),
Ctrl-C or a dropped session stops it with no service changed; a dump it had started may be left in
`backups/pre-step-down/`. Once it has printed "it finishes even if this session ends", closing the session is safe.
A run that stops on an unexpected failure after its first change (a full disk, say) is recorded `aborted` and pages
URGENT: `sudo qd-status`, then read the switch log; the release files may name either image.

While an api job (anchor, digest, jwks-refresh) runs, `qd-deploy api` and `qd-rollback api` are refused; try again a
minute later.

When a deploy of a new api image fails its health check after it migrated, `qd-deploy` steps the schema down with the
new image before it starts the previous one (record `stepped-down`, then `rolled-back`). It never steps down beside a running api
job: it waits up to `QD_JOB_WAIT_S` (330 s) for one to end, and otherwise records `step-down-skipped` and tries the
previous image as it is (see the URGENT row in the table below if that fails). It tries a dump first but
steps down even without one: the step-down drops no rows, and refusing would leave the api down.

**Scopes before an api rollback.** An api image checks every read scope in `/srv/quantdesk/api/config/scopes.json`
against the scopes it knows, and refuses the whole file on one it does not know: every machine call (engines, the
console's reads) is then refused until the file is fixed. The `metrics` scope is new with the api release that
serves `GET /metrics`; the field `control` with `auto_arm`, and the `ingest` words `arm_taken` and `auto_suspended`, are new
with the one that has the automatic paper arming ([auto-arm.md](auto-arm.md)): before going back behind that one, take the
entry `auto-arm` and those two words out, all three at once. `qd-rollback api` says so in one warning line when the file
holds one of the three, and goes on. Before rolling the api back to a release without `metrics`, remove `"metrics"` from every key's
`read` list (`sudoedit`); put it back after going forward again. Add it in the first place only once that api release
runs.

Images released before api's `downgrade` command cannot step down. The newer image always does it, so this works for
any move whose newer image has the command.

## Passed when

Every `qd-rollback` exited 0, each app was healthy within the health wait (180 seconds) both ways, the deploy record
holds two `rollback ok` lines per app, the digests end as they started, and no page arrived.

## What a failure looks like

| Exit and page | Meaning | Do |
|---|---|---|
| exit 2, no page | refused: armed, in the window, a job running, another deploy running, no previous release, the previous release is the one running, or it names no digest | read the line it printed; nothing changed |
| exit 2, no page, `could not pull ... no local copy` | the previous image is neither on the host nor reachable in the registry; recorded `pull-failed` | nothing changed; [incident.md](incident.md), "A rollback is refused" |
| exit 2, no page, `refused after the pull` | arming, the window or a job changed while the image was pulled; recorded `refused-after-pull` | nothing changed; run it again when the gate is open |
| the rollback's own result (exit 0 when it worked), `ALERT: deploy window overridden` | an override given before the window was used after the pull ran into it; recorded `window-override` | confirm it was you; name the reason in the write-up |
| exit 0, `NOTICE: deploy of <app> finished` (`qd-deploy`), `rollback of <app> finished` (`qd-rollback`) or `deploy of base finished` | the session dropped during the switch; the run went on and finished | read `/srv/quantdesk/deploy/switch.log` (a failed one pages its own outcome) |
| a `qd-deploy` or `qd-rollback` that has not ended long after its last line in `/srv/quantdesk/deploy/switch.log` (an api failure can take about 20 minutes) | from its first change on it ignores Ctrl-C, hangups and TERM | from another shell: `sudo pkill -KILL -x qd-deploy` (or `qd-rollback`), then wait until `sudo flock -n /run/quantdesk/deploy.lock true` succeeds (what it started runs on, holding the deploy lock, for up to the health wait plus about 2 minutes), then `sudo qd-status`; the release may name either image and nothing is recorded: `qd-rollback <app>` or deploy again. A `qd-rollback api` killed during its step-down leaves the api stopped: `sudo qd-up` (the current image migrates up again) or run `qd-rollback api` again; anything open at the broker: [kill-and-flatten.md](kill-and-flatten.md) |
| exit 1, `URGENT: api is down: deploy failed, schema not stepped down` | a failed api deploy found an api job still running (or Docker could not say) after `QD_JOB_WAIT_S`, recorded `step-down-skipped`, and the previous image did not start; the api is stopped and its release names the new image again | once no api job runs (`sudo qd-status`) and Docker answers: `sudo qd-rollback api` (with `--override-window <REASON>` inside the window or the 15 minutes before it; it refuses while armed or without room for its dump), which steps the schema down with the new image and starts the previous one. Do not `qd-up` first: the release names the failed image. If the note was `plan-unreadable` and `qd-rollback` refuses with `schema-unknown`, the migrations still cannot be read from the images: as for `schema-unknown` above |
| exit 1, `ALERT: rollback of <app> failed` | the previous image failed its health check; the image that ran before the command is running again | nothing urgent; the previous release cannot be returned to. Find out why before relying on it |
| exit 1, `URGENT: <app> is down: rollback failed` | neither image is healthy and the app is stopped | [incident.md](incident.md); for execution with anything open at the broker, [kill-and-flatten.md](kill-and-flatten.md) first |

## Record

In the phase record: the date, each app, the two digests, the seconds each direction took, and anything that was
not as written here.
