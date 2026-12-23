# The host report: what an agent may see, and how

**Off until the owner turns it on.** `qd-report` writes one checked, read-only status report every 10 minutes and puts
it in a private bucket. An agent reads the bucket with an account that can do nothing else. It needs no login on
`quantdesk-host`, and nothing can come back in through it.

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
| Free | write code, run tests, open pull requests, merge into `integration` on green checks | GitHub, as today |
| Free, once this is on | read the host's state: versions, health, services, timers, last log lines, the named journal fields | the report bucket, as the reader account |
| The owner's yes each time | merge into `main`; anything that changes the Google Cloud project | the owner does it |
| Never | see a key; log in to the host; deploy; arm or disarm; kill; place or cancel an order; change a limit; restart a unit | nobody can grant it here: `AGENTS.md` |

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

`qd-status`; the state and last result of every `qd-*` service; the last 40 log lines of each since four days, except
the secrets units and the pager; the size, the last write and the last 40 lines of the clone's and execution's
journals, named fields only (`FIELDS` in `bin/qd-report`); the names and sizes of the clone's last decision files.

- **Not in it:** any owner file (`policy/`, `owner/`), and any journal field that is not named, so no price, size, P&L,
  symbol or order id from a journal.
- **Log lines are free text.** They may name a symbol or an amount. That is why the bucket is private.
- **Checked before it leaves:** the text is searched for every rendered secret, plain, URL-encoded and in base64. One
  hit, or no secrets to search for, and nothing is sent. Account numbers keep their last three characters.
- The search finds whole values. It is a second lock: the first is that no log may hold a secret (`AGENTS.md` rule 2).

## Turn it on (owner, once; not on a day the desk is armed)

After the release that carries it is installed (`qd-install-units`). Names in `<...>` are the owner's and go in no
repository. Not yet run against Google Cloud: check each answer.

1. **A separate Google account for the reader**, with 2-step verification. Give it no role on the project.
2. **The bucket**, in Cloud Shell. Reports are deleted after 14 days.
   ```bash
   B=<BUCKET>; P=<PROJECT_ID>
   gcloud storage buckets create "gs://$B" --project="$P" --location=us-east1 \
     --uniform-bucket-level-access --public-access-prevention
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
   Read: `qd-report: sent <n> characters`. **Read the first report yourself**, whole, before step 4.
4. **The reader, on the Mac**, in a configuration of its own:
   ```bash
   gcloud config configurations create qd-reader
   gcloud auth login <READER_EMAIL>
   ```
   Then switch back: `gcloud config configurations activate <the one used before>`.
5. **Prove the walls.** As the reader, the first must work and the other two must be refused:
   ```bash
   gcloud --configuration=qd-reader storage ls "gs://$B/reports/"
   gcloud --configuration=qd-reader secrets list --project="$P"
   gcloud --configuration=qd-reader compute instances list --project="$P"
   ```

**The owner's own login must not sit on the machine where an agent runs commands.** `gcloud` keeps every signed-in
account in one folder, so an agent there could pick the owner's. Do the owner's QuantDesk work in Cloud Shell, and on
that machine run `gcloud auth list`, then `gcloud auth revoke <OWNER_EMAIL>` if the owner's account is listed. Without
this step the reader account is a habit, not a wall.

## Read a report (an agent)

```bash
f=$(gcloud --configuration=qd-reader storage ls "gs://<BUCKET>/reports/" | tail -1)
gcloud --configuration=qd-reader storage cat "$f"
```
Check the time on its first line. Older than 20 minutes: say so, and do not call it the present state.

## Turn it off

On the host, `sudo rm /etc/quantdesk/report-bucket`: no further report. To end the reader's access at once, in Cloud
Shell, run step 2's last line with `remove-iam-policy-binding` in place of `add-iam-policy-binding`.

## When no report comes

The unit does not page: nothing that trades depends on it. `sudo journalctl -u qd-report -n 5 --no-pager`:

| Line | Meaning |
|---|---|
| nothing, and the unit was skipped | the switch file is not there |
| `a secret's value is in the report` | **treat it as an exposed secret**: find it in the logs on the host, then [secret-rotation.md](secret-rotation.md) |
| `no rendered secret to check the report against` | the secrets are not rendered: `sudo qd-status` |
| `the bucket answered 403` | the host's right to add to the bucket is missing (step 2) |
