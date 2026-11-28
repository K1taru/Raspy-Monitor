#!/usr/bin/env bash
set -euo pipefail
fixture=$(mktemp -d)
trap 'rm -rf -- "$fixture"' EXIT
export HARDWARE_CONTROLS=false DB_PATH="$fixture/monitor.db" LOG_DIR="$fixture"
export SECRET_KEY=fixture JWT_SECRET_KEY=fixture
export RASPY_ENV_FILE="$fixture/.env"
PYTHONPATH=Backend .venv/bin/python - <<'PY'
import os
from app import app
client = app.test_client()
assert client.get('/health').status_code == 200
assert client.get('/ready').status_code == 200
assert client.get('/').status_code == 200
assert client.get('/capabilities').json == {'hardware_controls': False}
assert client.post('/system/reboot').status_code == 403
assert client.post('/system/fan').status_code == 403
assert client.post('/system/governor').status_code == 403
os.rename(os.environ['DB_PATH'], os.environ['DB_PATH'] + '.saved')
assert client.get('/ready').status_code == 503
PY
