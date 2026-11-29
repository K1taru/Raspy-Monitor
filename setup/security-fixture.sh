#!/usr/bin/env bash
# Source from a test script. Never point these commands at a deployed Redis or database.
raspy_fixture=$(mktemp -d)
raspy_redis_pid=
trap 'if [[ -n "$raspy_redis_pid" ]]; then kill "$raspy_redis_pid" 2>/dev/null || true; wait "$raspy_redis_pid" 2>/dev/null || true; fi; rm -rf -- "$raspy_fixture"' EXIT
raspy_redis_port=$("$raspy_python" -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')
raspy_redis_password=$("$raspy_python" -c 'import secrets; print(secrets.token_hex(32))')
printf 'bind 127.0.0.1\nport %s\nrequirepass %s\ndir %s\nappendonly yes\n' \
  "$raspy_redis_port" "$raspy_redis_password" "$raspy_fixture" > "$raspy_fixture/redis.conf"
redis-server "$raspy_fixture/redis.conf" > "$raspy_fixture/redis.log" 2>&1 &
raspy_redis_pid=$!
export HARDWARE_CONTROLS=false RASPY_MODE=production PORT=8001
export DB_PATH="$raspy_fixture/monitor.db" LOG_DIR="$raspy_fixture/logs"
export RASPY_ENV_FILE="$raspy_fixture/.env" PUBLIC_ORIGIN=https://raspy.test
export REDIS_URL="redis://:$raspy_redis_password@127.0.0.1:$raspy_redis_port/0"
export SECRET_KEY=fixture-0123456789abcdef0123456789 JWT_SECRET_KEY=fixture-abcdef0123456789abcdef012345
export TUNNEL_ORIGIN_SECRET=fixture-00112233445566778899aabbccdd
TOTP_ENCRYPTION_KEY=$("$raspy_python" -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')
export TOTP_ENCRYPTION_KEY PYTHONPATH=Backend
"$raspy_python" - <<'PY'
import os
import time
from redis import Redis
from redis.exceptions import ConnectionError

client = Redis.from_url(os.environ['REDIS_URL'])
for _ in range(50):
    try:
        client.ping()
        break
    except ConnectionError:
        time.sleep(0.1)
else:
    raise SystemExit('Test Redis failed to start')
PY
