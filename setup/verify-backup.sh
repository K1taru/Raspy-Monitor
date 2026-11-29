#!/usr/bin/env bash
set -euo pipefail
umask 077
raspy_python=${RASPY_TEST_PYTHON:-.venv/bin/python}
fixture=$(mktemp -d)
trap 'rm -rf -- "$fixture"' EXIT
export PYTHONPATH=Backend DB_PATH="$fixture/monitor.db" LOG_DIR="$fixture/logs"
"$raspy_python" - "$fixture" <<'PY'
import sys
from pathlib import Path
from cryptography.fernet import Fernet
from database import init_db, db_connection

key = Fernet.generate_key()
Path(sys.argv[1], '.env').write_text(f'TOTP_ENCRYPTION_KEY={key.decode()}\n')
init_db()
with db_connection(write=True) as conn:
    conn.execute('INSERT INTO users(username, password_hash, is_admin, totp_secret) VALUES (?, ?, 1, ?)',
                 ('fixture', 'test-only', Fernet(key).encrypt(b'fixture-only')))
    conn.execute('INSERT INTO auth_sessions VALUES (?, 1, 9999999999, 0)', ('restored-fixture',))
PY
age-keygen -o "$fixture/identity" 2>/dev/null
age-keygen -y "$fixture/identity" > "$fixture/recipient"
"$raspy_python" setup/security-backup.py "$DB_PATH" "$fixture/.env" "$fixture/archives" "$fixture/recipient"
mkdir "$fixture/restore"
age -d -i "$fixture/identity" "$fixture"/archives/*.age | tar -xf - -C "$fixture/restore"
"$raspy_python" setup/verify-restore.py "$fixture/restore"
"$raspy_python" - "$fixture/restore/monitor.db" <<'PY'
import sqlite3
import sys
with sqlite3.connect(sys.argv[1]) as conn:
    assert conn.execute('SELECT username FROM users').fetchone() == ('fixture',)
    assert conn.execute('SELECT count(*) FROM auth_sessions').fetchone() == (0,)
PY
