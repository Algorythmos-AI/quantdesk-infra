# GCP project bootstrap (owner only)

Every step here is the owner's. No agent has, or is ever given, access to this project. Commands are written for
Cloud Shell in the new project; `<…>` are placeholders the owner fills in. **No real value is written in this
repository**, and none should be pasted into a ticket, a pull request or a chat.

The flags reused from the paper host's proven runbook (`trading-lab-research` `docs/runbooks/gcp-host.md` at
96b66c09) are marked (proven). The others follow Google's documentation; check them against `gcloud … --help`
before running, and fix this file by pull request if one has changed.

## 0. Values to have ready

| Placeholder | What |
|---|---|
| `<PROJECT_ID>` | a new id, e.g. `quantdesk-prod-<4 hex>`; ids are global, so a bare name is usually taken; never shared with another product |
| `<ORG_ID>` | the organisation's numeric id (`gcloud organizations list`), when the account has one; the project is created under it so it shows in the organisation's resource list |
| `<BILLING_ACCOUNT_ID>` | from `gcloud billing accounts list` |
| `<OWNER_EMAIL>` | the owner's Google account, the only principal in the project |
| `<BUDGET>` | the monthly budget the owner chooses, **in the billing account's currency** (`gcloud billing accounts describe <BILLING_ACCOUNT_ID> --format='value(currencyCode)'`), e.g. `95AUD` or `60USD`; an e2-standard-4 with a 60 GB disk is about US$100 a month on demand |

## 1. Project, billing, budget

```bash
gcloud projects create <PROJECT_ID> --name="QuantDesk" --organization=<ORG_ID>   # omit the flag with no organisation
gcloud billing accounts describe <BILLING_ACCOUNT_ID> --format='value(open)'    # must print True before the link
gcloud billing projects link <PROJECT_ID> --billing-account=<BILLING_ACCOUNT_ID>
gcloud config set project <PROJECT_ID>
gcloud services enable compute.googleapis.com secretmanager.googleapis.com iap.googleapis.com \
  billingbudgets.googleapis.com oslogin.googleapis.com

# The link is refused with "Cloud billing quota exceeded" when the billing account has reached its project quota:
# unlink a project you no longer use, or ask for the increase at the link in the error, then retry.
# Email alerts at 50 / 90 / 100 % of the budget (alerts only: a budget never stops the VM).
gcloud billing budgets create --billing-account=<BILLING_ACCOUNT_ID> --display-name="quantdesk monthly" \
  --budget-amount=<BUDGET> --filter-projects=projects/<PROJECT_ID> \
  --threshold-rule=percent=0.5 --threshold-rule=percent=0.9 --threshold-rule=percent=1.0
```

## 2. IAM: owner only

```bash
gcloud projects get-iam-policy <PROJECT_ID> --format="table(bindings.role, bindings.members)"
```
The only human member must be `user:<OWNER_EMAIL>` (roles/owner). Remove anything else:
`gcloud projects remove-iam-policy-binding <PROJECT_ID> --member=<MEMBER> --role=<ROLE>`.
Turn on 2-step verification with a security key on `<OWNER_EMAIL>` if it is not already.

**No default service account on the VM.** Compute Engine creates `<PROJECT_NUMBER>-compute@developer.gserviceaccount.com`
with the Editor role. Disable it (the VM uses a dedicated account, below):
```bash
PROJECT_NUMBER=$(gcloud projects describe <PROJECT_ID> --format='value(projectNumber)')
gcloud projects remove-iam-policy-binding <PROJECT_ID> \
  --member="serviceAccount:${PROJECT_NUMBER}-compute@developer.gserviceaccount.com" --role=roles/editor
gcloud iam service-accounts disable "${PROJECT_NUMBER}-compute@developer.gserviceaccount.com"
```

