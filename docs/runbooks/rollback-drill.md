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
tail -n 2 /srv/quantdesk/deploy/deploys.jsonl    # 5. two lines: action rollback, result ok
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

When the two api images carry different newest migrations, `qd-rollback api` steps the schema down before the swap:

1. Both heads are read from the images with no network.
2. A `pg_dump` goes to `/srv/quantdesk/backups/pre-rollback/`; the rollback is refused if it cannot be written.
3. The api is stopped.
4. The current image runs `python -m quantdesk_api downgrade <previous head>`.
5. The previous image comes up.

The deploy record gains a `stepped-down` line with the dump path. Step 3 of the drill, going forward again, needs no
step-down: the newer image migrates up at start.

- A `downgrade` that refuses means some step between the two migrations would drop rows. Do not force it: go forward
  and fix it in a release.
- `head-unreadable` or `dump-failed` (exit 2) changed nothing.
- `step-down-failed-restored` (exit 1, ALERT) means the current image is running again.
- `step-down-failed-stopped` (exit 1, URGENT) means the api is down: deploy the current digest again with `qd-deploy`.

Images released before api's `downgrade` command cannot step down. The newer image always does it, so this works for
any rollback whose current image has the command.

## Passed when

Every `qd-rollback` exited 0, each app was healthy within the health wait (180 seconds) both ways, the deploy record
holds two `rollback ok` lines per app, the digests end as they started, and no page arrived.

## What a failure looks like

| Exit and page | Meaning | Do |
|---|---|---|
| exit 2, no page | refused: armed, in the window, a job running, another deploy running, no previous release, the previous release is the one running, or it names no digest | read the line it printed; nothing changed |
| exit 2, no page, `could not pull ... no local copy` | the previous image is neither on the host nor reachable in the registry; recorded `pull-failed` | nothing changed; [incident.md](incident.md), "A rollback is refused" |
| exit 1, `ALERT: rollback of <app> failed` | the previous image failed its health check; the image that ran before the command is running again | nothing urgent; the previous release cannot be returned to. Find out why before relying on it |
| exit 1, `URGENT: <app> is down: rollback failed` | neither image is healthy and the app is stopped | [incident.md](incident.md); for execution with anything open at the broker, [kill-and-flatten.md](kill-and-flatten.md) first |

## Record

In the phase record: the date, each app, the two digests, the seconds each direction took, and anything that was
not as written here.
