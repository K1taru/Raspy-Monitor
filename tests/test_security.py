"""Production configuration and HTTP authentication integration tests."""
import os
import sqlite3
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import pyotp
from flask_jwt_extended import decode_token
from redis import Redis
from werkzeug.security import generate_password_hash

from app import create_app
from core import authentication
from database import db_connection
from database.db import DB_PATH
from services.cicd_projects import Project


ORIGIN = os.environ['PUBLIC_ORIGIN']
HEADERS = {
    'Origin': ORIGIN,
    'X-Raspy-Origin': os.environ['TUNNEL_ORIGIN_SECRET'],
    'X-Raspy-Transport': 'https',
    'CF-Connecting-IP': '203.0.113.12',
}
PASSWORD = 'Test fixture only with spaces and 🌿'


class AuthenticationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute('''CREATE TABLE users (id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL,
                is_admin INTEGER DEFAULT 0, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
            conn.execute("INSERT INTO users VALUES (41, 'legacy', ?, 1, '2025-01-01')",
                         (generate_password_hash('old-password'),))
        cls.app = create_app({'START_BACKGROUND': False})
        cls.redis = Redis.from_url(os.environ['REDIS_URL'])

    def setUp(self):
        self.client = self.app.test_client()
        self.redis.flushdb()
        self.csrf = None

    def request(self, path, data=None, *, client=None, headers=None, read=False):
        client = client or self.client
        request_headers = HEADERS | ({'X-CSRF-Token': self.csrf} if self.csrf else {}) | (headers or {})
        if read:
            return client.get(path, base_url=ORIGIN, headers=request_headers)
        return client.post(path, json=data or {}, headers=request_headers, base_url=ORIGIN)

    def password_login(self, user, password=PASSWORD):
        self.csrf = self.request('/auth/login', read=True).json['csrf']
        return self.request('/auth/login', {'username': user, 'password': password})

    def enroll(self, name, admin=False, legacy=False):
        activation = f'fixture-enrollment-code-{name}'
        code = authentication.digest(activation)
        if not legacy:
            with db_connection(write=True) as conn:
                conn.execute('INSERT INTO users(username, is_admin, password_hash, password_update_required) '
                             'VALUES (?, ?, ?, 0)', (name, admin, generate_password_hash(PASSWORD)))
        with db_connection(write=True) as conn:
            conn.execute('INSERT INTO activation_codes SELECT id, ?, ? FROM users WHERE username=?',
                         (code, authentication.now() + 600, name))
        result = self.password_login(name, 'old-password' if legacy else PASSWORD)
        self.assertEqual(result.status_code, 200, result.json)
        self.assertEqual(result.json['next'], 'enroll')
        self.assertEqual(self.request('/metrics/current', read=True).status_code, 401)
        self.assertEqual(self.request('/auth/enroll', {'activation_code': 'wrong'}).status_code, 401)
        response = self.request('/auth/enroll', {'activation_code': activation})
        self.assertEqual(response.status_code, 200, response.json)
        generator = pyotp.TOTP(response.json['seed'])
        response = self.request('/auth/enroll/confirm', {
            'totp': generator.now(), 'new_password': PASSWORD,
        })
        self.assertEqual(response.status_code, 200, response.json)
        self.assertEqual(response.json['user']['is_admin'], admin)
        self.assertIn('HttpOnly', '\n'.join(response.headers.getlist('Set-Cookie')))
        self.assertIn('Secure', '\n'.join(response.headers.getlist('Set-Cookie')))
        self.assertIn('SameSite=Strict', '\n'.join(response.headers.getlist('Set-Cookie')))
        self.csrf = self.client.get_cookie('__Host-raspy-csrf', domain='raspy.test').value
        return generator

    def test_proxy_readiness_and_secrets(self):
        self.assertEqual(self.client.get('/ready', base_url='http://127.0.0.1:8001').status_code, 200)
        self.assertEqual(self.client.get('/', base_url=ORIGIN).status_code, 403)
        self.assertEqual(self.request('/', headers={'CF-Connecting-IP': '::1, 192.0.2.1'}, read=True).status_code, 403)
        self.assertEqual(self.client.get('/', base_url='https://invalid.test').status_code, 400)
        response = self.request('/', read=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn("frame-ancestors 'none'", response.headers['Content-Security-Policy'])
        self.assertIn('max-age', response.headers['Strict-Transport-Security'])
        response.close()
        with patch.dict(os.environ, SECRET_KEY=os.environ['JWT_SECRET_KEY']):
            with self.assertRaises(RuntimeError):
                create_app({'START_BACKGROUND': False})
        self.assertIsNotNone(authentication.password_problem('123456789012345'))

    def test_cicd_status_and_pull_authorization(self):
        self.assertEqual(self.request('/cicd/status', read=True).status_code, 401)
        self.assertEqual(self.request('/cicd/check').status_code, 401)
        self.enroll('pipeline-viewer')
        status = self.request('/cicd/status', read=True)
        self.assertEqual(status.status_code, 200)
        self.assertEqual(status.json['repository'], 'K1taru/Raspy-Monitor')
        self.assertEqual(status.headers['Cache-Control'], 'no-store')
        project = Project('Worker', Path('/fixture/Worker/.deploy'), allow_pull=True)
        read_only = Project('Website', Path('/fixture/Website/.deploy'))
        projects = {project.name: project, read_only.name: read_only}
        check = '/cicd/check?project=Worker'
        with patch('routes.cicd.projects', return_value=projects), \
             patch('routes.cicd.cicd.systemctl') as command:
            self.assertEqual(self.request(check).json['code'], 'admin_required')
            self.assertEqual(self.request('/cicd/status?project=../Worker', read=True).status_code, 404)
            self.client = self.app.test_client()
            self.enroll('pipeline-admin', admin=True)
            self.assertEqual(self.request(check, headers={'X-CSRF-Token': 'wrong'})
                             .json['code'], 'csrf_failed')
            csrf = self.csrf
            self.csrf = None
            self.assertEqual(self.request(check).json['code'], 'csrf_failed')
            self.csrf = csrf
            command.assert_not_called()
            self.assertEqual(self.request(check, {'unit': 'ignored.service'}).status_code, 202)
            for name, code in [('Website', 503), ('../Worker', 404)]:
                self.assertEqual(self.request(f'/cicd/check?project={name}').status_code, code)
            command.assert_called_once_with('--no-block', 'start', 'worker-pull.service')

    def test_camera_preview_authorization_and_cleanup(self):
        path = '/camera/preview'
        authorize = '/camera/authorize'
        with patch('routes.camera.subprocess') as camera_subprocess:
            self.assertEqual(self.request(path, read=True).status_code, 401)
            self.assertEqual(self.request(authorize, {'password': PASSWORD}).status_code, 401)
            self.enroll('camera-viewer')
            self.assertEqual(self.request(path, read=True).json['code'], 'admin_required')
            self.assertEqual(self.request(authorize, {'password': PASSWORD}).json['code'], 'admin_required')
            self.client = self.app.test_client()
            generator = self.enroll('camera-admin', admin=True)
            self.assertEqual(self.request(path, read=True).json['code'], 'camera_password_required')
            self.assertEqual(self.request(authorize, {'password': PASSWORD}, headers={'X-CSRF-Token': 'wrong'})
                             .json['code'], 'csrf_failed')
            self.assertEqual(self.request(authorize, {'password': 'wrong'}).json['code'], 'step_up_failed')
            self.assertEqual(self.request(authorize, {'totp': generator.now()}).json['code'], 'step_up_failed')
            authorization = self.request(authorize, {'password': PASSWORD})
            self.assertEqual(authorization.status_code, 200)
            self.assertEqual(authorization.headers['Cache-Control'], 'no-store')
            self.assertEqual(self.request(path, read=True).json['code'], 'camera_password_required')
            self.assertEqual(self.request(path, read=True, headers={'X-Camera-Token': 'wrong'})
                             .json['code'], 'camera_password_required')
            camera_subprocess.Popen.assert_not_called()

        headers = {'X-Camera-Token': authorization.json['token']}
        command = (sys.executable, '-c',
                   'import os, time; os.write(1, bytes.fromhex("ffd8ffd9")); time.sleep(10)')
        with patch('routes.camera.COMMAND', command):
            response = self.request(path, read=True, headers=headers)
            try:
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.headers['Cache-Control'], 'no-store')
                self.assertEqual(next(iter(response.response)), b'/9j/2Q==\n')
                self.assertEqual(self.request(path, read=True, headers=headers).status_code, 409)
            finally:
                response.close()
            self.assertEqual(self.request('/auth/refresh').status_code, 200)
            with self.request(path, read=True, headers=headers) as reopened:
                self.assertEqual(reopened.status_code, 200)
        self.assertEqual(self.request('/auth/logout').status_code, 200)
        self.assertEqual(self.request(path, read=True, headers=headers).status_code, 401)
        self.assertEqual(self.password_login('camera-admin').json['next'], 'totp')
        future = authentication.now() + 30
        with patch.object(authentication, 'now', return_value=future):
            self.assertEqual(self.request('/auth/mfa', {'totp': generator.at(future)}).status_code, 200)
        self.assertEqual(self.request(path, read=True, headers=headers).json['code'], 'camera_password_required')

    def test_migration_admin_step_up_and_replay(self):
        generator = self.enroll('legacy', admin=True, legacy=True)
        self.assertEqual(self.request('/auth/verify', read=True).json['user']['id'], '41')
        with patch.dict(os.environ, HARDWARE_CONTROLS='true'), patch('routes.system.power.hardware_request') as broker:
            self.assertEqual(self.request('/system/reboot').status_code, 403)
            self.assertEqual(self.request('/system/reboot', {'password': PASSWORD, 'totp': generator.now()})
                             .json['code'], 'step_up_failed')
            self.assertEqual(self.request('/system/reboot', headers={'Origin': 'https://elsewhere.test'}).status_code, 403)
            future = authentication.now() + 30
            with patch.object(authentication, 'now', return_value=future):
                code = generator.at(future)
                self.assertEqual(self.request('/system/reboot', {'password': PASSWORD}).json['code'], 'step_up_failed')
                self.assertEqual(self.request('/system/reboot', {'totp': code}).json['code'], 'step_up_failed')
                broker.assert_not_called()
                self.assertEqual(self.request('/system/reboot', {'password': PASSWORD, 'totp': code}).status_code, 200)
                self.assertEqual(self.request('/system/reboot', {'password': PASSWORD, 'totp': code}).status_code, 403)
            broker.assert_called_once_with('reboot')

    def test_viewer_and_refresh_reuse(self):
        generator = self.enroll('viewer')
        with patch.dict(os.environ, HARDWARE_CONTROLS='true'):
            for path in ('/system/reboot', '/system/fan', '/system/fan/curve', '/system/governor'):
                self.assertEqual(self.request(path).json['code'], 'admin_required')
        old_refresh = self.client.get_cookie('__Host-raspy-refresh', domain='raspy.test').value
        self.assertEqual(self.request('/auth/refresh', headers={'X-CSRF-Token': 'wrong'}).status_code, 403)
        self.assertEqual(self.request('/auth/refresh').status_code, 200)
        other = self.app.test_client()
        other.set_cookie('__Host-raspy-refresh', old_refresh, domain='raspy.test')
        self.assertEqual(self.request('/auth/refresh', client=other).status_code, 401)
        self.assertEqual(self.request('/auth/verify', read=True).status_code, 401)
        self.assertEqual(self.password_login('viewer').json['next'], 'totp')
        self.assertEqual(self.request('/auth/mfa', {'totp': generator.now()}).status_code, 401)
        future = authentication.now() + 30
        with patch.object(authentication, 'now', return_value=future):
            self.assertEqual(self.request('/auth/mfa', {'totp': generator.at(future)}).status_code, 200)
        self.csrf = self.client.get_cookie('__Host-raspy-csrf', domain='raspy.test').value
        self.assertEqual(self.request('/auth/logout').status_code, 200)
        self.assertEqual(self.request('/auth/verify', read=True).status_code, 401)

    def test_pending_totp_resumes_without_granting_access(self):
        generator = self.enroll('pending-viewer')
        self.assertEqual(self.request('/auth/logout').status_code, 200)
        self.assertEqual(self.password_login('pending-viewer').json['next'], 'totp')
        pending = '/auth/login/pending'
        csrf = self.csrf
        self.assertEqual(self.request(pending, client=self.app.test_client(), read=True).json, {'next': None})
        response = self.request(pending, read=True)
        self.assertEqual(response.json, {'next': 'totp', 'csrf': csrf, 'password_update_required': False})
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        self.assertEqual(self.request('/auth/mfa', {'totp': generator.now()}, headers={'X-CSRF-Token': 'wrong'})
                         .json['code'], 'challenge_failed')
        self.assertEqual(self.request('/auth/mfa', {'totp': 'invalid'}).json['code'], 'invalid_totp')
        self.assertEqual(self.request('/metrics/current', read=True).status_code, 401)
        self.assertEqual(self.request(pending, read=True).json['csrf'], csrf)
        future = authentication.now() + 30
        with patch.object(authentication, 'now', return_value=future):
            self.assertEqual(self.request('/auth/mfa', {'totp': generator.at(future)}).status_code, 200)
        self.assertEqual(self.request(pending, read=True).json, {'next': None})
        self.assertEqual(self.request('/metrics/current', read=True).status_code, 200)

    def test_pending_totp_expires_and_can_be_cancelled(self):
        self.enroll('cancel-viewer')
        self.assertEqual(self.request('/auth/logout').status_code, 200)
        started = authentication.now()
        with patch('routes.auth.auth.now', return_value=started):
            self.assertEqual(self.password_login('cancel-viewer').json['next'], 'totp')
        pending = '/auth/login/pending'
        with patch('routes.auth.auth.now', return_value=started + 299):
            self.assertEqual(self.request(pending, read=True).json['next'], 'totp')
        with patch('routes.auth.auth.now', return_value=started + 300):
            self.assertEqual(self.request(pending, read=True).json, {'next': None})
            self.assertEqual(self.request('/auth/mfa', {'totp': '000000'}).json['code'], 'challenge_failed')
        self.assertEqual(self.password_login('cancel-viewer').json['next'], 'totp')
        cancel = '/auth/login/cancel'
        self.assertEqual(self.request(cancel, headers={'X-CSRF-Token': 'wrong'}).status_code, 403)
        self.assertEqual(self.request(pending, read=True).json['next'], 'totp')
        self.assertEqual(self.request(cancel).status_code, 204)
        self.assertEqual(self.request(pending, read=True).json, {'next': None})
        self.assertEqual(self.request('/auth/mfa', {'totp': '000000'}).json['code'], 'challenge_failed')

    def test_independent_account_and_ip_limits(self):
        self.csrf = self.request('/auth/login', read=True).json['csrf']
        data = {'username': 'missing', 'password': 'wrong'}
        answers = [self.request('/auth/login', data) for _ in range(6)]
        self.assertEqual([item.status_code for item in answers], [401] * 5 + [429])
        self.assertEqual(self.request('/auth/login', data, headers={'CF-Connecting-IP': '2001:db8::42'})
                         .status_code, 429)
        for index in range(14):
            result = self.request('/auth/login', data | {'username': f'missing-{index}'})
            self.assertEqual(result.status_code, 401)
        result = self.request('/auth/login', data | {'username': 'different'})
        self.assertEqual(result.status_code, 429)
        self.assertIn('Retry-After', result.headers)

    def test_fan_and_governor_writes_use_admin_session(self):
        self.enroll('controls', admin=True)
        curve = [{'temp': 40, 'speed': 50}]
        controls = (
            ('/system/fan', {'mode': 'manual'}),
            ('/system/fan', {'speed': 25}),
            ('/system/fan/curve', {'points': curve}),
            ('/system/governor', {'governor': 'powersave'}),
        )
        with (patch.dict(os.environ, HARDWARE_CONTROLS='true'),
              patch('services.fan_curve.hardware_request') as fan,
              patch('routes.system.governor.hardware_request') as governor,
              patch('routes.system.governor.open', unittest.mock.mock_open(read_data='powersave performance'))):
            for path, data in controls:
                self.assertEqual(self.request(path, data, client=self.app.test_client()).status_code, 401)
                self.assertEqual(self.request(path, data, headers={'X-CSRF-Token': 'wrong'}).json['code'], 'csrf_failed')
            fan.assert_not_called()
            governor.assert_not_called()
            for path, data in controls:
                response = self.request(path, data)
                self.assertEqual(response.status_code, 200, response.json)
            self.assertEqual(fan.call_count, 2)
            fan.assert_called_with('fan_set', value=64)
            governor.assert_called_once_with('governor', value='powersave')
            self.assertEqual(self.request('/system/fan/curve', read=True).json['points'], curve)

    def test_password_change_confirms_current_password_and_revokes_session(self):
        self.enroll('change-password')
        data = {'new_password': 'A different fixture passphrase'}
        self.assertEqual(self.request('/auth/change-password', data).json['code'], 'step_up_failed')
        response = self.request('/auth/change-password', data | {'password': PASSWORD})
        self.assertEqual(response.status_code, 200, response.json)
        self.assertEqual(self.request('/auth/verify', read=True).status_code, 401)

    def test_factor_removal_revokes_and_requires_new_enrollment(self):
        self.enroll('replace-factor')
        self.assertEqual(self.request('/auth/mfa/disable').json['code'], 'step_up_failed')
        response = self.request('/auth/mfa/disable', {'password': PASSWORD})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.request('/auth/verify', read=True).status_code, 401)
        self.assertEqual(self.password_login('replace-factor').json['next'], 'enroll')

    def test_session_absolute_expiry(self):
        started = authentication.now()
        self.enroll('expiry')
        with self.app.app_context():
            claims = decode_token(self.client.get_cookie('__Host-raspy-access', domain='raspy.test').value)
        self.assertEqual(claims['exp'] - claims['iat'], 10 * 60)
        with db_connection() as conn:
            expires = conn.execute("SELECT expires FROM auth_sessions WHERE id = ?", (claims['sid'],)).fetchone()['expires']
        self.assertGreaterEqual(expires, started + 3 * 60 * 60)
        self.assertLessEqual(expires, authentication.now() + 3 * 60 * 60)
        with patch.object(authentication, 'now', return_value=expires - 1):
            response = self.request('/auth/refresh')
            self.assertEqual(response.status_code, 200)
            refresh_cookie = self.client.get_cookie('__Host-raspy-refresh', domain='raspy.test')
            self.assertEqual(refresh_cookie.max_age, 1)
        with patch.object(authentication, 'now', return_value=expires):
            self.assertEqual(self.request('/auth/verify', read=True).status_code, 401)
            self.assertEqual(self.request('/auth/refresh').status_code, 401)

    def test_storage_unavailable(self):
        from redis.exceptions import ConnectionError
        self.csrf = self.request('/auth/login', read=True).json['csrf']
        with patch('core.authentication.redis_client', side_effect=ConnectionError):
            self.assertEqual(self.request('/auth/login', {'username': 'unknown', 'password': 'wrong'}).status_code, 503)
        with patch('routes.dist.redis_client', side_effect=ConnectionError):
            self.assertEqual(self.client.get('/ready', base_url='http://127.0.0.1:8001').status_code, 503)

    def test_redis_unavailability_and_persistence_across_restart(self):
        from redis.exceptions import RedisError

        with tempfile.TemporaryDirectory() as directory, socket.socket() as port_socket:
            port_socket.bind(('127.0.0.1', 0))
            port = port_socket.getsockname()[1]
            port_socket.close()
            config = Path(directory, 'redis.conf')
            config.write_text(f'bind 127.0.0.1\nport {port}\nrequirepass fixture-only\n'
                              f'dir {directory}\nappendonly yes\nappendfsync always\n')
            url = f'redis://:fixture-only@127.0.0.1:{port}/0'
            storage = Redis.from_url(url, socket_connect_timeout=0.2, socket_timeout=0.2)

            def start_redis():
                process = subprocess.Popen(['redis-server', str(config)], stdout=subprocess.DEVNULL)
                for _ in range(50):
                    try:
                        storage.ping()
                        return process
                    except RedisError:
                        time.sleep(0.05)
                process.terminate()
                process.wait(timeout=5)
                self.fail('Disposable Redis failed to start')

            def stop_redis(process):
                process.terminate()
                process.wait(timeout=5)

            first = start_redis()
            try:
                with patch.dict(os.environ, REDIS_URL=url):
                    app = create_app({'START_BACKGROUND': False})
                self.client = app.test_client()
                self.csrf = self.request('/auth/login', read=True).json['csrf']
                data = {'username': 'redis-restart-test', 'password': 'wrong'}
                for _ in range(5):
                    self.assertEqual(self.request('/auth/login', data).status_code, 401)
            finally:
                stop_redis(first)
            self.assertEqual(self.request('/auth/login', data).status_code, 503)
            second = start_redis()
            try:
                self.assertEqual(self.request('/auth/login', data).status_code, 429)
            finally:
                stop_redis(second)
                type(self).app = create_app({'START_BACKGROUND': False})

    @classmethod
    def tearDownClass(cls):
        path = Path(DB_PATH)
        path.rename(path.with_suffix('.saved'))
        assert cls.app.test_client().get('/ready', base_url='http://127.0.0.1:8001').status_code == 503


if __name__ == '__main__':
    unittest.main()
