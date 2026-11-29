#!/usr/bin/env bash
# Install the wheels built and tested for this release on ARM64.
set -euo pipefail
python3 -m venv .venv
.venv/bin/python -m pip install --require-hashes --no-index --find-links wheelhouse -r Backend/requirements.txt
test -f Frontend/dist/index.html
