# The host report: what an agent may see, and how

**Off. Not to be switched on until the open leaks listed in
[PR #175](https://github.com/Algorythmos-AI/quantdesk-infra/pull/175) are closed and a fresh reviewer has passed them**,
nor before the first armed session is over. Installing it does nothing: without its switch file it skips every run.
`qd-report` writes one checked, read-only status report every 10 minutes and puts it in a private bucket. An agent reads
the bucket with an account that can do nothing else. It needs no login on `quantdesk-host`, and nothing can come back in
through it.

## Why a report and not a login

| Option | What it gives away | Verdict |
|---|---|---|
| The owner's own login | everything: keys, limits, orders, deploys, arming | never |
| A second login with no `sudo` | OS Login also asks for the right to act as the VM's account, the one that reads the keys. The folders worth reading are closed to it anyway | no |
| A second login that may run one `sudo` command | the same right, and a shell on the trading host one mistake away from root | no |
| **A report the host sends out** | what the report holds, up to 10 minutes old | **this one** |

The price: an agent cannot ask for something new on the spot. If a report lacks a line that is needed often, add it to
`bin/qd-report` by pull request. For the rest the owner still runs the command.

## What an agent may do

| Level | Work | How |
|---|---|---|
| Free | write code, run tests, open pull requests | GitHub, as today |
| Free, once this is on | read the host's state: versions, health, services, timers, last log lines, the named journal fields | the report bucket, as the reader account |
| The owner's yes each time | merge into `integration` | on green checks |
| Never | merge into `main`; change anything in the Google Cloud project; see a key; log in to the host; deploy; arm or disarm; kill; place or cancel an order; change a limit; restart a unit | nobody can grant it here: `AGENTS.md` |

### Stage 2: servicing the host, a separate decision and not built

Reading comes first. When it has worked for a few weeks, a short list of repairs could follow. An agent would ask, the
owner would approve that one request, and the host would fetch the approved request itself, so there is still no login:

- **Could be on the list:** send a report now; restart the console; run a failed job again when it neither trades nor
  writes a record.
- **Not while the desk is armed, nor inside the deploy window**, whatever is approved.
- **Never on the list:** execution, the clone's session, market-data, a deploy, a secret, a limit, an owner file, a kill
  or its clearing, arming, an order, deleting data.

It needs a decision record of its own (`docs/decisions/`), and two independent reviews.

## What is in a report

`qd-status`; the state and last result of every `qd-*` service, and when each started and ended over ten days; the
infra checkout's commit; the last 40 log lines of each since four days, except
the secrets units and the pager; the last 40 lines of the containers of execution, the api, market-data and the console
(a request the api answered, or a document it stored, without an error is counted, not shown); the size, the last write
and the last 40 lines of the clone's and execution's
journals, named fields only (`FIELDS` in `bin/qd-report`), and the lines before those counted by day and event (an
arming, a disarm and its code, an order's kind); the names and sizes of the clone's last decision files;
whether the installed helpers and units are those of the checkout.

**Known to be open:** the filters below are patterns, and a crafted or unusual line gets through them with an amount, a
symbol, an address or a token in it. Until that is closed, read each filter as what it is meant to do, not as a promise.

- **Not in it:** any owner file (`policy/`, `owner/`), and any field that is not named, in a journal or in a JSON log
  line. The engines print their whole journal to the log, so both go through the same list, which names no field for a
  price, a size, P&L, a symbol or an order id. A named field can still hold one. An error is meant to keep its class, not
  its text.
- **A plain-text line of an app** (its jobs and its container) is left out, but for an error's class. Only the lines of
  systemd and of this repository's own helpers are copied as text. The bucket is private all the same.
- `level` leaves only as a log's level: the clone's journal uses the same name for a price. A field's text leaves only as
  one word without a fraction (a time may have one). That does not stop every amount, address or token.
- The lines of this repository's own jobs (backup, anchor, pruning) are sent as text. Common forms of dollar amounts,
  addresses and sign-in tokens are looked for and removed; other forms get through.
- The codes can name one of the clone's setups and a trade's number. Three rendered values are names of
  places, not keys (the storage account, its address, the backup folder): they are cut out of the text.
- **What could not be read says so:** `UNREADABLE` or `NOT READ`, never an empty section. A line too long is cut at a word.
- **Not in it:** the logs of postgres (its errors quote rows), the egress proxy and the tunnel.
- **Checked before it leaves:** everything read, also what the report leaves out, is searched for every secret of the
  manifest: plain, URL-encoded, JSON-escaped, in hex and in base64. One hit and nothing is sent, and the owner is paged. A
  secret that cannot be read to search for: nothing is sent.
- Of a long key its first and last 20 characters are searched too, for a line that cut it. A secret shorter than 8
  characters cannot be searched for: nothing is sent, and the log names its file.
- It finds today's values, not one already rotated. It is a second lock: the first is that no log may hold a secret
  (`AGENTS.md` rule 2).

## Turn it on (owner, once; not on a day the desk is armed)

Only when the open leaks named at the top are closed and reviewed, and the release that carries that is installed
(`qd-install-units`). Names in `<...>` are the owner's and go in no repository. Not yet run against Google Cloud: check each answer.

1. **A separate Google account for the reader**, with 2-step verification. Give it no role on the project. If the project
   belongs to an organisation, a policy may allow only accounts of its own domain (step 2's last line then answers that
   the user does not belong to a permitted customer): make the reader in that domain. No service account key: it is a
   password in a file that never expires.
2. **The bucket**, in Cloud Shell. Reports are deleted after 14 days for good.
   ```bash
   B=<BUCKET>; P=<PROJECT_ID>
   gcloud storage buckets create "gs://$B" --project="$P" --location=us-east1 \
     --uniform-bucket-level-access --public-access-prevention --soft-delete-duration=0
   echo '{"rule":[{"action":{"type":"Delete"},"condition":{"age":14}}]}' > /tmp/lifecycle.json
   gcloud storage buckets update "gs://$B" --lifecycle-file=/tmp/lifecycle.json
   gcloud storage buckets add-iam-policy-binding "gs://$B" --role=roles/storage.objectCreator \
     --member="serviceAccount:qd-host-secrets@$P.iam.gserviceaccount.com"
   gcloud storage buckets add-iam-policy-binding "gs://$B" --role=roles/storage.objectViewer --member="user:<READER_EMAIL>"
   ```
   The host can only add a report. The reader can only list and read them.
3. **The switch**, on the host:
   ```bash
   echo '<BUCKET>' | sudo tee /etc/quantdesk/report-bucket >/dev/null
   sudo systemctl start qd-report.service; sudo journalctl -u qd-report -n 3 --no-pager
   ```
   The first command can stay silent for up to 10 minutes: wait. Read: `qd-report: sent <n> characters`. **Read the
   first report yourself**, whole, before step 4, in Cloud Shell (`B` as in step 2):
   ```bash
   gcloud storage cat "$(gcloud storage ls "gs://$B/reports/" | tail -1)"
   ```
   Its status section must not say `UNREADABLE`: then `qd-status` is too slow under the unit's limits.
4. **The reader, on the Mac**, in a configuration of its own:
   ```bash
   gcloud config configurations create qd-reader
   gcloud auth login <READER_EMAIL>
   ```
   Then switch back: `gcloud config configurations activate <the one used before>`.
5. **Prove the walls**, on the Mac. The first must work. The other three must each be refused for want of a permission
   (`PERMISSION_DENIED`, `does not have ... access`, or `Required '...' permission`); any other error (no project set, an
   API not enabled) proves nothing:
   ```bash
   B=<BUCKET>; P=<PROJECT_ID>     # again: the values set in Cloud Shell are not here
   gcloud --configuration=qd-reader storage ls "gs://$B/reports/"
   gcloud --configuration=qd-reader secrets list --project="$P"
   gcloud --configuration=qd-reader compute instances list --project="$P"
   echo x | gcloud --configuration=qd-reader storage cp - "gs://$B/reports/wall-test.txt"
   ```
   If the last one works, the reader can write: stop, and take its access away ("Turn it off").

**The owner's own login must not sit on the machine where an agent runs commands.** `gcloud` keeps every signed-in
account in one folder, so an agent there could pick the owner's. Do the owner's QuantDesk work in Cloud Shell, and on
that machine run `gcloud auth list`, then `gcloud auth revoke <OWNER_EMAIL>` if the owner's account is listed, and
`gcloud auth application-default revoke`. A browser signed in as the owner is the same door for an agent that can drive
it: best is a separate macOS user for the agent, where the owner has never signed in. Without this the reader account is
a habit, not a wall.

**The same goes for connectors.** An agent that reads the report gets no cloud, broker or mail connector: one that can
stop the VM or place an order makes "read only" untrue, whatever this page says. In the app's settings, disconnect them
for that agent's sessions, and look at the list again before every armed day.

## Read a report (an agent)

```bash
f=$(gcloud --configuration=qd-reader storage ls "gs://<BUCKET>/reports/" | tail -1)
gcloud --configuration=qd-reader storage cat "$f"
```
Check the time on its first line. Older than 20 minutes: say so, and do not call it the present state.

To have it read twice a day: [daily-check.md](daily-check.md).

## Turn it off

On the host, `sudo rm /etc/quantdesk/report-bucket`: no further report, and one being made is not sent. An upload that has
already begun ends; `sudo systemctl stop qd-report.service` ends that too, and may page `qd-report failed`. To end the
reader's access at once, in Cloud Shell, set `B` again and run step 2's last line with `remove-iam-policy-binding` in
place of `add-iam-policy-binding`. Reports already sent stay until they are 14 days old.

## When no report comes

`sudo journalctl -u qd-report -n 5 --no-pager`. The first row pages, and so does a run that systemd stopped.

| Line | Meaning |
|---|---|
| `a secret's value is in what the report is made of` | **an exposed secret.** Turn the report off, or it pages again every hour. Rotate that secret ([secret-rotation.md](secret-rotation.md)). Leave the report off and tell the agent: the old value is still in a log. **Never edit or delete a journal**: its lines are chained, and it is the record of the trades |
| nothing, and the unit was skipped | the switch file is not there |
| `a rendered secret is too short to search for` | the named file holds fewer than 8 characters: a wrong value, most likely |
| `a rendered secret is missing` | the secrets are not all rendered: `sudo qd-status` |
| `not sent: <an error's name>` | a fault in the report itself: tell the agent, nothing that trades depends on it |
| none of these, and the unit failed (`timeout`, `oom-kill`, `signal`) | systemd or somebody stopped it: the host is very slow, or it was stopped by hand. It pages as `qd-report failed` too, and is not a leak |
| `the bucket answered 403` | the host's right to add to the bucket is missing (step 2) |