**The VM's own identity**: one service account that can read named secrets and nothing else.
```bash
gcloud iam service-accounts create qd-host-secrets --display-name="quantdesk-host: secret reader"
SA="qd-host-secrets@<PROJECT_ID>.iam.gserviceaccount.com"
```
No project-level role is granted to it. Each secret gets its own binding (section 4).

## 3. Network: no inbound port

```bash
# (proven) SSH only through IAP; nothing else inbound.
gcloud compute firewall-rules delete default-allow-ssh default-allow-rdp default-allow-icmp default-allow-internal --quiet
gcloud compute firewall-rules create allow-ssh-from-iap --network=default --direction=INGRESS \
  --action=allow --rules=tcp:22 --source-ranges=35.235.240.0/20
```
The VM keeps an ephemeral external address for its **outbound** traffic (Alpaca, Cloudflare, R2, GHCR, Secret
Manager); with only the IAP rule above, nothing can connect to it. (Cloud NAT with no external address is the
stricter alternative, at extra cost; owner's call.)

## 4. Secret Manager (names in docs/secrets.md)

Create each secret, add its value **by typing it, never on a command line or in shell history**, and grant the
VM's account access to that one secret:
```bash
add_secret() {   # add_secret <name>   (prompts for the value; nothing is echoed or stored in history)
  gcloud secrets describe "$1" >/dev/null 2>&1 || \
    gcloud secrets create "$1" --replication-policy=user-managed --locations=us-east1
  read -rs -p "value for $1: " v; echo
  printf '%s' "$v" | gcloud secrets versions add "$1" --data-file=-
  unset v
  gcloud secrets add-iam-policy-binding "$1" --member="serviceAccount:${SA}" \
    --role=roles/secretmanager.secretAccessor >/dev/null
}
for s in qd-execution-alpaca-live-key-id qd-execution-alpaca-live-secret-key \
         qd-market-data-alpaca-key-id qd-market-data-alpaca-secret-key \
         qd-db-admin-password qd-db-api-password qd-db-execution-password \
         qd-telegram-bot-token qd-telegram-chat-id qd-hc-ping-key qd-api-ingest-keys qd-api-totp-secret qd-cloudflared-tunnel-token \
         qd-execution-engine-keys qd-execution-publish-key qd-execution-auto-arm-key qd-gap-hunter-publish-key qd-options-clone-publish-key \
         qd-market-data-publish-key \
         qd-console-key \
         qd-r2-account-id qd-market-data-r2-key-id qd-market-data-r2-secret-key \
         qd-host-restic-password qd-host-restic-repository qd-host-r2-endpoint \
         qd-host-r2-backup-key-id qd-host-r2-backup-secret qd-host-r2-anchor-key-id qd-host-r2-anchor-secret \
         qd-host-ghcr-read-token; do
  add_secret "$s"
done
```
- Database passwords: generate them, e.g. `openssl rand -hex 32`, typed into the prompt; keep none elsewhere.
- **The live trading key** is added only at go-live (phase P5): leave the two `qd-execution-alpaca-live-*` names
  out of the loop above, and never store a placeholder value. They are `absent-ok` in the manifest, as are the two `qd-execution-alpaca-paper-*` names of the paper period
  (D-032). **Create all four now
  as empty secrets, with no version, and grant the VM's account on them**:
  ```bash
  for s in qd-execution-alpaca-live-key-id qd-execution-alpaca-live-secret-key \
           qd-execution-alpaca-paper-key-id qd-execution-alpaca-paper-secret-key; do
    gcloud secrets create "$s" --replication-policy=user-managed --locations=us-east1
    gcloud secrets add-iam-policy-binding "$s" --member="serviceAccount:${SA}" \
      --role=roles/secretmanager.secretAccessor --format=none
  done
  ```
  The VM's account is granted secret by secret, so for a secret that does not exist Secret Manager answers 403, not
  404, and `qd-render-secrets` rightly refuses on a 403 ("could not read …; nothing changed", seen in P1 on
  2026-12-05). An empty secret the account is bound to answers 404, which `qd-sm-read` reports as MISSING: everything
  else renders and execution's compose project cannot start (its secret files are missing), which is the correct
  state before P5. At P5 the value is added as the secret's first version.
- **The Pushover pair** (`qd-pushover-app-token`, `qd-pushover-user-key`) is `absent-ok` in the manifest: create
  both as empty secrets with the binding, the same way as the live key above, before the manifest that names them
  reaches the host (a secret that does not exist answers 403 and refuses the render). Add each value as its first
  version when you have it; until then the render writes the absent marker and only Pushover is off
  ([../docs/secrets.md](../docs/secrets.md), "The Pushover pair").
- The restic password must also be kept in the owner's password manager: without it the backups are unreadable.

## 5. Shielded VM, IAP and OS Login

```bash
cp gcp/vm/cloud-init.yaml qd-cloud-init.yaml     # from a checkout of quantdesk-infra
gcloud compute instances create quantdesk-host --zone=us-east1-b --machine-type=e2-standard-4 \
  --image-family=ubuntu-2404-lts-amd64 --image-project=ubuntu-os-cloud \
  --boot-disk-size=60GB --boot-disk-type=pd-balanced \
  --service-account="${SA}" --scopes=cloud-platform \
  --shielded-secure-boot --shielded-vtpm --shielded-integrity-monitoring \
  --metadata=enable-oslogin=TRUE,block-project-ssh-keys=TRUE \
  --metadata-from-file=user-data=qd-cloud-init.yaml \
  --deletion-protection
```
- `--scopes=cloud-platform` with an account that has nothing but per-secret accessor bindings: the scope is wide,
  the identity is not. (The paper host used `--no-service-account`; this host needs an identity for Secret Manager.)
- (proven) shielded VM flags, OS Login, deletion protection, the image family.
- Follow the first boot (10 minutes or so):
  ```bash
  gcloud compute instances get-serial-port-output quantdesk-host --zone=us-east1-b | grep -E "cloud-init|quantdesk" | tail
  gcloud compute ssh quantdesk-host --zone=us-east1-b --tunnel-through-iap -- \
    'cloud-init status --wait; ls /var/lib/quantdesk-bootstrap-done; systemctl is-enabled docker || true'
  ```
  Docker reports `disabled`: it starts at `qd-install-units` ([../docs/runbooks/owner-p1-checklist.md](../docs/runbooks/owner-p1-checklist.md)).

## 6. Snapshot schedule

```bash
gcloud compute resource-policies create snapshot-schedule qd-daily --region=us-east1 \
  --max-retention-days=14 --on-source-disk-delete=keep-auto-snapshots \
  --daily-schedule --start-time=23:30
gcloud compute disks add-resource-policies quantdesk-host --zone=us-east1-b --resource-policies=qd-daily
```
`--start-time` is UTC: 23:30 UTC is after the close in both EST and EDT, and after the 19:30 New York backup in
winter. Snapshots are crash-consistent; the restic backups are the restore path for data, snapshots for the disk.

## 7. Check

```bash
gcloud compute instances describe quantdesk-host --zone=us-east1-b \
  --format="yaml(serviceAccounts, shieldedInstanceConfig, metadata.items[].key, deletionProtection)"
gcloud compute firewall-rules list --format="table(name, direction, sourceRanges.list(), allowed[].map().firewall_rule().list())"
gcloud secrets list --format="value(name)"
```
Expected: the service account `qd-host-secrets` with scope cloud-platform; secure boot, vTPM and integrity
monitoring true; metadata keys `enable-oslogin`, `block-project-ssh-keys`, `user-data`; one firewall rule
(`allow-ssh-from-iap`); the secret names of section 4.

## Rebuild

Rebuilds come from this repository: turn off deletion protection, delete the instance, run section 5 again, then
the owner's P1 checklist from "infra checkout"; restore `/srv/quantdesk` from restic first
([../docs/runbooks/backup-restore.md](../docs/runbooks/backup-restore.md)).
