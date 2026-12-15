#!/usr/bin/env bash
set -euo pipefail
raspy_python=${RASPY_TEST_PYTHON:-.venv/bin/python}
results=$(realpath -m "${RASPY_BROWSER_RESULTS:-${RUNNER_TEMP:-$PWD/Frontend}/test-results}")
source setup/security-fixture.sh
raspy_app_pid=
raspy_tunnel_pid=
cleanup() {
  local pid
  for pid in "$raspy_app_pid" "$raspy_tunnel_pid" "$raspy_redis_pid"; do
    if [[ -n "$pid" ]]; then
      kill "$pid" 2>/dev/null || true
      wait "$pid" 2>/dev/null || true
    fi
  done
  rm -rf -- "$raspy_fixture"
}
trap cleanup EXIT
port() {
  "$raspy_python" -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])'
}
PORT=$(port)
PUBLIC_ORIGIN="https://127.0.0.1:$(port)"
RASPY_TEST_PYTHON=$(realpath -s "$raspy_python")
export PORT PUBLIC_ORIGIN RASPY_TEST_PYTHON
openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj /CN=127.0.0.1 -addext subjectAltName=IP:127.0.0.1 \
  -keyout "$raspy_fixture/key.pem" -out "$raspy_fixture/cert.pem" >/dev/null 2>&1
"$raspy_python" setup/browser-fixture.py > "$raspy_fixture/app.log" 2>&1 &
raspy_app_pid=$!
node setup/browser-tunnel.mjs "$raspy_fixture/cert.pem" "$raspy_fixture/key.pem" &
raspy_tunnel_pid=$!
for _ in {1..40}; do
  if curl -kfsS "$PUBLIC_ORIGIN/ready" >/dev/null 2>&1; then break; fi
  sleep 0.25
done
if ! curl -kfsS "$PUBLIC_ORIGIN/ready" >/dev/null; then cat "$raspy_fixture/app.log"; exit 1; fi
cd Frontend
./node_modules/.bin/playwright test --workers=1 --output="$results" "$@"
