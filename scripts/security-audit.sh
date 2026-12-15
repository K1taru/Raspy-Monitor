#!/usr/bin/env bash
# Fail the hosted gate on any reported advisory, including moderate and low severity.
set -euo pipefail
report=${1:?report directory required}
mkdir -p "$report"
export RASPY_AUDIT_REPORT="$report"
python3 - <<'PY'
import datetime
import json
import os
from pathlib import Path

report = Path(os.environ['RASPY_AUDIT_REPORT'])
report.joinpath('build.json').write_text(json.dumps({
    'scan_started_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
    'commit': os.environ.get('GITHUB_SHA'),
}, indent=2) + '\n')
PY
status=0
pip-audit --require-hashes -r Backend/requirements.txt --format json --output "$report/python-audit.json" || status=1
if ! npm audit --prefix Frontend --audit-level low --json > "$report/npm-audit.json"; then
  echo 'npm audit failed. See npm-audit.json in the security evidence artifact.' >&2
  status=1
fi
npm ls --prefix Frontend --all --json > "$report/npm-inventory.json" || status=1
.venv/bin/python -m pip list --format=json > "$report/python-inventory.json" || status=1
if [[ -d wheelhouse ]]; then
  sha256sum wheelhouse/*.whl > "$report/wheelhouse.sha256" || status=1
fi
exit "$status"
