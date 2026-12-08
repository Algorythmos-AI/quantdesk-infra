# Security

This repository builds the host of a **live-money** trading system. Treat every finding as urgent.

## Reporting

Report privately to the owner (the Algorythmos-AI maintainers), never in a public issue, a pull request
description or a chat that others can read. Do not include a key, token, password, account number or host
address in the report; describe where it is instead.

## What is in scope

- Anything that could let a container reach a host it should not (the egress allowlist, `qd-firewall`, the
  metadata block), read another app's secrets, or escape its hardening.
- Anything in `qd-deploy`, `qd-rollback`, `qd-install-units`, `qd-render-units` or `qd-render-secrets` that could
  run unintended commands as root, deploy inside the deploy window or while armed, or leak a value.
- A secret value, an account number or a production secret name committed anywhere. Gitleaks runs as the local
  pre-commit hook (`.pre-commit-config.yaml`), not in CI. CI runs `make ci` (shellcheck, Python lint, yamllint,
  actionlint, compose config, the hardening check, the secrets manifest check, `ci/check-no-prod-secret-names.py`,
  the tests, the cloud-init schema and Trivy with its misconfiguration and secret scanners) and the proxy and stack
  tests, plus CodeQL.

## Standing rules

- Secrets live only in GCP Secret Manager, written by the owner. They reach containers as 0400 files on tmpfs.
- No agent or automation has access to the GCP project or the host. The owner runs every host step. The one
  exception is the scoped deviation from D-030 for P1 and P2 recorded in `docs/runbooks/p1-record.md` and
  `docs/runbooks/p2-record.md` ("Deviation from D-030, recorded"): non-secret steps in the owner's own signed-in
  session, never a secret value.
- The docker group is root-equivalent; only the owner logs in to the host.
- A suspected key exposure: kill state 1, disarm, revoke at the issuer, then rotate
  ([docs/runbooks/secret-rotation.md](docs/runbooks/secret-rotation.md)).
