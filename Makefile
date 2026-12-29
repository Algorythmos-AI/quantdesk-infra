# quantdesk-infra. `make ci` is the same gate the CI workflow runs. A tool that is not installed is SKIPPED with a
# loud line (never silently passed); CI installs every one of them.
SHELL := /bin/bash
.SHELLFLAGS := -euo pipefail -c
PY ?= $(shell [ -x ../.venv/bin/python ] && echo ../.venv/bin/python || echo python3)
SHELL_SCRIPTS := $(shell grep -lE '^\#!.*(bash|/sh)' bin/* secrets/* compose/postgres/initdb/* ci/*.sh tests/*.sh tests/*/*.sh tests/stubs/* tests/stubs-secrets/* 2>/dev/null) bin/qd-lib.sh
# CI runs the arming tests in parts beside the rest (.github/workflows/ci.yml); empty here: `make ci` runs every test
PYTEST_ARGS ?=
PROJECTS := qd-platform qd-execution qd-market-data qd-gap-hunter qd-options-clone qd-research
TRIVY_IMAGE := aquasec/trivy:0.76.2@sha256:8f6bb947dbc528902e11f2f5be52f7b519f6a39d5d148f41166f2040499768fb

.PHONY: ci python-lint shellcheck yamllint actionlint compose-config hardening secrets-check prod-names test cloud-init-schema \
        trivy-config proxy-test stack-test fullstack-test

ci: shellcheck python-lint yamllint actionlint compose-config hardening secrets-check prod-names test cloud-init-schema trivy-config
	@echo "make ci: done (any SKIP line above is a check this machine could not run; CI runs it)"

shellcheck:
	shellcheck -x $(SHELL_SCRIPTS)
	@echo "shellcheck: $(words $(SHELL_SCRIPTS)) scripts clean"

PY_FILES := bin/qd-render-units bin/qd-report tools/host-status ci/check-compose-hardening.py ci/check-secrets-manifest.py ci/check-no-prod-secret-names.py tests/test_render_units.py tests/test_compose_hardening.py tests/test_host_commands.py tests/test_secrets_manifest.py tests/test_release_workflow.py tests/test_d032_compose.py tests/test_report.py tests/test_status_report.py tests/test_report_mail.py tests/test_daily_check.py tests/test_clone_turnup.py tests/test_auto_arm.py tests/test_auto_arm_compose.py tests/test_quiet_pages.py tests/test_config_check.py tests/test_rehearsal_postgres.py tests/test_ci_parts.py tests/pytest_parts.py \
            tests/fullstack/fullstack_driver.py tests/fullstack/test_fullstack_driver.py

python-lint:
	$(PY) -m ruff check $(PY_FILES)
	$(PY) -m ruff format --check $(PY_FILES)
	$(PY) -m mypy --strict --scripts-are-modules $(PY_FILES)

yamllint:
	$(PY) -m yamllint --strict .

actionlint:
	@if command -v actionlint >/dev/null; then actionlint; echo "actionlint: clean"; \
	else echo "SKIP actionlint: not installed"; fi

compose-config:
	@for p in $(PROJECTS); do docker compose -p $$p -f compose/$$p.yaml --profile jobs config -q; echo "compose config: $$p ok"; done
	@docker compose -f tests/proxy/compose.yaml config -q && echo "compose config: proxy-test ok"

hardening:
	$(PY) ci/check-compose-hardening.py

secrets-check:
	$(PY) ci/check-secrets-manifest.py

prod-names:
	$(PY) ci/check-no-prod-secret-names.py

test:
	$(PY) -m pytest -q -rs $(PYTEST_ARGS) tests
	tests/test_deploy.sh
	tests/test_kill.sh
	tests/test_md_live.sh
	tests/test_deploy_notify.sh
	tests/test_sm_read.sh
	tests/test_main_digest.sh
	tests/test_status.sh
	tests/test_disk_check.sh
	tests/test_backup.sh
	tests/test_rehearsal.sh
	@if [ "$$(uname -s)" = Linux ] && sudo -n true 2>/dev/null; then sudo env "PATH=$$PATH" tests/test_render_secrets.sh; \
	else tests/test_render_secrets.sh; fi
	PY=$(PY) ci/units-verify.sh

cloud-init-schema:
	@if command -v cloud-init >/dev/null; then cloud-init schema --config-file gcp/vm/cloud-init.yaml; \
	else echo "SKIP cloud-init schema: cloud-init is not installed here"; fi

trivy-config:
	@if command -v trivy >/dev/null; then trivy fs --scanners misconfig,secret --exit-code 1 --severity HIGH,CRITICAL .; \
	elif docker info >/dev/null 2>&1; then docker run --rm -v "$$PWD:/src:ro" $(TRIVY_IMAGE) fs --scanners misconfig,secret --exit-code 1 --severity HIGH,CRITICAL /src; \
	else echo "SKIP trivy config: neither trivy nor a Docker daemon is available"; fi

# Needs a Docker daemon (and is not part of `make ci` locally; CI runs both). Never on quantdesk-host.
proxy-test:
	tests/proxy/run.sh

stack-test:
	tests/stack/run.sh

# Needs a Docker daemon and QD_IMAGE_API (the api image, by digest); CI's fullstack workflow pulls it. Never on quantdesk-host.
fullstack-test:
	tests/fullstack/run.sh
