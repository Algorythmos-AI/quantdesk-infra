# D-032: the order the paper-period changes go onto the host, and the way back

Four changes arrive together in one infra release and are unsafe apart: the proxy's paper host (#144), the two broker
key pairs as `absent-ok` (#146), execution's account ref from the owner's file with the clone's owner folder (#151),
and the reader that takes a disabled newest version as "no value" (#153). Every step here is the owner's. Do them
disarmed, after 20:00 New York (the deploy window, `bin/qd-lib.sh`), with no job running.

Nothing here lets an order reach the other broker environment or another account: each gap below refuses. But some
refuse loudly at the wrong moment, and the order avoids that.

## Before the checkout

1. **The paper secret names exist, with the VM's binding.** Bindings are per secret, so a name that does not exist or
   is not bound answers 403, the whole render refuses every 15 minutes, and after a reboot `/run` is empty and no
   container starts. Create and bind both names as `gcp/project-bootstrap.md` section 4 does for the live pair, then
   add the values.
2. **The execution and options-clone images to deploy are the releases that read both pairs and the account ref.** The
   manifest is read from the checkout, so `absent-ok` takes effect at the next render with no deploy. An older
   execution image would find a live-key file holding the marker; it must not be started on this checkout.
3. **The two owner files are written** and name the same ref (`docs/runbooks/owner-p1-checklist.md`):
   `/srv/quantdesk/owner/execution/account.env` and `/srv/quantdesk/owner/options-clone/account.yaml`.
   A file that is malformed, or a directory at that path, fails every compose command of the project, `down` included.
   The env file can set any variable the compose file does not pin: it holds the one line and nothing else.

## The checkout and straight after

4. Check out the release. Compose files and the manifest are read from the checkout from this moment; a job that fires
   before the next render finds no paper files and pages, which is why no job may be running.
5. At once: `sudo /srv/quantdesk/infra/bin/qd-install-units`. It installs the new reader and resets the way out, which
   restarts the proxy: the proxy's allowlist is one bind-mounted file, and a running proxy keeps the old list until it
   restarts. The same holds when the paper host is taken out again at the swap.
6. `sudo systemctl start qd-secrets.service` and read which files the render names as absent.
7. Only now disable a pair's versions, if the plan is to retire one, and render again
   (`docs/runbooks/secret-rotation.md`). Disabled before step 5, the older reader refuses every render and the old
   key file stays.
8. `sudo qd-proxy-check` needs execution's two addresses free: it exits 2 while they are attached. Run it with
   execution stopped, or skip it and say so in the record.

## Deploys

9. The api and the console; then execution (its init first, as the checklist says); then the options clone.
   Then market-data, when its release is on another contract bundle than the host's (core v0.4.0 changed it): the api
   reads a service on a different bundle as `down (CONTRACT_MISMATCH)`. It goes after execution, which relays the
   calendar it reads, and before the proxy check of step 8 if that is run last.

## Going back

Before checking out the previous release: under the previous manifest the live pair is `optional`, so a marker file
written by this one would stay on disk as the "live key". Either re-enable the live versions and render, or remove
`/run/quantdesk/secrets/execution/qd_alpaca_live_*`. Then the previous checkout, `qd-install-units`, a render, and
`qd-rollback` for each app.

## Once, on the host

The reader recognises a disabled version by the words of Secret Manager's 400 answer, proven here only against a
written sample. If the words differ it reads ERROR, the render refuses and the old file stays: safe, but the retirement
stalls. Check it the first time a version is disabled.
