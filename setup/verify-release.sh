#!/usr/bin/env bash
set -euo pipefail
fixture=$(mktemp -d)
trap 'rm -rf -- "$fixture"' EXIT
export HARDWARE_CONTROLS=false DB_PATH="$fixture/monitor.db" LOG_DIR="$fixture"
export SECRET_KEY=fixture-0123456789abcdef0123456789 JWT_SECRET_KEY=fixture-0123456789abcdef0123456789
export RASPY_ENV_FILE="$fixture/.env"
PYTHONPATH=Backend .venv/bin/python setup/verify-hardware.py
PYTHONPATH=Backend .venv/bin/python - <<'PY'
import os
from app import app
from flask_jwt_extended import create_access_token
from unittest.mock import patch
from services import fan_curve
client = app.test_client()
assert client.get('/health').status_code == 200
assert client.get('/ready').status_code == 200
assert client.get('/').status_code == 200
assert client.get('/capabilities').json == {'hardware_controls': False}
assert client.post('/system/reboot').status_code == 403
assert client.post('/system/fan').status_code == 403
assert client.post('/system/governor').status_code == 403
os.environ['HARDWARE_CONTROLS'] = 'true'
with app.app_context():
    regular = create_access_token('1')
    admin = create_access_token('2', additional_claims={'is_admin': True})
assert client.post('/system/reboot', headers={'Authorization': f'Bearer {regular}'}).status_code == 403
with patch('routes.system.power.hardware_request') as reboot:
    assert client.post('/system/reboot', headers={'Authorization': f'Bearer {admin}'}).status_code == 200
    reboot.assert_called_once_with('reboot')
with patch('routes.dist.hardware_available', return_value=True):
    assert client.get('/capabilities').json == {'hardware_controls': True}
# The controller requests the Auto curve before its first wait; no UI action is needed.
with (
    patch.object(fan_curve, 'get_cpu_temperature', return_value=25),
    patch.object(fan_curve, 'get_curve', return_value=[{'temp': 30, 'speed': 0}]),
    patch.object(fan_curve, 'hardware_request') as hardware,
    patch.object(fan_curve.time, 'sleep', side_effect=StopIteration),
):
    try:
        fan_curve._control_loop()
    except StopIteration:
        pass
    hardware.assert_called_once_with('fan_set', value=0)
with patch.object(fan_curve, 'hardware_request') as hardware:
    assert client.post('/system/fan', json={'mode': 'manual', 'speed': 0},
                       headers={'Authorization': f'Bearer {admin}'}).status_code == 200
    hardware.assert_called_once_with('fan_set', value=0)
with (
    patch.object(fan_curve, 'get_cpu_temperature', return_value=33),
    patch.object(fan_curve, 'get_curve', return_value=[{'temp': 30, 'speed': 0}, {'temp': 36, 'speed': 40}]),
    patch.object(fan_curve, 'hardware_request') as hardware,
):
    fan_curve.update_fan_settings(mode='auto')
    hardware.assert_called_once_with('fan_set', value=51)
os.rename(os.environ['DB_PATH'], os.environ['DB_PATH'] + '.saved')
assert client.get('/ready').status_code == 503
PY
