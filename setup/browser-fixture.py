"""Run a production-mode test app with a fake hardware broker."""
import os

from app import create_app
from core.authentication import digest, now
from database import db_connection
from routes import dist
from routes.system import fan, power
from services import fan_curve
from werkzeug.security import generate_password_hash
from waitress import serve

fixture = os.environ['RASPY_ENV_FILE']
if not os.path.isabs(fixture) or os.path.dirname(fixture) != os.path.dirname(os.environ['DB_PATH']):
    raise RuntimeError('A disposable test database is required')

app = create_app({'START_BACKGROUND': False})
with db_connection(write=True) as conn:
    password_hash = generate_password_hash('Browser fixture sample passphrase')
    for engine in ('chromium', 'firefox', 'webkit'):
        user = conn.execute('INSERT INTO users(username, password_hash, is_admin, password_update_required) '
                            'VALUES (?, ?, 1, 0)', (f'browser-test-{engine}', password_hash)).lastrowid
        conn.execute('INSERT INTO activation_codes VALUES (?, ?, ?)',
                     (user, digest(f'browser-fixture-activation-{engine}'), now() + 600))
    conn.execute('INSERT INTO metrics_history(cpu_temp, cpu_freq, cpu_percent, ram_percent, disk_percent) '
                 'VALUES (45, 1500, 15, 12, 9)')

os.environ['HARDWARE_CONTROLS'] = 'true'
dist.hardware_available = lambda: True
fan.hardware_request = lambda *_args, **_kwargs: {'available': True, 'override_active': True}
fan_curve.hardware_request = lambda *_args, **_kwargs: None
power.hardware_request = lambda *_args, **_kwargs: None
serve(app, host='127.0.0.1', port=app.config['PORT'])
