#!/usr/bin/env bash
set -euo pipefail
npm ci
npm test
npm run build --if-present
# Set PI_BUILD_PATHS to the generated output roots for this project, e.g. dist.
python3 scripts/pi-pack-release.py "${PI_BUILD_PATHS:-}"
