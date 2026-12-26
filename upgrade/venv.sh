#!/usr/bin/env bash
# The old order service's own days, written by the old order service itself (past.py), under one Python for this only.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd); python3 -m venv /root/venv
/root/venv/bin/pip -q install --require-hashes -r /root/src/execution-old/requirements.txt
/root/venv/bin/pip -q install hatchling; /root/venv/bin/pip -q install --no-deps --no-build-isolation /root/src/core
cd /root/src/execution-old; PYTHONPATH=src:tests /root/venv/bin/python -B "$here/past.py" /root/past
rm -rf /srv/quantdesk/execution; cp -R /root/past/data /srv/quantdesk/execution; chown -R 10020:10020 /srv/quantdesk/execution; chmod 0750 /srv/quantdesk/execution
