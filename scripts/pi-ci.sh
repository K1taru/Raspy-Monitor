#!/usr/bin/env bash
set -euo pipefail
npm ci --prefix Frontend
npm test --prefix Frontend -- --ci
if [[ "${RASPY_INSTALL_TEST_BROWSER:-0}" == 1 ]]; then
    Frontend/node_modules/.bin/playwright install --with-deps chromium firefox webkit
fi
npm run build --prefix Frontend
python -m pip wheel --only-binary=:all: --require-hashes --wheel-dir wheelhouse -r Backend/requirements.txt
bash setup/prepare-release.sh
bash setup/verify-release.sh
RASPY_REQUIRE_BROWSER_COVERAGE=1 bash setup/verify-browser.sh
bash setup/verify-backup.sh
bash scripts/security-audit.sh "${RUNNER_TEMP:-/tmp}/raspy-security-report"
if [[ -n "${RUNNER_TEMP:-}" && "${GITHUB_EVENT_NAME:-}" == push ]]; then
    python pi-cicd/assets/host/pack-release.py 'Frontend/dist wheelhouse'
fi
