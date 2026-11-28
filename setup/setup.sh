#!/bin/bash
# setup.sh — One-shot setup for Raspy Monitor
#
# Builds the frontend, creates the Python environment and database,
# and starts the monitoring service.
#
# Usage:
#   sudo ./setup.sh <username>
#
# All paths are read from .env so you can override them there.
# Configurable env vars (with their defaults):
#   PROJECT_DIR       directory containing setup/ (auto-derived if unset)

set -e

# ---------------------------------------------------------------------------
# Validate invocation
# ---------------------------------------------------------------------------
if [ "$EUID" -ne 0 ]; then
    echo "ERROR: Run this script with sudo" >&2
    exit 1
fi

USERNAME="${1:-}"
if [ -z "$USERNAME" ]; then
    echo "Usage: $0 <username>" >&2
    exit 1
fi

USERHOME=$(eval echo ~"$USERNAME")
if [ ! -d "$USERHOME" ]; then
    echo "ERROR: User '$USERNAME' not found or has no home directory" >&2
    exit 1
fi

# ---------------------------------------------------------------------------
# Load the project environment
# ---------------------------------------------------------------------------
SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
DEFAULT_PROJECT_DIR=$(dirname "$SCRIPT_DIR")
ENV_FILE="$DEFAULT_PROJECT_DIR/.env"
if [ -f "$ENV_FILE" ]; then
    # Export only lines that look like KEY=VALUE (skip comments and blanks)
    set -a
    # shellcheck disable=SC1090
    source <(grep -E '^[A-Za-z_][A-Za-z0-9_]*=' "$ENV_FILE")
    set +a
else
    echo "ERROR: .env not found at $ENV_FILE" >&2
    echo "       Copy .env.example to .env and fill in your values" >&2
    exit 1
fi

# ---------------------------------------------------------------------------
# Resolve paths (env overrides take priority, defaults derived from username)
# ---------------------------------------------------------------------------
PROJECT_DIR="${PROJECT_DIR:-$DEFAULT_PROJECT_DIR}"
BACKEND_DIR="$PROJECT_DIR/Backend"
FRONTEND_DIR="$PROJECT_DIR/Frontend"
PORT="${PORT:-8001}"
SERVICE_NAME="raspy-monitor"

if [ ! -d "$PROJECT_DIR" ]; then
    echo "ERROR: $PROJECT_DIR not found" >&2
    echo "       Clone the repo first: git clone <url> $PROJECT_DIR" >&2
    exit 1
fi

echo "=========================================="
echo "Raspy Monitor Setup"
echo "=========================================="
echo "User        : $USERNAME"
echo "Project dir : $PROJECT_DIR"
echo "Port        : $PORT"
echo "Service     : $SERVICE_NAME  (systemd unit: ${SERVICE_NAME}.service)"
echo ""

cd "$PROJECT_DIR"

# Ensure all setup scripts are executable (handles Windows CRLF line endings)
sed -i 's/\r$//' setup/setup.sh setup/init-users.sh
chmod +x setup/setup.sh setup/init-users.sh

# ========================================
echo "[1/4] Building frontend..."
su - "$USERNAME" -c "
    # Source nvm if installed (common on Pi / user installs)
    [ -s \"\$HOME/.nvm/nvm.sh\" ] && . \"\$HOME/.nvm/nvm.sh\"
    cd '$FRONTEND_DIR' && npm install && npm run build
"
echo "[ok] Frontend built"

# ========================================
# 2. Python venv + dependencies
# ========================================
echo "[2/4] Setting up Python backend..."

if [ ! -d "$BACKEND_DIR/venv" ]; then
    python3 -m venv "$BACKEND_DIR/venv"
    echo "      Created virtualenv"
fi

"$BACKEND_DIR/venv/bin/pip" install --upgrade pip > /dev/null 2>&1
"$BACKEND_DIR/venv/bin/pip" install -r "$BACKEND_DIR/requirements.txt" > /dev/null 2>&1
echo "[ok] Backend dependencies installed"

# ========================================
# 3. Systemd service (write + enable only)
# ========================================
echo "[3/4] Installing systemd service..."
SERVICE_FILE="/etc/systemd/system/${SERVICE_NAME}.service"

# Stop the service first if it is already running, so we can safely
# initialise the database in step 4 without a concurrent writer.
if systemctl is-active --quiet "$SERVICE_NAME" 2>/dev/null; then
    echo "      Stopping existing $SERVICE_NAME service ..."
    systemctl stop "$SERVICE_NAME"
fi

cat > "$SERVICE_FILE" << EOF
[Unit]
Description=Raspy Monitor Backend
After=network.target

[Service]
Type=simple
User=$USERNAME
WorkingDirectory=$BACKEND_DIR
EnvironmentFile=$PROJECT_DIR/.env
ExecStart=$BACKEND_DIR/venv/bin/python app.py
Restart=always
RestartSec=5
NoNewPrivileges=yes

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable "$SERVICE_NAME"
echo "[ok] $SERVICE_FILE (written + enabled)"

# ========================================
# 4. Database init  (runs BEFORE the service starts)
# ========================================
echo "[4/4] Initializing database..."
cd "$BACKEND_DIR"
sudo -u "$USERNAME" "$BACKEND_DIR/venv/bin/python" - << 'PY'
import os
from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(os.getcwd()), '.env'))
from database import init_db
init_db()
print("[ok] init_db() completed")
PY
echo "[ok] Database ready"

# Start the service now that the DB is fully initialised
echo "      Starting $SERVICE_NAME ..."
systemctl restart "$SERVICE_NAME"
echo "[ok] $SERVICE_NAME started"

# ========================================
# Done
# ========================================
echo ""
echo "=========================================="
echo "Setup complete!"
echo "=========================================="
systemctl status "$SERVICE_NAME" --no-pager -l
echo ""
echo "Useful commands:"
echo "  sudo systemctl restart $SERVICE_NAME"
echo "  sudo journalctl -u $SERVICE_NAME -f            # app-level logs (journalctl)"
echo "  tail -f $BACKEND_DIR/logs/raspy-monitor-ops.log  # verbose ops log"
echo "  http://localhost:${PORT}  (or your tunnel URL)"
echo ""
echo "If users were not created, re-run user init manually:"
echo "  sed -i 's/\\r$//' $PROJECT_DIR/setup/init-users.sh && chmod +x $PROJECT_DIR/setup/init-users.sh"
echo "  cd $PROJECT_DIR && setup/init-users.sh"
echo ""
