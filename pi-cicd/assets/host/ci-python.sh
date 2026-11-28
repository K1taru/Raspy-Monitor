#!/usr/bin/env bash
set -euo pipefail
python -m pip install --require-hashes -r requirements-dev.lock
python -m pytest
rm -rf -- dist
python -m build --wheel --no-isolation
python3 scripts/pi-pack-release.py dist
