#!/usr/bin/env bash
set -euo pipefail
npm ci --prefix Frontend
npm run build --prefix Frontend
python -m pip wheel --wheel-dir wheelhouse -r Backend/requirements.txt
bash setup/prepare-release.sh
bash setup/verify-release.sh
if [[ -n "${RUNNER_TEMP:-}" && "${GITHUB_EVENT_NAME:-}" != pull_request ]]; then
    python pi-cicd/assets/host/pack-release.py 'Frontend/dist wheelhouse'
fi
