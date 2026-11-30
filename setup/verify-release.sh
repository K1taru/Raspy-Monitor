#!/usr/bin/env bash
set -euo pipefail
raspy_python=${RASPY_TEST_PYTHON:-.venv/bin/python}
source setup/security-fixture.sh
"$raspy_python" setup/verify-hardware.py
"$raspy_python" tests/test_security.py
python3 -m unittest discover -s tests -p test_pull_service.py
python3 -m unittest discover -s tests -p test_cicd.py
