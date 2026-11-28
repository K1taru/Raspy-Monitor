#!/usr/bin/env bash
set -euo pipefail
export RASPY_ENV_FILE="$1" DB_PATH="$2/monitor.db" LOG_DIR="$3"
export HARDWARE_CONTROLS=false BIND_HOST=127.0.0.1 FLASK_DEBUG=false
exec .venv/bin/python Backend/app.py
