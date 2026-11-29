#!/usr/bin/env bash
set -euo pipefail
export RASPY_ENV_FILE="$1" DB_PATH="$2/monitor.db" LOG_DIR="$3"
export RASPY_MODE=production
exec .venv/bin/python Backend/app.py
