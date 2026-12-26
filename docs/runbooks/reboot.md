# Reboot (owner)

When the host is restarted on purpose: a kernel or library update that asks for it
(`ls /var/run/reboot-required` prints the file; security updates install on Saturdays and never reboot by
themselves), or the reboot drill of the [go-live checklist](go-live-checklist.md). The owner runs every command.

**The target:** every service healthy again within 10 minutes of the reboot, with no command typed. A step done by
hand is a finding: write it down and fix its cause before the next arming.

## 1. Before

All of these, or do not reboot:

- [ ] **Outside the window.** Saturday or Sunday, or a weekday before 04:00 or after 20:00 New York. market-data's
      streams drop and job starts missed while the host is down are not replayed (`Persistent=false`).
- [ ] **Disarmed and flat.** `sudo qd-status` reads `armed: no`; the console and the Alpaca app show no position and
      no working order. The armed marker is a file on disk and survives a reboot: never reboot armed.
- [ ] **Nothing running that must finish.** `sudo qd-status` shows no job under "jobs only; running", no deploy in
      progress, and the last `qd-backup` was green.
- [ ] **Keep the "before" picture.** Save the output of `sudo qd-status` and of
      `sudo docker ps --format '{{.Names}} {{.Image}} {{.Status}}'`; note the time (UTC).

## 2. Reboot

```bash
sudo systemctl reboot
```

The SSH session ends. Wait two minutes, then connect again (IAP SSH).

## 3. What comes back by itself

| | Unit | What it does |
|---|---|---|
| 1 | `qd-firewall.service` | the netfilter rules, before the network and before Docker; Docker requires it |
| 2 | `qd-secrets.service` | renders each app's secrets from Secret Manager into `/run/quantdesk/secrets` (tmpfs, so empty after a reboot). It needs no owner input; it runs at boot (three tries, 20 seconds apart in all) and again from `qd-secrets.timer` 30 seconds after boot and every 15 minutes. Docker waits for the boot run. If that run fails, Docker starts all the same, a container whose secret files are missing does not come up, and a later render does not start it: the page "secrets rendered after a failed try" says when to act, section 5, first row |
| 3 | `docker.service` | starts every container that was running: postgres, egress-proxy, cloudflared, api, console, market-data, and execution once it is deployed (`restart: unless-stopped`) |
| 4 | the `qd-*` timers | clock check, anchor, backup, restore test, market-data liveness, deploy notice, and each rendered job timer at its next calendar time |

The jobs-only engines have no container to start: their next job starts at its timer.

## 4. Check (read-only)

```bash
uptime                                                   # up since the reboot
sudo qd-status                                           # the whole picture
systemctl list-units 'qd-*' --state=failed --no-pager    # none
chronyc tracking                                         # Leap status Normal, offset under 100 ms
sudo docker ps --format '{{.Names}} {{.Image}} {{.Status}}'
```

Read in `qd-status`:

- [ ] "failed units": none.
- [ ] "secrets": every app's folder rendered after the boot time.
- [ ] every deployed app `running/healthy` on the same digest as before; postgres, egress-proxy and cloudflared
      `running/healthy`.
- [ ] "timers": every `qd-*` timer has a next run.
- [ ] kill files and `armed: no` exactly as before.

Then from outside the host:

- [ ] the console opens through the tunnel and its pages load (api and postgres answer);
- [ ] healthchecks.io shows no check down ([../../monitoring/healthchecks.md](../../monitoring/healthchecks.md));
      on a weekday in 04:00-19:55 New York, `qd-market-data-live` is pinged again within 5 minutes;
- [ ] no page arrived that is not explained by the reboot.

## 5. If something did not come back

| What you read | Do |
|---|---|
| an app or a base service `not running`, and its secrets folder is missing or older than the boot | `sudo systemctl start qd-secrets.service`, wait for it to end, then `sudo qd-up`: it starts what is not running on the release it already has, and leaves the rest alone (disarmed only) |
| `qd-up` says that compose cannot read a file | it names the file and the cure. A release file holds back its whole project; the owner's quiet hours hold back execution, market-data, the api, the console and cloudflared, not postgres and the egress proxy; their cure is `sudo rm -r /srv/quantdesk/owner/quiet-hours.env`. Then `sudo qd-up` again |
| base services not healthy | `sudo qd-deploy base` (outside the window, disarmed) |
| market-data `degraded` for the calendar after execution is deployed | the start order of [go-live-checklist.md](go-live-checklist.md): restart market-data once execution's `/calendar` answers |
| `qd-firewall.service` failed | Docker did not start, by design. `journalctl -u qd-firewall`, fix, `sudo systemctl start qd-firewall docker` |
| the clock is not synchronised | wait for chrony (`chronyc sources`); `qd-clock-check` pages over 100 ms and execution disarms by itself at 2 s |
| anything about an open position | [kill-and-flatten.md](kill-and-flatten.md) first, then [incident.md](incident.md) |

Restart one app that is running, on the release it already has (`qd-up` only starts what is not running). **Only when
disarmed and flat, and never Mon-Fri 03:45-20:00 New York: the command does not check this.** First, `sudo qd-status`
says `armed: no`, and the Alpaca app shows no position and no working order. While execution restarts, nothing sends an
exit or a stop, and Kill 3 has nobody to close the position. With a position open, go to
[kill-and-flatten.md](kill-and-flatten.md), not here.

```bash
sudo docker compose -p qd-<project> -f /srv/quantdesk/infra/compose/qd-<project>.yaml \
  --env-file /srv/quantdesk/releases/<app>.env restart <service>
```

`restart`, not `up -d`: `up -d` leaves a running container whose settings did not change as it is, so an app that hangs
would go on hanging. `restart` does not wait: after two minutes `sudo qd-status` must say running/healthy again. It does not load a changed
compose file or a changed `account.env`. Never restart two apps at once; execution comes before market-data.

(`qd-platform` holds api and console: pass both `--env-file` lines. `sudo qd-deploy <app> <digest>` with the digest
already running changes nothing and starts nothing.)

## 6. Record

In the phase record (`p2-record.md` now, the P5 record later): the date, the reboot time and the time everything was
healthy (UTC), the kernel before and after (`uname -r`), every step done by hand and why, and the pages received.
